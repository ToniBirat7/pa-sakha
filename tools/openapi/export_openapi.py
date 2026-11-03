"""Write the API's OpenAPI document for the generated TypeScript client (ADR 0008).

Usage: .venv/bin/python tools/openapi/export_openapi.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "api" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "core-py" / "src"))

from pa_sakha_api.app import create_app  # noqa: E402
from pa_sakha_core.settings import Settings  # noqa: E402

TARGET = ROOT / "packages" / "ts-core" / "openapi.json"


def document() -> str:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    spec = create_app(settings, run_workflows=False).openapi()
    return json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    TARGET.write_text(document())
    print(f"wrote {TARGET}")
