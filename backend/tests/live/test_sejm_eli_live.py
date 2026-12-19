"""Contract test against the real Sejm ELI API. Run manually: make test-live."""

import asyncio
import os

import pytest

from app.integrations.legal_sources.sejm_eli import SejmEliProvider

pytestmark = pytest.mark.skipif(
    os.environ.get("PLAAI_LIVE_TESTS") != "1", reason="live API test, run with make test-live"
)


def test_real_metadata_request():
    async def fetch():
        provider = SejmEliProvider()
        try:
            return await provider.get_act_metadata("DU/1994/414")
        finally:
            await provider.aclose()

    meta = asyncio.run(fetch())
    assert meta.eli == "DU/1994/414"
    assert "Prawo budowlane" in meta.raw["title"]
    assert "Inf. o tekście jednolitym" in meta.raw["references"]
