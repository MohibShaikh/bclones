"""`bclones folders` against a comparison made here. It also deletes the copies, in folders of its own, and looks at what is
left and what that freed. usage: folders_test.py BCLONES [ROUNDS [FIRST]]"""
import collections, json, os, random, shutil, socket, stat, subprocess as sp, sys, tempfile
B = os.path.abspath(sys.argv[1]); T = tempfile.mkdtemp(prefix="bfolders-", dir=os.environ.get("AT", "/dev/shm")); fails = 0; seen = collections.Counter()
env = {**os.environ, "HOME": T + "/home", "XDG_CACHE_HOME": ""}; os.mkdir(T + "/home")
def ok(c, what):
    global fails
    if not c: fails += 1; print("FAILED:", what)
def run(*a, **k): return sp.run([B, "folders", *a], env=env, capture_output=True, cwd=T, **k)
def js(*a): p = run("--json", "--top", "100000", *a); return json.loads(p.stdout)
def content(d):
    """All there is below d, or None if it can't equal anything."""
    out = []
    for n in sorted(os.listdir(d)):
        p = f"{d}/{n}"; m = os.lstat(p).st_mode
        if stat.S_ISDIR(m): v = content(p)
        elif stat.S_ISLNK(m): v = ("to", os.readlink(p))
        elif stat.S_ISREG(m): v = open(p, "rb").read()
        else: v = None
        if v is None: return None
        out.append((n, stat.S_IFMT(m), v))
    return tuple(out)
def used(d): return sum({s.st_ino: s.st_blocks * 512 for b, _, fs in os.walk(d) for f in fs for s in [os.lstat(f"{b}/{f}")] if stat.S_ISREG(s.st_mode)}.values())
def listable(d, p): q = p[len(d):].split("/")[1:]; return ".git" not in q and not {"node_modules", "site-packages"} & set(q[:-1])
def own(p):
    names = collections.Counter(); st = {}
    for b, _, fs in os.walk(p):
        for f in fs: s = os.lstat(f"{b}/{f}"); names[s.st_ino] += 1; st[s.st_ino] = s
    return sum(s.st_blocks * 512 for i, s in st.items() if stat.S_ISREG(s.st_mode) and s.st_nlink == names[i])
NAMES = ["a", "b", "ab", "src", ".h", "x y", "ü", "new\nline", os.fsdecode(b"\xff\xfe"), "node_modules", ".git", "site-packages"]
def make(d, r, deep=0):
    os.makedirs(d, exist_ok=True)
    for _ in range(r.randint(0, 5) if deep else 7):
        p = f"{d}/{r.choice(NAMES)}"; k = r.random()
        if os.path.lexists(p): continue
        if k < .35 and deep < 3: make(p, r, deep + 1)
        elif k < .45: os.symlink(r.choice(["a", "b", "../a", "/nope"]), p)
        else: open(p, "wb").write(bytes([r.randint(0, 2)]) * r.choice([0, 3, 5000, 20000, 90000]))
def all_dirs(d): return [b for b, _, _ in os.walk(d)]
def all_files(d): return [f"{b}/{f}" for b, _, fs in os.walk(d) for f in fs if os.path.isfile(f"{b}/{f}") and not os.path.islink(f"{b}/{f}")]
def shake(d, r):
    """Copies some folders to other places, and changes some copies a little."""
    for _ in range(r.randint(2, 7)):
        ds = all_dirs(d); a, to = r.choice(ds), r.choice(ds); t = f"{to}/{r.choice(NAMES)}{r.choice(['', '1', '2'])}"
        if os.path.lexists(t) or (t + "/").startswith(a + "/"): continue
        k = r.random()
        if k < .7: sp.run(["cp", "-a", a, t], check=True)
        else: sp.run(["cp", "-al", a, t], check=True); seen["linked"] += 1
        fs = all_files(t); k = r.random()
        if k < .12 and fs:
            f = r.choice(fs); b = bytearray(open(f, "rb").read())
            if b: b[r.randrange(len(b))] ^= 1; os.unlink(f); open(f, "wb").write(b)
        elif k < .2 and fs: f = r.choice(fs); os.rename(f, f + "~")
        elif k < .35 and any(os.path.lexists(t + x) for x in ("/empty~", "/link~", "/pipe~")): pass
        elif k < .25: os.makedirs(t + "/empty~")
        elif k < .3: os.symlink("a", t + "/link~")
        elif k < .35: os.mkfifo(t + "/pipe~")
        elif k < .4 and fs: os.chmod(r.choice(fs), 0o600)
        elif k < .45 and fs: os.makedirs(T + "/out", exist_ok=True); os.link(r.choice(fs), f"{T}/out/{len(os.listdir(T + '/out'))}")
def check(d, k, *paths):
    """One answer, and what deleting the copies does. Says whether something was found."""
    j = js(*(paths or [d])); gs = j["groups"]; whole = {p: content(p) for p in all_dirs(d)}; links = any(os.lstat(f).st_nlink > 1 for f in all_files(d))
    ok(j["group_count"] == len(gs) and j["freeable_bytes"] == sum(g["freeable_bytes"] for g in gs), f"{k}: groups don't add up")
    gone = []; names = {shown(q): q for q in whole}
    for g in gs:
        ps = [names.get(p, p) for p in g["folders"]]
        ok(all(p in whole for p in ps), f"{k}: no such folder {ps}")
        c = whole[ps[0]]; ok(c is not None and all(whole[p] == c for p in ps), f"{k}: not equal: {ps}")
        ok(all(listable(d, p) for p in ps), f"{k}: part of something: {ps}"); ok(g["folder_count"] == len(ps) > 1, f"{k}: count")
        fs = all_files(ps[0]); ok(g["files_in_each"] == len(fs) and g["bytes_in_each"] == sum(map(os.path.getsize, fs)), f"{k}: files or bytes of {ps[0]}")
        gone += ps[1:]
    ok(not any((a + "/").startswith(b + "/") for a in gone for b in gone if a is not b), f"{k}: a copy inside a copy")
    first = {g["folders"][0]: 0 for g in gs}; before = used(d); stay = {q: whole[q] for q in whole if shown(q) in first}; had = {open(f, "rb").read() for f in all_files(d)}
    for p in gone: shutil.rmtree(p)
    ok(all(content(q) == c for q, c in stay.items()), f"{k}: the first folder of a group lost something"); ok({open(f, "rb").read() for f in all_files(d)} == had, f"{k}: content is gone")
    freed = before - used(d); ok(freed == j["freeable_bytes"] or links and freed > j["freeable_bytes"], f"{k}: says {j['freeable_bytes']}, freed {freed}"); seen["groups"] += len(gs); seen["exact"] += freed == j["freeable_bytes"]
    if gs: return True
    # Nothing found, so there may be nothing.
    same = collections.defaultdict(list)
    for p, c in whole.items():
        if c is not None and listable(d, p): same[c].append(p)
    for c, ps in same.items(): ok(len(ps) < 2 or sorted(map(own, ps))[1:] == [0] * (len(ps) - 1), f"{k}: missed {ps}")
    return False
def shown(p):
    """A path as bclones writes it."""
    try: p.encode(); return p
    except UnicodeEncodeError: pass
    return "".join(f"\\x{ord(c) - 0xdc00:02X}" if 0xdc80 <= ord(c) <= 0xdcff else {"\\": "\\\\", "\n": "\\n"}.get(c, c) for c in p)
try:
    start = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    for k in range(start, start + (int(sys.argv[2]) if len(sys.argv) > 2 else 300)):
        r = random.Random(k); d = f"{T}/t{k}"; make(d, r); shake(d, r); shake(d, r); n = 0
        while check(d, f"tree {k}.{n}"): n += 1; ok(n < 50, "no end")
        shutil.rmtree(d); shutil.rmtree(T + "/out", ignore_errors=True)
    # By hand.
    def put(p, b=b"x" * 5000): os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b)
    d = T + "/h"; [put(f"{d}/{q}/s/{i}") for q in "ab" for i in range(3)]; w = lambda *a: [g["folders"] for g in js(*a)["groups"]]
    ok(w(d) == [[d + "/a", d + "/b"]], "two equal folders"); ok(w(d + "/a", d + "/b") == [[d + "/a", d + "/b"]], "as two paths"); ok(w(d, d + "/a", d + "/a/s", d) == [[d + "/a", d + "/b"]], "paths inside each other")
    os.symlink(d + "/a", T + "/way"); ok(w(T + "/way", d + "/a") == [], "one folder by two names"); ok(w(T + "/way", d) == [[d + "/a", d + "/b"]], "a path through a link")
    put(d + "/c/s/0"); put(d + "/c/s/1"); put(d + "/c/s/2", b"y" * 5000); ok(w(d) == [[d + "/a", d + "/b"]], "other content of the same size"); shutil.rmtree(d + "/c")
    big = os.urandom(9 << 20); put(d + "/a/s/big", big); put(d + "/b/s/big", big[:-1] + bytes([big[-1] ^ 1])); ok(w(d) == [], "a large file with another last byte"); put(d + "/b/s/big", big); ok(len(w(d)) == 1, "a large file")
    s = socket.socket(socket.AF_UNIX); os.chdir(d + "/a"); s.bind("sock"); os.chdir(T); ok(w(d) == [[d + "/a/s", d + "/b/s"]], "a folder with a socket"); os.unlink(d + "/a/sock"); s.close()
    if os.getuid():
        os.chmod(d + "/b/s/1", 0); p = run("--json", d); j = json.loads(p.stdout); ok(p.returncode == 0 and j["groups"] == [] and j["unread"] == 1 and b"b/s/1" in p.stderr, "an unreadable file"); os.chmod(d + "/b/s/1", 0o644)
        for q in "ab": os.makedirs(f"{d}/{q}/no", exist_ok=True); os.chmod(f"{d}/{q}/no", 0)
        ok(w(d) == [[d + "/a/s", d + "/b/s"]], "unreadable folders"); [os.chmod(f"{d}/{q}/no", 0o755) for q in "ab"]
    ok(js("--cache", d) == js("--cache", d) == js(d), "with the cache"); ok(js("-t1", d) == js("-t", "16", d), "threads")
    p = run("--top", "1", d); ok(p.returncode == 0 and b"2 equal folders with 4 files each" in p.stdout and b"Nothing was changed" in p.stdout, f"text: {p.stdout}")
    for a in (["/nope"], [], ["--apply", d], ["--top"], [d + "/a/s/1"]): p = run("--json", *a); ok(p.returncode == 2 and "error" in json.loads(p.stdout), f"no JSON error for {a}")
    for what, one, two in (("a link to elsewhere", lambda q: os.symlink("x", q + "/l"), lambda q: os.symlink("y", q + "/l")), ("a link and a file", lambda q: os.symlink("x", q + "/l"), lambda q: put(q + "/l", b"x")), ("another name", lambda q: put(q + "/l1"), lambda q: put(q + "/l2")), ("an empty folder more", lambda q: None, lambda q: os.mkdir(q + "/l")), ("a folder and a file", lambda q: os.mkdir(q + "/l"), lambda q: put(q + "/l", b"")), ("a name moved into another", lambda q: (put(q + "/ab", b""), put(q + "/c", b"")), lambda q: (put(q + "/a", b""), put(q + "/bc", b"")))):
        m = T + "/m"; put(m + "/1/x"); put(m + "/2/x"); ok(len(w(m)) == 1, "equal before"); one(m + "/1"); two(m + "/2"); ok(w(m) == [], f"called equal: {what}"); shutil.rmtree(m)
    m = T + "/m"; [put(f"{m}/{q}/{v}/k/x", v.encode() * 999) for q in "ab" for v in ("node_modules", "v/site-packages")]; put(m + "/a/own", b"1"); put(m + "/b/own", b"2"); ok(sorted(w(m)) == [[f"{m}/{q}/{v}" for q in "ab"] for v in ("node_modules", "v")], "parts of packages"); shutil.rmtree(m)
    e = T + "/e"; os.mkdir(e); ok(run(e).stdout.startswith(b"No folders"), "an empty folder"); put(e + "/a/x"); os.mkdir(e + "/b"); os.link(e + "/a/x", e + "/b/x"); j = js(e); ok(j["groups"] == [] and j["already_shared_groups"] == 1, "hard links")
    ok(seen["groups"] > 100 and seen["linked"] > 50 or len(sys.argv) > 2, f"too little was tested: {dict(seen)}"); print(f"{fails} failures, {dict(seen)}")
finally: sp.run(["chmod", "-R", "u+rwX", T]); shutil.rmtree(T)
sys.exit(bool(fails))
