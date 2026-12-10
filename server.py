"""Local HTTP API server & static web UI host for Mewgenics Save Editor."""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Support PyInstaller bundled runtime as well as source tree
if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    APP_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    APP_DIR = BUNDLE_DIR

if str(BUNDLE_DIR) not in sys.path:
    sys.path.insert(0, str(BUNDLE_DIR))

from core.cat_codec import (  # noqa: E402
    FLAG_DEAD,
    FLAG_DONATED_MASK,
    FLAG_IN_HOUSE,
    FLAG_ON_ADVENTURE,
    FLAG_RETIRED,
    FULL_HP_SENTINEL,
    CatRecord,
    export_mewcat,
    import_mewcat,
)
from core.gpak_catalog import (  # noqa: E402
    build_catalog,
    ensure_catalog,
    find_default_gpak,
)
from core.save_manager import (  # noqa: E402
    ARCHETYPE_BUILDS,
    SaveConflictError,
    _decode_prop_value,
    _ensure_cat_in_house,
    _get_prop,
    apply_and_save,
    apply_cat_archetype,
    apply_quick_preset,
    clone_cat_in_state,
    compute_save_summary,
    create_new_cat_in_state,
    discover_saves,
    get_save_live_status,
    list_backups,
    load_save,
    randomize_cat_skills,
    restore_backup,
)

WEB_DIR = BUNDLE_DIR / "web"
CATALOG_PATH = BUNDLE_DIR / "data" / "catalog.json"
UPLOAD_DIR = APP_DIR / "uploaded_saves"

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


class EditorContext:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._catalog: dict[str, Any] | None = None
        self._catalog_mtime_ns: int | None = None

    def get_catalog(self) -> dict[str, Any]:
        with self._lock:
            cur_mtime_ns = CATALOG_PATH.stat().st_mtime_ns if CATALOG_PATH.is_file() else None
            if self._catalog is None or (cur_mtime_ns is not None and cur_mtime_ns != self._catalog_mtime_ns):
                self._catalog = ensure_catalog(CATALOG_PATH)
                self._catalog_mtime_ns = CATALOG_PATH.stat().st_mtime_ns if CATALOG_PATH.is_file() else cur_mtime_ns
            return self._catalog

    def rebuild_catalog(self, gpak_path: Path | None = None) -> dict[str, Any]:
        with self._lock:
            cat = build_catalog(gpak_path=gpak_path or find_default_gpak())
            out_path = CATALOG_PATH if CATALOG_PATH.parent.exists() else (APP_DIR / "data" / "catalog.json")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
            self._catalog = cat
            self._catalog_mtime_ns = out_path.stat().st_mtime_ns if out_path.is_file() else None
            return cat


CTX = EditorContext()


class MewEditorHandler(BaseHTTPRequestHandler):
    server_version = "MewgenicsSaveEditor/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep console output clean; only print errors
        if args and len(args) >= 2 and str(args[1]).startswith(("4", "5")):
            super().log_message(format, *args)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, data: bytes, content_type: str, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            encoded = urllib.parse.quote(filename)
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{encoded}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/api/health":
                self._send_json(200, {"ok": True, "version": "1.0.0"})
                return

            if path == "/api/catalog":
                cat = CTX.get_catalog()
                archetypes = [
                    {"id": k, "label_zh": v["label_zh"], "desc_zh": v["desc_zh"], "cat_class": v["cat_class"]}
                    for k, v in ARCHETYPE_BUILDS.items()
                ]
                self._send_json(200, {"ok": True, "catalog": cat, "archetypes": archetypes})
                return

            if path == "/api/saves":
                extra = []
                if UPLOAD_DIR.is_dir():
                    extra.append(UPLOAD_DIR)
                saves = discover_saves(extra_roots=extra)
                self._send_json(200, {"ok": True, "saves": saves})
                return

            if path == "/api/save/status":
                save_path = (qs.get("path") or [""])[0]
                if not save_path:
                    self._send_json(400, {"ok": False, "error": "缺少 path 参数"})
                    return
                self._send_json(200, {"ok": True, "status": get_save_live_status(save_path)})
                return

            if path == "/api/backups":
                save_path = (qs.get("path") or [""])[0]
                if not save_path:
                    self._send_json(400, {"ok": False, "error": "缺少 path 参数"})
                    return
                self._send_json(200, {"ok": True, "backups": list_backups(save_path)})
                return

            # Static asset serving
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            rel = urllib.parse.unquote(rel)
            target = (WEB_DIR / rel).resolve()
            if not str(target).startswith(str(WEB_DIR.resolve())) or not target.is_file():
                self._send_json(404, {"ok": False, "error": f"未找到资源: {path}"})
                return
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8" if (mime or "").startswith("text/") or mime == "application/javascript" else (mime or "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()

            if path == "/api/catalog/sync-gpak":
                gpak_str = body.get("gpak_path")
                gpak_path = Path(gpak_str) if gpak_str else find_default_gpak()
                if not gpak_path.is_file():
                    self._send_json(404, {"ok": False, "error": f"未找到 resources.gpak: {gpak_path}"})
                    return
                cat = CTX.rebuild_catalog(gpak_path=gpak_path)
                self._send_json(200, {"ok": True, "counts": cat["meta"]["counts"], "source": cat["meta"]["source"]})
                return

            if path == "/api/save/open":
                if body.get("data_b64"):
                    raw = base64.b64decode(body["data_b64"])
                    fname = Path(str(body.get("filename") or "uploaded.sav")).name
                    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                    dest = UPLOAD_DIR / fname
                    dest.write_bytes(raw)
                    state = load_save(dest)
                elif body.get("path"):
                    state = load_save(body["path"])
                else:
                    self._send_json(400, {"ok": False, "error": "请提供存档路径或上传存档文件"})
                    return
                self._send_json(200, {"ok": True, "state": state})
                return

            if path == "/api/save/write":
                save_path = body.get("path")
                state = body.get("state")
                if not save_path or not isinstance(state, dict):
                    self._send_json(400, {"ok": False, "error": "缺少存档路径或状态数据"})
                    return
                exp_ns = body.get("expected_mtime_ns")
                force_ov = bool(body.get("force_overwrite", False))
                try:
                    res = apply_and_save(
                        save_path,
                        state,
                        create_bak=bool(body.get("create_backup", True)),
                        expected_mtime_ns=str(exp_ns) if exp_ns not in (None, "") else None,
                        force_overwrite=force_ov,
                    )
                except SaveConflictError as exc:
                    self._send_json(
                        409,
                        {
                            "ok": False,
                            "code": "SAVE_MODIFIED_EXTERNALLY",
                            "error": str(exc),
                            "current_mtime_ns": str(exc.current_mtime_ns),
                        },
                    )
                    return
                refreshed = load_save(save_path)
                self._send_json(200, {"ok": True, "result": res, "state": refreshed})
                return

            if path == "/api/save/download":
                save_path = body.get("path")
                state = body.get("state")
                if not save_path or not isinstance(state, dict):
                    self._send_json(400, {"ok": False, "error": "缺少存档路径或状态数据"})
                    return
                src = Path(save_path)
                with tempfile.TemporaryDirectory(prefix="mew_dl_") as td:
                    tmp_sav = Path(td) / src.name
                    shutil.copy2(src, tmp_sav)
                    apply_and_save(tmp_sav, state, create_bak=False)
                    raw = tmp_sav.read_bytes()
                self._send_bytes(200, raw, "application/octet-stream", filename=src.name)
                return

            if path == "/api/backups/restore":
                save_path = body.get("save_path")
                backup_path = body.get("backup_path")
                if not save_path or not backup_path:
                    self._send_json(400, {"ok": False, "error": "缺少路径参数"})
                    return
                res = restore_backup(save_path, backup_path)
                refreshed = load_save(save_path)
                self._send_json(200, {"ok": True, "result": res, "state": refreshed})
                return

            if path == "/api/preset/apply":
                state = body.get("state")
                preset = body.get("preset")
                options = body.get("options") or {}
                if not isinstance(state, dict) or not preset:
                    self._send_json(400, {"ok": False, "error": "缺少 state 或 preset"})
                    return
                new_state, report = apply_quick_preset(
                    state, str(preset), options=options, catalog=CTX.get_catalog()
                )
                self._send_json(200, {"ok": True, "state": new_state, "report": report})
                return

            if path == "/api/cat/archetype":
                cat_dict = body.get("cat")
                arch = body.get("archetype")
                if not isinstance(cat_dict, dict) or not arch:
                    self._send_json(400, {"ok": False, "error": "缺少猫咪或职业模板"})
                    return
                built = apply_cat_archetype(cat_dict, str(arch), catalog=CTX.get_catalog())
                self._send_json(200, {"ok": True, "cat": built})
                return

            if path == "/api/cat/randomize-skills":
                cat_dict = body.get("cat")
                if not isinstance(cat_dict, dict):
                    self._send_json(400, {"ok": False, "error": "缺少猫咪数据"})
                    return
                built = randomize_cat_skills(
                    cat_dict,
                    mode=str(body.get("mode") or "class"),
                    allow_upgraded=bool(body.get("allow_upgraded", False)),
                    scope=str(body.get("scope") or "all"),
                    slot_index=int(body["slot_index"]) if body.get("slot_index") is not None else None,
                    sync_innate=bool(body.get("sync_innate", True)),
                    catalog=CTX.get_catalog(),
                )
                self._send_json(200, {"ok": True, "cat": built})
                return

            if path == "/api/cat/create":
                state = body.get("state")
                if not isinstance(state, dict):
                    self._send_json(400, {"ok": False, "error": "缺少存档状态"})
                    return
                new_state, created = create_new_cat_in_state(
                    state,
                    name=str(body.get("name") or "战棋新喵"),
                    archetype_id=str(body.get("archetype") or "Fighter"),
                    sex=int(body.get("sex", 0)),
                    room=str(body.get("room") or "Floor1_Large"),
                    catalog=CTX.get_catalog(),
                )
                self._send_json(200, {"ok": True, "state": new_state, "cat": created})
                return

            if path == "/api/cat/clone":
                state = body.get("state")
                source_key = body.get("source_key")
                if not isinstance(state, dict) or source_key is None:
                    self._send_json(400, {"ok": False, "error": "缺少存档状态或源猫咪编号"})
                    return
                new_state, cloned = clone_cat_in_state(
                    state,
                    source_key=int(source_key),
                    new_name=body.get("new_name"),
                    room=str(body.get("room") or "Floor1_Large"),
                )
                self._send_json(200, {"ok": True, "state": new_state, "cat": cloned})
                return

            if path == "/api/cat/export":
                cat_dict = body.get("cat")
                if not isinstance(cat_dict, dict):
                    self._send_json(400, {"ok": False, "error": "缺少猫咪数据"})
                    return
                rec = CatRecord.from_dict(cat_dict)
                raw = export_mewcat(rec)
                safe_name = "".join(ch if ch.isalnum() or ch in ("_", "-", " ") else "_" for ch in rec.name).strip() or "cat"
                self._send_bytes(200, raw, "application/octet-stream", filename=f"{safe_name}.mewcat")
                return

            if path == "/api/cat/import":
                state = body.get("state")
                data_b64 = body.get("data_b64")
                room = str(body.get("room") or "Floor1_Large")
                if not isinstance(state, dict) or not data_b64:
                    self._send_json(400, {"ok": False, "error": "缺少存档状态或 .mewcat 数据"})
                    return
                rec = import_mewcat(base64.b64decode(data_b64))
                existing_keys = [int(c["key"]) for c in state.get("cats", [])]
                new_key = max([int(state.get("max_used_key", 0))] + existing_keys) + 1
                state["max_used_key"] = new_key
                current_day = int(_get_prop(state, "current_day", 1) or 1)
                rec.uid = (rec.uid ^ (new_key * 0x9E3779B9)) or (new_key + 100000)
                rec.flags = (rec.flags | FLAG_IN_HOUSE) & ~FLAG_RETIRED & ~FLAG_DEAD & ~FLAG_DONATED_MASK & ~FLAG_ON_ADVENTURE
                rec.deathday = -1
                rec.inbreeding = 0.0
                rec.current_hp = FULL_HP_SENTINEL
                cat_dict = rec.to_dict(db_key=new_key, room=room, parents=(-1, -1), current_day=current_day)
                state.setdefault("cats", []).append(cat_dict)
                _ensure_cat_in_house(state, new_key, room=room)
                state["summary"] = compute_save_summary(
                    state["cats"],
                    state.get("furniture", []),
                    state.get("inventory", {}).get("storage", []),
                    {k: _decode_prop_value(v) for k, v in state.get("properties", {}).items()},
                )
                self._send_json(200, {"ok": True, "state": state, "cat": cat_dict})
                return

            if path == "/api/open-folder":
                target = Path(str(body.get("path") or ""))
                folder = target if target.is_dir() else target.parent
                if folder.is_dir() and hasattr(os, "startfile"):
                    os.startfile(str(folder))  # noqa: S606
                    self._send_json(200, {"ok": True})
                else:
                    self._send_json(404, {"ok": False, "error": "目录不存在"})
                return

            self._send_json(404, {"ok": False, "error": f"未知接口: {path}"})
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})


def find_free_port(host: str, preferred: int) -> int:
    for p in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    return preferred


def main() -> None:
    parser = argparse.ArgumentParser(description="喵喵的结合存档修改器本地服务器")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    # Pre-load catalog on startup
    cat = CTX.get_catalog()
    port = find_free_port(args.host, args.port)
    server = ThreadingHTTPServer((args.host, port), MewEditorHandler)
    url = f"http://{args.host}:{port}/"
    print(f"=======================================================")
    print(f"  喵喵的结合存档修改器已启动 (Mewgenics Save Editor)")
    print(f"  图鉴来源: {cat['meta']['source']} | {cat['meta']['counts']}")
    print(f"  访问地址: {url}")
    print(f"  提示: 请保持此窗口开启，使用完后按 Ctrl+C 或关闭窗口即可")
    print(f"=======================================================")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在安全关闭服务器...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
