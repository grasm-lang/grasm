#!/usr/bin/env python3
"""Two files byte for byte, for `scripts/ddc.sh` (docs/self-hosting.md §6.33).

    ddc_cmp.py EXPECTED GOT
    ddc_cmp.py --text-section FILE      the offset of the code section's
                                        first byte (for the c-byte control)

Prints `the same` and exits 0, or `first difference at offset N (0xN), in
<where>; M bytes differ` and exits 1, where <where> is the Mach-O segment and
section (`__TEXT,__text`), the load commands, the code signature, or the ELF
section (`.text`) holding offset N of EXPECTED. A file shorter than the other
differs at the shorter one's end. Exits 2 when a file cannot be read.
"""
import struct
import sys


def macho_regions(data):
    """(start, end, name) for each region of a 64-bit Mach-O file."""
    if len(data) < 32 or struct.unpack_from("<I", data, 0)[0] != 0xFEEDFACF:
        return None
    ncmds, sizeofcmds = struct.unpack_from("<II", data, 16)
    out = [(0, 32, "the Mach-O header"), (32, 32 + sizeofcmds, "the load commands")]
    off = 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            seg = data[off + 8:off + 24].rstrip(b"\0").decode("latin-1")
            fileoff, filesize = struct.unpack_from("<QQ", data, off + 40)
            nsects = struct.unpack_from("<I", data, off + 64)[0]
            s = off + 72
            for _ in range(nsects):
                sect = data[s:s + 16].rstrip(b"\0").decode("latin-1")
                segn = data[s + 16:s + 32].rstrip(b"\0").decode("latin-1")
                size_ = struct.unpack_from("<Q", data, s + 40)[0]
                offset = struct.unpack_from("<I", data, s + 48)[0]
                if offset and size_:
                    out.append((offset, offset + size_, f"{segn},{sect}"))
                s += 80
            if filesize:
                out.append((fileoff, fileoff + filesize, f"the segment {seg or '(unnamed)'}"))
        elif cmd == 0x1D:  # LC_CODE_SIGNATURE
            dataoff, datasize = struct.unpack_from("<II", data, off + 8)
            out.append((dataoff, dataoff + datasize, "the code signature"))
        elif cmd == 0x2:  # LC_SYMTAB
            symoff, nsyms, stroff, strsize = struct.unpack_from("<IIII", data, off + 8)
            out.append((symoff, symoff + 16 * nsyms, "the symbol table"))
            out.append((stroff, stroff + strsize, "the string table"))
        off += size
    return out


def elf_regions(data):
    """(start, end, name) for each section of a 64-bit little-endian ELF file."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return None
    shoff = struct.unpack_from("<Q", data, 40)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 58)
    out = [(0, 64, "the ELF header")]
    if not shoff or shstrndx >= shnum:
        return out
    secs = []
    for i in range(shnum):
        h = shoff + i * shentsize
        name, typ = struct.unpack_from("<II", data, h)
        off, size = struct.unpack_from("<QQ", data, h + 24)
        secs.append((name, typ, off, size))
    stroff = secs[shstrndx][2]
    for name, typ, off, size in secs:
        if typ == 8 or not size:  # SHT_NOBITS
            continue
        end = data.index(b"\0", stroff + name)
        out.append((off, off + size, data[stroff + name:end].decode("latin-1") or "(unnamed)"))
    out.append((shoff, shoff + shnum * shentsize, "the section headers"))
    return out


def where(data, at):
    regions = macho_regions(data) or elf_regions(data) or []
    best = None
    for start, end, name in regions:
        if start <= at < end and (best is None or end - start < best[1] - best[0]):
            best = (start, end, name)
    return best[2] if best else "no section"


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--text-section":
        data = open(sys.argv[2], "rb").read()
        for start, end, name in (macho_regions(data) or elf_regions(data) or []):
            if name in ("__TEXT,__text", ".text"):
                print(start)
                return 0
        print("no code section", file=sys.stderr)
        return 2
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    try:
        a = open(sys.argv[1], "rb").read()
        b = open(sys.argv[2], "rb").read()
    except OSError as e:
        print(f"cannot read: {e}")
        return 2
    if a == b:
        print("the same")
        return 0
    n = min(len(a), len(b))
    first = next((i for i in range(n) if a[i] != b[i]), n)
    count = sum(1 for i in range(n) if a[i] != b[i]) + abs(len(a) - len(b))
    sizes = "" if len(a) == len(b) else f" ({len(a)} and {len(b)} bytes)"
    print(f"first difference at offset {first} ({first:#x}), in {where(a, first)}; {count} bytes differ{sizes}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
