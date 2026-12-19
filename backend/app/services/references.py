"""Extraction and resolution of references between provisions (D-06), without LLM.

Recognised forms (Polish drafting conventions, checked on the two starter acts):
- chains of levels in descending order: `art. 5a ust. 2 pkt 3 lit. b`, `art. 61 § 1`;
- lists and ranges at any level: `ust. 1 i 2`, `pkt 1-3`, `lit. b lub c`, `art. 54 lub art. 55`;
- relative references inside an article: `ust. 2`, `§ 3`, `pkt 4`, `lit. a`;
- continuation after a comma inherits the higher levels: `ust. 3 pkt 1, pkt 3 lit. b`;
- the act follows the chain: nothing or `niniejszej ustawy` = this act; `ustawy z dnia ...`,
  `Kodeksu ...`, `rozporządzenia ...` etc. = another act; `tej ustawy` = unresolved.

A range is checked at its two ends only. Anything the extractor cannot place in a corpus act is
kept with status UNRESOLVED or ACT_OUTSIDE_CORPUS and never becomes a problem.
"""

import re
from dataclasses import dataclass, field

from app.models.legal import ReferenceType, ResolutionStatus

NUM = r"\d+[a-z]{0,3}[⁰¹²³⁴⁵⁶⁷⁸⁹]*(?![\w])"
LET = r"[a-z]{1,2}[⁰¹²³⁴⁵⁶⁷⁸⁹]*(?![\w])"
SEP = r"\s*(?:,|\bi\b|\boraz\b|\blub\b|\balbo\b|-|–)\s*"
# a letter after a comma must itself be followed by a separator or punctuation, so that
# "lit. a, w formie" does not read "w" as a letter
LET_ITEM_AFTER_COMMA = rf"{LET}(?=\s*(?:[,;.)]|\bi\b|\blub\b|\boraz\b|\balbo\b|-|–|$))"
NUM_LIST = rf"{NUM}(?:{SEP}{NUM})*"
# after "i"/"oraz"/"lub" a one-letter preposition (w, z, o, u, a) is not a letter item
LET_CONT = rf"(?:lit\.\s*)?(?!(?:w|we|z|ze|o|u|a)\s){LET}"
LET_LIST = (
    rf"{LET}(?:(?:\s*(?:\bi\b|\boraz\b|\blub\b|\balbo\b|-|–)\s*{LET_CONT})"
    rf"|(?:\s*,\s*{LET_ITEM_AFTER_COMMA}))*"
)

CHAIN_RE = re.compile(
    rf"(?:\bart\.\s*(?P<art>{NUM_LIST}))?"
    rf"(?:\s*(?:(?P<par_kw>§)|\bust\.)\s*(?P<ust>{NUM_LIST}))?"
    rf"(?:\s*\bpkt\s*(?P<pkt>{NUM_LIST}))?"
    rf"(?:\s*\blit\.\s*(?P<lit>{LET_LIST})\)?)?"
)
START_RE = re.compile(r"\bart\.\s*\d|§\s*\d|\bust\.\s*\d|\bpkt\s*\d|\blit\.\s*[a-z]")
CONTINUATION_RE = re.compile(rf"^{SEP}(?:we?\s+)?$")
SPLIT_RE = re.compile(r"\s*(?:,|\bi\b|\boraz\b|\blub\b|\balbo\b)\s*")
RANGE_RE = re.compile(r"\s*[-–]\s*")

INTERNAL_AFTER_RE = re.compile(
    r"^\s*(?:zdani[ea] \w+\s*)?(?:niniejszej ustawy|niniejszego kodeksu)"
)
UNRESOLVED_AFTER_RE = re.compile(
    r"^\s*(?:zdani[ea] \w+\s*)?(?:tej|tego|wymienionej|wymienionego|ww\.|powołanej|tych)\s+\w+"
)
EXTERNAL_AFTER_RE = re.compile(
    r"^\s*(?:zdani[ea] \w+\s*)?(?P<act>(?:ustaw[yaąie]|[Kk]odeks\w*|rozporządze\w+|dyrektyw\w+|"
    r"Konstytucji|[Kk]onwencji|umowy|[Tt]raktatu|decyzji|uchwały|Prawa|prawa|Ordynacji|"
    r"k\.p\.a\.|regulaminu)\b[^;]{0,300})"
)
# after "ustawy" a name or date follows only for another act
OTHER_ACT_AFTER_USTAWY_RE = re.compile(r"^ustaw[yaąie]\s*(?:z dnia|o\s|[-–]|Prawo|Kodeks|\()")
LEVELS = ("art", "ust", "pkt", "lit")


@dataclass
class ExtractedReference:
    text: str
    start: int
    end: int
    # each target is a list of (prefix, number), e.g. [("art", "5a"), ("ust", "2")]
    targets: list[list[tuple[str, str]]]
    relative: bool
    act_phrase: str | None
    scope: str  # INTERNAL | EXTERNAL | UNRESOLVED


@dataclass
class CorpusActRef:
    eli: str
    date_phrase: str | None
    aliases: list[str] = field(default_factory=list)


@dataclass
class ResolvedReference:
    reference: ExtractedReference
    target_logical_id: str | None
    target_eli: str | None
    reference_type: ReferenceType
    status: ResolutionStatus
    note: str | None = None


def _items(value: str) -> list[str]:
    """'1, 2 i 4' -> ['1', '2', '4']; '1-3' -> ['1', '3'] (range ends).

    "0" is never a unit number; it comes from text such as "ust. 1 - 0,3" (a rate).
    """
    out: list[str] = []
    for part in SPLIT_RE.split(re.sub(r"\blit\.\s*", "", value).strip()):
        out.extend(p for p in RANGE_RE.split(part) if p and p != "0")
    return out


def _expand(levels: dict[str, list[str]], par: bool) -> list[list[tuple[str, str]]]:
    """Targets of a chain. Lower levels attach to the last item of a higher-level list:
    "art. 230, 237 § 2" = art. 230 and art. 237 § 2; "§ 1, 2 i 3 pkt 2" = § 1, § 2, § 3 pkt 2.
    """
    order = [k for k in LEVELS if k in levels]

    def name(level: str) -> str:
        return "par" if (level == "ust" and par) else level

    targets: list[list[tuple[str, str]]] = []
    prefix: list[tuple[str, str]] = []
    for depth, level in enumerate(order):
        items = levels[level]
        last_level = depth == len(order) - 1
        for item in items if last_level else items[:-1]:
            targets.append([*prefix, (name(level), item)])
        prefix = [*prefix, (name(level), items[-1])]
    return targets


def extract_references(text: str) -> list[ExtractedReference]:
    refs: list[ExtractedReference] = []
    pos = 0
    previous: tuple[dict[str, list[str]], int, bool] | None = None
    while (start := START_RE.search(text, pos)) is not None:
        match = CHAIN_RE.match(text, start.start())
        if match is None or match.end() == match.start():
            pos = start.end()
            continue
        groups = {k: match.group(k) for k in ("art", "ust", "pkt", "lit")}
        if not any(groups.values()):
            pos = start.end()
            continue
        par = match.group("par_kw") is not None
        levels: dict[str, list[str]] = {k: _items(v) for k, v in groups.items() if v and _items(v)}
        if not levels:
            pos = start.end()
            continue
        relative = "art" not in levels
        top = next(k for k in LEVELS if k in levels)
        # continuation ("ust. 3 pkt 1, pkt 3"): inherit higher levels from the previous chain
        if previous is not None and relative:
            prev_levels, prev_end, prev_par = previous
            gap = text[prev_end : match.start()]
            if CONTINUATION_RE.match(gap) and LEVELS.index(top) > 0:
                for level in LEVELS[: LEVELS.index(top)]:
                    if level in prev_levels:
                        levels[level] = prev_levels[level][-1:]
                if "ust" in prev_levels and top != "ust":
                    par = prev_par
                relative = "art" not in levels
        targets = _expand(levels, par)
        after = text[match.end() :]
        scope, act_phrase = _classify_act(after)
        refs.append(
            ExtractedReference(
                text=text[match.start() : match.end()].strip(),
                start=match.start(),
                end=match.end(),
                targets=targets,
                relative=relative,
                act_phrase=act_phrase,
                scope=scope,
            )
        )
        previous = (levels, match.end(), par)
        pos = match.end()
    return refs


def _classify_act(after: str) -> tuple[str, str | None]:
    if INTERNAL_AFTER_RE.match(after):
        return "INTERNAL", None
    if UNRESOLVED_AFTER_RE.match(after):
        return "UNRESOLVED", after.strip()[:120]
    external = EXTERNAL_AFTER_RE.match(after)
    if external:
        phrase = external.group("act").strip()
        if phrase.startswith("ustaw") and not OTHER_ACT_AFTER_USTAWY_RE.match(phrase):
            return "INTERNAL", None  # "ustawy" alone = this act ("zwana dalej ustawą")
        return "EXTERNAL", re.split(r"\s*\(Dz\.", phrase)[0][:300]
    return "INTERNAL", None


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ").replace("–", "-")).strip().lower()


def match_corpus_act(phrase: str, corpus: list[CorpusActRef]) -> CorpusActRef | None:
    normalized = _norm(phrase)
    for act in corpus:
        if act.date_phrase and _norm(act.date_phrase) in normalized:
            return act
    for act in corpus:
        if any(normalized.startswith(_norm(alias)) for alias in act.aliases):
            return act
    return None


def _segment(prefix: str, number: str) -> str:
    return f"{prefix}-{number.lower().translate(_SUPERSCRIPT_TO_ID)}"


# art. 5 with superscript 1 has the logical id segment "5_1" (see app.services.parser)
_SUPERSCRIPT_TO_ID = {ord(c): f"_{i}" for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")}


def _relative_base(source_logical_id: str, top: str) -> str | None:
    """Ancestor path of the source to which a relative reference starting at `top` attaches."""
    eli, *segments = source_logical_id.split(":")
    keep = {
        "ust": ("art",),
        "par": ("art",),
        "pkt": ("art", "ust", "par"),
        "lit": ("art", "ust", "par", "pkt"),
    }[top]
    base = [eli]
    for segment in segments:
        prefix = segment.split("-", 1)[0]
        if prefix not in keep:
            break
        base.append(segment)
    if len(base) == 1:
        return None
    if top == "lit" and not base[-1].startswith("pkt-"):
        return None
    return ":".join(base)


def resolve(
    ref: ExtractedReference,
    source_logical_id: str,
    source_eli: str,
    corpus: list[CorpusActRef],
    provisions_by_act: dict[str, dict[str, bool]],
) -> list[ResolvedReference]:
    """Resolve each target of `ref`. `provisions_by_act[eli][logical_id] = is_repealed`."""
    if ref.scope == "UNRESOLVED":
        return [
            ResolvedReference(ref, None, None, ReferenceType.EXTERNAL, ResolutionStatus.UNRESOLVED)
        ]
    if ref.scope == "EXTERNAL":
        act = match_corpus_act(ref.act_phrase or "", corpus)
        if act is None:
            return [
                ResolvedReference(
                    ref, None, None, ReferenceType.EXTERNAL, ResolutionStatus.ACT_OUTSIDE_CORPUS
                )
            ]
        target_eli = act.eli
        ref_type = ReferenceType.INTERNAL if target_eli == source_eli else ReferenceType.EXTERNAL
    else:
        target_eli = source_eli
        ref_type = ReferenceType.INTERNAL

    provisions = provisions_by_act.get(target_eli)
    results: list[ResolvedReference] = []
    for target in ref.targets:
        if ref.relative:
            if ref.scope == "EXTERNAL":
                results.append(
                    ResolvedReference(ref, None, target_eli, ref_type, ResolutionStatus.UNRESOLVED)
                )
                continue
            base = _relative_base(source_logical_id, target[0][0])
            if base is None:
                results.append(
                    ResolvedReference(ref, None, target_eli, ref_type, ResolutionStatus.UNRESOLVED)
                )
                continue
        else:
            base = target_eli
        logical_id = base + "".join(":" + _segment(p, n) for p, n in target)
        if provisions is None:
            results.append(
                ResolvedReference(
                    ref,
                    logical_id,
                    target_eli,
                    ref_type,
                    ResolutionStatus.UNRESOLVED,
                    "target act not parsed",
                )
            )
            continue
        results.append(_lookup(ref, logical_id, target_eli, ref_type, provisions))
    return results


def _lookup(
    ref: ExtractedReference,
    logical_id: str,
    target_eli: str,
    ref_type: ReferenceType,
    provisions: dict[str, bool],
) -> ResolvedReference:
    if logical_id in provisions:
        status = (
            ResolutionStatus.TARGET_REPEALED
            if provisions[logical_id]
            else ResolutionStatus.RESOLVED
        )
        return ResolvedReference(ref, logical_id, target_eli, ref_type, status)
    # "art. 5 pkt 3" where points sit in the only paragraph, or "ust." used for "§": accept a
    # single descendant of the article with the same tail instead of reporting a broken link.
    eli, article, *tail = logical_id.split(":")
    if tail:
        prefix = f"{eli}:{article}:"
        suffix = ":" + ":".join(tail)
        alt_suffix = suffix.replace(":ust-", ":par-") if ":ust-" in suffix else None
        candidates = [
            lid
            for lid in provisions
            if lid.startswith(prefix)
            and (lid.endswith(suffix) or (alt_suffix and lid.endswith(alt_suffix)))
        ]
        if len(candidates) == 1:
            lid = candidates[0]
            status = (
                ResolutionStatus.TARGET_REPEALED if provisions[lid] else ResolutionStatus.RESOLVED
            )
            return ResolvedReference(ref, lid, target_eli, ref_type, status, f"matched as {lid}")
        if len(candidates) > 1:
            return ResolvedReference(
                ref, logical_id, target_eli, ref_type, ResolutionStatus.UNRESOLVED, "ambiguous"
            )
    return ResolvedReference(ref, logical_id, target_eli, ref_type, ResolutionStatus.TARGET_MISSING)


HEADING_RE = re.compile(r"^(?:Art\.\s*\S+|§\s*\S+|\S{1,8}[.)])\s*")
# "art. 383 lub art. 492 ustawy, o której mowa ...", "art. 7 ust. 1 dekretu z dnia ..."
OTHER_ACT_AFTER_RE = re.compile(
    r"^[\s,]*(?:(?:i|oraz|lub|albo)\s+(?:art\.|§|ust\.|pkt)[^;:]{0,40}?)?\s*"
    r"(?:ustawy|dekretu|rozporządzenia|kodeksu|konstytucji|umowy|konwencji|dyrektywy|traktatu)\b"
    r"(?!\s+niniejszej)",
    re.IGNORECASE,
)


def resolve_unit(
    text: str,
    source_logical_id: str,
    source_eli: str,
    corpus: list[CorpusActRef],
    provisions_by_act: dict[str, dict[str, bool]],
) -> list[ResolvedReference]:
    """Extract and resolve all references of one unit, with two precision guards:

    - a chain without an act phrase, followed in the same clause by a chain that names another
      act ("art. 86f ust. 6, art. 86g oraz art. 86h ustawy z dnia ..."), may refer to that act:
      a missing target is reported as UNRESOLVED, not TARGET_MISSING;
    - a relative reference that opens an enumerated unit ("2) pkt 6 nie stosuje się") continues
      the parent's sentence, so its base is not known: a missing target is UNRESOLVED;
    - a chain directly followed by a word naming an act ("art. 212 ust. 1 ustawy, o której
      mowa", "art. 7 ust. 1 dekretu z dnia ...") refers to that act, not to this one (A-09).
    """
    heading = HEADING_RE.match(text)
    body_start = heading.end() if heading else 0
    # the unit's own heading ("§ 1.") is not a reference
    refs = [r for r in extract_references(text) if r.end > body_start or r.start > 0]
    out: list[ResolvedReference] = []
    for i, ref in enumerate(refs):
        resolved = resolve(ref, source_logical_id, source_eli, corpus, provisions_by_act)
        guard: str | None = None
        if ref.scope == "INTERNAL":
            clause_end = text.find(";", ref.end)
            clause_end = len(text) if clause_end < 0 else clause_end
            if any(r.scope == "EXTERNAL" and r.start < clause_end for r in refs[i + 1 :]):
                guard = "may refer to the act named later in the clause"
            elif ref.relative and ref.start <= body_start:
                guard = "relative reference opening an enumeration"
            elif OTHER_ACT_AFTER_RE.match(text[ref.end : ref.end + 120]):
                guard = "followed by the name of another act"
        for item in resolved:
            if guard and item.status is ResolutionStatus.TARGET_MISSING:
                item.status = ResolutionStatus.UNRESOLVED
                item.note = guard
        out.extend(resolved)
    return out
