# The A/B bench for rules (`tools/bench.py`)

Principle 5 of the recipe: a rule, a skill or a hook stays only if it improves a fixed set of cases, counting outcome, turns and
cost. The bench runs the same tasks with `claude -p` under different configurations and compares. It is used by whoever changes
a rule, before keeping it.

## Commands

```bash
B=plugins/claude-code-method/tools/bench.py
python3 $B run --dry-run                        # what it would do: copies, commands, caps, verification (does not launch claude)
python3 $B run                                  # all tasks x full,bare x 3, sonnet, effort medium
python3 $B run --config full,project-only -n 5 --tasks my-task.json
python3 $B report bench/results/<file>.jsonl [more.jsonl]      # rebuild the report, also merging rounds
python3 $B probe                                # what each configuration really sees (haiku, about 1 cent each)
python3 $B create --repo ~/code/X --commit <sha> --id <name> --command '<test command>' --request '<text>'
python3 $B check                                # each task: verification red at the start, green with the solution
```

A full round of 3 tasks x 2 configurations x 3 repetitions costs up to the sum of the per-run caps (the task `cap_usd`, default 1 $):
decide before launching, run it in the background, it takes tens of minutes. Data lives in `tools/bench/` (override: `CCM_BENCH_DIR`).

## Data

- `tasks/<id>.json`: `repo`, `start` (the parent commit), `solution` (the original commit), `request` (as the owner would write it: the
  outcome and the interface the tests require, not the solution), `verify.files` (taken from `solution` and written over the agent's
  work), `verify.command` (exit code 0 = passed), `cap_usd`, `cap_turns`, `cap_seconds`.
- `create` makes a task from a commit (its parent, the tests it touches); `check` validates it: a task whose verification already
  passes at the start, or fails with the real solution, measures nothing.
- `configs.json`: each configuration is `args` for `claude` and an optional `env`. Add one there, then run `probe` to see what it
  really excludes.
- `results/*.jsonl`: one line per run (outcome, exit code, end reason, turns, cost, duration, diff, tokens, configuration footprint: skills,
  agents, hooks fired, memory, version). Full streams in `results/log/` (not versioned).

## What each configuration excludes (probe of 2026-11-11, Claude Code 2.1.322, the author's setup)

| config | global CLAUDE.md | project CLAUDE.md | own skills | own agents | hooks | initial context |
| :-- | :-- | :-- | :-- | :-- | :-- | --: |
| full | yes | yes | 8 | 3 | SessionStart, UserPromptSubmit, Stop, Pre/PostToolUse | 42k tokens |
| bare (`--safe-mode`) | no | no | 0 | 0 | none | 20k |
| project-only (`--setting-sources project,local`) | no | yes | 0 | 0 | none | 33k |
| global-CLAUDE.md-only | yes (system prompt) | no | 0 | 0 | none | 23k |

Discarded, with the proof: `--bare` requires `ANTHROPIC_API_KEY` (the machine used OAuth, which `--bare` does not read);
`--max-turns` is accepted but was not applied (cap 2, 4 turns executed), so the bench counts stream messages itself and kills the process.
Same in every configuration: explicit model and effort, `--strict-mcp-config` (no claude.ai connectors: Gmail, Drive... are external
actions, and in "full" they added ~430 tools), no project memory (the copy has a new path), session `CLAUDE*` variables stripped.

## Safety: what is guaranteed and what is not

- Copy: `git init` + `fetch` of the start commit only from the local repo into a temporary folder, deleted at the end (`--keep` to look
  at it). No remote and no later history: the solution is unreachable. `claude purge` removes the path's trace from `~/.claude`.
- Bash and children run in Claude Code's sandbox (bubblewrap): writes only in the copy and `$TMPDIR`, network closed,
  `allowUnsandboxedCommands: false`. Proven: `touch ~/x` -> "Read-only file system". Push is impossible: no remote, network closed.
- Edit/Write do not go through the sandbox: outside the folder they would ask permission, and with `--permission-prompts none` they are
  denied. Not proven for every tool; WebFetch and WebSearch are denied.
- **Not guaranteed**: reading. The sandbox leaves almost the whole machine readable (`~/.ssh` too): tasks must neither ask for nor contain secrets.
  Hooks of the "full" configuration run outside the sandbox, as in a normal session.
- The verification runs agent-written code: the bench launches it in `bwrap` (read-only root, writable copy, no network). Without
  `bwrap` it runs uncovered and the record says so (`verify_isolated`).

## Known limits

- **Few tasks, all from one repo and small**: they say something about targeted fixes, nothing about long work or about delegation to
  subagents. In the author's history the rule-A/B itself was only piloted (1 task, 1 repetition per configuration; the full round of
  3 x 2 x 3 was costed at up to 18 $ and never run): a *method* is published here, not an effect.
- The verification is the original commit's test: it rewards whoever rebuilds the same interface (so the request names it). It does
  not measure style, regressions outside the tests, or respect of conventions.
- `total_cost_usd` is the API-equivalent cost computed by Claude Code, not a subscription invoice. A run stopped by the bench (turn or
  time cap) has no final event: empty cost, counted as failed, and listed among abnormal ends.
- `--max-budget-usd` is checked after each turn: spend can exceed the cap by a turn.
- The sandbox and the absence of MCP make "full" a little different from a live interactive session.
- The report's Fisher p pools tasks (treats them as equivalent): an order of magnitude, not a test. With fewer than ~10 runs per cell, a
  difference in cost or turns inside the min-max ranges is not an effect.
