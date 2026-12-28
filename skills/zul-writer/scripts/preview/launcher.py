"""Step 5: run the launcher JVM and wait for its PREVIEW_PORT= handshake."""

import atexit
import collections
import contextlib
import os
import queue
import re
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .common import CLASSPATH_FILE_SINCE, CLASSPATH_FILE_THRESHOLD, CONTROLLER_TIMEOUT, STARTUP_TIMEOUT, ZK_XML_SINCE, Skipped, debug, debug_lines


# --- The launcher process ------------------------------------------------

PORT_RE = re.compile(r"PREVIEW_PORT=(\d+)")


def supports_classpath_file(version: str) -> bool:
    """True only for a launcher version this script can name and that is 1.0.8 or later.
    An unidentified build (a hand-picked jar whose digest is not the pin) gets the inline
    form: an option the launcher does not know stops it before it serves anything."""
    return launcher_at_least(version, CLASSPATH_FILE_SINCE)


NOTICE_PREFIX = "[zk-preview] "
# The launcher's notice for a project zk.xml it ignores as a whole (launcher 2.0.0 wording).
UNREADABLE_ZK_XML = "WEB-INF/zk.xml could not be read"


def launcher_at_least(version: str, since) -> bool:
    """False for an unidentified build: its version is a digest, not a number."""
    if not re.fullmatch(r"\d+(\.\d+)*", version):
        return False
    return tuple(int(part) for part in version.split(".")) >= since


def zk_xml_status(docroot: Path, jar, warnings=(), shown_root: Path = None):
    """The project's WEB-INF/zk.xml as this render saw it: {"path", "applied", "note"}.

    Measured on launcher 2.0.0: org.zkoss.theme.marble.density=compact in it took a button from
    36px to 30px, and a theme-uri stylesheet was linked. The launcher keeps only settings that
    change how a page looks (theme, density, labels, paging, responsive, molds, theme-uri);
    anything that names a class -- a listener, an init or a richlet -- is dropped, because it would
    run project code. `applied` is None when the launcher build is unidentified, and False when
    the launcher said (its notice, now in `warnings`) that it could not read the file at all.
    `shown_root` is the docroot to name instead, when a --replace run serves a temporary copy."""
    if not (docroot / "WEB-INF" / "zk.xml").is_file():
        return {"path": None, "applied": False,
                "note": "none  (no WEB-INF/zk.xml under the docroot: ZK's defaults; a theme the "
                        "real app sets is missing here, so do not fix it in the .zul)"}
    path = (shown_root or docroot) / "WEB-INF" / "zk.xml"
    since = ".".join(map(str, ZK_XML_SINCE))
    if any(w.startswith(UNREADABLE_ZK_XML) for w in warnings):
        return {"path": str(path), "applied": False,
                "note": f"{path}  (ignored: the launcher could not read it -- see WARNINGS)"}
    if launcher_at_least(jar.version, ZK_XML_SINCE):
        return {"path": str(path), "applied": True,
                "note": f"{path}  (applied: look-and-feel settings only -- theme, density, labels, "
                        f"paging, responsive, molds, theme-uri; listeners and other classes "
                        f"are dropped)"}
    if re.fullmatch(r"\d+(\.\d+)*", jar.version):
        return {"path": str(path), "applied": False,
                "note": f"{path}  (not read: launcher {jar.version} predates {since})"}
    return {"path": str(path), "applied": None,
            "note": f"{path}  (unknown: launcher {jar.version} is unidentified; {since}+ applies "
                    f"its look-and-feel settings)"}


class Launcher:
    def __init__(self, java: Path, jar: Path, entries, docroot: Path,
                 run_controllers=False, controller_timeout=CONTROLLER_TIMEOUT,
                 classpath_file_ok=False):
        self.java, self.jar, self.entries, self.docroot = java, jar, entries, docroot
        self.run_controllers, self.controller_timeout = run_controllers, controller_timeout
        self.classpath_file_ok = classpath_file_ok
        self.classpath_file = None
        self.proc = None
        self.port = None
        self._stderr_tail = collections.deque(maxlen=200)
        self._stdout_lines = queue.Queue()
        # What the launcher says about the project's own configuration -- a zk.xml it could
        # not read, or a setting in it ZK would reject -- on stderr, prefixed. The render
        # still succeeds, so without this the reader sees a page missing a theme or a density
        # and no reason. Kept apart from the tail, which only a failure report prints.
        self.notices = []

    def __enter__(self):
        argv = [str(self.java), "-jar", str(self.jar), *self._classpath_args(),
                "--webapp", str(self.docroot), "--port", "0"]
        if self.run_controllers:
            # Appended only in this mode, so the default invocation stays byte-identical to
            # what every existing caller (and every captured baseline) already produces.
            argv += ["--isolation", "off", "--controller-timeout", str(self.controller_timeout)]
        debug_lines("renderer argv", argv)
        # Own process group, so the whole tree can be killed rather than just the pid.
        spawn = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                 else {"start_new_session": True})
        self.proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, bufsize=1, **spawn)
        atexit.register(self.kill)
        # Both pipes MUST be drained: a chatty ZK bootstrap can fill the 64 KB pipe
        # buffer and wedge the JVM before it ever prints a port, which is
        # indistinguishable from a startup timeout.
        self._pump(self.proc.stdout, self._stdout_lines.put, "renderer out")
        self._pump(self.proc.stderr, self._on_stderr, "renderer err")
        try:
            self.port = self._await_port()
        finally:
            # The launcher reads the file before it prints its port, so the file is spent
            # once the port is known -- or once the start-up has failed.
            self._drop_classpath_file()
        debug("renderer port", self.port)
        return self

    def _on_stderr(self, text):
        self._stderr_tail.append(text)
        if text.startswith(NOTICE_PREFIX):
            self.notices.append(text[len(NOTICE_PREFIX):].strip())

    def _classpath_args(self):
        inline = os.pathsep.join(str(p) for p in self.entries)
        if not self.classpath_file_ok or len(inline) <= CLASSPATH_FILE_THRESHOLD:
            return ["--classpath", inline]
        fd, name = tempfile.mkstemp(prefix="zul-writer-classpath-", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write("".join(f"{p}\n" for p in self.entries))
        self.classpath_file = Path(name)
        debug("classpath file", f"{name} ({len(inline)} chars inline)")
        return ["--classpath-file", name]

    def _drop_classpath_file(self):
        if self.classpath_file is not None:
            with contextlib.suppress(OSError):
                self.classpath_file.unlink()
            self.classpath_file = None

    @staticmethod
    def _pump(stream, sink, label):
        def drain():
            with contextlib.suppress(Exception):
                for line in stream:
                    text = line.rstrip("\n")
                    # Under --debug the renderer's whole output is echoed, not just the
                    # 6-line tail a failure report can afford.
                    debug(label, text)
                    sink(text)
        threading.Thread(target=drain, daemon=True).start()

    def _await_port(self):
        deadline = time.monotonic() + STARTUP_TIMEOUT
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Skipped(f"the render server did not start within {STARTUP_TIMEOUT}s"
                              + self._stderr_hint(),
                              "re-run; if it persists the ZK jars on the classpath may be incomplete")
            try:
                line = self._stdout_lines.get(timeout=min(remaining, 0.25))
            except queue.Empty:
                if self.proc.poll() is not None:
                    raise Skipped(
                        f"the render server exited (rc={self.proc.returncode}) before serving"
                        + self._stderr_hint(),
                        "check that the classpath carries a complete, consistent set of ZK jars",
                    )
                continue
            match = PORT_RE.search(line)
            if match:
                return int(match.group(1))

    def _stderr_hint(self):
        tail = [line for line in self._stderr_tail if line.strip()][-6:]
        return ("\n  Renderer output:\n" + "\n".join(f"    {line}" for line in tail)) if tail else ""

    def __exit__(self, *exc):
        self.kill()

    def kill(self):
        if self.proc is None or self.proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                self.proc.terminate()
            else:
                # SIGTERM first: the launcher installs a shutdown hook.
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
            self.proc.wait(timeout=5)
        except Exception:
            with contextlib.suppress(Exception):
                if os.name == "nt":
                    self.proc.kill()
                else:
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
