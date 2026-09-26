import importlib.util
from pathlib import Path

ROOT = Path(__file__).parents[3]


def test_the_committed_openapi_document_is_current() -> None:
    # Regenerate with: pnpm generate:api
    spec = importlib.util.spec_from_file_location(
        "export_openapi", ROOT / "tools" / "openapi" / "export_openapi.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (ROOT / "packages" / "ts-core" / "openapi.json").read_text() == module.document()
