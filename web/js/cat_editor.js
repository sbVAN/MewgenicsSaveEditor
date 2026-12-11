/** 🐱 猫咪编队与 BD 工坊 (Cat & Build Editor) */

import { api } from "./api.js";
import { openCatalogPicker } from "./picker_modal.js";
import {
  FLAG_BITS,
  ROOM_LABELS,
  STAT_LABELS,
  classZh,
  ensureCatInHouse,
  formatBB,
  formatStatsZh,
  getProp,
  hasOfficialCatNames,
  itemKindZh,
  pickRandomCatName,
  removeCatFromHouse,
  replaceStateFromServer,
  store,
  updateState,
} from "./state.js";

const EQUIP_SLOTS = [
  { idx: 0, kind: "head", label: "头部装备" },
  { idx: 1, kind: "face", label: "面部装备" },
  { idx: 2, kind: "neck", label: "颈部装备" },
  { idx: 3, kind: "weapon", label: "武器装备" },
  { idx: 4, kind: "trinket", label: "饰品与消耗品" },
];

const MUTATION_SLOTS = [
  { slot: "texture", label: "毛皮纹理", pair: null },
  { slot: "body", label: "躯干", pair: null },
  { slot: "head", label: "头部", pair: null },
  { slot: "tail", label: "尾巴", pair: null },
  { slot: "mouth", label: "嘴巴", pair: null },
  { slot: "eye_l", label: "左眼", pair: "eye_r" },
  { slot: "eye_r", label: "右眼", pair: "eye_l" },
  { slot: "eyebrow_l", label: "左眉", pair: "eyebrow_r" },
  { slot: "eyebrow_r", label: "右眉", pair: "eyebrow_l" },
  { slot: "ear_l", label: "左耳", pair: "ear_r" },
  { slot: "ear_r", label: "右耳", pair: "ear_l" },
  { slot: "leg1", label: "前左腿", pair: "legs" },
  { slot: "leg2", label: "前右腿", pair: "legs" },
  { slot: "leg3", label: "后左腿", pair: "legs" },
  { slot: "leg4", label: "后右腿", pair: "legs" },
];

let mirrorMutations = true;
let syncInnateSkills = true;
let randPoolMode = "class";
let randAllowUpgraded = false;
let savedRosterScrollTop = 0;
let lastRenderedSavePath = null;

function getClassLabel(clsId) {
  const c = store.idx.classes.get(clsId);
  return c ? `${c.name_zh} (${c.id})` : clsId;
}

function catStatSum(c) {
  return (c.total_stats || []).reduce((a, b) => a + b, 0);
}

function isDeployedCat(c) {
  return Boolean(c && c.on_adventure && !c.dead);
}

function getFilteredCats() {
  const cats = store.state?.cats || [];
  const q = store.catSearch.trim().toLowerCase();
  const list = cats.filter((c) => {
    if (store.catFilter === "on_adventure" && !isDeployedCat(c)) return false;
    if (store.catFilter === "in_house" && (!c.in_house || c.dead || c.retired)) return false;
    if (store.catFilter === "retired" && !c.retired) return false;
    if (store.catFilter === "gone" && !c.dead && !c.donated) return false;
    if (store.catFilter === "sick" && !c.has_injury && !c.has_disorder) return false;
    if (store.catClassFilter !== "all" && c.cat_class !== store.catClassFilter) return false;
    if (q) {
      const hay = `${c.name} ${c.cat_class} #${c.key}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const sortMode = store.catSort || "newest";
  list.sort((a, b) => {
    const depDiff = Number(isDeployedCat(b)) - Number(isDeployedCat(a));
    if (depDiff !== 0) return depDiff;
    if (sortMode === "oldest") return a.key - b.key;
    if (sortMode === "stats_desc") return catStatSum(b) - catStatSum(a) || b.key - a.key;
    if (sortMode === "level_desc") return (b.level || 0) - (a.level || 0) || b.key - a.key;
    return b.key - a.key;
  });
  return list;
}

function getSelectedCat(filtered = null) {
  const cats = store.state?.cats || [];
  let cat = cats.find((c) => c.key === store.selectedCatKey);
  if (!cat && cats.length) {
    const ordered =
      filtered && filtered.length
        ? filtered
        : [...cats].sort((a, b) => Number(isDeployedCat(b)) - Number(isDeployedCat(a)) || b.key - a.key);
    cat = ordered[0];
    store.selectedCatKey = cat.key;
  }
  return cat || null;
}

export function renderCatEditor(container, { toast, openCreateModal }) {
  const st = store.state;
  if (!st) {
    container.innerHTML = `<div class="card">请先打开一个存档。</div>`;
    return;
  }

  if (st.path !== lastRenderedSavePath) {
    savedRosterScrollTop = 0;
    lastRenderedSavePath = st.path;
  }
  const prevRoster = container.querySelector("#rosterList");
  let prevContainerScroll = 0;
  if (prevRoster) {
    savedRosterScrollTop = prevRoster.scrollTop;
    prevContainerScroll = container.scrollTop;
  }

  const filtered = getFilteredCats();
  const cat = getSelectedCat(filtered);
  const advCount = st.cats.filter((c) => isDeployedCat(c)).length;

  container.innerHTML = `
    <div class="cat-layout">
      <!-- Left Roster Rail -->
      <div class="roster-panel">
        <div class="row-between">
          <strong>猫咪名册 (${filtered.length}/${st.cats.length})</strong>
          <div class="row">
            <button class="btn btn-xs btn-primary" id="btnNewCat">+ 新建</button>
            <label class="btn btn-xs btn-ghost" style="cursor:pointer">
              导入猫
              <input type="file" id="importMewcatInput" accept=".mewcat" hidden />
            </label>
          </div>
        </div>

        <input type="search" id="catSearchInput" class="input input-sm" placeholder="搜索名字 / 编号 / 职业..." value="${store.catSearch}" />

        <div class="chip-bar">
          ${[
            ["all", "全部"],
            ["on_adventure", advCount ? `⚔️ 出战中 (${advCount})` : "出战中"],
            ["in_house", "在家可战"],
            ["retired", "已退休"],
            ["gone", "已故/捐献"],
            ["sick", "有伤病"],
          ]
            .map(
              ([fid, lbl]) =>
                `<button class="chip ${store.catFilter === fid ? "active" : ""}" data-cfilter="${fid}">${lbl}</button>`
            )
            .join("")}
        </div>

        <div class="grid-2" style="gap:6px">
          <select id="catClassFilterSel" class="input input-sm">
            <option value="all">职业：全部</option>
            ${(store.catalog?.classes || [])
              .map(
                (cls) =>
                  `<option value="${cls.id}" ${store.catClassFilter === cls.id ? "selected" : ""}>${cls.name_zh}</option>`
              )
              .join("")}
          </select>
          <select id="catSortSel" class="input input-sm" title="猫咪列表排序方式">
            ${[
              ["newest", "最新优先"],
              ["oldest", "最早优先"],
              ["stats_desc", "七维总和"],
              ["level_desc", "等级最高"],
            ]
              .map(
                ([sid, slbl]) =>
                  `<option value="${sid}" ${(store.catSort || "newest") === sid ? "selected" : ""}>${slbl}</option>`
              )
              .join("")}
          </select>
        </div>

        <div class="roster-list" id="rosterList"></div>
      </div>

      <!-- Right Detail Editor -->
      <div id="catDetailArea"></div>
    </div>
  `;

  // Populate roster list
  const rosterList = container.querySelector("#rosterList");
  const detailArea = container.querySelector("#catDetailArea");
  rosterList.addEventListener(
    "scroll",
    () => {
      savedRosterScrollTop = rosterList.scrollTop;
    },
    { passive: true }
  );

  if (!filtered.length) {
    rosterList.innerHTML = `<div class="muted small" style="padding:10px">没有符合条件的猫咪。</div>`;
  } else {
    for (const c of filtered) {
      const btn = document.createElement("button");
      btn.type = "button";
      const deployed = isDeployedCat(c);
      btn.className = `cat-row${deployed ? " cat-row-adventure" : ""}${cat && c.key === cat.key ? " active" : ""}`;
      const clsInfo = store.idx.classes.get(c.cat_class);
      const clsZh = clsInfo ? clsInfo.name_zh : c.cat_class;

      let statusTag = `<span class="badge badge-emerald">在家</span>`;
      if (c.dead) statusTag = `<span class="badge badge-crimson">阵亡</span>`;
      else if (c.on_adventure) statusTag = `<span class="badge badge-blue">⚔️ 出战中</span>`;
      else if (c.donated) statusTag = `<span class="badge badge-neutral">已捐献</span>`;
      else if (c.retired) statusTag = `<span class="badge badge-amber">已退休</span>`;
      else if (!c.in_house) statusTag = `<span class="badge badge-neutral">离线</span>`;

      const warnTag =
        c.has_injury || c.has_disorder
          ? `<span class="badge badge-crimson" title="存在伤残或精神失调">伤/病</span>`
          : "";

      const statSum = (c.total_stats || []).reduce((a, b) => a + b, 0);
      btn.innerHTML = `
        <div class="cat-row-top">
          <span>#${c.key} ${c.name}</span>
          <div class="row">${warnTag}${statusTag}</div>
        </div>
        <div class="cat-row-sub">
          <span>${clsZh} · ${c.level}级 · ${c.age ?? "?"}岁</span>
          <span class="mono">总和 ${statSum}</span>
        </div>
      `;
      btn.addEventListener("click", () => {
        if (store.selectedCatKey === c.key) return;
        store.selectedCatKey = c.key;
        rosterList.querySelectorAll(".cat-row.active").forEach((el) => el.classList.remove("active"));
        btn.classList.add("active");
        const freshCat = store.state?.cats?.find((x) => x.key === c.key) || c;
        renderCatDetail(detailArea, freshCat, toast);
      });
      rosterList.appendChild(btn);
    }
  }
  rosterList.scrollTop = savedRosterScrollTop;

  // Bind roster filters & creation
  container.querySelector("#catSearchInput").addEventListener("input", (e) => {
    store.catSearch = e.target.value;
    savedRosterScrollTop = 0;
    renderCatEditor(container, { toast, openCreateModal });
    const inp = container.querySelector("#catSearchInput");
    inp.focus();
    inp.setSelectionRange(inp.value.length, inp.value.length);
  });

  container.querySelectorAll("[data-cfilter]").forEach((b) => {
    b.addEventListener("click", () => {
      store.catFilter = b.dataset.cfilter;
      savedRosterScrollTop = 0;
      renderCatEditor(container, { toast, openCreateModal });
    });
  });

  container.querySelector("#catClassFilterSel").addEventListener("change", (e) => {
    store.catClassFilter = e.target.value;
    savedRosterScrollTop = 0;
    renderCatEditor(container, { toast, openCreateModal });
  });

  container.querySelector("#catSortSel").addEventListener("change", (e) => {
    store.catSort = e.target.value;
    savedRosterScrollTop = 0;
    renderCatEditor(container, { toast, openCreateModal });
  });

  container.querySelector("#btnNewCat").addEventListener("click", () => openCreateModal());

  container.querySelector("#importMewcatInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const buf = await file.arrayBuffer();
      const b64 = btoa(String.fromCharCode(...new Uint8Array(buf)));
      const res = await api.importCat(store.state, b64, "Floor1_Large");
      store.selectedCatKey = res.cat.key;
      replaceStateFromServer(res.state, { markDirty: true });
      toast(`已导入猫咪：${res.cat.name} (#${res.cat.key})`, "ok");
    } catch (err) {
      toast(`导入 .mewcat 失败：${err.message}`, "err");
    } finally {
      e.target.value = "";
    }
  });

  if (!cat) {
    detailArea.innerHTML = `<div class="card">当前存档暂无猫咪，点击左侧「+ 新建」即可创建。</div>`;
    if (prevRoster) {
      rosterList.scrollTop = savedRosterScrollTop;
      container.scrollTop = prevContainerScroll;
    }
    return;
  }

  renderCatDetail(detailArea, cat, toast);
  if (prevRoster) {
    rosterList.scrollTop = savedRosterScrollTop;
    container.scrollTop = prevContainerScroll;
  }
}

function renderCatDetail(area, cat, toast) {
  const st = store.state;
  const availableRooms = [
    ...new Set([
      "Floor1_Large",
      "Attic",
      "Floor1_Small",
      "Floor2_Large",
      "Floor2_Small",
      ...(cat.room ? [cat.room] : []),
    ]),
  ];

  area.innerHTML = `
    <div class="card mb-3">
      <div class="row-between row-wrap">
        <div class="row-wrap" style="flex:1">
          <strong class="mono">#${cat.key}</strong>
          <div class="row" style="gap:4px">
            <input type="text" id="catNameInput" class="input input-sm" style="width:155px;font-weight:800" value="${cat.name.replaceAll('"', "&quot;")}" />
            <button type="button" class="btn btn-xs btn-ghost" id="btnRollCatName" title="从游戏官方名库随机改名（按性别匹配）">🎲</button>
          </div>
          <select id="catSexSel" class="input input-sm" style="width:110px">
            <option value="0" ${cat.sex === 0 ? "selected" : ""}>公猫 ♂</option>
            <option value="1" ${cat.sex === 1 ? "selected" : ""}>母猫 ♀</option>
            <option value="2" ${cat.sex === 2 ? "selected" : ""}>双性 ⚥</option>
          </select>
          <select id="catRoomSel" class="input input-sm" style="width:185px">
            <option value="">不在屋内 (离线/已故)</option>
            ${availableRooms
              .map(
                (rm) =>
                  `<option value="${rm}" ${cat.in_house && cat.room === rm ? "selected" : ""}>${ROOM_LABELS[rm] || rm}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="row-wrap">
          <button class="btn btn-xs btn-ghost" id="btnCloneCat">📄 克隆</button>
          <button class="btn btn-xs btn-ghost" id="btnExportCat">⬇️ 导出 .mewcat</button>
          <button class="btn btn-xs btn-crimson" id="btnDeleteCat">🗑️ 删除</button>
        </div>
      </div>

      <div class="row-between row-wrap mt-2">
        <div class="row-wrap">
          <label class="badge ${cat.retired ? "badge-amber" : "badge-emerald"}" style="cursor:pointer">
            <input type="checkbox" id="chkRetired" ${cat.retired ? "checked" : ""} /> 已退休 (勾选则无法参战)
          </label>
          <label class="badge ${cat.dead ? "badge-crimson" : "badge-neutral"}" style="cursor:pointer">
            <input type="checkbox" id="chkDead" ${cat.dead ? "checked" : ""} /> 已阵亡
          </label>
          ${cat.donated ? `<button class="btn btn-xs btn-emerald" id="btnClearDonated">取消“已捐献”标记并召回</button>` : ""}
          <button class="btn btn-xs btn-emerald" id="btnCureSingle">🩹 一键满血 & 清伤病失调</button>
        </div>
        <span class="muted small mono">唯一编号: ${cat.uid} · 状态码: ${cat.flags_hex}</span>
      </div>
    </div>

    <div class="subtabs">
      ${[
        ["stats", "📊 基础与7维属性"],
        ["skills", "⚔️ 技能与被动/失调"],
        ["items", "🛡️ 5格装备"],
        ["mutations", "🧬 14部位变异工坊"],
      ]
        .map(
          ([sid, lbl]) =>
            `<button class="subtab-btn ${store.catSubTab === sid ? "active" : ""}" data-subtab="${sid}">${lbl}</button>`
        )
        .join("")}
    </div>

    <div id="catSubViewport"></div>
  `;

  // Header bindings
  area.querySelector("#catNameInput").addEventListener("change", (e) => {
    const val = e.target.value.trim() || "MewCat";
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (target) target.name = val;
    });
  });

  area.querySelector("#btnRollCatName").addEventListener("click", () => {
    if (!hasOfficialCatNames("zh")) {
      toast("后台服务未加载到官方名库：请重启修改器后再刷新页面", "err");
      return;
    }
    const newName = pickRandomCatName(cat.sex, "zh", cat.name);
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (target) target.name = newName;
    });
    toast(`已为 #${cat.key} 随机取名：${newName}`, "ok");
  });

  area.querySelector("#catSexSel").addEventListener("change", (e) => {
    const v = Number(e.target.value);
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (target) {
        target.sex = v;
        target.sex2 = v;
      }
    });
  });

  area.querySelector("#catRoomSel").addEventListener("change", (e) => {
    const rm = e.target.value;
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (!target) return;
      if (rm) {
        target.in_house = true;
        target.room = rm;
        target.flags |= FLAG_BITS.IN_HOUSE;
        target.flags_hex = `0x${target.flags.toString(16).padStart(6, "0")}`;
        ensureCatInHouse(s, target.key, rm);
      } else {
        target.in_house = false;
        target.room = "";
        target.flags &= ~FLAG_BITS.IN_HOUSE;
        target.flags_hex = `0x${target.flags.toString(16).padStart(6, "0")}`;
        removeCatFromHouse(s, target.key);
      }
    });
  });

  area.querySelector("#chkRetired").addEventListener("change", (e) => {
    const chk = e.target.checked;
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (!target) return;
      target.retired = chk;
      target.flags = chk ? target.flags | FLAG_BITS.RETIRED : target.flags & ~FLAG_BITS.RETIRED;
      target.flags_hex = `0x${target.flags.toString(16).padStart(6, "0")}`;
    });
  });

  area.querySelector("#chkDead").addEventListener("change", (e) => {
    const chk = e.target.checked;
    const day = Number(getProp("current_day", 1) || 1);
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (!target) return;
      target.dead = chk;
      if (chk) {
        target.flags |= FLAG_BITS.DEAD;
        if (target.deathday === -1) target.deathday = day;
      } else {
        target.flags = (target.flags & ~FLAG_BITS.DEAD) | FLAG_BITS.IN_HOUSE;
        target.deathday = -1;
        target.in_house = true;
        target.room = target.room || "Floor1_Large";
        ensureCatInHouse(s, target.key, target.room);
      }
      target.flags_hex = `0x${target.flags.toString(16).padStart(6, "0")}`;
    });
  });

  area.querySelector("#btnClearDonated")?.addEventListener("click", () => {
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (!target) return;
      target.donated = false;
      target.flags = (target.flags & ~FLAG_BITS.DONATED_MASK) | FLAG_BITS.IN_HOUSE;
      target.flags_hex = `0x${target.flags.toString(16).padStart(6, "0")}`;
      target.in_house = true;
      target.room = target.room || "Floor1_Large";
      ensureCatInHouse(s, target.key, target.room);
    });
    toast(`已取消捐献标记并将 ${cat.name} 放回小屋！`, "ok");
  });

  area.querySelector("#btnCureSingle").addEventListener("click", () => {
    updateState((s) => {
      const target = s.cats.find((x) => x.key === cat.key);
      if (!target) return;
      target.injury_stats = [0, 0, 0, 0, 0, 0, 0];
      target.injury_name = "none";
      target.current_hp = 0x3fffffff;
      target.statuses = [];
      target.passives[2] = { name: "None", tier: 1 };
      target.passives[3] = { name: "None", tier: 1 };
    });
    toast(`已将 ${cat.name} 恢复满血并清除伤病/失调！`, "ok");
  });

  area.querySelector("#btnCloneCat").addEventListener("click", async () => {
    try {
      const res = await api.cloneCat(st, cat.key, `${cat.name} II`, cat.room || "Floor1_Large");
      store.selectedCatKey = res.cat.key;
      replaceStateFromServer(res.state, { markDirty: true });
      toast(`已克隆出 ${res.cat.name} (#${res.cat.key})`, "ok");
    } catch (err) {
      toast(`克隆失败：${err.message}`, "err");
    }
  });

  area.querySelector("#btnExportCat").addEventListener("click", async () => {
    try {
      const blob = await api.exportCat(cat);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${cat.name || "cat"}.mewcat`;
      a.click();
      URL.revokeObjectURL(url);
      toast(`已导出 ${cat.name}.mewcat`, "ok");
    } catch (err) {
      toast(`导出失败：${err.message}`, "err");
    }
  });

  area.querySelector("#btnDeleteCat").addEventListener("click", () => {
    if (!confirm(`确定要从存档中删除猫咪「${cat.name} (#${cat.key})」吗？`)) return;
    updateState((s) => {
      s.cats = s.cats.filter((x) => x.key !== cat.key);
      s.deleted_cat_keys = [...(s.deleted_cat_keys || []), cat.key];
      removeCatFromHouse(s, cat.key);
      if (store.selectedCatKey === cat.key) {
        store.selectedCatKey = s.cats[0]?.key ?? null;
      }
    });
    toast(`已标记删除猫咪 #${cat.key}（保存时生效）`, "ok");
  });

  area.querySelectorAll("[data-subtab]").forEach((b) => {
    b.addEventListener("click", () => {
      store.catSubTab = b.dataset.subtab;
      renderCatDetail(area, cat, toast);
    });
  });

  const subVp = area.querySelector("#catSubViewport");
  if (store.catSubTab === "stats") renderStatsTab(subVp, cat, toast);
  else if (store.catSubTab === "skills") renderSkillsTab(subVp, cat, toast);
  else if (store.catSubTab === "items") renderItemsTab(subVp, cat, toast);
  else renderMutationsTab(subVp, cat, toast);
}

function renderStatsTab(vp, cat, toast) {
  const currentDay = Number(getProp("current_day", 1) || 1);
  const ageVal = Math.max(0, currentDay - Number(cat.birthday ?? 0));
  const clsList = store.catalog?.classes || [];
  const archList = store.archetypes || [];

  const parentNames = (cat.parents || [-1, -1]).map((pk) => {
    if (pk < 0) return "无 (一代/野猫)";
    const found = store.state.cats.find((c) => c.key === pk);
    return found ? `#${pk} ${found.name}` : `#${pk} (已不在名册)`;
  });

  vp.innerHTML = `
    <div class="grid-2 mb-3">
      <div class="card">
        <div class="card-header">
          <h4 class="card-title">职业项圈与一键 BD 模板</h4>
        </div>
        <div class="form-stack">
          <label class="field">
            <span>当前职业项圈</span>
            <select id="catClassSel" class="input">
              ${clsList
                .map(
                  (c) =>
                    `<option value="${c.id}" ${cat.cat_class === c.id ? "selected" : ""}>${c.name_zh}</option>`
                )
                .join("")}
            </select>
          </label>
          <div class="row">
            <select id="archBuildSel" class="input">
              ${archList.map((a) => `<option value="${a.id}">${a.label_zh}</option>`).join("")}
              ${clsList
                .filter((c) => c.id !== "Colorless" && !archList.some((a) => a.id === c.id))
                .map((c) => `<option value="${c.id}">自动配装：${c.name_zh}</option>`)
                .join("")}
            </select>
            <button class="btn btn-primary" id="btnApplyArch" style="white-space:nowrap">套用战棋流派</button>
          </div>
          <div class="muted small">套用 BD 会直接配齐该职业推荐的基础七维、4个核心主动技能（含+强化）、2个核心被动并清空伤病。</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h4 class="card-title">等级、年龄与血缘关系</h4>
        </div>
        <div class="grid-2">
          <label class="field">
            <span>当前等级</span>
            <input type="number" id="catLevelInp" class="input" min="0" max="99" value="${cat.level}" />
          </label>
          <label class="field">
            <span>当前年龄 (岁，越小越好)</span>
            <div class="row">
              <input type="number" id="catAgeInp" class="input" min="0" max="999" value="${ageVal}" />
              <button class="btn btn-sm btn-emerald" id="btnRejuvenate" style="white-space:nowrap">返老还童(1岁)</button>
            </div>
          </label>
        </div>
        <div class="row-between mt-3">
          <div>
            <div class="small"><strong>父母：</strong>${parentNames[0]} × ${parentNames[1]}</div>
            <div class="small muted">近亲系数：<span class="mono">${Number(cat.inbreeding || 0).toFixed(3)}</span></div>
          </div>
          <button class="btn btn-sm btn-ghost" id="btnResetPedigree">清零近亲 & 父母</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header row-wrap">
        <h4 class="card-title">七维属性面板（基础 + 升级 + 伤残 = 总计）</h4>
        <div class="row-wrap">
          <button class="btn btn-xs btn-ghost" data-statpreset="7">基础全设 7</button>
          <button class="btn btn-xs btn-ghost" data-statpreset="10">基础全设 10</button>
          <button class="btn btn-xs btn-emerald" id="btnClearInjStats">伤残归零</button>
        </div>
      </div>
      <table class="stat-table">
        <thead>
          <tr>
            <th>层级</th>
            ${STAT_LABELS.map((s) => `<th>${s.short}</th>`).join("")}
          </tr>
        </thead>
        <tbody>
          ${[
            ["base_stats", "基础属性"],
            ["level_stats", "升级成长"],
            ["injury_stats", "伤残惩罚"],
          ]
            .map(
              ([arrKey, lbl]) => `
            <tr>
              <td>${lbl}</td>
              ${[0, 1, 2, 3, 4, 5, 6]
                .map(
                  (i) =>
                    `<td><input type="number" class="stat-num-input" data-statarr="${arrKey}" data-statidx="${i}" value="${cat[arrKey][i]}" /></td>`
                )
                .join("")}
            </tr>
          `
            )
            .join("")}
          <tr style="background:var(--surface-alt);font-weight:800">
            <td>面板总计</td>
            ${[0, 1, 2, 3, 4, 5, 6]
              .map(
                (i) =>
                  `<td class="mono" style="font-size:15px;color:var(--accent)">${cat.total_stats[i]}</td>`
              )
              .join("")}
          </tr>
        </tbody>
      </table>
    </div>
  `;

  vp.querySelector("#catClassSel").addEventListener("change", (e) => {
    const newCls = e.target.value;
    const clsMeta = store.idx.classes.get(newCls);
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (!t) return;
      t.cat_class = newCls;
      if (clsMeta?.basic) t.abilities[1] = clsMeta.basic;
    });
  });

  vp.querySelector("#btnApplyArch").addEventListener("click", async () => {
    const archId = vp.querySelector("#archBuildSel").value;
    try {
      const res = await api.applyArchetype(cat, archId);
      updateState((s) => {
        const idx = s.cats.findIndex((x) => x.key === cat.key);
        if (idx >= 0) s.cats[idx] = res.cat;
      });
      toast(`已为 ${cat.name} 套用「${classZh(archId)}」战棋流派配置！`, "ok");
    } catch (err) {
      toast(`套用失败：${err.message}`, "err");
    }
  });

  vp.querySelector("#catLevelInp").addEventListener("change", (e) => {
    const lvl = Math.max(0, Number(e.target.value || 0));
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (t) t.level = lvl;
    });
  });

  vp.querySelector("#catAgeInp").addEventListener("change", (e) => {
    const age = Math.max(0, Number(e.target.value || 0));
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (t) {
        t.birthday = currentDay - age;
        t.age = age;
      }
    });
  });

  vp.querySelector("#btnRejuvenate").addEventListener("click", () => {
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (t) {
        t.birthday = Math.max(0, currentDay - 1);
        t.age = currentDay - t.birthday;
      }
    });
    toast(`${cat.name} 已重设为 1 岁青春态！`, "ok");
  });

  vp.querySelector("#btnResetPedigree").addEventListener("click", () => {
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (t) {
        t.inbreeding = 0.0;
        t.parents = [-1, -1];
        s.pedigree_reset_keys = [...new Set([...(s.pedigree_reset_keys || []), t.key])];
      }
    });
    toast(`${cat.name} 的近亲系数与血缘父母已清零！`, "ok");
  });

  vp.querySelectorAll("[data-statarr]").forEach((inp) => {
    inp.addEventListener("change", (e) => {
      const arr = e.target.dataset.statarr;
      const idx = Number(e.target.dataset.statidx);
      const val = Number(e.target.value || 0);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t) t[arr][idx] = val;
      });
    });
  });

  vp.querySelectorAll("[data-statpreset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const v = Number(btn.dataset.statpreset);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t) t.base_stats = [v, v, v, v, v, v, v];
      });
    });
  });

  vp.querySelector("#btnClearInjStats").addEventListener("click", () => {
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (t) {
        t.injury_stats = [0, 0, 0, 0, 0, 0, 0];
        t.injury_name = "none";
      }
    });
  });
}

function renderAbilityCard(idx, label, abId) {
  const entry = store.idx.abilities.get(abId);
  const isEmpty = !abId || abId === "None";
  const canUpgrade = !isEmpty && !abId.endsWith("2") && store.idx.abilities.has(`${abId}2`);
  const nameZh = isEmpty ? "空槽位" : entry?.name_zh || abId;
  const clsLabel = entry?.class ? classZh(entry.class) : "";
  const sub = isEmpty
    ? "点击右侧「更换」从全中文图鉴挑选"
    : `${clsLabel}${clsLabel ? " · " : ""}${abId}${entry?.mana != null ? ` · 💧法力 ${entry.mana}` : ""}`;
  const desc = entry?.desc_zh || entry?.desc_en || "";

  return `
    <div class="slot-card ${isEmpty ? "" : "filled"}">
      <div class="row-between">
        <span class="slot-label">${label}</span>
        <div class="row">
          ${idx >= 2 && idx <= 5 ? `<button class="btn btn-xs btn-ghost" data-ab-rand="${idx}" title="从原版池随机此技能">🎲</button>` : ""}
          ${canUpgrade ? `<button class="btn btn-xs btn-emerald" data-ab-upgrade="${idx}" title="升级为 + 强化版本">升级 +</button>` : ""}
          <button class="btn btn-xs btn-primary" data-ab-pick="${idx}">更换</button>
          ${!isEmpty && idx >= 2 ? `<button class="btn btn-xs btn-ghost" data-ab-clear="${idx}">清空</button>` : ""}
        </div>
      </div>
      <div class="slot-name">${nameZh}</div>
      <div class="muted small mono">${sub}</div>
      ${desc ? `<div class="slot-desc">${formatBB(desc)}</div>` : ""}
    </div>
  `;
}

function renderSkillsTab(vp, cat, toast) {
  vp.innerHTML = `
    <div class="card mb-3">
      <div class="card-header row-wrap">
        <div>
          <h4 class="card-title">🎲 原版池随机技能</h4>
          <div class="muted small">严格从原版游戏职业池随机，绝不会出现调试技能、Boss 技能或废弃技能</div>
        </div>
        <div class="row-wrap">
          <select id="randPoolModeSel" class="input input-sm" style="width:auto">
            <option value="class" ${randPoolMode === "class" ? "selected" : ""}>当前职业原版池</option>
            <option value="class_plus_colorless" ${randPoolMode === "class_plus_colorless" ? "selected" : ""}>当前职业 + 无职通用池</option>
            <option value="all_vanilla" ${randPoolMode === "all_vanilla" ? "selected" : ""}>全职业原版池大乱斗</option>
          </select>
          <label class="small row" style="cursor:pointer">
            <input type="checkbox" id="chkRandUpgraded" ${randAllowUpgraded ? "checked" : ""} /> 允许随机出 + 强化版
          </label>
          <button class="btn btn-sm btn-ghost" id="btnRandActiveAll">🎲 重随 4 个主动技能</button>
          <button class="btn btn-sm btn-primary" id="btnRandAllSkills">🎲 重随全部技能与被动</button>
        </div>
      </div>
    </div>

    <div class="card mb-3">
      <div class="card-header">
        <h4 class="card-title">基础动作与 4 个主动技能</h4>
        <button class="btn btn-xs btn-emerald" id="btnUpgradeAllAb">全部主动技能一键升级 +</button>
      </div>
      <div class="grid-2 mb-2">
        ${renderAbilityCard(0, "移动技能", cat.abilities[0])}
        ${renderAbilityCard(1, "普通攻击", cat.abilities[1])}
      </div>
      <div class="grid-2">
        ${[2, 3, 4, 5].map((i) => renderAbilityCard(i, `主动技能 #${i - 1}`, cat.abilities[i])).join("")}
      </div>
    </div>

    <div class="card mb-3">
      <div class="card-header">
        <h4 class="card-title">遗传 / 备选主动槽位</h4>
        <label class="small row" style="cursor:pointer">
          <input type="checkbox" id="chkSyncInnate" ${syncInnateSkills ? "checked" : ""} /> 修改主动技能时自动同步到遗传槽位
        </label>
      </div>
      <div class="grid-2">
        ${[6, 7, 8, 9].map((i) => renderAbilityCard(i, `遗传技能槽 #${i - 5}`, cat.abilities[i])).join("")}
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <h4 class="card-title">被动技能（2 格）</h4>
        </div>
        <div class="form-stack">
          ${[0, 1]
            .map((i) => {
              const p = cat.passives[i];
              const isEmpty = !p || p.name === "None";
              const meta = store.idx.passives.get(p?.name);
              const desc = meta?.tiers?.[String(p?.tier || 1)] || meta?.desc_zh || "";
              return `
              <div class="slot-card ${isEmpty ? "" : "filled"}">
                <div class="row-between">
                  <span class="slot-label">被动槽 #${i + 1}</span>
                  <div class="row">
                    <button class="btn btn-xs btn-ghost" data-pa-rand="${i}" title="从原版池随机此被动">🎲</button>
                    ${
                      !isEmpty
                        ? `<button class="btn btn-xs ${p.tier >= 2 ? "btn-emerald" : "btn-ghost"}" data-pa-tier="${i}">${p.tier}级</button>`
                        : ""
                    }
                    <button class="btn btn-xs btn-primary" data-pa-pick="${i}">更换</button>
                    ${!isEmpty ? `<button class="btn btn-xs btn-ghost" data-pa-clear="${i}">清空</button>` : ""}
                  </div>
                </div>
                <div class="slot-name">${isEmpty ? "空槽位" : meta?.name_zh || p.name}</div>
                ${!isEmpty ? `<div class="muted small mono">${meta?.class ? classZh(meta.class) + " · " : ""}${p.name}</div>` : ""}
                ${desc ? `<div class="slot-desc">${formatBB(desc)}</div>` : ""}
              </div>`;
            })
            .join("")}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h4 class="card-title">精神失调 / 疾病（2 格）</h4>
          <button class="btn btn-xs btn-emerald" id="btnClearAllDisorders">清空全部失调</button>
        </div>
        <div class="form-stack">
          ${[2, 3]
            .map((i) => {
              const p = cat.passives[i];
              const isEmpty = !p || p.name === "None";
              const meta = store.idx.disorders.get(p?.name);
              const desc = meta?.tiers?.[String(p?.tier || 1)] || meta?.desc_zh || "";
              return `
              <div class="slot-card ${isEmpty ? "" : "warn"}">
                <div class="row-between">
                  <span class="slot-label">失调槽 #${i - 1}</span>
                  <div class="row">
                    ${
                      !isEmpty
                        ? `<button class="btn btn-xs btn-ghost" data-di-tier="${i}">${p.tier}级</button>`
                        : ""
                    }
                    <button class="btn btn-xs btn-primary" data-di-pick="${i}">更换</button>
                    ${!isEmpty ? `<button class="btn btn-xs btn-crimson" data-pa-clear="${i}">移除</button>` : ""}
                  </div>
                </div>
                <div class="slot-name">${isEmpty ? "无失调" : meta?.name_zh || p.name}</div>
                ${!isEmpty ? `<div class="muted small mono">${p.name}</div>` : ""}
                ${desc ? `<div class="slot-desc">${formatBB(desc)}</div>` : ""}
              </div>`;
            })
            .join("")}
        </div>
      </div>
    </div>
  `;

  vp.querySelector("#randPoolModeSel").addEventListener("change", (e) => {
    randPoolMode = e.target.value;
  });

  vp.querySelector("#chkRandUpgraded").addEventListener("change", (e) => {
    randAllowUpgraded = e.target.checked;
  });

  const runRandomize = async (scope, slotIndex = null, msg = "") => {
    try {
      const res = await api.randomizeSkills(cat, {
        mode: randPoolMode,
        allow_upgraded: randAllowUpgraded,
        scope,
        slot_index: slotIndex,
        sync_innate: syncInnateSkills,
      });
      updateState((s) => {
        const idx = s.cats.findIndex((x) => x.key === cat.key);
        if (idx >= 0) s.cats[idx] = res.cat;
      });
      if (msg) toast(msg, "ok");
    } catch (err) {
      toast(`随机技能失败：${err.message}`, "err");
    }
  };

  vp.querySelector("#btnRandActiveAll").addEventListener("click", () =>
    runRandomize("active_all", null, `已为 ${cat.name} 重新随机 4 个原版主动技能`)
  );
  vp.querySelector("#btnRandAllSkills").addEventListener("click", () =>
    runRandomize("all", null, `已为 ${cat.name} 重新随机全套原版技能与被动`)
  );
  vp.querySelectorAll("[data-ab-rand]").forEach((b) => {
    b.addEventListener("click", () => runRandomize("slot_active", Number(b.dataset.abRand)));
  });
  vp.querySelectorAll("[data-pa-rand]").forEach((b) => {
    b.addEventListener("click", () => runRandomize("slot_passive", Number(b.dataset.paRand)));
  });

  vp.querySelector("#chkSyncInnate").addEventListener("change", (e) => {
    syncInnateSkills = e.target.checked;
  });

  vp.querySelector("#btnUpgradeAllAb").addEventListener("click", () => {
    let count = 0;
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (!t) return;
      for (const i of [2, 3, 4, 5]) {
        const cur = t.abilities[i];
        if (cur && cur !== "None" && !cur.endsWith("2") && store.idx.abilities.has(`${cur}2`)) {
          t.abilities[i] = `${cur}2`;
          count++;
        }
      }
    });
    toast(count ? `已升级 ${count} 个主动技能为 + 版本！` : "当前技能均已是最高版本或无对应+版本", "ok");
  });

  vp.querySelectorAll("[data-ab-upgrade]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.abUpgrade);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t && store.idx.abilities.has(`${t.abilities[idx]}2`)) {
          t.abilities[idx] = `${t.abilities[idx]}2`;
        }
      });
    });
  });

  vp.querySelectorAll("[data-ab-clear]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.abClear);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (!t) return;
        t.abilities[idx] = "None";
        if (syncInnateSkills && idx >= 2 && idx <= 5) t.abilities[idx + 4] = "None";
      });
    });
  });

  vp.querySelectorAll("[data-ab-pick]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.abPick);
      const slotType = idx === 0 ? "move" : idx === 1 ? "basic" : "active";
      openCatalogPicker({
        mode: "ability",
        slot: slotType,
        defaultClass: idx === 0 ? "Move" : idx === 1 ? "Basic" : cat.cat_class,
        allowNone: idx >= 2,
        title: `选择${idx === 0 ? "移动技能" : idx === 1 ? "普通攻击" : "主动技能"}`,
        onPick: (picked) => {
          const val = picked ? picked.id : idx === 0 ? "DefaultMove" : idx === 1 ? "BasicShortLobbed" : "None";
          updateState((s) => {
            const t = s.cats.find((x) => x.key === cat.key);
            if (!t) return;
            t.abilities[idx] = val;
            if (syncInnateSkills && idx >= 2 && idx <= 5) {
              t.abilities[idx + 4] = val.endsWith("2") && store.idx.abilities.has(val.slice(0, -1)) ? val.slice(0, -1) : val;
            }
          });
        },
      });
    });
  });

  vp.querySelectorAll("[data-pa-pick]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.paPick);
      openCatalogPicker({
        mode: "passive",
        defaultClass: cat.cat_class,
        allowNone: true,
        title: `选择被动技能 #${idx + 1}`,
        onPick: (picked) => {
          updateState((s) => {
            const t = s.cats.find((x) => x.key === cat.key);
            if (!t) return;
            t.passives[idx] = { name: picked ? picked.id : "None", tier: picked ? 2 : 1 };
          });
        },
      });
    });
  });

  vp.querySelectorAll("[data-pa-tier]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.paTier);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t) t.passives[idx].tier = t.passives[idx].tier === 1 ? 2 : 1;
      });
    });
  });

  vp.querySelectorAll("[data-di-pick]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.diPick);
      openCatalogPicker({
        mode: "disorder",
        allowNone: true,
        title: `选择失调/疾病 #${idx - 1}`,
        onPick: (picked) => {
          updateState((s) => {
            const t = s.cats.find((x) => x.key === cat.key);
            if (t) t.passives[idx] = { name: picked ? picked.id : "None", tier: 1 };
          });
        },
      });
    });
  });

  vp.querySelectorAll("[data-di-tier]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.diTier);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t) t.passives[idx].tier = (t.passives[idx].tier % 3) + 1;
      });
    });
  });

  vp.querySelectorAll("[data-pa-clear]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.paClear);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t) t.passives[idx] = { name: "None", tier: 1 };
      });
    });
  });

  vp.querySelector("#btnClearAllDisorders").addEventListener("click", () => {
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (t) {
        t.passives[2] = { name: "None", tier: 1 };
        t.passives[3] = { name: "None", tier: 1 };
      }
    });
  });
}

function renderItemsTab(vp, cat, toast) {
  vp.innerHTML = `
    <div class="card">
      <div class="card-header">
        <h4 class="card-title">猫咪随身 5 格装备栏</h4>
        <button class="btn btn-xs btn-ghost" id="btnUnequipAll">全部卸下</button>
      </div>
      <div class="grid-auto">
        ${EQUIP_SLOTS.map((slot) => {
          const it = cat.items?.[slot.idx];
          const meta = it ? store.idx.items.get(it.name) : null;
          const desc = meta?.desc_zh || meta?.desc_en || "";
          return `
            <div class="slot-card ${it ? "filled" : ""}">
              <div class="row-between">
                <span class="slot-label">${slot.label}</span>
                <div class="row">
                  <button class="btn btn-xs btn-primary" data-item-pick="${slot.idx}" data-item-kind="${slot.kind}">选择装备</button>
                  ${it ? `<button class="btn btn-xs btn-ghost" data-item-clear="${slot.idx}">卸下</button>` : ""}
                </div>
              </div>
              <div class="slot-name">${it ? meta?.name_zh || it.name : "未装备"}</div>
              ${
                it
                  ? `
                <div class="muted small mono">${it.name} ${meta?.sets?.length ? `· 套装: ${meta.sets.join("/")}` : ""}</div>
                <div class="row mt-2">
                  <span class="small muted">充能 (-1=永久):</span>
                  <input type="number" class="stat-num-input" data-item-charges="${slot.idx}" value="${it.charges}" />
                </div>
                ${desc ? `<div class="slot-desc">${formatBB(desc)}</div>` : ""}
              `
                  : `<div class="muted small">点击「选择装备」从${itemKindZh(slot.kind)}图鉴装配</div>`
              }
            </div>
          `;
        }).join("")}
      </div>
    </div>
  `;

  vp.querySelector("#btnUnequipAll").addEventListener("click", () => {
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (t) t.items = [null, null, null, null, null];
    });
    toast(`已卸下 ${cat.name} 的全部装备`, "ok");
  });

  vp.querySelectorAll("[data-item-clear]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.itemClear);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t) t.items[idx] = null;
      });
    });
  });

  vp.querySelectorAll("[data-item-charges]").forEach((inp) => {
    inp.addEventListener("change", (e) => {
      const idx = Number(e.target.dataset.itemCharges);
      const val = Number(e.target.value || -1);
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t && t.items[idx]) t.items[idx].charges = val;
      });
    });
  });

  vp.querySelectorAll("[data-item-pick]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.itemPick);
      const kind = b.dataset.itemKind;
      openCatalogPicker({
        mode: "item",
        slot: kind,
        allowNone: true,
        title: `选择 ${EQUIP_SLOTS[idx].label}`,
        onPick: (picked) => {
          updateState((s) => {
            const t = s.cats.find((x) => x.key === cat.key);
            if (!t) return;
            if (!picked) {
              t.items[idx] = null;
            } else {
              t.items[idx] = {
                ver: 5,
                name: picked.id,
                sub: "",
                charges: picked.consumable ? Math.max(1, picked.charges || 1) : -1,
                u1: picked.aux || 0,
                u2: 0,
                u3: 1000 + Math.floor(Math.random() * 500),
                u4: 255,
                u5: 1,
              };
            }
          });
        },
      });
    });
  });
}

function getMutCategory(slot) {
  if (slot.startsWith("leg")) return "legs";
  if (slot.startsWith("eye_")) return "eyes";
  if (slot.startsWith("eyebrow_")) return "eyebrows";
  if (slot.startsWith("ear_")) return "ears";
  return slot;
}

function renderMutationsTab(vp, cat, toast) {
  vp.innerHTML = `
    <div class="card">
      <div class="card-header row-wrap">
        <div>
          <h4 class="card-title">14 解剖部位与毛皮变异工坊</h4>
          <div class="muted small">点击任意部位可浏览全部正面变异或修复先天缺陷</div>
        </div>
        <div class="row-wrap">
          <label class="small row" style="cursor:pointer">
            <input type="checkbox" id="chkMirrorMuts" ${mirrorMutations ? "checked" : ""} /> 左右对称部位自动同步（眼/眉/耳/四肢）
          </label>
          <button class="btn btn-xs btn-emerald" id="btnCleanNegMuts">一键清除所有负面/缺陷变异</button>
        </div>
      </div>

      <div class="grid-3">
        ${MUTATION_SLOTS.map((m) => {
          const val = cat.mutations?.[m.slot];
          const mcat = getMutCategory(m.slot);
          const meta = val != null ? store.idx.mutations.get(`${mcat}:${val}`) : null;
          const isBad = meta && (meta.is_negative || meta.is_defect || val < 0 || val >= 700);
          const statText = meta ? formatStatsZh(meta.stats) : "";

          return `
            <div class="slot-card ${val != null ? (isBad ? "warn" : "filled") : ""}">
              <div class="row-between">
                <span class="slot-label">${m.label}</span>
                <div class="row">
                  <button class="btn btn-xs btn-primary" data-mut-pick="${m.slot}">选择</button>
                  ${val != null ? `<button class="btn btn-xs btn-ghost" data-mut-clear="${m.slot}">还原</button>` : ""}
                </div>
              </div>
              <div class="slot-name">${val != null ? `${meta?.name_zh || meta?.name || "变异"} (#${val})` : "正常外观"}</div>
              ${statText ? `<div class="muted small mono">${statText}</div>` : ""}
              ${meta?.desc_zh ? `<div class="slot-desc">${formatBB(meta.desc_zh)}</div>` : ""}
            </div>
          `;
        }).join("")}
      </div>
    </div>
  `;

  vp.querySelector("#chkMirrorMuts").addEventListener("change", (e) => {
    mirrorMutations = e.target.checked;
  });

  vp.querySelector("#btnCleanNegMuts").addEventListener("click", () => {
    let cleaned = 0;
    updateState((s) => {
      const t = s.cats.find((x) => x.key === cat.key);
      if (!t) return;
      for (const m of MUTATION_SLOTS) {
        const val = t.mutations?.[m.slot];
        if (val == null) continue;
        const meta = store.idx.mutations.get(`${getMutCategory(m.slot)}:${val}`);
        if (val < 0 || val >= 700 || meta?.is_negative || meta?.is_defect) {
          t.mutations[m.slot] = null;
          cleaned++;
        }
      }
    });
    toast(cleaned ? `已清除 ${cleaned} 个负面/缺陷变异` : "未检测到负面或缺陷变异", "ok");
  });

  const applySlotValue = (targetCat, slotName, val) => {
    targetCat.mutations[slotName] = val;
    if (!mirrorMutations) return;
    const def = MUTATION_SLOTS.find((x) => x.slot === slotName);
    if (def?.pair === "legs") {
      for (const ls of ["leg1", "leg2", "leg3", "leg4"]) targetCat.mutations[ls] = val;
    } else if (def?.pair) {
      targetCat.mutations[def.pair] = val;
    }
  };

  vp.querySelectorAll("[data-mut-clear]").forEach((b) => {
    b.addEventListener("click", () => {
      const slot = b.dataset.mutClear;
      updateState((s) => {
        const t = s.cats.find((x) => x.key === cat.key);
        if (t) applySlotValue(t, slot, null);
      });
    });
  });

  vp.querySelectorAll("[data-mut-pick]").forEach((b) => {
    b.addEventListener("click", () => {
      const slot = b.dataset.mutPick;
      openCatalogPicker({
        mode: "mutation",
        slot,
        allowNone: true,
        title: `选择 ${MUTATION_SLOTS.find((x) => x.slot === slot)?.label || slot} 变异`,
        onPick: (picked) => {
          updateState((s) => {
            const t = s.cats.find((x) => x.key === cat.key);
            if (t) applySlotValue(t, slot, picked ? picked.id : null);
          });
        },
      });
    });
  });
}
