"""Pure-Python LZ4 raw block compressor and decompressor.

Compliant with the official LZ4 Block Format specification used by C++
`LZ4_compress_default` / `LZ4_decompress_safe` (with 4-byte little-endian
uncompressed length prefix in Mewgenics' `cats.data` blobs).
"""

from __future__ import annotations

import struct

MINMATCH = 4
MFLIMIT = 12
LASTLITERALS = 5
MAX_DISTANCE = 65535
HASH_LOG = 14
HASH_SIZE = 1 << HASH_LOG


def lz4_decompress_block(src: bytes, uncompressed_size: int) -> bytes:
    """Decompress a raw LZ4 block into exactly `uncompressed_size` bytes."""
    if uncompressed_size == 0:
        return b""
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        token = src[i]
        i += 1
        lit_len = token >> 4
        if lit_len == 15:
            while i < n:
                b = src[i]
                i += 1
                lit_len += b
                if b != 255:
                    break
        if i + lit_len > n:
            raise ValueError(f"LZ4 truncated literal: need {lit_len}, have {n - i}")
        out.extend(src[i : i + lit_len])
        i += lit_len
        if i >= n:
            break
        if i + 2 > n:
            raise ValueError("LZ4 truncated offset")
        offset = src[i] | (src[i + 1] << 8)
        i += 2
        if offset == 0 or offset > len(out):
            raise ValueError(f"LZ4 invalid match offset {offset} at out_len={len(out)}")
        match_len = (token & 0x0F) + MINMATCH
        if (token & 0x0F) == 15:
            while i < n:
                b = src[i]
                i += 1
                match_len += b
                if b != 255:
                    break
        pos = len(out) - offset
        for _ in range(match_len):
            out.append(out[pos])
            pos += 1
    if len(out) != uncompressed_size:
        raise ValueError(
            f"LZ4 decompressed size mismatch: got {len(out)}, expected {uncompressed_size}"
        )
    return bytes(out)


def _write_len_ext(out: bytearray, extra: int) -> None:
    while extra >= 255:
        out.append(255)
        extra -= 255
    out.append(extra)


def lz4_compress_block(src: bytes) -> bytes:
    """Compress `src` into a spec-compliant raw LZ4 block."""
    n = len(src)
    if n == 0:
        return b""
    out = bytearray()
    if n < MFLIMIT + 1:
        token = min(n, 15) << 4
        out.append(token)
        if n >= 15:
            _write_len_ext(out, n - 15)
        out.extend(src)
        return bytes(out)

    hash_table = [-1] * HASH_SIZE
    ip = 0
    anchor = 0
    limit = n - MFLIMIT
    match_end_limit = n - LASTLITERALS

    while ip <= limit:
        seq = struct.unpack_from("<I", src, ip)[0]
        h = ((seq * 2654435761) & 0xFFFFFFFF) >> (32 - HASH_LOG)
        ref = hash_table[h]
        hash_table[h] = ip

        if ref >= 0 and (ip - ref) <= MAX_DISTANCE and src[ref : ref + 4] == src[ip : ip + 4]:
            lit_len = ip - anchor
            offset = ip - ref

            # Extend match while staying strictly before LASTLITERALS
            match_len = MINMATCH
            while (
                ip + match_len < match_end_limit
                and src[ref + match_len] == src[ip + match_len]
            ):
                match_len += 1

            ml_code = match_len - MINMATCH
            token = (min(lit_len, 15) << 4) | min(ml_code, 15)
            out.append(token)
            if lit_len >= 15:
                _write_len_ext(out, lit_len - 15)
            out.extend(src[anchor : anchor + lit_len])
            out.append(offset & 0xFF)
            out.append((offset >> 8) & 0xFF)
            if ml_code >= 15:
                _write_len_ext(out, ml_code - 15)

            ip += match_len
            anchor = ip
        else:
            ip += 1

    # Emit final literals (guaranteed >= LASTLITERALS bytes)
    last_lits = n - anchor
    out.append(min(last_lits, 15) << 4)
    if last_lits >= 15:
        _write_len_ext(out, last_lits - 15)
    out.extend(src[anchor:n])
    return bytes(out)
