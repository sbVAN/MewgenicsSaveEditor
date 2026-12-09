/** REST API client for Mewgenics Save Editor backend. */

async function requestJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json();
  if (!res.ok || !data.ok) {
    const err = new Error(data.error || `请求失败 (${res.status})`);
    err.status = res.status;
    err.code = data.code || null;
    err.payload = data;
    throw err;
  }
  return data;
}

export const api = {
  getCatalog: () => requestJson("/api/catalog"),
  syncGpak: (gpakPath = null) =>
    requestJson("/api/catalog/sync-gpak", {
      method: "POST",
      body: JSON.stringify({ gpak_path: gpakPath }),
    }),
  listSaves: () => requestJson("/api/saves"),
  getSaveStatus: (path) => requestJson(`/api/save/status?path=${encodeURIComponent(path)}`),
  openSavePath: (path) =>
    requestJson("/api/save/open", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),
  openSaveUpload: (filename, dataB64) =>
    requestJson("/api/save/open", {
      method: "POST",
      body: JSON.stringify({ filename, data_b64: dataB64 }),
    }),
  writeSave: (path, state, { expectedMtimeNs = null, forceOverwrite = false } = {}) =>
    requestJson("/api/save/write", {
      method: "POST",
      body: JSON.stringify({
        path,
        state,
        create_backup: true,
        expected_mtime_ns: expectedMtimeNs,
        force_overwrite: forceOverwrite,
      }),
    }),
  async downloadSave(path, state) {
    const res = await fetch("/api/save/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path, state }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || "导出存档失败");
    }
    return await res.blob();
  },
  listBackups: (path) => requestJson(`/api/backups?path=${encodeURIComponent(path)}`),
  restoreBackup: (savePath, backupPath) =>
    requestJson("/api/backups/restore", {
      method: "POST",
      body: JSON.stringify({ save_path: savePath, backup_path: backupPath }),
    }),
  applyPreset: (state, preset, options = {}) =>
    requestJson("/api/preset/apply", {
      method: "POST",
      body: JSON.stringify({ state, preset, options }),
    }),
  applyArchetype: (cat, archetype) =>
    requestJson("/api/cat/archetype", {
      method: "POST",
      body: JSON.stringify({ cat, archetype }),
    }),
  randomizeSkills: (cat, opts = {}) =>
    requestJson("/api/cat/randomize-skills", {
      method: "POST",
      body: JSON.stringify({ cat, ...opts }),
    }),
  createCat: (state, payload) =>
    requestJson("/api/cat/create", {
      method: "POST",
      body: JSON.stringify({ state, ...payload }),
    }),
  cloneCat: (state, sourceKey, newName, room) =>
    requestJson("/api/cat/clone", {
      method: "POST",
      body: JSON.stringify({ state, source_key: sourceKey, new_name: newName, room }),
    }),
  async exportCat(cat) {
    const res = await fetch("/api/cat/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cat }),
    });
    if (!res.ok) throw new Error("导出 .mewcat 失败");
    return await res.blob();
  },
  importCat: (state, dataB64, room = "Floor1_Large") =>
    requestJson("/api/cat/import", {
      method: "POST",
      body: JSON.stringify({ state, data_b64: dataB64, room }),
    }),
  openFolder: (path) =>
    requestJson("/api/open-folder", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),
};
