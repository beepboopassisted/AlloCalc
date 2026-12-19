# Encryption for the saved calculators (Settings: Encrypt Save File), as dep encrypts (dep's src/cipher.py, the
# parts a small file needs): ChaCha20-Poly1305 (RFC 8439) in plain Python, no OS library, no package. The key file
# (KEY_LEN bytes, in AlloCalc's data folder, never the save directory) = scrypt of a passcode with a fixed salt: the
# same passcode makes the same key on every PC, so a save directory shared between PCs opens on each.
# An encrypted file: MAGIC + salt (16) + nonce (12) + ciphertext + tag (16); MAGIC + salt are the associated data
# (checked by the tag). The tag proves the key: a wrong key or a changed file never decrypts. Inside: the length (8)
# + kind + NUL + the data, then zeros up to a padded size (pad_len: a file's size shows only roughly what it holds).
# Anything not starting with MAGIC is a plain file. Loaded only when encryption is used (hmac: hashlib, OpenSSL).
import hmac
import os
import struct

MAGIC = b"AlloCalc encrypted file 1\x00"
SALT_LEN, NONCE_LEN, TAG_LEN = 16, 12, 16
HEADER_LEN = len(MAGIC) + SALT_LEN + NONCE_LEN
PAD_MIN = 256  # the smallest content size (length + kind + data + zeros)
KEY_LEN = 128  # bytes in the key file
KEY_SALT = b"AlloCalc.key\x00"  # fixed: the same passcode makes the same key file on every PC
SCRYPT_N, SCRYPT_R, SCRYPT_P = 1 << 18, 8, 1  # 256 MB and ~0.5 s per passcode tried (dep's)
_M = 0xFFFFFFFF
_SIGMA = (0x61707865, 0x3320646E, 0x79622D32, 0x6B206574)  # "expand 32-byte k"
_P1305 = (1 << 130) - 5
_CLAMP = 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF


class CipherError(Exception):
    # the key doesn't open it (a wrong key, or the file was changed), or it isn't what was asked for
    pass


# ---- ChaCha20 (RFC 8439 2.3): the 20 rounds written out once, at import (no call per quarter round)
def _quarter(a, b, c, d):
    out = []
    for x, y, z, r in ((a, b, d, 16), (c, d, b, 12), (a, b, d, 8), (c, d, b, 7)):
        out.append(f"    {x} = ({x} + {y}) & 0xFFFFFFFF; {z} ^= {x}; "
                   f"{z} = (({z} << {r}) & 0xFFFFFFFF) | ({z} >> {32 - r})")
    return out


def _make_block():
    names = [f"x{i}" for i in range(16)]
    src = ["def _block(s):", "    " + ", ".join(names) + " = s"]
    rounds = []
    for a, b, c, d in ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15),
                       (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)):
        rounds += _quarter(names[a], names[b], names[c], names[d])
    src.append("    for _ in range(10):")
    src += ["    " + line for line in rounds]
    src.append("    return _pack(" + ", ".join(f"({n} + s[{i}]) & 0xFFFFFFFF" for i, n in enumerate(names)) + ")")
    space = {"_pack": struct.Struct("<16I").pack}
    exec("\n".join(src), space)  # noqa: S102 (our own generated source, no input in it)
    return space["_block"]


_block = _make_block()


def _state(key: bytes, counter: int, nonce: bytes) -> list:
    return [*_SIGMA, *struct.unpack("<8I", key), counter & _M, *struct.unpack("<3I", nonce)]


def chacha20_block(key: bytes, counter: int, nonce: bytes) -> bytes:
    return _block(_state(key, counter, nonce))


def chacha20_xor(key: bytes, counter: int, nonce: bytes, data, n=None) -> bytes:
    # encrypts or decrypts (the same XOR with the key stream) the first n bytes of data (all)
    n = len(data) if n is None else n
    if not n:
        return b""
    s = _state(key, counter, nonce)
    stream = []
    for i in range((n + 63) // 64):
        s[12] = (counter + i) & _M
        stream.append(_block(s))
    ks = b"".join(stream)[:n]
    return (int.from_bytes(data[:n], "little") ^ int.from_bytes(ks, "little")).to_bytes(n, "little")


# ---- Poly1305 (RFC 8439 2.5)
def poly1305(key: bytes, msg: bytes) -> bytes:
    r = int.from_bytes(key[:16], "little") & _CLAMP
    acc = 0
    for i in range(0, len(msg), 16):
        acc = (acc + int.from_bytes(msg[i:i + 16] + b"\x01", "little")) * r % _P1305
    return ((acc + int.from_bytes(key[16:32], "little")) & ((1 << 128) - 1)).to_bytes(16, "little")


# ---- AEAD (RFC 8439 2.8)
def _pad16(n: int) -> bytes:
    return b"\0" * (-n % 16)


def _mac(otk: bytes, aad: bytes, ct: bytes) -> bytes:
    return poly1305(otk, aad + _pad16(len(aad)) + ct + _pad16(len(ct)) + struct.pack("<QQ", len(aad), len(ct)))


def seal(key: bytes, nonce: bytes, plaintext, aad: bytes = b"") -> bytes:
    # ciphertext + 16-byte tag
    otk = chacha20_block(key, 0, nonce)[:32]
    ct = chacha20_xor(key, 1, nonce, plaintext)
    return ct + _mac(otk, aad, ct)


def unseal(key: bytes, nonce: bytes, sealed: bytes, aad: bytes = b""):
    # the plaintext, or None when the tag doesn't match (a wrong key, changed data)
    if len(sealed) < TAG_LEN:
        return None
    ct, tag = sealed[:-TAG_LEN], sealed[-TAG_LEN:]
    otk = chacha20_block(key, 0, nonce)[:32]
    if not hmac.compare_digest(_mac(otk, aad, ct), tag):
        return None
    return chacha20_xor(key, 1, nonce, ct)


def is_encrypted(raw: bytes) -> bool:
    return raw.startswith(MAGIC)


def pad_len(n: int) -> int:
    # the padded size of n bytes (Padmé: at most ~12 % more; a size shows only its top bits)
    n = max(n, PAD_MIN)
    e = n.bit_length() - 1
    mask = (1 << (e - e.bit_length())) - 1
    return (n + mask) & ~mask


class Cipher:
    # Files encrypted with a key file's bytes (KEY_LEN). Each file gets a random salt; its ChaCha20 key =
    # HMAC-SHA256(key, "AlloCalc file" + salt): fast, no stretching (the key file is already a slow one-way hash of
    # the passcode)
    def __init__(self, key: bytes):
        self.key = key

    def _key_for(self, salt: bytes) -> bytes:
        return hmac.new(self.key, b"AlloCalc file\x00" + salt, "sha256").digest()

    def encrypt(self, data: bytes, kind: str) -> bytes:
        # `kind` sealed in with the data (a file of one kind never opens as another); padded
        k = kind.encode("ascii")
        inner = len(k) + 1 + len(data)
        body = bytearray(pad_len(8 + inner))
        struct.pack_into("<Q", body, 0, inner)
        body[8:8 + len(k)] = k
        body[9 + len(k):8 + inner] = data
        salt, nonce = os.urandom(SALT_LEN), os.urandom(NONCE_LEN)
        return MAGIC + salt + nonce + seal(self._key_for(salt), nonce, bytes(body), MAGIC + salt)

    def _parts(self, raw: bytes):
        if not raw.startswith(MAGIC) or len(raw) < HEADER_LEN + TAG_LEN:
            raise CipherError("not an encrypted file")
        p = len(MAGIC)
        salt = raw[p:p + SALT_LEN]
        return self._key_for(salt), raw[p + SALT_LEN:HEADER_LEN], raw[HEADER_LEN:], MAGIC + salt

    def decrypt(self, raw: bytes, kind: str) -> bytes:
        # the data; CipherError when the key doesn't open it, or it isn't a `kind` file
        got = unseal(*self._parts(raw))
        if got is None:
            raise CipherError("the key doesn't open it")
        n = struct.unpack_from("<Q", got)[0] if len(got) >= 8 else -1
        if not 0 <= n <= len(got) - 8 or got[8 + n:].count(0) != len(got) - 8 - n:
            raise CipherError("damaged inside")
        k, sep, data = got[8:8 + n].partition(b"\0")
        if not sep or k != kind.encode("ascii"):
            raise CipherError(f"not a {kind} file")
        return data

    def opens(self, raw: bytes) -> bool:
        # the key opens it (the tag checked; nothing decrypted)
        try:
            key, nonce, sealed, aad = self._parts(raw)
        except CipherError:
            return False
        otk = chacha20_block(key, 0, nonce)[:32]
        return hmac.compare_digest(_mac(otk, aad, sealed[:-TAG_LEN]), sealed[-TAG_LEN:])


def make_key(passcode: str) -> bytes:
    # the key file (KEY_LEN bytes) from a passcode: scrypt, one way, memory-hard (guessing costs memory as well as
    # time). The same passcode gives the same key on every PC
    import hashlib
    return hashlib.scrypt(passcode.encode("utf-8"), salt=KEY_SALT, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
                          maxmem=SCRYPT_N * SCRYPT_R * 128 * 2 + (1 << 20), dklen=KEY_LEN)
