"""Review exact history findings without hiding the underlying scan.
No finding paths, fingerprint values, or secret data are emitted to CI logs.
An independent repository administrator must authorize the manifest byte digest.
"""
import hashlib
import hmac
import json
import re
import sys
from pathlib import Path

HEX = re.compile(r"[0-9a-f]{64}")
DECISIONS = {"verified_synthetic", "credential_revoked_or_rotated"}
REVIEW_ID = re.compile(r"[A-Za-z0-9_-]{3,80}")


def reviewed_ids(raw, authorized_digest):
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != {"schema", "reviews"} or data["schema"] != 1:
        raise ValueError("Invalid manifest")
    entries = data["reviews"]
    if not isinstance(entries, list):
        raise ValueError("Invalid reviews")
    if authorized_digest:
        if not HEX.fullmatch(authorized_digest) or not hmac.compare_digest(
            hashlib.sha256(raw).hexdigest(), authorized_digest
        ):
            raise ValueError("Manifest not authorized")
    elif entries:
        raise ValueError("Nonempty review manifest requires administrator digest")
    result = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"fingerprint_sha256", "decision", "review_id"}:
            raise ValueError("Invalid entry")
        key = entry["fingerprint_sha256"]
        if not isinstance(key, str) or not HEX.fullmatch(key) or key in result:
            raise ValueError("Invalid or duplicate fingerprint digest")
        if entry["decision"] not in DECISIONS:
            raise ValueError("Invalid review decision")
        if not isinstance(entry["review_id"], str) or not REVIEW_ID.fullmatch(entry["review_id"]):
            raise ValueError("Invalid private review reference")
        result.add(key)
    return result


def evaluate(findings, authorized):
    if not isinstance(findings, list):
        raise ValueError("Invalid findings")
    seen = set()
    reviewed = 0
    for finding in findings:
        fingerprint = finding.get("Fingerprint") if isinstance(finding, dict) else None
        if not isinstance(fingerprint, str) or not fingerprint or len(fingerprint) > 4096:
            raise ValueError("Missing or invalid fingerprint")
        key = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()
        if key in seen:
            raise ValueError("Ambiguous duplicate finding; review privately")
        seen.add(key)
        reviewed += int(key in authorized)
    return reviewed, len(seen) - reviewed, len(authorized - seen)


def validate_scan(status, findings, log, authorized):
    log = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", log)
    scanned = max((int(n) for n in re.findall(r"([0-9]+) commits? scanned", log)), default=0)
    if scanned < 1 or "partial scan" in log.lower() or "failed to scan" in log.lower():
        raise ValueError("Incomplete scan")
    if not isinstance(findings, list) or status != (42 if findings else 0):
        raise ValueError("Unexpected scanner result")
    return scanned, *evaluate(findings, authorized)


def main():
    import os
    try:
        status, report, log, manifest = sys.argv[1:]
        raw = Path(manifest).read_bytes()
        authorized = reviewed_ids(raw, os.environ.get("GALANT_REVIEWED_HISTORY_SHA256", ""))
        findings = json.loads(Path(report).read_text(encoding="utf-8"))
        # Gitleaks may serialize an empty slice as null.
        if findings is None:
            findings = []
        scanned, reviewed, pending, stale = validate_scan(
            int(status), findings, Path(log).read_text(encoding="utf-8", errors="replace"), authorized)
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("::error::History scan or approved manifest validation failed; review privately.") from None
    print(f"History scan: {scanned} commits; reviewed={reviewed}; unresolved={pending}; unused_reviews={stale}")
    if pending:
        raise SystemExit("::error::Unresolved history findings require private remediation.")
    print("History gate passed: no unresolved findings; historical reviewed findings are not erased.")


if __name__ == "__main__":
    main()
