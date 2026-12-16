#!/usr/bin/env python3
"""
Contract checks for preview-zul.py --width-from (skills/zul-writer/scripts/preview/mockup.py).

SKILL.md used to tell the agent to "match the mockup's layout width, and halve a high-DPI
export". The script now reads both numbers out of the image header. These checks pin the
three places a scale can be recorded (PNG pHYs, JPEG JFIF density, JPEG EXIF XResolution)
and the 1x case where nothing is divided.

Standard library only, no browser, no network. Run with:
    python3 test/run-mockup-tests.py
"""

import struct
import sys
import tempfile
import zlib
from pathlib import Path

from _harness import run_checks

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "skills" / "zul-writer" / "scripts"))
from preview.mockup import mockup_width, png_size  # noqa: E402


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(width, height, dpi=None):
    blob = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
    if dpi:
        ppm = round(dpi / 0.0254)
        blob += chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
    return blob + chunk(b"IDAT", zlib.compress(b"\0" * (width + 1))) + chunk(b"IEND", b"")


def jpeg(width, jfif_units=0, jfif_density=1, exif_dpi=None):
    blob = b"\xff\xd8"
    app0 = b"JFIF\0\x01\x01" + bytes([jfif_units]) + struct.pack(">HH", jfif_density, jfif_density) + b"\0\0"
    blob += b"\xff\xe0" + struct.pack(">H", len(app0) + 2) + app0
    if exif_dpi:
        # Big-endian TIFF: header, IFD0 at 8 with XResolution (RATIONAL at 38, after the 30-byte IFD) and unit inch.
        ifd = struct.pack(">H", 2)
        ifd += struct.pack(">HHII", 0x011A, 5, 1, 38)
        ifd += struct.pack(">HHI", 0x0128, 3, 1) + struct.pack(">HH", 2, 0)
        tiff = b"MM\0*" + struct.pack(">I", 8) + ifd + struct.pack(">I", 0) + struct.pack(">II", exif_dpi, 1)
        app1 = b"Exif\0\0" + tiff
        blob += b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1
    sof = b"\x08" + struct.pack(">HH", 10, width) + b"\x01\x01\x11\x00"
    return blob + b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof + b"\xff\xd9"


def width_of(blob, suffix):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"mock{suffix}"
        path.write_bytes(blob)
        return mockup_width(path)


def check_a_1x_png_is_taken_as_is():
    width, note = width_of(png(1600, 10), ".png")
    assert width == 1600 and "divided" not in note, (width, note)


def check_a_retina_png_is_divided_by_its_scale():
    width, note = width_of(png(2880, 10, dpi=144), ".png")
    assert width == 1440 and "144 dpi, divided by 2" in note, (width, note)


def check_a_jfif_density_in_inches_is_read():
    width, _ = width_of(jpeg(2880, jfif_units=1, jfif_density=144), ".jpg")
    assert width == 1440, width


def check_exif_resolution_wins_over_a_unitless_jfif():
    """What macOS sips writes: JFIF units 0 (aspect ratio only), the real DPI in EXIF."""
    width, _ = width_of(jpeg(2880, jfif_units=0, jfif_density=144, exif_dpi=144), ".jpg")
    assert width == 1440, width
    width, _ = width_of(jpeg(1280, exif_dpi=72), ".jpg")
    assert width == 1280, width


def check_not_an_image_is_refused():
    try:
        width_of(b"GIF89a....", ".gif")
    except ValueError as failure:
        assert "PNG or JPEG" in str(failure), failure
    else:
        raise AssertionError("a GIF was accepted")


def check_png_size_reads_the_header():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "a.png"
        path.write_bytes(png(1280, 900))
        assert png_size(path) == (1280, 900), png_size(path)
        path.write_bytes(b"not a png at all, just text")
        assert png_size(path) is None


CHECKS = [
    ("1x PNG as is                ", check_a_1x_png_is_taken_as_is),
    ("Retina PNG divided          ", check_a_retina_png_is_divided_by_its_scale),
    ("JFIF dpi read               ", check_a_jfif_density_in_inches_is_read),
    ("EXIF beats unitless JFIF    ", check_exif_resolution_wins_over_a_unitless_jfif),
    ("non-image refused           ", check_not_an_image_is_refused),
    ("png_size header             ", check_png_size_reads_the_header),
]


if __name__ == "__main__":
    sys.exit(run_checks(CHECKS))
