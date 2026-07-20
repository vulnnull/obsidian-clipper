"""test_basic.py —— 关键纯函数回归测试（unittest 标准库，零依赖）。
跑：python3 scripts/test_basic.py
"""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vault  # noqa: E402
import images  # noqa: E402


class TestNormalizeURL(unittest.TestCase):
    def test_utm_removed(self):
        self.assertEqual(vault.normalize_url(
            "https://example.com/art?utm_source=x&utm_medium=y"),
            "https://example.com/art")

    def test_tracking_removed(self):
        self.assertEqual(vault.normalize_url(
            "https://example.com/?fbclid=a&gclid=b&id=1"),
            "https://example.com/?id=1")

    def test_fragment_removed(self):
        self.assertEqual(vault.normalize_url(
            "https://example.com/art#sec"), "https://example.com/art")

    def test_trailing_slash(self):
        self.assertEqual(vault.normalize_url(
            "https://example.com/art/"), "https://example.com/art")

    def test_host_lowercased(self):
        self.assertEqual(vault.normalize_url(
            "HTTPS://Example.COM/Art"), "https://example.com/Art")

    def test_combined(self):
        self.assertEqual(vault.normalize_url(
            "https://Example.COM/art/?utm_source=x&keep=1#frag"),
            "https://example.com/art?keep=1")


class TestSafeFilename(unittest.TestCase):
    def test_traversal(self):
        n = vault.safe_filename("../../../etc/passwd")
        self.assertNotIn("/", n)

    def test_too_long(self):
        n = vault.safe_filename("字" * 200)
        self.assertLessEqual(len(n), 80)

    def test_reserved(self):
        self.assertEqual(vault.safe_filename("CON"), "_CON")


class TestObsidianAttachFolder(unittest.TestCase):
    def test_reads_app_json(self):
        with tempfile.TemporaryDirectory() as d:
            obs = Path(d) / ".obsidian"
            obs.mkdir()
            (obs / "app.json").write_text(json.dumps(
                {"attachmentFolderPath": "MyAssets"}), encoding="utf-8")
            self.assertEqual(vault.read_obsidian_attach_folder(d), "MyAssets")

    def test_dot_current_returns_none(self):
        with tempfile.TemporaryDirectory() as d:
            obs = Path(d) / ".obsidian"
            obs.mkdir()
            (obs / "app.json").write_text(json.dumps(
                {"attachmentFolderPath": "./"}), encoding="utf-8")
            self.assertIsNone(vault.read_obsidian_attach_folder(d))

    def test_missing_returns_none(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(vault.read_obsidian_attach_folder(d))

    def test_resolve_priority(self):
        # cfg 显式 > app.json > 默认
        with tempfile.TemporaryDirectory() as d:
            obs = Path(d) / ".obsidian"
            obs.mkdir()
            (obs / "app.json").write_text(json.dumps(
                {"attachmentFolderPath": "ObsidianSet"}), encoding="utf-8")
            cfg = {"images": {"folder": ""}}
            self.assertEqual(vault.resolve_attach_folder(cfg, d), "ObsidianSet")
            cfg["images"]["folder"] = "Explicit"
            self.assertEqual(vault.resolve_attach_folder(cfg, d), "Explicit")


class TestResolveAttachPath(unittest.TestCase):
    def _cfg(self, layout):
        return {"images": {"folder": "attachments", "date_layout": layout}}

    def test_day(self):
        with tempfile.TemporaryDirectory() as d:
            p = vault.resolve_attach_path(self._cfg("day"), d)
            rel = p.relative_to(d)
            self.assertEqual(str(rel).count(os.sep), 3)  # attachments/Y/M/D
            self.assertTrue(rel.parts[0] == "attachments")

    def test_month(self):
        with tempfile.TemporaryDirectory() as d:
            p = vault.resolve_attach_path(self._cfg("month"), d)
            self.assertEqual(len(p.relative_to(d).parts), 3)  # attachments/Y/M

    def test_year(self):
        with tempfile.TemporaryDirectory() as d:
            p = vault.resolve_attach_path(self._cfg("year"), d)
            self.assertEqual(len(p.relative_to(d).parts), 2)  # attachments/Y

    def test_none(self):
        with tempfile.TemporaryDirectory() as d:
            p = vault.resolve_attach_path(self._cfg("none"), d)
            self.assertEqual(p.relative_to(d).as_posix(), "attachments")

    def test_subdir(self):
        cfg = {"images": {"folder": "attachments", "subdir": "image", "date_layout": "day"}}
        with tempfile.TemporaryDirectory() as d:
            p = vault.resolve_attach_path(cfg, d)
            rel = p.relative_to(d).as_posix()
            self.assertTrue(rel.startswith("attachments/image/"))
            self.assertEqual(len(rel.split("/")), 5)  # attachments/image/Y/M/D

    def test_subdir_multilevel(self):
        cfg = {"images": {"folder": "attachments", "subdir": "imgs/clip", "date_layout": "none"}}
        with tempfile.TemporaryDirectory() as d:
            p = vault.resolve_attach_path(cfg, d)
            self.assertEqual(p.relative_to(d).as_posix(), "attachments/imgs/clip")


class TestRenderTemplate(unittest.TestCase):
    def test_note_name(self):
        out = vault.render_template(
            "{noteName}", {"noteName": "我的标题", "tag": "x"})
        self.assertEqual(out, "我的标题")

    def test_date_note(self):
        out = vault.render_template(
            "{date}/{noteName}",
            {"date": "2026-07-19", "noteName": "标题"})
        self.assertEqual(out, "2026-07-19/标题")

    def test_yyyy_mm(self):
        out = vault.render_template("{YYYY}/{MM}", {"YYYY": "2026", "MM": "07"})
        self.assertEqual(out, "2026/07")

    def test_unknown_var_empty(self):
        out = vault.render_template("{tag}", {"tag": ""})
        self.assertEqual(out, "")

    def test_empty_template(self):
        self.assertEqual(vault.render_template("", {"noteName": "x"}), "")

    def test_img_prefix(self):
        out = vault.render_template(
            "img/{noteName}", {"noteName": "标题"})
        self.assertEqual(out, "img/标题")


class TestPathVars(unittest.TestCase):
    def test_site_extracted(self):
        v = vault.path_vars(title="标题", tag="AI", url="https://mp.weixin.qq.com/s/abc")
        self.assertEqual(v["noteName"], "标题")
        self.assertEqual(v["tag"], "AI")
        self.assertEqual(v["site"], "mp.weixin.qq.com")

    def test_www_stripped(self):
        v = vault.path_vars(url="https://www.example.com/x")
        self.assertEqual(v["site"], "example.com")

    def test_date_components(self):
        v = vault.path_vars()
        self.assertRegex(v["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertRegex(v["YYYY"], r"^\d{4}$")


class TestImageHelpers(unittest.TestCase):
    def test_should_skip(self):
        self.assertTrue(images._should_skip("data:image/png;base64,AAAA"))
        self.assertTrue(images._should_skip("./local.png"))
        self.assertTrue(images._should_skip(""))
        self.assertFalse(images._should_skip("https://x.com/a.png"))

    def test_referer_of(self):
        self.assertEqual(images._referer_of("https://mp.weixin.qq.com/s/abc"),
                         "https://mp.weixin.qq.com/")

    def test_guess_ext(self):
        self.assertEqual(images._guess_ext("https://x.com/a.jpeg"), ".jpg")
        self.assertEqual(images._guess_ext("https://x.com/a.png?x=1"), ".png")
        self.assertEqual(images._guess_ext("https://x.com/img", "image/webp"), ".webp")


if __name__ == "__main__":
    unittest.main(verbosity=2)
