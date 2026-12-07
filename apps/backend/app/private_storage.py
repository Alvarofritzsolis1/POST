"""Constrain private file reads to the authenticated organization's storage."""
from pathlib import Path


def private_file(root, org_id, location, *, subdirectory=None):
    try:
        root = Path(root).resolve()
        # Organization identifiers must be a single ordinary path component.
        if not isinstance(org_id, str) or not org_id or Path(org_id).name != org_id or org_id in {".", ".."}:
            return None
        scope = root / org_id
        if subdirectory is not None:
            if subdirectory != "network":
                return None
            scope = scope / subdirectory
        if scope.resolve() != scope:
            return None
        path = Path(location).absolute()
        if not path.is_relative_to(scope) or ".." in path.parts:
            return None
        resolved = path.resolve(strict=True)
        if resolved != path or not resolved.is_relative_to(scope):
            return None
        # Reject hard-linked files as well; no legitimate upload creates one.
        return resolved if resolved.is_file() and resolved.stat().st_nlink == 1 else None
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
