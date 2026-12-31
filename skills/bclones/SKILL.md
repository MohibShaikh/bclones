---
name: bclones
description: Free disk space taken by duplicate node_modules files and Python packages across projects and git worktrees, with undo. Delete a folder safely if another one has everything in it. List duplicate files and whole duplicate folders. Use when the disk is full or nearly full, when the user asks what wastes space in their projects, or asks for duplicate files or folders.
---

# bclones

Preview. It changes nothing:

    bclones save --json --top 5 ~/projects

Tell the user `freeable_bytes`, the top `projects`, and `left_alone` if there is any. `copies_that_stay` is what is there twice but can't be freed, and why. If there is a `hint`, you gave one project, and its parent folder would find more. Then ask. Only if they agree:

    bclones save --apply --json ~/projects

It never prompts, so the question is yours to ask. Tell the user before:

- Equal files become hard links. A write in place to one of them shows up in every project that shares it.
- Poetry writes over files in place. `save` leaves its environments alone, but nobody should run `poetry install` later in an environment that shares.
- Dev servers and installs in these projects should be stopped first.
- Projects that run in containers, or that shouldn't trust each other, don't belong in one save.
- Python packages that write into their own files while they run would change them for every environment that shares them.
- Deleting the `node_modules` or `.venv` of a project that they don't use now frees more. That is for them to decide.

Exit status: 0 done, 1 done in part, 2 nothing done and the answer is `{"error": "..."}`. After 1, look at `errors`, `stopped` and `log_error`. If there is no answer at all, assume that files were shared, and look at `bclones undo`.

Take back the last run, a save or a delete:

    bclones undo --json

It worked if `complete` is true. If not, after a save:

- `still_shared`: not restored. The disk may be full. Make room and run it again.
- `not_found`: names that were replaced, while the file they shared is gone too. Normal after an update of all projects. If the user renamed the folders instead, the renamed ones may still share. The log is kept.
- `moved`: files that aren't where the save left them, and may still share. Ask the user whether they moved, renamed or deleted a project, or linked files themselves. After a move, move it back and run undo again. Else `bclones undo --forget` puts the log away, if they agree.
- `left_under_temporary_names`: a run that was killed left files beside something new that has their name. Standard error has their paths. Show them to the user, who may want to keep them. They start with `.bclones-tmp-`.
- `log_whole` is false: the save was cut off, so files that the log doesn't list may still share. The log is kept.

After a save, don't edit files in `node_modules` or `site-packages` in place. Copy the file, edit the copy, and move it over the original.

How much all copies take, also those that `save` leaves alone: `bclones waste --json PATH`. Before you suggest deleting a `node_modules`, look at two things there: `used_by_others` names projects that link into it and would break, and `shared_with_others_bytes` stays in use until the other project is gone too.

Whole folders that are copies of each other:

    bclones folders --json --top 5 PATH

`freeable_bytes` of a group is what deleting all but its first folder frees. Equal doesn't mean unneeded. Check whether something uses a copy, show the user the paths, and delete only what they name.

Delete a folder that is a copy. Use this instead of `rm -rf`:

    bclones delete --json COPY --keep ORIGINAL
    bclones delete --apply --json COPY --keep ORIGINAL

The first only looks. For each copy, `goes` is `all`, or `nothing` if `stays` lists something, with the reason in `why`. `open in a program` means that something is writing to it, so ask the user to close that first. Tell the user what `stays` has, and don't add `--partly` unless they want the rest gone. Then `goes` is `part`. Never swap COPY and ORIGINAL to make it work. Ask before `--apply`.

COPY can't be a symbolic link. Name the real folder.

`bclones undo --json` brings it back from ORIGINAL. Tell the user that ORIGINAL has to stay as it is for that. It worked if `complete` is true. If not, the log is kept, and you can fix the cause and run it again:

- `original_changed`: can't come back, because the kept file was changed, moved or deleted.
- `name_taken`: something new is in their place. Ask before you move it away.
- `left`: an error, or the disk is full. Standard error has the paths.
- `left_under_temporary_names` after a delete: `bclones undo` puts those back.
- `log_whole` is false: the delete was cut off, or the log is damaged. What it lists was brought back.

Duplicate files of any kind: `bclones group -f json -o /tmp/dupes.json PATH`. The report can be hundreds of megabytes, so read `.header.stats` first. Never delete files from a report without asking, and never use `--cache` for such a report.
