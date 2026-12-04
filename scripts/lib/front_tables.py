"""The language's keywords, free built-ins and primitive types, read from the
frontend that ships (`compiler/front`), for `scripts/grammar.py` and the
site's highlighter (docs/self-hosting.md §6.36, decision (Q7)).

While the Rust tree is here, each list must be the Rust frontend's too, name
for name -- `keyword_from` in `crates/grasm_syntax/src/token.rs`, the builtin
table in `crates/grasm_sema/src/builtins.rs`, the `prim` match in
`crates/grasm_sema/src/check.rs` -- or reading it exits: two lists that have
drifted apart are a finding, not a choice.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _read(rel):
    return open(os.path.join(ROOT, rel)).read()


def _body(src, head, end, what):
    m = re.search(re.escape(head) + r"(.*?)" + end, src, re.S)
    if not m:
        sys.exit(f"front_tables.py: {what} not found; the shape changed")
    return m.group(1)


def _rust(rel):
    p = os.path.join(ROOT, rel)
    return open(p).read() if os.path.exists(p) else None


def _same(what, grasm, rust):
    if rust is not None and sorted(set(grasm)) != sorted(set(rust)):
        sys.exit(f"front_tables.py: the {what} differ: only the Grasm frontend has "
                 f"{sorted(set(grasm) - set(rust))}, only the Rust one {sorted(set(rust) - set(grasm))}")
    return grasm


def keywords():
    b = _body(_read("compiler/front/src/lex.gr"), "fn keyword_of(s: str) -> i64 {", r"\n\s*_ -> ", "`keyword_of` in lex.gr")
    found = re.findall(r'^\s*"([a-z_]+)" -> \d+', b, re.M)
    if len(found) < 20:
        sys.exit(f"front_tables.py: only {len(found)} keywords parsed; the shape changed")
    r = _rust("crates/grasm_syntax/src/token.rs")
    if r is not None:
        rb = _body(r, "pub fn keyword_from(s: &str) -> Option<TokenKind> {", r"\n    \}", "`keyword_from` in token.rs")
        r = re.findall(r'"([a-z_]+)" => Kw', rb)
    return _same("keywords", found, r)


def builtins():
    b = _body(_read("compiler/front/src/builtin_rows.gr"), "pub fn is_free_fn(name: str) -> bool {", r"->\s*true", "`is_free_fn` in builtin_rows.gr")
    found = re.findall(r'"([a-z_0-9]+)"', b)
    if len(found) < 40:
        sys.exit(f"front_tables.py: only {len(found)} builtins parsed; the shape changed")
    r = _rust("crates/grasm_sema/src/builtins.rs")
    if r is not None:
        r = re.findall(r'^\s+name: "([a-z_0-9]+)",', r, re.M)
    return _same("builtins", found, r)


def primitives():
    ints = re.findall(r'^\s*"([a-z0-9]+)" -> \d+',
                      _body(_read("compiler/front/src/tys.gr"), "pub fn int_of_name(s: str) -> i64 {", r"\n\s*_ -> -1", "`int_of_name` in tys.gr"), re.M)
    chain = _body(_read("compiler/front/src/sema.gr"), "let ik = tys.int_of_name(name)", r'name == "Map"', "the primitive chain in sema.gr")
    named = [n for n in re.findall(r'name == "([A-Za-z0-9_]+)"', chain) if n.islower()]
    found = ints + named
    if "bytes" not in found or "i64" not in found:
        sys.exit("front_tables.py: the primitive names did not parse as expected")
    r = _rust("crates/grasm_sema/src/check.rs")
    if r is not None:
        rb = _body(r, "let prim = match name.as_str() {", "_ => None,", "the `prim` match in check.rs")
        r = re.findall(r'"([a-z_0-9]+)"', rb)
    return _same("primitive types", found, r)


if __name__ == "__main__":
    print(len(keywords()), "keywords;", len(builtins()), "builtins;", len(primitives()), "primitive types")
