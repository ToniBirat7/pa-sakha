"""The text of a Word file that a reader would see (ADR 0025), read in a limited child
process.

A .docx is a zip of XML: a file of a few hundred kB can expand to tens of megabytes, and
walking that many paragraphs took minutes of CPU inside the API process (report 29, G8;
reproduced with a file that expands to 20 MB). So an uploaded file is read by
`read_safely`, in a child process with a CPU and a memory limit, as a fetched web page and an
uploaded picture are; one that costs more is kept without text.
"""

import io
import json
import subprocess
import sys
from collections.abc import Callable
from typing import Any

from pa_sakha_core.child_env import environment

READ_SECONDS = 10  # of CPU one file may cost; the wall clock gets a little more
READ_BYTES = 1024**3  # of address space


class Unreadable(Exception):
    """The file cost too much to read, or the reader failed on it."""


MIN_POINTS = 5  # Word text smaller than this cannot be read, as in a PDF (pdftext)
NEAR_WHITE = 0xE0  # every colour channel at or above this: white on the page


def _unseen(run: Any, paragraph: Any) -> bool:
    """A Word run nobody reads on the page: marked hidden, too small, or white with nothing
    behind it. Each setting may come from the run or from the styles it and its paragraph use."""

    def setting[T](of: Callable[[Any], T | None]) -> T | None:
        if (own := of(run.font)) is not None:
            return own
        for style in (run.style, paragraph.style):
            while style is not None:
                if (inherited := of(style.font)) is not None:
                    return inherited
                style = style.base_style
        return None

    if setting(lambda font: font.hidden):
        return True
    size = setting(lambda font: font.size)
    if size is not None and size.pt < MIN_POINTS:
        return True
    colour = setting(lambda font: font.color.rgb if font.color is not None else None)
    if colour is None or min(colour) < NEAR_WHITE:
        return False
    # White text shows on a highlight or a shaded paragraph or table cell.
    shaded = "./w:rPr/w:shd | ./w:rPr/w:highlight | ancestor::w:p/w:pPr/w:shd"
    return not run.element.xpath(shaded + " | ancestor::w:tc/w:tcPr/w:shd")


def read(data: bytes) -> tuple[str, int]:
    """A Word file's text, paragraphs and table cells in reading order, without the runs
    nobody sees, and how many characters were left out. In this process: use `read_safely`
    for anything uploaded."""
    from docx import Document
    from docx.table import Table
    from docx.text.run import Run

    lines, hidden, seen = list[str](), 0, set[int]()

    def walk(holder: Any) -> None:
        nonlocal hidden
        for block in holder.iter_inner_content():
            if isinstance(block, Table):
                for row in block.rows:
                    for cell in row.cells:
                        if id(cell._tc) not in seen:  # pyright: ignore[reportPrivateUsage]
                            seen.add(id(cell._tc))  # pyright: ignore[reportPrivateUsage]
                            walk(cell)  # a merged cell comes once per column it spans
                continue
            kept = list[str]()
            for part in block.iter_inner_content():
                for run in [part] if isinstance(part, Run) else part.runs:
                    if _unseen(run, block):
                        hidden += sum(not ch.isspace() for ch in run.text)
                    else:
                        kept.append(run.text)
            lines.append("".join(kept))

    walk(Document(io.BytesIO(data)))
    return "\n".join(lines), hidden


def read_safely(data: bytes, seconds: int = READ_SECONDS) -> tuple[str, int]:
    """`read` in a child process that may use `seconds` of CPU and `READ_BYTES` of memory.
    Raises Unreadable when the file costs more or the reader fails."""
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pa_sakha_core.wordtext", str(seconds)],
            input=data,
            capture_output=True,
            timeout=seconds + 5,
            check=False,
            env=environment(),
        )
    except subprocess.TimeoutExpired:
        raise Unreadable("the file took too long to read") from None
    if done.returncode != 0:
        raise Unreadable("the file could not be read")
    text, hidden = json.loads(done.stdout)
    return str(text), int(hidden)


def _main() -> None:
    import resource

    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else READ_SECONDS
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    resource.setrlimit(resource.RLIMIT_AS, (READ_BYTES, READ_BYTES))
    sys.stdout.write(json.dumps(read(sys.stdin.buffer.read())))


if __name__ == "__main__":
    _main()
