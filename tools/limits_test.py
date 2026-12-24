"""Many links, few open files, big numbers, full disks. usage: limits_test.py BCLONES"""
import json, os, resource, shutil, subprocess as sp, sys, tempfile, time
B = os.path.abspath(sys.argv[1]); T = tempfile.mkdtemp(prefix="blim-", dir="/dev/shm"); fails = 0
def ok(c, what):
    global fails
    if not c: fails += 1; print("FAILED:", what)
def run(*a, **k): return sp.run([B, *a], cwd=T, capture_output=True, text=True, **k)
try:
    os.makedirs(T + "/links/a"); open(T + "/links/a/0", "w").write("x")
    for i in range(1, 30000): os.link(T + "/links/a/0", f"{T}/links/a/{i}")
    t = time.time(); p = run("group", "-H", "-f", "json", "links/a", "links", "links/a", timeout=60); n = json.loads(p.stdout)["header"]["stats"]["total_file_count"]; ok(n == 30000, f"{n} of 30000 links"); ok(time.time() - t < 5, f"30000 links took {time.time() - t:.0f} s")
    os.makedirs(T + "/twins")
    for i in range(4000): open(f"{T}/twins/{i}", "w").write(str(i // 2) * 9)
    for soft, hard in ((128, 128), (128, 4096), (40, 40), (24, 24)):
        p = run("group", "--unique", "-t", "8", "-f", "json", "twins", preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))); g = json.loads(p.stdout)["groups"] if p.stdout else None; ok(g == [] and "can't" not in p.stderr, f"limit {soft}/{hard}: {len(g or [])} files called unique, {p.stderr.count(chr(10))} lines of errors")
    for a in (["-n", str(2**64 - 1)], ["--rf-under", str(2**64 - 1)], ["-n", "4294967295"]): ok(run("group", *a, "twins").returncode == 0, f"{a}")
    os.makedirs(T + "/p/node_modules")
    for a in (["waste", "--json", "p"], ["waste", "p"], ["group", "twins"]):
        with open("/dev/full", "w") as f: p = sp.run([B, *a], cwd=T, stdout=f, stderr=sp.PIPE, text=True); ok(p.returncode == 2 and "can't write" in p.stderr, f"{a[0]} to a full disk: exit {p.returncode}")
    with open(T + "/sparse1", "wb") as f: f.truncate(3 * 2**30)
    with open(T + "/sparse2", "wb") as f: f.truncate(3 * 2**30); f.seek(2 * 2**30); f.write(b"x")
    ok("0 redundant" in run("group", "sparse1", "sparse2").stderr, "two large sparse files that differ")
    print(f"{fails} failures")
finally: shutil.rmtree(T)
sys.exit(bool(fails))
