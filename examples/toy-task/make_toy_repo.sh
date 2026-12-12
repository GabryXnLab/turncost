#!/usr/bin/env bash
# Builds a tiny git repo (two commits) and the matching bench task, so `bench.py check` and `bench.py run --dry-run`
# can be tried without any real project. Usage: make_toy_repo.sh DIR   (DIR must not exist)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; dir="$1"; [ -e "$dir" ] && { echo "$dir exists" >&2; exit 1; }
mkdir -p "$dir/toy/tests" "$dir/bench/tasks" && cd "$dir/toy"
git init -q -b main && git config user.email demo@example.com && git config user.name demo
printf 'def words(s):\n    return s.split()\n' > slug.py
git add . && git commit -qm "initial: words()"
printf 'def words(s):\n    return s.split()\n\n\ndef slugify(s):\n    return "-".join(w.lower() for w in words(s))\n' > slug.py
cat > tests/test_slug.py <<'PY'
import unittest, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from slug import slugify

class T(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Hello Big World"), "hello-big-world")
unittest.main() if __name__ == "__main__" else None
PY
git add . && git commit -qm "add slugify() with a test"
python3 "$here/../../plugins/claude-code-method/tools/bench.py" create --repo "$dir/toy" --commit HEAD --id toy-slugify \
  --command 'python3 -m unittest discover -s tests' \
  --request 'In slug.py add slugify(s): lower-case the words of s (use words()) and join them with "-". Add no dependency.' \
  --out "$dir/bench/tasks/toy-slugify.json"
