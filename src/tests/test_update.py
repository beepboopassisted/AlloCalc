# Check For Updates (ported from DisplayDesktop's tests): versions compared, GitHub's answer read, what the dialog
# says and offers, Update Now's steps. No test touches the network (https_get is replaced), the windows stay hidden
# (withdrawn), every test with an App has its own data folder.
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest import mock

from src import app as A
from src import settings, update

ZIP = "https://github.com/beepboopassisted/AlloCalc/releases/download/1.0.9/AlloCalc-1.0.9.zip"


def release(tag="1.0.9", assets=None, page="https://github.com/beepboopassisted/AlloCalc/releases/tag/1.0.9"):
    if assets is None:
        assets = [{"name": "AlloCalc-1.0.9.zip", "browser_download_url": ZIP}]
    return {"tag_name": tag, "assets": assets, "html_url": page}


class Versions(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(update.parse("1.0.5"), (1, 0, 5))
        self.assertEqual(update.parse("v2.10.0"), (2, 10, 0))
        for bad in ("", "1..2", "1.0.x", "latest", None, 5, "1.0.５", " "):
            self.assertIsNone(update.parse(bad), bad)

    def test_compare(self):
        self.assertEqual(update.compare("1.0.5", "1.0.6"), update.NEWER)
        self.assertEqual(update.compare("1.0.9", "1.0.10"), update.NEWER, "numbers, not text")
        self.assertEqual(update.compare("1.0.5", "1.0.5"), update.SAME)
        self.assertEqual(update.compare("1.0", "1.0.0"), update.SAME)
        self.assertEqual(update.compare("1.0.5", "1.0.4"), update.OLDER)
        self.assertEqual(update.compare("2.0.0", "1.9.9"), update.OLDER)
        with self.assertRaises(ValueError):
            update.compare("1.0.5", "nightly")


class Answer(unittest.TestCase):
    def test_the_zip_of_the_release(self):
        self.assertEqual(update.from_release(release()), update.Latest("1.0.9", ZIP))

    def test_without_its_zip_the_release_page(self):
        r = update.from_release(release(assets=[{"name": "other.zip", "browser_download_url": ZIP}]))
        self.assertEqual(r.url, "https://github.com/beepboopassisted/AlloCalc/releases/tag/1.0.9")
        r = update.from_release(release(assets=[], page="https://elsewhere.example/x"))
        self.assertEqual(r.url, "https://github.com/beepboopassisted/AlloCalc/releases/latest",
                         "only ever a github.com link")

    def test_not_a_release(self):
        for bad in ([], "x", {"tag_name": "nightly"}, {"message": "Not Found"}):
            with self.assertRaises(ValueError):
                update.from_release(bad)

    def test_the_zip_s_size_is_kept(self):
        r = release()
        r["assets"][0]["size"] = 795000
        self.assertEqual(update.from_release(r).size, 795000)
        r["assets"][0]["size"] = "big"
        self.assertEqual(update.from_release(r).size, 0, "unknown")
        self.assertEqual(update.zip_url("1.0.9"), ZIP)

    def test_fetch_asks_github_once_with_a_timeout(self):
        seen = []

        def get(host, path, agent, headers, timeout, *limit):
            seen.append((host, path, agent, headers, timeout))
            return 200, json.dumps(release()).encode()
        with mock.patch.object(update, "https_get", get):
            self.assertEqual(update.fetch(), update.Latest("1.0.9", ZIP))
        from src import __version__
        self.assertEqual(seen, [("api.github.com", "/repos/beepboopassisted/AlloCalc/releases/latest",
                                 f"AlloCalc/{__version__}", "Accept: application/vnd.github+json",
                                 update.TIMEOUT_S)], "the app and its version only")

    def test_fetch_errors(self):
        with mock.patch.object(update, "https_get", side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                update.fetch()
        with mock.patch.object(update, "https_get", return_value=(200, b"<html>")):
            with self.assertRaises(ValueError):
                update.fetch()
        with mock.patch.object(update, "https_get", return_value=(404, b"{}")):
            with self.assertRaisesRegex(OSError, "HTTP 404"):
                update.fetch()

    def test_download(self):
        with mock.patch.object(update, "https_get", return_value=(200, b"zip")) as get:
            self.assertEqual(update.download(ZIP, limit=10), b"zip")
        host, path = get.call_args.args[:2]
        self.assertEqual((host, path), ("github.com", ZIP[len("https://github.com"):]))
        with self.assertRaisesRegex(OSError, "https"):
            update.download("http://github.com/x.zip")
        with mock.patch.object(update, "https_get", return_value=(404, b"")), self.assertRaises(OSError):
            update.download(ZIP)
        with mock.patch.object(update, "https_get", return_value=(200, b"x" * 11)), \
                self.assertRaisesRegex(OSError, "too large"):
            update.download(ZIP, limit=10)

    def test_https_is_windows_own_never_python_s_ssl(self):
        # (WinHTTP checks certificates like the browser; Python's ssl failed now and then on this very request)
        import inspect
        src = inspect.getsource(update)
        self.assertNotIn("urllib", src)
        self.assertNotIn("import ssl", src)
        self.assertIn('ctypes.WinDLL("winhttp"', src)

    def test_winhttp_errors_have_words(self):
        with mock.patch("ctypes.get_last_error", return_value=12007):
            exc = update._failed("send")
        self.assertEqual((exc.errno, exc.strerror), (12007, "the server name can't be resolved (offline?) (send)"))
        with mock.patch("ctypes.get_last_error", return_value=12345):
            self.assertEqual(update._failed("read").strerror, "network error 12345 (read)")


class Outcome(unittest.TestCase):
    def outcome(self, current, result):
        from src.update_window import outcome
        return outcome(current, result)

    def test_a_newer_release(self):
        text, button, warn = self.outcome("1.0.5", update.Latest("1.0.9", ZIP))
        self.assertEqual(text, "A newer version is available: 1.0.9\n\nYou have 1.0.5.")
        self.assertEqual((button, warn), (True, False))

    def test_the_same_version(self):
        text, button, warn = self.outcome("1.0.5", update.Latest("1.0.5", ZIP))
        self.assertEqual(text, "You are on the latest: 1.0.5")
        self.assertEqual((button, warn), (False, False), "the button greyed")

    def test_a_version_newer_than_the_latest_release(self):
        text, button, warn = self.outcome("1.0.5", update.Latest("1.0.4", ZIP))
        self.assertEqual(text, "Your version (1.0.5) is newer than the latest version (1.0.4).  Your version is "
                               "corrupt.  Download the latest and replace this one.")
        self.assertEqual((button, warn), (True, True))

    def test_no_answer(self):
        offline = OSError(12007, "the server name can't be resolved (offline?) (send)")
        text, button, warn = self.outcome("1.0.5", offline)
        self.assertEqual(text, "Couldn't check for updates: the server name can't be resolved (offline?) (send)")
        self.assertEqual((button, warn), (False, True))
        text, button, _ = self.outcome("1.0.5", ValueError("not a version: 'nightly'"))
        self.assertEqual((text, button), ("Couldn't check for updates: not a version: 'nightly'", False))
        text, _, _ = self.outcome("1.0.5", OSError("GitHub answered HTTP 404"))
        self.assertEqual(text, "Couldn't check for updates: GitHub answered HTTP 404", "no release yet")


class Dialog(unittest.TestCase):
    # the real window (hidden), a fake check
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="alloc-update-")
        env = mock.patch.dict(os.environ, {settings.DATA_ENV: self.data})
        env.start()
        self.addCleanup(env.stop)
        settings.forget()
        self.addCleanup(settings.forget)
        self.addCleanup(shutil.rmtree, self.data, True)
        self.addCleanup(setattr, A, "T", A.THEMES["dark"])
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        # (the user's own AlloCalc from this folder may be running: Update Now's check sees none here)
        others = mock.patch.object(A, "other_copies", return_value=False)
        others.start()
        self.addCleanup(others.stop)
        self.app = A.App(self.root, show=False)
        self.settings_win = self.app.open_settings()

    def open(self, result, can_update=True):
        from src import update_window as UW

        def fetch():
            if isinstance(result, BaseException):
                raise result
            return result
        w = UW.UpdateWindow(self.app, self.settings_win.win, fetch=fetch, can_update=can_update)
        self.app.update_window = w
        self.wait(w.checked)
        return w

    def wait(self, event, seconds=10):
        end = time.monotonic() + seconds
        while not event.is_set() and time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(event.is_set(), "done in time")

    def test_a_newer_release_offers_update_now(self):
        w = self.open(update.Latest("9.9.9", ZIP))
        self.assertEqual(w.win.title(), "Check For Updates")
        self.assertEqual(w.link.cget("text"), f"AlloCalc {A.__version__}")
        self.assertIn("A newer version is available: 9.9.9", w.text.cget("text"))
        self.assertEqual((w.button.cget("text"), w.button.cget("state")), ("Update Now", "normal"))
        self.assertEqual(w.icon.cget("text"), self.app.status_icon[1][0], "the info icon")

    def test_without_a_way_to_update_itself_download_latest(self):
        from src import selfupdate
        with mock.patch.object(selfupdate, "mode", return_value=(None, "its folder can't be written")):
            w = self.open(update.Latest("9.9.9", ZIP), can_update=None)
        self.assertEqual((w.button.cget("text"), w.button.cget("state")), ("Download Latest", "normal"))
        from src import update_window as UW
        with mock.patch.object(UW.os, "startfile") as start:
            w.press()
        start.assert_called_once_with(ZIP)

    def test_the_same_version_and_no_answer_grey_the_button(self):
        w = self.open(update.Latest(A.__version__, ZIP))
        self.assertEqual((w.text.cget("text"), w.button.cget("state")),
                         (f"You are on the latest: {A.__version__}", "disabled"))
        w.close()
        w = self.open(OSError(12007, "the server name can't be resolved (offline?) (send)"))
        self.assertEqual(w.text.cget("text"),
                         "Couldn't check for updates: the server name can't be resolved (offline?) (send)")
        self.assertEqual((w.button.cget("state"), w.icon.cget("text")), ("disabled", self.app.status_icon[1][1]))
        w.press()  # (nothing to do)

    def test_download_latest_opens_only_a_github_link(self):
        from src import update_window as UW
        w = self.open(update.Latest("9.9.9", ZIP), can_update=False)
        with mock.patch.object(UW.os, "startfile") as start:
            for url in (ZIP, "https://elsewhere.example/x.zip", ""):
                w._latest = update.Latest("9.9.9", url)
                w.download()
            w._latest = None
            w.download()
            w.open_page()
        self.assertEqual([c.args[0] for c in start.call_args_list],
                         [ZIP, "https://github.com/beepboopassisted/AlloCalc"])

    def test_update_now_prepares_then_starts_the_helper_and_quits(self):
        from src import selfupdate
        w = self.open(update.Latest("9.9.9", ZIP))
        stage = os.path.join(self.data, ".update")
        with mock.patch.object(selfupdate, "prepare", return_value=stage) as prepare, \
                mock.patch.object(selfupdate, "start") as start:
            w.press()
            self.assertEqual(w.button.cget("state"), "disabled", "greyed while it downloads")
            self.wait(w.prepared)
        prepare.assert_called_once()
        self.assertEqual(prepare.call_args.args, (update.Latest("9.9.9", ZIP),))
        self.assertEqual(prepare.call_args.kwargs["how"], "files")
        self.assertTrue(callable(prepare.call_args.kwargs["log"]), "its log")
        self.assertEqual(start.call_args.args, (stage, self.app.quit))
        self.assertIn("hwnd", start.call_args.kwargs)
        self.assertEqual(w.text.cget("text"), "Restarting to finish the update to 9.9.9...")

    def test_update_now_shows_its_log(self):
        # (user's: a scrollable log of exactly what the update does, so a failed one can be debugged) under the text
        # from the click: the download's lines as they come, then start's; read-only, scrollable; a dialog opened
        # again during the download shows it all
        from src import selfupdate
        w = self.open(update.Latest("9.9.9", ZIP))
        self.assertEqual(w.log_frame.winfo_manager(), "", "none before")
        stage = os.path.join(self.data, ".update")
        go = threading.Event()

        def prepare(latest, how, log=None):
            log("12:00:00  downloading the zip")
            go.wait(10)
            log("12:00:01  unpacked src/app.py")
            os.makedirs(stage, exist_ok=True)
            return stage

        def start(stage, quit_app, hwnd=0, log=None):
            log("12:00:02  starting the helper")
        with mock.patch.object(selfupdate, "prepare", side_effect=prepare), \
                mock.patch.object(selfupdate, "start", side_effect=start):
            w.press()
            self.assertEqual(w.log_frame.winfo_manager(), "pack", "shown at the click")
            end = time.monotonic() + 5
            while "downloading" not in w.log_text() and time.monotonic() < end:
                self.root.update()
                time.sleep(0.01)
            self.assertEqual(w.log_text(), "12:00:00  downloading the zip\n", "as it comes")
            w.close()
            w = self.open(update.Latest("9.9.9", ZIP))
            w.press()
            go.set()
            self.wait(w.prepared)
        self.assertEqual(w.log_text(), "12:00:00  downloading the zip\n12:00:01  unpacked src/app.py\n"
                                       "12:00:02  starting the helper\n")
        self.assertEqual(w.log.cget("state"), "disabled", "read-only")
        self.assertTrue(w.log.cget("yscrollcommand"), "a scrollbar")

    def test_not_while_another_copy_runs(self):
        # (code review: the files were swapped under a second window of the same folder, which then loaded new modules
        # into its old code) Update Now says so and does nothing; the button stays for another try
        from src import selfupdate
        w = self.open(update.Latest("9.9.9", ZIP))
        with mock.patch.object(A, "other_copies", return_value=True), \
                mock.patch.object(selfupdate, "prepare") as prepare:
            w.press()
        prepare.assert_not_called()
        self.assertEqual(w.text.cget("text"), "Another AlloCalc window is open. Close it, then click Update Now again.")
        self.assertEqual((w.button.cget("state"), w.icon.cget("text")), ("normal", self.app.status_icon[1][1]))

    def test_closed_while_checking_no_error(self):
        # (code review: its poll was scheduled on the dialog; closed while checking, the pending call's command went
        # with it: "invalid command name" in Tk's Application Error box) Tk's background errors caught here
        from src import update_window as UW
        errors = []
        self.root.tk.call("interp", "bgerror", "", self.root.register(lambda *a: errors.append(a)))
        go = threading.Event()

        def fetch():
            go.wait(10)
            return update.Latest("9.9.9", ZIP)
        w = UW.UpdateWindow(self.app, self.settings_win.win, fetch=fetch, can_update=True)
        self.app.update_window = w
        for _ in range(5):
            self.root.update()
            time.sleep(0.03)
        w.close()
        go.set()
        end = time.monotonic() + 0.6
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(errors, [])
        self.assertFalse(w.checked.is_set(), "closed: its answer never shown")

    def test_a_copy_started_during_the_download_stops_it(self):
        # (code review: checked only at the click; one started while it downloaded had its files swapped)
        from src import selfupdate
        w = self.open(update.Latest("9.9.9", ZIP))
        stage = tempfile.mkdtemp(prefix="alloc-stage-")
        with mock.patch.object(A, "other_copies", side_effect=[False, True]), \
                mock.patch.object(selfupdate, "prepare", return_value=stage), \
                mock.patch.object(selfupdate, "start") as start:
            w.press()
            self.wait(w.prepared)
        start.assert_not_called()
        self.assertFalse(os.path.exists(stage), "the download dropped")
        self.assertEqual(w.text.cget("text"), "Another AlloCalc window is open. Close it, then click Update Now again.")
        self.assertEqual(w.button.cget("state"), "normal")

    def test_closed_during_the_download_a_new_dialog_follows_it(self):
        # (code review: the download's thread went on unwatched and a reopened dialog's Update Now prepared the same
        # update folder again, both at once) one download; the new dialog shows it and restarts with it
        from src import selfupdate
        stage = os.path.join(self.data, ".update")
        go = threading.Event()

        def prepare(latest, how, log=None):
            go.wait(10)
            os.makedirs(stage, exist_ok=True)
            return stage
        w = self.open(update.Latest("9.9.9", ZIP))
        with mock.patch.object(selfupdate, "prepare", side_effect=prepare) as prep, \
                mock.patch.object(selfupdate, "start") as start:
            w.press()
            w.close()
            w2 = self.open(update.Latest("9.9.9", ZIP))
            w2.press()
            self.assertEqual((w2.text.cget("text"), w2.button.cget("state")),
                             ("Downloading and checking 9.9.9...", "disabled"))
            go.set()
            self.wait(w2.prepared)
        self.assertEqual(prep.call_count, 1, "one download")
        self.assertEqual(start.call_args.args, (stage, self.app.quit))
        self.assertIsNone(self.app.update_job)

    def test_closed_during_the_download_its_update_folder_goes(self):
        # (code review: left in the data folder) nobody to restart: removed when it ends; the next Update Now starts anew
        from src import selfupdate
        stage = tempfile.mkdtemp(prefix="alloc-stage-")
        self.addCleanup(shutil.rmtree, stage, True)
        go = threading.Event()

        def prepare(latest, how, log=None):
            go.wait(10)
            return stage
        w = self.open(update.Latest("9.9.9", ZIP))
        with mock.patch.object(selfupdate, "prepare", side_effect=prepare), \
                mock.patch.object(selfupdate, "start") as start:
            w.press()
            w.close()
            go.set()
            end = time.monotonic() + 5
            while os.path.exists(stage) and time.monotonic() < end:
                self.root.update()
                time.sleep(0.01)
        start.assert_not_called()
        self.assertFalse(os.path.exists(stage), "the download removed")
        self.assertIsNone(self.app.update_job, "the next Update Now starts anew")

    def test_a_failed_update_offers_download_now_this_time(self):
        # (user's) Update Now failing: "Download Now" (the release zip in the browser: reinstall from it), with the
        # user's words; the next Check For Updates offers Update Now again
        from src import selfupdate
        from src import update_window as UW
        w = self.open(update.Latest("9.9.9", ZIP))
        short = OSError(0, "the download is incomplete (5 of 9 bytes)")
        with mock.patch.object(selfupdate, "prepare", side_effect=short) as prepare:
            w.press()
            self.wait(w.prepared)
            self.assertEqual(w.text.cget("text"),
                             "Update failed. Something is wrong. Download Now gets a new zip: reinstall AlloCalc from it.")
            self.assertEqual((w.button.cget("text"), w.button.cget("state")), ("Download Now", "normal"))
            self.assertEqual(w.icon.cget("text"), self.app.status_icon[1][1], "the warning icon")
            self.assertTrue(w.log_text().endswith("FAILED: the download is incomplete (5 of 9 bytes)\n"), "in its log")
            with mock.patch.object(UW.os, "startfile") as start:
                w.press()
            start.assert_called_once_with(ZIP)
            prepare.assert_called_once()
        w.close()
        w = self.open(update.Latest("9.9.9", ZIP))
        self.assertEqual((w.button.cget("text"), w.button.cget("state")), ("Update Now", "normal"), "once only")

    def test_any_failure_to_start_is_shown_never_stuck_on_restarting(self):
        from src import selfupdate
        w = self.open(update.Latest("9.9.9", ZIP))
        stage = os.path.join(self.data, ".update")
        for exc in (ValueError("plan.json is damaged"), FileNotFoundError(2, "The system cannot find the file")):
            os.makedirs(stage, exist_ok=True)
            with mock.patch.object(selfupdate, "prepare", return_value=stage), \
                    mock.patch.object(selfupdate, "start", side_effect=exc):
                w.press()
                self.wait(w.prepared)
            self.assertEqual(w.text.cget("text"),
                             "Update failed. Something is wrong. Download Now gets a new zip: reinstall AlloCalc from it.")
            self.assertEqual((w.button.cget("text"), w.button.cget("state")), ("Download Now", "normal"))
            self.assertFalse(os.path.exists(stage), "its update folder removed")
            w.close()
            w = self.open(update.Latest("9.9.9", ZIP))

    def test_the_check_runs_off_the_ui_thread_and_reports_any_failure(self):
        from src import update_window as UW
        w = self.open(RuntimeError("boom"))
        self.assertIsInstance(w._result, RuntimeError, "shown as a failure, never raised")
        self.assertEqual(w.text.cget("text"), "Couldn't check for updates: boom")
        self.assertIn("threading.Thread(target=self._check", __import__("inspect").getsource(UW.UpdateWindow))

    def test_one_at_a_time_and_closed_with_settings(self):
        from src import update_window as UW
        with mock.patch.object(UW.update, "fetch", return_value=update.Latest(A.__version__, ZIP)):
            w = self.app.open_update(self.settings_win.win)
            self.assertIs(self.app.open_update(self.settings_win.win), w, "one window")
            self.wait(w.checked)
        self.settings_win.close()
        self.assertIsNone(self.app.update_window)
        self.assertFalse(w.alive(), "it goes with Settings")

    def test_a_settings_button_left_of_close(self):
        b = self.settings_win.update_button
        self.assertEqual(b.cget("text"), "Check For Updates")
        row = b.box.master
        slaves = row.pack_slaves()
        self.assertEqual(b.box.pack_info()["side"], "left")
        self.assertEqual(len(slaves), 2)
        close = [s for s in slaves if s is not b.box][0]
        self.assertEqual(close.pack_info()["side"], "right")
        self.assertEqual((close.winfo_children() or [close])[0].cget("text"), "Close", "(its frame's: High Contrast)")
        self.assertEqual(row.pack_info()["side"], "bottom", "the bottom row")

    def test_the_next_start_tells_a_failed_update_once(self):
        os.makedirs(os.path.join(self.data, ".update"))
        with open(os.path.join(self.data, ".update", "updateFailed.txt"), "w", encoding="utf-8") as fh:
            fh.write("the app did not quit\n")
        said = []
        with mock.patch("tkinter.messagebox.showwarning", side_effect=lambda t, text, **k: said.append(text)):
            self.app._tell_update_failed()
            self.app._tell_update_failed()
        self.assertEqual(said, ["The last update failed: the app did not quit"])
        self.assertFalse(os.path.exists(os.path.join(self.data, ".update")), "the note and its folder gone")


class OtherCopies(unittest.TestCase):
    def test_slots_tell_other_copies_of_this_folder(self):
        # real named mutexes, under a name of this test's own (the user's AlloCalc from this folder may be running):
        # another process holds slot 0; this one takes slot 1, which doesn't count; gone with that process
        key = f"alloc-test-{os.getpid()}-{time.time_ns()}"
        own = mock.patch.object(A, "SLOT_ROOT", key)
        own.start()
        self.addCleanup(own.stop)
        slot = mock.patch.object(A, "_slot", None)
        slot.start()
        self.addCleanup(slot.stop)
        self.assertFalse(A.other_copies(), "none yet")
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from src import app as A\n"
                "A.SLOT_ROOT = sys.argv[2]; A.claim_slot(); print(A._slot[0], flush=True); sys.stdin.read()\n")
        p = subprocess.Popen([sys.executable, "-I", "-S", "-B", "-c", code, repo, key], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, creationflags=0x08000000)
        try:
            self.assertEqual(p.stdout.readline().strip(), "0", "the other copy: slot 0")
            self.assertTrue(A.other_copies())
            A.claim_slot()
            self.addCleanup(A.kernel32().CloseHandle, A._slot[1])
            self.assertEqual(A._slot[0], 1, "this copy: the next free one")
            self.assertTrue(A.other_copies(), "its own slot doesn't count")
        finally:
            p.stdin.close()
            p.wait(30)
            p.stdout.close()
        self.assertFalse(A.other_copies(), "the other copy gone: its slot with it")


class Lazy(unittest.TestCase):
    def test_nothing_of_it_loads_at_start(self):
        # (network only on that click: the update modules, zipfile and ssl are not loaded by starting AlloCalc)
        code = ("import os, sys, tempfile, tkinter as tk\n"
                "os.environ['ALLOCALC_DATA'] = tempfile.mkdtemp()\n"
                "from src import app as A\n"
                "root = tk.Tk(); root.withdraw(); a = A.App(root, show=False); w = a.open_settings(); root.update()\n"
                "print(sorted(m for m in ('src.update', 'src.update_window', 'src.selfupdate', 'src.update_apply',\n"
                "                         'zipfile', 'urllib.request', 'http.client', 'ssl')\n"
                "             if m in sys.modules))\n"
                "root.destroy()\n")
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        out = subprocess.run([sys.executable, "-B", "-c", code], cwd=repo, capture_output=True, text=True,
                             timeout=60, creationflags=0x08000000)  # CREATE_NO_WINDOW
        self.assertEqual(out.stderr, "")
        self.assertEqual(out.stdout.strip(), "[]")

    def test_a_start_loads_only_what_it_needs(self):
        # (optimize: modules only when needed) a start without a settings file: no json; never ctypes.wintypes (the
        # monitor's work area with plain ctypes types), the Start menu module, the history and Settings windows' modules
        # (until opened), typing, dataclasses, subprocess, traceback, the saves (Save Calculators off) and their
        # encryption (hmac: OpenSSL); with a settings file json is read; with Save Calculators on the saves too, their
        # encryption only for an encrypted save
        code = ("import os, sys, tempfile, tkinter as tk\n"
                "sys.path.insert(0, os.getcwd())\n"
                "os.environ['ALLOCALC_DATA'] = d = tempfile.mkdtemp()\n"
                "if sys.argv[1] == 'file':\n"
                "    open(os.path.join(d, 'settings.json'), 'w').write('{\"MaxCalcs\": 6}')\n"
                "if sys.argv[1] == 'save':\n"
                "    open(os.path.join(d, 'settings.json'), 'w').write('{\"SaveCalcs\": true}')\n"
                "from src import app as A\n"
                "root = tk.Tk(); root.withdraw(); a = A.App(root, show=False); root.update()\n"
                "print(sorted(m for m in ('json', 'ctypes.wintypes', 'src.shortcut', 'src.history',\n"
                "                         'src.settings_window', 'typing', 'dataclasses', 'subprocess', 'traceback',\n"
                "                         'src.saves', 'src.cipher', 'hmac')\n"
                "             if m in sys.modules), a.max_calcs())\n"
                "root.destroy()\n")
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for arg, want in (("none", "[] 8"), ("file", "['json'] 6"), ("save", "['json', 'src.saves'] 8")):
            out = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code, arg], cwd=repo, capture_output=True,
                                 text=True, timeout=60, creationflags=0x08000000)  # CREATE_NO_WINDOW
            self.assertEqual(out.stderr, "")
            self.assertEqual(out.stdout.strip(), want, arg)


if __name__ == "__main__":
    unittest.main()
