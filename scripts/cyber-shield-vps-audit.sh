#!/usr/bin/env bash
# Read-only local inventory. No secrets, raw logs, remote scans or changes.
set -u
echo "GALANT CYBER SHIELD - local infrastructure audit"
check() {
  local label="$1"; shift
  if "$@" >/dev/null 2>&1; then printf '%s: OK\n' "$label"
  else printf '%s: REVIEW_OR_UNAVAILABLE\n' "$label"; fi
}
check "Docker reachable" docker info
check "SSH configuration syntax" sshd -t
check "Firewall active (UFW)" bash -c 'LC_ALL=C ufw status | grep -q "^Status: active"'
check "Automatic security upgrades enabled" systemctl is-enabled unattended-upgrades
check "Automatic security upgrades timer enabled" systemctl is-enabled apt-daily-upgrade.timer
check "Fail2ban active (if used)" systemctl is-active fail2ban
echo "Listening sockets count (TCP, local only):"
if command -v ss >/dev/null; then ss -H -ltn | wc -l; else echo "UNKNOWN"; fi
echo "Container port publication count (not a reachability test):"
if docker info >/dev/null 2>&1; then docker ps --format '{{.Ports}}' | grep -c -- '->' || true; else echo "UNKNOWN"; fi
echo "Manual verification required: SSH effective policy, IPv4/IPv6 exposure, Docker NAT, TLS, database privileges, off-host backups and restoration."
echo "This inventory is not a security certification."
