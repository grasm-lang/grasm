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
- GIF: Pillow for the whole file, and for every other one the reader below,
  which is short and was written from the format's description: Pillow gives
  the canvas where the package gives the frame, and it refuses a picture that
  lacks pixels, which the package fills in on purpose. Where Pillow reads a
  changed file and its frame is the canvas, all three must agree.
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
READ = {"xz": 20, "bz2": 100, "lzma": 4, "lz4block": 4, "lz4frameblock": 4, "flac": 20, "apng": 55, "gif": 230}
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


def moving(path, data):
    "Pillow 12 takes a translucent pixel laid over an empty canvas times its own alpha; ffmpeg takes it as it is, as the format says."
    r = sh(["ffmpeg", "-v", "error", "-f", "apng", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgba", "-"])
    return r.stdout if r.returncode == 0 and not r.stderr else None


def own_gif(data):
    """The pixels of a GIF's frames, each filled with 0 to its size; None for a
    file that breaks off before a frame's data, or has a code that is none."""
    if data[:6] not in (b"GIF87a", b"GIF89a") or len(data) < 13:
        return None
    table = lambda packed: 6 << (packed & 7) if packed & 128 else 0
    at, out = 13 + table(data[10]), None

    def blocks(at):
        held = b""
        while at < len(data) and data[at]:
            held += data[at + 1:at + 1 + data[at]]
            at += 1 + data[at]
        return held, at + 1

    while at < len(data) and data[at] != 0x3B:
        if data[at] == 0x21:
            if at + 3 > len(data) or data[at + 1] == 0xF9 and at + 7 > len(data):
                return None
            # A comment is blocks alone; the others have a block of their own first.
            at = blocks(at + 2 if data[at + 1] == 0xFE else at + 3 + data[at + 2])[1]
            continue
        if data[at] != 0x2C or at + 10 > len(data):
            return None
        size = int.from_bytes(data[at + 5:at + 7], "little") * int.from_bytes(data[at + 7:at + 9], "little")
        interlaced, width = data[at + 9] & 64, int.from_bytes(data[at + 5:at + 7], "little")
        at += 10 + table(data[at + 9])
        if at >= len(data) or data[at] > 12:
            return None
        least = data[at]
        codes, at = blocks(at + 1)
        pixels = unlzw(codes, least, size)
        # Sizes that no data stands behind: gif.most_filled.
        if pixels is None or size - len(pixels) > 1 << 24:
            return None
        pixels += bytes(size - len(pixels))
        if interlaced and width:
            rows = [pixels[k:k + width] for k in range(0, size, width)]
            order = [y for a, b in ((0, 8), (4, 8), (2, 4), (1, 2)) for y in range(a, len(rows), b)]
            pixels = b"".join(rows[order.index(y)] for y in range(len(rows)))
        out = (out or b"") + pixels
    return out


def unlzw(codes, least, size):
    bits, have = int.from_bytes(codes, "little"), 8 * len(codes)
    clear, out, words, width, last = 1 << least, b"", {}, least + 1, None
    while have >= width and len(out) < size:
        code, bits, have = bits & (1 << width) - 1, bits >> width, have - width
        if code == clear:
            words, width, last = {}, least + 1, None
            continue
        if code == clear + 1:
            break
        new = clear + 2 + len(words)
        if code < clear:
            word = bytes([code & 255])
        elif code in words:
            word = words[code]
        elif code == new and last is not None:
            word = last + last[:1]
        else:
            return None
        out += word
        if last is not None and new < 4096:
            words[new] = last + word[:1]
            width += new + 1 == 1 << width and width < 12
        last = word
    return out[:size]


def own_indices(path, data):
    return own_gif(data)


def flac(samples=600, channels=1, level=5, frame=200):
    raw = b"".join(int(9000 * ((k * k // 7) % 200 - 100) / 100).to_bytes(2, "little", signed=True) for k in range(samples * channels))
    d = sh(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "8000", "-ac", str(channels), "-i", "-", "-c:a", "flac", "-compression_level", str(level),
            "-frame_size", str(frame), "-f", "flac", "-"], raw).stdout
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


def animations(rng):
    "Files whose frames are parts of the canvas, by each disposal and blend, and in other modes."
    for mode in ("RGBA", "RGB", "L", "P"):
        # Pillow writes the other two disposals in RGBA alone.
        for disposal in (0, 1, 2) if mode == "RGBA" else (0,):
            ims = []
            for k in range(4):
                im = Image.new("RGBA", (9, 7), (10, 200, 30, 255))
                im.paste((rng.randrange(256), 40, 50, rng.choice([0, 130, 255])), (k, k, k + 4, k + 3))
                ims.append(im if mode == "RGBA" else im.convert(mode))
            out = io.BytesIO()
            ims[0].save(out, "PNG", save_all=True, append_images=ims[1:], duration=40, disposal=disposal, blend=disposal // 2)
            yield out.getvalue()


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
        "flac whole": ([flac(n, c, v, f) for n, c, v, f in ((9000, 1, 0, 4096), (9000, 2, 0, 4096), (9000, 2, 5, 576), (9000, 2, 12, 4608), (17, 1, 5, 16),
                                                            (5000, 6, 8, 1024), (40000, 1, 12, 4096))], [ffmpeg], False, False),
        "apng": ([pictures(rng, "png")], [pillow], False, True),
        "apng whole": (list(animations(rng)), [moving], False, False),
        "gif": ([pictures(rng, "gif")], [indices, own_indices], False, True),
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
    asked = []
    for fam, (goods, ask, second, change) in files(rng).items():
        fmt = fam.split()[0]
        for g, good in enumerate(goods):
            varied = [("whole", good)] if fam.endswith(" whole") else variations(rng, good, second, change)
            for how, data in varied:
                p = os.path.join(work, f"d{len(asked)}.{fmt}")
                with open(p, "wb") as f:
                    f.write(data)
                asked.append((fmt, g, how, data, p, good, ask))
    lst = os.path.join(work, "damaged.list")
    with open(lst, "w") as f:
        f.write("".join(f"{a[0]} {a[4]}\n" for a in asked))
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        ours = pool.submit(subprocess.run, [harness, "each", lst], capture_output=True, text=True, timeout=600)
        theirs = list(pool.map(lambda a: [show(t(a[4], a[3])) for t in a[6]], asked))
        ran = ours.result()
    got = ran.stdout.split("\n")[:-1]
    if ran.returncode != 0 or len(got) != len(asked):
        a = asked[min(len(got), len(asked) - 1)]
        print(f"  {a[0]} {a[1]}, {a[2]}: the decoder ended the program: {ran.stderr.strip().splitlines()[-1][:200]}")
        return len(asked), len(asked) - len(got)
    bad, accepted = 0, {}
    for (fmt, g, how, data, _p, good, _t), mine, want in zip(asked, got, theirs):
        ok = mine in want or fmt in STRICTER and mine == "refused" and how != "whole"
        if fmt == "gif":
            # Pillow's answer counts where it gives one and it is of the frame:
            # the whole file, and every change but of the two sizes.
            at = good.index(b"\x2c\0\0\0\0\7\0\6\0")
            sizes = how.startswith("byte") and int(how.split()[1]) in (*range(6, 10), *range(at + 1, at + 9))
            ok = mine == want[1] and (how != "whole" and "refused" in (mine, want[0]) or sizes or mine == want[0])
        elif fmt == "flac" and how.startswith("byte") and int(how.split()[1]) < 42:
            # STREAMINFO, which has no checksum. Every frame says the same
            # itself, and the package reads it there.
            ok = True
        if not ok:
            bad += 1
            if bad <= 12:
                print(f"  {fmt} {g}, {how}: {mine}, and the tool {' or '.join(want)}")
        accepted[fmt] = accepted.get(fmt, 0) + (mine != "refused" and any(w != "refused" for w in want))
        if how == "whole" and want[0] == "refused":
            bad += 1
            print(f"  {fmt} {g}: the tool refuses the good file")
    counts = {f: sum(a[0] == f for a in asked) for f in dict.fromkeys(a[0] for a in asked)}
    for f, least in READ.items():
        if accepted[f] < least:
            bad += 1
            print(f"  {f}: {accepted[f]} files read by both, and not {least}")
    print("  damaged files: " + ", ".join(f"{f} {n} ({accepted[f]} read by both)" for f, n in counts.items()))
    return len(asked), bad
