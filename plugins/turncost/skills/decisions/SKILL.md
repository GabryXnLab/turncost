---
description: Collect ALL the decisions that belong to the human in a project (the ones blocking autonomous work and the ones that unblock future work) and put them to the user at once in the question form, then apply the answers. Use when asked why autonomous work is stopped and the cause is a pending decision, or when asked "which decisions do I have to make".
---

# decisions

Autonomous agents stop on "needs a human decision", and the questions end up scattered across handoff files, status documents
and open-points lists. When the user asks why work is stopped, bring all of them at once, in the question form (AskUserQuestion).

1. **Find them**, in parallel: handoffs whose status is "decision" (the "Questions" section), item lists with items not passed
   whose owner is the human (skip ones with a future resume date), the status/plan documents' sections of the user's residue,
   open points in the decisions document. Separate **decisions** (a choice among options: goal, spend, keys, publish, close or
   postpone an item, which project) from **manual checks** (steps to do by hand: not questions, list them at the end).
   Anything the agent can do itself is not a question: do it.
2. **Ask**: at most 4 questions per call, **blocking ones first** (mark them), the rest in later calls until done. Each question
   must read alone: what the item is, what it costs or measures, what it unblocks. 2-4 concrete options; the recommended one
   first, with "(Recommended)" only if there is a measured reason. An answer asking for an explanation is not a decision:
   explain in the question text and ask again.
3. **Apply**: record each answer with its date in the item list (`outcome`; flip `passes` only for "dropped by the user"),
   set the next-step file to "continue" with a paragraph "Decisions of the user (date)" if work is unblocked (stay on "decision"
   only if everything is still blocked), commit atomically, and restart the autonomous run if the user chose to continue.

For whoever writes "STATE: decision": under the first line put a "Questions" section with one question per point: standalone
text, options, recommended one. A decision that blocks a single item does not stop the run: note it and keep "continue".
