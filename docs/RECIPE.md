# Recipe: Claude Code without waste

Distilled from months of directing Claude Code agents on private projects, where every rule below was born from a
measurement on the transcripts. Goal: **the highest quality at the lowest cost and the least context**. A waste is
removed at its cause, never by cutting verification or tests. The "why" of each point is the measurement quoted: without
it a rule gets violated at the first chance. Numbers come from the owner's sessions (list prices of autumn 2026, one
developer, a handful of projects): see [MEASUREMENTS.md](MEASUREMENTS.md) for where each one comes from and what it
does not prove.

## Principles: how a rule is written, tried and removed

These apply to everything that talks to an agent: CLAUDE.md, rules, skills, briefs, agent definitions, hook messages, handoffs.

1. **Everything in its place.** A fact needed in every session that the repo does not say goes in CLAUDE.md (kept under ~200
   lines). A procedure or one area's knowledge goes in a skill, a `paths:`-scoped rule or a document CLAUDE.md points to. A
   rule with no exception whose violation does real damage goes in a hook, the only place where it always holds. A preference
   is one line with its reason, never a hook. A fact lives in one place.
2. **Outcome and boundaries, not procedure.** Write the goal, why it matters, what not to touch and how the end is recognised;
   the agent chooses how. Numbered steps stay where order or completeness really matter: migrations, releases, formats a
   script re-reads, sequences with external effects.
3. **Scope and reason in every rule.** Say what it applies to and why it exists, with the measurement or incident that made it.
   No emphasis in place of a reason: recent models apply rules literally, and a rule that is too broad blocks lawful work too.
4. **Rules expire.** Each was born from a measurement on one model. At every model change, and when its reason no longer holds,
   retry without it; if the outcome is the same, delete it. First candidates: fixed delegations to subagents, numeric
   thresholds, imposed verifications, style caps, cautions accumulated in notes. Removing a rule is as much an improvement as
   adding one.
5. **With and without, on fixed cases.** A new rule or skill is born after seeing the failure without it, and stays only if it
   improves a fixed set of cases, counting steps and cost as well as outcome ([BENCH.md](BENCH.md)). Without the comparison the
   cost is certain and the benefit is not. Do not have a model generate skills or CLAUDE.md files: in published studies the
   generated ones do not improve the outcome and cost more.
6. **A declared way out.** In every brief, handoff and report, "I cannot", "blocked by X" and "this request looks wrong" are valid
   outcomes. An impossible task with no way out produces shortcuts: rigged tests, special cases, bypassed restrictions. A hook
   that blocks says what is forbidden, why, and what to do instead.
7. **The brief is all the subagent knows.** Goal and why, what is already known or ruled out, boundaries, end criterion, report
   shape, plus the starting data you already hold (files and lines, a twin to copy, signatures). Delegate big independent work;
   what closes in a few calls is done directly.
8. **To each executor its own.** What only a weaker model needs (explicit steps) goes in its own brief or harness, not in the
   rules everyone reads.

## 1. The cost law

Every turn re-reads the whole context: **cost = turns x context**. Two levers:

1. **fewer turns**: the right starting data (briefing, file:line, contract), independent commands in the same response,
   builds in the foreground with a timeout, no wait loops;
2. **less context**: little loaded at every turn (CLAUDE.md, rules, skill/agent/MCP descriptions), reads in pieces, bulky work
   delegated to subagents that die afterwards.

Reference measurements (one private project, Oct 2026): an orchestrator with 1047 turns at up to 906k of context cost ~143 $,
against 58 $ for 28 subagents; subagents given 6-8 items each ran 215 turns and 388k of context apiece, with 1-3 items a third
of the cost; a subagent with all tools starts at 48k tokens, with a restricted `tools:` list at 16k.

## 2. Fixed context (paid at EVERY turn of every session and subagent)

| What | Target | How |
|---|---|---|
| root `CLAUDE.md` | under ~200 lines (the documentation's own threshold: beyond it adherence drops), never over ~20 KB; a **router**, not an encyclopedia | what the code does not say: purpose, non-obvious commands, rules with their why, an "area -> what to read" table; area facts in subsystem documents |
| nested `CLAUDE.md` | one per subfolder with its own constraints, short | loaded only when working there |
| `.claude/rules/*.md` | **always** with `paths:` | a rule without `paths:` is loaded always: CLAUDE.md in disguise |
| skills, agents, MCP, plugins | skill description = only when to use it (<= ~500 chars), minimal `tools:` for agents, `deniedMcpServers` for useless connectors | everything in the list is paid at every turn |

Huge documents (status, maps) are **never read whole**: CLAUDE.md states their weight and a script extracts the section of the area.
A `# Compact instructions` section says what survives compaction. `tools/audit.py` measures all of this.

## 3. Briefing instead of exploration

A `SessionStart` hook that prints branch, modified files, open worktrees, active handoffs with their status line and the last commits
saves the opening `git status` + `ls` + index reads. For big projects: an area briefing script and a signature index.

## 4. Verification at minimal cost (instead of reviews)

- A `verify.sh` that runs only the suites tied to the diff and filters the output to errors; `--full` for everything. A session
  does not run the whole suite at every step.
- **No automatic reviewer, no cascade of reviews**: the orchestrator re-reads the diff. Repeating a rule in the prompt does not prevent
  its violation (measured: 2 defects of 9 violated invariants copied in full into the prompt); only reading the diff catches it.
- A test for every logic fix; no "done/works" claim without a test or a measurement quoted; code never run stays "not proven".

## 5. Guards (hooks; zero tokens when they do not fire)

The plugin ships two: `agent-model-guard.py` (blocks a subagent with no model; warns when a call raises the model above the
definition's) and `context-guard.py` (context thresholds and anomalies, section 6). Each came from an incident or a measurement,
and each was later corrected by measuring it again: of 58 model blocks the model changed twice and each time cost a turn (so
that one became a warning); 128 of 146 "backtick in git commit" blocks were false positives (so the match was narrowed to the
`-m` argument). **A guard answers with `permissionDecision: "deny"` and the reason, not with a mute refusal**, and every change
to a hook gets its case in a test ([tests/test_hooks.py](../tests/test_hooks.py)).

## 6. Subagents: model, size, contract

- **Always decide the model** (the hook enforces it): `haiku` to search, locate, write documents from given facts, read logs; it
  closes under 100k (above it costs 5x with the embedded price table) and does **not** write code to compile in a loop; `sonnet`
  as the default to implement with a clear contract or cause, tests, merges with a build; `opus` only for an unknown cause, a new
  core, design. Never `general-purpose` to write code: there is always an agent with a brief.
  Raising the model above the definition's deserves a line `Why opus: ...` in the prompt. Measurement: 12 opus implementers = 52 $
  of 69 on items that already had a contract; sonnet about 1.1 $ per agent.
- **1-3 coherent items per agent**, goal under ~80 calls. An item crossing three layers (logic, boundary, view) is two or three
  agents in sequence in the same worktree.
- **Core to the orchestrator, periphery to subagents** (under ~100 lines or ~5 files it is done directly); a prompt with goal, why and
  starting data; an `explorer` map before wide items; **check the item is not already done** (in one wave 8 of 20 subagents found
  the item already done on the base).
- **Short outcome-shaped reports**: done/partial/blocked per item with commit and test, residue; no code summaries (<= 30 lines).
- **Roles** (create only those the project needs): `explorer` (haiku, read-only), `fixer` (sonnet: 1-3 defects from cause to test),
  `integrator` (sonnet: merges parallel worktrees), `archivist` (haiku: documents after a session), `usage-analyst`.
- **Build pace**: in compile-heavy projects the critical path is the build, not the model. Measured on one Rust project: subagents
  spent 72% of their wall time waiting for cargo and orchestrators 90% waiting for subagents (`tools/pace.py`). Fix the build
  workflow (shared cache, locks, narrow test targets) before tuning prompts.

## 7. The orchestrator's context is measured

`context-guard.py` writes to the orchestrator at **150k** (delegate searches, builds, tests), **250k** (finish the item, prepare the
handoff), **350k** (limit: close, tell the user); to haiku subagents at 80k, to the others at 150k and 250k. It reports identical
builds repeated, `until`/`sleep` waits of 10 s or more, and failures in series. Read each as a symptom and fix the cause:

| Symptom | Typical underlying cause |
|---|---|
| read burst at the start | the prompt gave no contract, paths, example to copy |
| read burst of the orchestrator while designing | opening exploration not delegated: past ~5 code reads an `explorer` returns `file:line` |
| same build repeated | an unread error, a flaky test, a lock, an invalidated cache |
| wait loops | build started in background without the Bash timeout, or a long non-build job waited with `sleep`/`until` instead of one `run_in_background` |
| failures in a row | wrong environment (worktree, variables, permissions), not the code |
| repeated conflicts on one file | a file shared by parallel items: split it or serialise |
| high orchestrator context | mechanical work not delegated |
| images past ~30k of context | a screen test with no numeric result from the script |

A session **does not stop after one item** if it is under 250k: it moves to the next. `autoCompactWindow` (~400k) is only the safety net.

## 8. Continuity between sessions

Handoff in `handoff/<feature>/README.md` (status line first, goal, verifiable end criterion, phases, next step) only for multi-session
work; closed = deleted. State in one place; facts in subsystem documents; no parallel changelog. The `handoff` skill does resume /
plan / close, with a resume prompt of <= 15 lines. The end criterion of a handoff is a `/goal` condition that names the verification command.

## 9. Measure and iterate

- Measure with the tools: `audit.py` is the starting point of every optimisation, `usage.py` the cost, `pace.py` the pace,
  `build_times.py` before/after a build change.
- After a wave of subagents or a session with anomalies: the `usage-analyst` agent. It fixes the **workflow** (scripts, agents,
  skills, settings, briefs), never the product.
- **Pace counts as much as cost**: an autonomous run that slows down is a waste even when it is cheap.
- **Skills as code**: written or changed after seeing the failure without them, one change at a time, kept only if they improve a
  fixed set of cases (the bench); a Gotchas section grows from observed errors, not written in advance; a skill the base model does
  not make better is deleted. A skill's trigger description is tested on ~20 requests (half should fire it, half "nearly" but not);
  `claude plugin validate` catches malformed frontmatter, which makes a skill never fire.

## 10. Choices and freedoms (what a project's CLAUDE.md can declare)

- **The smallest change that solves everything**: before writing new code, look for it in the repo, then the standard library, then
  an installed dependency; never a new dependency for a few lines; validation at boundaries, security and error handling are not
  cut. Before changing a function's signature or behaviour, find **all** callers. A closing report ends with one or two lines: what
  was not verified and which risks remain. (A third-party benchmark of such a rule, 585 sessions on one model without CLAUDE.md,
  reported -53% code and -26% cost at equal correctness, savings mostly on vague requests and front-end work.)
- **No debug spiral, no digressions**: after three failed attempts on the same problem stop tweaking the code, name the hypothesis that
  may be wrong and check it with a measurement or one question; a secondary problem found on the way is reported at the end, not
  fixed in passing. Reports start from the outcome; a cause is stated only if evidence shows it, otherwise it is a hypothesis.
- **Adoption, not overwrite**: a failed read is not "empty"; three states (*could not ask* != *not there* != *there*) before any write
  that starts from a read state.
- One package manager per repo; baseline tests green (a red is diagnosed, not filed as "known"); `/plan` before tasks over ~3 files;
  no feature called finished without a test; never `git stash` where worktrees are used (`refs/stash` is shared).
- Still to confirm with the user: destructive operations outside the repo (real hosts, production backends, external services),
  force pushes, deletion of user data.

## 11. A model that fixes its own workflow needs a limit

If agents may edit the shared rules, bound them: an agent alone may correct an error, make a guard more precise when it fires for
nothing, or delete a rule a measurement contradicts, with the measurement in the commit; a new rule, threshold or hook needs the
with/without comparison (the bench, or at least two concordant measured cases) or becomes a proposal for the human. Every hook change
carries its test case. Why: without a limit, rules re-accumulate one plausible correction at a time. Confirmations before destructive
or external operations and guards on secrets are never weakened by an agent.
