#!/usr/bin/env python3
"""The bundle a Linux gate's produce phase hands its check phase
(docs/self-hosting.md §6.30; `scripts/lib/elfphase.sh`).

    elfbundle.py seal <work> --gate G --targets "T..." --commit C --clean yes|no
                 --macos V --llvm V|none [--sysroot T=ROOT]... [--rust T=FILE]...
    elfbundle.py open <work> --gate G --targets "T..." --commit C --clean yes|no
                 --split yes|no --llvm V|none [--sysroot T=ROOT]...
    elfbundle.py pack <out.tar.zst> --triple T <bundle>...
    elfbundle.py unpack <in.tar.zst> <dir>

`seal` writes `<work>/MANIFEST`: the gate, its targets, the commit and
whether the tree was clean, the macOS and LLVM versions the produce phase
ran with, the sha256 of the three sysroot files `compiler/link` read for
each triple (`libc.so.6`, `libm.so.6` and the loader, found as
`compiler/link/src/elfmain.gr`'s `find_lib` finds them), of each Rust
runtime archive, and of every file the check needs, each tagged with the
triple it belongs to or `-` when both need it.

`open` refuses the bundle, saying why on stdout and answering 1, when it
was made for another gate, another commit (or from a tree with changes, or
checked from one, when the two phases run apart), with LLVM other than the
version the gate names, when a file it lists for the selected targets is
missing or does not hash as listed, or when a selected target's sysroot
files are not the bytes of the ones given here: the files the check's own
machine links against. Run apart from its produce (`--split yes`), it
prints one line saying what made the bundle.

`pack` puts the files of one triple (and the shared ones) of one or more
bundles into one tar compressed with zstd at level 3, each member under its
bundle's directory name; a file of 4 KB or more with the same bytes as one
already in the tar goes in as a hard link to it, so it is stored once. `unpack` is its
inverse. A bundle holding bundles (elfcontrols' gates') is packed with
those of them made for the triple.
"""
import argparse
import hashlib
import os
import sys
import tarfile

FORMAT = "1"
TRIPLES = {
    "aarch64-linux": ("aarch64-linux", "aarch64-unknown-linux-gnu"),
    "x86_64-linux": ("x86_64-linux", "x86_64-unknown-linux-gnu"),
}
MULTIARCH = {"aarch64-linux": "aarch64-linux-gnu", "x86_64-linux": "x86_64-linux-gnu"}
LOADER = {"aarch64-linux": "ld-linux-aarch64.so.1", "x86_64-linux": "ld-linux-x86-64.so.2"}
# What the produce phase leaves in its directory that the check does not
# read: the TIR, the drivers it built, the runtime's source copies, the
# scripts the machine's half is written into.
SKIP_TOP = {"tir", "s3", "link", "b", "build", "isolate", "x64-ld", "x64-run", "machine.sh", "MANIFEST", ".grasm-cache"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def tag(rel):
    for t, names in TRIPLES.items():
        if any(n in rel for n in names):
            return t
    return "-"


def wanted(work):
    """The bundle's files the check reads, relative, in a stable order."""
    out = []
    for root, dirs, files in os.walk(work):
        rel_root = os.path.relpath(root, work)
        keep = []
        for d in sorted(dirs):
            if rel_root == "." and d in SKIP_TOP:
                continue
            if d.endswith(".src") or d.startswith("tmp-"):
                continue
            # A bundle inside this one (elfcontrols' gates') has its own
            # MANIFEST, and is packed and opened as itself.
            if os.path.isfile(os.path.join(root, d, "MANIFEST")):
                continue
            keep.append(d)
        dirs[:] = keep
        for f in sorted(files):
            rel = f if rel_root == "." else os.path.join(rel_root, f)
            if rel_root == "." and f in SKIP_TOP:
                continue
            if f.endswith(".tir"):
                continue
            out.append(rel)
    return sorted(out)


def sysroot_files(t, root):
    """The three files compiler/link reads from `root` for `t`, as
    `find_lib` finds them: {name: path}, or a missing name."""
    ma = MULTIARCH[t]
    root = root.rstrip("/")
    dirs = [f"{root}/lib/{ma}", f"{root}/usr/lib/{ma}", f"{root}/usr/{ma}/lib"]
    found = {}
    for name in ("libc.so.6", "libm.so.6", LOADER[t]):
        for d in dirs:
            if os.path.isfile(f"{d}/{name}"):
                found[name] = f"{d}/{name}"
                break
        else:
            raise SystemExit(f"{name} is not in {root}'s lib/{ma}, usr/lib/{ma} or usr/{ma}/lib")
    return found


def pairs(items, what):
    out = {}
    for item in items or []:
        if "=" not in item:
            raise SystemExit(f"--{what} wants TARGET=PATH, not {item}")
        k, v = item.split("=", 1)
        if k not in TRIPLES:
            raise SystemExit(f"--{what}: {k} is not a Linux target")
        out[k] = v
    return out


def seal(a):
    lines = [
        f"format {FORMAT}",
        f"gate {a.gate}",
        f"targets {a.targets}",
        f"commit {a.commit}",
        f"clean {a.clean}",
        f"macos {a.macos}",
        f"llvm {a.llvm}",
    ]
    for t, root in sorted(pairs(a.sysroot, "sysroot").items()):
        for name, path in sysroot_files(t, root).items():
            lines.append(f"sysroot {t} {name} {sha256(path)}")
    for t, path in a.rust or []:
        rel = os.path.relpath(os.path.abspath(path), a.work)
        if rel.startswith(".."):
            raise SystemExit(f"--rust {path} is not in the bundle")
        lines.append(f"rust {t} {sha256(path)} {rel}")
    for rel in wanted(a.work):
        lines.append(f"file {tag(rel)} {sha256(os.path.join(a.work, rel))} {rel}")
    with open(os.path.join(a.work, "MANIFEST"), "w") as f:
        f.write("\n".join(lines) + "\n")


def read_manifest(work):
    path = os.path.join(work, "MANIFEST")
    if not os.path.isfile(path):
        return None
    m = {"sysroot": {}, "rust": [], "file": []}
    with open(path) as f:
        for line in f:
            parts = line.rstrip("\n").split(" ")
            key = parts[0]
            if key == "sysroot":
                m["sysroot"].setdefault(parts[1], {})[parts[2]] = parts[3]
            elif key == "rust":
                m["rust"].append((parts[1], parts[2], " ".join(parts[3:])))
            elif key == "file":
                m["file"].append((parts[1], parts[2], " ".join(parts[3:])))
            else:
                m[key] = " ".join(parts[1:])
    return m


def open_(a):
    m = read_manifest(a.work)
    if m is None:
        print(f"the bundle {a.work} has no MANIFEST: it was not made by a produce phase (ELF_PHASE=produce)")
        return 1
    why = []
    if m.get("format") != FORMAT:
        why.append(f"its format is {m.get('format')}, not {FORMAT}")
    if m.get("gate") != a.gate:
        why.append(f"it was made by {m.get('gate')}, not {a.gate}")
    made_for = set((m.get("targets") or "").split())
    selected = a.targets.split()
    for t in selected:
        if t not in made_for:
            why.append(f"it was made for {m.get('targets')}, not {t}")
    if m.get("commit") != a.commit:
        why.append(f"it was made at commit {m.get('commit')}, and this checkout is at {a.commit}")
    if a.split == "yes":
        if m.get("clean") != "yes":
            why.append("it was made from a tree with changes, so its sources are not the commit's")
        if a.clean != "yes":
            why.append("this checkout has changes, so its sources are not the bundle's")
    if a.llvm != "none" and m.get("llvm") != a.llvm:
        why.append(f"it was made with LLVM {m.get('llvm')}, and the gate is held to LLVM {a.llvm}")
    roots = pairs(a.sysroot, "sysroot")
    for t in selected:
        if t not in roots:
            continue
        want = m["sysroot"].get(t)
        if not want:
            why.append(f"it records no sysroot for {t}")
            continue
        try:
            have = sysroot_files(t, roots[t])
        except SystemExit as e:
            why.append(f"{t}: {e}")
            continue
        for name, digest in sorted(want.items()):
            if name not in have:
                why.append(f"{t}: {roots[t]} has no {name}")
            elif sha256(have[name]) != digest:
                why.append(f"{t}: {have[name]} is not the {name} compiler/link linked against (sha256 {digest[:16]}...)")
    checked = 0
    for t, digest, rel in m["rust"] + m["file"]:
        if t != "-" and t not in selected:
            continue
        path = os.path.join(a.work, rel)
        if not os.path.isfile(path):
            why.append(f"{rel} is missing")
        elif sha256(path) != digest:
            why.append(f"{rel} does not hash as the MANIFEST says")
        checked += 1
        if len(why) > 20:
            break
    if why:
        print(f"the bundle {a.work} is refused:")
        for w in why[:20]:
            print(f"  {w}")
        return 1
    if a.split == "yes":
        print(f"bundle: made by {m.get('gate')} at {m.get('commit')[:12]} on macOS {m.get('macos')} with LLVM {m.get('llvm')}; {checked} files as listed")
    return 0


def nested(bundle):
    """The bundles inside `bundle`, one level down."""
    return sorted(d for d in os.listdir(bundle) if os.path.isfile(os.path.join(bundle, d, "MANIFEST")))


def pack(a):
    seen = {}
    with tarfile.open(a.out, "w:zst", level=3) as tar:
        todo = [(b, os.path.basename(os.path.normpath(b))) for b in a.bundles]
        while todo:
            bundle, name = todo.pop(0)
            m = read_manifest(bundle)
            if m is None:
                raise SystemExit(f"{bundle} has no MANIFEST")
            if a.triple not in (m.get("targets") or "").split():
                continue
            todo += [(os.path.join(bundle, d), f"{name}/{d}") for d in nested(bundle)]
            rels = ["MANIFEST"] + [rel for t, _, rel in m["rust"] + m["file"] if t in ("-", a.triple)]
            digests = {rel: d for _, d, rel in m["rust"] + m["file"]}
            for rel in dict.fromkeys(rels):
                path = os.path.join(bundle, rel)
                member = f"{name}/{rel}"
                d = digests.get(rel)
                # Only files of some size: the check writes no file the
                # bundle holds, but a log it might is never a link.
                big = os.path.getsize(path) >= 4096
                if big and d in seen:
                    info = tarfile.TarInfo(member)
                    info.type = tarfile.LNKTYPE
                    info.linkname = seen[d]
                    # The file's own mode: extracting a link sets it on
                    # the inode both names share, and 0644 there made every
                    # executable with a twin unrunnable (CI's first run).
                    st = os.stat(path)
                    info.mode = st.st_mode & 0o7777
                    info.mtime = int(st.st_mtime)
                    tar.addfile(info)
                    continue
                tar.add(path, arcname=member, recursive=False)
                if big and d:
                    seen[d] = member


def unpack(a):
    os.makedirs(a.dir, exist_ok=True)
    try:
        with tarfile.open(a.archive, "r:zst") as tar:
            tar.extractall(a.dir, filter="data")
        return
    except tarfile.CompressionError:
        pass
    # A Python before 3.14 reads no zstd: the `zstd` command does.
    import subprocess

    p = subprocess.Popen(["zstd", "-dc", a.archive], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=p.stdout, mode="r|") as tar:
        tar.extractall(a.dir, filter="data")
    if p.wait() != 0:
        raise SystemExit(f"zstd cannot read {a.archive}")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("seal", "open"):
        s = sub.add_parser(cmd)
        s.add_argument("work")
        s.add_argument("--gate", required=True)
        s.add_argument("--targets", required=True)
        s.add_argument("--commit", required=True)
        s.add_argument("--clean", required=True)
        s.add_argument("--llvm", required=True)
        s.add_argument("--sysroot", action="append")
        if cmd == "seal":
            s.add_argument("--macos", required=True)
            s.add_argument("--rust", action="append", type=lambda v: tuple(v.split("=", 1)))
        else:
            s.add_argument("--split", required=True)
    s = sub.add_parser("pack")
    s.add_argument("out")
    s.add_argument("--triple", required=True, choices=sorted(TRIPLES))
    s.add_argument("bundles", nargs="+")
    s = sub.add_parser("unpack")
    s.add_argument("archive")
    s.add_argument("dir")
    a = p.parse_args()
    if a.cmd == "seal":
        a.work = os.path.abspath(a.work)
        return seal(a) or 0
    if a.cmd == "open":
        a.work = os.path.abspath(a.work)
        return open_(a)
    if a.cmd == "pack":
        return pack(a) or 0
    return unpack(a) or 0


if __name__ == "__main__":
    sys.exit(main())
