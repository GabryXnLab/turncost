#!/usr/bin/env python3
"""Cost and waste report for a Claude Code session: orchestrator and subagents, from the transcripts.

    usage.py [--dir REPO]                       latest session of the repo (default: the git repo of the cwd)
    usage.py SESSION_ID [--dir REPO]            a given session (a prefix is enough)
    usage.py SESSION_ID --cost                  total cost only, in $
    usage.py SESSION_ID --agent ID|main [--from N --to M]   call sequence of one agent
    usage.py --list [N] [--dir REPO]            last N sessions (default 10) with cost and peak context
    usage.py --transcripts DIR ...              read DIR directly instead of ~/.claude/projects/<repo>
    usage.py ... --prices prices.json           override the price table ({"opus": [in, out, cache_read, cache_write]})

Cost is "API-equivalent dollars" from the price table in ccm_common.py: for comparing sessions, not an invoice.
Cost law behind the report: cost = turns x context (every turn re-reads the whole context).
"""
import argparse, collections, glob, os, sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ccm_common as C


def hit(turns):
    r = sum(u.get('cache_read_input_tokens', 0) for _, u, _ in turns)
    t = sum(u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0) + u.get('cache_creation_input_tokens', 0) for _, u, _ in turns)
    return 100 * r / t if t else 0


def anomalies(calls, main, name=''):
    out, streak, best, builds, nb, sleeps, fails, worst_fail = [], 0, 0, collections.Counter(), 0, 0, 0, 0
    rep, prev = collections.Counter(), None
    import re
    for c in calls:
        k = C.cat(c['name'], c['inp'])
        cmd = c['inp'].get('command', '') if c['name'] == 'Bash' else ''
        # writing through Bash (heredoc into a file, sed -i, tee, python writing) breaks a reading streak
        writes = bool(cmd and re.search(r'(^|[^<])>\s*[\w./$~"\'-]+\s*<<|\bcat\s*>|\bsed -i|\btee\b|\.write\(|write_text\(', cmd))
        if c['name'] in ('Edit', 'Write', 'MultiEdit') or writes:
            streak = 0; builds.clear()
        elif k in ('Read', 'Grep', 'Glob', 'search', 'read'):
            streak += 1; best = max(best, streak)
        if cmd and C.BUILD.search(cmd):
            nb += 1; key = re.sub(r'\s+', ' ', cmd.strip())[:120]; builds[key] += 1
            if builds[key] == 3: rep[key] += 1
        if k == 'wait' and prev != 'screen': sleeps += 1
        prev = k
        fails = fails + 1 if c['err'] else 0; worst_fail = max(worst_fail, fails)
    # an explorer agent exists to read: its reading streaks are not an anomaly
    if best >= (10 if main else 15) and name not in ('explorer', 'esploratore'): out.append(f'{best} reads/searches in a row')
    for key, n in rep.items(): out.append(f'same build repeated with no edit in between ({n}x): {key[:70]}')
    if nb >= 12: out.append(f'{nb} builds/tests')
    if sleeps >= 3: out.append(f'{sleeps} sleep/until waits outside screen tests')
    imgs = [c for c in calls if c.get('img')]
    img_tok = sum(c.get('delta', 0) for c in imgs)
    if img_tok >= 30_000:
        out.append(f'{len(imgs)} images read, ~{img_tok // 1000}k of context (no numeric pass/fail from the test script?)')
    if worst_fail >= 4: out.append(f'{worst_fail} failed calls in a row')
    locks = sum(1 for c in calls if c.get('lock'))
    if locks: out.append(f'{locks} waits on a build lock')
    return out


def summary(name, turns, calls, wall, main):
    ctxs = [t[0] for t in turns] or [0]
    cats = collections.Counter(C.cat(c['name'], c['inp']) for c in calls)
    return {'name': name, 'turns': len(turns), 'calls': len(calls), 'hours': wall / 3600,
            'ctx_max': max(ctxs), 'ctx_mean': sum(ctxs) // len(ctxs), 'cost': C.cost(turns),
            'model': C.family(turns[-1][2]) if turns else '?', 'cat': cats, 'anom': anomalies(calls, main, name)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('session', nargs='?')
    ap.add_argument('--dir'); ap.add_argument('--transcripts'); ap.add_argument('--prices')
    ap.add_argument('--list', nargs='?', const=10, type=int); ap.add_argument('--cost', action='store_true')
    ap.add_argument('--agent'); ap.add_argument('--from', dest='da', type=int, default=0); ap.add_argument('--to', dest='a', type=int)
    a = ap.parse_args()
    if a.prices:
        C.load_prices(a.prices)
    pdir = a.transcripts or C.project_dir(C.repo_root(a.dir))
    sessions = C.sessions_of(pdir)
    if a.list:
        for path in sessions[-a.list:]:
            t, _, _ = C.load(path)
            if not t:
                continue
            subs = C.subagent_files(path)
            sc = sum(C.cost(C.load(f)[0]) for f in subs)
            print(f"{os.path.basename(path)[:8]}  {datetime.fromtimestamp(os.path.getmtime(path)):%Y-%m-%d %H:%M}  "
                  f"turns {len(t):4}  ctx max {max(x[0] for x in t)//1000:4}k  cache {hit(t):3.0f}%  main ~${C.cost(t):6.1f}  "
                  f"subagents {len(subs):2} ~${sc:6.1f}")
        return
    path = next((s for s in reversed(sessions) if not a.session or os.path.basename(s).startswith(a.session)), None)
    if not path:
        sys.exit(f'session not found in {pdir}')
    sdir = path[:-6]
    if a.agent:
        f = [path] if a.agent in ('main', 'orchestrator') else glob.glob(f'{glob.escape(sdir)}/subagents/agent-{a.agent}*.jsonl')
        _, calls, _ = C.load(f[0])
        end = a.a if a.a is not None else a.da + 60
        for i, c in enumerate(calls[a.da:end], a.da):
            what = c['inp'].get('command') or c['inp'].get('file_path') or c['inp'].get('pattern') or ''
            print(f"{i:4} {'x' if c['err'] else ' '} {c['name']:6} {c['res']:>6}t  {what[:150]!r}")
        return
    turns, calls, wall = C.load(path)
    if a.cost:
        print(round(C.cost(turns) + sum(C.cost(C.load(f)[0]) for f in C.subagent_files(path)), 2))
        return
    m = summary('orchestrator', turns, calls, wall, True)
    print(f"session {os.path.basename(sdir)}  orchestrator {m['model']}: {m['turns']} turns, "
          f"context max {m['ctx_max']//1000}k mean {m['ctx_mean']//1000}k, cache {hit(turns):.0f}%, ~${m['cost']:.0f}")
    if turns:
        step = max(1, len(turns) // 12)
        print('  context curve (k):', ' '.join(str(turns[i][0] // 1000) for i in range(0, len(turns), step)))
    print('  calls:', ', '.join(f'{k} {v}' for k, v in m['cat'].most_common(10)))
    for x in m['anom']:
        print('  !', x)
    subs = []
    for f in sorted(C.subagent_files(path), key=os.path.getmtime):
        t, c, w = C.load(f)
        if not t:
            continue
        s = summary(C.agent_type(f), t, c, w, False)
        s['id'] = os.path.basename(f)[6:-6]
        subs.append(s)
    if subs:
        tot = sum(s['cost'] for s in subs)
        builds = sum(s['cat']['cargo'] + s['cat']['gradle'] + s['cat']['flutter'] + s['cat']['build-test'] for s in subs)
        print(f"\nsubagents: {len(subs)}, ~${tot:.0f}, {sum(s['hours'] for s in subs):.1f} h, {builds} builds/tests")
        by = collections.defaultdict(list)
        for s in subs:
            by[(s['name'], s['model'])].append(s)
        for (n, mod), ss in sorted(by.items(), key=lambda x: -sum(s['cost'] for s in x[1])):
            print(f"  {n:16} {mod:6} x{len(ss):<2} ~${sum(s['cost'] for s in ss):5.1f}  "
                  f"mean calls {sum(s['calls'] for s in ss)//len(ss):3}  ctx max {max(s['ctx_max'] for s in ss)//1000}k")
        print('\nsubagents with anomalies (id for --agent):')
        for s in sorted(subs, key=lambda s: -s['cost']):
            if s['anom'] or s['ctx_max'] > (80_000 if s['model'] == 'haiku' else 200_000):
                print(f"  {s['id'][:17]} {s['name']:14} {s['calls']:3} calls, ctx {s['ctx_max']//1000}k, "
                      f"~${s['cost']:.1f}: " + '; '.join(s['anom'] or ['high context']))


if __name__ == '__main__':
    main()
