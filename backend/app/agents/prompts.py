"""Prompt registry: versioned prompt files (docs/AGENT_DESIGN.md, "Wersjonowanie").

A prompt is a Markdown file `backend/app/agents/<agent>/prompts/<name>_v<N>.md` with two
sections, `# system` and `# user`. Placeholders are `{{name}}`. A new version is a new file:
an existing file is never edited after it has been used, so results stay comparable.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

AGENTS_DIR = Path(__file__).resolve().parent
PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}")
SECTION_RE = re.compile(r"^# (system|user)\s*$", re.MULTILINE)


class PromptError(RuntimeError):
    pass


@dataclass(frozen=True)
class Prompt:
    version: str  # file name without .md, e.g. "assess_reference_v1"
    system: str
    user: str

    @property
    def placeholders(self) -> set[str]:
        return set(PLACEHOLDER_RE.findall(self.system + self.user))

    def render(self, variables: dict[str, str]) -> list[dict[str, str]]:
        missing = self.placeholders - set(variables)
        if missing:
            raise PromptError(f"prompt {self.version}: missing variables {sorted(missing)}")

        def fill(text: str) -> str:
            return PLACEHOLDER_RE.sub(lambda m: str(variables[m.group(1)]), text)

        return [
            {"role": "system", "content": fill(self.system).strip()},
            {"role": "user", "content": fill(self.user).strip()},
        ]


def prompt_files() -> dict[str, Path]:
    return {p.stem: p for p in AGENTS_DIR.glob("*/prompts/*.md")}


@lru_cache
def load_prompt(version: str) -> Prompt:
    path = prompt_files().get(version)
    if path is None:
        raise PromptError(f"prompt not found: {version}")
    text = path.read_text(encoding="utf-8")
    parts = SECTION_RE.split(text)
    sections = dict(zip(parts[1::2], parts[2::2], strict=True))
    if set(sections) != {"system", "user"}:
        raise PromptError(f"prompt {version} needs '# system' and '# user' sections")
    return Prompt(version=version, system=sections["system"], user=sections["user"])
