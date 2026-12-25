"""Random single rules in an ignore file, for bclones and fclones. usage: ignore_test.py BCLONES FCLONES [COUNT] [SEED]"""
import json, os, random, shutil, subprocess as sp, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
B, F = map(os.path.abspath, sys.argv[1:3]); count = int(sys.argv[3]) if len(sys.argv) > 3 else 5000; r = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else None)
T = tempfile.mkdtemp(prefix="bign-", dir="/dev/shm"); env = {**os.environ, "HOME": T, "XDG_CONFIG_HOME": T}
paths = ["a", "b", "ab", "a.log", "keep.log", "x y", "A", "#x", "!y", "a[1]", "build/a", "build/b", "build/ab/a", "s/a", "s/b", "s/build/a", "s/ab/b", "s/a.log", ".h/a", "s/x y/a", "a.b.c", "d/s/a", "d/build/b", "s/-d", "ü", "s/é", "a,b", "{a}", "a\\b", "s/^", "a.", "s/b.", "s/README.", "a\nb", "s/c\nd", "l\nn/a", "l\nn/b.log", "l\nn/xb", "°", "s/±", "a,c", "a,", "x}", "d./a", "d./b."]
atoms = ["a", "b", "ab", "*.log", "a.log", "build", "a*", "?", "[ab]", ".h", "*", "**", "x y", "\\#x", "\\!y", "A", "a.b.c", "a[1]", "s", "-d", "{a,b}", "a**", "**b", "[!a]", "\\a", "a\\", "***", "ü", "??", "[ü]", "[!é]", "[a-c]", "[c-a]", "[]a]", "[-a]", "[a-]", "[^b]", "[a", "{a,{b,s}}", "{a", "}", "{,a}", "{}", "a,b", "{**/a,s}", "{s/**,a}", "\\{a\\}", "*b*", "*.*", "[a-é]", "a.", "*.", "b*.", "*b.", "README.", "*.log}", "{*.log,*.b}}", "a}", "}**", "[é-é]", "[é-é][é-é]", "{a\\,**}", "{a\\{**,b}", "{**,a}", "*b", "l*", "d.", "[ab].log", "*.[l]og"]
def files(exe, d): return {f[len(d) + 1:] for g in json.loads(sp.run([exe, "group", "-.", "-n", "0", "-f", "json", d], capture_output=True, env=env).stdout)["groups"] for f in g["files"]}
def line():
    s = "/".join(r.choice(atoms) for _ in range(r.choice([1, 1, 1, 2, 2, 3])))
    return r.choice(["", "", "", "/", "**/", "!", "./", "//", " "]) + s + r.choice(["", "", "", "/", "/**", "/*", " ", "\r", "\\ ", "  #c", "\\/", "\u3000", "\t"])
jobs = [(k, "\n".join(line() for _ in range(r.choice([1, 1, 2, 3]))), r.choice([".gitignore", "s/.gitignore", ".fdignore"])) for k in range(count)]
def one(j):
    k, text, where = j; d = f"{T}/{k}"
    if "!" in text and k % 2: text = "*\n" + text
    for p in paths: os.makedirs(os.path.dirname(f"{d}/{p}"), exist_ok=True); open(f"{d}/{p}", "w").write("z")
    with open(f"{d}/{where}", "wb") as f: f.write(text.encode() + (b"\n" if k % 5 else b"") + (b"\xff\n*\n" if k % 97 == 0 else b""))
    x, y = files(B, d), files(F, d); shutil.rmtree(d); return text, where, sorted(x - y), sorted(y - x), len(y) < len(paths) + 1
try:
    with ThreadPoolExecutor(6) as ex: res = list(ex.map(one, jobs))
finally: shutil.rmtree(T, ignore_errors=True)
bad = sorted((q for q in res if q[2] or q[3]), key=lambda q: len(q[0]))
for q in bad[:12]: print(repr(q[0]), q[1], "| only bclones", q[2][:4], "| only fclones", q[3][:4])
print(f"{count} ignore files, {sum(q[4] for q in res)} that hide something, {len(bad)} differ"); sys.exit(bool(bad))
