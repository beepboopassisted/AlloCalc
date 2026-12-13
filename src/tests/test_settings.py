# settings.py: settings.json in the data folder (a test's own here), only non-defaults, atomic, damaged = defaults
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from src import settings as S


class Settings(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="alloc-test-")
        env = mock.patch.dict(os.environ, {S.DATA_ENV: self.data})
        env.start()
        self.addCleanup(env.stop)
        S.forget()
        self.addCleanup(S.forget)
        self.addCleanup(shutil.rmtree, self.data, True)

    def file(self) -> str:
        return os.path.join(self.data, S.FILE)

    def write(self, text: str, encoding="utf-8") -> None:
        with open(self.file(), "w", encoding=encoding) as fh:
            fh.write(text)
        S.forget()

    def test_another_window_s_change_is_kept(self):
        # (code review: two AlloCalc windows; each wrote its whole stale copy back, undoing the other's change) a set
        # merges its one key into what the file holds now; this window's own values stay as it read them
        self.assertEqual(S.get("Theme"), "dark")
        with open(self.file(), "w", encoding="utf-8") as fh:
            json.dump({"Theme": "light"}, fh)  # (the other window: Light)
        self.assertTrue(S.set("MaxCalcs", 4))
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"Theme": "light", "MaxCalcs": 4})
        self.assertEqual((S.get("Theme"), S.get("MaxCalcs")), ("dark", 4), "this window's view: its own")
        self.assertFalse(S.set("Theme", "light"), "the file holds it already: nothing written")
        self.assertEqual(S.get("Theme"), "light")
        self.assertTrue(S.set("Theme", "dark"), "back to the default: written (the file holds light)")
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"MaxCalcs": 4})

    def test_the_folder(self):
        self.assertEqual(S.folder(), self.data)
        with mock.patch.dict(os.environ, {S.DATA_ENV: "", "LOCALAPPDATA": r"C:\Users\x\AppData\Local"}):
            self.assertEqual(S.folder(), r"C:\Users\x\AppData\Local\AlloCalc")

    def test_dark_by_default_no_file(self):
        self.assertEqual(S.get("Theme"), "dark")
        self.assertIs(S.get("StartMenu"), False, "Add To Start Menu off by default")
        self.assertEqual((S.get("MaxCalcs"), S.get("TwoRows")), (8, True), "8 calculators in two rows")
        self.assertFalse(os.path.exists(self.file()))

    def test_max_calculators_a_whole_number_1_to_20_two_rows_a_bool(self):
        for good in (1, 4, 20):
            S.set("MaxCalcs", good)
            self.assertEqual(S.get("MaxCalcs"), good)
        for bad in (0, 21, -3, 5.0, "5", True, None):
            self.assertFalse(S.set("MaxCalcs", bad), repr(bad))
        self.assertEqual(S.get("MaxCalcs"), 20)
        self.assertTrue(S.set("TwoRows", False))
        self.assertFalse(S.set("TwoRows", 0))
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"MaxCalcs": 20, "TwoRows": False})
        self.write('{"MaxCalcs": 99, "TwoRows": "no"}')
        self.assertEqual((S.get("MaxCalcs"), S.get("TwoRows")), (8, True), "bad values: the defaults")

    def test_start_menu_true_or_false_only(self):
        self.assertTrue(S.set("StartMenu", True))
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"StartMenu": True})
        self.assertFalse(S.set("StartMenu", 1), "not a bool")
        self.assertFalse(S.set("StartMenu", "yes"))
        S.forget()
        self.assertIs(S.get("StartMenu"), True)
        self.write('{"StartMenu": "yes", "Theme": "light"}')
        self.assertIs(S.get("StartMenu"), False, "a bad value: the default")
        self.assertEqual(S.get("Theme"), "light", "the good one kept")

    def test_only_what_differs_is_written_and_read_back(self):
        self.assertTrue(S.set("Theme", "light"))
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"Theme": "light"})
        self.assertFalse(S.set("Theme", "light"), "unchanged: no write")
        S.forget()
        self.assertEqual(S.get("Theme"), "light")
        self.assertTrue(S.set("Theme", "contrast"))
        S.forget()
        self.assertEqual(S.get("Theme"), "contrast")
        self.assertTrue(S.set("Theme", "dark"))
        self.assertFalse(os.path.exists(self.file()), "all defaults: no file")
        self.assertEqual(os.listdir(self.data), [], "no .tmp left")

    def test_bad_values_and_files_are_the_defaults(self):
        self.assertFalse(S.set("Theme", "pink"))
        self.assertFalse(S.set("Other", 1))
        self.assertEqual(S.get("Theme"), "dark")
        for text in ("not json", "[1, 2]", '{"Theme": "pink"}', '{"Theme": 3}', ""):
            self.write(text)
            self.assertEqual(S.get("Theme"), "dark", text)

    def test_a_bom_and_unknown_keys(self):
        self.write('{"Theme": "light", "Old": true}', encoding="utf-8-sig")
        self.assertEqual(S.get("Theme"), "light")
        S.set("Theme", "dark")
        S.set("Theme", "light")
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"Theme": "light"}, "unknown keys dropped by the next write")

    def test_a_folder_that_cant_be_written_keeps_the_value_for_this_run(self):
        with mock.patch.object(S.os, "replace", side_effect=PermissionError(5, "Access is denied")):
            self.assertFalse(S.set("Theme", "light"))
        self.assertEqual(S.get("Theme"), "light")

    def test_a_failed_write_goes_in_with_the_next(self):
        # (code review: the next write, built from the file, dropped the value a failed one kept: Dark at next start)
        with mock.patch.object(S.os, "replace", side_effect=PermissionError(5, "Access is denied")):
            self.assertFalse(S.set("Theme", "light"))
            self.assertFalse(S.set("Theme", "contrast"), "failed again: the newer one kept")
        self.assertTrue(S.set("MaxCalcs", 4))
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"Theme": "contrast", "MaxCalcs": 4})
        self.assertTrue(S.set("MaxCalcs", 6))
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"Theme": "contrast", "MaxCalcs": 6}, "written: no longer carried")


if __name__ == "__main__":
    unittest.main()
