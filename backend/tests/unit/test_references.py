import pytest

from app.models.legal import ReferenceType, ResolutionStatus
from app.services.references import (
    CorpusActRef,
    extract_references,
    match_corpus_act,
    resolve,
    resolve_unit,
)

PB, KPA = "DU/1994/414", "DU/1960/168"
CORPUS = [
    CorpusActRef(PB, "z dnia 7 lipca 1994 r.", ["Prawa budowlanego", "ustawy - Prawo budowlane"]),
    CorpusActRef(KPA, "z dnia 14 czerwca 1960 r.", ["Kodeksu postępowania administracyjnego"]),
]


def targets(text):
    return [[f"{p}-{n}" for p, n in t] for r in extract_references(text) for t in r.targets]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("o którym mowa w art. 5a ust. 2 pkt 3 lit. b", [["art-5a", "ust-2", "pkt-3", "lit-b"]]),
        (
            "w art. 29 ust. 1 pkt 27 i 28",
            [["art-29", "ust-1", "pkt-27"], ["art-29", "ust-1", "pkt-28"]],
        ),
        ("art. 29 ust. 1 pkt 1-3,", [["art-29", "ust-1", "pkt-1"], ["art-29", "ust-1", "pkt-3"]]),
        ("art. 61 § 1", [["art-61", "par-1"]]),
        ("przepisy art. 230, 237 § 2 i art. 238", [["art-230"], ["art-237", "par-2"], ["art-238"]]),
        ("w § 1, 2 i 3 pkt 2 stosuje", [["par-1"], ["par-2"], ["par-3", "pkt-2"]]),
        (
            "art. 29 ust. 3 pkt 3 lit. a i b - wynosi",
            [["art-29", "ust-3", "pkt-3", "lit-a"], ["art-29", "ust-3", "pkt-3", "lit-b"]],
        ),
        (
            "ust. 3 pkt 1 lit. b, pkt 3 lit. b",
            [["ust-3", "pkt-1", "lit-b"], ["ust-3", "pkt-3", "lit-b"]],
        ),
        ("w ust. 1, w terminie 14 dni", [["ust-1"]]),
        ("lit. a, w formie", [["lit-a"]]),
        ("art. 5¹", [["art-5¹"]]),
    ],
)
def test_extraction(text, expected):
    assert targets(text) == expected


@pytest.mark.parametrize(
    ("text", "scope"),
    [
        ("art. 5 ust. 1", "INTERNAL"),
        ("art. 5 niniejszej ustawy", "INTERNAL"),
        ("art. 5 ustawy, z wyjątkiem", "INTERNAL"),
        (
            "art. 49 ustawy z dnia 14 czerwca 1960 r. - Kodeks postępowania administracyjnego",
            "EXTERNAL",
        ),
        ("art. 2 pkt 3 tej ustawy", "UNRESOLVED"),
        ("art. 13 ust. 1 rozporządzenia Parlamentu Europejskiego", "EXTERNAL"),
    ],
)
def test_act_classification(text, scope):
    assert extract_references(text)[0].scope == scope


def test_match_corpus_act_by_date_and_alias():
    assert match_corpus_act("ustawy z dnia 14\xa0czerwca 1960 r. - Kodeks", CORPUS).eli == KPA
    assert match_corpus_act("Kodeksu postępowania administracyjnego", CORPUS).eli == KPA
    assert match_corpus_act("ustawy z dnia 17 maja 1989 r. - Prawo geodezyjne", CORPUS) is None


PROVISIONS = {
    PB: {
        f"{PB}:art-5": False,
        f"{PB}:art-5:ust-1": False,
        f"{PB}:art-5:ust-2": True,
        f"{PB}:art-6": False,
        f"{PB}:art-6:pkt-1": False,
        f"{PB}:art-7": False,
        f"{PB}:art-7:ust-1": False,
        f"{PB}:art-7:ust-1:pkt-3": False,
    },
    KPA: {f"{KPA}:art-49": False, f"{KPA}:art-49:par-1": False},
}


def statuses(text, source=f"{PB}:art-5:ust-1", eli=PB):
    return [
        (r.target_logical_id, r.status) for r in resolve_unit(text, source, eli, CORPUS, PROVISIONS)
    ]


def test_resolution_statuses():
    assert statuses("Art. 5. 1. Zgodnie z art. 6 pkt 1") == [
        (f"{PB}:art-6:pkt-1", ResolutionStatus.RESOLVED)
    ]
    assert statuses("1. Stosuje się ust. 2.") == [
        (f"{PB}:art-5:ust-2", ResolutionStatus.TARGET_REPEALED)
    ]
    assert statuses("1. Stosuje się art. 99.") == [
        (f"{PB}:art-99", ResolutionStatus.TARGET_MISSING)
    ]
    assert statuses("1. Stosuje się art. 49 Kodeksu postępowania administracyjnego.") == [
        (f"{KPA}:art-49", ResolutionStatus.RESOLVED)
    ]
    assert statuses(
        "1. W rozumieniu art. 2 pkt 7b ustawy z dnia 17 maja 1989 r. - Prawo geodezyjne"
    ) == [(None, ResolutionStatus.ACT_OUTSIDE_CORPUS)]


def test_loose_match_of_a_single_descendant():
    # "art. 7 pkt 3" where the points sit in the only paragraph
    [(lid, status)] = statuses("1. Zgodnie z art. 7 pkt 3.")
    assert (lid, status) == (f"{PB}:art-7:ust-1:pkt-3", ResolutionStatus.RESOLVED)


def test_guard_chain_followed_by_external_act_is_not_reported_missing():
    result = statuses(
        "1. Stosuje się przepisy art. 86f ust. 6, art. 86g oraz art. 86h ustawy z dnia "
        "3 października 2008 r. o udostępnianiu informacji o środowisku"
    )
    assert [s for _, s in result][:2] == [ResolutionStatus.UNRESOLVED, ResolutionStatus.UNRESOLVED]


def test_guard_relative_reference_opening_an_enumeration():
    result = statuses("2) pkt 6 nie stosuje się", source=f"{PB}:art-7:ust-1:pkt-2")
    assert result[0][1] is ResolutionStatus.UNRESOLVED


def test_unit_heading_is_not_a_reference():
    result = statuses("§ 2. Przepis art. 7 stosuje się odpowiednio.", source=f"{PB}:art-9:par-2")
    assert [lid for lid, _ in result] == [f"{PB}:art-7"]


def test_reference_types():
    ref = extract_references("art. 49 Kodeksu postępowania administracyjnego")[0]
    [resolved] = resolve(ref, f"{PB}:art-5", PB, CORPUS, PROVISIONS)
    assert resolved.reference_type is ReferenceType.EXTERNAL
    ref = extract_references("art. 6")[0]
    [resolved] = resolve(ref, f"{PB}:art-5", PB, CORPUS, PROVISIONS)
    assert resolved.reference_type is ReferenceType.INTERNAL
