/** ⚡ 爽打战棋快捷中心 (Quick Tactics Hub) */

import { api } from "./api.js";
import { replaceStateFromServer, store } from "./state.js";

export function renderQuickHub(container, { toast, onNavigate }) {
  const st = store.state;
  if (!st) {
    container.innerHTML = `<div class="card">请先从左侧选择或拖入一个存档文件。</div>`;
    return;
  }

  const s = st.summary;
  const lockedClasses = 14 - (st.unlocks?.lists?.[0]?.length || 0);
  const allAreas = store.catalog?.areas || [];
  const lockedAreas = allAreas.filter((a) => !Number(st.properties?.[a.flag]?.value)).length;
  const lockedRooms = (store.catalog?.house_upgrades || []).filter(
    (r) => !(st.house_unlocks?.rooms || []).includes(r.id)
  ).length;
  const inbredCats = st.cats.filter((c) => (c.inbreeding || 0) > 0 || (c.parents?.[0] ?? -1) !== -1).length;

  const adventureBanner = s.on_adventure
    ? `
      <div class="banner banner-warn">
        <div>
          <strong>⚠️ 当前存档正处于冒险途中</strong>
          <div class="small">你仍可修改资源、治愈伤病、加强猫队属性或提前解锁图鉴；如需对小屋猫咪大改或替换装备，建议在游戏内完成当前冒险回屋后再改。</div>
        </div>
        <span class="badge badge-amber">冒险中</span>
      </div>`
    : `
      <div class="banner banner-ok">
        <div>
          <strong>✅ 当前位于主屋备战阶段 — 最适合调整队伍与资源</strong>
          <div class="small">所有修改会保留原存档二进制细节；保存前系统会自动在 <code>editor_backups/</code> 生成时间戳备份。</div>
        </div>
        <button class="btn btn-sm btn-emerald" id="btnGoCatsFromHub">前往猫咪与BD工坊 →</button>
      </div>`;

  const presets = [
    {
      id: "tactical_ready",
      icon: "🩹",
      title: "一键战前整备",
      badge: "推荐常驻",
      badgeCls: "badge-emerald",
      desc: "治愈全员伤残、清空所有精神失调、清除负面/先天缺陷变异、恢复满血、清零防SL惩罚，并确保空白项圈≥6、金币≥999、食物≥100。",
      impact: `预计治疗 <strong>${s.injured}</strong> 只受伤、清除 <strong>${s.disordered}</strong> 只失调${s.savescum_count ? `，清零防SL(${s.savescum_count})` : ""}`,
      btnText: "一键整备全队",
    },
    {
      id: "unretire_revive",
      icon: "♻️",
      title: "退休 / 阵亡猫返老还童召回",
      badge: "告别重养",
      badgeCls: "badge-blue",
      desc: "取消全部猫咪的“退休”标记，复活阵亡与已捐献的精锐猫咪，重设为 1 岁青春态并清空近亲系数，放回一楼大厅立即继续出战。",
      impact: `预计召回 <strong>${s.retired}</strong> 只退休猫、<strong>${s.dead}</strong> 只阵亡猫、<strong>${s.donated}</strong> 只捐献猫`,
      btnText: "全部召回并返老还童",
    },
    {
      id: "unlock_all_tactical",
      icon: "🗝️",
      title: "全职业项圈 & 地图房间全解锁",
      badge: "直接体验终局",
      badgeCls: "badge-amber",
      desc: "直接解锁全部 14 个职业项圈、全部 15 个地图区域与困难路线、全 7 处房屋扩建房间、Tink 全部 6 项繁育透视以及满级 10×10 仓库。",
      impact: `待解锁：<strong>${lockedClasses}</strong> 职业 · <strong>${lockedAreas}</strong> 地图 · <strong>${lockedRooms}</strong> 房间`,
      btnText: "一键解锁全部内容",
    },
    {
      id: "clean_house_buff",
      icon: "🏛️",
      title: "一键清洁小屋 + 放置神像 + 清近亲",
      badge: "摆脱家园繁琐",
      badgeCls: "badge-emerald",
      desc: "清扫屋内全部便便，自动摆放全属性神像与食物储藏箱（提升舒适/健康/魅力/进化/刺激），并安全清零所有猫咪的近亲系数与血缘关系。",
      impact: `待清理 <strong>${s.poop_count}</strong> 坨便便 · 清零 <strong>${inbredCats}</strong> 只猫咪血缘`,
      btnText: "清洁并放置神像",
    },
    {
      id: "perfect_squad_stats",
      icon: "⚔️",
      title: "主力队伍全 7 维极品强化",
      badge: "爽打高难",
      badgeCls: "badge-crimson",
      desc: "将当前所有“在家且存活”的猫咪基础 7 维统一提升至 7（可去猫咪工坊单独微调），重置为 2 岁、零伤病、零负面变异，随时组成梦幻小队。",
      impact: `将强化当前在家 <strong>${s.in_house}</strong> 只可用战棋主力猫`,
      btnText: "强化全队基础全 7",
    },
    {
      id: "zero_grind_supply",
      icon: "🍖",
      title: "告别缺粮缺钱（战棋后勤包）",
      badge: "资源自由",
      badgeCls: "badge-amber",
      desc: "将金币设为 9999、食物设为 999、空白项圈设为 12、仓库扩至满级，并向仓库添加大小猫薄荷、烤鸡、大力药、加速药等战棋神级消耗品。",
      impact: `当前 金币 <strong>${s.house_gold}</strong> · 食物 <strong>${s.house_food}</strong> · 仓库 <strong>${s.storage_count}</strong> 件`,
      btnText: "补充粮草与补给",
    },
  ];

  container.innerHTML = `
    ${adventureBanner}

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-val">第 ${s.current_day} 天</div>
        <div class="kpi-lbl">战役进度</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val" style="color:var(--emerald)">${s.in_house} / ${s.total_cats}</div>
        <div class="kpi-lbl">在家可战 / 总猫咪数</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val" style="color:var(--amber)">${s.retired} / ${s.dead + s.donated}</div>
        <div class="kpi-lbl">退休 / 已故或捐献</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val" style="color:${s.injured + s.disordered > 0 ? "var(--crimson)" : "var(--emerald)"}">${s.injured} / ${s.disordered}</div>
        <div class="kpi-lbl">伤残 / 精神失调</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val">🪙 ${s.house_gold} · 🍗 ${s.house_food}</div>
        <div class="kpi-lbl">金币 / 食物储备</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val">${s.poop_count} 坨 · ${s.furniture_count} 件</div>
        <div class="kpi-lbl">待扫便便 / 家具总数</div>
      </div>
    </div>

    <div class="row-between mb-2">
      <h3 style="margin:0">⚡ 一键“爽打战棋”去养成方案</h3>
      <span class="muted small">所有方案点击后先修改内存预览，记得点右上角「保存到存档」写入文件</span>
    </div>

    <div class="grid-auto">
      ${presets
        .map(
          (p) => `
        <div class="preset-card">
          <div>
            <div class="preset-head">
              <div class="row">
                <span class="preset-icon">${p.icon}</span>
                <div class="preset-title">${p.title}</div>
              </div>
              <span class="badge ${p.badgeCls}">${p.badge}</span>
            </div>
            <p class="preset-desc">${p.desc}</p>
          </div>
          <div>
            <div class="preset-impact mb-2">${p.impact}</div>
            <button class="btn btn-primary" style="width:100%" data-preset="${p.id}">${p.btnText}</button>
          </div>
        </div>
      `
        )
        .join("")}
    </div>
  `;

  container.querySelector("#btnGoCatsFromHub")?.addEventListener("click", () => onNavigate("cats"));

  container.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const presetId = btn.dataset.preset;
      btn.disabled = true;
      try {
        const res = await api.applyPreset(store.state, presetId, {});
        replaceStateFromServer(res.state, { markDirty: true });
        toast(`已应用方案：${res.report.changes.join("；")}`, "ok");
      } catch (err) {
        toast(`应用失败：${err.message}`, "err");
      } finally {
        btn.disabled = false;
      }
    });
  });
}
