"""Shared helpers for the analysis tools: locate Claude Code transcripts, parse them, classify tool calls, price them."""
import glob, json, os, re, subprocess
from datetime import datetime

# $/MTok: input, output, cache read, cache write (5 min). Illustrative list prices embedded at the time of writing:
# the tools compare sessions with each other, they do not reproduce an invoice. Override: --prices prices.json
# ({"opus": [in, out, cache_read, cache_write], ...}) or edit this table.
PRICES = {'opus': (4, 20, .2, 5), 'sonnet': (2, 10, .1, 2.5), 'haiku': (.1, .5, .01, .125)}
# Model families with a long-context surcharge: (family, threshold in tokens, multiplier).
SURCHARGE = {'haiku': (100_000, 5)}

SCREEN = re.compile(r'\badb\b|screencap|xdotool|Xvfb|xwd|scrot|import -window|screenshot|x11grab|DISPLAY=:')
IMAGE = re.compile(r'\.(png|jpe?g|gif|webp)$', re.I)
BUILD = re.compile(r'cargo (build|test|check|clippy|run)|gradle|\bflutter (build|test|analyze)|\bdart (test|analyze)|'
                   r'\bjest\b|\btsc\b|\bvitest\b|\bpytest\b|(pnpm|npm|yarn) (run )?(test|build|lint|type)|verify\.sh|xcodebuild|\bmake\b|go (build|test)')


def config_dir():
    return os.path.expanduser(os.environ.get('CLAUDE_CONFIG_DIR') or '~/.claude')


def project_dir(repo, projects_root=None):
    """Claude Code names a project's transcript folder after the repo path with every non-alphanumeric char turned into '-'."""
    main = repo.split('/.claude/worktrees/')[0]
    root = projects_root or os.path.join(config_dir(), 'projects')
    return os.path.join(root, re.sub(r'[^A-Za-z0-9]', '-', main))


def load_prices(path):
    PRICES.update({k: tuple(v) for k, v in json.load(open(path)).items()})


def family(model):
    return next((k for k in PRICES if k in (model or '')), 'opus')


def cat(name, inp):
    """Category of a tool call."""
    if name == 'Read' and IMAGE.search(inp.get('file_path', '')):
        return 'image'
    if name != 'Bash':
        return name
    c = inp.get('command', '')
    if 'gradle' in c: return 'gradle'
    if re.search(r'cargo (build|test|check|clippy|run)', c): return 'cargo'
    if re.search(r'\bflutter (build|test|analyze)|\bdart (test|analyze)', c): return 'flutter'
    if BUILD.search(c): return 'build-test'
    # A wait inside a screen test (the app drawing, an animation) is normal, not a background-build wait.
    if SCREEN.search(c): return 'screen'
    if re.search(r'(^|[;&|]\s*)(sleep \d|until |timeout \d+ tail --pid)', c): return 'wait'
    if re.search(r'git (merge|commit|rebase|worktree|cherry-pick)', c): return 'git-write'
    if re.search(r'\b(rg|grep|find|ls)\b', c): return 'search'
    if re.search(r'\b(cat|sed -n|head|tail|wc)\b|git (log|show|diff|status)', c): return 'read'
    return 'bash'


def ts(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()


def load(path):
    """-> (turns [(context_tokens, usage, model)], calls [dict], wall_seconds)"""
    turns, calls, order, pending = [], {}, [], []
    first = last = None
    ctx = 0
    for line in open(path, errors='ignore'):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get('timestamp'):
            t = ts(d['timestamp']); first = first or t; last = t
        m = d.get('message') or {}
        if not isinstance(m, dict):
            continue
        if d.get('type') == 'assistant':
            u = m.get('usage') or {}
            now = u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0) + u.get('cache_creation_input_tokens', 0)
            if now and m.get('model') != '<synthetic>':
                turns.append((now, u, m.get('model')))
                # Context growth caused by the results that just arrived, split among parallel calls:
                # for images this is the real cost (the base64 length is not).
                for i in pending:
                    x = calls[i]; x['delta'] = max(0, now - x['ctx0']) // len(pending)
                    if x.get('img'): x['res'] = x['delta']
                pending = []
                ctx = now
            for c in m.get('content') or []:
                if c.get('type') == 'tool_use':
                    calls[c['id']] = {'name': c['name'], 'inp': c.get('input') or {}, 'res': 0, 'err': False, 'ctx0': ctx}
                    order.append(c['id'])
        elif d.get('type') == 'user' and isinstance(m.get('content'), list):
            for c in m['content']:
                if c.get('type') == 'tool_result' and c.get('tool_use_id') in calls:
                    x = calls[c['tool_use_id']]
                    body = json.dumps(c.get('content'))
                    x['res'] = len(body) // 4
                    x['err'] = bool(c.get('is_error'))
                    x['lock'] = 'Blocking waiting for file lock' in body
                    x['img'] = '"type": "image"' in body
                    pending.append(c['tool_use_id'])
    return turns, [calls[i] for i in order], (last - first) if first else 0


def cost(turns):
    tot = 0.0
    for ctx, u, model in turns:
        fam = family(model)
        i, o, r, w = PRICES[fam]
        thr, mult = SURCHARGE.get(fam, (None, 1))
        k = mult if thr and ctx > thr else 1
        tot += k * (u.get('input_tokens', 0) * i + u.get('output_tokens', 0) * o
                    + u.get('cache_read_input_tokens', 0) * r + u.get('cache_creation_input_tokens', 0) * w) / 1e6
    return tot


def sessions_of(pdir):
    """Main-session transcripts of a project folder, oldest first (worktree sessions included)."""
    files = glob.glob(glob.escape(pdir) + '/*.jsonl') + glob.glob(glob.escape(pdir) + '--claude-worktrees-*/*.jsonl')
    return sorted(files, key=os.path.getmtime)


def subagent_files(session_path):
    return glob.glob(glob.escape(session_path[:-6]) + '/subagents/agent-*.jsonl')


def agent_type(sub_path):
    try:
        return json.load(open(sub_path[:-6] + '.meta.json')).get('agentType') or '?'
    except (OSError, ValueError):
        return '?'


def repo_root(arg):
    if arg:
        return os.path.abspath(arg)
    return subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True).stdout.strip() or os.getcwd()
