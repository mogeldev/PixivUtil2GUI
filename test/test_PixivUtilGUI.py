import configparser
import os
import re
import tempfile
import unittest
from pathlib import Path

from PixivUtilGUI import (HERE, MODE_BY_CODE, build_command, impersonation_for, merged_settings, portable,
                          resolve_ffmpeg, resolve_irfanview)


class TestBuildCommand(unittest.TestCase):
    def test_cli_mode_with_ids_and_options(self):
        args, answers = build_command("1", {"ids": "123, 456 789", "sp": "2", "ep": "", "sketch": True})
        self.assertEqual(args, ["-s", "1", "-x", "--sp", "2", "--is", "--", "123", "456", "789"])
        self.assertEqual(answers, [])

    def test_tags_stay_one_argument_and_dash_tags_are_safe(self):
        args, _ = build_command("3", {"tags": "-R-18 cat", "tag_sort": "date"})
        self.assertEqual(args, ["-s", "3", "-x", "--tag_sort_order", "date", "--", "-R-18 cat"])

    def test_positional_check_becomes_y_n(self):
        args, _ = build_command("12", {"group": "42", "limit": "5", "external": True})
        self.assertEqual(args[-3:], ["42", "5", "y"])

    def test_stdin_mode(self):
        args, answers = build_command("16", {"rank_mode": "weekly", "rank_content": "manga", "rank_date": ""})
        self.assertEqual(args, ["-s", "16", "-x"])
        self.assertEqual(answers, ["weekly", "manga", "", "1", "0"])

    def test_menu_mode_types_code_first(self):
        args, answers = build_command("f6", {"ids": "a b", "page_from": "1", "page_to": "3"})
        self.assertEqual(args, ["-x"])
        self.assertEqual(answers, ["f6", "a,b", "1", "3"])

    def test_required_field(self):
        with self.assertRaises(ValueError):
            build_command("2", {"ids": "  "})

    def test_every_mode_builds_with_defaults(self):
        for code in MODE_BY_CODE:
            try:
                build_command(code, {"ids": "1", "member": "1", "tags": "a", "tags_csv": "a", "title": "a", "group": "1"})
            except ValueError as ex:
                self.fail(f"{code}: {ex}")


class TestImpersonation(unittest.TestCase):
    TARGETS = ["chrome120", "chrome131", "chrome136", "chrome99_android", "firefox135", "edge101"]

    def test_picks_newest_target_not_newer_than_browser(self):
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0"
        self.assertEqual(impersonation_for(ua, self.TARGETS), "chrome131")

    def test_falls_back_to_oldest_or_generic(self):
        self.assertEqual(impersonation_for("Chrome/90.0", self.TARGETS), "chrome120")
        self.assertEqual(impersonation_for("Firefox/140", self.TARGETS), "chrome")


class TestPaths(unittest.TestCase):
    def test_portable_is_relative_inside_app_folder_only(self):
        self.assertEqual(portable(HERE / "tools" / "ffmpeg"), os.path.join("tools", "ffmpeg"))
        outside = Path(tempfile.gettempdir()).resolve()
        if HERE not in outside.parents:
            self.assertEqual(portable(outside), str(outside))

    def test_resolve_tools(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            rel = portable(tmp)
            self.assertIsNone(resolve_irfanview(rel))
            Path(tmp, "i_view64.exe").touch()
            self.assertEqual(resolve_irfanview(rel), str(Path(tmp, "i_view64.exe")))
            self.assertIsNone(resolve_ffmpeg(os.path.join(rel, "ffmpeg.exe")))
            Path(tmp, "ffmpeg.exe").touch()
            self.assertEqual(resolve_ffmpeg(f'"{os.path.join(rel, "ffmpeg.exe")}"'), str(Path(tmp, "ffmpeg.exe")))
        self.assertIsNone(resolve_ffmpeg("  "))


class TestHelp(unittest.TestCase):
    def test_everything_has_help(self):
        from PixivUtilGUI import FIELDS
        from PixivUtilGUIHelp import EXTRA_SETTING_HELP, FIELD_HELP, MODE_HELP, readme_setting_help
        docs = readme_setting_help((HERE / "README.md").read_text(encoding="utf-8"))
        options = re.findall(r'ConfigItem\(\s*"\w+",\s*"(\w+)"', (HERE / "common" / "PixivConfig.py").read_text(encoding="utf-8"))
        self.assertEqual([o for o in options if o.lower() not in docs and o not in EXTRA_SETTING_HELP], [])
        self.assertEqual(set(FIELDS) - set(FIELD_HELP), set())
        self.assertEqual(set(MODE_BY_CODE) - set(MODE_HELP), set())

    def test_readme_parsing_stays_in_config_section(self):
        from PixivUtilGUIHelp import readme_setting_help
        docs = readme_setting_help("x\n## [Settings]\n- rootDirectory\n\n  Where images go.\n"
                                   "- filenameFormat\n\n  See Filename Format Syntax.\n"
                                   "# Filename Format Syntax\n%title% the title\n# Credits\n- someone\n\n  thanks\n")
        self.assertEqual(docs["rootdirectory"], "Where images go.")
        self.assertIn("%title% the title", docs["filenameformat"])
        self.assertNotIn("someone", docs)


class TestMergedSettings(unittest.TestCase):
    class Item:
        def __init__(self, section, option):
            self.section, self.option = section, option

    def test_outside_changes_survive_and_gui_changes_win(self):
        cookie, avatar, root = (self.Item("Authentication", "cookieFanbox"), self.Item("Settings", "downloadAvatar"),
                                self.Item("Settings", "rootDirectory"))
        loaded = {"cookieFanbox": "", "downloadAvatar": False, "rootDirectory": "."}
        gui = {"cookieFanbox": "", "downloadAvatar": True, "rootDirectory": "D:\\Pixiv"}
        current = configparser.RawConfigParser()
        current.read_string("[Authentication]\ncookieFanbox = NEW\n[Settings]\nrootDirectory = E:\\Other\n")
        merged = merged_settings([cookie, avatar, root], gui, loaded, current)
        self.assertEqual(merged[cookie], "NEW")          # PixivUtil2 refreshed it, GUI did not touch it
        self.assertEqual(merged[avatar], True)           # changed in the GUI, missing from the file
        self.assertEqual(merged[root], "D:\\Pixiv")     # changed in both: the GUI edit wins


if __name__ == "__main__":
    unittest.main()
