#!/usr/bin/env python3
"""Validate the archives and publish the catalog and encrypted resources."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

import yaml

from .contest import (
    build_contest_markdown, build_solutions, contest_letters, markdown_lines, namespace_markdown_assets,
)
from .crypto import b64, encode_envelope, password_envelope, resource_envelope

ID_RE = re.compile(r"(?:0|[1-9][0-9]*)")
TYPES = {"default", "interactive", "submit_answer", "communication"}
MAX_FILE_BYTES = 64 * 1024 * 1024
IGNORED_DIRS = {".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv", "venv", "build", "dist", "target"}
IGNORED_NAMES = {".env", ".env.local", ".env.production", "secrets.json", "private-secrets.json", "credentials.json", "service-account.json", "id_rsa", "id_ed25519"}


class BuildError(Exception):
    pass


def fail(message: str) -> None:
    raise BuildError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump_json(data: Any) -> bytes:
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


class ConfigLoader(yaml.SafeLoader):
    """Reject ambiguous keys and aliases into public fields."""

    def construct_mapping(self, node, deep=False):
        keys = [self.construct_scalar(key) for key, _ in node.value]
        if len(keys) != len(set(keys)):
            raise yaml.YAMLError("duplicate key")
        return super().construct_mapping(node, deep)

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("alias")
        return super().compose_node(parent, index)


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=ConfigLoader)
    except (OSError, UnicodeError, yaml.YAMLError, ValueError):
        if path.name == "contest.yml":
            # PyYAML diagnostics can include the password line in public CI logs.
            fail(f"{path}: invalid UTF-8 YAML (use unique keys, no aliases and a quoted password)")
        fail(f"{path}: invalid UTF-8 YAML (use unique keys and no aliases)")
    if not isinstance(value, dict):
        fail(f"{path}: expected a YAML mapping")
    return value


def require_exact_keys(obj: dict, expected: set[str], path: Path) -> None:
    extra = set(obj) - expected
    missing = expected - set(obj)
    if extra or missing:
        fail(f"{path}: keys must be {sorted(expected)}; missing={sorted(missing)}, extra={sorted(extra)}")


def validate_access(cfg: dict, path: Path) -> None:
    if type(cfg.get("public", False)) is not bool:
        fail(f"{path}: public must be a boolean")
    field = path.stem + "_password"
    password = cfg.get(field)
    if not isinstance(password, str) or not password.strip() or "\n" in password or "\r" in password:
        fail(f"{path}: {field} must be a non-empty single line")
    if password == cfg.get("title"):
        fail(f"{path}: {field} cannot be the public title")


def validate_problem(pid: str, root: Path) -> dict:
    if not ID_RE.fullmatch(pid):
        fail(f"Invalid problem directory name: {pid!r}; use an unpadded non-negative integer")
    folder = root / "problems" / pid
    for name in ("problem.yml", "statement.md", "gen.sh", "gen_sample.sh"):
        p = folder / name
        if not p.is_file() or p.is_symlink():
            fail(f"Problem {pid}: missing or unsafe required file {p.relative_to(root)}")
    cfg = load_yaml(folder / "problem.yml")
    if "type" not in cfg:
        cfg["type"] = "default"
    validate_access(cfg, folder / "problem.yml")
    require_exact_keys({k: v for k, v in cfg.items() if k not in {"public", "problem_password", "rating"}},
                       {"title", "type", "time_limit", "memory_limit", "tags", "file_io"}, folder / "problem.yml")
    if "rating" in cfg and (type(cfg["rating"]) is not int or cfg["rating"] < 800):
        fail(f"Problem {pid}: rating must be an integer >= 800")
    if not isinstance(cfg["title"], str) or not cfg["title"].strip():
        fail(f"Problem {pid}: title must be a non-empty string")
    if not isinstance(cfg["type"], str) or cfg["type"] not in TYPES:
        fail(f"Problem {pid}: invalid type {cfg['type']!r}; expected one of {sorted(TYPES)}")
    for field in ("time_limit", "memory_limit"):
        if type(cfg[field]) is not int or cfg[field] <= 0:
            fail(f"Problem {pid}: {field} must be a positive integer")
    if not isinstance(cfg["tags"], list) or any(not isinstance(t, str) for t in cfg["tags"]):
        fail(f"Problem {pid}: tags must be a list of strings")
    if not isinstance(cfg["file_io"], str) or (cfg["file_io"] and ("/" in cfg["file_io"] or "\\" in cfg["file_io"])):
        fail(f"Problem {pid}: file_io must be empty or a plain basename")
    return cfg


def normalize_schedule(cfg: dict, path: Path) -> None:
    """Store public times in UTC+8 so they also sort chronologically as strings."""
    if "end_at" in cfg and "start_at" not in cfg:
        fail(f"{path}: end_at requires start_at")
    for field in ("start_at", "end_at"):
        if field not in cfg:
            continue
        value = cfg[field]
        try:
            if isinstance(value, str) and re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2})?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value
            ):
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if not isinstance(value, datetime) or value.tzinfo is None or value.microsecond:
                raise ValueError
            cfg[field] = value.astimezone(timezone(timedelta(hours=8))).isoformat()
        except (ValueError, OverflowError):
            fail(f"{path}: {field} must be a timestamp with timezone, e.g. \"2026-01-03T09:00:00+08:00\"")
    if "end_at" in cfg and cfg["end_at"] <= cfg["start_at"]:
        fail(f"{path}: end_at must be later than start_at")


def scan_archives(root: Path) -> tuple[dict, dict]:
    problems: dict[str, dict] = {}
    contests: dict[str, dict] = {}
    for base, kind in ((root / "problems", "problem"), (root / "contests", "contest")):
        if base.is_symlink():
            fail(f"Refusing symlink: {base}")
        if not base.exists() and (root / "resources").is_dir():
            continue  # A resource-only archive needs no placeholder problems or contests.
        if not base.is_dir():
            fail(f"Archive directory not found: {base}")
        for folder in sorted(base.iterdir(), key=lambda p: int(p.name) if p.name.isdecimal() else 0):
            if not folder.is_dir():
                continue
            if folder.is_symlink():
                fail(f"Refusing symlink {kind} directory: {folder}")
            if not ID_RE.fullmatch(folder.name):
                fail(f"Invalid {kind} directory name {folder.name!r}; use an unpadded non-negative integer")
            if kind == "problem":
                problems[folder.name] = validate_problem(folder.name, root)
            else:
                # Empty draft directories are local only and absent from Git checkouts.
                if not any(folder.iterdir()):
                    continue
                yml = folder / "contest.yml"
                if not yml.is_file() or yml.is_symlink():
                    fail(f"Contest {folder.name}: missing contest.yml")
                cfg = load_yaml(yml)
                validate_access(cfg, yml)
                if set(cfg) - {"start_at", "end_at", "public", "contest_password", "letters", "frozen"} != {"title", "problems"}:
                    fail(f"{yml}: expected title, problems, contest_password and optional start_at, end_at, public, letters, frozen")
                if not isinstance(cfg.get("frozen", False), bool):
                    fail(f"{yml}: frozen must be true or false")
                normalize_schedule(cfg, yml)
                if not isinstance(cfg["title"], str) or not cfg["title"].strip():
                    fail(f"Contest {folder.name}: title must be a non-empty string")
                if not isinstance(cfg["problems"], list) or any(type(x) is not int or x < 0 for x in cfg["problems"]):
                    fail(f"Contest {folder.name}: problems must be an ordered list of non-negative integers")
                if not cfg["problems"] or len(set(cfg["problems"])) != len(cfg["problems"]):
                    fail(f"{yml}: problems must be non-empty and contain no duplicates")
                try:
                    contest_letters(cfg)
                except ValueError as exc:
                    fail(f"{yml}: {exc}")
                missing = [str(n) for n in cfg["problems"] if str(n) not in problems]
                if missing:
                    fail(f"Contest {folder.name}: references missing problem(s): {', '.join(missing)}")
                for name in ("contest.md",):
                    if not (folder / name).is_file():
                        fail(f"Contest {folder.name}: missing {name}")
                contests[folder.name] = cfg
    return problems, contests


def resolve_statement_assets(statement: str) -> set[str]:
    """Only explicitly linked relative Markdown resources are student-facing."""
    refs = set()
    statement = "\n".join(line for line, code in markdown_lines(statement) if not code)
    for match in re.finditer(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+[^)]*)?\)", statement):
        ref = match.group(1).strip().strip("<>")
        if re.match(r"^(?:[a-z]+:|//|#)", ref, re.I):
            continue
        ref = ref.split("#", 1)[0].split("?", 1)[0]
        p = PurePosixPath(ref.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts or not p.parts:
            fail(f"Unsafe relative statement attachment path: {ref!r}")
        refs.add(p.as_posix())
    return refs


def read_regular_file(root: Path, path: Path) -> bytes:
    try:
        mode = path.lstat().st_mode
    except OSError as exc:
        fail(f"Cannot inspect {path}: {exc}")
    if not stat.S_ISREG(mode):
        fail(f"Refusing non-regular file or symlink: {path}")
    if path.stat().st_size > MAX_FILE_BYTES:
        fail(f"File exceeds {MAX_FILE_BYTES // (1024 * 1024)} MiB; handle manually: {path}")
    try:
        return path.read_bytes()
    except OSError as exc:
        fail(f"Cannot read {path}: {exc}")


def collect_tree(root: Path, folder: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for current, dirnames, filenames in os.walk(folder, topdown=True, followlinks=False):
        cur = Path(current)
        for d in list(dirnames):
            dp = cur / d
            if dp.is_symlink():
                fail(f"Refusing symlink directory in problem resource tree: {dp}")
            if d in IGNORED_DIRS or (cur == folder and folder.parent == root / "problems" and d in {"data", "sample"}):
                dirnames.remove(d)
        for name in sorted(filenames):
            path = cur / name
            rel = path.relative_to(folder).as_posix()
            if name.lower() in IGNORED_NAMES or name.lower().endswith((".exe", ".o", ".obj", ".ans", ".pem", ".p12", ".pfx")):
                continue
            data = read_regular_file(root, path)
            files[rel] = data
    return files


def read_password(name: str, env_name: str, secret_file: Path | None) -> str:
    value = os.environ.get(env_name)
    if value and value.strip():
        return value
    if secret_file and secret_file.is_file():
        try:
            secrets = json.loads(secret_file.read_text(encoding="utf-8"))
            value = secrets.get(name)
        except Exception as exc:
            fail(f"Unable to read local secret file {secret_file}: {exc}")
    if not isinstance(value, str) or not value.strip():
        fail(f"Missing secret {name}: set environment variable {env_name} or local ignored secrets.json")
    return value


def write_private_state(path: Path, state: dict, key: bytes) -> None:
    """Store cache fingerprints and raw resource keys only inside AES-GCM ciphertext."""
    nonce = os.urandom(12)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    payload = AESGCM(key).encrypt(nonce, dump_json(state), b"training-builder-state:v1")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(dump_json({"version": 1, "nonce": b64(nonce), "ciphertext": b64(payload)}))
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def read_private_state(path: Path, key: bytes) -> dict:
    if not path.exists():
        return {"version": 1, "resources": {}, "manifests": {}}
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        plain = AESGCM(key).decrypt(base64.b64decode(record["nonce"], validate=True),
                                   base64.b64decode(record["ciphertext"], validate=True), b"training-builder-state:v1")
        state = json.loads(plain)
        if state.get("version") != 1:
            fail("Encrypted state has unsupported version")
        return state
    except BuildError:
        raise
    except Exception as exc:
        fail(f"Cannot decrypt private build state {path}; verify BUILD_STATE_KEY and backups: {exc}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, default=Path("archives"))
    parser.add_argument("--site", type=Path, default=Path("site"))
    parser.add_argument("--state", type=Path, default=Path(".training-cache/state.enc"))
    parser.add_argument("--encrypted-archive", type=Path,
                        help="Private directory for immutable encrypted resource blobs (no plaintext or keys)")
    parser.add_argument("--refresh-contest", action="append", default=[], metavar="ID",
                        help="Update a frozen contest once (repeatable). Other contests sync automatically.")
    parser.add_argument("--html-site", type=Path,
                        help="Optional Pages publish repository directory; populated only after a successful encrypted build")
    parser.add_argument("--secrets", type=Path, default=Path("secrets.json"))
    parser.add_argument("--public-tags", action="store_true", help="Publish tags to Guest metadata (not recommended by default)")
    args = parser.parse_args()
    try:
        build(args)
        return 0
    except BuildError as exc:
        print(f"Build error: {exc}", file=sys.stderr)
        return 2


def put(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def seal_resource(data: bytes, identity: str, state: dict, data_dir: Path,
                  archive_dir: Path | None = None) -> dict:
    digest = sha(data)
    # Key the reusable blob registry by both logical resource and content digest.
    # Old versions remain addressable in encrypted state for locked contest manifests.
    version_id = f"{identity}@{digest}"
    prior = state["resources"].get(version_id)
    if prior and prior.get("sha256") == digest:
        key = base64.b64decode(prior["key"], validate=True)
        relative = prior["url"]
        encrypted_path = data_dir / relative
        archived_path = archive_dir / relative if archive_dir else None
        if len(key) == 32 and not encrypted_path.is_file() and archived_path and archived_path.is_file():
            put(encrypted_path, archived_path.read_bytes())
        if len(key) == 32 and encrypted_path.is_file():
            return {"url": relative, "key": prior["key"], "sha256": digest,
                    "encrypted_sha256": sha(encrypted_path.read_bytes())}
    key = os.urandom(32)
    envelope_bytes = encode_envelope(resource_envelope(data, key))
    blob = sha(envelope_bytes)
    relative = f"resources/{blob[:2]}/{blob}.enc"
    put(data_dir / relative, envelope_bytes)
    if archive_dir:
        put(archive_dir / relative, envelope_bytes)
    state["resources"][version_id] = {"sha256": digest, "key": b64(key), "url": relative}
    return {"url": relative, "key": b64(key), "sha256": digest, "encrypted_sha256": blob}


def restore_snapshot(value: Any, data_dir: Path, archive_dir: Path) -> None:
    """Only recover blobs referenced by the locked contest, never the whole archive."""
    if isinstance(value, list):
        for item in value:
            restore_snapshot(item, data_dir, archive_dir)
    elif isinstance(value, dict):
        if "encrypted_sha256" in value and "url" in value and "key" in value:
            digest = value["encrypted_sha256"]
            rel = value["url"]
            if not re.fullmatch(r"[0-9a-f]{64}", digest) or rel != f"resources/{digest[:2]}/{digest}.enc":
                fail("Invalid snapshot resource path")
            target = data_dir / rel
            if not target.exists():
                src = archive_dir / rel
                if not src.is_file() or src.is_symlink():
                    fail(f"Missing snapshot resource: {rel}")
                blob = src.read_bytes()
                if sha(blob) != digest:
                    fail(f"Damaged snapshot resource: {rel}")
                put(target, blob)
        else:
            for item in value.values():
                restore_snapshot(item, data_dir, archive_dir)


def make_admin_archive(files: dict[str, bytes], problem_id: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for name, data in sorted(files.items()):
            p = PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts or "\\" in name:
                fail(f"Unsafe path in administrator archive: {name!r}")
            # A wall-clock ZIP timestamp would change every scheduled build.
            info = zipfile.ZipInfo(f"{problem_id}/{p.as_posix()}")
            info.create_system = 3
            zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return buf.getvalue()


def contest_build_scripts(problem_letters: list[str]) -> tuple[bytes, bytes]:
    py = Path(__file__).with_name("contest.py").read_bytes()
    sh_lines = ["#!/usr/bin/env bash", "set -euo pipefail", 'ROOT="$(cd "$(dirname "$0")" && pwd)"',
                'PYTHON="${PYTHON:-python3}"']
    for letter in problem_letters:
        sh_lines.append(f'echo "Building {letter}..."')
        for script in ("gen.sh", "gen_sample.sh"):
            sh_lines.append(f'(cd "$ROOT/problems/{letter}" && bash {script}) || '
                            f'{{ echo "{script} failed for problem {letter}" >&2; exit 1; }}')
    sh_lines += ['"$PYTHON" "$ROOT/rebuild_statement.py" --samples', 'echo "Build finished."']
    return ("\n".join(sh_lines) + "\n").encode(), py


def check_public_attachments(attachments: dict, owner: str) -> None:
    for name in attachments:
        # Only explicitly linked, designated contestant samples may ship as C++.
        if re.fullmatch(r"attachments/sample_[A-Za-z0-9_-]+\.cpp", name):
            continue
        if Path(name).suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".zip", ".txt"}:
            fail(f"{owner}: public attachments must be images, PDFs, ZIPs, text files or attachments/sample_*.cpp")


def linked_file(folder: Path, name: str) -> bytes:
    parts = PurePosixPath(name).parts
    if (not parts or "\\" in name or ":" in name or name.startswith("/")
            or any(part.startswith(".") for part in parts)):
        fail(f"{folder}: unsafe resource path")
    path = folder
    for part in parts:
        path /= part
        if path.is_symlink():
            fail(f"{folder}: refusing linked resource symlink")
    return read_regular_file(folder, path)


def seal_manifest(kind, item_id, content, password, state, data_dir, archive_dir):
    """Reuse an envelope only for unchanged content and an unchanged password."""
    identity = f"{kind}:{item_id}" if item_id else kind
    manifests = state.setdefault("manifests", {})
    old = manifests.get(identity, {})
    payload = dump_json(content)
    digest = sha(payload)
    fingerprint = sha(f"{kind}-password-fingerprint:v1\0".encode() + password.encode())
    url = old.get("url")
    if url and old.get("content_sha256") == digest and old.get("password_fingerprint") == fingerprint:
        if not (data_dir / url).is_file() and (archive_dir / url).is_file():
            put(data_dir / url, (archive_dir / url).read_bytes())
        if (data_dir / url).is_file():
            return url
    raw = encode_envelope(password_envelope(payload, password))
    prefix = f"{kind}s/{item_id}" if item_id else kind
    url = f"manifests/{prefix}-{sha(raw)[:16]}.enc"
    put(data_dir / url, raw)
    put(archive_dir / url, raw)
    manifests[identity] = {"content_sha256": digest, "password_fingerprint": fingerprint, "url": url}
    return url


def build_materials(root, problems, contests, state, data_dir, archive_dir, passwords):
    """Package only the selected file and the assets referenced in its Markdown."""
    base = root / "resources"
    if base.is_symlink():
        fail("Refusing resources symlink")
    if not base.exists():
        return []
    if not base.is_dir():
        fail("resources must be a directory")
    items = []
    for folder in sorted(base.iterdir()):
        rid = folder.name
        if folder.is_symlink():
            fail("Refusing resource symlink")
        if not folder.is_dir():
            continue
        path = folder / "resource.yml"
        if rid == "0" or not ID_RE.fullmatch(rid) or not path.is_file() or path.is_symlink():
            fail("Expected resources/<positive integer>/resource.yml")
        cfg = load_yaml(path)
        validate_access(cfg, path)
        passwords[rid] = cfg.pop("resource_password")
        choices = {"url", "file"} & set(cfg)
        allowed = {"title", "type", "public", "problems", "contests", "date"} | choices
        if len(choices) != 1 or set(cfg) - allowed:
            fail(f"{path}: specify exactly one of file or url and only supported fields")
        if not isinstance(cfg.get("title"), str) or not cfg["title"].strip():
            fail(f"{path}: missing title")
        if cfg.get("type", "slides") != "slides":
            fail(f"{path}: only lecture slides are supported")
        item = {"id": int(rid), "title": cfg["title"], "public": cfg.get("public", False)}
        if "date" in cfg:
            day = str(cfg["date"])
            try:
                if date.fromisoformat(day).isoformat() != day:
                    raise ValueError
            except ValueError:
                fail(f"{path}: date must be YYYY-MM-DD")
            item["date"] = day
        for field, target in (("problems", problems), ("contests", contests)):
            ids = cfg.get(field, [])
            if (not isinstance(ids, list) or any(type(i) is not int or str(i) not in target for i in ids)
                    or len(ids) != len(set(ids))):
                fail(f"{path}: {field} must contain unique existing IDs")
            item[field] = ids
        if "url" in cfg:
            link = cfg["url"]
            try:
                parsed = urlsplit(link) if isinstance(link, str) else None
                if (not parsed or parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                        or any(c.isspace() or ord(c) < 32 or c == "\\" for c in link)):
                    raise ValueError
            except ValueError:
                fail(f"{path}: url requires a valid HTTPS URL")
            item["url"] = link
        else:
            name = cfg["file"]
            if not isinstance(name, str) or "/" in name:
                fail(f"{path}: expected a local filename")
            if name.casefold() == "index.md":
                fail(f"{path}: index.md is reserved for public page notes, rename the lecture file")
            ext = Path(name).suffix.lower()
            if ext not in (".md", ".pdf", ".ppt", ".pptx", ".zip", ".txt"):
                fail(f"{path}: unsupported file format")
            data = linked_file(folder, name)
            item["size"] = len(data)
            item["file"] = name
            item["content"] = seal_resource(data, f"material:{rid}:content", state, data_dir, archive_dir)
            if ext == ".md":
                try:
                    refs = resolve_statement_assets(data.decode("utf-8"))
                except UnicodeDecodeError:
                    fail(f"{path}: Markdown must be UTF-8")
                item["attachments"] = {}
                for ref in sorted(refs):
                    if Path(ref).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".pdf"):
                        fail(f"{path}: only images and PDFs may be linked as local attachments")
                    item["attachments"][ref] = seal_resource(
                        linked_file(folder, ref), f"material:{rid}:attachment:{ref}", state, data_dir, archive_dir)
        items.append(item)
    return sorted(items, key=lambda m: (m.get("date", ""), m["id"]), reverse=True)


def read_page_notes(root: Path, problems: dict, contests: dict, materials: list) -> dict[str, str]:
    """Publish only detail-page notes, even for locked items."""
    pages = {}
    for kind, ids in (("problem", problems), ("contest", contests),
                      ("resource", [str(item["id"]) for item in materials])):
        folder = root / (kind + "s")
        for item_id in ids:
            pages[f"/{kind}/{item_id}"] = folder / item_id

    notes = {}
    for route, folder in pages.items():
        path = folder / "index.md"
        if not path.exists() and not path.is_symlink():
            continue
        try:
            body = read_regular_file(root, path).decode("utf-8-sig").strip()
        except UnicodeDecodeError:
            fail(f"{path}: public page note must be UTF-8")
        if body:
            notes[route] = body
    return notes


def read_announcements(root: Path) -> list[dict[str, str]]:
    """Only dated Markdown files in home/ are announcements."""
    folder = root / "home"
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        fail("Expected a regular home directory")
    entries = []
    for path in sorted(folder.glob("*.md"), reverse=True):
        if not re.fullmatch(r"[0-9]{8}\.md", path.name):
            continue
        try:
            day = datetime.strptime(path.stem, "%Y%m%d").date()
        except ValueError:
            fail(f"{path}: invalid announcement date (expected YYYYMMDD.md)")
        try:
            body = read_regular_file(root, path).decode("utf-8-sig").strip()
        except UnicodeDecodeError:
            fail(f"{path}: announcement must be UTF-8")
        if body:
            entries.append({"date": day.isoformat(), "markdown": body})
    return entries


def build(args: argparse.Namespace) -> None:
    root = args.archives.resolve()
    site = args.site.resolve()
    data_dir = site / "data"
    if not root.is_dir():
        fail(f"Archives not found: {root}")
    if data_dir.is_symlink():
        fail(f"Refusing to write generated data through a symlink: {data_dir}")
    problems, contests = scan_archives(root)
    announcements = read_announcements(root)
    state_key_raw = os.environ.get("BUILD_STATE_KEY", "")
    try:
        state_key = base64.b64decode(state_key_raw, validate=True)
    except Exception:
        fail("BUILD_STATE_KEY must be base64 encoding of 32 random bytes (generate with Python secrets.token_bytes)")
    if len(state_key) != 32:
        fail("BUILD_STATE_KEY must be base64 encoding of exactly 32 random bytes")
    state = read_private_state(args.state, state_key)
    # The private repository stores immutable encrypted blobs only. Raw resource keys are held
    # exclusively inside state.enc (encrypted with BUILD_STATE_KEY).
    archive_dir = args.encrypted_archive or (root / ".training-state")
    if archive_dir.is_symlink():
        fail(f"Refusing encrypted archive symlink: {archive_dir}")
    original_state = sha(dump_json(state))
    admin_password = read_password("admin_password", "ADMIN_PASSWORD", args.secrets)
    passwords = {
        "problem": {pid: cfg.pop("problem_password") for pid, cfg in problems.items()},
        "contest": {cid: cfg.pop("contest_password") for cid, cfg in contests.items()},
        "resource": {},
    }
    data_dir.mkdir(parents=True, exist_ok=True)
    materials = build_materials(root, problems, contests, state, data_dir, archive_dir, passwords["resource"])
    if os.environ.get("ARCHIVE_DEPLOY") == "1":
        demos = {"archive-demo", "admin-demo", "替换为本场独立随机密码", "替换为本题独立随机密码", "替换为课件独立随机密码"}
        if admin_password in demos or any(demos.intersection(group.values()) for group in passwords.values()):
            fail("Replace all demo passwords before deployment")

    def protect(kind, item_id, content):
        return seal_manifest(kind, item_id, content, passwords[kind][item_id], state, data_dir, archive_dir)

    catalog_materials = []
    for item in materials:
        if item["public"]:
            catalog_materials.append(item)
            continue
        rid = str(item["id"])
        meta = {k: item[k] for k in ("id", "title", "date", "size", "public", "problems", "contests") if k in item}
        meta["format"] = Path(item["file"]).suffix[1:].upper() if "file" in item else "外链"
        meta["manifest"] = protect("resource", rid, {"resource_id": item["id"], **item})
        catalog_materials.append(meta)

    if not problems and not materials:
        fail("No problems or resources found")
    catalog_problems = []
    admin_problem_meta: dict[str, Any] = {}
    editorials: dict[str, dict[str, str]] = {}
    problem_resource_refs: dict[str, dict[str, Any]] = {}
    problem_archives: dict[str, bytes] = {}

    for pid, cfg in problems.items():
        folder = root / "problems" / pid
        tree = collect_tree(root, folder)
        # Neither the problem ZIP nor the contest ZIP should contain passwords.
        tree["problem.yml"] = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False).encode("utf-8")
        statement = tree.get("statement.md")
        if statement is None:
            fail(f"Problem {pid}: statement.md could not be packaged")
        try:
            statement_text = statement.decode("utf-8")
        except UnicodeDecodeError:
            fail(f"Problem {pid}: statement.md must be UTF-8")
        refs = resolve_statement_assets(statement_text)
        assets: dict[str, bytes] = {}
        for ref in refs:
            if ref.casefold() in {"gen.sh", "gen_sample.sh", "gen_common.sh", "generator.cpp", "validator.cpp", "solution.cpp"}:
                fail(f"Problem {pid}: statement cannot link private tools or source code")
            if ref.casefold() in {"problem.yml", "readme.md"}:
                fail(f"Problem {pid}: statement cannot link private notes or configuration")
            if ref.casefold().startswith("editorials/") or ref.casefold() == "sol.md":
                fail(f"Problem {pid}: statement cannot link private editorials")
            if ref not in tree:
                fail(f"Problem {pid}: statement references missing attachment {ref}")
            assets[ref] = tree[ref]
        editorials[pid] = {}
        for path, blob in tree.items():
            if re.fullmatch(r"editorials/[^/]+\.md", path):
                try:
                    editorials[pid][path] = blob.decode("utf-8")
                except UnicodeDecodeError:
                    fail(f"Problem {pid}: {path} must be UTF-8")
        refs_out = {}
        resource = seal_resource(statement, f"problem:{pid}:statement", state, data_dir, archive_dir)
        refs_out["statement"] = resource
        refs_out["attachments"] = {}
        for ref, blob in sorted(assets.items()):
            refs_out["attachments"][ref] = seal_resource(blob, f"problem:{pid}:attachment:{ref}", state, data_dir, archive_dir)
        if cfg.get("public"):
            check_public_attachments(refs_out["attachments"], f"Problem {pid}")
        problem_resource_refs[pid] = refs_out
        package_tree = dict(tree)
        common_dir = root / "common"
        if common_dir.is_dir():
            for common in common_dir.glob("**/*"):
                if common.is_symlink():
                    fail(f"Refusing common dependency symlink: {common}")
                if common.is_file():
                    package_tree[f"common/{common.relative_to(common_dir).as_posix()}"] = read_regular_file(root, common)
        archive = make_admin_archive(package_tree, pid)
        problem_archives[pid] = archive
        admin_blob = seal_resource(archive, f"problem:{pid}:admin-zip", state, data_dir, archive_dir)
        file_resources = {}
        for rel, blob in sorted(tree.items()):
            file_resources[rel] = seal_resource(blob, f"problem:{pid}:file:{rel}", state, data_dir, archive_dir)
        admin_problem_meta[pid] = {"config": cfg, "files": sorted(tree), "file_resources": file_resources,
                                   "resources": refs_out, "admin_archive": admin_blob}
        # Keep very large ratings exact across the JSON/JavaScript boundary.
        rating = cfg.get("rating")
        if rating is not None and rating > 2**53 - 1:
            rating = str(rating)
        catalog_problems.append({"id": int(pid), "title": cfg["title"], "type": cfg["type"],
            "time_limit": cfg["time_limit"], "memory_limit": cfg["memory_limit"],
            **({"rating": rating} if rating is not None else {}),
            **({"tags": cfg["tags"]} if args.public_tags else {})})

    catalog_contests = []
    contest_admin_meta = {}
    refresh_ids = set(args.refresh_contest)
    unknown_refresh = refresh_ids - set(contests)
    if unknown_refresh:
        fail(f"--refresh-contest references unknown contest id(s): {', '.join(sorted(unknown_refresh))}")
    contest_locks = state.setdefault("contest_locks", {})
    for cid, cfg in contests.items():
        folder = root / "contests" / cid
        contest_md = read_regular_file(root, folder / "contest.md")
        try:
            contest_md_text = contest_md.decode("utf-8")
        except UnicodeDecodeError:
            fail(f"Contest {cid}: contest.md must be UTF-8")
        contest_tree = collect_tree(root, folder)
        # Only an export-safe config may enter attachment maps or Admin ZIPs.
        contest_tree["contest.yml"] = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False).encode("utf-8")
        contest_attachment_refs = resolve_statement_assets(contest_md_text)
        contest_attachments = {}
        for ref in contest_attachment_refs:
            if ref.casefold() in {"contest.yml", "readme.md", "sol.md"}:
                fail(f"Contest {cid}: contest.md cannot link private configuration or notes")
            if ref not in contest_tree:
                fail(f"Contest {cid}: contest.md references missing attachment {ref}")
            contest_attachments[ref] = seal_resource(contest_tree[ref], f"contest:{cid}:attachment:{ref}", state, data_dir, archive_dir)
        try:
            entries = [{"letter": label, "problem_id": str(num), "config": problems[str(num)],
                        "statement": (root / "problems" / str(num) / "statement.md").read_bytes()}
                       for label, num in zip(contest_letters(cfg), cfg["problems"])]
        except OSError as exc:
            fail(f"Contest {cid}: cannot read problem statement: {exc}")
        full_statement = build_contest_markdown(cfg["title"], contest_md_text, entries).encode("utf-8")
        contest_statement = seal_resource(full_statement, f"contest:{cid}:statement", state, data_dir, archive_dir)
        contest_description = seal_resource(contest_md, f"contest:{cid}:contest-md", state, data_dir, archive_dir)
        entries_meta = []
        for entry in entries:
            pid = entry["problem_id"]
            entries_meta.append({"letter": entry["letter"], "problem_id": int(pid), "title": entry["config"]["title"],
                "time_limit": entry["config"]["time_limit"], "memory_limit": entry["config"]["memory_limit"],
                "file_io": entry["config"]["file_io"], "resources": problem_resource_refs[pid]})
        candidate_manifest = {"contest_id": int(cid), "title": cfg["title"], "contest_md": contest_description,
            "contest_attachments": contest_attachments, "statement": contest_statement, "problems": entries_meta}
        # Keep the last published version so an existing contest can be frozen
        # even in the same edit that changes a shared problem.
        previous = contest_locks.get(cid)
        if cfg.get("frozen") and previous and cid not in refresh_ids:
            manifest_content = previous["manifest"]
            restore_snapshot(manifest_content, data_dir, archive_dir)
        else:
            manifest_content = candidate_manifest
            if not previous or previous["manifest"] != candidate_manifest:
                contest_locks[cid] = {"manifest": candidate_manifest,
                                      "pinned_at_source_hash": sha(dump_json(candidate_manifest))}
        if cfg.get("public"):
            # Check the actual published snapshot, which can differ from the working roster.
            check_public_attachments(manifest_content["contest_attachments"], f"Contest {cid}")
            for item in manifest_content["problems"]:
                check_public_attachments(item["resources"]["attachments"], f"Contest {cid}")
                if not problems.get(str(item["problem_id"]), {}).get("public"):
                    fail(f"Contest {cid}: public snapshot includes non-public problem {item['problem_id']}")
            access = {"reading": manifest_content}
        else:
            access = {"manifest": protect("contest", cid, manifest_content)}
        catalog_contests.append({"id": int(cid), "title": manifest_content["title"],
                                **{k: cfg[k] for k in ("start_at", "end_at") if k in cfg},
                                "problem_count": len(manifest_content["problems"]),
                                "problems": [{"letter": p["letter"], "id": p["problem_id"],
                                              "title": p["title"]} for p in manifest_content["problems"]],
                                **access})
        cfiles = contest_tree
        cfiles["statement.md"] = full_statement
        # Keep solution references exclusively in the encrypted Admin file map.
        cfiles["sol.md"] = build_solutions(cfg["title"], entries, editorials).encode("utf-8")
        letters = [x["letter"] for x in entries]
        build_sh, rebuild_py = contest_build_scripts(letters)
        cfiles["build.sh"] = build_sh
        cfiles["rebuild_statement.py"] = rebuild_py
        root_files = {name: blob for name, blob in cfiles.items() if not name.startswith("problems/")}
        for common in (root / "common").glob("**/*") if (root / "common").is_dir() else []:
            if common.is_symlink():
                fail(f"Refusing common dependency symlink: {common}")
            if common.is_file():
                root_files[f"common/{common.relative_to(root / 'common').as_posix()}"] = read_regular_file(root, common)
        contest_file_resources = {rel: seal_resource(blob, f"contest:{cid}:file:{rel}", state, data_dir, archive_dir)
                                  for rel, blob in sorted(root_files.items())}
        for rel, ref in contest_attachments.items():
            contest_file_resources[f"contest-assets/{rel}"] = ref
        contest_problem_resources = []
        for entry in entries:
            pid, lab = entry["problem_id"], entry["letter"]
            contest_problem_resources.append({"letter": lab, "problem_id": int(pid)})
        cfiles_meta = {"files": sorted(root_files), "files_resources": contest_file_resources,
            "problems": contest_problem_resources, "resources": {
            "contest_readme": seal_resource(cfiles["README.md"], f"contest:{cid}:readme", state, data_dir, archive_dir) if "README.md" in cfiles else None,
            "statement": contest_statement,
            "contest_md": contest_description,
            "contest_attachments": contest_attachments,
            "admin_statement": seal_resource(full_statement, f"contest:{cid}:admin-statement", state, data_dir, archive_dir)}}
        contest_admin_meta[cid] = {"title": cfg["title"], "config": cfg, **cfiles_meta}

    # The timetable can be corrected independently of frozen reading snapshots.
    # Only published entries determine the backlinks, never pending archive edits.
    catalog_contests.sort(key=lambda c: c["id"])
    sources = {p["id"]: [] for p in catalog_problems}
    for contest in catalog_contests:
        for entry in contest["problems"]:
            if entry["id"] in sources:
                sources[entry["id"]].append({"contest_id": contest["id"], "letter": entry["letter"]})
    # Seal locked sources with the problem, after resolving published contest snapshots.
    for p in catalog_problems:
        pid = str(p["id"])
        refs = problem_resource_refs[pid]
        origins = sources[p["id"]]
        if problems[pid].get("public"):
            p.update(reading=refs, sources=origins)
        else:
            p["manifest"] = protect("problem", pid, {"problem_id": p["id"], **refs, "sources": origins})

    # Visitors see the catalog, but no locked reading keys or external URLs.
    index = {
        "version": 2, "site_title": "CP Archive", "public_tags": bool(args.public_tags),
        "announcements": announcements,
        "page_notes": read_page_notes(root, problems, contests, materials),
        "problems": catalog_problems, "materials": catalog_materials,
        "contests": [{k: v for k, v in c.items() if k != "problems"} for c in catalog_contests],
    }
    put(data_dir / "index.json", dump_json(index))
    admin_problems = [{**p, "sources": sources[p["id"]]} for p in catalog_problems]
    admin_manifest = {"version": 2, "passwords": passwords, "materials": materials, "problems": admin_problem_meta, "contests": contest_admin_meta,
                      "catalog": {"problems": admin_problems, "contests": catalog_contests},
                      "tag_list": sorted({tag for p in problems.values() for tag in p["tags"]})}
    admin_url = seal_manifest("admin", None, admin_manifest, admin_password, state, data_dir, archive_dir)
    put(data_dir / "admin.json", dump_json({"manifest": admin_url}))
    # Retire superseded password envelopes from repeated local builds, too.
    active = {admin_url}
    for group in ("problems", "contests", "materials"):
        active.update(item["manifest"] for item in index[group] if "manifest" in item)
    for path in (data_dir / "manifests").rglob("*.enc"):
        rel = path.relative_to(data_dir).as_posix()
        if rel not in active and re.fullmatch(r"manifests/(?:admin|(?:contests|problems|resources)/(?:0|[1-9][0-9]*))-[0-9a-f]{16}\.enc", rel):
            path.unlink()
    if not args.state.exists() or sha(dump_json(state)) != original_state:
        write_private_state(args.state, state, state_key)
    if args.html_site:
        html_site = args.html_site.resolve()
        if html_site.is_symlink():
            fail(f"Refusing to publish through symlink site directory: {html_site}")
        if html_site.exists() and html_site != site:
            shutil.rmtree(html_site)
        html_site.mkdir(parents=True, exist_ok=True)
        # Explicitly publish only Vite's built frontend and encrypted data output.
        source_frontend = site.parent / "dist" if site.name == "public" else None
        if not source_frontend or not source_frontend.is_dir():
            fail("--html-site requires Vite output at <site>/../dist; build the frontend before publishing")
        for source in source_frontend.iterdir():
            target = html_site / source.name
            if source.is_dir():
                shutil.copytree(source, target)
            elif source.is_file() and not source.is_symlink():
                shutil.copy2(source, target)
        if (html_site / "data").exists():
            shutil.rmtree(html_site / "data")
        shutil.copytree(data_dir, html_site / "data")
    print(f"Built site data: {len(problems)} problem(s), {len(contests)} contest(s), {len(materials)} resource(s)")
    print("No gen.sh or gen_sample.sh scripts were executed.")


if __name__ == "__main__":
    raise SystemExit(main())
