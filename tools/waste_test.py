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
        # What save can't free, it has to explain. It skips tool caches without a word.
        for b, ds, _ in os.walk(d, topdown=False):
            if ".cache" in ds: shutil.rmtree(b + "/.cache")
        a, s = json.loads(run("waste", "--json", d).stdout), json.loads(run("save", "--json", d).stdout); ok(a["wasted_bytes"] == s["freeable_bytes"] + sum(s["copies_that_stay"].values()), f"tree {k}: waste {a['wasted_bytes']}, but save explains {s['freeable_bytes'], s['copies_that_stay']}")
    def put(p, b=b"q" * 5000): os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b); return p
    q = T + "/w"; w = lambda *a: json.loads(run("waste", "--json", *a).stdout); s = lambda *a: json.loads(run("save", "--json", *a).stdout); N = "node_modules"
    x = put(f"{q}/a/{N}/k/x"); put(f"{q}/b/{N}/k/x"); put(f"{q}/b/.next/standalone/{N}/k/x"); j = w(q); ok({p["path"] for p in j["projects"]} <= {q + "/a", q + "/b"} and j["used_by_others"] == [], f"a build output as a project: {j}")
    j = s(q); ok([(l["path"], l["why"]) for l in j["left_alone"]] == [(f"{q}/b/.next/standalone/{N}", "build output")] and j["files"] == 1, f"a build output: {j}"); ok(s(f"{q}/b/.next/standalone", q + "/a")["files"] == 0, "a build output named directly"); ok(s(f"{q}/b/.next/standalone/{N}", q + "/a")["files"] == 0, "packages in a build output named directly")
    os.makedirs(f"{q}/c/{N}/@s"); os.makedirs(f"{q}/a/packages/p/{N}"); os.makedirs(q + "/d"); os.symlink(f"../../a/{N}/k", f"{q}/c/{N}/k"); os.symlink(f"../../../a/./{N}/k", f"{q}/c/{N}/@s/k"); os.symlink(f"../../../{N}/k", f"{q}/a/packages/p/{N}/k"); os.symlink("k", f"{q}/a/{N}/again"); os.symlink(f"{q}/a/{N}", f"{q}/d/{N}"); os.symlink(f"/nope/{N}/k", f"{q}/d/k"); os.symlink(f"/nope/{N}/k", f"{q}/c/{N}/gone"); os.symlink("../../lib", f"{q}/c/{N}/lib")
    j = w(q); ok(j["used_by_others"] == [{"path": q + "/a", "by": q + "/c"}, {"path": q + "/a", "by": q + "/d"}] and j["used_by_others_count"] == 2, f"links between projects: {j['used_by_others']}"); p = run("waste", q).stdout; ok(p.count("used by") == 2 and p.count(q + "/a\n    used by") == 1, "links between projects, as text")
    ok("hint" not in j and "hint" not in s(q), "a hint for a folder of projects"); put(q + "/a/package.json", b"{}"); ok("one project" in w(q + "/a")["hint"] and "one project" in s(f"{q}/a/{N}")["hint"] and "one project" in run("save", q + "/a").stdout, "no hint for one project")
    q = T + "/v"; x = put(f"{q}/a/{N}/k/x"); os.makedirs(f"{q}/b/{N}/k"); os.link(x, f"{q}/b/{N}/k/x"); y = put(f"{q}/c/{N}/k/x"); os.link(y, T + "/v-store"); j = w(q); ok(j["files"] == 1 and j["projects"][0]["shared_with_others_bytes"] == j["wasted_bytes"] and "shared with another project" in run("waste", q).stdout, f"files that two projects share: {j}"); j = s(q); ok(j["freeable_bytes"] == 0 and j["copies_that_stay"]["linked_outside_bytes"] == 8192, f"a copy in a store: {j}")
    before = snap()
    for a in (["waste", d], ["waste", "--json", d], ["group", "-A", "-.", T], ["group", "-f", "json", d], ["group", "--unique", d], ["waste", "--help"], ["--help"], ["folders", T], ["folders", "--json", d]): ok(run(*a).returncode == 0, f"{a[:2]} failed")
    ok(snap() == before, "something was written")
    if shutil.which("strace"):
        for a in (["waste", d], ["folders", T], ["group", "-A", "-.", T]):
            log = sp.run(["strace", "-f", "-o", T + "/../bwaste-log", "-e", "trace=openat,open,creat,rename,renameat,renameat2,link,linkat,unlink,unlinkat,mkdir,mkdirat,chmod,fchmod,fchmodat,truncate,ftruncate,utimensat,symlink,symlinkat,setxattr,fsetxattr,chown,fchown,fchownat,execve", B, *a, *([] if a[0] != "group" else ["-o", "/dev/null"])], env=env, capture_output=True) and open(T + "/../bwaste-log").read(); os.unlink(T + "/../bwaste-log")
            bad = [l for l in log.splitlines() if not re.search(r'O_RDONLY|<\.\.\. openat resumed>|execve\(|"/dev/null"|\+\+\+|---', l)]; ok(not bad and "openat" in log, f"{a[0]} made a call that writes: {bad[:2]}")
    text = run("waste", d).stdout; ok(len(text) < 1500, "long answer"); e = T + "/empty"; os.mkdir(e); ok(json.loads(run("waste", "--json", e).stdout)["wasted_bytes"] == 0 and "No package" in run("waste", e).stdout, "an empty folder")
    os.chmod(d, 0o755); shut = d + "/node_modules/no"; os.makedirs(shut); os.chmod(shut, 0); p = run("waste", "--json", d); ok(p.returncode == 0 and json.loads(p.stdout)["unread"] == 1 and "no" in p.stderr, "an unreadable folder isn't mentioned"); os.chmod(shut, 0o755)
    for a in (["waste", "--json", "/nope"], ["waste", "--json"], ["waste", "--json", "--apply", d]): p = run(*a); ok(p.returncode == 2 and "error" in json.loads(p.stdout), f"no JSON error for {a}")
    ok(run("save", d).returncode == 0 and run("undo").returncode == 2, "a preview, and an undo of nothing")
    ok(snap()[0] and not os.listdir(T + "/home"), "something was left in the home folder")
    print(f"{fails} failures")
finally: sp.run(["chmod", "-R", "u+rwX", T]); shutil.rmtree(T)
sys.exit(bool(fails))
