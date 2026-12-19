# Save Calculators (Settings, user's; all off by default): the calculators and their percentages saved and put back
# at the next start; Save History adds their calculations, histories and the Total (user's); Save Directory
# moves the save; Encrypt Save File encrypts it with a passcode's key (cipher.py: dep's ChaCha20-Poly1305 and scrypt).
# Real Tk roots kept hidden; every test with its own data folder (never the user's); messages and questions replaced
import os
import shutil
import tempfile
import tkinter as tk
import unittest
from decimal import Decimal
from unittest import mock

from src import app as A
from src import cipher, saves, settings
from src import settings_window as SW

H = bytes.fromhex
LADIES = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, "
          b"sunscreen would be it.")


def shown(p) -> str:
    # what a calculator's box shows: the cover's text while it is over it (a Total of 0: UNDEFINED), else its own
    if not p._covered:
        return p.pct_entry.get()
    c = p.cover
    return "".join(c.itemcget(i, "text") for i in reversed(c.find_all()))


class Rfc8439(unittest.TestCase):
    # the RFC's own test vectors
    def test_block_2_3_2(self):
        out = cipher.chacha20_block(bytes(range(32)), 1, H("000000090000004a00000000"))
        self.assertEqual(out[:16], H("10f1e7e4d13b5915500fdd1fa32071c4"))

    def test_encryption_2_4_2(self):
        ct = cipher.chacha20_xor(bytes(range(32)), 1, H("000000000000004a00000000"), LADIES)
        self.assertEqual(ct[:32], H("6e2e359a2568f98041ba0728dd0d6981e97e7aec1d4360c20a27afccfd9fae0b"))
        self.assertEqual(cipher.chacha20_xor(bytes(range(32)), 1, H("000000000000004a00000000"), ct), LADIES)

    def test_poly1305_2_5_2(self):
        key = H("85d6be7857556d337f4452fe42d506a80103808afb0db2fd4abff6af4149f51b")
        self.assertEqual(cipher.poly1305(key, b"Cryptographic Forum Research Group"),
                         H("a8061dc1305136c6c22b8baf0c0127a9"))

    def test_aead_2_8_2(self):
        key = bytes(range(0x80, 0xA0))
        nonce, aad = H("070000004041424344454647"), H("50515253c0c1c2c3c4c5c6c7")
        sealed = cipher.seal(key, nonce, LADIES, aad)
        self.assertEqual(sealed[:16], H("d31a8d34648e60db7b86afbc53ef7ec2"))
        self.assertEqual(sealed[-16:], H("1ae10b594f09e26a7e902ecbd0600691"))
        self.assertEqual(cipher.unseal(key, nonce, sealed, aad), LADIES)
        self.assertIsNone(cipher.unseal(key, nonce, sealed, aad + b"x"))
        bad = bytearray(sealed)
        bad[5] ^= 1
        self.assertIsNone(cipher.unseal(key, nonce, bytes(bad), aad))


class Files(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(cipher, "SCRYPT_N", 1 << 10)
        p.start()
        self.addCleanup(p.stop)

    def test_key_from_a_passcode(self):
        k = cipher.make_key("passcode")
        self.assertEqual(len(k), cipher.KEY_LEN)
        self.assertEqual(k, cipher.make_key("passcode"), "the same passcode: the same key (another PC opens it)")
        self.assertNotEqual(k, cipher.make_key("Passcode"))
        import hashlib
        self.assertEqual(k, hashlib.scrypt(b"passcode", salt=cipher.KEY_SALT, n=1 << 10, r=8, p=1, dklen=128))
        self.assertEqual(cipher.SCRYPT_R, 8)

    def test_round_trip_a_new_salt_each_time_a_wrong_key_never_opens(self):
        c, other = cipher.Cipher(cipher.make_key("passcode")), cipher.Cipher(cipher.make_key("another"))
        for data in (b"", b"x", os.urandom(1000)):
            raw = c.encrypt(data, "calcs")
            self.assertTrue(cipher.is_encrypted(raw))
            if len(data) > 8:
                self.assertNotIn(data, raw)
            self.assertEqual(c.decrypt(raw, "calcs"), data)
            self.assertTrue(c.opens(raw))
            self.assertFalse(other.opens(raw))
            with self.assertRaises(cipher.CipherError):
                other.decrypt(raw, "calcs")
        self.assertNotEqual(c.encrypt(b"a", "calcs"), c.encrypt(b"a", "calcs"))
        with self.assertRaises(cipher.CipherError):
            c.decrypt(c.encrypt(b"a", "calcs"), "other")

    def test_a_changed_or_plain_file_never_decrypts_and_sizes_are_padded(self):
        c = cipher.Cipher(cipher.make_key("passcode"))
        raw = bytearray(c.encrypt(b"hello world", "calcs"))
        raw[len(cipher.MAGIC) + 1] ^= 1
        self.assertFalse(c.opens(bytes(raw)))
        with self.assertRaises(cipher.CipherError):
            c.decrypt(b'{"Format": 1}', "calcs")
        self.assertEqual({len(c.encrypt(os.urandom(n), "calcs")) for n in (0, 50, 200)},
                         {cipher.PAD_MIN + cipher.HEADER_LEN + cipher.TAG_LEN})


class SaveBase(unittest.TestCase):
    # its own data folder; saves' messages recorded (`told`), its questions answered by `answer`
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="alloc-save-")
        self.addCleanup(shutil.rmtree, self.data, True)
        env = mock.patch.dict(os.environ, {settings.DATA_ENV: self.data})
        env.start()
        self.addCleanup(env.stop)
        settings.forget()
        self.addCleanup(settings.forget)
        self.addCleanup(setattr, A, "T", A.THEMES["dark"])
        self.told, self.asked, self.answer = [], [], True
        for name, fake in (("tell", lambda parent, text: self.told.append(text)),
                           ("ask", lambda parent, text: self.asked.append(text) or self.answer)):
            p = mock.patch.object(saves, name, side_effect=fake)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(cipher, "SCRYPT_N", 1 << 10)
        p.start()
        self.addCleanup(p.stop)

    def app(self) -> "A.App":
        root = tk.Tk()
        root.withdraw()

        def gone():
            try:
                root.destroy()
            except tk.TclError:  # (quit destroyed it)
                pass
        self.addCleanup(gone)
        return A.App(root, show=False)

    def settings(self, app) -> "SW.SettingsWindow":
        win = app.open_settings()
        self.addCleanup(win.close)
        return win

    def file(self, where=None) -> str:
        return os.path.join(where or self.data, saves.FILE)

    def saved(self, where=None) -> dict:
        # the save as read back (its lines replayed)
        got = saves.load(where or self.data)
        self.assertEqual(got.problem, "")
        return got.state

    def lines(self, where=None) -> list:
        import json
        with open(self.file(where), "rb") as fh:
            raw = fh.read()
        self.assertTrue(raw.endswith(b"\n"))
        return [json.loads(line) for line in raw.split(b"\n")[:-1]]

    def type(self, pane, keys: str) -> None:
        for k in keys:
            pane.press(k)

    def percent(self, pane, text: str, apply: bool = True) -> None:
        pane.pct_entry.delete(0, "end")
        pane.pct_entry.insert(0, text)
        if apply:
            pane.press("pct")

    def three(self, app) -> None:
        # three calculators: 35 % (applied), 12.5 % (typed, not applied), the third with nothing (a Total first: % of
        # Total is greyed while the Total is empty, user's)
        app.total_var.set("4,000")
        a = app.panes[0]
        b, c = app.add(), app.add()
        self.percent(a, "35")
        self.percent(b, "12.5", apply=False)
        app.activate(b)
        self.assertIsNotNone(c)


class SaveCalculators(SaveBase):
    def test_all_off_by_default_nothing_saved(self):
        self.assertEqual([settings.get(k) for k in ("SaveCalcs", "SaveHistory", "SaveDir")], [False, False, ""])
        app = self.app()
        self.assertIsNone(app.saver)
        self.three(app)
        app.quit()
        self.assertFalse(os.path.exists(self.file()))
        self.assertFalse(os.path.exists(os.path.join(self.data, saves.KEY_FILE)))

    def test_the_settings_store_only_good_values(self):
        for key, bad in (("SaveCalcs", 1), ("SaveHistory", "yes"), ("SaveDir", 5), ("SaveDir", "x" * 2000)):
            self.assertFalse(settings.set(key, bad), key)
        self.assertTrue(settings.set("SaveDir", r"C:\Some Folder"))
        self.assertEqual(settings.get("SaveDir"), r"C:\Some Folder")

    def test_last_in_settings_with_a_line_above_its_options_indented_and_only_while_on(self):
        app = self.app()
        win = self.settings(app)
        rows = [w for w in win.win.pack_slaves()]
        i = rows.index(win.adv_row)
        self.assertEqual(win.adv_box.cget("text"), "Show Advanced")
        line = rows[i - 1]
        self.assertTrue(isinstance(line, tk.Frame) and int(line.cget("height")) <= max(1, app.px(1)) and
                        not line.winfo_children(), "a line right above it")
        self.assertEqual([w for w in rows[i + 1:]], [rows[-1]], "the last option: only the bottom row after it")
        self.assertEqual(win.adv_icon.cget("text"), app.checkbox[0], "Show Advanced off by default")
        self.assertFalse(win.advanced.winfo_manager(), "the Advanced box hidden")
        self.assertIs(win.save_row.master, win.advanced, "Save Calculators in the Advanced box")
        win.toggle_advanced()
        self.assertTrue(settings.get("ShowAdvanced"))
        rows = win.win.pack_slaves()
        self.assertIs(rows[rows.index(win.adv_row) + 1], win.advanced, "the box right under it")
        self.assertEqual((win.advanced.cget("highlightbackground"), int(win.advanced.cget("highlightthickness"))),
                         ("#a01818", max(1, app.px(1))), "a 1 px deep red border, as DisplayDesktop's")
        self.assertEqual(win.save_box.cget("text"), "Save Calculators")
        self.assertEqual(win.save_icon.cget("text"), app.checkbox[0], "off by default")
        self.assertFalse(win.save_opts.winfo_manager(), "its options hidden while off")
        win.toggle_save()
        self.assertEqual(win.save_icon.cget("text"), app.checkbox[1])
        rows = win.advanced.pack_slaves()
        self.assertIs(rows[rows.index(win.save_row) + 1], win.save_opts, "its options right under it")
        self.assertEqual([win.hist_box.cget("text"), win.crypt_box.cget("text")],
                         ["Save History", "Encrypt Save File"])
        self.assertEqual(win.dir_row.winfo_children()[0].cget("text"), "Save Directory")
        self.assertEqual([win.hist_icon.cget("text"), win.crypt_icon.cget("text")], [app.checkbox[0]] * 2,
                         "both off by default")
        def left(row) -> int:
            padx = row.pack_info()["padx"]
            return padx if isinstance(padx, int) else int(padx.split()[0]) if isinstance(padx, str) else int(padx[0])
        for row in (win.hist_icon.master, win.dir_row, win.crypt_icon.master):
            self.assertGreater(left(row), left(win.save_row) + app.px(20), "indented: a sub-option")
        self.assertEqual(win.dir_label.cget("text"), SW.short_path(self.data))
        self.assertEqual(win.dir_default.cget("state"), "disabled", "Default greyed: the default is in use")
        win.toggle_save()
        self.assertEqual(self.asked[-1], saves.TEXTS["off"].format(self.data))
        self.assertFalse(win.save_opts.winfo_manager())
        win.close()
        again = self.settings(app)
        self.assertTrue(again.advanced.winfo_manager(), "Show Advanced kept")
        again.toggle_advanced()
        self.assertFalse(again.advanced.winfo_manager())
        self.assertFalse(settings.get("ShowAdvanced"))

    def test_on_saves_the_calculators_and_their_percentages_and_the_next_start_restores_them(self):
        app = self.app()
        self.three(app)
        app.total_var.set("4,000")
        self.type(app.panes[2], "7")
        win = self.settings(app)
        win.toggle_save()
        self.assertEqual(self.asked, [], "nothing saved there yet: nothing asked")
        data = self.saved()
        self.assertEqual(data, {"Calcs": [{"Box": "35", "Pct": "35"}, {"Box": "12.5", "Pct": None},
                                                {"Box": "0.175", "Pct": None}], "Active": 2, "Total": None},
                         "the boxes and the % of Total in use; no Total, numbers or histories")
        app.quit()
        again = self.app()
        self.assertEqual(len(again.panes), 3)
        a, b, c = again.panes
        self.assertEqual([p.box_text() for p in again.panes], ["35", "12.5", "0.175"])
        self.assertEqual([shown(p) for p in again.panes], ["undefined ← 35", "undefined ← 12.5", "undefined ← 0.175"],
                         "no Total saved (only with Save History): it starts at 0 (user's): shown as undefined")
        self.assertEqual((a.pct_mode, b.pct_mode), (Decimal("35"), None))
        self.assertEqual([p.buttons["pct"].cget("state") for p in (a, b)], ["normal"] * 2, "a Total of 0: usable")
        self.assertEqual((b.pct_entry.cget("fg"), b.buttons["pct"].cget("bg")), (A.T.changed, A.T.accent),
                         "12.5 typed, not applied: blue, % of Total lit")
        self.assertIs(again.active, c)
        self.assertEqual((again.total_var.get(), c.engine.entry), ("0", "0"), "no Total saved: it starts at 0 (user's); no number")
        self.assertFalse(c.box_auto, "a percentage kept as typed: a Total typed won't empty it")
        again.total_var.set("2,000")
        self.assertEqual(a.number.cget("text"), "700", "35 % of the Total typed now")
        self.assertEqual(c.pct_entry.get(), "0.175")
        self.assertEqual([(p.buttons["pct"].cget("state"), p.buttons["pct"].cget("bg")) for p in (a, b)],
                         [("normal", A.T.func), ("normal", A.T.accent)],
                         "a Total: usable; % of Total in use not lit, 12.5 typed and not applied lit")

    def test_saved_after_each_change_only_when_it_changed_and_at_a_close(self):
        settings.set("SaveCalcs", True)
        app = self.app()
        self.assertIsNotNone(app.saver)
        p = app.panes[0]
        self.percent(p, "20", apply=False)
        self.assertIsNotNone(app.saver.due_id, "a save waiting (SAVE_MS after the last change)")
        app.saver._due()
        self.assertEqual(self.saved()["Calcs"], [{"Box": "20", "Pct": None}])
        self.type(p, "5")  # (the box stays: its percentage of no Total is none)
        app.saver._due()
        n = len(self.lines())
        app.changed()
        app.saver._due()
        self.assertEqual(len(self.lines()), n, "nothing changed: nothing written")
        app.add()
        app.quit()  # (the window closed: saved first)
        self.assertEqual(len(self.saved()["Calcs"]), 2)

    def test_the_window_s_close_button_saves(self):
        settings.set("SaveCalcs", True)
        app = self.app()
        self.assertIn("quit", app.root.protocol("WM_DELETE_WINDOW"))
        app.add()
        app.root.tk.call(app.root.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(len(self.saved()["Calcs"]), 2)

    def test_more_saved_than_the_max_allows_the_first_ones(self):
        settings.set("SaveCalcs", True)
        app = self.app()
        for _ in range(5):
            app.add()
        app.quit()
        settings.set("MaxCalcs", 4)
        again = self.app()
        self.assertEqual(len(again.panes), 4)

    def test_calculations_history_and_the_total_too(self):
        settings.set("SaveCalcs", True)
        settings.set("SaveHistory", True)
        app = self.app()
        app.total_var.set("7,000")
        a = app.panes[0]
        self.type(a, "1÷3=")
        self.type(a, "12+")
        b = app.add()
        self.percent(b, "10")
        app.quit()
        again = self.app()
        a, b = again.panes
        self.assertEqual(again.total_var.get(), "7,000")
        self.assertEqual((a.engine.expr, a.number.cget("text")), ("12 +", "12"))
        self.assertEqual([h[0] for h in a.engine.history], ["1 ÷ 3 ="])
        self.assertEqual(b.number.cget("text"), "700")
        self.assertEqual(b.pct_mode, Decimal("10"))
        self.assertNotIn("Note", self.saved()["Calcs"][1], "no note line any more: none saved")
        self.type(a, "3=")
        self.assertEqual(a.number.cget("text"), "15", "the sum waiting goes on")
        a.recall(1)
        self.type(a, "×3=")
        self.assertEqual(a.number.cget("text"), "1", "a recalled result exactly (1 ÷ 3 × 3)")
        again.total_var.set("14,000")
        self.assertEqual(b.number.cget("text"), "1,400", "% of Total follows the Total")

    def test_a_calculator_at_0_starts_at_0_percent(self):
        # (user's: "on start when the calculation value is 0 and there is a total value set, the percentage should
        # also be 0") a save with the Total: 0 % at the start, also from a box saved empty (an older save)
        settings.set("SaveCalcs", True)
        settings.set("SaveHistory", True)
        app = self.app()
        app.total_var.set("3,000")
        app.add()
        b = app.panes[1]
        self.assertEqual(b.pct_entry.get(), "0")
        b._set_box("", None)  # (as an older save holds it)
        self.percent(app.panes[0], "", apply=False)
        app.quit()
        self.assertEqual([c["Box"] for c in self.saved()["Calcs"]], ["", ""])
        again = self.app()
        self.assertEqual([(p.number.cget("text"), p.pct_entry.get(), p.box_auto) for p in again.panes],
                         [("0", "0", True)] * 2)

    def test_turning_save_history_off_rewrites_it_without_them(self):
        settings.set("SaveCalcs", True)
        settings.set("SaveHistory", True)
        app = self.app()
        self.type(app.panes[0], "4=")
        app.saver.flush()
        self.assertIn("Engine", self.saved()["Calcs"][0])
        win = self.settings(app)
        win.toggle_hist()
        self.assertNotIn("Engine", self.saved()["Calcs"][0])
        self.assertIsNone(self.saved()["Total"])
        self.assertEqual(len(self.lines()), 1, "written whole: no calculation or history left in an older line")
        self.assertFalse(settings.get("SaveHistory"))

    def test_off_deletes_the_save_after_asking(self):
        app = self.app()
        win = self.settings(app)
        win.toggle_save()
        self.assertTrue(os.path.exists(self.file()))
        self.answer = False
        win.toggle_save()
        self.assertTrue(settings.get("SaveCalcs") and os.path.exists(self.file()), "No: kept on")
        self.answer = True
        win.toggle_save()
        self.assertFalse(settings.get("SaveCalcs"))
        self.assertFalse(os.path.exists(self.file()))
        self.assertIsNone(app.saver)

    def test_turned_on_with_a_save_already_there_loads_it_or_replaces_it(self):
        settings.set("SaveCalcs", True)
        app = self.app()
        app.add()
        app.add()
        app.quit()
        settings.set("SaveCalcs", False)  # (as another PC's save in a shared directory)
        again = self.app()
        win = self.settings(again)
        self.answer = True
        win.toggle_save()
        self.assertEqual(self.asked, [saves.TEXTS["load"].format(self.data)])
        self.assertEqual(len(again.panes), 3, "loaded")
        settings.set("SaveCalcs", False)
        again.saver = None
        self.answer = False
        win.save_var.set(False)
        win.toggle_save()
        self.assertEqual(len(again.panes), 3)
        again.remove(again.panes[0])
        again.saver.flush()
        self.assertEqual(len(self.saved()["Calcs"]), 2, "replaced by the ones open")

    def test_a_damaged_save_is_told_and_replaced_a_newer_one_never_written_over(self):
        settings.set("SaveCalcs", True)
        with open(self.file(), "wb") as fh:
            fh.write(b"not a save")
        app = self.app()
        self.assertEqual(self.told, [saves.TEXTS["damaged"].format(self.data)])
        self.assertEqual(len(app.panes), 1)
        app.quit()
        self.assertEqual(len(self.saved()["Calcs"]), 1, "replaced")
        with open(self.file(), "w", encoding="utf-8") as fh:
            fh.write('{"Format": 2, "Calcs": [{}]}')
        app = self.app()
        self.assertEqual(self.told[-1], saves.TEXTS["newer"].format(self.data))
        app.add()
        app.quit()
        with open(self.file(), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), '{"Format": 2, "Calcs": [{}]}', "never written over")

    def test_odd_saved_values_start_fresh_one_by_one(self):
        settings.set("SaveCalcs", True)
        settings.set("SaveHistory", True)
        import json
        bad_engine = {"Entry": "1,000"}
        with open(self.file(), "w", encoding="utf-8") as fh:
            json.dump({"Format": 1, "Active": 9, "Total": 5, "Calcs": [
                {"Box": "1234567", "Pct": "-3", "Engine": bad_engine},
                {"Box": "12.5", "Pct": "nan", "Engine": {"Entry": "8", "Op": "%"}},
                {"Box": "7", "Pct": "7", "Auto": True, "Exact": "x", "Note": 3,  # (an older save's Note: ignored)
                 "Engine": {"Entry": "8"}, "History": [["1 + 7 =", "8", "8"]]}]}, fh)
        app = self.app()
        a, b, c = app.panes
        self.assertEqual([p.box_text() for p in app.panes], ["", "12.5", "7"])
        self.assertEqual([p.pct_mode for p in app.panes], [None, None, Decimal("7")])
        self.assertEqual((a.engine.entry, b.engine.entry, c.engine.entry), ("0", "0", "8"))
        self.assertEqual(c.engine.history, [("1 + 7 =", "8", Decimal("8"))])
        self.assertFalse(c.box_auto)
        self.assertIs(app.active, a)
        self.assertEqual(app.total_var.get(), "0", "no Total kept: the start's 0 (user's)")
        self.assertEqual(self.told, [])


class SaveDirectory(SaveBase):
    def setUp(self):
        super().setUp()
        self.other = tempfile.mkdtemp(prefix="alloc-dir-")
        self.addCleanup(shutil.rmtree, self.other, True)

    def test_a_new_directory_gets_the_save_and_default_brings_it_back(self):
        app = self.app()
        win = self.settings(app)
        win.toggle_save()
        app.add()
        with mock.patch("tkinter.filedialog.askdirectory", return_value=self.other.replace("\\", "/")):
            win.browse_dir()
        self.assertEqual(settings.get("SaveDir"), self.other)
        self.assertEqual(len(self.saved(self.other)["Calcs"]), 2)
        self.assertFalse(os.path.exists(self.file()), "moved: none left behind")
        self.assertEqual(win.dir_label.cget("text"), SW.short_path(self.other))
        self.assertEqual(win.dir_default.cget("state"), "normal")
        app.add()
        app.saver.flush()
        self.assertEqual(len(self.saved(self.other)["Calcs"]), 3, "saved there from now on")
        win.default_dir()
        self.assertEqual(settings.get("SaveDir"), "")
        self.assertEqual(len(self.saved()["Calcs"]), 3)
        self.assertFalse(os.path.exists(self.file(self.other)))
        with mock.patch("tkinter.filedialog.askdirectory", return_value=""):
            win.browse_dir()
        self.assertEqual(settings.get("SaveDir"), "", "cancelled: nothing changes")
        self.assertTrue(saves.move_to(app, None, self.data))
        self.assertEqual(settings.get("SaveDir"), "", "the data folder picked: the default")

    def test_a_directory_with_a_save_loads_it_or_replaces_it(self):
        import json
        with open(self.file(self.other), "w", encoding="utf-8") as fh:
            json.dump({"Format": 1, "Calcs": [{"Box": "1"}, {"Box": "2"}, {"Box": "3"}, {"Box": "4"}]}, fh)
        app = self.app()
        self.settings(app).toggle_save()
        self.assertTrue(saves.move_to(app, None, self.other))
        self.assertEqual(self.asked, [saves.TEXTS["load"].format(self.other)])
        self.assertEqual([p.box_text() for p in app.panes], ["1", "2", "3", "4"], "loaded")
        self.answer = False
        self.assertTrue(saves.move_to(app, None, ""))  # (the old one went with the move: nothing to ask)
        with open(self.file(self.other), "w", encoding="utf-8") as fh:
            json.dump({"Format": 1, "Calcs": [{"Box": "9"}]}, fh)
        self.assertTrue(saves.move_to(app, None, self.other))
        self.assertEqual(len(self.saved(self.other)["Calcs"]), 4, "No: replaced by the ones open")

    def test_a_directory_that_can_t_be_written_or_read_isn_t_used(self):
        app = self.app()
        self.settings(app).toggle_save()
        with mock.patch.object(saves, "_replace", side_effect=PermissionError(13, "Access is denied")):
            self.assertFalse(saves.move_to(app, None, self.other))
        self.assertEqual(self.told[-1], saves.TEXTS["write"].format(self.other, "Access is denied"))
        self.assertEqual(settings.get("SaveDir"), "")
        self.assertTrue(os.path.exists(self.file()))
        with open(self.file(self.other), "w", encoding="utf-8") as fh:
            fh.write('{"Format": 7, "Calcs": [{}]}')
        self.assertFalse(saves.move_to(app, None, self.other))
        self.assertEqual(settings.get("SaveDir"), "")


class Encryption(SaveBase):
    def on(self, app, passcode="passcode"):
        win = self.settings(app)
        if not win.save_var.get():
            win.toggle_save()
        with mock.patch.object(SW, "ask_passcode", return_value=passcode):
            win.toggle_crypt()
        return win

    def test_encrypted_with_the_passcode_s_key_kept_in_the_data_folder(self):
        other = tempfile.mkdtemp(prefix="alloc-dir-")
        self.addCleanup(shutil.rmtree, other, True)
        settings.set("SaveDir", other)
        app = self.app()
        self.percent(app.panes[0], "42")
        win = self.on(app)
        self.assertEqual(win.crypt_icon.cget("text"), app.checkbox[1])
        with open(self.file(other), "rb") as fh:
            raw = fh.read()
        import base64
        self.assertTrue(all(cipher.is_encrypted(base64.b64decode(line)) for line in raw.split(b"\n")[:-1]),
                        "every line encrypted")
        self.assertNotIn(b"42", raw)
        key = os.path.join(self.data, saves.KEY_FILE)
        with open(key, "rb") as fh:
            self.assertEqual(fh.read(), cipher.make_key("passcode"))
        self.assertEqual(os.listdir(other), [saves.FILE], "the key never in the save directory")
        app.quit()
        again = self.app()
        self.assertEqual(again.panes[0].box_text(), "42", "restored")
        self.assertEqual(self.told, [])

    def test_off_writes_it_unencrypted_and_deletes_the_key(self):
        app = self.app()
        win = self.on(app)
        win.toggle_crypt()
        self.assertEqual(win.crypt_icon.cget("text"), app.checkbox[0])
        self.assertIsNone(saves.read_key())
        self.assertFalse(os.path.exists(os.path.join(self.data, saves.KEY_FILE)))
        self.assertEqual(self.lines()[0]["Format"], 1, "a plain line again")

    def test_without_its_key_the_save_waits_and_is_never_written_over(self):
        settings.set("SaveCalcs", True)
        app = self.app()
        win = self.on(app)
        app.add()
        app.quit()
        with open(self.file(), "rb") as fh:
            raw = fh.read()
        os.remove(os.path.join(self.data, saves.KEY_FILE))  # (another PC: no passcode entered there yet)
        again = self.app()
        self.assertEqual(self.told, [saves.TEXTS["key"].format(self.data)])
        self.assertEqual(len(again.panes), 1)
        self.assertEqual(again.saver.locked, "key")
        again.add()
        again.add()
        again.quit()
        with open(self.file(), "rb") as fh:
            self.assertEqual(fh.read(), raw, "not written over")
        third = self.app()
        self.told.clear()
        win = self.on(third, "a wrong one")
        self.assertEqual(self.told, [saves.TEXTS["wrong"].format(self.data)])
        self.assertEqual(win.crypt_icon.cget("text"), third.checkbox[0])
        self.assertIsNone(saves.read_key(), "a wrong passcode's key not kept")
        win.close()
        self.on(third)
        self.assertEqual(len(third.panes), 2, "the right one: its calculators back")
        self.assertEqual(third.saver.locked, "")
        third.add()
        third.saver.flush()
        with open(self.file(), "rb") as fh:
            self.assertNotEqual(fh.read(), raw, "saved again")

    def test_the_passcode_question(self):
        app = self.app()
        win = self.settings(app)
        d = SW.PasscodeDialog(win)
        self.addCleanup(lambda: d.win.winfo_exists() and d.win.destroy())
        self.assertEqual(d.win.title(), "Encrypt Save File")
        self.assertEqual([b.cget("show") for b in d.boxes], ["\u2022"] * 2, "hidden as typed")

        def typed(first, again):
            d.vars[0].set(first)
            d.vars[1].set(again)
            return d.status.cget("text"), d.ok_button.cget("state")
        self.assertEqual(typed("", ""), ("", "disabled"))
        self.assertEqual(typed("", "7"), ("", "disabled"), "blank isn't a passcode")
        self.assertEqual(typed("7", ""), ("Type it again below.", "disabled"), "any length: no minimum")
        self.assertEqual(typed("7", "8"), ("The two don't match.", "disabled"))
        self.assertEqual(typed("7", "7"), ("", "normal"))
        d.ok()
        self.assertEqual(d.passcode, "7")
        d = SW.PasscodeDialog(win)
        d.vars[0].set("7")
        d.ok()
        self.assertIsNone(d.passcode, "not again: nothing")
        d.cancel()
        self.assertFalse(d.win.winfo_exists())


class SaveFile(SaveBase):
    # (user's: "format the save file so it is easy to just save the changes"; "wait 3 seconds after a change"; "save
    # immediately on close") one line holding the whole save, then a line of only the changes per save
    def setUp(self):
        super().setUp()
        settings.set("SaveCalcs", True)
        self.a = self.app()

    def test_a_line_of_only_what_changed_per_save(self):
        app = self.a
        app.saver.flush()
        first = self.lines()
        self.assertEqual(first, [{"Format": 1, "Calcs": [{"Box": "", "Pct": None}], "Active": 0, "Total": None}])
        self.percent(app.panes[0], "20", apply=False)
        app.saver.flush()
        self.assertEqual(self.lines()[1:], [{"Set": {"0": {"Box": "20"}}}], "appended: the one change")
        app.add()
        app.saver.flush()
        self.assertEqual(self.lines()[2], {"Count": 2, "Set": {"1": {"Box": "", "Pct": None}}, "Active": 1})
        app.remove(app.panes[1])
        app.saver.flush()
        self.assertEqual(self.lines()[3], {"Count": 1, "Active": 0})
        app.saver.flush()
        self.assertEqual(len(self.lines()), 4, "nothing changed: nothing written")
        self.assertEqual(self.saved(), app.saver.state, "read back: the same save")
        app.quit()
        again = self.app()
        self.assertEqual([p.box_text() for p in again.panes], ["20"])

    def test_save_history_lines_hold_only_what_changed_too(self):
        settings.set("SaveHistory", True)
        app = self.a
        app.saver.flush()
        p = app.panes[0]
        self.type(p, "2+3=")
        app.saver.flush()
        changed = self.lines()[1]["Set"]["0"]
        self.assertEqual(set(changed), {"Engine", "History"})
        self.type(p, "4")
        app.saver.flush()
        self.assertEqual(set(self.lines()[2]["Set"]["0"]), {"Engine"}, "the history unchanged: not written again")
        app.total_var.set("100")
        app.saver.flush()
        self.assertEqual(self.lines()[3]["Total"], "100")

    def test_written_whole_again_after_another_window_wrote_it(self):
        app = self.a
        app.saver.flush()
        other = self.app()  # (another AlloCalc window: its own save)
        other.add()
        other.saver.flush()
        self.assertEqual(len(self.lines()), 2)
        self.percent(app.panes[0], "5", apply=False)
        app.saver.flush()
        self.assertEqual(len(self.lines()), 1, "written whole: never a change on top of another window's")
        self.assertEqual(self.saved()["Calcs"], [{"Box": "5", "Pct": None}])

    def test_written_whole_again_every_so_many_lines(self):
        app = self.a
        with mock.patch.object(saves, "COMPACT_AT", 3):
            for i in range(4):
                self.percent(app.panes[0], str(i + 1), apply=False)
                app.saver.flush()
        self.assertEqual(len(self.lines()), 1)
        self.assertEqual(self.saved()["Calcs"][0]["Box"], "4")

    def test_a_line_cut_short_is_left_out_and_the_next_save_is_whole(self):
        app = self.a
        app.saver.flush()
        self.percent(app.panes[0], "7", apply=False)
        app.saver.flush()
        with open(self.file(), "ab") as fh:
            fh.write(b'{"Set": {"0": {"Bo')  # (a crash while appending)
        app.quit()  # (nothing changed: nothing written)
        again = self.app()
        self.assertEqual(again.panes[0].box_text(), "7", "what came before stands")
        self.assertEqual(self.told, [])
        self.percent(again.panes[0], "8", apply=False)
        again.saver.flush()
        self.assertEqual(len(self.lines()), 1, "written whole: the cut line gone")
        with open(self.file(), "ab") as fh:
            fh.write(b'not json\n{"Set": {}}\n')
        self.assertEqual(saves.load().problem, "damaged", "a bad line before others: damaged")

    def test_encrypted_line_by_line(self):
        import base64
        import json
        app = self.a
        win = self.settings(app)
        with mock.patch.object(SW, "ask_passcode", return_value="passcode"):
            win.toggle_crypt()
        self.percent(app.panes[0], "9", apply=False)
        app.saver.flush()
        with open(self.file(), "rb") as fh:
            lines = fh.read().split(b"\n")[:-1]
        self.assertEqual(len(lines), 2)
        c = cipher.Cipher(cipher.make_key("passcode"))
        got = [json.loads(c.decrypt(base64.b64decode(line), saves.KIND)) for line in lines]
        self.assertEqual(got[1], {"Set": {"0": {"Box": "9"}}})
        self.assertEqual(self.saved()["Calcs"][0]["Box"], "9")

    def test_saved_3_seconds_after_the_last_change(self):
        app = self.a
        self.assertEqual(saves.SAVE_MS, 3000)
        self.percent(app.panes[0], "1", apply=False)
        first = app.saver.due_id
        self.assertIn(first, app.root.tk.call("after", "info"))
        self.percent(app.panes[0], "12", apply=False)
        self.assertNotEqual(app.saver.due_id, first)
        self.assertNotIn(first, app.root.tk.call("after", "info"), "the wait starts again: more may come")
        self.assertEqual(app.root.tk.call("after", "info", app.saver.due_id)[1], "timer")
        self.assertFalse(os.path.exists(self.file()), "nothing written before it")

    def test_saved_at_once_when_closed_or_when_windows_ends_the_session(self):
        app = self.a
        self.percent(app.panes[0], "3", apply=False)
        app.root.tk.call(app.root.protocol("WM_SAVE_YOURSELF"))  # (Tk: Windows' WM_QUERYENDSESSION)
        self.assertEqual(self.saved()["Calcs"][0]["Box"], "3")
        self.assertIsNone(app.saver.due_id)
        self.percent(app.panes[0], "4", apply=False)
        app.root.tk.call(app.root.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(self.saved()["Calcs"][0]["Box"], "4", "the window's X")
