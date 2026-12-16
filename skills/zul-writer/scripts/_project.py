"""Locating the project a .zul belongs to, shared by validate-zul.py, preview-zul.py and
extract-utility-classes.py."""

from pathlib import Path

BUILD_FILES = ("pom.xml", "build.gradle", "build.gradle.kts")


def ancestors(start: Path):
    """`start`, then each parent directory up to the filesystem root."""
    current = start
    while True:
        yield current
        if current.parent == current:      # Path("/").parent == Path("/"): would spin forever
            return
        current = current.parent


def nearest_build_file(start: Path) -> Path | None:
    """The build file in `start` or its closest ancestor directory, or None."""
    for directory in ancestors(start):
        for name in BUILD_FILES:
            if (directory / name).is_file():
                return directory / name
    return None
