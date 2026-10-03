"""The cleaned copy of an uploaded image (A-48, report 26 section 4.3)."""

import io
import subprocess
import sys

import pytest
from PIL import Image, PngImagePlugin

from pa_sakha_core.picture import (
    JPEG,
    LONG_SIDE,
    MAX_PIXELS,
    PNG,
    WEBP,
    PictureError,
    clean,
    clean_safely,
    kind,
)

SECRET = b"27.7172N 85.3240E taken at home"
RED, BLUE = (220, 30, 30), (30, 30, 220)


def _bytes(picture: Image.Image, form: str, **options: object) -> bytes:
    out = io.BytesIO()
    picture.save(out, form, **options)
    return out.getvalue()


def _photo(width: int = 400, height: int = 200) -> Image.Image:
    """Red, with the left half of the top quarter blue: which way up it is can be seen."""
    picture = Image.new("RGB", (width, height), RED)
    picture.paste(BLUE, (0, 0, width // 2, height // 4))
    return picture


def _opened(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def _near(pixel: object, colour: tuple[int, int, int]) -> bool:
    assert isinstance(pixel, tuple)
    return all(abs(int(a) - b) < 40 for a, b in zip(pixel[:3], colour, strict=True))  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]


def test_the_type_is_what_the_bytes_say() -> None:
    assert kind(_bytes(_photo(), "JPEG")) == JPEG
    assert kind(_bytes(_photo(), "PNG")) == PNG
    assert kind(_bytes(_photo(), "WEBP")) == WEBP
    for other in (_bytes(_photo(), "GIF"), _bytes(_photo(), "BMP"), b"<svg></svg>", b""):
        assert kind(other) is None
        with pytest.raises(PictureError, match="JPEG, PNG and WebP"):
            clean(other)
    # A PNG's first bytes on something else: only the PNG decoder is tried, and it refuses.
    with pytest.raises(PictureError, match="could not be read"):
        clean(b"\x89PNG\r\n\x1a\n" + _bytes(_photo(), "GIF"))


def test_nothing_but_the_pixels_is_kept() -> None:
    exif = Image.Exif()
    exif[0x010F] = SECRET.decode()  # the camera's maker
    exif[0x0132] = "2026:10:04 07:00:00"
    photo = _bytes(_photo(), "JPEG", exif=exif, comment=SECRET, icc_profile=SECRET * 8)
    assert SECRET in photo and b"2026:10:04" in photo
    cleaned = clean(photo + b"appended after the picture: " + SECRET)
    assert kind(cleaned) == JPEG and SECRET not in cleaned and b"2026:10:04" not in cleaned
    assert b"appended" not in cleaned and b"Exif" not in cleaned and b"ICC_PROFILE" not in cleaned
    kept = _opened(cleaned)
    assert kept.size == (400, 200) and not kept.getexif() and "icc_profile" not in kept.info

    notes = PngImagePlugin.PngInfo()
    notes.add_text("Comment", SECRET.decode())
    notes.add_itxt("XML:com.adobe.xmp", f"<x>{SECRET.decode()}</x>")
    screenshot = _bytes(_photo(), "PNG", pnginfo=notes)
    assert SECRET in screenshot and SECRET not in clean(screenshot)


def test_a_picture_is_turned_the_way_its_tag_says() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # the camera was held on its side: turn a quarter clockwise to show it
    kept = _opened(clean(_bytes(_photo(), "JPEG", exif=exif, quality=95)))
    assert kept.size == (200, 400)
    assert _near(kept.getpixel((190, 10)), BLUE) and _near(kept.getpixel((10, 10)), RED)
    assert _near(kept.getpixel((190, 390)), RED)


def test_transparency_becomes_white_and_only_the_first_frame_is_kept() -> None:
    clear = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    clear.paste((30, 30, 220, 255), (0, 0, 20, 40))
    kept = _opened(clean(_bytes(clear, "PNG")))
    assert _near(kept.getpixel((5, 20)), BLUE) and _near(kept.getpixel((35, 20)), (255, 255, 255))

    first, second = Image.new("RGB", (40, 40), RED), Image.new("RGB", (40, 40), BLUE)
    moving = _bytes(first, "WEBP", save_all=True, append_images=[second], lossless=True)
    assert getattr(_opened(moving), "n_frames", 1) == 2
    kept = _opened(clean(moving))
    assert getattr(kept, "n_frames", 1) == 1 and _near(kept.getpixel((20, 20)), RED)


def test_a_large_picture_is_scaled_down_once_and_a_small_one_is_left() -> None:
    kept = _opened(clean(_bytes(_photo(6000, 3000), "JPEG")))
    assert kept.size == (LONG_SIDE, LONG_SIDE // 2)
    assert _near(kept.getpixel((10, 10)), BLUE) and _near(kept.getpixel((2000, 10)), RED)
    assert _opened(clean(_bytes(_photo(1000, 4000), "PNG"))).size == (LONG_SIDE // 4, LONG_SIDE)
    assert _opened(clean(_bytes(_photo(300, 100), "PNG"))).size == (300, 100)


def test_too_many_pixels_are_refused_before_they_are_decoded() -> None:
    side = int(MAX_PIXELS**0.5) + 100
    bomb = _bytes(Image.new("L", (side, side), 0), "PNG", compress_level=9)
    assert len(bomb) < 200_000  # small on the wire, and over 50 megapixels when opened
    with pytest.raises(PictureError, match="too large"):
        clean(bomb)
    with pytest.raises(PictureError, match="too large"):
        clean_safely(bomb)


def test_the_child_process_cleans_refuses_and_survives_a_broken_file() -> None:
    cleaned = clean_safely(_bytes(_photo(), "PNG"))
    assert kind(cleaned) == JPEG and _opened(cleaned).size == (400, 200)
    with pytest.raises(PictureError, match="JPEG, PNG and WebP"):
        clean_safely(b"%PDF-1.7 not a picture")
    with pytest.raises(PictureError, match="could not be read"):
        clean_safely(_bytes(_photo(), "JPEG")[:200])


def test_the_api_process_never_loads_the_image_library() -> None:
    code = "import sys, pa_sakha_core.picture, pa_sakha_core.documents; print('PIL' in sys.modules)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "False"
