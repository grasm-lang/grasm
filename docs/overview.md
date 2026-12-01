<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../assets/logo/grasm-wordmark-on-dark.svg">
    <img src="../assets/logo/grasm-wordmark-on-light.svg" alt="Grasm" width="300">
  </picture>
</p>

# Grasm

A statically typed language with **Rust-class safety ideas at Go-class effort**:
value semantics with ownership (`own`/`inout`, no lifetime annotations), an
**algebraic effect system** (capability-checked I/O, handler-based DI), typed
error unions (`T ! E` with `try`/`fail`), generics, ADTs with exhaustive
matching — and a single-binary toolchain.

This repository contains the working Grasm-Core implementation in Rust, which
is what a release is built from; in `compiler/`, a second compiler written in
Grasm, which builds itself and does not ship yet
([docs/self-hosting.md](self-hosting.md), and below); and the full
strategic blueprint ([MASTERPLAN.md](../MASTERPLAN.md)).

```grasm
effect Clock { fn now() -> i64 }

type Shape = | Circle(r: f64) | Rect(w: f64, h: f64)

fn area(s: Shape) -> f64 {
    match s {
        Circle(r) -> 3.14159 * r ^ 2
        Rect(w, h) -> w * h
    }
}

fn load(path: str) -> str ! IoError / {io} {
    try read_file(path)
}

fn main() {
    with Clock handled_by ClockHandler{ now: || 1000 } {
        print("t={Clock.now()}: total {[Circle(1.0), Rect(2.0, 3.0)].map(|s| area(s)).sum()}")
    }
}
```

## Where it actually stands

`docs/northstar.md` records the MASTERPLAN's own measurable goals against
measurements, taken by `./scripts/northstar.sh` rather than remembered. Thirteen
rows: nine met, several with the qualification written next to them; two missed
by 4% and 2% (G11, tokens against Python and Go); and two that cannot be
measured from inside this repository at all, because they need someone else to
use the language (G1, G10).

`spec/core.md` does the same for the kernel-language commitment:
37 constructs against a budget of 30, with the seven that would close the gap
named.

### The compiler in Grasm

Phase 4 (`docs/self-hosting.md`, decided 2026-10-20) makes the whole toolchain
Grasm: the compiler, its machine-code backends, the linker and the runtime,
built by `grasm` itself, with no Rust, Cranelift, LLVM, C compiler or system
linker in building it or in a user's native build. It writes machine code and
object files itself and never translates a program to C or any other
language. Where it stands, each line a gate's on the final runs of S8 part
nine (2026-11-25 and 26, §6.26) unless it says otherwise:

- **It builds itself.** `compiler/` holds a frontend to TIR, a mid-end and
  backends for arm64, x86-64 and wasm32, Mach-O and ELF object writers, a
  linker for both, the runtime, and the `grasm` command. Built by the Rust
  toolchain it is stage 1; stage 1 builds it again on its own runtime, linked
  by its own linker, with no Rust runtime, no `cc` and no `grasm` on the way
  (stage 2); stage 2 builds a stage 3 that is the same bytes. `fixpoint`:
  "compared: 54 ... identical: 54   differ: 0".
- **It is held to the Rust toolchain.** `s3subset`: every corpus program with a
  `main` that links no system library, built by the arm64 backend, prints and
  exits as the Cranelift build does -- "identical: 648   mismatched: 0". The
  corpus compiled to wasm by it (`wasmsubset`): 533 compared, 533 as `grasm
  run` and as the native build. The whole `clidiff` with stage 2's `grasm`
  command passed against the Rust command, among its lines "run: 651 programs
  with a main   the same: 651" and "lsp: 2092 sessions   the same: 2092".
- **More targets** (S7, §6.16 and §6.18): x86-64 Mach-O, run under Rosetta,
  and Linux ELF on arm64 and x86-64, linked by its own linker to GNU ld's
  bytes. The five Linux gates run on CI since 2026-11-30 (`.github/workflows/elf.yml`,
  §6.30): a macOS runner compiles and links, GitHub's Ubuntu 24.04 runners on
  x86-64 and arm64 run and compare. On the first green run, 46386060876, on
  each triple 648 of 648 programs identical to the Rust compiler's build, and
  324 of 324 links byte for byte GNU ld 2.42's.
- **A playground module built by it** (`tools/playground`, §6.25): `playtest`
  holds it to the Rust module and `grasm run` -- 508 corpus programs compared,
  508 the same as both. It is 3,496,479 bytes against the Rust module's
  1,939,255 and takes 1.464 times its time (geometric mean). The site still
  serves the Rust-built module; switching is the owner's decision.

What is not done: nothing released is built by it. The Rust toolchain is
still stage 0, the oracle every gate compares against, and what a release is
built with. Its code is slower than Cranelift's (§6.15 records figures taken
under load and marked not to be quoted). S8, the rest of the toolchain,
is closed (2026-11-29): every subcommand of the Rust `grasm` has its
counterpart in Grasm, and the language server runs on a query engine. What
it left is cost and limits, moved past S9 -- among them the debugger's cost
per statement and a recursion below 10,000 calls on a wasm engine without JS
promise integration (open in `docs/known-issues.md`). S9, the cutover -- a release built entirely by stage
2, the diverse double-compiling check, Rust removed from the main branch --
is planned and measured (§6.31), and its part one is done (§6.32): the
stage-2 command builds for the host it runs on, and on CI a stage-2 archive
for each of arm64 and x86-64 macOS and Linux passes the release checks on
its own runner, where the command builds itself -- to the archive's bytes on
arm64 macOS and both Linux hosts, and on x86-64 macOS but for the fields its
runner's other SDK writes.
Its programs run 2.65 times the Cranelift build's time (geometric mean,
under load), and the owner's bar is at most 1.25 times. No Rust has been
removed.

### Something built with it

**GrasmWire** is a VPN protocol written entirely in Grasm — the field
arithmetic, the cipher, the authenticator, the hash, the key schedule, the
handshake and the protocol. 3,099 lines, nothing underneath but this compiler.

Every primitive with a published vector is checked against it (RFC 8439, 7693,
7748, 5869, and the XChaCha20 draft), and everything is checked again against
an implementation that shares no code with it — 753 random cases a run,
including a whole handshake, so agreement means two independent readings of the
protocol landed on the same bytes rather than one implementation agreeing with
itself. Two processes bring a tunnel up over real UDP, rekey it, follow a peer
that moves, refuse a recorded handshake, and complete through the cookie path a
loaded responder uses.

**Every package below the endpoint declares no capabilities at all.** The
curve, the hash, the AEAD, the handshake and the protocol cannot open a socket
or read a clock — `grasm deps` says so and the compiler enforces it. A
handshake needs randomness and a clock but not the *capability* to reach
either: both arrive as arguments.

It also found three defects in the language, one of them a build that reported
success and wrote an artifact nothing could load. [docs/grasmwire.md](grasmwire.md)
has the design, the measurements, and the one piece that is missing and why it
is not being added blind.


## Install

A release archive holds `grasm`, `libgrasm_rt_abi.a` (what `--native` links;
`grasm` finds it beside itself) and `BUILD-INFO`, naming the commit it was built
from; from the next macOS release, the arm64 macOS archive also holds
`grasm-link`, Grasm's own linker. `scripts/package_rust.sh` makes one, and before it
writes the checksum it unpacks it into an empty directory, runs a program,
builds it natively and runs the result. Unpack it and put the files somewhere
on your `PATH`, together.

v1.1.0 is the first release made this way, for macOS on arm64 and x86_64; it
was checked again after publishing by downloading it (`scripts/verify_release.sh
--tag v1.1.0`). v1.1.1, for Linux on x86-64 and arm64, was built, published and
downloaded again by CI's release workflow on GitHub's Ubuntu runners. v1.0.0 predates the script: it is two bare binaries, and
`grasm build --native` from that download stops with "cannot find the Grasm
runtime". v1.1.0 and earlier link native builds with a C toolchain's `cc`.
From source, and from the next macOS release, a native build on arm64 macOS links
with `grasm-link` and runs no C compiler or system linker; it reads only the
SDK's text stubs for libSystem (from the Command Line Tools or Xcode).
Elsewhere it links with `cc` (`docs/self-hosting.md`).

```
curl -fLO https://github.com/grasm-lang/grasm/releases/download/v1.1.0/grasm-macos-arm64.tar.gz
tar -xzf grasm-macos-arm64.tar.gz
cd grasm-macos-arm64
./grasm run hello.gr
```

On Linux (`grasm-linux-arm64.tar.gz` on arm64):

```
curl -fLO https://github.com/grasm-lang/grasm/releases/download/v1.1.1/grasm-linux-x86_64.tar.gz
tar -xzf grasm-linux-x86_64.tar.gz
cd grasm-linux-x86_64
./grasm run hello.gr
```

From source:

```
git clone <repo> && cd grasm
cargo build --release --workspace     # produces target/release/grasm
# the linker --native uses on arm64 macOS, built by the compiler (linked by
# cc this once; the gates do this for you):
GRASM_LINKER=cc target/release/grasm build compiler/link/src/main.gr --native -o target/release/grasm-link
```

`grasm run` needs nothing but the binary. `grasm build --native` also needs
`libgrasm_rt_abi.a`, which sits next to `grasm` in both layouts, and on arm64
macOS `grasm-link` beside them; set `GRASM_RUNTIME` and `GRASM_LINKER` to
override, or `GRASM_LINKER=cc` to link with `cc`.

### Your first program

```grasm
fn main() {
    print("hello, world")
}
```

```
grasm run hello.gr                    # typecheck and run
grasm build hello.gr --native -o hello && ./hello
```

`dist/grasm-language-pack.md` is the whole language — grammar, types,
semantics and a tutorial — in about 47k tokens; `scripts/language_pack.sh`
prints the figure when it writes the file. It is small enough to hand to an
AI assistant in full, which is how you get useful completions for a language it
has never seen. The `dist/grasm-conformance-*.md` files — grammar, types,
semantics, library — carry the runnable program for every rule, about 52k tokens
across the four; you want one of them when a rule is in dispute and you would
rather see it settled by a program than by prose. They are split by area because
together they no longer fit in one context, and a rule in dispute belongs to one
area rather than four.

`grasm_wasm` builds the interpreter for `wasm32-unknown-unknown`, so a Grasm
program runs in a browser tab with no server: `cargo build --release --target
wasm32-unknown-unknown -p grasm_wasm`, then see [docs/wasm.md](wasm.md).
It is the reference interpreter rather than a second implementation, and
`scripts/wasmtest.sh` holds it to the same agreement gate as everything else —
184 identical, 0 mismatched.

A run can be **recorded and replayed**. `GRASM_RECORD=j ./prog` writes a journal
of everything the program read from outside itself; `GRASM_REPLAY=j` makes a
later run take its answers from that journal instead, and reach outside itself
for nothing at all — not the reads and not the writes. The recording is portable
between engines, which is the case that matters: the failure happens in the
native build and the debugger is in `grasm run`. See
[docs/replay.md](replay.md); `scripts/replaytest.sh` proves every one of
the 28 journaled builtins is still hooked, on both engines that implement them,
by running each one under an empty journal and requiring it to refuse — and
replays a native recording of a TCP session inside the browser build, which has
no sockets at all.

The effect system is what makes it cheap. Knowing which calls are
non-deterministic is normally the hard part of building such a tool, and here it
was already written down.

## Toolchain

```
cargo build --release            # builds ./target/release/grasm
grasm run <file.gr> [-- args]    # typecheck + execute (follows imports)
grasm test <file.gr>             # run `test "name" { }` blocks
        --coverage               # report the statement lines tests reached
        --seed N --cases N       # property generation (replayable)
grasm bench <file.gr>            # run `bench "name" { }` blocks, ns/op
grasm check <file.gr>            # diagnostics only (caret + help lines)
grasm build <file.gr> [-o out]   # self-contained single-file executable
grasm doc <file.gr> [-o out.md]  # API docs from `///` comments
grasm fmt <file.gr> [--check]    # canonical indentation (comment-safe)
grasm lsp                        # language server (stdio)
grasm dap                        # debug adapter (stdio) — breakpoints, stepping
grasm deps [dir]                 # resolve deps, check capabilities, write grasm.lock
        --locked                 # fail if anything changed since grasm.lock (CI)
grasm publish [dir]              # copy a package into a registry (versions are immutable)
grasm add <name> <version>       # add a registry dependency to grasm.toml
grasm tokens <file.gr>           # lexer debug dump
```

Phase 2 additions: **modules** (`import utils` / `import lib.math`, qualified
`utils.fn()` access, `pub` enforced cross-module), **`Map[K, V]`** (typed,
deterministic iteration), and **`grasm build`** (bundles all modules with the
runtime into one distributable executable).

### Performance

Eight programs written the same way in Grasm, C, Rust, Go, Nim, Zig and Python.
Best of 5, milliseconds, Apple M-series, on a machine the harness measured at
0.26x of its cores — it refuses to run above 0.35x, because a busy machine
inflates the absolute times and flattens the parallel rows into what looks like
a regression. Nim and Zig implement the four programs where the comparison is
about the language rather than about which concurrency primitive each one
reaches for.

| program  |   C |  Rust |  Go | Nim | Zig | grasm-native | Python |
|----------|----:|------:|----:|----:|----:|-------------:|-------:|
| fib      |   5 |     6 |   6 |   6 |   6 |           11 |    131 |
| sieve    |   7 |     7 |   8 |   9 |   7 |           16 |    383 |
| matmul   |   5 |     5 |   8 |  10 |   6 |           10 |    899 |
| wordfreq |  31 |    27 |  18 |  22 |  10 |           44 |    133 |
| tree     |  21 |    10 |  21 |   — |   — |           51 |    342 |
| sort     |  37 |    11 |  49 |   — |   — |       **20** |    226 |
| parmap   |  53 |    57 |  88 |   — |   — |          108 |  3,638 |
| parwords |   8 |    11 |  10 |   — |   — |           28 |    222 |

Best of 5. **The harness floor is 2 ms** — what timing `/usr/bin/true` costs,
which is fork, exec and wait rather than anything a program did. The top three
rows are mostly floor: C's 5 ms `fib` is about 3 ms of work and Grasm's 10 ms
about 8, which is nearer 2.7x than the 2x the raw numbers show. Subtract 2 from
every cell before taking a ratio on a short row.

> **This table is the 2026-08-25 run and has been superseded.** On 2026-10-02,
> on an idle machine, `scripts/bench.sh` printed a geometric mean of
> **0.965x** against Rust — **0.955x** with the floor subtracted — against the
> same 0.95x target, with five of the eight programs at or above parity and
> `tree` at 0.51x rather than the 5.1x below. `docs/performance.md` holds the
> run and what changed; `docs/northstar.md` holds the G2 row the site cites.
> The figures below are kept because the ledger in `docs/performance.md`
> refers back to them, not because they are current.

`scripts/bench.sh` prints the geometric mean against Rust from these numbers
rather than leaving it to be worked out by hand: at the time of this table,
**0.45x**, or **0.39x** with the floor subtracted, against a target of 0.95x.
`tree` alone was 5.1x behind and carried most of it.

Against the previous run no compiled cell moved by more than 7 ms, and that one
was Rust's `parmap` — the reference languages moved with Grasm rather than
against it, C's `parmap` 49 to 53 alongside Grasm's 104 to 108, so the absolute
times are the machine and the ratios are the answer. Python moved further, 3,521
to 3,638 on the same row, which is what an interpreter on a shared machine does.
The one row that moved against its neighbours is `parwords`, 32 to 28: parallel
work over strings rather than integers, and the row that measures what `par_map`
could not do until recently. A benchmark that only ever agrees with itself is
not measuring anything; one that agrees except where the code changed is.

Reproducibility alone still proves nothing, which this file learned the hard
way: the table before these was also reproduced, and was wrong by a constant
21 ms in every cell (F27). What makes these believable is that the *timer* is
checked as well — the harness times a program that does nothing before it times
anything else, and refuses to run if that takes more than 10 ms.

`./scripts/bench.sh` builds every implementation, checks each one against the
interpreter's answer, and refuses to report a timing for a wrong one — an
optimiser that deletes the work being measured is the classic way a benchmark
lies. It also refuses to run at all when the machine's load average is above a
third of its core count, because a busy machine does not just make everything
slower, it makes everything slower *unevenly*, and the multi-core rows collapse
in a way that reads as a regression that is not there.

Neither of those caught the error above. Both are checks on the *inputs* to a
measurement — is the answer right, is the machine quiet — and the timer itself
was never checked against a program of known duration. It is now: the C sieve
takes about 5 ms, and a harness that says 30 is measuring itself.

Native Grasm **beats C and Go on `sort`** — 19 ms against 37 and 49, with Rust
ahead at 11 — and is roughly **2x C** on the scalar programs, or 2.7–3.0x once
the 2 ms process floor is subtracted from cells that small. Scalar lists store
elements inline and a list a loop only indexes is reached through its data
pointer, so `matmul`'s innermost loop is 17 instructions with no calls.

**The three weak rows are the three that allocate.** `wordfreq` builds a string
per iteration and boxes every value; `parwords` runs on every core and is still
32 against C's 8, because its workers allocate and allocation is what the
language is slowest at; `tree` builds a small struct per node, and at 49 ms
against C's 20 and Rust's 10 it is the worst ratio here — and the one
worth the most, because building small linked structures and walking them is
what a parser, an interpreter or a compiler does all day.

`tree` was 175 ms when it was written. For most of the way down, every step was
an allocation removed rather than a loop tightened — **and then that stopped
being true**, which is worth saying because the sentence stood here for a while
after it was wrong. The last two steps removed no allocations at all: they
removed *reference counting*. A read through a plain local no longer increments
and releases the thing it read through, and a scalar field is fetched in one
runtime call rather than four. That was 63 ms to 49.

Before those: struct names stopped being copied onto
every value; reading or writing a field became a load rather than a search
through the field list; a struct's fields, and then a list's elements, moved
into the box the value already needed, so a node and its three children are one
allocation each instead of four. The type descriptor that made the last of
those possible is emitted by the compiler, so nothing about a struct type is
discovered at run time any more. Then the allocations that remain got cheaper:
every value is the same 64 bytes, so a freed box is recycled rather than
returned to the system.

What is left is the box itself: Rust stores a child inline in its parent's
vector and allocates about once per node, where Grasm still allocates one boxed
value per node. `docs/northstar.md` carries the measurements, including the
attempts that were reverted.

`benchmarks/README.md` records two things this
table used to blame that measurement cleared — the bounds check and the absence
of SIMD, each worth 0 ms.

Compile time is ~66 ms/program — about Go's with a warm cache, faster than C,
roughly 4× faster than Rust. Binaries are ~457 KB after link-time
dead-stripping — Rust's size, a fifth of Go's. `benchmarks/README.md` also
covers concision, keyword surface, and —
explicitly — what is *not* measured, learning curve included.

### Debugging

A panic prints a stack trace to stderr, innermost frame first:

```text
panic: index 10 out of bounds (len 3)
stack trace (innermost first):
  main::level_three at trace.gr:2:5
  main::level_two   at trace.gr:6:5
  main::level_one   at trace.gr:11:5
  main::main        at trace.gr:16:5
```

`grasm dap` is a Debug Adapter Protocol server over stdio: breakpoints,
step in/over/out, stack frames, locals, and variable lookup. It drives the
reference interpreter through a hook, so what you see while stepping is exactly
what `grasm run` does — there is no separate debug evaluator that can disagree
with the real one.

**Native gap:** stack traces are an interpreter feature. A natively compiled
binary prints the panic message and exits 101 without a trace, because frame
tracking would cost a store per statement in released code.
`scripts/difftest.sh` compares stdout and exit codes strictly and excludes only
this trace block from its stderr comparison.

### Testing

One declaration form covers three kinds of test. `test "name" { ... }` is a
unit test; adding parameters makes it a **property** test, and the runner
generates the inputs:

```
test "reversing twice is the identity" (xs: [i64]) {
    assert(reverse(reverse(xs)) == xs)
}
```

Pointing a property at `str` is fuzzing — the generator emits tabs, newlines,
quotes, backslashes, and multi-byte characters. A failure is reported with a
*shrunk* counterexample (the smallest input that still fails) plus the seed
that found it, so `--seed N --cases N` replays it exactly. `bench "name"
{ ... }` bodies are warmed up, then sampled and reported in ns/op.
See `examples/testing_tour.gr`.

### Documentation

`///` comments document the declaration that follows. `grasm doc` renders them
as Markdown with signatures taken from the AST, so a documented effect row or
error type cannot drift from the real one.

````
/// Adds two integers.
///
/// ```
/// assert(add(2, 3) == 5)
/// ```
fn add(a: i64, b: i64) -> i64 {
    a + b
}
````

The fenced block is **executable** — `grasm test` runs it in a program that
keeps the real module structure, so an example may write `mathlib.square(4)`
exactly as a consumer would. Documentation that stops being true fails the
suite. Lines beginning `# ` are hidden setup: they run but are not shown.

`docs/tutorial.md` is a guided tour whose code blocks are compiled and run by
the test suite. See `examples/documented.gr`.

### Native compilation

`grasm build <file.gr> --native` compiles to machine code through Cranelift and
links against `libgrasm_rt_abi.a`. The backend covers scalars, strings, lists, maps,
tuples, structs, sum types, `match` (guards + nested patterns), `Option`,
`T ! E` fallibles with `try`/`fail`, effects with handlers, `inout`/`own`
params, `map`/`filter` (lowered as inline loops), and multi-module programs.

**Targets.** `--target <triple>` emits an object for a supported
architecture. A unit test emits a hello-world object for `x86_64` and `aarch64`
Linux, `riscv64gc`, big-endian `s390x` and `x86_64` macOS, and checks only that
one was written. Objects are linked and run on macOS, arm64 natively and x86_64
under Rosetta (`scripts/crosstest.sh`), and for the two Linux triples on CI's
Ubuntu 24.04 runners, x86-64 and arm64, where `elfsubset` holds them to the
Rust runtime linked for the triple by the runner's GNU tools
(`docs/self-hosting.md` §6.18, §6.30). The Rust
`grasm` command builds and passes CI's gates on Linux x86-64 and arm64, and
v1.1.1 ships it for both; the `grasm` command written in Grasm does not run on
Linux yet. Host builds
link automatically; cross builds emit the object for you to link with that
target's toolchain and a `libgrasm_rt_abi.a` built for it:

```
rustup target add x86_64-apple-darwin
cargo build --release -p grasm_rt_abi --target x86_64-apple-darwin
grasm build app.gr --native --target x86_64-apple-darwin -o app
cc -arch x86_64 app.o target/x86_64-apple-darwin/release/libgrasm_rt_abi.a -o app
```

The backend also compiles structured concurrency, generic functions
(monomorphized per instantiation), and function values — a named function used
as data, a closure bound to a name, and lists of either, dispatched through an
indirect call.

`scripts/difftest.sh` is the correctness gate: every program in the corpus
(`scripts/lib/corpus.sh`) is run through both engines and the outputs must
match byte for byte. Its last recorded run (`site/facts.json`, 2026-10-25):
**648 identical**, every program with a `main` but the three that link SDL,
which `scripts/sdltest.sh` checks against real SDL2 instead. Anything the
backend cannot compile names the missing feature and points at the
interpreter; it never silently miscompiles.

Those programs are still a sample, and a sample only finds the
disagreements someone thought to look for. `scripts/fuzz_differential.py`
generates programs instead — well-typed by construction, and total by
construction, so codegen is the only thing left to disagree about. It earned
its place on its first run by finding a construct that ran under the
interpreter and would not compile natively, which the 130 had all missed.

`scripts/fuzz_fallible.py` narrows the aim at the shape that has produced the
most miscompiles by a wide margin: a fallible function whose value-position
`if`, `match`, `return` or annotated `let` mixes a bare ok half with `Ok(..)`,
`Err(..)`, `fail(..)` and a fallible call. Each of those positions is a
separate conversion in the backend and each has been wrong at least once —
turning an `Err` into an `Ok` carrying a heap address, inverting an exit code,
or aborting on a misaligned pointer. It found three of them on its first run.

`scripts/fuzz_generics.py` aims at the other place the backend has to work out
a type it was never told: a generic body instantiated at two types, a function
held in a binding and called later, a closure passed through a helper, and a
place written back through `inout`. Where the type is written down the backend
reads it; in these four shapes it probes for one, and a probe is a guess.

`scripts/fuzz_rows.py` is not a differential test but a *soundness* one, over
the property the capability ceiling rests on: a function value's effect row
travels with it, whatever carries it and whatever binds it. It enumerates the
grid — fourteen carriers (a list, a tuple, a struct field, a sum payload, a map
value, an `Option`, a `type` alias, a block-valued initializer, a bare
binding) against five call sites (a
direct call, `map`, `par_map`, a helper, a closure) — and checks both
directions: an effectful value must be refused inside a `/ {}` function, and a
pure one must be accepted. Five consecutive cold-evaluation rounds found a hole
in that property, and each was one cell of a grid nobody had written down.
`--packages` runs each carrier again across a package boundary, which is the
question the ceiling is actually for: a `capabilities = []` dependency that
holds an effectful function value has to fail the build in its *consumer*.

`scripts/fuzz_handlers.py` covers what the other generators' grammars cannot
reach: effect handlers and pattern binders, which is where both of this
project's SIGSEGVs came from — an operation declared `-> () ! E` whose body
gave the bare `()` half, and a bare identifier in a pattern that happened to
name a nullary variant of another type. It varies where the handler literal is
written, whether a captured binding changes between that point and the `with`,
what the operation returns, and which pattern shapes the body matches.

`scripts/fuzz_extern.py` enumerates the other half of that property: every
spelling by which a declared C function can be named or called. Naming one is
the permission to call it, so each spelling costs the same row — but only some
were charged. `n.labs()` charged nothing while `labs(n)` charged `io`, so a
package declaring `capabilities = ["unsafe"]` was reported as reaching no `io`
while its binary called libc; and `unsafe { sqrt }` carried one onto
`par_map`'s workers. Eighteen spellings, each checked against a row missing
`io` (which must fail) and against the complete row (which must compile and
run).

`scripts/crosstest.sh` runs the same gate against a *cross-compiled* target to
prove the backend isn't accidentally host-specific — its last recorded run
(`site/facts.json`, 2026-10-25): **648 identical** for x86_64 built on arm64
and run under Rosetta. CI
(`.github/workflows/ci.yml`) is written to run build + tests + clippy + the
differential gate on linux-x86_64, macos-arm64 and macos-x86_64. It has not
run: the public repository keeps the workflow files in `ci/github-workflows/`
until a push carrying GitHub's `workflow` scope moves them into place. The
gates in this README ran on one arm64 Mac, the Linux ones in an Ubuntu virtual
machine on it.

`scripts/fuzz_modules.py` builds programs of more than one file, which nothing
else here does. Twenty positions a name from another module can stand in — a
parameter, a return type, an annotation, a list element, a map value, a tuple
component, an option payload, a struct field, a sum payload, four kinds of
alias, a generic argument, a closure capture, a `ref`, a handler — crossed with
how far away the declaring module is: named directly, named inside the library
that imported it, or named two hops away without importing it at all. Each cell
is a whole package tree, built and run three ways against an exact answer, so a
cell that compiles and prints the wrong number fails. A second round checks the
capability ceiling in both directions, because a checker that refuses every
package satisfies the first direction on its own. The alias cell is F68 and the
generic cell is F71.

Measured on this machine (user CPU time, release builds):

| benchmark | native | interpreter |
|---|---|---|
| `fib(32)` | 0.01s | 2.72s |
| 200k list pushes + sum | 0.00s | 0.08s |
| 300k filter + map pipeline | 0.01s | 0.15s |

## Concurrency

`parallel { spawn { ... } spawn { ... } }` is a **structured concurrency**
scope: every task spawned inside is joined before the scope exits, task bodies
are typechecked, `break`/`continue` cannot cross a task boundary, and spawning
is tracked as the `async` effect. Scopes nest, and both engines compile it.

A task body may only use bindings that existed before the `parallel` block
began, plus its own locals. Tasks run *after* the block finishes, so anything
the block declared — a loop variable included — is already gone; that is a
compile error ([T-TASK-CAPTURE]) rather than a runtime failure.

```grasm
var results: [i64] = []
parallel {
    spawn { results.push(work(10)) }
    spawn { results.push(work(100)) }
}
// both tasks are guaranteed complete here
```

**`parallel`/`spawn` is concurrency and determinism, not parallelism — on
purpose.** Tasks run on one thread in spawn order, so the same program always
produces the same output. That is not a missing feature: tasks share the
enclosing scope by design ([E-SPAWN-SHARED]), so running them concurrently
would race. Structure and reproducibility live here.

Throughput lives in `par_map`:

```grasm
let out = xs.par_map(|x| expensive(x))    // 5.9x on 8 cores
```

Two properties make that safe without a `Send` bound, a mutex, or a race
detector — and both are checked, not hoped for:

- **The function must be effect-free, and the compiler proves it.** Put a
  `print` inside and the build fails. The effect system already knows what a
  function does, so parallel-safety is a type-level fact.
- **Results come back in input order whatever the core count**
  ([E-PAR-MAP-ORDER]), so the answer never depends on the machine that ran it.

Anything the threaded path cannot take — boxed elements, boxed captures —
falls back to a sequential map. Slower, never wrong.

`parallel` and `spawn` are *contextual* keywords — they only introduce a scope
when a block follows, so code that already uses those words as function or
variable names keeps compiling.

## What the language guarantees today

- **No nulls** — `Option[T]` + `??` / `?.`-style access via `.get()`.
- **Errors are values** — `T ! E` unions; unhandled fallibles are compile
  errors; `try` propagates, `fail(e)` raises, `match Ok/Err` handles.
- **Ownership Tier-0** — `own` params move (use-after-move is a compile
  error), `inout` params are exclusive mutable places with real write-back,
  everything else copies (copy-on-write under the hood).
- **Effects as capabilities** — `print`/fs are the `io` effect; user effects
  (`effect Clock { ... }`) must be handled (`with E handled_by H { }`) before
  `main`; declared rows (`/ {io}`) are enforced upper bounds. A function
  cannot secretly touch the network of tomorrow.
- **Exhaustive matching** — sums, bools, Ok/Err, and bool-tuple products are
  coverage-checked with precise missing-case messages.

## Packages and capabilities

A package carries a `grasm.toml` manifest declaring its version, path
dependencies, and — the interesting part — the effects it is permitted to
perform:

```toml
[package]
name = "mathlib"
version = "0.2.0"
capabilities = []          # computes; touches nothing

[dependencies.utils]
path = "../utils"
version = "^0.3.0"         # 0.3.x, and no other line
```

`version` is optional and comes in two forms. `=0.3.1` is that version and no
other; `^0.3.1` — also written bare as `0.3.1` — is that version or any later
one that does not change the leading non-zero number. That is the same
compatibility rule [the stability policy](stability.md) states for the
language, so `^0.3.1` stops at `0.4.0` and `^1.2.3` stops at `2.0.0`.

A name resolves to exactly one package. Reaching one name through two
different directories is an error naming both, rather than the build linking
whichever copy the walk saw first and handing the other dependent something it
never asked for.

Drop the `path` and the dependency comes from a **registry** — a directory of
`<name>/<version>/` packages, found via `GRASM_REGISTRY` or the nearest
`.grasm/registry`. It is a directory rather than a service on purpose:
fetching packages is a different problem from deciding which ones to use, and
only the second is the language's business.

Versions are chosen by **minimal version selection**. Each requirement names a
lowest acceptable version; each package gets the highest floor anyone stated,
resolved to the lowest version the registry actually holds at or above it, and
that choice is then checked against every requirement. No search, no
backtracking — so the result is the same on every machine, and **adding a
dependency cannot silently upgrade one you already had**. Requirements that
cannot all hold are an error listing who asked for what:

```
error: no version of `text` satisfies every requirement:
  `app` requires ^2.0.0
  `old` requires ^1.0.0
```

This is where the capability ceiling starts earning its keep, because it now
applies to code you did not write. A registry package that ships a patch
release quietly reading the filesystem while still declaring
`capabilities = []` fails **every consumer's build**; and a published version
whose contents change under the same version number fails
`grasm deps --locked` on its checksum.

`grasm deps` resolves the graph (dependencies before dependents, cycles,
unsatisfied version requirements, and name mismatches reported), infers what
each package actually does from its source, and **fails the build if any
package exceeds its declared ceiling** —
in every consumer, at compile time. A dependency that quietly starts reading
files in a patch release breaks the build rather than shipping. See
[`examples/workspace/`](../examples/workspace/) for a runnable demonstration.

A ceiling is written in **effects**, so it is not a fixed permission list.
Declare `effect Network` and a package can be bounded by
`capabilities = ["Network"]` exactly as it is by `io`. The names are checked
against the effects the program actually defines, so a typo cannot masquerade
as a granted permission:

```
error: package `lib` declares capability `Netwrok`, which is not an effect
       this program defines — did you mean `Network`?
```

The lockfile records a SHA-256 over each package's sorted sources, so a change
to a dependency's contents is detectable.

Registries and version-range resolution are not implemented; dependencies are
path-based today.

### The supply-chain benchmark

The one row no other language in the comparison can fill.
`./scripts/security_bench.sh` runs the *same* tampered-dependency attack in
four languages: a trusted pure library's next version reads `/etc/passwd`,
keeping its signature and result.

| language | toolchain says | why |
|----------|----------------|-----|
| **Grasm** | **COMPILE ERROR** | dependency performs `[io]`, permits `[]` |
| Rust | builds clean | `std::fs` is ambient |
| Go | builds clean | `os.ReadFile` importable anywhere |
| Python | compiles clean | `open` needs no declaration |

Only Grasm's build fails, because the dependency's inferred `io` exceeds its
declared ceiling. The others put this on a different layer (runtime sandbox,
review, `cargo-vet`); the narrow, measured claim is that Grasm's *toolchain*
catches it and theirs do not. See `benchmarks/security/`.

## Specification

[`spec/`](../spec/) is the normative description of the language: lexical rules and
grammar, the type system, and evaluation semantics. Every rule carries a stable
tag such as **[E-ARITH-INT]**, and `cargo test -p grasm_spec` fails if a tagged
rule has no conformance program, if a program names a rule that no longer
exists, or if any program's behavior differs from what it declares. The
specification therefore cannot drift from the implementation without a red test.

On 2026-11-26, **268 normative clauses and 275 conformance programs** (the site
counts both from the tree each time it is written).

## Layout

| Path | What |
|---|---|
| `crates/grasm_syntax` | lexer, parser, AST, diagnostics, formatter |
| `crates/grasm_sema` | typechecker (inference, generics, effects rows, ownership) |
| `crates/grasm_interp` | definitional tree-walking interpreter + test runner |
| `crates/grasm_native` | Cranelift AOT backend (`grasm build --native`) |
| `crates/grasm_rt` | C-ABI runtime linked into native executables |
| `crates/grasm_lsp` | language server (`grasm lsp`) |
| `crates/grasm_pkg` | manifests, resolution, capability ceilings, lockfiles |
| `crates/grasm_spec` | specification conformance harness |
| `crates/grasm` | the `grasm` CLI |
| `compiler/` | the compiler in Grasm (Phase 4, not shipped): `front` (source to TIR), `mir`, `vcode`, `aarch64`, `x86_64`, `wasm32`, `macho`, `elf`, `link`, `rt` and its parts, `s3` (the backend's driver) and `grasm` (the command) |
| `tools/` | `tirinterp` (the TIR interpreter in Grasm), `gfmt`, `playground` (the playground module built by the Grasm wasm32 backend) |
| `examples/` | small demos (hello, errors, effects, ownership) |
| `projects/beginner` | validation: games, todo, text stats, unit converter |
| `projects/intermediate` | validation: JSON parser, CSV pipeline, KV store, calculator |
| `projects/advanced` | validation: router+middleware, scheduler, WAL mini-DB, **Mini-Grasm interpreter written in Grasm** |
| `spec/` | normative specification + one conformance program per clause |
| `editors/` | VS Code extension and LSP setup for other editors |
| `scripts/` | `difftest.sh` (native vs interpreter), `crosstest.sh` (cross-target), `fuzz_differential.py`, `fuzz_fallible.py`, `fuzz_generics.py`, `fuzz_rows.py`, `fuzz_handlers.py` and `fuzz_extern.py` (generated programs) |
| `MASTERPLAN.md` | the full v0.3 strategic blueprint |
| `docs/self-hosting.md` | Phase 4, the self-hosted toolchain: the plan, every part as built, and every gate's line |

## Status

Pre-alpha. v1.1.1 is the latest release, for Linux on x86-64 and arm64 only;
for macOS, on arm64 and x86_64, the latest is v1.1.0. arm64 macOS 26.7
refuses to start a native build without an `LC_UUID`, which v1.1.0's builds
lack; master fixes it, shown by CI's arm64 macOS job, and the fix reaches
macOS with the next macOS release (`docs/known-issues.md`).
What ships is the Rust implementation: Grasm-Core (the
master plan's §19 kernel language), modules, maps, self-contained builds, the
Cranelift native backend, the wasm build behind the playground, the language
server and debug adapter, structured concurrency with lightweight tasks, the
package manager with capability ceilings, and first-class function values. The
interpreter remains the reference semantics; the native backend is checked
against it on every program, on the host and on a cross-compiled target.
`docs/northstar.md` has the goals against measurements and
`docs/known-issues.md` every open defect.

The self-hosted toolchain (Phase 4, `docs/self-hosting.md`) is under way and
does not ship: the compiler in Grasm builds itself to a fixed point and targets
arm64 and x86-64 macOS and Linux and wasm32 ("The compiler in Grasm", above).
S8, the rest of the toolchain, is closed; S9, the cutover, is under way -- part one, the command on every host, is done (§6.32) -- and no Rust is removed yet, so
the Rust toolchain stays the oracle and the bootstrap.

CI runs on Linux x86-64, Linux arm64, arm64 macOS and x86-64 macOS since
2026-11-26; since 2026-11-29 every job passes, arm64 macOS's included,
which had stopped on the `LC_UUID` entry in `docs/known-issues.md`. CI runs the workflow's gates; the rest of
`scripts/allgates.sh` runs on one arm64 Mac. The Grasm compiler's five Linux
gates run in `elf.yml` on every push to master since 2026-11-30.

## Project

Apache-2.0 (`LICENSE`, `NOTICE`). Version 1.1.1 — `docs/stability.md` says
exactly what 1.0 commits to, and `spec/stability.md` records the level of every
normative clause. A clause with no recorded level fails the test suite, so the policy
cannot drift away from the specification.

- `CONTRIBUTING.md` — the gates, and the one rule the rest follows from
- `GOVERNANCE.md` — how decisions get made today, without pretending otherwise
- `SECURITY.md` — the threat model, and what it does not cover
- `CODE_OF_CONDUCT.md`, `CHANGELOG.md`
