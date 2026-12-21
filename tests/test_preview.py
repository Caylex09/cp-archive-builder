import tempfile
import unittest
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from builder.preview import PreviewHandler, make_refresh


class PreviewTests(unittest.TestCase):
    def test_reload_builds_only_changed_inputs_and_retries_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("site", "archives", "site-src", "site-src/node_modules"):
                (root / name).mkdir()
            calls = []

            def compile_site(cmd, **kwargs):
                if cmd[0] == "node":
                    calls.append("web")
                    output = Path(cmd[cmd.index("--outDir") + 1])
                    (output / "assets").mkdir(parents=True)
                    (output / "index.html").write_text("page")
                else:
                    calls.append("data")
                    if (root / "archives/error").exists():
                        raise OSError("invalid input")
                    (Path(cmd[cmd.index("--site") + 1]) / "data").mkdir(parents=True)

            refresh = make_refresh(root, root / "site", "local", True)
            with patch("builder.preview.subprocess.run", side_effect=compile_site):
                refresh()
                (root / "site-src/node_modules/temp").touch()
                refresh()
                self.assertEqual(calls, ["web", "data"])
                (root / "site-src/styles.css").touch()
                refresh()
                (root / "archives/error").touch()
                with self.assertRaises(OSError):
                    refresh()
                self.assertTrue((root / "site/data").is_dir())
                (root / "archives/error").rename(root / "archives/lesson.md")
                refresh()
                (root / "archives/lesson.md").unlink()
                refresh()
                self.assertEqual(calls, ["web", "data", "web", "data", "data", "data"])

    def test_history_routes_only_fall_back_for_app_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_bytes(b"app")
            (root / "data").mkdir()
            (root / "data" / "index.json").write_bytes(b"{}")
            handler = partial(PreviewHandler, directory=directory)
            with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                thread = Thread(target=server.serve_forever)
                thread.start()
                try:
                    for path in ["/", "/admin", "/problems", "/contests", "/resources",
                                 "/problem/0", "/contest/0/", "/problem/1", "/contest/12/", "/resource/2?from=home"]:
                        self.check_response(server, path, 200, b"app")
                    self.check_response(server, "/data/index.json", 200, b"{}")
                    for path in ["/assets/missing.js", "/data/missing.enc", "/problem/00", "/contest/01", "/resource/0",
                                 "/contest/1/extra", "/resource/x"]:
                        self.check_response(server, path, 404)
                finally:
                    server.shutdown()
                    thread.join()

    def check_response(self, server, path, status, body=None):
        with self.subTest(path=path):
            conn = HTTPConnection(*server.server_address, timeout=5)
            try:
                conn.request("GET", path)
                response = conn.getresponse()
                self.assertEqual(response.status, status)
                if body is not None:
                    self.assertEqual(response.read(), body)
            finally:
                conn.close()
