/** Central store, catalog lookup indices, BBCode formatter, and save diff helper. */

export const STAT_LABELS = [
  { key: "str", short: "力量", en: "STR" },
  { key: "dex", short: "敏捷", en: "DEX" },
  { key: "con", short: "体质", en: "CON" },
  { key: "int", short: "智力", en: "INT" },
  { key: "spd", short: "速度", en: "SPD" },
  { key: "cha", short: "魅力", en: "CHA" },
  { key: "lck", short: "幸运", en: "LCK" },
];

export const ROOM_LABELS = {
  Floor1_Large: "一楼大厅",
  Attic: "阁楼",
  Floor1_Small: "一楼小室",
  Floor2_Large: "二楼大室",
  Floor2_Small: "二楼小室",
};

const CLASS_EXTRA_ZH = {
  Basic: "普攻",
  Move: "移动",
  Item: "物品技能",
  Other: "特殊技能",
  Disorder: "失调",
};

const ITEM_KIND_ZH = {
  head: "头部",
  face: "面部",
  neck: "颈部",
  weapon: "武器",
  trinket: "饰品",
  consumable: "消耗品",
  modifier: "特殊",
};

const STAT_ZH = {
  str: "力量",
  dex: "敏捷",
  con: "体质",
  int: "智力",
  spd: "速度",
  cha: "魅力",
  lck: "幸运",
  shield: "护盾",
  hp: "生命",
  mana: "法力",
};

const FURN_STAT_ZH = {
  Comfort: "舒适",
  Appeal: "魅力",
  Health: "健康",
  Evolution: "进化",
  Stimulation: "刺激",
  FoodStorage: "储粮上限",
  BreedSuppression: "压制繁殖",
  FightBonusRewards: "战斗奖励",
  FightRisk: "冲突风险",
};

export function classZh(id) {
  if (!id) return "未知";
  const c = store.idx.classes.get(id);
  if (c?.name_zh) return c.name_zh;
  return CLASS_EXTRA_ZH[id] || id;
}

export function itemKindZh(kind) {
  return ITEM_KIND_ZH[kind] || kind || "物品";
}

export function statZh(k) {
  return STAT_ZH[k?.toLowerCase?.() || k] || k;
}

export function furnStatZh(k) {
  return FURN_STAT_ZH[k] || k;
}

export function formatStatsZh(stats) {
  if (!stats) return "";
  return Object.entries(stats)
    .map(([k, v]) => `${statZh(k)} ${v > 0 ? "+" + v : v}`)
    .join(" / ");
}

export const FLAG_BITS = {
  IN_HOUSE: 1 << 0,
  RETIRED: 1 << 1,
  DEAD: 1 << 5,
  DONATED_MASK: 0x07f800,
  ON_ADVENTURE: 1 << 19,
};

export const store = {
  catalog: null,
  archetypes: [],
  idx: {
    classes: new Map(),
    abilities: new Map(),
    passives: new Map(),
    disorders: new Map(),
    items: new Map(),
    furniture: new Map(),
    mutations: new Map(), // `${slot_cat}:${id}` -> entry
  },
  saves: [],
  originalState: null,
  state: null,
  loadedMtimeNs: null,
  liveStatus: null,
  externalChanged: false,
  dirty: false,
  activeTab: "quick",
  selectedCatKey: null,
  catSubTab: "stats",
  catFilter: "all",
  catClassFilter: "all",
  catSort: "newest",
  catSearch: "",
  invTab: "storage",
  furnRoom: "all",
  listeners: new Set(),
};

export function subscribe(fn) {
  store.listeners.add(fn);
  return () => store.listeners.delete(fn);
}

export function notify() {
  for (const fn of store.listeners) fn(store);
}

export function setCatalog(catalog, archetypes = []) {
  store.catalog = catalog;
  store.archetypes = archetypes;
  const idx = store.idx;
  idx.classes.clear();
  idx.abilities.clear();
  idx.passives.clear();
  idx.disorders.clear();
  idx.items.clear();
  idx.furniture.clear();
  idx.mutations.clear();

  for (const c of catalog.classes || []) idx.classes.set(c.id, c);
  for (const a of catalog.abilities || []) idx.abilities.set(a.id, a);
  for (const p of catalog.passives || []) idx.passives.set(p.id, p);
  for (const d of catalog.disorders || []) idx.disorders.set(d.id, d);
  for (const it of catalog.items || []) idx.items.set(it.id, it);
  for (const f of catalog.furniture || []) idx.furniture.set(f.id, f);
  for (const [slot, list] of Object.entries(catalog.mutations || {})) {
    for (const m of list) idx.mutations.set(`${slot}:${m.id}`, m);
  }
}

export function loadNewState(newState) {
  store.originalState = structuredClone(newState);
  store.state = structuredClone(newState);
  store.loadedMtimeNs = newState.file_mtime_ns != null ? String(newState.file_mtime_ns) : null;
  store.externalChanged = false;
  store.dirty = false;
  if (
    store.selectedCatKey == null ||
    !newState.cats.some((c) => c.key === store.selectedCatKey)
  ) {
    const newestFirst = [...newState.cats].sort((a, b) => b.key - a.key);
    const firstAdv = newestFirst.find((c) => c.on_adventure && !c.dead);
    const firstInHouse = newestFirst.find((c) => c.in_house && !c.dead && !c.retired);
    store.selectedCatKey = (firstAdv || firstInHouse || newestFirst[0])?.key ?? null;
  }
  recomputeSummary();
  notify();
}

export function updateState(mutator, { silent = false } = {}) {
  if (!store.state) return;
  mutator(store.state);
  store.dirty = true;
  recomputeSummary();
  if (!silent) notify();
}

export function replaceStateFromServer(nextState, { markDirty = true } = {}) {
  store.state = structuredClone(nextState);
  store.dirty = markDirty;
  if (!markDirty) store.originalState = structuredClone(nextState);
  recomputeSummary();
  notify();
}

export function revertAllChanges() {
  if (!store.originalState) return;
  store.state = structuredClone(store.originalState);
  store.dirty = false;
  notify();
}

export function recomputeSummary() {
  const st = store.state;
  if (!st) return;
  const cats = st.cats || [];
  const furn = st.furniture || [];
  const storage = st.inventory?.storage || [];
  const props = st.properties || {};
  const propInt = (k, d = 0) => Number(props[k]?.value ?? d);

  for (const c of cats) {
    c.total_stats = [0, 1, 2, 3, 4, 5, 6].map(
      (i) => (c.base_stats[i] || 0) + (c.level_stats[i] || 0) + (c.injury_stats[i] || 0)
    );
    c.has_injury =
      (c.injury_name || "none").toLowerCase() !== "none" ||
      c.injury_stats.some((v) => v !== 0);
    c.has_disorder = Boolean(
      c.passives?.[2]?.name !== "None" || c.passives?.[3]?.name !== "None"
    );
  }

  st.summary = {
    total_cats: cats.length,
    in_house: cats.filter((c) => c.in_house && !c.dead && !c.retired).length,
    retired: cats.filter((c) => c.retired).length,
    dead: cats.filter((c) => c.dead).length,
    donated: cats.filter((c) => c.donated).length,
    injured: cats.filter((c) => c.has_injury).length,
    disordered: cats.filter((c) => c.has_disorder).length,
    furniture_count: furn.length,
    poop_count: furn.filter((f) => f.id === "poop").length,
    storage_count: storage.length,
    on_adventure: Boolean(propInt("on_adventure", 0)),
    savescum_count: propInt("savescumlocation", 0),
    current_day: propInt("current_day", 0),
    house_gold: propInt("house_gold", 0),
    house_food: propInt("house_food", 0),
  };
}

export function getProp(key, fallback = null) {
  const entry = store.state?.properties?.[key];
  return entry ? entry.value : fallback;
}

export function setProp(key, value, type = null) {
  updateState((st) => {
    st.properties = st.properties || {};
    const existingType = st.properties[key]?.type;
    const inferredType =
      type ||
      existingType ||
      (typeof value === "number" ? (Number.isInteger(value) ? "int" : "float") : "str");
    st.properties[key] = { type: inferredType, value };
  });
}

export function ensureCatInHouse(st, catKey, room = "Floor1_Large") {
  st.house_state = st.house_state || { ver: 0, placements: [] };
  const placements = st.house_state.placements;
  const hit = placements.find((p) => Number(p.cat_key) === Number(catKey));
  if (hit) {
    hit.room = room || hit.room || "Floor1_Large";
  } else {
    const idx = placements.length;
    placements.push({
      cat_key: Number(catKey),
      room: room || "Floor1_Large",
      x: Number((2.5 + (idx % 6) * 2.0).toFixed(1)),
      y: 1.0,
      z: Number((2.0 + ((idx % 24) / 6) * 2.5).toFixed(1)),
    });
  }
}

export function removeCatFromHouse(st, catKey) {
  if (!st.house_state?.placements) return;
  st.house_state.placements = st.house_state.placements.filter(
    (p) => Number(p.cat_key) !== Number(catKey)
  );
}

/** Escape HTML and format Mewgenics BBCode tags safely. */
export function formatBB(text) {
  if (!text) return "";
  const esc = String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");

  const iconMap = {
    str: "💪力量",
    dex: "🎯敏捷",
    con: "❤️体质",
    int: "🧠智力",
    spd: "⚡速度",
    cha: "✨魅力",
    lck: "🍀幸运",
    shield: "🛡️护盾",
    hp: "❤️HP",
    mana: "💧法力",
    coin: "🪙金币",
    star: "⭐",
  };

  return esc
    .replace(/\[img:([^\]]+)\]/gi, (_, k) => `<span class="bb-icon">${iconMap[k.toLowerCase()] || k}</span>`)
    .replace(/\[b\]([\s\S]*?)\[\/b\]/gi, "<strong>$1</strong>")
    .replace(/\[i\]([\s\S]*?)\[\/i\]/gi, "<em>$1</em>")
    .replace(/\[c:([^\]]+)\]([\s\S]*?)\[\/c\]/gi, '<span style="font-weight:700">$2</span>')
    .replace(/\[s:[^\]]+\]([\s\S]*?)\[\/s\]/gi, "$1")
    .replace(/\n/g, "<br>");
}

export function buildDiffSummary() {
  const orig = store.originalState;
  const cur = store.state;
  if (!orig || !cur) return [];
  const diffs = [];

  // Cats diff
  const origCats = new Map(orig.cats.map((c) => [c.key, c]));
  const curCats = new Map(cur.cats.map((c) => [c.key, c]));
  let editedCats = 0;
  let addedCats = 0;
  for (const [k, c] of curCats) {
    if (!origCats.has(k)) addedCats++;
    else if (JSON.stringify(origCats.get(k)) !== JSON.stringify(c)) editedCats++;
  }
  const deletedCats = (cur.deleted_cat_keys || []).length;
  if (addedCats) diffs.push(`新增猫咪：${addedCats} 只`);
  if (editedCats) diffs.push(`修改猫咪档案：${editedCats} 只`);
  if (deletedCats) diffs.push(`删除猫咪：${deletedCats} 只`);

  // Inventory & Furniture
  if (JSON.stringify(orig.inventory) !== JSON.stringify(cur.inventory)) {
    diffs.push(
      `仓库/背包/垃圾桶变动（仓库现有 ${cur.inventory.storage.length} 件，随身 ${cur.inventory.backpack.length} 件）`
    );
  }
  if (
    JSON.stringify(orig.furniture) !== JSON.stringify(cur.furniture) ||
    (cur.deleted_furniture_keys || []).length > 0
  ) {
    diffs.push(`家具变动（当前共有 ${cur.furniture.length} 件家具）`);
  }
  if (JSON.stringify(orig.house_unlocks) !== JSON.stringify(cur.house_unlocks)) {
    diffs.push(`房屋扩建解锁（${cur.house_unlocks.rooms.length} 个区域）`);
  }
  if (JSON.stringify(orig.unlocks) !== JSON.stringify(cur.unlocks)) {
    diffs.push(`职业/全局图鉴解锁（已解锁 ${cur.unlocks.lists[0]?.length || 0} 个职业）`);
  }
  if ((cur.pedigree_reset_keys || []).length > 0) {
    diffs.push(`家谱树父母关系清零：${cur.pedigree_reset_keys.length} 只猫咪`);
  }

  // Key properties
  for (const [k, label] of [
    ["house_gold", "金币"],
    ["house_food", "食物"],
    ["current_day", "当前天数"],
    ["blank_collars", "空白项圈"],
    ["house_storage_upgrades", "仓库扩容等级"],
    ["savescumlocation", "防SL标记"],
  ]) {
    const ov = orig.properties?.[k]?.value;
    const cv = cur.properties?.[k]?.value;
    if (ov !== cv) diffs.push(`${label}：${ov ?? "未设"} → ${cv ?? "未设"}`);
  }
  if (JSON.stringify(orig.properties) !== JSON.stringify(cur.properties) && diffs.length === 0) {
    diffs.push("世界属性 / 地图解锁标志变动");
  }

  return diffs;
}

export function hasOfficialCatNames(lang = "zh") {
  const pools = store.catalog?.cat_names?.[lang] || store.catalog?.cat_names?.zh;
  return Boolean(pools && (pools.male?.length || pools.female?.length || pools.neutral?.length));
}

export function pickRandomCatName(sex = 0, lang = "zh", excludeName = "") {
  const pools = store.catalog?.cat_names?.[lang] || store.catalog?.cat_names?.zh;
  if (!pools) return `战棋喵#${(store.state?.cats?.length || 0) + 1}`;

  const male = pools.male || [];
  const female = pools.female || [];
  const neutral = pools.neutral || [];

  let candidates;
  if (Number(sex) === 0) {
    candidates = [...male, ...neutral];
  } else if (Number(sex) === 1) {
    candidates = [...female, ...neutral];
  } else {
    candidates = neutral.length ? [...neutral] : [...male, ...female];
  }

  if (!candidates.length) candidates = [...male, ...female, ...neutral];
  if (!candidates.length) return `战棋喵#${(store.state?.cats?.length || 0) + 1}`;

  const used = new Set((store.state?.cats || []).map((c) => c.name));
  if (excludeName) used.add(excludeName);
  const unused = candidates.filter((nm) => !used.has(nm));
  const fallbackDifferent = excludeName ? candidates.filter((nm) => nm !== excludeName) : candidates;
  const pool = unused.length ? unused : fallbackDifferent.length ? fallbackDifferent : candidates;
  return pool[Math.floor(Math.random() * pool.length)];
}
