"""Random folders, ignore files and options: bclones and fclones must find the same groups, and
`fclones remove` must want to delete the same files. usage: fuzz.py BCLONES FCLONES [SECONDS] [SEED]"""
import json, os, random, re, shutil, subprocess as sp, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from system import MAC, folder
B, F = map(os.path.abspath, sys.argv[1:3]); secs = float(sys.argv[3]) if len(sys.argv) > 3 else 40; seed = int(sys.argv[4]) if len(sys.argv) > 4 else random.randrange(10**6)
T = folder("bfuzz-"); os.environ["PATH"] = os.path.dirname(F) + ":" + os.environ["PATH"]
os.environ.update(HOME=T, XDG_CONFIG_HOME=T + "/cfg", XDG_CACHE_HOME=T + "/cache")
NAMES = ["a", "b", "ab", "keep", "a.log", "b.log", "x y", "ü.log", ".h", "A", "node_modules", "build", "a[1]", "(a)", "-d", "a.b.c", "keep.log", "#x", "!y"]
def glob(r):
    atom = lambda: r.choice(["a", "b", "ab", "keep", "*", "?", "**", ".log", "*.log", "[ab]", "[!a]", "{a,b}", "@(a|b)", "+(a)", "?(a)b", "*(a|b)", "build", ".", "x y", "ü", "A", "\\*"])
    s = "".join(atom() for _ in range(r.choice([1, 1, 2])))
    for _ in range(r.choice([0, 0, 1, 2])): s += "/" + atom()
    return r.choice(["", "", "", "**/", "./", "/"]) + s + r.choice(["", "", "", "/", "/**", "/*"])
def easy(r):
    """A pattern for paths that bclones reads itself."""
    atom = lambda: r.choice(["a", "b", "ab", "keep", "*", "?", "**", ".log", "*.log", "{a,b}", "{a,keep,}", "build", ".", "x y", "ü", "A", "\\*", "?b", "a.b.c", "-d", "#x", "*o*", "\\(a\\)", "a\\[1\\]", "node_*"])
    return r.choice(["", "", "**/", "**/", "./", "/", os.path.dirname(T) + "/**/", re.sub("[^/]+", "*", T).replace("*", T.split("/")[1], 1) + "/*/"]) + "/".join("".join(atom() for _ in range(r.choice([1, 1, 1, 2]))) for _ in range(r.choice([1, 1, 2, 3]))) + r.choice(["", "", "", "/", "/**", "/*", "*", "**"])
def ignore(r):
    atom = lambda: r.choice(["a", "b", "ab", "keep", "*.log", "a.log", "build", "a*", "?", "[ab]", ".h", "*", "**", "x y", "node_modules", "keep.log", "\\#x", "\\!y", "A", "a.b.c", "a[1]"])
    lines = []
    for _ in range(r.randint(1, 4)):
        s = atom()
        for _ in range(r.choice([0, 0, 1])): s += "/" + atom()
        lines.append(r.choice(["", "", "", "!", "/", "**/", "!/"]) + s + r.choice(["", "", "/", "/**", "/*", " ", "\r"]))
    return ("\n".join(lines + r.choice([[], ["# note"], [""]])) + r.choice(["", "\n"])).encode()
def tree(r, d, depth=0):
    os.makedirs(d, exist_ok=True)
    for n in r.sample(NAMES, r.randint(2, 7)):
        p = d + "/" + n
        if MAC and os.path.lexists(p): continue  # "a" and "A" are one name there.
        if depth < 3 and r.random() < .45: tree(r, p, depth + 1)
        else:
            with open(p, "wb") as f: f.write(r.choice([b"one", b"two", b"x" * 5000, b"x" * 5000, b"y" * 20000, b""]))
    if r.random() < .3: open(d + r.choice(["/.gitignore", "/.gitignore", "/.fdignore", "/.ignore"]), "wb").write(ignore(r))
    if r.random() < .1: os.makedirs(d + "/.git", exist_ok=True)
    if r.random() < .15: os.symlink(r.choice(["a", ".", "b"]), d + "/ln")
    fs = [e.path for e in os.scandir(d) if e.is_file(follow_symlinks=False) and e.name[0] != "."]
    if fs and r.random() < .3: os.link(r.choice(fs), d + "/hl")
def options(r):
    o = []
    for f, p in ((["-."], .4), (["-A"], .3), (["-H"], .2), (["-1"], .1), (["-i"], .1), (["-L"], .05), (["-S"], .05)):
        if r.random() < p: o += f
    for n, p in (("--name", .3), ("--exclude", .35), ("--exclude", .1), ("--path", .2)):
        if r.random() < p: o += [n, r.choice(["a*", "*.log", "?", "*", "a.log", "*a*", "??", "?.log", "??.log", "*?.log", "???"]) if n == "--name" and r.random() < .6 else easy(r) if r.random() < .8 else glob(r)]
    for n, vs, p in (("-d", "0123", .15), ("-s", ["0", "1", "4", "5kB", "4.9KiB"], .2), ("--max", ["3", "5000", "20KB"], .1), ("-n", "012", .1), ("--rf-under", "123", .07), ("--unique", None, .05)):
        if r.random() < p and not (n in ("--rf-under", "--unique") and {"-n", "--rf-under"} & set(o)): o += [n] + ([r.choice(vs)] if vs else [])
    return o
def settings(r, h):
    """A home folder with global git ignore settings, as odd as people make them."""
    c = h + "/.config"; os.makedirs(c + "/git"); env = {**os.environ, "HOME": h}; env.pop("XDG_CONFIG_HOME")
    for n in ("one", "two"): open(f"{h}/{n}", "w").write(r.choice(["*.log\n", "keep\n", "a\n", "b*\n!b\n", "*.b.c\n"]))
    def config():
        val = r.choice(["~/one", "~/two", h + "/one", '"~/one"', "~/one # note", "~/one ", "~/none", "", "\n\t~/two", "~/one\r"])
        line = r.choice(["", "\t", "  "]) + r.choice(["excludesFile", "excludesfile", "EXCLUDESFILE", "xexcludesfile", "excludesfiles", "#excludesfile", ";excludesFile", "[core] excludesfile"]) + r.choice(["=", " = ", "  =  "]) + val
        return r.choice(["", "\ufeff"]) + "\n".join(r.sample([r.choice(["[core]", "[user]", "[core] # x"]), line, "name = me", r.choice(["", line, "\texcludesfile = ~/two"])], 4)) + r.choice(["", "\n"])
    if r.random() < .5: open(h + "/.gitconfig", "w", newline="").write(config())
    if r.random() < .5: open(c + "/git/config", "w", newline="").write(config())
    if r.random() < .5: open(c + "/git/ignore", "w").write("a.log\n")
    if r.random() < .1: env.pop("HOME")
    elif r.random() < .1: env["XDG_CONFIG_HOME"] = r.choice(["", h, "relative"])
    return env

def run(exe, a, d):
    p = sp.run([exe, "group", "-f", "json", *a[0]], cwd=d, capture_output=True, env=a[1], input=a[2])
    if p.returncode: return p.returncode, None
    return 0, sorted((g["file_len"], g["files"]) for g in json.loads(p.stdout)["groups"])
def doomed(exe, a, d):
    p = sp.run([F, "remove", "--dry-run"], input=sp.run([exe, "group", *a[0]], cwd=d, capture_output=True, env=a[1], input=a[2]).stdout, cwd=d, capture_output=True); return p.returncode, sorted(p.stdout.splitlines())
def one(k):
    r = random.Random(seed * 1000003 + k); d = f"{T}/{k}"; tree(r, d); out = []; n = 0; env = settings(r, d + "-home") if r.random() < .5 else None
    for _ in range(6):
        a = options(r); tops = [e for e in sorted(os.listdir(d)) if e[0] != "-"]; a += ["--"] + ([r.choice(tops) for _ in range(r.randint(1, 3))] if tops and r.random() < .3 else ["."]); n += 1; feed = b""
        dirs = [e for e in tops if os.path.isdir(f"{d}/{e}")]
        if len(dirs) > 1 and r.random() < .25:
            way = lambda e: r.choice([e, e, e, "./" + e, e + "/", f"{dirs[0]}/../{e}", f"{d}/{e}", f"{d}/./{e}"])
            a = a[:a.index("--")] + ["-I", "--"] + [way(e) for e in r.sample(dirs, r.randint(2, min(3, len(dirs))))]
        if r.random() < .1:
            feed = r.choice(["\n", "\r\n"]).join(r.choice(tops or ["."]) for _ in range(r.randint(1, 3))).encode() + r.choice([b"", b"\n", b"\r"]); a = a[:a.index("--")] + ["--stdin"] + (["--", r.choice(tops)] if tops and r.random() < .4 else [])
        a = (a, env, feed)
        x, y = run(B, a, d), run(F, a, d); bad = x != y; stat["ok" if x[0] == 0 else "refused"] += 1; stat["with groups"] += bool(x[1]); own = r.random() < .3 and run(B, (a[0], {**(env or os.environ), "PATH": "/none"}, feed), d); stat["sampled"] += bool(own); stat["handed over"] += bool(own) and own[0] == 2; pat = {"--exclude", "--path"} & set(a[0]); stat["own patterns with groups"] += bool(own and own[0] == 0 and pat and own[1]); stat["isolate"] += "-I" in a[0]; stat["stdin"] += "--stdin" in a[0]; stat["git settings matter"] += bool(env) and "-A" not in a[0] and r.random() < .3 and run(B, (a[0], None, feed), d) != x; stat["ignore rules matter"] += "-A" not in a[0] and x[0] == 0 and r.random() < .2 and run(B, (["-A", *a[0]], env, feed), d) != x
        if not bad and x[1] and not {"--unique", "--rf-under"} & set(a[0]): bad = doomed(B, a, d) != doomed(F, a, d)
        if bad: out.append(f"tree {k} {a[0]} {feed}: exit {x[0]} vs {y[0]}, only bclones {[g for g in x[1] or [] if g not in (y[1] or [])][:2]}, only fclones {[g for g in y[1] or [] if g not in (x[1] or [])][:2]}")
    if out and os.environ.get("KEEP"): shutil.copytree(d, f"{os.environ['KEEP']}/{k}", symlinks=True)
    shutil.rmtree(d); shutil.rmtree(d + "-home", ignore_errors=True); return n, out
stat = __import__("collections").Counter(); end = time.time() + secs; total = 0; bad = []; k = 0
try:
    os.makedirs(T + "/cfg/git"); open(T + "/cfg/git/ignore", "w").write("*.b.c\n")
    with ThreadPoolExecutor(6) as ex:
        while time.time() < end and len(bad) < 40:
            for n, o in ex.map(one, range(k, k + 30)): total += n; bad += o
            k += 30
finally: shutil.rmtree(T, ignore_errors=True)
for b in bad[:int(os.environ.get("SHOW", "8"))]: print(b[:700])
ok = stat["own patterns with groups"] > total / 200 and stat["with groups"] > total / 5 and stat["ignore rules matter"] > total / 200
if not ok: print("this test compared too little to mean anything")
print(f"seed {seed}: {total} random cases, {len(bad)} differ", dict(stat)); sys.exit(bool(bad) or not ok)
