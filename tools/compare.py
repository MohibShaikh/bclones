"""Checks that bclones and fclones find the same groups. usage: compare.py BCLONES FCLONES [DIR...]"""
import json, os, random, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from system import MAC, folder

os.environ["PATH"] = os.path.dirname(os.path.abspath(sys.argv[2])) + ":" + os.environ["PATH"]
B, F, real = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3:]

os.environ["XDG_CACHE_HOME"] = folder("bccache-")

def corpus(d):
    r = random.Random(7)
    def put(p, data):
        p = os.path.join(os.fsencode(d), os.fsencode(p)); os.makedirs(os.path.dirname(p), exist_ok=True)
        try: f = open(p, "wb")
        except OSError as e:
            if MAC and e.errno == 92: return  # A name that isn't UTF-8.
            raise
        with f: f.write(data)
    # One flipped byte around every boundary the program treats specially.
    for n in (1, 63, 64, 65, 4095, 4096, 4097, 8192, 16383, 16384, 16385, 131071, 131072, 131073, 4194303, 4194304, 4194305, 9000000):
        base = r.randbytes(n)
        put(f"sizes/{n}/a", base); put(f"sizes/{n}/b", base)
        for at in {0, n - 1, n // 2, min(4096, n - 1), max(n - 4097, 0), min(4194304, n - 1)}:
            x = bytearray(base); x[at] ^= 1; put(f"sizes/{n}/flip{at}", bytes(x))
        put(f"sizes/{n}/zero1", bytes(n)); put(f"sizes/{n}/zero2", bytes(n))
    for i in range(3000): put(f"many/{i % 37}/{i % 11}/f{i}", str(i % 900).encode() * (i % 5 + 1))
    for name in ("sp ace", "new\nline", "tab\t", 'quo"te', "it's", "back\\slash", "com,ma", "ünï", b"bad\xff\xfe", "-dash", "$x", *(b"x" + s + e for s in (b"\xc2", b"\xe2", b"\xe2\x80", b"\xf0\x9f", b"\xed\xa0", b"\xff", b"") for e in (b"\xc2\xa0", b"\xe2\x80\x83", b"\\", b"\x7f", b" ", b"a"))): 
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

d = folder("bclones-")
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
    # What an audit of the patterns found. Each has its own folder: cwd, arguments, input, more environment.
    a = f"{d}/audit"
    def put(p, data=b"precious"): os.makedirs(os.path.dirname(f"{a}/{p}"), exist_ok=True); open(f"{a}/{p}", "wb").write(data)
    for p in ("f/2026-01/1", "f/2026-01/2", "g/1.2/.*/x", "g/1.2/.*/y", "u/\ufffd/a", "u/\ufffd/b", "u/?/a", "u/?/b", "i/d1/a", "i/d1/sub/deep/b", "i/d1/.hid/sub/b", "p/priv/a", "p/priv/c", "p/b", "l/a.log", "l/b.log"): put(p)
    for n in (999999, 1000000, 1000999, 1001000, 1001): put(f"s/{n}/a", bytes(n)); put(f"s/{n}/b", bytes(n))
    homes = []
    for i, s in enumerate(("\u00a0excludesfile = ~/ign\n", "excludesfile\u00a0= ~/ign\n", "\u2000excludesfile = ~/ign\n", "excludesfile\u3000=~/ign\n", "exclude\u017ffile = ~/ign\n", "name = J\u00fcrgen\nexcludesfile = ~/ign\n", "\u0085excludesfile = ~/ign\n")):
        put(f"h{i}/ign", b"*.log\n"); put(f"h{i}/.gitconfig", s.encode()); homes.append(("l", ["."], None, {"HOME": f"{a}/h{i}", "XDG_CONFIG_HOME": f"{a}/h{i}/none"}))
    os.chmod(f"{a}/p/priv", 0o111)
    odd = [("f", ["--path", "2026-01/1", "--path", "2026-01/2", "--", "2026-01/1", "2026-01/2"]), ("f/2026-01", ["--stdin", "--path", "1", "--path", "2"], b"1\n2\n"), ("g", ["-.", "--path", "1.2/**", "."]), ("u/\ufffd", ["--exclude", "a", f"{a}/u/?"]), ("u/\ufffd", ["--exclude", "a", "--unique", "."]),
        ("i", ["-I", "-d", "1", "d1", "d1/sub"]), ("i", ["-I", "d1", "d1/.hid/sub"]), ("i", ["-I", "d1/sub", "d1"]), ("i", ["-I", "d1", "d1"]), ("p", ["--unique", "priv/a", "b"]), ("p", ["priv/a", "priv/c"]), ("p/priv", ["a", "c"]), ("p", ["priv", "b"]), ("p", ["."]),
        ("l", ["--output=", "."]), ("l", ["-o", "", "."]), ("l", ["-V"]), ("l", ["-AV"]), ("l", ["-d=1", "."]), ("l", ["--name", "{a,b,c,d,e,f,g,h,i,j}" * 8, "."]), *homes]
    odd += [("s", [o, v, "."]) for o in ("--min", "--max") for v in ("1.001MB", "1.000001MB", "0.999999MB", "1.001k", "1.0009999KB", "0.000977MiB", "0.001GB", "0.00100099GB", "0.0000009313GiB", "0.000001TB", "1\tKB", "1 KB", "1  kib", "18446744073709551614", "8TiB", "9000TB", "1Ki", "1ib", " 1k", "1k\u00a0", "1\u3000", "1\u00a0k", "1\u00fc", "7TB", "8TB")]
    def strange(c):
        cwd, args, feed, env = (*c, None, None)[:4]; out = []
        for exe in (B, F):
            p = subprocess.run([exe, "group", "-f", "json", *args], cwd=f"{a}/{cwd}", input=feed or b"", capture_output=True, env={**os.environ, **(env or {})})
            out.append((p.returncode, sorted((g["file_len"], g["files"]) for g in json.loads(p.stdout)["groups"]) if p.returncode == 0 and p.stdout[:1] == b"{" else None))
        return None if out[0] == out[1] else f"AUDITED {c[:3]}: {str(out[0])[:300]} vs {str(out[1])[:300]}"
    bad += [r for r in map(strange, odd) if r]; cases += odd
    for q in (["-q", "-q", "group", "."], ["--progress=auto", "--progress=false", "group", "."], ["-q", "group", "-q", "--name", "[a-z]", "."]):
        n = subprocess.run([B, *q], cwd=f"{a}/l", capture_output=True).returncode; cases.append(q)
        if n != (0 if "--name" in q else 2): bad.append(f"AUDITED {q}: exit {n}")
    for args, home in () if MAC else ((["."], 0), (["-I", os.fsdecode(b"d1\xc2\xc2\xa0"), "d2"], 0), (["."], "s")):
        # The dry run has to name the same files: a report that is read wrongly deletes something else.
        q = f"{a}/mangled{len(args)}{home}"; [put(f"mangled{len(args)}{home}/" + p, v) for p, v in ((("b", b"DUPLICATE"), (os.fsdecode(b"x\xc2\xc2\xa0"), b"DUPLICATE"), (os.fsdecode(b"x\xc2"), b"PRECIOUS!")) if len(args) == 1 else ((os.fsdecode(b"d1\xc2\xc2\xa0/f"), b"x"), ("d2/f", b"x")))]; env = dict(os.environ)
        if home: put("hs/ign", b"b\nx*\n"); put("hs/.gitconfig", "name = J.\u00a0Doe\nexclude\u017ffile = ~/ign\n".encode()); env |= {"HOME": f"{a}/hs", "XDG_CONFIG_HOME": f"{a}/hs/none"}
        r = [subprocess.run([F, "remove", "--dry-run"], input=subprocess.run([e, "group", *args], cwd=q, capture_output=True, env=env).stdout, cwd=q, capture_output=True) for e in (B, F)]; cases.append(0)
        if (r[0].returncode, r[0].stdout) != (r[1].returncode, r[1].stdout): bad.append(f"MANGLED {args}: {r[0].returncode} {r[0].stdout} {r[0].stderr[-200:]} vs {r[1].stdout}")
    r = subprocess.run([B, "remove", "--dry-run", "--name", "group", "-q"], cwd=f"{a}/l", input=b"", capture_output=True).returncode; cases.append(0)
    if r != 2: bad.append(f"remove took -q: {r}")
    x = subprocess.run([B, "group", "-Ao=out.txt", "."], cwd=f"{a}/l", capture_output=True); cases.append(0)
    if x.returncode or not os.path.exists(f"{a}/l/out.txt"): bad.append("-o=FILE has another name")
    os.chmod(f"{a}/p/priv", 0o755)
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
