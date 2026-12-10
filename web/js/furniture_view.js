/** 🏠 家具摆放与房屋扩建管理 */

import { openCatalogPicker } from "./picker_modal.js";
import { ROOM_LABELS, formatBB, furnStatZh, store, updateState } from "./state.js";

const STAT_ZH = {
  Comfort: "舒适",
  Appeal: "魅力",
  Health: "健康",
  Evolution: "进化",
  Stimulation: "刺激",
  FoodStorage: "储粮上限",
  BreedSuppression: "压制繁殖",
  FightBonusRewards: "战斗奖励+",
  FightRisk: "冲突风险",
};

const IDOL_IDS = [
  "special_comfortidol",
  "special_appealidol",
  "special_healthidol",
  "special_evolutionidol",
  "special_stimulationidol",
  "special_foodbox",
];

function computeRoomStats(furnitureList, roomFilter) {
  const totals = {
    Comfort: 0,
    Appeal: 0,
    Health: 0,
    Evolution: 0,
    Stimulation: 0,
    FoodStorage: 0,
  };
  for (const f of furnitureList) {
    if (roomFilter !== "all" && f.room !== roomFilter) continue;
    const meta = store.idx.furniture.get(f.id);
    if (!meta?.stats) continue;
    for (const [k, v] of Object.entries(meta.stats)) {
      if (k in totals) totals[k] += Number(v);
    }
  }
  return totals;
}

export function renderFurnitureView(container, { toast }) {
  const st = store.state;
  if (!st) {
    container.innerHTML = `<div class="card">请先打开一个存档。</div>`;
    return;
  }

  const furn = st.furniture || [];
  const roomsUsed = [...new Set(["Floor1_Large", "Attic", "Floor1_Small", "Floor2_Large", "Floor2_Small", ...furn.map((f) => f.room)])];
  const activeRoom = store.furnRoom || "all";
  const visible = furn.filter((f) => activeRoom === "all" || f.room === activeRoom);
  const stats = computeRoomStats(furn, activeRoom);
  const poopCount = furn.filter((f) => f.id === "poop").length;

  const unlockedRooms = new Set(st.house_unlocks?.rooms || []);

  container.innerHTML = `
    <div class="card mb-3">
      <div class="row-between row-wrap">
        <div class="chip-bar">
          <button class="chip ${activeRoom === "all" ? "active" : ""}" data-froom="all">全部房间 (${furn.length})</button>
          ${roomsUsed
            .map((rm) => {
              const cnt = furn.filter((f) => f.room === rm).length;
              return `<button class="chip ${activeRoom === rm ? "active" : ""}" data-froom="${rm}">${ROOM_LABELS[rm] || rm} (${cnt})</button>`;
            })
            .join("")}
        </div>
        <div class="row-wrap">
          <button class="btn btn-xs btn-emerald" id="btnCleanPoop" ${poopCount ? "" : "disabled"}>🧹 清理便便 (${poopCount})</button>
          <button class="btn btn-xs btn-ghost" id="btnAddIdolSet">🏛️ 放置全套神像+食物箱</button>
          <button class="btn btn-sm btn-primary" id="btnAddFurniture">+ 添加家具</button>
        </div>
      </div>

      <div class="row-wrap mt-3">
        ${Object.entries(stats)
          .map(
            ([k, v]) =>
              `<span class="badge ${v >= 0 ? "badge-emerald" : "badge-crimson"}">${STAT_ZH[k] || k}: ${v > 0 ? "+" + v : v}</span>`
          )
          .join("")}
      </div>
    </div>

    <div class="card mb-3">
      <div class="card-header">
        <h4 class="card-title">房屋扩建解锁</h4>
        <button class="btn btn-xs btn-emerald" id="btnUnlockAllRooms">一键全解锁</button>
      </div>
      <div class="row-wrap">
        ${(store.catalog?.house_upgrades || [])
          .map(
            (u) => `
          <label class="badge ${unlockedRooms.has(u.id) ? "badge-emerald" : "badge-neutral"}" style="cursor:pointer;padding:6px 10px">
            <input type="checkbox" data-room-unlock="${u.id}" ${unlockedRooms.has(u.id) ? "checked" : ""} />
            ${u.name_zh}
          </label>
        `
          )
          .join("")}
      </div>
    </div>

    <div class="grid-auto" id="furnGrid"></div>
  `;

  const grid = container.querySelector("#furnGrid");
  if (!visible.length) {
    grid.innerHTML = `<div class="card muted">当前筛选房间暂无家具。</div>`;
  } else {
    for (const f of visible) {
      const meta = store.idx.furniture.get(f.id);
      const card = document.createElement("div");
      card.className = `slot-card ${f.id === "poop" ? "warn" : "filled"}`;
      const statBadges = Object.entries(meta?.stats || {})
        .map(
          ([k, v]) =>
            `<span class="badge ${v >= 0 ? "badge-emerald" : "badge-crimson"}">${furnStatZh(k)} ${v > 0 ? "+" + v : v}</span>`
        )
        .join(" ");

      card.innerHTML = `
        <div class="row-between">
          <span class="slot-label">#${f.key} · ${ROOM_LABELS[f.room] || f.room}</span>
          <button class="btn btn-xs btn-crimson" data-del-furn="${f.key}">移除</button>
        </div>
        <div class="slot-name">${meta?.name_zh || f.id}</div>
        <div class="muted small mono">${f.id} · 坐标(${f.x}, ${f.y}, ${f.z})</div>
        <div class="row-wrap mt-2">${statBadges}</div>
        ${meta?.desc_zh ? `<div class="slot-desc">${formatBB(meta.desc_zh)}</div>` : ""}
      `;
      grid.appendChild(card);
    }
  }

  container.querySelectorAll("[data-froom]").forEach((b) => {
    b.addEventListener("click", () => {
      store.furnRoom = b.dataset.froom;
      renderFurnitureView(container, { toast });
    });
  });

  container.querySelector("#btnCleanPoop")?.addEventListener("click", () => {
    updateState((s) => {
      const del = s.deleted_furniture_keys || [];
      s.furniture = s.furniture.filter((f) => {
        if (f.id === "poop") {
          del.push(f.key);
          return false;
        }
        return true;
      });
      s.deleted_furniture_keys = del;
    });
    toast(`已清理 ${poopCount} 坨便便！`, "ok");
  });

  container.querySelector("#btnAddIdolSet").addEventListener("click", () => {
    const targetRoom = activeRoom === "all" ? "Floor1_Large" : activeRoom;
    let added = 0;
    updateState((s) => {
      const exist = new Set(s.furniture.map((f) => f.id));
      let maxKey = Math.max(0, ...s.furniture.map((f) => Number(f.key)));
      IDOL_IDS.forEach((fid, idx) => {
        if (!exist.has(fid)) {
          maxKey += 1;
          s.furniture.push({
            key: maxKey,
            ver: 1,
            id: fid,
            sub: "",
            room: targetRoom,
            x: -6 + idx * 2,
            y: -10,
            z: idx,
            a: 1,
            b: 1,
          });
          added++;
        }
      });
    });
    toast(added ? `已在${ROOM_LABELS[targetRoom] || targetRoom}放置 ${added} 座神像与食物箱！` : "神像套装已存在于屋中", "ok");
  });

  container.querySelector("#btnAddFurniture").addEventListener("click", () => {
    const targetRoom = activeRoom === "all" ? "Floor1_Large" : activeRoom;
    openCatalogPicker({
      mode: "furniture",
      allowNone: false,
      title: `向 ${ROOM_LABELS[targetRoom] || targetRoom} 添加家具`,
      onPick: (picked) => {
        if (!picked) return;
        updateState((s) => {
          const maxKey = Math.max(0, ...s.furniture.map((f) => Number(f.key)));
          s.furniture.push({
            key: maxKey + 1,
            ver: 1,
            id: picked.id,
            sub: "",
            room: targetRoom,
            x: 0,
            y: -10,
            z: s.furniture.length % 12,
            a: 1,
            b: 1,
          });
        });
        toast(`已添加家具：${picked.name_zh || picked.id}`, "ok");
      },
    });
  });

  container.querySelectorAll("[data-del-furn]").forEach((b) => {
    b.addEventListener("click", () => {
      const fk = Number(b.dataset.delFurn);
      updateState((s) => {
        s.furniture = s.furniture.filter((f) => Number(f.key) !== fk);
        s.deleted_furniture_keys = [...(s.deleted_furniture_keys || []), fk];
      });
    });
  });

  container.querySelectorAll("[data-room-unlock]").forEach((chk) => {
    chk.addEventListener("change", (e) => {
      const rid = e.target.dataset.roomUnlock;
      updateState((s) => {
        const list = new Set(s.house_unlocks.rooms || []);
        if (e.target.checked) list.add(rid);
        else list.delete(rid);
        s.house_unlocks.rooms = [...list];
        if (Array.isArray(s.house_unlocks.available_upgrades)) {
          s.house_unlocks.available_upgrades = s.house_unlocks.available_upgrades.filter((u) => !list.has(u));
        }
      });
    });
  });

  container.querySelector("#btnUnlockAllRooms").addEventListener("click", () => {
    updateState((s) => {
      s.house_unlocks.rooms = (store.catalog?.house_upgrades || []).map((u) => u.id);
      if (Array.isArray(s.house_unlocks.available_upgrades)) {
        const unlockedSet = new Set(s.house_unlocks.rooms);
        s.house_unlocks.available_upgrades = s.house_unlocks.available_upgrades.filter((u) => !unlockedSet.has(u));
      }
    });
    toast("已解锁全部房屋扩建房间！", "ok");
  });
}
