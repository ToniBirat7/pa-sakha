"""Local embeddings for a question in other words than its facts' (ADR 0036, report 46).

One small model in the process: the int8 AVX2 ONNX file of Granite R2 97M, run by onnxruntime
on the CPU with two threads, and `tiktoken` built from the model's own vocabulary as its
tokenizer (the same ids as `tokenizer.json` in a quarter of the memory). Each text is cut at
`MAX_TOKENS`, its first token's state taken (CLS pooling), made unit length and kept as
`DIMS` int8 values. Nothing is sent anywhere, and no PyTorch, `tokenizers` or Hugging Face
library is loaded.

Facts are embedded off the request path, on the memory queue (`retrieve.embed_facts`), and
their vectors are sealed in the person's index segment beside their tokens; a question is
embedded in its turn. The model is found in the directory the `embedding_dir` setting names,
or else in `DEFAULT_DIR`, where `fetch` puts it (A-95); without both files there at their
pinned checksums no embedder is installed, and retrieval is lexical alone, exactly as before.
The model loads on first use (about a second), so a process that never asks pays nothing.

`python -m pa_sakha_core.memory.embed fetch [--dir DIR]` downloads the two files at the
pinned revision over HTTPS and keeps them only when each one's sha256 is the pinned one.
"""

import argparse
import asyncio
import ctypes
import hashlib
import importlib
import inspect
import logging
import marshal
import subprocess
import sys
import threading
import time
import zlib
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol
from uuid import uuid7

from pa_sakha_core.memory.gate import SELF
from pa_sakha_core.memory.text import normalize

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

log = logging.getLogger(__name__)

REPO = "ibm-granite/granite-embedding-97m-multilingual-r2"
REVISION = "835ad14087e140460703cf0fae09f97d469d65c2"
# Each file the model needs, where it is in the repository, and its sha256 at REVISION.
FILES = {
    "tokenizer.json": (
        "tokenizer.json",
        "4f2842d568e2724370aec203652a42ac783c7937f8347a1a2cc7506d71f1582f",
    ),
    "model_quint8_avx2.onnx": (
        "onnx/model_quint8_avx2.onnx",
        "a6022dd8220ea6f6595562a1328ee216f4a94faa55362f2f4747c80f1e78772e",
    ),
}
DEFAULT_DIR = Path.home() / ".local" / "share" / "pa-sakha" / "models" / REPO.split("/")[1]
DIMS = 384
MAX_TOKENS = 64  # with the two marks below, as report 46 measured
THREADS = 2
# Facts at a time when indexing: as fast as 64 a batch, and the session's arena grows by
# 8 MB for it instead of 33 (measured 2026-11-04).
BATCH = 16
# The tokenizer's template puts these around every text; padding is its end-of-text token.
START, END, PAD = 179934, 179938, 179935
ZERO = bytes(DIMS)  # a position with no vector yet


class Embedder(Protocol):
    @property
    def name(self) -> str:
        """The model a vector came from; a vector made by another is never compared."""
        ...

    def embed(self, texts: Sequence[str], *, query: bool = False) -> bytes:
        """`DIMS` int8 values for each text, one after the other; `query` when the text is a
        question rather than a fact. Blocking: called in a worker thread."""
        ...


def fact_text(subject: str, predicate: str, value: str) -> str:
    """A fact as it is embedded, as report 46 measured it: the person's own in the first
    person ("I morning routine walks in Jawalakhel at 6"), anyone else's under their name."""
    return f"{'I' if subject == SELF else subject} {predicate} {value}"


def _fingerprint() -> str:
    """This module's code: a vector made by other code (another cut, pooling or wording of a
    fact) is made again, never compared; where the source cannot be read, none is kept."""
    try:
        return hashlib.sha256(inspect.getsource(sys.modules[__name__]).encode()).hexdigest()[:12]
    except OSError:
        return f"unreadable {uuid7()}"


FINGERPRINT = _fingerprint()


def made_by(embedder: Embedder) -> str:
    """What a segment records as the maker of its vectors."""
    return f"{embedder.name} {FINGERPRINT}"


def quantise(vectors: NDArray[np.float32]) -> bytes:
    """Rows made unit length, then each scaled so its largest value is 127, as int8; cosine
    is read from the int8 values themselves (`retrieve.Near`), so the scale is not kept."""
    import numpy as np

    unit = vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)
    top = np.maximum(np.abs(unit).max(axis=1, keepdims=True), 1e-9)
    return np.rint(unit * (127 / top)).astype(np.int8).tobytes()


# Run in a child process: the vocabulary of tokenizer.json as `tiktoken` takes it (each token's
# bytes ranked by its id; a byte-level vocabulary writes a byte that is not printable as a
# character from 256 on, in byte order, GPT-2's table) and the split pattern, marshalled. Parsed
# here, the 25 MB of JSON left about 20 MB of the process's memory in use for good.
_VOCABULARY = """
import json, marshal, sys
with open(sys.argv[1], "rb") as fh:
    spec = json.load(fh)
shown = {*range(33, 127), *range(161, 173), *range(174, 256)}
others = iter(range(256, 512))
byte = {chr(b if b in shown else next(others)): b for b in range(256)}
ranks = {bytes(byte[c] for c in token): i for token, i in spec["model"]["vocab"].items()}
pattern = spec["pre_tokenizer"]["pretokenizers"][0]["pattern"]["Regex"]
sys.stdout.buffer.write(marshal.dumps((pattern, ranks)))
"""


def _give_back() -> None:
    """Hand the heap that loading freed back to the system: glibc keeps it otherwise, about
    26 MB of the copies onnxruntime makes while it reads the model (measured 2026-11-04)."""
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except OSError, AttributeError:  # not glibc: nothing to give back this way
        pass


class Granite:
    """Granite R2 97M from `directory`, loaded on first use."""

    name = f"granite-embedding-97m-multilingual-r2@{REVISION[:12]} int8-avx2 cls {MAX_TOKENS}"

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._lock = threading.Lock()
        self._loaded: tuple[Any, Any] | None = None  # the tokenizer and the session

    def _load(self) -> tuple[Any, Any]:
        with self._lock:
            if self._loaded is None:
                import tiktoken

                ort: Any = importlib.import_module("onnxruntime")  # no type stubs

                read = subprocess.run(
                    [sys.executable, "-I", "-c", _VOCABULARY, self._directory / "tokenizer.json"],
                    capture_output=True, check=True, timeout=120,
                )  # fmt: skip
                pattern, ranks = marshal.loads(read.stdout)
                del read
                encoding = tiktoken.Encoding(
                    "granite-r2", pat_str=pattern, mergeable_ranks=ranks, special_tokens={}
                )
                del ranks
                options = ort.SessionOptions()
                options.intra_op_num_threads = THREADS
                options.inter_op_num_threads = 1
                session = ort.InferenceSession(
                    str(self._directory / "model_quint8_avx2.onnx"),
                    options,
                    providers=["CPUExecutionProvider"],
                )
                self._loaded = (encoding, session)
                _give_back()
            return self._loaded

    def ids(self, text: str) -> list[int]:
        """The token ids the model reads for `text`, its marks included."""
        encoding, _ = self._load()
        return [START, *encoding.encode_ordinary(text)[: MAX_TOKENS - 2], END]

    def embed(self, texts: Sequence[str], *, query: bool = False) -> bytes:
        import numpy as np

        del query  # Granite embeds a question as it does a fact
        _, session = self._load()
        rows = [self.ids(t) for t in texts]
        width = max(len(r) for r in rows)
        ids = np.full((len(rows), width), PAD, dtype=np.int64)
        mask = np.zeros((len(rows), width), dtype=np.int64)
        for n, row in enumerate(rows):
            ids[n, : len(row)] = row
            mask[n, : len(row)] = 1
        states = session.run(None, {"input_ids": ids, "attention_mask": mask})[0]
        return quantise(np.asarray(states[:, 0], dtype=np.float32))


class FakeEmbedder:
    """For tests and the e2e server: no files and the same vector for the same words. Each
    word (as `text.normalize` leaves it, or the word `alike` gives for it) adds to one place
    its checksum picks, so texts are near when they share words, and a test says which other
    words count as the same."""

    name = "fake"

    def __init__(self, alike: Mapping[str, str] | None = None) -> None:
        self._alike = dict(alike or {})

    def embed(self, texts: Sequence[str], *, query: bool = False) -> bytes:
        import numpy as np

        del query
        vectors = np.zeros((len(texts), DIMS), dtype=np.float32)
        for n, said in enumerate(texts):
            for word in normalize(said).split():
                word = self._alike.get(word, word)
                vectors[n, zlib.crc32(word.encode()) % DIMS] += 1.0
            vectors[n, DIMS - 1] += 0.01  # never all zero, which means "no vector yet"
        return quantise(vectors)


_granite: dict[Path, Granite] = {}  # one model a directory in a process, however often found


def found(directory: Path | None) -> Granite | None:
    """The model in `directory` when both files are there at their pinned checksums."""
    if directory is None:
        return None
    for name, (_, sha256) in FILES.items():
        path = directory / name
        if not path.is_file():
            log.warning("no embedding model: a file is missing; run the fetch command")
            return None
        if _sha256(path) != sha256:
            log.warning("no embedding model: a file is not the pinned one")
            return None
    return _granite.setdefault(directory, Granite(directory))


# Gemini's free embedding model (A-101). On the recall benchmark, among 2,000 other people's
# facts, it found 7 of 10 questions in other words where Granite found 6, with each fact a
# RETRIEVAL_DOCUMENT and each question a RETRIEVAL_QUERY (report 50 section 8, 2026-11-05).
# `gemini-embedding-2` answers a list of texts with one vector unless each is its own Content.
GEMINI = "gemini-embedding-001"
GEMINI_TRIES = 3  # keys tried for one batch, not counting keys refused for the day
GEMINI_TIMEOUT_MS = 10_000


class Gemini:
    """Gemini's embedding model on the free keys, each request on the next key not resting."""

    def __init__(self, keys: Sequence[str], model: str = GEMINI) -> None:
        if not keys:
            raise ValueError("Gemini's embedder needs a key")
        self.name = f"{model} {DIMS}"
        self._model = model
        self._keys = list(keys)
        self._clients: dict[int, Any] = {}
        self._resting = [0.0] * len(self._keys)
        self._next = 0
        self._lock = threading.Lock()

    def _order(self) -> list[int]:
        with self._lock:
            size = len(self._keys)
            start, self._next = self._next, (self._next + 1) % size
        now = time.monotonic()
        return [k for k in ((start + i) % size for i in range(size)) if self._resting[k] <= now]

    def _client(self, key: int) -> Any:
        from google import genai
        from google.genai import types

        with self._lock:
            if key not in self._clients:
                self._clients[key] = genai.Client(
                    api_key=self._keys[key],
                    http_options=types.HttpOptions(
                        timeout=GEMINI_TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)
                    ),
                )
            return self._clients[key]

    def embed(self, texts: Sequence[str], *, query: bool = False) -> bytes:
        import numpy as np
        from google.genai import types

        from pa_sakha_core.llm.keys import DAY, MINUTE, until_gemini_day_turns

        config = types.EmbedContentConfig(
            output_dimensionality=DIMS,
            task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT",
        )
        contents = [types.Content(parts=[types.Part(text=t)]) for t in texts]
        last: Exception | None = None
        tried = 0
        for key in self._order():
            if tried == GEMINI_TRIES:
                break
            try:
                got = self._client(key).models.embed_content(
                    model=self._model, contents=contents, config=config
                )
            except Exception as exc:  # the type and code only: an error's text can hold a fact
                last = exc
                code = getattr(exc, "code", None)
                if code in (401, 402, 403, 404) or (code == 400 and "API_KEY_INVALID" in str(exc)):
                    self._resting[key] = time.monotonic() + DAY  # the key may not, for the day
                    continue
                if code == 429:
                    wait = until_gemini_day_turns() if "PerDay" in str(exc) else MINUTE
                    self._resting[key] = time.monotonic() + wait
                tried += 1
                continue
            embeddings: list[Any] = list(got.embeddings or [])
            values: list[list[float]] = [list(e.values or []) for e in embeddings]
            if len(values) != len(texts) or any(not v for v in values):
                raise ValueError("Gemini answered with a vector missing")
            return quantise(np.asarray(values, dtype=np.float32))
        raise last or RuntimeError("every Gemini key rests")


def from_settings(settings: Any) -> Embedder | None:
    """The embedder the settings name (A-101): Gemini's on the Google keys, else the local
    model when its files are there, else none and retrieval is lexical alone."""
    if settings.embedding_model == "gemini":
        from pa_sakha_core.llm.router import api_keys

        if keys := api_keys(settings, "google"):
            return Gemini(keys)
    return found(settings.embedding_dir or DEFAULT_DIR)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


_installed: Embedder | None = None


def use(embedder: Embedder | None) -> Embedder | None:
    """Install the process's embedder (None: none); returns the one it replaces."""
    global _installed
    before, _installed = _installed, embedder
    return before


def current() -> Embedder | None:
    return _installed


# Indexing runs one batch at a time on a thread of its own, so a model change re-embedding
# someone's facts takes at most `THREADS` cores and never the event loop.
_indexing = ThreadPoolExecutor(1, thread_name_prefix="embed")


async def warm(embedder: Embedder) -> None:
    """Load the model off the event loop, so the first question does not; a failure here
    only means that question tries again."""
    try:
        await asyncio.to_thread(embedder.embed, ["warm"])
    except Exception as exc:
        log.warning("the embedding model did not load: %s", type(exc).__name__)


async def question(embedder: Embedder, text: str) -> bytes:
    """The vector of one question, off the event loop (the model loads on first use)."""
    return await asyncio.to_thread(lambda: embedder.embed([text], query=True))


async def facts(embedder: Embedder, texts: Sequence[str]) -> bytes:
    """The vectors of many facts, `BATCH` at a time on the indexing thread."""
    loop = asyncio.get_running_loop()
    done: list[bytes] = []
    for start in range(0, len(texts), BATCH):
        batch = list(texts[start : start + BATCH])
        done.append(await loop.run_in_executor(_indexing, embedder.embed, batch))
    return b"".join(done)


def fetch(directory: Path) -> None:
    """Download each file at `REVISION` into `directory`, kept only at its pinned sha256."""
    import httpx2

    directory.mkdir(parents=True, exist_ok=True)
    for name, (path, sha256) in FILES.items():
        target = directory / name
        if target.is_file() and _sha256(target) == sha256:
            print(f"{name}: already here")
            continue
        url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{path}"
        partial = target.with_name(f"{name}.part")
        digest = hashlib.sha256()
        with (
            httpx2.stream("GET", url, follow_redirects=True, timeout=60.0) as response,
            partial.open("wb") as fh,
        ):
            response.raise_for_status()
            if response.url.scheme != "https":
                raise SystemExit(f"{name}: redirected away from HTTPS")
            for chunk in response.iter_bytes(1 << 20):
                digest.update(chunk)
                fh.write(chunk)
        if digest.hexdigest() != sha256:
            partial.unlink()
            raise SystemExit(f"{name}: sha256 {digest.hexdigest()} is not the pinned {sha256}")
        partial.replace(target)
        print(f"{name}: fetched and checked")


def main() -> None:
    from pa_sakha_core.settings import Settings

    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.memory.embed")
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("fetch", help="download the model at its pinned revision")
    get.add_argument("--dir", type=Path, help="where to keep it (default: the setting, or "
                     f"{DEFAULT_DIR})")  # fmt: skip
    args = parser.parse_args()
    directory = args.dir or Settings().embedding_dir or DEFAULT_DIR
    fetch(directory)
    print(f"the model is in {directory}; the API uses it from there")


if __name__ == "__main__":
    main()
