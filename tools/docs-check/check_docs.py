"""Docs gate: no em or en dashes anywhere, and every relative Markdown link resolves.

Run from anywhere: `python3 tools/docs-check/check_docs.py`. Uses only the standard library.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHES = re.compile(r"[\u2013\u2014]")
# [text](target) and [label]: target; images too. Code spans and fences are stripped first.
LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)|^\s*\[[^\]]+\]:\s*(\S+)", re.M)
FENCE = re.compile(r"^(```|~~~).*?^\1", re.M | re.S)
CODE = re.compile(r"`[^`\n]*`")


def tracked(*patterns: str) -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", *patterns],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return [ROOT / p for p in out.split("\0") if p and (ROOT / p).is_file()]


def dash_errors() -> list[str]:
    errors: list[str] = []
    for path in tracked(":!*.lock", ":!*.png", ":!*.ico", ":!*.icns"):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if DASHES.search(line):
                errors.append(f"{path.relative_to(ROOT)}:{n}: em or en dash")
    return errors


def link_errors() -> list[str]:
    errors: list[str] = []
    for path in tracked("*.md"):
        text = CODE.sub("", FENCE.sub("", path.read_text(encoding="utf-8")))
        for match in LINK.finditer(text):
            target = match.group(1) or match.group(2)
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                continue
            file = target.split("#", 1)[0].split("?", 1)[0]
            resolved = (ROOT / file.lstrip("/")) if file.startswith("/") else path.parent / file
            if not resolved.exists():
                errors.append(f"{path.relative_to(ROOT)}: broken link {target}")
    return errors


def main() -> int:
    errors = dash_errors() + link_errors()
    for error in errors:
        print(error)
    if errors:
        print(f"{len(errors)} docs problems. Use a plain hyphen, and fix or drop the links.")
        return 1
    print("docs: no dashes, all relative links resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
