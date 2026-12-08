# 喵喵的结合 存档修改器 · 维护与二次开发指南 (`MAINTENANCE.md`)

本文档面向后续接手维护或扩展本项目的开发者，完整说明项目架构、`.sav` 二进制存档结构、图鉴提取流水线、前后端通信协议、测试方法、打包发布流程以及游戏大版本更新时的适配指南。

---

## 1. 目录结构与模块职责

```text
MewgenicsSaveEditor/
├── core/
│   ├── __init__.py
│   ├── binary_io.py        # 小端序读写基元 BinReader / BinWriter (str / u16str / 整数 / 浮点)
│   ├── lz4_block.py        # 纯 Python LZ4 Raw Block 编解码器 (无第三方依赖)
│   ├── cat_codec.py        # 猫咪二进制编解码 (CatRecord / ItemRecord / .mewcat 导入导出 / 变异槽位操作)
│   ├── files_codec.py      # 房屋/解锁/仓库/家具/家谱树(SwissTable)二进制编解码
│   ├── gpak_catalog.py     # resources.gpak 读取器、GON 解析器、汉化词表合并、rollable_pools 提取
│   └── save_manager.py     # 存档扫描、全量加载、原子校验写入、备份还原、6大快捷方案、流派配装、随机技能
├── data/
│   └── catalog.json        # 离线全中文+英文游戏图鉴与原版可随机技能池 (由 gpak_catalog.py 生成)
├── tests/
│   ├── test_codec.py       # 真实存档无损往返测试、LZ4 边界测试、快捷方案/家谱树/随机技能测试
│   └── test_http_api.py    # 内存级 HTTP Handler 全流程集成测试
├── web/
│   ├── index.html          # 单页外壳与原生 <dialog> 弹窗结构
│   ├── styles.css          # 离线战术手账风 CSS（无外链字体/CDN）
│   └── js/
│       ├── api.js          # REST API 封装
│       ├── state.js        # 响应式全局状态、改动 Diff、BBCode 渲染、中文映射表
│       ├── picker_modal.js # 全图鉴模糊搜索弹窗 (支持仅看原版可随机技能/正面变异筛选)
│       ├── quick_hub.js    # ⚡ 爽打战棋快捷中心 (6大一键方案)
│       ├── cat_editor.js   # 🐱 猫咪编队与 BD 工坊 (属性/技能/随机/装备/14部位变异)
│       ├── inventory_view.js # 🎒 仓库/背包/垃圾桶管理
│       ├── furniture_view.js # 🏠 家具摆放与房间属性汇总
│       ├── world_view.js   # 🌍 资源、职业/地图解锁、Tink信息、底层 properties 与 gpaks 同步
│       └── app.js          # 应用入口、侧边栏存档列表、拖放上传、保存Diff确认与备份还原
├── server.py               # ThreadingHTTPServer 本地后端 (支持 PyInstaller _MEIPASS 路径)
├── 启动喵喵存档修改器.bat   # Windows 纯 ASCII+CRLF 一键启动脚本
├── build_exe.bat           # PyInstaller 单文件 exe 打包脚本
├── README.md               # 玩家使用说明
└── MAINTENANCE.md          # 本维护文档
```

---

## 2. `.sav` 存档底层格式与安全约束

Mewgenics 的主存档文件（如 `%APPDATA%\Glaiel Games\Mewgenics\<SteamID>\saves\steamcampaign01.sav`）本质是一个 **SQLite 3 数据库（STRICT 表）**。

### 2.1 SQLite 表结构
| 表名 | Schema | 说明 |
| :--- | :--- | :--- |
| `cats` | `(key INTEGER PRIMARY KEY, data BLOB)` | 每只猫一行；`data` 为 `<I uncompressed_size` + **LZ4 Raw Block** |
| `furniture` | `(key INTEGER PRIMARY KEY, data BLOB)` | 每件已摆放家具一行（未压缩二进制） |
| `files` | `(key TEXT PRIMARY KEY, data BLOB)` | 各类系统二进制块：`house_state`、`house_unlocks`、`inventory_storage`、`inventory_backpack`、`inventory_trash`、`unlocks`、`save_file_cat`、`pedigree`、`npc_progress`、`tutorial_tokens`、`name_gen_history_w`；冒险途中额外存在 `adventure_state`、`chapter_map`、`trollengine_state` |
| `properties` | `(key TEXT PRIMARY KEY, data ANY)` | 全局键值（`house_gold`、`house_food`、`current_day`、`blank_collars`、`on_adventure`、`savescumlocation`、`mapflag_*`、`catinfo_unlock_*` 等） |
| `winning_teams` | `(key INTEGER PRIMARY KEY, data BLOB)` | 通关队伍记录 |

### 2.2 基础编码原语（小端序）
- `str`: `<Q byte_len` + UTF-8 字节串。
- `u16str`: `<Q char_count` + UTF-16LE 字节串（`char_count * 2` 字节）。

### 2.3 LZ4 Raw Block 压缩关键约束 (`core/lz4_block.py`)
游戏 C++ 侧使用 `LZ4_decompress_safe` 读取 `cats.data[4:]`，**纯 Python 压缩器必须严格遵守以下规范，否则游戏读档会报错**：
- `MINMATCH = 4`
- `MFLIMIT = 12`（倒数 12 字节内不再开启新匹配）
- `LASTLITERALS = 5`（末尾必须保留至少 5 字节纯字面量，`match_end_limit = n - 5`）
- `1 <= offset <= 65535`（`MAX_DISTANCE = 65535`）
- `cats.data` 前 4 字节必须是 `<I len(raw)`。

### 2.4 `cats` 二进制结构 (`core/cat_codec.py`)
按顺序依次序列化（`save_file_cat` 与解压后的 `cats.data` 完全同构）：
1. `<I ver`（当前游戏版本为 `19`）
2. `<Q uid`（64 位唯一 ID）
3. `u16str name`（猫名）、`str name_tag`（手动标记符号）
4. `<I sex1`、`<I sex2`（`0`=公，`1`=母，`2`=双性）
5. `<Q flags` 位掩码：
   - `bit 0 (0x000001)`：`FLAG_IN_HOUSE`（在屋中）
   - `bit 1 (0x000002)`：`FLAG_RETIRED`（退休，清除后可重新出战）
   - `bit 5 (0x000020)`：`FLAG_DEAD`（阵亡）
   - `bits 11..18 (0x07F800)`：`FLAG_DONATED_MASK`（捐献给 NPC）
   - `bit 19 (0x080000)`：`FLAG_ON_ADVENTURE`（正在冒险）
   - **重要**：其余未知 bit 必须按原样保留。
6. `str breed`（默认 `"None"`）、`<i unk_i`（`1`）
7. `personality`（8 × 8B = 64 字节）：`<d d0, <d d1, <q lover_uid (-1), <d lover_aff, <d d4, <q hater_uid (-1), <d hater_aff, <d d7`
8. `appearance`（`<75i` = 300 字节）：
   - `app[0]`：毛皮纹理 ID（`>= 300` 表示毛皮变异）
   - `app[1]`：调色盘，`app[2]`：花纹（`-1` 无）
   - `app[3..72]`：14 个解剖部位，每个占 5 个 `int32` `[part_id, texture_override, unk2, unk3, unk4]`，顺序固定为：
     `0:body, 1:head, 2:tail, 3:leg1, 4:leg2, 5:leg3, 6:leg4, 7:eye_l, 8:eye_r, 9:eyebrow_l, 10:eyebrow_r, 11:ear_l, 12:ear_r, 13:mouth`
   - `app[73]`, `app[74]`：细节变体。
   - **变异一致性规则**：修改某部位变异 `m >= 300` 或 `-2` 时，必须同时把该槽 `texture_override` 设为当前 `app[0]`；还原为正常部位时需写回安全默认部位 ID（见 `DEFAULT_NORMAL_PARTS`）。
9. `str voice`、`<d pitch`
10. `base_stats[7]`、`level_stats[7]`、`injury_stats[7]`（顺序：`STR, DEX, CON, INT, SPD, CHA, LUCK`）
11. `str injury_name`（**健康状态必须为全小写 `"none"`**）
12. `<i current_hp`（在屋满血哨兵值为 `0x3FFFFFFF`）、`combat6`（6 字节）、`<I status_count` + `(str effect, <i value)` 列表
13. `abilities[10]`：`[0]` 移动（默认 `"DefaultMove"`）、`[1]` 普攻、`[2..5]` 4 个主动技能、`[6..9]` 4 个遗传备选技能。**空槽位必须写 `"None"`（首字母大写）**。
14. `passives[4]`：4 对 `(str id, <i tier)`，`[0..1]` 被动（Tier 1~2），`[2..3]` 精神失调（Tier 1~3）。**空槽位必须写 `("None", 1)`**。
15. `items[5]`：`ItemRecord` 列表（`[0]=head, [1]=face, [2]=neck, [3]=weapon, [4]=trinket`）。
16. `str cat_class`（14 职业 ID 之一：`Colorless`、`Fighter`、`Hunter`、`Mage`、`Tank`、`Medic`、`Thief`、`Necromancer`、`Butcher`、`Druid`、`Tinkerer`、`Psychic`、`Monk`、`Jester`）
17. `tail`（固定 115 字节原始切片，按偏移就地修补以保留未知字段）：
    - `+0x00 (<i)`：`level`
    - `+0x04 (<d)`：`inbreeding`（近亲系数，`0.0` 为纯洁）
    - `+0x0c (<q)`：`birthday`（出生天数，`年龄 = current_day - birthday`）
    - `+0x14 (<q)`：`deathday`（存活时必须为 `-1`）
    - `+0x28 (<Q)`：`areas_cleared_mask`
    - `+0x30 (<B)`：`adventures_count`，`+0x31 (<B)`：`zones_cleared_count`

### 2.5 其他关键表 & 防坑规则 (`core/files_codec.py`)
- **`pedigree` 键碰撞规则**：已被删除/丢弃的猫咪键仍保留在 `pedigree` 哈希表（`absl::flat_hash_map` / SwissTable 序列化）中。因此新建或克隆猫咪分配 `new_key` 时，**必须大于 `max(cats.key)` 和 `max(pedigree_keys)`**，否则新猫会错误继承已删猫的父母或引发异常。
- **`pedigree` 安全清零**：如需清除父母血缘，直接在 SwissTable 第一段的空/满槽控制位中定位 `(ctrl[i] & 0x80) == 0` 且 `cat_key in target_keys` 的条目，原地把 `(parent_a, parent_b)` 覆写为 `(-1, -1)`，**不要改变哈希表容量与槽位顺序**。
- **原子保存 (`save_manager.py::apply_and_save`)**：写入前必定先在同目录 `editor_backups/` 备份原文件 → 写入临时 `.tmp_save_*.sav` → 执行 `PRAGMA integrity_check` 并全量回读每只猫和核心 `files` 记录 → 最后通过 `os.replace` 原子替换。

---

## 3. 图鉴提取流水线与随机技能池 (`core/gpak_catalog.py`)

`data/catalog.json` 是离线自包含的，朋友运行打包版时**不需要安装游戏本体的 `resources.gpak` 也能工作**。如需在游戏更新后刷新图鉴：

1. `.gpak` 容器格式：`<I file_count` + `file_count` 个索引项 `(<H path_len, utf8 path, <I size)` + 连续拼接的文件原始内容。
2. GON 解析器 `parse_gon` 支持 `//` 行注释、`/* */` 块注释、`{}` 嵌套块、`[]` 数组、`.overwrite`/`.merge`/`.append` Patch 后缀以及 `variant_of` 继承链与 `meta` 子块合并。
3. **原版可随机技能池 (`rollable_pools`)**：
   - 从 `data/classes/classes.gon` 和 `data/classes/advanced_classes.gon` 直接读取每个职业的官方 `attack_pool`、`move_pool`、`ability_pool`、`passive_pool`（各主职业 50 主动 / 25 被动，`Colorless` 108 主动 / 64 被动，`Jester` 在随机时按原版机制聚合全职业池）。
   - 所有不在任何职业池中的调试技能（`test_abilities.gon`）、Boss 技能、废弃技能（如 `HolyBlood`）或机制派生子动作（如 `BowlDash`、`Indigestion_Fart`、`ControlPlantsPartTwo`）都会被标记为 `rollable: false`，绝不会被 `randomize_cat_skills` 随到。
4. **汉化与图鉴提取逻辑**：
   - `resources.gpak` 内置的 `data/text/combined.csv` 原生包含 `en` 与官方简体中文 `zh-cn` 列，本工具直接读取官方 `zh-cn` 列，无需任何第三方社区汉化包。
   - 游戏本体 `zh-cn` 文本中插有用于引擎换行的零宽空格 `\u200b`，加载时通过 `_clean_loc_text()` 自动剥离，确保前端搜索框精准匹配。
   - 同时保留 `BASIC_MOVE_ZH` 与 `_translate_mutation_name` 对极少数底层移动/变异关键字的兜底中文映射，以及可选 `--extra-csv` 覆盖参数。

刷新命令（会自动探测常见 Steam 安装目录，也可用 `--gpak` 显式指定）：
```bash
python core/gpak_catalog.py --gpak "<你的Steam库>\steamapps\common\Mewgenics\resources.gpak"
```

---

## 4. 游戏版本更新维护手册

当游戏官方发布大补丁后，按以下顺序排查与升级：

1. **先用只读测试验证旧档与新档兼容性**：
   - 将更新后的真实 `.sav` 复制到临时目录，跑 `tests/test_codec.py` 中的 `parse_cat` / `serialize_cat` 往返比对。
   - 若 `parse_cat` 抛出 `EOFError`、`Unreasonable string length` 或 `tail` 长度不再是 `115`：
     - 用 Python 解压 `cats.data`（前 4 字节为 `<I ulen`，之后调用 `lz4_decompress_block`），检查 `cat.ver` 是否从 `19` 升级（如 `20`），并在十六进制转储中对照定位新增字段位置（通常在 `tail` 或 `ItemRecord` 中增加新版本号分支 `if ver >= 20:`）。
2. **新增了职业 / 技能 / 被动 / 装备 / 变异 / 家具**：
   - 重新运行 `python core/gpak_catalog.py` 读取新版 `resources.gpak`（如有新职业，将其加入 `CLASS_DEFINITIONS` 与 `AREA_FLAGS` / `HOUSE_UPGRADES`）。
   - 检查新技能/物品在官方 `combined.csv` (`zh-cn`) 中的词条是否已覆盖，未收录的底层条目可补充到 `BASIC_MOVE_ZH` 或 `MUTATION_KEYWORD_ZH`。
3. **验证全部单元测试**：
   ```powershell
   # 默认使用内置自包含虚拟存档运行测试
   python -m unittest discover -s tests -v

   # 可选：指定真实存档目录运行全量字节级往返回归
   $env:MEWGENICS_TEST_SAVE_DIR = "$env:APPDATA\Glaiel Games\Mewgenics\<你的SteamID>\saves"
   python -m unittest discover -s tests -v
   ```

---

## 5. 测试与打包发布

### 5.1 自动化测试与前端校验
```powershell
# 1. 前端全部 ES 模块语法校验
Get-ChildItem web\js\*.js | ForEach-Object { node --check $_.FullName }

# 2. 后端全量单测 + 内存级 HTTP 接口全流程测试
python -m unittest discover -s tests -v
```

### 5.2 PyInstaller 单文件打包与批处理踩坑提示
- `server.py` 已兼容 PyInstaller 的 `sys.frozen` 与 `sys._MEIPASS` 路径解析：`web/` 与 `data/catalog.json` 从解包临时目录读取，上传缓存写入可执行文件同级 `uploaded_saves/`。
- 运行 `build_exe.bat` 即可生成单文件 `dist\MewgenicsSaveEditor.exe` 并同步更新 `release\` 试用发布包。
- **Windows `.bat` 编码踩坑**：`cmd.exe` 在批处理文件含 **LF 换行 + UTF-8 多字节中文 + `chcp 65001`** 时会发生字节偏移寻址错乱，把下一行命令从中间截断报错。因此项目中所有 `.bat` 脚本**必须保持纯 ASCII + CRLF（`\r\n`）**。
