#!/usr/bin/env bash
# fuzz_names must fail on a planted fault (docs/self-hosting.md section 6.42).
#
#   renaming-off   the native backend reads a program with the names it was
#                  written with, as it did before crates/grasm_native/src/names.rs
#                  gave every variable one of its own                 fuzz_names
#
# The change is made in a copy of `crates` and is in no command that is built
# from this tree: there is no switch for it. The generator must fail, and by
# answers that are wrong with shared names and right with own ones -- for some
# other reason it would not have shown that it sees this.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
GRASM=${GRASM:-./target/release/grasm}
. "$ROOT/scripts/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

mkdir "$WORK/src" "$WORK/bin"
cp -R crates Cargo.toml Cargo.lock "$WORK/src/"
if ! python3 - "$WORK/src/crates/grasm_native/src" <<'EOF'; then
import sys

HERE = sys.argv[1]


def change(name, pairs):
    path = f"{HERE}/{name}"
    text = open(path).read()
    for old, new in pairs:
        if text.count(old) != 1:
            sys.exit(f"the control's text occurs {text.count(old)} times in {path}: {old!r}")
        text = text.replace(old, new)
    open(path, "w").write(text)


change("lib.rs", [(
    "    let (renamed, names) =\n        names::renamed(&modules, &facts).map_err(|at| disagreement(program, at))?;\n",
    "    names::renamed(&modules, &facts).map_err(|at| disagreement(program, at))?;\n"
    "    let (renamed, names) = (modules.into_iter().cloned().collect(), names::Names::default());\n",
)])
change("names.rs", [
    ("        self.walk(&renamed_before).function(&mut out);\n        self.sure(whole(f), whole(&out))?;\n", ""),
    ("        self.walk(&renamed_before).expr(&mut out);\n        self.sure(\n"
     "            (Vec::new(), vec![Part::Expr(e)]),\n            (Vec::new(), vec![Part::Expr(&out)]),\n        )?;\n", ""),
    ("let mut out = f.clone();", "let out = f.clone();"),
    ("let mut out = e.clone();", "let out = e.clone();"),
])
EOF
    echo "MISSED renaming-off: it does not apply"
    exit 1
fi
if ! (cd "$WORK/src" && CARGO_TARGET_DIR="${NAMES_TARGET:-$WORK/target}" cargo build --release --locked -q -p grasm) >"$WORK/log" 2>&1; then
    echo "MISSED renaming-off: the copy does not build"
    grep -m5 -A6 '^error' "$WORK/log"
    exit 1
fi
cp "${NAMES_TARGET:-$WORK/target}/release/grasm" "$WORK/bin/"
# The runtime and the linker are those of the command under test.
for f in libgrasm_rt_abi.a grasm-link; do
    [ -f "$(dirname "$GRASM")/$f" ] && cp "$(dirname "$GRASM")/$f" "$WORK/bin/"
done

GRASM="$WORK/bin/grasm" python3 scripts/fuzz_names.py --count "${COUNT:-40}" >"$WORK/log" 2>&1
status=$?
read -r shared own <<<"$(sed -n 's/^programs: .*wrong with shared names: \([0-9]*\) .*wrong with own names: \([0-9]*\) .*/\1 \2/p' "$WORK/log")"
if [ "$status" != 0 ] && [ "${shared:-0}" -gt 0 ] && [ "${own:-1}" = 0 ]; then
    echo "caught renaming-off: $shared programs wrong with shared names, none with own names"
    echo "controls: 1   caught: 1   missed: 0"
    exit 0
fi
echo "MISSED renaming-off: fuzz_names exit $status"
tail -5 "$WORK/log"
echo "controls: 1   caught: 0   missed: 1"
exit 1
