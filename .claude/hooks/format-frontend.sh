#!/usr/bin/env bash
# PostToolUse hook: auto-format frontend TS/TSX files after Edit/Write.
# Claude Code passes JSON on stdin; the file path is at .tool_input.file_path.
# The `if` condition in settings.json already scopes us to frontend/**/*.{ts,tsx}.

set -u

input=$(cat)
file_path=$(printf '%s' "$input" | jq -r '.tool_input.file_path // empty' 2>/dev/null)

[ -z "$file_path" ] && exit 0
[ -f "$file_path" ] || exit 0

# If pnpm / the workspace isn't set up yet, do nothing.
command -v pnpm >/dev/null 2>&1 || exit 0

pnpm --filter frontend exec prettier --write "$file_path" >/dev/null 2>&1 || true
pnpm --filter frontend exec eslint --fix "$file_path" >/dev/null 2>&1 || true

exit 0
