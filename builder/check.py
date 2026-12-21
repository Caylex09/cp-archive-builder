"""Check current sources locally without updating the deployment snapshots."""
import base64
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        env = dict(os.environ, ADMIN_PASSWORD=secrets.token_urlsafe(32),
                   BUILD_STATE_KEY=base64.b64encode(os.urandom(32)).decode(), ARCHIVE_DEPLOY="1")
        result = subprocess.run([
            sys.executable, "-m", "builder.build", "--archives", "archives",
            "--public-tags", "--site", str(tmp / "site"), "--encrypted-archive", str(tmp / "archive"),
            "--state", str(tmp / "state.enc"),
        ], cwd=root, env=env)
        if result.returncode:
            raise SystemExit(result.returncode)
        index = json.loads((tmp / "site/data/index.json").read_bytes())
        print(f"Public announcements: {len(index['announcements'])}")
        print(f"Public page notes: {', '.join(index['page_notes']) or 'none'}")
        for kind in ("problems", "contests", "materials"):
            ids = [str(item["id"]) for item in index[kind] if item.get("reading") or item.get("public")]
            print(f"Public {kind} (current sources): {', '.join(ids) or 'none'}")
        print("All catalog entries are visible. Only the items listed above are readable without a password.")


if __name__ == "__main__":
    main()
