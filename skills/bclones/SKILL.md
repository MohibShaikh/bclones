---
name: bclones
description: Show how much disk space duplicate node_modules files take, or list duplicate files. Use when the disk is full or nearly full, when the user asks what wastes space across projects or git worktrees, or asks for duplicate files. It only reads and can't free space itself.
---

# bclones

How much space do equal package files waste, and where?

    bclones waste --json --top 10 ~/projects

- `wasted_bytes`: disk space of all copies but one of each file. Copies that also have a name elsewhere, as with pnpm, don't count.
- `projects`: folders with the most extra copies, in bytes. It says where copies are, not which projects are unused.
- `unread`: things that couldn't be read. Standard error names the first five.

Exit status: 0 done, 2 nothing was done and the answer is `{"error": "..."}`. It never prompts and never changes a file.

To free space, suggest these to the user, and let them decide:

- Delete the `node_modules` of projects that they don't use now. A new install brings it back. First check for hand-made changes, such as a `patches` folder.
- Install with pnpm, which keeps one copy of each file.
- Remove git worktrees that are done, with `git worktree remove`.

Duplicate files of any kind:

    bclones group -f json -o /tmp/dupes.json PATH

Write the report to a file, because it can be hundreds of megabytes. Then read `.header.stats`. Never delete files from a report without asking, and never use `--cache` for a report that something will be deleted from.
