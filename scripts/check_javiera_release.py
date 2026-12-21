#!/usr/bin/env python3
"""Reject revisions that would publish unrelated application changes with Javiera."""
from fnmatch import fnmatchcase
import os
import re
import subprocess
import sys


JAVIERA_PATHS = (
    "apps/backend/app/javiera_*.py",
    "apps/backend/app/migrations/javiera_*.py",
    "apps/backend/tests/test_javiera_*.py",
    "apps/frontend/src/Javiera*.tsx",
    "apps/frontend/src/javiera-*.css",
    "apps/frontend/src/javiera-*.ts",
    "docs/JAVIERA_*.md",
    "scripts/javiera_*.py",
    "scripts/qa_javiera_*.py",
    "scripts/test_javiera_*.py",
)
# These exact shared-file changes integrate Javiera from the reviewed PRs
# already in main. Future changes to these files require a new review.
REVIEWED_SHARED = {
    "apps/backend/app/cli.py": "76a0af44c5d961d2c79856442f0e75d89ab75d55",
    "apps/backend/app/main.py": "39f12b8624c13af0423fc10e3df20eaf1235225e",
    "apps/backend/tests/test_contractor_directory.py": "2c50c8ffc870608e75a38cf81c5f04ec01ed91e5",
    "apps/backend/tests/test_labor_release.py": "234bd5a5534cb8b01a547332cfefb02d4882fcd2",
    "apps/backend/tests/test_network.py": "556cfea8126206f6b816ef65846cca8b693110b3",
    "apps/frontend/vercel.json": "1616a6b998fea88a1d779820ec4b817de272f511",
}
DEPLOYMENT_PATHS = {
    ".github/workflows/ci.yml",
    ".github/workflows/deploy-preview.yml",
    ".github/workflows/galant-deploy-manual.yml",
    "apps/backend/Dockerfile",
    "apps/backend/app/network_chiletrabajos_api.py",
    "apps/backend/tests/test_network_chiletrabajos.py",
    "docker-compose.preview.yml",
    "docs/COORDINACION_PUBLICACIONES.md",
    "scripts/check_javiera_release.py",
    "scripts/enable-chiletrabajos.sh",
    "scripts/qa_manual_deploy_contract.py",
    "scripts/test_javiera_release_scope.py",
    "scripts/update-preview.sh",
}
# These trees are installed only by the separate systemd worker synchronizer.
# A Javiera release never runs that synchronizer or opens the employer portal.
HELD_WORKER_PATHS = ("tools/chilebot-local/", "tools/chiletrabajos-server/")


def check(previous: str, target: str) -> list[str]:
    if not all(re.fullmatch(r"[0-9a-f]{40}", ref) for ref in (previous, target)):
        raise ValueError("La comprobación de Javiera requiere dos SHA completos.")
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "-z", previous, target, "--"]
    )
    rejected = []
    for name in filter(None, changed.split(b"\0")):
        path = os.fsdecode(name)
        if path in DEPLOYMENT_PATHS or path.startswith(HELD_WORKER_PATHS):
            continue
        if any(fnmatchcase(path, pattern) for pattern in JAVIERA_PATHS):
            continue
        reviewed = REVIEWED_SHARED.get(path)
        if reviewed:
            entry = subprocess.check_output(["git", "ls-tree", target, "--", path])
            if entry.startswith(f"100644 blob {reviewed}\t".encode()):
                continue
        rejected.append(path)
    return rejected


if __name__ == "__main__":
    rejected_paths = check(*sys.argv[1:])
    if rejected_paths:
        sys.exit("La publicación independiente incluye cambios ajenos a Javiera: "
                 + ", ".join(repr(path) for path in rejected_paths))
    print("JAVIERA_RELEASE_SCOPE=verified")
