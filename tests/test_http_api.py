"""In-process HTTP handler integration tests (runs without opening external ports)."""

from __future__ import annotations

import base64
import io
import json
import shutil
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import server  # noqa: E402
from tests.synthetic_save import create_synthetic_save  # noqa: E402


def _dispatch(method: str, path: str, body_obj: dict | None = None) -> tuple[int, dict[str, str], bytes]:
    raw_body = json.dumps(body_obj).encode("utf-8") if body_obj is not None else b""
    out_buf = io.BytesIO()

    class FakeHandler(server.MewEditorHandler):
        def __init__(self) -> None:
            self.path = path
            self.headers = {"Content-Length": str(len(raw_body))}
            self.rfile = io.BytesIO(raw_body)
            self.wfile = out_buf
            self._status = 200
            self._resp_headers: dict[str, str] = {}

        def send_response(self, code: int, message: str | None = None) -> None:
            self._status = code

        def send_header(self, keyword: str, value: str) -> None:
            self._resp_headers[keyword] = value

        def end_headers(self) -> None:
            pass

    h = FakeHandler()
    if method == "GET":
        h.do_GET()
    else:
        h.do_POST()
    return h._status, h._resp_headers, out_buf.getvalue()


class TestHttpApiHandlers(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="mew_api_"))
        self.test_sav = self.tmpdir / "synthetic_api.sav"
        create_synthetic_save(self.test_sav)
        self.orig_bytes = self.test_sav.read_bytes()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_static_catalog_saves_and_full_edit_cycle(self) -> None:
        # Static assets
        for asset in ("/", "/styles.css", "/js/app.js", "/js/cat_editor.js", "/js/picker_modal.js"):
            code, _, body = _dispatch("GET", asset)
            self.assertEqual(code, 200, asset)
            self.assertGreater(len(body), 100)

        # Catalog & Saves discovery
        code, _, cat_b = _dispatch("GET", "/api/catalog")
        self.assertEqual(code, 200)
        cat = json.loads(cat_b.decode("utf-8"))
        self.assertTrue(cat["ok"])
        self.assertGreaterEqual(cat["catalog"]["meta"]["counts"]["abilities"], 1900)
        self.assertGreaterEqual(len(cat["catalog"].get("cat_names", {}).get("zh", {}).get("male", [])), 2000)
        self.assertGreaterEqual(len(cat["catalog"].get("cat_names", {}).get("en", {}).get("neutral", [])), 5000)
        self.assertEqual(len(cat["archetypes"]), 7)

        code, _, sv_b = _dispatch("GET", "/api/saves")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(sv_b.decode("utf-8"))["ok"])

        # Open save
        code, _, op_b = _dispatch("POST", "/api/save/open", {"path": str(self.test_sav)})
        self.assertEqual(code, 200)
        state = json.loads(op_b.decode("utf-8"))["state"]
        self.assertEqual(state["summary"]["total_cats"], 4)

        # Apply presets
        for preset in (
            "tactical_ready",
            "unretire_revive",
            "unlock_all_tactical",
            "clean_house_buff",
            "perfect_squad_stats",
            "zero_grind_supply",
        ):
            code, _, pb = _dispatch("POST", "/api/preset/apply", {"state": state, "preset": preset})
            self.assertEqual(code, 200)
            state = json.loads(pb.decode("utf-8"))["state"]

        # Create cat & apply mutation & export/import .mewcat
        code, _, cb = _dispatch(
            "POST",
            "/api/cat/create",
            {"state": state, "name": "接口测试猫", "archetype": "Thief", "sex": 1, "room": "Floor1_Large"},
        )
        self.assertEqual(code, 200)
        cr = json.loads(cb.decode("utf-8"))
        state = cr["state"]
        new_key = cr["cat"]["key"]
        for c in state["cats"]:
            if c["key"] == new_key:
                c["mutations"]["body"] = 301
                c["mutations"]["ear_l"] = 335
                c["mutations"]["ear_r"] = 335

        code, _, cr_raw = _dispatch(
            "POST",
            "/api/cat/randomize-skills",
            {"cat": cr["cat"], "mode": "class", "allow_upgraded": False, "scope": "all"},
        )
        self.assertEqual(code, 200)
        rand_cat = json.loads(cr_raw.decode("utf-8"))["cat"]
        self.assertEqual(len(set(rand_cat["abilities"][2:6])), 4)

        code, _, ex_b = _dispatch("POST", "/api/cat/export", {"cat": cr["cat"]})
        self.assertEqual(code, 200)
        code, _, im_b = _dispatch(
            "POST",
            "/api/cat/import",
            {"state": state, "data_b64": base64.b64encode(ex_b).decode("ascii")},
        )
        self.assertEqual(code, 200)
        state = json.loads(im_b.decode("utf-8"))["state"]
        self.assertEqual(state["summary"]["total_cats"], 6)

        # Live status check
        code, _, st_b = _dispatch("GET", f"/api/save/status?path={urllib.parse.quote(str(self.test_sav))}")
        self.assertEqual(code, 200)
        status_obj = json.loads(st_b.decode("utf-8"))["status"]
        self.assertTrue(status_obj["exists"])
        self.assertIsInstance(status_obj["mtime_ns"], str)
        self.assertGreater(int(status_obj["mtime_ns"]), 0)
        self.assertEqual(status_obj["mtime_ns"], state["file_mtime_ns"])

        # Conflict 409 check on stale expected_mtime_ns
        stale_ns = str(int(status_obj["mtime_ns"]) - 1_000_000_000)
        code, _, cf_b = _dispatch(
            "POST",
            "/api/save/write",
            {"path": str(self.test_sav), "state": state, "expected_mtime_ns": stale_ns},
        )
        self.assertEqual(code, 409)
        cf = json.loads(cf_b.decode("utf-8"))
        self.assertFalse(cf["ok"])
        self.assertEqual(cf["code"], "SAVE_MODIFIED_EXTERNALLY")
        self.assertIsInstance(cf["current_mtime_ns"], str)

        # Write save with matching expected_mtime_ns
        code, _, wr_b = _dispatch(
            "POST",
            "/api/save/write",
            {"path": str(self.test_sav), "state": state, "expected_mtime_ns": status_obj["mtime_ns"]},
        )
        self.assertEqual(code, 200)
        wr = json.loads(wr_b.decode("utf-8"))
        self.assertTrue(wr["ok"])
        self.assertIn(wr["result"]["write_mode"], ("atomic_replace", "sqlite_online_backup"))
        reloaded = next(c for c in wr["state"]["cats"] if c["key"] == new_key)
        self.assertEqual(reloaded["mutations"]["body"], 301)
        self.assertEqual(reloaded["mutations"]["ear_l"], 335)
        self.assertEqual(reloaded["cat_class"], "Thief")

        # Download .sav
        code, _, dl_b = _dispatch("POST", "/api/save/download", {"path": str(self.test_sav), "state": state})
        self.assertEqual(code, 200)
        self.assertTrue(dl_b.startswith(b"SQLite format 3"))

        # List & restore backup
        code, _, bk_b = _dispatch("GET", f"/api/backups?path={urllib.parse.quote(str(self.test_sav))}")
        self.assertEqual(code, 200)
        baks = json.loads(bk_b.decode("utf-8"))["backups"]
        self.assertEqual(len(baks), 1)
        code, _, rs_b = _dispatch(
            "POST",
            "/api/backups/restore",
            {"save_path": str(self.test_sav), "backup_path": baks[0]["path"]},
        )
        self.assertEqual(code, 200)
        self.assertEqual(self.test_sav.read_bytes(), self.orig_bytes)


if __name__ == "__main__":
    unittest.main()
