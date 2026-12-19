import asyncio
from datetime import date

import httpx2
import pytest

from app.integrations.legal_sources.base import (
    LegalSourceProvider,
    NotSupportedBySource,
    SourceError,
)
from app.integrations.legal_sources.sejm_eli import split_eli
from app.services.ingestion import select_consolidated
from tests.eli_fixtures import fixture_provider

PB = "DU/1994/414"
KPA = "DU/1960/168"


def run(coro):
    return asyncio.run(coro)


def test_split_eli():
    assert split_eli(PB) == ("DU", 1994, 414)
    with pytest.raises(ValueError):
        split_eli("DU/1994")


def test_metadata():
    provider, _ = fixture_provider()
    meta = run(provider.get_act_metadata(PB))
    assert meta.eli == PB
    assert meta.raw["title"] == "Ustawa z dnia 7 lipca 1994 r. - Prawo budowlane."
    assert meta.raw["textHTML"] is True


def test_versions_are_consolidated_texts_newest_first():
    provider, _ = fixture_provider()
    versions = run(provider.get_act_versions(PB))
    assert len(versions) == 15
    assert [v.eli for v in versions[:3]] == ["DU/2026/524", "DU/2025/418", "DU/2024/725"]
    assert all(v.raw["type"] == "Obwieszczenie" for v in versions)


def test_original_text_html():
    provider, _ = fixture_provider()
    text = run(provider.get_act_text(PB))
    assert text.html is not None
    assert "Prawo budowlane" in text.html
    assert text.url.endswith("/acts/DU/1994/414/text.html")


def test_consolidated_text_html():
    provider, _ = fixture_provider()
    text = run(provider.get_act_text(PB, version="DU/2024/725"))
    assert text.eli == "DU/2024/725"
    assert text.html is not None and "Tekst jednolity ustawy" in text.html


def test_missing_html_is_explicit_result_not_exception():
    # The API answers 200 with an empty body for acts without HTML (checked 2026-12-19).
    def empty(request: httpx2.Request):
        if request.url.path.endswith("DU/2026/524/text.html"):
            return httpx2.Response(200, content=b"")
        return None

    provider, _ = fixture_provider(empty)
    text = run(provider.get_act_text(PB, version="DU/2026/524"))
    assert text.html is None


def test_struct_and_references():
    provider, _ = fixture_provider()
    struct = run(provider.get_act_struct(KPA))
    assert isinstance(struct, list) and struct
    refs = run(provider.get_act_references(KPA))
    assert "Inf. o tekście jednolitym" in refs


def test_changed_acts():
    def changes(request: httpx2.Request):
        assert request.url.params["since"] == "2026-12-15T00:00:00"
        return httpx2.Response(200, json={"count": 1, "items": [{"ELI": PB}]})

    provider, _ = fixture_provider(changes)
    assert run(provider.get_changed_acts("2026-12-15T00:00:00")) == [{"ELI": PB}]


def test_search_acts():
    def search(request: httpx2.Request):
        assert request.url.params["title"] == "Prawo budowlane"
        return httpx2.Response(200, json={"count": 1, "items": [{"ELI": PB, "title": "x"}]})

    provider, _ = fixture_provider(search)
    assert [a.eli for a in run(provider.search_acts("Prawo budowlane"))] == [PB]


def test_responses_are_cached():
    provider, transport = fixture_provider()
    run(provider.get_act_metadata(PB))
    run(provider.get_act_metadata(PB))
    assert transport.requests.count("acts/DU/1994/414") == 1


def test_retries_transient_errors():
    calls = {"n": 0}

    def flaky(request: httpx2.Request):
        calls["n"] += 1
        return httpx2.Response(503) if calls["n"] < 3 else None

    provider, _ = fixture_provider(flaky)
    assert run(provider.get_act_metadata(PB)).eli == PB
    assert calls["n"] == 3


def test_gives_up_after_retries_and_on_client_errors():
    provider, _ = fixture_provider(lambda r: httpx2.Response(503))
    with pytest.raises(SourceError):
        run(provider.get_act_metadata(PB))
    provider, _ = fixture_provider(lambda r: httpx2.Response(400))
    with pytest.raises(SourceError):
        run(provider.get_act_metadata(PB))
    provider, _ = fixture_provider(lambda r: httpx2.Response(404))
    with pytest.raises(SourceError):
        run(provider.get_act_metadata(PB))


def test_unsupported_operation_is_explicit():
    class Minimal(LegalSourceProvider):
        name = "minimal"

        async def get_act_metadata(self, identifier):
            raise NotImplementedError

        async def get_act_text(self, identifier, version=None):
            raise NotImplementedError

    with pytest.raises(NotSupportedBySource):
        run(Minimal().get_act_references(PB))


@pytest.mark.parametrize(
    ("eli", "as_of", "chosen", "skipped"),
    [
        (PB, date(2026, 12, 19), "DU/2024/725", ["DU/2026/524", "DU/2025/418"]),
        (PB, date(2024, 12, 31), "DU/2024/725", []),
        (PB, date(2024, 5, 13), "DU/2023/682", []),
        (KPA, date(2026, 12, 19), "DU/2024/572", ["DU/2025/1691"]),
    ],
)
def test_version_selection(eli, as_of, chosen, skipped):
    provider, _ = fixture_provider()
    selection = select_consolidated(run(provider.get_act_versions(eli)), as_of)
    assert selection.consolidated is not None
    assert selection.consolidated.eli == chosen
    assert selection.skipped_without_html == skipped
    assert selection.partial == bool(skipped or selection.amendments_after)
