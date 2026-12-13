#!/usr/bin/env python3
"""Audit of a project's Claude Code setup: fixed context paid at every turn, missing configuration, recent sessions.

    audit.py REPO [--sessions N] [--transcripts DIR]

Prints: the context loaded at every turn (CLAUDE.md, rules without `paths:`, skill and agent descriptions),
the configuration present or missing, and the last N sessions (default 8) with cost and peak context.
Tokens are estimated as characters/4: good for comparing, not for billing.
"""
import glob, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ccm_common as C

args = sys.argv[1:]
if not args or args[0].startswith('-'):
    sys.exit(__doc__)
root = os.path.abspath(args[0])
nses = int(args[args.index('--sessions') + 1]) if '--sessions' in args else 8
tdir = args[args.index('--transcripts') + 1] if '--transcripts' in args else None
tok = lambda n: int(n / 4)
read = lambda p: open(p, encoding='utf-8', errors='replace').read() if os.path.exists(p) else ''
ok, warn, bad = 'OK  ', 'WARN', 'BAD '
home = C.config_dir()


def front(text):
    m = re.match(r'^---\n(.*?)\n---', text, re.S)
    return m.group(1) if m else ''


def line(sym, msg):
    print(f'  {sym} {msg}')


print(f'# audit {root}\n\n## Fixed context (every turn)')
fixed = 0
for p, label in [(os.path.join(root, 'CLAUDE.md'), 'CLAUDE.md'), (os.path.join(root, 'CLAUDE.local.md'), 'CLAUDE.local.md'),
                 (os.path.join(home, 'CLAUDE.md'), '~/.claude/CLAUDE.md (global)')]:
    t = read(p)
    if not t:
        continue
    n = tok(len(t)); fixed += n
    lim = 5500 if label == 'CLAUDE.md' else 2000
    line(ok if n <= lim else (warn if n <= lim * 2 else bad), f'{label}: ~{n} tokens ({len(t)//1024} KB, {t.count(chr(10))} lines)')
    for imp in re.findall(r'^@(\S+)', t, re.M):
        ni = tok(len(read(os.path.join(os.path.dirname(p), os.path.expanduser(imp))))); fixed += ni
        line(warn, f'  import @{imp}: ~{ni} tokens always loaded')
for r in glob.glob(os.path.join(glob.escape(root), '.claude/rules/*.md')):
    t = read(r)
    if not re.search(r'^paths:', front(t), re.M):
        n = tok(len(t)); fixed += n
        line(bad, f'rule without paths: (always loaded, i.e. CLAUDE.md in disguise): {os.path.relpath(r, root)} ~{n} tokens')
skills = sorted(glob.glob(os.path.join(glob.escape(root), '.claude/skills/*/SKILL.md')))
sd = 0
for s in skills:
    f = front(read(s)); d = re.search(r'^description:\s*(.*)$', f, re.M)
    sd += len(d.group(1)) if d else 0
    if d and len(d.group(1)) > 400:
        line(warn, f'long description ({len(d.group(1))} chars; it should say WHEN to use the skill): {os.path.relpath(s, root)}')
    if re.search(r'^model:', f, re.M):
        line(warn, f'skill with model: in frontmatter (a model switch invalidates the cache for that turn): {os.path.relpath(s, root)}')
    if len(read(s)) > 8000:
        line(warn, f'large skill body ({len(read(s))//1024} KB, loaded on use): {os.path.relpath(s, root)}')
agents = sorted(glob.glob(os.path.join(glob.escape(root), '.claude/agents/*.md')))
ad = sum(len(m.group(1)) for a_ in agents for m in [re.search(r'^description:\s*(.*)$', front(read(a_)), re.M)] if m)
fixed += tok(sd + ad)
gl = glob.glob(os.path.join(home, 'skills/*/SKILL.md'))
gd = sum(len(m.group(1)) for g in gl for m in [re.search(r'^description:\s*(.*)$', front(read(g)), re.M)] if m)
line(ok if sd + gd < 8000 else warn, f'skill list (project + {len(gl)} global): {sd + gd} chars of descriptions; every description is paid at every turn')
line(ok, f'descriptions: {len(skills)} skills ~{tok(sd)} tokens, {len(agents)} agents ~{tok(ad)} tokens')
for p in glob.glob(os.path.join(glob.escape(root), '**/CLAUDE.md'), recursive=True):
    if '/node_modules/' in p or '/.claude/worktrees/' in p or os.path.dirname(p) == root:
        continue
    n = tok(len(read(p)))
    line(ok if n <= 3000 else warn, f'nested (loaded when working there): {os.path.relpath(p, root)} ~{n} tokens')
print(f'  => estimated fixed context of the project: ~{fixed} tokens (on top of system prompt, tools and MCP)\n')

print('## Configuration')
st = {}
try:
    st = json.load(open(os.path.join(root, '.claude/settings.json')))
except (OSError, ValueError) as e:
    line(warn, f'.claude/settings.json missing or invalid ({e.__class__.__name__})')
hooks = st.get('hooks', {})
line(ok if 'SessionStart' in hooks else warn, 'SessionStart hook (briefing instead of exploration)')
line(ok if 'Stop' in hooks else warn, 'Stop hook (cheap self-check)')
allow = st.get('permissions', {}).get('allow', [])
line(ok if len(allow) >= 5 else warn, f'permissions.allow: {len(allow)} rules')
line(ok if st.get('deniedMcpServers') else warn, 'deniedMcpServers (unused connectors)')
line(ok if st.get('autoCompactWindow') else warn, 'autoCompactWindow (safety net for runaway context)')
for a_ in agents:
    f = front(read(a_)); name = os.path.basename(a_)[:-3]
    miss = [k for k in ('model', 'tools', 'maxTurns') if not re.search(rf'^{k}:', f, re.M)]
    line(ok if not miss else bad, f'agent {name}' + (f': missing {", ".join(miss)}' if miss else ''))
cl = read(os.path.join(root, 'CLAUDE.md'))
line(ok if re.search(r'(?i)compact instructions', cl) else warn, 'a "Compact instructions" section in CLAUDE.md')
for hk in re.findall(r'"command":\s*"([^"]+)"', json.dumps(hooks.get('Stop', []))):
    path = hk.replace('\\"', '').replace('$CLAUDE_PROJECT_DIR', root).split()[-1].strip('"')
    if os.path.exists(path) and 'stop_hook_active' not in read(path):
        line(bad, f'Stop hook without a stop_hook_active check (can loop forever): {os.path.relpath(path, root)}')
try:
    big = subprocess.run(['bash', '-c', f"cd '{root}' && git ls-files -z '*.md' | xargs -0 -r wc -c | sort -rn | sed -n '2,6p'"],
                         capture_output=True, text=True).stdout.strip().splitlines()
    print('\n## Largest tracked documents')
    for b in big:
        sz, p = b.split(None, 1)
        print(f'  {"!" if int(sz) > 40000 else " "} {int(sz)//1024:4} KB  {p}  (~{tok(int(sz))} tokens if read whole)')
except Exception:
    pass

print(f'\n## Last {nses} sessions', flush=True)
cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'usage.py'), '--list', str(nses), '--dir', root]
if tdir:
    cmd += ['--transcripts', tdir]
subprocess.run(cmd)
