"""The Rust reference, named and checked -- `scripts/lib/rustfinal.sh` for the
Python gates (docs/self-hosting.md §6.36, decisions (Q1), (Q2)).

    import rustfinal
    ref = rustfinal.path("grasm")        # exits 1 on a mismatch or a refusal
    rustfinal.roles(ref, grasm)          # exits 1 when the two are one program

RUST_FINAL=<dir> names the kit; each file must carry the SHA-256 that
scripts/lib/rust-final.sha256 records for this host. With RUST_FINAL unset
and GRASM unset (or the checkout's ./target/release/grasm), the checkout's
own build, unchecked, as before. With RUST_FINAL unset and GRASM anything
else: exit 1, never a comparison of GRASM with itself.
"""

import hashlib
import os
import platform
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST = os.path.join(ROOT, "scripts", "lib", "rust-final.sha256")


def host():
    m = platform.machine()
    m = "aarch64" if m == "arm64" else m
    s = platform.system()
    return f"{m}-apple-darwin" if s == "Darwin" else f"{m}-unknown-linux-gnu" if s == "Linux" else f"{m}-unknown"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def mode():
    if os.environ.get("RUST_FINAL"):
        return "kit"
    g = os.environ.get("GRASM")
    if not g or os.path.realpath(g) == os.path.realpath(os.path.join(ROOT, "target", "release", "grasm")):
        return "checkout"
    return "refused"


def _checkout_path(name):
    t = os.path.join(ROOT, "target")
    if name in ("grasm", "libgrasm_rt_abi.a", "grasm-link"):
        return os.path.join(t, "release", name)
    if name == "libgrasm_rt_abi.poison.a":
        return os.path.join(t, "s3rc-poison", "release", "libgrasm_rt_abi.a")
    if name == "grasm_wasm.wasm":
        return os.path.join(t, "wasm32-unknown-unknown", "release", name)
    if name.endswith("/libgrasm_rt_abi.a"):
        return os.path.join(t, name.split("/")[0], "release", "libgrasm_rt_abi.a")
    return os.path.join(t, "release", name)


def recorded(name):
    for line in open(MANIFEST):
        f = line.split()
        if line.startswith("#") or len(f) != 3:
            continue
        if f[0] == host() and f[2] == name:
            return f[1]
    return None


def path(name):
    m = mode()
    if m == "kit":
        p = os.path.join(os.environ["RUST_FINAL"], name)
        want = recorded(name)
        if not want:
            sys.exit(f"error: scripts/lib/rust-final.sha256 records no {name} for {host()}")
        if not os.path.isfile(p):
            sys.exit(f"error: RUST_FINAL has no {name} ({p})")
        have = sha(p)
        if have != want:
            sys.exit(f"error: RUST_FINAL's {name} is {have}; the recorded rust-final is {want} -- not the reference")
        print(f"rust-final: {name} sha256 {have} (the manifest's)", flush=True)
        return p
    if m == "checkout":
        p = _checkout_path(name)
        print(f"rust-final: {name} the checkout's own build ({p}), not checked against the manifest", flush=True)
        return p
    sys.exit(f"error: GRASM={os.environ.get('GRASM')} names the command under test and RUST_FINAL is unset: "
             "this gate compares with the Rust command; name it with RUST_FINAL (scripts/rustfinal.sh)")


def roles(ref, *commands):
    """Exit 1 when the reference and a command under test are one program (kit mode)."""
    if mode() != "kit":
        return
    for c in commands:
        if not c or not os.path.exists(c):
            continue
        if os.path.realpath(c) == os.path.realpath(ref) or sha(c) == sha(ref):
            sys.exit(f"error: the reference and the command under test are one program ({c}, sha256 {sha(c)}): "
                     "a comparison of a program with itself checks nothing")
