#!/usr/bin/env bash
# Run on a trusted Linux x86_64 workstation, not a public CI runner.
# No upload, no history rewrite, no credential changes.
set -Eeuo pipefail
umask 077
repo="$(git rev-parse --show-toplevel)"
out="$(mktemp -d "${HOME}/galant-private-review.XXXXXXXX")"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz -o "$tmp/tool.tar.gz"
echo "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb  $tmp/tool.tar.gz" | sha256sum -c - >/dev/null
tar -xzf "$tmp/tool.tar.gz" -C "$tmp" gitleaks
git clone --quiet --mirror --no-local "$repo" "$tmp/repo.git" >"$tmp/mirror.log" 2>&1
git -C "$tmp/repo.git" remote set-url origin https://github.com/Alvarofritzsolis1/POST.git
printf 'title = "GALANT history gate"\n[extend]\nuseDefault = true\n' > "$tmp/policy.toml"
touch "$tmp/empty.ignore"
cd "$tmp"
set +e
./gitleaks git "$tmp/repo.git" --config "$tmp/policy.toml" --gitleaks-ignore-path "$tmp/empty.ignore" \
  --ignore-gitleaks-allow --log-opts="--all" --redact=100 --no-banner --exit-code 42 \
  --report-format json --report-path "$out/private-report.json" >"$out/private-scan.log" 2>&1
status=$?
set -e
chmod 600 "$out"/*
printf 'Private local report: %s\nScanner status: %s\n' "$out" "$status"
echo "Never upload or paste this report. Review locally and remediate with repository owner."
exit "$status"
