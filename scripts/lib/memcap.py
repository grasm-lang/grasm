"""Runs a command with a bound on its memory: its physical footprint, read
from the kernel every 50 ms (`proc_pid_rusage`, macOS; `/proc/PID/status`'s
VmRSS on Linux). Past the bound the command is killed and this exits 137,
saying so on stderr; otherwise it exits as the command did.

    python3 scripts/lib/memcap.py MB -- COMMAND...

The runtime generators use it so that a planted fault which makes a program
grow without end -- `rtcontrols`' str-cow, an append made in place on a
string something else holds, doubled round after round -- ends as that
generator's own verdict (the two runtimes then differ: one finished, one was
stopped at the bound) and not as a machine that swaps until something else
stops it (docs/self-hosting.md §6.36). Stdin, stdout and stderr are the
command's own.
"""
import ctypes
import os
import platform
import signal
import subprocess
import sys
import time


class _RusageV0(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins",
        "wired_size", "resident_size", "phys_footprint", "proc_start_abstime", "proc_exit_abstime")]


def footprint_reader():
    if platform.system() == "Darwin":
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        lib.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(_RusageV0)]

        def read(pid):
            r = _RusageV0()
            return r.phys_footprint if lib.proc_pid_rusage(pid, 0, ctypes.byref(r)) == 0 else 0
        return read

    def read(pid):
        try:
            for line in open(f"/proc/{pid}/status"):
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) * 1024
        except OSError:
            pass
        return 0
    return read


def main():
    a = sys.argv[1:]
    if len(a) < 3 or a[1] != "--":
        sys.exit("usage: memcap.py MB -- COMMAND...")
    cap = int(a[0]) * 1024 * 1024
    read = footprint_reader()
    p = subprocess.Popen(a[2:])
    peak = 0
    while p.poll() is None:
        f = read(p.pid)
        peak = max(peak, f)
        if f > cap:
            p.send_signal(signal.SIGKILL)
            p.wait()
            sys.stderr.write(f"memcap: stopped at {f // (1024 * 1024)} MB, past the bound of {a[0]} MB\n")
            sys.exit(137)
        time.sleep(0.05)
    rc = p.returncode
    # MEMCAP_PEAKS=<file> appends each run's peak there (not to stderr, which
    # the generators compare), so a gate's normal footprint can be measured.
    # The sampled footprint misses a run shorter than one sample; the
    # kernel's own maximum resident size of the finished child does not.
    if os.environ.get("MEMCAP_PEAKS"):
        import resource
        rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        rss = rss if platform.system() == "Darwin" else rss * 1024
        with open(os.environ["MEMCAP_PEAKS"], "a") as f:
            f.write(f"{rss / (1024 * 1024):.1f} MB max resident, {peak // (1024 * 1024)} MB footprint sampled, "
                    f"exit {rc}: {' '.join(a[2:])[:120]}\n")
    sys.exit(rc if rc >= 0 else 128 - rc)


if __name__ == "__main__":
    main()
