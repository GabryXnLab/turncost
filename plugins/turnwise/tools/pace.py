#!/usr/bin/env python3
"""Wall-clock pace of recent sessions: where the time goes (builds, waits, reads, waiting for subagents, model).

    pace.py [--dir REPO] [--transcripts DIR] [--last N]

For the last N sessions (default 3): wall time of the orchestrator and of the subagents split by call category,
the subagents' share spent in builds and waits, mean duration per subagent type, and the longest calls.
A session that is slow is a cost even when it is cheap: this is the number to read next to usage.py.
A command run in the background is not a wait: the wait is the call that polls for it.
"""
import argparse, collections, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ccm_common as C

BUILD = ('cargo', 'build-test', 'gradle', 'flutter')


def analyze(path):
    uses, cats, long_calls, first, last = {}, collections.Counter(), [], None, None
    import json, re
    for line in open(path, errors='ignore'):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not d.get('timestamp'):
            continue
        x = C.ts(d['timestamp']); first = first or x; last = x
        m = d.get('message') or {}
        if not isinstance(m, dict) or not isinstance(m.get('content'), list):
            continue
        for c in m['content']:
            if not isinstance(c, dict):
                continue
            if c.get('type') == 'tool_use':
                uses[c['id']] = (x, c['name'], c.get('input') or {})
            elif c.get('type') == 'tool_result' and c.get('tool_use_id') in uses:
                x0, name, inp = uses.pop(c['tool_use_id'])
                # a heredoc body is text, not a command: "cargo test" inside a written script is not a build
                k = 'agents' if name in ('Agent', 'Task') else C.cat(name, dict(inp, command=re.sub(r'<<.*', '', inp.get('command', ''), flags=re.S)))
                cats[k] += x - x0
                if x - x0 > 180:
                    long_calls.append((x - x0, k, str(inp.get('command') or inp.get('description') or '')[:90].replace('\n', ' ')))
    return dict(wall=(last - first) if first else 0, cats=cats, long=long_calls)


def groups(c):
    g = dict(build=sum(c[k] for k in BUILD), waits=c['bash'] + c['wait'],
             reads=c['read'] + c['search'] + c['Read'] + c['Grep'] + c['Glob'], screen=c['screen'] + c['image'])
    g['other'] = sum(c.values()) - c['agents'] - sum(g.values())
    return g


def hrs(s):
    return f'{s / 3600:.1f}h'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir'); ap.add_argument('--transcripts'); ap.add_argument('--last', type=int, default=3)
    a = ap.parse_args()
    pdir = a.transcripts or C.project_dir(C.repo_root(a.dir))
    mw = sw = 0; mc, sc = collections.Counter(), collections.Counter(); kinds = collections.defaultdict(list); long_calls = []
    for path in C.sessions_of(pdir)[-a.last:]:
        m = analyze(path)
        mw += m['wall']; mc.update(m['cats']); long_calls += [(d, 'main', k, c) for d, k, c in m['long']]
        for f in C.subagent_files(path):
            s = analyze(f); t = C.agent_type(f)
            sw += s['wall']; sc.update(s['cats']); kinds[t].append(s['wall']); long_calls += [(d, t, k, c) for d, k, c in s['long']]
    if not mw:
        sys.exit(f'no sessions in {pdir}')
    for nm, w, c in (('main', mw, mc), ('subagents', sw, sc)):
        g = groups(c)
        rest = max(0, w - sum(g.values()) - c['agents'])
        print(f"last {a.last} sessions, {nm}: wall {hrs(w)} | " + ' '.join(f'{k} {hrs(v)}' for k, v in g.items())
              + f" | model+notifications {hrs(rest)}" + (f" | waiting for subagents {hrs(c['agents'])}" if nm == 'main' else ''))
    g = groups(sc)
    print(f"subagents in build+waits: {(g['build'] + g['waits']) / sw:.0%} of their wall time" if sw else 'no subagents')
    if kinds:
        print('mean duration per type:', ', '.join(f'{k} {len(v)}x {sum(v) / len(v) / 60:.0f}m' for k, v in sorted(kinds.items(), key=lambda i: -sum(i[1]))[:6]))
    for d, who, k, c in sorted(long_calls, reverse=True)[:5]:
        print(f'long {d / 60:.0f}m {who}/{k}: {c}')


if __name__ == '__main__':
    main()
