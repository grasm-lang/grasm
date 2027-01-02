# The oracle for packages/pycookies: CPython 3.13's http.cookies, 3.13.14 or
# later. Text is UTF-8 in hex, '-' when empty. A line loads a header ('ld
# <hex>'), sets values and attributes ('st <key> <value> [<key> <attr>
# <value|~>]...'), or writes a Morsel made by hand, past every check on the
# way in ('mo <key> <value> <coded> [<attr> <value|~>]...').
import sys
from http import cookies

# The package follows the refusal of control characters, which 3.13.12,
# 3.13.13 and 3.13.14 brought. An older Python is no oracle for it.
if sys.version_info[:2] != (3, 13) or sys.version_info < (3, 13, 14):
    sys.exit("pycookies follows CPython 3.13.14 and later in what it refuses, and this is " + sys.version.split()[0])


def unhex(h):
    return "" if h == "-" else bytes.fromhex(h).decode("utf-8")


def hx(s):
    return s.encode("utf-8").hex() or "-"


def state(c, err):
    vals = ",".join(hx(k) + "=" + hx(c[k].value) for k in sorted(c.keys())) or "-"
    try:
        out = hx(c.output())
    except cookies.CookieError as e:
        out = "E:" + hx(str(e))
    return (err or "-") + " " + out + " " + vals


def by_hand(f):
    m = cookies.Morsel()
    m._key, m._value, m._coded_value = unhex(f[1]), unhex(f[2]), unhex(f[3])
    for i in range(4, len(f), 2):
        dict.__setitem__(m, unhex(f[i]), None if f[i + 1] == "~" else unhex(f[i + 1]))
    c = cookies.SimpleCookie()
    dict.__setitem__(c, m._key, m)
    return state(c, None)


def line(f):
    if f[0] == "mo":
        return by_hand(f)
    c = cookies.SimpleCookie()
    err = None
    try:
        if f[0] == "ld":
            c.load(unhex(f[1]))
        else:
            c[unhex(f[1])] = unhex(f[2])
            rest = f[3:]
            for i in range(0, len(rest), 3):
                c[unhex(rest[i])][unhex(rest[i + 1])] = None if rest[i + 2] == "~" else unhex(rest[i + 2])
    except cookies.CookieError as e:
        err = "E:" + hx(str(e))
    except KeyError as e:
        err = "K:" + hx(str(e))
    return state(c, err)


out = []
for l in sys.stdin:
    l = l.rstrip("\n")
    if l:
        out.append(line(l.split(" ")))
sys.stdout.write("".join(o + "\n" for o in out))
