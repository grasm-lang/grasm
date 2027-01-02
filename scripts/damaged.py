#!/usr/bin/env python3
"""Damaged files against every package that reads bytes.

A reader is a public function that takes `bytes`, and otherwise only texts,
numbers and lists of them, and that can refuse: it returns `T ! E` or an
`Option`. Each package with one has a small good file here
(scripts/lib/damaged_files.txt: package, function, the other arguments, all in
hexadecimal where they are bytes or text). Its reader must accept the file, and
must come back from the file damaged: cut short, with stray bytes after it,
with each of its first bytes as 0, 1, 127, 128 and 255, and with one byte
changed at places a fixed seed chooses. What it answers is its own affair; the
packages' own gates compare that with the real programs. Here it has to answer:
a program that ends, one that is silent for 20 seconds and one that holds more
than a gigabyte are failures, each named with the file's package and the
variation, and the run goes on behind it.

The gate cannot pass on nothing. A package with a reader and no file must stand
in UNCOVERED below, with the reason; the number of files has a floor; every
variation must be answered; and the same run is made over a package written
here that ends, hangs and takes memory on one variation each, which it has to
catch, by name and kind.

`--only PACKAGE..` runs some packages.
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRASM = os.path.abspath(os.environ.get("GRASM", ROOT + "/target/release/grasm"))
PACKAGES = os.environ.get("DAMAGED_PACKAGES", ROOT + "/packages")
FILES = os.environ.get("DAMAGED_FILES", ROOT + "/scripts/lib/damaged_files.txt")
WORKERS = int(os.environ.get("DAMAGED_JOBS", "4"))
FLOOR = 330
SILENCE = float(os.environ.get("DAMAGED_SILENCE", "20"))
MEMORY = 1 << 30

# Packages with a reader and no file, and why.
UNCOVERED = {
    "pkgbom": "the smallest file mkbom writes is 35 KB; b41_diff compares it with lsbom",
}

SIMPLE = {"bytes", "str", "i64", "bool", "f64", "[i64]", "[bytes]", "[str]",
          "u8", "u32", "u64", "i32", "u16"}

PRELUDE = '''
fn zz_list(h: str) -> [i64] {
    let b = h.to_bytes()
    var out: [i64] = []
    for i in 0..b.len() / 2 {
        let high = b.at(2 * i)
        let low = b.at(2 * i + 1)
        out.push((if high >= 97 { high - 87 } else { high - 48 }) * 16 + (if low >= 97 { low - 87 } else { low - 48 }))
    }
    return out
}

fn zz_bytes(h: str) -> bytes {
    return bytes_of(zz_list(h))
}

fn zz_int(h: str) -> i64 {
    return h.parse_int() ?? panic("a number in files.txt that is none")
}

fn zz_parts(h: str) -> [str] {
    return if h == "" { [] } else { h.split(",") }
}

/// How many variations a file of n bytes has.
fn zz_count(n: i64) -> i64 {
    return 1 + n.min(96) + 8 + 5 * n.min(24) + 120
}

/// The file itself; cut, at every length or at 96 of them; with one or five
/// stray bytes of four kinds; its first 24 bytes as 0, 1, 127, 128 and 255;
/// and 120 times with one byte changed.
fn zz_vary(d: [i64], k: i64) -> [i64] {
    let n = d.len()
    if k == 0 {
        return d
    }
    var j = k - 1
    let cuts = n.min(96)
    if j < cuts {
        return d.slice(0, j * n / cuts)
    }
    j = j - cuts
    var out = d
    if j < 8 {
        for _i in 0..(1 + j % 2 * 4) {
            out.push([0, 10, 80, 255][j / 2])
        }
        return out
    }
    j = j - 8
    let head = n.min(24)
    if j < 5 * head {
        out[j / 5] = [0, 1, 127, 128, 255][j % 5]
        return out
    }
    var s = (j * 2654435761 + n * 40503 + 12345) % 4294967296
    s = (s * 1103515245 + 12345) % 2147483648
    let at = (s / 65536 * 32768 + s % 32768) % n
    s = (s * 1103515245 + 12345) % 2147483648
    out[at] = s / 4096 % 256
    return out
}

'''

MAIN = '''fn main() / {io} {
    let rows = (read_file(args()[0]) ?? panic("no files")).split("\\n")
    var row = zz_int(args()[1])
    var k = zz_int(args()[2])
    let end = zz_int(args()[3])
    while row < end {
        let c = rows[row].split("|")
        let data = zz_list(c[zz_int(c[2])])
        let total = zz_count(data.len())
        while k < total {
            eprint("#{row} {k}")
            eprint(zz_call(c, bytes_of(zz_vary(data, k))))
            k = k + 1
        }
        k = 0
        row = row + 1
    }
    eprint("#end")
}
'''

PLANTED = '''/// Three faults: a reader that ends the program, one that never
/// ends and one that takes all the memory, each when the first byte is 255.
type PlantedError =
    | Cut()

fn first(data: bytes) -> i64 ! PlantedError {
    if data.len() < 4 {
        fail(Cut())
    }
    return data.at(0)
}

pub fn ends(data: bytes) -> i64 ! PlantedError {
    return if (try first(data)) == 255 { data.at(data.len()) } else { 1 }
}

pub fn hangs(data: bytes) -> i64 ! PlantedError {
    var n = try first(data)
    while n == 255 {
        n = n * 1
    }
    return n
}

pub fn grows(data: bytes) -> i64 ! PlantedError {
    var all: [i64] = [1]
    while (try first(data)) == 255 {
        all = all + all
    }
    return all.len()
}
'''


def parameters(text):
    "The parameters of a signature, as (name, type, inout)."
    out, depth, one = [], 0, ""
    for ch in text:
        depth += ch in "([{"
        depth -= ch in ")]}"
        if ch == "," and depth == 0:
            out.append(one)
            one = ""
        else:
            one += ch
    if one.strip():
        out.append(one)
    split = []
    for p in out:
        name, _, ty = p.partition(":")
        split.append((name.strip(), " ".join(ty.split()), "inout" in p.split()))
    return split


def signatures(source):
    "Every public function: name, whether it is generic, parameters, return type and whether it has an effect."
    for m in re.finditer(r"^pub fn (\w+)(\[[^\]]*\])?\(", source, re.M):
        i, depth = m.end(), 1
        while depth:
            depth += {"(": 1, ")": -1}.get(source[i], 0)
            i += 1
        rest = source[i:source.index("{", i)]
        ret = " ".join(rest.split("->", 1)[1].split()) if "->" in rest else ""
        yield m.group(1), bool(m.group(2)), parameters(source[m.end():i - 1]), ret.split(" / ")[0], "/" in rest


def readers(package):
    "The readers of a package: {name: (the types of its parameters, its return type)}."
    source = open(f"{PACKAGES}/{package}/src/main.gr").read()
    if re.search(r"^(pub )?fn main\(", source, re.M):
        return {}
    found = {}
    for name, generic, par, ret, effect in signatures(source):
        types = [t for _, t, _ in par]
        if generic or effect or any(t not in SIMPLE or io for _, t, io in par):
            continue
        if "bytes" in types and ("!" in ret or ret.startswith("Option")):
            found[name] = (types, ret)
    return found


def argument(ty, text):
    return {"bytes": "zz_bytes(%s)", "str": "zz_bytes(%s).to_str()", "i64": "zz_int(%s)",
            "bool": '(%s == "true")', "f64": "(%s.parse_float() ?? 0.0)",
            "[bytes]": "zz_parts(%s).map(|x| zz_bytes(x))",
            "[str]": "zz_parts(%s).map(|x| zz_bytes(x).to_str())",
            "[i64]": "zz_parts(%s).map(|x| zz_int(x))"}.get(ty, "zz_int(%s) as " + ty) % text


def manifest(package):
    text = open(f"{PACKAGES}/{package}/grasm.toml").read()
    return [re.search(rf'^{key} = "(.*)"', text, re.M).group(1) for key in ("name", "version")]


def build(rows, where, name):
    "One program that holds every row's reader. None if it does not build."
    d = f"{where}/{name}"
    os.makedirs(d + "/src", exist_ok=True)
    toml = '[package]\nname = "zz_damaged"\nversion = "1.0.0"\ncapabilities = ["io"]\n'
    imports, body = [], "fn zz_call(c: [str], d: bytes) -> str {\n    return match c[0] + \".\" + c[1] {\n"
    calls = ""
    for i, (package, fn, x, args) in enumerate(rows):
        types, ret = readers(package)[fn]
        module, version = manifest(package)
        if module not in imports:
            imports.append(module)
            toml += f'\n[dependencies.{module}]\npath = "{PACKAGES}/{package}"\nversion = "^{version}"\n'
        given = ", ".join("d" if k + 3 == x else argument(t, f"c[{k + 3}]") for k, t in enumerate(types))
        good, bad = ("Some", "None") if ret.startswith("Option") and "!" not in ret else ("Ok", "Err")
        bad += "(_e)" if bad == "Err" else ""
        calls += (f"fn zz_f{i}({'c' if 'c[' in given else '_c'}: [str], d: bytes) -> str {{\n    return match {module}.{fn}({given}) {{\n"
                  f"        {good}(_v) -> \"+\"\n        {bad} -> \"-\"\n    }}\n}}\n\n")
        body += f'        "{package}.{fn}" -> zz_f{i}(c, d)\n'
    body += '        _ -> "?"\n    }\n}\n\n'
    open(d + "/grasm.toml", "w").write(toml)
    open(d + "/src/main.gr", "w").write("".join(f"import {m}\n" for m in imports) + PRELUDE + calls + body + MAIN)
    r = subprocess.run([GRASM, "build", d + "/src/main.gr", "--native", "-o", d + "/program"],
                       capture_output=True, text=True)
    if r.returncode or not os.path.exists(d + "/program"):
        print(f"{name}: the program does not build:", (r.stdout + r.stderr)[:2000])
        return None
    return d + "/program"


def held(pid):
    "How much memory a process holds."
    try:
        with open(f"/proc/{pid}/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, IndexError, ValueError):
        r = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True)
        return int(r.stdout.strip() or 0) * 1024


def go(program, files, first, last, silence, answers, ends):
    "Every variation of the rows from first up to last, started again behind each one that ends it."
    row, k = first, 0
    log = f"{files}.{first}.log"
    while row < last:
        with open(log, "wb") as out:
            p = subprocess.Popen([program, files, str(row), str(k), str(last)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=out)
        size, since, how = -1, time.time(), None
        while p.poll() is None:
            time.sleep(0.05)
            now = os.path.getsize(log)
            if now != size:
                size, since = now, time.time()
            if held(p.pid) > MEMORY:
                how = "took more than a gigabyte"
            elif time.time() - since > silence:
                how = f"was silent for {silence:g} seconds"
            if how:
                p.kill()
                p.wait()
                break
        at, said, done = None, "", False
        for line in open(log, errors="replace"):
            line = line.rstrip("\n")
            if line == "#end":
                done = True
            elif re.fullmatch(r"#\d+ \d+", line):
                at, said = tuple(int(x) for x in line[1:].split()), ""
            elif line in ("+", "-", "?") and at:
                answers[at] = line
            elif line:
                said = said or line
        if done and p.returncode == 0:
            break
        if at is None:
            ends.append((row, k, "ended before it began: " + said))
            return
        ends.append((*at, how or f"ended the program (exit {p.returncode}): {said[:160]}"))
        row, k = at[0], at[1] + 1
    os.unlink(log)


def variations(n):
    "zz_count."
    return 1 + min(n, 96) + 8 + 5 * min(n, 24) + 120


def sweep(rows, where, name, silence=SILENCE):
    "(answers, ends), each by row and variation; None if a program does not build."
    # One program for each worker, as one alone for all would build for a minute.
    answers, ends, whole = {}, [], []
    parts = min(len(rows), WORKERS)

    def part(n):
        mine = rows[n::parts]
        program = build(mine, where, f"{name}{n}")
        if not program:
            return
        files = f"{where}/{name}{n}/files"
        open(files, "w").write("".join("|".join([p, f, str(x)] + args) + "\n" for p, f, x, args in mine))
        got, over = {}, []
        go(program, files, 0, len(mine), silence, got, over)
        answers.update({(n + parts * r, k): a for (r, k), a in got.items()})
        ends.extend((n + parts * r, k, how) for r, k, how in over)
        whole.append(n)

    with ThreadPoolExecutor(WORKERS) as pool:
        for f in [pool.submit(part, n) for n in range(parts)]:
            f.result()
    return (answers, sorted(ends)) if len(whole) == parts else None


def controls(where):
    "The three planted faults, each to be caught once, as what it is."
    global PACKAGES
    mine, PACKAGES = PACKAGES, where + "/planted"
    d = PACKAGES + "/planted"
    os.makedirs(d + "/src")
    open(d + "/grasm.toml", "w").write('[package]\nname = "planted"\nversion = "1.0.0"\ncapabilities = []\n')
    open(d + "/src/main.gr", "w").write(PLANTED)
    rows = [("planted", f, 3, ["00010203"]) for f in ("ends", "hangs", "grows")]
    got = sweep(rows, where, "controls", silence=3)
    PACKAGES = mine
    if not got:
        return 0
    # The first byte as 255 is the fifth of the variations of the head.
    k = 1 + 4 + 8 + 4
    caught = 0
    for i, (fn, kind) in enumerate((("ends", "ended the program"), ("hangs", "was silent"), ("grows", "took more"))):
        mine = [e for e in got[1] if e[0] == i]
        if any(e[1] == k for e in mine) and all(e[2].startswith(kind) for e in mine) and len(mine) < 4:
            caught += 1
        else:
            print(f"the planted reader `{fn}` was not caught as it should be:", mine)
    return caught


def main():
    began = time.time()
    rows = []
    for line in open(FILES):
        if line.strip() and not line.startswith("#"):
            package, fn, x, *args = line.rstrip("\n").split("|")
            rows.append((package, fn, int(x), args))
    only = sys.argv[2:] if sys.argv[1:2] == ["--only"] else None
    wrong = []
    have = {p for p in sorted(os.listdir(PACKAGES)) if os.path.exists(f"{PACKAGES}/{p}/src/main.gr") and readers(p)}
    covered = {r[0] for r in rows}
    for p in sorted(have - covered - set(UNCOVERED)):
        wrong.append(f"{p} reads bytes ({', '.join(readers(p))}) and has neither a file nor a reason in UNCOVERED")
    for p in sorted(set(UNCOVERED) - (have - covered)):
        wrong.append(f"{p} stands in UNCOVERED and has a file, or no reader")
    for p, fn, _, _ in rows:
        if not os.path.exists(f"{PACKAGES}/{p}") or fn not in readers(p):
            sys.exit(f"{p}.{fn} is in files.txt and is no reader")
    if only:
        rows = [r for r in rows if r[0] in only]
    elif len(covered) < FLOOR:
        wrong.append(f"{len(covered)} packages covered, and the floor is {FLOOR}")
    with tempfile.TemporaryDirectory() as where:
        got = sweep(rows, where, "damaged")
        if not got:
            sys.exit(1)
        answers, ends = got
        caught = controls(where)
    lost = {(r, k) for r, k, _ in ends}
    for i, (p, fn, x, args) in enumerate(rows):
        for r, k, how in ends:
            if r == i:
                wrong.append(f"{p}.{fn}, variation {k}: {how}")
        if answers.get((i, 0)) != "+" and (i, 0) not in lost:
            wrong.append(f"{p}.{fn} does not accept its good file")
        missing = [k for k in range(variations(len(args[x - 3]) // 2)) if (i, k) not in answers and (i, k) not in lost]
        if missing:
            wrong.append(f"{p}.{fn}: {len(missing)} variations without an answer, the first {missing[0]}")
    print(*wrong, sep="\n", end="\n" if wrong else "")
    print("not covered:", ", ".join(f"{p} ({why})" for p, why in sorted(UNCOVERED.items())))
    refused = sum(a == "-" for a in answers.values())
    print(f"packages: {len({r[0] for r in rows})}   variations: {len(answers)}   refused: {refused}   "
          f"ended: {len(ends)}   controls caught: {caught} of 3   {time.time() - began:.0f} s")
    sys.exit(1 if wrong or caught != 3 or not answers else 0)


if __name__ == "__main__":
    main()
