"""Lossless binary codec and structured model for Mewgenics cats & equipped items."""

from __future__ import annotations

import base64
import copy
import json
import random
import struct
from dataclasses import dataclass, field
from typing import Any

from .binary_io import BinReader, BinWriter
from .lz4_block import lz4_compress_block, lz4_decompress_block

STAT_NAMES = ("str", "dex", "con", "int", "spd", "cha", "lck")

BODY_SLOTS = (
    "body",
    "head",
    "tail",
    "leg1",
    "leg2",
    "leg3",
    "leg4",
    "eye_l",
    "eye_r",
    "eyebrow_l",
    "eyebrow_r",
    "ear_l",
    "ear_r",
    "mouth",
)

SLOT_CATEGORY = {
    "body": "body",
    "head": "head",
    "tail": "tail",
    "leg1": "legs",
    "leg2": "legs",
    "leg3": "legs",
    "leg4": "legs",
    "eye_l": "eyes",
    "eye_r": "eyes",
    "eyebrow_l": "eyebrows",
    "eyebrow_r": "eyebrows",
    "ear_l": "ears",
    "ear_r": "ears",
    "mouth": "mouth",
}

DEFAULT_NORMAL_PARTS = {
    "texture": 180,
    "body": 109,
    "head": 193,
    "tail": 111,
    "legs": 209,
    "eyes": 112,
    "eyebrows": 195,
    "ears": 182,
    "mouth": 83,
}

# Cat status bitflags
FLAG_IN_HOUSE = 1 << 0       # 0x000001
FLAG_RETIRED = 1 << 1        # 0x000002
FLAG_DEAD = 1 << 5           # 0x000020
FLAG_DONATED_MASK = 0x07F800 # bits 11..18
FLAG_ON_ADVENTURE = 1 << 19  # 0x080000

FULL_HP_SENTINEL = 0x3FFFFFFF


@dataclass
class ItemRecord:
    ver: int = 5
    has_item: int = 0
    name: str = ""
    sub: str = ""
    charges: int = -1
    u1: int = 0
    u2: int = 0
    u3: int = 1000
    u4: int = 255
    u5: int = 1

    @classmethod
    def read(cls, r: BinReader) -> "ItemRecord":
        ver = r.u32()
        has_item = r.u8()
        if not has_item:
            return cls(ver=ver, has_item=0)
        return cls(
            ver=ver,
            has_item=1,
            name=r.str(),
            sub=r.str(),
            charges=r.i32(),
            u1=r.u32(),
            u2=r.u32(),
            u3=r.u32(),
            u4=r.u8(),
            u5=r.u8(),
        )

    def write(self, w: BinWriter) -> None:
        w.u32(self.ver)
        w.u8(1 if self.has_item else 0)
        if self.has_item:
            w.str(self.name)
            w.str(self.sub)
            w.i32(self.charges)
            w.u32(self.u1)
            w.u32(self.u2)
            w.u32(self.u3)
            w.u8(self.u4)
            w.u8(self.u5)

    def to_dict(self) -> dict[str, Any] | None:
        if not self.has_item:
            return None
        return {
            "ver": self.ver,
            "name": self.name,
            "sub": self.sub,
            "charges": self.charges,
            "u1": self.u1,
            "u2": self.u2,
            "u3": self.u3,
            "u4": self.u4,
            "u5": self.u5,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "ItemRecord":
        if not d:
            return cls(ver=5, has_item=0)
        return cls(
            ver=int(d.get("ver", 5)),
            has_item=1,
            name=str(d["name"]),
            sub=str(d.get("sub", "")),
            charges=int(d.get("charges", -1)),
            u1=int(d.get("u1", 0)),
            u2=int(d.get("u2", 0)),
            u3=int(d.get("u3", 1000)),
            u4=int(d.get("u4", 255)),
            u5=int(d.get("u5", 1)),
        )


@dataclass
class CatRecord:
    ver: int
    uid: int
    name: str
    name_tag: str
    sex1: int
    sex2: int
    flags: int
    breed: str
    unk_i: int
    personality: list[Any]  # [d0, d1, lover_uid, lover_aff, d4, hater_uid, hater_aff, d7]
    appearance: list[int]   # 75 ints
    voice: str
    pitch: float
    base_stats: list[int]   # 7 ints
    level_stats: list[int]  # 7 ints
    injury_stats: list[int] # 7 ints
    injury_name: str
    current_hp: int
    combat6: bytes          # 6 bytes
    statuses: list[tuple[str, int]]
    abilities: list[str]    # 10 strings
    passives: list[tuple[str, int]]  # 4 pairs
    items: list[ItemRecord] # 5 slots: head, face, neck, weapon, trinket
    cat_class: str
    tail: bytes             # 115 bytes

    @property
    def level(self) -> int:
        return struct.unpack_from("<i", self.tail, 0)[0]

    @level.setter
    def level(self, v: int) -> None:
        buf = bytearray(self.tail)
        struct.pack_into("<i", buf, 0, int(v))
        self.tail = bytes(buf)

    @property
    def inbreeding(self) -> float:
        return struct.unpack_from("<d", self.tail, 4)[0]

    @inbreeding.setter
    def inbreeding(self, v: float) -> None:
        buf = bytearray(self.tail)
        struct.pack_into("<d", buf, 4, float(v))
        self.tail = bytes(buf)

    @property
    def birthday(self) -> int:
        return struct.unpack_from("<q", self.tail, 12)[0]

    @birthday.setter
    def birthday(self, v: int) -> None:
        buf = bytearray(self.tail)
        struct.pack_into("<q", buf, 12, int(v))
        self.tail = bytes(buf)

    @property
    def deathday(self) -> int:
        return struct.unpack_from("<q", self.tail, 20)[0]

    @deathday.setter
    def deathday(self, v: int) -> None:
        buf = bytearray(self.tail)
        struct.pack_into("<q", buf, 20, int(v))
        self.tail = bytes(buf)

    @property
    def areas_cleared_mask(self) -> int:
        return struct.unpack_from("<Q", self.tail, 40)[0]

    @areas_cleared_mask.setter
    def areas_cleared_mask(self, v: int) -> None:
        buf = bytearray(self.tail)
        struct.pack_into("<Q", buf, 40, int(v))
        self.tail = bytes(buf)

    @property
    def adventures_count(self) -> int:
        return self.tail[48]

    @adventures_count.setter
    def adventures_count(self, v: int) -> None:
        buf = bytearray(self.tail)
        buf[48] = max(0, min(255, int(v)))
        self.tail = bytes(buf)

    @property
    def zones_cleared_count(self) -> int:
        return self.tail[49]

    @zones_cleared_count.setter
    def zones_cleared_count(self, v: int) -> None:
        buf = bytearray(self.tail)
        buf[49] = max(0, min(255, int(v)))
        self.tail = bytes(buf)

    def is_retired(self) -> bool:
        return bool(self.flags & FLAG_RETIRED)

    def is_dead(self) -> bool:
        return bool(self.flags & FLAG_DEAD) or self.deathday != -1

    def is_donated(self) -> bool:
        return bool(self.flags & FLAG_DONATED_MASK)

    def is_on_adventure(self) -> bool:
        return bool(self.flags & FLAG_ON_ADVENTURE)

    def has_injury(self) -> bool:
        return (self.injury_name or "none").lower() != "none" or any(x != 0 for x in self.injury_stats)

    def has_disorder(self) -> bool:
        return any(name != "None" for name, _ in self.passives[2:4])

    def get_mutations(self) -> dict[str, int | None]:
        out: dict[str, int | None] = {
            "texture": self.appearance[0] if (self.appearance[0] >= 300 or self.appearance[0] < 0) else None
        }
        for i, slot in enumerate(BODY_SLOTS):
            part_id = self.appearance[3 + 5 * i]
            out[slot] = part_id if (part_id >= 300 or part_id < 0) else None
        return out

    def set_mutation(self, slot: str, mut_id: int | None) -> None:
        """Apply or clear a mutation safely, keeping coat texture overrides aligned."""
        if slot == "texture":
            old_tex = self.appearance[0]
            new_tex = int(mut_id) if mut_id is not None else DEFAULT_NORMAL_PARTS["texture"]
            self.appearance[0] = new_tex
            for i in range(len(BODY_SLOTS)):
                if self.appearance[4 + 5 * i] == old_tex:
                    self.appearance[4 + 5 * i] = new_tex
            return

        if slot not in BODY_SLOTS:
            raise ValueError(f"Unknown body slot: {slot}")
        idx = BODY_SLOTS.index(slot)
        base = 3 + 5 * idx
        if mut_id is None:
            cat = SLOT_CATEGORY[slot]
            self.appearance[base] = DEFAULT_NORMAL_PARTS[cat]
            self.appearance[base + 1] = self.appearance[0]
        else:
            self.appearance[base] = int(mut_id)
            self.appearance[base + 1] = self.appearance[0]

    def total_stats(self) -> list[int]:
        return [
            self.base_stats[i] + self.level_stats[i] + self.injury_stats[i]
            for i in range(7)
        ]

    def to_dict(
        self,
        db_key: int | None = None,
        room: str | None = None,
        parents: tuple[int, int] | None = None,
        current_day: int | None = None,
    ) -> dict[str, Any]:
        age = (current_day - self.birthday) if current_day is not None else None
        return {
            "key": db_key,
            "ver": self.ver,
            "uid": str(self.uid),
            "name": self.name,
            "name_tag": self.name_tag,
            "sex": self.sex1,
            "sex2": self.sex2,
            "flags": self.flags,
            "flags_hex": f"0x{self.flags:06x}",
            "in_house": room is not None,
            "room": room or "",
            "retired": self.is_retired(),
            "dead": self.is_dead(),
            "donated": self.is_donated(),
            "on_adventure": self.is_on_adventure(),
            "has_injury": self.has_injury(),
            "has_disorder": self.has_disorder(),
            "breed": self.breed,
            "unk_i": self.unk_i,
            "personality": {
                "d0": self.personality[0],
                "d1": self.personality[1],
                "lover_uid": str(self.personality[2]),
                "lover_affinity": self.personality[3],
                "d4": self.personality[4],
                "hater_uid": str(self.personality[5]),
                "hater_affinity": self.personality[6],
                "d7": self.personality[7],
            },
            "appearance": list(self.appearance),
            "mutations": self.get_mutations(),
            "voice": self.voice,
            "pitch": self.pitch,
            "base_stats": list(self.base_stats),
            "level_stats": list(self.level_stats),
            "injury_stats": list(self.injury_stats),
            "total_stats": self.total_stats(),
            "injury_name": self.injury_name,
            "current_hp": self.current_hp,
            "combat6_hex": self.combat6.hex(),
            "statuses": [{"name": k, "value": v} for k, v in self.statuses],
            "abilities": list(self.abilities),
            "passives": [{"name": n, "tier": t} for n, t in self.passives],
            "items": [it.to_dict() for it in self.items],
            "cat_class": self.cat_class,
            "level": self.level,
            "inbreeding": self.inbreeding,
            "birthday": self.birthday,
            "age": age,
            "deathday": self.deathday,
            "areas_cleared_mask": self.areas_cleared_mask,
            "adventures_count": self.adventures_count,
            "zones_cleared_count": self.zones_cleared_count,
            "parents": list(parents) if parents else [-1, -1],
            "tail_b64": base64.b64encode(self.tail).decode("ascii"),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any], prev: "CatRecord | None" = None) -> "CatRecord":
        tail = base64.b64decode(d["tail_b64"]) if "tail_b64" in d else (prev.tail if prev else bytes(115))
        p_obj = d.get("personality", {})
        if isinstance(p_obj, dict):
            personality = [
                float(p_obj.get("d0", 0.5)),
                float(p_obj.get("d1", 0.05)),
                int(p_obj.get("lover_uid", -1)),
                float(p_obj.get("lover_affinity", 0.0)),
                float(p_obj.get("d4", 0.5)),
                int(p_obj.get("hater_uid", -1)),
                float(p_obj.get("hater_affinity", 0.0)),
                float(p_obj.get("d7", 1.05)),
            ]
        else:
            personality = list(prev.personality) if prev else [0.5, 0.05, -1, 0.0, 0.5, -1, 0.0, 1.05]

        abils = [str(x or "None") for x in d.get("abilities", ["DefaultMove", "BasicShortLobbed"] + ["None"] * 8)]
        while len(abils) < 10:
            abils.append("None")
        abils = abils[:10]
        if not abils[0]:
            abils[0] = "DefaultMove"
        if not abils[1]:
            abils[1] = "BasicShortLobbed"

        raw_pas = d.get("passives", [])
        passives: list[tuple[str, int]] = []
        for i in range(4):
            if i < len(raw_pas):
                entry = raw_pas[i]
                nm = str(entry.get("name") or "None")
                tier = int(entry.get("tier", 1))
                passives.append((nm, max(1, tier)))
            else:
                passives.append(("None", 1))

        raw_items = d.get("items", [])
        items = [ItemRecord.from_dict(raw_items[i] if i < len(raw_items) else None) for i in range(5)]

        sex = int(d.get("sex", 0))
        sex2 = int(d.get("sex2", sex))

        rec = cls(
            ver=int(d.get("ver", 19)),
            uid=int(d.get("uid", random.getrandbits(48))),
            name=str(d.get("name", "MewCat")),
            name_tag=str(d.get("name_tag", "")),
            sex1=sex,
            sex2=sex2,
            flags=int(d.get("flags", FLAG_IN_HOUSE)),
            breed=str(d.get("breed", "None")),
            unk_i=int(d.get("unk_i", 1)),
            personality=personality,
            appearance=[int(x) for x in d.get("appearance", prev.appearance if prev else [0] * 75)][:75],
            voice=str(d.get("voice", "male32")),
            pitch=float(d.get("pitch", 1.0)),
            base_stats=[int(x) for x in d.get("base_stats", [5] * 7)][:7],
            level_stats=[int(x) for x in d.get("level_stats", [0] * 7)][:7],
            injury_stats=[int(x) for x in d.get("injury_stats", [0] * 7)][:7],
            injury_name=str(d.get("injury_name") or "none"),
            current_hp=int(d.get("current_hp", FULL_HP_SENTINEL)),
            combat6=bytes.fromhex(d["combat6_hex"]) if "combat6_hex" in d else (prev.combat6 if prev else bytes(6)),
            statuses=[(str(s["name"]), int(s["value"])) for s in d.get("statuses", [])],
            abilities=abils,
            passives=passives,
            items=items,
            cat_class=str(d.get("cat_class") or "Colorless"),
            tail=tail,
        )

        # Apply explicit structured tail fields if supplied
        if "level" in d and d["level"] is not None:
            rec.level = int(d["level"])
        if "inbreeding" in d and d["inbreeding"] is not None:
            rec.inbreeding = float(d["inbreeding"])
        if "birthday" in d and d["birthday"] is not None:
            rec.birthday = int(d["birthday"])
        if "deathday" in d and d["deathday"] is not None:
            rec.deathday = int(d["deathday"])
        if "areas_cleared_mask" in d and d["areas_cleared_mask"] is not None:
            rec.areas_cleared_mask = int(d["areas_cleared_mask"])
        if "adventures_count" in d and d["adventures_count"] is not None:
            rec.adventures_count = int(d["adventures_count"])
        if "zones_cleared_count" in d and d["zones_cleared_count"] is not None:
            rec.zones_cleared_count = int(d["zones_cleared_count"])

        # Apply explicit mutation dict overrides if provided
        if "mutations" in d and isinstance(d["mutations"], dict) and "appearance_raw_only" not in d:
            for slot, mval in d["mutations"].items():
                cur_m = rec.get_mutations().get(slot)
                target_m = int(mval) if mval is not None else None
                if cur_m != target_m:
                    rec.set_mutation(slot, target_m)

        return rec


def parse_cat(raw: bytes) -> CatRecord:
    """Parse an uncompressed cat byte buffer losslessly."""
    r = BinReader(raw)
    ver = r.u32()
    uid = r.u64()
    name = r.u16str()
    name_tag = r.str()
    sex1 = r.u32()
    sex2 = r.u32()
    flags = r.u64()
    breed = r.str()
    unk_i = r.i32()
    personality = [
        r.f64(),
        r.f64(),
        r.i64(),
        r.f64(),
        r.f64(),
        r.i64(),
        r.f64(),
        r.f64(),
    ]
    appearance = [r.i32() for _ in range(75)]
    voice = r.str()
    pitch = r.f64()
    base_stats = [r.i32() for _ in range(7)]
    level_stats = [r.i32() for _ in range(7)]
    injury_stats = [r.i32() for _ in range(7)]
    injury_name = r.str()
    current_hp = r.i32()
    combat6 = r.read_bytes(6)
    status_count = r.u32()
    statuses = [(r.str(), r.i32()) for _ in range(status_count)]
    abilities = [r.str() for _ in range(10)]
    passives = [(r.str(), r.i32()) for _ in range(4)]
    items = [ItemRecord.read(r) for _ in range(5)]
    cat_class = r.str()
    tail = r.read_bytes(r.remaining())
    return CatRecord(
        ver=ver,
        uid=uid,
        name=name,
        name_tag=name_tag,
        sex1=sex1,
        sex2=sex2,
        flags=flags,
        breed=breed,
        unk_i=unk_i,
        personality=personality,
        appearance=appearance,
        voice=voice,
        pitch=pitch,
        base_stats=base_stats,
        level_stats=level_stats,
        injury_stats=injury_stats,
        injury_name=injury_name,
        current_hp=current_hp,
        combat6=combat6,
        statuses=statuses,
        abilities=abilities,
        passives=passives,
        items=items,
        cat_class=cat_class,
        tail=tail,
    )


def serialize_cat(cat: CatRecord) -> bytes:
    """Serialize a `CatRecord` back into an uncompressed cat byte buffer."""
    w = BinWriter()
    w.u32(cat.ver)
    w.u64(cat.uid)
    w.u16str(cat.name)
    w.str(cat.name_tag)
    w.u32(cat.sex1)
    w.u32(cat.sex2)
    w.u64(cat.flags)
    w.str(cat.breed)
    w.i32(cat.unk_i)
    w.f64(cat.personality[0])
    w.f64(cat.personality[1])
    w.i64(cat.personality[2])
    w.f64(cat.personality[3])
    w.f64(cat.personality[4])
    w.i64(cat.personality[5])
    w.f64(cat.personality[6])
    w.f64(cat.personality[7])
    for val in cat.appearance:
        w.i32(val)
    w.str(cat.voice)
    w.f64(cat.pitch)
    for val in cat.base_stats:
        w.i32(val)
    for val in cat.level_stats:
        w.i32(val)
    for val in cat.injury_stats:
        w.i32(val)
    w.str(cat.injury_name or "none")
    w.i32(cat.current_hp)
    w.write_bytes(cat.combat6)
    w.u32(len(cat.statuses))
    for s_name, s_val in cat.statuses:
        w.str(s_name)
        w.i32(s_val)
    for ab in cat.abilities:
        w.str(ab or "None")
    for p_name, p_tier in cat.passives:
        w.str(p_name or "None")
        w.i32(p_tier)
    for item in cat.items:
        item.write(w)
    w.str(cat.cat_class or "Colorless")
    w.write_bytes(cat.tail)
    return w.to_bytes()


def decode_cat_blob(blob: bytes) -> CatRecord:
    """Decompress `<I uncompressed_size + raw LZ4 block` and parse into `CatRecord`."""
    if len(blob) < 4:
        raise ValueError("Cat blob smaller than 4-byte length prefix")
    (uncompressed_size,) = struct.unpack_from("<I", blob, 0)
    raw = lz4_decompress_block(blob[4:], uncompressed_size)
    return parse_cat(raw)


def encode_cat_blob(cat: CatRecord) -> bytes:
    """Serialize `CatRecord` and compress into `<I uncompressed_size + raw LZ4 block`."""
    raw = serialize_cat(cat)
    compressed = lz4_compress_block(raw)
    return struct.pack("<I", len(raw)) + compressed


def create_template_cat(
    name: str = "TacticalCat",
    cat_class: str = "Fighter",
    sex: int = 0,
    current_day: int = 1,
    base_stats: list[int] | None = None,
    donor: CatRecord | None = None,
) -> CatRecord:
    """Create a clean, valid combat-ready cat using an existing cat's safe visual skeleton or defaults."""
    if donor is not None:
        cat = copy.deepcopy(donor)
        cat.uid = random.getrandbits(48) | (1 << 40)
        cat.name = name
        cat.name_tag = ""
        cat.sex1 = sex
        cat.sex2 = sex
        cat.flags = FLAG_IN_HOUSE
        cat.personality[2] = -1
        cat.personality[3] = 0.0
        cat.personality[5] = -1
        cat.personality[6] = 0.0
        # Reset any negative birth defects or mutations
        for slot, mval in cat.get_mutations().items():
            if mval is not None:
                cat.set_mutation(slot, None)
        cat.tail = bytes(115)
    else:
        app = [0] * 75
        app[0] = DEFAULT_NORMAL_PARTS["texture"]
        app[1] = 16
        app[2] = -1
        for i, slot in enumerate(BODY_SLOTS):
            base = 3 + 5 * i
            app[base] = DEFAULT_NORMAL_PARTS[SLOT_CATEGORY[slot]]
            app[base + 1] = app[0]
        app[73] = 2
        app[74] = 2
        cat = CatRecord(
            ver=19,
            uid=random.getrandbits(48) | (1 << 40),
            name=name,
            name_tag="",
            sex1=sex,
            sex2=sex,
            flags=FLAG_IN_HOUSE,
            breed="None",
            unk_i=1,
            personality=[0.5, 0.02, -1, 0.0, 0.3, -1, 0.0, 1.08],
            appearance=app,
            voice="male32" if sex == 0 else "female12",
            pitch=1.0,
            base_stats=[7, 7, 7, 7, 7, 7, 7],
            level_stats=[0] * 7,
            injury_stats=[0] * 7,
            injury_name="none",
            current_hp=FULL_HP_SENTINEL,
            combat6=bytes(6),
            statuses=[],
            abilities=["DefaultMove", "BasicShortLobbed"] + ["None"] * 8,
            passives=[("None", 1)] * 4,
            items=[ItemRecord() for _ in range(5)],
            cat_class=cat_class,
            tail=bytes(115),
        )

    cat.base_stats = list(base_stats) if base_stats else [7, 7, 7, 7, 7, 7, 7]
    cat.level_stats = [0] * 7
    cat.injury_stats = [0] * 7
    cat.injury_name = "none"
    cat.current_hp = FULL_HP_SENTINEL
    cat.statuses = []
    cat.items = [ItemRecord() for _ in range(5)]
    cat.cat_class = cat_class
    cat.level = 1
    cat.inbreeding = 0.0
    cat.birthday = max(0, current_day - 2)
    cat.deathday = -1
    return cat


def export_mewcat(cat: CatRecord) -> bytes:
    """Export a single cat as a portable `.mewcat` JSON envelope."""
    payload = {
        "format": "mewcat",
        "version": 1,
        "raw_b64": base64.b64encode(serialize_cat(cat)).decode("ascii"),
        "preview": {
            "name": cat.name,
            "class": cat.cat_class,
            "level": cat.level,
            "base_stats": cat.base_stats,
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def import_mewcat(data: bytes) -> CatRecord:
    """Import a `.mewcat` file (supports JSON envelope or raw uncompressed/LZ4 cat blob)."""
    stripped = data.lstrip()
    if stripped.startswith(b"{"):
        obj = json.loads(stripped.decode("utf-8"))
        if "raw_b64" in obj:
            return parse_cat(base64.b64decode(obj["raw_b64"]))
        if "cat" in obj and isinstance(obj["cat"], dict):
            return CatRecord.from_dict(obj["cat"])
        raise ValueError("Invalid .mewcat JSON payload")
    # Try raw uncompressed or LZ4 compressed
    if len(data) >= 4:
        ver_or_size = struct.unpack_from("<I", data, 0)[0]
        if ver_or_size == 19:
            return parse_cat(data)
        return decode_cat_blob(data)
    raise ValueError("Unrecognized .mewcat binary format")
