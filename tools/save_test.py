"""Tries to make save and undo lose, change or misreport something, in folders of its own.
usage: save_test.py BCLONES. Needs cc, git and strace."""
import glob, hashlib, json, os, random, resource, shutil, signal, stat, subprocess as sp, sys, tempfile, threading, time
from system import MAC, ODD, build, copy as copied, dated, folder, full as no_room, hit, load
B = os.path.abspath(sys.argv[1]); here = os.path.dirname(os.path.abspath(__file__)); T = folder("bsave-"); r = random.Random(int(os.environ.get("SEED", "1"))); fails = total = count = 0
build(T, "worst_moment", "intruder", *["inject"] * MAC)
SAME = b"same" * 999
def ok(c, what):
    global fails, total
    total += 1
    if not c: fails += 1; print("FAILED:", what)
def new():
    global count
    count += 1; os.makedirs(f"{T}/{count}"); return f"{T}/{count}"
def env(d, e={}): return {**os.environ, "HOME": d + "-h", "XDG_CACHE_HOME": d + "-c", "XDG_STATE_HOME": d + "-s", **e}
def run(d, *a, pre=(), **e): return sp.run([*pre, B, *a], env=env(d, e), capture_output=True, text=True, errors="surrogateescape", cwd=T, timeout=300 if MAC else 90)
def js(p):
    try: return json.loads(p.stdout)
    except ValueError: return {}
def put(p, data=SAME, t=None, mode=0o644):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data); os.chmod(p, mode); os.utime(p, ns=(t or int(1.6e18) + r.randrange(10**15),) * 2); return p
def pair(d, k="k/x", data=SAME, ps="ab"): return [put(f"{d}/{q}/node_modules/{k}", data) for q in ps]
def shared(x, y): return os.stat(x).st_ino == os.stat(y).st_ino
def logs(d): return sorted(glob.glob(d + "-s/bclones/undo-*"))
def temps(d): return [p for p in glob.glob(d + "/**", recursive=True, include_hidden=True) if ".bclones-tmp" in p]
def snap(d, times=False, links=False):
    out = {}; first = {}
    for p in sorted(f"{b}/{n}" for b, _, fs in os.walk(d) for n in fs):
            s = os.lstat(p)
            if stat.S_ISREG(s.st_mode): out[p] = (s.st_mode, s.st_uid, s.st_gid, hashlib.sha1(open(p, "rb").read()).hexdigest()) + ((s.st_mtime_ns,) if times else ()) + ((first.setdefault(s.st_ino, p),) if links else ())
            else: out[p] = (s.st_mode, os.readlink(p) if stat.S_ISLNK(s.st_mode) else "")
    return out
def used(d): return sum({s.st_ino: s.st_blocks * 512 for b, _, fs in os.walk(d) for f in fs for s in [os.lstat(f"{b}/{f}")]}.values())
def tree(d, projects=5, packages=20, seed=3):
    x = random.Random(seed); pk = [[(f"lib/{k}/f{i}.js", x.randbytes(x.choice([30, 900, 5000, 20000, 90000])), x.choice([0o644, 0o755])) for i in range(5)] for k in range(packages)]
    for j in range(projects):
        for k, fs in enumerate(pk):
            for n, data, mode in fs: put(f"{d}/p{j}/node_modules/pkg{k}/{n}", data, mode=mode)
            if k % 4 == 0: os.link(f"{d}/p{j}/node_modules/pkg{k}/{fs[0][0]}", f"{d}/p{j}/node_modules/pkg{k}/again")
def rules():
    d = new(); tree(d); n = "node_modules"; pair(d, "m/a"); os.chmod(f"{d}/b/{n}/m/a", 0o600); pair(d, ".cache/c"); pair(d, ".package-lock.json"); pair(d, ".pnpm/q@1/node_modules/q/i.js"); pair(d, ".bun/q@1/i.js"); pair(d, "odd/new\nline ' ü"); pair(d, "odd/" + ODD); put(d + "/a/src/i.js"); put(d + "/b/src/i.js"); os.symlink("k", f"{d}/a/{n}/sym")
    full, disk = snap(d, True, True), used(d); p = run(d, "save", d); ok(p.returncode == 0 and "Nothing has changed" in p.stdout and len(p.stdout) < 1500, "preview"); ok(snap(d, True, True) == full and not os.path.exists(d + "-s"), "the preview changed something"); pj = js(run(d, "save", "--json", d))
    a = js(run(d, "save", "--apply", "--json", d)); ok(snap(d) == {k: v[:4] for k, v in full.items()}, "apply changed bytes, mode or owner"); ok(disk - used(d) == a["freed_bytes"] > 0, f"freed {a.get('freed_bytes')}, the disk says {disk - used(d)}"); ok(pj["freeable_bytes"] >= a["freed_bytes"], "the preview promised less")
    g = lambda k: shared(f"{d}/a/{n}/{k}", f"{d}/b/{n}/{k}"); ok(all(map(g, (".pnpm/q@1/node_modules/q/i.js", ".bun/q@1/i.js", "odd/new\nline ' ü", "odd/" + ODD))), "not shared"); ok(not any(map(g, ("m/a", ".cache/c", ".package-lock.json", "../src/i.js"))), "shared, but shouldn't be"); ok(not temps(d), "temporary files"); ok(js(run(d, "save", "--json", d))["freeable_bytes"] == 0, "a second save finds more")
    u = js(run(d, "undo", "--json")); ok(u.get("complete") is True and u["restored"] == a["files"], f"undo: {u}"); ok(snap(d, True, True) == full, "undo didn't bring back contents, times, owners and links as they were"); ok(used(d) == disk, f"undo needs {used(d)}, before it was {disk}"); ok(not logs(d), "a log is left")
def stores():
    d = new(); s = put(d + "-store/x"); a = f"{d}/a/node_modules/.pnpm/k@1/x"; os.makedirs(os.path.dirname(a)); os.link(s, a); x, y = put(f"{d}/b/node_modules/k/x"), put(f"{d}/c/node_modules/k/x"); run(d, "save", "--apply", d); ok(os.stat(s).st_nlink == 2 and shared(x, y), "a store file got new links")
def left_alone():
    def mono(name, setup, arg=lambda d: [d]):
        d = new(); put(f"{d}/r/package.json", b"{}"); setup(d + "/r"); x, y = put(f"{d}/r/packages/a/node_modules/k/x"), put(f"{d}/r/packages/b/node_modules/k/x"); u, v = pair(d + "/other"); j = js(run(d, "save", "--apply", "--json", *arg(d))); ok(not shared(x, y), f"shared: {name}"); ok(j.get("left_alone_count", 0) > 0, f"not said: {name}"); return shared(u, v)
    P = lambda f, t=b"p": (lambda q: put(f"{q}/{f}", t))
    ok(mono("patches in a monorepo", P("patches/k.patch")), "the project next door wasn't shared"); mono(".yarn/patches", P(".yarn/patches/k.patch")); mono("patch-package", P("package.json", b'{"scripts":{"postinstall":"patch-package"}}')); mono("patchedDependencies", P("pnpm-workspace.yaml", b"patchedDependencies:\n  k: f\n"))
    mono("node_modules named directly", P("patches/k"), lambda d: [d + "/r/packages/a/node_modules", d + "/r/packages/b/node_modules"]); mono("a folder inside", P("patches/k"), lambda d: [d + "/r/packages"])
    G = lambda q, *a: sp.run(["git", "-C", q, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, env={**os.environ, "HOME": T})
    for v in "234":
        def tracked(q): G(q, "init"); put(q + "/node.txt"); put(q + "/packages/c/node_modules/src.js", b"source"); G(q, "add", "-Af", "node.txt", "packages/c"); G(q, "update-index", "--index-version", v)
        mono(f"node_modules in git, index {v}", tracked)
    def worktree(q): os.makedirs(q + "-main"); G(q + "-main", "init"); put(q + "-main/node_modules/src.js", b"source"); G(q + "-main", "add", "-Af"); G(q + "-main", "commit", "-m", "x"); shutil.move(q + "/package.json", T + "/pj"); os.rmdir(q); G(q + "-main", "worktree", "add", q); shutil.move(T + "/pj", q + "/package.json"); shutil.rmtree(q + "-main/node_modules")
    mono("a worktree", worktree)
    d = new(); G(d, "init"); put(d + "/.gitignore", b"node_modules\n"); G(d, "add", "-A"); x, y = pair(d); run(d, "save", "--apply", d); ok(shared(x, y), "an ordinary repository was left alone")
def python():
    SP = "lib/python3.12/site-packages"
    def two(envs=(".venv", ".venv"), cfg=True):
        d = new(); fs = [put(f"{d}/{p}/{v}/{SP}/k/x.py") for p, v in zip("ab", envs)]
        for p, v in zip("ab", envs):
            if cfg: put(f"{d}/{p}/{v}/pyvenv.cfg", b"home = /usr/bin")
        return d, *fs
    d, x, y = two(); lists = [[put(f"{d}/{p}/.venv/{SP}/{n}") for p in "ab"] for n in ("a.pth", "b.egg-link", ".lock", "k/.cache/z")]; before = snap(d, True, True); w, j = js(run(d, "waste", "--json", d)), js(run(d, "save", "--json", d)); ok({p["path"] for p in w["projects"]} <= {d + "/a", d + "/b"} and j["files"] == 1, f"python: {w} {j}")
    run(d, "save", "--apply", d); ok(shared(x, y) and not any(shared(*l) for l in lists), "python: the wrong files are shared"); ok(js(run(d, "undo", "--json")).get("complete") is True and snap(d, True, True) == before, "python: undo")
    d, x, y = two(("env", "my-env")); ok(js(run(d, "waste", "--json", d))["projects"][0]["path"] in (d + "/a", d + "/b/my-env"), "python: names of environments"); run(d, "save", "--apply", f"{d}/a/env/{SP}", f"{d}/b/my-env/{SP}/k"); ok(shared(x, y), "python: folders that were named directly")
    d, x, y = two(cfg=False); w = js(run(d, "waste", "--json", d)); run(d, "save", "--apply", d); run(d, "save", "--apply", *(f"{d}/{p}/.venv/{SP}" for p in "ab")); ok(not shared(x, y) and w["files"] == 0, "python: the packages of a whole Python were shared")
    d, x, y = two(); u, v = put(f"{d}/a/.venv/{SP}/js/node_modules/k/i"), put(f"{d}/b/node_modules/k/i"); run(d, "save", "--apply", d); ok(shared(x, u) and shared(x, v) and shared(x, y), "python: node_modules beside and inside")
    d, x, y = two(); u, v = pair(d); G = lambda *a: sp.run(["git", "-C", d + "/a", *a], check=True, capture_output=True, env={**os.environ, "HOME": T}); G("init"); G("add", "-Af", ".venv"); j = js(run(d, "save", "--apply", "--json", d)); ok(not shared(x, y) and j["left_alone_count"] >= 1, "python: an environment in git")
    d, x, y = two(); run(d, "save", "--apply", d); os.rename(d + "/a", d + "/a2"); os.rename(d + "/b", d + "/b2"); p = run(d, "undo"); ok(p.returncode == 1 and logs(d), "python: moved projects count as done"); os.rename(d + "/a2", d + "/a"); os.rename(d + "/b2", d + "/b"); ok(run(d, "undo").returncode == 0 and not shared(x, y), "python: undo after moving back")
def python_audited():
    """Findings of the audit of Python environments."""
    SP = "lib/python3.13/site-packages"; both = lambda d, k, at="{p}/.venv", ps="ab", cfg=True, data=SAME: [cfg and put(f"{d}/{at.format(p=p)}/pyvenv.cfg", b"home") and None or put(f"{d}/{at.format(p=p)}/{SP}/{k}", data) for p in ps]
    save = lambda d, *a: js(run(d, "save", "--apply", "--json", *(a or [d]))); G = lambda q, *a: sp.run(["git", "-C", q, *a], check=True, capture_output=True, env={**os.environ, "HOME": T})
    d = new(); w = [both(d, k) for k in ("_virtualenv.py", "sitecustomize.py", "usercustomize.py")]; x, y = both(d, "k/a.py"); save(d); ok(shared(x, y) and not any(shared(*f) for f in w), "files that tools write in place")
    # A folder that is only called site-packages, above the projects.
    d = new(); fs = both(d, "k/a.py", "site-packages/{p}/.venv", "abc"); w = js(run(d, "waste", "--json", d)); ok({p["path"] for p in w["projects"]} <= {f"{d}/site-packages/{p}" for p in "abc"}, f"names of projects: {w['projects']}"); j = js(run(d, "save", "--json", *(f"{d}/site-packages/{p}/.venv/{SP}" for p in "ab"))); ok(j["files"] == 1 and j["left_alone"] == [], f"a real environment counts as a cache: {j}")
    save(d); os.unlink(max(fs, key=lambda f: f == fs[0])); [os.rename(f"{d}/site-packages/{p}", f"{d}/site-packages/{p}2") for p in "bc"]; u = run(d, "undo", "--json"); ok(u.returncode == 1 and logs(d), f"moved projects count as done: {u.stdout}")
    for what, at, arg in (("named directly", "site-packages/{p}/venv", "site-packages/a/venv/" + SP), ("inside a project", "site-packages/{p}/sub/venv", "site-packages/a/sub")):
        d = new(); x, y = both(d, "k/a.py", at); G(d + "/site-packages/a", "init"); G(d + "/site-packages/a", "add", "-Af"); save(d, f"{d}/{arg}", d + "/site-packages/b"); ok(not shared(x, y), f"files in git, {what}")
    d = new(); x, y = both(d, "k/a.py", "site-packages/{p}/.next/standalone/venv"); save(d, *(f"{d}/site-packages/{p}/.next/standalone" for p in "ab")); ok(not shared(x, y), "a build output")
    for cfg in ("file", "folder"):
        d = new(); fs = [put(f"{d}/{p}/tests/fixtures/site-packages/s.py") for p in "ab"]; [put(f"{d}/{p}/pyvenv.cfg", b"home") if cfg == "file" else os.makedirs(f"{d}/{p}/pyvenv.cfg") for p in "ab"]; save(d); ok(not shared(*fs), "source code in a folder called site-packages")
        d = new(); fs = [put(f"{d}/{p}/{SP}/s.py") for p in "ab"]; [os.makedirs(f"{d}/{p}/pyvenv.cfg") for p in "ab"]; save(d); ok(not shared(*fs), "a pyvenv.cfg that is a folder")
    d = new(); x, y = both(d, "repo/sub/m.py"); G(os.path.dirname(os.path.dirname(x)), "init"); save(d, os.path.dirname(x), os.path.dirname(y)); ok(not shared(x, y), "a repository in packages, named further in")
    d = new(); x, _ = both(d, "js/node_modules/k/i.js"); y = put(d + "/c/node_modules/k/i.js"); put(x.split("/node_modules")[0] + "/package.json", b'{"scripts":{"postinstall":"patch-package"}}'); j = save(d); ok(os.stat(x).st_nlink == 1 and any(l["why"] == "patches packages" for l in j["left_alone"]), f"patched packages inside Python's: {j}")
    d = new(); x, y = both(d, "k/a.py"); [os.chmod(os.path.dirname(x), 0o555)]; save(d); ok(not shared(x, y), "a read-only environment was shared"); os.chmod(os.path.dirname(x), 0o755)
    d = new(); os.makedirs(d + "/a/.git/objects"); open(d + "/a/.git/index", "wb").write(b"DIRC" + bytes([0, 0, 0, 4, 0, 0, 0, 1]) + bytes(60) + bytes([0x40, 0, 0, 0])); both(d, "k/a.py"); p = run(d, "save", "--json", d); ok(p.returncode == 0, f"a damaged index: exit {p.returncode} {p.stderr}")
    d = new(); fs = [put(f"{d}/.cache/x/{p}/node_modules/k/i") for p in "ab"]; j = save(d, d + "/.cache/x"); ok(not shared(*fs) and j["left_alone_count"] > 0, "a store that was named directly"); x, y = both(d, "k/a.py", ".cache/pypoetry/virtualenvs/{p}"); save(d, d + "/.cache/pypoetry/virtualenvs"); ok(shared(x, y), "the environments of Poetry")
    d = new(); x, y = both(d, "k/a.py"); S = f"{d}/b/.venv/{SP}"; os.symlink(f"{d}/a/.venv/{SP}/k", S + "/other"); put(f"{d}/py/{SP}/pip/x"); os.symlink(f"{d}/py/{SP}/pip", S + "/whole"); os.symlink("lib", d + "/a/.venv/lib64"); os.symlink("../../../lib64/python3.13/site-packages/k", f"{d}/a/.venv/{SP}/self"); os.makedirs(d + "/c/.venv/lib/python3.13"); put(d + "/c/.venv/pyvenv.cfg", b""); os.symlink(f"{d}/a/.venv/{SP}", f"{d}/c/.venv/{SP}"); j = js(run(d, "waste", "--json", d)); ok(j["used_by_others"] == [{"path": d + "/a", "by": d + "/b"}, {"path": d + "/a", "by": d + "/c"}], f"links between environments: {j['used_by_others']}")
    d = new(); both(d, "k/a.pth"); both(d, "k/a.py"); w, j = js(run(d, "waste", "--json", d)), js(run(d, "save", "--json", d)); ok(w["wasted_bytes"] == j["freeable_bytes"] + sum(j["copies_that_stay"].values()), f"waste and save disagree: {w} {j}"); put(d + "/a/pyproject.toml", b""); ok("hint" in js(run(d, "save", "--json", d + "/a")), "no hint for one Python project")
    d = new(); x, y = pair(d); os.chmod(y, 0o600); ok("has to stay" in run(d, "save", "--apply", d).stdout, "apply doesn't say what stays")
def python_again():
    """Findings of the second audit of Python environments."""
    SP = "lib/python3.13/site-packages"; save = lambda d, *a: js(run(d, "save", "--apply", "--json", *(a or [d]))); G = lambda q, *a: sp.run(["git", "-C", q, *a], check=True, capture_output=True, env={**os.environ, "HOME": T, "GIT_CONFIG_NOSYSTEM": "1"})
    def env(p, k="k/x.py", by=None, data=SAME): put(p + "/pyvenv.cfg", b"home"); by and put(f"{p}/{SP}/k-1.dist-info/INSTALLER", by); return put(f"{p}/{SP}/{k}", data)
    why = lambda j: {l["why"] for l in j["left_alone"]}
    # 1. Who installed it.
    for by, fine in ((b"pip\n", True), (b"uv", True), (b"pdm", True), (b"Poetry 2.5.3", False), (b"installer", False)):
        d = new(); x, y = env(d + "/a/.venv", by=by), env(d + "/b/.venv", by=by); j = save(d); ok(shared(x, y) == fine and why(j) == (set() if fine else {"written in place"}), f"installed by {by}: {j}")
        d = new(); x, y = env(d + "/a/.venv", by=by), env(d + "/b/.venv", by=by); save(d, os.path.dirname(x), d + "/b"); ok(shared(x, y) == fine, f"installed by {by}, named directly")
    # 2. Folders that were renamed and made anew, updates, and projects that were deleted.
    d = new(); fs = [env(f"{d}/{p}/.venv") for p in "ab"]; save(d); [os.rename(os.path.dirname(f), os.path.dirname(f) + ".orig") for f in fs]; p = run(d, "undo", "--json"); ok(js(p)["not_found"] == 1 and not logs(d) and glob.glob(d + "-s/bclones/kept-undo-*"), f"renamed inside: {p.stdout}")
    d = new(); fs = [env(f"{d}/{p}/.venv") for p in "abc"]; save(d); shutil.rmtree(d + "/b"); p = run(d, "undo", "--json"); ok(p.returncode == 0 and js(p)["complete"] and js(p)["moved"] == 0 and not logs(d) and not shared(fs[0], fs[2]), f"a deleted project: {p.stdout}")
    d = new(); fs = [env(f"{d}/{p}/.venv") for p in "ab"]; save(d); os.rename(d + "/b", d + "/b2"); p = run(d, "undo", "--json"); ok(p.returncode == 1 and js(p)["moved"] == 1 and logs(d), f"a renamed project: {p.stdout}"); os.rename(d + "/b2", d + "/b"); ok(run(d, "undo").returncode == 0 and not shared(*fs), "undo after renaming back")
    # 3. Patched packages further in.
    P = b'{"scripts":{"postinstall":"patch-package"}}'
    for at, arg in (("app/web", ""), ("app", ""), ("app/web", f"/a/.venv/{SP}/app/web/node_modules"), ("app", f"/a/.venv/{SP}/app/node_modules/k")):
        d = new(); env(d + "/a/.venv"); x = put(f"{d}/a/.venv/{SP}/{at}/node_modules/k/i.js", b"js" * 999); y = put(d + "/c/node_modules/k/i.js", b"js" * 999); put(f"{d}/a/.venv/{SP}/app/package.json", P); j = save(d, d + arg, d + "/c"); ok(not shared(x, y) and "patches packages" in why(j), f"patched in {at}, given {arg}: {j}")
    d = new(); x = env(d + "/node_modules/t/venv", "app/node_modules/k/i.js"); put(f"{d}/node_modules/t/venv/{SP}/app/package.json", P); y = put(d + "/c/node_modules/k/i.js"); save(d); ok(not shared(x, y), "patched in an environment in node_modules")
    # 4, 5. Caches with a tag, and whole Pythons.
    d = new(); x, y = env(d + "/a/.venv"), env(d + "/uv/archive/1"); put(d + "/uv/CACHEDIR.TAG", b"x"); put(d + "/a/.venv/CACHEDIR.TAG", b"x"); z = env(d + "/b/.venv"); save(d); ok(not shared(x, y) and shared(x, z), "a cache with a tag"); j = save(d, d + "/a", d + "/uv/archive"); ok(os.stat(y).st_nlink == 1 and "tool cache" in why(j), f"a cache with a tag, named further in: {j}")
    d = new(); fs = [put(f"{d}/{p}/{SP}/w/node_modules/npm/i.js") for p in ("v/3.13", "conda")]; save(d); save(d, *(os.path.dirname(f) for f in fs)); j = save(d, d + "/v/3.13", f"{d}/conda/{SP}/w"); ok(not shared(*fs) and why(j) == {"whole Python"}, f"packages of a whole Python: {j}")
    # 6. Who uses what.
    d = new(); env(d + "/main/.venv"); env(d + "/z/.venv"); os.mkdir(d + "/wt"); os.symlink("../main/.venv", d + "/wt/.venv"); u = js(run(d, "waste", "--json", d))["used_by_others"]; ok(u == [{"path": d + "/main", "by": d + "/wt"}], f"an environment that is a link: {u}")
    d = new(); x = env(d + "/env/.venv"); env(d + "/b/.venv", "own.py", data=b"1"); env(d + "/app/.venv"); os.symlink(os.path.dirname(x), f"{d}/b/.venv/{SP}/k"); w = js(run(d, "waste", "--json", d)); ok(w["used_by_others"] == [{"path": d + "/env", "by": d + "/b"}] and w["projects"][0]["path"] in (d + "/env", d + "/app"), f"a project called env: {w}")
    # 8. What git tracks.
    for what, f, tracked in (("a folder called site-packages", "tests/site-packages/x.py", False), ("a longer name", "docs/my-site-packages/x.md", False), ("a name in node_modules", "sub/node_modules/x.js", True), ("the environment", f".venv/{SP}/k/x.py", True)):
        for version in ("2", "4"):
            for form in ("sha1", "sha256"):
                d = new(); x, y = env(d + "/a/.venv"), env(d + "/b/.venv"); put(f"{d}/a/{f}"); [put(f"{d}/a/src/{'n' * k}.py", b"1") for k in range(1, 20)]; G(d + "/a", "init", "--object-format=" + form); G(d + "/a", "config", "core.untrackedCache", "true"); G(d + "/a", "add", "-f", f, "src"); G(d + "/a", "update-index", "--index-version", version); G(d + "/a", "status"); G(d + "/a", "status"); save(d); ok(shared(x, y) != tracked, f"git with {what}, index {version}, {form}")
    d = new(); x, y = env(d + "/a/.venv"), env(d + "/b/.venv"); [put(f"{d}/a/{p}/f", p.encode()) for p in ("src", "other/deep")]; G(d + "/a", "init"); G(d + "/a", "add", "-Af"); G(d + "/a", "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "x"); G(d + "/a", "sparse-checkout", "init", "--cone", "--sparse-index"); G(d + "/a", "sparse-checkout", "set", "src"); os.path.exists(x) or put(x); save(d); ok(not shared(x, y), "a sparse index")
    # 10.
    if os.getuid(): d = new(); x, y = env(d + "/a/.venv"), env(d + "/b/.venv"); [os.chmod(os.path.dirname(f), 0o575) for f in (x, y)]; p = run(d, "save", "--apply", "--json", d); ok(p.returncode == 0 and js(p)["files"] == 0, f"a folder that only its group can write: {p.stdout} {p.stderr}"); [os.chmod(os.path.dirname(f), 0o755) for f in (x, y)]
    d = new(); x = env(d + "/a/.venv"); y = env(d + "/a/.next/standalone/.venv"); j = js(run(d, "save", "--json", d, d + "/a", d + "/a/.next")); ok(len({l["path"] for l in j["left_alone"]}) == j["left_alone_count"], f"left alone twice: {j}")
def moments():
    for i in (0, 1):
        d = new(); p = pair(d); run(d, "save", "--apply", d, **load(T + "/worst_moment.so", MODE="keep", KEEP=p[i])); ok(open(p[1 - i], "rb").read() == SAME, "an edit of the kept file reached the other project")
    d = new(); pair(d); run(d, "save", "--apply", d, **load(T + "/worst_moment.so", MODE="gone")); ok(not temps(d), "a file was stranded")
    d = new(); x, y = pair(d); z = d + "/b/node_modules/k/again"; os.link(y, z); before = snap(d); j = js(run(d, "save", "--apply", "--json", d, **load(T + "/intruder.so", INTRUDER_LOG=d + "-i"))); n = sum(shared(x, q) for q in (y, z)); ok(j.get("files") in (n, n > 0) and (n == 0 or logs(d)), f"shared {n} names, says {j}, log {logs(d)}, {[(os.stat(q).st_ino, os.stat(q).st_nlink, open(q, 'rb').read()[:12]) for q in (x, y, z)]}, intruders {open(d + '-i').read() if os.path.exists(d + '-i') else None}"); run(d, "undo"); ok(not shared(x, y) and not shared(x, z), "undo after a save in part")
    for act in ("save", "undo"):
        d = new(); tree(d, 4, 25); before = snap(d); log = d + "-i"
        if act == "undo": run(d, "save", "--apply", d)
        run(d, *(["save", "--apply", d] if act == "save" else ["undo"]), **load(T + "/intruder.so", INTRUDER_LOG=log)); last = dict(reversed(l.rstrip("\n").split("\t")) for l in open(log)); now = snap(d); lost = [q for q, k in last.items() if open(q, "rb").read() != b"intruder " + k.encode()]
        ok(len(last) > 40 and not lost, f"{act}: {len(lost)} of {len(last)} new files lost"); ok(not [q for q in before if q not in last and now.get(q) != before[q]], f"{act}: other files changed"); ok(not temps(d), f"{act}: temporary files")
def gaps():
    """An edit in place that keeps size and date, right before the files change places, and a save that is killed between two names."""
    open(T + "/edit.py", "w").write("import os, sys\np = sys.argv[1]; s = os.stat(p); f = open(p, 'r+b'); f.write(b'Z' * len(open(p, 'rb').read())); f.close(); os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns))\n"); ds = []
    for old in (True, False):
        for side in (0, 1):
            for wait in ("", "& sleep .3"):
                for free in ({}, dict(NO_LEASE="1"))[:2 - MAC]: d = new(); ds.append((d, pair(d), old, side, wait, free))
        if old: time.sleep(3.2)
    for d, p, old, side, wait, free in ds:
        run(d, "save", "--apply", d, **load(T + "/worst_moment.so", MODE="run", **free, RUN=f"{sys.executable} '{T}/edit.py' '{p[side]}' {wait}")); time.sleep(.5); ok({open(q, "rb").read() for q in p} == {SAME, b"Z" * len(SAME)} and open(p[side], "rb").read() != SAME, f"an edit of file {side}, old {old}, {wait}, {free}"); ok(not temps(d), "an edit leaves temporary files")
    for n in (2, 3):
        for call in ("renameat2", "unlinkat,unlink"):
            for k in range(1, n + 1):
                for then in ("undo", "save", "edit"):
                    d = new(); x, y = pair(d); [os.link(x, f"{x}{i}") for i in range(4)]; [os.link(y, f"{y}{i}") for i in range(n - 1)]; full = snap(d, True, True); run(d, "save", "--apply", "-t1", d, **hit(T, call, "SIGKILL", k)); part = len({os.stat(q).st_ino for q in [y] + [f"{y}{i}" for i in range(n - 1)]}) > 1
                    if then == "save": run(d, "save", "--apply", d); run(d, "undo")
                    if then == "edit": old = [q for q in [y] + [f"{y}{i}" for i in range(n - 1)] if not shared(q, x)]; [open(q, "ab").write(b"MINE") for q in old[:1]]; run(d, "undo"); ok(not old or all(open(q, "rb").read() == SAME + b"MINE" for q in old) and not shared(old[0], x), f"an edit after a save killed at {call} {k}"); continue
                    for _ in range(3): run(d, "undo")
                    ok(snap(d, True, True) == full and not temps(d), f"save killed at {call} {k} of {n} names (in part: {part}), then {then}: not one file any more")
    # An audit of 0.5: undo of a save that was killed between two names, with something else in between.
    def part(more=lambda d: None): d = new(); x, y = pair(d); [os.link(x, f"{x}{i}") for i in range(9)]; os.link(y, y + "2"); [os.utime(q, ns=(10**18,) * 2) for q in (x, y)]; more(d); run(d, "save", "--apply", "-t1", d + "/a", d + "/b", **hit(T, "renameat2", "SIGKILL", 2)); s, o = (y, y + "2") if shared(x, y) else (y + "2", y); ok(shared(x, s) and not shared(x, o), "the save wasn't killed in between"); return d, x, s, o
    d, x, s, o = part(); [open(s, "ab").write(b"PATCH"), os.chmod(s, 0o755), os.setxattr(s, "user.t", b"1")]; run(d, "undo"); ok(open(s, "rb").read() == SAME + b"PATCH" and os.stat(s).st_mode & 0o777 == 0o755 and os.listxattr(s) == ["user.t"] and not shared(s, x), f"undo drops an edit of a name that shares: {open(s, 'rb').read()[-9:]} {oct(os.stat(s).st_mode)} {os.listxattr(s)} {shared(s, x)}")
    d, x, s, o = part(); os.chmod(s, 0o755); run(d, "undo"); ok(os.stat(s).st_mode & 0o777 == 0o755 and os.stat(o).st_mode & 0o777 == 0o644, "undo drops a chmod")
    d, x, s, o = part(); run(d, "undo", **load(T + "/worst_moment.so", AT="syncfs", RUN=f"printf NEW > '{s}'")); ok(open(s, "rb").read() in (b"NEW", SAME) and b"NEW" in [open(q, "rb").read() for q in (s, x)], "an edit during undo")
    d, x, s, o = part(lambda d: put(d + "/c/node_modules/k/z")); z = d + "/c/node_modules/k/z"; [os.link(z, f"{z}{i}") for i in range(12)]; os.utime(z, ns=(10**18,) * 2); run(d, "save", "--apply", d + "/b", d + "/c"); run(d, "undo", "--forget"); run(d, "undo"); ok(not (shared(s, z) and shared(o, z)), "undo links a file into another project")
    d = new(); x, y = pair(d); os.link(x, x + "2"); os.link(x, x + "3"); os.link(y, y + "2"); [os.utime(q, ns=(10**18,) * 2) for q in (x, y)]; run(d, "save", "--apply", d); os.unlink(y + "2"); put(y + "2", t=10**18); os.link(y + "2", d + "/mine"); run(d, "undo"); ok(not shared(y, d + "/mine"), "undo links to a new file that has the inode")
    # The kept file is edited after the comparison, and the computer stops right after the change of places.
    d = new(); x, y = pair(d); os.link(x, x + "2"); time.sleep(.05); run(d, "save", "--apply", "-t1", d, KILL="1", **load(T + "/worst_moment.so", MODE="run", NO_LEASE="1", RUN=f"{sys.executable} '{T}/edit.py' '{x}'")); run(d, "undo"); run(d, "undo"); ok(SAME in [open(q, "rb").read() for q in [x, y] + temps(d)], "the only copy of the old text is gone")
    d = new(); [pair(d, f"k/{i}", b"%d" % i * 9) for i in range(2000)]; p = sp.run([B, "save", "--apply", "--json", d], env=env(d), capture_output=True, text=True, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (24, 24))); ok(js(p).get("files") == 2000 and p.returncode == 0, f"24 open files: {p.stdout}")
def mac():
    """Clones of APFS, which share their space already."""
    if not MAC: return
    d = new(); x, y = pair(d); z = d + "/c/node_modules/k/x"; os.makedirs(os.path.dirname(z)); sp.run(["cp", "-c", x, z], check=True); time.sleep(1); n = os.stat(y).st_blocks * 512
    j = js(run(d, "save", "--json", d)); w = js(run(d, "waste", "--json", d)); ok(j["freeable_bytes"] == n and w["wasted_bytes"] <= 2 * n, f"clones: {j} {w}"); run(d, "save", "--apply", d); ok(not shared(x, z) and (shared(x, y) or shared(z, y)), "a clone was shared, or the copy wasn't"); run(d, "undo"); ok(not shared(x, y) and not shared(z, y), "undo beside a clone")
    j = js(run(d, "delete", "--json", d + "/c", "--keep", d + "/a")); ok(j["freeable_bytes"] == 0 and j["files"] == 1, f"deleting a clone: {j}")
def killed():
    calls = "linkat,link,renameat2,unlinkat,unlink,fsync,write,openat,rename"
    def small(d):
        for q in "abc":
            for i in range(3): put(f"{d}/{q}/node_modules/k/{i}", bytes([i]) * 5000)
            os.link(f"{d}/{q}/node_modules/k/0", f"{d}/{q}/node_modules/k/zero")
        return snap(d, True, True)
    done = 0; kills = {}
    for act in ("save", "undo"):
        for call in calls.split(","):
            for n in range(1, 60):
                d = new(); full = small(d); plain = {k: v[:4] for k, v in full.items()}
                if act == "undo": run(d, "save", "--apply", d)
                p = run(d, *(["save", "--apply", "-t", "1", d] if act == "save" else ["undo"]), **hit(T, f"{call}", f"SIGKILL", n))
                if p.returncode in (0, 1): shutil.rmtree(d); break
                done += 1; kills[call] = kills.get(call, 0) + 1; now = {k: v for k, v in snap(d).items() if ".bclones-tmp" not in k}; ok(now == plain, f"{act} killed at {call} {n}: files changed")
                what = r.choice(["undo", "save", "both"])
                if what != "undo": run(d, "save", "--apply", d); ok(not temps(d), f"{act} killed at {call} {n}: a new save leaves {temps(d)[:1]}")
                for _ in range(4):
                    u = run(d, "undo", "--json")
                    if u.returncode == 2: break
                ok(not temps(d), f"{act} killed at {call} {n}, then {what}: undo leaves {temps(d)[:1]}"); end = snap(d, links=True); ok({k: v[:4] for k, v in end.items()} == plain, f"{act} killed at {call} {n}, then {what}: files changed"); cross = [k for k, v in end.items() if v[4].split("/node_modules")[0] != k.split("/node_modules")[0]]; ok(not cross, f"{act} killed at {call} {n}, then {what}: {len(cross)} still shared"); [shutil.rmtree(d + e, ignore_errors=True) for e in ("", "-s", "-c")]
    ok(done > (40 if MAC else 60) and kills.get("renameat2", 0) > 5, f"only {kills} kills")
def interrupted():
    for k in range(10):
        d = new(); tree(d, 6, 60, k); before = snap(d); a = ["save", "--apply", d]
        if k % 2: run(d, *a); a = ["undo"]
        p = sp.Popen([B, *a], env=env(d), stdout=sp.PIPE, stderr=-3, text=True); time.sleep(.02 + .02 * k); p.send_signal(r.choice([signal.SIGINT, signal.SIGTERM])); out = p.communicate()[0]
        ok(p.returncode in (0, 1, -2, -15), f"Ctrl-C: exit {p.returncode}"); ok(not temps(d), f"Ctrl-C in {a[0]} leaves {len(temps(d))} temporary files"); ok(snap(d) == before, "Ctrl-C: files changed"); u = js(run(d, "undo", "--json")); ok(u.get("complete", True) is True and len({os.stat(f"{d}/p{j}/node_modules/pkg1/lib/1/f1.js").st_ino for j in range(6)}) == 6, f"undo after Ctrl-C: {u}"); shutil.rmtree(d)
def damaged():
    def fresh():
        d = new(); fs = [pair(d, f"k/{i}", bytes([i]) * 5000) for i in range(6)]; run(d, "save", "--apply", d); return d, fs, logs(d)[-1]
    d, fs, L = fresh(); size = os.path.getsize(L)
    for cut in [1, 10, 26, 27, 28, 40] + list(range(60, size, 37)) + [size - 1]:
        d, fs, L = fresh(); os.truncate(L, cut); p = run(d, "undo", "--json"); left = sum(shared(*f) for f in fs); j = js(p); ok(p.returncode == 1 and j.get("complete") is False, f"a log cut to {cut} of {size} bytes counts as complete, {left} of 6 still share"); ok(glob.glob(d + "-s/bclones/kept-*"), "a cut log is gone")
    for k in range(12):
        d, fs, L = fresh(); b = bytearray(open(L, "rb").read()); at = r.randrange(len(b)); b[at] ^= 1 << r.randrange(8); b = b if k % 2 else b[:at] + os.urandom(20) + b[at:]; open(L, "wb").write(b); p = run(d, "undo", "--json"); left = sum(shared(*f) for f in fs); ok(p.returncode == 1 or left == 0, f"a damaged log counts as complete, {left} still share"); ok(left <= 1 or at < 27, f"damage in one place cost {left} files")
def undo():
    d = new(); x, y = pair(d); run(d, "save", "--apply", d); os.rename(d + "/a", d + "/a2"); os.rename(d + "/b", d + "/b2"); p = run(d, "undo"); ok(p.returncode == 1 and logs(d) and "--forget" in p.stdout, "moved projects count as done"); os.rename(d + "/a2", d + "/a"); os.rename(d + "/b2", d + "/b"); ok(run(d, "undo").returncode == 0 and not shared(x, y), "undo after moving back")
    d = new(); x, y = pair(d); u, v = pair(d, "k/2", b"two" * 99); run(d, "save", "--apply", d); os.unlink(y); put(v, b"newer"); p = run(d, "undo"); ok(p.returncode == 0 and not logs(d) and open(v, "rb").read() == b"newer", f"an ordinary update makes undo fail: {p.stdout}")
    d = new(); x, y = pair(d); run(d, "save", "--apply", d); open(x, "ab").write(b"edit"); j = js(run(d, "undo", "--json")); ok(j["edited_while_shared"] == 1 and not shared(x, y) and open(y, "rb").read() == SAME + b"edit", "an edit while shared")
    # Two saves, where the second one moves files that the first one had joined.
    for first in ("undo", "forget"):
        d = new(); x, y = pair(d); z = put(d + "/c/node_modules/k/x"); os.link(z, d + "/c/node_modules/k/2"); os.link(z, d + "/c/node_modules/k/3"); full = snap(d, True, True); run(d, "save", "--apply", d + "/a", d + "/b"); run(d, "save", "--apply", d); ok(shared(x, z), "the second save"); p = run(d, "undo", *(["--forget"] if first == "forget" else [])); ok(p.returncode == 0, "undo of the second save"); ok(first == "forget" or (shared(x, y) and not shared(x, z)), "only the second save is undone"); run(d, "undo"); ok(not shared(x, y), f"the first save after {first} of the second"); ok(first == "forget" or snap(d, True, True) == full, "two saves and two undos")
    d = new(); x, y = pair(d); [os.setxattr(p, "user.label", b"same") for p in (x, y)]; run(d, "save", "--apply", d); ok(shared(x, y), "equal labels stopped it"); run(d, "undo"); ok(os.getxattr(x, "user.label") == os.getxattr(y, "user.label") == b"same" and not shared(x, y), "undo lost a label")
    d = new(); x, y = pair(d); os.setxattr(x, "user.label", b"one"); os.setxattr(y, "user.label", b"two"); p = run(d, "save", "--apply", d); ok(not shared(x, y) and "labels" in p.stdout, "different labels")
def power():
    """What is on the disk when, read from the calls. A power cut may come after any of them."""
    if MAC: return  # Needs strace.
    def calls(d, *a): log = d + "-t"; run(d, *a, pre=("strace", "-f", "-y", "-o", log, "-e", "trace=syncfs,fsync,renameat2,unlinkat,unlink,write,pwrite64,openat,rename")); return [l.split(None, 1)[1] for l in open(log, errors="replace")]
    d = new(); [pair(d, f"k/{i}", bytes([i]) * 9000) for i in range(5)]; c = calls(d, "save", "--apply", d); swap = [i for i, l in enumerate(c) if l.startswith("renameat2")]
    ok(len(swap) == 5 and any("syncfs" in l for l in c[:swap[0]]), "save: the files that stay aren't on the disk before others go"); logged = [i for i, l in enumerate(c) if l.startswith("fsync") and "undo-" in l]; ok(logged and any(logged[0] < i < swap[0] or i > swap[0] for i in logged) and [i for i in logged if i < swap[0]], "save: no log on the disk before the first swap")
    c = calls(d, "undo"); swap = [i for i, l in enumerate(c) if l.startswith("renameat2")]; wrote = [i for i, l in enumerate(c) if "write" in l[:8] and ".bclones-tmp" in l]; sync = [i for i, l in enumerate(c) if l.startswith("syncfs")]; gone = [i for i, l in enumerate(c) if l.startswith("unlink") and "undo-" in l]
    ok(len(swap) == 5 and len(wrote) >= 5 and any(max(wrote) < i < swap[0] for i in sync), "undo: copies change places before they are on the disk"); ok(gone and any(swap[-1] < i < gone[0] for i in sync), "undo: the log goes before the names are on the disk")
def second():
    """Findings of the audit of 0.2."""
    # If the program still has the file open when undo tries again, undo leaves it to the next run, and says so.
    W = load(T + "/worst_moment.so", MODE="run")
    d = new(); x, y = pair(d); run(d, "save", "--apply", d); u = js(run(d, "undo", "--json", RUN=f"echo EDIT >> '{x}'", **W)); u = u if u["complete"] else js(run(d, "undo", "--json")); ok(not shared(x, y) and u["complete"] is True, f"an edit during undo: shared {shared(x, y)}, {u}"); ok(b"EDIT" in open(x, "rb").read(), "the edit is lost")
    for name, how in (("node_modules renamed", lambda d: [os.rename(f"{d}/{p}/node_modules", f"{d}/{p}/nm.old") for p in "ab"]), ("a project replaced", lambda d: (os.rename(d + "/b", d + "/b-old"), os.mkdir(d + "/b"))), ("moved and installed again", lambda d: (os.rename(d + "/b", d + "/b-old"), pair(d, ps="b"))), ("linked by somebody else", lambda d: os.link(d + "/a/node_modules/k/x", d + "/mine"))):
        d = new(); pair(d); run(d, "save", "--apply", d); how(d); p = run(d, "undo", "--json"); ok(p.returncode == 1 and js(p)["complete"] is False and logs(d), f"undo counts as complete: {name}")
    d = new(); c = d + "/.cache/yarn/v6"; x = put(c + "/npm-k-1/node_modules/k/x"); put(c + "/npm-k-1/node_modules/k/.yarn-metadata.json", b"{}"); z = put(d + "/yc/npm-k-1/node_modules/k/x"); put(d + "/yc/npm-k-1/node_modules/k/.yarn-metadata.json", b"{}"); a, b = pair(d); run(d, "save", "--apply", d); ok(os.stat(x).st_nlink == 1 and os.stat(z).st_nlink == 1 and shared(a, b), "the cache of Yarn 1 was shared")
    old = 499162500 * 10**9; d = new(); x, y = (put(f"{d}/{p}/node_modules/k/x", b"v1.0.1", old) for p in "ab"); run(d, "save", "--apply", d, RUN=f"for f in '{x}' '{y}'; do printf v1.0.2 > \"$f.n\"; {sys.executable} -c 'import os, sys; os.utime(sys.argv[1], (499162500,) * 2)' \"$f.n\"; done; mv '{y}.n' '{y}'; rm '{x}.n'", KILL="1", **W)
    left = temps(d); run(d, "undo"); run(d, "undo"); data = [open(p, "rb").read() for p in (x, y)]; ok(b"v1.0.2" in data and b"v1.0.1" in data, f"a newer file is lost: {data}, temporary files were {len(left)}"); ok(not temps(d), "temporary files after a kill beside an install")
    def three():
        d = new(); x, y = pair(d); z = put(d + "/c/node_modules/k/x"); os.link(z, d + "/c/node_modules/k/2"); os.link(z, d + "/c/node_modules/k/3"); full = snap(d, True, True); run(d, "save", "--apply", d + "/a", d + "/b"); run(d, "save", "--apply", d); return d, x, y, full
    n = 0
    for call in ("unlinkat", "unlink", "openat", "renameat2", "fsync", "write", "syncfs", "linkat"):
        for k in range(1, 70):
            d, x, y, full = three(); p = run(d, "undo", **hit(T, f"{call}", f"SIGKILL", k))
            if p.returncode in (0, 1): break
            n += 1; last = [js(run(d, "undo", "--json")).get("complete") for _ in range(3)]; ok(snap(d, True, True) == full, f"two saves, undo killed at {call} {k}, then {last}: not as before"); ok(not temps(d) and not logs(d), f"two saves, undo killed at {call} {k}: leftovers"); shutil.rmtree(d)
    ok(n > (20 if MAC else 25), f"only {n} kills")
    for k in range(1, 9):
        d = new(); a = put(d + "/a/node_modules/k/x"); b = put(d + "/b/node_modules/k/x"); [os.link(a, f"{d}/a/node_modules/k/{i}") for i in range(3)]; [os.link(b, f"{d}/b/node_modules/k/{i}") for i in range(2)]; full = snap(d, True, True); run(d, "save", "--apply", d); run(d, "undo", **hit(T, f"renameat2", f"SIGINT", k)); u = js(run(d, "undo", "--json")); ok(snap(d, True, True) == full, f"Ctrl-C at swap {k} of undo splits links: {u}")
    d = new(); x, y = pair(d); e = env(d); f = no_room(); ok(sp.run([B, "save", "--apply", "--json", d], env=e, stdout=f, stderr=-3).returncode == 1 and shared(x, y), "save with a lost answer doesn't exit with 1"); ok(sp.run([B, "undo", "--json"], env=e, stdout=f, stderr=-3).returncode == 1 and not shared(x, y), "undo with a lost answer doesn't exit with 1")
    G = lambda q, *a: sp.run(["git", "-C", q, *a], check=True, capture_output=True, env={**os.environ, "HOME": T})
    d = new(); x, y = pair(d, "lib/src.js"); G(d + "/a/node_modules/lib", "init"); G(d + "/a/node_modules/lib", "add", "-A"); u, v = pair(d); run(d, "save", "--apply", d); ok(not shared(x, y) and shared(u, v), "a repository inside node_modules")
    for name, how in (("split index", [["update-index", "--split-index"]]), ("index 4", [["update-index", "--index-version", "4"]])):
        d = new(); q = d + "/r"; put(q + "/node_modules.md"); x = put(q + "/node_modules/k/x"); G(q, "init"); G(q, "add", "-Af"); [G(q, *h) for h in how]; y = put(d + "/b/node_modules/k/x"); z = put(d + "/c/node_modules/k/x"); run(d, "save", "--apply", d); ok(os.stat(x).st_nlink == 1 and shared(y, z), f"files in git: {name}")
    d = new(); q = d + "/r"; [put(f"{q}/src/{i}/file{i}.txt", b"%d" % i) for i in range(300)]; put(q + "/.gitignore", b"node_modules\n"); G(q, "init"); G(q, "add", "-A"); G(q, "update-index", "--index-version", "4"); x = put(q + "/node_modules/k/x"); y = put(d + "/b/node_modules/k/x"); run(d, "save", "--apply", d); ok(shared(x, y), "an ordinary repository with index 4 was left alone")
    d = new(); [(pair(d, f"k/{i}", b"%d" % i * 999), run(d, "save", "--apply", d), run(d, "undo", "--forget")) for i in range(3)]; ok(len(glob.glob(d + "-s/bclones/kept-*")) == 3, "a log that was put away got lost")
    d = new(); x, y = pair(d); run(d, "save", "--apply", d); os.chmod(x, 0o755); u = js(run(d, "undo", "--json")); ok(u["edited_while_shared"] == 1, "a chmod while shared isn't mentioned")
    d = new(); x, y = pair(d); run(d, "save", "--apply", d, RUN=f"chmod 700 '{x}'", **W); m = {oct(os.stat(p).st_mode & 0o777) for p in (x, y)}; ok(not shared(x, y) or len(m) == 1 and "0o644" in m, f"a chmod at the worst moment spreads: {m}")
    if shutil.which("setfacl"):
        d = new(); x, y = pair(d); run(d, "save", "--apply", d); [sp.run(["setfacl", "-d", "-m", "u:1:rwx", os.path.dirname(p)]) for p in (x, y)]; run(d, "undo"); ok(not os.listxattr(x) and not os.listxattr(y), "undo gives files an access list")
    d = new(); pair(d, ".cache/c"); run(d, "save", "--apply", *(f"{d}/{p}/node_modules/.cache" for p in "ab")); ok(not shared(*(f"{d}/{p}/node_modules/.cache/c" for p in "ab")), "a tool cache that was named directly")
    d = new(); [put(f"{d}/-d/{p}/node_modules/k/x") for p in "ab"]; o = sp.run([B, "save", "--", "-d"], cwd=d, env=env(d), capture_output=True, text=True).stdout; ok("--apply -- -d" in o, "the suggested command doesn't work for a folder called -d")
def chains():
    """Runs that build on each other, from an audit: moved projects, and undos that were cut off."""
    K = "node_modules/k"; go = lambda d, *a, **k: run(d, *a, **k); DAY = 10**14; files = lambda s: {q: v for q, v in s.items() if K in q and stat.S_ISREG(v[0])}
    def world(ps, n=8): d = new(); [put(f"{d}/{p}/{K}/{i}", b"%d" % i * 999, 15 * 10**17 + j * DAY) for j, p in enumerate(ps) for i in range(n)]; return d, snap(d, True)
    def end(d, full, what):
        u = None
        for _ in range(6):
            if not logs(d): break
            u = go(d, "undo", "--json")
        now = files(snap(d, True)); ino = [os.stat(q).st_ino for q in now]; ok(now == files(full) and len(set(ino)) == len(ino) and not logs(d) and not temps(d), f"{what}: {u and u.stdout} {[(q[len(d):], v, now.get(q)) for q, v in files(full).items() if now.get(q) != v][:2]}")
    d, full = world("abx"); go(d, "save", "--apply", d + "/a", d + "/b"); os.mkdir(d + "/old"); [os.rename(f"{d}/{p}", f"{d}/old/{p}") for p in "ab"]; go(d, "save", "--apply", d); go(d, "undo"); p = go(d, "undo"); ok(p.returncode == 1 and logs(d), "moved projects count as done"); [os.rename(f"{d}/old/{p}", f"{d}/{p}") for p in "ab"]; os.rmdir(d + "/old"); os.utime(d, ns=(1, 1)); end(d, full, "moved, saved, undone and moved back")
    for call in ("syncfs", "renameat2", "fsync"):
        for sig in ("SIGINT", "SIGKILL"):
            for k in (1, 2, 5):
                d, full = world("abx"); go(d, "save", "--apply", d + "/a", d + "/b"); go(d, "save", "--apply", d); go(d, "undo", **hit(T, f"{call}", f"{sig}", k)); end(d, full, f"two saves, undo cut off by {sig} at {call} {k}")
                d, full = world("abx"); go(d, "save", "--apply", d + "/a", d + "/b"); go(d, "delete", "--apply", d + "/a", d + "/b", "--keep", d + "/x"); go(d, "undo", **hit(T, f"{call}", f"{sig}", k)); back = os.path.isfile(f"{d}/b/{K}/7") and os.path.isfile(f"{d}/a/{K}/7") and len(logs(d)) == 2
                if back: go(d, "undo", "--forget"); end(d, full, f"save, delete, undo cut off by {sig} at {call} {k}, forget")
                else: end(d, full, f"save, delete, undo cut off by {sig} at {call} {k}")
    # Files that nobody can find any more, with an inode that only a later undo gave them.
    d, _ = world("abcz", 1); go(d, "save", "--apply", *(f"{d}/{p}" for p in "abc")); go(d, "delete", "--apply", d + "/b", d + "/c", "--keep", d + "/z"); go(d, "undo"); [os.rename(f"{d}/{p}/{K}", f"{d}/{p}/{K}2") for p in "bc"]; j = js(go(d, "undo", "--json")); ok(shared(f"{d}/b/{K}2/0", f"{d}/c/{K}2/0") and (j["not_found"] or j["moved"]) and glob.glob(d + "-s/bclones/*undo-*"), f"renamed after a delete and undo: {j}")
    d, full = world("abx", 1); go(d, "save", "--apply", d + "/a", d + "/b"); go(d, "save", "--apply", d); os.chmod(f"{d}/a/{K}/0", 0o600); go(d, "undo"); go(d, "undo"); ok([os.stat(f"{d}/{p}/{K}/0").st_mtime_ns for p in "ab"] == [15 * 10**17, 15 * 10**17 + DAY], "a chmod of a shared file costs its date")
    for at in range(0, 27, 3):
        d, full = world("ab"); go(d, "save", "--apply", d); L = logs(d)[0]; b = bytearray(open(L, "rb").read()); b[at] ^= 1; open(L, "wb").write(b); p = go(d, "undo", "--json"); ok(p.returncode == 1 and js(p)["restored"] == 8 and js(p)["log_whole"] is False, f"a damaged first line at {at}: {p.stdout}")
    d, _ = world("ab"); go(d, "save", "--apply", "-t1", d, **hit(T, "renameat2", "SIGKILL", 2)); ok(temps(d), "nothing was left"); go(d, "undo", "--forget"); ok(not temps(d), "forget leaves temporary files")
def answers():
    d = new(); x, y = pair(d); no = d + "/a/node_modules/no"; os.makedirs(no); os.chmod(no, 0); p = run(d, "save", "--json", d); ok(p.returncode == 0 and js(p).get("unread") == 1 and "no" in p.stderr, "an unreadable folder"); os.chmod(no, 0o755)
    for a in (["save", "--json", "/nope"], ["save", "--json"], ["save", "--json", "--bad", d], ["undo", "--json"], ["undo", "--json", "x"]): p = run(d, *a); ok(p.returncode == 2 and "error" in js(p), f"no JSON error for {a[:3]}")
    os.makedirs(d + "-s"); os.chmod(d + "-s", 0o555); p = run(d, "save", "--apply", d); ok(p.returncode == 2 and "another" not in p.stderr and "ermission" in p.stderr and not shared(x, y), f"a state folder that can't be written: {p.stderr}"); os.chmod(d + "-s", 0o755)
    d = new(); tree(d, 3, 30); ps = [sp.Popen([B, "save", "--apply", d], env=env(d), stdout=-3, stderr=sp.PIPE, text=True) for _ in range(4)]; e = [p.communicate()[1] for p in ps]; ok(sum(p.returncode == 0 for p in ps) >= 1 and all(p.returncode == 0 or "another bclones" in x for p, x in zip(ps, e)), f"four saves at once: {e}"); ok(not temps(d), "four saves at once: temporary files")
    d = new(); tree(d, 2, 3); os.chmod(f"{d}/p1/node_modules/pkg0/lib/0", 0o555); before = snap(d); p = run(d, "save", "--apply", d); ok(p.returncode == 0 and snap(d) == before and not temps(d), "a read-only folder"); os.chmod(f"{d}/p1/node_modules/pkg0/lib/0", 0o755)
def busy():
    for k in range(6):
        d = new(); tree(d, 8, 40); before = snap(d); names = [p for p in before]; stop, wrote = threading.Event(), {}
        def installer(seed):
            q, i = random.Random(seed), 0
            while not stop.is_set():
                p = q.choice(names[seed::3]); i += 1; data = b"%d %d " % (seed, i) * 50
                with open(f"{p}.{seed}.new", "wb") as f: f.write(data)
                os.replace(f"{p}.{seed}.new", p); wrote[p] = hashlib.sha1(data).hexdigest()
        ts = [threading.Thread(target=installer, args=(i,)) for i in range(3)]; [t.start() for t in ts]; p = run(d, "save", "--apply", d); ok(p.returncode in (0, 1), f"beside an installer: {p.stderr}")
        if k % 2: run(d, "undo")
        stop.set(); [t.join() for t in ts]; now = snap(d); bad = [p for p in names if now[p][3] != wrote.get(p, before[p][3])]; ok(not bad, f"beside an installer: {len(bad)} files lost, such as {bad[:1]}"); ok(not temps(d), "beside an installer: temporary files"); shutil.rmtree(d)
def many():
    d = new(); os.makedirs(d + "/a/node_modules"); [put(f"{d}/{'ab'[i % 2]}/node_modules/{i // 1000}/{i}", b"x") for i in range(130000)]; j = js(run(d, "save", "--apply", "--json", d)); ok(j.get("errors") == 0 and 1 < len({os.stat(p).st_ino for p in glob.glob(d + "/*/node_modules/*/*")}) < 5, f"130,000 equal files: {j.get('errors')} errors")
try:
    for f in ([globals()[n] for n in sys.argv[2:]] or [rules, stores, left_alone, python, python_audited, python_again, moments, power, second, gaps, mac, killed, interrupted, damaged, undo, chains, answers, busy, many]):
        t = time.time(); f(); print(f"{f.__name__}: {time.time() - t:.0f} s", file=sys.stderr)
    print(f"{total - fails} of {total} checks passed")
finally: sp.run(["chmod", "-R", "u+rwX", T]); shutil.rmtree(T)
sys.exit(bool(fails))
