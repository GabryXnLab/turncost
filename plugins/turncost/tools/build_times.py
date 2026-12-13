#!/usr/bin/env python3
"""Duration of the build/test Bash calls agents made, per category: n, median, p90, max, sum.
Use it before/after a change to the build workflow (locks, caches, profiles): the duration seen by the agent
includes queueing on locks, which usage.py does not separate. Calls run with run_in_background do not count
(the duration is not a wait of the agent).

  build_times.py [--dir REPO] [--transcripts DIR] [--from YYYY-MM-DD] [--to YYYY-MM-DD]
"""
import argparse, glob, json, os, re, statistics, sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ccm_common as C

ap = argparse.ArgumentParser()
ap.add_argument('--dir'); ap.add_argument('--transcripts')
ap.add_argument('--from', dest='dal', default='0000'); ap.add_argument('--to', dest='al', default='9999')
a = ap.parse_args()
pdir = a.transcripts or C.project_dir(os.path.realpath(C.repo_root(a.dir)))
files = glob.glob(pdir + '/*.jsonl') + glob.glob(pdir + '/*/subagents/*.jsonl')
BUILD = re.compile(r'cargo (?:\+\S+ )?(build|check|clippy|test|run|bench|nextest)|\b(gradle|flutter|dart|pytest|vitest|jest|tsc|make)\b ?(\w*)')


def cat(c):
    if 'verify.sh' in c:
        return 'verify'
    m = BUILD.search(c)
    if not m:
        return None
    k = m.group(1) or f'{m.group(2)} {m.group(3)}'.strip()
    return 'test --no-run' if k == 'test' and '--no-run' in c else k


pend, out = {}, {}
for f in files:
    for line in open(f, errors='ignore'):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t = r.get('timestamp') or ''
        if not (a.dal <= t[:10] <= a.al):
            continue
        cont = (r.get('message') or {}).get('content')
        if not isinstance(cont, list):
            continue
        for b in cont:
            if b.get('type') == 'tool_use' and b.get('name') == 'Bash':
                k = cat(b['input'].get('command', ''))
                if k and not b['input'].get('run_in_background'):
                    pend[b['id']] = (k, datetime.fromisoformat(t.replace('Z', '+00:00')))
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in pend:
                k, t0 = pend.pop(b['tool_use_id'])
                out.setdefault(k, []).append((datetime.fromisoformat(t.replace('Z', '+00:00')) - t0).total_seconds())
tot = 0
for k, v in sorted(out.items()):
    v.sort()
    tot += sum(v)
    print(f'{k:14} n={len(v):5} median={statistics.median(v):5.0f}s p90={v[int(0.9 * (len(v) - 1))]:5.0f}s '
          f'max={v[-1]:5.0f}s sum={sum(v) / 3600:5.2f}h')
print(f'total {tot / 3600:.2f}h over {len(files)} transcripts')
