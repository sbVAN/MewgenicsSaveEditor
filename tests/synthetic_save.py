"""Self-contained synthetic Mewgenics `.sav` fixture builder for CI and public tests."""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path

from core.cat_codec import (
    FLAG_DEAD,
    FLAG_DONATED_MASK,
    FLAG_IN_HOUSE,
    FLAG_RETIRED,
    FULL_HP_SENTINEL,
    ItemRecord,
    create_template_cat,
    encode_cat_blob,
)
from core.files_codec import (
    FurnitureRecord,
    HouseCatPlacement,
    HouseState,
    HouseUnlocks,
    UnlocksState,
    serialize_inventory,
)


def build_minimal_pedigree(entries: list[tuple[int, int, int, int]]) -> bytes:
    """Build a valid SwissTable `pedigree` blob parseable by `files_codec`."""
    cap = 15  # 16 slots (cap + 1)
    ctrl_len = cap + 17  # 32 bytes
    buf = bytearray(24 + ctrl_len + (cap + 1) * 32)
    struct.pack_into("<qQQ", buf, 0, 0, len(entries), cap)
    ctrl_start = 24
    slots_start = ctrl_start + ctrl_len
    for i in range(ctrl_len):
        buf[ctrl_start + i] = 0x80
    for idx, (cat_key, parent_a, parent_b, flags) in enumerate(entries):
        if idx > cap:
            raise ValueError("Too many pedigree entries for synthetic cap=15 table")
        buf[ctrl_start + idx] = cat_key & 0x7F
        struct.pack_into("<qqqq", buf, slots_start + idx * 32, cat_key, parent_a, parent_b, flags)
    return bytes(buf)


def create_synthetic_save(path: Path) -> Path:
    """Create a valid minimal SQLite `.sav` matching Mewgenics binary schemas."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    c1 = create_template_cat(name="Alpha", cat_class="Fighter", sex=0, current_day=5)
    c1.flags = FLAG_IN_HOUSE
    c1.abilities = [
        "DefaultMove",
        "BasicMelee_Fighter",
        "Uppercut",
        "SideSlash",
        "None",
        "None",
        "Uppercut",
        "SideSlash",
        "None",
        "None",
    ]

    c2 = create_template_cat(name="Beta", cat_class="Mage", sex=1, current_day=5)
    c2.flags = FLAG_IN_HOUSE | FLAG_RETIRED
    c2.birthday = -20

    c3 = create_template_cat(name="Gamma", cat_class="Hunter", sex=0, current_day=5)
    c3.flags = FLAG_DEAD
    c3.deathday = 4
    c3.injury_name = "broken_leg"
    c3.injury_stats = [-2, 0, 0, 0, -2, 0, 0]
    c3.passives[2] = ("PTSD", 1)
    c3.current_hp = 5

    c4 = create_template_cat(name="Delta", cat_class="Thief", sex=1, current_day=5)
    c4.flags = FLAG_DONATED_MASK
    c4.inbreeding = 0.25

    cats_rows = [
        (1, encode_cat_blob(c1)),
        (2, encode_cat_blob(c2)),
        (3, encode_cat_blob(c3)),
        (4, encode_cat_blob(c4)),
    ]

    house_state = HouseState(
        ver=0,
        placements=[
            HouseCatPlacement(cat_key=1, room="Floor1_Large", x=4.0, y=1.0, z=4.0),
            HouseCatPlacement(cat_key=2, room="Floor1_Large", x=6.0, y=1.0, z=4.0),
        ],
    ).serialize()

    house_unlocks = HouseUnlocks(
        ver=1,
        house_name="House2",
        rooms=["Default", "SmallHouse_Attic"],
        available_upgrades=["LargeHouse", "LargeHouse_Floor2Large"],
    ).serialize()

    unlocks = UnlocksState(
        ver=3,
        lists=[
            ["Colorless", "Fighter"],
            [],
            [],
            [],
            [],
            [],
            [],
        ],
    ).serialize()

    sample_item = ItemRecord(ver=5, has_item=1, name="Catnip", sub="", charges=3)
    inv_storage = serialize_inventory([sample_item])
    inv_backpack = serialize_inventory([])
    inv_trash = serialize_inventory([])

    pedigree = build_minimal_pedigree([
        (1, -1, -1, 0),
        (2, -1, -1, 0),
        (3, -1, -1, 0),
        (4, 3, 2, 0),
    ])

    files_rows = [
        ("house_state", house_state),
        ("house_unlocks", house_unlocks),
        ("unlocks", unlocks),
        ("inventory_storage", inv_storage),
        ("inventory_backpack", inv_backpack),
        ("inventory_trash", inv_trash),
        ("pedigree", pedigree),
    ]

    furn_rows = [
        (1, FurnitureRecord(key=1, ver=1, id="poop_1", sub=0, room="Floor1_Large", x=2, y=0, z=2, a=1, b=1).serialize()),
        (2, FurnitureRecord(key=2, ver=1, id="wallmounted_bricks2", sub=2, room="Attic", x=33, y=-10, z=44, a=-1, b=1).serialize()),
    ]

    props_rows = [
        ("adventure_skips", 2),
        ("current_day", 5),
        ("house_food", 20),
        ("house_gold", 100),
        ("on_adventure", 0),
        ("save_file_percent", 12.5),
    ]

    con = sqlite3.connect(path)
    try:
        con.execute("CREATE TABLE cats (key INTEGER PRIMARY KEY, data BLOB)")
        con.execute("CREATE TABLE furniture (key INTEGER PRIMARY KEY, data BLOB)")
        con.execute("CREATE TABLE files (key TEXT PRIMARY KEY, data BLOB)")
        con.execute("CREATE TABLE properties (key TEXT PRIMARY KEY, data ANY)")
        con.execute("CREATE TABLE winning_teams (key INTEGER PRIMARY KEY, data BLOB)")
        con.executemany("INSERT INTO cats(key, data) VALUES(?, ?)", cats_rows)
        con.executemany("INSERT INTO furniture(key, data) VALUES(?, ?)", furn_rows)
        con.executemany("INSERT INTO files(key, data) VALUES(?, ?)", files_rows)
        con.executemany("INSERT INTO properties(key, data) VALUES(?, ?)", props_rows)
        con.commit()
    finally:
        con.close()

    return path
