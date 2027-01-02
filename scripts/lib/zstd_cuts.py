"""zstdtest's damaged files: small good ones cut at every length, with stray
bytes after them, and with skippable frames whole and cut, each given to
`packages/zstd` and to the real `zstd -d`. Both must refuse it, or both must
give the same bytes.

    zstd_cuts.py <decoder> <work directory> <fixtures directory>

The fixtures are all good files but one, whose checksum is wrong; until
2027-01-02 nothing here was cut, and a file's last one to three bytes, or a
skippable frame said to be longer than the file, were passed over.
"""
import concurrent.futures
import os
import struct
import subprocess
import sys

decoder, work, fixtures = sys.argv[1:4]


def skippable(size, body, magic=0x184D2A50):
    return struct.pack("<II", magic, size) + body


goods = {name: open(os.path.join(fixtures, name + ".zst"), "rb").read() for name in ("empty", "onebyte", "tiny.9", "zeros.9", "text", "runs.9")}
skip = skippable(2, b"ab")
cases = [("nothing", b"")]
for name, good in goods.items():
    cases += [(f"{name}, cut at {n}", good[:n]) for n in range(1, len(good) + 1)]
    for byte in (0x00, 0x0A, 0x50, 0xFF):
        cases += [(f"{name}, then {n} of {byte:#04x}", good + bytes([byte]) * n) for n in range(1, 9)]
    cases += [(f"{name} twice, the second cut at {n}", good + good[:n]) for n in range(1, min(len(good), 80) + 1)]
    for n in range(1, len(skip) + 1):
        cases.append((f"{name}, then a skippable frame cut at {n}", good + skip[:n]))
        cases.append((f"a skippable frame cut at {n}, then {name}", skip[:n] + good))
for body in (b"", b"ab"):
    for magic in (0x184D2A4F, 0x184D2A50, 0x184D2A5F, 0x184D2A60):
        for size in (0, 1, 2, 3, 100, 0x7FFFFFFF, 0xFFFFFFFF):
            cases.append((f"a frame {magic:#x} of {len(body)} bytes that says {size}", skippable(size, body, magic)))
            cases.append((f"zeros.9, then a frame {magic:#x} of {len(body)} bytes that says {size}", goods["zeros.9"] + skippable(size, body, magic)))

paths = []
for i, (_name, data) in enumerate(cases):
    paths.append(os.path.join(work, f"cut{i}.zst"))
    open(paths[-1], "wb").write(data)
listed = os.path.join(work, "cuts.txt")
open(listed, "w").write("\n".join(paths) + "\n")
ran = subprocess.run([decoder, "--each", listed], capture_output=True, text=True)
ours = ran.stdout.splitlines()
if ran.returncode != 0 or len(ours) != len(cases):
    print(f"    the decoder stopped after {len(ours)} of {len(cases)} damaged files: {ran.stderr[-300:]}")
    sys.exit(1)


def real(path):
    r = subprocess.run(["zstd", "-q", "-d", "-c", path], capture_output=True)
    return r.stdout if r.returncode == 0 else None


with concurrent.futures.ThreadPoolExecutor(4) as pool:
    theirs = list(pool.map(real, paths))
wrong = 0
for (name, _data), path, said, want in zip(cases, paths, ours, theirs):
    got = open(path + ".out", "rb").read() if said == "ok" else None
    if got != want or said not in ("ok", "refused"):
        wrong += 1
        if wrong <= 6:
            show = lambda b: "refused" if b is None else f"{len(b)} bytes"
            print(f"    {name}: zstd {show(want)}, packages/zstd {show(got) if said in ('ok', 'refused') else said}")
good = sum(w is not None for w in theirs)
print(f"    damaged files: {len(cases)}, of which zstd reads {good} and refuses {len(cases) - good}; {wrong} not as zstd has it")
# A list that shrank, or an oracle that refuses or reads everything, checks
# nothing.
sys.exit(1 if wrong or len(cases) < 1368 or good < 30 or len(cases) - good < 1000 else 0)
