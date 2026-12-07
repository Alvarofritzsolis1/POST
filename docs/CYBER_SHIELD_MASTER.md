# CYBER SHIELD MASTER — candidate, not authorized for deployment

Consolidates R01–R09 and additional controls. Scope is source changes, not a certification.
References: https://asvs.owasp.org/ ; https://owasp.org/projects/api-security-project ;
https://docs.docker.com/engine/network/packet-filtering-firewalls/ ;
https://www.postgresql.org/docs/16/user-manag.html ;
https://genai.owasp.org/top-10-for-llm-applications-2026/

## Implemented in this candidate
- PostgreSQL shared admission control for login/recovery using existing database, additive table,
  independent transaction, bounded storage, HMAC keys, fixed-window quotas and fail-closed on DB errors.
  Local development uses existing local limiter. Valid login requests count in shared quota.
  Test proxy identity and shared-IP capacity before activation; fixed windows are not sliding windows.
- Additional same-origin browser validation for configured HTTPS public URL (existing CSRF retained).
  No Origin header is accepted for nonbrowser clients, subject to existing endpoint security.
- Reject mismatched image content and hard links in private file reads; JWT version type validation.
- Restrict session configuration and remove proxy server header; browser feature policy.
- Read-only DB privilege assessment; no privilege changes applied.

## Release checklist — not satisfied yet
| Domain | Gate |
|---|---|
| Auth | shared PostgreSQL concurrency and negative auth suite pass; admin MFA and session lifecycle reviewed |
| Tenant/works | every route inventoried; cross-org and cross-worksite tests pass |
| DB | separate migration/runtime credentials; grants and RLS validated on isolated restore |
| Files | all file readers and OCR paths reviewed; malware/sandbox plan validated |
| Meta | signed webhook and idempotency tests, actual page integration verified |
| AI | local Qwen and negative tool/egress tests; no access to privileged actions |
| Supply chain | dependencies, history secrets, SBOM, image scan and branch settings verified |
| VPS | authorized audit of SSH/firewalls/IPv4/IPv6/ports and effective container privileges |
| Recovery | encrypted off-host copy, measured restore and rollback |
| Operations | redacted event logs, alert delivery, independent review and exact SHA approved |

No merge, official version increment, or deployment. Review actual results, not number of files changed.
If upgrading a running installation, use existing verified-backup migration process. A previous
application version ignores the additive rate table; do not drop it during rollback.
Do not rotate credentials or change live SSH/firewall without console and recovery access.

## Additional master controls
- External actions pinned to verified commit SHAs in CI, dependency gate and both deployment workflows. Other workflows remain to be pinned.
- Mandatory history gate in CI with checksum-verified Gitleaks, full checkout history, no reports printed or uploaded. A failure must be investigated privately; unreachable/deleted refs are not covered.
- CodeQL workflow for Python, JS/TS and Actions; success of analysis alone does not establish zero alerts. Branch rules and alert review still require admin access.
- Dependabot weekly checks configured; updates require review and no auto-deploy.
- Static inventory script emits per-file unreviewed state and candidate routes, not a coverage claim.
- Optional age encryption export of verified backup with an externally held public key; no offsite destination configured, no real copy transferred or recovered.

## MASTER STABILITY RC2
- History gate distinguishes exit status 42 (potential findings) from scanner error/incomplete execution, and requires nonzero scanned commits. Uses a private temporary bare mirror, explicit empty ignore and disabled inline ignore markers. No finding data is published; aggregate counts only. Findings still block release.
- CI and Qwen concurrency groups include candidate SHA; an in-progress run for a different SHA is not intentionally cancelled by these groups. Do not treat prior SHA results as validation of the new SHA. Deployment concurrency is unchanged.
- The exact cause of the previous history failure was not visible; no claim of confirmed leaked credentials. The new scanner configuration itself requires real validation.

## MASTER STABILITY RC3 — legitimate authentication regression
- Prior isolated browser QA failed in JAVIERA after a legitimate login returned HTTP 429. Shared quota previously counted successful authentications until expiry.
- Shared login reservations are now released only after verified credentials and successful commit; one-use server-local ticket and original expiry prevent duplicate release or decrement of a later window. Failed logins and password-recovery requests retain their quota.
- New PostgreSQL test exercises 15 successful reservations and confirms failed attempts remain counted and duplicate release does not erase them. Release errors conservatively retain quota.
- Full QA for this exact commit still required. No security gate disabled, no deployment.

## MASTER — automatic deployment reliability
- Existing main baseline was verified by run 47837714160 (actual updater succeeded and reported expected SHA, frontend assets, isolated backup restore, Qwen 2B check).
- Both deployment workflows allow a longer bounded deployment window, SSH keepalives, unique secure bootstrap file, and recheck exact main SHA immediately before migration.
- VPS updater serializes itself using flock, verifies Docker availability, separates image pulls from builds, and restores only the checkout if a preflight/build fails before touching runtime. Rollback verifies the previous exact SHA and includes the private Calc service.
- Backup now occurs after application writers stop and before migration; this increases the maintenance window but avoids inconsistent DB/file backups. Database migrations remain additive; no automatic destructive data restoration.
- Contract assertions extended. CI, actual VPS validation and private review of 11 potential history findings remain release blockers. No production settings changed.

## MASTER — private history remediation diagnostics
- Gitleaks confirmed 11 potential findings, not confirmed live credentials. New diagnostics report only counts by reachability in main, candidate, other refs, unknown, plus test-path indicator. No finding is exempted, and no raw report is uploaded.
- A local Linux-only script scripts/cyber-shield-private-review.sh reproduces the pinned scan on an up-to-date clone and saves a redacted report in a private directory outside the repository. Review with the repository owner; rotate real credentials before considering coordinated history cleanup. Do not share the report publicly.
- Added synthetic tests of the count-only classification and cleaned up the deploy contract assertion. No changes to actual VPS credentials or history; the release remains blocked on any unresolved finding.

## MASTER — business validation regression
- Full backend run 47850544159 reported 1936 passed, 4 failed, 3 skipped. All four failures were the same gate-movement future-date validation assertion: generic 422 error redaction removed the static business message. The fix preserves only explicitly allowlisted static messages through Pydantic custom codes; unknown errors stay redacted. New synthetic tests check message preservation and no input/context reflection.
- History run 47854916786 reported 11 potential findings: 7 reachable from main, 4 other refs, 0 exclusive to the candidate; 8 test-path indicators overlap these groups. No finding was exempted or confirmed harmless. Private remediation remains a release blocker.
- Earlier legitimate login regression: isolated QA passed at RC3 (run 47852724709). This does not certify the newer commit. No VPS deployment performed.

## MASTER — reviewed-history remediation policy
- Research identified that a permanently empty ignore policy blocks even independently remediated findings forever. The new gate scans unchanged, then compares exact SHA-256 fingerprint identifiers against an empty-by-default review manifest whose nonempty contents must match an administrator-authorized repository variable digest. No broad rule/path/commit exclusions, no automatic enrollment, no raw report or fingerprint disclosure. Unreviewed findings still fail.
- Eight synthetic tests exercise clean, unresolved, tampered, duplicate, incomplete and unapproved manifest outcomes. Added a targeted backend regression stage before the full suite. No tests removed.
- Instructions: docs/CYBER_SHIELD_PRIVATE_REMEDIATION.md. The 11 actual findings remain unresolved; private source inspection and administrator approval are unavailable to this connector. No VPS modification, merge or deployment.
