"""Count-only history diagnostics; never emit finding paths, identifiers or values."""
import collections
import json
import re
import subprocess
import sys
from pathlib import Path


def ancestor(repo, commit, target):
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"[0-9a-f]{40}", target):
        return None
    result = subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", commit, target],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return {0: True, 1: False}.get(result.returncode)


def summarize(findings, is_main, is_candidate):
    counts = collections.Counter()
    for finding in findings:
        if not isinstance(finding, dict) or not isinstance(finding.get("Commit"), str):
            counts["unknown"] += 1
            continue
        commit = finding["Commit"]
        main = is_main(commit)
        candidate = is_candidate(commit)
        if main is True:
            counts["main_history"] += 1
        elif main is False and candidate is True:
            counts["candidate_only_history"] += 1
        elif main is False and candidate is False:
            counts["other_refs"] += 1
        else:
            counts["unknown"] += 1
        path = finding.get("File", "")
        if isinstance(path, str) and any(part in {"tests", "fixtures", "test", "qa"} for part in path.split("/")):
            counts["test_path_indicator"] += 1
    return {key: counts[key] for key in ("main_history", "candidate_only_history",
            "other_refs", "unknown", "test_path_indicator")}


def main():
    report, repo, base, head = sys.argv[1:]
    try:
        findings = json.loads(Path(report).read_text())
        if not isinstance(findings, list):
            raise ValueError()
        result = summarize(findings, lambda c: ancestor(repo, c, base),
                           lambda c: ancestor(repo, c, head))
        print("History findings by reachability (counts only): " + json.dumps(result, sort_keys=True))
        print("Test-path indicator is not proof of a false positive; every finding remains blocked.")
    except (OSError, ValueError, TypeError):
        raise SystemExit("History classification unavailable; review privately.") from None


if __name__ == "__main__":
    main()
