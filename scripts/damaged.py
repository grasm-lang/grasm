#!/usr/bin/env python3
"""Damaged files against every function of a package that takes bytes.

That is each public function with a parameter of type `bytes` that can be
called with what a file here can hold: bytes, texts, numbers, truth values,
lists of them, and what another function of the package makes of the same file.
Each has a small good file (scripts/lib/damaged_files.txt). It must accept the
file, where it can refuse one, and must come back from the file damaged: cut
short, with stray bytes after it, with each of its first bytes as 0, 1, 127,
128 and 255, and with one byte changed at places a fixed seed chooses. What it
answers is its own affair; the packages' own gates compare that with the real
programs. Here it has to answer: a program that ends, one that is silent for 20
seconds and one that holds more than a gigabyte are failures, each named with
the function and the variation, and the run goes on behind it. A row that ends
in `few` takes every twelfth variation. One that ends in `once` is a file made
to harm, which once took all the memory or had no end: it is read as it is, any
answer will do, and the program may hold 400 MB over it.

The gate cannot pass on nothing. Every function that takes bytes has a file, or
a reason: it stands in UNCOVERED below, or its parameters give it (it is
generic, has an effect, changes an argument, takes a type of its own, or takes
bytes only in a list). `--uncovered` names each of those with its reason. The
number of functions with a file has a floor; every variation must be answered;
and the same run is made over a package written here that ends, hangs and takes
memory on one variation each, which it has to catch, by name and kind.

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
# A program of a quarter of the packages takes longer to build than four of a
# sixteenth each.
PROGRAMS = 6 * WORKERS
FLOOR = 1270
SILENCE = float(os.environ.get("DAMAGED_SILENCE", "20"))
MEMORY = 1 << 30
ONCE = 400_000_000

# Functions that take bytes, could be called here and are not, and why.
UNCOVERED = {
    **dict.fromkeys("blowfish.decrypt_block blowfish.encrypt_block cast5.decrypt_block cast5.encrypt_block chacha20.block chacha20.hchacha ed25519.clamp ed25519.scalar_mult_base p256.from_bytes poly1305.start tls13.record_nonce x25519.clamp x25519.expand x25519.public_key x25519.scalarmult x448.clamp x448.public_key aes.encrypt_block aes.expand_key aes.new_cipher aes.encrypt_with aes.decrypt_with aes.ctr_with aes.gcm_seal_with aes.gcm_open_with age.public_of".split(),
                    "takes a key, a block or a number of one length, and ends on another"),
    **dict.fromkeys("crc32.update crc32.of_table crc64.update crc64.of_table oggpage.crc topiclog.encode_with".split(),
                    "takes a table of 256 numbers from the caller"),
    **dict.fromkeys("crc32.from_bytes crc64.from_bytes goquote.decode_rune mpls.decode_entry ospf.lsa_header sdlevent.decode sdlevent.i32_at sdlevent.kind_of sdlevent.u32_at".split(),
                    "reads at a place that the caller has held against the length"),
    **dict.fromkeys("ospf.lsa_checksum".split(),
                    "takes an LSA of the caller's own, which has its header"),
    **dict.fromkeys("krb5kdf.nfold".split(),
                    "folds nothing out of no bytes"),
    **dict.fromkeys("termios.raw_of".split(),
                    "takes the kernel's own structure"),
    **dict.fromkeys("pcframe.from_gray pcframe.from_rgb".split(),
                    "takes as many pixels as the size it is given"),
    **dict.fromkeys("proxyproto.render_ip".split(),
                    "takes an address of 4 or 16 bytes"),
    **dict.fromkeys("scrypt.derive_default".split(),
                    "takes its own gigabyte, whatever it is given"),
    **dict.fromkeys("ecdsa.sign ecdsa.sign_message mldsa.sign mldsa.sign_internal slhdsa.sign slhdsa.sign_internal slhdsa.sign_prehashed".split(),
                    "signs with the caller's own key, which takes up to seconds"),
    **dict.fromkeys("dsa.params".split(),
                    "takes three numbers of a thousand bits that fit one another; `dsa.verify` is in pubkey_diff"),
    **dict.fromkeys("codesig.linker_sign codesig.linker_sign_limit".split(),
                    "signs the caller's own file, as the linker does; b42_diff and the linker's gates read the result"),
    **dict.fromkeys("csreq.decompile_set".split(),
                    "b45_diff has the requirements of real programs"),
    **dict.fromkeys("encpkcs8.decrypt_pem".split(),
                    "is encpkcs8.decrypt behind a PEM reader, and both of them have files"),
    **dict.fromkeys("tlsverify.verify".split(),
                    "needs a chain that is valid on the day; tlschain and tlscontrols hold it against damaged ones"),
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
        let total = if c[c.len() - 1] == "once" { 1 } else { zz_count(data.len()) }
        let step = if c[c.len() - 1] == "few" { 12 } else { 1 }
        while k < total {
            eprint("#{row} {k}")
            eprint(zz_call(c, bytes_of(zz_vary(data, k))))
            k = k + step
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


def functions_of(package):
    "The public functions: {name: (the types of its parameters, its return type, why it cannot be called here or None)}."
    source = open(f"{PACKAGES}/{package}/src/main.gr").read()
    if re.search(r"^(pub )?fn main\(", source, re.M):
        return {}
    found = {}
    for name, generic, par, ret, effect in signatures(source):
        types = [t for _, t, _ in par]
        odd = [t for t in types if t not in SIMPLE]
        why = ("is generic" if generic else "has an effect" if effect else "changes an argument" if any(io for *_, io in par)
               else f"takes a {odd[0]}" if odd else "takes no bytes but in a list" if "bytes" not in types else None)
        found[name] = (types, ret, why)
    return found


def takers(package):
    "Those of them that take bytes."
    return {fn: of for fn, of in functions_of(package).items() if any(re.search(r"\bbytes\b", t) for t in of[0])}


def refuses(ret):
    "The patterns of a good and a bad answer, or None for a function that has no bad one."
    if "!" in ret:
        return "Ok", "Err(_e)"
    return ("Some", "None") if ret.startswith("Option") else None


def argument(ty, text):
    return {"bytes": "zz_bytes(%s)", "str": "zz_bytes(%s).to_str()", "i64": "zz_int(%s)",
            "bool": '(%s == "true")', "f64": "(%s.parse_float() ?? 0.0)",
            "[bytes]": "zz_parts(%s).map(|x| zz_bytes(x))",
            "[str]": "zz_parts(%s).map(|x| zz_bytes(x).to_str())",
            "[i64]": "zz_parts(%s).map(|x| zz_int(x))"}.get(ty, "zz_int(%s) as " + ty) % text


def unpacked(field):
    "A field with each {00*128} written out: bytes and how many times they stand there."
    return re.sub(r"\{([0-9a-f]+)\*(\d+)\}", lambda m: m[1] * int(m[2]), field)


def manifest(package):
    text = open(f"{PACKAGES}/{package}/grasm.toml").read()
    return [re.search(rf'^{key} = "(.*)"', text, re.M).group(1) for key in ("name", "version")]


def build(rows, where, name):
    "One program that holds every row's reader. None if it does not build."
    d = f"{where}/{name}"
    os.makedirs(d + "/src", exist_ok=True)
    toml = '[package]\nname = "zz_damaged"\nversion = "1.0.0"\ncapabilities = ["io"]\n'
    imports, body = [], "fn zz_call(c: [str], d: bytes) -> str {\n    return match c[0] + \".\" + c[1] {\n"
    calls, known = "", {}
    for package, fn, x, args in rows:
        # A value of the package's own, made of the same bytes: @function.
        made = tuple((k, a[1:]) for k, a in enumerate(args) if a.startswith("@"))
        if known.setdefault((package, fn), (x, made)) != (x, made):
            sys.exit(f"{package}.{fn} has two files that are called in different ways")
        if f'"{package}.{fn}" ->' in body:
            continue
        i = len(known)
        functions = functions_of(package)
        types, ret, _ = functions[fn]
        module, version = manifest(package)
        if module not in imports:
            imports.append(module)
            toml += f'\n[dependencies.{module}]\npath = "{PACKAGES}/{package}"\nversion = "^{version}"\n'
        given = ", ".join("d" if k + 3 == x else f"m{k}" if (k, args[k][1:]) in made else argument(t, f"c[{k + 3}]") for k, t in enumerate(types))
        calls += f"fn zz_f{i}({'c' if 'c[' in given else '_c'}: [str], d: bytes) -> str {{\n"
        for k, maker in made:
            way = refuses(functions[maker][1])
            calls += (f"    let m{k} = match {module}.{maker}(d) {{\n        {way[0]}(v) -> v\n        {way[1]} -> return \"-\"\n    }}\n"
                      if way else f"    let m{k} = {module}.{maker}(d)\n")
        way = refuses(ret)
        calls += (f"    return match {module}.{fn}({given}) {{\n        {way[0]}(_v) -> \"+\"\n        {way[1]} -> \"-\"\n    }}\n}}\n\n"
                  if way else f"    let _v = {module}.{fn}({given})\n    return \"+\"\n}}\n\n")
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


def go(program, files, first, last, silence, answers, ends, steps, most=MEMORY):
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
            if held(p.pid) > most:
                how = "took more than a gigabyte" if most == MEMORY else "took more than 400 MB over a small file made to harm"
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
        row, k = at[0], at[1] + steps[at[0]]
    os.unlink(log)


def variations(args, x):
    "Those of a row: the first alone, every twelfth, or zz_count of them."
    if args[-1] == "once":
        return [0]
    n = len(args[x - 3]) // 2
    total = 1 + min(n, 96) + 8 + 5 * min(n, 24) + 120
    return range(0, total, 12 if args[-1] == "few" else 1)


def share(rows):
    "The rows for each worker, every package's in one place."
    of = {}
    for r, row in enumerate(rows):
        of.setdefault(row[0], []).append(r)
    shares = [[] for _ in range(min(len(of), PROGRAMS))]
    for mine in sorted(of.values(), key=len, reverse=True):
        min(shares, key=len).extend(mine)
    return shares


def sweep(rows, where, name, silence=SILENCE):
    "(answers, ends), each by row and variation; None if a program does not build."
    answers, ends, whole = {}, [], []
    shares = share(rows)
    parts = len(shares)

    def part(n):
        mine = [rows[r] for r in shares[n]]
        program = build(mine, where, f"{name}{n}")
        if not program:
            return
        files = f"{where}/{name}{n}/files"
        open(files, "w").write("".join("|".join([p, f, str(x)] + args) + "\n" for p, f, x, args in mine))
        got, over = {}, []
        steps = [12 if args[-1] == "few" else 1 for *_, args in mine]
        # Each file made to harm has a process of its own, as one keeps memory.
        alone = [r for r, (*_, args) in enumerate(mine) if args[-1] == "once"]
        for a, b in zip([-1] + alone, alone + [len(mine)]):
            if a + 1 < b:
                go(program, files, a + 1, b, silence, got, over, steps)
            if b < len(mine):
                go(program, files, b, b + 1, silence, got, over, steps, ONCE)
        answers.update({(shares[n][r], k): a for (r, k), a in got.items()})
        ends.extend((shares[n][r], k, how) for r, k, how in over)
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
            rows.append((package, fn, int(x), [unpacked(a) for a in args]))
    only = sys.argv[2:] if sys.argv[1:2] == ["--only"] else None
    wrong = []
    every = {p: takers(p) for p in sorted(os.listdir(PACKAGES)) if os.path.exists(f"{PACKAGES}/{p}/src/main.gr")}
    covered = {(r[0], r[1]) for r in rows}
    left = {}
    for p, functions in every.items():
        for fn, (_, _, why) in functions.items():
            given = UNCOVERED.get(f"{p}.{fn}")
            if (p, fn) in covered:
                if given:
                    wrong.append(f"{p}.{fn} stands in UNCOVERED and has a file")
            elif given or why:
                left[f"{p}.{fn}"] = given or why
            else:
                wrong.append(f"{p}.{fn} takes bytes and has neither a file nor a reason in UNCOVERED")
    for name in sorted(set(UNCOVERED) - {f"{p}.{fn}" for p in every for fn in every[p]}):
        wrong.append(f"{name} stands in UNCOVERED and is no function that takes bytes")
    for p, fn in sorted(covered):
        if p not in every or fn not in functions_of(p):
            sys.exit(f"{p}.{fn} is in {FILES} and is no public function")
    if sys.argv[1:] == ["--uncovered"]:
        print(*(f"{name}: {why}" for name, why in left.items()), sep="\n")
        sys.exit(0)
    if only:
        rows = [r for r in rows if r[0] in only]
    elif len(covered) < FLOOR:
        wrong.append(f"{len(covered)} functions covered, and the floor is {FLOOR}")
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
        if answers.get((i, 0)) != "+" and (i, 0) not in lost and args[-1] != "once":
            wrong.append(f"{p}.{fn} does not accept its good file")
        missing = [k for k in variations(args, x) if (i, k) not in answers and (i, k) not in lost]
        if missing:
            wrong.append(f"{p}.{fn}: {len(missing)} variations without an answer, the first {missing[0]}")
    print(*wrong, sep="\n", end="\n" if wrong else "")
    of = {}
    for why in left.values():
        why = "takes a type of its own" if why.startswith("takes a ") else why if why in ("is generic", "has an effect", "changes an argument", "takes no bytes but in a list") else "a reason of its own"
        of[why] = of.get(why, 0) + 1
    print(f"not covered: {len(left)} functions ({', '.join(f'{why}: {n}' for why, n in sorted(of.items()))}); --uncovered names them")
    refused = sum(a == "-" for a in answers.values())
    print(f"packages: {len({r[0] for r in rows})}   functions: {len({(r[0], r[1]) for r in rows})}   variations: {len(answers)}   refused: {refused}   "
          f"ended: {len(ends)}   controls caught: {caught} of 3   {time.time() - began:.0f} s")
    sys.exit(1 if wrong or caught != 3 or not answers else 0)


if __name__ == "__main__":
    main()
