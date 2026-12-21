"""Preview the current archives on loopback without touching deployed snapshots."""
import argparse
import base64
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from functools import partial
from getpass import getpass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit


class PreviewHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, refresh=None, **kwargs):
        self.refresh = refresh
        super().__init__(*args, **kwargs)

    def send_head(self):
        # Only app routes get the SPA shell. Missing assets and data stay 404s.
        path = urlsplit(self.path).path
        if re.fullmatch(r"/(admin|problems|contests|resources|(problem|contest)/(0|[1-9][0-9]*)|resource/[1-9][0-9]*)/?", path):
            self.path = "/index.html"
        if self.refresh and self.path.split("?")[0] in ("/", "/index.html"):
            try:
                self.refresh()
            except (OSError, subprocess.CalledProcessError) as exc:
                print(f"Preview build failed: {exc}", file=sys.stderr, flush=True)
                self.send_error(503, "Build failed. Check the terminal, fix the files and reload.")
                return None
        if self.refresh:
            # Two edits can land within one HTTP Last-Modified second.
            del self.headers["If-Modified-Since"]
        return super().send_head()

    def end_headers(self):
        if self.refresh:
            self.send_header("Cache-Control", "no-store")
        super().end_headers()


def source_stamp(folder):
    files = {}
    for directory, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in {".git", "node_modules", ".training-state", "__pycache__"}]
        if Path(directory) == folder and folder.name == "site-src":
            dirs[:] = [d for d in dirs if d != "dist"]
        for name in names:
            path = Path(directory) / name
            stat = path.lstat()
            files[path] = (stat.st_mtime_ns, stat.st_size)
    return files


def make_refresh(root, site, password, watch):
    frontend = root / "site-src"
    dist = frontend / "dist"
    lock = Lock()
    previous = {}

    def refresh():
        with lock:
            web = source_stamp(frontend) if watch else None
            content = source_stamp(root / "archives") if watch else None
            if previous == {"web": web, "archives": content}:
                return
            # Stage each build outside the served directory. A failed build is retried on reload.
            with tempfile.TemporaryDirectory(dir=site.parent) as directory:
                tmp = Path(directory)
                if "web" not in previous or web != previous["web"]:
                    output = dist
                    if watch or not (dist / "index.html").is_file():
                        output = tmp / "web"
                        subprocess.run(["node", "node_modules/vite/bin/vite.js", "build",
                                        "--outDir", str(output), "--emptyOutDir"], cwd=frontend, check=True)
                    if output == dist:
                        shutil.copytree(dist / "assets", site / "assets")
                        shutil.copyfile(dist / "index.html", site / "index.html")
                    else:
                        if (site / "assets").exists():
                            (site / "assets").rename(tmp / "old-assets")
                        (output / "assets").rename(site / "assets")
                        (output / "index.html").replace(site / "index.html")
                    previous["web"] = web

                if "archives" not in previous or content != previous["archives"]:
                    env = dict(os.environ, ADMIN_PASSWORD=password,
                               BUILD_STATE_KEY=base64.b64encode(secrets.token_bytes(32)).decode())
                    subprocess.run([
                        sys.executable, "-m", "builder.build", "--archives", "archives",
                        "--public-tags", "--site", str(tmp / "site"), "--encrypted-archive", str(tmp / "blobs"),
                        "--state", str(tmp / "state.enc"),
                    ], cwd=root, check=True, env=env)
                    if (site / "data").exists():
                        (site / "data").rename(tmp / "old-data")
                    (tmp / "site/data").rename(site / "data")
                    previous["archives"] = content

    return refresh


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Rebuild changed frontend or archives on page reload")
    args = parser.parse_args()
    password = os.environ.get("ADMIN_PASSWORD") or getpass("Local preview password: ")
    if not password.strip():
        raise SystemExit("Enter a non-empty password.")
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        site = tmp / "site"
        site.mkdir()
        refresh = make_refresh(root, site, password, args.watch)
        refresh()
        handler = partial(PreviewHandler, directory=str(site), refresh=refresh if args.watch else None)
        with ThreadingHTTPServer(("127.0.0.1", 4189), handler) as server:
            print("Local preview: http://127.0.0.1:4189/  (Ctrl+C to stop)", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
