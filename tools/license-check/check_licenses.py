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
]
# Package name -> reason. Every entry needs a reason a reviewer can check.
EXCEPTIONS: dict[str, str] = {
    "psycopg": "LGPL-3.0, server-side only, unmodified (ADR 0018)",
    "psycopg-binary": "LGPL-3.0, server-side only, unmodified (ADR 0018)",
    # Metadata says only "Dual License"; its LICENSE file puts all code under BSD-3-Clause and
    # contributions after 2017-12-01 also under Apache-2.0, both allowed. Needed by DBOS.
    "python-dateutil": "BSD-3-Clause AND Apache-2.0 per its LICENSE file",
    # Desktop app (Rust, build time and bundled).
    "target-lexicon": "Apache-2.0 WITH LLVM-exception: the exception only adds permissions",
    "webpki-root-certs": "CDLA-Permissive-2.0: permissive terms for the Mozilla root CA data",
}
OWN_PACKAGES = re.compile(r"^(pa-sakha(-.+)?|@pa-sakha/.+)$")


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


def node_licenses() -> dict[str, str]:
    output = subprocess.run(
        ["pnpm", "licenses", "list", "--json"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    listing: dict[str, list[dict[str, object]]] = json.loads(output)
    return {str(pkg["name"]): license for license, pkgs in listing.items() for pkg in pkgs}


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
        if not OWN_PACKAGES.match(name) and name not in EXCEPTIONS and not allowed(license)
    ]
    for failure in failures:
        print(f"license not allowed (ADR 0014): {failure}")
    print(f"checked {len(licenses)} {sys.argv[1]} packages, {len(failures)} not allowed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
