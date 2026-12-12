---
description: Measure what Claude Code sessions cost and where the waste is, from the transcripts. Use when asked why a session or an agent wave was expensive or slow, to audit a project's fixed context, or to compare before/after a workflow change.
---

# analyze-usage

Cost = turns x context: every turn re-reads the whole context. The tools below turn the transcripts in
`~/.claude/projects/` into numbers; run them instead of reading transcripts (they are too large).

```bash
T="${CLAUDE_PLUGIN_ROOT}/tools"
python3 $T/audit.py <repo>                    # fixed context + configuration + last sessions: start here
python3 $T/usage.py --list 10 --dir <repo>    # recent sessions: cost, peak context, cache hit
python3 $T/usage.py <session>                 # orchestrator vs subagents, call categories, anomalies
python3 $T/usage.py <session> --agent <id> --from 0 --to 60     # why: the call sequence of one agent
python3 $T/pace.py --dir <repo>               # wall-clock: builds, waits, reads, waiting for subagents
python3 $T/build_times.py --dir <repo> --from 2026-01-01        # build durations, before/after a build change
```

Read an anomaly as a symptom and fix its cause: a read burst at the start means the prompt gave no paths or contract;
the same build repeated means an unread error or a flaky test; wait loops mean a build that should run in the foreground
with a timeout; high orchestrator context means mechanical work that was not delegated (`docs/RECIPE.md` §6).
For a deeper pass delegate to the `usage-analyst` agent. To keep or drop a rule, use the A/B bench (`tools/bench.py`,
`docs/BENCH.md`) instead of an impression.
