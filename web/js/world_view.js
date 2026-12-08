/** 🌍 全局资源、职业/地图解锁与高级属性编辑 */

import { api } from "./api.js";
import { getProp, setCatalog, setProp, store, updateState } from "./state.js";

let propSearch = "";

export function renderWorldView(container, { toast }) {
  const st = store.state;
  if (!st) {
    container.innerHTML = `<div class="card">请先打开一个存档。</div>`;
    return;
  }

  const unlockedClasses = new Set(st.unlocks?.lists?.[0] || []);
  const allClasses = store.catalog?.classes || [];
  const allAreas = store.catalog?.areas || [];
  const tinkFlags = store.catalog?.tink_flags || [];

  const coreFields = [
    ["house_gold", "小屋金币", "int"],
    ["house_food", "小屋食物", "int"],
    ["current_day", "当前天数", "int"],
    ["blank_collars", "空白项圈数量", "int"],
    ["house_storage_upgrades", "仓库扩容等级 (0-7)", "int"],
    ["adventure_coins", "冒险携带金币", "int"],
    ["adventure_food", "冒险携带食物", "int"],
    ["adventure_furniture_boxes", "冒险家具箱数", "int"],
    ["savescumlocation", "防 SL 惩罚计数 (0=干净)", "int"],
  ];

  const propEntries = Object.entries(st.properties || {})
    .filter(([k]) => !propSearch.trim() || k.toLowerCase().includes(propSearch.trim().toLowerCase()));

  container.innerHTML = `
    <div class="grid-2 mb-3">
      <div class="card">
        <div class="card-header">
          <h4 class="card-title">经济、战棋补给与世界状态</h4>
          <button class="btn btn-xs btn-emerald" id="btnZeroSaveScum">清零防SL惩罚</button>
        </div>
        <div class="grid-2">
          ${coreFields
            .map(
              ([k, lbl, tp]) => `
            <label class="field">
              <span>${lbl}</span>
              <input type="number" class="input input-sm" data-core-prop="${k}" data-prop-type="${tp}" value="${Number(getProp(k, 0) || 0)}" />
            </label>
          `
            )
            .join("")}
          <label class="field">
            <span>小屋当前天气</span>
            <input type="text" class="input input-sm" id="inpWeather" value="${String(getProp("current_house_weather", "") || "")}" placeholder="留空表示晴空" />
          </label>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h4 class="card-title">Tink 繁育情报与系统开关</h4>
          <button class="btn btn-xs btn-emerald" id="btnAllTink">全部解锁</button>
        </div>
        <div class="form-stack">
          ${tinkFlags
            .map((tf) => {
              const on = Boolean(Number(getProp(tf.flag, 0)));
              return `
              <label class="row" style="cursor:pointer">
                <input type="checkbox" data-prop-toggle="${tf.flag}" ${on ? "checked" : ""} />
                <span>${tf.name_zh}</span>
              </label>`;
            })
            .join("")}
          <hr style="border:none;border-top:1px solid var(--border-soft);width:100%" />
          <div class="small muted">
            <strong>NPC 进度总览：</strong>共记录 ${st.npc_summary?.npc_count || 0} 条任务组 · 已记录事件/进度标记 ${(st.npc_summary?.tokens || []).length} 项
          </div>
          <div class="small muted">
            <strong>历史通关队伍数：</strong>${st.winning_teams_count || 0} 支
          </div>
          <div class="row mt-2">
            <input type="text" id="gpakPathInp" class="input input-sm" placeholder="留空自动读取游戏 resources.gpak 路径..." />
            <button class="btn btn-xs btn-primary" id="btnSyncGpak" style="white-space:nowrap">从游戏重新同步图鉴</button>
          </div>
        </div>
      </div>
    </div>

    <div class="grid-2 mb-3">
      <div class="card">
        <div class="card-header">
          <h4 class="card-title">14 种职业项圈解锁</h4>
          <button class="btn btn-xs btn-emerald" id="btnUnlockAllClasses">全部解锁 (14/14)</button>
        </div>
        <div class="row-wrap">
          ${allClasses
            .map(
              (c) => `
            <label class="badge ${unlockedClasses.has(c.id) ? "badge-emerald" : "badge-neutral"}" style="cursor:pointer;padding:6px 10px">
              <input type="checkbox" data-cls-unlock="${c.id}" ${unlockedClasses.has(c.id) ? "checked" : ""} />
              ${c.name_zh}
            </label>
          `
            )
            .join("")}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h4 class="card-title">冒险地图区域解锁</h4>
          <button class="btn btn-xs btn-emerald" id="btnUnlockAllAreas">全部解锁 (${allAreas.length}/${allAreas.length})</button>
        </div>
        <div class="row-wrap">
          ${allAreas
            .map((a) => {
              const on = Boolean(Number(getProp(a.flag, 0)));
              return `
              <label class="badge ${on ? "badge-emerald" : "badge-neutral"}" style="cursor:pointer;padding:6px 10px">
                <input type="checkbox" data-prop-toggle="${a.flag}" ${on ? "checked" : ""} />
                ${a.name_zh}
              </label>`;
            })
            .join("")}
        </div>
      </div>
    </div>

    <details class="card">
      <summary style="cursor:pointer;font-weight:800">🔧 高级：原始 properties 键值表 (${Object.keys(st.properties || {}).length} 项)</summary>
      <div class="row mt-3 mb-2">
        <input type="search" id="propSearchInp" class="input input-sm" placeholder="过滤属性 key..." value="${propSearch}" />
      </div>
      <div style="max-height:320px;overflow-y:auto">
        <table class="stat-table">
          <thead>
            <tr><th>Key</th><th>类型</th><th>当前值</th></tr>
          </thead>
          <tbody>
            ${propEntries
              .map(([k, obj]) => {
                const readonly = obj.type === "bytes";
                const disp = readonly ? `<bytes ${(obj.value || "").length} b64>` : String(obj.value ?? "");
                return `
                <tr>
                  <td class="mono small">${k}</td>
                  <td class="mono small muted">${obj.type}</td>
                  <td>
                    ${
                      readonly
                        ? `<span class="muted small mono">${disp}</span>`
                        : `<input type="${obj.type === "int" || obj.type === "float" ? "number" : "text"}" class="input input-sm" data-raw-prop="${k}" data-raw-type="${obj.type}" value="${disp.replaceAll('"', "&quot;")}" />`
                    }
                  </td>
                </tr>`;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    </details>
  `;

  container.querySelectorAll("[data-core-prop]").forEach((inp) => {
    inp.addEventListener("change", (e) => {
      setProp(e.target.dataset.coreProp, Number(e.target.value || 0), e.target.dataset.propType);
    });
  });

  container.querySelector("#inpWeather").addEventListener("change", (e) => {
    setProp("current_house_weather", e.target.value.trim(), "str");
  });

  container.querySelector("#btnZeroSaveScum").addEventListener("click", () => {
    setProp("savescumlocation", 0, "int");
    toast("防 SL 计数 (savescumlocation) 已清零！", "ok");
  });

  container.querySelectorAll("[data-prop-toggle]").forEach((chk) => {
    chk.addEventListener("change", (e) => {
      setProp(e.target.dataset.propToggle, e.target.checked ? 1 : 0, "int");
    });
  });

  container.querySelector("#btnAllTink").addEventListener("click", () => {
    updateState((s) => {
      for (const tf of tinkFlags) s.properties[tf.flag] = { type: "int", value: 1 };
    });
    toast("已解锁 Tink 全部 6 项猫咪信息面板！", "ok");
  });

  container.querySelector("#btnSyncGpak")?.addEventListener("click", async () => {
    const btn = container.querySelector("#btnSyncGpak");
    const gpakPath = container.querySelector("#gpakPathInp")?.value.trim() || null;
    btn.disabled = true;
    try {
      const res = await api.syncGpak(gpakPath);
      const catRes = await api.getCatalog();
      setCatalog(catRes.catalog, catRes.archetypes);
      const statusEl = document.getElementById("catalogStatus");
      if (statusEl) {
        const cnt = res.counts;
        statusEl.textContent = `图鉴已就绪 (${res.source}): ${cnt.abilities}技能 / ${cnt.passives}被动 / ${cnt.items}装备 / ${cnt.mutations}变异 / ${cnt.furniture}家具`;
      }
      toast(`已同步游戏图鉴 (${res.source})：${res.counts.abilities} 技能 / ${res.counts.items} 装备`, "ok");
    } catch (err) {
      toast(`同步图鉴失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
    }
  });

  container.querySelectorAll("[data-cls-unlock]").forEach((chk) => {
    chk.addEventListener("change", (e) => {
      const cid = e.target.dataset.clsUnlock;
      updateState((s) => {
        const list = new Set(s.unlocks.lists[0] || []);
        if (e.target.checked) list.add(cid);
        else list.delete(cid);
        s.unlocks.lists[0] = [...list];
      });
    });
  });

  container.querySelector("#btnUnlockAllClasses").addEventListener("click", () => {
    updateState((s) => {
      s.unlocks.lists[0] = allClasses.map((c) => c.id);
    });
    toast("已解锁全部 14 个职业项圈！", "ok");
  });

  container.querySelector("#btnUnlockAllAreas").addEventListener("click", () => {
    updateState((s) => {
      for (const a of allAreas) s.properties[a.flag] = { type: "int", value: 1 };
    });
    toast("已解锁全部冒险地图区域！", "ok");
  });

  container.querySelector("#propSearchInp")?.addEventListener("input", (e) => {
    propSearch = e.target.value;
    renderWorldView(container, { toast });
    const inp = container.querySelector("#propSearchInp");
    inp.focus();
    inp.setSelectionRange(inp.value.length, inp.value.length);
  });

  container.querySelectorAll("[data-raw-prop]").forEach((inp) => {
    inp.addEventListener("change", (e) => {
      const k = e.target.dataset.rawProp;
      const t = e.target.dataset.rawType;
      const v = t === "int" ? parseInt(e.target.value || "0", 10) : t === "float" ? parseFloat(e.target.value || "0") : e.target.value;
      setProp(k, v, t);
    });
  });
}
