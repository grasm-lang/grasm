"""The built-ins the journal records, by name, from the Grasm toolchain's own
table: `tools/tirinterp/src/journal.gr`'s `journaled` (codes) over
`tools/tirinterp/src/builtins.gr`'s `builtin_names` (docs/self-hosting.md
§6.36, decision (Q7)). While the Rust tree is here, the list must be the one
`crates/grasm_sema/src/builtins.rs` marks `Journal::Recorded`, name for name,
or this exits 1: two tables that drift apart are how a gate checks the wrong
set.

    python3 scripts/lib/journaled.py      prints one name a line
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def grasm_side():
    j = open(os.path.join(ROOT, "tools/tirinterp/src/journal.gr")).read()
    body = re.search(r"pub fn journaled\(code: i64\) -> bool \{\s*match code \{(.*?)\n\s*_ -> false", j, re.S)
    if not body:
        sys.exit("journaled.py: `journaled` not found in tools/tirinterp/src/journal.gr")
    codes = [int(c) for c in re.findall(r"^\s*(\d+) -> true", body.group(1), re.M)]
    b = open(os.path.join(ROOT, "tools/tirinterp/src/builtins.gr")).read()
    names = re.search(r"pub fn builtin_names\(\) -> \[str\] \{\s*\[(.*?)\]", b, re.S)
    if not names:
        sys.exit("journaled.py: `builtin_names` not found in tools/tirinterp/src/builtins.gr")
    table = re.findall(r'"([A-Za-z_0-9]+)"', names.group(1))
    if not codes or max(codes) > len(table):
        sys.exit(f"journaled.py: {len(codes)} codes against {len(table)} names: the shapes changed")
    return [table[c - 1] for c in codes]


def rust_side():
    p = os.path.join(ROOT, "crates/grasm_sema/src/builtins.rs")
    if not os.path.exists(p):
        return None
    out, n = [], None
    for line in open(p):
        m = re.search(r'name: "([^"]+)"', line)
        if m:
            n = m.group(1)
        if "journal: Journal::Recorded" in line and n:
            out.append(n)
            n = None
    return out


g = grasm_side()
r = rust_side()
if r is not None and sorted(g) != sorted(r):
    sys.exit(f"journaled.py: the Grasm table records {sorted(set(g) - set(r))} the Rust one does not, "
             f"and misses {sorted(set(r) - set(g))}")
print("\n".join(g))
