/** Universal searchable Chinese+English catalog picker modal using native <dialog>. */

import { classZh, formatBB, formatStatsZh, furnStatZh, itemKindZh, store } from "./state.js";

const dialog = document.getElementById("pickerDialog");
const titleEl = document.getElementById("pickerTitle");
const subEl = document.getElementById("pickerSubtitle");
const searchEl = document.getElementById("pickerSearch");
const filtersEl = document.getElementById("pickerFilters");
const listEl = document.getElementById("pickerList");
document.getElementById("pickerClose").addEventListener("click", () => dialog.close());

let activeCtx = null;

/**
 * Open searchable catalog picker.
 * @param {object} opts
 * @param {"ability"|"passive"|"disorder"|"item"|"mutation"|"furniture"} opts.mode
 * @param {string} opts.title
 * @param {string} [opts.subtitle]
 * @param {string} [opts.defaultClass]
 * @param {string} [opts.slot] - item kind or mutation slot
 * @param {boolean} [opts.allowNone]
 * @param {(entry: object|null) => void} opts.onPick
 */
export function openCatalogPicker(opts) {
  activeCtx = {
    ...opts,
    query: "",
    classFilter: opts.defaultClass || "all",
    onlyPositive: opts.mode === "mutation",
    onlyRollable: opts.mode === "ability" || opts.mode === "passive",
    itemSlotFilter: opts.slot || "all",
  };
  titleEl.textContent = opts.title || "选择条目";
  subEl.textContent = opts.subtitle || "支持中文名、英文原名、描述与 ID 模糊搜索";
  searchEl.value = "";
  renderFilters();
  renderList();
  dialog.showModal();
  setTimeout(() => searchEl.focus(), 40);
}

searchEl.addEventListener("input", () => {
  if (!activeCtx) return;
  activeCtx.query = searchEl.value.trim().toLowerCase();
  renderList();
});

function renderFilters() {
  filtersEl.innerHTML = "";
  const mode = activeCtx.mode;

  if (mode === "ability" || mode === "passive") {
    const sel = document.createElement("select");
    sel.className = "input input-sm";
    sel.style.width = "auto";
    const opts = [
      { id: "all", label: "全部职业" },
      ...(store.catalog?.classes || []).map((c) => ({ id: c.id, label: c.name_zh })),
    ];
    if (mode === "ability") {
      opts.push({ id: "Basic", label: "普通攻击" });
      opts.push({ id: "Move", label: "移动技能" });
      opts.push({ id: "Item", label: "物品附带技能" });
      opts.push({ id: "Other", label: "特殊/事件技能" });
    }
    for (const o of opts) {
      const opt = document.createElement("option");
      opt.value = o.id;
      opt.textContent = o.label;
      if (o.id === activeCtx.classFilter) opt.selected = true;
      sel.appendChild(opt);
    }
    sel.addEventListener("change", () => {
      activeCtx.classFilter = sel.value;
      renderList();
    });
    filtersEl.appendChild(sel);

    if (mode === "ability" || mode === "passive") {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `chip ${activeCtx.onlyRollable ? "active" : ""}`;
      chip.textContent = "仅看原版可随机技能";
      chip.addEventListener("click", () => {
        activeCtx.onlyRollable = !activeCtx.onlyRollable;
        renderFilters();
        renderList();
      });
      filtersEl.appendChild(chip);
    }
  }

  if (mode === "item") {
    const slots = [
      ["all", "全部部位"],
      ["head", "头部"],
      ["face", "面部"],
      ["neck", "颈部"],
      ["weapon", "武器"],
      ["trinket", "饰品/消耗品"],
      ["consumable", "仅消耗品"],
    ];
    for (const [sid, lbl] of slots) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `chip ${activeCtx.itemSlotFilter === sid ? "active" : ""}`;
      btn.textContent = lbl;
      btn.addEventListener("click", () => {
        activeCtx.itemSlotFilter = sid;
        renderFilters();
        renderList();
      });
      filtersEl.appendChild(btn);
    }
  }

  if (mode === "mutation") {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = `chip ${activeCtx.onlyPositive ? "active" : ""}`;
    chip.textContent = "仅看正面/无负面变异";
    chip.addEventListener("click", () => {
      activeCtx.onlyPositive = !activeCtx.onlyPositive;
      renderFilters();
      renderList();
    });
    filtersEl.appendChild(chip);
  }

  if (activeCtx.allowNone) {
    const clearBtn = document.createElement("button");
    clearBtn.type = "button";
    clearBtn.className = "btn btn-xs btn-crimson";
    clearBtn.textContent = "清空当前槽位";
    clearBtn.addEventListener("click", () => {
      activeCtx.onPick(null);
      dialog.close();
    });
    filtersEl.appendChild(clearBtn);
  }
}

function getSourceEntries() {
  const cat = store.catalog;
  if (!cat) return [];
  const { mode, query, classFilter, onlyPositive, onlyRollable, itemSlotFilter, slot } = activeCtx;

  let raw = [];
  if (mode === "ability") {
    raw = cat.abilities.filter((a) => {
      if (slot === "move" && a.kind !== "move") return false;
      if (slot === "basic" && a.kind !== "basic") return false;
      if (slot === "active" && a.kind !== "active") return false;
      if (onlyRollable && a.rollable === false) return false;
      if (classFilter !== "all" && a.class !== classFilter) return false;
      return true;
    });
  } else if (mode === "passive") {
    raw = cat.passives.filter((p) => {
      if (onlyRollable && p.rollable === false) return false;
      return classFilter === "all" || p.class === classFilter;
    });
  } else if (mode === "disorder") {
    raw = cat.disorders;
  } else if (mode === "item") {
    raw = cat.items.filter((it) => {
      if (itemSlotFilter === "consumable") return Boolean(it.consumable);
      if (itemSlotFilter !== "all" && it.kind !== itemSlotFilter) return false;
      return true;
    });
  } else if (mode === "mutation") {
    const mutSlot = slot === "leg1" || slot === "leg2" || slot === "leg3" || slot === "leg4"
      ? "legs"
      : slot === "eye_l" || slot === "eye_r"
      ? "eyes"
      : slot === "eyebrow_l" || slot === "eyebrow_r"
      ? "eyebrows"
      : slot === "ear_l" || slot === "ear_r"
      ? "ears"
      : slot;
    raw = (cat.mutations[mutSlot] || []).filter((m) => !onlyPositive || (!m.is_negative && !m.is_defect));
  } else if (mode === "furniture") {
    raw = cat.furniture.filter((f) => f.id !== "poop");
  }

  if (!query) return raw.slice(0, 140);
  return raw
    .filter((entry) => {
      const hay = `${entry.id} ${entry.name_zh || ""} ${entry.name_en || ""} ${entry.name || ""} ${entry.desc_zh || ""} ${entry.desc_en || ""} ${entry.set || ""}`.toLowerCase();
      return hay.includes(query);
    })
    .slice(0, 140);
}

function renderList() {
  const entries = getSourceEntries();
  if (!entries.length) {
    listEl.innerHTML = `<div class="muted" style="padding:16px">没有找到匹配的图鉴条目，请调整关键词或筛选条件。</div>`;
    return;
  }

  listEl.innerHTML = "";
  for (const e of entries) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "picker-item";

    let title = e.name_zh || e.name || e.id;
    let sub = e.name_en && e.name_en !== title ? `${e.name_en} · ${e.id}` : e.id;
    let badges = "";
    let desc = e.desc_zh || e.desc_en || "";

    if (activeCtx.mode === "ability") {
      badges = `<span class="badge badge-blue">${classZh(e.class)}</span>`;
      if (e.mana != null) badges += ` <span class="badge badge-neutral">💧${e.mana}</span>`;
      if (e.upgraded) badges += ` <span class="badge badge-emerald">+升级</span>`;
    } else if (activeCtx.mode === "passive") {
      badges = `<span class="badge badge-blue">${classZh(e.class)}</span>`;
    } else if (activeCtx.mode === "item") {
      badges = `<span class="badge badge-neutral">${itemKindZh(e.kind)}</span>`;
      if (e.consumable) badges += ` <span class="badge badge-emerald">消耗品×${e.charges}</span>`;
      if (e.parasite || e.cursed) badges += ` <span class="badge badge-crimson">诅咒/寄生</span>`;
      if (e.sets?.length) badges += ` <span class="badge badge-amber">${e.sets.join("/")}</span>`;
    } else if (activeCtx.mode === "mutation") {
      title = `${e.name_zh || e.name} (#${e.id})`;
      sub = formatStatsZh(e.stats) || "外观变化 / 特殊效果";
      badges = e.is_negative || e.is_defect
        ? `<span class="badge badge-crimson">含负面/缺陷</span>`
        : `<span class="badge badge-emerald">安全/正面</span>`;
    } else if (activeCtx.mode === "furniture") {
      badges = Object.entries(e.stats || {})
        .map(([k, v]) => `<span class="badge ${v > 0 ? "badge-emerald" : "badge-crimson"}">${furnStatZh(k)} ${v > 0 ? "+" + v : v}</span>`)
        .join(" ");
    }

    btn.innerHTML = `
      <div class="row-between">
        <strong>${title}</strong>
        <div class="row-wrap">${badges}</div>
      </div>
      <div class="muted small mono">${sub}</div>
      ${desc ? `<div class="slot-desc">${formatBB(desc)}</div>` : ""}
    `;
    btn.addEventListener("click", () => {
      activeCtx.onPick(e);
      dialog.close();
    });
    listEl.appendChild(btn);
  }
}
