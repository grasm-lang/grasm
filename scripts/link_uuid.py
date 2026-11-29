#!/usr/bin/env python3
"""A shipped executable is its UUID-less twin with an LC_UUID put in, byte for byte.

    scripts/link_uuid.py sha256 <ref> <ours>
    scripts/link_uuid.py own <ref> <ours>

For `scripts/linkdiff.sh` and `scripts/linkdiff_x64.sh` (docs/self-hosting.md
§6.28). `<ref>` has no LC_UUID: `strip -no_uuid`'s output, or compiler/link's
with `-no_uuid`. The expected file is built from it alone, here, and must be
`<ours>` byte for byte:

  * an LC_UUID (cmd 0x1b, 24 bytes) after LC_LOAD_DYLINKER, where ld writes
    it, the commands after it moved up by 24 into the zeros ld left for it
    and the header's ncmds and sizeofcmds counting it;
  * its value: with `sha256`, compiler/link's -- the first 16 bytes of the
    SHA-256 of everything before the code signature (the whole file when
    unsigned), the UUID's own 16 bytes zero, then the version nibble 8 and the
    RFC 4122 variant; with `own`, the value `<ours>` carries, which must not
    be zero (ld's: an MD5 of its own, not published, over an image only ld
    writes -- `own` holds every other byte of `cc` and `strip` to the
    reference);
  * when signed, every page hash of the CodeDirectory computed again over the
    new bytes, the rest of the signature as the reference has it.

So the UUID is the one difference, and the signature is exactly the one the
reference's would be over the new bytes. Prints the UUID on success (the
gates count distinct ones); says what differs and exits 1 otherwise.
"""
import hashlib
import struct
import sys

LC_UUID = 0x1B
LC_LOAD_DYLINKER = 0xE
LC_CODE_SIGNATURE = 0x1D


def commands(b):
    if struct.unpack_from("<I", b, 0)[0] != 0xFEEDFACF:
        raise ValueError("not a 64-bit Mach-O file")
    ncmds, sizeofcmds = struct.unpack_from("<II", b, 16)
    off, out = 32, []
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", b, off)
        out.append((cmd, off, size))
        off += size
    return ncmds, sizeofcmds, out


def uuid_of(b):
    for cmd, off, _ in commands(b)[2]:
        if cmd == LC_UUID:
            return bytes(b[off + 8:off + 24])
    return None


def signature(b):
    for cmd, off, _ in commands(b)[2]:
        if cmd == LC_CODE_SIGNATURE:
            return struct.unpack_from("<II", b, off + 8)
    return None


def expected(ref, mode, ours):
    b = bytearray(ref)
    ncmds, sizeofcmds, cmds = commands(b)
    if any(c == LC_UUID for c, _, _ in cmds):
        raise ValueError("the reference already has an LC_UUID")
    at = [o + s for c, o, s in cmds if c == LC_LOAD_DYLINKER]
    if len(at) != 1:
        raise ValueError("the reference has no LC_LOAD_DYLINKER")
    at = at[0]
    end = 32 + sizeofcmds
    if any(b[end:end + 24]):
        raise ValueError("no room after the reference's load commands")
    b[at:end + 24] = struct.pack("<II", LC_UUID, 24) + bytes(16) + b[at:end]
    struct.pack_into("<II", b, 16, ncmds + 1, sizeofcmds + 24)
    sig = signature(b)
    sig_off = sig[0] if sig else len(b)
    if mode == "sha256":
        d = bytearray(hashlib.sha256(bytes(b[:sig_off])).digest()[:16])
        d[6] = (d[6] & 0x0F) | 0x80
        d[8] = (d[8] & 0x3F) | 0x80
        value = bytes(d)
    else:
        value = uuid_of(ours)
        if value is None:
            raise ValueError("the shipped file has no LC_UUID")
        if value == bytes(16):
            raise ValueError("the shipped file's UUID is zero")
    b[at + 8:at + 24] = value
    if sig:
        # A SuperBlob (big-endian): magic, length, count, then (type, offset)
        # pairs; the CodeDirectory is type 0.
        magic, _, count = struct.unpack_from(">III", b, sig_off)
        if magic != 0xFADE0CC0:
            raise ValueError("the signature is not a SuperBlob")
        cd = None
        for k in range(count):
            ty, off = struct.unpack_from(">II", b, sig_off + 12 + 8 * k)
            if ty == 0:
                cd = sig_off + off
        if cd is None or struct.unpack_from(">I", b, cd)[0] != 0xFADE0C02:
            raise ValueError("the signature has no CodeDirectory")
        hash_off = struct.unpack_from(">I", b, cd + 16)[0]
        ncode, limit = struct.unpack_from(">II", b, cd + 28)
        hash_size, hash_type, _, page_log = struct.unpack_from(">BBBB", b, cd + 36)
        if hash_size != 32 or hash_type != 2:
            raise ValueError("the CodeDirectory does not hash with SHA-256")
        page = 1 << page_log
        for k in range(ncode):
            h = hashlib.sha256(bytes(b[k * page:min(k * page + page, limit)])).digest()
            at_h = cd + hash_off + 32 * k
            b[at_h:at_h + 32] = h
    return bytes(b), value


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("sha256", "own"):
        print(__doc__.strip().split("\n\n")[1])
        return 2
    mode, ref_path, ours_path = sys.argv[1:]
    ref = open(ref_path, "rb").read()
    ours = open(ours_path, "rb").read()
    try:
        exp, value = expected(ref, mode, ours)
    except (ValueError, struct.error) as e:
        print(f"{ours_path}: {e}")
        return 1
    u = value.hex().upper()
    u = f"{u[:8]}-{u[8:12]}-{u[12:16]}-{u[16:20]}-{u[20:]}"
    if exp == ours:
        print(u)
        return 0
    if len(exp) != len(ours):
        print(f"{ours_path}: {len(ours)} bytes, expected {len(exp)} (the reference with the UUID {u})")
        return 1
    first = next(i for i in range(len(exp)) if exp[i] != ours[i])
    n = sum(1 for i in range(len(exp)) if exp[i] != ours[i])
    have = uuid_of(ours)
    print(f"{ours_path}: {n} bytes differ from the reference with the UUID {u}, the first at {first}"
          f" (its own LC_UUID: {have.hex().upper() if have else 'none'})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
