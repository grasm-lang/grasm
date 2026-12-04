"""An oracle whose answers are recorded (docs/self-hosting.md §6.36, decision
(Q6), the coordinator's): Rust's standard library is the oracle of a few
package gates, and the gates no longer call rustc. Its answers are tracked in
`scripts/lib/oracle-answers/NAME.txt`, keyed by the SHA-256 of the cases the
gate generates (seeded, so the same every run), and replayed:

    python3 scripts/lib/recorded.py NAME -- ORACLE-ARGV...      replays
    python3 scripts/lib/recorded.py NAME --rustc FILE.rs        replays

When the cases are not the recorded ones the oracle exits 1 and says so:
a generator that changed needs its record made again, never a silent skip.

With GRASM_RECORD_ORACLES=<dir> set, the oracle itself is run instead --
ORACLE-ARGV, or FILE.rs built by `rustc -O` -- and its answers are written to
<dir>/NAME.txt as well as answered: `scripts/oracle_record.sh` uses this to
make the record, and to check it, with a pinned rustc, on CI.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    a = sys.argv[1:]
    name, mode, rest = a[0], a[1], a[2:]
    cases = sys.stdin.buffer.read()
    key = hashlib.sha256(cases).hexdigest()
    lines = cases.count(b"\n")
    rec = os.environ.get("GRASM_RECORD_ORACLES")
    if rec:
        if mode == "--rustc":
            work = tempfile.mkdtemp(prefix="oracle.")
            exe = os.path.join(work, name)
            subprocess.run(["rustc", "-O", rest[0], "-o", exe], check=True)
            argv = [exe]
        else:
            argv = rest
        out = subprocess.run(argv, input=cases, capture_output=True)
        if out.returncode != 0:
            sys.stderr.buffer.write(out.stderr)
            sys.exit(out.returncode)
        os.makedirs(rec, exist_ok=True)
        with open(os.path.join(rec, name + ".txt"), "wb") as f:
            f.write(f"# {name}: sha256 {key} cases {lines}\n".encode() + out.stdout)
        sys.stdout.buffer.write(out.stdout)
        return
    path = os.path.join(HERE, "oracle-answers", name + ".txt")
    if not os.path.exists(path):
        sys.exit(f"{name}: no recorded answers ({path}); make them with scripts/oracle_record.sh")
    data = open(path, "rb").read()
    head, _, body = data.partition(b"\n")
    want = f"# {name}: sha256 {key} cases {lines}".encode()
    if head != want:
        sys.exit(f"{name}: the cases are not the recorded ones (recorded {head.decode()!r}, "
                 f"asked sha256 {key} cases {lines}): make the record again with scripts/oracle_record.sh")
    sys.stdout.buffer.write(body)


if __name__ == "__main__":
    main()
