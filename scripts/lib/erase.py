"""What a type written down makes known early, taken away
(scripts/erasetest.sh; docs/self-hosting.md §6.105).

    python3 scripts/lib/erase.py [--floor N] CHECKER... < FILES

FILES are paths from the checkout's root, or absolute.

Each program of FILES is checked as it stands, and again once for every `let`
or `var` in it whose type is written, with that type gone: `var xs: [str] = []`
becomes `var xs = []`. Then the checker has to find the type out, often only
after the name was used. What it says of the second program must be

  * the first's TIR, but for the places in it: the same program;
  * a refusal, where the first is refused;
  * a refusal that says a type is not known;

or the name has another type now (`let n: u8 = 1` without its type is an
`i64`), or its value has to have one written, which is another program. An erased program that is accepted where the
written one is refused gets its type back as the checker found it: when that
one is refused too, the checker let a wrong program through, and this fails.

An erased program whose written one is refused is not compared, only held to
that; which files those are is said. `--floor` is the least number that must
have been compared with a written one that is accepted.

The erased program has to stand where its file stands, or what it imports is
not found and both are refused. So the files are copied, with every module and
manifest beside them, into a tree of this run, one for each worker.

A CHECKER is a command that answers `tir FILE`.
"""

import concurrent.futures
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile

WORKERS = 2
LET = re.compile(r"\b(let|var)([ \t]+)([a-z_][A-Za-z0-9_]*)[ \t]*:")
PLACE = re.compile(r"@\d+:\d+")
# The name of a `_` holds its place too.
WILD = re.compile(r"(\\u0001wild)\d+")
# Where a module's places begin, which is after the text of those before it.
BASE = re.compile(r'^(\(file .*) \d+(\)?)$', re.M)
# What a refusal says when a type is not known.
OPEN = re.compile(r"not determined by anything|undetermined|nothing says what|`_`|before its type is known|cannot tell what|not settled after|[`\[(<, ]_[`\]),> ]")
# What it says when the written type gave a value its type, which it has not
# without: a number that is no `i64`, a value that can fail held as one, a
# closure that can. An actor's field has to have one.
OTHER = re.compile(r"this literal is too large for `i64`|expected `\[?[iuf]\d+\]?`, found `\[?[if]64\]?`|must return `[iu]\d+` but its body produces `i64`|this expression can fail \u2014 its error must be handled|`fail` used in a function that declares no error type|`\?\?` needs an `Option` or a fallible value on the left|expected `:` but found `=`")


def masked(src):
    """The text with strings and comments blanked, of the same length."""
    out = list(src)
    i, n = 0, len(src)
    while i < n:
        if src.startswith("//", i):
            while i < n and src[i] != "\n":
                out[i] = " "
                i += 1
        elif src[i] == '"':
            out[i] = " "
            i += 1
            while i < n and src[i] != '"':
                step = 2 if src[i] == "\\" else 1
                for k in range(i, min(i + step, n)):
                    if out[k] != "\n":
                        out[k] = " "
                i += step
            if i < n:
                out[i] = " "
            i += 1
        else:
            i += 1
    return "".join(out)


def written(src):
    """(name, start of `: T`, its end) of each written `let` and `var`."""
    text = masked(src)
    for m in LET.finditer(text):
        i, depth = m.end(), 0
        while i < len(text):
            ch = text[i]
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
                if depth < 0:
                    break
            elif ch == "=" and depth == 0:
                break
            elif ch == "\n" and depth == 0:
                break
            i += 1
        if i < len(text) and text[i] == "=" and text[i + 1 : i + 2] != "=":
            yield m.group(3), m.end() - 1, i


def parse(text, i):
    """One s-expression of a TIR line at `i`, as nested lists."""
    if text[i] != "(":
        j = i
        while j < len(text) and text[j] not in " )\n":
            if text[j] == '"':
                j = text.index('"', j + 1)
            j += 1
        return text[i:j], j
    out = []
    i += 1
    while text[i] != ")":
        if text[i] in " \n":
            i += 1
            continue
        x, i = parse(text, i)
        out.append(x)
    return out, i + 1


def spelled(x):
    """A TIR type as a program writes it, or None."""
    if isinstance(x, str):
        return x if re.fullmatch(r"[a-z][a-z0-9]*", x) and x != "unit" else None
    if not x or not isinstance(x[0], str):
        return None
    parts = [spelled(y) for y in x[1:]]
    if x[0] == "named":
        parts = parts[1:]
        name = x[1].strip('"') if isinstance(x[1], str) else ""
        if None in parts or not re.fullmatch(r"\w+", name):
            return None
        return name + ("[" + ", ".join(parts) + "]" if parts else "")
    if x[0] == "fn":
        if len(x) < 4 or not isinstance(x[1], list):
            return None
        takes = [spelled(y) for y in x[1]]
        gives = "()" if x[2] == "unit" else spelled(x[2])
        if None in takes or gives is None:
            return None
        return "fn(" + ", ".join(takes) + ") -> " + gives
    if None in parts:
        return None
    if x[0] == "list" and len(parts) == 1:
        return "[" + parts[0] + "]"
    if x[0] == "map" and len(parts) == 2:
        return f"Map[{parts[0]}, {parts[1]}]"
    if x[0] == "ref" and len(parts) == 1:
        return "ref " + parts[0]
    if x[0] == "tuple" and len(parts) > 1:
        return "(" + ", ".join(parts) + ")"
    if x[0] == "fallible" and len(parts) == 2:
        return parts[0] + " ! " + parts[1]
    return None

# A value that is a number and nothing else: without the written type it is an
# `i64` or an `f64`, and may not be put beside what it was put beside.
NUMBER = re.compile(r"\s*=\s*-?\d[\d_.]*[ \t]*\n")


def bound(tir, name, nth):
    """The type the `nth` `let` of `name` has in `tir`: as TIR, or None."""
    seen = 0
    for m in re.finditer(r'\((?:let|const) (?:\d+ )?"(?:[\w.]+::)?' + re.escape(name) + r'" (?:(?:let|var) )?', tir):
        if seen == nth:
            return parse(tir, m.end())[0]
        seen += 1
    return None


def ask(checker, path):
    try:
        r = subprocess.run([checker, "tir", path], capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        return None, "it does not end within a minute"
    said = (r.stdout + r.stderr).decode("utf-8", "replace")
    if r.returncode == 0:
        return BASE.sub(r"\1\2", WILD.sub(r"\1", PLACE.sub("@", said))).replace(path, "F"), ""
    lines = [x for x in said.split("\n") if "error: " in x]
    if r.returncode not in (1, 2) or not lines:
        return None, f"exit {r.returncode}: {said[:200]}"
    return "", lines[0].replace(path, "F")


def judge(checker, path, src, name, a, b, nth, first):
    put = lambda text: open(path, "w", encoding="utf-8").write(text)
    bare = src[:a] + " " + src[b:]
    try:
        put(bare)
        tir, said = ask(checker, path)
        was, was_said = first
        if tir is None:
            return "BAD", "erased: " + said
        if tir == "":
            if was == "":
                return "not compared", ""
            if OPEN.search(said):
                return "open", ""
            if NUMBER.match(src, b) and re.search(r"expected `\w+`, found `\w+`", said):
                return "another type", ""
            return ("another type", "") if OTHER.search(said) else ("BAD", "refused without the type: " + said)
        if tir == was:
            return "same", ""
        found = bound(tir, name, nth)
        if was != "":
            before = bound(was, name, nth)
            if found is None or before is None:
                return "BAD", f"accepted with another TIR, and no `let {name}` in it"
            if found != before:
                return "another type", ""
            return "BAD", "the name has the same type and the program another TIR"
        # Refused as it is written, accepted without: with the type the
        # checker found written there, it must be accepted too.
        if re.search(r"'row', '", str(found)):
            # What a function performs cannot be written in its type.
            return "another type", ""
        text = spelled(found) if found is not None else None
        if text is None:
            return "not spelled", f"{found}: {was_said}"
        put(src[:a] + ": " + text + " " + src[b:])
        again, why = ask(checker, path)
        if again is None:
            return "BAD", "with its type found: " + why
        if again == "":
            return "BAD", f"accepted without the type, refused with `{text}` written: {why}"
        return "another type", ""
    finally:
        put(src)


def tree(work, k, files):
    """The checkout's modules and manifests again, and `files` that are not in
    it, for worker `k`: where each file is there."""
    root = os.path.join(work, f"tree{k}")
    # All of them: a tool imports from `compiler`, and is refused, before and
    # after, where that is not.
    listed = subprocess.run(["git", "ls-files", "-z", "--", "*.gr", "*.toml", "*.lock"], capture_output=True, check=True).stdout.decode()
    for f in listed.split("\0"):
        if os.path.isfile(f):
            to = os.path.join(root, f)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            shutil.copyfile(f, to)
    at = {}
    for i, f in enumerate(files):
        at[f] = os.path.join(root, f) if not os.path.isabs(f) else os.path.join(root, f"single{i}.gr")
        if not os.path.exists(at[f]):
            os.makedirs(os.path.dirname(at[f]), exist_ok=True)
            shutil.copyfile(f, at[f])
    return at


def main(argv):
    floor = 0
    if argv[:1] == ["--floor"]:
        floor, argv = int(argv[1]), argv[2:]
    files = [x for x in sys.stdin.read().split("\n") if x]
    texts = {}
    for f in files:
        with open(f, encoding="utf-8", errors="replace", newline="") as h:
            texts[f] = h.read()
    files = [f for f in files if any(True for _ in written(texts[f]))]
    failed = False
    with tempfile.TemporaryDirectory() as work, concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        trees = queue.Queue()
        for k in range(WORKERS):
            trees.put(tree(work, k, files))

        def whole(checker, f):
            """What the checker says of each erasure in one file."""
            at = trees.get()
            try:
                src, path = texts[f], at[f]
                first = ask(checker, path)
                text, out = masked(src), []
                for name, a, b in written(src):
                    nth = len(re.findall(r"\b(?:let|var)[ \t]+" + re.escape(name) + r"\b", text[:a])) - 1
                    line = src.count("\n", 0, a) + 1
                    if first[0] is None:
                        out.append((name, line, "BAD", "as written: " + first[1]))
                    else:
                        out.append((name, line, *judge(checker, path, src, name, a, b, nth, first)))
                return out
            finally:
                trees.put(at)

        for checker in argv:
            told = {}
            refused = []
            for f, out in zip(files, pool.map(lambda f: whole(checker, f), files)):
                for name, line, kind, why in out:
                    told[kind] = told.get(kind, 0) + 1
                    if kind in ("BAD", "not spelled"):
                        print(f"{kind}: {f}:{line} `{name}`: {why}")
                if any(kind == "not compared" for _, _, kind, _ in out):
                    refused.append(f)
            total = sum(told.values())
            compared = total - told.get("not compared", 0)
            print(f"not compared, refused as written, {len(refused)} files: " + " ".join(os.path.basename(f) for f in refused))
            print(f"{os.path.basename(checker)}: {total} types erased, {compared} compared: " + ", ".join(f"{told[k]} {k}" for k in sorted(told)))
            if told.get("BAD") or compared < floor:
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
