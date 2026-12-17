"""The Grasm backend as a third engine for the generators.

The generators (`scripts/fuzz_*.py`) build each program they invent with
`grasm run` and the Cranelift build and hold the two to each other. Stage S3
of docs/self-hosting.md asks the same of the backend written in Grasm
(`compiler/s3`): every generated program the Cranelift build accepts is also
built this way -- `grasm tir`, the driver, `cc` with the runtime, as
`scripts/lib/s3.sh` links the corpus -- and run beside the Cranelift binary
with the same arguments, environment and input. Its stdout, exit status and
stderr must be the Cranelift build's byte for byte (both are native builds,
so neither prints a panic trace), and when that build returns from `main`
the Grasm one must also have nothing live at exit.

There is one copy of this, here, and every generator calls it, because F47
is what three copies of a rule did to the trace filter.

What each program comes to, counted:

  * agreed    -- built, linked, and identical;
  * declined  -- the driver refused it by name (exit 3, "outside the subset",
                 each reason printed). Counted and its reasons shown, never
                 counted as agreeing;
  * failed    -- anything else: no TIR, the driver crashed or its allocation
                 checker objected, the object did not link, or the binary
                 answered differently or held allocations at exit.

A generator fails on any failure, and also when nothing was compared at all:
an engine that silently skipped every program would otherwise read as one
that agreed with all of them.

`S3=<binary>` uses that driver instead of building one, and `S3_EXTRA` adds
arguments to each compilation, as the S3 gates take them (the controls in
`scripts/s3controls.sh` point them at a broken one). `S3_RT=` names the
runtime to link, and `S3_LINKER=` a linker to link with instead of `cc`
(compiler/link, docs/self-hosting.md stage S4), as `scripts/lib/s3.sh` takes
it; `FRONT=` a frontend to make the TIR with in place of `grasm tir`
(`compiler/front`'s `front tir`; `scripts/withstage.sh`, §6.14).

`S3_TARGET=x86_64` points all of it at the x86-64 backend (docs/self-hosting.md
§6.16, stage S7), run under Rosetta: the driver compiles with
`--target x86_64`, links with `cc -arch x86_64` (or `S3_LINKER`) and the Rust
runtime built for x86_64-apple-darwin (`S3_RT_X64=` another), and is held to
a reference built here from the same source -- the Cranelift build for
x86_64-apple-darwin with that runtime, linked by `cc -arch x86_64` -- not to
the generator's arm64 binary, so the two sides share an architecture and its
libm. Both run as `arch -x86_64 <binary>`, with twice the generator's time
limit; a run killed by SIGKILL is run once more from a fresh inode, as
`lib/inplace.py` does for arm64 (it looks through `arch`).
"""

import importlib.util as _ilu
import os
import platform
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_spec = _ilu.spec_from_file_location("inplace", os.path.join(os.path.dirname(os.path.abspath(__file__)), "inplace.py"))
_inplace = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_inplace)


def _run(cmd, timeout, env=None, stdin=None, cwd=None):
    """(exit, stdout, stderr) as bytes; 124 and b"timeout" when it overran."""
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
            env=env,
            input=stdin,
            stdin=None if stdin is not None else subprocess.DEVNULL,
            cwd=cwd,
        )
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, b"", b"timeout"


X64_TRIPLE = "x86_64-apple-darwin"


def target():
    """`S3_TARGET`: "" for arm64, the host, or "x86_64"; anything else is an
    error, raised rather than read as arm64."""
    t = os.environ.get("S3_TARGET") or ""
    if t not in ("", "x86_64"):
        raise SystemExit(f"S3_TARGET={t}: the targets are x86_64 and the host (unset)")
    return t


def _rustfinal():
    """`scripts/lib/rustfinal.py`: the Rust reference, named and checked
    (docs/self-hosting.md §6.36, decision (Q2))."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import rustfinal
    return rustfinal


def runtime(root=ROOT):
    """The Rust runtime archive for the target: `S3_RT`/`S3_RT_X64`, else
    the Rust reference's (the checkout's own build when no RUST_FINAL is
    named and GRASM is the checkout's)."""
    if target() == "x86_64":
        return os.environ.get("S3_RT_X64") or _rustfinal().path(X64_TRIPLE + "/libgrasm_rt_abi.a")
    return os.environ.get("S3_RT") or _rustfinal().path("libgrasm_rt_abi.a")


def driver_args():
    """What the driver is given for the target."""
    return ["--target", "x86_64"] if target() == "x86_64" else []


def runner():
    """What a binary for the target is run under: `arch -x86_64` for x86-64."""
    return ["arch", "-x86_64"] if target() == "x86_64" else []


def link_command(obj, rt, exe):
    """The command that links an object with the runtime: `cc` (`-arch
    x86_64` for that target), or the linker `S3_LINKER` names, which takes
    the architecture from the object, with -dead_strip either way."""
    linker = os.environ.get("S3_LINKER")
    if linker:
        return [linker, obj, rt, "-dead_strip", "-o", exe]
    arch = ["-arch", "x86_64"] if target() == "x86_64" else []
    return ["cc"] + arch + [obj, rt, "-o", exe, "-Wl,-dead_strip"]


def write_in_place(stage, out):
    """Moves `stage` to `out`, keeping `out`'s inode when it exists."""
    with open(stage, "rb") as f:
        data = f.read()
    if os.path.exists(out):
        with open(out, "r+b") as f:
            f.truncate(0)
            f.write(data)
        os.remove(stage)
        _inplace.reused(out)
    else:
        os.replace(stage, out)


def _clean(err):
    return b"leak check: nothing live at exit" in err.splitlines()


def _short(b, n=300):
    if isinstance(b, bytes):
        b = b.decode("utf-8", "replace")
    b = b.strip()
    return b if len(b) <= n else b[: n // 2] + " ... " + b[-n // 2 :]


class Engine:
    """The Grasm backend, built once per generator run."""

    def __init__(self, grasm, work, root=ROOT):
        self.grasm = grasm
        self.work = work
        self.error = None
        self.rf = None
        self.rf_agreed = 0
        self.target = target()
        self.rt = runtime(root)
        self.extra = driver_args() + (os.environ.get("S3_EXTRA") or "").split()
        self.run = runner()
        self.offered = 0
        self.agreed = 0
        self.declined = 0
        self.failed = 0
        self.leak_checked = 0
        self.reasons = {}
        self.failures = []
        self.exe = os.path.join(work, "s3.bin")
        self.tir = os.path.join(work, "s3.tir")
        self.obj = os.path.join(work, "s3.o")
        # The x86-64 reference: its object and its binary.
        self.xref = os.path.join(work, "s3.xref")
        self.xref_obj = self.xref + ".o"
        # The engine builds for a macOS host: the driver's default target is
        # arm64 Mach-O and the link is `cc ... -Wl,-dead_strip`. On any other
        # host (CI's Linux runners) it is not run, and `report` says so rather
        # than counting 120 link failures or passing in silence. The Linux
        # objects compiler/s3 writes are held by `elfsubset` instead
        # (docs/self-hosting.md §6.18).
        # An x86-64 Mac (CI's macos-15-intel) cannot run the arm64 default
        # either; there x86-64 is held by `xs3subset` from an arm64 Mac.
        self.host = platform.system()
        self.not_here = None
        if self.host != "Darwin":
            self.not_here = (f"s3 engine: not run on {self.host}: compiler/s3 is held here on "
                             "arm64 macOS hosts only; its Linux objects by elfsubset "
                             "(docs/self-hosting.md §6.18)")
        elif platform.machine() != "arm64":
            self.not_here = (f"s3 engine: not run on a {platform.machine()} Mac: compiler/s3 is "
                             "held here on arm64 macOS hosts only; its x86-64 objects by "
                             "xs3subset (docs/self-hosting.md §6.16)")
        if self.not_here:
            self.driver = None
            self.own_driver = False
            return
        if not os.path.isfile(self.rt):
            self.error = f"the runtime {self.rt} is missing"
        # With RUST_FINAL named, GRASM is the Grasm command and its `run` and
        # `build --native` are the generator's first two engines; the Rust
        # reference's interpreter and Cranelift build are the third and
        # fourth (docs/self-hosting.md §6.36, B2), held to them program by
        # program while the language is frozen.
        if _rustfinal().mode() == "kit":
            rf = _rustfinal()
            self.rf = rf.path("grasm")
            rf.roles(self.rf, grasm)
            self.rf_bin = os.path.join(work, "rf.bin")
        self.driver = os.environ.get("S3")
        self.own_driver = not self.driver
        if self.driver:
            if not os.access(self.driver, os.X_OK):
                self.error = f"S3={self.driver} is not an executable"
        else:
            self.driver = os.path.join(work, "s3")
            p = subprocess.run(
                [grasm, "build", os.path.join(root, "compiler", "s3", "src", "main.gr"),
                 "--native", "-o", self.driver],
                capture_output=True, text=True, cwd=root)
            if p.returncode != 0 or not os.path.exists(self.driver):
                self.error = "compiler/s3 does not build:\n" + (p.stdout + p.stderr)[:1200]

    # ----- one program --------------------------------------------------------

    def _fail(self, label, why):
        self.failed += 1
        self.failures.append((label, why))
        return "failed"

    def _link(self):
        """Links the object into `self.exe`, keeping its inode (`lib/inplace.py`)."""
        stage = self.exe + ".stage"
        p = subprocess.run(link_command(self.obj, self.rt, stage), capture_output=True, text=True)
        if p.returncode != 0 or not os.path.exists(stage):
            if os.path.exists(stage):
                os.remove(stage)
            return p.stdout + p.stderr
        write_in_place(stage, self.exe)
        return None

    def _x64_reference(self, src, cwd):
        """Builds the Cranelift x86-64 reference for `src` into `self.xref`:
        the object from `grasm build --target`, linked by `cc -arch x86_64`
        with the runtime. Answers None, or why it did not build."""
        for path in (self.xref_obj,):
            if os.path.exists(path):
                os.remove(path)
        b = _run([self.grasm, "build", src, "--native", "--target", X64_TRIPLE, "-o", self.xref],
                 timeout=300, cwd=cwd)
        if b[0] != 0 or not os.path.exists(self.xref_obj):
            return f"`grasm build --target {X64_TRIPLE}` answered {b[0]}: {_short(b[2] + b[1])}"
        stage = self.xref + ".stage"
        p = subprocess.run(["cc", "-arch", "x86_64", self.xref_obj, self.rt, "-o", stage, "-Wl,-dead_strip"],
                           capture_output=True, text=True)
        if p.returncode != 0 or not os.path.exists(stage):
            if os.path.exists(stage):
                os.remove(stage)
            return f"`cc -arch x86_64` does not link it: {_short(p.stdout + p.stderr)}"
        write_in_place(stage, self.xref)
        return None

    def check(self, src, ref, label, args=(), env=None, stdin=None, cwd=None,
              timeout=60, interp=None, leak=True):
        """Builds `src` with the Grasm backend and runs it beside `ref`.

        `ref` is the Cranelift binary the generator built from the same
        source (for `S3_TARGET=x86_64`, one built here for x86-64 instead);
        both run with `args`, `env` (the whole environment, as
        `subprocess` takes it), `stdin` (bytes or text) and `cwd`. `interp`,
        if given, is what `grasm run` printed, (exit, stdout), and is shown
        beside a disagreement so it says which engine moved. Answers
        "agreed", "declined" or "failed", and counts it.
        """
        if self.not_here:
            return "not run"
        self.offered += 1
        if self.error:
            return self._fail(label, self.error)
        if isinstance(stdin, str):
            stdin = stdin.encode()
        for path in (self.tir, self.obj):
            if os.path.exists(path):
                os.remove(path)
        t = _run([os.environ.get("FRONT") or self.grasm, "tir", src], timeout=120, cwd=cwd)
        if t[0] != 0:
            tool = "front tir" if os.environ.get("FRONT") else "grasm tir"
            return self._fail(label, f"`{tool}` failed ({t[0]}): {_short(t[2])}")
        with open(self.tir, "wb") as f:
            f.write(t[1])
        c = _run([self.driver, self.tir, "-o", self.obj] + self.extra, timeout=120)
        if c[0] == 3:
            self.declined += 1
            for line in c[2].decode("utf-8", "replace").splitlines():
                # Counted by what was refused, not where: a span per program
                # would make every reason its own line.
                line = re.sub(r" @[0-9]+:[0-9]+", "", line.strip())
                if line:
                    self.reasons[line] = self.reasons.get(line, 0) + 1
            return "declined"
        if c[0] != 0 or not os.path.exists(self.obj):
            return self._fail(label, f"the Grasm backend answered {c[0]}: {_short(c[2] + c[1])}")
        why = self._link()
        if why is not None:
            return self._fail(label, f"the object does not link: {_short(why)}")
        if self.target == "x86_64":
            why = self._x64_reference(src, cwd)
            if why is not None:
                return self._fail(label, f"the x86-64 reference: {why}")
            ref = self.xref
            timeout = 2 * timeout
        cmd_tail = list(args)
        want = _run(self.run + [ref] + cmd_tail, timeout, env, stdin, cwd)
        got = _run(self.run + [self.exe] + cmd_tail, timeout, env, stdin, cwd)
        # Two runs stopped at the limit print the same nothing; that is not
        # agreement.
        if want == (124, b"", b"timeout") or got == (124, b"", b"timeout"):
            return self._fail(label, f"ran past {timeout}s: Cranelift exit {want[0]}, "
                                     f"Grasm backend exit {got[0]}")
        if want != got:
            parts = [f"Cranelift exit {want[0]}, Grasm backend exit {got[0]}"]
            if interp is not None:
                irc, iout = interp
                if isinstance(iout, str):
                    iout = iout.encode()
                side = []
                if (irc, iout) == (want[0], want[1]):
                    side.append("the interpreter agrees with Cranelift")
                if (irc, iout) == (got[0], got[1]):
                    side.append("the interpreter agrees with the Grasm backend")
                parts.append("; ".join(side) or f"the interpreter agrees with neither (exit {irc})")
            parts.append(f"  Cranelift stdout: {_short(want[1])!r}  stderr: {_short(want[2], 200)!r}")
            parts.append(f"  Grasm     stdout: {_short(got[1])!r}  stderr: {_short(got[2], 200)!r}")
            return self._fail(label, "\n".join(parts))
        if leak and want[0] == 0:
            lenv = dict(env if env is not None else os.environ)
            lenv["GRASM_LEAK_CHECK"] = "1"
            lk = _run(self.run + [self.exe] + cmd_tail, timeout, lenv, stdin, cwd)
            if not (lk[0] == 0 and _clean(lk[2])):
                # Held to the Cranelift build's standard, not past it: when
                # that build holds something at exit too, this is not where
                # the difference is.
                rk = _run(self.run + [ref] + cmd_tail, timeout, lenv, stdin, cwd)
                if rk[0] == 0 and _clean(rk[2]):
                    return self._fail(label, f"the Grasm build holds allocations at exit "
                                             f"(exit {lk[0]}): {_short(lk[2], 200)}")
            else:
                self.leak_checked += 1
        if self.rf and self.target != "x86_64":
            why = self._rust_final(src, ref, cmd_tail, timeout, env, stdin, cwd, interp)
            if why is not None:
                return self._fail(label, why)
            self.rf_agreed += 1
        self.agreed += 1
        return "agreed"

    def _rust_final(self, src, ref, tail, timeout, env, stdin, cwd, interp):
        """The Rust reference's two engines against the Grasm command's: its
        Cranelift build against GRASM's native binary, its interpreter
        against GRASM's `grasm run` (when the generator gave that)."""
        if os.path.exists(self.rf_bin):
            os.remove(self.rf_bin)
        b = _run([self.rf, "build", src, "--native", "-o", self.rf_bin], 300, cwd=cwd)
        if b[0] != 0 or not os.path.exists(self.rf_bin):
            return f"rust-final's Cranelift build failed ({b[0]}): {_short(b[2] + b[1])}"
        want = _run([self.rf_bin] + list(tail), timeout, env, stdin, cwd)
        got = _run([ref] + list(tail), timeout, env, stdin, cwd)
        if want != got:
            return (f"rust-final's Cranelift build exit {want[0]}, the Grasm command's native build "
                    f"exit {got[0]}\n  Cranelift stdout: {_short(want[1])!r}\n  Grasm     stdout: {_short(got[1])!r}")
        if interp is not None:
            irc, iout = interp
            if isinstance(iout, str):
                iout = iout.encode()
            r = _run([self.rf, "run", src] + list(tail), timeout, env, stdin, cwd)
            if (r[0], r[1]) != (irc, iout):
                return (f"rust-final's interpreter exit {r[0]}, the Grasm command's `grasm run` exit {irc}"
                        f"\n  Rust  stdout: {_short(r[1])!r}\n  Grasm stdout: {_short(iout)!r}")
        return None

    # ----- the verdict --------------------------------------------------------

    def summary(self):
        name = "s3 engine (x86_64, under Rosetta)" if self.target == "x86_64" else "s3 engine"
        # rust-final's engines run beside the arm64 engine only (the x86-64
        # engine has no Rust twin here), so the field is printed only where it
        # compares: a "rust-final agreed: 0" on the x86-64 line read as the
        # engine's own count (docs/self-hosting.md section 6.36).
        rf = f"   rust-final agreed: {self.rf_agreed}" if self.rf and self.target != "x86_64" else ""
        return (f"{name}: offered: {self.offered}   agreed: {self.agreed}   "
                f"declined: {self.declined}   failed: {self.failed}   "
                f"leak-checked: {self.leak_checked}{rf}")

    def report(self, show=5):
        """Prints the failures, the reasons for refusals, and the summary.
        Answers True when this engine passes."""
        if self.not_here:
            print(self.not_here)
            return True
        for label, why in self.failures[:show]:
            print(f"S3 DISAGREES {label}: {why}")
        if len(self.failures) > show:
            print(f"  ... and {len(self.failures) - show} more")
        if self.reasons:
            print("the Grasm backend declined, by reason (counted, not agreement):")
            top = sorted(self.reasons.items(), key=lambda kv: (-kv[1], kv[0]))
            for line, n in top[:8]:
                print(f"  {n:5d}  {_short(line, 200)}")
        print(self.summary())
        if self.failed:
            return False
        if self.agreed == 0:
            print("the Grasm backend compared nothing: an engine that skipped every "
                  "program would read the same")
            return False
        if self.rf and self.target != "x86_64" and self.rf_agreed != self.agreed:
            print(f"rust-final's engines held {self.rf_agreed} of the {self.agreed} programs agreed: "
                  "every one must be")
            return False
        return True

    def cleanup(self):
        """Removes what this engine wrote, for a generator that keeps its
        directory."""
        mine = [self.tir, self.obj, self.exe, self.exe + ".stage", self.xref, self.xref_obj,
                self.xref + ".stage"]
        if self.own_driver:
            mine.append(self.driver)
        for path in mine:
            if os.path.exists(path):
                os.remove(path)
