"""Tries to make delete and its undo lose, change or misreport something, in folders of its own.
usage: delete_test.py BCLONES [PART...]. Needs cc and strace."""
import collections, glob, hashlib, json, mmap, os, random, resource, shutil, signal, stat, subprocess as sp, sys, tempfile, time
from system import MAC, ODD, build, copy as copied, dated, folder, full as no_room, hit, load
B = os.path.abspath(sys.argv[1]); here = os.path.dirname(os.path.abspath(__file__)); T = folder("bdelete-"); fails = total = count = 0
build(T, "worst_moment", *["inject"] * MAC)
def ok(c, what):
    global fails, total
    total += 1
    if not c: fails += 1; print("FAILED:", what[:700])
def new():
    global count
    count += 1; os.makedirs(f"{T}/{count}"); return f"{T}/{count}"
def run(d, *a, pre=(), **e): return sp.run([*pre, B, *a], env={**os.environ, "HOME": d + "-h", "XDG_CACHE_HOME": d + "-c", "XDG_STATE_HOME": d + "-s", **e}, capture_output=True, text=True, errors="surrogateescape", cwd=T, timeout=300 if MAC else 90)
def js(p):
    try: return json.loads(p.stdout)
    except ValueError: return {}
def put(p, data=b"same" * 999, t=None): os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data); t and os.utime(p, ns=(t, t)); return p
def logs(d): return sorted(glob.glob(d + "-s/bclones/undo-*"))
def drop(d): sp.run(["chmod", "-R", "u+rwX", d], capture_output=True); [shutil.rmtree(d + e, ignore_errors=True) for e in ("", "-s", "-c", "-h")]
def snap(d, times=True):
    """Everything about everything in d: kind, mode, owner, time, content, and which names are one file."""
    out = {}; first = {}
    for p in [d] + sorted(f"{b}/{n}" for b, ds, fs in os.walk(d) for n in ds + fs):
        s = os.lstat(p); k = stat.S_IFMT(s.st_mode)
        what = open(p, "rb").read() if k == stat.S_IFREG else os.readlink(p) if k == stat.S_IFLNK else ""
        out[p] = (k, s.st_mode, s.st_uid, s.st_gid, hashlib.sha1(what).hexdigest() if k == stat.S_IFREG else what) + ((s.st_mtime_ns,) if times and p != d else ()) + ((first.setdefault(s.st_ino, p),) if k == stat.S_IFREG else ())
    return out
def used(d): return sum({s.st_ino: s.st_blocks * 512 for b, _, fs in os.walk(d) for f in fs for s in [os.lstat(f"{b}/{f}")] if stat.S_ISREG(s.st_mode)}.values())
def age(d, r):
    for b, ds, fs in os.walk(d, topdown=False):
        for n in fs + ds: t = int(1.5e18) + r.randrange(10**17); os.utime(f"{b}/{n}", ns=(t, t), follow_symlinks=False)
NAMES = ["a", "b", "src", ".h", "x y", "new\nline", ODD, "node_modules", ".git", "lib"]
def make(d, r, deep=0):
    os.makedirs(d, exist_ok=True)
    for _ in range(r.randint(0, 5) if deep else 8):
        p = f"{d}/{r.choice(NAMES)}"; k = r.random()
        if os.path.lexists(p): continue
        if k < .4 and deep < 3: make(p, r, deep + 1)
        elif k < .5: os.symlink(r.choice(["a", "../b", "/nope"]), p)
        elif k < .6 and deep: open(p, "w").close()
        else:
            open(p, "wb").write(bytes([r.randint(0, 9)]) * r.choice([1, 3, 5000, 20000, 90000])); os.chmod(p, r.choice([0o644, 0o755, 0o600, 0o444]))
            if r.random() < .3 and not os.path.lexists(p + "+"): os.link(p, p + "+")
def expected(copy, keep, partly):
    """What has to be left of `copy`, from its own rules: a set of paths."""
    have = {open(f"{b}/{f}", "rb").read() for b, _, fs in os.walk(keep) for f in fs if stat.S_ISREG(os.lstat(f"{b}/{f}").st_mode)}
    stays = set()
    for b, ds, fs in os.walk(copy):
        for n in fs + ds:
            p = f"{b}/{n}"; q = keep + p[len(copy):]; m = os.lstat(p); o = os.lstat(q) if os.path.lexists(q) else None
            if stat.S_ISLNK(m.st_mode): fine = o and stat.S_ISLNK(o.st_mode) and os.readlink(p) == os.readlink(q)
            elif stat.S_ISDIR(m.st_mode): fine = os.listdir(p) or (o and stat.S_ISDIR(o.st_mode))
            elif not stat.S_ISREG(m.st_mode): fine = False
            elif not m.st_size: fine = o and stat.S_ISREG(o.st_mode) and not o.st_size
            else: fine = open(p, "rb").read() in have
            if not fine: stays.add(p)
    if not stays: return set()
    everything = {f"{b}/{n}" for b, ds, fs in os.walk(copy) for n in ds + fs} | {copy}
    if not partly: return everything
    units = [copy + "/" + os.path.relpath(b, copy) if b != copy else b for b, ds, fs in os.walk(copy) if ".git" in ds + fs or os.path.basename(b) == "node_modules"]
    for u in units:
        if any((s + "/").startswith(u + "/") for s in stays): stays |= {p for p in everything if (p + "/").startswith(u + "/")}
    for s in list(stays):
        while s != copy: s = os.path.dirname(s); stays.add(s)
    return stays
def trees():
    seen = collections.Counter()
    for k in range(int(os.environ.get("ROUNDS", "400"))):
        r = random.Random(k); d = new(); keep, copy = d + "/keep", d + "/copy"; make(keep, r); copied(keep, copy); how = r.random()
        for _ in range(0 if how < .35 else r.randint(1, 4)):
            q = r.choice([keep, copy, copy]); fs = [f"{b}/{f}" for b, _, fs in os.walk(q) for f in fs]; ds = [b for b, _, _ in os.walk(q)]; x = r.random()
            if x < .3: put(f"{r.choice(ds)}/extra{r.randint(0, 9)}", bytes([r.randint(0, 9)]) * r.choice([0, 3, 5000]))
            elif x < .5 and fs: os.unlink(r.choice(fs))
            elif x < .6: os.makedirs(r.choice(ds) + "/empty", exist_ok=True)
            elif x < .7 and fs: f = r.choice(fs); os.rename(f, f + "~")
            elif x < .8 and os.path.isdir(q) and not os.path.lexists(q + "/pipe"): os.mkfifo(q + "/pipe")
            elif x < .9 and fs and r.random() < .5: f = r.choice(fs); os.path.lexists(d + "/out") or os.path.islink(f) or not stat.S_ISREG(os.lstat(f).st_mode) or os.link(f, d + "/out")
            else: os.symlink("zz", f"{r.choice(ds)}/link{r.randint(0, 99)}")
        if r.random() < .15:
            for b, _, fs in os.walk(copy):
                for f in fs:
                    p, q = f"{b}/{f}", keep + f"{b}/{f}"[len(copy):]
                    if os.path.isfile(q) and not os.path.islink(p) and stat.S_ISREG(os.lstat(p).st_mode) and open(p, "rb").read() == open(q, "rb").read(): os.unlink(p); os.link(q, p)
        age(d, r); partly = r.random() < .5; more = ["--partly"] if partly else []; before = snap(d); disk = used(d); left = expected(copy, keep, partly); a = ["delete", *more, copy, "--keep", keep]
        j = js(run(d, a[0], "--json", *a[1:])); ok(snap(d) == before and not os.path.exists(d + "-s"), f"{k}: the preview changed something")
        p = run(d, a[0], "--apply", "--json", *a[1:]); i = js(p); ok(p.returncode == 0, f"{k}: exit {p.returncode} {p.stdout} {p.stderr}"); now = snap(d)
        ok({q for q in now if q == copy or q.startswith(copy + "/")} == left, f"{k}: left {sorted(q for q in now if q.startswith(copy))}, but should be {sorted(left)}"); ok(all(now[q][:5] == v[:5] for q, v in before.items() if q in now), f"{k}: something that stays changed"); ok(all(q in now for q in before if not q.startswith(copy)), f"{k}: something else is gone")
        ok(disk - used(d) == i.get("freed_bytes") == j.get("freeable_bytes"), f"{k}: said {j.get('freeable_bytes')}, then {i.get('freed_bytes')}, really {disk - used(d)}"); ok((i.get("files"), i.get("links"), i.get("folders")) == (j.get("files"), j.get("links"), j.get("folders")), f"{k}: preview and result differ")
        ok(j["copies"][0]["all_in_original"] == (not left) and (j["copies"][0]["stays_count"] > 0) == bool(left), f"{k}: {j['copies']}")
        gone = len(before) - len(now); seen["whole" if not left else "part" if gone else "nothing"] += 1
        u = run(d, "undo", "--json")
        if gone: ok(u.returncode == 0 and js(u).get("complete") is True and not logs(d), f"{k}: undo {u.stdout} {u.stderr}")
        else: ok(u.returncode == 2, f"{k}: undo of nothing")
        out = os.path.exists(d + "/out"); end = snap(d); less = lambda s: {q: v[:6] if v[0] != stat.S_IFDIR else v[:5] for q, v in s.items()}
        # A link to something elsewhere comes back as a file of its own, and a folder that stayed has a new date.
        if partly and left or out: ok(less(end) == less(before), f"{k}: undo of a part, or with links elsewhere")
        else: ok(end == before, f"{k}: undo didn't bring all back: {[(q, before.get(q), end.get(q)) for q in before.keys() | end.keys() if before.get(q) != end.get(q)][:3]}")
        drop(d)
    ok(min(seen["whole"], seen["part"], seen["nothing"]) > 30 or "ROUNDS" in os.environ, f"too little was tested: {dict(seen)}"); print(dict(seen))
def small(d):
    for i in range(3): put(f"{d}/keep/s/{i}", bytes([i + 65]) * 5000)
    os.link(d + "/keep/s/0", d + "/keep/s/zero"); os.symlink("0", d + "/keep/s/l"); put(d + "/keep/e", b""); os.mkdir(d + "/keep/none"); copied(d + "/keep", d + "/copy"); age(d, random.Random(1)); os.chmod(d + "/copy/s/2", 0o4711); return snap(d)
def killed():
    n = 0
    for act in ("delete", "undo"):
        for call in "renameat2,unlinkat,unlink,rmdir,mkdir,mkdirat,symlink,linkat,link,fsync,write,openat,syncfs,utimensat,fchmod".split(","):
            for k in range(1, 60):
                d = new(); full = small(d); a = ["delete", "--apply", "-t1", d + "/copy", "--keep", d + "/keep"]
                if act == "undo": run(d, *a); a = ["undo"]
                p = run(d, *a, **hit(T, f"{call}", f"SIGKILL", k))
                if p.returncode in (0, 1): drop(d); break
                n += 1; now = snap(d); ok(all(now.get(q, ())[:5] == v[:5] for q, v in full.items() if q.startswith(d + "/keep")), f"{act} killed at {call} {k}: the original changed")
                if k % 2 and act == "delete": run(d, "delete", "--apply", d + "/copy", "--keep", d + "/keep")
                for _ in range(4):
                    if run(d, "undo", "--json").returncode == 2: break
                end = snap(d); ok(end == full, f"{act} killed at {call} {k}: not as before: {[(q[len(d):], full.get(q), end.get(q)) for q in full.keys() | end.keys() if full.get(q) != end.get(q)][:3]}"); ok(not logs(d), f"{act} killed at {call} {k}: a log is left"); drop(d)
    ok(n > 60, f"only {n} kills")
def moments():
    W = load(T + "/worst_moment.so", MODE="run")
    for what, cmd, whole in (("the original goes", "rm -r '{d}/keep'", True), ("the original's file is replaced", "echo new > '{d}/n'; mv '{d}/n' '{d}/keep/s/0'; cp '{d}/keep/s/0' '{d}/keep/s/zero'", False), ("the copy is edited", "echo EDIT >> '{d}/copy/s/0'", False), ("something new in the copy", "echo mine > '{d}/copy/s/mine'", False), ("a folder is replaced by a link", "mv '{d}/copy/s' '{d}/s2'; ln -s keep/s '{d}/copy/s'", False)):
        d = new(); small(d); had = {v[4] for v in snap(d).values() if v[0] == stat.S_IFREG}; a = ["delete", "--apply", "--json", "-t1", d + "/copy", "--keep", d + "/keep"]; p = run(d, *a, RUN=cmd.replace("{d}", d), **W); now = {v[4] for v in snap(d).values() if v[0] == stat.S_IFREG}
        ok(had <= now, f"{what}: content is gone: {p.stdout}"); ok(p.returncode == 1, f"{what}: exit {p.returncode}, {p.stdout}")
        if "new in" in what: ok(os.path.exists(d + "/copy/s/mine"), what)
        run(d, "undo"); ok(not glob.glob(d + "/**/.bclones-tmp*", recursive=True, include_hidden=True), f"{what}: temporary files"); drop(d)
    for sig in (signal.SIGINT, signal.SIGTERM):
        for k in range(1, 8):
            d = new(); full = small(d); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep", **hit(T, f"renameat2", f"{sig.name}", k)); u = run(d, "undo", "--json"); ok(snap(d) == full, f"{sig.name} at {k}: {p.stdout} {u.stdout}"); drop(d)
    for k in range(1, 6):
        d = new(); full = small(d); run(d, "delete", "--apply", d + "/copy", "--keep", d + "/keep"); run(d, "undo", **hit(T, f"renameat2", f"SIGINT", k)); run(d, "undo"); ok(snap(d) == full, f"Ctrl-C at {k} of undo"); drop(d)
def rules():
    def two(how=lambda d: None): d = new(); small(d); how(d); return d, d + "/copy", d + "/keep"
    def goes(d, c, k, *a): p = run(d, "delete", "--apply", "--json", *a, c, "--keep", k); return not os.path.exists(c), js(p), p
    for what, how in (("another file", lambda d: put(d + "/copy/s/x", b"1")), ("another byte", lambda d: put(d + "/copy/s/1", b"B" * 4999 + b"C")), ("an empty file", lambda d: put(d + "/copy/s/x", b"")), ("an empty folder", lambda d: os.mkdir(d + "/copy/s/x")), ("a link", lambda d: os.symlink("q", d + "/copy/x")), ("a link that leads elsewhere", lambda d: (os.unlink(d + "/copy/s/l"), os.symlink("1", d + "/copy/s/l"))), ("a pipe", lambda d: os.mkfifo(d + "/copy/s/p")), ("a hidden file", lambda d: put(d + "/copy/.x", b"1"))):
        d, c, k = two(how); before = snap(d); g, j, p = goes(d, c, k); ok(not g and snap(d) == before and j["files"] == 0 and j["copies"][0]["stays_count"] == 1 and p.returncode == 0 and not logs(d), f"{what} only in the copy: {p.stdout}"); t = run(d, "delete", c, "--keep", k).stdout; ok("Nothing would be deleted" in t and "--partly" in t and "1 thing that has" in t, f"{what}: {t}"); drop(d)
    if os.getuid():
        d, c, k = two(lambda d: os.chmod(d + "/copy/s/1", 0)); before = {q for q in os.listdir(c + "/s")}; g, j, p = goes(d, c, k); ok(not g and {q for q in os.listdir(c + "/s")} == before and j["unread"] == 1, f"an unreadable file: {p.stdout}"); drop(d)
        d, c, k = two(lambda d: (os.mkdir(d + "/copy/no"), os.mkdir(d + "/keep/no"), os.chmod(d + "/copy/no", 0))); g, j, p = goes(d, c, k); ok(not g and os.path.exists(c + "/s/0"), f"an unreadable folder: {p.stdout}"); drop(d)
        d, c, k = two(lambda d: os.chmod(d + "/copy/s", 0o555)); full = snap(d); g, j, p = goes(d, c, k); ok(not g and p.returncode == 0 and snap(d) == full and "can't be deleted" in p.stdout, f"a read-only folder: {p.stdout}"); drop(d)
    for label in (b"other", None):
        d, c, k = two(); os.setxattr(c + "/s/1", "user.x", b"one"); label and os.setxattr(k + "/s/1", "user.x", label); before = snap(d); g, j, p = goes(d, c, k); ok(not g and snap(d) == before and "attributes" in p.stdout, f"other attributes: {p.stdout}"); drop(d)
    d, c, k = two(); [os.setxattr(q + "/s/1", "user.x", b"one") for q in (c, k)]; full = snap(d); g, j, p = goes(d, c, k); ok(g, "equal attributes stopped it"); run(d, "undo"); ok(snap(d) == full and os.getxattr(c + "/s/1", "user.x") == b"one", "undo lost an attribute"); drop(d)
    d, c, k = two(); os.setxattr(c + "/s", "user.x", b"one"); g, j, p = goes(d, c, k); ok(not g and os.path.exists(c + "/s/0"), "a folder with attributes"); drop(d)
    # Folders in each other, and ways to name the same folder.
    d = new(); [put(f"{d}/p/{q}{i}", b"%d" % i * 999) for q in ("", "old/", "old/new/") for i in range(3)]; full = snap(d); ok(js(run(d, "delete", "--json", d + "/p/old", "--keep", d + "/p"))["files"] == 6, "a copy inside the original"); p = run(d, "delete", "--apply", "--json", d + "/p", "--keep", d + "/p/old/new"); ok(sorted(os.listdir(d + "/p")) == ["old"] and os.listdir(d + "/p/old") == ["new"] and len(os.listdir(d + "/p/old/new")) == 3, f"the original inside the copy: {p.stdout}"); run(d, "undo"); ok({q: v[:5] for q, v in snap(d).items()} == {q: v[:5] for q, v in full.items()}, "undo with the original inside the copy")
    os.symlink(d + "/p", d + "/way"); before = snap(d)
    for a in ([d + "/p", "--keep", d + "/p"], [d + "/p", "--keep", d + "/way"], [d + "/p", "--keep", d + "/p/../p/."], ["/", "--keep", d + "/p"], [d + "/p"], ["--keep", d + "/p"], [d + "/nope", "--keep", d + "/p"], [d + "/p/0", "--keep", d + "/p"], [d + "/p", "--keep"], [d + "/p", "--keep="], ["", "--keep", d + "/p"], [d + "/p", "--keep", d + "/p/old", "--bad"]): p = run(d, "delete", "--apply", "--json", *a); ok(p.returncode == 2 and "error" in js(p) and snap(d) == before, f"{a}: exit {p.returncode} {p.stdout}")
    drop(d)
    # Two copies, one of them with something of its own.
    d = new(); [put(f"{d}/{q}/{i}", b"%d" % i * 999) for q in "kab" for i in range(3)]; put(d + "/b/own", b"own"); full = snap(d); p = run(d, "delete", "--apply", "--json", d + "/a", d + "/b", "--keep", d + "/k"); ok(not os.path.exists(d + "/a") and len(os.listdir(d + "/b")) == 4 and [c["goes"] for c in js(p)["copies"]] == ["all", "nothing"], f"two copies: {p.stdout}"); run(d, "undo"); ok(snap(d) == full, "undo of one of two copies"); drop(d)
    # Units, with --partly.
    d = new(); [put(f"{d}/{q}/{r}/{i}", (r + str(i)).encode() * 99) for q in "kc" for r in ("repo/.git", "repo/src", "app/node_modules/x", "plain", "env/lib") for i in range(2)]; [put(f"{d}/{q}/env/pyvenv.cfg", b"home") for q in "kc"]; [put(f"{d}/c/{q}/own", q.encode()) for q in ("repo/src", "app/node_modules/y", "plain", "env/lib")]; g, j, p = goes(d, d + "/c", d + "/k", "--partly"); ok(sorted(os.listdir(d + "/c")) == ["app", "env", "plain", "repo"] and len(os.listdir(d + "/c/repo/.git")) == 2 and len(os.listdir(d + "/c/env/lib")) == 3 and len(os.listdir(d + "/c/app/node_modules/x")) == 2 and os.listdir(d + "/c/plain") == ["own"], f"units: {p.stdout}"); drop(d)
    d, c, k = two(); p = run(d, "delete", "--apply", c, "--keep", k, XDG_STATE_HOME=c + "/state"); ok(p.returncode == 2 and os.path.exists(c + "/s/0") and "XDG_STATE_HOME" in p.stderr, f"a log inside the copy: {p.stderr}"); drop(d)
    o = new(); put(o + "/-c/x"); put(o + "/-k/x"); t = run(o, "delete", "--keep", o + "/-k", "--", o + "/-c").stdout; ok("--apply" in t and f"-- {o}/-c" in t, t); f = no_room(); ok(sp.run([B, "delete", "--apply", "--json", o + "/-c", "--keep", o + "/-k"], env={**os.environ, "XDG_STATE_HOME": o + "-s"}, stdout=f).returncode == 1, "a lost answer"); drop(o)
def undo():
    def gone(): d = new(); full = small(d); run(d, "delete", "--apply", d + "/copy", "--keep", d + "/keep"); ok(not os.path.exists(d + "/copy"), "not deleted"); return d, full
    d, full = gone(); put(d + "/keep/s/1", b"edited"); p = run(d, "undo", "--json"); j = js(p); ok(p.returncode == 1 and j["original_changed"] == 1 and not j["complete"] and logs(d) and not os.path.exists(d + "/copy/s/1") and os.path.exists(d + "/copy/s/2"), f"an edited original: {p.stdout}"); put(d + "/keep/s/1", b"B" * 5000, full[d + "/keep/s/1"][5]); p = run(d, "undo", "--json"); ok(p.returncode == 0 and snap(d)[d + "/copy/s/1"] == full[d + "/copy/s/1"], f"undo after putting it back: {p.stdout}"); drop(d)
    d, full = gone(); put(d + "/keep/s/1", b"C" * 5000, full[d + "/keep/s/1"][5]); j = js(run(d, "undo", "--json")); ok(j["original_changed"] == 1 and not os.path.exists(d + "/copy/s/1"), f"an original with other content but the same size and date: {j}"); p = run(d, "undo", "--forget"); ok(p.returncode == 0 and not logs(d) and glob.glob(d + "-s/bclones/kept-*"), "forget"); drop(d)
    d, full = gone(); put(d + "/copy/s/1", b"mine"); os.symlink("mine", d + "/copy/s/l"); p = run(d, "undo", "--json"); ok(p.returncode == 1 and logs(d) and js(p)["name_taken"] == 2 and open(d + "/copy/s/1", "rb").read() == b"mine" and os.readlink(d + "/copy/s/l") == "mine" and os.path.exists(d + "/copy/s/2"), f"names that are taken: {p.stdout}"); os.unlink(d + "/copy/s/1"); os.unlink(d + "/copy/s/l"); p = run(d, "undo", "--json"); ok(p.returncode == 0 and {q: v[:5] for q, v in snap(d).items()} == {q: v[:5] for q, v in full.items()}, f"undo after making room for names: {p.stdout}"); drop(d)
    d, full = gone(); os.rename(d + "/keep", d + "/k2"); p = run(d, "undo"); ok(p.returncode == 1 and logs(d) and "kept" in p.stdout, "an original that moved"); os.rename(d + "/k2", d + "/keep"); ok(run(d, "undo").returncode == 0 and snap(d) == full, "undo after moving it back"); drop(d)
    # A chain: b from a, then a from c. And a save before and after a delete.
    d = new(); [put(f"{d}/{q}/x{i}", b"%d" % i * 999) for q in "abc" for i in range(3)]; full = snap(d); run(d, "delete", "--apply", d + "/b", "--keep", d + "/a"); run(d, "delete", "--apply", d + "/a", "--keep", d + "/c"); ok(os.listdir(d) == ["c"], "a chain"); ok(run(d, "undo").returncode == run(d, "undo").returncode == 0 and snap(d) == full, "undo of a chain"); drop(d)
    N = "node_modules/k"; d = new(); [put(f"{d}/{q}/{N}/{i}", b"%d" % i * 999) for q in "abc" for i in range(3)]; [os.link(f"{d}/{q}/{N}/0", f"{d}/{q}/{N}/zero") for q in "abc"]; age(d, random.Random(2)); full = snap(d); steps = [("save", "--apply", d), ("delete", "--apply", d + "/b", "--keep", d + "/a"), ("save", "--apply", d), ("delete", "--apply", d + "/c", "--keep", d + "/a")]; [ok(run(d, *s).returncode == 0, f"{s[0]}") for s in steps]; ok(sorted(os.listdir(d)) == ["a"], "save and delete"); u = [js(run(d, "undo", "--json")).get("complete") for _ in range(len(logs(d)))]; ok(all(u) and {q: v for q, v in snap(d).items() if v[0] == stat.S_IFREG} == {q: v for q, v in full.items() if v[0] == stat.S_IFREG}, f"undo of save and delete in turn: {u}"); drop(d)
    size = 0
    d, full = gone(); size = os.path.getsize(logs(d)[0]); drop(d)
    for at in list(range(28, size, 41)):
        d, full = gone(); L = logs(d)[0]; b = bytearray(open(L, "rb").read()); b[at] ^= 4; open(L, "wb").write(b); p = run(d, "undo", "--json"); end = snap(d); ok(p.returncode == 1 or end == full, f"a damaged log at {at} counts as complete"); ok(all(end[q][:5] == full.get(q, end[q])[:5] for q in end), f"a damaged log at {at}: wrong content"); drop(d)
def power():
    if MAC: return  # Needs strace.
    d = new(); small(d); log = d + "-t"; run(d, "delete", "--apply", "-t1", d + "/copy", "--keep", d + "/keep", pre=("strace", "-f", "-y", "-o", log, "-e", "trace=syncfs,fsync,renameat2,unlinkat,unlink,rmdir")); c = [l.split(None, 1)[1] for l in open(log, errors="replace")]; move = [i for i, l in enumerate(c) if l.startswith("renameat2")]; sync = [i for i, l in enumerate(c) if l.startswith("syncfs")]; note = [i for i, l in enumerate(c) if l.startswith("fsync") and "undo-" in l]
    ok(len(move) == 6 and sync and sync[0] < move[0], "what stays isn't on the disk before its copy goes"); ok(note and note[0] < move[0] and sum(i < move[1] for i in note) >= 3, "the log isn't on the disk before files go")
    run(d, "undo", pre=("strace", "-f", "-y", "-o", log, "-e", "trace=syncfs,renameat2,unlink,unlinkat")); c = [l.split(None, 1)[1] for l in open(log, errors="replace")]; gone = [i for i, l in enumerate(c) if l.startswith("unlink") and "undo-" in l]; ok(gone and any(l.startswith("syncfs") for l in c[max(i for i, l in enumerate(c) if l.startswith("renameat2")):gone[0]]), "undo: the log goes before the files are on the disk")
def audited():
    """Findings of the audit of delete."""
    S = load(T + "/worst_moment.so", AT="syncfs"); a = lambda d, *m: ["delete", "--apply", "--json", "-t1", *m, d + "/copy", "--keep", d + "/keep"]
    def two(how=lambda d: None): d = new(); small(d); how(d); return d, snap(d)
    # 1. A log without its end.
    for cut in (1, 30, 200, None):
        d, full = two(); run(d, *a(d)); L = logs(d)[0]; n = os.path.getsize(L); os.truncate(L, 28 if cut is None else n - cut); p = run(d, "undo", "--json"); ok(p.returncode == 1 and js(p)["complete"] is False and glob.glob(d + "-s/bclones/*undo-*"), f"a log without its last {cut} bytes: {p.stdout}"); drop(d)
    d, full = two(); run(d, *a(d)); L = logs(d)[0]; b = bytearray(open(L, "rb").read()); b[0] ^= 1; open(L, "wb").write(b); p = run(d, "undo", "--json"); ok(p.returncode == 1 and snap(d) == full, f"a log with a damaged head: {p.stdout}"); drop(d)
    # 2. An undo that was killed and can't tell.
    d, full = two(); run(d, *a(d)); L = logs(d)[0]; raw = open(L, "rb").read(); run(d, "undo", **hit(T, "fchown,fchmod,utimensat", "SIGKILL", 4)); open(L, "wb").write(raw); p = run(d, "undo", "--json"); left = glob.glob(d + "/**/.bclones-tmp*", recursive=True, include_hidden=True); ok(not left and {q: v[:5] for q, v in snap(d).items()} == {q: v[:5] for q, v in full.items()}, f"a killed undo that isn't in the log: {left} {p.stdout}"); drop(d)
    # 3, 4, 6. Changes between comparing and deleting.
    d, full = two(); p = run(d, *a(d), RUN=f"rm '{d}/copy/s/l'; printf PRECIOUS > '{d}/copy/s/l'", **S); ok(open(d + "/copy/s/l").read() == "PRECIOUS" and p.returncode == 1, f"a file in the place of a link: {p.stdout}"); drop(d)
    d, full = two(); p = run(d, *a(d), RUN=f"ln -sfn /other '{d}/copy/s/l'", **S); ok(os.readlink(d + "/copy/s/l") == "/other", "another link"); drop(d)
    d, full = two(); p = run(d, *a(d), RUN=f"ln -sfn /other '{d}/keep/s/l'", **S); ok(os.path.lexists(d + "/copy/s/l"), "the original of a link changed"); drop(d)
    for side in ("copy", "keep"):
        d, full = two(); t = full[d + f"/{side}/s/1"][5]; p = run(d, *a(d), RUN=f"{sys.executable} -c \"import os; f=open('{d}/{side}/s/1','r+b'); f.write(b'Z'*5000); f.close(); os.utime('{d}/{side}/s/1', ns=({t},{t}))\"", **S); now = {open(q, "rb").read() for q in glob.glob(d + "/*/s/1")}; ok({b"Z" * 5000, b"B" * 5000} == now and p.returncode == 1, f"an edit of {side} with the old date: {p.stdout}"); drop(d)
    d, full = two(); keep = {k: v for k, v in full.items() if k.startswith(d + "/keep")}; p = run(d, *a(d), RUN=f"mv '{d}/copy/s' '{d}/s2'; ln -s '{d}/keep/s' '{d}/copy/s'", **S); ok({k: v for k, v in snap(d).items() if k.startswith(d + "/keep")} == keep and p.returncode == 1, f"a folder became a link into the original: {p.stdout}"); drop(d)
    d = new(); put(d + "/keep/s/0"); os.link(d + "/keep/s/0", d + "/keep/s/x"); os.makedirs(d + "/copy/s"); os.link(d + "/keep/s/0", d + "/copy/s/0"); run(d, *a(d), RUN=f"mv '{d}/copy/s' '{d}/s2'; ln -s '{d}/keep/s' '{d}/copy/s'", **S); ok(sorted(os.listdir(d + "/keep/s")) == ["0", "x"], "a hard link of the original was deleted"); drop(d)
    d, full = two(); run(d, *a(d)); os.makedirs(d + "/victim"); os.mkdir(d + "/copy"); os.symlink(d + "/victim", d + "/copy/s"); p = run(d, "undo", "--json"); ok(not os.listdir(d + "/victim") and p.returncode == 1 and logs(d), f"undo wrote through a link: {os.listdir(d + '/victim')} {p.stdout}"); shutil.rmtree(d + "/copy"); os.rmdir(d + "/victim"); run(d, "undo"); ok(snap(d) == full, "undo after the link is gone"); drop(d)
    # 5. A link in the original that leads into the copy.
    d = new(); os.makedirs(d + "/keep"); os.makedirs(d + "/copy/sub/none"); os.symlink("t", d + "/copy/sub/l"); put(d + "/copy/sub/e", b""); put(d + "/keep/e", b""); os.symlink(d + "/copy/sub", d + "/keep/sub"); before = snap(d); p = run(d, *a(d)); ok(snap(d) == before and js(p)["copies"][0]["stays_count"] == 3, f"a copy that is its own original: {p.stdout}"); drop(d)
    # 7. Undo believes content only.
    for how in ("same date", "same inode"):
        d = new(); put(d + "/keep/f", b"A" * 5000); put(d + "/copy/f1", b"A" * 5000, 10**18); os.link(d + "/copy/f1", d + "/copy/f2"); run(d, *a(d)); os.mkdir(d + "/copy"); put(d + "/copy/f1", b"Z" * 5000, 10**18 if how == "same date" else None); p = run(d, "undo", "--json"); ok(open(d + "/copy/f2", "rb").read() == b"A" * 5000 and open(d + "/copy/f1", "rb").read() == b"Z" * 5000 and p.returncode == 1, f"another file with the {how}: {p.stdout}"); drop(d)
    d = new(); k = put(d + "/keep/f", b"A" * 5000, 10**18); os.mkdir(d + "/copy"); os.link(k, d + "/copy/f"); run(d, *a(d)); f = open(k, "r+b"); f.write(b"B" * 5000); f.close(); os.utime(k, ns=(10**18,) * 2); p = run(d, "undo", "--json"); ok(not os.path.exists(d + "/copy/f") and js(p)["original_changed"] == 1, f"a hard link to an edited original: {p.stdout}"); drop(d)
    # 9, 10, 13, 15.
    d = new(); [(put(f"{d}/{q}/e", b""), os.setxattr(f"{d}/{q}/e", "user.x", b"1")) for q in ("keep", "copy")]; run(d, *a(d)); os.unlink(d + "/keep/e"); p = run(d, "undo", "--json"); ok(p.returncode == 1 and js(p)["original_changed"] == 1, f"an empty file with attributes: {p.stdout}"); drop(d)
    d, full = two(); os.symlink(d + "/copy", d + "/way"); before = snap(d)
    for w in ("/way", "/way/"): p = run(d, "delete", "--apply", "--json", d + w, "--keep", d + "/keep"); ok(p.returncode == 2 and d + "/copy" in js(p)["error"] and snap(d) == before, f"a link as COPY: {p.stdout}")
    t = run(d, "delete", d + "/copy", "--keep", d + "/keep").stdout; ok(f"goes            {d}/copy\n" in t and f"stays           {d}/keep\n" in t, t); p = run(d, *a(d), XDG_STATE_HOME=d + "/copy/new/state"); ok(p.returncode == 2 and snap(d) == before, "a state folder was made in the copy"); drop(d)
    d = new(); [(put(f"{d}/{q}/s", b"x"), os.truncate(f"{d}/{q}/s", 10 << 20)) for q in ("keep", "copy")]; n = os.stat(d + "/copy/s").st_blocks; run(d, *a(d)); run(d, "undo"); m = os.stat(d + "/copy/s").st_blocks; ok(m <= max(n, 64) and open(d + "/copy/s", "rb").read() == open(d + "/keep/s", "rb").read(), f"a file with holes needs more room: {m} blocks, before {n}"); drop(d)
    # 12, 16, 17, 18, 19, 20.
    d, full = two(lambda d: os.setxattr(d + "/copy/s/1", "user.x", b"1")); j = js(run(d, "delete", "--json", d + "/copy", "--keep", d + "/keep")); ok(j["copies"][0]["goes"] == "nothing" and j["files"] == 0, f"the preview misses attributes: {j}"); drop(d)
    d = new(); put(d + "/keep/a"); put(d + "/copy/only", b"1"); j = js(run(d, "delete", "--json", "--partly", d + "/copy", "--keep", d + "/keep")); ok(j["copies"][0]["goes"] == "nothing", f"goes of nothing: {j}"); put(d + "/copy/sub/x\ny\\z", b"2"); j = js(run(d, "delete", "--json", d + "/copy", d + "/copy/sub", "--keep", d + "/keep")); ok([c["stays_count"] for c in j["copies"]] == [2, 1] and j["copies"][1]["stays"][0]["path"] == d + "/copy/sub/x\ny\\z", f"a copy in a copy: {j}"); drop(d)
    if not MAC: d = new(); [put(f"{d}/{q}/f") for q in ("keep", "copy")]; os.utime(d + "/copy/f", (10413792000,) * 2); p = run(d, *a(d)); ok(p.returncode == 0 and os.path.exists(d + "/copy/f") and "date out of range" in p.stdout, f"a date after 2262: {p.stdout} {p.stderr}"); ok(run(d, "group", d).returncode == 0, "group with a date after 2262"); drop(d)
    d, full = two(); run(d, *a(d)); os.mkdir(d + "/copy", 0o755); os.utime(d + "/copy", ns=(5 * 10**17,) * 2); put(d + "/keep/s/1", b"other"); run(d, "undo"); run(d, "undo"); s = os.stat(d + "/copy"); ok(s.st_mode & 0o777 == 0o755 and s.st_mtime_ns != full[d + "/copy/s"][5], "undo changed a folder that somebody else made"); drop(d)
    if os.getuid(): d = new(); [put(f"{d}/{q}") for q in ("keep/a", "keep/b", "copy/f")]; run(d, *a(d)); os.chmod(d + "/keep/a", 0); p = run(d, "undo", "--json"); ok(p.returncode == 0 and os.path.exists(d + "/copy/f"), f"the first original can't be read: {p.stdout}"); drop(d)
    # 21, 22, 24, 25.
    if not MAC: d = new(); [put(f"{d}/{q}") for q in ("keep/f",)]; [os.makedirs(d + "/" + q, exist_ok=True) or os.symlink("f", f"{d}/{q}/l") for q in ("keep", "copy")]; put(d + "/copy/only", b"1"); run(d, *a(d, "--partly")); log = d + "-t"; run(d, "undo", pre=("strace", "-f", "-o", log, "-e", "trace=syncfs")); ok("syncfs" in open(log).read() and os.readlink(d + "/copy/l") == "f", "undo of a link isn't on the disk"); drop(d)
    if os.getuid(): d, full = two(); run(d, *a(d)); os.chmod(d + "-s/bclones", 0o555); p = run(d, "undo", "--json"); ok(p.returncode == 1 and js(p)["complete"] is False and "undo log" in p.stderr, f"a log that can't be removed: {p.stdout} {p.stderr}"); os.chmod(d + "-s/bclones", 0o755); ok(run(d, "undo").returncode == 0 and snap(d) == full, "undo after that"); drop(d)
    d, full = two(); run(d, *a(d), **hit(T, "unlinkat", "SIGKILL", 2)); left = [q for q in glob.glob(d + "/copy/**/.bclones-tmp*", recursive=True, include_hidden=True)]; ok(len(left) == 1, "no file was aside"); gone = [q for q in full if not os.path.lexists(q)]; put(gone[0], b"newer"); p = run(d, "undo", "--json"); ok(p.returncode == 1 and logs(d) and open(gone[0], "rb").read() == b"newer", f"a new file where one is aside: {p.stdout}"); os.unlink(gone[0]); run(d, "undo"); ok(snap(d) == full, "undo after making room"); drop(d)
    N = "node_modules"; d = new(); [put(f"{d}/{q}/{N}/f", t=t) for q, t in (("a", 15 * 10**17), ("b", 16 * 10**17), ("c", 14 * 10**17))]; full = snap(d); run(d, "save", "--apply", d + "/a", d + "/b"); run(d, "delete", "--apply", d + "/a", "--keep", d + "/c"); run(d, "undo"); run(d, "undo"); ok({q: v[:6] for q, v in snap(d).items() if v[0] == stat.S_IFREG} == {q: v[:6] for q, v in full.items() if v[0] == stat.S_IFREG}, "save, delete and two undos lose a date"); drop(d)
    d = new(); x = put(f"{d}/a/{N}/f", t=10**18); os.makedirs(f"{d}/b/{N}"); os.link(x, f"{d}/b/{N}/f"); put(f"{d}/c/{N}/f", t=11 * 10**17); full = snap(d); run(d, "delete", "--apply", d + "/b", "--keep", d + "/a"); run(d, "save", "--apply", d + "/a", d + "/c"); run(d, "undo"); run(d, "undo"); ok({q: v for q, v in snap(d).items() if v[0] == stat.S_IFREG} == {q: v for q, v in full.items() if v[0] == stat.S_IFREG}, "delete, save and two undos lose a hard link"); drop(d)
    # Paths that are nearly too long.
    d = new(); 
    for q in ("keep", "copy"):
        os.mkdir(f"{d}/{q}"); os.chdir(f"{d}/{q}")
        for n in [200] * (((1008 if MAC else 4080) - len(d) - 6) // 201 - 1) + [((1008 if MAC else 4080) - len(d) - 6) % 201 // 2 + 98] * 2: os.mkdir("x" * n); os.chdir("x" * n)
        open("f", "wb").write(b"deep" * 999); os.chdir(T)
    p = run(d, *a(d)); ok(p.returncode == 0 and not os.path.exists(d + "/copy"), f"a long path: {p.stdout} {p.stderr}"); p = run(d, "undo", "--json"); ok(p.returncode == 0 and sp.run(["diff", "-r", d + "/keep", d + "/copy"], capture_output=True).returncode == 0, f"a long path back: {p.stdout} {p.stderr}"); sp.run(["rm", "-rf", d])
    d = new(); [put(f"{d}/{q}/x.git/{i}", i.encode() * 99) for q in ("keep", "copy") for i in "ab"]; [put(f"{d}/{q}/dist-packages/a", b"p" * 99) for q in ("keep", "copy")]; put(d + "/copy/x.git/own", b"1"); put(d + "/copy/dist-packages/own", b"2"); run(d, *a(d, "--partly")); ok(sorted(os.listdir(d + "/copy")) == ["dist-packages", "x.git"] and len(os.listdir(d + "/copy/x.git")) == 3, "parts of a bare repository or of dist-packages went"); drop(d)
def again():
    """Findings of the second audit of delete."""
    S = load(T + "/worst_moment.so", AT="syncfs"); a = lambda d, *m: ["delete", "--apply", "--json", "-t1", *m, d + "/copy", "--keep", d + "/keep"]
    def two(how=lambda d: None): d = new(); small(d); how(d); return d, snap(d)
    def back(d): return [run(d, "undo", "--json") for _ in range(len(logs(d)))]
    temps = lambda d: glob.glob(d + "/**/.bclones-tmp*", recursive=True, include_hidden=True)
    files = lambda s: {q: v for q, v in s.items() if v[0] == stat.S_IFREG}
    t = 15 * 10**17; open(T + "/edit.py", "w").write("import os, sys\nfor p in sys.argv[2:]:\n f = open(p, 'r+b'); f.write(b'Z' * 5000); f.close(); os.utime(p, ns=(int(sys.argv[1]),) * 2)\n")
    # 1, 2. An edit in place that keeps size and date, of the original or between two names of a copy.
    d = new(); put(d + "/keep/a", b"A" * 5000, t); os.mkdir(d + "/copy"); os.link(d + "/keep/a", d + "/copy/a"); put(d + "/copy/b", b"A" * 5000, t); p = run(d, *a(d), RUN=f"{sys.executable} '{T}/edit.py' {t} '{d}/keep/a'", **S); ok(b"A" * 5000 in {open(q, "rb").read() for q in glob.glob(d + "/copy/*")} and p.returncode == 1, f"the last clean copy: {p.stdout}"); drop(d)
    for k in (1, 2):
        d = new(); put(d + "/keep/f", b"A" * 5000, t); put(d + "/copy/f1", b"A" * 5000, t); [os.link(d + "/copy/f1", f"{d}/copy/f{i}") for i in (2, 3)]; p = run(d, *a(d), **load(T + "/worst_moment.so", MODE="run", WHEN=str(k + 1)), RUN=f"{sys.executable} '{T}/edit.py' {t} '{d}'/copy/f*"); left = {open(q, "rb").read() for q in glob.glob(d + "/copy/*")}; ok(b"Z" * 5000 in left and p.returncode == 1, f"an edit after {k} of 3 names went: {len(left)} {p.stdout} {p.stderr}"); drop(d)
    # 3, 17. Dates and links after save, delete and two undos.
    N = "node_modules/k"
    for save, gone, keep in (("abc", "bc", "z"), ("ab", "ab", "z"), ("ab", "b", "z"), ("ab", "a", "z"), ("abc", "c", "a")):
        for kill in (None, *range(1, 9)):
            d = new(); [put(f"{d}/{q}/{N}/f", t=(1500 + i) * 10**15) for i, q in enumerate("abcz")]; full = snap(d); run(d, "save", "--apply", *(f"{d}/{q}" for q in save)); run(d, "delete", "--apply", *(f"{d}/{q}" for q in gone), "--keep", f"{d}/{keep}")
            if kill: run(d, "undo", **hit(T, f"utimensat,fsync,renameat2", f"SIGKILL", kill))
            u = back(d); ok(files(snap(d)) == files(full) and not logs(d), f"save {save}, delete {gone}, undo killed at {kill}: {[p.stdout for p in u]} {[(q[len(d):], v[5:], files(full)[q][5:]) for q, v in files(snap(d)).items() if v != files(full)[q]]}"); drop(d)
    d = new(); x = put(f"{d}/a/{N}/f", t=t); os.makedirs(f"{d}/b/{N}"); os.link(x, f"{d}/b/{N}/f"); put(f"{d}/c/{N}/f", t=t - 10**9); run(d, "delete", "--apply", d + "/b", "--keep", d + "/a"); run(d, "save", "--apply", d + "/a", d + "/c"); run(d, "undo", "--forget"); run(d, "undo"); ok(os.path.samefile(f"{d}/a/{N}/f", f"{d}/b/{N}/f"), "forgetting a save lost a hard link"); drop(d)
    # 4, 18. New things that get the inode of what went, as on ext4.
    d = new(); put(d + "/keep/f", b"A" * 5000); put(d + "/copy/f1", b"A" * 5000, t); os.chmod(d + "/copy/f1", 0o644); os.link(d + "/copy/f1", d + "/copy/f2"); run(d, *a(d)); os.mkdir(d + "/copy", 0o755); put(d + "/copy/f1", b"A" * 5000, 17 * 10**17); os.chmod(d + "/copy/f1", 0o600); os.utime(d + "/copy", ns=(17 * 10**17,) * 2); p = run(d, "undo", "--json"); s, c = os.stat(d + "/copy/f2"), os.stat(d + "/copy"); ok((s.st_mode & 0o777, s.st_mtime_ns) == (0o644, t) and not os.path.samefile(d + "/copy/f1", d + "/copy/f2"), f"linked to a new file: {p.stdout}"); drop(d)
    d = new(); [put(f"{d}/{q}/s/f") for q in ("keep", "copy")]; os.utime(d + "/copy/s", ns=(t, t)); run(d, *a(d)); os.makedirs(d + "/copy/s"); os.utime(d + "/copy/s", ns=(17 * 10**17,) * 2); had = os.stat(d + "/copy/s").st_mtime_ns; run(d, "undo"); ok(os.stat(d + "/copy/s").st_mtime_ns != t, "a new folder got an old date"); drop(d)
    # 5. No room for the end of a frame.
    limit = lambda n: lambda: (signal.signal(signal.SIGXFSZ, signal.SIG_IGN), resource.setrlimit(resource.RLIMIT_FSIZE, (n, n)))
    for room in () if MAC else (18, 60, 500):
        d = new(); [put(f"{d}/{q}/{i}/f", b"%d" % i * 99) for q in ("keep", "copy") for i in range(120)]; full = snap(d); run(d, *a(d)); L = logs(d)[0]; n = os.path.getsize(L); p = sp.run([B, "undo", "--json"], env={**os.environ, "HOME": d + "-h", "XDG_STATE_HOME": d + "-s"}, capture_output=True, text=True, preexec_fn=limit(n + room)); ok(p.returncode == 2 and not os.path.exists(d + "/copy") and os.path.getsize(L) in (n, n + 17), f"room for {room} bytes: {p.stdout} {os.path.getsize(L) - n}"); p = run(d, "undo", "--json"); ok(p.returncode == 0 and snap(d) == full, f"undo after a full disk: {p.stdout}"); drop(d)
    d = new(); [put(f"{d}/{q}/{i}", b"%d" % i * 99, t) for q in "kab" for i in range(200)]; full = snap(d); run(d, "delete", "--apply", d + "/a", "--keep", d + "/k"); run(d, "delete", "--apply", d + "/b", "--keep", d + "/k"); one, two_ = logs(d); body = open(one, "ab"); n = os.path.getsize(two_); u = back(d); ok(snap(d) == full and all(p.returncode == 0 for p in u), "two runs that know nothing of each other"); drop(d)
    # 6. Attributes of the original that changed.
    for size in (0, 5000):
        d = new(); [(put(f"{d}/{q}/f", b"A" * size), os.setxattr(f"{d}/{q}/f", "user.x", b"1")) for q in ("keep", "copy")]; run(d, *a(d)); os.removexattr(d + "/keep/f", "user.x"); p = run(d, "undo", "--json"); ok(p.returncode == 1 and js(p)["original_changed"] == 1, f"lost attributes: {p.stdout}"); os.setxattr(d + "/keep/f", "user.x", b"1"); run(d, "undo"); ok(os.getxattr(d + "/copy/f", "user.x") == b"1", "attributes that are back"); drop(d)
        d = new(); [put(f"{d}/{q}/f", b"A" * size) for q in ("keep", "copy")]; run(d, *a(d)); os.setxattr(d + "/keep/f", "user.x", b"1"); p = run(d, "undo", "--json"); ok(p.returncode == 0 and not os.listxattr(d + "/copy/f"), f"new attributes of the original: {p.stdout}"); drop(d)
    # 7, 10. Ways around the checks.
    d, full = two(); os.symlink(d + "/copy", d + "/way"); before = snap(d)
    for w in ("/way/.", "/way/./", "/way//./."): p = run(d, "delete", "--apply", "--json", d + w, "--keep", d + "/keep"); ok(p.returncode == 2 and snap(d) == before, f"{w} as COPY: {p.stdout}")
    p = run(d, *a(d), XDG_STATE_HOME=d + "/none/../copy/state"); ok(p.returncode == 2 and snap(d) == before, f"a state folder with ..: {p.stdout}"); drop(d)
    # 8, 9, 28. What the preview says is what happens.
    if os.getuid():
        d = new(); [put(f"{d}/{q}/{f}", f.encode() * 999) for q in ("keep", "copy") for f in ("a", "ro/b", "ro/in/c")]; os.link(d + "/copy/a", d + "/copy/ro/a2"); os.link(d + "/keep/a", d + "/keep/ro/a2"); os.chmod(d + "/copy/ro", 0o555); j = js(run(d, "delete", "--partly", "--json", d + "/copy", "--keep", d + "/keep")); p = run(d, *a(d, "--partly")); i = js(p); ok(p.returncode == 0 and (i["files"], i["folders"], i["freed_bytes"]) == (j["files"], j["folders"], j["freeable_bytes"]) == (2, 0, 8192) and sorted(os.listdir(d + "/copy/ro")) == ["a2", "b", "in"], f"a read-only folder with --partly: {j} {p.stdout} {p.stderr}"); os.chmod(d + "/copy/ro", 0o755); drop(d)
        d, full = two(); os.mkdir(d + "/par"); os.rename(d + "/copy", d + "/par/copy"); os.chmod(d + "/par", 0o300); p = run(d, "delete", "--apply", "--json", d + "/par/copy", "--keep", d + "/keep"); ok(js(p)["copies"][0]["goes"] == "all", f"a folder that can be written and not read: {p.stdout}"); ok(run(d, "undo").returncode == 0, "undo there"); drop(d)
    d = new(); [put(f"{d}/{q}/{i}", b"%d" % i * 999) for q in ("copy", "copy/keep") for i in range(2)]; x = [js(run(d, "delete", *m, "--json", d + "/copy", "--keep", d + "/copy/keep"))["copies"][0]["goes"] for m in ([], ["--apply"])]; ok(x == ["part", "part"], f"an original in the copy goes {x}"); drop(d)
    d = new(); [put(f"{d}/{q}/f") for q in ("keep", "copy")]; p = run(d, *a(d), RUN=f"echo x >> '{d}/copy/f'", **S); ok(js(p)["copies"][0]["goes"] == "nothing" and js(p)["undo"] is None, f"nothing went: {p.stdout}"); drop(d)
    d = new(); put(d + "/keep/a"); put(d + "/copy/b", b"1"); ok("--partly" not in run(d, "delete", d + "/copy", "--keep", d + "/keep").stdout, "--partly wouldn't help"); drop(d)
    # 13. A folder that appears while undo builds it.
    d = new(); [put(f"{d}/{q}/sub/{i}", b"s%d" % i * 99) for q in ("keep", "copy") for i in range(2)]; [put(f"{d}/{q}/file{i}", b"%d" % i * 99) for q in ("keep", "copy") for i in range(4)]; [os.symlink("x", f"{d}/{q}/lnk{i}") for q in ("keep", "copy") for i in range(4)]; put(d + "/copy/stay", b"1"); run(d, *a(d, "--partly")); p = run(d, "undo", "--json", **load(T + "/worst_moment.so", MODE="run", RUN=f"mkdir '{d}/copy/sub'")); j = js(p); ok(j["name_taken"] == 1 and j["links"] == 4 and j["restored"] == 6 and not temps(d), f"a folder that appears: {p.stdout} {p.stderr} {temps(d)}"); drop(d)
    # 14, 27. A damaged head, and an undo that is killed.
    for at in (0, 20, 25, 40):
        for call, k in (("mkdirat", 3), ("renameat2", 3), ("linkat", 1), ("renameat2", 5)):
            d, full = two(); run(d, *a(d)); L = logs(d)[0]; b = bytearray(open(L, "rb").read()); b[at] ^= 1; open(L, "wb").write(b); run(d, "undo", **hit(T, f"{call}", f"SIGKILL", k)); p = run(d, "undo", "--json"); ok(snap(d) == full and p.returncode == 1 and js(p)["name_taken"] == 0, f"head damaged at {at}, killed at {call} {k}: {p.stdout} {p.stderr}"); drop(d)
    # 15. A delete after an undo that was killed.
    for k in range(1, 12):
        d, full = two(); run(d, *a(d)); run(d, "undo", **hit(T, f"renameat2", f"SIGKILL", k)); run(d, *a(d)); u = back(d); ok(snap(d) == full and not logs(d), f"delete after an undo killed at {k}: {[p.stdout for p in u]} {[(q[len(d):], v, snap(d).get(q)) for q, v in full.items() if snap(d).get(q) != v]}"); drop(d)
    # 19, 20.
    d = new(); [put(f"{d}/{q}/f", b"A" * 5000, t) for q in ("keep", "copy")]; run(d, *a(d), **hit(T, "unlinkat", "SIGKILL", 1)); ok(len(temps(d)) == 1, "nothing was aside"); put(d + "/copy/f", b"A" * 5000, t); run(d, "undo"); ok(not temps(d) and os.path.exists(d + "/copy/f"), f"an equal file where one is aside: {temps(d)}"); drop(d)
    for f in ("f1", "f2", "f1 f2"):
        d = new(); put(d + "/keep/f1", t=t); os.link(d + "/keep/f1", d + "/keep/f2"); put(d + "/keep/other"); os.mkdir(d + "/copy"); os.link(d + "/keep/f1", d + "/copy/f"); run(d, *a(d)); [os.unlink(f"{d}/keep/{q}") for q in f.split()]; p = run(d, "undo", "--json"); ok(p.returncode == 0 and os.stat(d + "/copy/f").st_mtime_ns == t and (" " in f or os.path.samefile(d + "/copy/f", d + "/keep/f2" if f == "f1" else d + "/keep/f1")), f"without {f}: {p.stdout}"); drop(d)
    # 21, 24, 25.
    for mask in (0o400, 0o777): d, full = two(); run(d, *a(d)); p = sp.run([B, "undo", "--json"], env={**os.environ, "HOME": d + "-h", "XDG_STATE_HOME": d + "-s"}, capture_output=True, text=True, umask=mask); ok(p.returncode == 0 and snap(d) == full, f"undo with umask {mask:o}: {p.stdout} {p.stderr}"); drop(d)
    if not MAC: d = new(); [put(f"{d}/{q}/s/f") for q in ("keep", "copy")]; p = run(d, *a(d), RUN=dated(d + "/copy/s", 10413792000), **S); run(d, "undo"); ok(os.stat(d + "/copy/s").st_mtime != 9223372036, f"a date that bclones can't write: {p.stdout}"); drop(d)
    for k in (1, 3):
        d = new(); [put(f"{d}/{q}/{i}/f", b"%d" % i * 99) for q in ("keep", "copy") for i in range(9)]; [os.symlink("x", f"{d}/{q}/l{i}") for q in ("keep", "copy") for i in range(9)]; full = snap(d); run(d, *a(d)); p = run(d, "undo", "--json", **hit(T, f"mkdirat", f"SIGINT", k)); ok(p.returncode == 1 and logs(d) and js(p)["left"] > 0, f"Ctrl-C at folder {k}: {p.stdout}"); run(d, "undo"); ok(snap(d) == full, "undo after Ctrl-C"); drop(d)
    if shutil.which("setfacl"):
        d = new(); os.mkdir(d + "/par"); [put(f"{d}/{q}/s/f") for q in ("keep", "par/copy")]; sp.run(["setfacl", "-d", "-m", "u:nobody:rwx", d + "/par"], check=True); run(d, "delete", "--apply", d + "/par/copy", "--keep", d + "/keep"); run(d, "undo"); ok(not any(os.listxattr(q) for q in (d + "/par/copy", d + "/par/copy/s", d + "/par/copy/s/f")), "undo gave new folders the access list of the folder around them"); drop(d)
    # A new file in each place, while one name of a file is aside. Which one depends on the file system.
    for g in range(6):
        for k in (1, 2, 3):
            d, full = two(); run(d, *a(d), **hit(T, f"unlinkat", f"SIGKILL", k)); gone = [q for q in full if not os.path.lexists(q)]
            if g < len(gone): put(gone[g], b"newer"); run(d, "undo"); os.unlink(gone[g]); p = run(d, "undo", "--json"); ok(snap(d) == full, f"a new file at {gone[g][len(d):]}, killed at {k}: {p.stdout} {[(q[len(d):], v, snap(d).get(q)) for q, v in full.items() if snap(d).get(q) != v]}")
            drop(d)
    # 26. Many folders to clean up after, and many copies.
    d = new(); [os.makedirs(f"{d}/{q}/{'x' * 90}/{i}") for q in ("keep", "copy") for i in range(6000)]; put(d + "/copy/stay", b"1"); full = snap(d, False); run(d, *a(d, "--partly")); os.makedirs(f"{d}/copy/{'x' * 90}", exist_ok=True); run(d, "undo", **hit(T, "renameat2", "SIGKILL", 1)); s = time.time(); p = run(d, "undo", "--json"); ok(time.time() - s < 6 and snap(d, False) == full, f"6,000 unfinished folders: {time.time() - s:.1f} s {p.stdout}"); drop(d)
def gaps():
    """An edit in place that keeps size and date, right before a file leaves its place. And a program that has it open."""
    open(T + "/edit.py", "w").write("import os, sys\np = sys.argv[1]; s = os.stat(p); f = open(p, 'r+b'); f.write(b'Z' * 5000); f.close(); os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns))\n"); ds = []
    for old in (True, False):
        for names, wait, free in [(n, w, f) for n in (1, 2) for w in ("", "& sleep .3") for f in ({}, dict(NO_LEASE="1"))[:2 - MAC]]:
            d = new(); [put(f"{d}/{q}/f", b"A" * 5000) for q in ("keep", "copy")]; [os.link(d + "/copy/f", d + "/copy/g") for _ in range(names - 1)]; ds.append((d, old, names, wait, free))
        # Files from just before the search are compared again, others only have to have the same dates.
        if old: time.sleep(3.2)
    for d, old, names, wait, free in ds:
        p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep", **load(T + "/worst_moment.so", MODE="run", WHEN=str(names), **free, RUN=f"for f in '{d}'/copy/*; do {sys.executable} '{T}/edit.py' \"$f\"; done {wait}")); time.sleep(.5); left = [open(q, "rb").read() for q in glob.glob(d + "/copy/*")]; ok(b"Z" * 5000 in left and p.returncode == 1, f"an edit of a file with {names} names, old {old}, {wait}, {free}: {len(left)} left, {p.stdout}"); run(d, "undo"); ok(not glob.glob(d + "/copy/.bclones*"), "an edit leaves temporary files"); drop(d)
    if not MAC:
        for how in ("r+b", "ab"): d = new(); small(d); before = snap(d); f = open(d + "/copy/s/1", how); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(snap(d) == before and "open in a program" in p.stdout, f"a file that is open for writing: {p.stdout}"); f.close(); f = open(d + "/copy/s/1", "rb"); ok(js(run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"))["copies"][0]["goes"] == "all", "a file that is open for reading stops it"); f.close(); drop(d)
    # An audit of 0.5: the last name of an edited file, whichever that is, when somebody deletes the others.
    for left in "123":
        for free in ({}, dict(NO_LEASE="1"))[:2 - MAC]:
            d = new(); [put(f"{d}/{q}", b"A" * 5000, 10**18) for q in ("keep/f", "copy/1")]; [os.link(d + "/copy/1", f"{d}/copy/{i}") for i in "23"]; run(d, "delete", "--apply", d + "/copy", "--keep", d + "/keep", **load(T + "/worst_moment.so", MODE="run", WHEN="2", RUN=f"cd '{d}/copy'; {sys.executable} '{T}/edit.py' {left} & sleep .3; cd '{d}/copy'; for i in 1 2 3; do [ $i = {left} ] || rm -f $i; done; true", **free)); time.sleep(.4); had = glob.glob(d + "/copy/*"); gone = not had
            ok(gone or b"Z" * 5000 in [open(q, "rb").read() for q in had], f"an edit of the last of three names, {left}, {free}: {had}"); run(d, "undo"); drop(d)
    if not MAC:
        # The original is open for writing, or mapped.
        for mapped in (False, True):
            d = new(); [put(f"{d}/{q}/f") for q in ("keep", "copy")]; f = open(d + "/keep/f", "r+b"); m = mmap.mmap(f.fileno(), 0) if mapped else None; m and f.close(); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(os.path.exists(d + "/copy/f") and "open in a program" in p.stdout, f"an original that is being written: {p.stdout}"); m and m.close(); f.close(); drop(d)
    d = new(); [put(f"{d}/{q}/{i}", b"%d" % i * 9) for q in ("keep", "copy") for i in range(3000)]; p = sp.run([B, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"], env={**os.environ, "HOME": d + "-h", "XDG_STATE_HOME": d + "-s"}, capture_output=True, text=True, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (24, 24))); ok(p.returncode == 0 and not os.path.exists(d + "/copy"), f"24 open files: {p.stdout[:300]}"); drop(d)
def mac():
    """What only a Mac has: access lists that aren't attributes, flags, and folders that get older with their date."""
    if not MAC: return
    sh = lambda *a: sp.run(a, check=True, capture_output=True, text=True).stdout; ls = lambda p: [l.split()[4:] if i == 0 else l for i, l in enumerate(sh("/bin/ls", "-leOd", p).splitlines())]; deny = "everyone deny write"
    for what, one in (("an access list", lambda p: sh("/bin/chmod", "+a", deny, p)), ("a flag", lambda p: sh("/usr/bin/chflags", "hidden", p))):
        d = new(); small(d); one(d + "/copy/s/1"); before = snap(d); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(snap(d) == before and "other attributes" in p.stdout, f"{what} on the copy only: {p.stdout}"); one(d + "/keep/s/1"); had = ls(d + "/copy/s/1"); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(js(p)["copies"][0]["goes"] == "all", f"{what} on both: {p.stdout}"); u = run(d, "undo", "--json"); ok(u.returncode == 0 and snap(d) == before and ls(d + "/copy/s/1")[1:] == had[1:] and ("hidden" in str(ls(d + "/copy/s/1"))) == ("hidden" in str(had)), f"{what} after undo: {u.stdout} {had} {ls(d + '/copy/s/1')}"); drop(d)
        d = new(); small(d); one(d + "/copy/s"); before = snap(d); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(snap(d) == before and "other attributes" in p.stdout, f"{what} on a folder: {p.stdout}"); drop(d)
    d = new(); small(d); sh("/usr/bin/chflags", "uchg", d + "/copy/s/1"); before = snap(d); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(snap(d) == before and p.returncode == 0, f"a locked file: {p.stdout}"); sh("/usr/bin/chflags", "nouchg", d + "/copy/s/1"); drop(d)
    d = new(); [(put(f"{d}/{q}/f"), os.setxattr(f"{d}/{q}/f", "com.apple.ResourceFork", bytes([i]) * 9000)) for i, q in enumerate(("keep", "copy"))]; p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(os.path.exists(d + "/copy/f"), f"another resource fork: {p.stdout}"); drop(d)
    d = new(); full = small(d); os.rename(d + "/copy", d + "/COPY"); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/COPY"); ok(p.returncode == 2 and os.path.exists(d + "/COPY/s/0"), f"one folder with two spellings: {p.stdout}"); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/KEEP"); ok(d + "/COPY" in p.stdout and not os.path.exists(d + "/COPY"), f"another spelling: {p.stdout}"); run(d, "undo"); ok("COPY" in os.listdir(d), "undo spells it in another way"); drop(d)
    # An old folder, made anew by the undo of a later run.
    d = new(); [put(f"{d}/{q}/s/f") for q in ("keep", "copy")]; put(d + "/copy/only", b"1"); [os.utime(d + "/copy" + q, ns=(10**18,) * 2) for q in ("/s", "")]; full = snap(d); run(d, "delete", "--apply", "--partly", d + "/copy", "--keep", d + "/keep"); os.unlink(d + "/copy/only"); run(d, "delete", "--apply", d + "/copy", "--keep", d + "/keep"); run(d, "undo"); put(d + "/copy/only", b"1", full[d + "/copy/only"][5]); os.utime(d + "/copy", ns=(10**18,) * 2); p = run(d, "undo", "--json"); ok(p.returncode == 0 and os.stat(d + "/copy").st_mtime_ns == 10**18 and os.stat(d + "/copy/s").st_mtime_ns == 10**18, f"dates of old folders: {p.stdout}"); drop(d)
def disks():
    """Other file systems of a Mac, and a full disk, in images."""
    if not MAC: return
    for fs, size in (("APFS", "60m"), ("HFS+", "60m"), ("ExFAT", "60m")):
        img, d = f"{T}/img", new(); os.rmdir(d); os.mkdir(d); sp.run(["hdiutil", "create", "-quiet", "-size", size, "-fs", fs, "-volname", "btest", "-ov", img], check=True); sp.run(["hdiutil", "attach", "-quiet", "-nobrowse", "-mountpoint", d, img + ".dmg"], check=True)
        try:
            data = {str(i): os.urandom(2 << 20) for i in range(5)}; [put(f"{d}/{q}/s/{n}", b) for q in ("keep", "copy") for n, b in data.items()]; full = {q: v[4] for q, v in snap(d + "/copy").items()}; time.sleep(3.2)
            here = lambda: {q: v[4] for q, v in snap(d + "/copy").items() if "/._" not in q} if os.path.exists(d + "/copy") else {}
            p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); gone = not os.path.exists(d + "/copy"); print(fs, "delete:", p.returncode, "all gone" if gone else p.stdout[:400], p.stderr[:200]); ok(gone or fs == "ExFAT", f"delete on {fs}: {p.stdout} {p.stderr}")
            ok(all(open(f"{d}/keep/s/{n}", "rb").read() == b for n, b in data.items()), f"{fs}: the original changed")
            if gone:
                with open(d + "/fill", "wb", 0) as f:
                    try:
                        while True: f.write(bytes(1 << 16))
                    except OSError: pass
                os.truncate(d + "/fill", os.path.getsize(d + "/fill") - (5 << 20)); u = run(d, "undo", "--json"); print(fs, "undo on a full disk:", u.returncode, u.stdout.strip(), u.stderr[:200]); ok(u.returncode == 1 and js(u)["left"] > 0 and logs(d), f"{fs}: undo on a full disk: {u.stdout}"); ok(all(v == full[q] for q, v in here().items()), f"{fs}: a full disk leaves wrong files"); os.unlink(d + "/fill")
            u = run(d, "undo", "--json"); ok(here() == full, f"{fs}: undo: {u.stdout} {u.stderr}")
            [put(f"{d}/{q}/node_modules/k/x") for q in "ab"]; time.sleep(3.2); p = run(d, "save", "--apply", "--json", d); print(fs, "save:", p.returncode, p.stdout[:120], p.stderr[:200]); run(d, "undo"); ok({open(f"{d}/{q}/node_modules/k/x", "rb").read() for q in "ab"} == {b"same" * 999} and not os.path.samefile(f"{d}/a/node_modules/k/x", f"{d}/b/node_modules/k/x"), f"{fs}: save and undo"); ok(not glob.glob(d + "/**/.bclones-tmp*", recursive=True, include_hidden=True), f"{fs}: temporary files")
        finally: sp.run(["hdiutil", "detach", "-quiet", "-force", d]); os.path.exists(img + ".dmg") and os.unlink(img + ".dmg"); [shutil.rmtree(d + e, ignore_errors=True) for e in ("-s", "-c", "-h")]
def large():
    d = new(); [put(f"{d}/keep/{i % 97}/{i}", b"%d" % (i % 30011) * 30) for i in range(60000)]; put(d + "/keep/big", os.urandom(40 << 20)); copied(d + "/keep", d + "/copy"); full = snap(d); t = time.time(); p = run(d, "delete", "--apply", "--json", d + "/copy", "--keep", d + "/keep"); ok(p.returncode == 0 and not os.path.exists(d + "/copy"), f"60,000 files: {p.stdout} {p.stderr}"); u = run(d, "undo", "--json"); ok(u.returncode == 0 and snap(d) == full, f"60,000 files back: {u.stdout}"); print(f"60,000 files there and back: {time.time() - t:.1f} s")
try:
    for f in ([globals()[n] for n in sys.argv[2:]] or [rules, trees, moments, killed, undo, audited, again, gaps, mac, disks, power, large]):
        t = time.time(); f(); print(f"{f.__name__}: {time.time() - t:.0f} s", file=sys.stderr)
    print(f"{total - fails} of {total} checks passed")
finally: sp.run(["chmod", "-R", "u+rwX", T]); shutil.rmtree(T)
sys.exit(bool(fails))
