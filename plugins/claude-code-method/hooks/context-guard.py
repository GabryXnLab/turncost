#!/usr/bin/env python3
"""PostToolUse / PostToolUseFailure hook: context size and consumption anomalies, for the orchestrator and subagents.

Why it exists: in one measured session the orchestrator made 1047 turns without compacting, context up to 906k, mean 527k
per turn = 552M tokens re-read from cache (docs/MEASUREMENTS.md). The model does not notice how full it is: this hook
tells it, at fixed thresholds, until it wraps up. In subagents it flags repeated identical builds, wait loops and
commands failing in series (almost always the symptom of an underlying problem).

Only what the orchestrator can act on reaches it: subagents at their context threshold and "4 failed commands in a row".

Never blocks: an error here exits 0 silently. State lives in $CLAUDE_PLUGIN_DATA (or ~/.cache/claude-code-method).
"""
import json, os, re, sys, time

STATE_DIR = os.environ.get('CLAUDE_PLUGIN_DATA') or os.path.expanduser('~/.cache/claude-code-method')
USAGE = os.path.join(os.environ.get('CLAUDE_PLUGIN_ROOT', '<plugin>'), 'tools', 'usage.py')
# (threshold in tokens, repeat every N calls, message)
MAIN_LEVELS = [
    (150_000, 0, "context at {k}k. From here: delegate searches to an explorer subagent, builds and merges to subagents; "
                 "no whole-file reads."),
    (250_000, 15, "context at {k}k: finish the item in progress, commit it and prepare the handoff (handoff skill). "
                  "Do not start new items in this session."),
    (350_000, 1, "context at {k}k, past the limit: every turn now costs more than the work it produces. Close now with the "
                 "handoff skill (state + resume prompt) and tell the user."),
]
SUB_LEVELS = {
    'haiku': [(80_000, 10, "context at {k}k: above 100k Haiku costs 5x as much. Answer now with what you have (partial result, declared as such).")],
    # The 150k text used to say "close the item and report": 3 of 15 sampled subagents then handed back unstarted or half-done
    # work citing the guard. Work begun is finished, work not begun is listed.
    'other': [(150_000, 20, "context at {k}k: finish and commit the item in progress, do not start new ones; "
                            "in the report list the remaining items, the main agent reassigns them."),
              (250_000, 1, "context at {k}k, past the limit: commit what is green and report now, partial, listing what is missing.")],
}
BUILD_RE = re.compile(r'cargo (build|test|check|clippy|run)|gradle|\bflutter (build|test|analyze)|\bdart (test|analyze)|'
                      r'\bjest\b|\btsc\b|\bvitest\b|\bpytest\b|(pnpm|npm|yarn) (run )?(test|build|lint|type)|verify\.sh|xcodebuild|go (build|test)')
SCREEN_RE = re.compile(r'\badb\b|screencap|xdotool|Xvfb|xwd|scrot|import -window|screenshot|x11grab|DISPLAY=:')
EDIT_TOOLS = {'Edit', 'Write', 'MultiEdit', 'NotebookEdit'}
FAILS_MSG = "4 failed commands in a row: stop and find the common cause before the fifth."
SLEEP_RE = re.compile(r'(?:^|[;&|]\s*)sleep\s+(\d+(?:\.\d+)?)([smhd]?)')


def long_sleep(cmd):
    """True if there is a sleep of at least 10 s: the short pauses of screen tests are not build waits
    (measured: 9 of 15 firings were legitimate short pauses)."""
    mult = {'': 1, 's': 1, 'm': 60, 'h': 3600, 'd': 86400}
    return any(float(n) * mult[u] >= 10 for n, u in SLEEP_RE.findall(cmd))


def context_tokens(path):
    """Context of the assistant's last turn, from the tail of the transcript (written late: fine for thresholds)."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 400_000))
            lines = f.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return None, None
    for line in reversed(lines):
        if '"usage"' not in line or '"assistant"' not in line:
            continue
        try:
            m = json.loads(line).get('message') or {}
        except ValueError:
            continue
        u = m.get('usage') or {}
        n = u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0) + u.get('cache_creation_input_tokens', 0)
        if n:
            return n, m.get('model') or ''
    return None, None


def main():
    data = json.load(sys.stdin)
    state_dir = os.environ.get('CCM_STATE_DIR') or STATE_DIR
    sid = data.get('session_id') or 'x'
    aid = data.get('agent_id')
    tpath = data.get('transcript_path') or ''
    if aid and not os.path.basename(tpath).startswith('agent-'):
        tpath = os.path.join(os.path.dirname(tpath), sid, 'subagents', f'agent-{aid}.jsonl')
    os.makedirs(state_dir, exist_ok=True)
    spath = os.path.join(state_dir, f'{sid}.{aid or "main"}.json')
    try:
        st = json.load(open(spath))
    except (OSError, ValueError):
        st = {'n': 0, 'fired': {}, 'builds': {}, 'nbuild': 0, 'sleeps': 0, 'fails': 0, 'logpos': 0}
    st['n'] += 1
    notes, anomalies, ctx_relay = [], [], []

    tok, model = context_tokens(tpath)
    if tok:
        levels = MAIN_LEVELS if not aid else SUB_LEVELS['haiku' if 'haiku' in (model or '') else 'other']
        hit = [lv for lv in levels if tok >= lv[0]]
        if hit:
            thr, every, msg = hit[-1]
            last = st['fired'].get(str(thr))
            if last is None or (every and st['n'] - last >= every):
                st['fired'][str(thr)] = st['n']
                notes.append(msg.format(k=tok // 1000))
                if aid:
                    ctx_relay.append(msg.format(k=tok // 1000))

    tool = data.get('tool_name') or ''
    cmd = (data.get('tool_input') or {}).get('command', '') if tool == 'Bash' else ''
    if tool in EDIT_TOOLS:
        st['builds'] = {}
    # A "N reads in a row with no edit" warning used to live here. Removed after a 30-day measurement (729 sessions, 2726
    # subagents, 1556 firings): 63% fired for nothing (read-only roles, screenshots, writes through Bash), and the chance of
    # an edit within 3 calls was 50% after the warning against 49% without (docs/MEASUREMENTS.md).
    if cmd and BUILD_RE.search(cmd):
        st['nbuild'] += 1
        key = re.sub(r'\s+', ' ', cmd.strip())[:200]
        st['builds'][key] = st['builds'].get(key, 0) + 1
        if st['builds'][key] == 3:
            anomalies.append(f"the same build/test for the 3rd time with no edit in between: «{key[:90]}». "
                             "Re-running does not change the outcome: read the error, or stop and report.")
        if st['nbuild'] in (12, 25, 40):
            anomalies.append(f"{st['nbuild']} builds/tests run: is the edit-compile loop too tight? Fix every error in an output before recompiling.")
    if cmd and (re.search(r'(^|[;&|]\s*)until ', cmd) or long_sleep(cmd)) and not SCREEN_RE.search(cmd):
        st['sleeps'] += 1
        if st['sleeps'] == 3:
            anomalies.append("third sleep/until wait: run builds in the foreground with the Bash timeout parameter (timeout: 600000); "
                             "beyond 600 s a single wait at a time, after iterating with the faster check (compile/analyze).")
    st['fails'] = st['fails'] + 1 if data.get('hook_event_name') == 'PostToolUseFailure' else 0
    if st['fails'] == 4:
        anomalies.append(FAILS_MSG)

    notes += anomalies
    # Subagent anomalies other than these stay with the subagent (measured: 972 relays in 276 sessions, no visible effect).
    relay = ctx_relay + [x for x in anomalies if x == FAILS_MSG]
    if aid and relay:
        with open(os.path.join(state_dir, f'{sid}.anomalies'), 'a') as f:
            for x in relay:
                f.write(json.dumps({'t': int(time.time()), 'agent': data.get('agent_type') or aid, 'id': aid, 'ctx': tok, 'msg': x}) + '\n')
    if not aid:
        try:
            with open(os.path.join(state_dir, f'{sid}.anomalies')) as f:
                f.seek(st['logpos']); new = f.read(); st['logpos'] = f.tell()
        except OSError:
            new = ''
        rows = [json.loads(l) for l in new.splitlines() if l.strip()]
        if rows:
            notes.append(f"subagents to follow (detail: `python3 {USAGE}`):\n" + '\n'.join(
                f"- {r['agent']} ({(r.get('ctx') or 0) // 1000}k): {r['msg']}" for r in rows[-6:]))
    json.dump(st, open(spath, 'w'))
    if notes:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': data.get('hook_event_name') or 'PostToolUse',
                                                 'additionalContext': '[context-guard] ' + '\n'.join(notes)}}))


try:
    main()
except Exception:
    pass
sys.exit(0)
