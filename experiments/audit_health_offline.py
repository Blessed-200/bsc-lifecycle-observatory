"""Re-run the research health reporter on one pinned, byte-verified input."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import shutil
from unittest.mock import patch

from bsc_lifecycle import health


def replay(fixture: Path, out: Path):
    repo = "Blessed-200/bsc-lifecycle-observatory"
    read = lambda n: json.loads((fixture / n).read_bytes())
    pointer = read("state.json")
    raw_pointer = base64.b64encode((fixture / "state.json").read_bytes()).decode()
    meta = read("monitor-meta.json")
    monitor = (fixture / "monitor-blob-response.json").read_bytes()
    if (len(monitor) != meta["size"] or
            hashlib.sha1(f"blob {len(monitor)}\0".encode() + monitor).hexdigest() != meta["sha"]):
        raise ValueError("monitor blob identity mismatch")
    with (fixture / "batch.tar.gz").open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != pointer["sha256"]:
            raise ValueError("archive digest mismatch")

    class Offline:
        def __init__(self, expected):
            if expected != repo:
                raise AssertionError(expected)
            self.repo = expected

        def api(self, path, *, missing_ok=False):
            routes = {
                f"contents/{health.HEAD_FILE}?ref={health.BRANCH}": {
                    "encoding": "base64", "content": raw_pointer},
                f"git/ref/heads/{health.REPORT_BRANCH}": {"ref": f"refs/heads/{health.REPORT_BRANCH}"},
                f"contents/{health.STATE_FILE}?ref={health.REPORT_BRANCH}": meta,
            }
            return routes[path]

        def command(self, *args):
            if args != ("api", "-H", "Accept: application/vnd.github.raw+json",
                        f"repos/{repo}/git/blobs/{meta['sha']}"):
                raise AssertionError(args)
            return monitor.decode()

        def download(self, requested, dest):
            if requested != pointer:
                raise AssertionError("attempt to download outside pinned fixture")
            archive = dest / "fixture.tar.gz"
            shutil.copyfile(fixture / "batch.tar.gz", archive)
            return archive

    # One available batch is NOT the whole ancestry from the previous monitor.
    with patch.object(health, "Github", Offline), patch.object(health, "MAX_BATCHES", 1):
        report = health.audit(repo, out, publish=False)
    assert report["archives_checked_this_audit"] == 1 and not report["continuity_verified"]
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    result = replay(a.fixture, a.out)
    print(json.dumps({k: result[k] for k in (
        "archives_checked_this_audit", "continuity_verified", "protocol_lag_minutes",
        "errors_in_new_archives", "financial_execution_enabled") if k in result}, indent=2))
