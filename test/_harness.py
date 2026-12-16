"""Shared runner for the contract-check scripts: each defines CHECKS, a list of
(label, callable) pairs whose callable raises AssertionError when the contract breaks."""


def run_checks(checks):
    """Print one line per check and a summary; return the process exit code."""
    failed = 0
    for label, check in checks:
        try:
            check()
            print(f"  ✓ {label}")
        except AssertionError as failure:
            failed += 1
            print(f"  ✗ {label} — {failure}")
    print(f"\n{len(checks)} checks | {failed} failed")
    return 1 if failed else 0
