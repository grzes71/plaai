"""Parser of Sejm ELI `text.html` into editorial units (D-04, docs/DATA_SOURCES.md).

The HTML published by the API marks every editorial unit as `div.unit.unit_<type>` with a
`data-id` such as `arti_5a`, `pass_2`, `pint_3`, `lett_b`, `chpt_1` or `bran_I` (checked on the
two starter acts, 2026-12-19). The parser walks these units; it does not guess structure from
text.

`logical_provision_id` (rules 1-6 in DATA_SOURCES.md):
- path from the base act ELI and unit numbers, without systematising units
  (`DU/1994/414:art-5a:ust-2:pkt-3:lit-b`);
- systematising units get their own id built from enclosing systematising units only
  (`DU/1960/168:dzial-ii:rozdz-2`), because chapter numbers repeat across divisions;
- annexes: `DU/1994/414:zal-1`;
- numbers are lower-cased; a superscript number (art. 5 with superscript 1, `data-id`
  `arti_5_1`) is written `5_1`.

Text: `original_text` of a unit is its own text (heading and text that is not inside a nested
unit), whitespace collapsed. Text that follows nested units inside a unit (the closing part of
an enumeration) belongs to that unit's own text. Footnotes are left out. Superscripts are kept
as Unicode superscript digits. `start_offset`/`end_offset` locate it in the act's plain text,
which is the own texts of all units joined with "\n" in document order.
"""

import hashlib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from lxml import html as lxml_html
from lxml.html import HtmlElement

PARSER_VERSION = "eli-html-2"

UNIT_TYPES: dict[str, tuple[str, str, bool]] = {
    # html type: (provision_type, id prefix, systematising)
    "book": ("BOOK", "ks", True),
    "part": ("PART", "cz", True),
    "titl": ("TITLE", "tyt", True),
    "bran": ("DIVISION", "dzial", True),
    "chpt": ("CHAPTER", "rozdz", True),
    "sect": ("SUBCHAPTER", "oddz", True),
    "arti": ("ARTICLE", "art", False),
    "para": ("SECTION", "par", False),
    "pass": ("PARAGRAPH", "ust", False),
    "pint": ("POINT", "pkt", False),
    "lett": ("LETTER", "lit", False),
    "tire": ("INDENT", "tir", False),
}
REPEALED_RE = re.compile(r"^\((uchylon[aey]|pominięt[aey])\)\.?$", re.IGNORECASE)
SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
WS_RE = re.compile(r"\s+")


@dataclass
class ParsedUnit:
    logical_provision_id: str
    provision_type: str
    number: str | None
    ordinal: int
    original_text: str
    normalized_text: str
    start_offset: int
    end_offset: int
    parent_index: int | None
    is_repealed: bool
    html_id: str | None = None

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.original_text.encode("utf-8")).hexdigest()


@dataclass
class ParseResult:
    units: list[ParsedUnit]
    plain_text: str
    report: dict[str, Any]
    quality: str  # OK | DEGRADED | FAILED
    warnings: list[str] = field(default_factory=list)


def collapse(text: str) -> str:
    return WS_RE.sub(" ", text.replace("\xa0", " ")).strip()


def normalize(text: str) -> str:
    """Text for matching: NFC, lower case, collapsed whitespace. Never shown as a quote."""
    return collapse(unicodedata.normalize("NFC", text)).lower()


def _classes(el: HtmlElement) -> list[str]:
    return (el.get("class") or "").split()


def _is_unit(el: Any) -> bool:
    return isinstance(el, HtmlElement) and el.tag == "div" and "unit" in _classes(el)


def _unit_kind(el: HtmlElement) -> str | None:
    for cls in _classes(el):
        if cls.startswith("unit_"):
            return cls.removeprefix("unit_")
    return None


def _is_gloss(el: HtmlElement) -> bool:
    classes = _classes(el)
    return bool({"gloss-link", "tooltip-text", "gloss", "gloss-section"} & set(classes))


def own_text(el: HtmlElement) -> str:
    """Text of `el` without nested units and footnote tooltips."""
    parts: list[str] = []

    def walk(node: HtmlElement) -> None:
        if node.text:
            parts.append(node.text.translate(SUPERSCRIPT) if node.tag == "sup" else node.text)
        for child in node:
            # comments are not HtmlElement; nested units and footnotes are skipped
            if isinstance(child, HtmlElement) and not (_is_unit(child) or _is_gloss(child)):
                walk(child)
            if _is_unit(child):
                parts.append(" ")
            if child.tail:
                parts.append(child.tail)

    walk(el)
    return collapse("".join(parts))


def _number(kind: str, data_id: str | None) -> tuple[str | None, str | None]:
    """('arti', 'arti_5_1') -> display '5¹', id segment '5_1'."""
    if not data_id or "_" not in data_id:
        return None, None
    prefix, _, rest = data_id.partition("_")
    if prefix != kind or not rest:
        return None, None
    main, _, sup = rest.partition("_")
    display = main + (sup.translate(SUPERSCRIPT) if sup else "")
    segment = rest.lower().replace(" ", "").replace(".", "")
    return display, segment


def _find_act_root(doc: HtmlElement) -> tuple[HtmlElement | None, list[HtmlElement]]:
    """Section with the act text, and annex sections after it.

    For a consolidated text (Obwieszczenie) the act is the annex titled "Tekst jednolity";
    for an original act it is the first section.
    """
    sections = [s for s in doc.iter("section") if (s.get("id") or "").startswith("part_")]
    if not sections:
        return None, []
    for i, section in enumerate(sections):
        heading = section.find(".//h2")
        title = collapse(heading.text_content()) if heading is not None else ""
        if "Tekst jednolity" in title:
            return section, sections[i + 1 :]
    return sections[0], sections[1:]


def _section_text(section: HtmlElement) -> str:
    """All act text of a section (footnote tooltips excluded), for the completeness check."""
    parts: list[str] = []

    def walk(node: HtmlElement) -> None:
        if node.text:
            parts.append(node.text.translate(SUPERSCRIPT) if node.tag == "sup" else node.text)
        for child in node:
            if isinstance(child, HtmlElement) and not _is_gloss(child):
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(section)
    return "".join(parts)


def parse_act_html(html: str, eli: str, struct: list[dict[str, Any]] | None = None) -> ParseResult:
    doc = lxml_html.fromstring(html)
    root, annexes = _find_act_root(doc)
    warnings: list[str] = []
    units: list[ParsedUnit] = []
    texts: list[str] = []
    offset = 0
    seen: set[str] = set()
    counts: dict[str, int] = {}
    unrecognized = 0
    hierarchy_errors: list[str] = []

    def add(
        logical_id: str,
        ptype: str,
        number: str | None,
        text: str,
        parent: int | None,
        html_id: str | None,
    ) -> int:
        nonlocal offset
        if logical_id in seen:
            warnings.append(f"duplicate logical id {logical_id} (rule 4); suffixed")
            n = 2
            while f"{logical_id}~{n}" in seen:
                n += 1
            logical_id = f"{logical_id}~{n}"
        seen.add(logical_id)
        if texts:
            offset += 1  # "\n" separator
        start = offset
        offset += len(text)
        texts.append(text)
        body = text
        if number:
            # Drop the heading ("Art. 5a.", "2.", "3)", "b)", "§ 1.") to test for "(uchylony)".
            body = re.sub(r"^(Art\.|§)?\s*\S+\s*", "", text, count=1)
        units.append(
            ParsedUnit(
                logical_provision_id=logical_id,
                provision_type=ptype,
                number=number,
                ordinal=len(units),
                original_text=text,
                normalized_text=normalize(text),
                start_offset=start,
                end_offset=offset,
                parent_index=parent,
                is_repealed=bool(REPEALED_RE.match(body.strip())),
                html_id=html_id,
            )
        )
        counts[ptype] = counts.get(ptype, 0) + 1
        return len(units) - 1

    def extend_last(text: str) -> None:
        nonlocal offset
        last = units[-1]
        joined = collapse(f"{last.original_text} {text}")
        offset += len(joined) - len(last.original_text)
        texts[-1] = joined
        last.original_text = joined
        last.normalized_text = normalize(joined)
        last.end_offset = offset

    def walk_units(container: HtmlElement, parent: int | None, path: str, sys_path: str) -> None:
        nonlocal unrecognized
        for el in container.iter():
            if el is container or not _is_unit(el):
                continue
            # only direct units: the closest unit ancestor must be `container`
            anc = el.getparent()
            while anc is not None and anc is not container and not _is_unit(anc):
                anc = anc.getparent()
            if anc is not container:
                continue
            kind = _unit_kind(el) or "?"
            mapping = UNIT_TYPES.get(kind)
            text = own_text(el)
            display, segment = _number(kind, el.get("data-id"))
            if (
                kind == "pass"
                and el.get("data-id") == "pass_"
                and parent == len(units) - 1
                and not any(_is_unit(d) for d in el.iterdescendants())
            ):
                # Unnumbered paragraph that is the article's body (rule 9): part of the parent.
                extend_last(text)
                continue
            if mapping is None or segment is None:
                unrecognized += 1
                warnings.append(f"unrecognized unit {el.get('id')!r} ({kind})")
                idx = add(f"{path}:unit-{len(units)}", "UNKNOWN", None, text, parent, el.get("id"))
                walk_units(el, idx, path, sys_path)
                continue
            ptype, prefix, systematising = mapping
            if systematising:
                new_sys = f"{sys_path}:{prefix}-{segment}"
                idx = add(f"{eli}{new_sys}", ptype, display, text, parent, el.get("id"))
                walk_units(el, idx, path, new_sys)
            else:
                if ptype == "ARTICLE" and path != eli:
                    hierarchy_errors.append(f"article inside provision: {el.get('id')}")
                new_path = f"{path}:{prefix}-{segment}"
                idx = add(new_path, ptype, display, text, parent, el.get("id"))
                walk_units(el, idx, new_path, sys_path)

    if root is None:
        return ParseResult([], "", {"error": "no act section found"}, "FAILED", ["no act section"])

    heading = root.find(".//h2")
    act_idx = add(eli, "ACT", None, own_text(heading) if heading is not None else "", None, None)
    walk_units(root, act_idx, eli, "")
    for n, annex in enumerate(annexes, start=1):
        annex_heading = annex.find(".//h2")
        title = own_text(annex_heading) if annex_heading is not None else ""
        body = collapse(_section_text(annex))
        text = body if body.startswith(title) else collapse(f"{title} {body}")
        add(f"{eli}:zal-{n}", "ANNEX", str(n), text, act_idx, annex.get("id"))

    plain = "\n".join(texts)

    # Completeness: own texts of the act section must cover all of its text.
    # Compared as character counts: text that follows nested units (e.g. the closing part of an
    # enumeration) is kept in the parent's own text, so the order differs from the document.
    covered = Counter(WS_RE.sub("", "".join(texts[: len(texts) - len(annexes)])))
    expected = Counter(WS_RE.sub("", _section_text(root).replace("\xa0", " ")))
    lost_chars = sum((expected - covered).values())
    expected_total = sum(expected.values())
    lost_ratio = lost_chars / max(expected_total, 1)

    articles = counts.get("ARTICLE", 0)
    struct_articles = count_struct_articles(struct, root.get("id")) if struct else None
    discontinuities = _numbering_gaps(units)
    if struct_articles is not None and struct_articles != articles:
        warnings.append(f"article count {articles} differs from struct {struct_articles}")
    unrecognized_ratio = sum(
        len(u.original_text) for u in units if u.provision_type == "UNKNOWN"
    ) / max(len(plain), 1)
    report: dict[str, Any] = {
        "parser_version": PARSER_VERSION,
        "articles": articles,
        "paragraphs": counts.get("PARAGRAPH", 0) + counts.get("SECTION", 0),
        "counts_by_type": counts,
        "units_total": len(units),
        "unrecognized_units": unrecognized,
        "unrecognized_text_ratio": round(unrecognized_ratio, 5),
        "lost_text_ratio": round(lost_ratio, 5),
        "struct_articles": struct_articles,
        "hierarchy_errors": hierarchy_errors,
        "numbering_discontinuities": discontinuities[:50],
        "warnings": warnings[:200],
    }
    if articles == 0 or lost_ratio > 0.05:
        quality = "FAILED"
    elif (
        hierarchy_errors
        or unrecognized_ratio >= 0.01
        or lost_ratio > 0.001
        or (struct_articles is not None and struct_articles != articles)
    ):
        quality = "DEGRADED"
    else:
        quality = "OK"
    return ParseResult(units, plain, report, quality, warnings)


def count_struct_articles(struct: list[dict[str, Any]], part_id: str | None) -> int:
    """Number of `arti` nodes in the API `struct`, limited to the act's part if present."""
    nodes = struct
    if part_id:
        for node in struct:
            if node.get("id") == part_id:
                nodes = [node]
                break

    def count(items: list[dict[str, Any]]) -> int:
        return sum((n.get("type") == "arti") + count(n.get("children") or []) for n in items)

    return count(nodes)


def _numbering_gaps(units: list[ParsedUnit]) -> list[str]:
    """Articles whose leading number is not previous or previous + 1 (e.g. 5 -> 7)."""
    gaps: list[str] = []
    previous: int | None = None
    for unit in units:
        if unit.provision_type != "ARTICLE" or not unit.number:
            continue
        match = re.match(r"\d+", unit.number)
        if not match:
            continue
        current = int(match.group())
        if previous is not None and current not in (previous, previous + 1):
            gaps.append(f"{unit.logical_provision_id} after art. {previous}")
        previous = current
    return gaps
