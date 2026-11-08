"""What a child process that reads someone else's file is given (a Word file, a PDF, a web
page, a picture): the variables Python and the decoders need and nothing else, so a reader a
hostile file took over finds no provider key, database address or secret of the API's."""

import os

KEPT = ("PATH", "PYTHONPATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR")


def environment() -> dict[str, str]:
    return {name: value for name, value in os.environ.items() if name in KEPT}
