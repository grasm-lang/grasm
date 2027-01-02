#!/usr/bin/env python3
"""Write the certificate chains `scripts/tls_chain_diff.sh` checks.

Every certificate is DER written here field by field, so that each negative
case differs from a valid one in exactly the field it is about, and is signed
by OpenSSL. The keys are derived from fixed seeds -- RSA primes by a
deterministic search, EC scalars and Ed25519 seeds by hashing -- and every
signature scheme used is deterministic (PKCS#1 v1.5, ECDSA with RFC 6979
nonces, Ed25519, PSS with a fixed salt), so running this again writes the
same bytes. The private keys live only in a temporary directory.

OpenSSL is also the oracle: each case is put to `openssl verify` with the
same trust store, host and moment, and this stops unless OpenSSL agrees with
the case's expectation -- except where `expect.txt` marks a refusal as this
project's policy (an algorithm OpenSSL still accepts and Grasm does not).

    python3 scripts/fixtures/tlschain/make.py

The gate reads only the .der files and expect.txt, so it does not depend on
the OpenSSL version; this script needs `openssl` 3.2 or later for
`nonce-type:1`.
"""
import hashlib
import ipaddress
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# 2026-05-28T20:26:40Z: inside every window below.
NOW = 1780000000
NOT_BEFORE = "260101000000Z"
NOT_AFTER = "360101000000Z"
ORG = "Grasm Chain Test"


# ---------------------------------------------------------------- DER
def tlv(tag, body):
    n = len(body)
    if n < 128:
        head = bytes([n])
    else:
        b = n.to_bytes((n.bit_length() + 7) // 8, "big")
        head = bytes([0x80 | len(b)]) + b
    return bytes([tag]) + head + body


def seq(*parts):
    return tlv(0x30, b"".join(parts))


def setof(*parts):
    return tlv(0x31, b"".join(parts))


def integer(v):
    b = v.to_bytes(max(1, (v.bit_length() + 8) // 8), "big")
    return tlv(0x02, b)


def oid(text):
    arcs = [int(a) for a in text.split(".")]
    out = bytearray([40 * arcs[0] + arcs[1]])
    for a in arcs[2:]:
        chunk = [a & 0x7F]
        a >>= 7
        while a:
            chunk.append(0x80 | (a & 0x7F))
            a >>= 7
        out += bytes(reversed(chunk))
    return tlv(0x06, bytes(out))


def null():
    return b"\x05\x00"


def boolean(v):
    return tlv(0x01, b"\xff" if v else b"\x00")


def octets(b):
    return tlv(0x04, b)


def bits(b):
    return tlv(0x03, b"\x00" + b)


def explicit(n, body):
    return tlv(0xA0 + n, body)


def name(cn):
    return seq(setof(seq(oid("2.5.4.3"), tlv(0x0C, cn.encode()))),
               setof(seq(oid("2.5.4.10"), tlv(0x0C, ORG.encode()))))


def subject_string(cn):
    # certchain's rendering: every string component, trimmed, lower-cased,
    # joined by commas.
    return cn.lower() + "," + ORG.lower()


# ---------------------------------------------------------- extensions
def ext(ident, critical, value):
    parts = [oid(ident)]
    if critical:
        parts.append(boolean(True))
    parts.append(octets(value))
    return seq(*parts)


def basic_constraints(ca, pathlen=None):
    inner = []
    if ca:
        inner.append(boolean(True))
    if pathlen is not None:
        inner.append(integer(pathlen))
    return ext("2.5.29.19", True, seq(*inner))


DIGITAL_SIGNATURE, KEY_ENCIPHERMENT, KEY_CERT_SIGN, CRL_SIGN = 0x80, 0x20, 0x04, 0x02


def key_usage(mask):
    unused = 0
    while unused < 7 and not (mask >> unused) & 1:
        unused += 1
    return ext("2.5.29.15", True, tlv(0x03, bytes([unused, mask])))


def alt_names(*hosts):
    return ext("2.5.29.17", False, seq(*[tlv(0x82, h.encode()) for h in hosts]))


def address(text):
    """An iPAddress name, or with a mask after a slash a constraint on them."""
    return tlv(0x87, b"".join(ipaddress.ip_address(part).packed for part in text.split("/")))


def name_constraints(critical, permitted=(), excluded=()):
    def subtree(n):
        return seq(tlv(0x82, n.encode()) if isinstance(n, str) else n)
    lists = [tlv(tag, b"".join(map(subtree, names)))
             for tag, names in ((0xA0, permitted), (0xA1, excluded)) if names]
    return ext("2.5.29.30", critical, seq(*lists))


def purposes(*oids):
    return ext("2.5.29.37", False, seq(*[oid(o) for o in oids]))


SERVER_AUTH = "1.3.6.1.5.5.7.3.1"
CLIENT_AUTH = "1.3.6.1.5.5.7.3.2"


def ca_exts(pathlen=None, usage=KEY_CERT_SIGN | CRL_SIGN):
    out = [basic_constraints(True, pathlen)]
    if usage is not None:
        out.append(key_usage(usage))
    return out


def leaf_exts(host, eku=(SERVER_AUTH,), names=None):
    out = [basic_constraints(False), key_usage(DIGITAL_SIGNATURE | KEY_ENCIPHERMENT),
           ext("2.5.29.17", False, seq(names)) if names else alt_names(host)]
    if eku:
        out.append(purposes(*eku))
    return out


# --------------------------------------------------------------- keys
def run(args, data=None):
    p = subprocess.run(args, input=data, capture_output=True)
    if p.returncode != 0:
        sys.exit(f"{' '.join(args)}: {p.stderr.decode(errors='replace')}")
    return p.stdout


def stream(label):
    counter = 0
    while True:
        yield from hashlib.sha512(f"grasm tlschain {label} {counter}".encode()).digest()
        counter += 1


def prime(label, size):
    small = [p for p in range(3, 2000) if all(p % q for q in range(2, int(p ** 0.5) + 1))]
    g = stream(label)
    while True:
        c = int.from_bytes(bytes(next(g) for _ in range(size // 8)), "big")
        c |= (3 << (size - 2)) | 1
        if any(c % p == 0 for p in small) or (c - 1) % 65537 == 0:
            continue
        d, r = c - 1, 0
        while d % 2 == 0:
            d //= 2
            r += 1
        ok = True
        for a in small[:40]:
            x = pow(a, d, c)
            if x in (1, c - 1):
                continue
            for _ in range(r - 1):
                x = pow(x, 2, c)
                if x == c - 1:
                    break
            else:
                ok = False
                break
        if ok:
            return c


class Key:
    def __init__(self, kind, label, work):
        self.kind = kind
        self.path = os.path.join(work, label + ".pem")
        if kind == "rsa":
            p, q = prime(label + " p", 1024), prime(label + " q", 1024)
            n, e = p * q, 65537
            d = pow(e, -1, (p - 1) * (q - 1))
            der = seq(integer(0), integer(n), integer(e), integer(d), integer(p),
                      integer(q), integer(d % (p - 1)), integer(d % (q - 1)),
                      integer(pow(q, -1, p)))
            self.n, self.d, self.size = n, d, 256
        elif kind in ("p256", "p384"):
            width, curve = (32, "1.2.840.10045.3.1.7") if kind == "p256" else (48, "1.3.132.0.34")
            g = stream(label)
            scalar = int.from_bytes(bytes(next(g) for _ in range(width)), "big") >> 2 or 1
            der = seq(integer(1), octets(scalar.to_bytes(width, "big")), explicit(0, oid(curve)))
        elif kind == "ed25519":
            g = stream(label)
            der = bytes.fromhex("302e020100300506032b657004220420") + bytes(next(g) for _ in range(32))
        else:
            raise ValueError(kind)
        pem = run(["openssl", "pkey", "-inform", "DER", "-outform", "PEM"], der)
        with open(self.path, "wb") as f:
            f.write(pem)
        self.spki = run(["openssl", "pkey", "-in", self.path, "-pubout", "-outform", "DER"])


# ---------------------------------------------------------- signatures
def rsa_alg(h):
    return seq(oid({"sha1": "1.2.840.113549.1.1.5", "sha256": "1.2.840.113549.1.1.11",
                    "sha384": "1.2.840.113549.1.1.12", "sha512": "1.2.840.113549.1.1.13"}[h]), null())


HASH_OID = {"sha256": "2.16.840.1.101.3.4.2.1", "sha384": "2.16.840.1.101.3.4.2.2",
            "sha512": "2.16.840.1.101.3.4.2.3"}


def pss_alg(h, salt):
    hid = seq(oid(HASH_OID[h]), null())
    return seq(oid("1.2.840.113549.1.1.10"),
               seq(explicit(0, hid), explicit(1, seq(oid("1.2.840.113549.1.1.8"), hid)),
                   explicit(2, integer(salt))))


def ecdsa_alg(h):
    return seq(oid({"sha224": "1.2.840.10045.4.3.1", "sha256": "1.2.840.10045.4.3.2",
                    "sha384": "1.2.840.10045.4.3.3", "sha512": "1.2.840.10045.4.3.4"}[h]))


ED25519_ALG = seq(oid("1.3.101.112"))


def mgf1(seed, length, h):
    out, counter = b"", 0
    while len(out) < length:
        out += hashlib.new(h, seed + counter.to_bytes(4, "big")).digest()
        counter += 1
    return out[:length]


def pss_encode(message, h, salt, em_bits):
    # RFC 8017 9.1.1, with the salt fixed so the output is reproducible.
    m_hash = hashlib.new(h, message).digest()
    h_len, em_len = len(m_hash), (em_bits + 7) // 8
    inner = hashlib.new(h, b"\x00" * 8 + m_hash + salt).digest()
    db = b"\x00" * (em_len - len(salt) - h_len - 2) + b"\x01" + salt
    masked = bytes(a ^ b for a, b in zip(db, mgf1(inner, em_len - h_len - 1, h)))
    masked = bytes([masked[0] & (0xFF >> (8 * em_len - em_bits))]) + masked[1:]
    return masked + inner + b"\xbc"


def sign(key, scheme, data, work):
    """`scheme` is (family, hash[, salt])."""
    tbs = os.path.join(work, "tbs")
    with open(tbs, "wb") as f:
        f.write(data)
    family, h = scheme[0], scheme[1]
    if family == "pkcs1":
        return run(["openssl", "dgst", "-" + h, "-sign", key.path, tbs])
    if family == "ecdsa":
        return run(["openssl", "dgst", "-" + h, "-sign", key.path, "-sigopt", "nonce-type:1", tbs])
    if family == "ed25519":
        return run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", key.path, "-in", tbs])
    if family == "pss":
        salt = hashlib.sha512(b"grasm tlschain salt").digest()[:scheme[2]]
        em = pss_encode(data, h, salt, key.n.bit_length() - 1)
        # The RSA operation itself, on the encoded block: OpenSSL will not
        # take a fixed salt, and its raw mode will not take a full block.
        # `openssl verify` checks the result like every other signature.
        return pow(int.from_bytes(em, "big"), key.d, key.n).to_bytes(key.size, "big")
    if family == "junk":
        return b"\x30\x06\x02\x01\x01\x02\x01\x01"
    raise ValueError(family)


def alg_of(scheme):
    family, h = scheme[0], scheme[1]
    if family == "pkcs1":
        return rsa_alg(h)
    if family == "pss":
        return pss_alg(h, scheme[2])
    if family == "ecdsa":
        return ecdsa_alg(h)
    if family == "ed25519":
        return ED25519_ALG
    raise ValueError(family)


SCHEME_FOR = {"rsa": ("pkcs1", "sha256"), "p256": ("ecdsa", "sha256"),
              "p384": ("ecdsa", "sha384"), "ed25519": ("ed25519", "")}


def certificate(subject_cn, issuer_cn, key, signer, serial, exts, scheme=None,
                tbs_alg=None, work=None):
    scheme = scheme or SCHEME_FOR[signer.kind]
    alg = alg_of(scheme)
    tbs = seq(explicit(0, integer(2)), integer(serial), tbs_alg or alg, name(issuer_cn),
              seq(tlv(0x17, NOT_BEFORE.encode()), tlv(0x17, NOT_AFTER.encode())),
              name(subject_cn), key.spki, explicit(3, seq(*exts)))
    return seq(tbs, alg, bits(sign(signer, scheme, tbs, work)))


def flip(der, needle, at=0):
    """`der` with the byte `at` into `needle`'s last occurrence changed."""
    i = der.rindex(needle) + at
    return der[:i] + bytes([der[i] ^ 0x01]) + der[i + 1:]


# ---------------------------------------------------------------- cases
def main():
    os.chdir(HERE)
    work = tempfile.mkdtemp()
    K = {}
    for label, kind in [("rsa-root", "rsa"), ("rsa-int", "rsa"), ("rsa-int2", "rsa"),
                        ("rsa-leaf", "rsa"), ("rsa-attacker", "rsa"),
                        ("p256-root", "p256"), ("p256-int", "p256"), ("p256-leaf", "p256"),
                        ("p256-attacker", "p256"), ("p384-root", "p384"),
                        ("p384-int", "p384"), ("p384-attacker", "p384"),
                        ("ed-root", "ed25519"), ("ed-int", "ed25519"), ("ed-leaf", "ed25519"),
                        ("ed-attacker", "ed25519")]:
        K[label] = Key(kind, label, work)

    certs = {}
    serials = {}
    serial = [100]

    def make(file, subject_cn, issuer_cn, key, signer, exts, **kw):
        serial[0] += 1
        serials[file] = serial[0]
        certs[file] = certificate(subject_cn, issuer_cn, K[key], K[signer], serial[0], exts,
                                  work=work, **kw)
        return file

    # Roots, each self-signed.
    make("rsa-root", "Grasm Chain RSA Root", "Grasm Chain RSA Root", "rsa-root", "rsa-root",
         ca_exts())
    make("p256-root", "Grasm Chain P-256 Root", "Grasm Chain P-256 Root", "p256-root",
         "p256-root", ca_exts())
    make("p384-root", "Grasm Chain P-384 Root", "Grasm Chain P-384 Root", "p384-root",
         "p384-root", ca_exts())
    make("ed-root", "Grasm Chain Ed25519 Root", "Grasm Chain Ed25519 Root", "ed-root",
         "ed-root", ca_exts())

    # The valid chains.
    make("rsa-int", "Grasm Chain RSA Intermediate", "Grasm Chain RSA Root", "rsa-int",
         "rsa-root", ca_exts(0))
    make("rsa-leaf", "rsa.chain.test", "Grasm Chain RSA Intermediate", "rsa-leaf", "rsa-int",
         leaf_exts("rsa.chain.test"), scheme=("pkcs1", "sha384"))
    make("pss-int", "Grasm Chain PSS Intermediate", "Grasm Chain RSA Root", "rsa-int2",
         "rsa-root", ca_exts(0), scheme=("pss", "sha256", 32))
    make("pss-leaf", "pss.chain.test", "Grasm Chain PSS Intermediate", "rsa-leaf", "rsa-int2",
         leaf_exts("pss.chain.test"), scheme=("pss", "sha384", 48))
    make("p256-int", "Grasm Chain P-256 Intermediate", "Grasm Chain P-256 Root", "p256-int",
         "p256-root", ca_exts(0))
    make("p256-leaf", "p256.chain.test", "Grasm Chain P-256 Intermediate", "p256-leaf",
         "p256-int", leaf_exts("p256.chain.test"))
    make("p384-int", "Grasm Chain P-384 Intermediate", "Grasm Chain P-384 Root", "p384-int",
         "p384-root", ca_exts(0))
    make("p384-leaf", "p384.chain.test", "Grasm Chain P-384 Intermediate", "p256-leaf",
         "p384-int", leaf_exts("p384.chain.test"))
    make("ed-int", "Grasm Chain Ed25519 Intermediate", "Grasm Chain Ed25519 Root", "ed-int",
         "ed-root", ca_exts(0))
    make("ed-leaf", "ed25519.chain.test", "Grasm Chain Ed25519 Intermediate", "ed-leaf",
         "ed-int", leaf_exts("ed25519.chain.test"))
    make("mixed-int", "Grasm Chain Mixed Intermediate", "Grasm Chain RSA Root", "p384-int",
         "rsa-root", ca_exts(0), scheme=("pkcs1", "sha512"))
    make("mixed-leaf", "mixed.chain.test", "Grasm Chain Mixed Intermediate", "ed-leaf",
         "p384-int", leaf_exts("mixed.chain.test"), scheme=("ecdsa", "sha512"))
    make("two-a", "Grasm Chain Upper Intermediate", "Grasm Chain RSA Root", "rsa-int",
         "rsa-root", ca_exts(1))
    make("two-b", "Grasm Chain Lower Intermediate", "Grasm Chain Upper Intermediate",
         "rsa-int2", "rsa-int", ca_exts(0))
    make("two-leaf", "two.chain.test", "Grasm Chain Lower Intermediate", "rsa-leaf",
         "rsa-int2", leaf_exts("two.chain.test"))
    make("direct-leaf", "direct.chain.test", "Grasm Chain RSA Root", "rsa-leaf", "rsa-root",
         leaf_exts("direct.chain.test", eku=()))
    make("self-leaf", "self.chain.test", "self.chain.test", "p256-leaf", "p256-leaf",
         leaf_exts("self.chain.test"))
    make("noku-int", "Grasm Chain No-Usage Intermediate", "Grasm Chain RSA Root", "rsa-int",
         "rsa-root", ca_exts(0, usage=None))
    make("noku-leaf", "noku.chain.test", "Grasm Chain No-Usage Intermediate", "rsa-leaf",
         "rsa-int", leaf_exts("noku.chain.test"))

    # The refusals.
    make("forged-rsa", "forged-rsa.chain.test", "Grasm Chain RSA Root", "rsa-leaf",
         "rsa-attacker", leaf_exts("forged-rsa.chain.test"))
    make("forged-pss", "forged-pss.chain.test", "Grasm Chain RSA Root", "rsa-leaf",
         "rsa-attacker", leaf_exts("forged-pss.chain.test"), scheme=("pss", "sha256", 32))
    make("forged-p256", "forged-p256.chain.test", "Grasm Chain P-256 Root", "p256-leaf",
         "p256-attacker", leaf_exts("forged-p256.chain.test"))
    make("forged-p384", "forged-p384.chain.test", "Grasm Chain P-384 Root", "p256-leaf",
         "p384-attacker", leaf_exts("forged-p384.chain.test"))
    make("forged-ed25519", "forged-ed25519.chain.test", "Grasm Chain Ed25519 Root", "ed-leaf",
         "ed-attacker", leaf_exts("forged-ed25519.chain.test"))
    make("notca-int", "Grasm Chain Not-CA Intermediate", "Grasm Chain RSA Root", "rsa-int",
         "rsa-root", [basic_constraints(False), key_usage(KEY_CERT_SIGN | CRL_SIGN)])
    make("notca-leaf", "notca.chain.test", "Grasm Chain Not-CA Intermediate", "rsa-leaf",
         "rsa-int", leaf_exts("notca.chain.test"))
    make("nobc-int", "Grasm Chain No-Constraints Intermediate", "Grasm Chain RSA Root",
         "rsa-int", "rsa-root", [key_usage(KEY_CERT_SIGN | CRL_SIGN)])
    make("nobc-leaf", "nobc.chain.test", "Grasm Chain No-Constraints Intermediate",
         "rsa-leaf", "rsa-int", leaf_exts("nobc.chain.test"))
    make("pathlen-a", "Grasm Chain Path-Zero Intermediate", "Grasm Chain RSA Root", "rsa-int",
         "rsa-root", ca_exts(0))
    make("pathlen-b", "Grasm Chain Below-Path-Zero Intermediate",
         "Grasm Chain Path-Zero Intermediate", "rsa-int2", "rsa-int", ca_exts())
    make("pathlen-leaf", "pathlen.chain.test", "Grasm Chain Below-Path-Zero Intermediate",
         "rsa-leaf", "rsa-int2", leaf_exts("pathlen.chain.test"))
    make("nosign-int", "Grasm Chain No-CertSign Intermediate", "Grasm Chain RSA Root",
         "rsa-int", "rsa-root", ca_exts(0, usage=DIGITAL_SIGNATURE))
    make("nosign-leaf", "nosign.chain.test", "Grasm Chain No-CertSign Intermediate",
         "rsa-leaf", "rsa-int", leaf_exts("nosign.chain.test"))
    make("critical-int", "Grasm Chain Critical Intermediate", "Grasm Chain RSA Root",
         "rsa-int", "rsa-root", ca_exts(0) + [ext("1.3.6.1.4.1.55555.1", True, b"\x05\x00")])
    make("critical-leaf", "critical.chain.test", "Grasm Chain Critical Intermediate",
         "rsa-leaf", "rsa-int", leaf_exts("critical.chain.test"))
    make("sha1-leaf", "sha1.chain.test", "Grasm Chain RSA Intermediate", "rsa-leaf",
         "rsa-int", leaf_exts("sha1.chain.test"), scheme=("pkcs1", "sha1"))
    make("sha224-leaf", "sha224.chain.test", "Grasm Chain P-256 Intermediate", "p256-leaf",
         "p256-int", leaf_exts("sha224.chain.test"), scheme=("ecdsa", "sha224"))
    make("mismatch-leaf", "mismatch.chain.test", "Grasm Chain RSA Intermediate", "rsa-leaf",
         "rsa-int", leaf_exts("mismatch.chain.test"), scheme=("pkcs1", "sha256"),
         tbs_alg=rsa_alg("sha384"))
    make("keytype-leaf", "keytype.chain.test", "Grasm Chain P-256 Intermediate", "rsa-leaf",
         "rsa-int", leaf_exts("keytype.chain.test"), scheme=("pkcs1", "sha256"))
    make("client-leaf", "client.chain.test", "Grasm Chain RSA Intermediate", "rsa-leaf",
         "rsa-int", leaf_exts("client.chain.test", eku=(CLIENT_AUTH,)))
    # Name constraints. Each CA is P-256, to keep the files small, and so is
    # each leaf; `limited` writes one CA and one leaf below it.
    def limited(file, cn, leaf_name, critical, permitted=(), excluded=()):
        if file + "-int" not in certs:
            make(file + "-int", cn, "Grasm Chain P-256 Root", "p256-int", "p256-root",
                 ca_exts(0) + [name_constraints(critical, permitted, excluded)])
        is_name = isinstance(leaf_name, str)
        return lambda leaf: make(leaf, "leaf " + leaf, cn, "p256-leaf", "p256-int",
                                 leaf_exts(leaf_name) if is_name else leaf_exts("", names=leaf_name))

    only = ("only", "Grasm Chain Permitted CA")
    limited(*only, "a.only.test", False, ["only.test"])("only-below")
    limited(*only, "only.test", False)("only-itself")
    limited(*only, "notonly.test", False)("only-beside")
    limited(*only, "*.only.test", False)("only-wildcard")
    limited("onlyc", "Grasm Chain Critical Permitted CA", "b.other.test", True,
            ["only.test"])("onlyc-beside")
    limited("onlyc", "Grasm Chain Critical Permitted CA", "a.only.test", True)("onlyc-below")
    barred = ("barred", "Grasm Chain Excluded CA")
    limited(*barred, "a.BAD.test", False, (), ["bad.test", "secret.good.test"])("barred-below")
    limited(*barred, "a.good.test", False)("barred-beside")
    limited(*barred, "*.good.test", False)("barred-wildcard")
    limited("barredc", "Grasm Chain Critical Excluded CA", "bad.test", True, (),
            ["bad.test"])("barredc-itself")
    dotted = ("dotted", "Grasm Chain Dotted CA")
    limited(*dotted, "a.dot.test", False, [".dot.test"])("dotted-below")
    limited(*dotted, "dot.test", False)("dotted-itself")
    nets = ("nets", "Grasm Chain Network CA")
    limited(*nets, address("10.1.2.3"), True, [address("10.0.0.0/255.0.0.0")],
            [address("10.9.0.0/255.255.0.0")])("nets-inside")
    limited(*nets, address("10.9.2.3"), True)("nets-barred")
    limited(*nets, address("192.0.2.1"), True)("nets-outside")
    limited(*nets, address("2001:db8::1"), True)("nets-six")
    # A dNSName that is written as an address is no address.
    limited(*nets, "10.1.2.3", True)("nets-as-name")
    # Two constrained CAs, the upper one allowing less than the lower.
    make("upper-int", "Grasm Chain Upper Limited CA", "Grasm Chain P-256 Root", "p256-int",
         "p256-root", ca_exts(1) + [name_constraints(False, ["in.test"])])
    make("lower-int", "Grasm Chain Lower Limited CA", "Grasm Chain Upper Limited CA",
         "p256-attacker", "p256-int",
         ca_exts(0) + [name_constraints(False, ["in.test", "out.test"], ["x.in.test"])])
    for leaf, host in (("limits-both", "a.in.test"), ("limits-upper", "a.out.test"),
                       ("limits-lower", "x.in.test")):
        make(leaf, "leaf " + leaf, "Grasm Chain Lower Limited CA", "p256-leaf",
             "p256-attacker", leaf_exts(host))
    # A form that says nothing of a host: a directory name, critical or not.
    directory = tlv(0xA4, name("Grasm Chain Elsewhere"))
    limited("dirname", "Grasm Chain Directory CA", "dir.test", False, (), [directory])("dirname-leaf")
    limited("dirnamec", "Grasm Chain Critical Directory CA", "dir.test", True, (),
            [directory])("dirnamec-leaf")
    # A self-signed certificate copying the root's name and serial number --
    # which a check by subject and serial took for the root.
    root_serial = serials["rsa-root"]
    certs["copy-root"] = certificate("Grasm Chain RSA Root", "Grasm Chain RSA Root",
                                     K["rsa-attacker"], K["rsa-attacker"], root_serial,
                                     ca_exts() + [alt_names("copy.chain.test")], work=work)
    # One byte of the signed part changed: the intermediate's serial number,
    # and the leaf's host name, which is what an attacker would change.
    certs["tampered-int"] = flip(certs["rsa-int"], integer(serials["rsa-int"]), 2)
    certs["tampered-leaf"] = flip(certs["rsa-leaf"], b"rsa.chain.test", 13)

    for file, der in certs.items():
        with open(file + ".der", "wb") as f:
            f.write(der)

    # name | host | chain, leaf first | trust store | openssl | expected | detail...
    rsa_root, s = ["rsa-root"], subject_string
    cases = [
        ("rsa-pkcs1", "rsa.chain.test", ["rsa-leaf", "rsa-int"], rsa_root, "ok", "3", ""),
        ("rsa-pss", "pss.chain.test", ["pss-leaf", "pss-int"], rsa_root, "ok", "3", ""),
        ("ecdsa-p256", "p256.chain.test", ["p256-leaf", "p256-int"], ["p256-root"], "ok", "3", ""),
        ("ecdsa-p384", "p384.chain.test", ["p384-leaf", "p384-int"], ["p384-root"], "ok", "3", ""),
        ("ed25519", "ed25519.chain.test", ["ed-leaf", "ed-int"], ["ed-root"], "ok", "3", ""),
        ("mixed", "mixed.chain.test", ["mixed-leaf", "mixed-int"], rsa_root, "ok", "3", ""),
        ("two-intermediates", "two.chain.test", ["two-leaf", "two-b", "p256-int", "two-a"],
         ["p256-root", "rsa-root"], "ok", "4", ""),
        ("root-issued", "direct.chain.test", ["direct-leaf"], rsa_root, "ok", "2", ""),
        ("self-signed-trusted", "self.chain.test", ["self-leaf"], ["self-leaf"], "ok", "1", ""),
        ("no-key-usage", "noku.chain.test", ["noku-leaf", "noku-int"], rsa_root, "ok", "3", ""),
        ("forged-rsa", "forged-rsa.chain.test", ["forged-rsa"], rsa_root,
         "BadChainSignature", s("forged-rsa.chain.test"), ""),
        ("forged-pss", "forged-pss.chain.test", ["forged-pss"], rsa_root,
         "BadChainSignature", s("forged-pss.chain.test"), ""),
        ("forged-p256", "forged-p256.chain.test", ["forged-p256"], ["p256-root"],
         "BadChainSignature", s("forged-p256.chain.test"), ""),
        ("forged-p384", "forged-p384.chain.test", ["forged-p384"], ["p384-root"],
         "BadChainSignature", s("forged-p384.chain.test"), ""),
        ("forged-ed25519", "forged-ed25519.chain.test", ["forged-ed25519"], ["ed-root"],
         "BadChainSignature", s("forged-ed25519.chain.test"), ""),
        ("tampered-intermediate", "rsa.chain.test", ["rsa-leaf", "tampered-int"], rsa_root,
         "BadChainSignature", s("Grasm Chain RSA Intermediate"), ""),
        ("tampered-leaf", "rsa.chain.tesu", ["tampered-leaf", "rsa-int"], rsa_root,
         "BadChainSignature", s("rsa.chain.test"), ""),
        ("key-type", "keytype.chain.test", ["keytype-leaf", "p256-int"], ["p256-root"],
         "BadChainSignature", s("keytype.chain.test"), ""),
        ("not-ca", "notca.chain.test", ["notca-leaf", "notca-int"], rsa_root,
         "NotACa", s("Grasm Chain Not-CA Intermediate"), ""),
        ("no-basic-constraints", "nobc.chain.test", ["nobc-leaf", "nobc-int"], rsa_root,
         "NotACa", s("Grasm Chain No-Constraints Intermediate"), ""),
        ("path-length", "pathlen.chain.test", ["pathlen-leaf", "pathlen-b", "pathlen-a"],
         rsa_root, "PathTooLong", s("Grasm Chain Path-Zero Intermediate") + "|0", ""),
        ("no-cert-sign", "nosign.chain.test", ["nosign-leaf", "nosign-int"], rsa_root,
         "NoCertSign", s("Grasm Chain No-CertSign Intermediate"), ""),
        ("unknown-critical", "critical.chain.test", ["critical-leaf", "critical-int"], rsa_root,
         "UnknownCriticalExtension",
         s("Grasm Chain Critical Intermediate") + "|1.3.6.1.4.1.55555.1", ""),
        ("unsupported-sha1", "sha1.chain.test", ["sha1-leaf", "rsa-int"], rsa_root,
         "UnsupportedAlgorithm", s("sha1.chain.test") + "|1.2.840.113549.1.1.5", "policy"),
        ("unsupported-sha224", "sha224.chain.test", ["sha224-leaf", "p256-int"], ["p256-root"],
         "UnsupportedAlgorithm", s("sha224.chain.test") + "|1.2.840.10045.4.3.1", "policy"),
        ("algorithm-mismatch", "mismatch.chain.test", ["mismatch-leaf", "rsa-int"], rsa_root,
         "AlgorithmMismatch", s("mismatch.chain.test"), ""),
        ("copied-root", "copy.chain.test", ["copy-root"], rsa_root,
         "UntrustedChain", "the path does not end at a trusted root", ""),
        ("client-only", "client.chain.test", ["client-leaf", "rsa-int"], rsa_root,
         "WrongPurpose", s("client.chain.test"), ""),
        ("wrong-host", "other.chain.test", ["rsa-leaf", "rsa-int"], rsa_root,
         "WrongHost", "other.chain.test", ""),
    ]

    def under(case, host, leaf, cas, offender=None, named=None, note=""):
        kind = ("NameNotAllowed", s(offender) + "|" + (named or host)) if offender else ("ok", str(2 + len(cas)))
        cases.append((case, host, [leaf] + cas, ["p256-root"], *kind, note))

    allowed, excluding = "Grasm Chain Permitted CA", "Grasm Chain Excluded CA"
    under("permitted-below", "a.only.test", "only-below", ["only-int"])
    under("permitted-itself", "only.test", "only-itself", ["only-int"])
    under("permitted-beside", "notonly.test", "only-beside", ["only-int"], allowed)
    under("permitted-wildcard", "b.only.test", "only-wildcard", ["only-int"])
    under("permitted-critical", "a.only.test", "onlyc-below", ["onlyc-int"])
    under("permitted-critical-beside", "b.other.test", "onlyc-beside", ["onlyc-int"],
          "Grasm Chain Critical Permitted CA")
    under("excluded-below", "a.bad.test", "barred-below", ["barred-int"], excluding, "a.BAD.test")
    under("excluded-beside", "a.good.test", "barred-beside", ["barred-int"])
    under("excluded-critical", "bad.test", "barredc-itself", ["barredc-int"],
          "Grasm Chain Critical Excluded CA")
    under("excluded-beside-wildcard", "a.good.test", "barred-wildcard", ["barred-int"])
    # OpenSSL holds the names in the certificate alone, so that a wildcard
    # gives the one host the CA may not issue for. Here the host is held too.
    under("excluded-in-wildcard", "secret.good.test", "barred-wildcard", ["barred-int"],
          excluding, note="policy")
    under("dotted-below", "a.dot.test", "dotted-below", ["dotted-int"])
    under("dotted-itself", "dot.test", "dotted-itself", ["dotted-int"], "Grasm Chain Dotted CA")
    under("network-inside", "10.1.2.3", "nets-inside", ["nets-int"])
    under("network-excluded", "10.9.2.3", "nets-barred", ["nets-int"], "Grasm Chain Network CA")
    under("network-outside", "192.0.2.1", "nets-outside", ["nets-int"], "Grasm Chain Network CA")
    under("network-other-version", "2001:db8:0:0:0:0:0:1", "nets-six", ["nets-int"],
          "Grasm Chain Network CA")
    cases.append(("address-as-name", "10.1.2.3", ["nets-as-name", "nets-int"], ["p256-root"],
                  "WrongHost", "10.1.2.3", ""))
    two = ["lower-int", "upper-int"]
    under("two-constrained", "a.in.test", "limits-both", two)
    under("two-constrained-upper", "a.out.test", "limits-upper", two, "Grasm Chain Upper Limited CA")
    under("two-constrained-lower", "x.in.test", "limits-lower", two, "Grasm Chain Lower Limited CA")
    under("directory-name", "dir.test", "dirname-leaf", ["dirname-int"])
    cases.append(("directory-name-critical", "dir.test", ["dirnamec-leaf", "dirnamec-int"],
                  ["p256-root"], "UnknownCriticalExtension",
                  s("Grasm Chain Critical Directory CA") + "|2.5.29.30", "policy"))

    disagreed = []
    lines = []
    for name_, host, chain, roots, want, detail, note in cases:
        verdict = oracle(work, host, chain, roots)
        agrees = (verdict == "OK") == (want == "ok")
        if not agrees and note != "policy":
            disagreed.append(f"{name_}: openssl says {verdict}, the case expects {want}")
        if note == "policy" and verdict != "OK" and want != "ok":
            note = ""
        lines.append("|".join([name_, host, ",".join(c + ".der" for c in chain),
                               ",".join(r + ".der" for r in roots),
                               verdict + (" (refused here by policy)" if note == "policy" else ""),
                               want, detail]))
    if disagreed:
        sys.exit("OpenSSL disagrees:\n  " + "\n  ".join(disagreed))

    with open("expect.txt", "w") as f:
        f.write(HEADER)
        for line in lines:
            f.write(line + "\n")
    used = {c for case in cases for c in case[2] + case[3]}
    unused = sorted(set(certs) - used)
    if unused:
        sys.exit(f"written but used by no case: {unused}")
    print(f"{len(certs)} certificates, {len(cases)} cases, OpenSSL agreeing on every one "
          f"it is asked about")


HEADER = """# The chains `scripts/tls_chain_diff.sh` puts to tlsverify.verify_certificates,
# written by make.py (which says how; do not edit by hand).
#
# name | host | chain, leaf first | trust store | openssl | expected | detail...
#
# `openssl` is `openssl verify`'s verdict at make time, for the record; the
# gate does not read it. Everything after it is the line the gate's driver
# must print: `ok` and the length of the path found, or the TlsError the
# chain must be refused with and what the error carries -- the subject
# tlsverify names (certchain's rendering: the name's strings, lower-cased,
# joined by commas), then any further field. The moment of every check is
# 1780000000 (2026-05-28).
"""


def oracle(work, host, chain, roots):
    def pem(files, out):
        with open(out, "wb") as f:
            for c in files:
                f.write(run(["openssl", "x509", "-inform", "DER", "-in", c + ".der"]))
        return out
    args = ["openssl", "verify", "-attime", str(NOW), "-purpose", "sslserver",
            "-verify_ip" if re.fullmatch(r"[0-9.]+|[0-9a-f:]+:[0-9a-f:]+", host) else "-verify_hostname",
            host, "-CAfile", pem(roots, os.path.join(work, "roots.pem"))]
    if len(chain) > 1:
        args += ["-untrusted", pem(chain[1:], os.path.join(work, "pool.pem"))]
    args.append(pem(chain[:1], os.path.join(work, "leaf.pem")))
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode == 0:
        return "OK"
    for line in (p.stdout + p.stderr).splitlines():
        if line.startswith("error ") and ": " in line:
            return line.split(" at ")[0] + ": " + line.split(": ", 1)[1].strip()
    return "error"


if __name__ == "__main__":
    main()
