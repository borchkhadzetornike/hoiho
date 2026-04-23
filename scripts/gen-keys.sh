#!/usr/bin/env bash
# scripts/gen-keys.sh — copy .env.example to .env and fill in real
# values for HOIHO_SECRET_KEY + HOIHO_DB_ENCRYPTION_KEY.
#
# Idempotent: refuses to overwrite an existing .env so you don't lose
# an admin password or registered-cluster ciphertexts by accident.
#
# Uses openssl (always-there on macOS / Linux / Git Bash on Windows).
# No Python / Node / cryptography dependency — a cloner with Docker +
# Git can run this.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
cd "$ROOT"

command -v openssl >/dev/null || {
  echo "!! openssl not found. Install openssl, or set the keys by hand:" >&2
  echo "   - HOIHO_SECRET_KEY: any 32+ byte urlsafe-base64 string" >&2
  echo "   - HOIHO_DB_ENCRYPTION_KEY: 32 bytes urlsafe-base64 (Fernet-compatible)" >&2
  exit 1
}

if [[ -f .env ]]; then
  echo "!! .env already exists. Refusing to overwrite." >&2
  echo "   rm .env && re-run if you really want fresh keys." >&2
  echo "   Note: rotating HOIHO_DB_ENCRYPTION_KEY breaks every stored" >&2
  echo "   cluster credential (see docs/runbooks/crypto-key-rotation.md)." >&2
  exit 1
fi

cp .env.example .env

# HOIHO_SECRET_KEY — slice-2 session-cookie signing. `token_urlsafe`-shaped:
# urlsafe-base64 of 32 random bytes, no padding. openssl emits std base64
# with +/ and `=`; translate to urlsafe and strip padding.
SECRET_KEY="$(openssl rand -base64 32 | tr '+/' '-_' | tr -d '=\n')"

# HOIHO_DB_ENCRYPTION_KEY — Fernet key. 32 bytes urlsafe-base64 WITH
# padding (Fernet's base64 decoder requires it).
FERNET_KEY="$(openssl rand -base64 32 | tr '+/' '-_' | tr -d '\n')"

# In-place sed differs between GNU and BSD; go via a temp file.
tmp="$(mktemp)"
sed -e "s|HOIHO_SECRET_KEY=.*|HOIHO_SECRET_KEY=${SECRET_KEY}|" \
    -e "s|HOIHO_DB_ENCRYPTION_KEY=.*|HOIHO_DB_ENCRYPTION_KEY=${FERNET_KEY}|" \
    .env > "$tmp"
mv "$tmp" .env

echo "wrote fresh .env with generated HOIHO_SECRET_KEY + HOIHO_DB_ENCRYPTION_KEY."
echo "next: docker compose up -d --wait"
