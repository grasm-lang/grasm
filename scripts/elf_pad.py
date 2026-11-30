#!/usr/bin/env python3
"""Writes a relocatable ELF object that defines nothing but K global names,
so that a link holds K more names in GNU ld's symbol hash table
(docs/self-hosting.md §6.30; `scripts/linkdiff_elf.sh`'s growth points).

    elf_pad.py <aarch64|x86_64> <k> <out.o>

The object has a `.data` section of eight zero bytes that nothing refers
to, so `--gc-sections` drops it, K global object symbols `elfpad_<n>` at its
start, and an empty `.note.GNU-stack`, so that no linker thinks the stack
should be executable. The object is read back and its symbols counted
before it is kept: K globals, each defined in `.data`, the names distinct.
The same arguments always write the same bytes.
"""
import struct
import sys

EM = {"aarch64": 183, "x86_64": 62}


def write(machine, k):
    shstr = b"\0.data\0.note.GNU-stack\0.symtab\0.strtab\0.shstrtab\0"

    def at(name):
        return shstr.index(b"\0" + name + b"\0") + 1

    strtab = bytearray(b"\0")
    syms = bytearray(24)  # the null symbol
    for n in range(k):
        off = len(strtab)
        strtab += b"elfpad_%d\0" % n
        # st_name, st_info (GLOBAL << 4 | OBJECT), st_other, st_shndx (.data = 1), value, size
        syms += struct.pack("<IBBHQQ", off, (1 << 4) | 1, 0, 1, 0, 0)
    data = bytes(8)
    body = bytearray()
    offs = {}
    for name, blob, align in ((b".data", data, 8), (b".symtab", bytes(syms), 8), (b".strtab", bytes(strtab), 1), (b".shstrtab", shstr, 1)):
        while (64 + len(body)) % align:
            body += b"\0"
        offs[name] = (64 + len(body), len(blob))
        body += blob
    while (64 + len(body)) % 8:
        body += b"\0"
    shoff = 64 + len(body)
    sh = bytearray(64)  # the null section
    o, n = offs[b".data"]
    sh += struct.pack("<IIQQQQIIQQ", at(b".data"), 1, 3, 0, o, n, 0, 0, 8, 0)
    sh += struct.pack("<IIQQQQIIQQ", at(b".note.GNU-stack"), 1, 0, 0, shoff, 0, 0, 0, 1, 0)
    o, n = offs[b".symtab"]
    sh += struct.pack("<IIQQQQIIQQ", at(b".symtab"), 2, 0, 0, o, n, 4, 1, 8, 24)
    o, n = offs[b".strtab"]
    sh += struct.pack("<IIQQQQIIQQ", at(b".strtab"), 3, 0, 0, o, n, 0, 0, 1, 0)
    o, n = offs[b".shstrtab"]
    sh += struct.pack("<IIQQQQIIQQ", at(b".shstrtab"), 3, 0, 0, o, n, 0, 0, 1, 0)
    ehdr = b"\x7fELF" + bytes([2, 1, 1, 0]) + bytes(8)
    ehdr += struct.pack("<HHIQQQIHHHHHH", 1, EM[machine], 1, 0, 0, shoff, 0, 64, 0, 0, 64, 6, 5)
    return ehdr + bytes(body) + bytes(sh)


def count(blob):
    """The global symbols the object defines, by name, read back from it."""
    shoff, = struct.unpack_from("<Q", blob, 0x28)
    shnum, = struct.unpack_from("<H", blob, 0x3C)
    secs = [struct.unpack_from("<IIQQQQIIQQ", blob, shoff + 64 * i) for i in range(shnum)]
    symtab = [s for s in secs if s[1] == 2]
    if len(symtab) != 1:
        raise SystemExit("elf_pad.py: the object has no one .symtab")
    st = symtab[0]
    strs = secs[st[6]]
    names = []
    for i in range(st[7], st[5] // 24):
        name, info, other, shndx, value, size = struct.unpack_from("<IBBHQQ", blob, st[4] + 24 * i)
        if info >> 4 != 1 or shndx != 1:
            raise SystemExit(f"elf_pad.py: symbol {i} is not a global defined in .data")
        names.append(blob[strs[4] + name: blob.index(b"\0", strs[4] + name)])
    return names


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in EM or not sys.argv[2].isdigit():
        print(__doc__)
        return 2
    k = int(sys.argv[2])
    blob = write(sys.argv[1], k)
    names = count(blob)
    if len(names) != k or len(set(names)) != k:
        raise SystemExit(f"elf_pad.py: wrote {len(names)} globals, {len(set(names))} of them distinct, wanting {k}")
    with open(sys.argv[3], "wb") as f:
        f.write(blob)
    return 0


if __name__ == "__main__":
    sys.exit(main())
