#!/usr/bin/env python3
"""Whether two debug-adapter sessions differ only in how long a trace is.

    dapmask.py <rust answers> <grasm answers>

Exit 0 when the two framed answer streams are the same once a frame that
stands many times in a row in a stack trace is written once: an endless
recursion ends where each command's stack or count does ([E-RECURSION-DEPTH]),
and its trace names the same frame as many times as it went down. Prints how
many lines each trace has; exit 1, saying where, otherwise.
"""
import json
import re
import sys


def messages(path):
    d = open(path, "rb").read()
    i, out = 0, []
    while i < len(d):
        m = re.match(rb"Content-Length: (\d+)\r\n\r\n", d[i:i + 80])
        if not m:
            out.append(("unframed", d[i:i + 80]))
            break
        n = int(m.group(1))
        s = i + m.end()
        out.append(("ok", d[s:s + n]))
        i = s + n
    return out


def once(body):
    """The message with each run of one frame written once, and its lines."""
    j = json.loads(body)
    b = j.get("body")
    if j.get("event") != "output" or not str(b.get("output", "")).startswith("stack trace (innermost first):\n"):
        return j, 0
    lines = b["output"].split("\n")
    b["output"] = [x for k, x in enumerate(lines) if k == 0 or x != lines[k - 1]]
    return j, len(lines)


a, b = messages(sys.argv[1]), messages(sys.argv[2])
if len(a) != len(b):
    print("%d and %d messages" % (len(a), len(b)))
    sys.exit(1)
said = "the same"
for k, (x, y) in enumerate(zip(a, b)):
    if x == y:
        continue
    if x[0] != "ok" or y[0] != "ok":
        print("message %d differs" % (k + 1))
        sys.exit(1)
    (p, n), (q, m) = once(x[1]), once(y[1])
    if p != q or not n:
        print("message %d differs outside a trace" % (k + 1))
        sys.exit(1)
    said = "message %d: a trace of %d lines from Rust, %d from Grasm" % (k + 1, n, m)
print(said)
sys.exit(0)
