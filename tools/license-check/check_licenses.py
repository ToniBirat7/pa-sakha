"""Fail when an installed dependency's license is not allowed by ADR 0014.

Usage:
  .venv/bin/python tools/license-check/check_licenses.py python   # packages in this interpreter
  python3 tools/license-check/check_licenses.py node              # pnpm workspace packages
  python3 tools/license-check/check_licenses.py rust              # the desktop app's crates

Anything not on the allowlist fails, including LGPL and unknown licenses: those need an ADR
or an entry in EXCEPTIONS with the reason.
"""

import json
import re
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[2]

ALLOWED = [
    r"MIT( License)?",
    r"MIT-0",
    r"Apache(-2\.0| Software License| License,? (Version )?2\.0| 2\.0)",
    r"(BSD(-[23]-Clause)?|[23]-Clause BSD)( License)?",
    r"0BSD",
    r"ISC( License)?",
    r"MPL-2\.0|Mozilla Public License 2\.0.*",
    r"Zlib",
    r"Unicode-(DFS-2016|3\.0)",
    r"CC0-1\.0",
    # Permissive Python-family licenses, same terms class as ADR 0014's list.
    r"PSF-2\.0|Python Software Foundation License|Python-2\.0|CNRI-Python",
    r"BlueOak-1\.0\.0",
    # Pillow's licence: MIT terms with a no-endorsement line (founder, A-52).
    r"MIT-CMU",
]
# Package name -> reason. Every entry needs a reason a reviewer can check.
EXCEPTIONS: dict[str, str] = {
    "psycopg": "LGPL-3.0, server-side only, unmodified (ADR 0018)",
    "psycopg-binary": "LGPL-3.0, server-side only, unmodified (ADR 0018)",
    # Metadata says only "Dual License"; its LICENSE file puts all code under BSD-3-Clause and
    # contributions after 2017-12-01 also under Apache-2.0, both allowed. Needed by DBOS.
    "python-dateutil": "BSD-3-Clause AND Apache-2.0 per its LICENSE file",
    # Its wheel bundles PDFium with the libraries PDFium is built from; the wheel carries every
    # license text (dist-info/licenses), all permissive: BSD, Apache-2.0, MIT, FreeType, IJG,
    # libpng, libtiff, zlib, Unicode (report 16 section 5).
    "pypdfium2": "BSD-3-Clause OR Apache-2.0, bundling PDFium and its permissive build libraries",
    # Desktop app (Rust, build time and bundled).
    "target-lexicon": "Apache-2.0 WITH LLVM-exception: the exception only adds permissions",
    "webpki-root-certs": "CDLA-Permissive-2.0: permissive terms for the Mozilla root CA data",
    # Android app build tools (Expo CLI and Babel), never in the app bundle.
    "big-integer": "Unlicense (public domain dedication), used by the Expo CLI's plist parser",
    "stream-buffers": "Unlicense (public domain dedication), used by the Expo CLI",
    "caniuse-lite": "CC-BY-4.0 browser data read by Babel's preset at build time, not shipped",
}
OWN_PACKAGES = re.compile(r"^(pa-sakha(-.+)?|@pa-sakha/.+)$")
# OFL-1.1 is allowed for fonts only (founder, A-88): a package of font files and their CSS.
FONTS = re.compile(r"^@fontsource(-variable)?/.+$")


def allowed(expression: str) -> bool:
    """True if an SPDX-like expression is satisfiable using only allowed licenses."""
    expression = expression.replace("(", " ").replace(")", " ").strip()
    alternatives = re.split(r"\s+OR\s+", expression)
    return any(
        all(
            any(re.fullmatch(pattern, term.strip()) for pattern in ALLOWED)
            for term in re.split(r"\s+AND\s+", alternative)
        )
        for alternative in alternatives
    )


def python_licenses() -> dict[str, str]:
    found: dict[str, str] = {}
    for dist in distributions():
        meta = dist.metadata
        name = meta["Name"]
        expression = meta.get("License-Expression")
        if not expression:
            text = (meta.get("License") or "").strip()
            classifiers = [
                c.rsplit("::", 1)[1].strip()
                for c in meta.get_all("Classifier") or []
                if c.startswith("License ::")
            ]
            first_line = text.splitlines()[0].strip() if text else ""
            if first_line and len(first_line) <= 60:
                expression = first_line  # some packages put the full license text here
            elif classifiers:
                expression = " OR ".join(classifiers)
            else:
                expression = "UNKNOWN"
        found[name] = expression
    return found


def package_license(manifest: dict[str, object]) -> str:
    """The SPDX expression in a package.json, including the legacy `licenses` array form."""
    value = manifest.get("license")
    if isinstance(value, dict):
        value = cast(dict[str, object], value).get("type")
    if isinstance(value, str) and value:
        return value
    legacy = manifest.get("licenses")
    if isinstance(legacy, list):
        types = [
            str(cast(dict[str, object], entry).get("type"))
            for entry in cast(list[object], legacy)
            if isinstance(entry, dict)
        ]
        if types:
            return " OR ".join(types)
    return "Unknown"


def node_licenses() -> dict[str, str]:
    """Every installed npm package, read from its own package.json, so any pnpm layout works
    (the workspace is hoisted for Expo; `pnpm licenses` only reads the isolated store)."""
    found: dict[str, str] = {}
    for manifest_path in ROOT.glob("**/node_modules/**/package.json"):
        parts = manifest_path.relative_to(ROOT).parts
        if "target" in parts or ".pnpm" in parts:
            continue
        # Only a package root: node_modules/<name>/package.json or node_modules/@scope/<name>/.
        index = len(parts) - 1 - parts[::-1].index("node_modules")
        tail = parts[index + 1 : -1]
        if not (len(tail) == 1 or (len(tail) == 2 and tail[0].startswith("@"))):
            continue
        try:
            loaded: object = json.loads(manifest_path.read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        if not isinstance(loaded, dict):
            continue
        manifest = cast(dict[str, object], loaded)
        name = manifest.get("name")
        if isinstance(name, str) and name == "/".join(tail):
            found[name] = package_license(manifest)
    return found


def rust_licenses() -> dict[str, str]:
    """Every crate the desktop app builds with, for every platform (cargo metadata)."""
    manifest = "apps/desktop/src-tauri/Cargo.toml"
    output = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--manifest-path", manifest],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    packages: list[dict[str, object]] = json.loads(output)["packages"]
    # Older crates write "MIT/Apache-2.0" for "MIT OR Apache-2.0".
    return {
        str(pkg["name"]): str(pkg.get("license") or "UNKNOWN").replace("/", " OR ")
        for pkg in packages
    }


def main() -> int:
    sources = {"python": python_licenses, "node": node_licenses, "rust": rust_licenses}
    if len(sys.argv) != 2 or sys.argv[1] not in sources:
        print(__doc__)
        return 2
    licenses = sources[sys.argv[1]]()
    failures = [
        f"{name}: {license}"
        for name, license in sorted(licenses.items())
        if not OWN_PACKAGES.match(name)
        and name not in EXCEPTIONS
        and not allowed(license)
        and not (FONTS.match(name) and license == "OFL-1.1")
    ]
    for failure in failures:
        print(f"license not allowed (ADR 0014): {failure}")
    print(f"checked {len(licenses)} {sys.argv[1]} packages, {len(failures)} not allowed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
