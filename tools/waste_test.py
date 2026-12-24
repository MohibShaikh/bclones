"""`bclones waste` against a count made here, and proof that bclones writes nothing. usage: waste_test.py BCLONES"""
import collections, hashlib, json, os, random, re, shutil, subprocess as sp, sys, tempfile
B = os.path.abspath(sys.argv[1]); T = tempfile.mkdtemp(prefix="bwaste-", dir=os.environ.get("AT", "/dev/shm")); fails = 0
env = {**os.environ, "HOME": T + "/home", "XDG_CACHE_HOME": "", "XDG_STATE_HOME": "", "XDG_CONFIG_HOME": ""}; os.mkdir(T + "/home")
def ok(c, what):
    global fails
    if not c: fails += 1; print("FAILED:", what)
def run(*a): return sp.run([B, *a], env=env, capture_output=True, text=True, cwd=T)
def truth(d):
    by, per = collections.defaultdict(dict), collections.Counter()
    for b, ds, fs in os.walk(d):
        if "/node_modules" not in b: ds[:] = [x for x in ds if x != ".git"]
        for f in fs:
            p = b + "/" + f; s = os.lstat(p)
            if "/node_modules/" in p[len(d) - 1:] and os.path.isfile(p) and not os.path.islink(p) and s.st_size: by[hashlib.sha256(open(p, "rb").read()).digest()].setdefault(s.st_ino, [s.st_blocks * 512, s.st_nlink, 0])[2] += 1
    total = n = 0
    for g in by.values():
        inside = [v for v in g.values() if v[1] == v[2]]; k = len(inside) - (len(inside) == len(g)); n += k; total += k * (inside[0][0] if inside else 0)
    return total, n
def tree(d, r):
    for q in range(r.randint(1, 4)):
        for _ in range(r.randint(3, 25)):
            p = f"{d}/{r.choice(['', 'g/', 'x y/'])}p{q}/{r.choice(['node_modules/', 'node_modules/.pnpm/k/node_modules/', 'node_modules/.cache/', 'src/', '.git/node_modules/', 'node_modules/@a/b/'])}{r.choice('abcdef')}/{r.randint(0, 9)}"
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if not os.path.exists(p): open(p, "wb").write(bytes([r.randint(0, 5)]) * r.choice([0, 10, 5000, 20000, 90000]))
            if r.random() < .2: os.makedirs(T + "/out", exist_ok=True); os.link(p, f"{T}/out/{len(os.listdir(T + '/out'))}")
            if r.random() < .2 and not os.path.exists(p + "l"): os.link(p, p + "l")
def snap(): return sorted((p, s.st_mtime_ns, s.st_ctime_ns, s.st_ino, s.st_size) for b, ds, fs in os.walk(T) for p in [b] + [b + "/" + f for f in fs] for s in [os.lstat(p)])
try:
    for k in range(60):
        r = random.Random(k); d = f"{T}/t{k}"; os.mkdir(d); tree(d, r); p = run("waste", "--json", "--top", "1000", d); j = json.loads(p.stdout); want = truth(d)
        ok((j["wasted_bytes"], j["files"]) == want, f"tree {k}: says {j['wasted_bytes'], j['files']}, but it is {want}"); ok(sum(q["bytes"] for q in j["projects"]) == j["wasted_bytes"] and j["project_count"] == len(j["projects"]), f"tree {k}: projects don't add up")
    before = snap()
    for a in (["waste", d], ["waste", "--json", d], ["group", "-A", "-.", T], ["group", "-f", "json", d], ["group", "--unique", d], ["waste", "--help"], ["--help"]): ok(run(*a).returncode == 0, f"{a[:2]} failed")
    ok(snap() == before, "something was written")
    if shutil.which("strace"):
        for a in (["waste", d], ["group", "-A", "-.", T]):
            log = sp.run(["strace", "-f", "-o", T + "/../bwaste-log", "-e", "trace=openat,open,creat,rename,renameat,renameat2,link,linkat,unlink,unlinkat,mkdir,mkdirat,chmod,fchmod,fchmodat,truncate,ftruncate,utimensat,symlink,symlinkat,setxattr,fsetxattr,chown,fchown,fchownat,execve", B, *a, *([] if a[0] == "waste" else ["-o", "/dev/null"])], env=env, capture_output=True) and open(T + "/../bwaste-log").read(); os.unlink(T + "/../bwaste-log")
            bad = [l for l in log.splitlines() if not re.search(r'O_RDONLY|<\.\.\. openat resumed>|execve\(|"/dev/null"|\+\+\+|---', l)]; ok(not bad and "openat" in log, f"{a[0]} made a call that writes: {bad[:2]}")
    text = run("waste", d).stdout; ok(len(text) < 1500, "long answer"); e = T + "/empty"; os.mkdir(e); ok(json.loads(run("waste", "--json", e).stdout)["wasted_bytes"] == 0 and "No package" in run("waste", e).stdout, "an empty folder")
    os.chmod(d, 0o755); shut = d + "/node_modules/no"; os.makedirs(shut); os.chmod(shut, 0); p = run("waste", "--json", d); ok(p.returncode == 0 and json.loads(p.stdout)["unread"] == 1 and "no" in p.stderr, "an unreadable folder isn't mentioned"); os.chmod(shut, 0o755)
    for a in (["waste", "--json", "/nope"], ["waste", "--json"], ["waste", "--json", "--apply", d]): p = run(*a); ok(p.returncode == 2 and "error" in json.loads(p.stdout), f"no JSON error for {a}")
    for a in (["save", d], ["undo"], ["save", "--apply", d]): ok(run(*a).returncode == 2, f"{a[0]} does something")
    ok(snap()[0] and not os.listdir(T + "/home"), "something was left in the home folder")
    print(f"{fails} failures")
finally: sp.run(["chmod", "-R", "u+rwX", T]); shutil.rmtree(T)
sys.exit(bool(fails))
