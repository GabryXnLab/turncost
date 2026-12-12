#!/usr/bin/env python3
"""PreToolUse on the Agent tool: a subagent with no model decided runs on the orchestrator's model, the most expensive one.
Measured on a 30-day transcript set: 86 general-purpose subagents on the top model were more than half of all subagent tokens,
even for mechanical work. The call is blocked until the model is chosen: either the agent definition fixes it (`model:` in
the frontmatter) or the call passes it. Built-in types with their own model (fork, Explore, ...) pass.

Second rule: a call that raises the model above the agent definition's (a `sonnet` implementer called as `opus`) wants a line
"Why opus: ..." in the prompt. Measured: 12 opus implementers = 52 $ of 69 on items that already had a contract (sonnet: about
1.1 $ per agent). Since the 30-day measurement it is a warning, not a block: of 58 blocks the model changed twice, and every other
time it cost one turn at ~124k context (docs/MEASUREMENTS.md).
"""
import json, os, re, sys

try:
    data = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
inp = data.get('tool_input') or {}
atype = inp.get('subagent_type') or 'general-purpose'
if atype in ('fork', 'Explore', 'statusline-setup', 'claude-code-guide'):
    sys.exit(0)  # these inherit or define their own model
RANK = {'haiku': 0, 'sonnet': 1, 'opus': 2}  # only known tiers are compared: an unknown model is not judged


def defined_model():
    name = atype.split(':')[-1]
    dirs = [os.path.join(os.environ.get('CLAUDE_PROJECT_DIR', data.get('cwd') or '.'), '.claude', 'agents'),
            os.path.expanduser(os.path.join(os.environ.get('CLAUDE_CONFIG_DIR') or '~/.claude', 'agents')),
            os.path.join(os.environ.get('CLAUDE_PLUGIN_ROOT', ''), 'agents')]
    for d in dirs:
        p = os.path.join(d, name + '.md')
        if os.path.exists(p):
            head = open(p, encoding='utf-8').read().split('---')
            m = re.search(r'^model:\s*(\S+)', head[1] if len(head) > 2 else '', re.M)
            return m.group(1) if m else None
    return None


def say(text):
    if text:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': text}}))
    sys.exit(0)


try:
    defined = defined_model()
except Exception:
    sys.exit(0)
asked = inp.get('model')
if asked:
    warn = None
    if asked in RANK and defined in RANK and RANK[asked] > RANK[defined] and not re.search(rf'why\s+{asked}\s*:', inp.get('prompt') or '', re.I):
        warn = (f"[model-guard] «{atype}» is defined as `{defined}` and the call asks for `{asked}`, which costs more. The call goes ahead. "
                f"An item with a written contract normally stays on the definition's model; go higher for an unknown cause, a new core "
                f"or a new contract, and say why with a line `Why {asked}: ...` in the prompt.")
    say(warn)
if defined:
    sys.exit(0)
sys.stderr.write(
    f"Subagent «{atype}» has no model: it would use the orchestrator's, the most expensive, and mechanical work does not need it. "
    "Repeat the call with `model` (criteria in docs/RECIPE.md §5):\n"
    "- \"haiku\": search, locate, documents from given facts, logs, summaries; not code to compile and fix in a loop;\n"
    "- \"sonnet\" (default): implementation with a clear contract or cause, targeted fixes, tests, wiring, porting;\n"
    "- \"opus\": diagnosis with an unknown cause, new core or contracts, delicate design or review.\n")
sys.exit(2)
