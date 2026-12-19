# Save Calculators (Settings → Show Advanced, user's; every part off by default): the calculators open, each one's
# percentage box and its % of Total (the percentage, while on), saved in FILE in the save directory and put back at the
# next start. Save History (SaveHistory; user's: "saves history, calculations from all the calculators, and the total
# amount") adds each calculator's calculation (the engine: number, sum waiting), its history, and the Total.
# Save Directory (SaveDir; "" = the data folder): a new one gets the save (moved), or its own save is loaded (asked).
# Encrypt Save File: every line encrypted (cipher.py) with the key file KEY_FILE in the data folder, never the save
# directory; the key file there = encryption on (as dep's dep.key).
# THE FILE (user's: "format the save file so it is easy to just save the changes"): one record per line, UTF-8 JSON
# (encrypted: each line the base64 of its encrypted JSON). The first line holds the whole save
# {"Format", "Calcs": [{field: value}], "Active", "Total"}; each later save APPENDS one line with only what changed
# since: {"Count": calculators, "Set": {"<index>": {field: value}}, "Active", "Total"} (any of them). Read back by
# replaying the lines; a last line cut short (a crash while appending) is left out. Written whole again (atomically:
# .tmp + os.replace) for the first save, every COMPACT_AT lines, when another AlloCalc window wrote it since
# (its size or time differs from this window's last write), and for a new directory, encryption or Save History.
# WHEN (user's): SAVE_MS 3 s after the last change (each change waits again: more may come; App.changed), and at once
# when the window closes (App.quit: its X, Update Now) or Windows ends the session (WM_SAVE_YOURSELF); only when what
# it holds changed (a theme switch, a refit: nothing). A save there that can't be opened (another passcode, a newer
# AlloCalc's, unreadable) is never written over (`locked`), told once; a damaged one is replaced.
# Loaded only while Save Calculators is on (at start), or by Settings.
import json
import os
from collections import namedtuple
from decimal import Decimal, InvalidOperation

from . import app as A
from . import settings
from .engine import DIV0, HISTORY, OPS, OVERFLOW, Engine, ok_percent

FILE = "AlloCalc.save"
KEY_FILE = "AlloCalc.key"
FORMAT = 1
KIND = "calcs"  # (an encrypted line's kind: cipher.Cipher.encrypt)
SAVE_MS = 3000
COMPACT_AT = 100  # lines: then written whole again (one line)
TEXTS = {
    "key": "The calculators saved in {0} need another passcode.\n\nIn Settings, tick Encrypt Save File and enter it "
           "to get them back. Until then nothing is saved there.",
    "newer": "The calculators saved in {0} are from a newer AlloCalc: they can't be read here, and nothing is saved "
             "there.",
    "unreadable": "The calculators saved in {0} can't be read: {1}\n\nNothing is saved there this time.",
    "damaged": "The calculators saved in {0} were damaged: the next save replaces them.",
    "write": "The calculators can't be saved in {0}: {1}\n\nAlloCalc tries again at the next change.",
    "load": "Calculators are already saved in {0}.\n\nLoad them? No replaces them with the ones open now.",
    "off": "Turn off Save Calculators?\n\nThe calculators saved in {0} are deleted.",
    "notDeleted": "The calculators saved in {0} couldn't be deleted: {1}",
    "wrong": "That passcode doesn't open the calculators saved in {0}.",
    "noKey": "The passcode can't be kept in {0}: {1}",
    "noDir": "The calculators saved in {0} can't be used: {1}",
    "notPlain": "The calculators saved in {0} can't be written unencrypted: {1}\n\nThey stay encrypted.",
}
# A save as read: `state` (None: none there, or `problem`: "key", "newer", "damaged", "unreadable:<why>"), its lines,
# the file's (size, time) when read, whether its lines are encrypted, whether it ends cleanly (not: written whole next)
Loaded = namedtuple("Loaded", "state problem lines stamp encrypted clean")
NONE = Loaded(None, "", 0, None, False, True)


def tell(parent, text: str) -> None:
    from tkinter import messagebox
    messagebox.showwarning("AlloCalc", text, parent=parent)


def ask(parent, text: str) -> bool:
    from tkinter import messagebox
    return messagebox.askyesno("AlloCalc", text, parent=parent)


def folder() -> str:
    return settings.get("SaveDir") or settings.folder()


def path(where: str | None = None) -> str:
    return os.path.join(where or folder(), FILE)


def same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _why(e: OSError) -> str:
    return e.strerror or str(e)


def stamp(p: str):
    # (size, modification time) of a file, None without one: another window's write changes it
    try:
        st = os.stat(p)
    except OSError:
        return None
    return st.st_size, st.st_mtime_ns


# ---- the key file (Encrypt Save File)

def key_path() -> str:
    return os.path.join(settings.folder(), KEY_FILE)


def read_key() -> bytes | None:
    try:
        with open(key_path(), "rb") as fh:
            key = fh.read()
    except OSError:
        return None
    return key if len(key) == 128 else None  # (cipher.KEY_LEN; cipher not loaded for this)


def _replace(p: str, raw: bytes) -> None:
    # written atomically (.tmp + os.replace); OSError raised
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(raw)
        os.replace(tmp, p)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


# ---- the lines

def encode(record: dict, key: bytes | None) -> bytes:
    # one line (without its line break): the record's JSON, or with a key the base64 of it encrypted
    data = json.dumps(record, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if key is None:
        return data
    import base64
    from . import cipher
    return base64.b64encode(cipher.Cipher(key).encrypt(data, KIND))


def _first(rec) -> dict:
    # the whole save a first line (or a line written whole) holds; ValueError when it isn't one, "newer" a newer one's
    if not isinstance(rec, dict) or type(rec.get("Format")) is not int:
        raise ValueError(rec)
    if rec["Format"] > FORMAT:
        raise LookupError("newer")
    calcs = rec.get("Calcs")
    if not isinstance(calcs, list) or not calcs or not all(isinstance(c, dict) for c in calcs):
        raise ValueError(calcs)
    return {"Calcs": [dict(c) for c in calcs], "Active": rec.get("Active"), "Total": rec.get("Total")}


def apply(state: dict, rec) -> dict:
    # a line of changes put onto the save so far (a whole one: the save from then on); ValueError when it isn't one
    if isinstance(rec, dict) and "Format" in rec:
        return _first(rec)
    if not isinstance(rec, dict):
        raise ValueError(rec)
    calcs = state["Calcs"]
    if "Count" in rec:
        n = rec["Count"]
        if type(n) is not int or not 1 <= n <= settings.MAX_LIMIT:
            raise ValueError(n)
        del calcs[n:]
        calcs.extend({} for _ in range(n - len(calcs)))
    sets = rec.get("Set", {})
    if not isinstance(sets, dict):
        raise ValueError(sets)
    for i, fields in sets.items():
        if not i.isdigit() or int(i) >= len(calcs) or not isinstance(fields, dict):
            raise ValueError(i)
        calcs[int(i)].update(fields)
    for name in ("Active", "Total"):
        if name in rec:
            state[name] = rec[name]
    return state


def changes(old: dict, new: dict) -> dict:
    # what a line of changes holds to make `old` into `new` ({}: nothing changed): the number of calculators if it
    # changed, each calculator's fields that differ (a new one: all of them), the active one, the Total
    out = {}
    was, now = old["Calcs"], new["Calcs"]
    if len(now) != len(was):
        out["Count"] = len(now)
    sets = {}
    for i, c in enumerate(now):
        prev = was[i] if i < len(was) else {}
        fields = {k: v for k, v in c.items() if k not in prev or prev[k] != v}
        if fields:
            sets[str(i)] = fields
    if sets:
        out["Set"] = sets
    for name in ("Active", "Total"):
        if new.get(name) != old.get(name):
            out[name] = new.get(name)
    return out


def parse(raw: bytes, key: bytes | None) -> Loaded:
    # the save a file's bytes hold, replayed line by line
    lines = raw.split(b"\n")
    clean = lines[-1] == b""  # (every line written ends with a line break)
    if clean:
        lines.pop()
    if not lines:
        return Loaded(None, "damaged", 0, None, False, False)
    encrypted = not lines[0].startswith(b"{")
    opener = None
    if encrypted:
        import base64
        import binascii
        from . import cipher
        if key is None:
            try:
                return Loaded(None, "key" if cipher.is_encrypted(base64.b64decode(lines[0], validate=True))
                              else "damaged", 0, None, True, clean)
            except (ValueError, binascii.Error):
                return Loaded(None, "damaged", 0, None, True, clean)
        opener = cipher.Cipher(key)
    state, used = None, 0
    for i, line in enumerate(lines):
        last = i == len(lines) - 1
        try:
            if encrypted:
                try:
                    data = opener.decrypt(base64.b64decode(line, validate=True), KIND)
                except cipher.CipherError:
                    if i == 0:
                        return Loaded(None, "key", 0, None, True, clean)
                    raise ValueError(line) from None
            elif line.startswith(b"{"):
                data = line
            else:
                raise ValueError(line)
            rec = json.loads(data.decode("utf-8"))
            state = _first(rec) if state is None else apply(state, rec)
        except LookupError:
            return Loaded(None, "newer", 0, None, encrypted, clean)
        except (ValueError, TypeError, AttributeError):  # (binascii.Error, CipherError's: ValueErrors too)
            if last and state is not None:  # (cut short: a crash while appending; what came before stands)
                clean = False
                break
            return Loaded(None, "damaged", 0, None, encrypted, False)
        used += 1
    return Loaded(state, "", used, None, encrypted, clean)


def load(where: str | None = None) -> Loaded:
    # the save in that directory (the save directory)
    p = path(where)
    try:
        with open(p, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        return NONE
    except OSError as e:
        return Loaded(None, "unreadable:" + _why(e), 0, None, False, False)
    got = parse(raw, read_key())
    return got._replace(stamp=stamp(p))


def write_whole(state: dict, where: str, key: bytes | None) -> None:
    # the save as one line (the others gone); OSError raised
    _replace(path(where), encode({"Format": FORMAT, **state}, key) + b"\n")


# ---- what is saved

def _dec(v) -> Decimal | None:
    # a saved number (a string, as str(Decimal) wrote it) or None; anything else: ValueError
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > 200:
        raise ValueError(v)
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise ValueError(v) from None
    if not d.is_finite():
        raise ValueError(v)
    return d


def _str(v) -> str | None:
    return None if v is None else str(v)


def engine_state(e: Engine) -> dict:
    # a calculation (its history apart: `history_state`, a line of changes then only holds it when it changed)
    return {"Entry": e.entry, "Exact": _str(e.exact), "Acc": _str(e.acc), "Op": e.op,
            "Last": None if e.last is None else [e.last[0], str(e.last[1])], "Error": e.error, "Expr": e.expr,
            "Fresh": e.fresh, "Done": e.done, "Replace": e.replace}


def history_state(e: Engine) -> list:
    return [[expr, raw, str(exact)] for expr, raw, exact in e.history]


def engine_from(d, history) -> Engine:
    # a saved calculation and history back; anything off: ValueError (that calculator starts fresh)
    if not isinstance(d, dict):
        raise ValueError(d)
    e = Engine()
    entry = d.get("Entry")
    _dec(entry)
    if entry is None or not isinstance(entry, str):
        raise ValueError(entry)
    e.entry, e.exact, e.acc = entry, _dec(d.get("Exact")), _dec(d.get("Acc"))
    op, last, error, expr = d.get("Op"), d.get("Last"), d.get("Error"), d.get("Expr", "")
    if op is not None and op not in OPS or error not in (None, DIV0, OVERFLOW):
        raise ValueError(op)
    if not isinstance(expr, str) or len(expr) > 200:
        raise ValueError(expr)
    if last is not None:
        if not isinstance(last, list) or len(last) != 2 or last[0] not in OPS:
            raise ValueError(last)
        last = (last[0], _dec(last[1]))
        if last[1] is None:
            raise ValueError(last)
    if op is not None and e.acc is None:
        raise ValueError(op)
    e.op, e.last, e.error, e.expr = op, last, error, expr
    for name in ("Fresh", "Done", "Replace"):
        v = d.get(name, False)
        if not isinstance(v, bool):
            raise ValueError(v)
        setattr(e, name.lower(), v)
    if history is None:
        history = []
    if not isinstance(history, list):
        raise ValueError(history)
    for item in history[:HISTORY]:
        if not isinstance(item, list) or len(item) != 3 or not all(isinstance(x, str) for x in item):
            raise ValueError(item)
        if _dec(item[1]) is None or len(item[0]) > 200:
            raise ValueError(item)
        e.history.append((item[0], item[1], _dec(item[2])))
    return e


def state_of(app, full: bool) -> dict:
    # what the calculators open hold, as saved: each one's box and percentage (while % of Total is on); full (Save
    # History) also its calculation, its history, whether the box holds its number's own percentage (and that
    # exactly), and the Total (else None)
    calcs = []
    for p in app.panes:
        c = {"Box": p.box_text(), "Pct": _str(p.pct_mode)}   # (its percentage, whatever it shows: _render)
        if full:
            c.update(Auto=p.box_auto, Exact=_str(p.box_exact), Engine=engine_state(p.engine),
                     History=history_state(p.engine))
        calcs.append(c)
    return {"Calcs": calcs, "Active": app.panes.index(app.active) if app.active in app.panes else 0,
            "Total": app.total_var.get() if full else None}


def pane_states(state: dict, full: bool, most: int) -> tuple[list[tuple], int, str | None]:
    # (CalcPane's state per calculator, the active one, the Total (None: not saved)) of a save: at most `most`
    # calculators; anything off in one calculator: that part as new. Not full: the boxes and percentages only, each box
    # as typed (a box that held its number's own percentage keeps it: with no number, a Total typed would make it 0)
    states = []
    for c in state["Calcs"][:max(1, most)]:
        box = c.get("Box", "")
        box = box if isinstance(box, str) and ok_percent(box) else ""
        try:
            pct = _dec(c.get("Pct"))
        except ValueError:
            pct = None
        if pct is not None and pct < 0:
            pct = None
        if not full:
            states.append((None, pct, box, False, None))
            continue
        try:
            engine = engine_from(c.get("Engine"), c.get("History"))
        except (ValueError, TypeError):
            engine = None
        auto = c.get("Auto") is True
        try:
            exact = _dec(c.get("Exact")) if auto else None
        except ValueError:
            auto, exact = False, None
        # (an older save's "Note": left alone, the note line is gone)
        states.append((engine, pct, box, auto and exact is not None, exact))
    active = state.get("Active")
    active = active if type(active) is int and 0 <= active < len(states) else 0
    total = state.get("Total") if full else None
    return states, active, (total if isinstance(total, str) and len(total) <= 200 else None)


# ---- the window's saver

class Saver:
    # App.saver while Save Calculators is on
    def __init__(self, app):
        self.app = app
        self.locked = ""  # why the save there is never written over now: "key", "newer", "unreadable"; "": written
        self.state: dict | None = None  # the save as the file holds it (as this window last read or wrote it)
        self.lines = 0  # (lines in the file: COMPACT_AT of them, written whole again)
        self.stamp = None  # (the file's size and time after this window's last read or write)
        self.encrypted = False  # (its lines encrypted: encryption switched, written whole again)
        self.due_id = None  # (a save waiting: its after id)
        self.failed = False  # (a write failed: told once, until one works)

    def current(self) -> dict:
        return state_of(self.app, settings.get("SaveHistory"))

    def took(self, got: Loaded) -> None:
        # the file as just read: what further lines of changes are made against
        self.state, self.lines, self.encrypted = got.state, got.lines, got.encrypted
        self.stamp = got.stamp if got.clean else None  # (cut short: written whole at the next save)

    def problem(self, problem: str, where: str, parent, later: bool = False) -> None:
        # a save there that can't be used: told (later: once the window shows, at start); one that can't be opened
        # is never written over
        kind, _, why = problem.partition(":")
        if kind != "damaged":
            self.locked = kind
        text = TEXTS[kind].format(where, why)
        if later:
            self.app.root.after(900, lambda: tell(parent, text))
        else:
            tell(parent, text)

    def restore(self) -> bool:
        # (start) the saved calculators into the window: whether there were any
        got = load()
        if got.problem:
            self.problem(got.problem, folder(), self.app.root, later=self.app.shown)
        if got.state is None:
            return False
        self.build(got.state)
        self.took(got)
        return True

    def build(self, state: dict) -> None:
        # a save's calculators in the window (the ones open replaced), with the Total (Save History). At start before
        # App measures and lays them out; in a running window laid out here
        app = self.app
        full = settings.get("SaveHistory")
        states, active, total = pane_states(state, full, app.max_calcs())
        for p in app.panes:
            p.destroy()
        app.panes, app.active = [], None
        if total is not None:
            app.total_var.set(total)  # (no calculators yet: none follows it)
        for n, st in enumerate(states, start=1):
            app.panes.append(A.CalcPane(app, app.area, n, *st))
        if app.total() is not None:
            # (% of Total on, without Save History: its share of the Total typed now; an empty box: the number's
            # percentage, 0 at 0 (user's); with Save History the rest stays as saved)
            for p in app.panes:
                if not full or p.pct_mode is None:
                    p.follow_total()
        if app.fits:
            for p in app.panes:
                app._fit_pane(p)
            app._layout()
            app._grow()
        app.activate(app.panes[active])

    def due(self) -> None:
        # (App.changed) a save SAVE_MS after the last change: each change waits again (user's: more may come)
        if self.due_id is not None:
            self.app.root.after_cancel(self.due_id)
        self.due_id = self.app.root.after(SAVE_MS, self._due)

    def _due(self) -> None:
        self.due_id = None
        self.save()

    def cancel(self) -> None:
        if self.due_id is not None:
            try:
                self.app.root.after_cancel(self.due_id)
            except Exception:  # noqa: BLE001 - (the window going)
                pass
            self.due_id = None

    def flush(self) -> None:
        # (a close, the session ending) the save waiting, written now
        self.cancel()
        self.save()

    def save(self, whole: bool = False) -> bool:
        # What the calculators hold, written when it changed: a line of the changes appended, or (whole) the save
        # written as one line; whether the file holds it now
        if self.locked:
            return False
        new = self.current()
        if new == self.state and not whole:
            return True
        where = folder()
        p, key = path(where), read_key()
        try:
            delta = None if whole or self.state is None else changes(self.state, new)
            if delta == {}:  # (only fields this window doesn't save differ: nothing to write)
                self.state = new
                return True
            if (delta is None or self.lines >= COMPACT_AT or (key is not None) != self.encrypted
                    or self.stamp is None or stamp(p) != self.stamp):
                write_whole(new, where, key)
                self.lines = 1
            else:
                with open(p, "ab") as fh:
                    fh.write(encode(delta, key) + b"\n")
                self.lines += 1
        except OSError as e:
            if not self.failed:
                self.failed = True
                tell(self.app.root, TEXTS["write"].format(where, _why(e)))
            return False
        self.failed = False
        self.state, self.encrypted, self.stamp = new, key is not None, stamp(p)
        return True


# ---- Settings' actions (parent: the Settings window, for its questions and messages)

def turn_on(app, parent) -> None:
    # Save Calculators ticked: the calculators saved now; a save already there (another PC's, in a shared directory):
    # loaded or replaced (asked)
    settings.set("SaveCalcs", True)
    s = app.saver = Saver(app)
    got = load()
    if got.problem:
        s.problem(got.problem, folder(), parent)
    if got.state is not None and ask(parent, TEXTS["load"].format(folder())):
        s.build(got.state)
        s.took(got)
        return
    s.save(whole=True)


def turn_off(app, parent) -> bool:
    # Save Calculators unticked: the save deleted (asked first while there is one); whether it is off
    p = path()
    if os.path.exists(p) and not ask(parent, TEXTS["off"].format(folder())):
        return False
    if app.saver is not None:
        app.saver.cancel()
    app.saver = None
    settings.set("SaveCalcs", False)
    for name in (p, p + ".tmp"):
        try:
            os.remove(name)
        except FileNotFoundError:
            pass
        except OSError as e:
            if name == p:
                tell(parent, TEXTS["notDeleted"].format(folder(), _why(e)))
    return True


def set_history(app, on: bool) -> None:
    # Save History: the save written whole again, with the calculations, histories and Total or without (none of
    # them left in older lines)
    settings.set("SaveHistory", on)
    if app.saver is not None:
        app.saver.save(whole=True)


def move_to(app, parent, new: str) -> bool:
    # Save Directory: `new` ("" or the data folder: the default). A save there: loaded or replaced (asked); one that
    # needs another passcode: used once Encrypt Save File has it (nothing written there until then); one that can't
    # be read: not used. Else the calculators are saved there. The old save then goes (moved), unless it couldn't be
    # opened. Whether the directory changed
    s = app.saver
    old = folder()
    if new and same(new, settings.folder()):
        new = ""
    target = new or settings.folder()
    if same(target, old):
        settings.set("SaveDir", new)
        return True
    got = load(target)
    kind, _, why = got.problem.partition(":")
    if kind in ("newer", "unreadable"):
        tell(parent, TEXTS["noDir"].format(target, why or "it is from a newer AlloCalc"))
        return False
    use = got.state is not None and ask(parent, TEXTS["load"].format(target))
    if kind != "key" and not use:
        try:
            write_whole(s.current(), target, read_key())
        except OSError as e:
            tell(parent, TEXTS["write"].format(target, _why(e)))
            return False
    was_locked = s.locked
    settings.set("SaveDir", new)
    s.locked, s.failed = "", False
    if kind == "key":
        s.problem(got.problem, target, parent)
        return True
    if use:
        s.build(got.state)
        s.took(got)
    else:
        s.took(load(target))
    if not was_locked:
        try:
            os.remove(path(old))
        except OSError:
            pass
    return True


def encrypt(app, parent, passcode: str) -> bool:
    # Encrypt Save File ticked (the passcode asked): the key file made, the save written whole again, encrypted. A
    # save there encrypted already must open with it; one that waited for this passcode comes back into the window.
    # Whether it is on
    from . import cipher
    key = cipher.make_key(passcode)
    s = app.saver
    try:
        with open(path(), "rb") as fh:
            got = parse(fh.read(), key)
    except OSError:
        got = NONE
    if got.encrypted and got.problem == "key":
        tell(parent, TEXTS["wrong"].format(folder()))
        return False
    try:
        _replace(key_path(), key)
    except OSError as e:
        tell(parent, TEXTS["noKey"].format(settings.folder(), _why(e)))
        return False
    if s.locked == "key":
        s.locked = ""
        got = load()
        if got.state is not None:
            s.build(got.state)
            s.took(got)
            return True
    s.save(whole=True)
    return True


def decrypt(app, parent) -> bool:
    # Encrypt Save File unticked: the save written whole again unencrypted, then the key file deleted (the write
    # failing: it stays encrypted, the key kept). Whether it is off
    s = app.saver
    if s is not None and not s.locked:
        state = s.current()
        try:
            write_whole(state, folder(), None)
        except OSError as e:
            tell(parent, TEXTS["notPlain"].format(folder(), _why(e)))
            return False
        s.state, s.lines, s.encrypted, s.stamp = state, 1, False, stamp(path())
    try:
        os.remove(key_path())
    except FileNotFoundError:
        pass
    except OSError as e:
        tell(parent, TEXTS["noKey"].format(settings.folder(), _why(e)))
        return False
    return True
