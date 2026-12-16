"""The target ZK version, read from the nearest pom.xml / build.gradle."""

from pathlib import Path

from _project import build_dependencies, nearest_build_file


# --- Target version from the project's build file ---------------------------

def _zk_version(build: Path) -> str | None:
    for group, _, version in build_dependencies(build):
        if group == "org.zkoss.zk" and version:
            return version
    return None


def detect_zk_version(start: Path) -> tuple[str | None, Path | None]:
    """The ZK version the nearest build file above `start` depends on, read from the file
    itself (no build run): a pom's org.zkoss.zk dependency, resolving one ${property}
    from <properties>, or a Gradle "org.zkoss.zk:<artifact>:<version>" coordinate,
    resolving one $property from the script or gradle.properties. A version inherited
    from a parent pom or a BOM is not followed -- the caller says what it fell back to."""
    directory = start.resolve()
    if directory.is_file():
        directory = directory.parent
    build = nearest_build_file(directory)
    if build is None:
        return None, None
    version = _zk_version(build)
    return version, build


def resolve_zk_version(explicit: str | None, start: Path) -> str:
    """--zk-version when given; otherwise the project's own version, announced either way
    so a reader can see which schema the run used and why."""
    if explicit:
        return explicit
    version, build = detect_zk_version(start)
    if version:
        print(f"ZK version: {version} (from {build})")
        return version
    where = (f"no ZK dependency version readable in {build}" if build
             else "no pom.xml or build.gradle above it")
    print(f"ZK version: 10 (default -- {where}; pass --zk-version to set it)")
    return "10"
