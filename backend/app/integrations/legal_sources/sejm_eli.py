"""Client for the Sejm ELI API (https://api.sejm.gov.pl/eli), see docs/DATA_SOURCES.md and ADR-0001.

Facts confirmed against the API on 2026-12-19 (ADR-0001, "Wyniki weryfikacji"):
- the base act's `text.html` holds the ORIGINAL text;
- consolidated texts are separate acts (type "Obwieszczenie") listed under the base act's
  `references["Inf. o tekście jednolitym"]`; recent ones (2025+) often have no HTML;
- the API allows 60 requests per second and sends `Cache-Control: max-age=86400`.
"""

import asyncio
import time
from typing import Any

import httpx2

from app.integrations.legal_sources.base import (
    ActMetadata,
    ActText,
    LegalSourceProvider,
    SourceError,
)

BASE_URL = "https://api.sejm.gov.pl/eli"
CONSOLIDATED_REF_KEY = "Inf. o tekście jednolitym"
CONSOLIDATED_FOR_KEY = "Tekst jednolity dla aktu"
AMENDMENTS_AFTER_CONSOLIDATED_KEY = "Nowelizacje po tekście jednolitym"
USER_AGENT = "plaai/0.1 (+https://github.com/grzes71/plaai)"


def split_eli(eli: str) -> tuple[str, int, int]:
    """'DU/1994/414' -> ('DU', 1994, 414)."""
    try:
        publisher, year, position = eli.split("/")
        return publisher, int(year), int(position)
    except ValueError as exc:
        raise ValueError(f"invalid ELI identifier: {eli!r}") from exc


class SejmEliProvider(LegalSourceProvider):
    name = "sejm-eli"

    def __init__(
        self,
        client: httpx2.AsyncClient | None = None,
        *,
        base_url: str = BASE_URL,
        min_interval_seconds: float = 1.0,
        max_retries: int = 3,
        retry_backoff_seconds: float = 2.0,
    ) -> None:
        self._client = client or httpx2.AsyncClient(
            timeout=60.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._base_url = base_url.rstrip("/")
        self._min_interval = min_interval_seconds
        self._max_retries = max_retries
        self._backoff = retry_backoff_seconds
        self._last_request = 0.0
        self._lock = asyncio.Lock()
        self._cache: dict[str, httpx2.Response] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    def url(self, path: str) -> str:
        return f"{self._base_url}/{path.lstrip('/')}"

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> httpx2.Response:
        url = self.url(path)
        key = url + ("?" + str(sorted(params.items())) if params else "")
        if key in self._cache:
            return self._cache[key]
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            async with self._lock:
                wait = self._min_interval - (time.monotonic() - self._last_request)
                if wait > 0:
                    await asyncio.sleep(wait)
                self._last_request = time.monotonic()
                try:
                    response = await self._client.get(url, params=params)
                except httpx2.TransportError as exc:
                    last_error = exc
                    response = None
            if response is not None:
                if response.status_code == 404 or response.status_code < 400:
                    if response.status_code < 400:
                        self._cache[key] = response
                    return response
                if response.status_code not in (429, 500, 502, 503, 504):
                    raise SourceError(f"{url}: HTTP {response.status_code}")
                last_error = SourceError(f"{url}: HTTP {response.status_code}")
            if attempt < self._max_retries:
                await asyncio.sleep(self._backoff * (2**attempt))
        raise SourceError(f"{url}: request failed after retries: {last_error}")

    async def _get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = await self._get(path, params)
        if response.status_code == 404:
            raise SourceError(f"{self.url(path)}: not found")
        try:
            return response.json()
        except ValueError as exc:
            raise SourceError(f"{self.url(path)}: response is not JSON") from exc

    # --- LegalSourceProvider ---

    async def search_acts(self, query: str) -> list[ActMetadata]:
        data = await self._get_json("acts/search", {"title": query, "limit": 50})
        return [
            ActMetadata(eli=a["ELI"], url=self.url(f"acts/{a['ELI']}"), raw=a)
            for a in data["items"]
        ]

    async def get_act_metadata(self, identifier: str) -> ActMetadata:
        split_eli(identifier)
        raw = await self._get_json(f"acts/{identifier}")
        return ActMetadata(eli=raw["ELI"], url=self.url(f"acts/{identifier}"), raw=raw)

    async def get_act_versions(self, identifier: str) -> list[ActMetadata]:
        """Consolidated texts of a base act, newest promulgation first."""
        base = await self.get_act_metadata(identifier)
        refs = base.raw.get("references", {}).get(CONSOLIDATED_REF_KEY, [])
        versions = [await self.get_act_metadata(ref["id"]) for ref in refs]
        return sorted(versions, key=lambda v: v.raw.get("promulgation") or "", reverse=True)

    async def get_act_text(self, identifier: str, version: str | None = None) -> ActText:
        """HTML text of `identifier`, or of the consolidated text `version` if given.

        Returns `ActText(html=None)` when the source has no HTML for that document.
        """
        eli = version or identifier
        split_eli(eli)
        url = self.url(f"acts/{eli}/text.html")
        response = await self._get(f"acts/{eli}/text.html")
        if response.status_code == 404 or not response.text.strip():
            return ActText(eli=eli, url=url, html=None)
        return ActText(eli=eli, url=url, html=response.text)

    async def get_act_references(self, identifier: str) -> dict[str, Any]:
        split_eli(identifier)
        data: dict[str, Any] = await self._get_json(f"acts/{identifier}/references")
        return data

    # --- ELI-specific extras ---

    async def get_act_struct(self, identifier: str) -> list[dict[str, Any]]:
        split_eli(identifier)
        data: list[dict[str, Any]] = await self._get_json(f"acts/{identifier}/struct")
        return data

    async def get_changed_acts(self, since: str, limit: int = 500) -> list[dict[str, Any]]:
        data = await self._get_json("changes/acts", {"since": since, "limit": limit})
        items: list[dict[str, Any]] = data.get("items", [])
        return items
