# The window (app.py) with a real Tk root kept hidden (withdrawn: nothing shows while testing): adding and
# removing calculators, the rows they go in, % of Total, the keyboard
from __future__ import annotations

import json
from decimal import Decimal
import os
import re
import shutil
import tempfile
import tkinter as tk
import unittest
from tkinter import font as tkfont
from types import SimpleNamespace
from unittest import mock

from src import app as A
from src import __version__, settings


def shown(p) -> str:
    # what a calculator's box shows: the cover's text while it is over it (a Total of 0: UNDEFINED), else its own
    if not p._covered:
        return p.pct_entry.get()
    c = p.cover
    return "".join(c.itemcget(i, "text") for i in reversed(c.find_all()))


class TestData(unittest.TestCase):
    # every test here: its own data folder (test mode: never the user's settings, never the Start menu)
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="alloc-test-")
        env = mock.patch.dict(os.environ, {settings.DATA_ENV: self.data})
        env.start()
        self.addCleanup(env.stop)
        settings.forget()
        self.addCleanup(settings.forget)
        self.addCleanup(shutil.rmtree, self.data, True)
        self.addCleanup(setattr, A, "T", A.THEMES["dark"])
        self.addCleanup(setattr, A, "SEP", ",")


class Rows(unittest.TestCase):
    def test_the_first_row_fills_up_to_five_then_the_second(self):
        self.assertEqual([A.rows_of(n) for n in range(1, 9)], [[1], [2], [3], [4], [4, 1], [4, 2], [4, 3], [4, 4]],
                         "the defaults: 8 at most, two rows")
        self.assertEqual([A.rows_of(n, 10) for n in range(1, 11)],
                         [[1], [2], [3], [4], [5], [5, 1], [5, 2], [5, 3], [5, 4], [5, 5]], "max 10")
        self.assertEqual(A.rows_of(0), [1])

    def test_two_rows_put_the_second_half_of_the_max_in_the_second_row(self):
        self.assertEqual([A.rows_of(n, 4) for n in range(1, 5)], [[1], [2], [2, 1], [2, 2]],
                         "max 4: calculators 3 and 4 in the second row")
        self.assertEqual([A.rows_of(n, 5)[0] for n in (3, 4, 5)], [3, 3, 3], "max 5: three in the first row")
        self.assertEqual(A.rows_of(5, 5), [3, 2])
        self.assertEqual(A.rows_of(20, 20), [10, 10])
        self.assertEqual(A.rows_of(1, 1), [1])
        self.assertEqual(A.rows_of(2, 2), [1, 1])

    def test_one_row_holds_them_all(self):
        self.assertEqual([A.rows_of(n, 7, False) for n in (1, 7)], [[1], [7]])
        self.assertEqual(A.rows_of(20, 20, False), [20])

    def test_more_open_than_the_max_still_two_rows(self):
        # (the max lowered below the calculators open: none closed; the rows sized for them)
        self.assertEqual(A.rows_of(7, 4), [4, 3])
        self.assertEqual(A.rows_of(7, 4, False), [7])


class Window(TestData):
    # (these layout tests are written for a max of 10: 5 + 5; the default is 8)
    def setUp(self):
        super().setUp()
        settings.set("MaxCalcs", 10)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = A.App(self.root, show=False)

    def tearDown(self):
        self.root.destroy()

    def keys(self, pane, *keys):
        for k in keys:
            pane.press(k)

    def where(self):
        # each pane's (row, column) in the calculators' grid, in order
        out = []
        for p in self.app.panes:
            info = p.grid_info()
            self.assertIs(info["in"], self.app.area, "one grid for both rows")
            self.assertEqual((int(info["columnspan"]), int(info["rowspan"])), (1, 1))
            out.append((int(info["row"]), int(info["column"])))
        return out

    def columns(self):
        # the grid's columns: (weight, uniform group)
        cols = [self.app.area.grid_columnconfigure(c) for c in range(5)]
        return [(c["weight"], c["uniform"] or "") for c in cols]

    def row_weights(self):
        return [self.app.area.grid_rowconfigure(r)["weight"] for r in range(2)]

    def test_it_starts_with_one_calculator_that_cant_be_removed(self):
        self.assertEqual(len(self.app.panes), 1)
        p = self.app.panes[0]
        self.assertEqual(p.buttons["remove"].cget("state"), "disabled")
        p.press("remove")
        self.assertEqual(len(self.app.panes), 1)
        self.assertEqual(self.app.add_button.cget("state"), "normal")
        self.assertIn(__version__, self.root.title())  # (the version in use: a bump needs no test change)
        self.assertNotIn("v" + __version__, self.root.title())
        self.assertGreaterEqual(self.root.minsize()[0], self.app.top_widths[-1],
                                "the top bar at its shortest (\"Total:\", \"+\", \"1/8\") is never cut off")

    def test_up_to_ten_five_per_row_each_row_split_evenly(self):
        for _ in range(12):
            self.app.add()
        self.assertEqual(len(self.app.panes), 10)
        self.assertEqual(self.app.add_button.cget("state"), "disabled")
        self.assertEqual(self.app.count.cget("text"), "10 of 10")
        self.assertEqual(self.where(), [(0, c) for c in range(5)] + [(1, c) for c in range(5)])
        self.assertEqual(self.columns(), [(1, "cols")] * 5, "every column grows, all the same width")
        self.assertEqual(self.row_weights(), [1, 1])
        self.assertEqual({self.app.area.grid_rowconfigure(r)["uniform"] for r in range(2)}, {"rows"}, "equal heights")
        self.assertTrue(all(p.buttons["remove"].cget("state") == "normal" for p in self.app.panes))

    def test_one_row_split_evenly_until_the_sixth(self):
        for _ in range(2):
            self.app.add()
        self.assertEqual(self.columns(), [(1, "cols")] * 3 + [(0, "")] * 2, "three: thirds of the width")
        self.app.add()
        self.app.add()
        self.assertEqual(self.where(), [(0, c) for c in range(5)])
        self.assertEqual(self.row_weights(), [1, 0], "no second row yet")

    def test_the_second_row_lines_up_under_the_first(self):
        for _ in range(6):
            self.app.add()  # (7)
        self.assertEqual(self.where()[5:], [(1, 0), (1, 1)], "under the first two, left to right")
        self.assertEqual(self.columns(), [(1, "cols")] * 5,
                         "the first row's five columns: the second row's calculators as wide as those above them, "
                         "not stretched over the whole width")
        self.assertEqual(self.row_weights(), [1, 1])

    def test_removing_one_moves_the_others_up_and_renumbers_them(self):
        for _ in range(6):
            self.app.add()  # (7)
        for i, p in enumerate(self.app.panes):
            p.press(str(i))
        third = self.app.panes[2]
        third.press("remove")
        self.assertEqual(len(self.app.panes), 6)
        self.assertNotIn(third, self.app.panes)
        self.assertEqual([p.title.cget("text") for p in self.app.panes], [f"Calculator {n}" for n in range(1, 7)])
        self.assertEqual([p.number.cget("text") for p in self.app.panes], ["0", "1", "3", "4", "5", "6"],
                         "each keeps its own number")
        self.assertEqual(self.where(), [(0, c) for c in range(5)] + [(1, 0)])
        self.assertEqual(self.app.add_button.cget("state"), "normal")
        while len(self.app.panes) > 1:
            self.app.panes[-1].press("remove")
        self.assertEqual(self.app.panes[0].buttons["remove"].cget("state"), "disabled", "the last one stays")
        self.assertEqual(self.row_weights(), [1, 0])
        self.assertEqual(self.columns(), [(1, "cols")] + [(0, "")] * 4, "alone: the whole width")

    def pct(self, p, text):
        p.pct_entry.delete(0, "end")
        p.pct_entry.insert(0, text)
        p.press("pct")

    def marked(self, p) -> bool:
        # the box's text blue and % of Total lit (a percentage typed that the number doesn't show), or neither; the
        # Total empty: % of Total greyed, never lit (user's), the box blue or not
        blue, b = p.pct_entry.cget("fg") == A.T.changed, p.buttons["pct"]
        if self.app.has_total():
            self.assertEqual(b.cget("state"), "normal")
            self.assertEqual(blue, b.cget("bg") == A.T.accent, "both or neither")
        else:
            self.assertEqual((b.cget("state"), b.cget("bg")), ("disabled", A.T.func), "the Total empty: greyed")
        self.assertEqual(p.pct_entry.cget("fg"), A.T.changed if blue else A.T.text)
        return blue

    def test_percent_of_total_puts_that_share_of_the_total_and_follows_it(self):
        p = self.app.panes[0]
        self.app.total_var.set("5,000")
        self.pct(p, "5.64")
        self.assertEqual(p.number.cget("text"), "282")
        self.assertFalse(self.marked(p), "applied: % of Total not lit (user's: only for a changed percentage)")
        self.app.total_var.set("10000")
        self.assertEqual(p.number.cget("text"), "564", "a new Total: at once")
        self.app.total_var.set("")
        self.assertEqual((p.number.cget("text"), p.pct_mode), ("0", Decimal("5.64")),
                         "no Total: 0 (user's), the mode stays")
        self.assertFalse(self.marked(p), "no Total: the percentage in use")
        self.app.total_var.set("abc")
        self.assertEqual(self.app.total_entry.cget("fg"), A.T.bad, "a Total that isn't a number is red")
        self.app.total_var.set("2,000")
        self.assertEqual(p.number.cget("text"), "112.8", "a Total again: the share of it")
        p.pct_entry.delete(0, "end")
        p.pct_entry.insert(0, "50")
        self.assertTrue(self.marked(p), "50 typed: blue, % of Total lit")
        self.app.total_var.set("3000")
        self.assertEqual(p.number.cget("text"), "169.2", "the percentage clicked, not one typed since")
        self.assertTrue(self.marked(p))
        self.keys(p, "+", "8", "=")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("177.2", "5.90667"),
                         "after =: the new number's percentage")
        self.assertFalse(self.marked(p), "the number's own percentage: not lit")
        self.app.total_var.set("5000")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("177.2", "3.544"),
                         "no longer follows the Total: its percentage does")

    def test_a_share_as_the_second_number_follows_the_total_too(self):
        p = self.app.panes[0]
        self.app.total_var.set("5000")
        self.keys(p, "1", "0", "0", "0", "+")
        self.pct(p, "10")
        self.assertEqual((p.expr.cget("text"), p.number.cget("text")), ("1,000 +", "500"))
        self.app.total_var.set("6000")
        self.assertEqual((p.expr.cget("text"), p.number.cget("text")), ("1,000 +", "600"))
        p.press("=")
        self.assertEqual(p.number.cget("text"), "1,600")

    def test_only_calculators_in_percentage_mode_follow_the_total(self):
        a = self.app.panes[0]
        b = self.app.add()
        c = self.app.add()
        self.app.total_var.set("1000")
        self.pct(a, "25")
        self.pct(c, "12.5")
        self.keys(b, "7")
        self.app.total_var.set("2000")
        self.assertEqual([p.number.cget("text") for p in (a, b, c)], ["500", "7", "250"])

    def test_percent_of_total_is_greyed_while_the_total_is_empty(self):
        # (user's: "If someone clears the total value, grey out the % of Total button. When the Total is empty, the
        # percent of total is always greyed out")
        p = self.app.panes[0]
        pct = p.buttons["pct"]
        self.assertEqual((self.app.total_var.get(), pct.cget("state")), ("0", "normal"),
                         "at the start: 0 (user's), a Total: usable")
        self.app.total_var.set("")
        self.assertEqual((self.app.total_var.get(), pct.cget("state"), pct.cget("bg")), ("", "disabled", A.T.func),
                         "emptied: no Total, greyed")
        p.pct_entry.insert(0, "5.64")
        with mock.patch.object(self.app.total_entry, "focus_set") as total_focus, \
                mock.patch.object(p.pct_entry, "focus_set") as box_focus, mock.patch.object(self.app, "changed") as due:
            p.press("pct")  # (Enter in the box)
        self.assertEqual((p.number.cget("text"), p.pct_mode), ("0", None), "pressed anyway: nothing happens")
        self.assertEqual((total_focus.call_count, box_focus.call_count, due.call_count), (0, 0, 0),
                         "no keyboard moved, nothing to save")
        self.assertTrue(self.marked(p), "the typed percentage blue all the same; % of Total greyed, not lit")
        pct.invoke()  # (a click on a greyed button: Tk runs nothing)
        self.assertIsNone(p.pct_mode)
        A.mouse_on(pct, True)
        self.assertEqual(pct.cget("bg"), A.T.func, "no hover look while greyed")
        A.mouse_on(pct, False)
        self.app.total_var.set("5000")
        self.assertEqual((pct.cget("state"), pct.cget("bg")), ("normal", A.T.accent), "a Total: usable (and lit)")
        pct.invoke()
        self.assertEqual(p.number.cget("text"), "282")
        self.assertFalse(self.marked(p), "applied")
        for empty in ("", "   "):
            self.app.total_var.set(empty)
            self.assertEqual((pct.cget("state"), pct.cget("bg")), ("disabled", A.T.func), f"cleared ({empty!r})")
        self.assertEqual((p.number.cget("text"), p.pct_mode), ("0", Decimal("5.64")),
                         "the number 0 (user's), the mode stays")
        q = self.app.add()
        self.assertEqual(q.buttons["pct"].cget("state"), "disabled", "a calculator added with no Total: greyed")
        self.app.set_theme("light")
        self.assertEqual([(r.buttons["pct"].cget("state"), r.buttons["pct"].cget("bg")) for r in self.app.panes],
                         [("disabled", A.T.func)] * 2, "another theme: still greyed, in its colours")
        self.app.set_theme("dark")
        self.app.total_var.set("abc")
        self.assertEqual(self.app.panes[0].buttons["pct"].cget("state"), "normal",
                         "not empty (red): usable, it sends the keyboard to the Total")
        self.app.total_var.set("6000")
        p = self.app.panes[0]
        self.assertEqual(p.number.cget("text"), "338.4", "the mode kept through it all: it follows the Total again")
        self.assertTrue(all(r.buttons["pct"].cget("state") == "normal" for r in self.app.panes))

    def test_a_total_of_0_or_none_puts_0_in_every_calculator_following_it(self):
        # (user's: "When you type a 0 or clear, it needs to update all the calculation values (to 0)": the ones
        # following the Total; a number of a calculator's own stays)
        a = self.app.panes[0]
        b = self.app.add()
        c = self.app.add()
        self.app.total_var.set("5,000")
        self.pct(a, "25")
        self.pct(b, "12.5")
        self.keys(c, "7")

        def numbers():
            return [p.number.cget("text") for p in (a, b, c)]
        self.assertEqual(numbers(), ["1,250", "625", "7"])
        self.app.total_var.set("0")
        self.assertEqual(numbers(), ["0", "0", "7"], "a Total of 0: 0")
        self.assertEqual([(p.pct_mode, p.pct_entry.get(), shown(p)) for p in (a, b)],
                         [(Decimal("25"), "25", "undefined ← 25"), (Decimal("12.5"), "12.5", "undefined ← 12.5")],
                         "their percentages kept, shown as undefined ← (user's)")
        self.assertFalse(self.marked(a) or self.marked(b), "the percentages in use: not blue")
        self.app.total_var.set("4000")
        self.assertEqual(numbers(), ["1,000", "500", "7"], "a Total again: followed")
        self.app.total_var.set("")
        self.assertEqual(numbers(), ["0", "0", "7"], "the Total emptied: 0")
        self.app.total_var.set("2,000")
        self.app.total_var.set("abc")
        self.assertEqual(numbers(), ["500", "250", "7"], "a Total that isn't a number (red): they stay")
        self.app.total_var.set("0")
        with mock.patch.object(self.app.total_entry, "focus_set") as total_focus:
            self.pct(c, "10")
        self.assertEqual((c.number.cget("text"), c.pct_mode, total_focus.call_count), ("0", Decimal("10"), 1),
                         "% of Total at a Total of 0: 0, the keyboard to the Total's box")
        self.app.total_var.set("300")
        self.assertEqual(numbers(), ["75", "37.5", "30"])

    def test_the_total_s_c_sets_it_to_0(self):
        # (user's: "Add a C button after Total to clear it", then "Pushing C on the total should make it 0"; greyed
        # while the Total is empty: choice)
        app = self.app
        c = app.clear_button
        self.assertEqual(app.top.pack_slaves()[:4], [app.settings_button.box, app.total_label, app.total_entry, c.box],
                         "right after the Total's box")
        self.assertEqual((c.cget("text"), c.cget("state")), ("C", "normal"), "the Total starts at 0 (user's): usable")
        app.total_var.set("")
        self.assertEqual(c.cget("state"), "disabled", "no Total: greyed")
        p = app.panes[0]
        app.total_var.set("5,000")
        self.assertEqual(c.cget("state"), "normal", "a Total: usable")
        self.pct(p, "25")
        q = app.add()
        self.keys(q, "9")
        with mock.patch.object(app.total_entry, "focus_set") as focus:
            c.invoke()
        self.assertEqual((app.total_var.get(), c.cget("state"), focus.call_count), ("0", "normal", 1),
                         "0 (not empty: still usable), the keyboard in its box")
        self.assertEqual((app.total_entry.index("sel.first"), app.total_entry.index("sel.last")), (0, 1),
                         "the 0 selected: typing replaces it")
        self.assertEqual(p.buttons["pct"].cget("state"), "normal", "a Total of 0 is a Total: % of Total usable")
        self.assertEqual([p.number.cget("text"), q.number.cget("text")], ["0", "9"],
                         "following the Total: 0; a number of its own stays")
        app.total_var.set("8000")
        self.assertEqual(p.number.cget("text"), "2,000", "a Total typed again: followed")
        app.set_theme("contrast")
        self.assertEqual(app.clear_button.cget("state"), "normal", "another theme: usable")
        app.total_var.set("   ")
        self.assertEqual(app.clear_button.cget("state"), "disabled", "blanks: greyed")
        app.set_theme("dark")
        self.assertEqual(app.clear_button.cget("state"), "disabled", "another theme: still greyed")

    def test_the_total_starts_at_0_and_every_box_says_undefined_in_italics(self):
        # (user's: "Start the total at 0"; "when the total is 0, the % of total should say undefined in italics";
        # "slightly greyer than the % of Total number")
        app = self.app
        q = app.add()
        self.assertEqual((app.total_var.get(), app.clear_button.cget("state")), ("0", "normal"))
        self.assertEqual(app.fonts["box_italic"].cget("slant"), "italic")
        self.assertNotEqual(A.T.undefined, A.T.text)
        for p in (app.panes[0], q):
            self.assertEqual((shown(p), p.pct_entry.get(), p.buttons["pct"].cget("state")), ("undefined", "", "normal"),
                             "no percentage of 0; a Total of 0 is a Total: % of Total usable")
            self.assertEqual((p.cover.itemcget("undef", "font"), p.cover.itemcget("undef", "fill")),
                             (str(app.fonts["box_italic"]), A.T.undefined))
        with mock.patch.object(q, "clipboard_append") as copied, mock.patch.object(q, "clipboard_clear"):
            q.box_copy()
        copied.assert_not_called()
        q._cover_clicked()
        self.assertEqual(shown(q), "", "clicked: the box to type into")
        q.pct_entry.insert(0, "5")
        self.assertEqual((q.pct_entry.get(), q.pct_entry.cget("fg")), ("5", A.T.changed), "typed: the user's")
        app.total_var.set("5,000")
        p = app.panes[0]
        self.assertEqual((shown(p), p.pct_entry.cget("font"), p.pct_entry.cget("fg")),
                         ("0", str(app.fonts["box"]), A.T.text), "a Total: its percentage, upright, the text's colour")

    def test_a_typed_percentage_is_kept_at_a_total_of_0_and_shown_while_edited(self):
        # (user's: "keep the typed percentages, even if the total is 0", shown as "undefined -> 25" with the arrow
        # turned to point to undefined, the arrow "the same grey, but don't italics"; "clicking/typing into the box
        # will show that typed number for you to change. It goes back to showing undefined when you are done if that
        # total is still 0")
        app, root = self.app, self.root
        p = app.panes[0]
        app.total_var.set("2,000")
        self.pct(p, "25")
        app.total_var.set("0")
        self.assertEqual((p.number.cget("text"), shown(p), p.pct_entry.get(), p.pct_mode),
                         ("0", "undefined ← 25", "25", Decimal("25")))
        c, box, italic = p.cover, str(app.fonts["box"]), str(app.fonts["box_italic"])
        self.assertEqual([(c.itemcget(t, "font"), c.itemcget(t, "fill")) for t in ("undef", "arrow", "num")],
                         [(italic, A.T.undefined), (box, A.T.undefined), (box, A.T.text)],
                         "undefined in italics, the arrow upright, both grey; 25 in the box's colour")
        self.assertNotIn("(", shown(p))
        with mock.patch.object(p, "clipboard_append") as copied, mock.patch.object(p, "clipboard_clear"):
            p.box_copy()
        copied.assert_called_once_with("25")
        with mock.patch.object(root, "focus_get", return_value=p.pct_entry):
            p._render()  # (clicked into: FocusIn)
            self.assertEqual(shown(p), "25", "itself, to change")
            p.pct_entry.delete(0, "end")
            p.pct_entry.insert(0, "30")
        p._render()  # (done: FocusOut)
        self.assertEqual((shown(p), p.pct_entry.get()), ("undefined ← 30", "30"), "the Total still 0: undefined")
        self.assertEqual(c.itemcget("num", "fill"), A.T.changed, "30 typed, not applied: blue")
        self.assertTrue(self.marked(p), "% of Total lit")
        app.total_var.set("1,000")
        self.assertEqual((shown(p), p.number.cget("text")), ("30", "250"),
                         "a Total: the 30 typed shows; the number still 25 % of it")
        p.press("pct")
        self.assertEqual(p.number.cget("text"), "300")
        app.total_var.set("")
        self.assertEqual(shown(p), "30", "no Total: as it is")

    def test_the_keypad_types_into_the_total_holding_the_cursor(self):
        # (user's: "when click in total, I should be able to use the calculator keys")
        app, root = self.app, self.root
        a = app.panes[0]
        app.total_var.set("1,000")
        self.pct(a, "10")
        app.total_var.set("0")
        e = app.total_entry
        with mock.patch.object(root, "focus_get", return_value=e), mock.patch.object(root, "focus_set") as focus:
            e.icursor("end")
            for k in ("5", "0", "0", "."):
                a.press(k)
            self.assertEqual(app.total_var.get(), "500.", "typed into the Total: its lone 0 replaced")
            a.press("back")
            self.assertEqual(app.total_var.get(), "500")
            focus.assert_not_called()
        self.assertEqual(a.number.cget("text"), "50", "the calculator following it: 10 % of 500")
        with mock.patch.object(root, "focus_get", return_value=e), mock.patch.object(root, "focus_set") as focus:
            a.press("+")
        focus.assert_called_once()
        self.assertEqual(app.total_var.get(), "500", "any other key: the calculator's, the Total kept")
        app.total_var.set("0")
        self.assertEqual(app._total_typed(SimpleNamespace(char="7", state=0)), "break")
        self.assertEqual(app.total_var.get(), "7", "the keyboard into its lone 0: replaced too")
        self.assertIsNone(app._total_typed(SimpleNamespace(char="8", state=0)), "not a lone 0: Tk's own")

    def test_some_margin_between_the_box_and_percent_of_total(self):
        # (user's: "add some margin between the % of Total and the button")
        p = self.app.panes[0]
        e, b, r = p.pct_entry, p.buttons["pct"].box, p.buttons["remove"].box

        def gaps():
            self.root.update_idletasks()
            return b.winfo_x() - (e.winfo_x() + e.winfo_width()), r.winfo_x() - (b.winfo_x() + b.winfo_width())
        p.apply_fit(A.FIT_LEVELS[0], False)
        self.assertGreater(A.BOX_GAP, 2, "more than the keys' gap")
        self.assertGreaterEqual(A.BOX_GAP, 12, "(user's) \"Increase the padding more\": 12, was 6")
        self.assertEqual(gaps(), (self.app.px(A.BOX_GAP), self.app.px(2)), "the box's margin; Remove's as before")
        p.apply_fit(next(f for f in A.FIT_LEVELS if not f.pad), False)
        self.assertEqual(gaps(), (1, 1), "no padding left: 1 px each, as the keys'")

    def test_an_empty_box_asks_for_a_percentage(self):
        p = self.app.panes[0]
        self.app.total_var.set("5000")
        self.keys(p, "4", "2")
        p.pct_entry.delete(0, "end")  # (the user empties the box)
        self.assertEqual(p.pct_entry.get(), "")
        with mock.patch.object(p.pct_entry, "focus_set") as focus:
            p.press("pct")
        self.assertEqual((p.number.cget("text"), focus.call_count), ("42", 1), "the keyboard to the box, to type one")
        self.assertIsNone(p.pct_mode)

    def test_after_equals_the_percentage_is_recalculated(self):
        # (user's: "when I create a percentage, then do math on it, after I hit =, recalculate the percentage")
        p = self.app.panes[0]
        self.app.total_var.set("5,000")
        self.pct(p, "10")
        self.assertEqual(p.number.cget("text"), "500")
        self.keys(p, "+", "2", "0")
        self.assertEqual(p.pct_entry.get(), "10", "mid-sum: the box stays")
        self.keys(p, "=")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("520", "10.4"))
        self.keys(p, "=")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("540", "10.8"), "= again: again")
        self.keys(p, "neg")
        self.assertEqual(p.pct_entry.get(), "", "negative: no share to show")
        self.keys(p, "neg", "÷", "0", "=")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("Cannot divide by zero", "10.8"),
                         "an error: the box stays")

    def test_a_number_typed_alone_shows_its_percentage(self):
        # (user's: "when I type a number when nothing was already there, have it also recalculate the percentage")
        p = self.app.panes[0]
        self.app.total_var.set("5000")
        self.keys(p, "7")
        self.assertEqual(p.pct_entry.get(), "0.14")
        self.keys(p, "5", "0")
        self.assertEqual(p.pct_entry.get(), "15", "as it is typed")
        self.keys(p, "back")
        self.assertEqual(p.pct_entry.get(), "1.5")
        self.keys(p, "+", "9")
        self.assertEqual(p.pct_entry.get(), "1.5", "the second number of a sum: no")
        self.keys(p, "c")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get(), p.box_auto),
                         ("0", "0", True), "C: a box the calculator filled is reset to 0 (user's): its 0 %")
        self.keys(p, *"5000000")
        self.assertEqual(p.pct_entry.get(), "100000")
        self.keys(p, "0")
        self.assertEqual(p.pct_entry.get(), "", "a million %: more than the box holds")
        self.keys(p, "=", "3")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("3", "0.06"), "after =, a new number: its own")
        self.app.total_var.set("6000")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("3", "0.05"),
                         "a new Total: the number stays, its percentage follows")

    def test_percent_of_total_on_the_box_it_filled_keeps_the_number(self):
        # (code review: the box's rounded "14.2857" made 1,000 of 7,000 999.999) its exact percentage is used
        p = self.app.panes[0]
        self.app.total_var.set("7,000")
        self.keys(p, "1", "0", "0", "0")
        self.assertEqual(p.pct_entry.get(), "14.2857")
        p.press("pct")
        self.assertEqual(p.number.cget("text"), "1,000")
        self.assertFalse(self.marked(p))
        self.app.total_var.set("14,000")
        self.assertEqual(p.number.cget("text"), "2,000", "then it follows the Total, exactly")
        self.app.set_theme("light")
        q = self.app.panes[0]
        self.keys(q, "c", "1")
        self.app.total_var.set("3")
        q.press("pct")
        self.assertEqual(q.number.cget("text"), "1", "1 of 3: 33.3333 shown, 1 kept")
        q.pct_entry.delete(0, "end")
        q.pct_entry.insert(0, "33.3333")  # (the user's edit: the box's validation sees it)
        q.press("pct")
        self.assertEqual(q.number.cget("text"), "0.999999", "one the user typed: as typed")

    def test_a_key_that_changes_nothing_keeps_the_exact_percentage(self):
        # (code review: every key in the box, Tab, an arrow, Home, Ctrl+C, dropped it: the rounding came back) only a
        # change of its text makes the percentage the user's
        p = self.app.panes[0]
        self.app.total_var.set("7,000")
        self.keys(p, "1", "0", "0", "0")
        for char in ("", "\t", "5"):  # (an arrow, Tab, a digit: the box's own key handler acts only on a lone "0")
            self.assertIsNone(p._box_typed(SimpleNamespace(char=char, state=0)))
        self.assertEqual((p.box_auto, p.pct_entry.get()), (True, "14.2857"), "a key handled: still its")
        p.pct_entry.icursor(0)
        p.pct_entry.selection_range(0, "end")
        self.assertEqual((p.box_auto, p.pct_entry.get()), (True, "14.2857"), "the cursor and a selection: still its")
        p.press("pct")
        self.assertEqual(p.number.cget("text"), "1,000")
        p.pct_entry.insert("end", "1")  # (7 digits: refused, no change)
        self.assertEqual((p.box_auto, p.pct_entry.get()), (True, "14.2857"), "a refused key: still its")
        p.pct_entry.delete(len(p.pct_entry.get()) - 1)  # (an edit)
        self.assertEqual((p.box_auto, p.box_exact), (False, None))
        p.pct_entry.insert("end", "7")
        p.press("pct")
        self.assertEqual(p.number.cget("text"), "999.999", "edited back by the user: the text as typed")

    def test_a_total_far_out_is_no_total(self):
        # (code review: an error box at every keystroke)
        p = self.app.panes[0]
        self.keys(p, "5")
        for t in ("1e-5000", "1e999999", "1e9999999"):
            self.app.total_var.set(t)
            self.assertEqual(self.app.total_entry.cget("fg"), A.T.bad, t)
        with mock.patch.object(self.app.total_entry, "focus_set") as focus:
            self.pct(p, "50")
        self.assertEqual((p.number.cget("text"), focus.call_count), ("5", 1), "no Total: the keyboard to its box")

    def test_add_and_a_history_entry_take_the_keys_too(self):
        # (code review: + Add Calculator and a history entry left the keyboard in the Total: typed keys changed it)
        app, root = self.app, self.root
        p = app.panes[0]
        self.keys(p, "4", "+", "1", "=")  # (a history entry: a lone "4 =" makes none)
        with mock.patch.object(root, "focus_get", return_value=app.total_entry), \
                mock.patch.object(root, "focus_set") as focus:
            q = app.add()
            self.assertEqual(focus.call_count, 1, "+ Add Calculator")
            self.assertIs(app.active, q)
            p.recall(0)
        self.assertEqual(focus.call_count, 2, "a history entry")
        self.assertIs(app.active, p, "the calculator recalled into: active")

    def test_a_percentage_the_user_typed_stays(self):
        p = self.app.panes[0]
        self.app.total_var.set("5000")
        self.assertEqual(p.pct_entry.get(), "0", "at 0 with a Total: 0 (user's)")
        p.pct_entry.delete(0, "end")  # (typed over the 0: the box's validation sees the user's edit)
        p.pct_entry.insert(0, "25")
        self.assertFalse(p.box_auto)
        self.app.total_var.set("6000")
        self.assertEqual(p.pct_entry.get(), "25", "a new Total leaves it")
        self.keys(p, "c")
        self.assertEqual((p.pct_entry.get(), p.box_auto), ("0", True), "C resets it to 0 (user's)")
        self.app.total_var.set("8000")
        self.assertEqual(p.pct_entry.get(), "0", "a new Total: still 0")
        self.keys(p, "4")
        self.assertEqual(p.pct_entry.get(), "0.05", "a number typed: its percentage")
        self.app.set_theme("light")
        q = self.app.panes[0]
        self.assertEqual((q.pct_entry.get(), q.box_auto), ("0.05", True), "another theme keeps whose it is")
        self.app.total_var.set("4000")
        self.assertEqual(q.pct_entry.get(), "0.1")

    def test_c_resets_the_percentage_to_0(self):
        # (user's: "pushing C also resets the % of Total to 0") whoever filled the box, with or without a Total
        p = self.app.panes[0]
        self.app.total_var.set("")  # (no Total; it starts at 0: user's)
        p.pct_entry.insert(0, "12.5")
        self.keys(p, "c")
        self.assertEqual((p.pct_entry.get(), p.box_auto, p.box_exact), ("0", True, 0), "no Total, typed: 0")
        self.keys(p, "5")
        self.assertEqual(p.pct_entry.get(), "0", "a number with no Total: the box stays")
        self.app.total_var.set("1,000")
        self.assertEqual(p.pct_entry.get(), "0.5", "a Total then: the number's percentage")
        self.keys(p, "c")
        self.app.total_var.set("2,000")
        self.pct(p, "25")
        self.assertEqual(p.number.cget("text"), "500")
        self.keys(p, "c")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get(), p.pct_mode), ("0", "0", None),
                         "percentage mode ends, the box 0")
        self.app.total_var.set("4,000")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get()), ("0", "0"), "a new Total leaves both")
        p.press("pct")
        self.assertEqual((p.number.cget("text"), p.pct_mode), ("0", 0), "% of Total: 0 %")
        self.keys(p, "c", "8")
        self.assertEqual((p.pct_entry.get(), p.box_auto), ("0.2", True), "a number typed after it: its percentage")
        self.keys(p, "ce")
        self.assertEqual(p.pct_entry.get(), "0", "CE: 0 % (user's)")

    def test_a_calculator_at_0_with_a_total_shows_0_percent(self):
        # (user's: "on start when the calculation value is 0 and there is a total value set, the percentage should
        # also be 0")
        p = self.app.panes[0]
        self.app.total_var.set("")  # (no Total; it starts at 0: user's)
        self.assertEqual(p.pct_entry.get(), "", "no Total: empty")
        self.app.total_var.set("5,000")
        self.assertEqual((p.number.cget("text"), p.pct_entry.get(), p.box_auto), ("0", "0", True), "a Total typed: 0")
        self.assertFalse(self.marked(p))
        q = self.app.add()
        self.assertEqual(q.pct_entry.get(), "0", "a calculator added with a Total: 0 at once")
        p.press("pct")
        self.assertEqual((p.number.cget("text"), p.pct_mode), ("0", 0), "% of Total: 0 %")
        self.keys(q, "8")
        self.assertEqual(q.pct_entry.get(), "0.16")
        self.keys(q, "back")
        self.assertEqual(q.pct_entry.get(), "0", "back at 0: 0 again")
        self.keys(q, "5", "−", "5", "=")
        self.assertEqual((q.number.cget("text"), q.pct_entry.get()), ("0", "0"), "a sum giving 0")
        self.app.total_var.set("")
        self.assertEqual(q.pct_entry.get(), "0", "no Total: the box stays")
        r = self.app.add()
        self.assertEqual(r.pct_entry.get(), "", "added with no Total: empty")
        r.pct_entry.insert(0, "25")  # (typed: the user's)
        self.app.total_var.set("4,000")
        self.assertEqual(r.pct_entry.get(), "25", "a new Total leaves a typed percentage")
        self.keys(r, "ce")
        self.assertEqual(r.pct_entry.get(), "25", "at 0 too")
        self.app.set_theme("light")
        self.assertEqual([x.pct_entry.get() for x in self.app.panes], ["0", "0", "25"], "another theme keeps them")

    def test_a_percentage_the_number_doesn_t_show_is_blue_and_lights_percent_of_total(self):
        # (user's: "when the percentage is being changed, thus not matching the calculation number, change the text
        # color to blue and highlight the % of Total button. Don't highlight that button otherwise")
        p = self.app.panes[0]
        self.app.total_var.set("")  # (no Total; it starts at 0: user's)
        self.assertFalse(self.marked(p), "empty")
        p.pct_entry.insert(0, "0")
        self.assertFalse(self.marked(p), "0 at 0, no Total")
        p.pct_entry.insert("end", "5")
        self.assertTrue(self.marked(p), "being typed, no Total: not the number's (% of Total greyed: no Total)")
        self.assertEqual(p.pct_entry.cget("fg"), "#4cc2ff", "Dark's blue")
        self.app.total_var.set("2,000")
        self.assertEqual(p.buttons["pct"].cget("bg"), A.T.accent, "a Total: lit")
        p.pct_entry.delete(0, "end")
        p.pct_entry.insert(0, "25")
        p.press("pct")
        self.assertEqual(p.number.cget("text"), "500")
        self.assertFalse(self.marked(p), "applied")
        p.pct_entry.delete(0, "end")
        p.pct_entry.insert(0, "3")
        self.assertTrue(self.marked(p), "being changed: blue as it is typed")
        p.pct_entry.insert("end", "0")
        self.assertTrue(self.marked(p))
        p.pct_entry.delete(0, "end")
        p.pct_entry.insert(0, "25.0")
        self.assertFalse(self.marked(p), "typed back to the number's (as a number): not")
        self.app.total_var.set("4,000")
        self.assertEqual(p.number.cget("text"), "1,000")
        self.assertFalse(self.marked(p), "% of Total follows the Total")
        self.keys(p, "c", "5", "0", "0")
        self.assertEqual((p.pct_entry.get(), self.marked(p)), ("12.5", False), "the number's own percentage: never")
        p.pct_entry.delete(0, "end")
        p.pct_entry.insert(0, "12.5")
        self.assertFalse(self.marked(p), "typed, the same as the number's")
        self.app.total_var.set("5,000")
        self.assertEqual(p.pct_entry.get(), "12.5", "a typed one stays")
        self.assertTrue(self.marked(p), "a new Total: no longer the number's (500 is 10 %)")
        self.app.set_theme("light")
        q = self.app.panes[0]
        self.assertEqual((q.pct_entry.cget("fg"), q.buttons["pct"].cget("bg")), ("#0067c0", A.T.accent),
                         "another theme: kept, its blue")
        q.press("pct")
        self.assertEqual(q.number.cget("text"), "625")
        self.assertFalse(self.marked(q))
        self.keys(q, "÷", "0", "=")
        self.assertEqual(q.number.cget("text"), "Cannot divide by zero")
        self.assertTrue(self.marked(q), "an error: not the number's")
        self.app.set_theme("contrast")
        self.assertEqual(self.app.panes[0].pct_entry.cget("fg"), "#4da6ff", "High Contrast's blue")

    def test_a_number_typed_before_the_total_gets_its_percentage_then(self):
        # (an empty box is nobody's: a Total typed fills it as it fills a 0)
        p = self.app.panes[0]
        self.app.total_var.set("")  # (no Total; it starts at 0: user's)
        self.keys(p, "5", "0", "0")
        self.assertEqual(p.pct_entry.get(), "", "no Total: nothing")
        self.app.total_var.set("2,000")
        self.assertEqual((p.pct_entry.get(), p.box_auto), ("25", True))

    def test_typing_into_a_lone_0_replaces_it(self):
        # (the box shows 0 at 0: a percentage typed into it is "25", not "025", or "250" with the cursor before the 0)
        p = self.app.panes[0]
        box = p.pct_entry
        self.assertIn("_box_typed", box.bind("<KeyPress>"), "the box's own key handler")
        self.app.total_var.set("2,000")

        def typed(char, state=0):
            # a key press as Tk gives it: the handler, then (unless "break") Tk's own insert at the cursor
            if p._box_typed(SimpleNamespace(char=char, state=state)) == "break":
                return True
            if char.isdigit() or char == ".":
                box.insert("insert", char)
            return False

        box.icursor(0)  # (a click left of the 0)
        self.assertTrue(typed("2"))
        self.assertEqual((box.get(), box.index("insert"), p.box_auto), ("2", 1, False), "the 0 replaced: the user's")
        self.assertTrue(self.marked(p), "a percentage typed: blue, % of Total lit")
        self.assertFalse(typed("5"))
        self.assertEqual(box.get(), "25")
        p.press("pct")
        self.assertEqual(p.number.cget("text"), "500")
        self.assertFalse(self.marked(p))
        self.keys(p, "c")
        self.assertEqual(box.get(), "0")
        self.assertTrue(typed("."))
        self.assertFalse(typed("5"))
        self.assertEqual(box.get(), "0.5", "a point: 0.")
        self.keys(p, "c")
        for char, state in (("", 0), ("a", 0), ("5", A.ALT)):  # (an arrow, a letter, Alt+5: Tk's own)
            self.assertIsNone(p._box_typed(SimpleNamespace(char=char, state=state)), repr(char))
        self.assertEqual((box.get(), p.box_auto), ("0", True), "left alone")
        self.assertTrue(typed("0"))
        self.assertEqual((box.get(), p.box_auto), ("0", False), "a 0 typed: the user's 0")

    def test_a_click_on_a_calculator_takes_the_keys_from_the_boxes(self):
        # (user's bug: "when I use the calculator, it deletes the total": Tk's buttons take no focus, so after
        # typing the Total its box kept the keyboard and a Backspace typed for the calculator went into it). Its own
        # percentage box and the Total's keep the digits, point and ⌫ (user's: the next tests): ± goes to the calculator
        app, root = self.app, self.root
        p = app.panes[0]
        with mock.patch.object(root, "focus_get", return_value=root):
            p.press("7")
        for box in (app.total_entry, p.pct_entry):
            with mock.patch.object(root, "focus_get", return_value=box), \
                    mock.patch.object(root, "focus_set") as focus:
                p.press("neg")
                p._clicked()
            self.assertEqual(focus.call_count, 2, "a key clicked, the display clicked: the keyboard to the calculators")
        with mock.patch.object(root, "focus_get", return_value=root), mock.patch.object(root, "focus_set") as focus:
            p.press("8")
        focus.assert_not_called()
        with mock.patch.object(root, "focus_get", side_effect=KeyError("a menu")), \
                mock.patch.object(root, "focus_set") as focus:
            p.press("9")
        focus.assert_not_called()
        self.assertEqual(p.number.cget("text"), "789", "every key counted (7, ±, ±, 8, 9)")

    def test_the_keypad_types_into_the_box_holding_the_cursor(self):
        # (user's: "Allow using the calculator button numbers inside the % of total box too if the cursor is clicked
        # inside") while a calculator's box holds the cursor, its keypad's digits, point and ⌫ type into it as the
        # keyboard does (at the cursor, a lone 0 and a selection replaced, a 7th digit refused); the number stays;
        # the other keys go to the calculator (the keyboard leaves the box); another calculator's box: not this one's
        app, root = self.app, self.root
        p = app.panes[0]
        box = p.pct_entry
        app.total_var.set("2,000")
        self.keys(p, "4", "0", "0")
        self.assertEqual((box.get(), p.box_auto), ("20", True))
        with mock.patch.object(root, "focus_get", return_value=box), \
                mock.patch.object(root, "focus_set") as focus, mock.patch.object(app, "changed") as changed:
            box.icursor("end")
            self.keys(p, "5")
            self.assertEqual((box.get(), box.index("insert"), p.box_auto, p.box_exact), ("205", 3, False, None),
                             "at the cursor: the user's percentage")
            self.assertTrue(self.marked(p), "blue, % of Total lit")
            self.assertTrue(changed.called, "a save due")
            self.keys(p, "back", "back", "5", ".", "5")
            self.assertEqual(box.get(), "25.5", "⌫ and the point too")
            box.icursor(0)
            self.keys(p, "1", "6", "7", "8")
            self.assertEqual((box.get(), box.index("insert")), ("16725.5", 3), "at the cursor; a 7th digit refused")
            box.selection_range(0, "end")
            box.icursor("end")
            self.keys(p, "3")
            self.assertEqual(box.get(), "3", "a selection replaced")
            box.selection_range(0, "end")
            self.keys(p, "back")
            self.assertEqual(box.get(), "", "a selection deleted by ⌫")
            box.icursor(0)
            self.keys(p, "back")
            self.assertEqual(box.get(), "", "⌫ at the start: nothing")
            self.assertEqual((p.number.cget("text"), p.engine.expr, focus.call_count), ("400", "", 0),
                             "the number untouched, the keyboard left in the box")
            self.keys(p, "c")
            self.assertEqual((focus.call_count, p.number.cget("text"), box.get()), (1, "0", "0"),
                             "C: the calculator's (the keyboard to the calculators), the box 0")
            self.keys(p, "7", ".", "5")
            self.assertEqual((box.get(), p.number.cget("text")), ("7.5", "0"), "the lone 0 replaced")
            self.keys(p, "pct")
            self.assertEqual((p.number.cget("text"), focus.call_count), ("150", 2), "% of Total applies it")
            self.keys(p, "+")
            self.assertEqual((p.engine.expr, focus.call_count), ("150 +", 3), "an operator: the calculator's")
        q = app.add()
        with mock.patch.object(root, "focus_get", return_value=q.pct_entry), \
                mock.patch.object(root, "focus_set") as focus:
            self.keys(p, "9")
        self.assertEqual((p.number.cget("text"), q.pct_entry.get(), focus.call_count), ("9", "0", 1),
                         "another calculator's box: the key is this calculator's")

    def test_the_box_left_of_the_button_takes_six_digits_and_a_point(self):
        p = self.app.panes[0]
        bar = p.pct_entry.master
        self.assertIs(p.buttons["pct"].box.master, bar)
        box, pct, remove = (w.pack_info() for w in (p.pct_entry, p.buttons["pct"].box, p.buttons["remove"].box))
        self.assertEqual((box["side"], pct["side"], remove["side"]), ("left", "right", "right"),
                         "[box][% of Total][Remove]")
        self.assertEqual([int(i["expand"]) for i in (box, pct, remove)], [1, 0, 0],
                        "the box takes the spare width, the buttons their text's")
        self.assertEqual(int(p.pct_entry.cget("width")), 7, "at least room for 6 digits and the point")
        self.assertIs(bar.pack_slaves()[0], p.pct_entry, "packed first: it keeps its 7 characters in a narrow pane")
        for _ in range(9):
            self.app.add()
        least = self.app.fits[-1][0]  # (the most compact fit level's calculator, with the short row)
        for c in range(5):
            self.assertEqual(self.app.area.grid_columnconfigure(c)["minsize"], least,
                             "a pane can get as narrow as the most compact level (then the short row)")
        self.assertGreaterEqual(self.root.minsize()[0], 5 * least, "the window, with five in a row")
        row = p.grid_rowconfigure(int(bar.grid_info()["row"]))
        self.assertEqual((row["weight"], row["uniform"] or ""), (0, ""), "only as tall as its text, not a key row")
        self.assertEqual(p.grid_rowconfigure(5)["uniform"], "keys")
        e = p.pct_entry
        self.app.total_var.set("")  # (an empty box: no Total; at the start's 0 it shows UNDEFINED)
        e.insert("end", "1234567")
        self.assertEqual(e.get(), "", "7 digits refused")
        for ch in "123456":
            e.insert("end", ch)
        e.insert("end", "7")
        e.insert("end", ".")
        self.assertEqual(e.get(), "123456.", "a 7th digit refused, the point taken")
        e.delete(0, "end")
        for ch in "5.6.4a%-":
            e.insert("end", ch)
        self.assertEqual(e.get(), "5.64", "one point, digits only")

    def test_each_calculator_has_the_standard_keys_plus_three(self):
        labels = sorted(b.cget("text") for b in self.app.panes[0].buttons.values())
        self.assertEqual(labels, sorted(["% of Total", "Remove", self.app.history_icon[1], "CE", "C",
                                         "⌫", "÷", "7", "8", "9", "×", "4", "5", "6", "−", "1", "2", "3", "+", "±",
                                         "0", ".", "="]))

    def test_keys_go_to_the_calculator_clicked_last(self):
        a = self.app.panes[0]
        b = self.app.add()
        self.assertIs(self.app.active, b, "a new one is the active one")
        self.assertEqual(b.cget("highlightbackground"), A.T.accent)

        def key(keysym, char="", state=0, widget=None):
            self.app._on_key(SimpleNamespace(keysym=keysym, char=char, state=state, widget=widget or self.root))

        key("7", "7")
        key("asterisk", "*")
        key("6", "6")
        key("Return", "\r")
        self.assertEqual((a.number.cget("text"), b.number.cget("text")), ("0", "42"))
        a.press("1")  # (a click on a's key makes it the active one)
        self.assertIs(self.app.active, a)
        self.assertEqual(b.cget("highlightbackground"), A.T.func_hover)
        key("KP_Add", "+")
        key("2", "2")
        key("equal", "=")
        self.assertEqual(a.number.cget("text"), "3")
        self.app.total_var.set("200")
        a.pct_entry.insert(0, "10")
        # (user's: no keyboard shortcuts) %, Esc (C), Delete (CE) and F9 (±) do nothing; their buttons stay
        for keysym, char in (("percent", "%"), ("Escape", "\x1b"), ("Delete", "\x7f"), ("F9", "")):
            key(keysym, char)
            self.assertEqual((a.number.cget("text"), a.pct_mode, a.engine.expr), ("3", None, "1 + 2 ="), keysym)
        key("BackSpace")
        key("1", "1")
        self.assertEqual((a.number.cget("text"), a.engine.expr), ("1", ""), "typing still works")
        a.press("c")
        key("5", "5", widget=self.app.total_entry)
        self.assertEqual(a.number.cget("text"), "0", "typing the Total isn't the calculator's")
        key("5", "5", widget=a.pct_entry)
        self.assertEqual(a.number.cget("text"), "0", "nor typing a percentage")
        key("d", "\x04", state=0x4)
        self.assertEqual(a.number.cget("text"), "0", "Ctrl keys aren't calculator keys (Ctrl+C / Ctrl+V: CopyPaste)")

    def test_removing_the_active_one_activates_its_neighbour(self):
        self.app.add()
        c = self.app.add()
        self.assertIs(self.app.active, c)
        c.press("remove")
        self.assertIs(self.app.active, self.app.panes[-1])
        self.assertEqual(self.app.panes[-1].cget("highlightbackground"), A.T.accent)

    def test_a_long_number_shrinks_to_fit(self):
        # (the label's width faked: the window stays hidden)
        p = self.app.panes[0]
        with mock.patch.object(p.number, "winfo_width", return_value=600):
            p.refresh()
            big = p.number.cget("font")
            self.assertEqual(big, str(self.app.number_font(A.SIZES[0])), "a short number: the biggest font")
        with mock.patch.object(p.number, "winfo_width", return_value=300):
            self.keys(p, *"1234567890123456")
            font = tkfont.nametofont(p.number.cget("font"))
            self.assertNotEqual(str(font), big, "a smaller font")
            self.assertLessEqual(font.measure(p.number.cget("text")), 300 - 4, "that fits")
            bigger = [s for s in A.SIZES if s > font.cget("size")]
            if bigger:
                self.assertGreater(self.app.number_font(min(bigger)).measure(p.number.cget("text")), 296,
                                   "the biggest that fits")


class SettingsAndThemes(TestData):
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.app = A.App(self.root, show=False)

    def test_a_gear_in_front_of_the_total_opens_settings(self):
        gear = self.app.settings_button
        self.assertIs(gear.box.master, self.app.top)
        slaves = self.app.top.pack_slaves()
        self.assertIs(slaves[0], gear.box, "packed first, on the left: in front of the Total")
        self.assertEqual(gear.box.pack_info()["side"], "left")
        self.assertEqual(slaves[1].cget("text"), "Total (100%):")
        self.app.top.update_idletasks()
        self.assertEqual(self.app.total_label.winfo_x() - (gear.box.winfo_x() + gear.box.winfo_width()),
                         self.app.px(A.GEAR_GAP), "(user's) a small gap before the Total")
        self.assertGreater(A.GEAR_GAP, 6, "wider than the 6 px it was")
        self.assertIn(gear.cget("text"), (A.GEAR, "\u2699"))
        p = self.app.panes[0]
        self.assertNotIn("settings", p.buttons, "no gear in the calculators")
        self.assertEqual(p.bar.pack_slaves(), [p.pct_entry, p.buttons["remove"].box, p.buttons["pct"].box],
                         "the row: [box][% of Total][Remove] (Remove packed first from the right)")
        gear.invoke()
        win = self.app.settings_window
        self.assertIsNotNone(win)
        self.assertEqual(win.win.title(), "AlloCalc Settings")
        self.assertIs(self.app.open_settings(), win, "one Settings window")
        win.close()
        self.assertIsNone(self.app.settings_window)

    def test_the_add_to_start_menu_box_adds_and_deletes_the_shortcut(self):
        from src import shortcut
        state = {"there": False}

        def set_enabled(on):
            settings.set("StartMenu", on)
            state["there"] = on
            return on
        with mock.patch.object(shortcut, "can_manage", return_value=True), \
                mock.patch.object(shortcut, "can_turn_on", return_value=True), \
                mock.patch.object(shortcut, "set_enabled", side_effect=set_enabled):
            win = self.app.open_settings()
            self.assertEqual(win.menu_box.cget("text"), "Add To Start Menu")
            self.assertEqual(win.menu_box.cget("state"), "normal")
            self.assertEqual(win.menu_icon.cget("text"), self.app.checkbox[0], "an empty box")
            win.toggle_menu()
            self.assertTrue(state["there"])
            self.assertEqual(win.menu_icon.cget("text"), self.app.checkbox[1], "ticked")
            win.close()
            win = self.app.open_settings()
            self.assertTrue(win.menu_var.get(), "opened again: ticked (the setting)")
            win.toggle_menu()
            self.assertFalse(state["there"])
            with mock.patch.object(shortcut, "set_enabled", return_value=False):
                win.toggle_menu()
            self.assertFalse(win.menu_var.get(), "the shortcut couldn't be written: the box shows it isn't there")
            win.close()
            with mock.patch.object(shortcut, "can_turn_on", return_value=False):
                win = self.app.open_settings()
                self.assertEqual(win.menu_box.cget("state"), "disabled", "nothing to run it: greyed while off")
                win.toggle_menu()
                self.assertFalse(state["there"])
                win.close()
                settings.set("StartMenu", True)
                win = self.app.open_settings()
                self.assertEqual(win.menu_box.cget("state"), "normal", "on: clickable, so it can be turned off")
                win.close()

    def test_the_icon_an_ico_with_every_size_shared_with_the_shortcut(self):
        import struct
        from src import shortcut
        with open(A.ICON, "rb") as fh:
            data = fh.read()
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 1, 7), "an icon file with 7 images")
        sizes = sorted(data[6 + i * 16] or 256 for i in range(count))  # (width byte; 0 = 256)
        self.assertEqual(sizes, [16, 24, 32, 48, 64, 128, 256])
        self.assertEqual(os.path.normcase(A.ICON), os.path.normcase(shortcut.ICON))
        self.assertEqual(A.APP_ID, shortcut.APP_ID, "the taskbar groups the window with the Start menu entry")
        with mock.patch.object(tk.Tk, "iconbitmap") as icon:
            A.App(self.root, show=False)
        icon.assert_called_once_with(default=A.ICON)

    def test_add_to_start_menu_is_greyed_in_test_mode(self):
        win = self.app.open_settings()
        self.assertEqual(win.menu_box.cget("state"), "disabled")
        self.assertFalse(win.menu_var.get())
        win.close()

    def test_the_shortcut_is_only_looked_at_after_start_while_on(self):
        with mock.patch("src.shortcut.ensure") as ensure:
            self.app._ensure_shortcut()
            ensure.assert_not_called()
            settings.set("StartMenu", True)
            self.app._ensure_shortcut()
            ensure.assert_called_once()
            ensure.side_effect = RuntimeError("broken")
            self.app._ensure_shortcut()  # (never stops the app)

    def test_the_thousands_separator_pulldown(self):
        # (user's: "a pulldown with comma (default), space, none") under Theme; a pick applied at once
        win = self.app.open_settings()
        self.assertEqual(win.sep_var.get(), "Comma")
        items = win.sep_items
        self.assertEqual([items.entrycget(i, "label") for i in range(items.index("end") + 1)],
                         ["Comma", "Space", "None"])
        rows = [w for w in win.win.pack_slaves() if isinstance(w, tk.Frame)]
        self.assertEqual(rows.index(win.sep_menu.master), rows.index(win.theme_menu.master) + 1, "right under Theme")
        p = self.app.panes[0]
        for k in "12345":
            p.press(k)
        items.invoke(1)
        self.assertEqual((settings.get("Separator"), win.sep_menu.cget("text"), p.number.cget("text")),
                         ("space", "Space  ▾", "12 345"))
        items.invoke(2)
        self.assertEqual((win.sep_var.get(), p.number.cget("text")), ("None", "12345"))
        win.close()
        self.assertEqual(self.app.open_settings().sep_var.get(), "None", "opened again: the one in use")

    def test_dark_by_default_light_from_the_pulldown_kept_for_next_time(self):
        self.assertEqual(settings.get("Theme"), "dark")
        self.assertIs(A.T, A.THEMES["dark"])
        win = self.app.open_settings()
        self.assertEqual(win.theme_var.get(), "Dark")
        labels = [win.theme_items.entrycget(i, "label") for i in range(win.theme_items.index("end") + 1)]
        self.assertEqual(labels, ["Dark", "Light", "High Contrast"])
        p = self.app.panes[0]
        self.app.total_var.set("5000")
        p.pct_entry.delete(0, "end")  # (typed over its 0)
        p.pct_entry.insert(0, "5.64")
        p.press("pct")
        self.app.add()
        self.app.panes[1].press("7")
        win.theme_items.invoke(1)  # Light
        self.root.update()
        self.assertIs(A.T, A.THEMES["light"])
        self.assertEqual(self.root.cget("bg"), A.THEMES["light"].bg)
        self.assertEqual(self.app.panes[0].cget("bg"), A.THEMES["light"].pane)
        self.assertEqual(self.app.panes[0].buttons["7"].cget("bg"), A.THEMES["light"].key)
        self.assertEqual([p.number.cget("text") for p in self.app.panes], ["282", "7"], "the calculators kept")
        self.assertEqual(self.app.panes[0].pct_entry.get(), "5.64")
        self.assertIs(self.app.active, self.app.panes[1], "the active one too")
        self.app.total_var.set("10000")
        self.assertEqual(self.app.panes[0].number.cget("text"), "564", "still in percentage mode")
        self.assertEqual(self.app.panes[0].buttons["pct"].cget("bg"), A.THEMES["light"].func,
                         "% of Total not lit: the percentage in use (user's: lit only for a changed one)")
        new = self.app.settings_window
        self.assertIsNotNone(new, "Settings open again, in the new theme")
        self.assertEqual((new.theme_var.get(), new.win.cget("bg")), ("Light", A.THEMES["light"].pane))
        with open(os.path.join(self.data, settings.FILE), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"Theme": "light"})
        settings.forget()
        root2 = tk.Tk()
        root2.withdraw()
        try:
            A.App(root2, show=False)
            self.assertIs(A.T, A.THEMES["light"], "the next start: Light")
        finally:
            root2.destroy()
        new.theme_items.invoke(0)
        self.root.update()
        self.assertIs(A.T, A.THEMES["dark"])
        self.assertFalse(os.path.exists(os.path.join(self.data, settings.FILE)), "all defaults: no file")

    def test_high_contrast_from_the_pulldown(self):
        hc = A.THEMES["contrast"]
        self.app.total_var.set("5000")
        p = self.app.panes[0]
        p.pct_entry.delete(0, "end")  # (typed over its 0)
        p.pct_entry.insert(0, "10")
        p.press("pct")
        win = self.app.open_settings()
        win.theme_items.invoke(2)  # High Contrast
        self.root.update()
        self.assertIs(A.T, hc)
        with open(os.path.join(self.data, settings.FILE), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"Theme": "contrast"})
        p = self.app.panes[0]
        self.assertEqual(p.number.cget("text"), "500", "the calculator kept")
        self.assertEqual((self.root.cget("bg"), p.cget("bg"), p.number.cget("fg")), ("#000000", "#000000", "#ffffff"))
        self.assertEqual(p.cget("highlightbackground"), hc.accent, "the active one: a green edge")
        b = p.buttons
        self.assertEqual((b["7"].cget("bg"), b["7"].cget("fg")), ("#000000", "#ffffff"))
        self.assertEqual((b["+"].cget("fg"), b["ce"].cget("fg"), b["pct"].cget("fg"), b["pct"].cget("bg")),
                         ("#00ff00",) * 3 + ("#000000",), "function keys green; % of Total too, not lit (applied)")
        self.assertEqual((b["remove"].cget("state"), b["remove"].cget("disabledforeground")), ("disabled", hc.off_text))
        self.assertEqual((b["="].cget("bg"), b["="].cget("fg")), ("#000000", "#00ff00"), "= a function key (user's)")
        # (Tk's Windows buttons draw no highlight edge: each button's own frame shows 1 px of white around it)
        for k in ("7", "+", "=", "remove", "history"):
            self.assertEqual((b[k].box.cget("bg"), b[k].pack_info()["padx"], b[k].pack_info()["pady"]),
                             ("#ffffff", 1, 1), k)
        for top in (self.app.add_button, self.app.settings_button):
            self.assertEqual((top.box.cget("bg"), top.pack_info()["padx"]), ("#ffffff", 1))
        self.assertEqual(self.app.settings_button.cget("fg"), "#00ff00", "the gear: a function key")
        self.assertEqual(p.pct_entry.cget("highlightbackground"), "#ffffff", "boxes too")
        self.assertEqual(self.app.settings_window.theme_var.get(), "High Contrast")
        self.assertEqual(self.app.settings_window.theme_menu.cget("activeforeground"), "#000000")

    def test_the_calculators_border_is_the_hover_colour_the_active_one_the_accent(self):
        # (user's: each calculator's border in the hover colour; the active one's left as it was, the highlight colour)
        for name in ("dark", "light", "contrast"):
            self.app.set_theme(name)
            if len(self.app.panes) < 2:
                self.app.add()
            a, b = self.app.panes[:2]
            self.app.activate(a)
            hover = A.THEMES[name].func_hover
            self.assertEqual((int(a.cget("highlightthickness")), int(b.cget("highlightthickness"))), (2, 2))
            self.assertEqual((a.cget("highlightbackground"), a.cget("highlightcolor")), (A.T.accent,) * 2, name)
            self.assertEqual((b.cget("highlightbackground"), b.cget("highlightcolor")), (hover,) * 2, name)
            self.assertEqual(b.cget("highlightbackground"), b.buttons["+"].hover_bg, "the hover colour of +")
            self.app.activate(b)
            self.assertEqual((a.cget("highlightbackground"), b.cget("highlightbackground")), (hover, A.T.accent))
            c = self.app.add()
            self.assertEqual((c.cget("highlightbackground"), b.cget("highlightbackground")), (A.T.accent, hover),
                             "a new one: active; the others the hover colour")
            c.press("remove")
        self.assertFalse(hasattr(A.T, "edge"), "the old border colour: gone")

    def test_the_equals_key_is_not_highlighted(self):
        # (user's: "don't highlight the =") = in the operators' look (its column: ÷ × − +), their font; in every theme
        for name in ("dark", "light", "contrast"):
            self.app.set_theme(name)
            b = self.app.panes[0].buttons
            look = (b["+"].cget("bg"), b["+"].cget("fg"), b["+"].cget("font"), b["+"].hover_bg)
            self.assertEqual((b["="].cget("bg"), b["="].cget("fg"), b["="].cget("font"), b["="].hover_bg), look, name)
            self.assertNotEqual(b["="].cget("bg"), A.T.accent, name)
        self.assertEqual(self.app.add_button.cget("bg"), A.T.accent, "+ Add Calculator keeps its accent")

    def test_high_contrast_inverts_a_key_under_the_mouse(self):
        # (a hidden window gets no mouse events: mouse_on, what <Enter>/<Leave> call, is called here)
        p = self.app.panes[0]
        seven = p.buttons["7"]
        self.assertTrue(seven.bind("<Enter>") and seven.bind("<Leave>"))
        self.assertIs(seven.box, seven, "Dark: no outline (no frame of its own: the button is gridded itself)")
        A.mouse_on(seven, True)
        self.assertEqual((seven.cget("bg"), seven.cget("fg")), (A.T.key_hover, A.T.text), "Dark: the text stays")
        A.mouse_on(seven, False)
        self.app.set_theme("contrast")
        p = self.app.panes[0]
        for k, normal in (("7", ("#000000", "#ffffff")), ("+", ("#000000", "#00ff00")), ("=", ("#000000", "#00ff00"))):
            b = p.buttons[k]
            self.assertEqual(b.cget("activeforeground"), "#000000", "pressed: black text")
            A.mouse_on(b, True)
            self.assertEqual((b.cget("bg"), b.cget("fg")), ("#1aebff", "#000000"), k)
            A.mouse_on(b, False)
            self.assertEqual((b.cget("bg"), b.cget("fg")), normal, k)
        q = self.app.add()
        remove = p.buttons["remove"]
        A.mouse_on(remove, True)
        q.press("remove")  # (p's Remove greyed while the mouse is on it, usable again by the next Add)
        self.app.add()
        self.assertEqual((remove.cget("state"), remove.cget("fg")), ("normal", A.T.remove_text), "red again, not black")


class Fitting(TestData):
    # (user's) FULLY resizable: the roomiest fit level whose measured size fits a calculator; space comes from the
    # big number first, then the padding around every button, and only then the keys' text
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.app = A.App(self.root, show=False)

    def test_each_level_needs_no_more_than_the_one_before(self):
        fits = self.app.fits
        self.assertEqual(len(fits), len(A.FIT_LEVELS))
        for (w0, h0, f0), (w1, h1, f1) in zip(fits, fits[1:]):
            self.assertLessEqual((w1, h1, f1), (max(w0, w1), h0, max(f0, f1)))
            self.assertLessEqual(h1, h0)
            self.assertLessEqual(w1, w0)
        self.assertLess(fits[-1][1], fits[0][1] * 0.6, "the most compact level needs much less height")

    def test_the_number_goes_first_then_the_padding_then_the_keys(self):
        levels = A.FIT_LEVELS
        first_small_key = next(i for i, f in enumerate(levels) if f.key < levels[0].key)
        first_no_pad = next(i for i, f in enumerate(levels) if f.pad == 0)
        self.assertLess(first_no_pad, first_small_key, "the padding goes before the keys' text")
        self.assertTrue(all(f.number < levels[0].number for f in levels[1:first_small_key]),
                        "the number is smaller at every level before the keys shrink")
        self.assertEqual(sorted((f.number for f in levels), reverse=True), [f.number for f in levels])
        drop_number = levels[0].number - levels[first_small_key - 1].number
        self.assertGreater(drop_number, 2 * (levels[0].key - levels[-1].key) / 2, "the number gives the most")

    def test_the_roomiest_level_that_fits(self):
        fits = self.app.fits
        w, h, _ = fits[0]
        self.app.refit_to(w + 50, h + 50, 5000)
        self.assertEqual(self.app.fit, 0, "room for everything: the full size")
        self.app.refit_to(fits[3][0], fits[3][1], 5000)
        self.assertLessEqual(self.app.fit, 3)
        self.assertTrue(fits[self.app.fit][0] <= fits[3][0] and fits[self.app.fit][1] <= fits[3][1])
        self.app.refit_to(fits[3][0], fits[3][1] - 1, 5000)
        self.assertGreater(self.app.fit, 3, "a pixel less: a more compact one")
        self.app.refit_to(10, 10, 5000)
        self.assertEqual(self.app.fit, len(fits) - 1, "nothing fits: the most compact")

    def test_a_level_sets_the_fonts_padding_and_number(self):
        app = self.app
        p = app.panes[0]
        i = len(A.FIT_LEVELS) - 1
        f = A.FIT_LEVELS[i]
        app.refit_to(*app.fits[i][:2], 5000)
        self.assertEqual(app.fit, i)
        self.assertEqual((app.fonts["key"].cget("size"), app.fonts["small"].cget("size"),
                          app.fonts["box"].cget("size"), app.fonts["expr"].cget("size")),
                         (f.key, f.small, f.box, f.label))
        self.assertEqual(f.pad, 0)
        self.assertEqual(self.gap(p), (0, 1), "no padding left: a 1 px line right of and below each key")
        self.assertEqual(int(p.buttons["pct"].cget("pady")), app.px(f.bar_pady))
        self.assertEqual(p.cap, f.number)
        with mock.patch.object(p.number, "winfo_width", return_value=2000):
            p._fit()
        self.assertEqual(tkfont.nametofont(p.number.cget("font")).cget("size"), f.number, "no bigger than the level's")
        q = app.add()
        self.assertEqual((q.cap, self.gap(q)), (f.number, (0, 1)), "a new calculator takes the level in use")
        app.refit_to(*app.fits[0][:2], 5000)
        self.assertEqual((app.fit, app.fonts["key"].cget("size"), p.cap), (0, 14, 50), "roomy again: the full size")
        self.assertEqual(self.gap(p), app.px(1), "(user's) little padding at full size: 1 px each side (was 2)")

    @staticmethod
    def ints(v):
        # a pad as Tk gives it: one number, or (before, after)
        return tuple(int(x) for x in v) if isinstance(v, tuple) else int(v)

    def gap(self, p):
        return self.ints(p.buttons["7"].box.grid_info()["pady"])

    def test_the_number_is_bigger_and_the_padding_small(self):
        # (user's) the number up to 50 (was 30, then 40 under a note line, now gone); 1 px of padding around each key
        # and button at full size, the window's edges and the calculators' gaps small
        self.assertEqual((A.FIT_LEVELS[0].number, A.SIZES[0]), (50, 50))
        self.assertTrue(all(f.number in A.SIZES for f in A.FIT_LEVELS), "every level's largest number is a size")
        self.assertEqual(A.FIT_LEVELS[0].pad, 1)
        self.assertLessEqual(A.EDGE + A.GAP, 5)
        app, s = self.app, self.app.px
        p = app.panes[0]
        self.assertEqual(int(p.grid_info()["padx"]), s(A.GAP))
        self.assertEqual(int(app.top.pack_info()["padx"]), s(A.EDGE))
        self.assertEqual(int(p.buttons["pct"].cget("pady")), s(A.FIT_LEVELS[0].bar_pady))
        self.assertEqual(self.ints(p.buttons["pct"].box.pack_info()["padx"]), (s(A.BOX_GAP), 0),
                         "(user's) some margin between the box and % of Total")
        self.assertEqual(self.ints(p.buttons["remove"].box.pack_info()["padx"]), (s(2), 0))

    def test_the_window_can_get_small(self):
        s = self.app.px
        least_w, least_h, _ = self.app.fits[-1]
        mw, mh = self.root.minsize()
        self.assertLess(mh, s(A.TOP_H + 430) * 0.75, "much smaller than the old minimum (430 px per row)")
        self.assertGreaterEqual(mh, least_h, "never smaller than the most compact calculator")
        self.assertLessEqual(mw, self.app.top_widths[0], "narrower than the full top bar")

    def test_the_top_bar_shortens_when_narrow(self):
        app = self.app
        app.refit_to(1, 1, app.top_widths[-1])
        self.assertEqual((app.total_label.cget("text"), app.add_button.cget("text"), app.count.cget("text")),
                         ("Total:", "+", "1/8"))
        app.refit_to(1, 1, app.top_widths[1])
        self.assertEqual((app.total_label.cget("text"), app.add_button.cget("text"), app.count.cget("text")),
                         ("Total:", "+ Add", "1 of 8"))
        app.refit_to(1, 1, app.top_widths[0] + 10)
        self.assertEqual((app.total_label.cget("text"), app.add_button.cget("text")),
                         ("Total (100%):", "+ Add Calculator"))
        self.assertEqual(int(app.total_entry.cget("width")), 14)

    def test_a_new_theme_is_measured_again(self):
        before = list(self.app.fits)
        self.app.set_theme("contrast")
        self.assertEqual(len(self.app.fits), len(before))
        self.assertGreater(self.app.fits[0][1], before[0][1], "High Contrast's outlines: a little taller")
        self.app.set_theme("light")
        self.assertEqual(self.app.fits, before, "without outlines again: Dark's sizes")

    def test_dark_and_light_are_not_measured_again(self):
        # (optimize: the same sizes, only colours differ) the levels kept, each calculator's padding still the level's
        before = list(self.app.fits)
        with mock.patch.object(A.App, "_measure") as measure:
            self.app.set_theme("light")
        measure.assert_not_called()
        self.assertEqual(self.app.fits, before)
        p = self.app.panes[0]
        self.assertIs(p.level, A.FIT_LEVELS[self.app.fit], "the new calculator has the level's padding")
        self.assertEqual(p.rowconfigure(6)["minsize"], self.app.px(A.FIT_LEVELS[self.app.fit].key_row))

    def test_built_hidden_and_shown_once_at_its_size(self):
        # (user's: at start it showed small and grew, like an animation: Tk showed the window at its first idle, while
        # every fit level was measured on it, then it jumped to its size). The root stays withdrawn here and
        # deiconify is mocked: nothing shows
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        seen = []
        withdraw, geometry, measure = root.withdraw, root.geometry, A.App._measure

        def spy(app):
            seen.append("measure")
            measure(app)

        def size(g=None):
            if g is not None:
                seen.append(("size", g))
            return geometry(g)
        with mock.patch.object(root, "withdraw", side_effect=lambda: (seen.append("hidden"), withdraw())), \
                mock.patch.object(root, "geometry", side_effect=size), \
                mock.patch.object(A.App, "_measure", spy), \
                mock.patch.object(A, "title_bar", side_effect=lambda w: seen.append("title bar")), \
                mock.patch.object(root, "deiconify", side_effect=lambda: seen.append("shown")), \
                mock.patch.object(root, "after"), \
                mock.patch.object(A, "claim_slot", side_effect=lambda: seen.append("slot")) as claim:
            app = A.App(root, show=True)
        claim.assert_called_once_with()  # (a shown copy: its slot, for Update Now's other_copies)
        self.assertEqual(seen[0], "slot", "the slot first (code review: a copy still starting went unseen)")
        del seen[0]
        s = app.px
        self.assertEqual(seen[:2], ["hidden", "measure"], "measured hidden")
        self.assertEqual([x if isinstance(x, str) else x[0] for x in seen[2:]], ["size", "title bar", "shown"],
                         "its size and the title bar first, then shown once")
        self.assertTrue(seen[2][1].startswith(f"{max(s(A.PANE_W + 40), app.top_widths[0])}x{s(A.PANE_H + A.TOP_H)}+"))
        self.assertEqual(app.fit, 0, "the full level from the start")
        self.assertEqual(app.panes[0].number.cget("font"), str(app.number_font(A.FIT_LEVELS[0].number)),
                         "the number at full size, not the last level measured")

    def test_it_starts_inside_its_monitor_s_work_area(self):
        # (code review: placed against the primary screen's full height, under the taskbar on 1080p at 150 %) a small
        # work area: the window fits in it with room for the title bar, and its fit level is the one for that size
        for work, full in (((0, 0, 1280, 450), False), ((100, 50, 3000, 2000), True)):
            root = tk.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            sizes = []
            geometry = root.geometry

            def size(g=None, sizes=sizes, geometry=geometry):
                if g is not None:
                    sizes.append(g)
                return geometry(g)
            with mock.patch.object(A, "monitor_work", return_value=work), \
                    mock.patch.object(root, "geometry", side_effect=size):
                app = A.App(root, show=False)
            w, h, x, y = map(int, re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", sizes[-1]).groups())
            s = app.px
            left, top, right, bottom = work
            self.assertTrue(left <= x and x + w <= right and top <= y and y + h + s(40) <= bottom, (work, sizes[-1]))
            room = h - app.top_h - 2 * s(A.EDGE) - s(A.EDGE - A.GAP) - 2 * s(A.GAP)
            self.assertLessEqual(app.fits[app.fit][1], room, "a level that fits, before it shows")
            self.assertEqual(app.fit == 0, full, "small: a more compact level; roomy: the full one")

    def test_no_note_line_under_the_number(self):
        # (user's: "the total number under the calculation is no longer necessary. Remove it and allow the number to be
        # bigger") nothing between the number and the percentage row; each level's number takes the note's height
        app = self.app
        p = app.panes[0]
        self.assertFalse(hasattr(p, "note"))
        self.assertEqual(p.grid_slaves(row=3), [], "its row: empty")
        self.assertNotIn("note", app.fonts)
        self.assertEqual([f.number for f in A.FIT_LEVELS], [50, 46, 42, 38, 34, 28, 26, 24, 22, 22, 20, 19, 18, 15, 15],
                         "measured: the pane as tall as with the note (40 .. 8 then)")

    def test_the_number_cut_to_its_digits_and_steady(self):
        # (user's: too much padding around the number) the font's empty space over the letters hidden (the descent
        # kept); a long number shrinks its font, never its frame: the keys don't move
        app = self.app
        p = app.panes[0]
        f = app.number_font(A.FIT_LEVELS[0].number)
        em = A.FIT_LEVELS[0].number * p.winfo_fpixels("1p")
        p.update_idletasks()
        box = p.number.box.winfo_reqheight()
        self.assertLess(box, f.metrics("linespace") * 0.8, "the space over the digits hidden")
        self.assertGreater(box, 0.7 * em + f.metrics("descent"), "the digits and the descent kept")
        self.assertEqual((p.number.place_info()["anchor"], p.number.place_info()["rely"]), ("sw", "1"))
        self.assertLess(p.expr.box.winfo_reqheight(), tkfont.nametofont(p.expr.cget("font")).metrics("linespace"))
        p.number.config(text="1,234,567,890,123,456")
        with mock.patch.object(p.number, "winfo_width", return_value=app.px(200)):
            p._fit()
        self.assertLess(tkfont.nametofont(p.number.cget("font")).cget("size"), A.FIT_LEVELS[0].number)
        p.update_idletasks()
        self.assertEqual(p.number.box.winfo_reqheight(), box, "a smaller font: the same frame")

    def test_a_refit_lays_out_first(self):
        # (right after the window showed, the calculator was half laid out: the most compact level flashed by)
        app, root = self.app, self.root
        p = app.panes[0]
        root.update_idletasks()  # (the refit the start queued runs first: called directly, it would stay queued)
        calls = []
        with mock.patch.object(root, "winfo_ismapped", return_value=True), \
                mock.patch.object(root, "update_idletasks", side_effect=lambda: calls.append("layout")), \
                mock.patch.object(p, "winfo_width", side_effect=lambda: calls.append("read") or 2000), \
                mock.patch.object(p, "winfo_height", return_value=2000):
            app._refit()
        self.assertEqual(calls[:2], ["layout", "read"])
        self.assertEqual(app.fit, 0)

    def test_a_waiting_refit_is_cancelled_with_the_window(self):
        # (Tk's idle queue is the thread's: left waiting, another window's update ran it after this one was gone:
        # "invalid command name ..._refit")
        app, root = self.app, self.root
        root.update_idletasks()
        app.schedule_refit()
        due = app._refit_due
        self.assertIn(due, root.tk.splitlist(root.tk.call("after", "info")))
        self.assertIn("_on_destroy", root.bind_class("Tk", "<Destroy>"), "on the window's own class")
        self.assertIn("_on_configure", root.bind_class("Tk", "<Configure>"))
        self.assertEqual((root.bind("<Destroy>"), root.bind("<Configure>")), ("", ""),
                         "not on the root's own tag: every widget in the window has it")
        app._on_destroy(SimpleNamespace(widget=app.panes[0]))
        self.assertEqual(app._refit_due, due, "another widget destroyed: still waiting")
        app._on_destroy(SimpleNamespace(widget=root))
        self.assertIsNone(app._refit_due)
        self.assertNotIn(due, root.tk.splitlist(root.tk.call("after", "info")))

    def test_growing_keeps_the_window_on_its_own_monitor(self):
        # (Tk's screen size is the PRIMARY monitor's: clamped to it, a window on a monitor to the right moved to the
        # main one when a calculator was added)
        root = self.root
        second = (3840, 0, 5760, 1040)
        with mock.patch.object(A, "monitor_work", return_value=second), \
                mock.patch.object(root, "winfo_ismapped", return_value=True), \
                mock.patch.object(root, "winfo_x", return_value=4100), \
                mock.patch.object(root, "winfo_y", return_value=60), \
                mock.patch.object(root, "winfo_width", return_value=400), \
                mock.patch.object(root, "winfo_height", return_value=500), \
                mock.patch.object(root, "geometry") as geometry:
            self.app.add()
        size, x, y = re.match(r"(\d+x\d+)\+(-?\d+)\+(-?\d+)", geometry.call_args.args[0]).groups()
        self.assertGreaterEqual(int(x), 3840, "still on the second monitor")
        self.assertLessEqual(int(x) + int(size.split("x")[0]), 5760)
        self.assertEqual(A.monitor_work(root)[2] > A.monitor_work(root)[0], True, "the real one reads")


class MaxAndRows(TestData):
    # Settings' Max Calculators slider and Two Rows under it: with Two Rows even numbers 2..20 (odd rounded up),
    # without 1..10
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.app = A.App(self.root, show=False)

    def where(self):
        return [(int(p.grid_info()["row"]), int(p.grid_info()["column"])) for p in self.app.panes]

    def stored(self):
        try:
            with open(os.path.join(self.data, settings.FILE), encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return {}

    def slider(self, win):
        sl = win.max_slider
        return sl.lo, sl.hi, sl.step, sl.start, sl.value

    def test_defaults_eight_in_two_rows_even_steps(self):
        win = self.app.open_settings()
        self.assertEqual(self.slider(win), (2, 20, 2, 0, 8), "two rows: even numbers 2..20 on a 0..20 track, at 8")
        self.assertEqual(win.max_label.cget("text"), "8")
        self.assertEqual((win.rows_box.cget("text"), win.rows_box.cget("state")), ("Two Rows", "normal"))
        self.assertEqual(win.rows_icon.cget("text"), self.app.checkbox[1], "ticked")
        self.assertEqual(self.app.count.cget("text"), "1 of 8")
        self.assertEqual(self.stored(), {}, "defaults: no file")

    def test_max_four_two_rows_puts_3_and_4_in_the_second_row(self):
        win = self.app.open_settings()
        win.max_slider.set(4)
        self.assertEqual((win.max_label.cget("text"), self.app.count.cget("text")), ("4", "1 of 4"))
        for _ in range(5):
            self.app.add()
        self.assertEqual(len(self.app.panes), 4, "no more than the max")
        self.assertEqual(self.where(), [(0, 0), (0, 1), (1, 0), (1, 1)])
        self.assertEqual((self.app.add_button.cget("state"), self.app.count.cget("text")), ("disabled", "4 of 4"))
        self.assertEqual(self.stored(), {"MaxCalcs": 4})
        win.toggle_rows()
        self.assertEqual(self.where(), [(0, 0), (0, 1), (0, 2), (0, 3)], "Two Rows off: one row")
        self.assertEqual(self.stored(), {"MaxCalcs": 4, "TwoRows": False})
        self.assertEqual(win.rows_icon.cget("text"), self.app.checkbox[0])
        self.assertEqual(self.slider(win), (1, 10, 1, 0, 4), "one row: 1..10 in ones on a 0..10 track")
        win.toggle_rows()
        self.assertEqual(self.where(), [(0, 0), (0, 1), (1, 0), (1, 1)])
        win.max_slider.set(6)
        self.assertEqual(self.where(), [(0, 0), (0, 1), (0, 2), (1, 0)], "max 6: three in the first row")
        self.assertEqual(self.app.add_button.cget("state"), "normal")

    def test_two_rows_move_in_even_numbers(self):
        win = self.app.open_settings()
        sl = win.max_slider
        for value, shown in ((5, 6), (7, 8), (1, 2), (19, 20), (25, 20), (0, 2)):
            sl.set(value)
            self.assertEqual(sl.value, shown, f"{value}: the even number above")
        self.assertEqual(self.app.max_calcs(), 2)
        sl.set(10)
        sl.set(sl.value + sl._delta(1))
        self.assertEqual(sl.value, 12, "Right: the next even number")
        sl.set(sl.value + sl._delta(-5))
        self.assertEqual(sl.value, 8, "PageDown: 4 down (whole steps)")
        with mock.patch.object(sl, "winfo_width", return_value=sl.pad * 2 + 180):
            self.assertEqual([sl.value_at(sl.pad + x) for x in (-50, 0, 9, 27, 90, 180, 999)], [2, 2, 2, 4, 10, 20, 20],
                             "a click: the nearest even number (never under 2)")
            self.assertEqual(sl.x_of(10), sl.pad + 90, "10 in the middle of the track")
            self.assertEqual((sl.x_of(2), sl.x_of(20)), (sl.pad + 18, sl.pad + 180))

    def test_switching_to_two_rows_rounds_an_odd_max_up(self):
        win = self.app.open_settings()
        win.toggle_rows()  # (off: 1..10)
        win.max_slider.set(9)
        self.assertEqual((self.app.max_calcs(), self.stored()), (9, {"MaxCalcs": 9, "TwoRows": False}))
        win.toggle_rows()
        self.assertEqual((self.app.max_calcs(), win.max_slider.value, win.max_label.cget("text")), (10, 10, "10"))
        self.assertEqual(self.stored(), {"MaxCalcs": 10}, "the max stored as shown")
        self.assertEqual(self.app.count.cget("text"), "1 of 10")

    def test_switching_to_one_row_limits_the_max_to_ten(self):
        win = self.app.open_settings()
        win.max_slider.set(16)
        win.toggle_rows()
        self.assertEqual((self.app.max_calcs(), win.max_slider.value, win.max_label.cget("text")), (10, 10, "10"))
        self.assertEqual(self.slider(win), (1, 10, 1, 0, 10))
        self.assertEqual(self.stored(), {"MaxCalcs": 10, "TwoRows": False})
        win.max_slider.set(25)
        self.assertEqual(win.max_slider.value, 10, "no more than 10 in one row")

    def test_the_max_never_changes_the_window_s_width(self):
        # ("1 of 8" -> "1 of 10" once made the top bar, the window's minimum and so the window 16 px wider)
        widths = set()
        for n in (2, 8, 10, 20):
            self.app.set_max(n)
            self.root.update_idletasks()
            widths.add((self.app.count.winfo_reqwidth(), self.app.top.winfo_reqwidth(), self.root.minsize()))
        self.assertEqual(len(widths), 1, widths)
        font = tkfont.nametofont(self.app.count.cget("font"))
        self.assertLessEqual(font.measure("20 of 20"), self.app.count.winfo_reqwidth(), "the longest fits")

    def test_stored_values_that_don_t_fit_the_rows(self):
        # (a settings file written by hand: the max made right when read)
        settings.set("MaxCalcs", 15)
        self.assertEqual(self.app.max_calcs(), 16, "two rows: the even number above")
        settings.set("TwoRows", False)
        self.assertEqual(self.app.max_calcs(), 10, "one row: at most 10")

    def test_lowering_the_max_closes_the_extra_calculators(self):
        for _ in range(5):
            self.app.add()
        for i, p in enumerate(self.app.panes):
            p.press(str(i + 1))
        first, second, sixth = self.app.panes[0], self.app.panes[1], self.app.panes[5]
        self.assertIs(self.app.active, sixth)
        win = self.app.open_settings()
        win.max_slider.set(2)
        self.assertEqual(self.app.panes, [first, second], "the last ones closed, the first ones kept")
        self.assertFalse(sixth.winfo_exists())
        self.assertEqual([p.number.cget("text") for p in self.app.panes], ["1", "2"], "their numbers kept")
        self.assertIs(self.app.active, second, "the active one closed: the last one left")
        self.assertEqual((self.app.add_button.cget("state"), self.app.count.cget("text")), ("disabled", "2 of 2"))
        self.assertEqual(self.where(), [(0, 0), (1, 0)])
        first.press("5")
        self.app.activate(first)
        win.max_slider.set(4)
        self.assertEqual(len(self.app.panes), 2, "raising it opens none")
        self.assertIs(self.app.active, first, "an active one that stays, stays active")

    def test_unticking_two_rows_closes_those_past_ten(self):
        win = self.app.open_settings()
        win.max_slider.set(14)
        for _ in range(13):
            self.app.add()
        self.assertEqual(len(self.app.panes), 14)
        win.toggle_rows()
        self.assertEqual((len(self.app.panes), self.app.count.cget("text")), (10, "10 of 10"))
        self.assertEqual(self.where(), [(0, c) for c in range(10)])

    def test_two_rows_greyed_at_a_max_of_one(self):
        win = self.app.open_settings()
        win.toggle_rows()
        win.max_slider.set(1)
        self.assertEqual(win.rows_box.cget("state"), "disabled")
        win.toggle_rows()
        self.assertFalse(win.rows_var.get(), "greyed: nothing changes")
        self.assertIsNone(self.app.add(), "one at most")
        win.max_slider.set(2)
        self.assertEqual(win.rows_box.cget("state"), "normal")

    def test_a_drag_down_and_back_closes_nothing(self):
        # (code review: every drag step was applied: 8 → 4 → 8 in one drag closed calculators 5-8 for good) a drag
        # only shows its value; the release applies it
        for _ in range(7):
            self.app.add()
        for i, p in enumerate(self.app.panes):
            p.press(str(i + 1))
        win = self.app.open_settings()
        sl = win.max_slider
        for v in (6, 4, 2, 4, 8):
            sl.set(v, False)  # (what <B1-Motion> does)
            self.assertEqual((len(self.app.panes), win.max_label.cget("text")), (8, str(v)), v)
        sl._apply()
        self.assertEqual([p.number.cget("text") for p in self.app.panes], [str(i) for i in range(1, 9)])
        self.assertEqual(self.app.max_calcs(), 8)
        sl.set(6, False)
        sl._apply()
        self.assertEqual((len(self.app.panes), self.app.max_calcs()), (6, 6), "let go lower: then applied")
        sl.set(4)
        self.assertEqual(len(self.app.panes), 4, "a key: at once")

    def test_the_slider_by_mouse_and_keys(self):
        win = self.app.open_settings()
        win.toggle_rows()  # (one row: 1..10 in ones)
        sl = win.max_slider
        with mock.patch.object(sl, "winfo_width", return_value=sl.pad * 2 + 180):
            self.assertEqual((sl.value_at(0), sl.value_at(sl.pad), sl.value_at(sl.pad + 180), sl.value_at(9999)),
                             (1, 1, 10, 10), "the track's ends and past them")
            self.assertEqual(sl.value_at(sl.pad + 100), 6, "past the middle")
            self.assertEqual((sl.value_at(sl.pad + 90), sl.value_at(sl.pad + 5)), (5, 1), "the middle; never under 1")
            self.assertEqual(sl.x_of(5), sl.pad + 90, "5 in the middle of the track")
            self.assertEqual((sl.x_of(1), sl.x_of(10)), (sl.pad + 18, sl.pad + 180))
            sl._press(SimpleNamespace(x=sl.pad + 72))
            self.assertEqual((sl.value, win.max_label.cget("text"), self.app.max_calcs()), (4, "4", 8),
                             "pressed: shown, not applied yet")
            sl._apply()  # (what the release does)
        self.assertEqual(self.app.max_calcs(), 4)
        for key in ("<Left>", "<Right>", "<Up>", "<Down>", "<Home>", "<End>", "<Prior>", "<Next>", "<B1-Motion>",
                    "<ButtonRelease-1>"):
            self.assertTrue(sl.bind(key), key)
        self.assertEqual((sl._delta(1), sl._delta(-1), sl._delta(5), sl._delta(-5)), (1, -1, 5, -5))
        sl.set(0)
        self.assertEqual(sl.value, 1)

    def test_kept_for_next_time(self):
        win = self.app.open_settings()
        win.max_slider.set(6)
        win.toggle_rows()
        settings.forget()
        root2 = tk.Tk()
        root2.withdraw()
        try:
            app2 = A.App(root2, show=False)
            self.assertEqual((app2.max_calcs(), app2.two_rows(), app2.count.cget("text")), (6, False, "1 of 6"))
        finally:
            root2.destroy()

    def test_narrow_panes_show_a_short_row(self):
        p = self.app.panes[0]
        p._fit_bar(p.full_w - 10)
        b = p.buttons
        self.assertTrue(p.compact)
        self.assertEqual((b["pct"].cget("text"), b["remove"].cget("text"), int(p.pct_entry.cget("width"))),
                         ("%", self.app.close_icon[1], 1))
        self.assertEqual(p.title.cget("text"), "Calc 1", "a short title too")
        self.app.add()
        self.assertEqual(p.title.cget("text"), "Calc 1", "renumbering keeps it short")
        p._fit_bar(p.full_w + 10)
        self.assertEqual((b["pct"].cget("text"), b["remove"].cget("text"), int(p.pct_entry.cget("width"))),
                         ("% of Total", "Remove", 7), "wide enough again")
        self.assertEqual(p.title.cget("text"), "Calculator 1")
        p._fit_bar(1)
        self.assertFalse(p.compact, "not laid out yet: left as it is")

    def test_many_in_a_row_fit_the_screen(self):
        # (10 in one row, or 20 in two, don't fit whole percentage rows on a 1920 px screen: the columns get what
        # fits, the panes go short)
        settings.set("TwoRows", False)
        settings.set("MaxCalcs", 10)
        with mock.patch.object(self.root, "winfo_screenwidth", return_value=1920):
            for _ in range(9):
                self.app.add()
            s = self.app.px
            cols = [self.app.area.grid_columnconfigure(c) for c in range(10)]
            self.assertTrue(all(c["weight"] == 1 for c in cols))
            self.assertLessEqual(cols[0]["minsize"], (1920 - s(70)) // 10 - s(6),
                                 "narrower than a whole percentage row: what fits")
            self.assertLessEqual(self.root.minsize()[0], 1920 - s(40))
        self.assertEqual(self.where(), [(0, c) for c in range(10)])


class History(TestData):
    # (Windows' Calculator: a history icon at the display's top right, the history over the keypad)
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.app = A.App(self.root, show=False)
        self.p = self.app.panes[0]

    def keys(self, *keys):
        for k in keys:
            self.p.press(k)

    def key(self, keysym, char="", state=0):
        self.app._on_key(SimpleNamespace(keysym=keysym, char=char, state=state, widget=self.root))

    def shown(self):
        # the open panel's entries: (sum, result) as shown
        return [(s.cget("text"), r.cget("text")) for _, s, r in self.p.history.entries]

    def test_an_icon_at_the_display_top_right(self):
        b = self.p.buttons["history"]
        self.assertIn(b.cget("text"), (A.HISTORY_ICON, "↺"))
        info = b.box.grid_info()
        self.assertEqual((int(info["row"]), int(info["column"]), info["sticky"]), (0, 3, "ne"))
        self.assertEqual(int(self.p.title.grid_info()["columnspan"]), 3, "the title left of it")

    def test_it_opens_over_the_keypad_empty_at_first(self):
        before = (self.p.winfo_reqwidth(), self.p.winfo_reqheight())
        self.p.buttons["history"].invoke()
        h = self.p.history
        self.assertIsNotNone(h)
        info = h.grid_info()
        self.assertEqual((int(info["row"]), int(info["rowspan"]), int(info["columnspan"])), (4, 6, 4),
                         "over the percentage row and the keypad; the display stays")
        self.assertEqual((self.p.winfo_reqwidth(), self.p.winfo_reqheight()), before, "the pane's size unchanged")
        texts = [w.cget("text") for w in h.inner.winfo_children()]
        self.assertEqual(texts, ["There's no history yet"])
        self.assertEqual(h.clear_button.box.winfo_manager(), "", "no bin while empty")
        self.p.buttons["history"].invoke()
        self.assertIsNone(self.p.history, "the icon again closes it")
        self.assertFalse(h.winfo_exists())

    def test_newest_first_and_a_click_puts_one_back(self):
        self.app.total_var.set("1000")
        self.keys(*"12+3=", "7", "×", "6", "=")
        self.p.pct_entry.delete(0, "end")
        self.p.pct_entry.insert(0, "10")
        self.keys("pct")
        self.p.press("history")
        self.assertEqual(self.shown(), [("7 × 6 =", "42"), ("12 + 3 =", "15")])
        self.assertEqual(self.p.history.clear_button.box.winfo_manager(), "pack", "the bin with entries")
        row, s, r = self.p.history.entries[1]
        self.assertTrue(all(w.bind("<Button-1>") and w.bind("<Button-3>") for w in (row, s, r)))
        self.p.recall(1)  # (what a click on it does: a hidden window gets no clicks)
        self.assertIsNone(self.p.history, "closed")
        self.assertEqual((self.p.number.cget("text"), self.p.expr.cget("text")), ("15", "12 + 3 ="))
        self.assertIsNone(self.p.pct_mode, "percentage mode ends")
        self.assertEqual(self.p.pct_entry.get(), "1.5", "its percentage, as after its =")
        self.app.total_var.set("2000")
        self.assertEqual((self.p.number.cget("text"), self.p.pct_entry.get()), ("15", "0.75"),
                         "it doesn't follow the Total: its percentage does")
        self.keys("+", "5", "=")
        self.assertEqual(self.p.number.cget("text"), "20", "an operator goes on with it")

    def test_delete_one_and_clear_all(self):
        self.keys(*"1+1=2+2=")
        self.p.press("history")
        h = self.p.history
        h.delete(0)
        self.assertEqual(self.shown(), [("1 + 1 =", "2")])
        h.clear_button.invoke()
        self.assertIs(self.p.history, h, "still open")
        self.assertEqual(self.p.engine.history, [])
        self.assertEqual([w.cget("text") for w in h.inner.winfo_children()], ["There's no history yet"])
        self.assertEqual(self.p.number.cget("text"), "4", "the calculator keeps its number")

    def test_the_keyboard(self):
        # (user's: no keyboard shortcuts) Ctrl+H, Ctrl+Shift+D and Esc do nothing to the history; a typed key still
        # closes it and counts
        self.keys(*"9×9=")
        self.key("h", "\x08", state=0x4)
        self.assertIsNone(self.p.history, "Ctrl+H opens nothing")
        self.key("D", "\x04", state=0x5)
        self.assertEqual(len(self.p.engine.history), 1, "Ctrl+Shift+D clears nothing")
        self.p.press("history")
        self.key("Escape", "\x1b")
        self.assertIsNotNone(self.p.history, "Esc doesn't close it")
        self.assertEqual(self.p.number.cget("text"), "81", "nor clear the calculator")
        self.key("7", "7")
        self.assertIsNone(self.p.history, "a key closes it")
        self.assertEqual(self.p.number.cget("text"), "7", "and counts")

    def test_a_click_on_the_display_closes_it(self):
        self.p.press("history")
        self.p._clicked()
        self.assertIsNone(self.p.history)

    def test_each_calculator_its_own_kept_across_themes(self):
        q = self.app.add()
        self.keys(*"2+2=")
        q.press("3")
        q.press("×")
        q.press("3")
        q.press("=")
        self.app.set_theme("contrast")
        p, q = self.app.panes
        self.assertEqual([h[1] for h in p.engine.history], ["4"])
        self.assertEqual([h[1] for h in q.engine.history], ["9"])
        p.press("history")
        row, s, r = p.history.entries[0]
        p.history.light(row, True)
        self.assertEqual((row.cget("bg"), s.cget("fg"), r.cget("fg")), ("#1aebff", "#000000", "#000000"),
                         "High Contrast: inverted under the mouse")
        p.history.light(row, False)
        self.assertEqual((row.cget("bg"), s.cget("fg"), r.cget("fg")), ("#000000", A.T.dim, "#ffffff"))
        self.assertEqual(p.history.cget("highlightbackground"), "#ffffff", "a white edge")



class CopyPaste(TestData):
    # (user's) a right-click on a calculator's display: Copy and Paste (the clipboard replaced: never the user's)
    def setUp(self):
        super().setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.app = A.App(self.root, show=False)
        self.app.total_var.set("")  # (these were written for an empty Total: it starts at 0, user's)
        self.p = self.app.panes[0]
        self.clip = ["12,500.75"]
        second = self.app.add()
        for name, fake in (("clipboard_clear", lambda: self.clip.clear()),
                           ("clipboard_append", lambda text: self.clip.append(text)),
                           ("clipboard_get", self.get)):
            for w in (self.p, second):
                p = mock.patch.object(w, name, side_effect=fake)
                p.start()
                self.addCleanup(p.stop)
        self.app.activate(self.p)

    def get(self):
        if not self.clip:
            raise tk.TclError("CLIPBOARD selection doesn't exist")
        return "".join(self.clip)

    def menu(self, pane):
        with mock.patch.object(tk.Menu, "tk_popup") as popup:
            pane.edit_menu(SimpleNamespace(x_root=10, y_root=20))
        popup.assert_called_once_with(10, 20)
        m = self.app.copy_menu
        return {m.entrycget(i, "label"): m.entrycget(i, "state") for i in range(2)}

    def test_a_right_click_on_the_display_opens_it(self):
        p = self.p
        for w in (p.title, p.expr, p.expr.box, p.number, p.number.box):
            self.assertTrue(w.bind("<Button-3>"), w)
        self.assertFalse(p.bar.bind("<Button-3>"), "not the percentage row")
        self.assertEqual(self.menu(p), {"Copy": "normal", "Paste": "normal"})
        other = self.app.panes[1]
        self.menu(other)
        self.assertIs(self.app.active, other, "its calculator active")
        menu = self.app.copy_menu
        self.menu(p)
        self.assertIs(self.app.copy_menu, menu, "one menu")

    def test_copy_puts_the_number_shown_on_the_clipboard(self):
        for k in "1234.5":
            self.p.press(k)
        self.p.copy()
        self.assertEqual(self.clip, ["1,234.5"])
        for k in "÷0=":
            self.p.press(k)
        self.assertEqual(self.menu(self.p)["Copy"], "disabled", "an error: nothing to copy")

    def test_the_thousands_separator_comma_space_or_none_and_copy(self):
        # (user's: a Settings pulldown, comma (default), space, none; "the space is just margin, not a real space, so
        # the number can be copy and paste": a thin space shown, Copy gives the digits alone)
        p, thin = self.p, " "
        for k in "1234567.5+1=":
            p.press(k)
        self.assertEqual((p.number.cget("text"), p.expr.cget("text")), ("1,234,568.5", "1,234,567.5 + 1 ="))
        p.press("history")
        self.app.set_separator("space")
        self.assertEqual(settings.get("Separator"), "space")
        self.assertEqual((p.number.cget("text"), p.expr.cget("text")),
                         (f"1{thin}234{thin}568.5", f"1{thin}234{thin}567.5 + 1 ="), "a thin space: a gap")
        _, sum_, result = p.history.entries[0]
        self.assertEqual((sum_.cget("text"), result.cget("text")),
                         (f"1{thin}234{thin}567.5 + 1 =", f"1{thin}234{thin}568.5"), "the open history too")
        p.copy()
        self.assertEqual(self.clip, ["1234568.5"], "Copy: the digits alone, no space")
        f = self.app.number_font(A.SIZES[0])
        text = p.number.cget("text")
        self.assertEqual(sum(f.measure(c) for c in text), f.measure(text), "fit_font's sum of widths holds")
        self.app.set_separator("none")
        self.assertEqual((p.number.cget("text"), p.history.entries[0][2].cget("text")), ("1234568.5", "1234568.5"))
        p.copy()
        self.assertEqual(self.clip, ["1234568.5"])
        settings.forget()
        root2 = tk.Tk()
        root2.withdraw()
        try:
            A.App(root2, show=False)
            self.assertEqual(A.SEP, "", "the next start: none")
        finally:
            root2.destroy()
        self.app.set_separator("comma")
        self.assertEqual(p.number.cget("text"), "1,234,568.5")
        p.copy()
        self.assertEqual(self.clip, ["1,234,568.5"], "Copy with commas: as shown")
        self.assertFalse(os.path.exists(os.path.join(self.data, settings.FILE)), "comma: the default, no file")
        self.app.set_separator("dots")
        self.assertEqual(A.SEP, ",", "an unknown one: nothing")

    def test_paste_types_the_clipboard_s_number(self):
        self.app.total_var.set("50,000")
        self.p.pct_entry.insert(0, "10")
        self.p.press("pct")
        self.p.paste()
        self.assertEqual(self.p.number.cget("text"), "12,500.75")
        self.assertIsNone(self.p.pct_mode, "% of Total ends: the number is the user's")
        self.assertEqual(self.p.pct_entry.get(), "25.0015", "its percentage of the Total")
        self.p.press("+")
        self.clip[:] = ["0.25"]
        self.p.paste()
        self.p.press("=")
        self.assertEqual(self.p.number.cget("text"), "12,501")

    def key(self, char, keycode, widget=None, state=0x4):
        self.app._on_key(SimpleNamespace(keysym=char, char=char, keycode=keycode, state=state,
                                         widget=widget or self.root))

    def test_ctrl_c_and_ctrl_v_on_the_active_calculator(self):
        # (user's: Ctrl+C and Ctrl+V; not in the README)
        for k in "42":
            self.p.press(k)
        self.key("\x03", 67)
        self.assertEqual(self.clip, ["42"], "Ctrl+C: the active calculator's number")
        other = self.app.panes[1]
        self.app.activate(other)
        self.key("\x16", 86)
        self.assertEqual(other.number.cget("text"), "42", "Ctrl+V: into the active one")
        self.clip[:] = ["7"]
        self.app.activate(self.p)
        self.key("", 86)
        self.assertEqual(self.p.number.cget("text"), "7", "by the key's code too (another keyboard layout)")
        self.key("\x16", 86, widget=self.app.total_entry)
        self.key("\x16", 86, widget=self.p.pct_entry)
        self.assertEqual(self.p.number.cget("text"), "7", "in a box: the box's own paste, not the calculator's")
        self.key("v", 86, state=0)
        self.assertEqual(self.p.number.cget("text"), "7", "without Ctrl: nothing")
        for k in "÷0=":
            self.p.press(k)
        self.clip[:] = ["x"]
        self.key("\x03", 67)
        self.assertEqual(self.clip, ["x"], "an error: nothing copied")

    def test_no_number_on_the_clipboard_pastes_nothing(self):
        for text in ([], ["hello"], ["12345678901234567"]):
            self.clip[:] = text
            self.assertEqual(self.menu(self.p)["Paste"], "disabled", text)
            with mock.patch.object(self.p, "bell") as bell:
                self.p.paste()
            bell.assert_called_once()
            self.assertEqual(self.p.number.cget("text"), "0")

    # (user's) the percentage box's own Copy and Paste, as the display's: its right-click menu, Ctrl+C / Ctrl+V
    def box_menu(self, pane):
        with mock.patch.object(tk.Menu, "tk_popup") as popup:
            pane.box_menu(SimpleNamespace(x_root=10, y_root=20))
        popup.assert_called_once_with(10, 20)
        m = self.app.copy_menu
        return {m.entrycget(i, "label"): m.entrycget(i, "state") for i in range(2)}

    def test_a_right_click_on_the_percentage_box_opens_it_for_the_box(self):
        other = self.app.panes[1]
        box = other.pct_entry
        self.assertTrue(box.bind("<Button-3>"))
        self.clip[:] = ["12.5 %"]
        self.assertEqual(self.box_menu(other), {"Copy": "disabled", "Paste": "normal"}, "an empty box: no Copy")
        self.assertIs(self.app.active, other, "its calculator active")
        m = self.app.copy_menu
        self.menu(self.p)
        self.assertIs(self.app.copy_menu, m, "the display's menu")
        self.box_menu(other)
        m.invoke(1)
        self.assertEqual(box.get(), "12.5", "Paste: into the box")
        self.assertEqual((self.p.pct_entry.get(), other.number.cget("text")), ("", "0"),
                         "not another calculator's box, not the number")
        self.clip[:] = ["hello"]
        self.assertEqual(self.box_menu(other), {"Copy": "normal", "Paste": "disabled"})
        m.invoke(0)
        self.assertEqual(self.clip, ["12.5"], "Copy: the box's percentage")
        self.clip[:] = ["7"]
        self.menu(other)
        m.invoke(1)
        self.assertEqual((other.number.cget("text"), box.get()), ("7", "12.5"), "the display's again: the number")

    def test_box_copy_takes_the_selection_or_all_of_it(self):
        box = self.p.pct_entry
        box.insert(0, "12.75")
        self.p.box_copy()
        self.assertEqual(self.clip, ["12.75"], "no selection: all of it")
        box.selection_range(0, 2)
        self.p.box_copy()
        self.assertEqual(self.clip, ["12"], "a selection: only that")
        box.selection_clear()
        box.delete(0, "end")
        self.clip[:] = ["x"]
        self.p.box_copy()
        self.assertEqual(self.clip, ["x"], "an empty box: nothing copied")

    def test_box_paste_replaces_it_as_if_typed(self):
        self.app.total_var.set("7,000")
        for k in "1000=":
            self.p.press(k)
        self.assertEqual((self.p.pct_entry.get(), self.p.box_auto), ("14.2857", True))
        self.clip[:] = [" 25 %"]
        with mock.patch.object(self.app, "changed") as changed, \
                mock.patch.object(self.p.pct_entry, "focus_set") as focus:
            self.p.box_paste()
        changed.assert_called()  # (a save due)
        focus.assert_called_once_with()  # (the keyboard in the box: Enter = % of Total)
        self.assertEqual(self.p.pct_entry.get(), "25")
        self.assertEqual(self.p.pct_entry.index("insert"), 2, "the cursor at its end")
        self.assertEqual((self.p.box_auto, self.p.box_exact), (False, None), "the user's percentage now")
        self.assertEqual(self.p.number.cget("text"), "1,000", "the number stays")
        self.p.press("pct")
        self.assertEqual(self.p.number.cget("text"), "1,750", "% of Total takes it")

    def test_no_percentage_on_the_clipboard_pastes_nothing_into_the_box(self):
        self.p.pct_entry.insert(0, "5")
        for text in ([], ["hello"], ["-5"], ["1234567"], ["12,500.75"], ["1e3"]):
            self.clip[:] = text
            self.assertEqual(self.box_menu(self.p)["Paste"], "disabled", text)
            with mock.patch.object(self.p, "bell") as bell:
                self.p.box_paste()
            bell.assert_called_once()
            self.assertEqual(self.p.pct_entry.get(), "5", text)

    def test_ctrl_c_and_ctrl_v_in_the_box(self):
        box = self.p.pct_entry
        self.assertTrue(box.bind("<Control-Key>"))
        box.insert(0, "40")

        def key(char, keycode):
            return self.p._box_key(SimpleNamespace(keysym=char, char=char, keycode=keycode, state=0x4, widget=box))
        self.assertEqual(key("\x03", 67), "break", "not Tk's own as well")
        self.assertEqual(self.clip, ["40"], "Ctrl+C: the box's percentage")
        self.clip[:] = ["2.5%"]
        self.assertEqual(key("", 86), "break")
        self.assertEqual(box.get(), "2.5", "Ctrl+V by the key's code (another keyboard layout): replaces it")
        self.assertEqual(self.p.number.cget("text"), "0", "not the calculator's")
        self.assertIsNone(key("\x18", 88), "Ctrl+X: Tk's own")
        self.assertEqual((box.get(), self.clip), ("2.5", ["2.5%"]))


if __name__ == "__main__":
    unittest.main()
