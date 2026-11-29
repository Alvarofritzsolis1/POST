#!/usr/bin/env python3
"""Validate the merged PR tree against the exact base; no deployment side effects."""
import argparse
from release_coordinator import check_release_diff, git_source, release_versions, run

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--branch", required=True)
    args = p.parse_args()
    changed = run("git", "diff", "--name-only", args.base, "HEAD").splitlines()
    old = release_versions(git_source(args.base))
    new = release_versions(git_source("HEAD"))
    parent = run("git", "show", "-s", "--format=%P", args.head)
    try:
        is_release = check_release_diff(old, new, args.branch, changed, parent, args.base)
    except ValueError as exc:
        p.exit(1, str(exc) + "\n")
    print("Publicación central válida." if is_release else "Cambio funcional sin numeración.")

if __name__ == "__main__":
    main()
