"""Shared by every layer: the bundled-schema location, the ZK namespace, the lxml
bootstrap and the major-version parser.

Importing this module is what makes sure lxml is available: ensure_lxml() runs here,
once, before any layer that needs lxml is called."""

import re
import subprocess
import sys
from pathlib import Path


def ensure_lxml() -> bool:
    """
    Ensure lxml is available, installing it automatically if needed.
    Prefers `uv pip install` (fast, isolated); falls back to `pip install`.

    Returns True if lxml is available after the attempt, False otherwise.
    """
    try:
        import lxml  # noqa: F401
        return True
    except ImportError:
        pass

    print("  [dependency] lxml not found — attempting auto-install...")

    # Prefer uv (user's preferred Python env manager)
    try:
        result = subprocess.run(
            ["uv", "pip", "install", "lxml"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            print("  [dependency] lxml installed via uv ✓")
            return True
        print(f"  [dependency] uv install failed: {result.stderr.strip()}")
    except FileNotFoundError:
        pass  # uv not found, try pip

    # Fallback: pip
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "lxml"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            print("  [dependency] lxml installed via pip ✓")
            return True
        print(f"  [dependency] pip install failed: {result.stderr.strip()}")
    except Exception as e:
        print(f"  [dependency] Could not install lxml: {e}")

    return False


# Ensure lxml is available before any validation layers that need it
_LXML_AVAILABLE = ensure_lxml()


ASSETS_DIR = Path(__file__).parent.parent.parent / "assets"


def xsd_for_major(major: int) -> Path:
    """The bundled schema for a ZK major version.

    One schema per major line, because ZK 11 dropped attributes ZK 10 still
    accepts (cropper maxWidths, rating symbol, ...), so neither schema can
    validate the other's pages. ZK 9 has no schema of its own: it uses the
    ZK 10 one, and Layer 4 flags the ZK-10-only API on top.
    """
    return ASSETS_DIR / ("zul-11.xsd" if major >= 11 else "zul-10.xsd")


ZK_XSD_URL = "http://www.zkoss.org/2005/zul/zul.xsd"
ZK_NS = "http://www.zkoss.org/2005/zul"


def parse_major_version(zk_version: str) -> int:
    """Extract the leading major version integer (e.g. '10.3.0' -> 10,
    '9 or before' -> 9). Defaults to 10 when no digit is present."""
    m = re.match(r'\s*(\d+)', zk_version)
    return int(m.group(1)) if m else 10
