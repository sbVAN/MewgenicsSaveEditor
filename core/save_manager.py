"""Save file discovery, loading, atomic verified writing, backups, and tactical presets."""

from __future__ import annotations

import base64
import copy
import ctypes
import datetime as dt
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from .cat_codec import (
    FLAG_DEAD,
    FLAG_DONATED_MASK,
    FLAG_IN_HOUSE,
    FLAG_ON_ADVENTURE,
    FLAG_RETIRED,
    FULL_HP_SENTINEL,
    CatRecord,
    ItemRecord,
    create_template_cat,
    decode_cat_blob,
    encode_cat_blob,
    parse_cat,
    serialize_cat,
)
from .files_codec import (
    FurnitureRecord,
    HouseCatPlacement,
    HouseState,
    HouseUnlocks,
    UnlocksState,
    parse_inventory,
    parse_pedigree_parents,
    reset_pedigree_parents_inplace,
    serialize_inventory,
    summarize_npc_progress,
)
from .gpak_catalog import AREA_FLAGS, CLASS_DEFINITIONS, HOUSE_UPGRADES, TINK_INFO_FLAGS, ensure_catalog

ARCHETYPE_BUILDS: dict[str, dict[str, Any]] = {
    "Fighter": {
        "label_zh": "狂战冲锋战士",
        "desc_zh": "高力量高机动近战输出，跳斩突进+上勾拳+暴走连击",
        "cat_class": "Fighter",
        "base_stats": [7, 6, 7, 5, 7, 5, 6],
        "abilities": [
            "DefaultMove",
            "BasicMelee_Fighter",
            "PrepareToJump",
            "Uppercut2",
            "SideSlash2",
            "Berserk",
            "PrepareToJump",
            "None",
            "None",
            "None",
        ],
        "passives": [("DualWield", 2), ("Avenger", 2), ("None", 1), ("None", 1)],
    },
    "Hunter": {
        "label_zh": "远程暴击猎手",
        "desc_zh": "远程高敏捷点杀，连珠箭雨+陷阱控场+死亡之眼",
        "cat_class": "Hunter",
        "base_stats": [5, 7, 6, 6, 6, 6, 7],
        "abilities": [
            "DefaultMove",
            "BasicRanged_Hunter",
            "ArrowFlurry2",
            "BearTrap2",
            "BounceShot2",
            "BrambleShot2",
            "ArrowFlurry",
            "None",
            "None",
            "None",
        ],
        "passives": [("HawkEye", 2), ("GravityFalls", 2), ("None", 1), ("None", 1)],
    },
    "Mage": {
        "label_zh": "奥术群伤法师",
        "desc_zh": "高智力高回蓝，连锁闪电+暴风雪清场+传送保命",
        "cat_class": "Mage",
        "base_stats": [5, 6, 6, 7, 6, 7, 6],
        "abilities": [
            "DefaultMove",
            "BasicMagicMissile",
            "ChainLightning2",
            "Blizzard2",
            "Bolt2",
            "ChaosTeleport2",
            "Bolt",
            "None",
            "None",
            "None",
        ],
        "passives": [("ElementalAttunement", 2), ("EnergyStorm", 2), ("None", 1), ("None", 1)],
    },
    "Medic": {
        "label_zh": "圣光奶爸牧师",
        "desc_zh": "稳定治疗与复活拉线，兼顾团队祝福与净化",
        "cat_class": "Medic",
        "base_stats": [5, 6, 7, 7, 6, 7, 6],
        "abilities": [
            "DefaultMove",
            "BasicMedicMelee",
            "HealBolt2",
            "RangedHeal2",
            "Emergency2",
            "BornAgain",
            "HealBolt",
            "None",
            "None",
            "None",
        ],
        "passives": [("Blessed", 2), ("AngelicInspiration", 2), ("None", 1), ("None", 1)],
    },
    "Tank": {
        "label_zh": "不动如山重坦",
        "desc_zh": "高体质高护盾前排，地震击退+大肚皮护卫+硬头反伤",
        "cat_class": "Tank",
        "base_stats": [6, 5, 7, 5, 5, 6, 6],
        "abilities": [
            "DefaultMove",
            "BasicTankMelee",
            "Brace2",
            "BellyFlop2",
            "Fissure2",
            "BodyGuard",
            "Brace",
            "None",
            "None",
            "None",
        ],
        "passives": [("HardHead", 2), ("Bouncer", 2), ("None", 1), ("None", 1)],
    },
    "Thief": {
        "label_zh": "背刺瞬杀盗贼",
        "desc_zh": "满速高幸运先手爆发，暗杀+后空翻+必爆背刺",
        "cat_class": "Thief",
        "base_stats": [6, 7, 5, 6, 7, 6, 7],
        "abilities": [
            "DefaultMove",
            "BasicStraightShot_Thief",
            "Assassinate2",
            "Backflip2",
            "Blur2",
            "BoostBackstab",
            "Backflip",
            "None",
            "None",
            "None",
        ],
        "passives": [("Backstabber", 2), ("AlphaStrike", 2), ("None", 1), ("None", 1)],
    },
    "Necromancer": {
        "label_zh": "亡灵军团死灵",
        "desc_zh": "吸血控尸召唤，血雨+水蛭球+尸体利用滚雪球",
        "cat_class": "Necromancer",
        "base_stats": [4, 6, 7, 7, 6, 6, 6],
        "abilities": [
            "DefaultMove",
            "BasicNecroRanged",
            "AbsorbSoul",
            "BloodRain2",
            "ClewOfLeeches2",
            "AnimateDead",
            "AbsorbSoul",
            "None",
            "None",
            "None",
        ],
        "passives": [("CorpseConnoisseur", 2), ("DarkPriest", 2), ("None", 1), ("None", 1)],
    },
}

TACTICAL_SUPPLY_ITEMS = [
    ("CatnipBig", 2, 12),
    ("Chicken", 3, 15),
    ("FoodBig", 2, 24),
    ("RoidRage", 2, 5),
    ("SpeedBall", 2, 5),
]

IDOL_FURNITURE_IDS = [
    "special_comfortidol",
    "special_appealidol",
    "special_healthidol",
    "special_evolutionidol",
    "special_stimulationidol",
    "special_foodbox",
]


def _encode_prop_value(v: Any) -> dict[str, Any]:
    if isinstance(v, bytes):
        return {"type": "bytes", "value": base64.b64encode(v).decode("ascii")}
    if isinstance(v, bool):
        return {"type": "int", "value": int(v)}
    if isinstance(v, int):
        return {"type": "int", "value": v}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    return {"type": "str", "value": "" if v is None else str(v)}


def _decode_prop_value(entry: Any) -> Any:
    if isinstance(entry, dict) and "type" in entry and "value" in entry:
        t = entry["type"]
        val = entry["value"]
        if t == "bytes":
            return base64.b64decode(val)
        if t == "int":
            return int(val)
        if t == "float":
            return float(val)
        return str(val)
    return entry


def _probe_save_metadata(path: Path, source_label: str) -> dict[str, Any]:
    stat = path.stat()
    meta: dict[str, Any] = {
        "path": str(path),
        "name": path.name,
        "steam_id": path.parent.parent.name if path.parent.name == "saves" else path.parent.name,
        "source": source_label,
        "size": stat.st_size,
        "mtime": dt.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "mtime_ts": stat.st_mtime,
        "current_day": None,
        "house_gold": None,
        "house_food": None,
        "cat_count": 0,
        "on_adventure": False,
    }
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            meta["cat_count"] = con.execute("SELECT COUNT(*) FROM cats").fetchone()[0]
            props = dict(con.execute("SELECT key, data FROM properties").fetchall())
            meta["current_day"] = props.get("current_day")
            meta["house_gold"] = props.get("house_gold")
            meta["house_food"] = props.get("house_food")
            meta["on_adventure"] = bool(props.get("on_adventure", 0))
        finally:
            con.close()
    except sqlite3.Error as exc:
        meta["error"] = str(exc)
    return meta


def discover_saves(extra_roots: list[Path] | None = None) -> list[dict[str, Any]]:
    """Auto-discover Steam AppData saves and optional custom save directories."""
    candidates: list[tuple[Path, str]] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append((Path(appdata) / "Glaiel Games" / "Mewgenics", "Steam 正式存档"))
        candidates.append((Path(appdata) / "Mewgenics", "Steam 存档"))
    env_extra = os.environ.get("MEWGENICS_EXTRA_SAVE_DIR")
    if env_extra:
        candidates.append((Path(env_extra), "自定义存档目录"))
    if extra_roots:
        for r in extra_roots:
            candidates.append((r, "自定义目录"))

    seen_paths: set[str] = set()
    found: list[dict[str, Any]] = []
    for root, label in candidates:
        try:
            if not root.is_dir():
                continue
            sav_iter = sorted(root.rglob("*.sav"))
        except OSError:
            continue
        for sav in sav_iter:
            try:
                # Skip editor temporary files or backup folders
                if "editor_backups" in sav.parts or ".tmp_" in sav.name:
                    continue
                resolved = str(sav.resolve())
                if resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                found.append(_probe_save_metadata(sav, label))
            except OSError:
                continue

    # Prefer Steam saves first, then newest mtime
    found.sort(key=lambda x: (0 if "Steam" in x["source"] else 1, -x["mtime_ts"]))
    return found


def load_save(path: Path | str) -> dict[str, Any]:
    """Load an entire `.sav` / `.savbackup` SQLite file into structured JSON-ready dict."""
    save_path = Path(path)
    if not save_path.is_file():
        raise FileNotFoundError(f"存档文件不存在: {save_path}")

    con = sqlite3.connect(f"file:{save_path}?mode=ro", uri=True)
    try:
        props_raw = dict(con.execute("SELECT key, data FROM properties").fetchall())
        current_day = int(props_raw.get("current_day", 0) or 0)

        files_raw = dict(con.execute("SELECT key, data FROM files").fetchall())
        house_state = (
            HouseState.parse(files_raw["house_state"])
            if "house_state" in files_raw and files_raw["house_state"]
            else HouseState(ver=0, placements=[])
        )
        house_map = {p.cat_key: p for p in house_state.placements}

        house_unlocks = (
            HouseUnlocks.parse(files_raw["house_unlocks"])
            if "house_unlocks" in files_raw and files_raw["house_unlocks"]
            else HouseUnlocks(ver=1, house_name="House1", rooms=["Default"], available_upgrades=[])
        )

        unlocks = (
            UnlocksState.parse(files_raw["unlocks"])
            if "unlocks" in files_raw and files_raw["unlocks"]
            else UnlocksState(ver=3, lists=[[] for _ in range(7)])
        )

        pedigree_parents, ped_max_key = parse_pedigree_parents(files_raw.get("pedigree", b""))

        cats_list: list[dict[str, Any]] = []
        max_cat_key = 0
        for key, blob in con.execute("SELECT key, data FROM cats ORDER BY key").fetchall():
            max_cat_key = max(max_cat_key, int(key))
            rec = decode_cat_blob(blob)
            placement = house_map.get(key)
            par_tuple = pedigree_parents.get(key)
            parents = (par_tuple[0], par_tuple[1]) if par_tuple else (-1, -1)
            cats_list.append(
                rec.to_dict(
                    db_key=int(key),
                    room=placement.room if placement else None,
                    parents=parents,
                    current_day=current_day,
                )
            )

        furniture_list = [
            FurnitureRecord.parse(int(k), d).to_dict()
            for k, d in con.execute("SELECT key, data FROM furniture ORDER BY key").fetchall()
        ]

        inv_storage = [
            it.to_dict()
            for it in parse_inventory(files_raw.get("inventory_storage", b""))
            if it.has_item
        ]
        inv_backpack = [
            it.to_dict()
            for it in parse_inventory(files_raw.get("inventory_backpack", b""))
            if it.has_item
        ]
        inv_trash = [
            it.to_dict()
            for it in parse_inventory(files_raw.get("inventory_trash", b""))
            if it.has_item
        ]

        npc_summary = summarize_npc_progress(files_raw.get("npc_progress", b""))

        save_file_cat_dict = None
        if "save_file_cat" in files_raw and files_raw["save_file_cat"]:
            try:
                save_file_cat_dict = parse_cat(files_raw["save_file_cat"]).to_dict(current_day=current_day)
            except Exception:
                save_file_cat_dict = None

        wt_count = con.execute("SELECT COUNT(*) FROM winning_teams").fetchone()[0]
    finally:
        con.close()

    save_stat = save_path.stat()
    props_encoded = {k: _encode_prop_value(v) for k, v in sorted(props_raw.items())}
    summary = compute_save_summary(cats_list, furniture_list, inv_storage, props_raw)

    return {
        "path": str(save_path),
        "name": save_path.name,
        "file_mtime_ns": str(save_stat.st_mtime_ns),
        "file_mtime": dt.datetime.fromtimestamp(save_stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "file_size": save_stat.st_size,
        "summary": summary,
        "max_used_key": max(max_cat_key, ped_max_key),
        "cats": cats_list,
        "deleted_cat_keys": [],
        "pedigree_reset_keys": [],
        "house_state": {
            "ver": house_state.ver,
            "placements": [p.to_dict() for p in house_state.placements],
            **({"trailing_b64": base64.b64encode(house_state.trailing).decode("ascii")} if house_state.trailing else {}),
        },
        "house_unlocks": {
            "ver": house_unlocks.ver,
            "house_name": house_unlocks.house_name,
            "rooms": house_unlocks.rooms,
            "available_upgrades": house_unlocks.available_upgrades,
            **({"trailing_b64": base64.b64encode(house_unlocks.trailing).decode("ascii")} if house_unlocks.trailing else {}),
        },
        "unlocks": {
            "ver": unlocks.ver,
            "lists": unlocks.lists,
        },
        "inventory": {
            "storage": inv_storage,
            "backpack": inv_backpack,
            "trash": inv_trash,
        },
        "furniture": furniture_list,
        "deleted_furniture_keys": [],
        "properties": props_encoded,
        "npc_summary": npc_summary,
        "save_file_cat": save_file_cat_dict,
        "winning_teams_count": wt_count,
    }


def compute_save_summary(
    cats: list[dict[str, Any]],
    furniture: list[dict[str, Any]],
    storage: list[dict[str, Any]],
    props_raw: dict[str, Any],
) -> dict[str, Any]:
    return {
        "total_cats": len(cats),
        "in_house": sum(1 for c in cats if c.get("in_house") and not c.get("dead") and not c.get("retired")),
        "retired": sum(1 for c in cats if c.get("retired")),
        "dead": sum(1 for c in cats if c.get("dead")),
        "donated": sum(1 for c in cats if c.get("donated")),
        "injured": sum(1 for c in cats if c.get("has_injury")),
        "disordered": sum(1 for c in cats if c.get("has_disorder")),
        "furniture_count": len(furniture),
        "poop_count": sum(1 for f in furniture if f.get("id") == "poop"),
        "storage_count": len(storage),
        "on_adventure": bool(props_raw.get("on_adventure", 0)),
        "savescum_count": int(props_raw.get("savescumlocation", 0) or 0),
        "current_day": int(props_raw.get("current_day", 0) or 0),
        "house_gold": int(props_raw.get("house_gold", 0) or 0),
        "house_food": int(props_raw.get("house_food", 0) or 0),
    }


def backup_dir_for(save_path: Path) -> Path:
    return save_path.parent / "editor_backups"


def create_backup(save_path: Path, tag: str = "auto") -> Path:
    bdir = backup_dir_for(save_path)
    bdir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
    bpath = bdir / f"{save_path.stem}_{ts}_{tag}.sav.bak"
    shutil.copy2(save_path, bpath)
    return bpath


def list_backups(save_path: Path | str) -> list[dict[str, Any]]:
    sp = Path(save_path)
    bdir = backup_dir_for(sp)
    if not bdir.is_dir():
        return []
    items = []
    for p in sorted(bdir.glob(f"{sp.stem}_*.sav.bak"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        items.append(
            {
                "path": str(p),
                "name": p.name,
                "size": st.st_size,
                "mtime": dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return items


class SaveConflictError(RuntimeError):
    """Raised when the `.sav` file on disk changed externally after loading."""

    def __init__(self, message: str, expected_mtime_ns: str | int, current_mtime_ns: str | int) -> None:
        super().__init__(message)
        self.expected_mtime_ns = str(expected_mtime_ns)
        self.current_mtime_ns = str(current_mtime_ns)


def is_game_running(process_names: tuple[str, ...] = ("mewgenics.exe",)) -> bool:
    """Return True if Mewgenics is currently running on Windows (no subprocess)."""
    if sys.platform != "win32":
        return False
    targets = {p.lower() for p in process_names}
    try:
        class _PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_uint32),
                ("cntUsage", ctypes.c_uint32),
                ("th32ProcessID", ctypes.c_uint32),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", ctypes.c_uint32),
                ("cntThreads", ctypes.c_uint32),
                ("th32ParentProcessID", ctypes.c_uint32),
                ("pcPriClassBase", ctypes.c_int32),
                ("dwFlags", ctypes.c_uint32),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]
        kernel32.Process32FirstW.restype = ctypes.c_int
        kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]
        kernel32.Process32NextW.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int

        invalid = ctypes.c_void_p(-1).value
        snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
        if not snap or snap == invalid:
            return False
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                if entry.szExeFile and entry.szExeFile.lower() in targets:
                    return True
                ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
            return False
        finally:
            kernel32.CloseHandle(snap)
    except Exception:
        return False


def is_file_locked(path: Path) -> bool:
    """Return True if another process holds a conflicting lock on `path` on Windows."""
    if sys.platform != "win32" or not path.is_file():
        return False
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        kernel32.CreateFileW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int

        invalid = ctypes.c_void_p(-1).value
        handle = kernel32.CreateFileW(str(path), 0xC0000000, 0, None, 3, 0x80, None)
        if handle and handle != invalid:
            kernel32.CloseHandle(handle)
            return False
        err = ctypes.get_last_error()
        return err in (32, 33)
    except Exception:
        return False


def get_save_live_status(path: Path | str) -> dict[str, Any]:
    """Inspect save file mtime, game process status, and SQLite lock/journal state."""
    p = Path(path)
    exists = p.is_file()
    wal = p.parent / f"{p.name}-wal"
    journal = p.parent / f"{p.name}-journal"
    has_wal = wal.is_file() and wal.stat().st_size > 0
    has_journal = journal.is_file() and journal.stat().st_size > 0

    mtime_ns = 0
    mtime_str = ""
    size = 0
    if exists:
        st = p.stat()
        mtime_ns = st.st_mtime_ns
        mtime_str = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        size = st.st_size

    return {
        "exists": exists,
        "path": str(p),
        "mtime_ns": str(mtime_ns) if exists else "",
        "mtime": mtime_str,
        "size": size,
        "game_running": is_game_running(),
        "file_locked": is_file_locked(p) if exists else False,
        "has_wal": has_wal,
        "has_journal": has_journal,
    }


def _write_via_sqlite_online_backup(src_tmp: Path, dst_save: Path) -> None:
    """Fallback write via SQLite online backup API when destination file handle is shared-open."""
    src_con = sqlite3.connect(f"file:{src_tmp}?mode=ro", uri=True)
    dst_con = sqlite3.connect(dst_save, timeout=3.0)
    try:
        src_con.backup(dst_con)
        integrity = dst_con.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite 在线备份校验失败: {integrity}")
    finally:
        src_con.close()
        dst_con.close()


def _replace_or_backup_commit(tmp_path: Path, target_path: Path) -> str:
    """Replace `target_path` atomically, retrying on transient locks and falling back to SQLite online backup."""
    last_perm: PermissionError | None = None
    for delay in (0.0, 0.15, 0.3, 0.5):
        if delay:
            time.sleep(delay)
        try:
            os.replace(tmp_path, target_path)
            return "atomic_replace"
        except PermissionError as exc:
            last_perm = exc
    try:
        _write_via_sqlite_online_backup(tmp_path, target_path)
        tmp_path.unlink(missing_ok=True)
        return "sqlite_online_backup"
    except sqlite3.OperationalError as exc:
        raise RuntimeError(
            "存档文件正被游戏锁定写入中，请先在游戏内退回【标题主菜单】（或关闭游戏）后再点保存。"
        ) from exc
    except Exception as exc:
        if last_perm is not None:
            raise RuntimeError(
                "存档文件正被游戏锁定写入中，请先在游戏内退回【标题主菜单】（或关闭游戏）后再点保存。"
            ) from last_perm
        raise


def restore_backup(save_path: Path | str, backup_path: Path | str) -> dict[str, Any]:
    sp = Path(save_path)
    bp = Path(backup_path)
    if not bp.is_file():
        raise FileNotFoundError(f"备份文件不存在: {bp}")
    # Verify backup SQLite integrity before restoring
    con = sqlite3.connect(f"file:{bp}?mode=ro", uri=True)
    try:
        res = con.execute("PRAGMA integrity_check").fetchone()[0]
        if res != "ok":
            raise ValueError(f"备份文件校验失败: {res}")
    finally:
        con.close()
    pre_restore = create_backup(sp, tag="before_restore") if sp.is_file() else None
    tmp_path = sp.parent / f".tmp_restore_{uuid.uuid4().hex}.sav"
    shutil.copy2(bp, tmp_path)
    try:
        write_mode = _replace_or_backup_commit(tmp_path, sp)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return {
        "restored_from": str(bp),
        "safety_backup": str(pre_restore) if pre_restore else None,
        "write_mode": write_mode,
        "file_mtime_ns": str(sp.stat().st_mtime_ns),
    }


def apply_and_save(
    path: Path | str,
    state: dict[str, Any],
    create_bak: bool = True,
    expected_mtime_ns: int | str | None = None,
    force_overwrite: bool = False,
) -> dict[str, Any]:
    """Apply full structured `state` back to `.sav` atomically with conflict check, pre-backup, and read-back verification."""
    save_path = Path(path)
    if not save_path.is_file():
        raise FileNotFoundError(f"目标存档不存在: {save_path}")

    exp_str = str(expected_mtime_ns).strip() if expected_mtime_ns not in (None, "") else None
    if exp_str is not None and not force_overwrite:
        cur_ns = str(save_path.stat().st_mtime_ns)
        if cur_ns != exp_str:
            raise SaveConflictError(
                "磁盘上的存档在你打开后已被游戏更新，请先点击「热重载」读取最新存档，或勾选强制覆盖。",
                expected_mtime_ns=exp_str,
                current_mtime_ns=cur_ns,
            )

    backup_path = create_backup(save_path, tag="auto") if create_bak else None
    tmp_path = save_path.parent / f".tmp_save_{os.getpid()}_{uuid.uuid4().hex[:8]}.sav"
    shutil.copy2(save_path, tmp_path)

    try:
        con = sqlite3.connect(tmp_path)
        try:
            # 1. Cats
            prev_cats: dict[int, CatRecord] = {}
            for k, blob in con.execute("SELECT key, data FROM cats").fetchall():
                prev_cats[int(k)] = decode_cat_blob(blob)

            for dk in state.get("deleted_cat_keys", []):
                con.execute("DELETE FROM cats WHERE key=?", (int(dk),))

            written_cat_keys: list[int] = []
            for c_dict in state.get("cats", []):
                ck = int(c_dict["key"])
                rec = CatRecord.from_dict(c_dict, prev=prev_cats.get(ck))
                blob = encode_cat_blob(rec)
                con.execute(
                    "INSERT INTO cats(key, data) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                    (ck, blob),
                )
                written_cat_keys.append(ck)

            # 2. House state
            if "house_state" in state:
                hs_obj = state["house_state"]
                placements = [HouseCatPlacement.from_dict(p) for p in hs_obj.get("placements", [])]
                hs_trailing = base64.b64decode(hs_obj["trailing_b64"]) if hs_obj.get("trailing_b64") else b""
                hs_bytes = HouseState(
                    ver=int(hs_obj.get("ver", 0)),
                    placements=placements,
                    trailing=hs_trailing,
                ).serialize()
                con.execute(
                    "INSERT INTO files(key, data) VALUES('house_state', ?) "
                    "ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                    (hs_bytes,),
                )

            # 3. House unlocks
            if "house_unlocks" in state:
                hu_obj = state["house_unlocks"]
                hu_trailing = base64.b64decode(hu_obj["trailing_b64"]) if hu_obj.get("trailing_b64") else b""
                hu_bytes = HouseUnlocks(
                    ver=int(hu_obj.get("ver", 1)),
                    house_name=str(hu_obj.get("house_name", "House1")),
                    rooms=[str(r) for r in hu_obj.get("rooms", ["Default"])],
                    available_upgrades=[str(u) for u in hu_obj.get("available_upgrades", [])],
                    trailing=hu_trailing,
                ).serialize()
                con.execute(
                    "INSERT INTO files(key, data) VALUES('house_unlocks', ?) "
                    "ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                    (hu_bytes,),
                )

            # 4. Unlocks
            if "unlocks" in state:
                ul_obj = state["unlocks"]
                ul_bytes = UnlocksState(
                    ver=int(ul_obj.get("ver", 3)),
                    lists=[[str(x) for x in lst] for lst in ul_obj.get("lists", [[] for _ in range(7)])],
                ).serialize()
                con.execute(
                    "INSERT INTO files(key, data) VALUES('unlocks', ?) "
                    "ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                    (ul_bytes,),
                )

            # 5. Inventory
            if "inventory" in state:
                inv = state["inventory"]
                for inv_key, file_key in (
                    ("storage", "inventory_storage"),
                    ("backpack", "inventory_backpack"),
                    ("trash", "inventory_trash"),
                ):
                    if inv_key in inv:
                        recs = [ItemRecord.from_dict(x) for x in inv[inv_key] if x]
                        con.execute(
                            "INSERT INTO files(key, data) VALUES(?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                            (file_key, serialize_inventory(recs)),
                        )

            # 6. Pedigree in-place parent reset
            ped_reset_keys = {int(k) for k in state.get("pedigree_reset_keys", [])}
            if ped_reset_keys:
                row = con.execute("SELECT data FROM files WHERE key='pedigree'").fetchone()
                if row and row[0]:
                    new_ped = reset_pedigree_parents_inplace(row[0], ped_reset_keys)
                    con.execute("UPDATE files SET data=? WHERE key='pedigree'", (new_ped,))

            # 7. Furniture
            for dfk in state.get("deleted_furniture_keys", []):
                con.execute("DELETE FROM furniture WHERE key=?", (int(dfk),))
            for f_dict in state.get("furniture", []):
                f_rec = FurnitureRecord.from_dict(f_dict)
                con.execute(
                    "INSERT INTO furniture(key, data) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                    (f_rec.key, f_rec.serialize()),
                )

            # 8. Properties
            if "properties" in state:
                existing_keys = {r[0] for r in con.execute("SELECT key FROM properties").fetchall()}
                incoming_props = state["properties"]
                for k, enc in incoming_props.items():
                    val = _decode_prop_value(enc)
                    con.execute(
                        "INSERT INTO properties(key, data) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                        (k, val),
                    )
                for removed_k in existing_keys - set(incoming_props.keys()):
                    con.execute("DELETE FROM properties WHERE key=?", (removed_k,))

            con.commit()

            # Read-back verification inside tmp file before atomic replace
            integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"SQLite 写入完整性检查失败: {integrity}")
            for ck in written_cat_keys:
                row = con.execute("SELECT data FROM cats WHERE key=?", (ck,)).fetchone()
                if not row:
                    raise RuntimeError(f"猫咪 #{ck} 写入回读丢失")
                decode_cat_blob(row[0])
            for fk in ("house_state", "house_unlocks", "unlocks", "inventory_storage"):
                row = con.execute("SELECT data FROM files WHERE key=?", (fk,)).fetchone()
                if row and row[0]:
                    if fk == "house_state":
                        HouseState.parse(row[0])
                    elif fk == "house_unlocks":
                        HouseUnlocks.parse(row[0])
                    elif fk == "unlocks":
                        UnlocksState.parse(row[0])
                    elif fk == "inventory_storage":
                        parse_inventory(row[0])
        finally:
            con.close()

        write_mode = _replace_or_backup_commit(tmp_path, save_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    return {
        "saved_path": str(save_path),
        "backup_path": str(backup_path) if backup_path else None,
        "cats_written": len(state.get("cats", [])),
        "write_mode": write_mode,
        "file_mtime_ns": str(save_path.stat().st_mtime_ns),
    }


def _set_prop(state: dict[str, Any], key: str, value: Any) -> None:
    state.setdefault("properties", {})[key] = _encode_prop_value(value)


def _get_prop(state: dict[str, Any], key: str, default: Any = None) -> Any:
    props = state.get("properties", {})
    if key not in props:
        return default
    return _decode_prop_value(props[key])


def _ensure_cat_in_house(state: dict[str, Any], cat_key: int, room: str = "Floor1_Large") -> None:
    hs = state.setdefault("house_state", {"ver": 0, "placements": []})
    placements = hs.setdefault("placements", [])
    existing = next((p for p in placements if int(p["cat_key"]) == cat_key), None)
    if existing:
        if not existing.get("room"):
            existing["room"] = room
    else:
        idx = len(placements)
        placements.append(
            {
                "cat_key": cat_key,
                "room": room,
                "x": round(2.5 + (idx % 6) * 2.0, 1),
                "y": 1.0,
                "z": round(2.0 + ((idx // 6) % 5) * 2.5, 1),
            }
        )


def _clear_cat_negative_mutations(cat_dict: dict[str, Any], catalog: dict[str, Any]) -> int:
    """Clear negative/defect mutations from a cat dict, returning cleared count."""
    neg_lookup: dict[str, set[int]] = {}
    for slot, entries in catalog.get("mutations", {}).items():
        neg_lookup[slot] = {e["id"] for e in entries if e.get("is_negative") or e.get("is_defect")}

    slot_to_cat = {
        "texture": "texture",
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
    muts = cat_dict.setdefault("mutations", {})
    cleared = 0
    for slot, mval in list(muts.items()):
        if mval is None:
            continue
        mcat = slot_to_cat.get(slot, slot)
        if mval in neg_lookup.get(mcat, set()) or mval < 0 or mval >= 700:
            muts[slot] = None
            cleared += 1
    return cleared


def apply_quick_preset(
    state: dict[str, Any],
    preset_id: str,
    options: dict[str, Any] | None = None,
    catalog: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply one of the 6 '爽打战棋' presets cleanly onto an in-memory save state."""
    options = options or {}
    catalog = catalog or ensure_catalog()
    st = copy.deepcopy(state)
    current_day = int(_get_prop(st, "current_day", 1) or 1)
    target_keys = set(int(k) for k in options["cat_keys"]) if options.get("cat_keys") else None
    report: dict[str, Any] = {"preset": preset_id, "changes": []}

    if preset_id == "tactical_ready":
        cured = 0
        muts_cleared = 0
        for c in st.get("cats", []):
            if target_keys is not None and int(c["key"]) not in target_keys:
                continue
            was_bad = (
                c.get("has_injury")
                or c.get("has_disorder")
                or c.get("current_hp", FULL_HP_SENTINEL) != FULL_HP_SENTINEL
                or c.get("statuses")
            )
            c["injury_stats"] = [0] * 7
            c["injury_name"] = "none"
            c["has_injury"] = False
            c["current_hp"] = FULL_HP_SENTINEL
            c["statuses"] = []
            # Clear disorders in passive slots 2..3
            for i in (2, 3):
                if c["passives"][i]["name"] != "None":
                    c["passives"][i] = {"name": "None", "tier": 1}
                    was_bad = True
            c["has_disorder"] = False
            c["total_stats"] = [c["base_stats"][i] + c["level_stats"][i] for i in range(7)]
            if was_bad:
                cured += 1
            muts_cleared += _clear_cat_negative_mutations(c, catalog)

        _set_prop(st, "savescumlocation", 0)
        if int(_get_prop(st, "blank_collars", 0) or 0) < 6:
            _set_prop(st, "blank_collars", 6)
        if int(_get_prop(st, "house_food", 0) or 0) < 100:
            _set_prop(st, "house_food", 100)
        if int(_get_prop(st, "house_gold", 0) or 0) < 999:
            _set_prop(st, "house_gold", 999)
        report["changes"].append(f"治愈了 {cured} 只猫咪的伤残/失调并满血")
        report["changes"].append(f"清除了 {muts_cleared} 个负面/先天缺陷变异")
        report["changes"].append("清空防SL计数、补充空白项圈(≥6)与基础粮草(食物≥100/金币≥999)")

    elif preset_id == "unretire_revive":
        restored = 0
        include_dead = bool(options.get("include_dead", True))
        include_donated = bool(options.get("include_donated", True))
        for c in st.get("cats", []):
            if target_keys is not None and int(c["key"]) not in target_keys:
                continue
            need = False
            if c.get("retired"):
                need = True
            if include_dead and c.get("dead"):
                need = True
            if include_donated and c.get("donated"):
                need = True
            if not need and target_keys is None:
                continue
            fl = int(c["flags"])
            fl &= ~FLAG_RETIRED
            if include_dead:
                fl &= ~FLAG_DEAD
                c["deathday"] = -1
                c["dead"] = False
            if include_donated:
                fl &= ~FLAG_DONATED_MASK
                c["donated"] = False
            fl |= FLAG_IN_HOUSE
            c["flags"] = fl
            c["flags_hex"] = f"0x{fl:06x}"
            c["retired"] = False
            c["in_house"] = True
            c["room"] = c.get("room") or "Floor1_Large"
            c["inbreeding"] = 0.0
            c["birthday"] = max(0, current_day - 1)
            c["age"] = current_day - c["birthday"]
            c["current_hp"] = FULL_HP_SENTINEL
            c["injury_stats"] = [0] * 7
            c["injury_name"] = "none"
            c["has_injury"] = False
            _ensure_cat_in_house(st, int(c["key"]), c["room"])
            restored += 1
        report["changes"].append(f"将 {restored} 只退休/阵亡/捐献猫咪返老还童并召回主屋参战")

    elif preset_id == "unlock_all_tactical":
        all_cls = [c["id"] for c in CLASS_DEFINITIONS]
        ul = st.setdefault("unlocks", {"ver": 3, "lists": [[] for _ in range(7)]})
        lists = ul.setdefault("lists", [[] for _ in range(7)])
        while len(lists) < 7:
            lists.append([])
        existing_cls = list(lists[0])
        for cid in all_cls:
            if cid not in existing_cls:
                existing_cls.append(cid)
        lists[0] = existing_cls

        for area in AREA_FLAGS:
            _set_prop(st, area["flag"], 1)
        for tf in TINK_INFO_FLAGS:
            _set_prop(st, tf["flag"], 1)

        hu = st.setdefault("house_unlocks", {"ver": 1, "house_name": "House1", "rooms": [], "available_upgrades": []})
        rooms = list(hu.get("rooms", []))
        for rm in HOUSE_UPGRADES:
            if rm["id"] not in rooms:
                rooms.append(rm["id"])
        hu["rooms"] = rooms
        rooms_set = set(rooms)
        hu["available_upgrades"] = [u for u in hu.get("available_upgrades", []) if u not in rooms_set]
        _set_prop(st, "house_storage_upgrades", 7)
        _set_prop(st, "butch_box_unlocked", 1)
        _set_prop(st, "house_pipe_unlocked", 1)
        report["changes"].append("解锁全部 14 个职业项圈")
        report["changes"].append(f"解锁全部 {len(AREA_FLAGS)} 个地图区域与困难路线")
        report["changes"].append("解锁全部房屋房间、Tink 6项繁育信息与满级 10×10 仓库")

    elif preset_id == "clean_house_buff":
        furn = st.get("furniture", [])
        before_poop = sum(1 for f in furn if f.get("id") == "poop")
        deleted = st.setdefault("deleted_furniture_keys", [])
        kept_furn = []
        for f in furn:
            if f.get("id") == "poop":
                deleted.append(int(f["key"]))
            else:
                kept_furn.append(f)

        existing_ids = {f["id"] for f in kept_furn}
        max_fkey = max([int(f["key"]) for f in furn] + [0])
        added_idols = 0
        for idx, fid in enumerate(IDOL_FURNITURE_IDS):
            if fid not in existing_ids:
                max_fkey += 1
                kept_furn.append(
                    {
                        "key": max_fkey,
                        "ver": 1,
                        "id": fid,
                        "sub": "",
                        "room": "Floor1_Large",
                        "x": -6 + idx * 2,
                        "y": -10,
                        "z": idx,
                        "a": 1,
                        "b": 1,
                    }
                )
                added_idols += 1
        st["furniture"] = kept_furn

        reset_keys = set(st.get("pedigree_reset_keys", []))
        inbred_cleared = 0
        for c in st.get("cats", []):
            if c.get("inbreeding", 0) != 0 or c.get("parents", [-1, -1]) != [-1, -1]:
                c["inbreeding"] = 0.0
                c["parents"] = [-1, -1]
                reset_keys.add(int(c["key"]))
                inbred_cleared += 1
        st["pedigree_reset_keys"] = sorted(reset_keys)
        report["changes"].append(f"清理 {before_poop} 坨便便并放置 {added_idols} 个全属性神像与食物箱")
        report["changes"].append(f"清零 {inbred_cleared} 只猫咪的近亲系数与血缘父母绑定")

    elif preset_id == "perfect_squad_stats":
        target_stat = int(options.get("target_stat", 7))
        buffed = 0
        for c in st.get("cats", []):
            if target_keys is not None:
                if int(c["key"]) not in target_keys:
                    continue
            elif not c.get("in_house") or c.get("dead"):
                continue
            c["base_stats"] = [target_stat] * 7
            c["injury_stats"] = [0] * 7
            c["injury_name"] = "none"
            c["has_injury"] = False
            c["current_hp"] = FULL_HP_SENTINEL
            c["statuses"] = []
            for i in (2, 3):
                c["passives"][i] = {"name": "None", "tier": 1}
            c["has_disorder"] = False
            c["inbreeding"] = 0.0
            c["birthday"] = max(0, current_day - 2)
            c["age"] = current_day - c["birthday"]
            c["total_stats"] = [target_stat + c["level_stats"][i] for i in range(7)]
            _clear_cat_negative_mutations(c, catalog)
            buffed += 1
        report["changes"].append(f"将 {buffed} 只主力猫咪强化为全属性基础 {target_stat}、2岁青春态、零伤残零失调")

    elif preset_id == "zero_grind_supply":
        gold = int(options.get("gold", 9999))
        food = int(options.get("food", 999))
        collars = int(options.get("collars", 12))
        _set_prop(st, "house_gold", gold)
        _set_prop(st, "house_food", food)
        _set_prop(st, "blank_collars", collars)
        if _get_prop(st, "on_adventure", 0):
            _set_prop(st, "adventure_coins", 999)
            _set_prop(st, "adventure_food", 99)

        storage = st.setdefault("inventory", {}).setdefault("storage", [])
        next_u3 = max([int(it.get("u3", 1000)) for it in storage if it] + [1000]) + 1
        added_items = 0
        for item_id, charges, aux in TACTICAL_SUPPLY_ITEMS:
            storage.append(
                {
                    "ver": 5,
                    "name": item_id,
                    "sub": "",
                    "charges": charges,
                    "u1": aux,
                    "u2": 0,
                    "u3": next_u3,
                    "u4": 255,
                    "u5": 1,
                }
            )
            next_u3 += 1
            added_items += 1
        _set_prop(st, "house_storage_upgrades", max(int(_get_prop(st, "house_storage_upgrades", 0) or 0), 7))
        report["changes"].append(f"设置金币 {gold}、食物 {food}、空白项圈 {collars}")
        report["changes"].append(f"向仓库加入 {added_items} 件高实用消耗补给品并扩容仓库")
    else:
        raise ValueError(f"未知快捷方案: {preset_id}")

    st["summary"] = compute_save_summary(
        st.get("cats", []),
        st.get("furniture", []),
        st.get("inventory", {}).get("storage", []),
        {k: _decode_prop_value(v) for k, v in st.get("properties", {}).items()},
    )
    return st, report


def apply_cat_archetype(
    cat_dict: dict[str, Any],
    archetype_id: str,
    catalog: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply a proven SRPG tactical build preset onto a single cat dict."""
    catalog = catalog or ensure_catalog()
    ab_set = {a["id"] for a in catalog.get("abilities", [])}
    pa_set = {p["id"] for p in catalog.get("passives", [])}

    cat = copy.deepcopy(cat_dict)
    if archetype_id in ARCHETYPE_BUILDS:
        tpl = ARCHETYPE_BUILDS[archetype_id]
        cat["cat_class"] = tpl["cat_class"]
        cat["base_stats"] = list(tpl["base_stats"])
        abils = [a if (a == "None" or a in ab_set) else "None" for a in tpl["abilities"]]
        cat["abilities"] = abils
        pas = []
        for nm, tier in tpl["passives"]:
            pas.append({"name": nm if (nm == "None" or nm in pa_set) else "None", "tier": tier})
        cat["passives"] = pas
    else:
        # Generic build for any of the 14 classes from catalog
        cls_info = next((c for c in catalog.get("classes", []) if c["id"] == archetype_id), None)
        if not cls_info:
            raise ValueError(f"未知职业模板: {archetype_id}")
        cat["cat_class"] = cls_info["id"]
        basic = cls_info.get("basic") or "BasicShortLobbed"
        cls_actives = [
            a["id"]
            for a in catalog.get("abilities", [])
            if a["class"] == cls_info["id"] and a["kind"] == "active" and not a["id"].endswith("2")
        ][:4]
        while len(cls_actives) < 4:
            cls_actives.append("None")
        cls_passives = [
            p["id"]
            for p in catalog.get("passives", [])
            if p["class"] == cls_info["id"]
        ][:2]
        cat["abilities"] = ["DefaultMove", basic] + cls_actives + [cls_actives[0], "None", "None", "None"]
        cat["passives"] = [
            {"name": cls_passives[0] if len(cls_passives) > 0 else "None", "tier": 2},
            {"name": cls_passives[1] if len(cls_passives) > 1 else "None", "tier": 2},
            {"name": "None", "tier": 1},
            {"name": "None", "tier": 1},
        ]

    cat["level"] = max(int(cat.get("level", 1)), 3)
    cat["injury_stats"] = [0] * 7
    cat["injury_name"] = "none"
    cat["has_injury"] = False
    cat["has_disorder"] = False
    cat["current_hp"] = FULL_HP_SENTINEL
    cat["statuses"] = []
    cat["total_stats"] = [cat["base_stats"][i] + cat["level_stats"][i] for i in range(7)]
    return cat


def _collect_vanilla_pool(
    cat_class: str,
    mode: str,
    catalog: dict[str, Any],
) -> tuple[list[str], list[str], list[str]]:
    """Return (attacks, abilities, passives) guaranteed to be in vanilla class pools."""
    pools = catalog.get("rollable_pools") or {}
    cls_pool = pools.get(cat_class) or pools.get("Colorless") or {}

    if mode == "all_vanilla" or (cat_class == "Jester" and mode in ("class", "class_plus_colorless")):
        src_pools = list(pools.values())
    elif mode == "class_plus_colorless" and cat_class != "Colorless":
        src_pools = [cls_pool, pools.get("Colorless") or {}]
    else:
        src_pools = [cls_pool]

    def _merge(field: str) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for p in src_pools:
            for item in p.get(field, []):
                if item not in seen:
                    seen.add(item)
                    out.append(item)
        return out

    attacks = _merge("attacks") or list(cls_pool.get("attacks") or ["BasicShortLobbed"])
    abilities = _merge("abilities")
    passives = _merge("passives")
    return attacks, abilities, passives


def randomize_cat_skills(
    cat_dict: dict[str, Any],
    mode: str = "class",
    allow_upgraded: bool = False,
    scope: str = "all",
    slot_index: int | None = None,
    sync_innate: bool = True,
    catalog: dict[str, Any] | None = None,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Randomize a cat's active/passive skills strictly from vanilla class pools."""
    catalog = catalog or ensure_catalog()
    rng = rng or random.Random()
    ab_map = {a["id"]: a for a in catalog.get("abilities", [])}
    pa_map = {p["id"]: p for p in catalog.get("passives", [])}

    cat = copy.deepcopy(cat_dict)
    cat_class = str(cat.get("cat_class") or "Colorless")
    attacks, ab_pool, pa_pool = _collect_vanilla_pool(cat_class, mode, catalog)

    def _pick_ab_variant(base_id: str) -> str:
        if allow_upgraded and f"{base_id}2" in ab_map and rng.random() < 0.5:
            return f"{base_id}2"
        return base_id

    def _base_id(ab_id: str) -> str:
        if ab_id.endswith("2") and ab_id[:-1] in ab_map:
            return ab_id[:-1]
        return ab_id

    if scope == "slot_active" and slot_index is not None and 2 <= slot_index <= 5:
        used_bases = {
            _base_id(cat["abilities"][i])
            for i in range(2, 6)
            if i != slot_index and cat["abilities"][i] and cat["abilities"][i] != "None"
        }
        candidates = [x for x in ab_pool if x not in used_bases] or ab_pool
        if candidates:
            chosen = _pick_ab_variant(rng.choice(candidates))
            cat["abilities"][slot_index] = chosen
            if sync_innate:
                cat["abilities"][slot_index + 4] = _base_id(chosen)
        return cat

    if scope == "slot_passive" and slot_index is not None and 0 <= slot_index <= 1:
        other_idx = 1 - slot_index
        used = {cat["passives"][other_idx]["name"]} - {"None", ""}
        candidates = [x for x in pa_pool if x not in used] or pa_pool
        if candidates:
            chosen = rng.choice(candidates)
            max_t = int(pa_map.get(chosen, {}).get("max_tier", 1))
            tier = rng.randint(1, min(2, max_t)) if (allow_upgraded and max_t >= 2) else 1
            cat["passives"][slot_index] = {"name": chosen, "tier": tier}
        return cat

    # Reroll 4 active slots [2..5]
    if scope in ("active_all", "all") and ab_pool:
        k = min(4, len(ab_pool))
        picked = rng.sample(ab_pool, k)
        for i in range(4):
            if i < len(picked):
                chosen = _pick_ab_variant(picked[i])
                cat["abilities"][2 + i] = chosen
                if sync_innate:
                    cat["abilities"][6 + i] = _base_id(chosen)
            else:
                cat["abilities"][2 + i] = "None"
                if sync_innate:
                    cat["abilities"][6 + i] = "None"

    # Reroll 2 passives [0..1] (+ basic attack if class has >1 attack) when scope == "all"
    if scope == "all":
        if len(attacks) > 1:
            cat["abilities"][1] = rng.choice(attacks)
        if pa_pool:
            kp = min(2, len(pa_pool))
            picked_p = rng.sample(pa_pool, kp)
            for i in range(2):
                if i < len(picked_p):
                    pid = picked_p[i]
                    max_t = int(pa_map.get(pid, {}).get("max_tier", 1))
                    tier = rng.randint(1, min(2, max_t)) if (allow_upgraded and max_t >= 2) else 1
                    cat["passives"][i] = {"name": pid, "tier": tier}
                else:
                    cat["passives"][i] = {"name": "None", "tier": 1}

    return cat


def create_new_cat_in_state(
    state: dict[str, Any],
    name: str = "NewCat",
    archetype_id: str = "Fighter",
    sex: int = 0,
    room: str = "Floor1_Large",
    catalog: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Allocate a collision-free cat key and append a fresh tactical cat to `state`."""
    catalog = catalog or ensure_catalog()
    st = copy.deepcopy(state)
    current_day = int(_get_prop(st, "current_day", 1) or 1)
    existing_keys = [int(c["key"]) for c in st.get("cats", [])]
    new_key = max([int(st.get("max_used_key", 0))] + existing_keys) + 1
    st["max_used_key"] = new_key

    # Borrow appearance skeleton from first existing cat if available
    donor = None
    if st.get("cats"):
        donor = CatRecord.from_dict(st["cats"][0])

    rec = create_template_cat(
        name=name,
        cat_class="Colorless",
        sex=sex,
        current_day=current_day,
        donor=donor,
    )
    new_dict = rec.to_dict(db_key=new_key, room=room, parents=(-1, -1), current_day=current_day)
    new_dict = apply_cat_archetype(new_dict, archetype_id, catalog=catalog)
    st.setdefault("cats", []).append(new_dict)
    _ensure_cat_in_house(st, new_key, room=room)
    st["summary"] = compute_save_summary(
        st["cats"],
        st.get("furniture", []),
        st.get("inventory", {}).get("storage", []),
        {k: _decode_prop_value(v) for k, v in st.get("properties", {}).items()},
    )
    return st, new_dict


def clone_cat_in_state(
    state: dict[str, Any],
    source_key: int,
    new_name: str | None = None,
    room: str = "Floor1_Large",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Clone an existing cat under a collision-free key & fresh UID, placing it in-house."""
    st = copy.deepcopy(state)
    src = next((c for c in st.get("cats", []) if int(c["key"]) == int(source_key)), None)
    if not src:
        raise KeyError(f"未找到源猫咪 #{source_key}")
    existing_keys = [int(c["key"]) for c in st.get("cats", [])]
    new_key = max([int(st.get("max_used_key", 0))] + existing_keys) + 1
    st["max_used_key"] = new_key

    cloned = copy.deepcopy(src)
    cloned["key"] = new_key
    cloned["uid"] = str(int(src["uid"]) ^ (new_key * 0x9E3779B9))
    cloned["name"] = new_name or f"{src['name']} II"
    fl = int(cloned["flags"])
    fl = (fl | FLAG_IN_HOUSE) & ~FLAG_RETIRED & ~FLAG_DEAD & ~FLAG_DONATED_MASK & ~FLAG_ON_ADVENTURE
    cloned["flags"] = fl
    cloned["flags_hex"] = f"0x{fl:06x}"
    cloned["in_house"] = True
    cloned["room"] = room
    cloned["retired"] = False
    cloned["dead"] = False
    cloned["donated"] = False
    cloned["deathday"] = -1
    cloned["parents"] = [-1, -1]
    cloned["inbreeding"] = 0.0

    st["cats"].append(cloned)
    _ensure_cat_in_house(st, new_key, room=room)
    st["summary"] = compute_save_summary(
        st["cats"],
        st.get("furniture", []),
        st.get("inventory", {}).get("storage", []),
        {k: _decode_prop_value(v) for k, v in st.get("properties", {}).items()},
    )
    return st, cloned
