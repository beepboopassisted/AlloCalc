# shortcut.py, Add To Start Menu: the Start menu shortcut (real ShellLink COM, written to a temp folder) and the
# StartMenu setting (a temp settings file). The real Start menu shortcut and the user's settings file are only
# read, and compared before and after every test.
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from src import settings
from src import shortcut as S


def real_state():
    # the real Start menu shortcut and the user's settings file (exists, size, time): never changed by a test
    out = []
    for f in (os.path.join(S.folder(), S.LNK), os.path.join(os.environ.get("LOCALAPPDATA", ""), "AlloCalc",
                                                             settings.FILE)):
        try:
            st = os.stat(f)
            out.append((st.st_size, st.st_mtime_ns))
        except OSError:
            out.append(None)
    return out


class AddToStartMenu(unittest.TestCase):
    def setUp(self):
        self.before = real_state()
        self.dir = tempfile.mkdtemp(prefix="alloc-shortcut-")
        self.lnk = os.path.join(self.dir, S.LNK)
        self.file = os.path.join(self.dir, settings.FILE)
        env = {k: v for k, v in os.environ.items() if k != settings.DATA_ENV}  # (not test mode: it may write)
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(S, "path", return_value=self.lnk),
                  mock.patch.object(settings, "path", return_value=self.file),
                  mock.patch.object(S, "_SHChangeNotify")):
            p.start()
            self.addCleanup(p.stop)
        settings.forget()
        self.addCleanup(settings.forget)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def tearDown(self):
        self.assertEqual(real_state(), self.before, "the real Start menu shortcut and the user's settings untouched")

    def stored(self):
        try:
            with open(self.file, encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return {}

    def test_this_python_s_pythonw_with_the_launch_flags_never_the_pyw(self):
        exe, args = S.target()
        self.assertEqual(os.path.basename(exe).lower(), "pythonw.exe")
        self.assertTrue(os.path.isabs(exe))
        self.assertEqual(args, f'-I -S -B "{S.LAUNCHER}"')
        self.assertTrue(S.set_enabled(True))
        got = S.read_link(self.lnk)
        self.assertEqual((os.path.normcase(got["exe"]), got["args"], os.path.normcase(got["work_dir"]), got["app_id"]),
                         (os.path.normcase(exe), args, os.path.normcase(S.REPO_DIR), "AlloCalc.App"))
        self.assertEqual(os.path.normcase(got["icon"]), os.path.normcase(S.ICON), "the Allosaurus icon")
        self.assertTrue(os.path.isfile(S.ICON))
        self.assertNotEqual(os.path.splitext(got["exe"])[1].lower(), ".pyw", "an app, not a document")
        self.assertTrue(S.is_current(S.target()))
        self.assertEqual(self.stored(), {"StartMenu": True})
        S._SHChangeNotify.assert_called()

    def test_else_pyw_from_path_with_minus_3(self):
        with mock.patch.object(S, "pythonw_command", return_value=None), \
                mock.patch.object(S, "on_path", return_value=r"C:\Windows\pyw.exe"):
            self.assertEqual(S.target(), (r"C:\Windows\pyw.exe", f'-3 -I -S -B "{S.LAUNCHER}"'))
            self.assertTrue(S.set_enabled(True))
            self.assertEqual(S.read_link(self.lnk)["args"], f'-3 -I -S -B "{S.LAUNCHER}"')
        self.assertFalse(S.is_current(S.target()), "pythonw back: outdated")

    def test_pyw_only_from_a_fixed_drive_on_path(self):
        good = os.path.join(self.dir, "py")
        os.makedirs(good)
        open(os.path.join(good, "pyw.exe"), "wb").close()
        rel = "py"  # (relative: never, even from the current folder)
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([rel, "C:py", r"\\server\share", good])}):
            self.assertEqual(os.path.normcase(S.on_path("pyw.exe")), os.path.normcase(os.path.join(good, "pyw.exe")))
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([rel, "C:py", r"\\server\share"])}):
            self.assertIsNone(S.on_path("pyw.exe"))
        with mock.patch.dict(os.environ, {"PATH": good}), mock.patch.object(S, "_GetDriveTypeW", return_value=4):
            self.assertIsNone(S.on_path("pyw.exe"), "a network drive: skipped")

    def test_nothing_that_runs_it_without_a_console_can_t_be_turned_on(self):
        with mock.patch.object(S, "pythonw_command", return_value=None), \
                mock.patch.object(S, "on_path", return_value=None):
            self.assertRaises(OSError, S.target)
            self.assertFalse(S.can_turn_on())
            self.assertFalse(S.set_enabled(True))
        self.assertFalse(os.path.exists(self.lnk))
        self.assertEqual(self.stored(), {}, "refused: the setting unchanged")

    def test_off_deletes_it_and_off_twice_is_fine(self):
        S.set_enabled(True)
        self.assertFalse(S.set_enabled(False))
        self.assertFalse(os.path.exists(self.lnk))
        self.assertEqual(self.stored(), {}, "off = the default: no file")
        self.assertFalse(S.set_enabled(False))

    def test_a_shortcut_that_can_t_be_written_shows_as_not_there(self):
        with mock.patch.object(S, "write_link", side_effect=OSError(5, "Access is denied")):
            self.assertFalse(S.set_enabled(True), "never raises: the box shows it isn't there")
        self.assertFalse(os.path.exists(self.lnk))

    def test_ensure_at_start_while_on(self):
        self.assertEqual(S.ensure(), "", "off: nothing")
        self.assertFalse(os.path.exists(self.lnk))
        settings.set("StartMenu", True)
        self.assertEqual(S.ensure(), "added", "on and missing: added")
        self.assertEqual(S.ensure(), "", "current: nothing")
        S.write_link(self.lnk, r"C:\Old\pythonw.exe", r'-I -S -B "C:\Old\AlloCalc.pyw"', r"C:\Old")
        self.assertEqual(S.ensure(), "updated", "the repo moved: rewritten")
        self.assertTrue(S.is_current(S.target()))
        with mock.patch.object(S, "ICON", r"C:\Old\app.ico"):
            S.create(S.target())
        self.assertFalse(S.is_current(S.target()), "another icon: outdated")
        self.assertEqual(S.ensure(), "updated")
        with mock.patch.object(S, "target", side_effect=OSError("none")):
            self.assertEqual(S.ensure(), "", "no target: left as it is, never raises")

    def test_paths_in_another_letter_case_are_current(self):
        exe, args = S.target()
        S.write_link(self.lnk, exe.upper(), args, S.REPO_DIR.lower())
        self.assertTrue(S.is_current((exe, args)))
        self.assertTrue(S.same_command(f'-I -S -B "{S.LAUNCHER.upper()}"', S.launcher_args()))
        self.assertFalse(S.same_command(f'-B "{S.LAUNCHER}"', S.launcher_args()))

    def test_test_mode_touches_nothing(self):
        with mock.patch.dict(os.environ, {settings.DATA_ENV: self.dir}):
            self.assertFalse(S.can_manage())
            self.assertFalse(S.set_enabled(True))
            settings.set("StartMenu", True)
            self.assertEqual(S.ensure(), "")
        self.assertFalse(os.path.exists(self.lnk))

    def test_the_real_path_is_in_the_user_s_start_menu(self):
        real = os.path.join(S.folder(), S.LNK)  # (what path() gives unpatched; only read)
        self.assertTrue(real.lower().endswith(r"\start menu\programs\allocalc.lnk"), real)


if __name__ == "__main__":
    unittest.main()
