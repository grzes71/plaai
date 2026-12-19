"""Serve recorded Sejm ELI API responses (tests/fixtures/eli, scripts/record_eli_fixtures.py)."""

import gzip
from collections.abc import Callable
from pathlib import Path

import httpx2

from app.integrations.legal_sources.sejm_eli import BASE_URL, SejmEliProvider

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "eli"
API_PATH_PREFIX = "/eli/"

Override = Callable[[httpx2.Request], httpx2.Response | None]


def fixture_name(path: str) -> str:
    return path.strip("/").replace("/", "__")


def read_fixture(path: str) -> bytes:
    target = FIXTURES / fixture_name(path)
    if target.is_file():
        return target.read_bytes()
    gz = target.with_name(target.name + ".gz")
    if gz.is_file():
        return gzip.decompress(gz.read_bytes())
    raise AssertionError(f"no recorded ELI response for {path}")


class FixtureTransport(httpx2.MockTransport):
    def __init__(self, override: Override | None = None) -> None:
        self.requests: list[str] = []
        self.override = override
        super().__init__(self._handle)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path.removeprefix(API_PATH_PREFIX)
        self.requests.append(path)
        if self.override and (response := self.override(request)) is not None:
            return response
        body = read_fixture(path)
        kind = "text/html;charset=utf-8" if path.endswith(".html") else "application/json"
        return httpx2.Response(200, content=body, headers={"Content-Type": kind})


def fixture_provider(override: Override | None = None) -> tuple[SejmEliProvider, FixtureTransport]:
    transport = FixtureTransport(override)
    client = httpx2.AsyncClient(transport=transport, base_url=BASE_URL)
    provider = SejmEliProvider(client, min_interval_seconds=0, retry_backoff_seconds=0)
    return provider, transport
