"""Comprehensive unit and round-trip tests for MewgenicsSaveEditor core."""

from __future__ import annotations

import glob
import json
import os
import random
import shutil
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.synthetic_save import create_synthetic_save  # noqa: E402

from core.cat_codec import (  # noqa: E402
    FLAG_DEAD,
    FLAG_DONATED_MASK,
    FLAG_IN_HOUSE,
    FLAG_RETIRED,
    FULL_HP_SENTINEL,
    CatRecord,
    decode_cat_blob,
    encode_cat_blob,
    export_mewcat,
    import_mewcat,
    parse_cat,
    serialize_cat,
)
from core.files_codec import (  # noqa: E402
    FurnitureRecord,
    HouseState,
    HouseUnlocks,
    UnlocksState,
    parse_inventory,
    parse_pedigree_parents,
    reset_pedigree_parents_inplace,
    serialize_inventory,
)
from core.gpak_catalog import ensure_catalog  # noqa: E402
from core.lz4_block import lz4_compress_block, lz4_decompress_block  # noqa: E402
from core.save_manager import (  # noqa: E402
    SaveConflictError,
    _write_via_sqlite_online_backup,
    apply_and_save,
    apply_cat_archetype,
    apply_quick_preset,
    clone_cat_in_state,
    create_new_cat_in_state,
    get_save_live_status,
    list_backups,
    load_save,
    randomize_cat_skills,
    restore_backup,
)

def _all_real_saves() -> list[Path]:
    env_dir = os.environ.get("MEWGENICS_TEST_SAVE_DIR")
    if not env_dir:
        return []
    base = Path(env_dir)
    if not base.is_dir():
        return []
    saves = list(sorted(base.glob("*.sav")))
    saves.extend(sorted((base / "backups").glob("*.savbackup")))
    return [p for p in saves if p.is_file()]


class TestLz4AndBinaryRoundTrip(unittest.TestCase):
    def test_lz4_edge_cases(self) -> None:
        samples = [
            b"",
            b"a",
            b"abc",
            b"hello world!" * 1,
            b"AAAAAAAAAAAA",
            b"\x00" * 4096,
            b"DefaultMove" * 50 + b"\x01\x02\x03\x04\x05" + b"None" * 80,
            os.urandom(2048),
        ]
        for data in samples:
            comp = lz4_compress_block(data)
            decomp = lz4_decompress_block(comp, len(data))
            self.assertEqual(decomp, data)

    @unittest.skipUnless(_all_real_saves(), "Set MEWGENICS_TEST_SAVE_DIR to run real-save regression tests")
    def test_all_real_cats_lossless_round_trip(self) -> None:
        saves = _all_real_saves()
        self.assertGreater(len(saves), 0)
        cat_count = 0
        for sp in saves:
            con = sqlite3.connect(f"file:{sp}?mode=ro", uri=True)
            try:
                for key, blob in con.execute("SELECT key, data FROM cats").fetchall():
                    (ulen,) = struct.unpack_from("<I", blob, 0)
                    raw = lz4_decompress_block(blob[4:], ulen)
                    cat = parse_cat(raw)
                    re_raw = serialize_cat(cat)
                    self.assertEqual(
                        re_raw,
                        raw,
                        f"Byte-for-byte mismatch in {sp.name} cat #{key} ({cat.name})",
                    )
                    # Also test LZ4 re-compression + decompress
                    re_blob = encode_cat_blob(cat)
                    re_cat = decode_cat_blob(re_blob)
                    self.assertEqual(serialize_cat(re_cat), raw)
                    cat_count += 1

                # Also verify save_file_cat uncompressed layout if present
                sfc = con.execute("SELECT data FROM files WHERE key='save_file_cat'").fetchone()
                if sfc and sfc[0]:
                    sc = parse_cat(sfc[0])
                    self.assertEqual(serialize_cat(sc), sfc[0])
            finally:
                con.close()
        self.assertGreaterEqual(cat_count, 377)

    @unittest.skipUnless(_all_real_saves(), "Set MEWGENICS_TEST_SAVE_DIR to run real-save regression tests")
    def test_all_real_files_and_furniture_lossless_round_trip(self) -> None:
        for sp in _all_real_saves():
            con = sqlite3.connect(f"file:{sp}?mode=ro", uri=True)
            try:
                files = dict(con.execute("SELECT key, data FROM files").fetchall())
                for fk, cls in (
                    ("house_state", HouseState),
                    ("house_unlocks", HouseUnlocks),
                    ("unlocks", UnlocksState),
                ):
                    if fk in files and files[fk]:
                        self.assertEqual(cls.parse(files[fk]).serialize(), files[fk], f"{sp.name} {fk}")

                for inv_key in ("inventory_storage", "inventory_backpack", "inventory_trash"):
                    if inv_key in files and files[inv_key]:
                        parsed = parse_inventory(files[inv_key])
                        self.assertEqual(serialize_inventory(parsed), files[inv_key], f"{sp.name} {inv_key}")

                for fkey, fblob in con.execute("SELECT key, data FROM furniture").fetchall():
                    frec = FurnitureRecord.parse(fkey, fblob)
                    self.assertEqual(frec.serialize(), fblob, f"{sp.name} furniture #{fkey}")
            finally:
                con.close()


class TestSaveMutationsAndPresets(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="mew_test_"))
        self.test_sav = self.tmpdir / "synthetic_test.sav"
        create_synthetic_save(self.test_sav)
        self.orig_bytes = self.test_sav.read_bytes()
        self.catalog = ensure_catalog()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_catalog_official_zh_cn_clean(self) -> None:
        raw_text = (ROOT / "data" / "catalog.json").read_text(encoding="utf-8")
        self.assertNotIn("\u200b", raw_text)
        ab_map = {a["id"]: a for a in self.catalog["abilities"]}
        self.assertEqual(ab_map["Brace"]["name_zh"], "招架")
        self.assertEqual(ab_map["Block"]["name_zh"], "格挡")
        cat_names = self.catalog.get("cat_names", {})
        self.assertGreaterEqual(len(cat_names["zh"]["male"]), 2000)
        self.assertGreaterEqual(len(cat_names["zh"]["female"]), 1500)
        self.assertGreaterEqual(len(cat_names["zh"]["neutral"]), 2000)
        self.assertGreaterEqual(len(cat_names["en"]["neutral"]), 5000)

    def test_quick_presets_and_atomic_save_and_restore(self) -> None:
        state = load_save(self.test_sav)
        self.assertEqual(state["summary"]["total_cats"], 4)

        # Apply every quick preset in sequence
        for preset in (
            "tactical_ready",
            "unretire_revive",
            "unlock_all_tactical",
            "clean_house_buff",
            "perfect_squad_stats",
            "zero_grind_supply",
        ):
            state, report = apply_quick_preset(state, preset, catalog=self.catalog)
            self.assertTrue(report["changes"], f"Empty changes for {preset}")

        # Verify effects in memory
        self.assertEqual(state["summary"]["retired"], 0)
        self.assertEqual(state["summary"]["dead"], 0)
        self.assertEqual(state["summary"]["donated"], 0)
        self.assertEqual(state["summary"]["injured"], 0)
        self.assertEqual(state["summary"]["disordered"], 0)
        self.assertEqual(state["summary"]["poop_count"], 0)
        self.assertEqual(len(state["unlocks"]["lists"][0]), 14)
        self.assertEqual(len(state["house_unlocks"]["rooms"]), 7)
        self.assertEqual(state["properties"]["house_gold"]["value"], 9999)
        self.assertEqual(state["properties"]["house_food"]["value"], 999)

        # Apply archetype, create cat, clone cat, edit mutations & .mewcat roundtrip
        state, created = create_new_cat_in_state(
            state, name="战棋测试猫", archetype_id="Mage", catalog=self.catalog
        )
        state, cloned = clone_cat_in_state(state, created["key"], new_name="战棋复制猫")
        self.assertEqual(state["summary"]["total_cats"], 6)
        self.assertNotEqual(created["key"], cloned["key"])

        # Test .mewcat export & import
        mew_bytes = export_mewcat(CatRecord.from_dict(created))
        imported = import_mewcat(mew_bytes)
        self.assertEqual(imported.name, "战棋测试猫")
        self.assertEqual(imported.cat_class, "Mage")

        # Write to temp save and verify SQLite integrity + re-load
        write_res = apply_and_save(self.test_sav, state)
        self.assertIsNotNone(write_res["backup_path"])

        con = sqlite3.connect(f"file:{self.test_sav}?mode=ro", uri=True)
        try:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        finally:
            con.close()

        reloaded = load_save(self.test_sav)
        self.assertEqual(reloaded["summary"]["total_cats"], 6)
        self.assertEqual(reloaded["summary"]["retired"], 0)
        self.assertEqual(reloaded["summary"]["poop_count"], 0)
        self.assertEqual(reloaded["properties"]["house_gold"]["value"], 9999)
        reloaded_mage = next(c for c in reloaded["cats"] if c["key"] == created["key"])
        self.assertEqual(reloaded_mage["cat_class"], "Mage")
        self.assertIn("ChainLightning2", reloaded_mage["abilities"])

        # Verify backup listing & byte-exact restore
        baks = list_backups(self.test_sav)
        self.assertEqual(len(baks), 1)
        restore_backup(self.test_sav, baks[0]["path"])
        self.assertEqual(self.test_sav.read_bytes(), self.orig_bytes)

    def test_pedigree_inplace_reset(self) -> None:
        con = sqlite3.connect(f"file:{self.test_sav}?mode=ro", uri=True)
        ped = con.execute("SELECT data FROM files WHERE key='pedigree'").fetchone()[0]
        con.close()
        parents_before, max_k = parse_pedigree_parents(ped)
        self.assertEqual(parents_before[4][:2], (3, 2))
        self.assertGreaterEqual(max_k, 4)

        ped2 = reset_pedigree_parents_inplace(ped, {4})
        self.assertEqual(len(ped2), len(ped))
        parents_after, _ = parse_pedigree_parents(ped2)
        self.assertEqual(parents_after[4][:2], (-1, -1))
        self.assertEqual(parents_after[1][:2], parents_before[1][:2])

    def test_all_7_archetypes_valid_against_catalog(self) -> None:
        ab_ids = {a["id"] for a in self.catalog["abilities"]}
        pa_ids = {p["id"] for p in self.catalog["passives"]}
        for cls_def in self.catalog["classes"]:
            self.assertIn(cls_def["basic"], ab_ids, f"Missing class basic {cls_def['basic']}")
        state = load_save(self.test_sav)
        sample_cat = state["cats"][0]
        for arch in ("Fighter", "Hunter", "Mage", "Medic", "Tank", "Thief", "Necromancer"):
            built = apply_cat_archetype(sample_cat, arch, catalog=self.catalog)
            for ab in built["abilities"]:
                self.assertTrue(ab == "None" or ab in ab_ids, f"{arch} bad ability {ab}")
            for pa in built["passives"]:
                self.assertTrue(pa["name"] == "None" or pa["name"] in pa_ids, f"{arch} bad passive {pa['name']}")

    def test_vanilla_rollable_pools_and_randomization(self) -> None:
        pools = self.catalog["rollable_pools"]
        self.assertEqual(len(pools), 14)
        self.assertEqual(len(pools["Fighter"]["abilities"]), 50)
        self.assertEqual(len(pools["Fighter"]["passives"]), 25)
        self.assertEqual(len(pools["Colorless"]["abilities"]), 108)
        self.assertEqual(len(pools["Colorless"]["passives"]), 64)

        banned = {"BowlDash", "Indigestion_Fart", "HolyBlood", "HolyStep", "LoveTap", "ControlPlantsPartTwo"}
        all_ab_pool: set[str] = set()
        all_pa_pool: set[str] = set()
        for p in pools.values():
            self.assertFalse(set(p["abilities"]) & banned)
            all_ab_pool.update(p["abilities"])
            all_pa_pool.update(p["passives"])

        state = load_save(self.test_sav)
        base_cat = dict(state["cats"][0])
        rng = random.Random(42)

        for cls_name in ("Fighter", "Colorless", "Jester", "Mage"):
            c = dict(base_cat)
            c["cat_class"] = cls_name
            cls_ab = all_ab_pool if cls_name == "Jester" else set(pools[cls_name]["abilities"])
            cls_pa = all_pa_pool if cls_name == "Jester" else set(pools[cls_name]["passives"])

            for _ in range(30):
                # Base-only mode
                r1 = randomize_cat_skills(c, mode="class", allow_upgraded=False, scope="all", catalog=self.catalog, rng=rng)
                acts1 = r1["abilities"][2:6]
                self.assertEqual(len(set(acts1)), 4)
                for a in acts1:
                    self.assertIn(a, cls_ab)
                pas1 = [x["name"] for x in r1["passives"][:2]]
                self.assertEqual(len(set(pas1)), 2)
                for p in pas1:
                    self.assertIn(p, cls_pa)

                # Upgraded-allowed mode + all_vanilla
                r2 = randomize_cat_skills(c, mode="all_vanilla", allow_upgraded=True, scope="active_all", catalog=self.catalog, rng=rng)
                for i in range(4):
                    a2 = r2["abilities"][2 + i]
                    base_a = a2[:-1] if a2.endswith("2") and a2[:-1] in all_ab_pool else a2
                    self.assertIn(base_a, all_ab_pool)
                    self.assertEqual(r2["abilities"][6 + i], base_a)

                # Single slot reroll must avoid duplicates
                r3 = randomize_cat_skills(r1, mode="class", allow_upgraded=False, scope="slot_active", slot_index=3, catalog=self.catalog, rng=rng)
                self.assertEqual(len(set(r3["abilities"][2:6])), 4)

    def test_live_status_conflict_guard_and_sqlite_backup_fallback(self) -> None:
        st = get_save_live_status(self.test_sav)
        self.assertTrue(st["exists"])
        self.assertIsInstance(st["mtime_ns"], str)
        self.assertGreater(int(st["mtime_ns"]), 0)
        self.assertFalse(st["has_wal"])
        self.assertFalse(st["has_journal"])
        self.assertIsInstance(st["game_running"], bool)
        self.assertFalse(st["file_locked"])

        state = load_save(self.test_sav)
        self.assertIsInstance(state["file_mtime_ns"], str)
        self.assertEqual(state["file_mtime_ns"], st["mtime_ns"])

        # Conflict guard blocks stale writes unless force_overwrite=True
        stale_ns = str(int(state["file_mtime_ns"]) - 1_000_000_000)
        with self.assertRaises(SaveConflictError):
            apply_and_save(self.test_sav, state, expected_mtime_ns=stale_ns, force_overwrite=False)

        res = apply_and_save(self.test_sav, state, expected_mtime_ns=stale_ns, force_overwrite=True)
        self.assertEqual(res["write_mode"], "atomic_replace")
        self.assertIsInstance(res["file_mtime_ns"], str)
        self.assertGreater(int(res["file_mtime_ns"]), 0)

        # Ensure exact 64-bit nanosecond mtime precision (19 digits, > 2^53) survives str vs JS float truncation
        big_ns = "1797000000123456789"
        self.assertNotEqual(str(int(float(big_ns))), big_ns)
        self.assertEqual(str(big_ns), big_ns)

        # Verify SQLite online backup fallback path directly
        src_sav = self.tmpdir / "src_mod.sav"
        shutil.copy2(self.test_sav, src_sav)
        state2 = load_save(src_sav)
        state2["properties"]["house_gold"] = {"type": "int", "value": 4321}
        apply_and_save(src_sav, state2, create_bak=False)

        _write_via_sqlite_online_backup(src_sav, self.test_sav)
        reloaded = load_save(self.test_sav)
        self.assertEqual(reloaded["properties"]["house_gold"]["value"], 4321)

    def test_house_unlocks_available_upgrades_lossless_round_trip(self) -> None:
        raw_hu = HouseUnlocks(
            ver=1,
            house_name="House2",
            rooms=["Default", "SmallHouse_Attic"],
            available_upgrades=["LargeHouse", "LargeHouse_Floor2Large"],
        ).serialize()
        self.assertEqual(HouseUnlocks.parse(raw_hu).serialize(), raw_hu)

        con = sqlite3.connect(f"file:{self.test_sav}?mode=ro", uri=True)
        try:
            orig_blob = con.execute("SELECT data FROM files WHERE key='house_unlocks'").fetchone()[0]
        finally:
            con.close()

        state = load_save(self.test_sav)
        self.assertEqual(state["house_unlocks"]["available_upgrades"], ["LargeHouse", "LargeHouse_Floor2Large"])
        apply_and_save(self.test_sav, state, create_bak=False)

        con2 = sqlite3.connect(f"file:{self.test_sav}?mode=ro", uri=True)
        try:
            saved_blob = con2.execute("SELECT data FROM files WHERE key='house_unlocks'").fetchone()[0]
        finally:
            con2.close()
        self.assertEqual(saved_blob, orig_blob)

        unlocked, _ = apply_quick_preset(state, "unlock_all_tactical", catalog=self.catalog)
        self.assertEqual(unlocked["house_unlocks"]["available_upgrades"], [])

    def test_furniture_record_nonzero_sub_round_trip(self) -> None:
        raw_bricks = bytes.fromhex(
            "01000000130000000000000077616c6c6d6f756e7465645f627269636b7332"
            "02000000000000000500000000000000417474696321000000f6ffffff2c000000ffffffff01000000"
        )
        frec = FurnitureRecord.parse(76, raw_bricks)
        self.assertEqual(frec.id, "wallmounted_bricks2")
        self.assertEqual(frec.sub, 2)
        self.assertEqual(frec.room, "Attic")
        self.assertEqual((frec.x, frec.y, frec.z, frec.a, frec.b), (33, -10, 44, -1, 1))
        self.assertEqual(frec.serialize(), raw_bricks)
        frec_roundtrip = FurnitureRecord.from_dict(frec.to_dict())
        self.assertEqual(frec_roundtrip.serialize(), raw_bricks)


if __name__ == "__main__":
    unittest.main()
