#!/usr/bin/env python3
"""Generates a synthetic Claude Code transcript set (one orchestrator session + 4 subagents) with a few planted
anomalies, so the analysis tools can be demonstrated without any real transcript (real ones contain personal data).

    make_fake_transcripts.py OUTDIR       # deterministic: same output every run

Planted: context growing to ~420k, a read burst, the same test command 3 times with no edit in between, 3 sleep waits,
4 failed commands in a row, and a subagent running on opus for explorer-type work.
"""
import json, os, sys
from datetime import datetime, timedelta, timezone

out = sys.argv[1] if len(sys.argv) > 1 else 'fake-transcripts/demo'
sid = '11111111-2222-3333-4444-555555555555'
t0 = datetime(2026, 1, 15, 9, 0, 0, tzinfo=timezone.utc)


class Writer:
    def __init__(self, path, model):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.f = open(path, 'w'); self.model = model; self.t = t0; self.n = 0; self.ctx = 18_000

    def stamp(self, secs):
        self.t += timedelta(seconds=secs); return self.t.strftime('%Y-%m-%dT%H:%M:%S.000Z')

    def call(self, name, inp, result, grow=1500, secs=3, err=False, dur=None):
        self.n += 1; self.ctx += grow
        tid = f'toolu_{self.f.name[-12:-6]}{self.n:04d}'
        u = {'input_tokens': 5, 'cache_read_input_tokens': max(0, self.ctx - 3000), 'cache_creation_input_tokens': 2995, 'output_tokens': 220}
        self.f.write(json.dumps({'type': 'assistant', 'timestamp': self.stamp(secs), 'message': {
            'model': self.model, 'usage': u, 'content': [{'type': 'tool_use', 'id': tid, 'name': name, 'input': inp}]}}) + '\n')
        self.f.write(json.dumps({'type': 'user', 'timestamp': self.stamp(dur if dur is not None else 1), 'message': {
            'content': [{'type': 'tool_result', 'tool_use_id': tid, 'is_error': err, 'content': result}]}}) + '\n')


def sub(aid, kind, model, steps, base_ctx):
    w = Writer(f'{out}/{sid}/subagents/agent-{aid}.jsonl', model); w.ctx = base_ctx
    json.dump({'agentType': kind}, open(f'{out}/{sid}/subagents/agent-{aid}.meta.json', 'w'))
    for s in steps:
        w.call(*s[:3], **(s[3] if len(s) > 3 else {}))


m = Writer(f'{out}/{sid}.jsonl', 'claude-opus-fake')
for i in range(11):                                           # read burst at the start: no contract in the prompt
    m.call('Read', {'file_path': f'/demo/src/mod{i}.py'}, 'x' * 800, grow=9000)
m.call('Edit', {'file_path': '/demo/src/mod3.py'}, 'ok', grow=2000)
for _ in range(3):                                            # same test 3 times, no edit between
    m.call('Bash', {'command': 'pytest -q tests/'}, 'FAILED tests/test_a.py', grow=6000, dur=120, err=True)
for _ in range(3):                                            # wait loop instead of one foreground build
    m.call('Bash', {'command': 'sleep 30; tail -n 3 build.log'}, 'still building', grow=3000, dur=30)
for i in range(4):                                            # failures in series: wrong environment
    m.call('Bash', {'command': f'./run-integration.sh --case {i}'}, 'permission denied', grow=2500, err=True)
for i in range(40):                                           # mechanical work not delegated: context keeps growing
    m.call('Bash', {'command': f'sed -n "1,80p" src/file{i}.py'}, 'y' * 4000, grow=8000)
m.call('Agent', {'subagent_type': 'explorer', 'description': 'locate X'}, 'a.py:10 - entry point', grow=500, dur=95)
m.call('Bash', {'command': 'git commit -F msg.txt'}, '[main abc123] done', grow=800)

sub('a1', 'explorer', 'claude-haiku-fake', [('Grep', {'pattern': 'X'}, 'a.py:10', {'grow': 2000}), ('Read', {'file_path': '/demo/a.py'}, 'z' * 600, {'grow': 3000})], 16_000)
sub('b2', 'fixer', 'claude-sonnet-fake', [('Edit', {'file_path': '/demo/a.py'}, 'ok', {'grow': 4000})]
    + [('Bash', {'command': 'cargo test -p core'}, 'ok', {'grow': 7000, 'dur': 240}) for _ in range(4)], 48_000)
sub('c3', 'fixer', 'claude-sonnet-fake', [('Edit', {'file_path': '/demo/b.py'}, 'ok', {'grow': 4000}), ('Bash', {'command': 'pytest -q'}, 'ok', {'grow': 6000, 'dur': 40})], 16_000)
sub('d4', 'explorer', 'claude-opus-fake', [('Grep', {'pattern': 'Y'}, 'b.py:2', {'grow': 6000}), ('Read', {'file_path': '/demo/b.py'}, 'w' * 600, {'grow': 20000})], 48_000)
print('wrote', out)
