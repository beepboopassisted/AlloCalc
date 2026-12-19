# The calculator logic (engine.py): Windows Standard calculator behaviour, exact decimals, the Total's
# parsing and the percentage of it
from __future__ import annotations

import unittest
from decimal import Decimal

from src import engine as E


def run(keys: str) -> E.Engine:
    # keys: digits . + − × ÷ = and n (±), b (⌫), e (CE), c (C)
    e = E.Engine()
    for k in keys.split():
        for ch in (k if k.isdigit() or set(k) <= set("0123456789.") else [k]):
            {"+": lambda: e.operator("+"), "−": lambda: e.operator("−"), "×": lambda: e.operator("×"),
             "÷": lambda: e.operator("÷"), "=": e.equals, "n": e.negate, "b": e.backspace, "e": e.clear_entry,
             "c": e.clear, ".": e.point}.get(ch, lambda: e.digit(ch))()
    return e


class Typing(unittest.TestCase):
    def test_digits_point_and_grouping(self):
        self.assertEqual(run("1234567.50").text(), "1,234,567.50")
        self.assertEqual(run("0 0 7").text(), "7")
        self.assertEqual(run(". 5").text(), "0.5")
        self.assertEqual(run("1 . . 2").text(), "1.2", "one point only")

    def test_at_most_16_digits(self):
        self.assertEqual(run("1" * 20).text(), "1,111,111,111,111,111")

    def test_backspace(self):
        self.assertEqual(run("1 2 3 b").text(), "12")
        self.assertEqual(run("5 b").text(), "0")
        self.assertEqual(run("5 n b").text(), "0", "-5 less its digit: 0, not -")

    def test_negate(self):
        self.assertEqual(run("5 n").text(), "-5")
        self.assertEqual(run("5 n n").text(), "5")
        self.assertEqual(run("0 n").text(), "0")
        self.assertEqual(run("2 + 3 = n").text(), "-5", "a result too")

    def test_negate_after_an_operator_is_the_second_number(self):
        # (code review: the next operator skipped it) as Windows' Calculator: 5 + negate(5)
        self.assertEqual(run("5 + n + 1 =").text(), "1", "5 + -5, then + 1")
        self.assertEqual(run("5 + n × 2 =").text(), "0")
        self.assertEqual(run("5 + n =").text(), "0")
        self.assertEqual(run("5 + n n + 1 =").text(), "11", "twice: 5 again")
        self.assertEqual(run("5 + n 2 =").text(), "7", "typing replaces it")
        self.assertEqual(run("5 + n b =").text(), "0", "⌫ leaves it, as a result")
        self.assertEqual(run("2 + 3 = n + 1 =").text(), "-4", "after = as before")


class Calculating(unittest.TestCase):
    def test_immediate_execution_like_windows_standard(self):
        self.assertEqual(run("2 + 3 × 4 =").text(), "20")

    def test_exact_decimals(self):
        self.assertEqual(run("0.1 + 0.2 =").text(), "0.3")
        self.assertEqual(run("1 ÷ 3 × 3 =").text(), "1")

    def test_the_line_above_shows_the_sum(self):
        e = run("12 +")
        self.assertEqual(e.expr, "12 +")
        e.digit("3")
        e.equals()
        self.assertEqual(e.expr, "12 + 3 =")
        self.assertEqual(e.text(), "15")

    def test_equals_again_repeats_the_last_operation(self):
        self.assertEqual(run("10 + 5 = = =").text(), "25")

    def test_an_operator_pressed_twice_replaces_the_first(self):
        self.assertEqual(run("8 + × 2 =").text(), "16")

    def test_a_running_total_shows_after_each_operator(self):
        e = run("5 + 5 +")
        self.assertEqual(e.text(), "10")

    def test_equals_without_a_second_number_uses_the_shown_one(self):
        self.assertEqual(run("5 + =").text(), "10")

    def test_a_digit_after_equals_starts_anew(self):
        e = run("2 + 3 = 7")
        self.assertEqual(e.text(), "7")
        self.assertEqual(e.expr, "")
        e.operator("+")
        e.digit("1")
        e.equals()
        self.assertEqual(e.text(), "8")

    def test_a_new_number_then_equals_repeats_the_last_operation(self):
        # (code review: it gave the number alone) as Windows' Calculator: "5 + 3 = 2 =" is "2 + 3 ="
        e = run("5 + 3 = 2 =")
        self.assertEqual((e.text(), e.expr), ("5", "2 + 3 ="))
        self.assertEqual(run("10 × 2 = 5 = =").text(), "20", "again: 5 × 2 × 2")
        self.assertEqual(run("5 + 3 = 2 + 1 =").text(), "3", "an operator: a new sum")
        self.assertEqual(run("5 + 3 = c 2 =").text(), "2", "C forgets it")
        self.assertEqual(run("5 =").text(), "5", "nothing to repeat")

    def test_an_operator_after_equals_goes_on_with_the_result(self):
        self.assertEqual(run("2 + 3 = × 2 =").text(), "10")

    def test_ce_and_c(self):
        self.assertEqual(run("5 + 3 e 4 =").text(), "9", "CE: only the number being typed")
        e = run("5 + 3 c")
        self.assertEqual((e.text(), e.expr, e.op), ("0", "", None))
        self.assertEqual(run("2 + 3 = e").expr, "", "CE after a result: everything")

    def test_division_by_zero_then_any_key_starts_again(self):
        e = run("5 ÷ 0 =")
        self.assertEqual(e.text(), E.DIV0)
        e.operator("+")
        self.assertEqual(e.text(), E.DIV0, "operators wait")
        e.digit("4")
        self.assertEqual((e.text(), e.error), ("4", None))

    def test_big_and_tiny_results(self):
        self.assertEqual(run("99999999 × 99999999 × 99999999 =").text(), "9.999999700000003e+23")
        self.assertEqual(run("1 ÷ 3 =").text(), "0.3333333333333333")
        self.assertEqual(run("1 ÷ 1000000000000 =").text(), "1e-12")
        e = run("9999999999999999 ×")
        for _ in range(10):  # (× 999999999 ten times: about 1e106, past LIMIT only at the last "=")
            e.operator("×")
            e.digit("9" * 9)
        e.equals()
        self.assertEqual(e.text(), E.OVERFLOW)

    def test_value_is_exact(self):
        self.assertEqual(run("1250").value(), Decimal("1250"))


class TotalAndPercent(unittest.TestCase):
    def test_the_total_is_read_with_or_without_separators(self):
        self.assertEqual(E.parse_number("5,000"), Decimal(5000))
        self.assertEqual(E.parse_number(" 1 234.5 "), Decimal("1234.5"))
        for bad in ("", "  ", "abc", "1.2.3", "inf", "nan"):
            self.assertIsNone(E.parse_number(bad), bad)

    def test_the_percentage_box_takes_six_digits_and_one_point(self):
        for ok in ("", "5", "5.64", "123456", "12345.6", ".5", "5.", "0.0001"):
            self.assertTrue(E.ok_percent(ok), ok)
        for bad in ("1234567", "123.4567", "1.2.3", "5%", "-5", "1,5", "²", " 5", "12345678"):
            self.assertFalse(E.ok_percent(bad), bad)
        self.assertEqual(E.PCT_DIGITS, 6)
        self.assertEqual(E.parse_percent("5.64"), Decimal("5.64"))
        for none in ("", ".", "1234567"):
            self.assertIsNone(E.parse_percent(none), none)

    def test_a_share_of_the_total(self):
        self.assertEqual(E.show(E.share_of(Decimal("5.64"), Decimal(5000))), "282")
        self.assertEqual(E.show(E.share_of(Decimal("33.3333"), Decimal(300))), "99.9999")
        self.assertEqual(E.show(E.share_of(Decimal(150), Decimal(-80))), "-120")

    def test_a_number_as_a_percentage_the_box_takes(self):
        # (user's: the percentage recalculated after "=" and for a number typed alone) as many decimals as the box's
        # 6 digits leave, rounded half up, no trailing zeros; "" when the box can't hold it
        def p(v, t):
            return E.percent_text(Decimal(v), None if t is None else Decimal(t))
        self.assertEqual([p("520", "5000"), p("750", "5000"), p("5000", "5000"), p("1", "3"), p("2", "3")],
                         ["10.4", "15", "100", "33.3333", "66.6667"])
        self.assertEqual([p("1", "30000"), p("0.0000001", "100"), p("99.999996", "100")], ["0.00333", "0", "100"])
        self.assertEqual([p("5", None), p("5", "0"), p("-5", "100"), p("5", "-100")], ["", "", "", ""],
                         "no Total, a zero one, negative")
        self.assertEqual([p("999999", "1000"), p("9999994", "1000"), p("9999996", "1000"), p("10000000", "1")],
                         ["99999.9", "999999", "", ""], "a million % or more (also once rounded up): too long")
        for v, t in (("1", "7"), ("123.456789", "1000"), ("3", "0.0007")):
            self.assertTrue(E.ok_percent(p(v, t)), "always what the box takes")

    def test_going_on_from_a_result_uses_it_exactly(self):
        # (code review: after "=" the next operation took the 16-digit number shown: 1 ÷ 3 = × 3 = 0.9999999999999999;
        # Windows' Calculator: 1)
        def run(keys):
            e = E.Engine()
            for k in keys:
                if k.isdigit():
                    e.digit(k)
                elif k == "=":
                    e.equals()
                elif k == "n":
                    e.negate()
                elif k == "s":  # (a third put in, as % of Total puts a share)
                    e.put(Decimal(1) / Decimal(3))
                else:
                    e.operator(k)
            return e.text()
        self.assertEqual([run("1÷3=×3="), run("100÷3=×3="), run("1÷3=n×3="), run("1÷3==×9=")], ["1", "100", "-1", "1"])
        self.assertEqual(run("s×3="), "1", "a share put in: exact too")
        self.assertEqual(run("1÷3=5+1="), "6", "a number typed after =: as typed")
        self.assertEqual(run("1÷3=×"), "0.3333333333333333", "shown rounded all the same")

    def test_a_total_far_out_is_no_total(self):
        # (code review: "1e-5000" and "1e999999" as the Total made every share and percentage raise: a box at every
        # keystroke) beyond the calculators' own range (1e100) or under 1e-99 it is not a Total; zero still is
        self.assertEqual([E.parse_number(t) for t in ("1e-5000", "1e999999", "1e100", "-1e100", "1e-100")], [None] * 5)
        self.assertEqual([E.parse_number(t) for t in ("1e99", "-9.9e99", "1e-99", "0e-5000")],
                         [Decimal("1e99"), Decimal("-9.9e99"), Decimal("1e-99"), Decimal(0)])
        self.assertEqual(E.pct_text(Decimal("1e5000")), "", "a huge percentage: no digits counted by int()")
        self.assertEqual(E.pct_text(Decimal("1e-5000")), "0")
        self.assertEqual(E.pct_text(E.percent_of(Decimal("1e99"), Decimal("1e-99"))), "")
        self.assertEqual(E.pct_text(E.percent_of(Decimal(1), Decimal(7))), "14.2857")


class Put(unittest.TestCase):
    # % of Total puts a number into the calculator
    def test_alone_it_starts_a_new_calculation_and_typing_replaces_it(self):
        e = run("7 + 3 =")
        e.put(Decimal(282))
        self.assertEqual((e.text(), e.expr), ("282", ""))
        e.operator("+")
        e.digit("8")
        e.equals()
        self.assertEqual(e.text(), "290", "an operand like a typed number")
        e.put(Decimal(282))
        e.digit("5")
        self.assertEqual(e.text(), "5", "a digit replaces it")
        e.put(Decimal(282))
        e.backspace()
        self.assertEqual(e.text(), "282", "⌫ leaves it (it wasn't typed)")

    def test_after_an_operator_it_is_the_second_number(self):
        e = run("1000 +")
        e.put(Decimal(282))
        self.assertEqual((e.text(), e.expr), ("282", "1,000 +"))
        e.equals()
        self.assertEqual((e.text(), e.expr), ("1,282", "1,000 + 282 ="))
        e = run("1000 × 3")
        e.put(Decimal("0.5"))
        e.operator("+")
        self.assertEqual(e.text(), "500", "replaces the number being typed")

    def test_after_an_error_or_too_big(self):
        e = run("5 ÷ 0 =")
        e.put(Decimal(9))
        self.assertEqual((e.text(), e.error), ("9", None))
        e.put(Decimal(10) ** 100)
        self.assertEqual(e.text(), E.OVERFLOW)


class History(unittest.TestCase):
    def test_each_equals_that_calculates_newest_first(self):
        e = run("12 + 3 = = 2 × 4 =")
        self.assertEqual([h[:2] for h in e.history], [("2 × 4 =", "8"), ("15 + 3 =", "18"), ("12 + 3 =", "15")],
                         "repeated = adds again; the newest first")
        e = run("2 + 3 + 4 =")
        self.assertEqual([h[:2] for h in e.history], [("5 + 4 =", "9")],
                         "the sum as the line above the number showed it")
        e = run("1 ÷ 3 =")
        self.assertEqual(e.history[0][2], e.exact, "with its exact value")

    def test_nothing_for_errors_a_lone_equals_or_a_running_result(self):
        self.assertEqual(run("5 ÷ 0 =").history, [])
        self.assertEqual(run("5 =").history, [])
        self.assertEqual(run("2 + 3 +").history, [])

    def test_a_big_result_kept_as_shown(self):
        e = run("1" * 16 + " × " + "1" * 16 + " = × =")
        self.assertEqual(e.history[0][1], e.entry)
        self.assertIn("e+", e.history[0][1])

    def test_c_and_ce_keep_it_and_it_keeps_twenty(self):
        e = run("1 + 1 = c 2 e")
        self.assertEqual(len(e.history), 1)
        for n in range(30):
            e.digit("1")
            e.operator("+")
            e.digit(str(n % 10))
            e.equals()
        self.assertEqual(len(e.history), E.HISTORY)
        self.assertEqual(E.HISTORY, 20)
        self.assertEqual(e.history[0][:2], ("1 + 9 =", "10"), "the oldest went")

    def test_recall_is_like_its_equals_just_pressed(self):
        e = run("12 + 3 = 7 × 6 =")
        e.recall(1)
        self.assertEqual((e.text(), e.expr), ("15", "12 + 3 ="))
        e.operator("+")
        e.digit("5")
        e.equals()
        self.assertEqual((e.text(), e.expr), ("20", "15 + 5 ="), "an operator goes on with it")
        e.recall(0)
        e.digit("9")
        self.assertEqual((e.text(), e.expr), ("9", ""), "a digit starts anew")
        e = run("5 ÷ 0 =")
        e.history.append(("1 + 1 =", "2", Decimal(2)))
        e.recall(0)
        self.assertEqual((e.text(), e.error), ("2", None), "after an error too")
        e = run("12 + 3 = 1 +")
        e.recall(0)
        self.assertEqual((e.op, e.acc, e.last), (None, None, None), "nothing waiting from before")

    def test_going_on_from_a_recalled_result_is_exact(self):
        # (code review: the rounded result, as before the fix for going on after "=")
        for a, b in (("1", "3"), ("100", "3"), ("2", "7")):
            e = run(f"{a} ÷ {b} = 4 + 4 =")
            e.recall(1)
            e.operator("×")
            for d in b:
                e.digit(d)
            e.equals()
            self.assertEqual(e.text(), a, f"{a} ÷ {b} recalled × {b}")

    def test_forget_one_or_all(self):
        e = run("1 + 1 = 2 + 2 = 3 + 3 =")
        e.forget(1)
        self.assertEqual([h[1] for h in e.history], ["6", "2"])
        e.forget(5)
        self.assertEqual(len(e.history), 2, "not there: nothing")
        e.forget()
        self.assertEqual(e.history, [])
        self.assertEqual(e.text(), "6", "the number stays")



class Paste(unittest.TestCase):
    # (the display's right-click Paste) a number on the clipboard, as a calculator takes a typed one
    def test_numbers_as_typed(self):
        for text, raw in (("1,234.56", "1234.56"), (" -5 ", "-5"), ("+7", "7"), ("1e3", "1000"), ("1 234", "1234"),
                          ("0.000001", "0.000001"), ("1.50", "1.50"), ("-0.00", "0.00"), ("00012", "12"),
                          ("1234567890123456", "1234567890123456"), ("12\u00a0000", "12000")):
            self.assertEqual(E.paste_text(text), raw, text)

    def test_what_a_calculator_can_t_take(self):
        for text in ("", "abc", "$5", "12345678901234567", "0.1234567890123456", "1e100", "nan", "inf", "1/2",
                     "5%", "1.2.3", "x" * 200):
            self.assertIsNone(E.paste_text(text), text)

    def test_as_if_typed(self):
        e = run("1 + 2 =")
        e.paste("10")
        self.assertEqual((e.text(), e.expr), ("10", ""), "after = a new calculation")
        e = run("1 +")
        e.paste("4")
        e.equals()
        self.assertEqual(e.text(), "5", "the second number of a sum waiting")
        e = run("1 ÷ 3 =")
        e.paste("2")
        e.digit("5")
        self.assertEqual(e.text(), "25", "typing goes on from it")


class PastePercent(unittest.TestCase):
    # (the percentage box's Paste) a percentage on the clipboard, as the box takes a typed one
    def test_percentages_as_the_box_takes_them(self):
        for text, want in (("12.5", "12.5"), (" 12.5 % ", "12.5"), ("12.5%", "12.5"), ("1,000", "1000"),
                           (" 33%\r\n", "33"), ("12.5\t%", "12.5"), (".5", ".5"), ("5.", "5."),
                           ("123456", "123456"), ("1234.56", "1234.56"), ("0", "0"), ("007", "007")):
            got = E.paste_percent(text)
            self.assertEqual(got, want, text)
            self.assertTrue(E.ok_percent(got), "always what the box takes")

    def test_what_the_box_can_t_take(self):
        for text in ("", " ", "%", ".", "%%", "5%%", "%5", "-5", "+5", "1e3", "1234567", "12345.67", "1.2.3", "abc",
                     "12%5", "5 of 10", "nan", "x" * 200, "5" + " " * 200):
            self.assertIsNone(E.paste_percent(text), repr(text))


if __name__ == "__main__":
    unittest.main()
