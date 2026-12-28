"""Normalize public Actions timings. Do not read job logs or untrusted artifacts."""
from datetime import datetime
import json
import math
import os
from pathlib import Path
import sys


def elapsed(start, end):
    return int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())


def summarize(run, jobs, rate=None):
    rows = []
    for job in jobs:
        if not job.get("started_at") or not job.get("completed_at") or job["conclusion"] == "skipped":
            continue
        steps = [{"name": s["name"], "seconds": elapsed(s["started_at"], s["completed_at"])}
                 for s in job["steps"] if s.get("started_at") and s.get("completed_at")]
        rows.append(dict(name=job["name"], result=job["conclusion"], steps=steps,
                         seconds=elapsed(job["started_at"], job["completed_at"])))
    minutes = sum(math.ceil(row["seconds"] / 60) for row in rows)
    return dict(run=run["id"], sha=run["head_sha"], result=run["conclusion"],
                attempt=run["run_attempt"], wall_seconds=elapsed(run["created_at"], run["updated_at"]),
                attempt_seconds=elapsed(run["run_started_at"], run["updated_at"]),
                rounded_runner_minutes=minutes, estimated_usd=minutes * rate if rate is not None else None,
                jobs=rows)


if __name__ == "__main__":
    run = json.loads(Path(sys.argv[1]).read_text())
    jobs = json.loads(Path(sys.argv[2]).read_text())
    if jobs["total_count"] != len(jobs["jobs"]):
        raise SystemExit("Incomplete Actions job inventory")
    rate = os.getenv("LINUX_USD_PER_MINUTE")
    public_standard = (run["repository"]["private"] is False and
                       all(any(label in ("ubuntu-latest", "ubuntu-24.04", "ubuntu-22.04")
                               for label in j.get("labels", [])) for j in jobs["jobs"] if j.get("runner_id")))
    data = summarize(run, jobs["jobs"], float(rate) if rate else (0 if public_standard else None))
    Path("metrics.json").write_text(json.dumps(data, indent=2))
    print(json.dumps({k: v for k, v in data.items() if k != "jobs"}))
