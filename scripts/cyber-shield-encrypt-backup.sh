#!/usr/bin/env bash
# Export a verified backup using a separately held age public recipient.
# No network access, no deletion of originals.
set -Eeuo pipefail
umask 077
source_dir="$(realpath -e "${1:?Verified backup directory required}")"
recipient_file="$(realpath -e "${2:?Age public recipient file required}")"
output="${3:?New encrypted output file required}"
command -v age >/dev/null
[[ -d "$source_dir" && -f "$source_dir/SHA256SUMS" ]]
[[ ! -e "$output" && ! -L "$output" ]]
output_dir="$(realpath -e "$(dirname "$output")")"
[[ "$output_dir/" != "$source_dir/"* ]]
(cd "$source_dir" && sha256sum --check --strict SHA256SUMS >/dev/null)
tmp="$(mktemp "$output_dir/.galant-encrypted-XXXXXXXX")"
trap 'rm -f -- "$tmp"' EXIT
tar -C "$source_dir" -cf - . | age -R "$recipient_file" -o "$tmp"
test -s "$tmp"
ln -- "$tmp" "$output"
echo "Encrypted backup created. Transfer separately and test decryption/restore offline."
