"""Lossless binary codecs for Mewgenics `files` and `furniture` SQLite tables."""

from __future__ import annotations

import base64
import re
import struct
from dataclasses import dataclass, field
from typing import Any

from .binary_io import BinReader, BinWriter
from .cat_codec import ItemRecord


@dataclass
class HouseCatPlacement:
    cat_key: int
    room: str
    x: float
    y: float
    z: float

    def to_dict(self) -> dict[str, Any]:
        return {"cat_key": self.cat_key, "room": self.room, "x": self.x, "y": self.y, "z": self.z}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "HouseCatPlacement":
        return cls(
            cat_key=int(d["cat_key"]),
            room=str(d["room"]),
            x=float(d.get("x", 6.5)),
            y=float(d.get("y", 1.0)),
            z=float(d.get("z", 4.0)),
        )


@dataclass
class HouseState:
    ver: int
    placements: list[HouseCatPlacement]
    trailing: bytes = b""

    @classmethod
    def parse(cls, data: bytes) -> "HouseState":
        r = BinReader(data)
        ver = r.u32()
        count = r.u32()
        placements = [
            HouseCatPlacement(cat_key=r.u64(), room=r.str(), x=r.f64(), y=r.f64(), z=r.f64())
            for _ in range(count)
        ]
        trailing = r.read_bytes(r.remaining()) if r.remaining() > 0 else b""
        return cls(ver=ver, placements=placements, trailing=trailing)

    def serialize(self) -> bytes:
        w = BinWriter()
        w.u32(self.ver)
        w.u32(len(self.placements))
        for p in self.placements:
            w.u64(p.cat_key)
            w.str(p.room)
            w.f64(p.x)
            w.f64(p.y)
            w.f64(p.z)
        if self.trailing:
            w.write_bytes(self.trailing)
        return w.to_bytes()


@dataclass
class HouseUnlocks:
    ver: int
    house_name: str
    rooms: list[str]
    available_upgrades: list[str] = field(default_factory=list)
    trailing: bytes = b""

    @classmethod
    def parse(cls, data: bytes) -> "HouseUnlocks":
        r = BinReader(data)
        ver = r.u32()
        house_name = r.str()
        n = r.u64()
        rooms = [r.str() for _ in range(n)]
        available_upgrades: list[str] = []
        if r.remaining() >= 8:
            m = r.u64()
            available_upgrades = [r.str() for _ in range(m)]
        trailing = r.read_bytes(r.remaining()) if r.remaining() > 0 else b""
        return cls(
            ver=ver,
            house_name=house_name,
            rooms=rooms,
            available_upgrades=available_upgrades,
            trailing=trailing,
        )

    def serialize(self) -> bytes:
        w = BinWriter()
        w.u32(self.ver)
        w.str(self.house_name)
        w.u64(len(self.rooms))
        for rm in self.rooms:
            w.str(rm)
        w.u64(len(self.available_upgrades))
        for up in self.available_upgrades:
            w.str(up)
        if self.trailing:
            w.write_bytes(self.trailing)
        return w.to_bytes()


def parse_inventory(data: bytes) -> list[ItemRecord]:
    if not data:
        return []
    r = BinReader(data)
    count = r.u32()
    return [ItemRecord.read(r) for _ in range(count)]


def serialize_inventory(items: list[ItemRecord]) -> bytes:
    w = BinWriter()
    w.u32(len(items))
    for it in items:
        it.write(w)
    return w.to_bytes()


@dataclass
class UnlocksState:
    ver: int
    lists: list[list[str]]  # 7 lists: [classes, abilities, passives, misc3, bosses, misc5, levelgroups]

    @classmethod
    def parse(cls, data: bytes) -> "UnlocksState":
        r = BinReader(data)
        ver = r.u32()
        lists: list[list[str]] = []
        while r.remaining() > 0:
            n = r.u64()
            lists.append([r.str() for _ in range(n)])
        while len(lists) < 7:
            lists.append([])
        return cls(ver=ver, lists=lists)

    def serialize(self) -> bytes:
        w = BinWriter()
        w.u32(self.ver)
        for lst in self.lists:
            w.u64(len(lst))
            for s in lst:
                w.str(s)
        return w.to_bytes()


@dataclass
class FurnitureRecord:
    key: int
    ver: int
    id: str
    sub: int = 0
    room: str = "Floor1_Large"
    x: int = 0
    y: int = -10
    z: int = 0
    a: int = 1
    b: int = 1
    trailing: bytes = b""

    @classmethod
    def parse(cls, key: int, data: bytes) -> "FurnitureRecord":
        r = BinReader(data)
        ver = r.u32()
        fid = r.str()
        sub = r.u64()
        room = r.str()
        x = r.i32()
        y = r.i32()
        z = r.i32()
        a = r.i32()
        b = r.i32()
        trailing = r.read_bytes(r.remaining()) if r.remaining() > 0 else b""
        return cls(
            key=key,
            ver=ver,
            id=fid,
            sub=sub,
            room=room,
            x=x,
            y=y,
            z=z,
            a=a,
            b=b,
            trailing=trailing,
        )

    def serialize(self) -> bytes:
        w = BinWriter()
        w.u32(self.ver)
        w.str(self.id)
        w.u64(int(self.sub))
        w.str(self.room)
        w.i32(self.x)
        w.i32(self.y)
        w.i32(self.z)
        w.i32(self.a)
        w.i32(self.b)
        if self.trailing:
            w.write_bytes(self.trailing)
        return w.to_bytes()

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "key": self.key,
            "ver": self.ver,
            "id": self.id,
            "sub": self.sub,
            "room": self.room,
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "a": self.a,
            "b": self.b,
        }
        if self.trailing:
            d["trailing_b64"] = base64.b64encode(self.trailing).decode("ascii")
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "FurnitureRecord":
        trailing = base64.b64decode(d["trailing_b64"]) if d.get("trailing_b64") else b""
        raw_sub = d.get("sub", 0)
        sub_val = int(raw_sub) if str(raw_sub).strip() not in ("", "None") else 0
        return cls(
            key=int(d["key"]),
            ver=int(d.get("ver", 1)),
            id=str(d["id"]),
            sub=sub_val,
            room=str(d.get("room", "Floor1_Large")),
            x=int(d.get("x", 0)),
            y=int(d.get("y", -10)),
            z=int(d.get("z", 0)),
            a=int(d.get("a", 1)),
            b=int(d.get("b", 1)),
            trailing=trailing,
        )


def parse_pedigree_parents(data: bytes) -> tuple[dict[int, tuple[int, int, int]], int]:
    """Read SwissTable section 1 of `pedigree` -> ({cat_key: (parent_a, parent_b, flags)}, max_key)."""
    if not data or len(data) < 24:
        return {}, 0
    _h0, _cnt, cap = struct.unpack_from("<qQQ", data, 0)
    ctrl_start = 24
    ctrl_len = cap + 17
    slots_start = ctrl_start + ctrl_len
    parents: dict[int, tuple[int, int, int]] = {}
    max_key = 0
    for i in range(cap + 1):
        if (data[ctrl_start + i] & 0x80) == 0:
            ck, pa, pb, fl = struct.unpack_from("<qqqq", data, slots_start + i * 32)
            parents[ck] = (pa, pb, fl)
            if ck > max_key:
                max_key = ck
    return parents, max_key


def reset_pedigree_parents_inplace(data: bytes, target_keys: set[int]) -> bytes:
    """Safely overwrite `(parent_a, parent_b) = (-1, -1)` in-place inside `pedigree` SwissTable."""
    if not data or len(data) < 24 or not target_keys:
        return data
    buf = bytearray(data)
    _h0, _cnt, cap = struct.unpack_from("<qQQ", buf, 0)
    ctrl_start = 24
    slots_start = ctrl_start + cap + 17
    for i in range(cap + 1):
        if (buf[ctrl_start + i] & 0x80) == 0:
            off = slots_start + i * 32
            ck, _pa, _pb, fl = struct.unpack_from("<qqqq", buf, off)
            if ck in target_keys:
                struct.pack_into("<qqqq", buf, off, ck, -1, -1, fl)
    return bytes(buf)


def summarize_npc_progress(data: bytes) -> dict[str, Any]:
    """Best-effort read-only summary of NPC progress tokens without mutating binary layout."""
    if not data:
        return {"tokens": [], "npc_count": 0}
    npc_count = struct.unpack_from("<I", data, 0)[0] if len(data) >= 4 else 0
    tokens = sorted(set(m.decode("ascii", "ignore") for m in re.findall(rb"[A-Za-z][A-Za-z0-9_]{3,}", data)))
    return {"npc_count": npc_count, "tokens": tokens}
