# Numbers

## Space

- **Two Python environments** with numpy and requests, measured with `du`: 162 MB before `save`, 101 MB after. An upgrade of requests in one left the other as it was, and `undo` gave all files their own copies again.
- **All node_modules folders on my laptop.** `du` counts 38.0 GB in the project folders of one developer, on 25 December 2026. `bclones save` says that up to 21.5 GB of it can be freed. This is a preview, not a save. Part of it is in old projects, where deleting `node_modules` frees more.
- **Three copies of a Next.js project.** Measured with `du` before and after `save --apply`, and after `undo`. In between, one copy had a build and an install, so the last number is a little lower.

The numbers are in `space.jsonl`, in units of 1,000,000,000 bytes.

## Speed

Measured with bclones 0.2.0 on a laptop with an i7-8650U and an NVMe disk, on battery, with about 12% of its CPU in use by other things. The programs ran in turn, 7 rounds each, or 4 from disk. The graph has the medians.

- **Many small files.** 82,000 files of a Cargo registry, 1.7 GB.
- **Four files of 512 MB.** Two pairs of random data.
- **From disk.** The contents of the files are dropped from memory before each run. Names and sizes stay in memory, so a scan right after a restart takes longer for every program. The runs varied by up to 40%, so don't read much into small differences here.
- **Scanned before.** The folder was scanned already, and nothing changed. bclones, fclones and czkawka use their caches. yadf has none.

All programs look at hidden and ignored files too.

| Program | Hash |
|---|---|
| bclones 0.2.0 | BLAKE3 |
| fclones 0.35.0, official build | MetroHash128, its default |
| yadf 1.5.2, from crates.io | HighwayHash, its default |
| czkawka 12.0.2, official build | XXH3, faster than its default |

To repeat it, run `RIVALS=folder/with/the/others tools/bench.py DIR LABEL [ROUNDS] [cold] [repeat]`. `tools/chart.py` draws the graphs.
