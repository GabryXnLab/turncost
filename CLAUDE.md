# CLAUDE.md - turnwise (working name: claude-code-method)

Public repository: a Claude Code plugin (`plugins/turnwise/`) with analysis tools, an A/B bench, two hooks, skills and agents, plus the
method in `docs/`. **Every tracked file is public**: no hostnames, IPs, personal names, absolute home paths or real transcripts. Examples
use only synthetic data (`examples/`). Language: English.

## Commands

- Full check (validates, installs from a clean copy into a temporary config dir, hook tests, tools on the fixture): `tests/run.sh`
- Public guard (build-kit scanner on HEAD, `BUILD_KIT_DIR` and optionally `PUBLIC_SYNC_PATTERNS_FILE`): `scripts/public-guard.sh`; run it before every push.
- Hook tests only: `python3 tests/test_hooks.py`. Every change to a hook gets a case there.
- Plugin names starting with `claude-` are reserved by Claude Code: do not rename back.
- Regenerate the fixture: `python3 examples/make_fake_transcripts.py examples/fake-transcripts/demo` (deterministic).

## Rules

- A number in `docs/` or the README needs its origin in `docs/MEASUREMENTS.md` or a command that reproduces it; otherwise it is "declared".
- A new rule/hook/skill needs the with/without comparison (`tools/bench.py`) or two measured concordant cases.
- Scripts depend only on the Python standard library.
