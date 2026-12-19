# One calculator's logic, like Windows' Standard calculator: immediate execution (2 + 3 × 4 = 20), "="
# again repeats the last operation, an operator pressed twice replaces the first. Exact decimals (Decimal:
# 0.1 + 0.2 = 0.3). No GUI here (app.py draws it; tests drive it directly).
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

MAX_DIGITS = 16  # digits a typed number can have
SHOWN = 16  # significant digits a result keeps
LIMIT = 10 ** 100  # a result this big or bigger: Overflow
DIV0 = "Cannot divide by zero"
OVERFLOW = "Overflow"
OPS = ("+", "−", "×", "÷")
HISTORY = 20  # calculations a calculator's history keeps (Windows' Calculator: 20)


def group(raw: str) -> str:
    # "1234567.5" -> "1,234,567.5" (what is typed keeps its decimals as typed: "12." stays "12.")
    if "e" in raw.lower():
        return raw
    sign = "-" if raw.startswith("-") else ""
    body = raw[1:] if sign else raw
    whole, dot, frac = body.partition(".")
    return sign + f"{int(whole or '0'):,}" + dot + frac


def rounded(d: Decimal) -> Decimal:
    # to SHOWN significant digits, trailing zeros dropped
    with localcontext() as c:
        c.prec = SHOWN
        d = +d
    return d.normalize() if d else Decimal(0)


def raw_of(d: Decimal) -> str:
    # a result as an entry string Decimal reads back ("1250", "0.125", "1.5E+20")
    d = rounded(d)
    if d.adjusted() >= SHOWN or (d and d.adjusted() < -10):
        return f"{d:E}".replace("E+", "e+").replace("E-", "e-")
    return f"{d:f}"


def show(d: Decimal) -> str:
    # a number as shown: grouped, at most SHOWN significant digits; huge or tiny ones as 1.5e+20
    return group(raw_of(d))


def parse_number(text: str) -> Decimal | None:
    # The total typed on top: "5,000", " 1234.5 " -> Decimal; empty, junk, not finite, or (non-zero) 1e100 or more or
    # under 1e-99 -> None (code review: "1e-5000" and "1e999999" made every share and percentage raise, a box at
    # every keystroke; the calculators' own limit is 1e100)
    t = text.strip().replace(",", "").replace(" ", "")
    if not t:
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    if not d.is_finite() or (d and not -100 < d.adjusted() < 100):
        return None
    return d


def paste_text(text: str) -> str | None:
    # (the display's right-click Paste) The clipboard's number as a calculator takes a typed one ("1,234.56" ->
    # "1234.56", " -5 " -> "-5", "1e3" -> "1000"); None when it isn't one or a calculator can't type it (more than
    # MAX_DIGITS digits, 1e100 or more)
    t = text.strip().replace(",", "").replace(" ", "").replace("\u00a0", "")
    if not t or len(t) > 100 or not all(c in "0123456789.+-eE" for c in t):
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    if not d.is_finite() or abs(d) >= LIMIT:
        return None
    raw = f"{d:f}"
    if sum(c.isdigit() for c in raw) > MAX_DIGITS:  # (as typing counts them: "0.5" is 2)
        return None
    return raw.lstrip("-") if not d else raw


PCT_DIGITS = 6  # the "% of Total" box: digits it takes (and one decimal point)


def ok_percent(text: str) -> bool:
    # what the "% of Total" box may hold while typing: digits and one point, at most PCT_DIGITS digits
    return (len(text) <= PCT_DIGITS + 1 and text.count(".") <= 1 and all(c in "0123456789." for c in text)
            and sum(c != "." for c in text) <= PCT_DIGITS)


def parse_percent(text: str) -> Decimal | None:
    # the box's percentage ("5.64" -> 5.64); empty, a lone point or more than the box takes -> None
    t = text.strip()
    if not t or t == "." or not ok_percent(t):
        return None
    return Decimal(t)


def paste_percent(text: str) -> str | None:
    # (the percentage box's Paste) The clipboard's percentage as the box takes it (" 12.5 % " -> "12.5", "1,000" ->
    # "1000"; spaces, NBSP and commas dropped, one "%" at the end); None when the box can't hold it (a sign, an
    # exponent, more than PCT_DIGITS digits: as typing it would be refused)
    if len(text) > 100:
        return None
    t = "".join(text.replace(",", "").split())
    if t.endswith("%"):
        t = t[:-1]
    return t if parse_percent(t) is not None else None


def share_of(pct: Decimal, total: Decimal) -> Decimal:
    # pct % of total (5.64 % of 5,000 = 282)
    with localcontext() as c:
        c.prec = 34
        return total * pct / 100


def percent_of(value: Decimal, total: Decimal | None) -> Decimal | None:
    # value as an exact percentage of total (520 of 5,000 -> 10.4); None without a total
    if not total:
        return None
    with localcontext() as c:
        c.prec = 34
        return value * 100 / total


def pct_text(p: Decimal | None) -> str:
    # a percentage as the "% of Total" box takes it (14.285714... -> "14.2857"): as many decimals as the box's
    # PCT_DIGITS digits leave, rounded half up, no trailing zeros; "" when it can't (none, negative, a million % or
    # more)
    if p is None or p < 0:
        return ""
    whole = max(1, p.adjusted() + 1) if p else 1  # (digits before the point: "0" counts one)
    if whole > PCT_DIGITS:
        return ""
    text = f"{p.quantize(Decimal(1).scaleb(whole - PCT_DIGITS), rounding=ROUND_HALF_UP):f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text if ok_percent(text) else ""  # (rounded up to 1,000,000: too long)


def percent_text(value: Decimal, total: Decimal | None) -> str:
    # value as a percentage of total, as the box takes it (520 of 5,000 -> "10.4"; "" when it can't)
    return pct_text(percent_of(value, total))


class Engine:
    __slots__ = ("entry", "exact", "acc", "op", "fresh", "done", "last", "error", "expr", "replace", "history")

    def __init__(self):
        # History: each "=" that calculates, newest first: (its sum "12 + 3 =", the result as entry string, its exact
        # value);
        # C keeps it (as Windows' Calculator does); errors and a lone "5 =" add nothing
        self.history: list[tuple[str, str, Decimal]] = []
        self.clear()

    def clear(self) -> None:
        # C: everything
        self.entry = "0"  # the number shown, as typed (raw: no grouping)
        # the exact value behind a shown result or share (entry = it rounded to SHOWN digits); None: what is shown
        # was typed. Going on from a result uses it (code review: 1 ÷ 3 = × 3 = gave 0.9999999999999999)
        self.exact: Decimal | None = None
        self.acc: Decimal | None = None  # the left operand
        self.op: str | None = None  # the operator waiting for its right operand
        self.fresh = False  # the next digit starts a new number (after an operator or a result)
        self.replace = False  # the number shown was put there (put): an operand, but typing replaces it
        self.done = False  # "=" was the last key: a digit starts a new calculation
        self.last: tuple[str, Decimal] | None = None  # (op, operand) "=" repeats
        self.error: str | None = None
        self.expr = ""  # the line above the number: "12 + ", "12 + 3 ="

    def value(self) -> Decimal:
        return Decimal(self.entry) if self.exact is None else self.exact

    def text(self) -> str:
        return self.error or group(self.entry)

    def _start(self) -> None:
        # a key that types into a number: after an error or a finished "=", a new calculation; after "=" the last
        # operation stays for "=" (as Windows' Calculator: "5 + 3 = 2 =" is "2 + 3 =", 5; code review: it gave 2)
        if self.error is not None:
            self.clear()
        elif self.done:
            self.acc, self.op, self.expr, self.done = None, None, "", False

    def digit(self, d: str) -> None:
        self._start()
        self.exact = None
        if self.fresh or self.replace:
            self.entry, self.fresh, self.replace = d, False, False
            return
        if self.entry in ("0", "-0"):
            self.entry = self.entry[:-1] + d
        elif sum(ch.isdigit() for ch in self.entry) < MAX_DIGITS:
            self.entry += d

    def point(self) -> None:
        self._start()
        self.exact = None
        if self.fresh or self.replace:
            self.entry, self.fresh, self.replace = "0.", False, False
        elif "." not in self.entry and "e" not in self.entry:
            self.entry += "."

    def backspace(self) -> None:
        if self.error is not None:
            self.clear()
            return
        if self.fresh or self.done or self.replace:
            if self.done:
                self.expr = ""  # (a result is not typed: only its sum goes)
            return
        self.entry, self.exact = self.entry[:-1], None
        if self.entry in ("", "-", "-0"):
            self.entry = "0"

    def clear_entry(self) -> None:
        # CE: the number being typed; after "=" (or an error) everything
        if self.error is not None or self.done:
            self.clear()
            return
        self.entry, self.exact, self.fresh, self.replace = "0", None, False, False

    def negate(self) -> None:
        if self.error is not None:
            return
        if self.entry in ("0", "0."):
            return
        if self.exact is not None:
            self.exact = -self.exact
            self.entry = raw_of(self.exact)
        elif "e" in self.entry or self.fresh:
            self.entry = raw_of(-self.value())
        else:
            self.entry = self.entry[1:] if self.entry.startswith("-") else "-" + self.entry
        if self.fresh and self.op is not None and not self.done:
            # (± on the number shown after an operator: it is the second number now, as Windows' Calculator has it;
            # typing still replaces it. Code review: the next operator skipped it, "5 + ± + 1 =" gave 6, not 1)
            self.fresh, self.replace = False, True

    def _calc(self, a: Decimal, op: str, b: Decimal) -> Decimal | None:
        with localcontext() as c:
            c.prec = 34
            if op == "+":
                r = a + b
            elif op == "−":
                r = a - b
            elif op == "×":
                r = a * b
            else:
                if not b:
                    self.error = DIV0
                    return None
                r = a / b
        if abs(r) >= LIMIT:
            self.error = OVERFLOW
            return None
        return r

    def operator(self, op: str) -> None:
        if self.error is not None:
            return
        v = self.value()
        if self.op is not None and not self.fresh and not self.done:
            r = self._calc(self.acc, self.op, v)
            if r is None:
                self.expr = ""
                return
            self.acc = r
        elif self.op is None or self.done:
            self.acc = v
        self.op, self.fresh, self.done, self.replace = op, True, False, False
        self.entry, self.exact = raw_of(self.acc), self.acc
        self.expr = f"{show(self.acc)} {op}"

    def equals(self) -> None:
        if self.error is not None:
            self.clear()
            return
        v = self.value()
        if self.op is not None:
            a, op, b = self.acc, self.op, v
        elif self.last is not None:
            a, (op, b) = v, self.last
        else:
            self.expr = f"{show(v)} ="
            self.fresh = self.done = True
            return
        r = self._calc(a, op, b)
        if r is None:
            self.expr = ""
            return
        self.expr = f"{show(a)} {op} {show(b)} ="
        self.last, self.op, self.acc = (op, b), None, r
        self.entry, self.exact = raw_of(r), r
        self.fresh = self.done = True
        self.replace = False
        self.history.insert(0, (self.expr, self.entry, r))
        del self.history[HISTORY:]

    def recall(self, i: int) -> None:
        # a history entry back in the calculator: its result shown with its sum above, as right after its "="
        # (a digit starts a new calculation, an operator goes on with the result, its exact value: code review, the
        # rounded one made 1 ÷ 3 = (recalled) × 3 = 0.9999999999999999)
        expr, raw, exact = self.history[i]
        self.clear()
        self.entry, self.exact, self.expr = raw, exact, expr
        self.fresh = self.done = True

    def forget(self, i: int | None = None) -> None:
        # one history entry deleted, or (None) all of them
        if i is None:
            self.history.clear()
        elif 0 <= i < len(self.history):
            del self.history[i]

    def paste(self, raw: str) -> None:
        # a pasted number (paste_text's), as if typed: after "=" a new calculation, after an operator its second number
        self._start()
        self.exact = None
        self.entry, self.fresh, self.replace = raw, False, False

    def put(self, value: Decimal) -> None:
        # A number made outside the keypad (% of Total) becomes the number shown: the second operand of an
        # operator waiting for one ("1000 +" then 5.64 % of the Total: "=" adds them), else a new
        # calculation. Typing replaces it, as it does a result
        if self.error is not None:
            self.clear()
        elif self.done or self.op is None:
            self.acc, self.op, self.last, self.expr, self.done = None, None, None, "", False
        if abs(value) >= LIMIT:
            self.error, self.expr = OVERFLOW, ""
            return
        self.entry, self.exact = raw_of(value), value
        self.fresh, self.replace = False, True
