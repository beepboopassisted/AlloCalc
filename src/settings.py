# AlloCalc's settings (Settings window): settings.json in the data folder, %LOCALAPPDATA%\AlloCalc (env
# ALLOCALC_DATA = another folder: test mode, see shortcut.can_manage). Only values that differ from DEFAULTS
# are written (all defaults: no file); written atomically (.tmp + os.replace), only when changed; a missing,
# damaged or unreadable file = the defaults; unknown keys and bad values are ignored (dropped by the next
# write). Theme: "dark", "light" or "contrast"; StartMenu: Add To Start Menu (shortcut.py), True or False;
# MaxCalcs: how many calculators Add Calculator goes up to, a whole number 1..MAX_LIMIT; TwoRows: the second
# half of them in a second row, True or False; SaveCalcs: Save Calculators (saves.py), SaveHistory: Save History
# (their calculations, histories and the Total too), True or False; SaveDir: the save directory ("": this data
# folder). All off by default (user's). ShowAdvanced: Settings' Show Advanced (its Advanced box shown), True or False.
# Separator: the thousands separator shown, "comma" (default), "space" or "none" (user's).
import os

DATA_ENV = "ALLOCALC_DATA"
FILE = "settings.json"
THEMES = ("dark", "light", "contrast")
SEPARATORS = ("comma", "space", "none")
MAX_LIMIT = 20  # (the Max Calculators slider: 1..20)
DEFAULTS = {"Theme": "dark", "StartMenu": False, "MaxCalcs": 8, "TwoRows": True, "SaveCalcs": False,
            "SaveHistory": False, "SaveDir": "", "ShowAdvanced": False, "Separator": "comma"}
_values: dict | None = None  # read once, then kept (forget: read again)
_unsaved: dict = {}  # values whose write failed: in use this run, written with the next change (code review)


def folder() -> str:
    own = os.environ.get(DATA_ENV)
    if own:
        return own
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "AlloCalc")


def path() -> str:
    return os.path.join(folder(), FILE)


def _ok(key: str, value) -> bool:
    if key == "Theme":
        return value in THEMES
    if key == "Separator":
        return value in SEPARATORS
    if key == "MaxCalcs":
        return type(value) is int and 1 <= value <= MAX_LIMIT  # (not a bool, not 5.0)
    if key == "SaveDir":
        return isinstance(value, str) and len(value) < 1000
    return key in ("StartMenu", "TwoRows", "SaveCalcs", "SaveHistory", "ShowAdvanced") and isinstance(value, bool)


def _load() -> dict:
    # the file's good values (missing, unreadable or damaged: none)
    try:
        with open(path(), encoding="utf-8-sig") as fh:
            import json  # (only with a file: all defaults = no file, no json)
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if k in DEFAULTS and _ok(k, v)} if isinstance(data, dict) else {}


def _read() -> dict:
    global _values
    if _values is None:
        _values = dict(DEFAULTS, **_load())
    return _values


def get(key: str):
    return _read()[key]


def set(key: str, value) -> bool:  # noqa: A001 - settings.set, as DisplayDesktop names it
    # stores a value; returns whether the file was written (unchanged or a bad value: nothing written). Merged into
    # what the file holds NOW (code review: another AlloCalc window may have written it since this one read it; its
    # other keys were written back stale, undoing that window's change); this window's own values stay as read
    values = _read()
    if not _ok(key, value):
        return False
    disk = _load()
    if disk.get(key, DEFAULTS[key]) == value and not _unsaved:
        values[key] = value
        return False
    # (with this window's values a failed write kept: else the next change, built from the file, dropped them)
    data = {k: v for k, v in {**disk, **_unsaved, key: value}.items() if DEFAULTS.get(k) != v}
    p = path()
    try:
        if not data:
            if os.path.exists(p):
                os.remove(p)
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + ".tmp"
            import json
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, separators=(",", ":"))
            os.replace(tmp, p)
    except OSError:
        values[key] = _unsaved[key] = value  # (in use this run anyway; written with the next change)
        return False
    values[key] = value
    _unsaved.clear()
    return True


def forget() -> None:
    global _values
    _values = None
    _unsaved.clear()
