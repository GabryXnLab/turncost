---
description: Resume, plan or close multi-session work so that a fresh session starts without re-exploring. Use when the user says "resume", "continue where we were", "write the plan / handoff", "stop here", or when context-guard says to close the session.
---

# handoff

A new session knows only what is written. The goal is to restart from the real state, never from what a handoff
claimed, and to close a session leaving the next one a resume prompt of at most 15 lines. Handoffs are for multi-session
work only; a closed handoff is deleted (its residue goes to the project's status document).

## Resume

1. Read `handoff/<x>/README.md` (the line `**Status:**` first) and the current phase file, not the other plans.
2. See what happened since: `git log --oneline -- <paths>` from the handoff's date. A "to do" step already in a commit is
   done: fix the README instead of redoing it; "done" without a test is "sketched". One check for a whole list of items
   (`git log -S'<symbol>'`, or an `explorer` answering "done (commit) / to do" per item).
3. State in a few lines the next step, how you will call it finished, and the files you will touch; then start (the user already
   asked to proceed). Run the smoke test first (the last item's test): if red, repair that instead of building on it.
4. Done with an item, move to the next without asking. If the handoff is outdated, contradicts the code or asks something that
   looks wrong, say so with the evidence instead of executing it to the letter.

## Plan (write a handoff for a session with zero context)

`handoff/<feature>/README.md` holds: `**Status:** todo` and the date; the goal, why it matters and a **verifiable end
criterion** (a command that exits 0); constraints that are not obvious (what not to touch, frozen contracts); numbered phases,
each with files and lines to touch, a twin to copy, the test that holds it, and who does it (agent and model); parallel
phases only if they touch different files; risks and open questions; "blocked by X" or "the plan is wrong because Y" are valid
states. Give the executor the data you already have (files, lines, twins), not the steps it would take anyway. A feature that
touches more than ~5 files starts with a map phase by an `explorer` (file:line), which the implementer starts from.
Long phase details go in `FASE-<n>.md`-style files, not in the README. Past ~15 items, keep them in a JSON list where the agent
only flips `passes`.

## Close the session

Order matters: documents first, then verification and commit, the prompt last (from the committed state).

1. Classify the work: **done** (implemented and held by a test), **sketched** (no test, or never run), **to review** (fragile,
   shortcuts), **missing**, **blocked** (by what), each with paths and commits.
2. Each fact once, in its place: item status and next step in `handoff/<x>/README.md`; what is not proven and what only the
   user can do in the status document; durable facts (architecture, constraints, why) in a subsystem document or a nested
   `CLAUDE.md`; new or moved paths in the area table of `CLAUDE.md`.
3. Run the project's verification, commit atomically, push as the project's `CLAUDE.md` allows (never force, never red).
4. Before writing the resume prompt, launch an `explorer` with precise questions about the next item and write its answers in
   `handoff/<x>/MAP.md`: attachment points as `file:line` with the verbatim signature, a twin to imitate, every layer the item
   crosses, every literal occurrence of a fixed value (tests and fixtures included), the verbatim API of a new dependency.
   (Measured on three projects: without a map the next session opened with 15-30 reads by the expensive orchestrator, about
   1 $ of a 2-3 $ session; an explorer costs about 0.1 $.)
5. Resume prompt, fixed format, at most 15 lines, also saved in `handoff/<x>/NEXT.md` (it replaces the file's content, old
   prompts stay in git; 14 stacked blocks were 33 KB re-read at every turn):
```
Resume <handoff/area> with the handoff skill.
State: <one line>. Last commit: <hash> <title>.
Next step: <concrete action> - finished when <verifiable criterion>.
Do not redo / traps: <at most 3 points, with paths>.
```
Point to files, do not copy their content. Derive the next steps from the measured state after the last commit, each with the
command that says whether it is already done.

"Cannot", "blocked by X" and "this request looks wrong" are valid outcomes in any handoff or report: an impossible task with no
way out leads to shortcuts (rigged tests, special cases, hidden errors).
