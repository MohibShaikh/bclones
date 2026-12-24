---
name: bclones
description: Free disk space taken by duplicate node_modules files across projects and git worktrees, with undo, or list duplicate files. Use when the disk is full or nearly full, when the user asks what wastes space in their projects, or asks for duplicate files.
---

# bclones

Preview. It changes nothing:

    bclones save --json --top 5 ~/projects

Tell the user `freeable_bytes`, the top `projects`, and `left_alone` if there is any. Then ask. Only if they agree:

    bclones save --apply --json ~/projects

It never prompts, so the question is yours to ask. Tell the user before:

- Equal files become hard links. A write in place to one of them shows up in every project that shares it.
- Dev servers and installs in these projects should be stopped first.
- Projects that run in containers, or that shouldn't trust each other, don't belong in one save.
- Deleting the `node_modules` of a project that they don't use now frees more. That is for them to decide.

Exit status: 0 done, 1 done in part, 2 nothing done and the answer is `{"error": "..."}`. After 1, look at `errors`, `stopped` and `log_error`. If there is no answer at all, assume that files were shared, and look at `bclones undo`.

Take back the last save:

    bclones undo --json

It worked if `complete` is true. If not:

- `still_shared`: not restored. The disk may be full. Make room and run it again.
- `moved`: files that aren't where the save left them, and may still share. Ask the user whether they moved, renamed or deleted a project, or linked files themselves. After a move, move it back and run undo again. Else `bclones undo --forget` puts the log away, if they agree.
- `log_whole` is false: the save was cut off, so files that the log doesn't list may still share. The log is kept.

After a save, don't edit files in `node_modules` in place. Copy the file, edit the copy, and move it over the original.

How much all copies take, also those that `save` leaves alone: `bclones waste --json PATH`.

Duplicate files of any kind: `bclones group -f json -o /tmp/dupes.json PATH`. The report can be hundreds of megabytes, so read `.header.stats` first. Never delete files from a report without asking, and never use `--cache` for such a report.
