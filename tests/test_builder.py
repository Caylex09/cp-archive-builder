import json
import os
import base64
import subprocess
import sys
import tempfile
import unittest
import zipfile
from argparse import Namespace
from unittest.mock import patch

import yaml
from pathlib import Path

from builder.build import BuildError, read_announcements, build, build_contest_markdown, scan_archives, read_private_state, write_private_state
from builder.contest import build_solutions, adjust_statement_headings, letter, package_samples, rebuild
from builder.crypto import CryptoError, decrypt_envelope, password_envelope, resource_envelope
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DEMO_PASSWORD = "fixture-only # password: 123"


def make_archives(archives: Path):
    """Public CI must run without any private repository or real credentials."""
    for pid, title, kind, tags, io in [
        (1, "Sequence", "default", ["序列", "前缀和"], ""),
        (2, "Paths in a Tree", "interactive", ["树", "深度优先搜索"], "tree"),
    ]:
        folder = archives / "problems" / str(pid)
        folder.mkdir(parents=True)
        cfg = dict(title=title, type=kind, problem_password=f"problem-secret-{pid}", time_limit=1000, memory_limit=65536, tags=tags, file_io=io)
        (folder / "problem.yml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
        (folder / "statement.md").write_text(f"# {title}\n\nExample", encoding="utf-8")
        (folder / "gen.sh").write_text("exit 1\n", encoding="utf-8")
        (folder / "gen_sample.sh").write_text("exit 1\n", encoding="utf-8")
        (folder / "solution.cpp").write_text("// private", encoding="utf-8")
    folder = archives / "contests" / "1"
    folder.mkdir(parents=True)
    (folder / "contest.md").write_text("Rules", encoding="utf-8")
    (folder / "contest.yml").write_text(yaml.safe_dump(dict(
        title="Training", problems=[1, 2], contest_password=DEMO_PASSWORD)), encoding="utf-8")


class BuilderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archives = self.root / "archives"
        make_archives(self.archives)
        self.config = self.archives / "contests/1/contest.yml"

    def test_contest_password_schema_and_log_redaction(self):
        base = "title: Demo\nproblems: [1]\n"
        for suffix in ("", "contest_password: 0123", "contest_password: ' '",
                       "contest_password: [secret-value", "contest_password: secret-value\ncontest_password: duplicate",
                       "contest_password: *secret-value"):
            with self.subTest(suffix=suffix):
                self.config.write_text(base + suffix, encoding="utf-8")
                with self.assertRaisesRegex(BuildError, "contest.yml|contest_password") as err:
                    scan_archives(self.archives)
                self.assertNotIn("secret-value", str(err.exception))
        self.config.write_text(base + 'contest_password: "0123"', encoding="utf-8")
        self.assertEqual(scan_archives(self.archives)[1]["1"]["contest_password"], "0123")

    def test_sample_schema_and_types(self):
        problems, contests = scan_archives(self.archives)
        self.assertEqual(set(problems), {"1", "2"})
        self.assertEqual(problems["1"]["type"], "default")
        self.assertEqual(problems["2"]["type"], "interactive")
        self.assertEqual(contests["1"]["problems"], [1, 2])

    def test_invalid_schedule_and_roster(self):
        original = yaml.safe_load(self.config.read_bytes())
        start = "2026-01-03T09:00:00+08:00"
        for changes in ({"start_at": "2026-01-03"}, {"start_at": "2026-01-03T09:00"},
                        {"start_at": "2026-02-30T09:00Z"}, {"start_at": None},
                        {"end_at": start}, {"start_at": start, "end_at": "2026-01-03T01:00Z"},
                        {"start_at": start, "end_at": "2026-01-03T00:59Z"},
                        {"frozen": "false"}, {"frozen": 1}, {"frozen": None},
                        {"problems": []}, {"problems": [1, 1]}, {"letters": ["B"]},
                        {"letters": ["A", "A"]}, {"letters": ["A", "../B"]}, {"letters": ["A", 2]}):
            with self.subTest(changes=changes):
                self.config.write_text(yaml.safe_dump(original | changes), encoding="utf-8")
                with self.assertRaisesRegex(BuildError, "contest.yml") as error:
                    scan_archives(self.archives)
                self.assertNotIn(DEMO_PASSWORD, str(error.exception))

    def test_deploy_rejects_demo_password(self):
        with patch.dict(os.environ, ARCHIVE_DEPLOY="1", ADMIN_PASSWORD="admin-demo",
                        BUILD_STATE_KEY=base64.b64encode(os.urandom(32)).decode()):
            with self.assertRaisesRegex(BuildError, "demo passwords"):
                build(Namespace(archives=self.archives, site=self.root / "site", state=self.root / "state.enc",
                                secrets=None, encrypted_archive=None))

    def test_schedule_and_sources_follow_published_lineup(self):
        args = Namespace(archives=self.archives, site=self.root / "site", state=self.root / "state.enc",
                         secrets=None, encrypted_archive=None, refresh_contest=[], public_tags=True, html_site=None)
        def publish():
            build(args)
            data = args.site / "data"
            pointer = json.loads((data / "admin.json").read_bytes())
            envelope = json.loads((data / pointer["manifest"]).read_bytes())
            return json.loads(decrypt_envelope(envelope, b"fixture", password_wrapped=True))["catalog"]

        second = self.config.parent.parent / "2"
        second.mkdir()
        (second / "contest.md").write_text("Second", encoding="utf-8")
        (second / "contest.yml").write_text(yaml.safe_dump(dict(
            title="Second", problems=[2], contest_password="other", start_at="2025-12-01T02:00Z")), encoding="utf-8")
        with patch.dict(os.environ, ADMIN_PASSWORD="fixture", BUILD_STATE_KEY=base64.b64encode(os.urandom(32)).decode()):
            first = publish()
            self.assertEqual([c["id"] for c in first["contests"]], [1, 2])
            self.assertNotIn("start_at", first["contests"][0])
            self.assertEqual([s["contest_id"] for s in first["problems"][1]["sources"]], [1, 2])
            cfg = yaml.safe_load(self.config.read_bytes())
            cfg.update(frozen=True, problems=[2], start_at="2026-01-02T17:00Z", end_at="2026-01-03T02:00+08:00")
            self.config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
            updated = publish()
            self.assertEqual([c["id"] for c in updated["contests"]], [1, 2])
            contest = updated["contests"][0]
            self.assertEqual(contest["start_at"], "2026-01-03T01:00:00+08:00")
            self.assertEqual(contest["end_at"], "2026-01-03T02:00:00+08:00")
            self.assertEqual(contest["manifest"], first["contests"][0]["manifest"])
            self.assertEqual(updated["problems"][1]["sources"], [
                {"contest_id": 1, "letter": "B"}, {"contest_id": 2, "letter": "A"}])
            args.refresh_contest = ["1"]
            refreshed = publish()
            self.assertEqual(refreshed["problems"][0]["sources"], [])
            self.assertEqual(refreshed["problems"][1]["sources"][0], {"contest_id": 1, "letter": "A"})

    def publish(self):
        args = Namespace(archives=self.archives, site=self.root / "site", state=self.root / "state.enc",
                         secrets=None, public_tags=True, encrypted_archive=None, refresh_contest=[], html_site=None)
        with patch.dict(os.environ, ADMIN_PASSWORD="fixture", BUILD_STATE_KEY=base64.b64encode(b"x"*32).decode()):
            build(args)
        self.data = args.site / "data"
        return json.loads((self.data / "index.json").read_bytes())

    def configure(self, path, **changes):
        cfg = yaml.safe_load(path.read_bytes())
        cfg.update(changes)
        path.write_text(yaml.safe_dump(cfg), encoding="utf-8")

    def material(self, rid, **fields):
        folder = self.archives / "resources" / str(rid)
        folder.mkdir(parents=True, exist_ok=True)
        cfg = {"title": "Lecture", "resource_password": f"resource-secret-{rid}"} | fields
        (folder / "resource.yml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
        return folder

    def test_zero_ids_keep_the_problem_and_contest_linked(self):
        self.configure(self.config, problems=[0])
        for kind in ("problems", "contests"):
            folder = self.archives / kind
            (folder / "1").rename(folder / "0")
        index = self.publish()
        problem = index["problems"][0]
        self.assertEqual(problem["id"], 0)
        self.assertEqual(index["contests"][0]["id"], 0)
        envelope = json.loads((self.data / problem["manifest"]).read_bytes())
        content = json.loads(decrypt_envelope(envelope, b"problem-secret-1", password_wrapped=True))
        self.assertEqual(content["problem_id"], 0)
        self.assertEqual(content["sources"], [{"contest_id": 0, "letter": "A"}])

    def test_rating_is_optional_and_must_be_an_integer_at_least_800(self):
        path = self.archives / "problems/1/problem.yml"
        self.assertNotIn("rating", scan_archives(self.archives)[0]["1"])
        for rating in (None, True, 799, 800.0, "1200", -100):
            with self.subTest(rating=rating):
                self.configure(path, rating=rating)
                with self.assertRaisesRegex(BuildError, "rating"):
                    scan_archives(self.archives)

    def test_ratings_are_catalog_metadata_independent_of_contest_snapshots(self):
        path = self.archives / "problems/1/problem.yml"
        self.configure(path, rating=800)
        first = self.publish()
        self.assertEqual(first["problems"][0]["rating"], 800)
        self.assertNotIn("rating", first["problems"][1])
        self.configure(path, rating=3501)
        self.configure(self.archives / "problems/2/problem.yml", rating=10**25 + 1)
        updated = self.publish()
        self.assertEqual(updated["problems"][0]["rating"], 3501)
        self.assertEqual(updated["problems"][1]["rating"], str(10**25 + 1))
        self.assertEqual(updated["contests"], first["contests"])
        self.assertEqual(updated["problems"][0]["manifest"], first["problems"][0]["manifest"])

    def test_home_announcements_are_dated_and_public(self):
        self.assertEqual(read_announcements(self.archives), [])
        home = self.archives / "home"
        home.mkdir()
        (home / "README.md").write_text("draft", encoding="utf-8")
        (home / "20260101.md").write_text("  ", encoding="utf-8")
        self.assertEqual(read_announcements(self.archives), [])
        (home / "20240229.md").write_text("First", encoding="utf-8-sig")
        (home / "20260924.md").write_text("**课件** [PDF](/resource/2)", encoding="utf-8")
        self.assertEqual(self.publish()["announcements"], [
            {"date": "2026-09-24", "markdown": "**课件** [PDF](/resource/2)"},
            {"date": "2024-02-29", "markdown": "First"},
        ])

    def test_only_empty_contest_drafts_are_skipped(self):
        draft = self.archives / "contests/2"
        draft.mkdir()
        self.assertEqual(set(scan_archives(self.archives)[1]), {"1"})
        (draft / "contest.md").write_bytes(b"draft")
        with self.assertRaisesRegex(BuildError, "missing contest.yml"):
            scan_archives(self.archives)

    def test_public_page_notes_are_independent_of_access_and_announcements(self):
        self.material(1, url="https://example.org/private")
        (self.archives / "home").mkdir()
        for folder in ("home", "problems", "contests", "resources"):
            (self.archives / folder / "index.md").write_bytes(b"ignored list note")
        routes = {"/problem/1": "problems/1", "/contest/1": "contests/1", "/resource/1": "resources/1"}
        for route, folder in routes.items():
            (self.archives / folder / "index.md").write_text(f"备注 {route}\n", encoding="utf-8-sig")
        (self.archives / "problems/2/index.md").write_text("  ", encoding="utf-8")
        (self.archives / "problems/1/README.md").write_bytes(b"private draft")
        index = self.publish()
        self.assertEqual(index["page_notes"], {route: f"备注 {route}" for route in routes})
        self.assertNotIn("ignored list note", json.dumps(index))
        self.assertEqual(index["announcements"], [])
        for section in ("problems", "contests", "materials"):
            self.assertIn("manifest", index[section][0])
        self.assertNotIn("private draft", json.dumps(index))
        self.assertNotIn("https://example.org/private", json.dumps(index))
        (self.archives / "contests/1/index.md").unlink()
        self.assertNotIn("/contest/1", self.publish()["page_notes"])

    def test_public_notes_cannot_reuse_a_private_lecture_or_symlink(self):
        folder = self.material(1, file="index.md")
        note = folder / "index.md"
        note.write_bytes(b"private lecture")
        with self.assertRaisesRegex(BuildError, "reserved"):
            self.publish()
        self.configure(folder / "resource.yml", file="lesson.md")
        note.rename(folder / "lesson.md")
        note.write_bytes(b"\xff")
        with self.assertRaisesRegex(BuildError, "UTF-8"):
            self.publish()
        note.unlink()
        note.symlink_to("lesson.md")
        with self.assertRaisesRegex(BuildError, "symlink"):
            self.publish()

    def test_home_announcements_reject_invalid_date_or_encoding(self):
        home = self.archives / "home"
        home.mkdir()
        (home / "20260229.md").write_bytes(b"test")
        with self.assertRaisesRegex(BuildError, "invalid announcement date"):
            read_announcements(self.archives)
        (home / "20260301.md").write_bytes(b"\xff")
        with self.assertRaisesRegex(BuildError, "UTF-8"):
            read_announcements(self.archives)

    def test_catalog_visible_but_locked_content_and_credentials_are_encrypted(self):
        self.configure(self.config, title="Hidden contest", start_at="2026-01-03T09:00Z")
        self.material(1, type="slides", public=True, problems=[1], contests=[1], url="https://example.org/read")
        index = self.publish()
        self.assertEqual(len(index["problems"]), 2)
        self.assertEqual(len(index["contests"]), 1)
        self.assertEqual(index["materials"][0]["problems"], [1])
        self.assertEqual(index["materials"][0]["contests"], [1])
        for value in ("Hidden contest", "2026-01-03", "Sequence", "Paths in a Tree", "前缀和"):
            self.assertIn(value, json.dumps(index, ensure_ascii=False))
        for item in index["problems"] + index["contests"]:
            self.assertIn("manifest", item)
            self.assertNotIn("reading", item)
            self.assertNotIn("key", item)
        pointer = json.loads((self.data / "admin.json").read_bytes())
        envelope = json.loads((self.data / pointer["manifest"]).read_bytes())
        admin = json.loads(decrypt_envelope(envelope, b"fixture", password_wrapped=True))
        self.assertEqual(admin["catalog"]["contests"][0]["title"], "Hidden contest")
        self.assertEqual(admin["catalog"]["problems"][0]["sources"], [{"contest_id": 1, "letter": "A"}])
        self.assertEqual(admin["materials"][0]["contests"], [1])

    def test_distinct_passwords_and_rotation(self):
        slides = self.material(1, file="lesson.pdf")
        (slides / "lesson.pdf").write_bytes(b"secret-pdf")
        index = self.publish()

        def open_manifest(item, pw):
            envelope = json.loads((self.data / item["manifest"]).read_bytes())
            return json.loads(decrypt_envelope(envelope, pw.encode(), password_wrapped=True))

        problem, contest, resource = (index[k][0] for k in ("problems", "contests", "materials"))
        admin = open_manifest(json.loads((self.data / "admin.json").read_bytes()), "fixture")
        self.assertEqual(admin["passwords"], {
            "problem": {"1": "problem-secret-1", "2": "problem-secret-2"},
            "contest": {"1": DEMO_PASSWORD}, "resource": {"1": "resource-secret-1"}})
        self.assertNotIn("key", json.dumps(index))
        self.assertNotIn("content", resource)
        self.assertNotIn("file", resource)
        self.assertEqual(resource["format"], "PDF")
        for item, kind in [(problem, "problem"), (contest, "contest"), (resource, "resource")]:
            content = open_manifest(item, admin["passwords"][kind]["1"])
            self.assertEqual(content[kind + "_id"], 1)
            for other, passwords in admin["passwords"].items():
                self.assertNotIn(passwords["1"], json.dumps(content))
                if other != kind:
                    with self.assertRaises(CryptoError):
                        open_manifest(item, passwords["1"])
            if kind == "problem":
                self.assertEqual(set(content), {"problem_id", "statement", "attachments", "sources"})
            if kind == "resource":
                ref = content["content"]
                self.assertEqual(decrypt_envelope(json.loads((self.data / ref["url"]).read_bytes()),
                                                base64.b64decode(ref["key"]), password_wrapped=False), b"secret-pdf")
        for path in self.data.rglob("*"):
            if path.is_file():
                for secret in (b"secret-pdf", b"problem-secret-", b"resource-secret-", DEMO_PASSWORD.encode()):
                    self.assertNotIn(secret, path.read_bytes())
        self.configure(slides / "resource.yml", resource_password="updated")
        new = self.publish()
        self.assertEqual(new["problems"][0], problem)
        self.assertEqual(new["contests"][0], contest)
        self.assertNotEqual(new["materials"][0]["manifest"], resource["manifest"])
        self.assertFalse((self.data / resource["manifest"]).exists())
        with self.assertRaises(CryptoError):
            open_manifest(new["materials"][0], "resource-secret-1")
        self.assertEqual(open_manifest(new["materials"][0], "updated")["resource_id"], 1)

    def test_shared_password_across_admin_and_all_items_with_multiple_sources(self):
        # publish() uses "fixture" as the administrator password.
        for pid in (1, 2):
            self.configure(self.archives / f"problems/{pid}/problem.yml", problem_password="fixture")
            self.material(pid, url="https://example.org", resource_password="fixture")
        self.configure(self.config, contest_password="fixture")
        second = self.archives / "contests/2"
        second.mkdir()
        (second / "contest.md").write_text("Second", encoding="utf-8")
        (second / "contest.yml").write_text(yaml.safe_dump(dict(
            title="Second", problems=[2, 1], contest_password="fixture")), encoding="utf-8")

        with patch.dict(os.environ, ARCHIVE_DEPLOY="1"):
            index = self.publish()
        self.assertNotIn("fixture", json.dumps(index))
        for problem in index["problems"]:
            self.assertNotIn("sources", problem)
        for contest in index["contests"]:
            self.assertNotIn("problems", contest)

        def unlock(item):
            envelope = json.loads((self.data / item["manifest"]).read_bytes())
            return json.loads(decrypt_envelope(envelope, b"fixture", password_wrapped=True))

        self.assertEqual([c["id"] for c in index["contests"]], [1, 2])
        self.assertEqual(unlock(index["problems"][0])["sources"], [
            {"contest_id": 1, "letter": "A"}, {"contest_id": 2, "letter": "B"}])
        admin = unlock(json.loads((self.data / "admin.json").read_bytes()))
        for group, kind in (("problems", "problem"), ("contests", "contest"), ("materials", "resource")):
            self.assertEqual(len(index[group]), 2)
            for item in index[group]:
                self.assertEqual(unlock(item)[kind + "_id"], item["id"])
                self.assertEqual(admin["passwords"][kind][str(item["id"])], "fixture")

    def test_items_still_require_valid_passwords(self):
        for value in (None, 123, " ", "a\nb", "Lecture"):
            with self.subTest(value=value):
                self.material(1, url="https://example.org", resource_password=value)
                with self.assertRaisesRegex(BuildError, "resource_password"):
                    self.publish()
        self.configure(self.archives / "problems/1/problem.yml", problem_password="")
        with self.assertRaisesRegex(BuildError, "problem_password"):
            self.publish()

    def test_public_statement_does_not_publish_solution_or_contest(self):
        problem = self.archives / "problems/1/problem.yml"
        self.configure(problem, public=True)
        index = self.publish()
        self.assertEqual(set(index["problems"][0]["reading"]), {"statement", "attachments"})
        self.assertEqual(len(index["problems"]), 2)
        self.assertEqual(index["problems"][0]["sources"], [{"contest_id": 1, "letter": "A"}])
        self.assertNotIn("reading", index["problems"][1])
        self.assertNotIn("reading", index["contests"][0])
        self.assertNotIn("solution.cpp", json.dumps(index))
        self.configure(problem, public=False)
        locked = self.publish()["problems"][0]
        self.assertIn("manifest", locked)
        self.assertNotIn("sources", locked)

    def test_contests_sync_shared_resources_and_roster_unless_frozen(self):
        for pid in (1, 2):
            self.configure(self.archives / f"problems/{pid}/problem.yml", public=True)
        self.configure(self.config, public=True)
        for cid, roster in ((2, [1]), (3, [1]), (4, [2])):
            folder = self.config.parent.parent / str(cid)
            folder.mkdir()
            (folder / "contest.md").write_text("Rules", encoding="utf-8")
            (folder / "contest.yml").write_text(yaml.safe_dump(dict(
                title=f"Contest {cid}", public=True, problems=roster, contest_password=DEMO_PASSWORD,
                frozen=cid == 3)), encoding="utf-8")
        problem = self.archives / "problems/1"
        (problem / "statement.md").write_text("[sample](sample.txt)", encoding="utf-8")
        sample = problem / "sample.txt"
        sample.write_bytes(b"first")
        first = self.publish()["contests"]
        # An attachment-only edit reaches both following contests in one run.
        sample.write_bytes(b"second")
        updated = self.publish()
        contests = updated["contests"]
        self.assertEqual(contests[2:], first[2:])
        for i in (0, 1):
            self.assertNotEqual(contests[i], first[i])
            self.assertEqual(contests[i]["reading"]["problems"][0]["resources"],
                             updated["problems"][0]["reading"])
        state = (self.root / "state.enc").read_bytes()
        self.assertEqual(self.publish(), updated)
        self.assertEqual((self.root / "state.enc").read_bytes(), state)

        self.configure(self.config, title="Revised", problems=[2], letters=["D"])
        self.config.with_name("contest.md").write_text("New rules", encoding="utf-8")
        self.configure(self.config.parent.parent / "3/contest.yml", frozen=False)
        latest = self.publish()
        self.assertEqual(latest["contests"][0]["title"], "Revised")
        self.assertNotEqual(latest["contests"][0]["reading"]["contest_md"], contests[0]["reading"]["contest_md"])
        self.assertEqual(latest["problems"][0]["sources"], [
            {"contest_id": 2, "letter": "A"}, {"contest_id": 3, "letter": "A"}])
        self.assertEqual(latest["problems"][1]["sources"][0], {"contest_id": 1, "letter": "D"})
        self.assertEqual(latest["contests"][2]["reading"]["problems"][0]["resources"],
                         latest["problems"][0]["reading"])

    def test_public_contest_checks_actual_snapshot_and_relocks(self):
        self.publish()
        self.configure(self.archives / "problems/1/problem.yml", public=True)
        self.configure(self.config, public=True, frozen=True, problems=[1])
        with self.assertRaisesRegex(BuildError, "non-public problem 2"):
            self.publish()
        self.configure(self.archives / "problems/2/problem.yml", public=True)
        index = self.publish()
        contest = index["contests"][0]
        self.assertNotIn("manifest", contest)
        self.assertEqual(len(contest["reading"]["problems"]), 2)
        for field in ("contest_password", "sol.md", "solution.cpp", "file_resources", DEMO_PASSWORD):
            self.assertNotIn(field, json.dumps(index))
        self.configure(self.config, public=False, contest_password="new-password")
        self.assertIn("manifest", self.publish()["contests"][0])

    def test_locked_material_hides_url_but_preserves_catalog_links(self):
        self.material(1, title="hidden material", url="https://example.org/secret", contests=[1])
        slides = self.material(2, type="slides", file="lesson.pdf", public=True, problems=[1,2])
        (slides / "lesson.pdf").write_bytes(b"lecture")
        lesson = self.material(3, file="lesson.md", problems=[1], public=True)
        (lesson / "lesson.md").write_text("![diagram](diagram.png)", encoding="utf-8")
        (lesson / "diagram.png").write_bytes(b"image")
        (lesson / "unrelated.md").write_text("private", encoding="utf-8")
        self.material(4, url="https://example.org/lecture", public=True)
        index = self.publish()
        self.assertEqual([m["id"] for m in index["materials"]], [4,3,2,1])
        self.assertEqual(index["materials"][-1]["title"], "hidden material")
        self.assertIn("manifest", index["materials"][-1])
        self.assertEqual(index["materials"][1]["problems"], [1])
        self.assertEqual(index["materials"][2]["problems"], [1,2])
        self.assertNotIn("unrelated", json.dumps(index))
        self.assertEqual(list(index["materials"][1]["attachments"]), ["diagram.png"])
        ref = index["materials"][2]["content"]
        self.assertEqual(decrypt_envelope(json.loads((self.data / ref["url"]).read_bytes()),
                                         base64.b64decode(ref["key"]), password_wrapped=False), b"lecture")
        pointer = json.loads((self.data / "admin.json").read_bytes())
        admin = json.loads(decrypt_envelope(json.loads((self.data / pointer["manifest"]).read_bytes()),
                                             b"fixture", password_wrapped=True))
        self.assertEqual(admin["materials"][-1]["url"], "https://example.org/secret")
        for path in self.data.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"example.org/secret", path.read_bytes())
        self.configure(slides / "resource.yml", public=False)
        self.assertNotIn("lesson.pdf", json.dumps(self.publish()))

    def test_standalone_lectures_sort_by_date(self):
        self.archives = self.root / "lessons only"
        for rid, day in [(1, "2026-09-24"), (2, "2025-10-25")]:
            folder = self.material(rid, file="slides.pdf", public=True, date=day)
            (folder / "slides.pdf").write_bytes(b"lecture")
        index = self.publish()
        self.assertFalse(index["problems"])
        self.assertFalse(index["contests"])
        self.assertEqual([m["id"] for m in index["materials"]], [1, 2])
        self.assertEqual(index["materials"][0]["size"], 7)
        self.assertEqual(index["materials"][0]["date"], "2026-09-24")

    def test_cpp_handout_follows_problem_and_contest_access(self):
        folder = self.archives / "problems/1"
        (folder / "attachments").mkdir()
        name = "attachments/sample_demo.cpp"
        payload = b"// handout\r\n"
        (folder / name).write_bytes(payload)
        (folder / "attachments/sample_draft.cpp").write_bytes(b"private")
        (folder / "statement.md").write_text(f"[sample_demo.cpp]({name})", encoding="utf-8")
        self.configure(self.config, problems=[1])
        index = self.publish()
        self.assertNotIn(name, json.dumps(index))

        def unlock(item, password):
            env = json.loads((self.data / item["manifest"]).read_bytes())
            return json.loads(decrypt_envelope(env, password.encode(), password_wrapped=True))

        problem = unlock(index["problems"][0], "problem-secret-1")
        contest = unlock(index["contests"][0], DEMO_PASSWORD)
        self.assertEqual(set(problem["attachments"]), {name})
        self.assertEqual(contest["problems"][0]["resources"]["attachments"], problem["attachments"])
        ref = problem["attachments"][name]
        env = json.loads((self.data / ref["url"]).read_bytes())
        self.assertEqual(decrypt_envelope(env, base64.b64decode(ref["key"]), password_wrapped=False), payload)
        self.configure(folder / "problem.yml", public=True)
        self.configure(self.config, public=True)
        index = self.publish()
        self.assertEqual(index["problems"][0]["reading"]["attachments"], problem["attachments"])
        self.assertEqual(index["contests"][0]["reading"]["problems"][0]["resources"]["attachments"],
                         problem["attachments"])
        self.assertNotIn("sample_draft.cpp", json.dumps(index))

    def test_public_assets_cannot_include_private_source(self):
        self.configure(self.archives / "problems/1/problem.yml", public=True)
        folder = self.archives / "problems/1"
        (folder / "backup.cpp").write_text("// private", encoding="utf-8")
        (folder / "statement.md").write_text("[source](backup.cpp)", encoding="utf-8")
        with self.assertRaisesRegex(BuildError, "public attachments"):
            self.publish()

    def test_unsafe_resources_rejected(self):
        for fields in ({"url": "https://example.org", "date": "2026-02-30"},
                       {"url": "https://example.org", "type": "solution"},
                       {"file": "../secret.md"}, {"url": "javascript:alert(1)"},
                       {"url": "https://example.org", "public": "false"},
                       {"url": "https://example.org", "problems": [99]},
                       {"file": "a.md", "url": "https://example.org"},
                       {"file": "answer.md"}, {"editorial": "solution.md", "problems": []}):
            with self.subTest(fields=fields):
                folder = self.material(1, **fields)
                (folder / "answer.md").write_text("[leak](resource.yml)", encoding="utf-8")
                with self.assertRaises(BuildError):
                    self.publish()

    def test_visibility_requires_boolean(self):
        for path in (self.config, self.archives / "problems/1/problem.yml"):
            self.configure(path, public="false")
            with self.assertRaisesRegex(BuildError, "public must"):
                scan_archives(self.archives)
            self.configure(path, public=False)

    def test_requires_sample_generator(self):
        (self.archives / "problems/1/gen_sample.sh").unlink()
        with self.assertRaisesRegex(BuildError, "gen_sample.sh"):
            scan_archives(self.archives)

    def test_statement_cannot_expose_generation_tools(self):
        folder = self.archives / "problems/1"
        for name in ("generator.cpp", "validator.cpp", "gen_common.sh"):
            with self.subTest(name=name):
                (folder / name).write_text("private", encoding="utf-8")
                (folder / "statement.md").write_text(f"[link]({name})", encoding="utf-8")
                with patch.dict(os.environ, BUILD_STATE_KEY=base64.b64encode(os.urandom(32)).decode(), ADMIN_PASSWORD="admin"):
                    with self.assertRaisesRegex(BuildError, "private tools"):
                        build(Namespace(archives=self.archives, site=self.root / "site", state=self.root / "state.enc",
                                        secrets=None, public_tags=False, encrypted_archive=None, refresh_contest=[]))

    def test_samples_require_complete_pairs(self):
        folder = self.archives / "problems/1/sample"
        folder.mkdir()
        with self.assertRaisesRegex(ValueError, "no sample pairs"):
            package_samples(self.archives, ["1"])
        (folder / "01.in").write_bytes(b"1 2")
        with self.assertRaisesRegex(ValueError, "01.ans"):
            package_samples(self.archives, ["1"])
        self.assertFalse((self.archives / "sample.zip").exists())

    def test_legacy_type_defaults_to_default(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "contests").mkdir()
            folder = root / "problems" / "4"
            folder.mkdir(parents=True)
            (folder / "problem.yml").write_text("title: Legacy\ntime_limit: 1\nmemory_limit: 1\ntags: []\nfile_io: ''\nproblem_password: test-only\n", encoding="utf-8")
            (folder / "statement.md").write_text("# Legacy", encoding="utf-8")
            (folder / "gen.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            (folder / "gen_sample.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            cfg = scan_archives(root)[0]["4"]
            self.assertEqual(cfg["type"], "default")

    def test_rejects_unknown_type(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "contests").mkdir()
            folder = root / "problems" / "4"
            folder.mkdir(parents=True)
            (folder / "problem.yml").write_text("title: Bad\ntype: nope\ntime_limit: 1\nmemory_limit: 1\ntags: []\nfile_io: ''\nproblem_password: test-only\n", encoding="utf-8")
            (folder / "statement.md").write_text("# Bad", encoding="utf-8")
            (folder / "gen.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            (folder / "gen_sample.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            with self.assertRaisesRegex(BuildError, "invalid type"):
                scan_archives(root)

    def test_contest_table_order_and_markdown_exclusions(self):
        problems, contests = scan_archives(self.archives)
        cfgs = [{"letter": letter(i), "config": problems[str(pid)],
                 "statement": (self.archives / "problems" / str(pid) / "statement.md").read_bytes()}
                for i, pid in enumerate(contests["1"]["problems"], 1)]
        cfgs[1]["config"]["memory_limit"] = 262656
        text = build_contest_markdown(contests["1"]["title"], "## Rules\nSafe", cfgs)
        self.assertIn("| 64 MB |", text)
        self.assertIn("| 256.5 MB |", text)
        self.assertNotIn(" KB |", text)
        self.assertLess(text.index("| A |"), text.index("| B |"))
        self.assertIn("stdin", text)
        self.assertIn("tree.in", text)
        self.assertIn("## B. Paths in a Tree", text)
        self.assertNotIn("内部备注", text)

    def test_markdown_fences_and_heading_depth(self):
        fence = "~~~~text\n## code\n~~~\n# still code\n~~~~"
        source = "# Title\n\n## C#\n### Sample\n###### Detail\n" + fence
        self.assertEqual(adjust_statement_headings(source, "Title"),
                         "### C#\n#### Sample\n###### Detail\n" + fence)

    def test_solutions_follow_contest_and_filename_order(self):
        entries = [{"letter": letter(i), "problem_id": pid, "config": {"title": pid}}
                   for i, pid in enumerate(["2", "1"], 1)]
        docs = {"1": {}, "2": {"02.md": "## 第二种", "01.md": "# 第一种\n## 分析\n![图](a.png)"}}
        result = build_solutions("比赛", entries, docs)
        self.assertEqual(result, "# 比赛 题解汇总\n\n## A. 2\n\n### 第一种\n#### 分析\n"
                         "![图](problems/A/editorials/a.png)\n\n### 02\n\n#### 第二种\n\n"
                         "## B. 1\n\n暂无题解。\n")

    def test_rebuild_in_admin_package(self):
        for name in ("sample", "data"):
            generated = self.archives / "problems/1" / name
            generated.mkdir()
            (generated / "ignored.in").write_bytes(b"generated")
        folder = self.archives / "problems/1/editorials"
        folder.mkdir()
        (folder / "solution.md").write_text("# 方法一\n## 思路\nprivate solution", encoding="utf-8")
        site = self.root / "site"
        args = Namespace(archives=self.archives, site=site, state=self.root / "state.enc", secrets=None,
                         public_tags=True, encrypted_archive=None, refresh_contest=[], html_site=None)
        with patch.dict(os.environ, BUILD_STATE_KEY=base64.b64encode(os.urandom(32)).decode(), ADMIN_PASSWORD="admin"):
            build(args)
        data = site / "data"

        def manifest(url, password):
            return json.loads(decrypt_envelope(json.loads((data / url).read_bytes()),
                                               password.encode(), password_wrapped=True))

        def unpack(ref):
            return decrypt_envelope(json.loads((data / ref["url"]).read_bytes()),
                                    base64.b64decode(ref["key"]), password_wrapped=False)

        index = json.loads((data / "index.json").read_bytes())
        admin = manifest(json.loads((data / "admin.json").read_bytes())["manifest"], "admin")
        student = manifest(index["contests"][0]["manifest"], DEMO_PASSWORD)
        c = admin["contests"]["1"]
        package = self.root / "package"

        def extract(dest, refs):
            for name, ref in refs.items():
                path = dest / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(unpack(ref))

        extract(package, c["files_resources"])
        for item in c["problems"]:
            extract(package / "problems" / item["letter"],
                    admin["problems"][str(item["problem_id"])]["file_resources"])
        self.assertNotIn(b"problem_password", (package / "problems/A/problem.yml").read_bytes())
        self.assertNotIn(b"problem-secret-", (package / "problems/A/problem.yml").read_bytes())
        solutions = (package / "sol.md").read_bytes()
        self.assertNotIn("gen_sample.sh", json.dumps(student))
        self.assertTrue((package / "problems/A/gen_sample.sh").is_file())
        self.assertFalse((package / "problems/A/sample").exists())
        self.assertFalse((package / "problems/A/data").exists())
        self.assertIn("bash gen_sample.sh", (package / "build.sh").read_text())
        self.assertIn(b"private solution", solutions)
        self.assertNotIn("sol.md", json.dumps(student))
        self.assertNotIn(c["files_resources"]["sol.md"]["key"], json.dumps(student))
        statement = unpack(student["statement"])
        self.assertNotIn(b"private solution", statement)
        self.assertEqual((package / "statement.md").read_bytes(), statement)
        (package / "statement.md").unlink()
        (package / "sol.md").unlink()
        subprocess.run([sys.executable, str(package / "rebuild_statement.py")], cwd=self.root, check=True)
        self.assertEqual((package / "statement.md").read_bytes(), statement)
        self.assertEqual((package / "sol.md").read_bytes(), solutions)
        self.assertFalse((package / "sample.zip").exists())
        for label in ("A", "B"):
            sample = package / "problems" / label / "sample"
            sample.mkdir()
            (sample / "01.in").write_bytes(label.encode())
            (sample / "01.ans").write_bytes(b"answer")
            (sample / "private.cpp").write_bytes(b"private")
        subprocess.run([sys.executable, str(package / "rebuild_statement.py"), "--samples"], check=True)
        with zipfile.ZipFile(package / "sample.zip") as z:
            self.assertEqual(set(z.namelist()), {"A/01.in", "A/01.ans", "B/01.in", "B/01.ans"})
            self.assertEqual(z.read("B/01.in"), b"B")

    def test_original_letter_for_partial_contest(self):
        self.configure(self.config, problems=[1], letters=["B"])
        contest = self.publish()["contests"][0]
        envelope = json.loads((self.data / contest["manifest"]).read_bytes())
        reading = json.loads(decrypt_envelope(envelope, DEMO_PASSWORD.encode(), password_wrapped=True))
        self.assertEqual(reading["problems"][0]["letter"], "B")
        folder = self.config.parent
        (folder / "problems").mkdir()
        (self.archives / "problems/1").rename(folder / "problems/B")
        rebuild(folder)
        self.assertIn("## B. Sequence", (folder / "statement.md").read_text(encoding="utf-8"))
        self.assertIn("## B. Sequence", (folder / "sol.md").read_text(encoding="utf-8"))

    def test_numeric_contest_label_in_problem_sources(self):
        self.configure(self.config, problems=[2], letters=["1004"])
        problem = self.publish()["problems"][1]
        envelope = json.loads((self.data / problem["manifest"]).read_bytes())
        reading = json.loads(decrypt_envelope(envelope, b"problem-secret-2", password_wrapped=True))
        self.assertEqual(reading["sources"], [{"contest_id": 1, "letter": "1004"}])

    def test_letters_beyond_26(self):
        self.assertEqual([letter(n) for n in (1, 26, 27, 28, 52, 53)], ["A", "Z", "AA", "AB", "AZ", "BA"])

    def test_markdown_attachment_link_namespacing(self):
        from builder.build import namespace_markdown_assets
        rendered = namespace_markdown_assets("![tree](img/tree.png) [rules](rules.pdf) [external](https://example.org/x)", "contest-assets/")
        self.assertIn("![tree](contest-assets/img/tree.png)", rendered)
        self.assertIn("[rules](contest-assets/rules.pdf)", rendered)
        self.assertIn("[external](https://example.org/x)", rendered)

    def test_password_envelope_interop_and_tamper(self):
        password = "long random-like passphrase"
        envelope = password_envelope(b'{"scope":"contest"}', password)
        self.assertEqual(decrypt_envelope(envelope, password.encode(), password_wrapped=True), b'{"scope":"contest"}')
        with self.assertRaises(CryptoError):
            decrypt_envelope(envelope, b"wrong password", password_wrapped=True)
        envelope["cipher"]["ciphertext"] = envelope["cipher"]["ciphertext"][:-4] + "AAAA"
        with self.assertRaises(CryptoError):
            decrypt_envelope(envelope, password.encode(), password_wrapped=True)

    def test_resource_envelope_uses_webcrypto_empty_aad(self):
        key = os.urandom(32)
        content = b"read-only statement"
        envelope = resource_envelope(content, key)
        nonce = __import__("base64").b64decode(envelope["cipher"]["nonce"])
        ciphertext = __import__("base64").b64decode(envelope["cipher"]["ciphertext"])
        self.assertEqual(AESGCM(key).decrypt(nonce, ciphertext, None), content)

    def test_end_to_end_build_is_encrypted_and_password_scoped(self):
        admin_password, contest_password = "fixture-admin", DEMO_PASSWORD
        archives, site = self.archives, self.root / "site"
        secrets_file = self.root / "secrets.json"
        secrets_file.write_text(json.dumps({"admin_password": admin_password}), encoding="utf-8")
        archive = archives / ".training-state"
        archive.mkdir()
        (archive / "unexpected.txt").write_text("private", encoding="utf-8")
        args = Namespace(archives=archives, site=site, state=archive / "state.enc", secrets=secrets_file,
                         public_tags=False, encrypted_archive=None, refresh_contest=[], html_site=None)
        key = base64.b64encode(os.urandom(32)).decode("ascii")
        with patch.dict(os.environ, BUILD_STATE_KEY=key, ADMIN_PASSWORD=""):
            build(args)
            data = site / "data"
            index = json.loads((data / "index.json").read_text(encoding="utf-8"))
            self.assertFalse(any("tags" in item for item in index["problems"]))
            self.assertFalse(any(p.name == "statement.md" for p in data.rglob("*")))
            self.assertTrue((data / "admin.json").is_file())
            contest_env = json.loads((data / index["contests"][0]["manifest"]).read_text(encoding="utf-8"))
            contest_manifest = json.loads(decrypt_envelope(contest_env, contest_password.encode(), password_wrapped=True))
            self.assertEqual(contest_manifest["problems"][0]["letter"], "A")
            self.assertIn("attachments", contest_manifest["problems"][1]["resources"])
            # Freezing an existing contest keeps its last published statement.
            self.configure(self.config, frozen=True)
            contest_url = index["contests"][0]["manifest"]
            statement_path = archives / "problems" / "1" / "statement.md"
            original_statement = statement_path.read_text(encoding="utf-8")
            statement_path.write_text(original_statement + "\n\nchanged later\n", encoding="utf-8")
            args.site = self.root / "clean-runner"
            build(args)
            data = args.site / "data"
            self.assertFalse((data / "state.enc").exists())
            self.assertFalse((data / "unexpected.txt").exists())
            self.assertTrue((data / contest_manifest["problems"][0]["resources"]["statement"]["url"]).is_file())
            index_after = json.loads((data / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(index_after["contests"][0]["manifest"], contest_url)
            contest_env_after = json.loads((data / contest_url).read_text(encoding="utf-8"))
            self.assertEqual(json.loads(decrypt_envelope(contest_env_after, contest_password.encode(), password_wrapped=True)), contest_manifest)
            admin_pointer = json.loads((data / "admin.json").read_text(encoding="utf-8"))
            admin_env = json.loads((data / admin_pointer["manifest"]).read_text(encoding="utf-8"))
            admin_manifest = json.loads(decrypt_envelope(admin_env, admin_password.encode(), password_wrapped=True))
            self.assertIn("solution.cpp", admin_manifest["problems"]["1"]["files"])
            self.assertEqual(set(admin_manifest["tag_list"]), {"序列", "前缀和", "树", "深度优先搜索"})
            with self.assertRaises(CryptoError):
                decrypt_envelope(admin_env, contest_password.encode(), password_wrapped=True)

            admin_contest = admin_manifest["contests"]["1"]
            self.assertNotIn("contest_password", admin_contest["config"])
            config_ref = admin_contest["files_resources"]["contest.yml"]
            exported = decrypt_envelope(json.loads((data / config_ref["url"]).read_bytes()),
                                        base64.b64decode(config_ref["key"]), password_wrapped=False)
            self.assertEqual(yaml.safe_load(exported), {"title": "Training", "problems": [1, 2], "frozen": True})
            self.assertNotIn(contest_password, json.dumps(contest_manifest))
            for path in data.rglob("*"):
                if path.is_file():
                    self.assertNotIn(contest_password.encode(), path.read_bytes())

            cfg = yaml.safe_load(self.config.read_bytes())
            cfg["contest_password"] = "new-test-password"
            self.config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
            build(args)
            new_url = json.loads((data / "index.json").read_bytes())["contests"][0]["manifest"]
            self.assertNotEqual(new_url, contest_url)
            self.assertFalse((data / contest_url).exists())
            env = json.loads((data / new_url).read_bytes())
            with self.assertRaises(CryptoError):
                decrypt_envelope(env, contest_password.encode(), password_wrapped=True)
            self.assertEqual(json.loads(decrypt_envelope(env, b"new-test-password", password_wrapped=True)),
                             contest_manifest)
            args.refresh_contest = ["1"]
            build(args)
            self.assertNotEqual(json.loads((data / "index.json").read_bytes())["contests"][0]["manifest"], new_url)

    def test_contest_config_cannot_be_a_reading_attachment(self):
        self.config.with_name("contest.md").write_text("[config](./contest.yml)", encoding="utf-8")
        with patch.dict(os.environ, BUILD_STATE_KEY=base64.b64encode(os.urandom(32)).decode(), ADMIN_PASSWORD="admin"):
            with self.assertRaisesRegex(BuildError, "cannot link private"):
                build(Namespace(archives=self.archives, site=self.root / "site", state=self.root / "state.enc",
                                secrets=None, public_tags=False, encrypted_archive=None, refresh_contest=[]))

    def test_private_state_is_authenticated_and_preserves_snapshots(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.enc"
            key = os.urandom(32)
            state = {"version": 1, "resources": {"x": {"key": "not-public"}},
                     "manifests": {}, "contest_locks": {"1": {"manifest": {"statement": "v1"}}}}
            write_private_state(path, state, key)
            ciphertext = path.read_text(encoding="utf-8")
            self.assertNotIn("not-public", ciphertext)
            self.assertEqual(read_private_state(path, key)["contest_locks"]["1"]["manifest"]["statement"], "v1")
            with self.assertRaises(BuildError):
                read_private_state(path, os.urandom(32))


class SnapshotBranchTests(unittest.TestCase):
    script = Path(__file__).resolve().parents[1] / "builder/snapshot_branch.sh"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sources = self.root / "archives"
        self.remote = self.root / "private.git"
        make_archives(self.sources)
        self.git(self.root, "init", "--bare", "-b", "main", str(self.remote))
        self.git(self.sources, "init", "-b", "main")
        self.git(self.sources, "remote", "add", "origin", self.remote.as_uri())

    def git(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test",
                               "-c", "user.email=test@example.org", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def snapshots(self, run, action, *, success=True):
        runner = self.root / run
        runner.mkdir(exist_ok=True)
        result = subprocess.run(["bash", str(self.script), action], cwd=self.root,
                                env=dict(os.environ, RUNNER_TEMP=str(runner)),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return runner / "cp-archive-state" / ".training-state"

    def build_site(self, directory):
        site = self.root / directory.parent.name / "site"
        with patch.dict(os.environ, ADMIN_PASSWORD="fixture", BUILD_STATE_KEY=base64.b64encode(b"x"*32).decode()):
            build(Namespace(archives=self.sources, site=site, state=directory / "state.enc",
                            encrypted_archive=directory, secrets=None, public_tags=True,
                            refresh_contest=[], html_site=None))
        return json.loads((site / "data/index.json").read_bytes())

    def test_migrate_then_update_only_build_state(self):
        legacy = self.sources / ".training-state"
        # Each release uses a clean site directory and the same encrypted state key.
        first = self.build_site(legacy)
        self.git(self.sources, "add", ".training-state", "problems", "contests")
        self.git(self.sources, "commit", "-m", "Original site")
        self.git(self.sources, "push", "origin", "main")
        main = self.git(self.remote, "rev-parse", "main")
        state = self.snapshots("migration", "prepare")
        self.assertEqual(first, self.build_site(state))
        self.snapshots("migration", "publish")
        self.assertEqual(self.git(self.remote, "rev-parse", "main:.training-state"),
                         self.git(self.remote, "rev-parse", "build-state:.training-state"))
        self.assertEqual(self.git(self.remote, "ls-tree", "--name-only", "build-state"), ".training-state")
        self.assertEqual(self.git(self.remote, "rev-list", "--count", "build-state"), "1")

        (self.sources / "problems/1/statement.md").write_text("Revised", encoding="utf-8")
        updated = self.build_site(self.snapshots("update", "prepare"))
        self.assertNotEqual(updated, first)
        self.snapshots("update", "publish")
        self.assertEqual(self.build_site(self.snapshots("repeat", "prepare")), updated)
        self.snapshots("repeat", "publish")
        self.assertEqual(self.git(self.remote, "rev-list", "--count", "build-state"), "2")
        self.assertEqual(self.git(self.remote, "rev-parse", "main"), main)
        self.assertFalse(self.git(self.sources, "status", "--porcelain", "--", ".training-state"))

    def test_first_publish_and_missing_snapshot_guards(self):
        state = self.snapshots("initial", "prepare")
        self.assertFalse(state.exists())
        self.snapshots("initial", "publish", success=False)
        data = self.root / "pages-repo/data"
        data.mkdir(parents=True)
        (data / "index.json").write_text("{}")
        self.snapshots("missing", "prepare", success=False)
        self.build_site(state)
        self.snapshots("initial", "publish")
        self.assertTrue((self.snapshots("next", "prepare") / "state.enc").is_file())
        self.git(self.sources, "remote", "set-url", "origin", (self.root / "unavailable").as_uri())
        self.snapshots("offline", "prepare", success=False)

    def test_existing_invalid_branch_never_falls_back_to_main(self):
        legacy = self.sources / ".training-state"
        legacy.mkdir()
        (legacy / "state.enc").write_bytes(b"old snapshot")
        self.git(self.sources, "add", ".training-state", "problems")
        self.git(self.sources, "commit", "-m", "Source tree")
        self.git(self.sources, "push", "origin", "main:build-state")
        self.snapshots("wrong-branch", "prepare", success=False)


if __name__ == "__main__":
    unittest.main()
