---
description: How to read, write and maintain CLAUDE.md files (root and nested) as the project's source of instructions. Use when starting work in a repo or folder, when adding build/test commands, libraries or architectural constraints, or when a CLAUDE.md has grown too long.
---

# CLAUDE.md governance

1. **Read first.** On entering a repo or a new folder, check for a `CLAUDE.md` (root, then nested ones in the folders you work in)
   and read it before searching, editing or listing: it holds what the code does not say.
2. **Keep it true.** When your work adds a build or test command, changes a library or sets an architectural constraint, update the
   matching `CLAUDE.md` in the same session (root or nested). A description that has become misleading is worse than none.
3. **Keep it short** (under ~200 lines; beyond that adherence drops and the cost, paid at every turn, rises). It is a router, not an
   encyclopedia: what the project is for, non-obvious commands, constraints with their *why*, an "area -> what to read" table.
   Trees of folders, dependency lists and overviews that can be derived from the repo do not belong.
4. **Everything in its place.** A fact needed in every session that the repo does not say: `CLAUDE.md`. A procedure or the knowledge of one
   area: a skill, a `.claude/rules/*.md` with `paths:` (without `paths:` a rule is always loaded: CLAUDE.md in disguise) or a document
   the `CLAUDE.md` points to. A rule with no exception whose violation does real damage: a hook (the only place where it always
   holds). A preference: one line with its reason, never a hook. A fact lives in one place.
5. **Each rule states scope and reason**, with the measurement or incident that created it; no emphasis (capitals, bare "never") in
   place of the reason. Rules expire: at every model change, retry without them and delete those that change nothing.
6. A `# Compact instructions` section says what to keep when the context is compacted (modified files, verification commands,
   the item in progress). An edit to `CLAUDE.md` does not apply to an open session until `/clear`.
