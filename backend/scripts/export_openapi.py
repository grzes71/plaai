"""Write the OpenAPI schema to backend/openapi.json (used by the frontend to generate types)."""

import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("SESSION_SECRET", "x" * 32)  # schema export needs no real secret

from app.main import app  # noqa: E402

(BACKEND_DIR / "openapi.json").write_text(
    json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
print("backend/openapi.json written")
