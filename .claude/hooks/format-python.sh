#!/usr/bin/env bash
# PostToolUse hook: auto-format Python files after Edit/Write.
# Claude Code passes JSON on stdin; the file path is at .tool_input.file_path.
# The `if` condition in settings.json already scopes us to backend/**/*.py.

set -u

input=$(cat)
file_path=$(printf '%s' "$input" | jq -r '.tool_input.file_path // empty' 2>/dev/null)

[ -z "$file_path" ] && exit 0
[ -f "$file_path" ] || exit 0

# If uv isn't installed yet (pre-scaffold), do nothing — don't fail loudly.
command -v uv >/dev/null 2>&1 || exit 0

uv run ruff format "$file_path" >/dev/null 2>&1 || true
uv run ruff check --fix "$file_path" >/dev/null 2>&1 || true

exit 0
