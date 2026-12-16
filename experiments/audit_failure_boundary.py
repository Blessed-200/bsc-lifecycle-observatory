"""Read-only archive and report-input witness; no collection or publishing."""
import argparse
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import tarfile


def git_blob(artifact, record):
    blob = artifact.read_bytes()
    header = f"blob {len(blob)}\0".encode()
    if (record["type"] != "file" or record["size"] != len(blob)
            or hashlib.sha1(header + blob).hexdigest() != record["sha"]):
        raise ValueError("report blob identity mismatch")
    value = json.loads(blob)
    if not isinstance(value, dict) or value.get("schema") != 1:
        raise ValueError("unexpected monitor-state schema")
    return value


def failure_boundary(directory):
    def read(name):
        return json.loads((directory / name).read_bytes())

    pointer = read("state.json")
    archive = directory / "batch.tar.gz"
    with archive.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != pointer["sha256"]:
            raise ValueError("archive digest mismatch")
    requests, failures, claims = Counter(), Counter(), []
    with tarfile.open(archive) as tar:
        manifest = json.load(tar.extractfile("manifest.json"))
        for name, props in manifest["files"].items():
            member = tar.getmember(name)
            if "/" in name or not member.isfile() or member.size != props["bytes"]:
                raise ValueError("manifest member mismatch")
            with tar.extractfile(member) as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != props["sha256"]:
                    raise ValueError("manifest member digest mismatch")
            if not name.startswith("raw-"):
                continue
            for line in tar.extractfile(member):
                row = json.loads(line)
                if row["kind"] == "cycle_failure":
                    failures[row["error"]] += 1
                elif row["kind"] == "coverage":
                    claims.append({k:row[k] for k in ("stream","from_block","to_block","unique_logs")})
                elif row["kind"] == "http":
                    request = row["request"].get("method")
                    blob = base64.b64decode(row["body_b64"], validate=True)
                    if hashlib.sha256(blob).hexdigest() != row["body_sha256"]:
                        raise ValueError("HTTP response digest mismatch")
                    body = json.loads(blob)
                    error = body.get("error")
                    outcome = f"error:{error['code']}" if isinstance(error, dict) else (
                        "empty" if body.get("result") == [] else "nonempty" if body.get("result") is not None else "unknown")
                    requests[row["host"], request, row["status"], outcome] += 1
    rec = read("monitor-meta.json")
    report = git_blob(directory / "monitor-blob-response.json", rec)
    return {
        "archive": pointer["sha256"],
        "protocol_cursor": pointer["status"]["protocol_cursor"],
        "coverage_claims_not_verified_continuity": claims,
        "cycle_errors": dict(failures),
        "rpc": [[*k, v] for k,v in sorted(requests.items())],
        "monitor": {"sha": rec["sha"], "bytes": rec["size"], "encoding": rec["encoding"],
                    "inline": bool(rec["content"]), "schema": report["schema"]},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(failure_boundary(parser.parse_args().directory), indent=2))
