/** Main application bootstrapper & coordinator for Mewgenics Save Editor. */

import { api } from "./api.js";
import { renderCatEditor } from "./cat_editor.js";
import { renderFurnitureView } from "./furniture_view.js";
import { renderInventoryView } from "./inventory_view.js";
import { renderQuickHub } from "./quick_hub.js";
import {
  ROOM_LABELS,
  buildDiffSummary,
  hasOfficialCatNames,
  loadNewState,
  pickRandomCatName,
  replaceStateFromServer,
  revertAllChanges,
  setCatalog,
  store,
  subscribe,
} from "./state.js";
import { renderWorldView } from "./world_view.js";

const els = {
  catalogStatus: document.getElementById("catalogStatus"),
  activeSavePill: document.getElementById("activeSavePill"),
  gameStatusBadge: document.getElementById("gameStatusBadge"),
  dirtyBadge: document.getElementById("dirtyBadge"),
  btnReloadSave: document.getElementById("btnReloadSave"),
  btnUndo: document.getElementById("btnUndo"),
  btnBackups: document.getElementById("btnBackups"),
  btnDownloadSav: document.getElementById("btnDownloadSav"),
  btnSaveConfirm: document.getElementById("btnSaveConfirm"),
  hotReloadBanner: document.getElementById("hotReloadBanner"),
  btnRefreshSaves: document.getElementById("btnRefreshSaves"),
  saveDropzone: document.getElementById("saveDropzone"),
  saveFileInput: document.getElementById("saveFileInput"),
  saveList: document.getElementById("saveList"),
  mainTabs: document.getElementById("mainTabs"),
  tabViewport: document.getElementById("tabViewport"),
  tabCatCount: document.getElementById("tabCatCount"),
  tabInvCount: document.getElementById("tabInvCount"),
  tabFurnCount: document.getElementById("tabFurnCount"),
  saveDiffDialog: document.getElementById("saveDiffDialog"),
  saveDiffBody: document.getElementById("saveDiffBody"),
  btnConfirmWrite: document.getElementById("btnConfirmWrite"),
  backupDialog: document.getElementById("backupDialog"),
  backupDirText: document.getElementById("backupDirText"),
  backupList: document.getElementById("backupList"),
  btnOpenBackupFolder: document.getElementById("btnOpenBackupFolder"),
  createCatDialog: document.getElementById("createCatDialog"),
  createCatForm: document.getElementById("createCatForm"),
  newCatName: document.getElementById("newCatName"),
  newCatNameLang: document.getElementById("newCatNameLang"),
  btnRollNewCatName: document.getElementById("btnRollNewCatName"),
  newCatNameHint: document.getElementById("newCatNameHint"),
  newCatArchetype: document.getElementById("newCatArchetype"),
  newCatSex: document.getElementById("newCatSex"),
  newCatRoom: document.getElementById("newCatRoom"),
  toastStack: document.getElementById("toastStack"),
};

function toast(message, kind = "info") {
  const el = document.createElement("div");
  el.className = `toast ${kind === "ok" ? "toast-ok" : kind === "err" ? "toast-err" : ""}`;
  el.textContent = message;
  els.toastStack.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

// Generic dialog close buttons
document.querySelectorAll("[data-close]").forEach((b) => {
  b.addEventListener("click", () => {
    document.getElementById(b.dataset.close)?.close();
  });
});

function renderGameStatusBadge() {
  const badge = els.gameStatusBadge;
  const st = store.state;
  const ls = store.liveStatus;
  if (!st || !ls) {
    badge.classList.add("hidden");
    return;
  }
  badge.classList.remove("hidden", "status-idle", "status-running", "status-locked");
  if (!ls.game_running) {
    badge.classList.add("status-idle");
    badge.textContent = "🟢 游戏未运行";
    badge.title = "可直接安全修改与保存存档";
  } else if (ls.file_locked) {
    badge.classList.add("status-locked");
    badge.textContent = "🔒 游戏占用中 · 请退回主菜单";
    badge.title = "检测到游戏正在读写此存档，建议退回游戏标题主菜单后再保存";
  } else {
    badge.classList.add("status-running");
    badge.textContent = "🎮 游戏运行中 · 退回主菜单可热改";
    badge.title = "游戏正在运行且当前未独占锁定存档：可在游戏标题主菜单修改并保存，随后点继续游戏";
  }
}

let dismissedExternalMtimeNs = null;

function renderHotReloadBanner() {
  const banner = els.hotReloadBanner;
  if (!store.state || !store.externalChanged || !store.liveStatus) {
    banner.classList.add("hidden");
    banner.innerHTML = "";
    return;
  }
  if (dismissedExternalMtimeNs === store.liveStatus.mtime_ns) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  banner.innerHTML = `
    <span>⚠️ 检测到磁盘上的存档已被游戏更新（${store.liveStatus.mtime || "刚才"}），当前页面保留着你的未保存草稿。</span>
    <div class="row">
      <button class="btn btn-xs btn-primary" id="btnBannerReload">🔄 放弃草稿并热重载</button>
      <button class="btn btn-xs btn-ghost" id="btnBannerDismiss">忽略提示</button>
    </div>
  `;
  banner.querySelector("#btnBannerReload").addEventListener("click", () => {
    reloadCurrentSave({ silentConfirm: true, okMessage: "已放弃草稿并热重载最新存档" });
  });
  banner.querySelector("#btnBannerDismiss").addEventListener("click", () => {
    dismissedExternalMtimeNs = store.liveStatus?.mtime_ns ?? null;
    banner.classList.add("hidden");
  });
}

function renderTopBarAndCounts() {
  const st = store.state;
  const hasState = Boolean(st);
  els.btnReloadSave.disabled = !hasState;
  els.btnUndo.disabled = !hasState || !store.dirty;
  els.btnBackups.disabled = !hasState;
  els.btnDownloadSav.disabled = !hasState;
  els.btnSaveConfirm.disabled = !hasState || !store.dirty;
  els.dirtyBadge.classList.toggle("hidden", !store.dirty);

  if (st) {
    els.activeSavePill.innerHTML = `
      <span class="badge badge-emerald">已载入</span>
      <strong title="${st.path}">${st.name}</strong>
      <span class="muted">· 第 ${st.summary.current_day} 天 · ${st.summary.total_cats} 猫</span>
    `;
    els.tabCatCount.textContent = st.summary.total_cats;
    els.tabInvCount.textContent =
      (st.inventory?.storage?.length || 0) + (st.inventory?.backpack?.length || 0);
    els.tabFurnCount.textContent = st.summary.furniture_count;
  } else {
    els.activeSavePill.innerHTML = `<span class="muted">尚未加载存档</span>`;
  }
  renderGameStatusBadge();
  renderHotReloadBanner();
}

function renderSaveSidebar() {
  const list = store.saves || [];
  if (!list.length) {
    els.saveList.innerHTML = `<div class="tip-box">未在默认 Steam 路径或工作区发现 <code>.sav</code> 文件，请将存档拖入上方虚线框。</div>`;
    return;
  }
  els.saveList.innerHTML = "";
  for (const s of list) {
    const btn = document.createElement("button");
    btn.type = "button";
    const isActive = store.state?.path === s.path;
    btn.className = `save-item ${isActive ? "active" : ""}`;
    btn.innerHTML = `
      <div class="save-item-title">
        <span>${s.name}</span>
        <span class="badge ${s.source.includes("Steam") ? "badge-emerald" : "badge-blue"}">${s.source}</span>
      </div>
      <div class="save-item-meta">
        <span>第 ${s.current_day ?? "?"} 天</span>
        <span>🐱 ${s.cat_count}</span>
        <span>🪙 ${s.house_gold ?? 0}</span>
        <span>${s.mtime}</span>
      </div>
    `;
    btn.addEventListener("click", () => openSaveByPath(s.path));
    els.saveList.appendChild(btn);
  }
}

function renderActiveTab() {
  const tab = store.activeTab;
  els.mainTabs.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });

  const vp = els.tabViewport;
  if (tab === "quick") {
    renderQuickHub(vp, {
      toast,
      onNavigate: (nextTab) => {
        store.activeTab = nextTab;
        renderActiveTab();
      },
    });
  } else if (tab === "cats") {
    renderCatEditor(vp, { toast, openCreateModal });
  } else if (tab === "inventory") {
    renderInventoryView(vp, { toast });
  } else if (tab === "furniture") {
    renderFurnitureView(vp, { toast });
  } else {
    renderWorldView(vp, { toast });
  }
}

async function openSaveByPath(path) {
  if (store.dirty && !confirm("当前有未保存修改，确定切换到另一个存档吗？")) return;
  try {
    const res = await api.openSavePath(path);
    dismissedExternalMtimeNs = null;
    loadNewState(res.state);
    renderSaveSidebar();
    pollSaveStatus({ allowAutoReload: false });
    toast(`已打开存档：${res.state.name}`, "ok");
  } catch (err) {
    toast(`打开存档失败：${err.message}`, "err");
  }
}

async function reloadCurrentSave({ silentConfirm = false, okMessage = "已从磁盘热重载最新存档" } = {}) {
  const targetPath = store.state?.path;
  if (!targetPath) return false;
  if (!silentConfirm && store.dirty && !confirm("当前有未保存修改，确定从磁盘重新读取最新存档并覆盖当前草稿吗？")) {
    return false;
  }
  try {
    const res = await api.openSavePath(targetPath);
    dismissedExternalMtimeNs = null;
    loadNewState(res.state);
    await refreshSavesList();
    await pollSaveStatus({ allowAutoReload: false });
    if (okMessage) toast(okMessage, "ok");
    return true;
  } catch (err) {
    toast(`热重载失败：${err.message}`, "err");
    return false;
  }
}

let pollingInFlight = false;

async function pollSaveStatus({ allowAutoReload = true } = {}) {
  const targetPath = store.state?.path;
  if (!targetPath || pollingInFlight) return;
  pollingInFlight = true;
  try {
    const res = await api.getSaveStatus(targetPath);
    const status = res.status;
    store.liveStatus = status;

    if (status.exists && store.loadedMtimeNs && String(status.mtime_ns) !== String(store.loadedMtimeNs)) {
      if (!store.dirty && allowAutoReload) {
        const openRes = await api.openSavePath(targetPath);
        dismissedExternalMtimeNs = null;
        loadNewState(openRes.state);
        await refreshSavesList();
        toast("🔄 检测到游戏更新了存档，已自动热重载最新数据", "ok");
      } else {
        store.externalChanged = true;
      }
    } else {
      store.externalChanged = false;
    }

    renderGameStatusBadge();
    renderHotReloadBanner();
  } catch {
    // Ignore transient poll errors
  } finally {
    pollingInFlight = false;
  }
}

async function handleUploadedFile(file) {
  if (!file) return;
  if (store.dirty && !confirm("当前有未保存修改，确定载入新拖入的存档吗？")) return;
  try {
    const buf = await file.arrayBuffer();
    // Chunked base64 encode for large binary blobs
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) {
      bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    }
    const res = await api.openSaveUpload(file.name, btoa(bin));
    loadNewState(res.state);
    await refreshSavesList();
    toast(`已导入并打开：${file.name}`, "ok");
  } catch (err) {
    toast(`读取上传存档失败：${err.message}`, "err");
  }
}

async function refreshSavesList() {
  const res = await api.listSaves();
  store.saves = res.saves || [];
  renderSaveSidebar();
}

let newCatNameManuallyEdited = false;

async function rollCreateCatName({ notifyIfStale = false } = {}) {
  const lang = els.newCatNameLang.value;
  if (!hasOfficialCatNames(lang)) {
    try {
      const catRes = await api.getCatalog();
      setCatalog(catRes.catalog, catRes.archetypes);
    } catch {
      // Ignore refresh error and fall back below
    }
  }
  if (!hasOfficialCatNames(lang)) {
    const msg = "后台服务未加载到官方名库：请关闭旧的黑窗（或退出旧版 exe），重新启动后再刷新页面";
    if (els.newCatNameHint) {
      els.newCatNameHint.textContent = msg;
      els.newCatNameHint.classList.remove("hidden");
    }
    if (notifyIfStale) toast(msg, "err");
  } else if (els.newCatNameHint) {
    els.newCatNameHint.textContent = "";
    els.newCatNameHint.classList.add("hidden");
  }

  const prev = els.newCatName.value.trim();
  els.newCatName.value = pickRandomCatName(Number(els.newCatSex.value), lang, prev);
  newCatNameManuallyEdited = false;
}

function openCreateModal() {
  els.newCatArchetype.innerHTML = [
    ...(store.archetypes || []).map((a) => `<option value="${a.id}">${a.label_zh}</option>`),
    ...(store.catalog?.classes || [])
      .filter((c) => c.id !== "Colorless" && !(store.archetypes || []).some((a) => a.id === c.id))
      .map((c) => `<option value="${c.id}">${c.name_zh}</option>`),
  ].join("");

  els.newCatRoom.innerHTML = Object.entries(ROOM_LABELS)
    .map(([id, lbl]) => `<option value="${id}">${lbl}</option>`)
    .join("");

  els.createCatDialog.showModal();
  rollCreateCatName({ notifyIfStale: false });
}

els.btnRollNewCatName.addEventListener("click", () => rollCreateCatName({ notifyIfStale: true }));
els.newCatName.addEventListener("input", () => {
  newCatNameManuallyEdited = true;
});
els.newCatSex.addEventListener("change", () => {
  if (!newCatNameManuallyEdited) rollCreateCatName();
});
els.newCatNameLang.addEventListener("change", () => {
  if (!newCatNameManuallyEdited) rollCreateCatName();
});

els.createCatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api.createCat(store.state, {
      name: els.newCatName.value.trim() || "战棋喵",
      archetype: els.newCatArchetype.value,
      sex: Number(els.newCatSex.value),
      room: els.newCatRoom.value,
    });
    store.selectedCatKey = res.cat.key;
    replaceStateFromServer(res.state, { markDirty: true });
    els.createCatDialog.close();
    toast(`已新建猫咪：${res.cat.name} (#${res.cat.key})`, "ok");
  } catch (err) {
    toast(`创建失败：${err.message}`, "err");
  }
});

// Top bar actions
els.btnReloadSave.addEventListener("click", () => {
  reloadCurrentSave();
});

els.btnUndo.addEventListener("click", () => {
  if (!confirm("确定撤销自上次保存以来的全部修改吗？")) return;
  revertAllChanges();
  toast("已还原为未修改状态", "ok");
});

function renderSaveDiffModal() {
  const diffs = buildDiffSummary();
  const ls = store.liveStatus;
  let statusTips = "";
  if (store.externalChanged) {
    statusTips += `
      <div class="banner banner-warn mb-2" style="background:var(--crimson-soft);border-color:var(--crimson)">
        <div style="flex:1">
          <strong>⚠️ 冲突警告：磁盘上的存档比你当前打开时更新</strong>
          <div class="small muted">游戏可能刚刚过天或触发了保存，直接覆盖会丢失游戏里的新进度。</div>
        </div>
        <button class="btn btn-xs btn-ghost" id="btnDiffReload">🔄 立即热重载</button>
      </div>
      <label class="row mb-2 small" style="cursor:pointer;font-weight:700;color:var(--crimson)">
        <input type="checkbox" id="chkForceOverwrite" />
        我确认放弃磁盘新进度，强制用当前编辑覆盖写入
      </label>
    `;
  }
  if (ls?.game_running) {
    statusTips += `
      <div class="banner banner-warn mb-2">
        <div class="small">
          <strong>🎮 检测到《喵喵的结合》正在运行：</strong>
          ${
            ls.file_locked
              ? "当前文件可能被占用；若你在游戏标题主菜单外直接写入，稍后将尝试 SQLite 在线事务写入。"
              : "请确保游戏停留在<strong>标题主菜单</strong>，写入完成后切回游戏点击<strong>「继续游戏」</strong>即可立刻生效。"
          }
        </div>
      </div>
    `;
  }

  els.saveDiffBody.innerHTML = `
    ${statusTips}
    <div class="mb-2"><strong>目标文件：</strong><code class="small">${store.state.path}</code></div>
    <div class="tip-box mb-3">写入前会自动在同目录 <code>editor_backups/</code> 生成时间戳备份，并通过 SQLite 完整性与全猫 LZ4 回读校验。</div>
    <strong>改动摘要：</strong>
    <ul style="margin:6px 0 0;padding-left:18px">
      ${(diffs.length ? diffs : ["确认同步当前数据结构并写回存档"]).map((d) => `<li>${d}</li>`).join("")}
    </ul>
  `;

  els.btnConfirmWrite.disabled = Boolean(store.externalChanged);
  const chkForce = els.saveDiffBody.querySelector("#chkForceOverwrite");
  if (chkForce) {
    chkForce.addEventListener("change", () => {
      els.btnConfirmWrite.disabled = !chkForce.checked;
    });
  }
  const btnDiffReload = els.saveDiffBody.querySelector("#btnDiffReload");
  if (btnDiffReload) {
    btnDiffReload.addEventListener("click", async () => {
      els.saveDiffDialog.close();
      await reloadCurrentSave({ silentConfirm: true, okMessage: "已热重载磁盘最新存档，请重新核对再修改" });
    });
  }
}

els.btnSaveConfirm.addEventListener("click", async () => {
  await pollSaveStatus({ allowAutoReload: false });
  renderSaveDiffModal();
  els.saveDiffDialog.showModal();
});

els.btnConfirmWrite.addEventListener("click", async () => {
  els.btnConfirmWrite.disabled = true;
  const forceOverwrite = Boolean(els.saveDiffBody.querySelector("#chkForceOverwrite")?.checked);
  try {
    const res = await api.writeSave(store.state.path, store.state, {
      expectedMtimeNs: store.loadedMtimeNs,
      forceOverwrite,
    });
    dismissedExternalMtimeNs = null;
    loadNewState(res.state);
    await refreshSavesList();
    await pollSaveStatus({ allowAutoReload: false });
    els.saveDiffDialog.close();
    const runningTip = store.liveStatus?.game_running ? "；切回游戏点「继续游戏」即可生效" : "";
    const modeTip = res.result.write_mode === "sqlite_online_backup" ? "（已启用在线锁兼容写入）" : "";
    toast(`保存成功！已自动创建备份并校验 ${res.result.cats_written} 只猫咪数据${modeTip}${runningTip}`, "ok");
  } catch (err) {
    if (err.code === "SAVE_MODIFIED_EXTERNALLY") {
      await pollSaveStatus({ allowAutoReload: false });
      store.externalChanged = true;
      renderSaveDiffModal();
      toast("检测到游戏刚刚更新了存档，已拦截直接覆盖，请热重载或勾选强制覆盖", "err");
      return;
    }
    toast(`保存失败：${err.message}`, "err");
  } finally {
    const chk = els.saveDiffBody.querySelector("#chkForceOverwrite");
    els.btnConfirmWrite.disabled = Boolean(store.externalChanged && !chk?.checked);
  }
});

els.btnDownloadSav.addEventListener("click", async () => {
  try {
    const blob = await api.downloadSave(store.state.path, store.state);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = store.state.name || "steamcampaign01.sav";
    a.click();
    URL.revokeObjectURL(url);
    toast("已导出修改后的 .sav 存档文件", "ok");
  } catch (err) {
    toast(`导出失败：${err.message}`, "err");
  }
});

async function refreshBackupsModal() {
  const sp = store.state?.path;
  if (!sp) return;
  els.backupDirText.textContent = sp;
  const res = await api.listBackups(sp);
  const baks = res.backups || [];
  if (!baks.length) {
    els.backupList.innerHTML = `<div class="muted">暂无自动备份。每次点击「保存到存档」都会在此生成历史备份。</div>`;
    return;
  }
  els.backupList.innerHTML = "";
  for (const b of baks) {
    const row = document.createElement("div");
    row.className = "backup-row";
    row.innerHTML = `
      <div>
        <div class="mono small"><strong>${b.name}</strong></div>
        <div class="muted small">${b.mtime} · ${(b.size / 1024).toFixed(1)} KB</div>
      </div>
      <button class="btn btn-xs btn-primary">一键还原</button>
    `;
    row.querySelector("button").addEventListener("click", async () => {
      if (!confirm(`确定用备份「${b.name}」覆盖当前存档吗？（覆盖前还会再留一份安全快照）`)) return;
      try {
        const rr = await api.restoreBackup(sp, b.path);
        loadNewState(rr.state);
        await refreshBackupsModal();
        toast("已从备份恢复存档！", "ok");
      } catch (err) {
        toast(`还原失败：${err.message}`, "err");
      }
    });
    els.backupList.appendChild(row);
  }
}

els.btnBackups.addEventListener("click", async () => {
  await refreshBackupsModal();
  els.backupDialog.showModal();
});

els.btnOpenBackupFolder.addEventListener("click", () => {
  if (store.state?.path) api.openFolder(store.state.path).catch((e) => toast(e.message, "err"));
});

// Sidebar & Dropzone bindings
els.btnRefreshSaves.addEventListener("click", () => refreshSavesList().then(() => toast("存档列表已刷新", "ok")));
els.saveDropzone.addEventListener("click", () => els.saveFileInput.click());
els.saveFileInput.addEventListener("change", (e) => handleUploadedFile(e.target.files?.[0]));
els.saveDropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  els.saveDropzone.classList.add("dragover");
});
els.saveDropzone.addEventListener("dragleave", () => els.saveDropzone.classList.remove("dragover"));
els.saveDropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  els.saveDropzone.classList.remove("dragover");
  handleUploadedFile(e.dataTransfer?.files?.[0]);
});

// Main Tabs
els.mainTabs.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    store.activeTab = btn.dataset.tab;
    renderActiveTab();
  });
});

subscribe(() => {
  renderTopBarAndCounts();
  renderSaveSidebar();
  renderActiveTab();
});

async function bootstrap() {
  try {
    const catRes = await api.getCatalog();
    setCatalog(catRes.catalog, catRes.archetypes);
    const cnt = catRes.catalog.meta.counts;
    const srcText = catRes.catalog.meta.source === "resources.gpak" ? "游戏本体图鉴" : "离线内置图鉴";
    els.catalogStatus.textContent = `图鉴已就绪 (${srcText}): ${cnt.abilities}技能 / ${cnt.passives}被动 / ${cnt.items}装备 / ${cnt.mutations}变异 / ${cnt.furniture}家具`;

    await refreshSavesList();
    if (store.saves.length) {
      await openSaveByPath(store.saves[0].path);
    } else {
      renderTopBarAndCounts();
      renderActiveTab();
    }

    // Live polling & focus hot-reload hooks for running-game title-screen edits
    window.addEventListener("focus", () => {
      if (store.state?.path && !document.querySelector("dialog[open]")) {
        pollSaveStatus({ allowAutoReload: true });
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && store.state?.path && !document.querySelector("dialog[open]")) {
        pollSaveStatus({ allowAutoReload: true });
      }
    });
    setInterval(() => {
      if (document.visibilityState === "visible" && store.state?.path && !document.querySelector("dialog[open]")) {
        pollSaveStatus({ allowAutoReload: true });
      }
    }, 3000);
  } catch (err) {
    els.catalogStatus.textContent = `加载失败: ${err.message}`;
    toast(`初始化失败：${err.message}`, "err");
  }
}

bootstrap();
