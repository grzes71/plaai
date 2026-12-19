import json
import re

import pytest

from app.services.parser import count_struct_articles, normalize, parse_act_html
from tests.eli_fixtures import read_fixture

CASES = {
    # consolidated texts (analysed) and original texts of the two starter acts
    "pb_2024": ("DU/2024/725", "DU/1994/414"),
    "kpa_2024": ("DU/2024/572", "DU/1960/168"),
    "pb_original": ("DU/1994/414", "DU/1994/414"),
    "kpa_original": ("DU/1960/168", "DU/1960/168"),
    # the other four Phase A acts (A-09): newest consolidated texts with HTML
    "ugn_2024": ("DU/2024/1145", "DU/1997/741"),
    "usg_2024": ("DU/2024/1465", "DU/1990/95"),
    "zabytki_2024": ("DU/2024/1292", "DU/2003/1568"),
    "planowanie_2024": ("DU/2024/1130", "DU/2003/717"),
}


@pytest.fixture(scope="module")
def parsed():
    out = {}
    for name, (source, base) in CASES.items():
        html = read_fixture(f"acts/{source}/text.html").decode()
        struct = json.loads(read_fixture(f"acts/{source}/struct"))
        out[name] = parse_act_html(html, base, struct)
    return out


def by_id(result):
    return {u.logical_provision_id: u for u in result.units}


@pytest.mark.parametrize("name", CASES)
def test_quality_ok_and_article_count_matches_struct(parsed, name):
    result = parsed[name]
    assert result.quality == "OK"
    assert result.report["articles"] == result.report["struct_articles"]
    assert result.report["unrecognized_units"] == 0
    assert result.report["hierarchy_errors"] == []
    assert result.report["lost_text_ratio"] == 0


def test_counts_of_starter_acts(parsed):
    # counted from the API struct and checked against the HTML on 2026-12-19
    assert parsed["pb_2024"].report["articles"] == 233
    assert parsed["kpa_2024"].report["articles"] == 304
    assert parsed["kpa_2024"].report["counts_by_type"]["SECTION"] == 541
    # A-09: article counts from the API struct of the four other Phase A acts
    assert parsed["ugn_2024"].report["articles"] == 305
    assert parsed["usg_2024"].report["articles"] == 166
    assert parsed["zabytki_2024"].report["articles"] == 178
    assert parsed["planowanie_2024"].report["articles"] == 146


def test_unnumbered_paragraph_is_part_of_the_article(parsed):
    # samorząd gminny art. 59 has one paragraph without a number (data-id="pass_")
    usg = by_id(parsed["usg_2024"])
    art = usg["DU/1990/95:art-59"]
    assert art.original_text == (
        "Art. 59. Dyspozycja środkami pieniężnymi gminy jest oddzielona od kasowego jej wykonania."
    )
    assert not any(u.provision_type == "UNKNOWN" for u in parsed["usg_2024"].units)


def test_described_units_of_the_other_phase_a_acts(parsed):
    # hand-checked against the HTML of the consolidated texts on 2026-12-19
    ugn, zab = by_id(parsed["ugn_2024"]), by_id(parsed["zabytki_2024"])
    plan = by_id(parsed["planowanie_2024"])
    assert ugn["DU/1997/741:art-4:pkt-1"].original_text.startswith("1) nieruchomości")
    assert zab["DU/2003/1568:art-3:pkt-1"].original_text.startswith("1) zabytek - nieruchomość")
    assert plan["DU/2003/717:art-1:ust-1"].provision_type == "PARAGRAPH"


def test_consolidated_text_uses_the_annex_not_the_announcement(parsed):
    units = by_id(parsed["pb_2024"])
    assert units["DU/1994/414"].original_text.startswith("Załącznik - Tekst jednolity ustawy")
    assert units["DU/1994/414:art-1"].original_text.startswith("Art. 1. Ustawa - Prawo budowlane")


def test_hierarchy_and_logical_ids(parsed):
    pb = by_id(parsed["pb_2024"])
    point = pb["DU/1994/414:art-2:ust-2:pkt-1"]
    assert point.provision_type == "POINT"
    assert "prawa geologicznego i górniczego" in point.original_text
    parent = parsed["pb_2024"].units[point.parent_index]
    assert parent.logical_provision_id == "DU/1994/414:art-2:ust-2"
    assert "DU/1994/414:rozdz-5a" in pb  # chapter: own id, not part of provision paths
    kpa = by_id(parsed["kpa_2024"])
    assert "DU/1960/168:dzial-i:rozdz-1" in kpa
    assert kpa["DU/1960/168:art-2a:par-1"].provision_type == "SECTION"


def test_inserted_and_superscript_units(parsed):
    pb = by_id(parsed["pb_2024"])
    assert pb["DU/1994/414:art-5a"].number == "5a"
    sup = pb["DU/1994/414:art-5_1"]
    assert sup.number == "5¹"
    assert sup.original_text.startswith("Art. 5¹.")


def test_repealed_units(parsed):
    pb = by_id(parsed["pb_2024"])
    assert pb["DU/1994/414:art-5_1"].is_repealed
    assert pb["DU/1994/414:art-3:pkt-16"].is_repealed
    assert pb["DU/1994/414:art-3:pkt-16"].original_text == "16) (uchylony)"
    assert not pb["DU/1994/414:art-3:pkt-15"].is_repealed


def test_same_provision_has_same_logical_id_in_two_versions(parsed):
    original, consolidated = by_id(parsed["pb_original"]), by_id(parsed["pb_2024"])
    for lid in ("DU/1994/414:art-1", "DU/1994/414:art-2:ust-1", "DU/1994/414:art-3:pkt-1"):
        assert lid in original and lid in consolidated
    # the wording changed between 1994 and 2024, the identifier did not
    assert original["DU/1994/414:art-3:pkt-1"].content_hash != (
        consolidated["DU/1994/414:art-3:pkt-1"].content_hash
    )
    assert "DU/1994/414:art-5a" in consolidated and "DU/1994/414:art-5a" not in original


@pytest.mark.parametrize("name", CASES)
def test_offsets_rebuild_the_plain_text(parsed, name):
    result = parsed[name]
    assert "\n".join(u.original_text for u in result.units) == result.plain_text
    for unit in result.units:
        assert result.plain_text[unit.start_offset : unit.end_offset] == unit.original_text


def test_footnotes_are_not_part_of_the_text(parsed):
    pb = by_id(parsed["pb_2024"])
    assert "Dodany przez" not in pb["DU/1994/414:art-5a:ust-1a"].original_text


def test_duplicate_numbers_in_source_are_reported(parsed):
    warnings = parsed["pb_2024"].report["warnings"]
    assert any("art-35:ust-1:pkt-1:lit-c" in w for w in warnings)


def test_normalize():
    assert normalize("  Art.\xa05a.  Ustawa ") == "art. 5a. ustawa"


def test_count_struct_articles_limits_to_part():
    struct = [
        {"id": "part_1", "type": "part", "children": [{"type": "arti"}]},
        {"id": "part_2", "type": "part", "children": [{"type": "arti"}, {"type": "arti"}]},
    ]
    assert count_struct_articles(struct, "part_2") == 2
    assert count_struct_articles(struct, None) == 3


def test_failed_when_no_units():
    result = parse_act_html("<html><body><p>nic</p></body></html>", "DU/2000/1")
    assert result.quality == "FAILED"


def test_annex_is_a_unit(parsed):
    pb = by_id(parsed["pb_2024"])
    annex = pb["DU/1994/414:zal-1"]
    assert annex.provision_type == "ANNEX"
    assert re.search(r"Kategorie obiektów budowlanych", annex.original_text)
