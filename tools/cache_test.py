"""Tries to make bclones trust a stale hash. usage: cache_test.py BCLONES [ROUNDS]"""
import json, os, random, shutil, subprocess, sys, tempfile, time
B, rounds = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 10
top = tempfile.mkdtemp(prefix="bcache-", dir=os.environ.get("AT", "/dev/shm")); d = top + "/files"; os.mkdir(d)
env = {**os.environ, "XDG_CACHE_HOME": top + "/cache"}; cache = top + "/cache/bclones/hashes"
def scan(*a, cwd=d):
    p = subprocess.run([B, "group", *([] if "--no-cache" in a else ["--cache"]), "-f", "json", "-A", "-.", *([x for x in a if x != "--no-cache"] or ["."])], cwd=cwd, env=env, capture_output=True)
    assert p.returncode == 0, p.stderr
    return sorted((g["file_len"], g["file_hash"], sorted(g["files"])) for g in json.loads(p.stdout)["groups"]), p.stderr
r = random.Random(int(os.environ.get("SEED", "1"))); fails = 0; hits = 0
def check(what, *a):
    global fails
    got, truth = scan(*a)[0], scan("--no-cache", *(a or ["."]))[0]
    if got != truth: fails += 1; print("WRONG:", what)
sizes = [5, 700, 4096, 16384, 16385, 20000, 70000, 4194304, 5000000]
bases = {n: [r.randbytes(n) for _ in range(2)] for n in sizes}
def data(n):
    b = bytearray(r.choice(bases[n]))
    if r.random() < .4: b[r.randrange(n)] ^= 1
    return bytes(b)
def write(p, n, how):
    st = os.stat(p) if os.path.exists(p) else None
    if how == "replace":
        with open(p + ".new", "wb") as f: f.write(data(n))
        if st: os.utime(p + ".new", ns=(st.st_atime_ns, st.st_mtime_ns))
        os.replace(p + ".new", p)
    elif how == "recreate" and st: os.unlink(p); open(p, "wb").write(data(n)); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    else:
        with open(p, "r+b" if st else "wb") as f: f.write(data(n))
        if st: os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
files = [(f"{d}/{n}-{i}", n) for n in sizes for i in range(5 if n > 1e6 else 14)]
for p, n in files: write(p, n, "new")
try:
    for k in range(rounds):
        if k % 2 == 0: time.sleep(3.3)       # Let the files settle, so that they are remembered.
        check(f"round {k}, before edits")
        for p, n in r.sample(files, 25): write(p, n, r.choice(["edit", "replace", "recreate"]))
        a, b = r.sample([p for p, n in files if n == 20000], 2); os.rename(a, a + "x"); os.rename(b, a); os.rename(a + "x", b)
        check(f"round {k}, after edits")
        # Edits while a scan runs, then a scan straight after.
        p1 = subprocess.Popen([B, "group", "--cache", "-q", "."], cwd=d, env=env, stdout=subprocess.DEVNULL); p2 = subprocess.Popen([B, "group", "--cache", "-q", "."], cwd=d, env=env, stdout=subprocess.DEVNULL)
        for p, n in r.sample(files, 25): write(p, n, "edit")
        assert p1.wait() == 0 and p2.wait() == 0
        check(f"round {k}, edits during two scans")
    # By default nothing is remembered, so a change that leaves no trace is seen.
    import mmap
    for n in "ab": open(f"{d}/m{n}", "wb").write(b"A" * 8192)
    f = open(d + "/mb", "r+b"); m = mmap.mmap(f.fileno(), 0); m[0:1] = b"A"; time.sleep(3.3); scan("ma", "mb"); m[0:1] = b"Z"
    if scan("--no-cache", "ma", "mb")[0]: fails += 1; print("WRONG: a change through mmap went unseen without --cache")
    m.close(); f.close(); os.unlink(d + "/ma"); os.unlink(d + "/mb")
    time.sleep(3.3); scan(); good = open(cache, "rb").read(); before = os.stat(cache).st_mtime_ns; scan()
    if os.stat(cache).st_mtime_ns != before: fails += 1; print("WRONG: an unchanged repeat scan wrote the cache")
    t = {p: os.stat(p).st_atime_ns for p, _ in files}
    for name, bad in {"cut": good[:-7], "one byte changed": good[:300] + bytes([good[300] ^ 1]) + good[301:], "empty": b"", "noise": r.randbytes(5000), "huge count": good[:8] + b"\xff" * 8 + good[16:], "only a header": good[:40]}.items():
        open(cache, "wb").write(bad); check(f"damaged cache: {name}")
    sub = d + "/sub"; os.mkdir(sub); shutil.copy2(files[0][0], sub); shutil.copy2(files[-1][0], sub); time.sleep(3.3); scan(); scan("sub"); check("part of the tree", "sub"); check("the whole tree after a part")
    # Several scans of different folders at once: none may forget what another one learned.
    for k in range(4):
        for i in range(400): os.makedirs(f"{top}/many{k}", exist_ok=True); open(f"{top}/many{k}/{i}", "wb").write(b"%d %d" % (k, i // 2) * 9)
    time.sleep(3.3); forgot = 0
    for _ in range(12):
        shutil.rmtree(top + "/cache"); ps = [subprocess.Popen([B, "group", "--cache", "-q", f"{top}/many{k}"], env=env, stdout=subprocess.DEVNULL) for k in range(4)]; [p.wait() for p in ps]
        forgot += (os.path.getsize(cache) - 40) // 80 != 1600
    if forgot: fails += 1; print(f"WRONG: scans at once forgot hashes in {forgot} of 12 tries")
    scan(); n = os.path.getsize(cache); scan("sub"); 
    if os.path.getsize(cache) < n: fails += 1; print("WRONG: a partial scan forgot other files")
    os.chmod(top + "/cache/bclones", 0o500); os.chmod(cache, 0o400); write(files[0][0], files[0][1], "edit"); time.sleep(3.3); check("a cache that can't be written"); os.chmod(top + "/cache/bclones", 0o700)
    tr = subprocess.run(["strace", "-f", "-e", "trace=openat", B, "group", "--cache", "-A", "-.", "-q", "."], cwd=d, env=env, capture_output=True, text=True) if shutil.which("strace") else None
    if tr: print("files opened on an unchanged repeat scan:", sum(d in l and "O_DIRECTORY" not in l for l in tr.stderr.splitlines()))
    print("mode of the cache file:", oct(os.stat(cache).st_mode & 0o777)); print(f"{fails} wrong answers")
finally: shutil.rmtree(top)
sys.exit(bool(fails))
