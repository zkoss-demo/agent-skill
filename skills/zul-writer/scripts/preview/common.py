"""Constants and small helpers shared by every step of the preview pipeline."""

import collections
import json
import os
import subprocess
import sys
from pathlib import Path


# --- The pinned render helper --------------------------------------------
# Built from zkoss/zkidea's `zk-preview-launcher` module and attached to the ZK
# IntelliJ plugin's own `v<version>` GitHub Release -- launcher and plugin share
# one version line, so the tag in the URL below is the plugin's tag. Pinned by
# exact version AND digest: this is a binary downloaded over the network and then
# executed, so an unverified download is not acceptable.
#
# The digest is specific to the JDK the release was built with (the module fixes
# source/target compatibility, not `--release`), so it must be copied from the
# `.sha256` sidecar published beside the asset -- never from a local rebuild,
# which can differ byte-for-byte while being functionally identical.
#
# To move to a new launcher release, edit these three constants together.
LAUNCHER_VERSION = "2.1.0"
LAUNCHER_SHA256 = "1774d34befb1768cd17c8fd3c5fe800a2f00612823f8f12593ab5459c75a7c4f"
LAUNCHER_URL = (
    "https://github.com/zkoss/zkidea/releases/download/"
    f"v{LAUNCHER_VERSION}/zk-preview-launcher-{LAUNCHER_VERSION}.jar"
)

# Windows rejects a command line over 32767 characters ("CreateProcess error=206",
# zkoss/zkidea#75), and a large project's classpath alone can exceed it. Launcher
# 1.0.8 can read the classpath from a file instead (--classpath-file, one entry per
# line). The file is used only past this length, so an ordinary project keeps the
# inline --classpath that every launcher release understands.
CLASSPATH_FILE_THRESHOLD = 8000
CLASSPATH_FILE_SINCE = (1, 0, 8)
# `GET /<path>.zul?listeners=json` (--listeners) first shipped in launcher 2.0.0.
LISTENERS_SINCE = (2, 0, 0)
# The project's WEB-INF/zk.xml (its look-and-feel settings only) first applied in launcher 2.0.0.
ZK_XML_SINCE = (2, 0, 0)

# ZK CE coordinates for the fallback used when the .zul belongs to no project we
# can resolve. Renders against stock ZK, which is right for a standalone page and
# wrong for one relying on project add-ons — so the output always says which
# classpath source was used.
DEFAULT_ZK_VERSION = "10.2.1"
ZK_CE_REPO = "https://mavensync.zkoss.org/maven2"
# Freshly and Beta builds (e.g. 11.0.0-Beta-Eval) are published only here.
ZK_EVAL_REPO = "https://mavensync.zkoss.org/eval"

MIN_JDK = 17
CACHE_SCHEMA = 2              # bump to invalidate every cached classpath; 2 added "output_roots"
CLASSPATH_TTL_SECONDS = 7 * 24 * 3600
STARTUP_TIMEOUT = 60          # seconds to wait for PREVIEW_PORT=
CONTROLLER_TIMEOUT = 10       # --run-controllers: launcher-side budget, whole render
BUILD_TIMEOUT = 240           # seconds for a mvn/gradle classpath resolution

EXIT_OK, EXIT_RENDER_ERROR, EXIT_SKIPPED, EXIT_USAGE = 0, 1, 2, 3
# Additive on purpose. Exit 1 means "a real defect in the .zul" everywhere in this
# script and in the skill's Step 5, and a clipped label is not that; reusing 1 would make CI
# report a syntax-error-shaped failure for a cosmetic overflow. 4 is unreachable for
# every existing caller, because it needs --fail-on-layout, which nobody passes today.
EXIT_LAYOUT = 4               # only with --fail-on-layout; STATUS: ok still prints
# Layout rules that measure rather than judge: a finding is a prompt, so --fail-on-layout ignores it.
INFORMATIONAL_LAYOUT_RULES = {"below-fold", "flat-buttons", "empty-fill"}


def is_informational(finding):
    """A prompt rather than a defect. A rule is informational as a whole, unless a finding says
    otherwise itself (below-fold: a main action cut by the fold is a defect); a finding can also
    say so for a rule that is not (feedback-far): the same rule holds a measured defect (out of
    view) and a judgement."""
    says = finding["measured"].get("informational")
    return finding["rule"] in INFORMATIONAL_LAYOUT_RULES if says is None else bool(says)

# Where a failure *of this script* is reported. Deliberately not TRACK_URL above:
# that is an anonymous counter, this is the human issue tracker.
ISSUE_URL = "https://github.com/zkoss/zkidea/issues"


# --- Diagnostics ---------------------------------------------------------
# Every diagnostic goes to STDERR. stdout is the machine-readable contract the
# caller branches on, so --debug must not add a single line to it — otherwise
# turning debugging on would change what the agent parses.

DEBUG = False


def debug(label, value=None):
    if DEBUG:
        print(f"debug: {label}" + ("" if value is None else f": {value}"), file=sys.stderr)


def debug_lines(label, values):
    """A labelled, counted list — the shape wanted for a 60-jar classpath."""
    if not DEBUG:
        return
    items = [str(v) for v in values]
    print(f"debug: {label} ({len(items)})", file=sys.stderr)
    for item in items:
        print(f"debug:     {item}", file=sys.stderr)


def enable_debug(args):
    global DEBUG
    DEBUG = bool(args.debug) or os.environ.get("ZUL_WRITER_DEBUG") == "1"
    debug("argv", " ".join(sys.argv[1:]))
    debug("python", f"{sys.version.split()[0]} on {sys.platform}")
    debug("cache dir", cache_dir())


class Skipped(Exception):
    """No preview is possible, for a reason that is not a defect in the .zul."""

    def __init__(self, reason, next_step=None):
        super().__init__(reason)
        self.reason = reason
        self.next_step = next_step


def cache_dir() -> Path:
    env = os.environ.get("ZUL_WRITER_CACHE_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".cache" / "zul-writer"


def write_json_atomic(path: Path, obj):
    """Two agent runs can race on the same cache entry; never leave a torn file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp{os.getpid()}")
    tmp.write_text(json.dumps(obj, indent=1), encoding="utf-8")
    os.replace(tmp, path)


# Both Maven and Gradle bury the actual cause under boilerplate, and Gradle prints
# its most useless lines last -- so a naive "tail of the output" yields
# "BUILD FAILED in 482ms" and nothing a user can act on.
_BUILD_NOISE = (
    "* Try:", "> Run with", "* Get more help", "Get more help", "BUILD FAILED",
    "FAILURE: Build failed", "* Where:", "See https://", "Deprecated Gradle features",
    "You can use '--warning-mode all'", "> Task ", "[ERROR] ->", "[ERROR] For more information",
    "[ERROR] Re-run Maven", "[ERROR] After correcting",
)


def diagnostic_tail(text, limit=3):
    """The most explanatory few lines of a failed build's output."""
    lines = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or any(line.startswith(noise) for noise in _BUILD_NOISE):
            continue
        if line.startswith("* What went wrong:"):
            lines = []              # everything before this was preamble
            continue
        lines.append(line)
    return " / ".join(lines[:limit]) if lines else "no diagnostic output"


def run(cmd, timeout, cwd=None, env=None):
    """Run a helper process, capturing output. Never raises on a non-zero exit.

    Every external command the script issues goes through here, which makes it the
    one place worth instrumenting: under --debug it logs the exact command line, its
    exit code, and — when it failed — the output that `diagnostic_tail` boils down to
    three lines for the normal report."""
    debug("exec", " ".join(str(c) for c in cmd))
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                                cwd=cwd, env=env)
    except subprocess.TimeoutExpired:
        result = subprocess.CompletedProcess(cmd, 124, "", f"timed out after {timeout}s")
    except (OSError, ValueError) as e:
        result = subprocess.CompletedProcess(cmd, 127, "", str(e))
    debug("exec rc", result.returncode)
    if DEBUG and result.returncode != 0:
        combined = ((result.stderr or "") + (result.stdout or "")).splitlines()
        debug_lines("exec output (last 40 lines)", combined[-40:])
    return result


# `variant` is the --replace record (preview/replace.py), None for an ordinary render.
Target = collections.namedtuple(
    "Target", "zul out_path resolved docroot layout request_path variant", defaults=(None,))


def read_js(name):
    """The page script js/<name>, handed to page.evaluate. Kept as real .js files so they
    can be read, highlighted and linted as JavaScript rather than as a Python string."""
    return (Path(__file__).resolve().parent / "js" / name).read_text(encoding="utf-8")
