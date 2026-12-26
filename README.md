# bclones

Your projects keep the same package files over and over. bclones finds them, frees the space, and can take it back. Written in [Blood](https://blood-lang.org).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/space-dark.svg">
  <img src="docs/space-light.svg" alt="All node_modules folders on my laptop: now 38.0 GB, after save, up to 16.5 GB. Three copies of a Next.js project: before 2.6 GB, after save 1.5 GB, after undo 2.5 GB" width="732">
</picture>

```
$ bclones save --top 3 ~/projects
Up to 21.6 GB can be freed: 1,096,860 package files are copies of others.

   969.6 MB  /home/me/projects/shop/frontend
   936.7 MB  /home/me/projects/speed-test/c
   769.1 MB  /home/me/projects/speed-test/a
    18.9 GB  in 102 more

$ bclones save --apply ~/projects
$ bclones undo
```

The preview is from my laptop, with other names. The Next.js bars in the graph are a real save and undo.

`save` is a preview until you add `--apply`. Then equal files in `node_modules` folders and Python environments become hard links to one copy, as in pnpm and uv. It compares every byte first, writes an undo log before it touches a file, waits until the copy that stays is on the disk, and never touches files outside these folders. `bclones waste` counts all copies, also those that `save` leaves alone, and warns when other projects link into a folder of packages that you might delete.

**Already on [fclones](https://github.com/pkolaczk/fclones)?** bclones works next to it. `bclones group` takes its options and writes its reports, so `alias fclones=bclones` keeps working, and bclones hands over what it doesn't do itself. New here are `folders`, `delete`, `waste`, `save` with its rules for packages, and `undo`. To remove, move or link single files from a report, you still need fclones. [How they fit together](docs/fclones.md)

## Know this before `--apply`

- **A write in place reaches every project that shares the file.** npm, pnpm, Yarn, bun, pip, uv and PDM replace files, so installs are safe. Poetry writes over them, so `save` leaves environments alone that have packages from Poetry. Don't start to use Poetry in one that shares. Some install scripts rewrite files, some packages write into their own files while they run, and so can you in an editor. Run `bclones undo` before you edit packages by hand.
- **Don't share projects that shouldn't trust each other.** Code in a container with one project mounted could change the packages of the others.
- **A shared file has one modification time and one set of permissions.** So some files get another date, which build caches and backups may notice, and a `chmod` reaches all projects. Python compiles such modules again at the next start, and at every start if it can't write to the environment.
- **Stop dev servers and installs first.** `save` leaves a file alone if a program has it open for writing. macOS doesn't tell bclones about that, so what such a program writes there later is lost.
- **`undo` needs the freed space again.** It takes back the last save, and then the one before. Files that an install replaced meanwhile stay as they are.
- **`save` leaves some things alone:** JavaScript projects that patch their packages, repositories with their packages in git, the stores and caches of package managers, tool caches, build outputs such as `.next`, a Python that isn't a virtual environment, environments that Poetry filled, the files in `site-packages` that Python's own tools rewrite, such as `.pth` files and `_virtualenv.py`, and files whose owner, permissions or labels differ. It lists the patched projects, those in git and the build outputs, and says how much more is there twice but has to stay. It doesn't look into caches at all, so `waste` can count more. It can't tell whether you edited a Python package by hand. Only files that are still equal get shared. It also stops on overlay file systems, as in container images, where sharing costs space.

If you don't need a project now, deleting its `node_modules` or `.venv` frees more.

## Whole folders

```sh
bclones folders ~/projects
```

This lists folders that are complete copies: a project you cloned twice, an old backup, the same assets in ten worktrees. Every name, every byte and every symbolic link below them has to match. Dates and permissions don't count.

```
    18.0 MB  2 equal folders with 83 files each
             /home/me/projects/LibAFL/fuzzers/full_system
             /home/me/projects/LibAFL-old/fuzzers/full_system
```

The size is what you get back if you delete all but the first folder of a group. Files with a hard link elsewhere don't count, because deleting them frees nothing. Whether something still needs a copy is for you to check.

## Delete a copy, and get it back

```sh
bclones delete old-backup --keep project            # only says what it would do
bclones delete --apply old-backup --keep project
bclones undo
```

You say what goes and what stays. `old-backup` only goes if everything in it is also in `project`. If a single file, link or empty folder isn't, bclones names it and deletes nothing. With `--partly` it deletes the rest.

There is no trash folder that keeps using the space. The undo log knows where each file still exists, and `undo` makes it again from there, with its name, date, permissions and hard links. For that, the files that you kept have to be unchanged. bclones checks this, and never brings back a file with other content. If something can't come back, it says so and keeps the log.

Before a file goes, bclones compares every byte with the one that stays, waits until that one is on the disk, and writes the undo log. On Linux, a file that a program has open for writing stays, and no program can start to write to one while it goes, if you own the file and its file system can do that. Elsewhere, such as on a Mac, bclones reads the file once more after it moved it aside.

## Duplicates of any kind

```sh
bclones group ~/Pictures
bclones group --exclude '**/target/**' --exclude '**/.git/**' ~/projects
```

The report works as input for fclones:

```sh
bclones group ~/Pictures | fclones remove --dry-run
```

bclones compares files by BLAKE3 hashes and reads them anew each time. With `--cache` it trusts hashes from earlier runs, which is faster. Don't use that before you delete something.

Agents get a [skill](skills/bclones/SKILL.md), short JSON answers and no prompts.

## How fast

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/speed-dark.svg">
  <img src="docs/speed-light.svg" alt="Many small files, in memory: bclones 411 ms, czkawka 642 ms, yadf 670 ms, fclones 798 ms. Many small files, from disk: bclones 1.6 s, yadf 1.7 s, fclones 1.7 s, czkawka 2.8 s. Many small files, scanned before: bclones --cache 161 ms, yadf, no cache 678 ms, fclones --cache 908 ms, czkawka, cache 1.1 s. Four files of 512 MB, in memory: fclones 233 ms, bclones 332 ms, yadf 539 ms, czkawka 575 ms. Four files of 512 MB, from disk: yadf 1.2 s, bclones 1.2 s, fclones 1.2 s, czkawka 2.9 s. Four files of 512 MB, scanned before: bclones --cache 3.4 ms, fclones --cache 55 ms, czkawka, cache 113 ms, yadf, no cache 222 ms" width="732">
</picture>

With `--cache`, a folder that was scanned before takes a fraction of the time. A first scan of many small files is about twice as fast as fclones when they are in memory. From disk, bclones, fclones and yadf are about equal. With large files in memory fclones is faster, because bclones uses BLAKE3, a stronger hash. [How it was measured](docs/numbers.md)

## Install

- Linux with glibc 2.34 or newer (Ubuntu 22.04, Debian 12, Fedora 35), on x86-64 from Intel Haswell or AMD Zen on, or on 64-bit ARM with a 64-bit system, such as a Raspberry Pi 3 or newer. Not for Alpine.
- macOS 15 or newer on Apple silicon. Not for Macs with Intel.

```sh
f=bclones-0.5.0-$(uname -sm | sed 's/Linux /linux-/; s/Darwin /macos-/; s/aarch64/arm64/')
curl -fLO https://github.com/MohibShaikh/bclones/releases/download/v0.5.0/$f.tar.gz
curl -fLO https://github.com/MohibShaikh/bclones/releases/download/v0.5.0/$f.tar.gz.sha256
shasum -a 256 -c $f.tar.gz.sha256 && tar xzf $f.tar.gz &&
  mkdir -p ~/.local/bin && install $f/bclones ~/.local/bin/bclones
```

If your shell doesn't find it then, add `~/.local/bin` to your `PATH`. Download it with `curl` on a Mac. A browser marks the file, and macOS refuses to start it, because it isn't signed by Apple.

For Claude Code, if you use it: `mkdir -p ~/.claude/skills && cp -r $f/skills/bclones ~/.claude/skills/`

## On a Mac

pnpm, bun, uv and the Finder can copy files on a Mac so that the copies share their space until you edit one. Such a file frees nothing, so `save`, `waste`, `delete` and `folders` count it as 0 bytes, and `save` doesn't link it. `group` counts it in full, as fclones does. Files with another access list, tag or Finder flag count as different. `save` needs APFS, and `delete` needs APFS or HFS+. On other disks, such as USB sticks with ExFAT, they report errors and change nothing.

## Build and test

`./build.sh` needs Blood 0.0.22, clang 16 or newer and lld, or on a Mac the Xcode Command Line Tools. `./dev.sh ./build.sh` does it in a Docker container instead, and `ARM64=1 ./dev.sh ./build.sh arm64` builds for ARM. The build itself needs an x86-64 computer.

`tools/test.sh path/to/fclones` compares bclones with fclones 0.35.0 on thousands of random ignore files, and on hundreds of random folders with random options and git settings. It also checks that `group`, `folders` and `waste` write nothing, deletes the copies that `folders` finds in random folders and looks at what is left, and tries to make `save`, `delete` and `undo` lose something: it kills them at every step, cuts the power of a virtual computer, damages their logs, fills the disk, and changes files at the worst moment. It needs python3, cc, git, strace and docker. GitHub runs all of it for every change on x86-64. On a real ARM server it leaves out the power cuts, and on a Mac also the full disk and the tests as root. `tools/arm64_test.sh` runs part of it on the ARM program in an emulator.

Blood is pre-alpha, so start with one folder. If a report looks wrong, please open an issue.

## License

[MIT](LICENSE). bclones follows the design of fclones by Piotr Kołaczkowski. [THIRD-PARTY.md](THIRD-PARTY.md) has its license.
