#!/usr/bin/env python3
"""Edit sessions for `scripts/clidiff.sh`'s `lspedit` section
(docs/self-hosting.md §6.27, step four).

    lspedits.py run <path.gr> <work> <rust> <grasm...> -- prints one line
    lspedits.py bound <work> <grasm...> -- <path.gr>...
    lspedits.py script <path.gr> <out>

`run` drives, step by step, one session of edits to a file -- the edits
`plan` chooses from the file's path -- with the Rust server (`<rust> lsp`)
and with the Grasm one (`<grasm...> lsp`, the command and its sandbox, run
with GRASM_LSP_VERIFY=1 and GRASM_LSP_STATS), and after every step compares
what the two answered -- the publishDiagnostics and the answers to a hover
and a definition -- byte for byte, and each with what a fresh Grasm server
(a new process, no switch set) answers when it opens the step's text. A path
under scripts/fixtures/lspedit/ is a package: it is copied into <work>, and
the steps also change its other modules on disk between two requests, which
only a server that asks the file system again sees. One line:

    same: S steps, D with a diagnostic, R modules reused, C checked, H alike
        but for the order of a hash-ordered "did you mean"
    DIFF: <what>

Between the two servers a "did you mean" with several candidates is compared
as a set: the Rust checker's order is its hash table's, another on every run
(docs/known-issues.md, S4); a fresh Grasm server's answer is compared byte for
byte.

`bound` opens each file in turn in one Grasm server and prints its stats'
"programs kept" and "parses kept". `script` writes the input of the memory
check's session on a file.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys


def frame(m):
    b = json.dumps(m, separators=(",", ":"), ensure_ascii=False).encode()
    return b"Content-Length: %d\r\n\r\n" % len(b) + b


def read_msg(f):
    n = None
    while True:
        line = f.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        if line.lower().startswith(b"content-length:"):
            n = int(line.split(b":")[1])
    if n is None:
        return None
    return f.read(n)


class Server:
    def __init__(self, cmd, env=None):
        self.p = subprocess.Popen(cmd + ["lsp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=env)
        self.nid = 0

    def send(self, m):
        self.p.stdin.write(frame(m))
        self.p.stdin.flush()

    def recv(self):
        return read_msg(self.p.stdout)

    def req(self, method, params):
        self.nid += 1
        self.send({"jsonrpc": "2.0", "id": self.nid, "method": method, "params": params})
        return self.recv()

    def note(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def close(self):
        try:
            self.req("shutdown", None)
            self.note("exit", None)
            self.p.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        err = self.p.stderr.read()
        rc = self.p.wait()
        return rc, err


def first_fn(text):
    return re.search(r"^(pub )?fn ([A-Za-z_][A-Za-z0-9_]*)[^\n]*\{\n", text, re.M)


def insert_first(text, stmt):
    m = first_fn(text)
    if not m:
        return None
    return text[:m.end()] + stmt + text[m.end():]


def edits(text):
    """Every kind of edit, by name: the text it makes, or None where the
    file has nothing to make it from."""
    out = {}
    out["body"] = insert_first(text, "    let zz_edit_body = 1\n")
    out["error"] = insert_first(text, "    let zz_edit_error: str = 1\n")
    out["closure"] = insert_first(text, "    let zz_edit_closure = |zz_q| zz_q + 1\n")
    out["effect"] = insert_first(text, "    let zz_edit_effect = tcp_listen(0)\n")
    m = re.search(r"\) -> i64 \{\n", text)
    out["ret"] = text[:m.start()] + ") -> str {\n" + text[m.end():] if m else None
    m = first_fn(text)
    out["rename"] = text[:m.start(2)] + m.group(2) + "_zz" + text[m.end(2):] if m else None
    m = re.search(r"^(pub )?fn [A-Za-z_][A-Za-z0-9_]*\(\)", text, re.M)
    out["param"] = text[:m.end() - 1] + "zz_p: i64)" + text[m.end():] if m else None
    m = re.search(r"^type ([A-Za-z_][A-Za-z0-9_]*) = \{", text, re.M)
    out["field"] = text[:m.end()] + " zz_f: i64," + text[m.end():] if m else None
    out["append"] = text + "\nfn zz_edit_append() -> i64 {\n    \"x\"\n}\n"
    out["unclosed"] = text[::-1].replace("}", "", 1)[::-1] if "}" in text else None
    out["comment"] = "// zz_edit_comment\n" + text
    return out


def plan(path, text, n):
    """The session's steps: `n` edits chosen from the path as seed, each
    from the original text, the original text between some, and the original
    text last."""
    rnd = random.Random(path)
    ed = edits(text)
    kinds = sorted(k for k, v in ed.items() if v is not None)
    rnd.shuffle(kinds)
    steps = []
    for k in kinds[:n]:
        steps.append((k, ed[k]))
        if rnd.random() < 0.3:
            steps.append(("original", text))
    steps.append(("original", text))
    return steps


def disk_steps(pkg):
    """A fixture package's steps on disk: for each other module, a body
    changed, a row changed (a `print` added), a signature changed, and back,
    as (name, file, new text)."""
    out = []
    for name in sorted(os.listdir(pkg)):
        if not name.endswith(".gr") or name == "main.gr":
            continue
        p = os.path.join(pkg, name)
        text = open(p, encoding="utf-8").read()
        b = insert_first(text, "    let zz_disk_body = 1\n")
        if b is not None:
            out.append(("disk-body " + name, p, b))
        e = insert_first(text, "    print(\"zz\")\n")
        if e is not None:
            out.append(("disk-effect " + name, p, e))
        m = re.search(r"\) -> i64 \{\n", text)
        if m:
            out.append(("disk-ret " + name, p, text[:m.start()] + ") -> str {\n" + text[m.end():]))
        out.append(("disk-back " + name, p, text))
    return out


def ask(server, uri, text):
    """The requests a step makes after its text: a hover and a definition on
    the first function's name."""
    m = first_fn(text)
    line, ch = (0, 0)
    if m:
        line = text.count("\n", 0, m.start(2))
        ch = m.start(2) - (text.rfind("\n", 0, m.start(2)) + 1)
    pos = {"textDocument": {"uri": uri}, "position": {"line": line, "character": ch}}
    return [server.req("textDocument/hover", pos), server.req("textDocument/definition", pos)]


MEAN = re.compile(rb"did you mean ((?:`[^`]+` or )+`[^`]+`)\?")


def unordered(b):
    """An answer with the candidates of every "did you mean ... or ...?" put
    in order: the Rust checker lists them in its import table's hash order,
    another on every run (docs/known-issues.md, S4), so between the two
    servers only the set can be compared."""
    if b is None:
        return None
    return MEAN.sub(lambda m: b"did you mean " + b" or ".join(sorted(m.group(1).split(b" or "))) + b"?", b)


def strip_id(b):
    """A response without its id, which differs between sessions."""
    if b is None:
        return None
    j = json.loads(b)
    j.pop("id", None)
    return json.dumps(j, sort_keys=True).encode()


def fresh(grasm, uri, text):
    s = Server(grasm, env=clean_env())
    s.req("initialize", {})
    s.note("textDocument/didOpen", {"textDocument": {"uri": uri, "text": text}})
    d = s.recv()
    a = ask(s, uri, text)
    rc, err = s.close()
    return [d] + a, rc, err


def clean_env():
    e = dict(os.environ)
    e.pop("GRASM_LSP_VERIFY", None)
    e.pop("GRASM_LSP_STATS", None)
    return e


def run(path, work, rust, grasm):
    try:
        return run_steps(path, work, rust, grasm)
    except (BrokenPipeError, ConnectionResetError, TypeError, ValueError) as e:
        err = ""
        for sv in G_SERVER:
            # A write that failed leaves bytes behind to be flushed when the
            # driver ends; closing now drops them.
            if sv is not None:
                try:
                    sv.p.stdin.close()
                except OSError:
                    pass
        g = G_SERVER[0]
        if g is not None:
            try:
                g.p.kill()
                err = g.p.stderr.read().decode(errors="replace").strip()
            except OSError:
                pass
        r = G_SERVER[1]
        if r is not None:
            try:
                r.p.kill()
                r.p.wait()
            except OSError:
                pass
        return "DIFF: the Grasm server stopped mid-session (%s): %s" % (e.__class__.__name__, err[:400])


G_SERVER = [None, None]


def run_steps(path, work, rust, grasm):
    entry = path
    pkg = None
    if path.startswith("scripts/fixtures/lspedit/"):
        pkg = os.path.join(work, "pkg")
        shutil.rmtree(pkg, ignore_errors=True)
        shutil.copytree(os.path.dirname(path), pkg)
        entry = os.path.join(pkg, os.path.basename(path))
    text = open(entry, encoding="utf-8", errors="replace").read()
    uri = "file://" + entry
    stats = os.path.join(work, "stats.txt")
    if os.path.exists(stats):
        os.remove(stats)
    genv = clean_env()
    genv["GRASM_LSP_VERIFY"] = "1"
    genv["GRASM_LSP_STATS"] = stats
    r = Server(rust, env=clean_env())
    g = Server(grasm, env=genv)
    G_SERVER[0] = g
    G_SERVER[1] = r
    for s in (r, g):
        s.req("initialize", {})
        s.note("textDocument/didOpen", {"textDocument": {"uri": uri, "text": text}})
    steps = [("open", None, text)]
    ra = [r.recv()] + ask(r, uri, text)
    ga = [g.recv()] + ask(g, uri, text)
    results = [(ra, ga, text)]
    plan_steps = [(k, None, t) for k, t in plan(path, text, 8)]
    if pkg is not None:
        plan_steps += disk_steps(pkg)
    for kind, f, new in plan_steps:
        if f is not None:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(new)
            new = text
            for s in (r, g):
                s.note("textDocument/didSave", {"textDocument": {"uri": uri}})
        else:
            for s in (r, g):
                s.note("textDocument/didChange", {"textDocument": {"uri": uri}, "contentChanges": [{"text": new}]})
        ra = [r.recv()] + ask(r, uri, new)
        ga = [g.recv()] + ask(g, uri, new)
        steps.append((kind, f, new))
        results.append((ra, ga, new))
        if ga[0] is None:
            break
    rrc, rerr = r.close()
    grc, gerr = g.close()
    if grc != rrc or gerr.strip() != rerr.strip():
        return "DIFF: the Grasm server ended %d (%s), the Rust one %d" % (grc, gerr.decode(errors="replace").strip()[:300], rrc)
    with_diag = 0
    unordered_steps = 0
    # Each step against a fresh server on its text, with the disk as it was:
    # the disk steps are made again, in order.
    if pkg is not None:
        shutil.rmtree(pkg, ignore_errors=True)
        shutil.copytree(os.path.dirname(path), pkg)
    for (kind, f, new), (ra, ga, _) in zip(steps, results):
        if f is not None:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write([t for (k, ff, t) in plan_steps if ff == f and k == kind][0])
        if ra != ga:
            if [unordered(x) for x in ra] == [unordered(x) for x in ga]:
                unordered_steps += 1
            else:
                i = next(i for i in range(len(ra)) if ra[i] != ga[i])
                return "DIFF: step %s: the Grasm server's answer %d is not the Rust one's: %r against %r" % (kind, i, (ga[i] or b"")[:200], (ra[i] or b"")[:200])
        fa, frc, ferr = fresh(grasm, uri, new)
        if frc != 0:
            return "DIFF: step %s: a fresh Grasm server ended %d: %s" % (kind, frc, ferr.decode(errors="replace")[:300])
        if fa[0] != ga[0] or [strip_id(x) for x in fa[1:]] != [strip_id(x) for x in ga[1:]]:
            return "DIFF: step %s: the answer is not a fresh server's" % kind
        if b'"severity"' in (ga[0] or b""):
            with_diag += 1
    st = {}
    for line in open(stats, encoding="utf-8"):
        k, _, v = line.rstrip("\n").rpartition(" ")
        st[k] = int(v)
    return "same: %d steps, %d with a diagnostic, %d modules reused, %d checked, %d alike but for the order of a hash-ordered \"did you mean\"" % (
        len(steps), with_diag, st.get("modules reused", 0), st.get("modules checked", 0), unordered_steps)


def bound(work, grasm, files):
    stats = os.path.join(work, "bound.txt")
    if os.path.exists(stats):
        os.remove(stats)
    env = clean_env()
    env["GRASM_LSP_STATS"] = stats
    g = Server(grasm, env=env)
    g.req("initialize", {})
    for f in files:
        text = open(f, encoding="utf-8", errors="replace").read()
        g.note("textDocument/didOpen", {"textDocument": {"uri": "file://" + f, "text": text}})
        g.recv()
    rc, _ = g.close()
    st = {}
    for line in open(stats, encoding="utf-8"):
        k, _, v = line.rstrip("\n").rpartition(" ")
        st[k] = int(v)
    print("opened %d, programs kept %d, parses kept %d, exit %d" % (len(files), st["programs kept"], st["parses kept"], rc))


def script(path, out):
    """The memory check's session, as one input: `didOpen`, then six body
    edits -- a `let` added to the first, second and third function, each
    followed by the text again -- then `shutdown` and `exit`."""
    text = open(path, encoding="utf-8", errors="replace").read()
    uri = "file://" + path
    ms = list(re.finditer(r"^(pub )?fn [^\n]*\{\n", text, re.M))
    o = [frame({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
         frame({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri, "text": text}}})]
    for k in range(3):
        m = ms[min(k, len(ms) - 1)]
        for new in [text[:m.end()] + "    let zz_mem_%d = %d\n" % (k, k) + text[m.end():], text]:
            o.append(frame({"jsonrpc": "2.0", "method": "textDocument/didChange", "params": {"textDocument": {"uri": uri}, "contentChanges": [{"text": new}]}}))
    o.append(frame({"jsonrpc": "2.0", "id": 2, "method": "shutdown", "params": None}))
    o.append(frame({"jsonrpc": "2.0", "method": "exit", "params": None}))
    with open(out, "wb") as f:
        f.write(b"".join(o))


def main():
    a = sys.argv[1:]
    if a[0] == "run":
        i = a.index("--")
        path, work, rust = a[1], a[2], a[3]
        grasm = a[4:i] if i > 4 else a[4:]
        print(run(path, work, [rust], grasm))
    elif a[0] == "script":
        script(a[1], a[2])
    elif a[0] == "bound":
        i = a.index("--")
        bound(a[1], a[2:i], a[i + 1:])
    else:
        raise SystemExit("usage: lspedits.py run|bound ...")


main()
