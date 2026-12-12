# Where the numbers come from

Everything quoted in the recipe and in the article, with its origin and what it does not show. All sessions are one developer's, on
private projects, Claude Code, Oct-Dec 2026. The raw transcripts are not published (they contain personal data); the tools in
`plugins/claude-code-method/tools/` reproduce every figure of this kind on your own sessions.

| Figure | Origin | Not shown |
|---|---|---|
| Orchestrator: 1047 turns, context up to 906k, mean 527k = 552M tokens re-read from cache; ~143 $ vs 58 $ for 28 subagents | one session of one mobile/desktop project, 2026-10-07/08 (docstring of `hooks/context-guard.py`; reference measurements of the original recipe) | one session; cost is API-equivalent from list prices, not an invoice |
| Subagents with 6-8 items: 215 turns and 388k each; with 1-3 items a third of the cost | same project | no controlled comparison: items differ |
| Subagent with all tools starts at 48k tokens; with restricted `tools:` at 16k | same project, startup context of a subagent | depends on the number of tools/MCP servers of that setup |
| 86 general-purpose subagents on the top model = more than half of subagent tokens | 2026-10-04 transcripts (docstring of `agent-model-guard.py`) | |
| 12 opus implementers = 52 $ of 69, on items that already had a contract; sonnet about 1.1 $ per agent | one project, Oct 2026 | outcomes were not graded against a fixed set: it shows cost, not that sonnet was equally good everywhere |
| 58 model-guard blocks: model changed 2 times; every other call re-issued with a justification, 1 extra turn at ~124k mean context | 30-day transcript measurement (729 sessions, 2726 subagents, 2835 `Agent` calls), 2026-10-12 to 11-11 | a firing count, not a causal effect |
| "N reads in a row" warning: 63% fired for nothing; an edit within 3 calls 50% after the warning vs 49% without | same 30-day set, 1556 firings; false-positive shares from hand-read samples of ~15 | the removal is justified by absence of effect, not by harm |
| 150k warning to the orchestrator: delegation share 7.7% -> 15.7%; 250k obeyed 11 of 11; 350k never fired (max 333k, median 111k, p90 234k) | same 30-day set | no causal control |
| 150k warning to subagents: 3 of 15 sampled handed back unstarted/partial work citing the guard; 26% of 202 agents with final text closed partial | same | the text was rewritten after this; the new text was not re-measured at the time of writing |
| `git commit -m` backtick guard: 128 of 146 blocks (88%) were false positives | same | |
| Relay of subagent anomalies to the orchestrator: 972 relays in 276 sessions, no visible effect | same | |
| Subagents of a Rust project 72% of wall time waiting for cargo, orchestrators 90% waiting for subagents | one project, Nov 2026 | one project; Rust-specific |
| Initial context 42k (full) / 20k (`--safe-mode`) / 33k (project only) / 23k (global CLAUDE.md only) | `bench.py probe`, Claude Code 2.1.322, 2026-11-11, owner's setup (8 skills, 3 agents, 5 hook kinds in the "full" config) | depends on the person's own setup |
| A/B pilot, 1 task x 1 repetition: both configurations passed in 5 turns; cost 0.161 $ (full) vs 0.060 $ (bare) | `bench.py`, 2026-11-11, sonnet/medium | a single pair: an anecdote, not an estimate |
| Role bench: 144 runs, n = 3 per cell, 6-8 cases | a separate harness not included here | different question (which model for which role) |
| Third-party: -53% code, -26% cost at equal correctness (585 sessions, one rule set, one model) | quoted from a public benchmark of a "smallest change" plugin; not reproduced here | not our measurement |

Rule of the repo: a figure that cannot be tied to a command or a file here is flagged "declared, not re-verified".
