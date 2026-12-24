"""Checks that bclones and fclones find the same groups. usage: compare.py BCLONES FCLONES [DIR...]"""
import json, os, random, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

os.environ["PATH"] = os.path.dirname(os.path.abspath(sys.argv[2])) + ":" + os.environ["PATH"]
B, F, real = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3:]

os.environ["XDG_CACHE_HOME"] = tempfile.mkdtemp(prefix="bccache-", dir="/dev/shm")

def corpus(d):
    r = random.Random(7)
    def put(p, data):
        p = os.path.join(os.fsencode(d), os.fsencode(p)); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f: f.write(data)
    # One flipped byte around every boundary the program treats specially.
    for n in (1, 63, 64, 65, 4095, 4096, 4097, 8192, 16383, 16384, 16385, 131071, 131072, 131073, 4194303, 4194304, 4194305, 9000000):
        base = r.randbytes(n)
        put(f"sizes/{n}/a", base); put(f"sizes/{n}/b", base)
        for at in {0, n - 1, n // 2, min(4096, n - 1), max(n - 4097, 0), min(4194304, n - 1)}:
            x = bytearray(base); x[at] ^= 1; put(f"sizes/{n}/flip{at}", bytes(x))
        put(f"sizes/{n}/zero1", bytes(n)); put(f"sizes/{n}/zero2", bytes(n))
    for i in range(3000): put(f"many/{i % 37}/{i % 11}/f{i}", str(i % 900).encode() * (i % 5 + 1))
    for name in ("sp ace", "new\nline", "tab\t", 'quo"te', "it's", "back\\slash", "com,ma", "ünï", b"bad\xff\xfe", "-dash", "$x"): 
        put(os.path.join(b"names", os.fsencode(name)), b"same names")
    put("ig/.gitignore", b"*.log\n/top\nbuild/\n!keep.log\n"); put("ig/sub/.gitignore", b"local\n"); put("ig/fd/.fdignore", b"skipme\n"); put("ig/.ignore", b"plain\n")
    for p in ("a.log", "keep.log", "top", "sub/top", "sub/local", "sub/deep/local", "local", "build/x", "sub/build/x", "fd/skipme", "skipme", "plain", "ok1", "ok2"): put("ig/" + p, b"ignore test")
    for p in (".hid/a", ".file", "vis/.b", "vis/c", "vis/d"): put("hidden/" + p, b"hidden test")
    put("links/a", b"L" * 5000); os.link(f"{d}/links/a", f"{d}/links/hard"); os.symlink("a", f"{d}/links/sym"); os.symlink("..", f"{d}/links/loop")
    put("links/only", b"only linked"); os.link(f"{d}/links/only", f"{d}/links/only2")
    for i in range(3): put(f"iso/{i}/x", b"iso"); put(f"iso/{i}/y", b"iso"); put(f"iso/{i}/z{i}", b"iso %d" % (i // 2))
    put("empty/a", b""); put("empty/b", b""); os.mkfifo(f"{d}/fifo")
    put("noread/a", b"secret 1"); put("noread/b", b"secret 1"); put("noread/c", b"secret 1"); os.chmod(f"{d}/noread/c", 0)

def groups(exe, args, cwd):
    p = subprocess.run([exe, "group", "-f", "json", *args], cwd=cwd, capture_output=True)
    if p.returncode: return p.returncode, None, p.stderr[-300:]
    j = json.loads(p.stdout)
    return 0, (sorted((g["file_len"], g["files"]) for g in j["groups"]), j["header"]["stats"]), p.stderr[-300:]

def whole(args, stdin=b"", env=None):
    """Complete command lines: exit status, and the groups if there is a report. The error text is each program's own."""
    out = []
    for exe in (B, F):
        p = subprocess.run([exe, *args], cwd=d, input=stdin, capture_output=True, env={**os.environ, **(env or {})})
        groups = []
        for l in p.stdout.splitlines():
            if l[:1] == b"#": continue
            if l[:1] != b" ": groups.append([l.split(b", ")[1]])
            else: groups[-1].append(l)
        # Groups of one size come in the order of their hashes, which differ.
        out.append((p.returncode, sorted(groups)))
    return None if out[0] == out[1] else f"WHOLE {args}: exit {out[0][0]} vs {out[1][0]}, {len(out[0][1])} vs {len(out[1][1])} lines"

def piped(args):
    """What `fclones remove` makes of a report from either program."""
    out = []
    for exe, a in ((B, ["-q", *args]), (F, args)):
        rep = subprocess.run([exe, "group", *a], cwd=d, capture_output=True).stdout
        p = subprocess.run([F, "remove", "--dry-run"], cwd=d, input=rep, capture_output=True); out.append((p.returncode, sorted(p.stdout.splitlines())))
    return None if out[0] == out[1] and out[0][0] == 0 else f"PIPE {args}: {out[0][0]} vs {out[1][0]}, {len(out[0][1])} vs {len(out[1][1])} lines"

def case(c):
    cwd, args = c
    groups(B, args, cwd)  # The second run answers from the cache.
    b, f = groups(B, args, cwd), groups(F, args, cwd)
    if b[:2] == f[:2]: return None
    out = f"DIFF {args} in {cwd}: exit {b[0]} vs {f[0]}"
    if b[1] and f[1]:
        x, y = [{(n, tuple(p)) for n, p in s[1][0]} for s in (b, f)]
        out += f"\n  only bclones: {sorted(x - y)[:3]}\n  only fclones: {sorted(y - x)[:3]}\n  stats {b[1][1]}\n        {f[1][1]}"
    else: out += f"\n  {b[2]}\n  {f[2]}"
    return out

d = tempfile.mkdtemp(prefix="bclones-", dir="/dev/shm")
try:
    corpus(d)
    iso = ["iso/0", "iso/1", "iso/2"]
    flags = [[], ["-."], ["-A"], ["-A", "-."], ["-H"], ["-n", "2"], ["-n", "0"], ["--rf-under", "3"], ["--unique"], ["--unique", "-H"], ["-s", "0"], ["-s", "4KiB"], ["--max", "4096"], ["-s", "1k", "--max", "1MB"],
             ["-d", "1"], ["-d", "2"], ["-d", "3"], ["--name", "*.log"], ["--name", "F1*", "-i"], ["--name", "f[12]?"], ["--name", "{a,b}"], ["--path", "sizes/**"], ["--path", "**/4096/*"], ["--exclude", "sizes/**"], ["--exclude", "**/flip*"], ["-1"], ["-t", "1"],
             # Handed over to fclones.
             ["-L"], ["-S"], ["-S", "-H"], ["-x", "--name", "f1.*"], ["--skip-content-hash"], ["--hash-fn", "blake3"]]
    cases = [(d, [*f, "."]) for f in flags] + [(d, a) for a in (
        ["sizes", "many"], [".", "many"], ["many", "."], ["many", "many"], ["links"], ["links", "-H"], ["names"], ["ig"], ["ig/sub"], ["hidden/.hid"], ["links/a", "links/hard", "-H"], ["links/a", "links/a"], ["links/sym", "links/a"],
        ["-I", *iso], ["-I", "-n", "2", *iso], ["-I", "-H", *iso], ["-I", "iso/0", "iso/1", "links"], ["nothere"], ["."  , "nothere"], ["empty"], ["empty", "-s", "0"], ["noread"])]
    cases += [(r, [*f, "."]) for r in real for f in ([], ["--cache"], ["-A", "-."], ["--unique"])]
    with ThreadPoolExecutor(4) as ex: bad = [r for r in ex.map(case, cases) if r]
    os.makedirs(f"{d}/shut/in"); os.chmod(f"{d}/shut", 0)
    lines = [["-q", "group", "links"], ["--progress=false", "group", "links"], ["-q", "--progress=true", "group", "-H", "links"], ["group", "links", "shut"], ["group", "shut", "links", "names"], ["group", "shut"], ["group", "links", "nothere"],
             ["group", "-d", "0", "links"], ["group", "-d", "0", "links", "names"], ["group", "-d", "0", "links", "links/a", "links/hard", "-H"], ["group", "-I", "iso/0"], ["group", "-I", "-n", "3", "iso/0", "iso/1"], ["group", "-I", "--rf-under", "3", "iso/0", "iso/1"], ["group", "-I", "--unique", "iso/0"], ["group", "-I", "--unique", "iso/0", "iso/1"],
             ["group", "-n", "1", "--rf-under", "2", "links"], ["group", "--unique", "-n", "2", "links"], ["group", "-n", "1", "-n", "2", "links"], ["group", "-A", "-A", "links"], ["group", "-AA", "links"], ["group", "--min", "1", "--min", "2", "links"], ["group", "--name", "a", "--name", "hard", "-H", "links"],
             ["group", "-o", "/nope/x", "links"], ["group", "-s", "abc", "links"], ["group", "-s", "1.5KB", "."], ["group", "-s", "1.4999KB", "."], ["group", "-s", "0.5 KiB", "."], ["group", "--max", "4.0KiB", "."], ["group", "-s", "1.", "links"], ["group"], ["group", "--bogus", "links"], ["group", "-f", "xml", "links"], ["group", "-t", "2", "-t", "1", "links"],
             ["group", "-x", "--name", "[ab]", "links"], ["-q", "group", "-L", "links"], ["help", "remove"], ["bogus"], ["--bogus", "group", "links"], ["-V", "group"]]
    feeds = [(["group", "--stdin"], b"many/1\nmany/2\n"), (["group", "--stdin"], b"many/1\r\nmany/2\r\n"), (["group", "--stdin"], b"many/1\nmany/2"), (["group", "--stdin"], b""), (["group", "--stdin", "-I"], b"iso/0\niso/1\n"), (["group", "--stdin", "-d", "0"], b"links/a\nmany\n"), (["group", "--stdin"], b"nothere\n"), (["group", "--stdin", "links"], b"nothere\nnames\n")]
    bad += [r for r in [whole(a) for a in lines if a[0] not in ("help", "-V")] + [whole(a, s) for a, s in feeds] if r]
    h = subprocess.run([B, "help", "remove"], capture_output=True).stdout
    if b"Usage" not in h or b"remove" not in h: bad.append("help remove wasn't handed over")
    # Options of bclones alone, together with one that fclones has to answer.
    for a, q in ((["group", "-qLH", "links"], ["-LH", "links"]), (["group", "-q", "-L", "--name", "-q", "links"], ["-L", "--name", "-q", "links"])):
        x, y = subprocess.run([B, *a], cwd=d, capture_output=True), subprocess.run([F, "group", *q], cwd=d, capture_output=True)
        if x.returncode != y.returncode or [l for l in x.stdout.splitlines() if l[:1] != b"#"] != [l for l in y.stdout.splitlines() if l[:1] != b"#"]: bad.append(f"HANDED {a}: exit {x.returncode} vs {y.returncode} {x.stderr[-150:]}")
    cases += lines + feeds + [0, 0, 0]
    os.chmod(f"{d}/shut", 0o755)
    pipes = [["."], ["-A", "-.", "."], ["-f", "json", "."], ["-A.s", "4k", "."], ["-qA", "."], ["--min=1KiB", "."], ["-n2", "."], ["names"], ["-t", "2", "--exclude", "sizes/**", "."]]
    pipes = [[a for a in p] for p in pipes]
    def fc(p): return [a.replace("-qA", "-A") for a in p]
    def one(p):
        q = fc(p); r1 = piped(q) if q == p else None
        if q != p:
            rep = subprocess.run([B, "group", *p], cwd=d, capture_output=True).stdout; x = subprocess.run([F, "remove", "--dry-run"], cwd=d, input=rep, capture_output=True)
            rep = subprocess.run([F, "group", *q], cwd=d, capture_output=True).stdout; y = subprocess.run([F, "remove", "--dry-run"], cwd=d, input=rep, capture_output=True)
            if x.returncode or sorted(x.stdout.splitlines()) != sorted(y.stdout.splitlines()): r1 = f"PIPE {p}: exit {x.returncode} {x.stderr[-200:]}"
        return r1
    bad += [r for r in map(one, pipes) if r]; cases += pipes
    print("\n".join(bad)); print(f"{len(cases) - len(bad)} of {len(cases)} cases equal")
    sys.exit(bool(bad))
finally:
    os.chmod(f"{d}/noread/c", 0o600); shutil.rmtree(d); shutil.rmtree(os.environ["XDG_CACHE_HOME"])
