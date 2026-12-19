"""A-04: legal definitions in the statutory glossaries of the six Phase A acts."""

import json

import pytest

from app.services.definitions import (
    ProvisionNode,
    extract_definitions,
    lemmatize_term,
    scope_of,
    similar_lemmas,
)
from app.services.parser import parse_act_html
from tests.eli_fixtures import read_fixture

ACTS = {
    "DU/1994/414": "DU/2024/725",
    "DU/1960/168": "DU/2024/572",
    "DU/1997/741": "DU/2024/1145",
    "DU/1990/95": "DU/2024/1465",
    "DU/2003/1568": "DU/2024/1292",
    "DU/2003/717": "DU/2024/1130",
}


def _points(prefix: str, numbers: str) -> set[str]:
    return {f"{prefix}:pkt-{n}" for n in numbers.split()}


# Hand-checked on 2026-12-19 against the consolidated texts (glossary points that are not
# repealed, and inline definitions "Ilekroć w ustawie jest mowa o X, należy przez to rozumieć").
EXPECTED = {
    "DU/1994/414": _points(
        "DU/1994/414:art-3",
        "1 2 2a 3 3a 4 5 5a 6 7 7a 8 9 10 11 12 13 14 14a 14b 15 19 20",
    ),
    "DU/1960/168": _points("DU/1960/168:art-5:par-2", "1 3 4 5 6") | {"DU/1960/168:art-224"},
    "DU/1997/741": _points(
        "DU/1997/741:art-4",
        "1 2 3 3a 3b 4 5 6 6a 7 8 9 9a 9b 9b_1 9c 9d 10 11 12 13 15 16 17 18 19",
    ),
    "DU/1990/95": {"DU/1990/95:art-1:ust-2", "DU/1990/95:art-11a:ust-3"},
    "DU/2003/1568": _points("DU/2003/1568:art-3", " ".join(str(i) for i in range(1, 16))),
    "DU/2003/717": _points(
        "DU/2003/717:art-2",
        "1 2 3 4 5 5a 10 11 12 13 14 15 16a 16b 16c 16d 16e 16f "
        + " ".join(str(i) for i in range(17, 36)),
    ),
}


@pytest.fixture(scope="module")
def extracted():
    out = {}
    for base, source in ACTS.items():
        html = read_fixture(f"acts/{source}/text.html").decode()
        result = parse_act_html(html, base, json.loads(read_fixture(f"acts/{source}/struct")))
        nodes = [
            ProvisionNode(
                key=str(i),
                logical_provision_id=u.logical_provision_id,
                provision_type=u.provision_type,
                original_text=u.original_text,
                is_repealed=u.is_repealed,
                parent=str(u.parent_index) if u.parent_index is not None else None,
            )
            for i, u in enumerate(result.units)
        ]
        out[base] = extract_definitions(nodes)
    return out


def test_recall_on_statutory_glossaries_is_at_least_90_percent(extracted):
    expected = set().union(*EXPECTED.values())
    found = {d.logical_provision_id for defs in extracted.values() for d in defs}
    recall = len(expected & found) / len(expected)
    assert recall >= 0.9, sorted(expected - found)
    assert recall == 1.0  # all of them on the current texts


def test_every_definition_has_source_and_scope(extracted):
    for defs in extracted.values():
        for d in defs:
            assert d.logical_provision_id and d.defined_term and d.term_lemma
            assert d.scope_type in {
                "ACT",
                "CHAPTER",
                "DIVISION",
                "SUBCHAPTER",
                "PROVISIONS",
                "OTHER_ACTS",
                "ACT_AND_OTHER_ACTS",
            }


def test_glossary_terms_and_lemmas(extracted):
    pb = {d.logical_provision_id: d for d in extracted["DU/1994/414"]}
    obj = pb["DU/1994/414:art-3:pkt-1"]
    assert obj.defined_term == "obiekcie budowlanym"
    assert obj.term_lemma == "obiekt budowlany"
    assert obj.definition_text.startswith("należy przez to rozumieć budynek")
    assert obj.normalized_definition.startswith("budynek, budowlę bądź obiekt małej architektury")
    # nested letters are part of the definition text
    small = pb["DU/1994/414:art-3:pkt-4"]
    assert "a) kultu religijnego" in small.definition_text
    plan = {d.logical_provision_id: d for d in extracted["DU/2003/717"]}
    assert plan["DU/2003/717:art-2:pkt-12"].defined_term == "działce budowlanej"  # quotes removed
    assert plan["DU/2003/717:art-2:pkt-12"].term_lemma == (
        {d.logical_provision_id: d for d in extracted["DU/1997/741"]}[
            "DU/1997/741:art-4:pkt-3a"
        ].term_lemma
    )
    assert plan["DU/2003/717:art-2:pkt-11"].refers_to_other_act


def test_scope_narrower_than_the_act(extracted):
    pb = {d.logical_provision_id: d for d in extracted["DU/1994/414"]}
    chapter = pb["DU/1994/414:art-40a"]
    assert chapter.scope_type == "CHAPTER"
    assert "DU/1994/414:art-40a" in chapter.scope_provision_ids
    assert len(chapter.scope_provision_ids) > 5
    kpa = {d.logical_provision_id: d for d in extracted["DU/1960/168"]}
    assert kpa["DU/1960/168:art-224"].scope_type == "DIVISION"


def test_scope_of():
    assert scope_of("ustawie") == "ACT"
    assert scope_of("przepisach Kodeksu postępowania administracyjnego") == "ACT"
    assert scope_of("przepisach niniejszego rozdziału") == "CHAPTER"
    assert scope_of("przepisach niniejszego działu") == "DIVISION"
    assert scope_of("przepisach odrębnych ustaw") == "OTHER_ACTS"
    assert scope_of("przepisach ustawy albo przepisach odrębnych") == "ACT_AND_OTHER_ACTS"


def test_lemmas_group_inflected_forms():
    assert lemmatize_term("robotach budowlanych") == lemmatize_term("roboty budowlane")
    assert lemmatize_term("terenie zamkniętym") == "teren zamknięty"


def test_similar_lemmas_only_for_multiword_terms():
    assert similar_lemmas("teren zamknięty", "teren zamknąć")
    assert not similar_lemmas("budowa", "budowla")
    assert not similar_lemmas("obiekt budowlany", "obiekt liniowy")
