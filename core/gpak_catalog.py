"""Game catalog extractor for Mewgenics.

Reads `resources.gpak` directly (`.gon` definitions plus built-in official
Simplified Chinese `zh-cn` and English `en` columns in `data/text/combined.csv`)
to produce an offline Simplified Chinese + English `data/catalog.json`.
"""

from __future__ import annotations

import csv
import json
import os
import re
import struct
from pathlib import Path
from typing import Any


def find_default_gpak() -> Path | None:
    """Locate Mewgenics `resources.gpak` from MEWGENICS_GPAK env var or common Steam paths."""
    candidates: list[Path] = []
    env_gpak = os.environ.get("MEWGENICS_GPAK")
    if env_gpak:
        candidates.append(Path(env_gpak))
    for drive in ("C", "D", "E", "F", "G", "Z"):
        candidates.append(Path(f"{drive}:\\SteamLibrary\\steamapps\\common\\Mewgenics\\resources.gpak"))
        candidates.append(Path(f"{drive}:\\Program Files (x86)\\Steam\\steamapps\\common\\Mewgenics\\resources.gpak"))
        candidates.append(Path(f"{drive}:\\steam\\steamapps\\common\\Mewgenics\\resources.gpak"))
    for p in candidates:
        try:
            if p.is_file():
                return p
        except OSError:
            continue
    return None


DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "catalog.json"


CLASS_DEFINITIONS: list[dict[str, Any]] = [
    {"id": "Colorless", "name_zh": "无职 / 冒险猫", "name_en": "Colorless", "basic": "BasicShortLobbed", "color": "#8b8178", "stats": {}},
    {"id": "Fighter", "name_zh": "战士", "name_en": "Fighter", "basic": "BasicMelee_Fighter", "color": "#c94a38", "stats": {"str": 2, "spd": 1, "int": -1}},
    {"id": "Hunter", "name_zh": "猎人", "name_en": "Hunter", "basic": "BasicRanged_Hunter", "color": "#3d8a54", "stats": {"dex": 3, "cha": 1, "con": -1, "spd": -2}},
    {"id": "Mage", "name_zh": "法师", "name_en": "Mage", "basic": "BasicMagicMissile", "color": "#4f6db8", "stats": {"int": 2, "cha": 2, "con": -1, "str": -1}},
    {"id": "Tank", "name_zh": "坦克", "name_en": "Tank", "basic": "BasicTankMelee", "color": "#a87032", "stats": {"con": 4, "int": -1, "dex": -1}},
    {"id": "Medic", "name_zh": "牧师", "name_en": "Medic", "basic": "BasicMedicMelee", "color": "#d18b2c", "stats": {"con": 2, "cha": 2, "str": -1, "spd": -1}},
    {"id": "Thief", "name_zh": "盗贼", "name_en": "Thief", "basic": "BasicStraightShot_Thief", "color": "#6b508a", "stats": {"spd": 4, "lck": 1, "con": -1, "str": -1}},
    {"id": "Necromancer", "name_zh": "死灵法师", "name_en": "Necromancer", "basic": "BasicNecroRanged", "color": "#446e69", "stats": {"int": 1, "con": 2, "str": -2}},
    {"id": "Butcher", "name_zh": "屠夫", "name_en": "Butcher", "basic": "BasicButcherMelee", "color": "#9e2b2b", "stats": {"con": 4, "str": 2, "spd": -2}},
    {"id": "Druid", "name_zh": "德鲁伊", "name_en": "Druid", "basic": "BasicDruidAbility", "color": "#58873c", "stats": {"cha": 3, "lck": 1, "con": -2}},
    {"id": "Tinkerer", "name_zh": "工程师", "name_en": "Tinkerer", "basic": "TinkererThrow", "color": "#6d7f8f", "stats": {"int": 4, "lck": -1, "cha": -1}},
    {"id": "Psychic", "name_zh": "异能者", "name_en": "Psychic", "basic": "BasicPsychicPull", "color": "#a14c8c", "stats": {"int": 1, "spd": 1, "cha": 1, "con": -1}},
    {"id": "Monk", "name_zh": "武僧", "name_en": "Monk", "basic": "BasicMonkMelee", "color": "#c77d24", "stats": {"str": 1, "dex": 1, "spd": 1, "int": -1}},
    {"id": "Jester", "name_zh": "小丑", "name_en": "Jester", "basic": "BasicMetronome", "color": "#b8406c", "stats": {}},
]

AREA_FLAGS: list[dict[str, str]] = [
    {"flag": "mapflag_SewersUnlocked", "name_zh": "下水道", "name_en": "The Sewers"},
    {"flag": "mapflag_JunkyardUnlocked", "name_zh": "垃圾场", "name_en": "The Junkyard"},
    {"flag": "mapflag_CavesUnlocked", "name_zh": "洞穴", "name_en": "The Caves"},
    {"flag": "mapflag_BoneyardUnlocked", "name_zh": "骨场", "name_en": "The Boneyard"},
    {"flag": "mapflag_DesertUnlocked", "name_zh": "沙漠", "name_en": "The Desert"},
    {"flag": "mapflag_CraterUnlocked", "name_zh": "陨石坑", "name_en": "The Crater"},
    {"flag": "mapflag_BunkerUnlocked", "name_zh": "地堡", "name_en": "The Bunker"},
    {"flag": "mapflag_CoreUnlocked", "name_zh": "地核", "name_en": "The Core"},
    {"flag": "mapflag_MoonUnlocked", "name_zh": "月球", "name_en": "The Moon"},
    {"flag": "mapflag_LabUnlocked", "name_zh": "实验室", "name_en": "The Lab"},
    {"flag": "mapflag_IceAgeUnlocked", "name_zh": "冰河时代（过去）", "name_en": "The Past (Ice Age)"},
    {"flag": "mapflag_JurassicUnlocked", "name_zh": "侏罗纪（更遥远的过去）", "name_en": "The Jurassic"},
    {"flag": "mapflag_FutureUnlocked", "name_zh": "未来", "name_en": "The Future"},
    {"flag": "mapflag_TheEndUnlocked", "name_zh": "终焉（更遥远的未来）", "name_en": "The End"},
    {"flag": "mapflag_HardPathUnlocked", "name_zh": "困难路线解锁", "name_en": "Hard Path"},
]

HOUSE_UPGRADES: list[dict[str, str]] = [
    {"id": "Default", "name_zh": "一层主屋", "room_id": "Floor1_Large"},
    {"id": "SmallHouse_Attic", "name_zh": "阁楼", "room_id": "Attic"},
    {"id": "MediumHouse", "name_zh": "中型扩建主屋", "room_id": "Floor1_Large"},
    {"id": "MediumHouse_SmallRoom", "name_zh": "一楼小房间", "room_id": "Floor1_Small"},
    {"id": "LargeHouse", "name_zh": "大型扩建主屋", "room_id": "Floor1_Large"},
    {"id": "LargeHouse_Floor2Large", "name_zh": "二楼大房间", "room_id": "Floor2_Large"},
    {"id": "LargeHouse_Floor2Small", "name_zh": "二楼小房间", "room_id": "Floor2_Small"},
]

BASIC_MOVE_ZH: dict[str, str] = {
    "DefaultMove": "默认移动",
    "BasicShortLobbed": "无职抛射普攻",
    "BasicMelee_Fighter": "战士近战普攻",
    "BasicRanged_Hunter": "猎人远程射击",
    "BasicMagicMissile": "魔法导弹",
    "BasicMagicShortRanged": "魔法飞弹",
    "BasicTankMelee": "坦克重击普攻",
    "BasicMedicMelee": "牧师近战普攻",
    "BasicMedicRanged": "牧师远程普攻",
    "BasicStraightShot_Thief": "盗贼直线飞刀",
    "BasicNecroRanged": "死灵远程普攻",
    "BasicButcherMelee": "屠夫劈砍普攻",
    "BasicButcherMeleeWide": "屠夫横扫劈砍",
    "BasicButcherMeleeWideSpin": "屠夫回旋劈砍",
    "BasicButcherMeleeWideDoubleSpin": "屠夫二连回旋斩",
    "BasicDruidAbility": "德鲁伊自然普攻",
    "BasicDruidAbilityVersatile": "德鲁伊多变普攻",
    "TinkererThrow": "工程师投掷普攻",
    "TinkererCraft": "工程师现场打造",
    "BasicPsychicPull": "异能念力牵引",
    "BasicMonkMelee": "武僧拳法普攻",
    "BasicMonkRanged": "武僧气功普攻",
    "BasicMetronome": "小丑随机普攻",
    "BasicMelee": "基础近战",
    "BasicBigMelee": "重型近战",
    "BasicTwoHitMelee": "二连近战",
    "BasicSpin": "旋风攻击",
    "BasicDrainMelee": "吸血近战",
    "BasicRanged": "基础远程",
    "BasicRanged_1DMG": "轻型远程射击",
    "BasicShortRanged": "短距远程",
    "BasicStraightShot": "直线射击",
    "BasicExplosiveShot": "爆炸射击",
    "BasicHook": "钩爪攻击",
    "BasicPoke": "戳刺攻击",
    "BasicPuke": "呕吐攻击",
    "BasicSuplex": "过肩摔",
    "BasicJump": "跳跃移动",
    "BasicDig": "掘地移动",
    "BasicDashAttackMove": "冲刺攻击",
    "BasicDashAttackMove_NoKnockback": "无击退冲刺攻击",
    "None": "空",
}

SLOT_ZH_MAP: dict[str, str] = {
    "body": "躯干",
    "head": "头部",
    "tail": "尾巴",
    "legs": "四肢",
    "eyes": "眼睛",
    "eyebrows": "眉毛",
    "ears": "耳朵",
    "mouth": "嘴巴",
    "texture": "毛皮",
}

MUTATION_KEYWORD_ZH: list[tuple[str, str]] = [
    ("conjoined", "连体"),
    ("skin & bones", "皮包骨"),
    ("money bag", "钱袋"),
    ("cash hide", "钞票皮"),
    ("bear trap", "捕兽夹"),
    ("upside down", "倒置"),
    ("long lashes", "长睫毛"),
    ("fancy makeup", "精致妆容"),
    ("clown makeup", "小丑妆"),
    ("full mouth", "满口利齿"),
    ("gold tooth", "金牙"),
    ("double mouth", "双嘴"),
    ("sabertoothed", "剑齿"),
    ("sabertooth", "剑齿"),
    ("hippo teeth", "河马牙"),
    ("lip fillers", "丰唇"),
    ("horse face", "马脸"),
    ("big brain", "巨脑"),
    ("strong chin", "坚毅下巴"),
    ("bump-on-the-head", "鼓包"),
    ("pyramid", "金字塔"),
    ("fractured", "碎裂"),
    ("sideways", "歪斜"),
    ("half moon", "半月"),
    ("extra paw", "额外猫爪"),
    ("extra eye", "第三只眼"),
    ("stacked", "叠层"),
    ("square glasses", "方框眼镜"),
    ("triangle", "三角"),
    ("bullhorn", "牛角号"),
    ("ram horns", "绵羊角"),
    ("deer horns", "鹿角"),
    ("antlers", "鹿角"),
    ("horn", "独角"),
    ("pigtails", "双马尾"),
    ("bunny", "兔耳"),
    ("shrek", "怪耳"),
    ("raptor", "猛禽爪"),
    ("lobster", "龙虾螯"),
    ("tentacles", "触手"),
    ("muscular", "肌肉"),
    ("stigmata", "圣痕"),
    ("hooves", "蹄足"),
    ("balloon", "气球"),
    ("spring", "弹簧"),
    ("kinetic", "动能"),
    ("lightning", "闪电"),
    ("bolt", "闪电"),
    ("confusing", "迷乱"),
    ("scorpion", "蝎子"),
    ("porcupine", "豪猪刺"),
    ("pangolin", "穿山甲"),
    ("carapace", "甲壳"),
    ("camel hump", "驼峰"),
    ("cactus", "仙人掌"),
    ("cacuts", "仙人掌"),
    ("turtle", "乌龟"),
    ("snail", "蜗牛"),
    ("robot", "机械"),
    ("cyborg", "赛博"),
    ("magnet", "磁铁"),
    ("beach", "沙滩"),
    ("maggot", "蛆虫"),
    ("puffball", "毛球"),
    ("udders", "牛乳"),
    ("sloth", "树懒"),
    ("sludge", "淤泥"),
    ("alien", "外星"),
    ("frog", "青蛙"),
    ("monkey", "猴"),
    ("antenna", "触角"),
    ("thorn", "荆棘"),
    ("baboon", "狒狒"),
    ("hand", "手掌"),
    ("holy", "神圣"),
    ("hose", "水管"),
    ("bone", "白骨"),
    ("grass", "草叶"),
    ("snake", "蛇"),
    ("weapon", "武器"),
    ("knife", "利刃"),
    ("human", "人类"),
    ("tar", "焦油"),
    ("tire", "轮胎"),
    ("socks", "袜子"),
    ("bug", "虫足"),
    ("fly", "苍蝇"),
    ("bat", "蝙蝠"),
    ("wolf", "恶狼"),
    ("button", "纽扣"),
    ("demon", "恶魔"),
    ("pop", "凸出"),
    ("gem", "宝石"),
    ("holes", "孔洞"),
    ("zen", "禅意"),
    ("spider", "蜘蛛"),
    ("doll", "玩偶"),
    ("octo", "章鱼"),
    ("gecko", "壁虎"),
    ("metal", "金属"),
    ("issac", "以撒"),
    ("isaac", "以撒"),
    ("dead", "亡灵"),
    ("dotty", "斑点"),
    ("spiny", "尖刺"),
    ("boil", "脓包"),
    ("fishy", "鱼鳃"),
    ("brains", "大脑"),
    ("flesh", "血肉"),
    ("delerious", "谵妄"),
    ("famine", "饥荒"),
    ("ash", "灰烬"),
    ("licky", "长舌"),
    ("jacko", "南瓜"),
    ("leech", "水蛭"),
    ("stitches", "缝线"),
    ("scales", "鱼鳞"),
    ("patches", "补丁"),
    ("veiny", "青筋"),
    ("eyeballs", "眼球"),
    ("heart tattoo", "爱心纹身"),
    ("tatted", "纹身"),
    ("spike", "尖刺"),
    ("spioke", "尖刺"),
    ("rock", "岩石"),
    ("square", "方块"),
    ("poop", "便便"),
    ("baby", "幼态"),
    ("lump", "肉瘤"),
]

MUT_STAT_ZH = {
    "str": "力量",
    "dex": "敏捷",
    "con": "体质",
    "int": "智力",
    "spd": "速度",
    "cha": "魅力",
    "lck": "幸运",
    "shield": "护盾",
    "hp": "生命",
    "mana": "法力",
}


def _has_cjk(text: str) -> bool:
    return bool(text and re.search(r"[\u4e00-\u9fff]", text))


def _translate_mutation_name(
    slot: str,
    mid: int,
    comment_name: str,
    stats: dict[str, int],
    desc_zh: str,
) -> str:
    slot_zh = SLOT_ZH_MAP.get(slot, slot)
    if mid < 0:
        return f"{slot_zh}缺失"
    low = (comment_name or "").lower()
    matched: list[str] = []
    for kw, zh in MUTATION_KEYWORD_ZH:
        if kw in low and zh not in matched:
            matched.append(zh)
            if len(matched) >= 2:
                break
    prefix = "先天缺陷·" if mid >= 700 else ""
    if matched:
        core = "".join(matched)
        if not core.endswith(slot_zh) and slot != "texture":
            return f"{prefix}{core}{slot_zh}"
        return f"{prefix}{core}"
    if stats:
        stat_txt = " ".join(f"{MUT_STAT_ZH.get(k, k)}{'+' if v > 0 else ''}{v}" for k, v in list(stats.items())[:2])
        return f"{prefix}{slot_zh}变异（{stat_txt}）"
    if _has_cjk(desc_zh):
        clean_desc = re.sub(r"\[[^\]]+\]", "", desc_zh).strip().splitlines()[0]
        if len(clean_desc) > 14:
            clean_desc = clean_desc[:14] + "…"
        return f"{prefix}{slot_zh}·{clean_desc}"
    return f"{prefix}{slot_zh}变异 #{mid}"

TINK_INFO_FLAGS: list[dict[str, str]] = [
    {"flag": "catinfo_unlock_basestats", "name_zh": "查看基础属性与修正详情"},
    {"flag": "catinfo_unlock_inbreeding", "name_zh": "查看近亲繁殖系数与家谱树"},
    {"flag": "catinfo_unlock_sexuality", "name_zh": "查看性欲与性取向图标"},
    {"flag": "catinfo_unlock_tags", "name_zh": "手动为猫咪名字添加标记符号"},
    {"flag": "catinfo_unlock_aggression", "name_zh": "查看好斗度图标"},
    {"flag": "catinfo_unlock_relationships", "name_zh": "查看猫咪爱慕与憎恨关系"},
]


class GpakArchive:
    """Zero-dependency reader for Tyler Glaiel's `.gpak` archive."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.entries: dict[str, tuple[int, int]] = {}
        with self.path.open("rb") as f:
            (count,) = struct.unpack("<I", f.read(4))
            raw_entries: list[tuple[str, int]] = []
            for _ in range(count):
                (nlen,) = struct.unpack("<H", f.read(2))
                name = f.read(nlen).decode("utf-8", errors="replace").replace("\\", "/")
                (size,) = struct.unpack("<I", f.read(4))
                raw_entries.append((name, size))
            offset = f.tell()
            for name, size in raw_entries:
                self.entries[name] = (offset, size)
                offset += size

    def list_files(self, prefix: str = "", suffix: str = "") -> list[str]:
        return [
            name
            for name in self.entries
            if name.startswith(prefix) and name.endswith(suffix)
        ]

    def read_bytes(self, name: str) -> bytes:
        offset, size = self.entries[name]
        with self.path.open("rb") as f:
            f.seek(offset)
            return f.read(size)

    def read_text(self, name: str) -> str:
        return self.read_bytes(name).decode("utf-8-sig", errors="replace")


# --- Lightweight GON Parser ---

_TOKEN_RE = re.compile(
    r"""
    /\*[\s\S]*?\*/               | # block comment
    //[^\r\n]*                    | # line comment
    "(?:\\.|[^"\\])*"             | # double-quoted string
    '(?:\\.|[^'\\])*'             | # single-quoted string
    [\{\}\[\]]                    | # delimiters
    [^\s\{\}\[\],/"']+              # bare word / number
    """,
    re.VERBOSE,
)


def _unquote(tok: str) -> str:
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
        inner = tok[1:-1]
        return (
            inner.replace('\\"', '"')
            .replace("\\'", "'")
            .replace("\\n", "\n")
            .replace("\\t", "\t")
        )
    return tok


def _tokenize_gon(text: str) -> list[tuple[str, str]]:
    """Return list of (kind, value) tokens, keeping `//` comments as hints."""
    tokens: list[tuple[str, str]] = []
    for m in _TOKEN_RE.finditer(text):
        s = m.group(0)
        if s.startswith("/*"):
            continue
        if s.startswith("//"):
            tokens.append(("COMMENT", s[2:].strip()))
        elif s in ("{", "}", "[", "]"):
            tokens.append((s, s))
        elif s[0] in ('"', "'"):
            tokens.append(("STR", _unquote(s)))
        else:
            tokens.append(("WORD", s))
    return tokens


def _parse_gon_value(tokens: list[tuple[str, str]], i: int) -> tuple[Any, int, str]:
    n = len(tokens)
    comment = ""
    while i < n and tokens[i][0] == "COMMENT":
        comment = tokens[i][1]
        i += 1
    if i >= n:
        return None, i, comment
    kind, val = tokens[i]
    if kind == "{":
        obj, i = _parse_gon_block(tokens, i + 1)
        return obj, i, comment
    if kind == "[":
        arr: list[Any] = []
        i += 1
        while i < n:
            if tokens[i][0] == "COMMENT":
                i += 1
                continue
            if tokens[i][0] == "]":
                return arr, i + 1, comment
            v, i, _ = _parse_gon_value(tokens, i)
            arr.append(v)
        return arr, i, comment
    return val, i + 1, comment


def _parse_gon_block(tokens: list[tuple[str, str]], i: int) -> tuple[dict[str, Any], int]:
    """Parse key/value pairs inside a `{ ... }` block (or file root)."""
    result: dict[str, Any] = {}
    comments: dict[str, str] = {}
    n = len(tokens)
    while i < n:
        kind, val = tokens[i]
        if kind == "COMMENT":
            i += 1
            continue
        if kind == "}":
            if comments:
                result["__comments__"] = comments
            return result, i + 1
        key = val
        # Strip .overwrite / .merge / .append patch suffixes cleanly
        for suf in (".overwrite", ".merge", ".append", ".add", ".multiply"):
            if key.endswith(suf):
                key = key[: -len(suf)]
                break
        i += 1
        inline_comment = ""
        # Check if `{` or `[` follows after optional comments
        while i < n and tokens[i][0] == "COMMENT":
            inline_comment = tokens[i][1]
            i += 1
        if i >= n or tokens[i][0] == "}":
            result[key] = True
            continue
        val_parsed, i, c2 = _parse_gon_value(tokens, i)
        # Capture trailing same-entry comment right after `{`
        if isinstance(val_parsed, dict) and c2:
            inline_comment = c2
        # Peek at immediate comment inside block head? Handled via _parse_gon_block
        if inline_comment:
            comments[key] = inline_comment
        if key in result and isinstance(result[key], dict) and isinstance(val_parsed, dict):
            result[key].update(val_parsed)
        else:
            result[key] = val_parsed
    if comments:
        result["__comments__"] = comments
    return result, i


def parse_gon(text: str) -> dict[str, Any]:
    """Parse a GON document into a nested dict (top-level keys -> dicts)."""
    tokens = _tokenize_gon(text)
    data, _ = _parse_gon_block(tokens, 0)
    return data


def _extract_head_comments(text: str) -> dict[str, str]:
    """Extract `key { //Comment` hints reliably via line regex."""
    hints: dict[str, str] = {}
    for m in re.finditer(r"^\s*([A-Za-z0-9_]+)(?:\.\w+)?\s*\{\s*//\s*(.+?)\s*$", text, re.MULTILINE):
        hints[m.group(1)] = m.group(2).strip()
    return hints


# --- Localization Loader ---

def _clean_loc_text(text: str) -> str:
    """Strip engine zero-width wrap markers (`\\u200b`) from official CSV text."""
    return text.replace("\u200b", "").strip() if text else ""


def _load_translations(
    gpak: GpakArchive | None = None,
    extra_csv: Path | None = None,
) -> dict[str, tuple[str, str]]:
    """Return KEY -> (zh_text, en_text) from official `resources.gpak` CSVs."""
    loc: dict[str, tuple[str, str]] = {}

    # 1. Official built-in `data/text/*.csv` inside `resources.gpak` (en + zh-cn)
    if gpak is not None:
        for fn in sorted(gpak.list_files("data/text/", ".csv")):
            txt = gpak.read_text(fn)
            reader = csv.reader(txt.splitlines())
            header = next(reader, None)
            if not header:
                continue
            cols = [c.strip().lower() for c in header]
            en_idx = cols.index("en") if "en" in cols else 1
            zh_idx = -1
            for cand in ("zh-cn", "zh_cn", "zh"):
                if cand in cols:
                    zh_idx = cols.index(cand)
                    break
            for row in reader:
                if not row or not row[0]:
                    continue
                key = row[0].strip()
                en_val = _clean_loc_text(row[en_idx]) if len(row) > en_idx else ""
                zh_val = _clean_loc_text(row[zh_idx]) if (zh_idx >= 0 and len(row) > zh_idx) else ""
                old_zh, old_en = loc.get(key, ("", ""))
                loc[key] = (zh_val or old_zh, en_val or old_en)

    # 2. Optional user-supplied CSV override
    if extra_csv and extra_csv.is_file():
        with extra_csv.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header:
                cols = [c.strip().lower() for c in header]
                en_idx = cols.index("en") if "en" in cols else 1
                zh_idx = -1
                for cand in ("zh-cn", "zh_cn", "zh", "pt-br"):
                    if cand in cols:
                        zh_idx = cols.index(cand)
                        break
                for row in reader:
                    if not row or not row[0]:
                        continue
                    key = row[0].strip()
                    en_val = _clean_loc_text(row[en_idx]) if len(row) > en_idx else ""
                    zh_val = _clean_loc_text(row[zh_idx]) if (zh_idx >= 0 and len(row) > zh_idx) else ""
                    old_zh, old_en = loc.get(key, ("", ""))
                    loc[key] = (zh_val or old_zh, en_val or old_en)

    return loc


def _lookup(loc: dict[str, tuple[str, str]], key: Any, fallback: str = "") -> tuple[str, str]:
    if not isinstance(key, str) or not key:
        return fallback, fallback
    zh, en = loc.get(key, ("", ""))
    return zh or en or fallback, en or fallback


def _lookup_first(loc: dict[str, tuple[str, str]], keys: list[Any], fallback: str = "") -> tuple[str, str]:
    best_en = ""
    for k in keys:
        if not isinstance(k, str) or not k:
            continue
        zh, en = loc.get(k, ("", ""))
        if _has_cjk(zh):
            return zh, en or best_en or fallback
        if zh and not best_en:
            best_en = zh
        if en and not best_en:
            best_en = en
    return best_en or fallback, best_en or fallback


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(str(val)))
    except Exception:
        return default


def _extract_stat_mods(block: dict[str, Any]) -> dict[str, int]:
    stat_keys = ("str", "dex", "con", "int", "spd", "cha", "lck", "shield", "hp", "mana")
    mods: dict[str, int] = {}
    sources = [block]
    if isinstance(block.get("stats"), dict):
        sources.append(block["stats"])
    for src in sources:
        for k in stat_keys:
            if k in src and not isinstance(src[k], (dict, list)):
                v = _to_int(src[k], 0)
                if v != 0:
                    mods[k] = mods.get(k, 0) + v
    return mods


def _is_cat_ability_file(rel_path: str) -> bool:
    name = rel_path.rsplit("/", 1)[-1].lower()
    if any(bad in name for bad in ("enemy", "boss", "monster", "npc", "test", "debug", "familiars")):
        return False
    return True


def _infer_class_from_ability_file(rel_path: str) -> str:
    stem = rel_path.rsplit("/", 1)[-1].replace(".gon", "").replace(".patch", "").lower()
    mapping = {
        "fighter_abilities": "Fighter",
        "hunter_abilities": "Hunter",
        "mage_abilities": "Mage",
        "tank_abilities": "Tank",
        "medic_abilities": "Medic",
        "thief_abilities": "Thief",
        "necromancer_abilities": "Necromancer",
        "butcher_abilities": "Butcher",
        "druid_abilities": "Druid",
        "tinkerer_abilities": "Tinkerer",
        "psychic_abilities": "Psychic",
        "monk_abilities": "Monk",
        "jester_abilities": "Jester",
        "colorless_abilities": "Colorless",
        "basic_attacks": "Basic",
        "move_abilities": "Move",
        "item_abilities": "Item",
    }
    if stem in mapping:
        return mapping[stem]
    for cls in CLASS_DEFINITIONS:
        if cls["id"].lower() in stem:
            return cls["id"]
    return "Other"


def build_catalog(
    gpak_path: Path | None = None,
    extra_csv: Path | None = None,
) -> dict[str, Any]:
    """Build complete catalog dict from `resources.gpak`."""
    gpak_path = gpak_path or find_default_gpak()

    gpak: GpakArchive | None = None
    source_mode = "empty_fallback"
    if gpak_path and gpak_path.is_file():
        try:
            gpak = GpakArchive(gpak_path)
            source_mode = "resources.gpak"
        except OSError:
            gpak = None

    loc = _load_translations(gpak=gpak, extra_csv=extra_csv)

    abilities: dict[str, dict[str, Any]] = {}
    passives: dict[str, dict[str, Any]] = {}
    disorders: dict[str, dict[str, Any]] = {}
    items: dict[str, dict[str, Any]] = {}
    mutations: dict[str, list[dict[str, Any]]] = {
        "body": [],
        "head": [],
        "tail": [],
        "legs": [],
        "eyes": [],
        "eyebrows": [],
        "ears": [],
        "mouth": [],
        "texture": [],
    }
    furniture: dict[str, dict[str, Any]] = {}

    def read_gon_sources(prefix: str) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if gpak is not None:
            for fn in sorted(gpak.list_files(prefix, ".gon")):
                out.append((fn, gpak.read_text(fn)))
        return out

    # 1. Abilities
    raw_ab_blocks: dict[str, tuple[str, dict[str, Any]]] = {}
    for fn, txt in read_gon_sources("data/abilities/"):
        if not _is_cat_ability_file(fn):
            continue
        parsed = parse_gon(txt)
        cls_hint = _infer_class_from_ability_file(fn)
        for ab_id, blk in parsed.items():
            if ab_id.startswith("__") or not isinstance(blk, dict):
                continue
            raw_ab_blocks[ab_id] = (cls_hint, blk)

    # Resolve variant_of + base abilities (deep-merge `meta` subblock)
    def _resolve_ab(ab_id: str, depth: int = 0) -> dict[str, Any]:
        cls_hint, blk = raw_ab_blocks[ab_id]
        merged: dict[str, Any] = {}
        parent_id = blk.get("variant_of")
        if isinstance(parent_id, str) and parent_id in raw_ab_blocks and depth < 4:
            merged.update(_resolve_ab(parent_id, depth + 1))
        prev_meta = merged.get("meta") if isinstance(merged.get("meta"), dict) else {}
        merged.update(blk)
        if isinstance(blk.get("meta"), dict) and prev_meta:
            merged["meta"] = {**prev_meta, **blk["meta"]}
        merged["_cls_hint"] = cls_hint
        return merged

    for ab_id in raw_ab_blocks:
        if "PLACEHOLDER" in ab_id.upper():
            continue
        blk = _resolve_ab(ab_id)
        cls_hint = blk.get("_cls_hint") or "Other"
        known_cat_classes = {c["id"] for c in CLASS_DEFINITIONS} | {"Basic", "Move"}
        if cls_hint in known_cat_classes:
            cls_name = str(cls_hint)
        elif str(blk.get("class") or "") in known_cat_classes:
            cls_name = str(blk["class"])
        elif cls_hint == "Item":
            cls_name = "Item"
        else:
            cls_name = "Other"
        if str(blk.get("class") or "") == "Enemy" or ab_id.startswith(("e_", "wp_", "cm_")):
            continue
        template = str(blk.get("template", ""))
        kind = "active"
        if template == "move" or blk.get("_cls_hint") == "Move" or ab_id == "DefaultMove":
            kind = "move"
        elif template in ("basic_attack", "melee_attack", "ranged_attack") or blk.get("_cls_hint") == "Basic" or ab_id.startswith("Basic"):
            kind = "basic"

        meta_blk = blk.get("meta") if isinstance(blk.get("meta"), dict) else {}
        base_ab_id = ab_id[:-1] if ab_id.endswith("2") and len(ab_id) > 1 else ab_id
        name_candidates = [
            blk.get("name"),
            meta_blk.get("name"),
            f"ABILITY_{ab_id.upper()}_NAME",
            f"ABLITY_{ab_id.upper()}_NAME",
            f"ABILITY_{base_ab_id.upper()}_NAME",
            f"ABLITY_{base_ab_id.upper()}_NAME",
        ]
        desc_candidates = [
            blk.get("desc"),
            meta_blk.get("desc"),
            f"ABILITY_{ab_id.upper()}_DESC",
            f"ABLITY_{ab_id.upper()}_DESC",
            f"ABILITY_{base_ab_id.upper()}_DESC",
        ]
        name_zh, name_en = _lookup_first(loc, name_candidates, ab_id)
        if ab_id in BASIC_MOVE_ZH and not _has_cjk(name_zh):
            name_zh = BASIC_MOVE_ZH[ab_id]
        if ab_id.endswith("2") and _has_cjk(name_zh) and not name_zh.endswith("+"):
            name_zh = f"{name_zh}+"
        desc_zh, desc_en = _lookup_first(loc, desc_candidates, "")

        # Mana cost inside `cost { mana X }`
        mana = None
        if isinstance(blk.get("cost"), dict) and "mana" in blk["cost"]:
            mana = _to_int(blk["cost"]["mana"], 0)
        elif "mana_cost" in blk:
            mana = _to_int(blk["mana_cost"], 0)

        abilities[ab_id] = {
            "id": ab_id,
            "name_zh": name_zh,
            "name_en": name_en,
            "desc_zh": desc_zh,
            "desc_en": desc_en,
            "class": cls_name,
            "kind": kind,
            "mana": mana,
            "upgraded": ab_id.endswith("2"),
        }

        # Check inline `2 { ... }` upgraded variant (common in Mewgenics GON!)
        v2 = blk.get("2")
        if isinstance(v2, dict) and not ab_id.endswith("2") and kind == "active":
            up_id = f"{ab_id}2"
            if up_id not in raw_ab_blocks:
                v2_meta = v2.get("meta") if isinstance(v2.get("meta"), dict) else {}
                n2_zh, n2_en = _lookup_first(
                    loc,
                    [v2.get("name"), v2_meta.get("name"), f"ABILITY_{ab_id.upper()}2_NAME", *name_candidates],
                    f"{name_zh}+",
                )
                if _has_cjk(name_zh) and not _has_cjk(n2_zh):
                    n2_zh = name_zh
                if not n2_zh.endswith("+"):
                    n2_zh = f"{n2_zh}+"
                if not n2_en.endswith("+"):
                    n2_en = f"{n2_en}+"
                d2_zh, d2_en = _lookup_first(
                    loc,
                    [v2.get("desc"), v2_meta.get("desc"), f"ABILITY_{ab_id.upper()}2_DESC", f"ABLITY_{ab_id.upper()}2_DESC", *desc_candidates],
                    desc_zh,
                )
                m2 = mana
                if isinstance(v2.get("cost"), dict) and "mana" in v2["cost"]:
                    m2 = _to_int(v2["cost"]["mana"], 0)
                abilities[up_id] = {
                    "id": up_id,
                    "name_zh": n2_zh,
                    "name_en": n2_en,
                    "desc_zh": d2_zh,
                    "desc_en": d2_en,
                    "class": cls_name,
                    "kind": "active",
                    "mana": m2,
                    "upgraded": True,
                }

    # 2. Passives & Disorders
    passive_sources = read_gon_sources("data/passives/")
    for fn, txt in passive_sources:
        is_dis_file = "disorder" in fn.lower()
        parsed = parse_gon(txt)
        for pid, blk in parsed.items():
            if pid.startswith("__") or "PLACEHOLDER" in pid.upper() or not isinstance(blk, dict):
                continue
            cls_name = str(blk.get("class") or ("Disorder" if is_dis_file else "Colorless"))
            is_dis = is_dis_file or cls_name.lower() == "disorder"
            default_prefix = "DISORDER" if is_dis else "PASSIVE"
            name_key = blk.get("name") or f"{default_prefix}_{pid.upper()}_NAME"
            desc_key = blk.get("desc") or f"{default_prefix}_{pid.upper()}_DESC"
            name_zh, name_en = _lookup(loc, name_key, pid)
            desc_zh, desc_en = _lookup(loc, desc_key, "")

            # Collect tier 1/2/3 descriptions
            tiers: dict[str, str] = {}
            max_tier = 1
            for t in ("1", "2", "3"):
                if isinstance(blk.get(t), dict):
                    max_tier = max(max_tier, int(t))
                    t_dk = blk[t].get("desc") or f"{default_prefix}_{pid.upper()}{'' if t == '1' else t}_DESC"
                    t_zh, _ = _lookup(loc, t_dk, desc_zh)
                    tiers[t] = t_zh
            if not tiers and desc_zh:
                tiers["1"] = desc_zh
            # Also check PASSIVE_X2_DESC
            if not is_dis and "2" not in tiers:
                t2_zh, _ = _lookup(loc, f"PASSIVE_{pid.upper()}2_DESC", "")
                if t2_zh:
                    tiers["2"] = t2_zh
                    max_tier = 2

            entry = {
                "id": pid,
                "name_zh": name_zh,
                "name_en": name_en,
                "desc_zh": tiers.get("1") or desc_zh,
                "desc_en": desc_en,
                "tiers": tiers,
                "max_tier": max_tier,
                "class": cls_name,
            }
            if is_dis:
                disorders[pid] = entry
            else:
                passives[pid] = entry

    # 3. Items
    item_sources = read_gon_sources("data/items/")
    raw_item_blocks: dict[str, tuple[str, dict[str, Any]]] = {}
    for fn, txt in item_sources:
        fname = fn.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower()
        if "setbonuses" in fname or "set_bonuses" in fname or "pools" in fname:
            continue
        parsed = parse_gon(txt)
        for iid, blk in parsed.items():
            if iid.startswith("__") or not isinstance(blk, dict):
                continue
            # Ignore non-item bonus definitions lacking name/kind/variant_of/durability
            if not any(k in blk for k in ("kind", "name", "variant_of", "ability", "durability", "consumable")):
                continue
            raw_item_blocks[iid] = (fname, blk)

    def _resolve_item(iid: str, depth: int = 0) -> tuple[str, dict[str, Any]]:
        fname, blk = raw_item_blocks[iid]
        merged: dict[str, Any] = {}
        parent_id = blk.get("variant_of")
        if isinstance(parent_id, str) and parent_id in raw_item_blocks and depth < 4:
            _, p_blk = _resolve_item(parent_id, depth + 1)
            merged.update(p_blk)
        merged.update(blk)
        return fname, merged

    for iid in raw_item_blocks:
        fname, blk = _resolve_item(iid)
        kind = str(blk.get("kind") or "").lower()
        if not kind:
            for k_guess in ("head", "face", "neck", "weapon", "trinket"):
                if k_guess in fname:
                    kind = k_guess
                    break
        if not kind:
            kind = "trinket"
        is_consumable = str(blk.get("consumable", "")).lower() == "true" or "consumables" in fname
        is_parasite = "parasite" in fname or str(blk.get("cursed", "")).lower() == "true"
        is_cursed = "cursed" in fname or str(blk.get("cursed", "")).lower() == "true"
        is_quest = "quest" in fname
        rarity = str(blk.get("rarity") or "common")
        charges = _to_int(blk.get("durability"), -1) if is_consumable else -1
        if isinstance(blk.get("durability"), list) and is_consumable:
            charges = _to_int(blk["durability"][-1], 1)
        aux = _to_int(blk.get("aux"), 0)

        base_iid = iid.replace("_Terminator", "").replace("_Fixed", "")
        name_zh, name_en = _lookup_first(
            loc,
            [
                blk.get("name"),
                f"ITEM_{iid.upper()}_NAME",
                f"ARMOR_{iid.upper()}_NAME",
                f"ITEM_{base_iid.upper()}_NAME",
                f"ARMOR_{base_iid.upper()}_NAME",
            ],
            iid,
        )
        if iid.endswith("_Terminator") and _has_cjk(name_zh) and "强化" not in name_zh:
            name_zh = f"{name_zh}（终结者强化）"
        desc_zh, desc_en = _lookup_first(
            loc,
            [
                blk.get("desc"),
                f"ITEM_{iid.upper()}_DESC",
                f"ARMOR_{iid.upper()}_DESC",
                f"ITEM_{base_iid.upper()}_DESC",
                f"ARMOR_{base_iid.upper()}_DESC",
            ],
            "",
        )

        set_val = blk.get("set", [])
        if isinstance(set_val, str):
            sets = [set_val]
        elif isinstance(set_val, list):
            sets = [str(s) for s in set_val]
        else:
            sets = []

        items[iid] = {
            "id": iid,
            "name_zh": name_zh,
            "name_en": name_en,
            "desc_zh": desc_zh,
            "desc_en": desc_en,
            "kind": kind,
            "rarity": rarity,
            "consumable": is_consumable,
            "parasite": is_parasite,
            "cursed": is_cursed,
            "quest": is_quest,
            "charges": charges,
            "aux": aux,
            "sets": sets,
            "stats": _extract_stat_mods(blk),
        }

    # 4. Mutations
    mut_sources = read_gon_sources("data/mutations/")
    for fn, txt in mut_sources:
        slot = fn.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].split(".")[0].lower()
        if slot not in mutations:
            continue
        hints = _extract_head_comments(txt)
        parsed = parse_gon(txt)
        slot_block = parsed.get(slot, parsed)
        if not isinstance(slot_block, dict):
            continue
        inner_hints = slot_block.get("__comments__", {}) if isinstance(slot_block.get("__comments__"), dict) else {}
        for mid_str, blk in slot_block.items():
            if mid_str.startswith("__") or not mid_str.lstrip("-").isdigit() or not isinstance(blk, dict):
                continue
            mid = int(mid_str)
            comment_name = inner_hints.get(mid_str) or hints.get(mid_str) or f"{slot} #{mid}"
            desc_key = blk.get("desc") or f"MUTATION_{slot.upper()}_{mid}_DESC"
            desc_zh, desc_en = _lookup(loc, desc_key, "")
            stats = _extract_stat_mods(blk)
            # Determine polarity: negative if any stat < 0 or birth defect (>=700) without pure upside
            has_neg_stat = any(v < 0 for v in stats.values())
            has_pos_stat = any(v > 0 for v in stats.values())
            is_defect = mid >= 700 or "defect" in comment_name.lower() or "miss" in desc_en.lower()
            is_negative = has_neg_stat or (is_defect and not has_pos_stat)
            mutations[slot].append(
                {
                    "id": mid,
                    "slot": slot,
                    "name": comment_name,
                    "name_zh": _translate_mutation_name(slot, mid, comment_name, stats, desc_zh),
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "stats": stats,
                    "is_negative": is_negative,
                    "is_defect": is_defect,
                }
            )
        mutations[slot].sort(key=lambda x: x["id"])

    # 5. Furniture
    furn_sources: list[tuple[str, str]] = []
    if gpak is not None and "data/furniture_effects.gon" in gpak.entries:
        furn_sources = [("data/furniture_effects.gon", gpak.read_text("data/furniture_effects.gon"))]

    furn_stat_keys = (
        "Comfort",
        "Appeal",
        "Health",
        "Evolution",
        "Stimulation",
        "FoodStorage",
        "BreedSuppression",
        "FightBonusRewards",
        "FightRisk",
    )
    for _, txt in furn_sources:
        parsed = parse_gon(txt)
        for fid, blk in parsed.items():
            if fid.startswith("__") or not isinstance(blk, dict):
                continue
            if str(blk.get("removed", "")).lower() == "true":
                continue
            name_key = blk.get("name") or f"FURNITURE_NAME_{fid.upper()}"
            desc_key = blk.get("desc") or f"FURNITURE_DESC_{fid.upper()}"
            name_zh, name_en = _lookup(loc, name_key, fid)
            desc_zh, desc_en = _lookup(loc, desc_key, "")
            stats: dict[str, int] = {}
            for sk in furn_stat_keys:
                if sk in blk:
                    v = _to_int(blk[sk], 0)
                    if v != 0:
                        stats[sk] = v
            furniture[fid] = {
                "id": fid,
                "name_zh": name_zh,
                "name_en": name_en,
                "desc_zh": desc_zh,
                "desc_en": desc_en,
                "set": str(blk.get("set", "")),
                "special": str(blk.get("special", "")).lower() == "true",
                "stats": stats,
            }

    # 6. Fallback seed from localization table if gpak was unavailable for abilities/passives
    if not abilities and loc:
        for k, (zh, en) in loc.items():
            if k.startswith("ABILITY_") and k.endswith("_NAME"):
                core = k[len("ABILITY_") : -len("_NAME")]
                pid = "".join(w.capitalize() for w in core.split("_"))
                dk = f"ABILITY_{core}_DESC"
                dz, de = loc.get(dk, ("", ""))
                abilities[pid] = {
                    "id": pid,
                    "name_zh": zh or en or pid,
                    "name_en": en or pid,
                    "desc_zh": dz,
                    "desc_en": de,
                    "class": "Colorless",
                    "kind": "active",
                    "mana": None,
                    "upgraded": pid.endswith("2"),
                }

    if not passives and loc:
        for k, (zh, en) in loc.items():
            if k.startswith("PASSIVE_") and k.endswith("_NAME"):
                core = k[len("PASSIVE_") : -len("_NAME")]
                pid = "".join(w.capitalize() for w in core.split("_"))
                dz, de = loc.get(f"PASSIVE_{core}_DESC", ("", ""))
                passives[pid] = {
                    "id": pid,
                    "name_zh": zh or en or pid,
                    "name_en": en or pid,
                    "desc_zh": dz,
                    "desc_en": de,
                    "tiers": {"1": dz} if dz else {},
                    "max_tier": 2 if f"PASSIVE_{core}2_DESC" in loc else 1,
                    "class": "Colorless",
                }

    # 7. Extract official vanilla rollable pools from data/classes/*.gon
    rollable_pools: dict[str, dict[str, list[str]]] = {}
    class_sources = read_gon_sources("data/classes/")
    for _, txt in class_sources:
        parsed_cls = parse_gon(txt)
        for cid, blk in parsed_cls.items():
            if cid.startswith("__") or not isinstance(blk, dict):
                continue
            if cid not in {c["id"] for c in CLASS_DEFINITIONS}:
                continue
            raw_attacks = blk.get("attack_pool") or []
            raw_moves = blk.get("move_pool") or ["DefaultMove"]
            raw_abils = blk.get("ability_pool") or []
            raw_pas = blk.get("passive_pool") or []

            def _clean_list(items: Any, valid_set: dict[str, Any]) -> list[str]:
                if not isinstance(items, list):
                    items = [items] if isinstance(items, str) else []
                seen: set[str] = set()
                out: list[str] = []
                for x in items:
                    sx = str(x)
                    if sx in valid_set and sx not in seen and "PLACEHOLDER" not in sx.upper():
                        seen.add(sx)
                        out.append(sx)
                return out

            attacks = _clean_list(raw_attacks, abilities)
            if not attacks:
                fallback_basic = next((c["basic"] for c in CLASS_DEFINITIONS if c["id"] == cid), "BasicShortLobbed")
                if fallback_basic in abilities:
                    attacks = [fallback_basic]
            moves = _clean_list(raw_moves, abilities) or ["DefaultMove"]
            abil_pool = _clean_list(raw_abils, abilities)
            pas_pool = _clean_list(raw_pas, passives)

            rollable_pools[cid] = {
                "attacks": attacks,
                "moves": moves,
                "abilities": abil_pool,
                "passives": pas_pool,
            }

    # Ensure every class has a pool even in fallback mode without gpak
    for cdef in CLASS_DEFINITIONS:
        cid = cdef["id"]
        if cid not in rollable_pools:
            rollable_pools[cid] = {
                "attacks": [cdef["basic"]] if cdef["basic"] in abilities else ["BasicShortLobbed"],
                "moves": ["DefaultMove"] if "DefaultMove" in abilities else [],
                "abilities": [
                    a["id"]
                    for a in abilities.values()
                    if a["class"] == cid and a["kind"] == "active" and not a["upgraded"]
                ],
                "passives": [p["id"] for p in passives.values() if p["class"] == cid],
            }

    # Tag `rollable: bool` on every ability & passive entry
    rollable_ab_set: set[str] = set()
    rollable_pa_set: set[str] = set()
    for pool in rollable_pools.values():
        for aid in pool["abilities"] + pool["attacks"] + pool["moves"]:
            rollable_ab_set.add(aid)
            if f"{aid}2" in abilities:
                rollable_ab_set.add(f"{aid}2")
        for pid in pool["passives"]:
            rollable_pa_set.add(pid)

    for aid, aobj in abilities.items():
        aobj["rollable"] = aid in rollable_ab_set
    for pid, pobj in passives.items():
        pobj["rollable"] = pid in rollable_pa_set

    # 8. Official cat random name pools from data/catnames_*.txt
    cat_names: dict[str, dict[str, list[str]]] = {
        "zh": {"male": [], "female": [], "neutral": []},
        "en": {"male": [], "female": [], "neutral": []},
    }
    name_file_map = (
        ("zh", "male", "data/catnames_male_zh-cn.txt"),
        ("zh", "female", "data/catnames_female_zh-cn.txt"),
        ("zh", "neutral", "data/catnames_neutral_zh-cn.txt"),
        ("en", "male", "data/catnames_male_en.txt"),
        ("en", "female", "data/catnames_female_en.txt"),
        ("en", "neutral", "data/catnames_neutral_en.txt"),
    )
    if gpak is not None:
        for lang_key, gender_key, rel_fn in name_file_map:
            if rel_fn not in gpak.entries:
                continue
            seen_names: set[str] = set()
            cleaned_names: list[str] = []
            for raw_line in gpak.read_text(rel_fn).splitlines():
                nm = _clean_loc_text(raw_line)
                if nm and nm not in seen_names:
                    seen_names.add(nm)
                    cleaned_names.append(nm)
            cat_names[lang_key][gender_key] = cleaned_names

    catalog = {
        "meta": {
            "source": source_mode,
            "counts": {
                "classes": len(CLASS_DEFINITIONS),
                "abilities": len(abilities),
                "passives": len(passives),
                "disorders": len(disorders),
                "items": len(items),
                "mutations": sum(len(v) for v in mutations.values()),
                "furniture": len(furniture),
                "rollable_abilities": len(rollable_ab_set),
                "rollable_passives": len(rollable_pa_set),
                "cat_names_zh": sum(len(v) for v in cat_names["zh"].values()),
                "cat_names_en": sum(len(v) for v in cat_names["en"].values()),
            },
        },
        "classes": CLASS_DEFINITIONS,
        "rollable_pools": rollable_pools,
        "cat_names": cat_names,
        "areas": AREA_FLAGS,
        "house_upgrades": HOUSE_UPGRADES,
        "tink_flags": TINK_INFO_FLAGS,
        "abilities": sorted(abilities.values(), key=lambda x: (x["class"], x["kind"], x["id"])),
        "passives": sorted(passives.values(), key=lambda x: (x["class"], x["id"])),
        "disorders": sorted(disorders.values(), key=lambda x: x["id"]),
        "items": sorted(items.values(), key=lambda x: (x["kind"], x["consumable"], x["id"])),
        "mutations": mutations,
        "furniture": sorted(furniture.values(), key=lambda x: (not x["special"], x["set"], x["id"])),
    }
    return catalog


def ensure_catalog(catalog_path: Path | None = None) -> dict[str, Any]:
    path = catalog_path or DEFAULT_CATALOG_PATH
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    cat = build_catalog()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
    return cat


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Build Mewgenics Chinese+English game catalog JSON")
    parser.add_argument("--gpak", type=Path, default=None, help="Path to Mewgenics resources.gpak")
    parser.add_argument("--extra-csv", type=Path, default=None, help="Optional extra localization CSV override")
    parser.add_argument("--out", type=Path, default=DEFAULT_CATALOG_PATH)
    args = parser.parse_args()

    cat = build_catalog(gpak_path=args.gpak, extra_csv=args.extra_csv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {args.out} ({cat['meta']['source']}):", json.dumps(cat["meta"]["counts"], ensure_ascii=False))
