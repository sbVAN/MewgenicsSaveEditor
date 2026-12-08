/** 🎒 仓库、背包与垃圾桶管理器 */

import { openCatalogPicker } from "./picker_modal.js";
import { formatBB, getProp, itemKindZh, setProp, store, updateState } from "./state.js";

let invSearch = "";

export function renderInventoryView(container, { toast }) {
  const st = store.state;
  if (!st) {
    container.innerHTML = `<div class="card">请先打开一个存档。</div>`;
    return;
  }

  const inv = st.inventory || { storage: [], backpack: [], trash: [] };
  const activeKey = store.invTab || "storage";
  const items = inv[activeKey] || [];
  const storageLv = Number(getProp("house_storage_upgrades", 0) || 0);
  const q = invSearch.trim().toLowerCase();

  const filtered = items
    .map((it, idx) => ({ it, idx }))
    .filter(({ it }) => {
      if (!q) return true;
      const meta = store.idx.items.get(it.name);
      const hay = `${it.name} ${meta?.name_zh || ""} ${meta?.name_en || ""} ${meta?.desc_zh || ""}`.toLowerCase();
      return hay.includes(q);
    });

  container.innerHTML = `
    <div class="card mb-3">
      <div class="row-between row-wrap">
        <div class="chip-bar">
          ${[
            ["storage", `🏠 小屋仓库 (${inv.storage.length})`],
            ["backpack", `🎒 冒险随身背包 (${inv.backpack.length})`],
            ["trash", `🗑️ 垃圾桶 (${inv.trash.length})`],
          ]
            .map(
              ([k, lbl]) =>
                `<button class="chip ${activeKey === k ? "active" : ""}" data-invtab="${k}">${lbl}</button>`
            )
            .join("")}
        </div>

        <div class="row-wrap">
          <span class="badge badge-blue">仓库扩容等级：${storageLv} / 7</span>
          ${
            storageLv < 7
              ? `<button class="btn btn-sm btn-emerald" id="btnMaxStorage">一键扩容仓库至满级 (10×10)</button>`
              : ""
          }
          <button class="btn btn-sm btn-primary" id="btnAddItemToInv">+ 从图鉴添加物品/装备/消耗品</button>
        </div>
      </div>

      <div class="row mt-3">
        <input type="search" id="invSearchInp" class="input" placeholder="在当前容器内搜索物品（中文名/英文/效果）..." value="${invSearch}" />
      </div>
    </div>

    <div class="grid-auto" id="invGrid"></div>
  `;

  const grid = container.querySelector("#invGrid");
  if (!filtered.length) {
    grid.innerHTML = `<div class="card muted">当前容器暂无物品，点击上方「+ 从图鉴添加物品」可任意挑选 1100+ 件装备与消耗品。</div>`;
  } else {
    for (const { it, idx } of filtered) {
      const meta = store.idx.items.get(it.name);
      const card = document.createElement("div");
      card.className = "slot-card filled";
      const desc = meta?.desc_zh || meta?.desc_en || "";
      card.innerHTML = `
        <div class="row-between">
          <span class="slot-label">${itemKindZh(meta?.kind)}${meta?.consumable ? " · 消耗品" : ""}</span>
          <div class="row">
            ${
              activeKey !== "storage"
                ? `<button class="btn btn-xs btn-ghost" data-move-to="storage" data-idx="${idx}">移入仓库</button>`
                : `<button class="btn btn-xs btn-ghost" data-move-to="backpack" data-idx="${idx}">移入背包</button>`
            }
            <button class="btn btn-xs btn-crimson" data-del-inv="${idx}">删除</button>
          </div>
        </div>
        <div class="slot-name">${meta?.name_zh || it.name}</div>
        <div class="muted small mono">${it.name}${meta?.sets?.length ? ` · 套装: ${meta.sets.join("/")}` : ""}</div>
        <div class="row mt-2">
          <span class="small muted">充能/次数 (-1=永久):</span>
          <input type="number" class="stat-num-input" data-inv-charges="${idx}" value="${it.charges}" />
        </div>
        ${desc ? `<div class="slot-desc">${formatBB(desc)}</div>` : ""}
      `;
      grid.appendChild(card);
    }
  }

  container.querySelectorAll("[data-invtab]").forEach((b) => {
    b.addEventListener("click", () => {
      store.invTab = b.dataset.invtab;
      renderInventoryView(container, { toast });
    });
  });

  container.querySelector("#invSearchInp").addEventListener("input", (e) => {
    invSearch = e.target.value;
    renderInventoryView(container, { toast });
    const inp = container.querySelector("#invSearchInp");
    inp.focus();
    inp.setSelectionRange(inp.value.length, inp.value.length);
  });

  container.querySelector("#btnMaxStorage")?.addEventListener("click", () => {
    setProp("house_storage_upgrades", 7, "int");
    toast("已将仓库升级至满级 10×10！", "ok");
  });

  container.querySelector("#btnAddItemToInv").addEventListener("click", () => {
    openCatalogPicker({
      mode: "item",
      slot: "all",
      allowNone: false,
      title: `向「${activeKey === "storage" ? "小屋仓库" : activeKey === "backpack" ? "随身背包" : "垃圾桶"}」添加物品`,
      onPick: (picked) => {
        if (!picked) return;
        updateState((s) => {
          const list = s.inventory[activeKey];
          const maxU3 = Math.max(1000, ...list.map((x) => Number(x.u3 || 1000)));
          list.push({
            ver: 5,
            name: picked.id,
            sub: "",
            charges: picked.consumable ? Math.max(1, picked.charges || 1) : -1,
            u1: picked.aux || 0,
            u2: 0,
            u3: maxU3 + 1,
            u4: 255,
            u5: activeKey === "storage" ? 1 : 0,
          });
        });
        toast(`已添加 ${picked.name_zh || picked.id}`, "ok");
      },
    });
  });

  container.querySelectorAll("[data-inv-charges]").forEach((inp) => {
    inp.addEventListener("change", (e) => {
      const idx = Number(e.target.dataset.invCharges);
      const val = Number(e.target.value || -1);
      updateState((s) => {
        if (s.inventory[activeKey][idx]) s.inventory[activeKey][idx].charges = val;
      });
    });
  });

  container.querySelectorAll("[data-del-inv]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.delInv);
      updateState((s) => {
        s.inventory[activeKey].splice(idx, 1);
      });
    });
  });

  container.querySelectorAll("[data-move-to]").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.idx);
      const dest = b.dataset.moveTo;
      updateState((s) => {
        const [item] = s.inventory[activeKey].splice(idx, 1);
        if (item) s.inventory[dest].push(item);
      });
    });
  });
}
