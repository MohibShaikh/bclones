"""Files made to collide under the first hash of bclones, which wyhash's constants could wipe. usage: hash_test.py BCLONES"""
import json, os, random, struct, subprocess, sys, tempfile
from system import RAM
B = os.path.abspath(sys.argv[1]); r = random.Random(5); bad = n = 0
K = [0xa0761d6478bd642f, 0xe7037ed1a0b428db, 0x8ebc6af09c88c6e3, 0x589965cc75374cc3, 0x1d8e4e27c47d124f, 0xeb44accab455d165, 0]
with tempfile.TemporaryDirectory(dir=RAM) as d:
    for size in (128, 4096, 16384, 20000, 200000, 5000000):
        for k in K:
            for lane in range(8):
                a = bytearray(r.randbytes(size)); at = (size // 2 // 64) * 64 + lane * 8
                for j in range(0, 64, 8): a[at - at % 64 + j:at - at % 64 + j + 8] = struct.pack("<Q", k)
                b = bytearray(a); b[lane * 8] ^= 1; p = f"{d}/{n}"; n += 1; os.mkdir(p)
                open(p + "/1", "wb").write(a); open(p + "/2", "wb").write(b)
                out = subprocess.run([B, "group", "-q", "-f", "json", p], capture_output=True).stdout
                bad += bool(json.loads(out)["groups"]); os.unlink(p + "/1"); os.unlink(p + "/2")
print(f"{n} pairs that differ in one bit, {bad} called equal"); sys.exit(bool(bad))
