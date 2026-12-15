"""Steps 1-2: resolve the ZK classpath and the docroot the .zul is served from."""

import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import common
from .common import BUILD_TIMEOUT, CACHE_SCHEMA, CLASSPATH_TTL_SECONDS, Skipped, ZK_CE_REPO, ZK_EVAL_REPO, cache_dir, debug, debug_lines, diagnostic_tail, run, write_json_atomic
from .launcher_jar import _sha256


# --- Resolving the ZK classpath ------------------------------------------
# Three entry kinds, in the order the launcher is given them — the same assembly
# the IntelliJ plugin performs in ZulPreviewServerService.launcherClasspath:
#
#  1. EVERY jar, not just the ZK-named ones. Narrowing to zk-* was a shipped
#     crash — ZK's WebManager.<clinit> needs org.slf4j.LoggerFactory. Jars go
#     first so ZK's own bundled web/ resources win any name collision.
#  2. The compiled-output roots, so a page's own <zscript>, use="..." or custom EL
#     function can resolve the project's classes. Passing these does NOT weaken
#     isolation: ViewModels and Composers are blocked by the launcher's UiFactory
#     hook, which never resolves their class name. Test output is excluded.
#  3. Resource roots (src/main/resources), so ZK's `~./` ClassWebResource pages
#     resolve — last, mirroring a real container where WEB-INF/classes is the
#     compiled output with the resources already copied into it.
#
# Excluding the output roots is what the plugin used to do, and it made every page
# whose zscript named a project class fail to render (zkoss/zkidea#67).

BUILD_FILES = ("pom.xml", "build.gradle", "build.gradle.kts")


def _ancestors(start: Path):
    current = start
    while True:
        yield current
        if current.parent == current:      # Path("/").parent == Path("/"): would spin forever
            return
        current = current.parent


def _nearest(start: Path, names):
    for directory in _ancestors(start):
        for name in names:
            if (directory / name).is_file():
                return directory / name
    return None


def _has_zk_core(jars):
    """The launcher needs zk-<version>.jar specifically: VariantDetector byte-scans
    DHtmlLayoutServlet.class out of it. Deliberately not the plugin's broader
    prefix list, which both misses add-ons (calendar-*, ckez-*) and would accept a
    classpath the launcher cannot actually boot."""
    return any(re.match(r"zk-\d", jar.name) for jar in jars)


def _is_test_output(path: Path) -> bool:
    """Test output must never reach the render. The plugin gets this for free from a
    production-only module enumeration; from a CLI we can only match the conventional
    output names: `target/test-classes` (Maven), `build/classes/java/test` (Gradle)."""
    if path.name == "test-classes":
        return True
    return path.name == "test" and "classes" in path.parts


def _partition_classpath(raw_paths, resource_roots):
    """Split a resolved classpath into library jars (the files) and compiled-output
    roots (the directories). Resource roots are passed in separately: a build tool
    reports those from the source tree, not from the classpath."""
    jars, output_roots, seen = [], [], set()
    for entry in raw_paths:
        path = Path(entry)
        if str(path) in seen:
            continue
        if path.is_file():
            seen.add(str(path))
            jars.append(path)
        elif path.is_dir() and not _is_test_output(path):
            seen.add(str(path))
            output_roots.append(path)
    roots = [Path(r) for r in dict.fromkeys(resource_roots) if Path(r).is_dir()]
    return jars, output_roots, roots


def launcher_classpath(resolved):
    """The launcher's --classpath, in contract order: jars, compiled output, resources."""
    return resolved["jars"] + resolved["output_roots"] + resolved["resource_roots"]


def _find_maven(project_dir: Path):
    wrapper = project_dir / ("mvnw.cmd" if os.name == "nt" else "mvnw")
    if wrapper.is_file():
        return str(wrapper)
    return shutil.which("mvn")


def _mvn_build_classpath(mvn, pom: Path, cwd: Path):
    """The recipe proven by the launcher's own test utility (ZkClasspathResolver)."""
    with tempfile.TemporaryDirectory() as tmp:
        out_file = Path(tmp) / "cp.txt"
        # JAVA_HOME is deliberately NOT overridden here: Maven must run on the
        # project's own JDK, not the JDK 17+ we picked for the launcher.
        r = run([mvn, "-f", str(pom), "dependency:build-classpath",
                 f"-Dmdep.outputFile={out_file}", "-q"], timeout=BUILD_TIMEOUT, cwd=str(cwd))
        if r.returncode != 0 or not out_file.is_file():
            return None, f"mvn exited {r.returncode}: {diagnostic_tail(r.stdout or r.stderr)}"
        text = out_file.read_text(encoding="utf-8").strip()
    if not text:
        return None, "mvn produced an empty classpath"
    return [e.strip() for e in text.split(os.pathsep) if e.strip()], None


def resolve_maven(pom: Path):
    project_dir = pom.parent
    mvn = _find_maven(project_dir)
    if not mvn:
        return None, "no mvn (or ./mvnw) available"
    entries, error = _mvn_build_classpath(mvn, pom, project_dir)
    if entries is None:
        return None, error
    # `dependency:build-classpath` lists dependencies only, never the module's own
    # output, so target/classes has to be added by hand. A sibling module in a
    # reactor build arrives as an installed jar among the entries above, so its
    # classes come along that way rather than as another output root.
    entries = list(entries) + [str(project_dir / "target" / "classes")]
    jars, outputs, roots = _partition_classpath(
        entries, [project_dir / "src" / "main" / "resources"])
    return {"kind": "maven", "jars": jars, "output_roots": outputs, "resource_roots": roots,
            "webapp_hint": None, "project_root": project_dir}, None


# A Groovy init script, so it works against Kotlin-DSL builds too: it drives the
# Gradle API rather than the build script's language. Every line we care about is
# ZKCP-prefixed, so daemon and deprecation chatter can be ignored.
GRADLE_INIT = r"""
allprojects { proj ->
    proj.tasks.register('zkPreviewClasspath') { t ->
        t.outputs.upToDateWhen { false }
        t.doLast {
            def dir = proj.projectDir.absolutePath
            def seen = new HashSet<String>()
            def emit = { String kind, File f ->
                if (seen.add(kind + '\u0000' + f.absolutePath))
                    println("ZKCP\t${kind}\t${dir}\t${f.absolutePath}")
            }
            // The war plugin keeps servlet-api and friends OUT of runtimeClasspath
            // (providedCompile/providedRuntime), and compileClasspath carries
            // compileOnly deps. Collect them all: the Python side drops what must
            // not be passed, and wider is the safe direction here.
            ['runtimeClasspath', 'providedRuntime', 'providedCompile', 'compileClasspath'].each { name ->
                def cfg = proj.configurations.findByName(name)
                if (cfg == null || !cfg.canBeResolved) return
                try { cfg.resolve().each { emit('JAR', it) } }
                catch (Throwable e) { println("ZKCP\tWARN\t${dir}\t${name}: ${e.message}") }
            }
            def ss = proj.extensions.findByName('sourceSets')
            def main = (ss == null) ? null : ss.findByName('main')
            if (main != null) main.resources.srcDirs.each { if (it.isDirectory()) emit('RES', it) }
            // Production-only by construction: the `test` source set is a separate
            // object, so build/classes/java/test can never come out of here.
            if (main != null) main.output.classesDirs.each { if (it.isDirectory()) emit('OUT', it) }
            // The war plugin knows the real docroot, so we need not guess it.
            try {
                def war = proj.tasks.findByName('war')
                if (war != null) emit('WEBAPP', proj.file(proj.war.webAppDirName))
            } catch (Throwable ignored) { }
        }
    }
}
"""


def _gradle_executable(project_dir: Path):
    for directory in _ancestors(project_dir):
        wrapper = directory / ("gradlew.bat" if os.name == "nt" else "gradlew")
        if wrapper.is_file():
            return str(wrapper)
    return shutil.which("gradle")


def resolve_gradle(build_file: Path, zul: Path):
    project_dir = build_file.parent
    gradle = _gradle_executable(project_dir)
    if not gradle:
        return None, "no gradlew wrapper or gradle on PATH"

    init_script = cache_dir() / "gradle" / "zk-preview-init.gradle"
    if not init_script.is_file() or init_script.read_text(encoding="utf-8") != GRADLE_INIT:
        init_script.parent.mkdir(parents=True, exist_ok=True)
        init_script.write_text(GRADLE_INIT, encoding="utf-8")

    # No --no-daemon: a warm daemon turns a 60s resolve into ~3s, and a daemon is
    # the user's normal state anyway.
    base = [gradle, "-p", str(project_dir), "-I", str(init_script), "-q",
            "--console=plain", "zkPreviewClasspath"]
    r = run(base, timeout=BUILD_TIMEOUT, cwd=str(project_dir))
    if r.returncode != 0 and "configuration cache" in (r.stderr or "").lower():
        r = run(base + ["--no-configuration-cache"], timeout=BUILD_TIMEOUT, cwd=str(project_dir))
    if r.returncode != 0:
        return None, f"gradle exited {r.returncode}: {diagnostic_tail(r.stderr or r.stdout)}"

    rows = []
    for line in (r.stdout or "").splitlines():
        if line.startswith("ZKCP\t"):
            parts = line.split("\t")
            if len(parts) == 4:
                rows.append((parts[1], Path(parts[2]), parts[3]))
    if not rows:
        return None, "the gradle init script produced no classpath entries"

    # -p runs the task for the project AND its children in a multi-project build.
    # Keep the rows tagged with the project directory that is the *longest*
    # ancestor of the .zul; if none matches, fall back to the union.
    owners = {d for _, d, _ in rows if zul.is_relative_to(d)}
    owner = max(owners, key=lambda d: len(str(d))) if owners else None
    scoped = [row for row in rows if owner is None or row[1] == owner]

    def paths_of(kind):
        return [value for row_kind, _, value in scoped if row_kind == kind]

    webapps = paths_of("WEBAPP")
    jars, outputs, roots = _partition_classpath(
        paths_of("JAR") + paths_of("OUT"), paths_of("RES"))
    webapp_hint = next((Path(w) for w in webapps if Path(w).is_dir()), None)
    return {"kind": "gradle", "jars": jars, "output_roots": outputs, "resource_roots": roots,
            "webapp_hint": webapp_hint, "project_root": owner or project_dir}, None


PROBE_POM = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>org.zkoss.zkpreview</groupId>
  <artifactId>zk-preview-probe</artifactId>
  <version>1.0-SNAPSHOT</version>
  <packaging>pom</packaging>
  <dependencies>
    <dependency>
      <groupId>org.zkoss.zk</groupId>
      <artifactId>zkbind</artifactId>
      <version>{zk}</version>
    </dependency>
    <dependency>
      <groupId>{servlet_group}</groupId>
      <artifactId>{servlet_artifact}</artifactId>
      <version>{servlet_version}</version>
      <scope>provided</scope>
    </dependency>
  </dependencies>
  <repositories>
    <repository>
      <id>ZK CE</id>
      <name>ZK CE Repository</name>
      <url>{repo}</url>
    </repository>
    <repository>
      <id>ZK Evaluation</id>
      <name>ZK Evaluation Repository</name>
      <url>{eval_repo}</url>
    </repository>
  </repositories>
</project>
"""


def resolve_probe(zk_version: str):
    """Stock ZK CE, for a .zul that belongs to no resolvable project. zkbind pulls
    the whole CE stack (zk, zul, zcommon, zweb, zel, zhtml) transitively."""
    mvn = shutil.which("mvn")
    if not mvn:
        return None, "no mvn on PATH to fetch stock ZK"
    # Anywhere in the name: Eval builds put it before the suffix (11.0.0-Beta-jakarta-Eval).
    jakarta = "-jakarta" in zk_version
    pom_text = PROBE_POM.format(
        zk=zk_version, repo=ZK_CE_REPO, eval_repo=ZK_EVAL_REPO,
        servlet_group="jakarta.servlet" if jakarta else "javax.servlet",
        servlet_artifact="jakarta.servlet-api" if jakarta else "javax.servlet-api",
        servlet_version="5.0.0" if jakarta else "4.0.1",
    )
    with tempfile.TemporaryDirectory() as tmp:
        pom = Path(tmp) / "pom.xml"
        pom.write_text(pom_text, encoding="utf-8")
        entries, error = _mvn_build_classpath(mvn, pom, Path(tmp))
    if entries is None:
        return None, error
    jars, outputs, roots = _partition_classpath(entries, [])
    return {"kind": f"probe (stock ZK {zk_version})", "jars": jars, "output_roots": outputs,
            "resource_roots": roots, "webapp_hint": None, "project_root": None}, None


def _cache_key(kind, tracked_files, extra=""):
    parts = [f"schema={CACHE_SCHEMA}", f"kind={kind}", f"extra={extra}"]
    for path in tracked_files:
        with contextlib.suppress(OSError):
            stat = path.stat()
            parts.append(f"{path}|{stat.st_size}|{stat.st_mtime_ns}|{_sha256(path)[:16]}")
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:32]


def _tracked_build_files(build_file: Path):
    """Everything whose edit can change the resolved classpath — notably every
    ancestor pom.xml, since a parent POM's dependencyManagement governs versions."""
    tracked = [build_file]
    if build_file.name == "pom.xml":
        for directory in _ancestors(build_file.parent.parent):
            candidate = directory / "pom.xml"
            if candidate.is_file():
                tracked.append(candidate)
    else:
        for name in ("settings.gradle", "settings.gradle.kts", "gradle.properties",
                     "gradle/libs.versions.toml", "gradle/wrapper/gradle-wrapper.properties"):
            for directory in _ancestors(build_file.parent):
                candidate = directory / name
                if candidate.is_file():
                    tracked.append(candidate)
                    break
    return tracked


def _output_marker(build_file: Path) -> str:
    """Which conventional output roots exist, for the cache key. `mvn compile` /
    `gradle classes` creates one without touching any build file, so without this a
    first render in a freshly cloned project caches "no output roots" and every
    <zscript> naming a project class keeps failing until the TTL expires."""
    root = build_file.parent
    conventional = ("target/classes", "build/classes/java/main", "build/classes/kotlin/main")
    return ",".join(d for d in conventional if (root / d).is_dir())


def _load_cached_classpath(key):
    entry_file = cache_dir() / "classpath" / f"{key}.json"
    if not entry_file.is_file():
        return None
    try:
        entry = json.loads(entry_file.read_text(encoding="utf-8"))
    except Exception:
        return None
    if time.time() - entry.get("stamp", 0) > CLASSPATH_TTL_SECONDS:
        return None
    jars = [Path(p) for p in entry["jars"]]
    # A wiped ~/.m2 or a `gradle clean` leaves the key valid but the jars gone.
    if not jars or not all(jar.is_file() for jar in jars):
        return None
    # Output roots are re-checked rather than treated as invalidating: a `clean`
    # removes them without changing any dependency, and a missing directory on
    # --classpath is harmless. Their absence only costs project-class resolution.
    outputs = [Path(p) for p in entry.get("output_roots", []) if Path(p).is_dir()]
    return {"kind": entry["kind"] + " (cached)", "jars": jars, "output_roots": outputs,
            "resource_roots": [Path(p) for p in entry["resource_roots"]],
            "webapp_hint": Path(entry["webapp_hint"]) if entry.get("webapp_hint") else None,
            "project_root": Path(entry["project_root"]) if entry.get("project_root") else None}


def _store_classpath(key, resolved):
    with contextlib.suppress(OSError):
        write_json_atomic(cache_dir() / "classpath" / f"{key}.json", {
            "stamp": time.time(),
            "kind": resolved["kind"],
            "jars": [str(p) for p in resolved["jars"]],
            "output_roots": [str(p) for p in resolved["output_roots"]],
            "resource_roots": [str(p) for p in resolved["resource_roots"]],
            "webapp_hint": str(resolved["webapp_hint"]) if resolved["webapp_hint"] else None,
            "project_root": str(resolved["project_root"]) if resolved["project_root"] else None,
        })


def resolve_classpath(zul: Path, args, warnings):
    """Precedence: explicit → Maven → Gradle → stock-ZK probe POM."""
    if args.classpath:
        jars, outputs, roots = _partition_classpath(args.classpath.split(os.pathsep), [])
        resolved = {"kind": "explicit", "jars": jars, "output_roots": outputs,
                    "resource_roots": roots, "webapp_hint": None, "project_root": None}
        return _require_zk(resolved)

    search_from = Path(args.project).resolve() if args.project else zul.parent
    build_file = _nearest(search_from, BUILD_FILES)
    debug("build file search from", search_from)
    debug("build file", build_file or "none found — falling back to stock ZK")

    if build_file is not None:
        # Only Gradle's result depends on where the .zul sits (which subproject owns it);
        # a Maven classpath is the same for every page, so keying on the directory there
        # would just re-resolve needlessly for each folder.
        scope = "" if build_file.name == "pom.xml" else str(zul.parent)
        key = _cache_key(build_file.name, _tracked_build_files(build_file),
                         f"{scope}|{_output_marker(build_file)}")
        debug("classpath cache", cache_dir() / "classpath" / f"{key}.json")
        if not args.refresh:
            cached = _load_cached_classpath(key)
            debug("classpath cache", "hit" if cached else "miss")
            if cached:
                return _require_zk(cached)

        if build_file.name == "pom.xml":
            resolved, error = resolve_maven(build_file)
        else:
            resolved, error = resolve_gradle(build_file, zul)

        if resolved:
            _store_classpath(key, resolved)
            return _require_zk(resolved)
        warnings.append(f"{build_file.name} classpath resolution failed ({error}) — "
                        "falling back to stock ZK")
        print(f"warning: could not resolve the project classpath from {build_file}: {error}",
              file=sys.stderr)

    resolved, error = resolve_probe(args.zk_version)
    if resolved is None:
        raise Skipped(
            f"no ZK classpath could be resolved for {zul.name} ({error})",
            "run this from inside a Maven or Gradle project that depends on ZK, "
            "install Maven so stock ZK can be fetched, or pass "
            "--classpath <jar1:jar2:...> explicitly",
        )
    return _require_zk(resolved)


def debug_classpath(resolved):
    """The resolved classpath, in the order the launcher receives it. This is the single
    most useful thing to see when a render fails: a missing add-on jar, a stale probe
    fallback and an uncompiled project all look identical from the outside."""
    if not common.DEBUG:
        return
    debug("classpath source", resolved["kind"])
    debug_lines("classpath jars", resolved["jars"])
    debug_lines("classpath output roots", resolved["output_roots"])
    debug_lines("classpath resource roots", resolved["resource_roots"])
    debug("classpath webapp hint", resolved["webapp_hint"] or "none")
    debug("classpath project root", resolved["project_root"] or "none")


def _require_zk(resolved):
    # Dumped before the gate, not after: the gate's own failure is the case where
    # seeing the entries matters most.
    debug_classpath(resolved)
    if not _has_zk_core(resolved["jars"]):
        raise Skipped(
            f"no ZK core jar (zk-<version>.jar) on the resolved classpath [{resolved['kind']}] — "
            "the renderer has nothing to render with",
            "add a ZK dependency to the project, or pass --classpath with the ZK jars",
        )
    return resolved


# --- Resolving the docroot -----------------------------------------------
# A port of the IntelliJ plugin's DocrootResolver. The docroot matters twice:
# the request path is the .zul relativized against it, AND the launcher refuses
# to serve anything resolving outside it, so a `../` path cannot work.

def resolve_docroot(zul: Path, boundary_roots, resource_roots, webapp_hint):
    if webapp_hint and zul.is_relative_to(webapp_hint):
        return webapp_hint, "WAR webapp (from the gradle war plugin)"

    parent = zul.parent
    for candidate in _ancestors(parent):
        if boundary_roots and not any(candidate.is_relative_to(r) for r in boundary_roots):
            break
        if (candidate / "WEB-INF").is_dir() or candidate.name.lower() == "webapp":
            return candidate, "WAR webapp"
    resource_set = {Path(r) for r in resource_roots}
    for candidate in _ancestors(parent):
        # `web` is a fixed ZK convention (ClassWebResource /web), so match exactly.
        if candidate.name == "web" and candidate.parent in resource_set:
            return candidate, "Spring Boot classpath web"
    for root in boundary_roots:
        if parent.is_relative_to(root):
            return root, "content-root fallback"
    return parent, "file-parent fallback"


def boundary_roots_for(zul: Path, args, resolved):
    if args.project:
        return [Path(args.project).resolve()]
    if resolved["project_root"]:
        return [Path(resolved["project_root"])]
    r = run(["git", "-C", str(zul.parent), "rev-parse", "--show-toplevel"], timeout=10)
    if r.returncode == 0 and r.stdout.strip():
        return [Path(r.stdout.strip())]
    return []
