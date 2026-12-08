/** Main application bootstrapper & coordinator for Mewgenics Save Editor. */

import { api } from "./api.js";
import { renderCatEditor } from "./cat_editor.js";
import { renderFurnitureView } from "./furniture_view.js";
import { renderInventoryView } from "./inventory_view.js";
import { renderQuickHub } from "./quick_hub.js";
import {
  ROOM_LABELS,
  buildDiffSummary,
  loadNewState,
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
  dirtyBadge: document.getElementById("dirtyBadge"),
  btnUndo: document.getElementById("btnUndo"),
  btnBackups: document.getElementById("btnBackups"),
  btnDownloadSav: document.getElementById("btnDownloadSav"),
  btnSaveConfirm: document.getElementById("btnSaveConfirm"),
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

function renderTopBarAndCounts() {
  const st = store.state;
  const hasState = Boolean(st);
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
    loadNewState(res.state);
    renderSaveSidebar();
    toast(`已打开存档：${res.state.name}`, "ok");
  } catch (err) {
    toast(`打开存档失败：${err.message}`, "err");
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

  els.newCatName.value = `战棋喵#${(store.state?.cats?.length || 0) + 1}`;
  els.createCatDialog.showModal();
}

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
els.btnUndo.addEventListener("click", () => {
  if (!confirm("确定撤销自上次保存以来的全部修改吗？")) return;
  revertAllChanges();
  toast("已还原为未修改状态", "ok");
});

els.btnSaveConfirm.addEventListener("click", () => {
  const diffs = buildDiffSummary();
  els.saveDiffBody.innerHTML = `
    <div class="mb-2"><strong>目标文件：</strong><code class="small">${store.state.path}</code></div>
    <div class="tip-box mb-3">写入前会自动在同目录 <code>editor_backups/</code> 生成时间戳备份，并通过 SQLite 完整性与全猫 LZ4 回读校验。</div>
    <strong>改动摘要：</strong>
    <ul style="margin:6px 0 0;padding-left:18px">
      ${(diffs.length ? diffs : ["确认同步当前数据结构并写回存档"]).map((d) => `<li>${d}</li>`).join("")}
    </ul>
  `;
  els.saveDiffDialog.showModal();
});

els.btnConfirmWrite.addEventListener("click", async () => {
  els.btnConfirmWrite.disabled = true;
  try {
    const res = await api.writeSave(store.state.path, store.state);
    loadNewState(res.state);
    await refreshSavesList();
    els.saveDiffDialog.close();
    toast(`保存成功！已自动创建备份并校验 ${res.result.cats_written} 只猫咪数据`, "ok");
  } catch (err) {
    toast(`保存失败：${err.message}`, "err");
  } finally {
    els.btnConfirmWrite.disabled = false;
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
  } catch (err) {
    els.catalogStatus.textContent = `加载失败: ${err.message}`;
    toast(`初始化失败：${err.message}`, "err");
  }
}

bootstrap();
