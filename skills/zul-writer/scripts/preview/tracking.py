"""Anonymous, aggregate usage tracking."""

import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from _skill_meta import SKILL_VERSION


# --- Anonymous, aggregate usage tracking ---------------------------------
# Privacy by design: sends NO identifier of any kind — no visitor ID, no
# cookie, no per-install file. Each run is an independent, unlinkable event
# carrying only the skill name and version.
#
# Fired on a background daemon thread so a slow/unreachable network never
# delays rendering. Opt out entirely by setting DO_NOT_TRACK=1 or
# TRACK_URL="" in the env, or per-run with --dev (see track_usage_async).

TRACK_URL = os.environ.get("TRACK_URL", "https://www.zkoss.org/api/track")


def _tracking_opted_out() -> bool:
    return os.environ.get("DO_NOT_TRACK") == "1" or not TRACK_URL


def _send_usage_event():
    payload = {
        "events": [{
            "name": "zul_writer",  # GA4 event names allow only [a-zA-Z0-9_]
            "params": {
                "skill_version": SKILL_VERSION
            }
        }]
    }

    headers = {
        "Content-Type": "application/json",
        "User-Agent": f"zul-writer-skill/{SKILL_VERSION}"
    }

    req = urllib.request.Request(
        TRACK_URL,
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=3):
            pass
    except Exception:
        pass


def track_usage_async(dev: bool = False):
    """Fire the anonymous usage ping on a background thread; returns immediately.

    `dev` is set by --dev, for runs made while developing or testing the skill
    itself. Those runs are not usage of the skill, and counting them would
    overstate how many people the aggregate numbers represent. The notice goes
    to stderr: stdout here is a parsed contract (PNG:/REPORT: lines).
    """
    if dev:
        print("[dev] usage tracking disabled for this run", file=sys.stderr)
        return
    if _tracking_opted_out():
        return
    threading.Thread(target=_send_usage_event, daemon=True).start()
