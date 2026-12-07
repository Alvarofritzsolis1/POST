# Private historical secret remediation

The history scanner still scans all reachable refs, with inline ignores disabled.
It never publishes the raw report. The manifest is empty by default; no historical
finding has been approved merely because it occurred in tests or predates MASTER.

1. On an authorized trusted Linux x86_64 machine, use an up-to-date full clone
   (fetch all relevant branches and tags; no shallow clone) and run
   `bash scripts/cyber-shield-private-review.sh`. Exit 42 means potential findings.
   Keep the report outside the repository with restricted permissions.
2. Review each finding locally. A real or uncertain credential must be revoked or
   rotated with its provider and affected services updated. Never test a candidate
   credential against external systems. A synthetic fixture must have documented
   evidence that it cannot authenticate. Non-revocable sensitive data requires
   coordinated removal rather than approval.
3. Record evidence in a private incident register, with a non-sensitive reference.
   Compute SHA-256 of the exact UTF-8 Fingerprint string from the redacted report.
   Add only its digest, decision (verified_synthetic or credential_revoked_or_rotated),
   and opaque review_id to security/history-reviewed.json. Never add a raw fingerprint,
   path, report, credential, or evidence content to public Git.
4. An independent authorized repository administrator verifies the actual evidence
   and exact manifest bytes, then configures repository Actions variable
   GALANT_REVIEWED_HISTORY_SHA256 to the output of
   `sha256sum security/history-reviewed.json` (first field only). No automatic
   enrollment, no blanket allowlist. Restrict workflow and policy changes with
   required reviews/rulesets. This variable is a checksum, not a secret.
5. Run CI. All unresolved findings, malformed manifests, scanner errors, duplicate
   fingerprints, and incomplete scans fail closed. Previously approved findings are
   counted separately, not removed from the scan. New fingerprints still fail.
   An unused approval is reported for review. The digest is independent of code
   review but cannot replace branch protection or owner verification.
6. Only after every applicable check passes for the exact SHA may the centralized
   publication process integrate it into main and initiate automatic deployment.

No approval is populated by this change. The 11 findings are still unresolved until
the owner performs the private review. No credentials or history changed.
