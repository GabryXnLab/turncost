#!/usr/bin/env python3
"""A/B bench for rules: the same tasks run by `claude -p` under different configurations (for example "full" and
"bare"), counting verification outcome, turns, cost, duration and diff size. Method and limits: docs/BENCH.md.

  bench.py run [--tasks F...] [--config full,bare] [-n 3] [--model sonnet] [--effort medium] [--dry-run] [--out F.jsonl] [--keep]
  bench.py report F.jsonl [F2.jsonl ...]            means and spread per configuration, Fisher p on pass rate
  bench.py create --repo R --commit C --id ID [--command CMD] [--request TEXT]   task from a commit (parent = start)
  bench.py check [F...]                             each task: verification fails at start, passes with the solution
  bench.py probe [--config ...] [--task F]          what each configuration really sees (haiku, about 1 cent each)

Tasks: bench/tasks/*.json (repo, start, solution, request, verify{files,command}, cap_usd, cap_turns, cap_seconds).
Configurations: bench/configs.json (each one is `args` for claude and optional `env`).
"""
import argparse, glob, json, math, os, shlex, shutil, signal, statistics, subprocess, sys, tempfile, time
import re
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('CCM_BENCH_DIR') or os.path.join(HERE, 'bench')
TEST_PATH = re.compile(r'(^|/)(tests?/|test_[^/]*$|[^/]*_test\.[a-z]+$|[^/]*\.test\.[a-z]+$)')

# Same for every configuration, so that configurations differ only by their own arguments. The sandbox wraps Bash and
# its children: writes only inside the clone (and $TMPDIR), no network. Edit/Write outside the cwd would need a prompt,
# and with --permission-prompts none it is denied.
SAFETY_SETTINGS = {
    'sandbox': {'enabled': True, 'autoAllowBashIfSandboxed': True, 'allowUnsandboxedCommands': False},
    'permissions': {'deny': ['WebFetch', 'WebSearch']},
}
COMMON = ['--output-format', 'stream-json', '--verbose', '--include-hook-events', '--no-session-persistence',
          '--strict-mcp-config', '--permission-mode', 'acceptEdits', '--permission-prompts', 'none',
          '--settings', json.dumps(SAFETY_SETTINGS)]


def sh(cmd, cwd=None, check=True, **kw):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, **kw)
    if check and r.returncode:
        sys.exit(f'error: {" ".join(cmd)}\n{r.stderr.strip()}')
    return r


def load_task(path):
    t = json.load(open(path))
    t['_file'] = path
    t['repo'] = os.path.expanduser(t['repo'])
    t.setdefault('cap_usd', 1.0); t.setdefault('cap_turns', 40); t.setdefault('cap_seconds', 1200)
    return t


def load_configs(names=None):
    data = json.load(open(os.path.join(DATA, 'configs.json')))
    confs = data['configs']
    if names:
        missing = [n for n in names if n not in confs]
        if missing:
            sys.exit(f'unknown configurations: {missing}; available: {list(confs)}')
        confs = {n: confs[n] for n in names}
    return confs, data.get('probe', {})


def child_env(conf):
    # A child launched from inside a Claude Code session would inherit its session id and messaging socket:
    # drop them so the run is a fresh top-level session.
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE')}
    env.update({k: os.path.expanduser(v) for k, v in conf.get('env', {}).items()})
    return env


def make_clone(task, dest):
    """Copy of the repo at the start commit only: no remote, no later history (the solution is not reachable)."""
    sh(['git', 'init', '-q', dest])
    sh(['git', 'fetch', '-q', '--no-tags', task['repo'], task['start']], cwd=dest)
    sh(['git', 'checkout', '-q', '-B', 'bench', 'FETCH_HEAD'], cwd=dest)
    with open(os.path.join(dest, '.git', 'info', 'exclude'), 'a') as f:
        f.write('__pycache__/\n*.pyc\n.pytest_cache/\n')


def claude_cmd(task, conf, model, effort, prompt):
    return (['claude', '-p', prompt, '--model', model, '--effort', effort, '--max-budget-usd', str(task['cap_usd'])]
            + COMMON + [os.path.expanduser(a) for a in conf.get('args', [])])


def run_claude(cmd, cwd, env, max_turns, timeout, log_path):
    """Streams the run to log_path; stops it past max_turns (`claude -p --max-turns` was measured not to be enforced
    on 2.1.322) or past timeout. Returns (result event or None, init event, hooks, end reason, turns, seconds)."""
    turns, init, result, hooks, end = set(), None, None, set(), None
    t0 = time.time()
    with open(log_path, 'w') as log:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=log, text=True, start_new_session=True)
        try:
            for line in p.stdout:
                log.write(line)
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                t, st = ev.get('type'), ev.get('subtype')
                if t == 'system' and st == 'init':
                    init = ev
                elif t == 'system' and st == 'hook_started':
                    hooks.add(ev.get('hook_name'))
                elif t == 'assistant' and not ev.get('parent_tool_use_id'):
                    turns.add(ev['message'].get('id'))
                elif t == 'result':
                    result = ev
                if len(turns) > max_turns:
                    end = 'cap_turns'
                elif time.time() - t0 > timeout:
                    end = 'cap_seconds'
                if end:
                    os.killpg(p.pid, signal.SIGTERM)
                    break
            p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
    return result, init, hooks, end, len(turns), time.time() - t0


def diff_size(clone, base):
    sh(['git', 'add', '-A'], cwd=clone)
    files = add = rem = 0
    for ln in sh(['git', 'diff', '--cached', '--numstat', base], cwd=clone).stdout.splitlines():
        a, r, _ = ln.split('\t', 2)
        files += 1; add += int(a) if a.isdigit() else 0; rem += int(r) if r.isdigit() else 0
    return {'files': files, 'added': add, 'removed': rem}


def verify_cmd(clone, command):
    # The verification runs code written by the agent, outside Claude's sandbox: confine it with bwrap
    # (read-only root, writable clone, no network) when available.
    if shutil.which('bwrap'):
        return (['bwrap', '--ro-bind', '/', '/', '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp',
                 '--bind', clone, clone, '--unshare-net', '--die-with-parent', '--chdir', clone, 'sh', '-c', command], True)
    return (['sh', '-c', command], False)


def run_verification(task, clone):
    for path in task['verify'].get('files', []):  # verification files come from the solution commit
        dst = os.path.join(clone, path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'w') as f:
            f.write(sh(['git', 'show', f"{task['solution']}:{path}"], cwd=task['repo']).stdout)
    cmd, isolated = verify_cmd(clone, task['verify']['command'])
    try:
        r = subprocess.run(cmd, cwd=clone, capture_output=True, text=True, timeout=task['verify'].get('seconds', 300))
        return r.returncode, isolated, (r.stdout + r.stderr)[-1500:]
    except subprocess.TimeoutExpired:
        return 124, isolated, 'verification timed out'


def footprint(init, hooks):
    if not init:
        return None
    return {'skills': len(init.get('skills', [])), 'agents': len(init.get('agents', [])), 'mcp': len(init.get('mcp_servers', [])),
            'plugins': len(init.get('plugins', [])), 'memory': bool(init.get('memory_paths')), 'hooks': sorted(h for h in hooks if h),
            'version': init.get('claude_code_version'), 'model': init.get('model')}


def purge(path):
    # Claude creates ~/.claude/projects/<path>/ for every working directory, even with --no-session-persistence.
    subprocess.run(['claude', 'purge', path, '-y'], capture_output=True, text=True, env=child_env({}))


def cmd_run(a):
    tasks = [load_task(p) for p in (a.tasks or sorted(glob.glob(os.path.join(DATA, 'tasks', '*.json'))))]
    confs, _ = load_configs(a.config.split(','))
    out = a.out or os.path.join(DATA, 'results', datetime.now().strftime('%Y-%m-%d-%H%M') + '.jsonl')
    logdir = os.path.join(os.path.dirname(out), 'log')
    plan = [(t, c, i) for i in range(a.n) for t in tasks for c in confs]  # round-robin: drift hits every config alike
    print(f'{len(plan)} runs ({len(tasks)} tasks x {len(confs)} configurations x {a.n}), model {a.model}, effort {a.effort}, '
          f'maximum spend {sum(t["cap_usd"] for t, _, _ in plan):.2f} $ -> {out}')
    if a.dry_run:
        for t, c, i in plan:
            print(f"\n# {t['id']} x {c} #{i + 1}\n  git init <tmp>/repo && git fetch {t['repo']} {t['start'][:12]} && git checkout FETCH_HEAD")
            print('  cd <tmp>/repo && ' + shlex.join(claude_cmd(t, confs[c], a.model, a.effort, '<request>')))
            print(f"  env removed: CLAUDE*; added: {confs[c].get('env', {})}\n  caps: {t['cap_usd']} $, {t['cap_turns']} turns, {t['cap_seconds']} s")
            print(f"  verify: files {t['verify'].get('files', [])} from {t['solution'][:12]}, then {shlex.join(verify_cmd('<tmp>/repo', t['verify']['command'])[0])}")
        print('\nrequests:\n' + '\n'.join(f"  {t['id']}: {t['request']}" for t in tasks))
        return
    os.makedirs(logdir, exist_ok=True)
    for k, (t, c, i) in enumerate(plan, 1):
        tmp = tempfile.mkdtemp(prefix='bench-')
        clone = os.path.join(tmp, 'repo')
        log_path = os.path.join(logdir, f"{datetime.now():%Y%m%d-%H%M%S}-{t['id']}-{c}-{i + 1}.jsonl")
        try:
            make_clone(t, clone)
            res, init, hooks, end, nturns, secs = run_claude(claude_cmd(t, confs[c], a.model, a.effort, t['request']), clone,
                                                              child_env(confs[c]), t['cap_turns'], t['cap_seconds'], log_path)
            diff = diff_size(clone, t['start'])
            code, isolated, tail = run_verification(t, clone)
        finally:
            if not a.keep:
                shutil.rmtree(tmp, ignore_errors=True)
            purge(clone)
        usage = (res or {}).get('usage', {})
        rec = {'date': datetime.now().isoformat(timespec='seconds'), 'task': t['id'], 'config': c, 'rep': i + 1,
               'model': a.model, 'effort': a.effort, 'passed': code == 0, 'verify_code': code, 'verify_isolated': isolated,
               'end': end or (res or {}).get('subtype') or 'no_result', 'turns': (res or {}).get('num_turns', nturns),
               'cost_usd': (res or {}).get('total_cost_usd'), 'duration_s': round(secs, 1), 'diff': diff,
               'tokens': {k2: usage.get(k2) for k2 in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')},
               'footprint': footprint(init, hooks), 'log': os.path.relpath(log_path, os.path.dirname(out)), 'verify_tail': tail[-400:]}
        with open(out, 'a') as f:
            f.write(json.dumps(rec) + '\n')
        cost = rec['cost_usd']
        print(f"[{k}/{len(plan)}] {t['id']} x {c} #{i + 1}: {'PASS' if rec['passed'] else 'FAIL'} ({rec['end']}), {rec['turns']} turns, "
              f"{cost if cost is None else round(cost, 3)} $, {rec['duration_s']} s, diff {diff['files']} files +{diff['added']}/-{diff['removed']}", flush=True)
    print()
    report([out])


def fisher_p(a, b, c, d):
    """Two-sided Fisher exact test on [[a, b], [c, d]]."""
    n1, n2, k = a + b, c + d, a + c
    prob = lambda x: math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n1 + n2, k)
    p0 = prob(a)
    return min(1.0, sum(prob(x) for x in range(max(0, k - n2), min(k, n1) + 1) if prob(x) <= p0 * (1 + 1e-9)))


def fmt(vals, nd=2):
    vals = [v for v in vals if v is not None]
    if not vals:
        return '-'
    sd = statistics.stdev(vals) if len(vals) > 1 else 0
    return f'{statistics.mean(vals):.{nd}f} +- {sd:.{nd}f} [{min(vals):.{nd}f}-{max(vals):.{nd}f}]'


def report(paths):
    recs = [json.loads(ln) for p in paths for ln in open(p) if ln.strip()]
    if not recs:
        sys.exit('no results')
    confs = list(dict.fromkeys(r['config'] for r in recs))
    tasks = list(dict.fromkeys(r['task'] for r in recs))
    models = sorted({f"{r['model']}/{r['effort']}" for r in recs})
    print(f'# Bench: {len(recs)} runs, {len(tasks)} tasks, configurations {", ".join(confs)}, model {", ".join(models)}')
    print('values: mean +- std dev [min-max]\n')
    hdr = f"{'':20} {'passed':>9}  {'turns':<24} {'cost $':<28} {'seconds':<24} {'diff lines':<20}"
    for scope in tasks + [None]:
        print(f"## {scope or 'all tasks'}\n{hdr}")
        for c in confs:
            rs = [r for r in recs if r['config'] == c and (scope is None or r['task'] == scope)]
            if rs:
                print(f"{c:20} {sum(r['passed'] for r in rs):>4}/{len(rs):<4}  {fmt([r['turns'] for r in rs], 1):<24} "
                      f"{fmt([r['cost_usd'] for r in rs], 3):<28} {fmt([r['duration_s'] for r in rs], 0):<24} "
                      f"{fmt([r['diff']['added'] + r['diff']['removed'] for r in rs], 0):<20}")
        print()
    for c in confs:
        odd = [f"{r['task']}#{r['rep']}:{r['end']}" for r in recs if r['config'] == c and r['end'] != 'success']
        if odd:
            print(f'abnormal end {c}: {", ".join(odd)}')
    for c in confs:
        fps = {json.dumps({k: v for k, v in (r['footprint'] or {}).items() if k != 'version'}, sort_keys=True) for r in recs if r['config'] == c}
        print(f'footprint {c}: ' + ' | '.join(fps))
    n_min = min(sum(1 for r in recs if r['config'] == c and r['task'] == t) for c in confs for t in tasks)
    line = f'\nSample: {n_min} repetitions per task and configuration, {len(tasks)} tasks. '
    if len(confs) >= 2:
        c1, c2 = confs[:2]
        k1 = [r['passed'] for r in recs if r['config'] == c1]; k2 = [r['passed'] for r in recs if r['config'] == c2]
        p = fisher_p(sum(k1), len(k1) - sum(k1), sum(k2), len(k2) - sum(k2))
        line += (f'Passed {c1} {sum(k1)}/{len(k1)} vs {c2} {sum(k2)}/{len(k2)}: Fisher p = {p:.2f} (tasks pooled; '
                 'an order of magnitude, not a test). ')
    line += ('With fewer than ~10 runs per cell a difference in cost or turns inside the min-max ranges is not an effect; '
             'a result holds only for these tasks, this model and this effort.')
    print(line)


def cmd_create(a):
    repo = os.path.expanduser(a.repo)
    sol = sh(['git', 'rev-parse', a.commit], cwd=repo).stdout.strip()
    start = sh(['git', 'rev-parse', sol + '^'], cwd=repo).stdout.strip()
    changed = sh(['git', 'diff', '--name-only', start, sol], cwd=repo).stdout.split()
    tests = a.files or [f for f in changed if TEST_PATH.search(f)]
    subject = sh(['git', 'log', '-1', '--format=%s', sol], cwd=repo).stdout.strip()
    task = {'id': a.id, 'repo': a.repo, 'start': start, 'solution': sol,
            'request': a.request or f'TO WRITE (the wanted outcome, not the solution; commit: {subject})',
            'verify': {'files': tests, 'command': a.command or 'TO WRITE'}, 'cap_usd': 1.0, 'cap_turns': 40, 'cap_seconds': 1200}
    out = a.out or os.path.join(DATA, 'tasks', a.id + '.json')
    if os.path.exists(out):
        sys.exit(f'already exists: {out}')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w') as f:
        json.dump(task, f, indent=2); f.write('\n')
    print(f'written {out}\ncommit files: {changed}\nverification files: {tests}')
    if 'TO WRITE' in json.dumps(task):
        print('complete request and command, then: bench.py check ' + out)
    else:
        check(load_task(out))


def check(t):
    """A task is valid only if the verification fails at the start (there is something to do) and passes with the
    original solution (the verification is right). A task whose verification already passes measures nothing."""
    ok = True
    for label, ref, want in (('start', t['start'], False), ('solution', t['solution'], True)):
        tmp = tempfile.mkdtemp(prefix='bench-check-')
        clone = os.path.join(tmp, 'repo')
        try:
            make_clone({**t, 'start': ref}, clone)
            code, isolated, tail = run_verification(t, clone)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        good = (code == 0) == want
        ok &= good
        print(f"{t['id']} @ {label}: verification {'passes' if code == 0 else 'fails'} (code {code}{'' if isolated else ', NOT isolated'}) "
              f"{'ok' if good else 'UNEXPECTED'}")
        if not good:
            print('   ' + tail.strip().replace('\n', '\n   ')[-800:])
    return ok


def cmd_check(a):
    paths = a.tasks or sorted(glob.glob(os.path.join(DATA, 'tasks', '*.json')))
    if not all([check(load_task(p)) for p in paths]):
        sys.exit(1)


def cmd_probe(a):
    confs, probe = load_configs(a.config.split(',') if a.config else None)
    task = load_task(a.task or sorted(glob.glob(os.path.join(DATA, 'tasks', '*.json')))[0])
    words = probe.get('words', {})
    prompt = ('Answer in one line, without using tools: which of these words appear in the instructions or context you received '
              '(system prompt, CLAUDE.md, memory, hook messages)? ' + ', '.join(words) + '. List them comma-separated, or write NONE.')
    print(f"probe on {task['repo']} @ {task['start'][:12]}; words: " + ', '.join(f'{w} = {s}' for w, s in words.items()))
    for name, conf in confs.items():
        tmp = tempfile.mkdtemp(prefix='bench-probe-')
        clone = os.path.join(tmp, 'repo')
        try:
            make_clone(task, clone)
            res, init, hooks, end, _, _ = run_claude(claude_cmd({**task, 'cap_usd': 0.2}, conf, 'haiku', 'low', prompt), clone,
                                                      child_env(conf), 3, 180, os.path.join(tmp, 'log.jsonl'))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            purge(clone)
        fp = footprint(init, hooks) or {}
        u = (res or {}).get('usage', {})
        ctx = sum(u.get(k) or 0 for k in ('cache_creation_input_tokens', 'cache_read_input_tokens', 'input_tokens'))
        print(f"\n## {name}: {conf.get('description', '')}\n  answer: {(res or {}).get('result', end)}\n"
              f"  initial context: {ctx} tokens; skills {fp.get('skills')}, agents {fp.get('agents')}, mcp {fp.get('mcp')}, "
              f"memory {fp.get('memory')}, hooks {fp.get('hooks')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('run')
    e.add_argument('--tasks', nargs='*'); e.add_argument('--config', default='full,bare'); e.add_argument('-n', type=int, default=3)
    e.add_argument('--model', default='sonnet'); e.add_argument('--effort', default='medium')
    e.add_argument('--dry-run', action='store_true'); e.add_argument('--keep', action='store_true'); e.add_argument('--out')
    sub.add_parser('report').add_argument('file', nargs='+')
    c = sub.add_parser('create')
    for n in ('--repo', '--commit', '--id'):
        c.add_argument(n, required=True)
    c.add_argument('--command'); c.add_argument('--request'); c.add_argument('--files', nargs='*'); c.add_argument('--out')
    sub.add_parser('check').add_argument('tasks', nargs='*')
    s = sub.add_parser('probe')
    s.add_argument('--config'); s.add_argument('--task')
    a = ap.parse_args()
    {'run': cmd_run, 'report': lambda a: report(a.file), 'create': cmd_create, 'check': cmd_check, 'probe': cmd_probe}[a.cmd](a)


if __name__ == '__main__':
    main()
