"""Cases for the two hooks. Every change to a hook gets its case here (recipe section 5). Run: python3 tests/test_hooks.py"""
import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, 'plugins', 'turncost', 'hooks')


def write(path, text):
    with open(path, 'w') as f:
        f.write(text)


def run(hook, payload, env=None):
    e = dict(os.environ, **(env or {}))
    return subprocess.run([sys.executable, os.path.join(HOOKS, hook)], input=json.dumps(payload), capture_output=True, text=True, env=e)


def context_of(r):
    return json.loads(r.stdout)['hookSpecificOutput']['additionalContext'] if r.stdout.strip() else ''


class ModelGuard(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, '.claude', 'agents'))
        write(os.path.join(self.proj, '.claude', 'agents', 'impl.md'), '---\nname: impl\nmodel: sonnet\n---\nbody\n')
        self.env = {'CLAUDE_PROJECT_DIR': self.proj, 'CLAUDE_PLUGIN_ROOT': os.path.join(ROOT, 'plugins', 'turncost'), 'CLAUDE_CONFIG_DIR': self.proj}

    def call(self, **inp):
        return run('agent-model-guard.py', {'tool_input': inp, 'cwd': self.proj}, self.env)

    def test_blocks_subagent_without_model(self):
        r = self.call(subagent_type='general-purpose', prompt='x')
        self.assertEqual(r.returncode, 2); self.assertIn('has no model', r.stderr)

    def test_passes_with_model(self):
        self.assertEqual(self.call(subagent_type='general-purpose', model='haiku', prompt='x').returncode, 0)

    def test_passes_when_definition_has_model(self):
        r = self.call(subagent_type='impl', prompt='x'); self.assertEqual(r.returncode, 0); self.assertEqual(r.stdout, '')

    def test_builtin_types_pass(self):
        self.assertEqual(self.call(subagent_type='Explore', prompt='x').returncode, 0)

    def test_raising_model_warns_but_does_not_block(self):
        r = self.call(subagent_type='impl', model='opus', prompt='x')
        self.assertEqual(r.returncode, 0); self.assertIn('costs more', context_of(r))

    def test_why_line_silences_the_warning(self):
        r = self.call(subagent_type='impl', model='opus', prompt='Why opus: unknown cause.\nrest')
        self.assertEqual(r.returncode, 0); self.assertEqual(r.stdout, '')

    def test_plugin_agent_is_known(self):
        r = self.call(subagent_type='turncost:explorer', prompt='x')   # defined in the plugin with model: haiku
        self.assertEqual(r.returncode, 0)


class ContextGuard(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.tp = os.path.join(self.d, 's1.jsonl')
        self.env = {'CCM_STATE_DIR': os.path.join(self.d, 'state'), 'CLAUDE_PLUGIN_ROOT': ROOT}

    def transcript(self, tokens, model='claude-opus-x'):
        write(self.tp, json.dumps({'type': 'assistant', 'message': {'model': model, 'usage': {'input_tokens': 1, 'cache_read_input_tokens': tokens}}}) + '\n')

    def post(self, tool='Bash', cmd='ls', event='PostToolUse', **extra):
        return run('context-guard.py', dict({'session_id': 's1', 'transcript_path': self.tp, 'tool_name': tool, 'tool_input': {'command': cmd},
                                              'hook_event_name': event}, **extra), self.env)

    def test_silent_below_150k(self):
        self.transcript(100_000); self.assertEqual(self.post().stdout, '')

    def test_warns_at_150k_once(self):
        self.transcript(160_000)
        self.assertIn('160k', context_of(self.post())); self.assertEqual(self.post().stdout, '')

    def test_third_identical_build_is_flagged(self):
        self.transcript(10_000)
        outs = [context_of(self.post(cmd='pytest -q')) for _ in range(3)]
        self.assertEqual(outs[:2], ['', '']); self.assertIn('3rd time', outs[2])

    def test_edit_resets_the_build_counter(self):
        self.transcript(10_000)
        self.post(cmd='pytest -q'); self.post(cmd='pytest -q'); self.post(tool='Edit')
        self.assertEqual(context_of(self.post(cmd='pytest -q')), '')

    def test_short_sleep_is_not_a_wait(self):
        self.transcript(10_000)
        for _ in range(4):
            self.assertEqual(self.post(cmd='sleep 3; echo ok').stdout, '')

    def test_third_long_sleep_is_flagged(self):
        self.transcript(10_000)
        outs = [context_of(self.post(cmd='sleep 30')) for _ in range(3)]
        self.assertIn('third sleep', outs[2])

    def test_four_failures_in_a_row(self):
        self.transcript(10_000)
        outs = [context_of(self.post(event='PostToolUseFailure')) for _ in range(4)]
        self.assertIn('4 failed commands', outs[3])

    def test_haiku_subagent_threshold_is_80k(self):
        self.tp = os.path.join(self.d, 's1', 'subagents', 'agent-a1.jsonl'); os.makedirs(os.path.dirname(self.tp))
        self.transcript(90_000, model='claude-haiku-x')
        self.assertIn('90k', context_of(self.post(agent_id='a1')))

    def test_never_fails_on_garbage(self):
        r = subprocess.run([sys.executable, os.path.join(HOOKS, 'context-guard.py')], input='not json', capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


if __name__ == '__main__':
    unittest.main()
