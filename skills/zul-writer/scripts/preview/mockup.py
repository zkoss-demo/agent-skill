"""Image facts the viewport is chosen from: a mockup's layout width (--width-from) and a
PNG's height (the --full-page check). Standard library only: PNG and JPEG headers."""

import struct
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
CSS_DPI = 72          # what a 1x export records; macOS Retina screenshots record 144
INCH_PER_METRE = 0.0254


def png_size(path: Path) -> tuple[int, int] | None:
    """(width, height) from a PNG's IHDR, or None for anything that is not a PNG."""
    with open(path, "rb") as f:
        head = f.read(24)
    if not head.startswith(PNG_MAGIC):
        return None
    return struct.unpack(">II", head[16:24])


def _png_width_dpi(blob: bytes) -> tuple[int, float | None]:
    width = struct.unpack(">I", blob[16:20])[0]
    pos = 8
    while pos + 8 <= len(blob):
        length, kind = struct.unpack(">I4s", blob[pos:pos + 8])
        if kind == b"pHYs" and length >= 9:
            ppu_x, _, unit = struct.unpack(">IIB", blob[pos + 8:pos + 17])
            return width, (ppu_x * INCH_PER_METRE if unit == 1 else None)
        if kind == b"IDAT":
            break
        pos += 12 + length
    return width, None


def _exif_dpi(tiff: bytes) -> float | None:
    """XResolution from IFD0 of an EXIF block, in dots per inch (ResolutionUnit 2 = inch,
    3 = cm, default inch)."""
    try:
        order = "<" if tiff[:2] == b"II" else ">"
        ifd = struct.unpack(order + "I", tiff[4:8])[0]
        count = struct.unpack(order + "H", tiff[ifd:ifd + 2])[0]
        resolution, unit = None, 2
        for i in range(count):
            entry = tiff[ifd + 2 + 12 * i:ifd + 14 + 12 * i]
            tag, _, _, value = struct.unpack(order + "HHII", entry)
            if tag == 0x011A:
                num, den = struct.unpack(order + "II", tiff[value:value + 8])
                resolution = num / den if den else None
            elif tag == 0x0128:
                unit = struct.unpack(order + "H", entry[8:10])[0]
        if resolution is None:
            return None
        return resolution * 2.54 if unit == 3 else resolution
    except struct.error:
        return None


def _jpeg_width_dpi(blob: bytes) -> tuple[int, float | None]:
    dpi, pos = None, 2
    while pos + 4 <= len(blob) and blob[pos] == 0xFF:
        marker = blob[pos + 1]
        length = struct.unpack(">H", blob[pos + 2:pos + 4])[0]
        segment = blob[pos + 4:pos + 2 + length]
        if marker == 0xE0 and segment.startswith(b"JFIF\0") and len(segment) >= 12 and dpi is None:
            units, density = segment[7], struct.unpack(">H", segment[8:10])[0]
            dpi = density if units == 1 else density * 2.54 if units == 2 else None
        if marker == 0xE1 and segment.startswith(b"Exif\0\0"):
            dpi = _exif_dpi(segment[6:]) or dpi
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return struct.unpack(">H", segment[3:5])[0], dpi
        pos += 2 + length
    raise ValueError("no frame header found")


def mockup_width(path: Path) -> tuple[int, str]:
    """(viewport width, how it was derived) for a mockup image. A high-DPI export records
    its scale in the file (PNG pHYs, JPEG JFIF density); its pixel width is divided by that
    scale, so a 2880px Retina screenshot of a 1440px-wide layout gives 1440."""
    blob = Path(path).read_bytes()
    if blob.startswith(PNG_MAGIC):
        width, dpi = _png_width_dpi(blob)
    elif blob.startswith(b"\xff\xd8"):
        width, dpi = _jpeg_width_dpi(blob)
    else:
        raise ValueError("not a PNG or JPEG")
    scale = round(dpi / CSS_DPI) if dpi and dpi >= 1.5 * CSS_DPI else 1
    if scale > 1:
        return width // scale, (f"from {Path(path).name}: {width}px at {dpi:.0f} dpi, "
                                f"divided by {scale}")
    return width, f"from {Path(path).name}: {width}px"
