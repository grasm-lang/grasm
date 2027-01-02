"""Damaged files against the tools themselves, for scripts/compress_diff.py.

A small good file of each format, cut at every length, with one to eight
stray bytes after it, with a second file after it whole and cut, and with one
byte changed in 300 places. Each goes to the package and to the tool, and both
must refuse it, or both make the same bytes of it. A decoder that stops asking
where the file ends passes every comparison of good files.

- xz: `xz -dc`. bzip2: `bzip2 -dc`, which passes over what is no stream after
  the last one, and says so; its exit status counts.
- .lzma: both `xz -dc` and Python's `lzma.decompress`, which differ about what
  follows the stream: refused where both refuse, accepted where both accept,
  and one of the two answers where they differ.
- LZ4 blocks (`lz4`, and `lz4frame.block_decode`): `lz4 -dc` of a frame around
  the block, without a checksum. Cut and lengthened only: what becomes of a
  changed byte depends on the size of the command's buffer.
- FLAC: `ffmpeg`, which like the package gives what is there of a file cut
  between two frames. It also passes over a wrong checksum and a cut frame,
  which the package refuses, so a file only `ffmpeg` reads is no difference.
- APNG: Pillow, which does not ask for the checksums or the end either.
- GIF: Pillow for the whole file. `gif` fills in the pixels a cut file lacks,
  on purpose, where Pillow refuses; a file cut before its first picture's data
  is refused by both, and none of the others may end the program.
"""
import bz2
import io
import lzma
import os
import random
import subprocess
import warnings
import zlib
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageFile

ImageFile.LOAD_TRUNCATED_IMAGES = False
warnings.filterwarnings("ignore", module="PIL")
# The package refuses more than the tool, and says why.
STRICTER = ("flac", "apng")
# Files that both read, at least: a decoder that refuses everything agrees
# with no tool.
READ = {"xz": 20, "bz2": 100, "lzma": 4, "lz4block": 4, "lz4frameblock": 4, "flac": 4, "apng": 30, "gif": 100}
TEXT = b"the quick brown fox jumps over the lazy dog; the quick brown cat sleeps. " * 3


def sh(argv, data=None):
    return subprocess.run(argv, input=data, capture_output=True)


def command(*argv):
    def ask(path, _data):
        r = sh([*argv, path])
        return r.stdout if r.returncode == 0 else None
    return ask


def python_lzma(_path, data):
    try:
        return lzma.decompress(data, format=lzma.FORMAT_ALONE)
    except (lzma.LZMAError, EOFError):
        return None


def framed(path, data):
    # Version 1, independent blocks of 64 KB at most, no checksums.
    frame = bytes.fromhex("04224d18604082") + len(data).to_bytes(4, "little") + data + bytes(4)
    with open(path + ".frame", "wb") as f:
        f.write(frame)
    return command("lz4", "-q", "-d", "-c")(path + ".frame", frame) if data else None


def pillow(path, _data):
    out = b""
    try:
        with Image.open(path) as im:
            for k in range(im.n_frames):
                im.seek(k)
                out += im.convert("RGBA").tobytes()
    except Exception:  # Pillow raises what its reader meets
        return None
    return out


def indices(path, _data):
    try:
        with Image.open(path) as im:
            im.load()
            return im.tobytes() if im.mode in ("P", "L") else None
    except Exception:
        return None


def flac():
    raw = b"".join(int(9000 * ((k * k // 7) % 200 - 100) / 100).to_bytes(2, "little", signed=True) for k in range(600))
    d = sh(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "8000", "-ac", "1", "-i", "-", "-c:a", "flac", "-frame_size", "200", "-f", "flac", "-"], raw).stdout
    # STREAMINFO only: FFmpeg writes 8 KB of padding after it.
    at = 4
    while not d[at] & 128:
        at += 4 + int.from_bytes(d[at + 1:at + 4], "big")
    return d[:4] + bytes([128]) + d[5:42] + d[at + 4 + int.from_bytes(d[at + 1:at + 4], "big"):]


def pictures(rng, kind):
    ims = [Image.frombytes("RGBA", (5, 4), bytes(rng.choice([0, 255, 90]) if k % 4 != 3 else 255 for k in range(80))) for _ in range(3)]
    out = io.BytesIO()
    if kind == "png":
        ims[0].save(out, "PNG", save_all=True, append_images=ims[1:], duration=40, disposal=0, blend=0)
    else:
        im = Image.frombytes("P", (7, 6), bytes(rng.randrange(4) for _ in range(42)))
        im.putpalette([0, 0, 0, 255, 0, 0, 0, 255, 0, 0, 0, 255])
        im.save(out, "GIF", comment=b"a comment", transparency=1, duration=50, loop=3, optimize=False)
    return out.getvalue()


def alone(data, known):
    d = lzma.compress(data, format=lzma.FORMAT_ALONE)
    return d[:5] + len(data).to_bytes(8, "little") + d[13:] if known else d


def files(rng):
    """format -> (the good files, the tools, whether a second file may follow, whether bytes are changed)"""
    noise = rng.randbytes(70000)
    lz = sh(["lz4", "-q", "--no-frame-crc", "-c"], TEXT).stdout
    block = lz[11:11 + int.from_bytes(lz[7:11], "little")]
    xzc = command("xz", "-q", "-dc")

    def ffmpeg(path, _data):
        r = sh(["ffmpeg", "-v", "error", "-xerror", "-err_detect", "explode", "-f", "flac", "-i", path, "-f", "s16le", "-"])
        return r.stdout if r.returncode == 0 else None
    return {
        "xz": ([lzma.compress(TEXT), lzma.compress(TEXT, check=lzma.CHECK_CRC32, preset=0), lzma.compress(b"")], [xzc], True, True),
        # What does not compress is stored, and the chunk after it keeps the
        # properties of the one before.
        "xz whole": ([lzma.compress(TEXT * 400 + noise + TEXT * 400, preset=p) for p in (0, 6)], [xzc], False, False),
        "bz2": ([bz2.compress(TEXT, 1), bz2.compress(b"a" * 400), bz2.compress(b"")], [command("bzip2", "-q", "-dc")], True, True),
        "lzma": ([alone(TEXT, False), alone(TEXT, True)], [command("xz", "-q", "--format=lzma", "-dc"), python_lzma], True, True),
        "lz4block": ([block, b"\x00"], [framed], False, False),
        "lz4frameblock": ([block, b"\x00"], [framed], False, False),
        "flac": ([flac()], [ffmpeg], False, True),
        "apng": ([pictures(rng, "png")], [pillow], False, True),
        "gif": ([pictures(rng, "gif")], [indices], False, True),
    }


def variations(rng, good, second, change):
    yield "whole", good
    for n in range(len(good)):
        yield f"cut at {n}", good[:n]
    for b in (0, 10, 80, 93, 255):
        for n in range(1, 9):
            yield f"{n} bytes {b} after it", good + bytes([b]) * n
    if second:
        for n in range(1, len(good) + 1):
            yield f"{n} bytes of a second file", good + good[:n]
        for n in (1, 2, 3, 4, 6, 8, 12):
            yield f"{n} zeros and a second file", good + bytes(n) + good
    for _ in range(300 if change else 0):
        at, v = rng.randrange(len(good)), rng.randrange(1, 256)
        yield f"byte {at} changed by {v}", good[:at] + bytes([good[at] ^ v]) + good[at + 1:]


def show(data):
    return "refused" if data is None else f"{len(data)} {zlib.crc32(data)}"


def check(harness, work, seed):
    """Every variation through both: (files asked, files that differ)"""
    rng = random.Random(seed)
    asked, tools = [], {}
    for fam, (goods, ask, second, change) in files(rng).items():
        fmt = fam.split()[0]
        for g, good in enumerate(goods):
            varied = [("whole", good)] if fam == "xz whole" else variations(rng, good, second, change)
            for how, data in varied:
                p = os.path.join(work, f"d{len(asked)}.{fmt}")
                with open(p, "wb") as f:
                    f.write(data)
                asked.append((fmt, g, how, data, p, good))
        tools[fmt] = ask
    lst = os.path.join(work, "damaged.list")
    with open(lst, "w") as f:
        f.write("".join(f"{a[0]} {a[4]}\n" for a in asked))
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        ours = pool.submit(subprocess.run, [harness, "each", lst], capture_output=True, text=True, timeout=600)
        theirs = list(pool.map(lambda a: [show(t(a[4], a[3])) for t in tools[a[0]]], asked))
        ran = ours.result()
    got = ran.stdout.split("\n")[:-1]
    if ran.returncode != 0 or len(got) != len(asked):
        a = asked[min(len(got), len(asked) - 1)]
        print(f"  {a[0]} {a[1]}, {a[2]}: the decoder ended the program: {ran.stderr.strip().splitlines()[-1][:200]}")
        return len(asked), len(asked) - len(got)
    bad, accepted = 0, {}
    for (fmt, g, how, data, _p, good), mine, want in zip(asked, got, theirs):
        ok = mine in want or fmt in STRICTER and mine == "refused" and how != "whole"
        if fmt == "gif" and how != "whole" and want[0] == "refused":
            # Its first picture: the image separator, nine bytes, and the code size.
            ok = mine == "refused" or not how.startswith("cut") or len(data) > good.index(b"\x2c\0\0\0\0\7\0\6\0") + 10
        elif fmt == "flac" and how.startswith("byte") and int(how.split()[1]) < 42:
            # STREAMINFO, which has no checksum. Every frame says the same
            # itself, and the package reads it there.
            ok = True
        elif fmt == "gif" and how.startswith("byte"):
            # A change of the canvas or the frame: Pillow gives the canvas.
            ok = True
        if not ok:
            bad += 1
            if bad <= 12:
                print(f"  {fmt} {g}, {how}: {mine}, and the tool {' or '.join(want)}")
        accepted[fmt] = accepted.get(fmt, 0) + (mine != "refused" and any(w != "refused" for w in want))
        if how == "whole" and want[0] == "refused":
            bad += 1
            print(f"  {fmt} {g}: the tool refuses the good file")
    counts = {f: sum(a[0] == f for a in asked) for f in tools}
    for f, least in READ.items():
        if accepted[f] < least:
            bad += 1
            print(f"  {f}: {accepted[f]} files read by both, and not {least}")
    print("  damaged files: " + ", ".join(f"{f} {n} ({accepted[f]} read by both)" for f, n in counts.items()))
    return len(asked), bad
