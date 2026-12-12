**143 $ against 58 $ in one real session: the orchestrator alone cost ~143 $ (1047 turns, context up to 906k), its 28 subagents 58 $. Cost = turns x context.** Declared in `docs/MEASUREMENTS.md`, not re-verified (the transcripts are private); the tools here reproduce the same kind of figure on your own sessions: `python3 plugins/turnwise/tools/usage.py`.

# turnwise

*(working repository name: `claude-code-method`; the plugin is called `turnwise`, because plugin names starting with `claude-` are reserved.)*

A Claude Code plugin and a method for keeping agent work cheap and predictable, built on one measured law:
**cost = turns x context**, because every turn re-reads the whole context. It packages

- **analysis tools** that turn Claude Code transcripts into numbers: cost per session and per subagent, context curve, repeated
  builds, wait loops, wall-clock pace, build durations, the fixed context a project pays at every turn (`tools/usage.py`, `audit.py`,
  `pace.py`, `build_times.py`);
- an **A/B bench for rules** (`tools/bench.py`): the same tasks run with `claude -p` with and without a rule/skill/CLAUDE.md, counting
  pass rate, turns, cost;
- two **hooks**: `context-guard` (context thresholds at 150k/250k/350k, repeated builds, wait loops, failure streaks) and
  `agent-model-guard` (a subagent must have a model; raising it above its definition's needs a stated reason);
- **skills** (`handoff`, `decisions`, `claude-md-governance`, `analyze-usage`) and **agents** (`explorer`, `usage-analyst`);
- the written method: [docs/RECIPE.md](docs/RECIPE.md), with each number tied to its origin in [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md).

Built by directing AI coding agents; every claim below is backed by a test or a measurement in this repo, or is flagged as declared
from private sessions that cannot be published (transcripts contain personal data).

## What was measured (and what you can re-run)

| Claim | Where it comes from | Reproduce |
|---|---|---|
| One orchestrator session: 1047 turns, context up to 906k, ~143 $ API-equivalent vs 58 $ for its 28 subagents | one private project, Oct 2026: *declared, not re-verifiable here* | `python3 plugins/turnwise/tools/usage.py` on your own sessions |
| A subagent with all tools starts at 48k tokens, with a restricted `tools:` list at 16k | same | `tools/usage.py <session>` (per-subagent "ctx max") |
| 12 opus implementers = 52 $ of 69 on items that already had a contract; sonnet ~1.1 $ per agent | one project, Oct 2026: *declared* | `tools/usage.py` (per type and model) |
| Guards corrected by measuring them: of 58 model blocks the model changed twice; 63% of "N reads in a row" warnings fired for nothing | 30 days, 729 sessions, 2726 subagents: *declared* | same tools on your transcripts |
| Tools and hooks work as described | this repo | `tests/run.sh` (validates and installs the plugin from a clean copy into a throw-away config dir, runs 16 hook cases, runs every tool on synthetic transcripts, checks the toy bench task) |

Everything with its limits: [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md). Not shown anywhere here: that the recipe's rules improve
*your* outcomes. That is what the bench is for, and its own history is thin (see Limits).

## Quickstart (about 10 minutes)

```bash
# 1. install (needs Claude Code >= 2.1.x)
claude plugin marketplace add <path-or-git-url-of-this-repo>
claude plugin install turnwise@turnwise          # or in a session: /plugin marketplace add ... then /plugin

# 2. try the tools on the synthetic transcripts shipped here (no real data, no model calls)
X=examples/fake-transcripts/demo; P=plugins/turnwise/tools
python3 $P/usage.py --transcripts $X             # orchestrator vs subagents, anomalies planted in the fixture
python3 $P/pace.py  --transcripts $X             # where the wall-clock goes
python3 $P/build_times.py --transcripts $X

# 3. on your own project
python3 $P/audit.py ~/code/my-project            # fixed context + configuration + recent sessions: start here
python3 $P/usage.py --dir ~/code/my-project --list 10

# 4. the whole check (also runs scripts/public-guard.sh when a build-kit checkout is available)
tests/run.sh
```

Skills appear as `/turnwise:handoff`, `/turnwise:analyze-usage`, `/turnwise:decisions`, `/turnwise:claude-md-governance`.
Tools read `~/.claude/projects/` (or `$CLAUDE_CONFIG_DIR`); `--transcripts DIR` points at any folder of session files. Prices are an
embedded, overridable table (`--prices`): costs are API-equivalent, for comparing sessions, not an invoice.

## Limits

- The numbers in the recipe come from **one developer's sessions on a few private projects**, one model generation, autumn 2026. Treat
  them as order-of-magnitude evidence and re-measure on your own transcripts.
- The bench is a *method*. In the author's history the rule A/B (full vs bare configuration) was only piloted: 1 task, 1 repetition per
  arm. The full round (3 tasks x 2 configurations x 3 repetitions, up to 18 $) was designed and not run end to end. The toy task here only proves the
  plumbing. Caveats in [docs/BENCH.md](docs/BENCH.md): few small tasks from one repo, the verification rewards the original interface,
  Fisher p pools tasks.
- Hooks were exercised with piped JSON in `tests/test_hooks.py`; they were **not** exercised here in a live interactive session of the
  published version (the originals ran daily in the author's setup).
- Some recipe rules are explicitly time-limited: each was born from one model's behaviour and the recipe says to retry without it at every
  model change.
- Linux/macOS with Python 3.9+; the bench's verification isolation uses `bwrap` when present (Linux only), otherwise it runs uncovered and says so.

## Status

0.1.0, extracted from a private working setup. The owner and author fields of the manifests are the placeholder "turnwise contributors" until a publishing identity is chosen; the repository name is provisional. Names, paths and project specifics were removed; the scripts were translated and
generalised, so they are not byte-identical to the originals.

## License

MIT (see `LICENSE`).
