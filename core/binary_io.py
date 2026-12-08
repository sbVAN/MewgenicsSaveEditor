"""Little-endian binary reader/writer primitives for Mewgenics save blobs."""

from __future__ import annotations

import struct


class BinReader:
    """Bounds-checked sequential little-endian binary reader."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def read_bytes(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise EOFError(f"Need {n} bytes at 0x{self.pos:x}, only {self.remaining()} left")
        chunk = self.data[self.pos : self.pos + n]
        self.pos += n
        return chunk

    def u8(self) -> int:
        v = self.data[self.pos]
        self.pos += 1
        return v

    def u16(self) -> int:
        v = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return v

    def u32(self) -> int:
        v = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return v

    def i32(self) -> int:
        v = struct.unpack_from("<i", self.data, self.pos)[0]
        self.pos += 4
        return v

    def u64(self) -> int:
        v = struct.unpack_from("<Q", self.data, self.pos)[0]
        self.pos += 8
        return v

    def i64(self) -> int:
        v = struct.unpack_from("<q", self.data, self.pos)[0]
        self.pos += 8
        return v

    def f64(self) -> float:
        v = struct.unpack_from("<d", self.data, self.pos)[0]
        self.pos += 8
        return v

    def str(self) -> str:
        n = self.u64()
        if n > 10_000_000:
            raise ValueError(f"Unreasonable UTF-8 string length {n} at 0x{self.pos - 8:x}")
        return self.read_bytes(n).decode("utf-8")

    def u16str(self) -> str:
        n = self.u64()
        if n > 10_000_000:
            raise ValueError(f"Unreasonable UTF-16LE string length {n} at 0x{self.pos - 8:x}")
        return self.read_bytes(n * 2).decode("utf-16le")


class BinWriter:
    """Sequential little-endian binary writer matching `BinReader`."""

    def __init__(self) -> None:
        self.buf = bytearray()

    def write_bytes(self, b: bytes) -> None:
        self.buf.extend(b)

    def u8(self, v: int) -> None:
        self.buf.append(v & 0xFF)

    def u16(self, v: int) -> None:
        self.buf.extend(struct.pack("<H", v))

    def u32(self, v: int) -> None:
        self.buf.extend(struct.pack("<I", v))

    def i32(self, v: int) -> None:
        self.buf.extend(struct.pack("<i", v))

    def u64(self, v: int) -> None:
        self.buf.extend(struct.pack("<Q", v))

    def i64(self, v: int) -> None:
        self.buf.extend(struct.pack("<q", v))

    def f64(self, v: float) -> None:
        self.buf.extend(struct.pack("<d", v))

    def str(self, s: str) -> None:
        raw = s.encode("utf-8")
        self.u64(len(raw))
        self.buf.extend(raw)

    def u16str(self, s: str) -> None:
        raw = s.encode("utf-16le")
        self.u64(len(raw) // 2)
        self.buf.extend(raw)

    def to_bytes(self) -> bytes:
        return bytes(self.buf)
