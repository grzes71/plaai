"""Source-independent interface for legal data providers (docs/DATA_SOURCES.md)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class NotSupportedBySource(Exception):  # noqa: N818 - name fixed by the specification
    """The source does not offer this operation."""


class SourceError(Exception):
    """The source returned an error or an unexpected response."""


@dataclass(frozen=True)
class ActText:
    """Result of fetching an act's HTML text. `html is None` means the source has no HTML."""

    eli: str
    url: str
    html: str | None


@dataclass(frozen=True)
class ActMetadata:
    eli: str
    url: str
    raw: dict[str, Any] = field(default_factory=dict)


class LegalSourceProvider(ABC):
    name: str

    async def search_acts(self, query: str) -> list[ActMetadata]:
        raise NotSupportedBySource(f"{self.name}: search_acts")

    @abstractmethod
    async def get_act_metadata(self, identifier: str) -> ActMetadata: ...

    async def get_act_versions(self, identifier: str) -> list[ActMetadata]:
        raise NotSupportedBySource(f"{self.name}: get_act_versions")

    @abstractmethod
    async def get_act_text(self, identifier: str, version: str | None = None) -> ActText: ...

    async def get_act_references(self, identifier: str) -> dict[str, Any]:
        raise NotSupportedBySource(f"{self.name}: get_act_references")
