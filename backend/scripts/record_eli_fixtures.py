"""Record Sejm ELI API responses used by the tests (D-01).

    uv run python scripts/record_eli_fixtures.py DU/1994/414 DU/1960/168

For each base act it saves: metadata, original text.html, struct, references, metadata of all
consolidated texts, and text.html + struct of the newest consolidated text that has HTML.
Files go to tests/fixtures/eli/, named by fixture_name(path), e.g. acts__DU__1994__414.
Large bodies are gzipped.
"""

import asyncio
import gzip
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.integrations.legal_sources.sejm_eli import SejmEliProvider  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "eli"
GZIP_ABOVE_BYTES = 50_000


def fixture_name(path: str) -> str:
    return path.strip("/").replace("/", "__")


def save(path: str, body: bytes) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / fixture_name(path)
    if len(body) > GZIP_ABOVE_BYTES:
        target = target.with_name(target.name + ".gz")
        target.write_bytes(gzip.compress(body, mtime=0))
    else:
        target.write_bytes(body)
    print(f"  {target.relative_to(OUT)} ({len(body)} B)")


async def record(eli: str, provider: SejmEliProvider) -> None:
    print(eli)
    paths = [f"acts/{eli}", f"acts/{eli}/text.html", f"acts/{eli}/struct", f"acts/{eli}/references"]
    for version in await provider.get_act_versions(eli):
        paths.append(f"acts/{version.eli}")
    best = next((v for v in await provider.get_act_versions(eli) if v.raw.get("textHTML")), None)
    if best:
        paths += [f"acts/{best.eli}/text.html", f"acts/{best.eli}/struct"]
    for path in dict.fromkeys(paths):
        response = await provider._get(path)  # noqa: SLF001 - reuse rate limit and cache
        response.raise_for_status()
        save(path, response.content)


async def main(elis: list[str]) -> None:
    provider = SejmEliProvider()
    try:
        for eli in elis:
            await record(eli, provider)
    finally:
        await provider.aclose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["DU/1994/414", "DU/1960/168"]))
