#!/usr/bin/env bash
# End-to-end check: validate, install the plugin from a clean copy into an isolated config dir, run the hooks' tests and
# the analysis tools on the synthetic transcripts. Does not touch your real ~/.claude and does not call the model.
set -euo pipefail
cd "$(dirname "$0")/.."
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
git ls-files -z | xargs -0 -I{} cp --parents {} "$T" 2>/dev/null || cp -r . "$T"      # clean copy of tracked files
export CLAUDE_CONFIG_DIR="$T/config"; mkdir -p "$CLAUDE_CONFIG_DIR"
echo "== validate";  claude plugin validate "$T"
echo "== install";   claude plugin marketplace add "$T" && claude plugin install claude-code-method@claude-code-method
claude plugin list | grep -A3 claude-code-method
claude plugin details claude-code-method | sed -n '1,25p'
unset CLAUDE_CONFIG_DIR
echo "== hook tests"; python3 tests/test_hooks.py
X=examples/fake-transcripts/demo; P=plugins/claude-code-method/tools
echo "== usage";  python3 $P/usage.py --transcripts $X
echo "== list";   python3 $P/usage.py --transcripts $X --list
echo "== agent";  python3 $P/usage.py --transcripts $X 11111111 --agent b2 | head -4
echo "== cost";   python3 $P/usage.py --transcripts $X --cost
echo "== pace";   python3 $P/pace.py --transcripts $X
echo "== builds"; python3 $P/build_times.py --transcripts $X
echo "== audit";  python3 $P/audit.py examples/fake-project --transcripts $X --sessions 3
echo "== bench report"; python3 $P/bench.py report examples/bench-results-synthetic.jsonl | tail -4
echo "== bench check (toy task, no model call)"
S=$(mktemp -d); bash examples/toy-task/make_toy_repo.sh "$S/t" >/dev/null && mkdir -p "$S/t/bench" && cp $P/bench/configs.json "$S/t/bench/" && CCM_BENCH_DIR="$S/t/bench" python3 $P/bench.py check
echo "ALL OK"
