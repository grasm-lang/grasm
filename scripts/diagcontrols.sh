#!/usr/bin/env bash
# The S2 part three gates must fail on a planted fault (docs/self-hosting.md,
# S2 part three).
#
# Each control copies `compiler/front`, changes one thing in the copy, builds
# it, and runs the gate that should catch it against it (`FRONT=`), on files
# that reach the fault. The gate must fail, and for the reason the control
# names -- a gate failing for some other reason has not shown it sees this.
#
#   reworded        "unknown name" said as "unknown identifier"            diagdiff
#   span-moved      an unknown name's diagnostic one byte late             diagdiff
#   help-dropped    an unknown name's help line left out                   diagdiff
#   unordered       the checker's and the effect pass's diagnostics left
#                   unsorted, so an effect error earlier in the file
#                   comes after a type error later in it                   diagdiff
#   added           a second diagnostic made beside an unknown name's      diagdiff
#   sites-dropped   a ceiling breach's "performed: ... at ..." left out    diagdiff
#   manifest-words  the manifest reader's "expected `key = value`" reworded diagdiff
#   late-*          a closure's body checked late (§6.70) sees names made
#                   since, does not see one replaced since, is read with the
#                   later moment's moves, `unsafe` or discarding, or forgets
#                   what was hidden where it is written; a parallel operation
#                   does not know the closure a name holds; a match arm that
#                   waits (§6.71) has not its pattern's names, or its moves
#                   are lost; a type with `_` in its name is taken for one
#                   nothing settles (§6.72); tasks handed a `ref` are proved
#                   independent (§6.73), or ones that pass a variable `inout`
#                   (§6.77); a map key's type (§6.76) is not
#                   asked at a literal, nor again once it is known, nor for
#                   the generic function it stands in, nor where a generic
#                   function is a value, or is asked of a literal whose
#                   written type was refused                               latetest
#   late-lent-value a function that takes a parameter `inout` is let through
#                   as a value (§6.82)                                     latetest
#   bound-in-test   a type parameter's bound is not asked at the end of a test
#                   (§6.105)                                               latetest
#   nest-*          the offsets of an interpolation inside another are left
#                   where they stood in the outer one's text, or a level
#                   deeper is (§6.89)                                      latetest
#   effect-*        what a method performs is not its caller's; a program
#                   whose functions perform more than their types say is not
#                   checked again, or its closures are not asked; an example
#                   that calls a method is read without types (§6.95)      latetest
#   actor-row       the row an actor's method declares is taken for its body
#                   (§6.96)                                                latetest
#   open-*          of a type known only later (§6.105): a field read does not
#                   wait for its closure, and is not compared with what it was
#                   used as; a method is not looked up on it; a rule is not
#                   asked again once it is known; a match arm's name is not
#                   looked up on it, or the walk before is believed about that
#                   name; a body is walked once, or without end; the first
#                   walk's guesses are learnt, or nothing is from the last one;
#                   what a walk settled of a constant stays, or a constant's
#                   name is no place; what a region yields is looked up in the
#                   list as it was before its type was made
#                                                          erasetest, latetest
#   write-*         a constant written by a method, a name no local has lent
#                   `inout`, a constant written under its module's name, or
#                   an outside name lent in a task is let through (§6.83)
#                                                                         writetable
#   table-once      effect-once's fault, against every way to perform an
#                   effect and every use of a function value (§6.97)       rowtable
#   fuzz-nocompare  the fuzzer takes every program as agreeing without
#                   running the Grasm side                                 fuzz_diag
#   fuzz-skips      the fuzzer skips one of its engines                    fuzz_diag
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
. "$(dirname "$0")/lib/pkgcopy.sh"
fresh_or_stop "./target/release/grasm"
export GRASM
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

caught=0
missed=0
ran=0
declare -a MISSED=()

# Files that reach the faults: the conformance negatives, the package cases
# diagdiff writes, and three programs written here.
git grep -l '^//! expect: error$' -- 'spec/conformance/*.gr' >"$WORK/files"
python3 scripts/lib/diagcases.py "$WORK/cases" >>"$WORK/files"
mkdir -p "$WORK/ctl"
printf 'fn main() {\n    print(nope)\n}\n' >"$WORK/ctl/unknown.gr"
printf 'fn f() / {} {\n    print("x")\n}\n\nfn main() {\n    let x: i64 = "a"\n}\n' >"$WORK/ctl/order.gr"
printf 'fn main() {\n    let a = 1\n    let b = also_nope + a\n}\n' >"$WORK/ctl/unknown2.gr"
ls "$WORK"/ctl/*.gr >>"$WORK/files"

# plant NAME FILE OLD NEW [OLD NEW...]: a copy of compiler/front (beside the
# packages it depends on) with each OLD replaced by NEW (each exactly
# once), built to $WORK/NAME. FILE is in compiler/front/src, or a path from
# the checkout's root.
plant() {
    local name=$1 file=$2
    shift 2
    rm -rf "${WORK:?}/$name.src"
    # The frontend and every package it depends on, read from the
    # manifests (scripts/lib/pkgcopy.sh): listed by hand, the copy missed
    # `compiler/host` from S9 part one on, and no control was planted.
    pkg_copy "$WORK/$name.src" compiler/front || return 1
    case $file in
        */*) file="$WORK/$name.src/$file" ;;
        *) file="$WORK/$name.src/compiler/front/src/$file" ;;
    esac
    # Why a mutation does not apply goes in the log the MISSED line quotes:
    # a reason printed to the terminal alone was lost, and a control read
    # as missed "with no reason given" (docs/self-hosting.md §6.34).
    if ! python3 - "$file" "$@" >"$WORK/$name.log" 2>&1 <<'EOF'; then
import sys
path = sys.argv[1]
pairs = sys.argv[2:]
text = open(path).read()
for old, new in zip(pairs[::2], pairs[1::2]):
    if text.count(old) != 1:
        print(f"the control's text occurs {text.count(old)} times in {path}: {old!r}")
        sys.exit(1)
    text = text.replace(old, new)
open(path, "w").write(text)
EOF
        return 1
    fi
    "$GRASM" build "$WORK/$name.src/compiler/front/src/main.gr" --native -o "$WORK/$name" >"$WORK/$name.log" 2>&1
}

# control NAME WHY FILE OLD NEW...: plant, then diagdiff against the planted
# build must fail with output matching WHY.
control() {
    local name=$1 why=$2 file=$3
    shift 3
    ran=$((ran + 1))
    if ! plant "$name" "$file" "$@"; then
        missed=$((missed + 1))
        MISSED+=("$name: could not be planted: $(tail -3 "$WORK/$name.log" 2>/dev/null | tr '\n' ' ')")
        echo "MISSED: $name could not be planted"
        return
    fi
    if FRONT="$WORK/$name" FILES="$WORK/files" GRASM_NO_BUILD=1 scripts/diagdiff.sh >"$WORK/$name.out" 2>&1; then
        missed=$((missed + 1))
        MISSED+=("$name: diagdiff passed")
        echo "MISSED: $name (diagdiff passed)"
    elif grep -E "$why" "$WORK/$name.out" >/dev/null; then
        caught=$((caught + 1))
        echo "caught: $name -- $(grep -hE "$why" "$WORK/$name.out" | head -1 | sed 's/^ *//' | cut -c1-160)"
    else
        missed=$((missed + 1))
        MISSED+=("$name: diagdiff failed, but not for its reason: $(grep -m2 -E 'FAILED|differs|rust:|front:' "$WORK/$name.out" | tr '\n' ' ' | cut -c1-240)")
        echo "MISSED: $name failed for another reason"
    fi
}

control reworded 'front: .*error: unknown identifier `nope`' sema.gr \
    '"unknown name `{name}`", "check the spelling, or declare it with `let` first")' \
    '"unknown identifier `{name}`", "check the spelling, or declare it with `let` first")'
control span-moved 'front: .*unknown\.gr:2:12: error: unknown name `nope`' sema.gr \
    'err_help(c, prog.s(p, id), prog.e(p, id), "unknown name `{name}`", "check the spelling, or declare it with `let` first")' \
    'err_help(c, prog.s(p, id) + 1, prog.e(p, id), "unknown name `{name}`", "check the spelling, or declare it with `let` first")'
control help-dropped 'rust: +help: check the spelling, or declare it with `let` first' sema.gr \
    'err_help(c, prog.s(p, id), prog.e(p, id), "unknown name `{name}`", "check the spelling, or declare it with `let` first")' \
    'err(c, prog.s(p, id), prog.e(p, id), "unknown name `{name}`")'
control unordered 'rust: .*order\.gr:1:4: error: function `f` performs effect\(s\) `io` not in its declared row' sema.gr \
    '                push_diag(c, es[i], ee[i], em[i], eh[i])
            }
            sort_diags(c)
' \
    '                push_diag(c, es[i], ee[i], em[i], eh[i])
            }
'
control added 'front: .*error: `(nope|also_nope)` is not declared' sema.gr \
    'err_help(c, prog.s(p, id), prog.e(p, id), "unknown name `{name}`", "check the spelling, or declare it with `let` first")' \
    'push_diag(c, prog.s(p, id), prog.e(p, id), "`{name}` is not declared", "")
    err_help(c, prog.s(p, id), prog.e(p, id), "unknown name `{name}`", "check the spelling, or declare it with `let` first")'
control sites-dropped 'rust: +performed: `' ceiling.gr \
    '                help = help + "\n  performed: " + where_at.join(", ")' \
    '                help = help'
control manifest-words 'front: .*grasm\.toml: line 2: expected a key' packages/toml/src/main.gr \
    'return refused("{at}: expected `key = value`")' \
    'return refused("{at}: expected a key")'

# late_control NAME WHY FILE OLD NEW...: plant, then latetest against the
# planted build must fail with a line matching WHY.
late_control() {
    local name=$1 why=$2 file=$3
    shift 3
    ran=$((ran + 1))
    if ! plant "$name" "$file" "$@"; then
        missed=$((missed + 1))
        MISSED+=("$name: could not be planted: $(tail -3 "$WORK/$name.log" 2>/dev/null | tr '\n' ' ')")
        echo "MISSED: $name could not be planted"
    elif FRONT="$WORK/$name" scripts/latetest.sh >"$WORK/$name.out" 2>&1; then
        missed=$((missed + 1))
        MISSED+=("$name: latetest passed")
        echo "MISSED: $name (latetest passed)"
    elif grep -E "$why" "$WORK/$name.out" >/dev/null; then
        caught=$((caught + 1))
        echo "caught: $name -- $(grep -hE "$why" "$WORK/$name.out" | head -1 | cut -c1-160)"
    else
        missed=$((missed + 1))
        MISSED+=("$name: latetest failed, but not for its reason: $(grep -m2 'LATE FAILED' "$WORK/$name.out" | tr '\n' ' ' | cut -c1-240)")
        echo "MISSED: $name failed for another reason"
    fi
}
# erase_control NAME WHY FILE OLD NEW...: plant, then erasetest against the
# planted build must fail with a line matching WHY.
erase_control() {
    local name=$1 why=$2 file=$3
    shift 3
    ran=$((ran + 1))
    if ! plant "$name" "$file" "$@"; then
        missed=$((missed + 1))
        MISSED+=("$name: could not be planted: $(tail -3 "$WORK/$name.log" 2>/dev/null | tr '\n' ' ')")
        echo "MISSED: $name could not be planted"
    elif FRONT="$WORK/$name" scripts/erasetest.sh >"$WORK/$name.out" 2>&1; then
        missed=$((missed + 1))
        MISSED+=("$name: erasetest passed")
        echo "MISSED: $name (erasetest passed)"
    elif grep 'does not end within a minute' "$WORK/$name.out" >"$WORK/$name.late"; then
        # A checker stopped at its limit has not shown the fault.
        missed=$((missed + 1))
        MISSED+=("$name: a check was cut short, which shows nothing: $(head -1 "$WORK/$name.late" | cut -c1-240)")
        echo "MISSED: $name: a check was cut short"
    elif grep -E "$why" "$WORK/$name.out" >/dev/null; then
        caught=$((caught + 1))
        echo "caught: $name -- $(grep -hE "$why" "$WORK/$name.out" | head -1 | cut -c1-160)"
    else
        missed=$((missed + 1))
        MISSED+=("$name: erasetest failed, but not for its reason: $(grep -m2 'BAD' "$WORK/$name.out" | tr '\n' ' ' | cut -c1-240)")
        echo "MISSED: $name failed for another reason"
    fi
}
erase_control open-field 'BAD: scripts/fixtures/erase/[a-z-]*field[a-z-]*.gr.*accepted without the type' sema.gr \
    '        if c.walk == WALK_FIRST and c.looked.len() > 0 {
' '        if true {
            c.looked = map()
' \
    '    let v = t.a[sh]
    // Innermost block first' '    let v = 0 - 1
    // Innermost block first'
erase_control open-method 'BAD: scripts/fixtures/erase/no-method.gr' semmeth.gr \
    'if t.k[tys.shallow(t, recv_ty)] == tys.K_VAR and looks_up(c, t, name, recv_ty) {' 'if false {'
erase_control open-asked 'BAD: scripts/fixtures/erase/late-order.gr.*accepted without the type' sema.gr \
    '    if c.asks.len() == from {
' '    if true {
'
erase_control open-arm 'BAD: scripts/fixtures/erase/bare-arm.gr.*another TIR' sempat.gr \
    'if t.k[r] == tys.K_VAR and (name == "Ok"' 'if false and (name == "Ok"'
erase_control open-kept 'BAD: scripts/fixtures/erase/arm-in-a-tuple.gr' sema.gr \
    '        c.f_binds.delete(prog.key(prog.s(p, x), prog.e(p, x)))
' ''
late_control open-once 'LATE FAILED: right/open-const-place' sema.gr \
    '        if c.looked.len() > 0 and c.walk != WALK_LAST {
' '        if false {
'
late_control open-first 'LATE FAILED: right/open-learnt-wrong' sema.gr \
    'if c.walk == WALK_LEARN and not learn(c, t) {' 'if not learn(c, t) and c.walk == WALK_LEARN {'
late_control open-last 'LATE FAILED: right/open-learnt-last' sema.gr \
    'twice = not learn(c, t)' 'twice = true'
late_control open-constant 'LATE FAILED: right/open-const-none' sema.gr \
    '        tys.unsettle(t, held)
' ''
late_control open-named 'LATE FAILED: right/open-const-place' sema.gr \
    '            constant_at(c, t, prog.s(p, id), prog.e(p, id), ty)
' ''
late_control open-bound 'LATE FAILED: refused/open-r-bound' sema.gr \
    'let MOST_WALKS = 100
' 'let MOST_WALKS = 1000
'
late_control late-names 'LATE FAILED: refused/01-' sema.gr \
    '    c.hide_from.push(d.mark)
' '    c.hide_from.push(c.b_name.len())
'
late_control late-replaced 'LATE FAILED: right/.*unknown name' sema.gr \
    '(c.b_dead[i] < 0 or c.b_dead[i] >= seen)' 'c.b_dead[i] < 0'
late_control late-inner 'LATE FAILED: refused/15-' sema.gr \
    '    c.hide_from = d.hide_from
    c.hide_to = d.hide_to
' '    c.hide_from = []
    c.hide_to = []
'
late_control late-moves 'LATE FAILED: .*moved' sema.gr \
    '    let turned = moved_as_of(c, d.mark, d.moved)
' '    let turned: [i64] = []
'
late_control late-unsafe 'LATE FAILED: refused/11-' sema.gr \
    '    c.unsafe_depth = d.in_unsafe
' ''
late_control late-discard 'LATE FAILED: right/28-' sema.gr \
    '    c.discarding = false
    let turned' '    let turned'
late_control late-parallel 'LATE FAILED: refused/12-' sema.gr \
    '            c.b_closure[c.b_closure.len() - 1] = prog.s(p, init)
' '            let _ = prog.s(p, init)
'
late_control late-arm-names 'LATE FAILED: right/arm-01-.*unknown name `k`' sema.gr \
    '    for i in 0..a.name.len() {
        insert_binding(' '    for i in 0..0 {
        insert_binding('
late_control late-arm-moves 'LATE FAILED: refused/arm-02-' sempat.gr \
    '        arm_states[a.at] = sema.moved_snapshot(c)
' ''
late_control late-underscore 'LATE FAILED: right/names-01-' tys.gr \
    '    has_open_var(t, r)' '    show(t, r).contains("_")'
late_control late-table 'LATE FAILED: right/names-02-' tys.gr \
    '    let r = resolve(t, x)
    has_open_var(t, r)' '    has_open_var(t, resolve(t, x))'
late_control late-tasks 'LATE FAILED: tasks/in-order-01-' sema.gr \
    '        return ty >= 0 and brings_no_ref(c, t, ty)' '        return true'
late_control late-lent-value 'LATE FAILED: refused/lent-01-' sema.gr \
    '                lent = prog.name(p, prog.sl(p, prm, 1))' '                lent = ""'
late_control late-tasks-inout 'LATE FAILED: tasks/in-order-09-' sema.gr \
    'if fid < 0 or c.fn_modes[fid].contains(1) {' 'if fid < 0 {'
late_control late-key-literal 'LATE FAILED: refused/key-02-' sema.gr \
    '    if prs.len() > 0 {
        let k' '    if prs.len() < 0 {
        let k'
late_control late-key-unasked 'LATE FAILED: refused/key-01-' sema.gr \
    '    if tys.undetermined(t, ty) {
        put_off(' '    if kind != ASK_KEY and tys.undetermined(t, ty) {
        put_off('
late_control late-key-owner 'LATE FAILED: refused/key-05-' sema.gr \
    '            c.key_owner = a.owner
' ''
late_control late-key-value 'LATE FAILED: refused/key-03-' sema.gr \
    '            semcall.hold_generics(c, q, fresh, prog.s(p, id), prog.e(p, id), true)
' ''
late_control late-key-twice 'LATE FAILED: refused/key-04-' sema.gr \
    '                c.refused_keys.push(tys.resolve(t, ra[0]))
' '                let _ = tys.resolve(t, ra[0])
'
late_control bound-in-test 'LATE FAILED: refused/open-bound-in-a-test' sema.gr \
    '    pop_scope(c)
    flush_bound_obligations(c, t)
}

fn walk_bench(' '    pop_scope(c)
}

fn walk_bench('
late_control open-region 'LATE FAILED: refused/open-region-list.gr, exit 101' sema.gr \
    '        let r = tys.resolve(t, ty)
        let k = t.k[r]
        if k == tys.K_UNIT or' '        let k = t.k[tys.resolve(t, ty)]
        if k == tys.K_UNIT or'
late_control nest-unmoved 'LATE FAILED: refused/nest-02-' parse.gr \
    'sub.part_off[q] = sub.part_off[q] + offset' 'sub.part_off[q] = sub.part_off[q]'
late_control nest-inner 'LATE FAILED: refused/nest-02-' parse.gr \
    'sub.part_off[q] = sub.part_off[q] + offset' 'sub.part_off[q] = sub.part_off[q] + (if p.reg == 0 { offset } else { 0 })'

late_control effect-method 'LATE FAILED: refused/effect-01-' semmeth.gr \
    'c.callee_rows.set(key, tys.row_of(t, [effrows.callee(qual)]))' 'c.callee_rows.set(key, tys.row_of(t, []))'
late_control effect-once 'LATE FAILED: refused/effect-04-' sema.gr \
    'if not grown(r, x, effrows.closure_rows(x, p)) {' 'if not grown(r, x, effrows.closure_rows(x, p)) or true {'
late_control effect-closures 'LATE FAILED: refused/effect-04-.*this closure performs' sema.gr \
    'grown(r, x, effrows.closure_rows(x, p))' 'grown(r, x, map())'
late_control effect-example 'LATE FAILED: refused/effect-05-' ceiling.gr \
    'if needs_types(lx, f, typed) {' 'if false {'

late_control actor-row 'LATE FAILED: right/32-' parse.gr \
    'k == lex.T_LBRACE and not seen_body and p.lx.kind[j - 1] == lex.T_SLASH' 'k == lex.T_LBRACE and false'

# write_control NAME KIND FILE OLD NEW...: plant, then writetable against the
# planted build must fail on names of KIND.
write_control() {
    local name=$1 kind=$2 file=$3
    shift 3
    ran=$((ran + 1))
    if ! plant "$name" "$file" "$@"; then
        missed=$((missed + 1))
        MISSED+=("$name: could not be planted: $(tail -3 "$WORK/$name.log" 2>/dev/null | tr '\n' ' ')")
        echo "MISSED: $name could not be planted"
    elif FRONT="$WORK/$name" scripts/writetable.py >"$WORK/$name.out" 2>&1; then
        missed=$((missed + 1))
        MISSED+=("$name: writetable passed")
        echo "MISSED: $name (writetable passed)"
    elif grep -E "WRITETABLE FAILED: $kind: accepted" "$WORK/$name.out" >/dev/null; then
        caught=$((caught + 1))
        echo "caught: $name -- $(grep -hE "WRITETABLE FAILED: $kind: accepted" "$WORK/$name.out" | head -1 | cut -c1-160)"
    else
        missed=$((missed + 1))
        MISSED+=("$name: writetable failed, but not for its reason: $(grep -m2 'WRITETABLE FAILED' "$WORK/$name.out" | tr '\n' ' ' | cut -c1-240)")
        echo "MISSED: $name failed for another reason"
    fi
}
write_control write-method constant semmeth.gr \
    '        let _ = sema.reject_constant_write(c, p, recv, "mutate", "")
' ''
write_control write-lent 'declared function' semcall.gr \
    '                sema.reject_lent_name(c, p, a)
' ''
write_control write-imported 'imported constant' sema.gr \
    'if target == "\0" or part < 0 or' 'if part >= 0 or'
write_control write-task 'var outside a go' semcall.gr \
    'if not root_is_ref {
                    sema.reject_task_write' 'if false and not root_is_ref {
                    sema.reject_task_write'

# The frontend `effect-once` planted, against the table of ways and uses: a
# function that prints must be seen accepted where nothing may be performed.
ran=$((ran + 1))
if [ ! -x "$WORK/effect-once" ]; then
    missed=$((missed + 1))
    MISSED+=("table-once: effect-once was not built")
    echo "MISSED: table-once has no planted build"
elif FRONT="$WORK/effect-once" python3 scripts/rowtable.py >"$WORK/table-once.out" 2>&1; then
    missed=$((missed + 1))
    MISSED+=("table-once: rowtable passed")
    echo "MISSED: table-once (rowtable passed)"
elif grep -E 'ROWTABLE FAILED: .*, par_map .*accepted' "$WORK/table-once.out" >/dev/null; then
    caught=$((caught + 1))
    echo "caught: table-once -- $(grep -hE 'ROWTABLE FAILED: .*, par_map .*accepted' "$WORK/table-once.out" | head -1 | cut -c1-160)"
else
    missed=$((missed + 1))
    MISSED+=("table-once: rowtable failed, but not for its reason: $(grep -m2 'ROWTABLE FAILED' "$WORK/table-once.out" | tr '\n' ' ' | cut -c1-240)")
    echo "MISSED: table-once failed for another reason"
fi

# The fuzzer, told to take every program as agreeing without running the
# Grasm side, and told to skip an engine: its own counts must give it away.
fuzz_control() {
    local name=$1 why=$2
    shift 2
    ran=$((ran + 1))
    if env "$@" FRONT="${FRONT_OK:-}" GRASM_NO_BUILD=1 python3 scripts/fuzz_diag.py --programs 220 >"$WORK/$name.out" 2>&1; then
        missed=$((missed + 1))
        MISSED+=("$name: scripts/fuzz_diag.py passed")
        echo "MISSED: $name"
    elif grep -E "$why" "$WORK/$name.out" >/dev/null; then
        caught=$((caught + 1))
        echo "caught: $name -- $(grep -hE "$why" "$WORK/$name.out" | head -1 | cut -c1-160)"
    else
        missed=$((missed + 1))
        MISSED+=("$name: failed, but not for its reason: $(tail -2 "$WORK/$name.out" | tr '\n' ' ')")
        echo "MISSED: $name failed for another reason"
    fi
}
fuzz_control fuzz-nocompare 'output was not read for every program counted as agreeing' FUZZ_DIAG_FAULT=nocompare
fuzz_control fuzz-skips 'engine `parser` made 0 programs.*an engine that skips is not a pass' FUZZ_DIAG_SKIP=parser

echo
echo "controls: $ran   caught: $caught   missed: $missed"
if [ ${#MISSED[@]} -gt 0 ]; then
    printf '  %s\n' "${MISSED[@]}"
fi
[ "$missed" -eq 0 ] && [ "$caught" -eq "$ran" ] && [ "$ran" -ge 53 ]
