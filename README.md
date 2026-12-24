# bclones

Shows how much disk space your projects waste on the same package files, over and over. Also finds duplicate files of any kind. It only reads. Written in [Blood](https://blood-lang.org).

```
$ bclones waste --top 3 ~/projects
25.3 GB is taken by package files that you have more than once: 1,322,072 copies.

     1.1 GB  /home/me/projects/shop/frontend
   937.8 MB  /home/me/projects/speed-test/c
   835.1 MB  /home/me/projects/speed-test/a
    22.4 GB  in 240 more
```

That is my laptop, with other names. Every project and every git worktree has its own `node_modules`. bclones doesn't delete anything. To get the space back, delete the `node_modules` of projects that you don't use now, or install with pnpm, which keeps one copy of each file.

## Duplicates of any kind

```sh
bclones group ~/Pictures
```

`group` takes the options of [fclones](https://github.com/pkolaczk/fclones) and writes the same reports, so fclones can act on them:

```sh
bclones group ~/Pictures | fclones remove --dry-run
```

bclones compares files by BLAKE3 hashes and reads them anew each time. With `--cache` it trusts hashes from earlier runs, which is faster. Don't use that before you delete something. [Using it with fclones](docs/fclones.md)

Agents get a [skill](skills/bclones/SKILL.md), short JSON answers and no prompts.

## Install

Linux on x86-64 only, with glibc 2.34 or newer (Ubuntu 22.04, Debian 12, Fedora 35) and a CPU from Intel Haswell or AMD Zen on. Not for macOS, ARM or Alpine.

```sh
f=bclones-0.1.0-linux-x86_64
curl -LO https://github.com/MohibShaikh/bclones/releases/download/v0.1.0/$f.tar.gz
curl -LO https://github.com/MohibShaikh/bclones/releases/download/v0.1.0/$f.tar.gz.sha256
sha256sum -c $f.tar.gz.sha256 && tar xzf $f.tar.gz
install -D $f/bclones ~/.local/bin/bclones
```

For Claude Code, if you use it: `mkdir -p ~/.claude/skills && cp -r $f/skills/bclones ~/.claude/skills/`

## Build and test

`./build.sh` needs Blood 0.0.22, clang 16 or newer and lld. `./dev.sh ./build.sh` does it in a Docker container instead.

`tools/test.sh path/to/fclones` compares bclones with fclones 0.35.0 on thousands of random ignore files, and on hundreds of random folders with random options and git settings. It also checks the counts of `waste` and that nothing is written.

Blood is pre-alpha, and this is a first release. If a report looks wrong, please open an issue.

## License

[MIT](LICENSE). bclones follows the design of fclones by Piotr Kołaczkowski. [THIRD-PARTY.md](THIRD-PARTY.md) has its license.
