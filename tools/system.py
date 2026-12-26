"""What the tests of save and delete do in another way on a Mac."""
import ctypes, os, shutil, stat, subprocess as sp, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); MAC = sys.platform == "darwin"
# Without links in the path, because bclones shows real ones.
RAM = None if MAC else "/dev/shm"
def folder(name): return os.path.realpath(tempfile.mkdtemp(prefix=name, dir=os.environ.get("AT", RAM)))
def build(T, *names):
    for n in names: sp.run(["cc", "-shared", "-fPIC", "-o", f"{T}/{n}.so", f"{here}/{n}.c", *([] if MAC else ["-ldl"])], check=True)
def load(lib, **e): return {"DYLD_INSERT_LIBRARIES" if MAC else "LD_PRELOAD": lib, **e}
# An output that nothing can be written to.
def full(): return open(os.devnull) if MAC else open("/dev/full", "w")
# A command that gives p the date t.
def dated(p, t): return f"{sys.executable} -c 'import os, sys; os.utime(sys.argv[1], ({t}, {t}))' '{p}'"
ODD = "od\u0308d" if MAC else os.fsdecode(b"\xff\xfe")  # A Mac refuses names that aren't UTF-8.
NAMES = {"renameat2": "renameatx_np", "syncfs": "sync_volume_np", "symlink": "symlinkat"}
def hit(T, calls, sig, k):
    """For run(): a signal at the kth of each of these calls, before it does anything."""
    if MAC: return load(T + "/inject.so", INJECT=f"{','.join(NAMES.get(c, c) for c in calls.split(','))}:{sig}:{k}")
    return dict(pre=("strace", "-f", "-o", "/dev/null", "-e", f"inject={calls}:signal={sig}:when={k}"))
def copy(a, b, linked=False, seen=None):
    """A copy with dates and hard links, which `cp -a` of a Mac doesn't keep. Or of hard links only."""
    if not MAC: sp.run(["cp", "-al" if linked else "-a", a, b], check=True); return
    seen = {} if seen is None else seen
    def one(x, y):
        i = os.lstat(x).st_ino
        if linked: os.link(x, y, follow_symlinks=False); return y
        if i in seen and not os.path.islink(x): os.link(seen[i], y)
        else: shutil.copy2(x, y, follow_symlinks=False); seen[i] = y
        return y
    os.mkdir(b)
    for n in os.listdir(a):
        x, y = f"{a}/{n}", f"{b}/{n}"
        if os.path.isdir(x) and not os.path.islink(x): copy(x, y, linked, seen)
        elif stat.S_ISFIFO(os.lstat(x).st_mode): os.mkfifo(y)
        else: one(x, y)
    shutil.copystat(a, b)
if MAC:
    C = ctypes.CDLL(None, use_errno=True); C.getxattr.restype = C.listxattr.restype = ctypes.c_ssize_t; Z = ctypes.c_size_t
    def check(n, p):
        if n < 0: e = ctypes.get_errno(); raise OSError(e, os.strerror(e), p)
        return n
    def setxattr(p, k, v): check(C.setxattr(os.fsencode(p), k.encode(), v, Z(len(v)), 0, 0), p)
    def getxattr(p, k): b = ctypes.create_string_buffer(4096); n = check(C.getxattr(os.fsencode(p), k.encode(), b, Z(4096), 0, 0), p); return b.raw[:n]
    def removexattr(p, k): check(C.removexattr(os.fsencode(p), k.encode(), 0), p)
    def listxattr(p): b = ctypes.create_string_buffer(4096); n = check(C.listxattr(os.fsencode(p), b, Z(4096), 0), p); return [k.decode() for k in b.raw[:n].split(b"\0") if k and k != b"com.apple.provenance"]
    os.setxattr, os.getxattr, os.removexattr, os.listxattr = setxattr, getxattr, removexattr, listxattr
