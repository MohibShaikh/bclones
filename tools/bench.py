"""Times bclones and other duplicate finders in turn. usage: bench.py DIR LABEL [ROUNDS] [cold] [repeat]
RIVALS is the folder with fclones, yadf and czkawka_cli. OUT is a file that gets a line of JSON."""
import json, os, shutil, statistics as st, subprocess, sys, time
d, label, words = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3:]
rounds = next((int(w) for w in words if w.isdigit()), 7); cold, repeat = "cold" in words, "repeat" in words
R = os.environ.get("RIVALS", "rivals"); caches = os.path.expanduser("~/.cache/bclones-bench"); os.environ["XDG_CACHE_HOME"] = caches
cmds = {"bclones": ["./bclones", "group", "-A", "-.", "-q", d], "fclones": [R + "/fclones", "-q", "group", "-A", "-.", d], "yadf": [R + "/yadf", "-qqq", "--min", "1", d], "czkawka": [R + "/czkawka_cli", "dup", "-H", "-W", "-m", "1", "-t", "XXH3", "-d", d]}
if repeat:  # Every program has scanned the folder before, and nothing changed. Those with a cache use it.
    cmds = {"bclones --cache": ["./bclones", "group", "--cache", "-A", "-.", "-q", d], "fclones --cache": [R + "/fclones", "-q", "group", "--cache", "-A", "-.", d], "czkawka, cache": [a for a in cmds["czkawka"] if a != "-H"] + ["-u", "-c", "1", "-Z", "1"], "yadf, no cache": cmds["yadf"]}
gone = [k for k, v in cmds.items() if not shutil.which(v[0])]; cmds = {k: v for k, v in cmds.items() if k not in gone}
if gone: print("not found, so not timed:", ", ".join(gone))
def evict():
    os.sync()
    for r, _, fs in os.walk(d):
        for f in fs:
            try: fd = os.open(os.path.join(r, f), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except OSError: continue
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
def run(c): a = time.perf_counter(); p = subprocess.run(c, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); return time.perf_counter() - a, p.returncode
shutil.rmtree(caches, ignore_errors=True); t = {k: [] for k in cmds}
for c in cmds.values(): run(c); repeat and run(c)
for _ in range(rounds):
    for k, c in cmds.items():
        if cold: evict()
        x, code = run(c); t[k].append(x)
        if code: print(k, "exit status", code)
shutil.rmtree(caches, ignore_errors=True)
print(f"{label}:", " | ".join(f"{k} {st.median(v) * 1000:.0f} ms ({min(v) * 1000:.0f} to {max(v) * 1000:.0f})" for k, v in t.items()))
if os.environ.get("OUT"):
    with open(os.environ["OUT"], "a") as f: f.write(json.dumps({"label": label, "ms": {k: round(st.median(v) * 1000, 1) for k, v in t.items()}}) + "\n")
