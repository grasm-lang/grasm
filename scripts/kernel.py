#!/usr/bin/env python3
"""The Grasm-Core / Grasm-Full split, checked (docs/self-hosting.md §6.36,
decisions (Q3) and (Q4)): `crates/grasm_spec/tests/core.rs` ported to a
script that needs no cargo.

MASTERPLAN §19.2 makes the kernel binding: <= 30 constructs, a <= 5,000-line
reference interpreter, a <= 50-page specification. So, as core.rs had it:

* every syntactic form is classified in `spec/core.md` -- read now from the
  frontend that ships, `compiler/front/src/ast.gr`'s node kinds (`D_`
  declarations, `S_` statements, `E_` expressions, `Y_` types, `P_`
  patterns), under the fixed map below; while the Rust tree is here, those
  forms must be its AST's variants, one to one;
* every Full form has a rewrite, and the Core count is its table's;
* the budgets are measured and may not regress past what `spec/core.md`
  records (10% slack on the interpreter);
* the route to 30 is as long as the gap, in the document and in the guide a
  reader meets first -- README.md here, docs/overview.md in the public tree,
  whose README is its landing page: whichever of the two states the Core
  count (`N constructs against a budget of 30`), every one that does must
  say spec/core.md's, and one of them must, or the check would pass on
  nothing. Three controls plant a wrong count, or none, and must be caught.

The reference interpreter is `tools/tirinterp` (the owner's decision of
2026-12-05, §6.36 (Q4)): its `src/` is measured on every run against the
figure `spec/core.md` records, and may drift by 10% but not grow away from
the target unremarked. The §19.2 target of 5,000 lines stands, unmet.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = []

# ast.gr kind -> the AST variant name core.md's surface table is keyed by.
RENAME = {
    "D_TLS": "ThreadLocal", "D_PLS": "ProcessLocal", "D_FN": "Fn", "D_CONST": "Const",
    "D_EXTERN": "Extern", "D_TYPE": "Type", "D_EFFECT": "Effect", "D_TEST": "Test",
    "D_BENCH": "Bench", "D_IMPORT": "Import", "D_INTERFACE": "Interface", "D_IMPL": "Impl",
    "S_LET": "Let", "S_LET_TUPLE": "LetTuple", "S_ASSIGN": "Assign", "S_EXPR": "Expr",
    "S_RETURN": "Return", "S_BREAK": "Break", "S_CONTINUE": "Continue", "S_WHILE": "While",
    "S_FOR": "For", "S_PARALLEL": "Parallel", "S_SPAWN": "Spawn", "S_WITH": "With",
    "E_INT": "Int", "E_FLOAT": "Float", "E_BOOL": "Bool", "E_STR": "Str", "E_IDENT": "Ident",
    "E_LIST": "List", "E_MAP": "Map", "E_TUPLE": "Tuple", "E_STRUCT": "StructLit",
    "E_CALL": "Call", "E_METHOD": "MethodCall", "E_FIELD": "Field", "E_INDEX": "Index",
    "E_UNARY": "Unary", "E_BINARY": "Binary", "E_RANGE": "Range", "E_IF": "If",
    "E_MATCH": "Match", "E_BLOCK": "Block", "E_REGION": "Region", "E_UNSAFE": "Unsafe",
    "E_TRY": "Try", "E_CLOSURE": "Closure",
    "Y_NAME": "Name", "Y_LIST": "List", "Y_REF": "Ref", "Y_FALLIBLE": "Fallible",
    "Y_TUPLE": "Tuple", "Y_UNION": "Union", "Y_FN": "Fn",
    "P_WILD": "Wildcard", "P_INT": "Int", "P_BOOL": "Bool", "P_STR": "Str", "P_BIND": "Bind",
    "P_VARIANT": "Variant", "P_TUPLE": "Tuple", "P_OR": "Or",
}
FAMILY = {"D": "Decl", "S": "Stmt", "E": "Expr", "Y": "TypeExpr", "P": "Pattern"}
SURFACE = {
    "Int": "literal", "Float": "literal", "Bool": "literal", "Str": "literal", "Ident": "name",
    "Call": "f(a, b)", "Field": "e.f", "Index": "e[i]", "Binary": "a + b", "Tuple": "(a, b)",
    "StructLit": "T{ f: e }", "If": "if c", "Match": "match e", "Block": "sequencing and scope",
    "Closure": "abstraction", "Try": "`try e` | `match e", "Region": "region { … }",
    "Unsafe": "unsafe { … }", "List": "[a, b, c]", "Map": "{k: v, …}", "MethodCall": "x.f(a)",
    "Unary": "-e", "Range": "a..b", "Let": "binding", "Assign": "assignment to a place",
    "Expr": "expression statement", "Return": "return e", "While": "while c", "Break": "break",
    "Continue": "continue", "With": "handled_by", "LetTuple": "let (a, b) = e", "For": "for x in xs",
    "Parallel": "parallel {", "Spawn": "spawn {", "Fn": "fn f(", "Type": "type T =",
    "Effect": "effect E {", "Extern": "extern fn", "ThreadLocal": "thread_local C: T",
    "ProcessLocal": "process_local C: T", "Import": "import m", "Const": "at module level",
    "Test": 'test "name"', "Bench": 'bench "name"', "Interface": "interface I {",
    "Impl": "impl I for T {", "Name": "named type, applied", "Fallible": "T ! E", "Ref": "ref T",
    "Union": "error-union member set", "Wildcard": "ignore", "Bind": "bind", "Variant": "V(a, b)",
    "Or": "an or-pattern",
}


# The guide a reader meets first: README.md in this tree, docs/overview.md in
# the public one (where README.md is the landing page).
GUIDES = ("README.md", "docs/overview.md")


def guide_count(texts, core):
    """Failures for the Core count as the guides state it: every guide that
    states it states `core`, and at least one states it."""
    out = []
    stating = {}
    for rel, text in texts.items():
        found = set(re.findall(r"(\d+) constructs against a budget of 30", text))
        if found:
            stating[rel] = found
    if not stating:
        out.append(f"neither {' nor '.join(GUIDES)} states the Core count: the check would pass on nothing")
    for rel, found in sorted(stating.items()):
        if found != {str(core)}:
            out.append(f"{rel} disagrees with spec/core.md about the Core count ({core}): it says {sorted(found)}")
    return out


def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8").read()


def grasm_forms():
    src = read("compiler/front/src/ast.gr")
    out = {}
    for kind in re.findall(r"^pub let ([DSEYP]_[A-Z_]+) = \d+", src, re.M):
        if kind not in RENAME:
            FAILURES.append(f"compiler/front/src/ast.gr declares `{kind}`, which this check has no name for: "
                            "classify the new form in spec/core.md and name it here")
            continue
        out.setdefault(FAMILY[kind[0]], []).append(RENAME[kind])
    return out


def rust_forms():
    p = os.path.join(ROOT, "crates/grasm_syntax/src/ast.rs")
    if not os.path.exists(p):
        return None
    src = open(p, encoding="utf-8").read()
    out = {}
    for name in ("Expr", "Stmt", "Decl", "TypeExpr", "Pattern"):
        start = src.index(f"pub enum {name} {{") + len(f"pub enum {name} {{")
        body = src[start:src.index("\n}", start)]
        vs = []
        for line in body.splitlines():
            t = line.lstrip()
            if not line.startswith("    ") or line.startswith("     ") or t.startswith(("//", "#")):
                continue
            m = re.match(r"[A-Za-z0-9]+", t)
            if m and m.group(0)[0].isupper() and t[len(m.group(0)):].lstrip()[:1] in ("{", "(", ","):
                vs.append(m.group(0))
        out[name] = vs
    return out


def main():
    doc = read("spec/core.md")
    forms = grasm_forms()
    total = sum(len(v) for v in forms.values())
    if total <= 40:
        FAILURES.append(f"only {total} AST forms found -- the reader has stopped matching ast.gr")
    rust = rust_forms()
    if rust is not None:
        for fam in FAMILY.values():
            if sorted(forms.get(fam, [])) != sorted(rust.get(fam, [])):
                FAILURES.append(f"{fam}: the Grasm frontend's forms {sorted(forms.get(fam, []))} are not the "
                                f"Rust AST's {sorted(rust.get(fam, []))}")
    unclassified = [f"{fam}::{v}" for fam, vs in sorted(forms.items()) for v in vs
                    if not (v in SURFACE and SURFACE[v] in doc)]
    if unclassified:
        FAILURES.append("these syntactic forms are in neither table of spec/core.md:\n  " + "\n  ".join(unclassified))
    # every Full form has a rewrite
    start = doc.index("## Full — and the rewrite for each")
    end = doc.find("## What would have to move", start)
    rows = []
    for line in doc[start:end if end > 0 else len(doc)].splitlines():
        t = line.strip()
        if not t.startswith("|") or t.startswith("|---") or t.startswith("| Form"):
            continue
        cells = [c.strip() for c in t.strip("|").split("|")]
        if len(cells) >= 2 and cells[0]:
            rows.append((cells[0], cells[1]))
    if len(rows) < 15:
        FAILURES.append(f"the Full section lists only {len(rows)} rewrites; the split claims 18 Full forms")
    for f, r in rows:
        if len(r) <= 3:
            FAILURES.append(f"the Full form `{f}` has no rewrite written beside it")
    # the Core count matches its table
    counts = {}
    for sec in ("Expressions", "Statements", "Declarations", "Types", "Patterns"):
        m = re.search(r"### " + sec + r" \((\d+)", doc)
        counts[sec] = int(m.group(1)) if m else 0
    totals = next(l for l in doc.splitlines() if l.startswith("**Core:") and "Full:" in l)
    nums = [int(n) for n in re.findall(r"\d+", totals)]
    core = nums[0]
    if sum(counts.values()) != core:
        FAILURES.append(f"spec/core.md's section counts {counts} sum to {sum(counts.values())}, its summary says {core}")
    # the budgets
    tir = os.path.join(ROOT, "tools/tirinterp/src")
    lines = sum(len(open(os.path.join(tir, f), encoding="utf-8").read().splitlines())
                for f in os.listdir(tir) if f.endswith(".gr"))
    row = next((l for l in doc.splitlines() if "Reference interpreter" in l and "5,000" in l), None)
    recorded = int("".join(ch for ch in row.rsplit("|", 2)[1] if ch.isdigit())) if row else None
    if recorded is None:
        FAILURES.append("spec/core.md does not record the interpreter's measured size")
    elif lines > recorded + recorded // 10:
        FAILURES.append(f"the reference interpreter (tools/tirinterp) is {lines} lines; spec/core.md "
                        f"records {recorded} and §19.2 asks for 5,000: it may shrink, and drift by 10%, "
                        "but not grow away from the target unremarked")
    spec_lines = sum(open(os.path.join(ROOT, "spec", f), encoding="utf-8").read().splitlines().__len__()
                     for f in os.listdir(os.path.join(ROOT, "spec")) if f.endswith(".md"))
    pages = spec_lines // 50
    if pages > 70:
        FAILURES.append(f"the specification is ~{pages} pages against a budget of 50, past the 70 recorded")
    # the route to 30
    s = doc.index("## What would have to move")
    e = doc.find("## What the gate checks", s)
    removed = 0
    for l in doc[s:e if e > 0 else len(doc)].splitlines():
        if l[:1].isdigit() and "**" in l and "(" in l:
            inner = l[l.rfind("(") + 1:]
            inner = inner[:inner.find(")")].strip()
            inner = inner[4:].strip() if inner.startswith("net ") else inner
            if inner.isdigit():
                removed += int(inner)
    if removed == 0:
        FAILURES.append("no entry in the route to 30 says how many forms it removes")
    elif core - removed != 30:
        FAILURES.append(f"spec/core.md claims {core} Core forms and a route removing {removed}: it lands on {core - removed}")
    if f"The count is {core}" not in doc:
        FAILURES.append(f"spec/core.md's prose does not say the count is {core}")
    texts = {}
    for rel in GUIDES:
        if os.path.exists(os.path.join(ROOT, rel)):
            texts[rel] = read(rel)
    FAILURES.extend(guide_count(texts, core))
    # The controls: each planted fault must be caught by the same function.
    base = next(iter(texts.values()), "")
    planted = {
        "README.md wrong": {"README.md": f"{core - 1} constructs against a budget of 30",
                            "docs/overview.md": f"{core} constructs against a budget of 30"},
        "docs/overview.md wrong": {"README.md": f"{core} constructs against a budget of 30",
                                   "docs/overview.md": f"{core + 1} constructs against a budget of 30"},
        "neither states it": {r: re.sub(r"\d+ constructs against a budget of 30", "", base) for r in GUIDES},
    }
    caught = sum(1 for case in planted.values() if guide_count(case, core))
    if caught != len(planted):
        FAILURES.append(f"the guide-count controls: {caught} of {len(planted)} caught")
    controls = (caught, len(planted))
    for f in FAILURES:
        print(f)
    print(f"forms: {total}   core: {core}   full rows: {len(rows)}   interpreter (tools/tirinterp): {lines} lines "
          f"(recorded {recorded})   spec pages: {pages}   guide-count controls: {controls[1]}   caught: {controls[0]}   "
          f"failures: {len(FAILURES)}")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
