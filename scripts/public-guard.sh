#!/usr/bin/env bash
# Every tracked file of this repo is public. Fails (exit 1) if the build-kit public-sync scanner finds anything on HEAD,
# also with the personal patterns when PUBLIC_SYNC_PATTERNS_FILE is set. Exit 2: scanner not available.
# The scanner is the public-sync tool of the build-kit project (public-sync/sync.py); BUILD_KIT_DIR points at a checkout of it.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
sync="${BUILD_KIT_DIR:-$HOME/repos/build-kit}/public-sync/sync.py"
[ -r "$sync" ] || { echo "scanner not found: set BUILD_KIT_DIR to a build-kit checkout" >&2; exit 2; }
scan() { python3 "$sync" scan HEAD "$@" 2>/dev/null | grep -cE '^\| `'; }
n=$(scan)
if [ -n "${PUBLIC_SYNC_PATTERNS_FILE:-}" ] && [ -r "$PUBLIC_SYNC_PATTERNS_FILE" ]; then
  n=$(( n + $(scan --extra-patterns "$PUBLIC_SYNC_PATTERNS_FILE") ))
fi
[ -z "$(git status --porcelain --untracked-files=no)" ] || echo "note: uncommitted changes are not scanned (HEAD only)" >&2
echo "public-guard: $n finding(s)"
[ "$n" -eq 0 ]
