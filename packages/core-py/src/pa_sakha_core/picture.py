"""The cleaned copy of an uploaded image: the only copy that is kept (A-48, report 26
section 4.3).

An uploaded picture is hostile bytes for a C decoder, and it carries more than it shows:
where and when it was taken, the device, an embedded thumbnail, text chunks, whatever was
appended after the image. None of that is kept. What is kept is a new file made from the
pixels alone:

- the type is decided from the bytes, never from what the upload says: JPEG, PNG or WebP,
  and nothing else (no SVG, which is a document with scripts; no HEIC on the server);
- a picture with more pixels than `MAX_PIXELS` is refused before it is decoded;
- the first frame only, turned the way its orientation tag says, transparency flattened
  onto white, plain RGB;
- scaled down once, with one fixed filter, so that its long side is at most `LONG_SIDE`;
  never scaled up;
- written again as JPEG from the pixels.

The copy is what a model reads, what is stored and what the person is shown, so text that
only appears when a picture is scaled down is ordinary visible text here (report 26 on the
Trail of Bits finding).

Decoding runs in a child process with CPU and memory limits (`clean_safely`), as a fetched
web page is read: the API process never imports the image library.
"""

import io
import subprocess
import sys

from pa_sakha_core.child_env import environment

JPEG, PNG, WEBP = "image/jpeg", "image/png", "image/webp"
ACCEPTED = (JPEG, PNG, WEBP)
CLEANED = JPEG  # what every cleaned copy is
MAX_PIXELS = 50_000_000  # a 50 megapixel photo; refused above, before decoding
LONG_SIDE = 2048  # of the kept copy, in pixels (not yet measured against the readers, S16)
QUALITY = 90
CLEAN_SECONDS = 10  # of CPU one picture may cost; the wall clock gets a little more
CLEAN_BYTES = 1024**3  # of address space
REFUSED = 3  # the child's exit code when it refused the picture and says why


class PictureError(ValueError):
    """The upload is not a picture that can be kept; the message is for the person."""


def kind(data: bytes) -> str | None:
    """The image type the bytes themselves say they are, when it is one that is accepted."""
    if data[:3] == b"\xff\xd8\xff":
        return JPEG
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return PNG
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return WEBP
    return None


def clean(data: bytes) -> bytes:
    """The cleaned copy, in this process. Use `clean_safely` for anything uploaded."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    mime = kind(data)
    if mime is None:
        raise PictureError("Only JPEG, PNG and WebP pictures can be added.")
    Image.MAX_IMAGE_PIXELS = None  # the limit is checked here, on the header, as an error
    try:
        # Only the decoder the bytes name: a file is never read as some other format.
        picture = Image.open(io.BytesIO(data), formats=[mime.removeprefix("image/")])
        if picture.width * picture.height > MAX_PIXELS:
            raise PictureError("That picture is too large. Send a smaller one.")
        picture.draft("RGB", (LONG_SIDE, LONG_SIDE))  # a JPEG is decoded near its kept size
        picture.seek(0)
        picture = ImageOps.exif_transpose(picture)
        if picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info:
            picture = picture.convert("RGBA")
            white = Image.new("RGBA", picture.size, "white")
            picture = Image.alpha_composite(white, picture)
        picture = picture.convert("RGB")
        picture.thumbnail((LONG_SIDE, LONG_SIDE), Image.Resampling.LANCZOS)
        # A new image from the pixels: nothing the old one carried beside them comes along.
        fresh = Image.frombytes("RGB", picture.size, picture.tobytes())
        out = io.BytesIO()
        fresh.save(out, "JPEG", quality=QUALITY, subsampling=0, optimize=True)
    except PictureError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError) as exc:
        raise PictureError("That picture could not be read.") from exc
    return out.getvalue()


def clean_safely(data: bytes, seconds: int = CLEAN_SECONDS) -> bytes:
    """`clean` in a child process that may use `seconds` of CPU and `CLEAN_BYTES` of memory.
    Raises PictureError when the picture is refused, costs more, or breaks the decoder."""
    if kind(data) is None:
        raise PictureError("Only JPEG, PNG and WebP pictures can be added.")
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pa_sakha_core.picture", str(seconds)],
            input=data,
            capture_output=True,
            timeout=seconds + 5,
            check=False,
            env=environment(),
        )
    except subprocess.TimeoutExpired:
        raise PictureError("That picture took too long to read.") from None
    if done.returncode == REFUSED:
        raise PictureError(done.stderr.decode("utf-8", errors="replace").strip())
    if done.returncode != 0 or kind(done.stdout) != CLEANED:
        raise PictureError("That picture could not be read.")
    return done.stdout


def _main() -> None:
    import resource

    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else CLEAN_SECONDS
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    resource.setrlimit(resource.RLIMIT_AS, (CLEAN_BYTES, CLEAN_BYTES))
    try:
        cleaned = clean(sys.stdin.buffer.read())
    except PictureError as exc:
        sys.stderr.write(str(exc))
        sys.exit(REFUSED)
    sys.stdout.buffer.write(cleaned)


if __name__ == "__main__":
    _main()
