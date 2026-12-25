# Using bclones with fclones

`bclones folders` finds whole folders that are copies, which fclones doesn't do. bclones changes files only with `save`, in `node_modules` folders and Python environments, and with `delete`, in a folder that you name. To work through a report, use fclones, which reads the reports of bclones:

```sh
bclones group ~/Pictures > report.txt
fclones remove --dry-run < report.txt
```

## As a replacement on the command line

With `alias fclones=bclones`, bclones answers what it can and hands the rest to the fclones that you have installed:

| You run | Who does it |
|---|---|
| `fclones group ...` | bclones |
| `fclones group` with `--exclude`, `--path`, `--transform`, `--regex`, `-L` or `-S` | fclones |
| `fclones group` with `--name`, if the pattern has more than letters, digits, spaces, `.`, `_`, `-` and `*` | fclones |
| `fclones group --stdin` together with paths or `--isolate` | fclones |
| `fclones group --isolate`, if a path is a link, has `.` or `..` in it, or ends with a slash | fclones |
| `fclones group` without `HOME`, or if your git settings name a global ignore file with letters outside ASCII | fclones |
| `fclones remove`, `link`, `move`, `dedupe` | fclones |

If there is no fclones on your `PATH`, bclones says so and does nothing.

## What is different

- Hashes. bclones uses BLAKE3, and fclones uses MetroHash by default. Don't compare hashes between their reports. For files over 4 MiB it is a hash of the hashes of 4 MiB pieces, so `b3sum` prints another one.
- The order of groups with the same file size. It follows the hashes. The order of files within a group is the same, so `fclones remove` keeps the same ones.
- fclones drops an ignore file whose rules are too many for its regular expressions, tens of thousands of them. bclones applies it.
- With `--stdin`, fclones takes a blank line for the current folder. bclones skips it.
- bclones prints one line to standard error where fclones prints eight. It has `-q` after `group` too.
- `--threads` takes a number, not the names of devices. fclones answers the rest.
- `--cache` keeps its hashes in `~/.cache/bclones`, about 80 bytes for each file. You can delete that folder at any time.

## About `--cache`

A file is taken for unchanged if its device, inode, size, modification time and change time are the same as before. A program that writes through a memory map can change a file without a new time, so the cache can be wrong. That is why it is off unless you ask for it.
