# AlloCalc's window (tkinter): on top the Total (the 100%) and Add Calculator; below, 1 to Max Calculators
# (Settings, 8 by default) calculators in panes of equal width: one row (a max of 1..10), or with Two Rows (on by
# default; an even max 2..20) half in the first row and the rest under them, as wide. Each calculator: a standard
# keypad, and above it a percentage box, "% of Total" (puts that percentage of the Total into the calculator:
# 5.64 -> 5.64 % of the Total, and follows the Total) and "Remove" (greyed while it is the only one). A gear in
# front of the Total opens Settings (Add To Start Menu, Theme); a history icon at a display's top right opens that
# calculator's history over its keypad (like Windows' Calculator in a narrow window). Three themes: Dark (default,
# like Windows' Calculator), Light and High Contrast; switching rebuilds every widget, keeping each calculator's
# state. Keys go to the calculator last clicked.
import os
import sys
import tkinter as tk
from collections import namedtuple
from decimal import Decimal
from tkinter import font as tkfont

from . import __version__
from . import settings
from .engine import (OPS, PCT_DIGITS, Engine, ok_percent, parse_number, parse_percent, paste_percent, paste_text,
                     pct_text, percent_of, share_of)

MAX_LIMIT = settings.MAX_LIMIT  # (the most Max Calculators can be: 20, with Two Rows)
ONE_ROW_MAX = 10  # (without Two Rows: 1..10)
TITLE = f"AlloCalc {__version__} - Allocation Calculator"
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")  # (an Allosaurus "%")
APP_ID = "AlloCalc.App"  # (the Start menu shortcut's too: shortcut.APP_ID)

# key_edge = the Theme pulldown's 1 px edge ("" = none); outline = every button's 1 px outline, a frame around
# it (Tk's Windows buttons draw no highlight edge; "" = none); func_text = the function keys' text (CE C ⌫ ÷ × − +,
# % of Total, the gear, Close); hover_text = the text under the mouse and while pressed ("" = unchanged);
# border = the window border's colour ("" = Windows'); changed = the percentage box's text while it holds a
# percentage the number doesn't show (user's: blue)
Theme = namedtuple("Theme", "name dark bg pane text dim key key_hover key_down func func_hover func_down "
                            "accent accent_hover accent_down accent_text remove_text off_text field field_edge bad "
                            "key_edge outline func_text hover_text border changed undefined")
# (undefined: a calculator's box at a Total of 0, slightly greyer than its text: user's)
THEMES = {
    # Windows 11 Calculator's dark theme
    "dark": Theme("dark", True, bg="#191919", pane="#202020", text="#ffffff", dim="#9d9d9d",
                  key="#3b3b3b", key_hover="#323232", key_down="#2a2a2a", func="#323232", func_hover="#3b3b3b",
                  func_down="#2a2a2a", accent="#4cc2ff", accent_hover="#47b1e8", accent_down="#42a1d2",
                  accent_text="#000000", remove_text="#ff99a4", off_text="#5d5d5d", field="#2d2d2d",
                  field_edge="#454545", bad="#ff99a4", key_edge="", outline="", func_text="#ffffff", hover_text="",
                  border="", changed="#4cc2ff", undefined="#cfcfcf"),
    # the first design (light, Windows 11 like)
    "light": Theme("light", False, bg="#eef0f3", pane="#fbfbfc", text="#1b1b1b", dim="#5f6670",
                   key="#ffffff", key_hover="#f5f6f8", key_down="#e6e8eb", func="#f3f4f6", func_hover="#e9ebee",
                   func_down="#dfe2e6", accent="#0067c0", accent_hover="#1975c5", accent_down="#005a9e",
                   accent_text="#ffffff", remove_text="#b42318", off_text="#a0a4aa", field="#ffffff",
                   field_edge="#c4c9d0", bad="#b42318", key_edge="#d5d9df", outline="", func_text="#1b1b1b",
                   hover_text="", border="", changed="#0067c0", undefined="#464b53"),
    # Windows' high contrast themes (black, white text, a white edge on every key, box and pane; the mouse
    # inverts a key: cyan, black text; pressed: white) with a trading terminal's green function keys
    "contrast": Theme("contrast", True, bg="#000000", pane="#000000", text="#ffffff",
                      dim="#00ffff", key="#000000", key_hover="#1aebff", key_down="#ffffff", func="#000000",
                      func_hover="#1aebff", func_down="#ffffff", accent="#00ff00", accent_hover="#1aebff",
                      accent_down="#ffffff", accent_text="#000000", remove_text="#ff6b6b", off_text="#a6a6a6",
                      field="#000000", field_edge="#ffffff", bad="#ff6b6b", key_edge="#ffffff", outline="#ffffff",
                      func_text="#00ff00", hover_text="#000000", border="#ffffff", changed="#4da6ff",
                      undefined="#c0c0c0"),
}
T = THEMES["dark"]  # the theme in use (App.set_theme)

# Logical sizes (96 DPI pixels; scaled by the screen's DPI)
PANE_W, PANE_H = 300, 560  # what the window grows to per pane when calculators are added
TOP_H = 64
EDGE, GAP = 4, 1  # the window's padding (top bar, calculators), each calculator's gap (user's: little padding)
SIZES = (50, 48, 46, 44, 42, 40, 38, 36, 34, 32, 30, 28, 26, 24, 22, 20, 19, 18, 16, 15, 14, 13, 12, 11, 10, 9, 8)
# (the number's font sizes, the largest that fits; user's: bigger, and again with the note line under it gone)
# FIT LEVELS (user's: the window resizes FULLY; the space comes from the big number first, then from the padding
# around every button (keys, % of Total, Remove), and only then from the keys' text): the roomiest level whose
# measured size (App._measure) fits a calculator is used (App._refit). Logical sizes: the number's largest font,
# the key font (digits, operators, =), the small font (CE C ⌫ ±, % of Total, Remove), the box font, the label font
# (expression; the title one less), the padding around each key, the percentage row's button pady, the text's
# left/right padding, and the height a key row keeps (its grid minsize: the keys stay big while the number shrinks;
# a level "fits" only with that room for the keys, else the number would keep its size and the keys be squeezed).
# User's: little padding even at full size (a 2 px gap between keys, was 4). Each level's number takes the height
# the note line under it had (user's: gone): measured at 100 % and 200 %, the pane as tall as before (40 -> 50)
Fit = namedtuple("Fit", "number key small box label pad bar_pady text_padx key_row")
FIT_LEVELS = (
    Fit(50, 14, 10, 11, 10, 1, 2, 6, 56),
    Fit(46, 14, 10, 11, 10, 1, 2, 6, 56),
    Fit(42, 14, 10, 11, 10, 1, 2, 6, 56),
    Fit(38, 14, 10, 11, 10, 1, 2, 6, 56),
    Fit(34, 14, 10, 11, 10, 1, 2, 6, 56),
    Fit(28, 14, 10, 11, 10, 1, 2, 5, 56),
    Fit(26, 14, 10, 11, 10, 1, 1, 4, 56),
    Fit(24, 14, 10, 11, 9, 0, 1, 3, 52),
    Fit(22, 14, 10, 11, 9, 0, 0, 3, 46),
    Fit(22, 13, 9, 10, 9, 0, 0, 3, 40),
    Fit(20, 12, 9, 10, 8, 0, 0, 3, 34),
    Fit(19, 11, 8, 9, 8, 0, 0, 2, 30),
    Fit(18, 10, 8, 9, 8, 0, 0, 2, 26),
    Fit(15, 9, 7, 8, 7, 0, 0, 1, 22),
    Fit(15, 8, 7, 8, 7, 0, 0, 1, 0),
)
# the top bar, roomiest first (App._refit picks the first that fits the window's width): the Total's label, Add
# Calculator's text, the Total box's width (characters), the count short ("3/8")
TOP_LEVELS = (("Total (100%):", "+ Add Calculator", 14, False), ("Total:", "+ Add", 10, False),
              ("Total:", "+", 7, True))
HISTORY_ICON = ""  # History glyph of Segoe Fluent Icons / Segoe MDL2 Assets ("↺" without them)
BIN = ""  # their Delete glyph: the history's Clear all ("Clear" without them)
GEAR = ""  # Settings glyph of Segoe Fluent Icons / Segoe MDL2 Assets ("⚙" without them)
GEAR_GAP = 12  # px between the gear and "Total (100%):" (user's: "a small gap"; 6 before)
# px between a calculator's percentage box and its % of Total at the roomy fit levels (user's: "add some margin
# between the % of Total and the button", then "Increase the padding more": 6, now 12; the keys' 2 before); no
# padding left (pad 0): 1 px, as the keys'
BOX_GAP = 12

# keypad under the percentage row: rows of (label, key, kind)
KEYPAD = (
    (("CE", "ce", "func"), ("C", "c", "func"), ("⌫", "back", "func"), ("÷", "÷", "func")),
    (("7", "7", "key"), ("8", "8", "key"), ("9", "9", "key"), ("×", "×", "func")),
    (("4", "4", "key"), ("5", "5", "key"), ("6", "6", "key"), ("−", "−", "func")),
    (("1", "1", "key"), ("2", "2", "key"), ("3", "3", "key"), ("+", "+", "func")),
    (("±", "neg", "key"), ("0", "0", "key"), (".", ".", "key"), ("=", "=", "func")),  # (= not highlighted: user's)
)

# keyboard -> key (keysym or character): typing only (user's: no keyboard shortcuts: Esc, Delete, %, F9, Ctrl+H and
# Ctrl+Shift+D are gone; the rest are buttons to click)
KEYS = {"Return": "=", "KP_Enter": "=", "equal": "=", "BackSpace": "back",
        "plus": "+", "KP_Add": "+", "minus": "−", "KP_Subtract": "−", "asterisk": "×", "KP_Multiply": "×",
        "slash": "÷", "KP_Divide": "÷", "period": ".", "comma": ".", "KP_Decimal": "."}
# Ctrl+C / Ctrl+V (user's): by their character or Windows' virtual key code (VK_C 67, VK_V 86: any keyboard layout)
COPY_PASTE = {"\x03": "copy", "\x16": "paste", 67: "copy", 86: "paste"}
ALT = 0x20000  # (event.state's Alt on Windows)
# the keypad's keys that type into a calculator's percentage box while it holds the cursor (user's: its digits; the
# point and ⌫ too: choice); the other keys go to the calculator
BOX_KEYS = frozenset(("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "back"))
ZERO = Decimal(0)  # (a number at 0: its percentage)
# (user's) a calculator's box at a Total of 0: UNDEFINED (its own percentage: none of 0), or "undefined ← 25" for a
# percentage typed (the arrow pointing to undefined: user's), drawn over the box (CalcPane._render)
UNDEFINED = "undefined"
ARROW = " ← "
# The thousands separator shown (Settings, user's): comma (default), space (a thin space, U+2009: a gap only, Copy
# gives the digits alone), none. The engine writes commas: replaced as shown (shown)
SEPARATORS = {"comma": ",", "space": " ", "none": ""}
SEP = ","  # (the one in use: App, set_separator)


def shown(text: str) -> str:
    # a number or sum as the engine writes it ("1,234.5 +") with the separator in use
    return text if SEP == "," else text.replace(",", SEP)


def into_zero(e: tk.Entry, ch: str) -> bool:
    # A digit typed (or clicked: type_key) into a box holding a lone "0" (a calculator's at 0, or after its C; the Total
    # at 0: user's) replaces it, as a calculator's display does: "25", not "025" or "250" (the boxes are
    # right-aligned: a click left of the 0 puts the cursor before it); "." gives "0.". False: not such a key, or not
    # a lone "0"
    if len(ch) != 1 or ch not in "0123456789." or e.get() != "0":
        return False
    e.delete(0, "end")
    e.insert(0, "0." if ch == "." else ch)
    e.icursor("end")
    return True


def type_key(e: tk.Entry, key: str) -> None:
    # (user's) A keypad key clicked while a box (a calculator's percentage, the Total) holds the cursor: a digit or
    # point typed into it at the cursor, ⌫ its Backspace, as the keyboard does there (Tk's tk::EntryInsert /
    # tk::EntryBackspace: a selection holding the cursor replaced, a selection deleted by ⌫; a lone "0" replaced:
    # into_zero), then the cursor scrolled into view
    if key == "back":
        if e.selection_present():
            e.delete("sel.first", "sel.last")
        elif (i := e.index("insert")) > 0:
            e.delete(i - 1)
    elif not into_zero(e, key):
        if e.selection_present() and e.index("sel.first") <= e.index("insert") <= e.index("sel.last"):
            e.delete("sel.first", "sel.last")
        e.insert("insert", key)
    c = e.index("insert")  # (Tk's tk::EntrySeeInsert: the cursor scrolled into view)
    if c < e.index("@0") or c > e.index(f"@{e.winfo_width()}"):
        e.xview(c)


def look(kind: str) -> tuple[str, str, str, str, str]:
    # a button kind's (background, text, hover, pressed, text under the mouse and pressed) in the theme in use
    if kind == "key":
        bg, fg, hover, down = T.key, T.text, T.key_hover, T.key_down
    elif kind == "add":  # (Add Calculator, and a button lit: lit)
        bg, fg, hover, down = T.accent, T.accent_text, T.accent_hover, T.accent_down
    elif kind == "remove":
        bg, fg, hover, down = T.func, T.remove_text, T.func_hover, T.func_down
    elif kind == "icon":  # (on the pane's own colour: history, Clear all)
        bg, fg, hover, down = T.pane, T.text, T.func_hover, T.func_down
    else:  # (func, pct, gear)
        bg, fg, hover, down = T.func, T.func_text, T.func_hover, T.func_down
    return bg, fg, hover, down, T.hover_text or fg


def per_row(n: int, most: int, two_rows: bool) -> int:
    # The first row's size: with Two Rows (and a max of 2 or more) half of Max Calculators, rounded up (4 -> 2,
    # 5 -> 3); without, all of them. More open than the max (App closes the extra ones at once: _close_extras;
    # kept for a safe layout): sized for them
    most = max(n, most)
    return -(-most // 2) if two_rows and most >= 2 else most


def rows_of(n: int, most: int = 8, two_rows: bool = True) -> list[int]:
    # how many calculators each row holds: the first row fills up to per_row, then the second
    n = max(1, n)
    k = per_row(n, most, two_rows)
    return [n] if n <= k else [k, n - k]


def dpi_aware() -> None:
    # Sharp on high-DPI screens (system DPI aware: Tk sizes its fonts from that DPI). Before Tk starts
    if sys.platform != "win32":
        return
    import ctypes
    try:
        f = ctypes.WinDLL("shcore").SetProcessDpiAwareness
        f.argtypes, f.restype = [ctypes.c_int], ctypes.c_long
        f(1)
    except (AttributeError, OSError):
        pass


def own_app_id() -> None:
    # The process's AppUserModelID (before any window): the taskbar shows AlloCalc's own button and icon, not
    # pythonw's, grouped with the Start menu shortcut (same id)
    if sys.platform != "win32":
        return
    import ctypes
    try:
        f = ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID
        f.argtypes, f.restype = [ctypes.c_wchar_p], ctypes.c_long
        f(APP_ID)
    except (AttributeError, OSError):
        pass


_K32 = None  # kernel32: the process's one object (selfupdate declares its own APIs on it too), declared on first use


def kernel32():
    global _K32
    if _K32 is None:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype, k.CreateMutexW.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_int,
                                                                           ctypes.c_wchar_p]
        k.OpenMutexW.restype, k.OpenMutexW.argtypes = ctypes.c_void_p, [ctypes.c_ulong, ctypes.c_int, ctypes.c_wchar_p]
        k.CloseHandle.restype, k.CloseHandle.argtypes = ctypes.c_int, [ctypes.c_void_p]
        _K32 = k
    return _K32


# Running copies of this folder's AlloCalc (code review: Update Now swapped the files under a second window, which then
# loaded new modules into its old code; DisplayDesktop has one instance, AlloCalc any number): each shown copy holds
# the first free named mutex of SLOTS (`claim_slot`; Windows drops it when the process ends, after a crash too);
# `other_copies` looks for the others. Named after the folder (a copy elsewhere is another app)
SLOTS = 32
SLOT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).lower().replace("\\", "/")
_slot = None  # (this copy's: (number, its mutex handle), kept for the life of the process)


def _slot_name(n: int) -> str:
    return f"Local\\AlloCalc.{n}.{SLOT_ROOT}"


def claim_slot() -> None:
    global _slot
    if sys.platform != "win32" or _slot is not None:
        return
    import ctypes
    try:
        k = kernel32()
        for n in range(SLOTS):
            h = k.CreateMutexW(None, False, _slot_name(n))
            if not h:
                return
            if ctypes.get_last_error() != 183:  # (not ERROR_ALREADY_EXISTS: made now, this copy's)
                _slot = (n, h)
                return
            k.CloseHandle(h)
    except (AttributeError, OSError):
        pass


def other_copies() -> bool:
    # another copy of this folder's AlloCalc running (its slot there: not this copy's)
    if sys.platform != "win32":
        return False
    k = kernel32()
    own = _slot[0] if _slot is not None else None
    for n in range(SLOTS):
        if n != own:
            h = k.OpenMutexW(0x00100000, False, _slot_name(n))  # SYNCHRONIZE
            if h:
                k.CloseHandle(h)
                return True
    return False


_monitor_api = None  # (MonitorFromWindow, GetMonitorInfoW, MONITORINFO), declared on first use


def monitor_work(win) -> tuple[int, int, int, int]:
    # The work area (the screen less the taskbar) of the monitor `win` is on, in Tk's units (this process is DPI
    # aware: the same as its geometry). Windows' primary screen when it can't be read. (Tk's winfo_screenwidth is the
    # PRIMARY monitor's: clamping to it moved a window on another monitor to the main one when it grew)
    global _monitor_api
    if sys.platform == "win32":
        import ctypes  # (plain ctypes types: ctypes.wintypes isn't loaded at start for five of them)
        try:
            if _monitor_api is None:
                class MONITORINFO(ctypes.Structure):  # (cbSize, rcMonitor, rcWork as 4 LONGs each, dwFlags)
                    _fields_ = [("cbSize", ctypes.c_ulong)] + [(n, ctypes.c_long) for n in (
                        "ml", "mt", "mr", "mb", "left", "top", "right", "bottom")] + [("dwFlags", ctypes.c_ulong)]
                u = ctypes.WinDLL("user32")  # (a private object: its own declarations)
                u.MonitorFromWindow.restype = ctypes.c_void_p
                u.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
                u.GetMonitorInfoW.restype = ctypes.c_int
                u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
                _monitor_api = (u.MonitorFromWindow, u.GetMonitorInfoW, MONITORINFO)
            from_window, info, MONITORINFO = _monitor_api
            mon = from_window(int(win.wm_frame(), 16), 2)  # MONITOR_DEFAULTTONEAREST
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(mi)
            if mon and info(mon, ctypes.byref(mi)):
                if mi.right > mi.left and mi.bottom > mi.top:  # (rcWork)
                    return mi.left, mi.top, mi.right, mi.bottom
        except (AttributeError, OSError, ValueError, tk.TclError):
            pass
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()


def colorref(rgb: str) -> int:
    # "#rrggbb" -> COLORREF 0x00bbggrr
    r, g, b = int(rgb[1:3], 16), int(rgb[3:5], 16), int(rgb[5:7], 16)
    return r | g << 8 | b << 16


def title_bar(win) -> None:
    # The title bar in the theme: dark = Windows' dark mode in the window's own colour, as Windows' Calculator
    # has it, also with "accent colour on title bars" on (DWMWA_USE_IMMERSIVE_DARK_MODE 20, DWMWA_CAPTION_COLOR
    # 35 = bg, DWMWA_TEXT_COLOR 36 = text); light = Windows' own title bar (20 off, 35/36 = DWMWA_COLOR_DEFAULT).
    # The window border (DWMWA_BORDER_COLOR 34): the theme's `border`, else Windows' own.
    # Windows 11; refused attributes change nothing
    if sys.platform != "win32":
        return
    import ctypes
    try:
        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        f = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
        f.argtypes, f.restype = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint], ctypes.c_long
        default = 0xFFFFFFFF
        values = ((20, 1), (35, colorref(T.bg)), (36, colorref(T.text))) if T.dark else \
            ((20, 0), (35, default), (36, default))
        values += ((34, colorref(T.border) if T.border else default),)
        for attr, value in values:
            v = ctypes.c_uint(value)
            f(hwnd, attr, ctypes.byref(v), 4)
    except (AttributeError, OSError, ValueError, tk.TclError):
        pass


def button(master, text: str, kind: str, command, font) -> tk.Button:
    # a flat button in the theme; `b.box` = what the caller packs or grids: with the theme's outline a frame of its
    # own showing 1 px of it around the button (Tk's Windows buttons draw no highlight edge), else the button itself
    # (a frame for every button made each resize step a third slower: on Windows every widget is a window of its
    # own); another colour under the mouse and while pressed (high contrast: inverted)
    bg, fg, hover, down, hover_fg = look(kind)
    box = tk.Frame(master, bg=T.outline) if T.outline else None
    b = tk.Button(box or master, text=text, bg=bg, fg=fg, activebackground=down, activeforeground=hover_fg,
                  disabledforeground=T.off_text, relief="flat", bd=0, highlightthickness=0, font=font, takefocus=0,
                  cursor="hand2", command=command)
    if box is not None:
        b.pack(fill="both", expand=True, padx=1, pady=1)
    b.box = box or b
    # (what the mouse leaving / entering shows: set_enabled, lit change them)
    b.normal_bg, b.hover_bg, b.normal_fg, b.hover_fg = bg, hover, fg, hover_fg
    b.bind("<Enter>", lambda e: mouse_on(b, True))
    b.bind("<Leave>", lambda e: mouse_on(b, False))
    return b


def mouse_on(b: tk.Button, on: bool) -> None:
    # the mouse entering (not a greyed button) / leaving a button
    if not on:
        b.config(bg=b.normal_bg, fg=b.normal_fg)
    elif b.cget("state") != "disabled":
        b.config(bg=b.hover_bg, fg=b.hover_fg)


def lit(b: tk.Button, on: bool, kind: str) -> None:
    # a button shown switched on (accent) or in its own look
    bg, fg, hover, down, hover_fg = look("add" if on else kind)
    b.normal_bg, b.hover_bg, b.normal_fg, b.hover_fg = bg, hover, fg, hover_fg
    b.config(bg=bg, fg=fg, activebackground=down, activeforeground=hover_fg)


def set_enabled(b: tk.Button, on: bool, bg: str) -> None:
    # a button greyed (dim text, arrow cursor) or usable again in its own colour `bg` (and text: not the one
    # under the mouse, if it was greyed while hovered)
    b.normal_bg = bg if on else T.func
    b.config(state="normal" if on else "disabled", bg=b.normal_bg, fg=b.normal_fg, cursor="hand2" if on else "arrow")


def field(master, **kw) -> tk.Entry:
    # a text box in the theme (the Total, a percentage)
    return tk.Entry(master, bg=T.field, fg=T.text, insertbackground=T.text, selectbackground=T.accent,
                    selectforeground=T.accent_text, relief="flat", bd=0, highlightthickness=1,
                    highlightcolor=T.accent, highlightbackground=T.field_edge, justify="right", **kw)


# How far above the baseline Segoe UI's letters reach (digits 0.70 em, ascenders about 0.73): the rest of its
# ascent (1.08 em) is empty space over the text, which a tight label hides
INK = 0.78


def tight_label(master, **kw) -> tk.Label:
    # (user's: too much padding around the number) a label without borders in a frame of its own (`label.box`: what
    # the caller grids), cut to its text: the font's empty space above the letters hidden (the descent kept: "y",
    # "p", ","); the label sits at the frame's bottom, its top cut off. `tighten` again after its font changes
    box = tk.Frame(master, bg=kw["bg"], height=1)
    label = tk.Label(box, bd=0, padx=0, pady=0, **kw)
    label.place(x=0, rely=1, relwidth=1, anchor="sw")
    label.box = box
    tighten(label)
    return label


_tight_h: dict[tuple[str, int], int] = {}  # (tighten: a frame's height per font name and size; at most 256 kept)


def tighten(label: tk.Label, f: tkfont.Font | None = None) -> None:
    # the frame as tall as font f's letters + descent (f: the label's own, or the largest it gets: the number's
    # frame keeps the fit level's height while a long number shrinks, so the keys never move). Per font and size
    # once (the levels repeat them: 108 metrics calls at start). Font names are unique in a process (Tkinter counts)
    f = f or tkfont.nametofont(str(label.cget("font")), root=label)
    size = f.cget("size")  # (the size given: our fonts are scalable, the same as `actual`, which took 6 ms at start)
    key = (f.name, size)
    h = _tight_h.get(key)
    if h is None:
        em = -size if size < 0 else size * label.winfo_fpixels("1p")
        m = f.metrics()  # (all in one Tcl command)
        h = m["linespace"] - max(0, m["ascent"] - int(INK * em + 0.999))
        if len(_tight_h) >= 256:
            _tight_h.clear()
        _tight_h[key] = h
    label.box.config(height=h)


class CalcPane(tk.Frame):
    def __init__(self, app: "App", master, number: int, engine: Engine | None = None,
                 pct_mode: Decimal | None = None, box_text: str = "", box_auto: bool = False,
                 box_exact: Decimal | None = None):
        # (its 2 px border in the hover colour, user's: func_hover, the function keys' and % of Total's under the mouse;
        # the active one's the accent: set_active)
        super().__init__(master, bg=T.pane, highlightthickness=2, highlightbackground=T.func_hover,
                         highlightcolor=T.func_hover)
        self.app = app
        self.engine = engine or Engine()
        # Percentage mode: the percentage "% of Total" used, while the number shown is that share of the Total
        # (a new Total recomputes it: follow_total); any other key ends it
        self.pct_mode = pct_mode
        # The box holds the number's own percentage, written by _recalc (not typed by the user): zero or a new Total
        # may change it; one the user typed stays. box_exact: that percentage unrounded (% of Total uses it)
        self.box_auto, self.box_exact = box_auto, box_exact
        self.buttons: dict[str, tk.Button] = {}
        self.history = None  # (open: a history.HistoryPanel over the keypad)
        self.cap = SIZES[0]  # the number's largest font size (the fit level's)
        self.sizes = SIZES  # (the number's sizes up to cap: _fit)
        self.level: Fit | None = None  # (the fit level applied: apply_fit)
        self._lit = None  # (% of Total lit, the box blue: _mark_changed; set only when it changes)
        self._usable = True  # (% of Total usable: greyed while the Total is empty, _mark_changed)
        self._title, self._removable = "", None  # (the title's text, Remove usable: set_number, set_removable)
        self.keys: list[tk.Button] = []  # (the keypad's buttons: their padding follows the fit level)
        s = app.px
        self.title = tk.Label(self, text="", bg=T.pane, fg=T.dim, font=app.fonts["title"], anchor="w")
        self.title.grid(row=0, column=0, columnspan=3, sticky="ew", padx=s(6), pady=(s(2), 0))
        # the history icon: the display's top right corner (as Windows' Calculator has it)
        font, glyph = app.history_icon
        b = self.buttons["history"] = button(self, glyph, "icon", lambda: self.press("history"), font)
        b.config(padx=s(6), pady=s(1))
        b.box.grid(row=0, column=3, sticky="ne", padx=(0, s(2)), pady=(s(2), 0))
        # (the expression and the number cut to their text: tight_label; user's: no note line under the number, it
        # gets that height)
        self.expr = tight_label(self, text="", bg=T.pane, fg=T.dim, font=app.fonts["expr"], anchor="e")
        self.expr.box.grid(row=1, column=0, columnspan=4, sticky="ew", padx=s(6))
        self.number = tight_label(self, text="0", bg=T.pane, fg=T.text, font=app.number_font(SIZES[0]), anchor="e")
        self.number.box.grid(row=2, column=0, columnspan=4, sticky="ew", padx=s(6))
        # (row 3: none, the note line's) The percentage row: [box][% of Total][Remove] in a frame of its own, only as
        # tall as its text (not a key row's height); the buttons at their text's width, the box takes the rest. The
        # box is packed FIRST: it always keeps room for 7 characters (packed after the buttons it was squeezed to 2 in
        # a narrow pane); a pane is never narrower than this row (App._layout: bar_width) unless the screen can't fit
        # that many: then the row goes short ("%", an ✕; the box takes what is left: _fit_bar)
        bar = self.bar = tk.Frame(self, bg=T.pane)
        bar.grid(row=4, column=0, columnspan=4, sticky="ew", padx=s(1), pady=s(1))
        self._writing = True  # (the box's text set here and by _set_box: not the user's edit)
        check = (self.register(self._edit), "%P")
        self.pct_entry = field(bar, font=app.fonts["box"], width=PCT_DIGITS + 1, validate="key",
                               validatecommand=check)
        self.pct_entry.insert(0, box_text)
        self._writing = False
        self.pct_entry.pack(side="left", fill="both", expand=True)
        # (user's) at a Total of 0 the box's look: a canvas over it (UNDEFINED in italics, the arrow, the percentage
        # typed: an Entry has one font and colour), placed while shown (_render); a click on it: the box to edit
        self.cover = tk.Canvas(bar, bg=T.field, highlightthickness=0, bd=0, cursor="xterm")
        self.cover.bind("<Configure>", lambda e: self._draw_cover())
        self.cover.bind("<Button-1>", self._cover_clicked)
        self.cover.bind("<Button-3>", self.box_menu)
        self._covered = False
        self._drawn = None  # (what the cover shows: drawn again only when it changes)
        self.pct_entry.bind("<Return>", lambda e: self.press("pct"))
        self.pct_entry.bind("<KP_Enter>", lambda e: self.press("pct"))
        self.pct_entry.bind("<Escape>", lambda e: self.app.root.focus_set())
        self.pct_entry.bind("<FocusIn>", lambda e: (self.app.activate(self), self._render()))
        self.pct_entry.bind("<FocusOut>", lambda e: self._render())   # (user's: UNDEFINED again at a Total of 0)
        # (user's) the box's Copy and Paste, as the display's: its right-click menu, Ctrl+C / Ctrl+V
        self.pct_entry.bind("<Button-3>", self.box_menu)
        self.pct_entry.bind("<Control-Key>", self._box_key)
        self.pct_entry.bind("<KeyPress>", self._box_typed)
        for key, text, kind in (("remove", "Remove", "remove"), ("pct", "% of Total", "pct")):
            b = button(bar, text, kind, lambda k=key: self.press(k), app.fonts["small"])
            b.config(padx=s(6), pady=s(2))
            b.box.pack(side="right", fill="y", padx=(s(BOX_GAP if key == "pct" else 2), 0))
            self.buttons[key] = b
        self.compact = False  # (the short row: _fit_bar)
        # (the whole row's width at the fit level in use: App._measure's, 0 until it has measured (start); measured
        # here, the update_idletasks laid out the window first: 8 ms of a start, and a shown window redrawn per add)
        self.full_w = app.bar_width()
        self.bind("<Configure>", self._resized)
        for r, row in enumerate(KEYPAD, start=5):
            for c, (label, key, kind) in enumerate(row):
                font = app.fonts["key"] if kind == "key" or key in OPS or key == "=" else \
                    app.fonts["back" if key == "back" else "small"]
                b = button(self, label, kind, lambda k=key: self.press(k), font)
                b.box.grid(row=r, column=c, sticky="nsew", padx=s(1), pady=s(1))
                self.buttons[key] = b
                self.keys.append(b)
            self.rowconfigure(r, weight=1, uniform="keys")
        for c in range(4):
            self.columnconfigure(c, weight=1, uniform="cols")
        for w in (self, self.title, self.expr, self.number, bar):
            w.bind("<Button-1>", lambda e: self._clicked())
        # (user's) the display's right-click: Copy and Paste
        for w in (self.title, self.expr, self.expr.box, self.number, self.number.box):
            w.bind("<Button-3>", self.edit_menu)
        self.number.bind("<Configure>", lambda e: self._fit())
        self.set_number(number)
        self.refresh()

    def apply_fit(self, f: Fit, fit: bool = True) -> None:
        # A fit level's padding and number size (its fonts are the app's, shared: App._apply_fit sets them), only what
        # differs from the level the pane has (`level`; each is a Tcl command, most are the same from level to level:
        # 300 key paddings set while measuring); fit: the number's font fitted now (not while App._measure measures)
        was, self.level = self.level, f
        s = self.app.px
        if was is None or was.number != f.number:
            self.cap = f.number
            self.sizes = tuple(z for z in SIZES if z <= f.number) or SIZES[-1:]
            tighten(self.number, self.app.number_font(f.number))  # (the level's largest number)
        roomy = f.pad > 0
        new_room = was is None or (was.pad > 0) != roomy
        if new_room:
            b = self.buttons["history"]
            b.box.grid_configure(padx=(0, s(2) if roomy else s(1)), pady=(s(2) if roomy else s(1), 0))
            b.config(pady=s(1) if roomy else 0)
        if new_room or was.text_padx != f.text_padx:
            tx = s(f.text_padx)
            self.title.grid_configure(padx=tx, pady=(s(2) if roomy else 0, 0))
            for w in (self.expr, self.number):
                w.box.grid_configure(padx=tx)
        if was is None or was.label != f.label:
            tighten(self.expr)  # (its font is the level's now: App._apply_fonts)
        if was is None or was.bar_pady != f.bar_pady:
            for k in ("pct", "remove"):
                self.buttons[k].config(pady=s(f.bar_pady))
        if was is None or was.pad != f.pad:
            self.bar.grid_configure(padx=s(f.pad), pady=s(f.pad))
            for k in ("pct", "remove"):
                # (the gap before each button: the keys' gap, BOX_GAP before % of Total (user's); none left: 1 px, so
                # the two still look like two)
                self.buttons[k].box.pack_configure(padx=(max(1, s((BOX_GAP if k == "pct" else 2) * f.pad)), 0))
            # (no padding left: a 1 px line between the keys, right and below each, or same-coloured keys run together)
            gap = s(f.pad) if f.pad else (0, 1)
            for b in self.keys:
                b.box.grid_configure(padx=gap, pady=gap)
        if was is None or was.key_row != f.key_row:
            for r in range(5, 5 + len(KEYPAD)):
                self.rowconfigure(r, minsize=s(f.key_row))
        if fit:
            self._fit()

    def _resized(self, event) -> None:
        # the pane's size changed: the percentage row, the fit level (one binding: each is an event's Python call)
        self._fit_bar(event.width)
        self.app.schedule_refit()

    def _fit_bar(self, width: int) -> None:
        # The percentage row in a pane narrower than all of it (many calculators in a row on this screen): "%" and
        # an ✕ instead of "% of Total" and "Remove", the box as wide as what is left; wide enough again: back
        compact = 1 < width < self.full_w
        if compact != self.compact:
            self._set_compact(compact)

    def _set_compact(self, compact: bool) -> None:
        self.compact = compact
        app, s = self.app, self.app.px
        font, glyph = app.close_icon
        self.buttons["pct"].config(text="%" if compact else "% of Total", padx=s(4) if compact else s(6))
        self.buttons["remove"].config(text=glyph if compact else "Remove", font=font if compact else app.fonts["small"],
                                      padx=s(4) if compact else s(6))
        self.pct_entry.config(width=1 if compact else PCT_DIGITS + 1)
        self.set_number(self.n)

    def set_number(self, n: int) -> None:
        # (every add and remove renumbers them all: set only when it changes, each is a redraw)
        self.n = n
        text = f"Calc {n}" if self.compact else f"Calculator {n}"  # (short in a narrow pane)
        if text != self._title:
            self._title = text
            self.title.config(text=text)

    def set_removable(self, on: bool) -> None:
        if on is not self._removable:
            self._removable = on
            set_enabled(self.buttons["remove"], on, T.func)

    def set_active(self, on: bool) -> None:
        edge = T.accent if on else T.func_hover
        self.config(highlightbackground=edge, highlightcolor=edge)

    def state(self) -> tuple:
        # what a rebuild (another theme) keeps: CalcPane(app, master, n, *state)
        return self.engine, self.pct_mode, self.box_text(), self.box_auto, self.box_exact

    def _clicked(self) -> None:
        # a click on the pane (not a key): the active one, the keyboard its own; an open history closes (as a click
        # outside Windows' history does)
        self.app.take_keys()
        self.app.activate(self)
        self.close_history()

    def edit_menu(self, event) -> None:
        # (user's) A right-click on the display: Copy (the number shown, to the clipboard; greyed on an error) and
        # Paste (a number on the clipboard, as if typed: greyed when it holds none)
        self._menu(event, self.copy, self.engine.error is None, self.paste, paste_text(self._clipboard()) is not None)

    def box_menu(self, event) -> None:
        # (user's) A right-click on the percentage box: Copy (its percentage; a selection: only that; greyed when
        # empty) and Paste (a percentage on the clipboard into the box: greyed when it holds none)
        self._menu(event, self.box_copy, bool(self._box_text()), self.box_paste,
                   paste_percent(self._clipboard()) is not None)

    def _menu(self, event, copy, can_copy: bool, paste, can_paste: bool) -> None:
        # The Copy / Paste menu: its calculator active; one menu for every display and box, made at the first
        # right-click, in the theme's colours
        app = self.app
        app.activate(self)
        menu = app.copy_menu
        if menu is None:
            menu = app.copy_menu = tk.Menu(app.root, tearoff=0, font=app.fonts["top"])
            menu.add_command(label="Copy")
            menu.add_command(label="Paste")
        menu.config(bg=T.pane, fg=T.text, activebackground=T.accent, activeforeground=T.accent_text,
                    disabledforeground=T.off_text)
        menu.entryconfigure(0, command=copy, state="normal" if can_copy else "disabled")
        menu.entryconfigure(1, command=paste, state="normal" if can_paste else "disabled")
        menu.tk_popup(event.x_root, event.y_root)

    def copy(self) -> None:
        # the number on the clipboard as shown with commas ("1,234.5"); with a space or none, the digits alone
        # ("1234.5": the space is a gap, not a character, user's); an error: nothing
        if self.engine.error is not None:
            return
        text = self.engine.text()
        self.clipboard_clear()
        self.clipboard_append(text if SEP == "," else text.replace(",", ""))

    def _clipboard(self) -> str:
        try:
            return self.clipboard_get()
        except tk.TclError:  # (empty, or not text)
            return ""

    def paste(self) -> None:
        # the clipboard's number into the calculator as if typed (a key: % of Total ends, the box recalculated); not a
        # number it can take: a beep
        raw = paste_text(self._clipboard())
        if raw is None:
            self.bell()
            return
        self.app.take_keys()
        self.close_history()
        self.app.activate(self)
        self.app.changed()
        self.pct_mode = None
        self.engine.paste(raw)
        self._recalc()
        self.refresh()

    def _box_text(self) -> str:
        # what the box's Copy takes: its selection, else all of it (under the cover: its percentage)
        e = self.pct_entry
        text = e.get()
        if e.selection_present():
            return text[e.index("sel.first"):e.index("sel.last")]
        return text

    def box_copy(self) -> None:
        # the box's percentage on the clipboard (a selection: only that); empty: nothing
        text = self._box_text()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)

    def box_paste(self) -> None:
        # The clipboard's percentage into the box, replacing it ("12.5 %" -> "12.5"), as if typed: the user's
        # percentage (_edit), a save due; the keyboard in the box (Enter = % of Total). None it can hold: a beep
        text = paste_percent(self._clipboard())
        if text is None:
            self.bell()
            return
        self.app.activate(self)
        e = self.pct_entry
        e.delete(0, "end")
        e.insert(0, text)
        e.icursor("end")
        e.focus_set()

    def _box_key(self, event):
        # Ctrl+C / Ctrl+V in the box (by the key, any layout: App._on_key's): its menu's Copy and Paste ("break":
        # not Tk's own, which copies nothing without a selection and pastes at the cursor, refusing "12.5%");
        # other Ctrl keys stay Tk's (Ctrl+X, ...)
        what = COPY_PASTE.get(event.char) or COPY_PASTE.get(getattr(event, "keycode", 0))
        if what is None:
            return None
        (self.box_copy if what == "copy" else self.box_paste)()
        return "break"

    def _box_typed(self, event):
        # a key typed into the box: a lone "0" replaced (_into_zero); any other key or text, or Alt: Tk's own
        return None if event.state & ALT or not self._into_zero(event.char) else "break"

    def _into_zero(self, ch: str) -> bool:
        # (into_zero on this calculator's box: its writes are the user's edit, _edit)
        return into_zero(self.pct_entry, ch)

    def _box_click(self, key: str) -> None:
        # (user's) A keypad key clicked while this calculator's box holds the cursor (clicked into: Tk's buttons
        # take no focus, so it stays there): type_key (what the box can't hold refused: _edit, which makes it the
        # user's percentage, blue + lit, a save due). The number is left alone
        type_key(self.pct_entry, key)

    def toggle_history(self) -> None:
        # the history icon
        self.app.activate(self)
        if self.history is not None:
            self.close_history()
        else:
            from .history import HistoryPanel  # (loaded at the first opening)
            self.history = HistoryPanel(self)

    def close_history(self) -> None:
        if self.history is not None:
            self.history.destroy()
            self.history = None

    def clear_history(self) -> None:
        # the history's bin
        self.engine.forget()
        self.app.changed()
        if self.history is not None:
            self.history.fill()

    def recall(self, i: int) -> None:
        # a history entry clicked: back in the calculator (its result, its sum above), the history closed; the
        # calculator active, the keyboard its own (code review: as a key's click)
        self.app.take_keys()
        self.app.activate(self)
        self.app.changed()
        self.pct_mode = None
        self.engine.recall(i)
        self.close_history()
        self._recalc()
        self.refresh()

    def press(self, key: str) -> None:
        if key == "pct" and not self.app.has_total():
            return  # (user's: the Total empty, % of Total is greyed: Enter in the box does nothing either)
        focus = self.app.focused()
        if key in BOX_KEYS and focus is not None:
            if focus is self.pct_entry:
                self._box_click(key)  # (user's: the cursor in this calculator's box: its digits, point and ⌫ type there)
                return
            if focus is self.app.total_entry:
                type_key(focus, key)  # (user's: the cursor in the Total's box: they type there; the calculators follow it)
                return
        self.app.take_keys(focus)  # (any other key clicked: the keyboard types into the calculators, not a box)
        self.app.changed()
        if key == "history":
            self.toggle_history()
            return
        self.close_history()  # (a key typed while the history is open: it closes, the key counts)
        self.app.activate(self)
        e = self.engine
        if key == "remove":
            self.app.remove(self)
            return
        if key == "pct":
            self._percent()
            self.refresh()
            return
        self.pct_mode = None  # (the number is the user's again)
        if key.isdigit():
            e.digit(key)
        elif key == ".":
            e.point()
        elif key in OPS:
            e.operator(key)
        elif key == "=":
            e.equals()
        elif key == "back":
            e.backspace()
        elif key == "ce":
            e.clear_entry()
        elif key == "c":
            e.clear()
            # (user's) C resets the percentage box to 0 too, whoever filled it, with or without a Total: the number's
            # own 0 % (box_auto), so a number typed and a Total typed later give its percentage; % of Total takes it
            # as 0 %
            self._set_box("0", ZERO)
        elif key == "neg":
            e.negate()
        self._recalc()
        self.refresh()

    def _percent(self) -> None:
        # "% of Total": percentage mode with the box's percentage (its share of the Total goes into the calculator now,
        # and again whenever the Total changes). A box _recalc filled, as it wrote it: its exact percentage (code
        # review: the rounded "14.2857" made 1,000 of 7,000 999.999). No percentage: the keyboard to the box, to type
        # one; a Total that isn't a number (red) or is 0: to the Total's box (the mode stays: a Total typed then fills the
        # number in; at 0 the number is 0 now: _put_share). An empty Total: never here (user's: % of Total greyed,
        # press). (No note says so: the note line is gone, user's)
        text = self.box_text()
        if self.box_auto and self.box_exact is not None and text == pct_text(self.box_exact):
            pct = self.box_exact
        else:
            pct = parse_percent(text)
        if pct is None:
            self.pct_entry.focus_set()
            return
        self.pct_mode = pct
        if not self.app.total():
            self.app.total_entry.focus_set()
        self._put_share()

    def _put_share(self) -> None:
        # the percentage's share of the Total into the calculator. (user's) A Total of 0 or an empty one (cleared, the
        # Total's C): 0; the mode stays, so a Total typed later fills the number in. A Total that isn't a number (red):
        # the number stays
        total = self.app.total()
        if total is None and self.app.has_total():
            return
        self.engine.put(share_of(self.pct_mode, total or ZERO))
        if self.engine.error is not None:
            self.pct_mode = None

    def follow_total(self) -> None:
        # the Total changed (or a new calculator): in percentage mode, the share of the new Total (0 when it is 0 or
        # empty, user's); a box holding the
        # number's own percentage (_recalc), or an empty one, gets the new one (the number stays): 0 at 0 (user's);
        # a typed one stays (blue or not: it may match the number now, or no longer)
        if self.pct_mode is not None:
            self._put_share()
        elif self.box_auto or not self.box_text():
            self._recalc()
        self.refresh()

    def _recalc(self) -> None:
        # (user's) The number's percentage of the Total into the box once the number is a whole value: after "=",
        # or while a number is typed with no operator waiting (never mid-sum: an operand is no share). Zero (user's):
        # "0", unless the user typed the box. A share the box can't hold (negative, a million % or more): a box this
        # wrote is emptied, one the user typed stays. An error, or mid-sum: the box stays. No Total (empty, red): the
        # box stays. (user's) A Total of 0 (the start, the Total's C): a box of the number's own or an empty one holds
        # none, as its own (box_auto: a new Total fills it in), shown as UNDEFINED (_render); a typed one stays
        e = self.engine
        if e.error is not None or e.op is not None:
            return
        total = self.app.total()
        if not total:
            if total is not None and (self.box_auto or not self.box_text()):
                self._set_box("", None, True)
            return
        v = e.value()
        if not v:
            if self.box_auto or not self.box_text():
                self._set_box("0", ZERO)
            return
        exact = percent_of(v, total)
        text = pct_text(exact)
        if text:
            self._set_box(text, exact)
        elif self.box_auto:
            self._set_box("", None)

    def _set_box(self, text: str, exact: Decimal | None, auto: bool | None = None) -> None:
        # the box's percentage; exact: the percentage behind it (_recalc's: box_auto), None: the user's / empty; auto:
        # its own all the same (a Total of 0: none behind it). Shown by _render
        self.box_auto, self.box_exact = (exact is not None) if auto is None else auto, exact
        self._write(text)
        self._render()

    def _write(self, text: str) -> None:
        # the box's text written, not the user's edit; the same text: no rewrite, validation and redraw
        e = self.pct_entry
        if e.get() != text:
            self._writing = True
            try:
                e.delete(0, "end")
                e.insert(0, text)
            finally:
                self._writing = False

    def box_text(self) -> str:
        # the box's percentage (its own or typed; "" none): what it holds (the cover is only drawn over it)
        return self.pct_entry.get()

    def _render(self) -> None:
        # (user's) At a Total of 0 the box shows UNDEFINED (its own percentage: none of 0), or "undefined ← 25" for a
        # percentage typed (kept: % of Total and the next Total use it; user's: "keep the typed percentages, even if
        # the total is 0"): the cover over it (_draw_cover); while it holds the keyboard (being edited: "clicking/
        # typing into the box will show that typed number for you to change") and at any other Total: the box
        total = self.app.total()
        if total is not None and not total and self.app.focused() is not self.pct_entry:
            self._draw_cover()
            if not self._covered:
                self.cover.place(in_=self.pct_entry, x=1, y=1, relwidth=1, relheight=1, width=-2, height=-2)
                self._covered = True
        elif self._covered:
            self.cover.place_forget()
            self._covered = False

    def _draw_cover(self) -> None:
        # (user's) UNDEFINED in italics and the arrow upright, both in the grey T.undefined ("slightly greyer than the
        # % of Total number"), then a percentage typed in the box's own colour, right-aligned as the box's text
        c, value = self.cover, self.pct_entry.get()
        typed = value if value and not self.box_auto else ""
        w, h = c.winfo_width(), c.winfo_height()
        key = (typed, self._fg(bool(self._lit)), w, h, self.app._font_size["box"])
        if key == self._drawn:
            return
        self._drawn = key
        c.delete("all")
        f, x, y = self.app.fonts["box"], w - self.app.px(1), h // 2
        if typed:
            c.create_text(x, y, text=typed, anchor="e", font=f, fill=key[1], tags="num")
            x -= f.measure(typed)
            c.create_text(x, y, text=ARROW, anchor="e", font=f, fill=T.undefined, tags="arrow")
            x -= f.measure(ARROW)
        c.create_text(x, y, text=UNDEFINED, anchor="e", font=self.app.fonts["box_italic"], fill=T.undefined,
                      tags="undef")

    def _cover_clicked(self, event=None) -> None:
        # a click on the cover: the box to edit, its percentage shown, the cursor at its end (_render: the cover back
        # when the keyboard leaves it with the Total still 0)
        self.cover.place_forget()
        self._covered = False
        e = self.pct_entry
        e.focus_set()
        e.icursor("end")

    def _fg(self, lit: bool) -> str:
        # the box's text colour: a changed percentage's blue (_mark_changed), else the text's
        return T.changed if lit else T.text

    def _edit(self, text: str) -> bool:
        # The box's validation (Tk: every change to its text, typed, pasted or set): what it may hold
        # (ok_percent); a change the user makes (not _set_box's) makes the percentage the user's: zero or a new
        # Total leave it, % of Total takes it as typed (code review: a key that changed nothing, Tab or an arrow,
        # dropped the exact percentage)
        if not ok_percent(text):
            return False
        if not self._writing:
            self.box_auto, self.box_exact = False, None
            self.app.changed()
            self._mark_changed(text)
        return True

    def _mark_changed(self, text: str | None = None) -> None:
        # (user's) A percentage the user typed that the number doesn't show (not applied yet, or the number or the
        # Total changed since): the box's text blue (T.changed) and % of Total lit; otherwise neither (percentage mode
        # no longer lights it). text: what the box is about to hold (its validation), else what it holds. (user's)
        # The Total empty (cleared, or none typed yet): % of Total ALWAYS greyed, never lit (the box may still be blue)
        on = self._differs(self.box_text() if text is None else text)
        usable = self.app.has_total()
        if on is not self._lit or usable is not self._usable:
            b = self.buttons["pct"]
            lit(b, on and usable, "pct")
            set_enabled(b, usable, b.normal_bg)
            if on is not self._lit:
                self.pct_entry.config(fg=self._fg(on))
            self._lit, self._usable = on, usable

    def _differs(self, text: str) -> bool:
        # The box's percentage is the user's (_recalc's is the number's own) and not the number's percentage of the
        # Total as the box would show it (an error, a negative number: not); no Total: unless it is the percentage in
        # use (% of Total pressed, waiting for a Total) or 0 at 0. Empty or a lone point: no percentage, nothing
        if self.box_auto:
            return False
        p = parse_percent(text)
        if p is None:
            return False
        e = self.engine
        if e.error is not None:
            return True
        v = e.value()
        total = self.app.total()
        if not total:
            return p != self.pct_mode and bool(p or v)
        own = pct_text(percent_of(v, total))
        return not own or Decimal(own) != p

    def refresh(self) -> None:
        # (every key: only what changed is set again: each change is a new layout and redraw)
        e = self.engine
        for label, text in ((self.expr, shown(e.expr)), (self.number, shown(e.text()))):
            if label.cget("text") != text:
                label.config(text=text)
        self._mark_changed()
        self._render()  # (after _mark_changed: the cover's percentage in the box's colour)
        self._fit()

    def _fit(self) -> None:
        # the number's largest font that fits the pane's width, no bigger than the fit level's
        room = self.number.winfo_width() - 4
        if room <= 4:
            return
        f = self.app.fit_font(self.number.cget("text"), room, self.sizes)
        if self.number.cget("font") != str(f):
            self.number.config(font=f)


class App:
    def __init__(self, root: tk.Tk | None = None, show: bool = True):
        global T, SEP
        if show:
            claim_slot()  # (first: Update Now's other_copies sees a copy still starting; code review)
        T = THEMES.get(settings.get("Theme"), THEMES["dark"])
        SEP = SEPARATORS[settings.get("Separator")]
        if root is None:
            dpi_aware()
            own_app_id()
            root = tk.Tk()
        self.root = root
        try:
            root.iconbitmap(default=ICON)  # (every window: the main one, Settings)
        except tk.TclError:
            pass
        self.shown = show
        root.title(TITLE)
        # (built and measured hidden, shown once at its size: on screen, Tk showed it at the first idle and every fit
        # level measured flashed by, then it jumped to its size; user's: it grew like an animation. Tests: never shown)
        root.withdraw()
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self._number_fonts: dict[int, tkfont.Font] = {}
        self._char_w: dict[int, dict[str, int]] = {}  # (fit_font: a number font's character widths, per size)
        families = set(tkfont.families(root))
        family = "Segoe UI" if "Segoe UI" in families else "TkDefaultFont"
        self.family = family
        # (the number in Windows Calculator's semibold where the font is there)
        self.number_family = "Segoe UI Semibold" if "Segoe UI Semibold" in families else family
        self.fonts = {"title": tkfont.Font(root, family=family, size=9),
                      "expr": tkfont.Font(root, family=family, size=10),
                      "key": tkfont.Font(root, family=family, size=14),
                      "small": tkfont.Font(root, family=family, size=10),
                      # (⌫: not in Segoe UI; Windows' search for a font that has it took 67 ms at start and again at
                      # every resize: the font it finds, named; sized as "small")
                      "back": tkfont.Font(root, family="Segoe UI Symbol" if "Segoe UI Symbol" in families else family,
                                          size=10),
                      "box": tkfont.Font(root, family=family, size=11),
                      "box_italic": tkfont.Font(root, family=family, size=11, slant="italic"),   # (UNDEFINED)
                      "top": tkfont.Font(root, family=family, size=11),
                      "head": tkfont.Font(root, family=family, size=12, weight="bold"),
                      "link": tkfont.Font(root, family=family, size=12, weight="bold", underline=True),
                      "total": tkfont.Font(root, family=family, size=14)}
        # (the sizes the fit levels change: _apply_fonts)
        self._font_size = {n: self.fonts[n].cget("size")
                           for n in ("title", "expr", "key", "small", "back", "box", "box_italic")}
        icons = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in families), None)
        self.gear = (tkfont.Font(root, family=icons, size=12), GEAR) if icons else (self.fonts["top"], "⚙")
        self.history_icon = (tkfont.Font(root, family=icons, size=11), HISTORY_ICON) if icons else \
            (self.fonts["top"], "↺")
        self.bin = (tkfont.Font(root, family=icons, size=11), BIN) if icons else (self.fonts["small"], "Clear")
        # (Remove in a narrow pane: an ✕, U+E711 Cancel)
        self.close_icon = (tkfont.Font(root, family=icons, size=9), "") if icons else (self.fonts["small"], "✕")
        # (the update dialog's info / warning icon: U+E946 Info, U+E7BA Warning)
        self.status_icon = (tkfont.Font(root, family=icons, size=20), ("\uE946", "\uE7BA")) if icons else \
            (self.fonts["head"], ("ℹ", "⚠"))
        # (Settings' checkbox: empty / ticked)
        self.icon_font = tkfont.Font(root, family=icons, size=13) if icons else self.fonts["head"]
        self.checkbox = ("", "") if icons else ("☐", "☑")
        self.total_var = tk.StringVar(root, value="0")  # (user's: the Total starts at 0)
        self.total_var.trace_add("write", lambda *a: self._total_changed())
        self.panes: list[CalcPane] = []
        self.active: CalcPane | None = None
        self.settings_window = None  # (settings_window.SettingsWindow: one at a time)
        self.update_window = None  # (Settings' Check For Updates: update_window.UpdateWindow, one at a time)
        self.update_job = None  # (its Update Now download while it runs: update_window.Job, one at a time)
        self.saver = None  # (Save Calculators on: saves.Saver, which saves the calculators after each change)
        self.copy_menu = None  # (the displays' right-click menu, Copy and Paste: CalcPane.edit_menu)
        # the fit level in use (FIT_LEVELS), the top bar's (TOP_LEVELS), and what each needs (_measure)
        self.fit, self.top_fit = 0, 0
        self.fits: list[tuple[int, int, int]] = []  # per fit level: a calculator's (width with the short row, height,
        # the whole percentage row's width)
        self.top_widths: list[int] = []  # per top level: the window width the top bar needs
        self.top_h = 0  # (its height)
        self._refit_due: str | None = None  # (a refit waiting: its after id)
        root.bind("<Key>", self._on_key)
        # (the window's own class: a binding on the root itself also runs for every widget in it: 5,400 Python
        # callbacks in a resize drag, at start and when a theme switch destroys them)
        root.bind_class("Tk", "<Configure>", self._on_configure)
        root.bind_class("Tk", "<Destroy>", self._on_destroy, add="+")
        root.report_callback_exception = self._callback_error
        root.protocol("WM_DELETE_WINDOW", self.quit)  # (Save Calculators: saved before it closes)
        # (Windows ending the session, sign-out or shutdown: Tk's WM_QUERYENDSESSION; saved at once too)
        root.protocol("WM_SAVE_YOURSELF", lambda: self.saver is not None and self.saver.flush())
        self._build()
        if settings.get("SaveCalcs"):  # (the last calculators back; saves.py loaded only then)
            from . import saves
            self.saver = saves.Saver(self)
        if self.saver is None or not self.saver.restore():
            self.add()
        self._measure()
        self._layout()  # (the minimum size from what was just measured)
        s = self.px
        counts = rows_of(len(self.panes), self.max_calcs(), self.two_rows())  # (restored ones: maybe more)
        cols, rows = counts[0], len(counts)
        # Inside its monitor's work area, room left for the title bar, as _grow does (code review: placed against the
        # primary screen's full height it ran under the taskbar on a smaller screen, 1080p at 150 %); the fit level
        # for that size picked before it shows (the calculator's size there = the window less _build's and
        # _layout's paddings), so no other level flashes by
        left, top, right, bottom = monitor_work(root)
        w = min(max(s(PANE_W * cols + 40), self.top_widths[0]), right - left - s(20))
        h = min(s(PANE_H * rows + TOP_H), bottom - top - s(40))
        root.geometry(f"{w}x{h}+{left + max(0, (right - left - w) // 2)}"
                      f"+{top + max(0, (bottom - top - s(40) - h) // 3)}")
        self.refit_to((w - 2 * s(EDGE - GAP)) // cols - 2 * s(GAP),
                      (h - self.top_h - 2 * s(EDGE) - s(EDGE - GAP)) // rows - 2 * s(GAP), w)
        if show:
            title_bar(root)  # (before it shows: the same frame window, hidden or not)
            root.deiconify()
            root.after(1500, self._ensure_shortcut)
            root.after(800, self._tell_update_failed)

    # ---- building (again for another theme)

    def _build(self) -> None:
        # the top bar and the calculators' area, in the theme in use
        s, root = self.px, self.root
        root.configure(bg=T.bg)
        top = self.top = tk.Frame(root, bg=T.bg)
        top.pack(side="top", fill="x", padx=s(EDGE), pady=s(EDGE))
        # the gear (Settings) first, in front of the Total
        font, glyph = self.gear
        self.settings_button = button(top, glyph, "gear", lambda: self.open_settings(), font)
        self.settings_button.config(padx=s(6), pady=s(2))
        self.settings_button.box.pack(side="left", padx=(0, s(GEAR_GAP)))
        self.total_label = tk.Label(top, text=TOP_LEVELS[self.top_fit][0], bg=T.bg, fg=T.text, font=self.fonts["top"])
        self.total_label.pack(side="left")
        self.total_entry = field(top, textvariable=self.total_var, font=self.fonts["total"],
                                 width=TOP_LEVELS[self.top_fit][2])
        self.total_entry.pack(side="left", padx=s(6), ipady=s(1))
        self.total_entry.bind("<Return>", lambda e: self.root.focus_set())
        self.total_entry.bind("<Escape>", lambda e: self.root.focus_set())
        # (a digit typed into the Total at 0 replaces the 0: into_zero; any other key, or Alt: Tk's own)
        self.total_entry.bind("<KeyPress>", self._total_typed)
        # (user's) C right after the Total's box: sets it to 0 (clear_total); greyed while it is empty (choice: as % of
        # Total is)
        self.clear_button = button(top, "C", "func", self.clear_total, self.fonts["top"])
        self.clear_button.config(padx=s(8), pady=s(2))
        self.clear_button.box.pack(side="left")
        self._clear_usable = None  # (what the C shows, set only when it changes: _total_changed)
        self.add_button = button(top, TOP_LEVELS[self.top_fit][1], "add", self.add, self.fonts["top"])
        self.add_button.config(padx=s(10), pady=s(2))
        self.add_button.box.pack(side="right")
        # (the count at one width, "20 of 20" fits: "1 of 8" -> "1 of 10" made the top bar, and so the window's
        # minimum width, 16 px wider)
        self.count = tk.Label(top, text="", bg=T.bg, fg=T.dim, font=self.fonts["top"], anchor="e",
                              width=len(f"{MAX_LIMIT} of {MAX_LIMIT}"))
        self.count.pack(side="right", padx=s(6))
        self.area = tk.Frame(root, bg=T.bg)
        # (the calculators EDGE from the window's edges like the top bar: the area's padding + each one's GAP)
        self.area.pack(side="top", fill="both", expand=True, padx=s(EDGE - GAP), pady=(0, s(EDGE - GAP)))
        self._total_changed(follow=False)

    def set_theme(self, name: str) -> None:
        # Settings' Theme: stored, then every widget built again in it; each calculator keeps its number,
        # sum, percentage mode and box, the Total and the active calculator stay; an open Settings window
        # is built again where it was
        global T
        if name not in THEMES or THEMES[name] is T:
            return
        same_size = bool(T.outline) == bool(THEMES[name].outline)  # (only the outlines change the sizes)
        T = THEMES[name]
        settings.set("Theme", name)
        states = [p.state() for p in self.panes]
        active = self.panes.index(self.active) if self.active in self.panes else 0
        at = self.settings_window.position() if self.settings_window is not None else None
        if self.settings_window is not None:
            self.settings_window.close()
        for w in (self.top, self.area):
            w.destroy()
        self.panes, self.active = [], None
        self._build()
        for n, st in enumerate(states, start=1):
            self.panes.append(CalcPane(self, self.area, n, *st))
        # (High Contrast's outlines make every key a little bigger; Dark and Light measure the same: 15 % of a switch)
        if same_size and self.fits:
            self._apply_fit(self.fit)
        else:
            self._measure()
        self._layout()
        self.activate(self.panes[min(active, len(self.panes) - 1)])
        if self.shown:
            title_bar(self.root)
        if at is not None:
            self.open_settings(at)

    def set_separator(self, name: str) -> None:
        # Settings' Thousands Separator (user's): stored, every number and sum shown again with it (open histories too)
        global SEP
        if name not in SEPARATORS:
            return
        settings.set("Separator", name)
        if SEPARATORS[name] == SEP:
            return
        SEP = SEPARATORS[name]
        for p in self.panes:
            p.refresh()
            if p.history is not None:
                p.history.fill()

    def open_settings(self, at: tuple[int, int] | None = None):
        if self.settings_window is not None:
            self.settings_window.win.lift()
            return self.settings_window
        from .settings_window import SettingsWindow  # (loaded at the first opening)
        self.settings_window = SettingsWindow(self, at)
        return self.settings_window

    def open_update(self, owner):
        # Settings' Check For Updates: the update dialog over `owner` (update_window.py loaded only now), or the open
        # one brought to the front
        if self.update_window is not None and self.update_window.alive():
            self.update_window.win.lift()
            return self.update_window
        from .update_window import UpdateWindow
        self.update_window = UpdateWindow(self, owner)
        return self.update_window

    def quit(self) -> None:
        # the app's normal exit (its window closed; Update Now: the helper waits for this process to end, then swaps
        # the files); Save Calculators: the calculators saved first
        if self.saver is not None:
            try:
                self.saver.flush()
            except Exception:  # noqa: BLE001 - (never keeps the window open)
                pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _tell_update_failed(self) -> None:
        # (TrayApps' rule) A failed Update Now is told once, at the next start: <data folder>/.update/updateFailed.txt
        # (selfupdate loaded only when it's there); the note goes, files that couldn't be put back stay
        try:
            if not os.path.isfile(os.path.join(settings.folder(), ".update", "updateFailed.txt")):
                return
            from . import selfupdate
            got = selfupdate.take_failure()
        except Exception:  # noqa: BLE001 - never stops the app
            return
        if got is None:
            return
        failed, kept, log = got
        text = f"The last update failed: {failed}"
        if kept:
            text += f"\n\nFiles that couldn't be put back are in:\n{kept}"
        if log:
            text += f"\n\nThe update's log:\n{log}"  # (user's: to debug it)
        from tkinter import messagebox
        messagebox.showwarning("AlloCalc", text, parent=self.root)

    def _ensure_shortcut(self) -> None:
        # (1.5 s after start, while Add To Start Menu is on: the shortcut added if missing, rewritten if outdated;
        # shortcut.py loaded only then; never stops the app)
        try:
            if settings.get("StartMenu"):
                from . import shortcut
                shortcut.ensure()
        except Exception:  # noqa: BLE001
            pass

    # ---- helpers

    def px(self, v: float) -> int:
        return int(round(v * self.scale))

    def number_font(self, size: int) -> tkfont.Font:
        f = self._number_fonts.get(size)
        if f is None:
            weight = "normal" if self.number_family != self.family else "bold"
            f = self._number_fonts[size] = tkfont.Font(self.root, family=self.number_family, size=size,
                                                       weight=weight)
        return f

    def fit_font(self, text: str, room: int, sizes: tuple[int, ...]) -> tkfont.Font:
        # the number font of the largest of `sizes` that fits `text` into `room` px (else the smallest). A number's
        # width = the sum of its characters' widths, each measured once per size when first seen (`_char_w`: at
        # most 14 per size, the thin space of Space too; the sum equals Tk's measure, checked for 2400 numbers in both
        # number fonts, every size; all 13 at once cost 10 ms at start, where 14 sizes fit a "0"); other text (an
        # error, an exponent) by Tk
        for size in sizes:
            f = self.number_font(size)
            cw = self._char_w.get(size)
            if cw is None:
                cw = self._char_w[size] = {}
            width = 0
            for c in text:
                w = cw.get(c)
                if w is None:
                    if c not in "0123456789,.- ":
                        width = f.measure(text)
                        break
                    w = cw[c] = f.measure(c)
                width += w
            if width <= room:
                break
        return f

    def focused(self):
        # the widget holding the keyboard; None: none, or one Tkinter doesn't know (focus_get's KeyError: a menu's)
        try:
            return self.root.focus_get()
        except (KeyError, tk.TclError):
            return None

    def take_keys(self, focus=None) -> None:
        # (user's bug: "when I use the calculator, it deletes the total") A click on a calculator takes the keyboard
        # from the Total and percentage boxes: Tk's buttons don't take the focus, so after typing the Total it
        # stayed there and keys typed for the calculator went into it (Backspace: "5000" -> "500", seen). Except a
        # calculator's digits, point and ⌫ while its own box holds the cursor: they type there (press). focus: the
        # caller's focused() (press: read once per key)
        if isinstance(self.focused() if focus is None else focus, tk.Entry):
            self.root.focus_set()

    def bar_width(self) -> int:
        # the width a calculator's whole percentage row needs at the fit level in use (0: not measured yet)
        return self.fits[self.fit][2] if self.fits else 0

    # ---- fitting (FIT_LEVELS, TOP_LEVELS)

    def _apply_fonts(self, f: Fit) -> None:
        # (each size kept here, `_font_size`: a font's configure re-lays out every widget in the window, and reading
        # its size back is a Tcl command)
        fonts, have = self.fonts, self._font_size
        for name, size in (("key", f.key), ("small", f.small), ("back", f.small), ("box", f.box), ("box_italic", f.box),
                           ("expr", f.label), ("title", max(7, f.label - 1))):
            if have[name] != size:
                fonts[name].configure(size=size)
                have[name] = size

    def _apply_fit(self, i: int) -> None:
        # fit level i: the shared fonts, each calculator's padding, number size and short-row width
        self.fit = i
        f = FIT_LEVELS[i]
        self._apply_fonts(f)
        for p in self.panes:
            self._fit_pane(p)

    def _fit_pane(self, p: "CalcPane") -> None:
        p.apply_fit(FIT_LEVELS[self.fit])
        if self.fits:
            p.full_w = self.fits[self.fit][2]
        p._fit_bar(p.winfo_width())

    def _apply_top(self, i: int) -> None:
        # top level i: the Total's label, Add Calculator's text, the Total box's width, the count short or not
        self.top_fit = i
        label, add, width, _ = TOP_LEVELS[i]
        self.total_label.config(text=label)
        self.add_button.config(text=add)
        self.total_entry.config(width=width)
        self._show_count()

    def _show_count(self) -> None:
        n, most = len(self.panes), self.max_calcs()
        self.count.config(text=f"{n}/{most}" if TOP_LEVELS[self.top_fit][3] else f"{n} of {most}",
                          width=len(f"{MAX_LIMIT}/{MAX_LIMIT}") if TOP_LEVELS[self.top_fit][3] else
                          len(f"{MAX_LIMIT} of {MAX_LIMIT}"))

    def _measure(self) -> None:
        # What every fit level needs, measured on the first calculator (fonts and padding as the level has them; the
        # number's frame as tall as the level's largest number: the number itself, placed in it, adds no size): its
        # requested width with the short percentage row, its height, and the whole row's width; and the window width
        # the top bar needs at each top level. Then the levels in use again. Before the window shows (start, a new
        # theme): nothing flickers. The most compact level first: it ends at level 0, the one a start uses (nothing
        # to change back)
        if not self.panes:
            return
        s, p = self.px, self.panes[0]
        compact = p.compact
        fits, full, row = [], 0, None
        for f in reversed(FIT_LEVELS):
            self._apply_fonts(f)
            p.apply_fit(f, False)
            if (f.small, f.box, f.pad) != row:  # (the whole row's width: only its fonts and padding change it)
                row = f.small, f.box, f.pad
                p._set_compact(False)
                p.update_idletasks()
                full = p.bar.winfo_reqwidth() + s(2 * f.pad) + 4
                p._set_compact(True)
            p.update_idletasks()
            fits.append((p.winfo_reqwidth(), p.winfo_reqheight(), full))
        if p.compact != compact:
            p._set_compact(compact)
        fits.reverse()
        self.fits = fits
        widths, in_use = [], self.top_fit
        for i in range(len(TOP_LEVELS)):
            self._apply_top(i)
            self.top.update_idletasks()
            widths.append(self.top.winfo_reqwidth() + s(2 * EDGE + 4))
        self.top_widths = widths
        self.top_h = self.top.winfo_reqheight()  # (the same at every top level: _layout's minimum height)
        self._apply_top(in_use)
        self._apply_fit(self.fit)

    def _on_configure(self, event) -> None:
        # the window resized (or moved): a refit (the top bar follows the window's width)
        if event.widget is self.root:
            self.schedule_refit()

    def schedule_refit(self) -> None:
        # a refit, once, when Tk is idle (a calculator's or the window's size changed); its id kept to cancel it
        if not self._refit_due:
            self._refit_due = self.root.after_idle(self._refit)

    def _on_destroy(self, event) -> None:
        # the window gone with a refit still waiting: cancelled (Tk's idle queue is the thread's: another window's
        # update would run it, "invalid command name ..._refit")
        if event.widget is self.root and self._refit_due:
            self.root.after_cancel(self._refit_due)
            self._refit_due = None
        if event.widget is self.root and self.saver is not None:
            self.saver.cancel()  # (a save waiting: quit wrote it)

    def _refit(self) -> None:
        self._refit_due = None
        if not self.panes or not self.fits or not self.root.winfo_ismapped():
            return  # (a hidden window's sizes mean nothing)
        # (the layout still waiting done first: right after the window showed, the calculator was half laid out
        # (994 x 384 of 1002 x 1152): the most compact level flashed by before the full one)
        self.root.update_idletasks()
        p = self.panes[0]
        self.refit_to(p.winfo_width(), p.winfo_height(), self.root.winfo_width())

    def refit_to(self, width: int, height: int, window_width: int) -> None:
        # The roomiest fit level whose calculator fits width x height, and the roomiest top level that fits the
        # window's width (none fits: the most compact)
        if width > 1 and height > 1:
            i = next((i for i, (w, h, _) in enumerate(self.fits) if w <= width and h <= height), len(self.fits) - 1)
            if i != self.fit:
                self._apply_fit(i)
        if window_width > 1 and self.top_widths:
            t = next((i for i, w in enumerate(self.top_widths) if w <= window_width), len(self.top_widths) - 1)
            if t != self.top_fit:
                self._apply_top(t)

    def max_calcs(self) -> int:
        # Max Calculators as the rows allow it (user's): with Two Rows an even number 2..20 (odd: rounded up, so
        # the rows split evenly), without 1..ONE_ROW_MAX 10 (more: 10)
        n = settings.get("MaxCalcs")
        return min(MAX_LIMIT, n + n % 2) if self.two_rows() else min(n, ONE_ROW_MAX)

    def two_rows(self) -> bool:
        return settings.get("TwoRows")

    def slider_range(self) -> tuple[int, int, int, int]:
        # the Max Calculators slider's (lowest, highest, step, track start): two rows on a 0..20 track (10 in the
        # middle; 2 at least), one row on a 0..10 track (5 in the middle; 1 at least)
        return (2, MAX_LIMIT, 2, 0) if self.two_rows() else (1, ONE_ROW_MAX, 1, 0)

    def set_max(self, n: int) -> None:
        # Settings' Max Calculators: stored, applied at once (Add Calculator, the count, the rows); lowered below
        # the calculators open: the extra ones are closed (_close_extras)
        settings.set("MaxCalcs", n)
        self._close_extras()
        self._layout()
        self._grow()

    def _close_extras(self) -> None:
        # (user's) More calculators open than the max allows (it was lowered, or Two Rows turned off: at most 10):
        # the ones past it are closed, the last ones first; the active one, if closed, passes to the last left
        most = self.max_calcs()
        while len(self.panes) > max(1, most):
            p = self.panes.pop()
            if self.active is p:
                self.active = None
            p.destroy()
            self.changed()
        if self.active is None and self.panes:
            self.activate(self.panes[-1])

    def set_two_rows(self, on: bool) -> None:
        # Two Rows switched: the max made right for it and stored too (on: odd → the even number above; off: at
        # most 10), applied at once
        settings.set("TwoRows", on)
        settings.set("MaxCalcs", self.max_calcs())
        self._close_extras()
        self._layout()
        self._grow()

    def top_width(self) -> int:
        # the window width the top bar needs (Total, its box, the count, Add Calculator): never cut off
        self.top.update_idletasks()
        return self.top.winfo_reqwidth() + self.px(2 * EDGE + 4)

    def total(self):
        return parse_number(self.total_var.get())

    def has_total(self) -> bool:
        # (user's) something typed in the Total's box (empty or blanks: % of Total greyed in every calculator)
        return bool(self.total_var.get().strip())

    def _total_typed(self, event):
        # a key typed into the Total's box: a digit or point into its lone "0" replaces it (into_zero); any other
        # key, or Alt: Tk's own
        return None if event.state & ALT or not into_zero(self.total_entry, event.char) else "break"

    def clear_total(self) -> None:
        # (user's) the Total's C: the Total set to 0 ("Pushing C on the total should make it 0"; it emptied it
        # before), so every calculator following it (% of Total) goes to 0 (_put_share); the keyboard into its box
        # with the 0 selected, so what is typed next replaces it (choice)
        self.total_var.set("0")
        e = self.total_entry
        e.focus_set()
        e.selection_range(0, "end")
        e.icursor("end")

    def _total_changed(self, follow: bool = True) -> None:
        text = self.total_var.get()
        usable = bool(text.strip())
        bad = usable and self.total() is None
        self.total_entry.config(fg=T.bad if bad else T.text)
        if usable is not self._clear_usable:
            set_enabled(self.clear_button, usable, T.func)
            self._clear_usable = usable
        if follow:
            for p in self.panes:
                p.follow_total()
            self.changed()

    def changed(self) -> None:
        # (Save Calculators on) something a save holds may have changed: saved SAVE_MS after the last change (saves.py:
        # only when what it holds did change)
        if self.saver is not None:
            self.saver.due()

    def _callback_error(self, exc, value, tb) -> None:
        # (pythonw has no console: an error is shown, never lost)
        import traceback
        from tkinter import messagebox
        text = "".join(traceback.format_exception(exc, value, tb)[-6:])
        messagebox.showerror("AlloCalc", f"Something went wrong:\n\n{text}", parent=self.root)

    # ---- calculators

    def add(self) -> CalcPane | None:
        # (+ Add Calculator: the keyboard to the calculators, as a key's click: code review, the Total kept it)
        self.take_keys()
        if len(self.panes) >= self.max_calcs():
            return None
        self.changed()
        p = CalcPane(self, self.area, len(self.panes) + 1)
        p.follow_total()  # (a Total there: its box 0, user's)
        self.panes.append(p)
        self._fit_pane(p)
        self._layout()
        self.activate(p)
        self._grow()
        return p

    def remove(self, pane: CalcPane) -> None:
        if len(self.panes) <= 1 or pane not in self.panes:
            return
        i = self.panes.index(pane)
        self.panes.remove(pane)
        pane.destroy()
        self.changed()
        if self.active is pane:
            self.active = None
            self.activate(self.panes[min(i, len(self.panes) - 1)])
        self._layout()

    def activate(self, pane: CalcPane) -> None:
        if self.active is pane:
            return
        if self.active is not None and self.active in self.panes:
            self.active.set_active(False)
        self.active = pane
        pane.set_active(True)
        self.changed()  # (the active one is saved too)

    def _layout(self) -> None:
        # One grid in `area`: the first row's calculators split the width evenly (uniform columns); a second
        # row's calculators sit in the same columns, as wide as the ones above (the rest of that row stays
        # empty); two rows: equal heights. The smallest a calculator gets = the most compact fit level's size (the
        # window's minimum size: user's, FULLY resizable; _refit picks the level for the size it has)
        n, most = len(self.panes), self.max_calcs()
        counts = rows_of(n, most, self.two_rows())
        cols, rows = counts[0], len(counts)
        s, area = self.px, self.area
        min_w, min_h = self.fits[-1][:2] if self.fits else (1, 1)
        for c in range(MAX_LIMIT):
            used = c < cols
            area.columnconfigure(c, weight=int(used), uniform="cols" if used else "", minsize=min_w if used else 0)
        for r in range(2):
            used = r < rows
            area.rowconfigure(r, weight=int(used), uniform="rows" if used else "", minsize=min_h if used else 0)
        for i, p in enumerate(self.panes):
            p.grid(row=i // cols, column=i % cols, sticky="nsew", padx=s(GAP), pady=s(GAP))
        for i, p in enumerate(self.panes, start=1):
            p.set_number(i)
            p.set_removable(n > 1)
        set_enabled(self.add_button, n < most, T.accent)
        self._show_count()
        left, top, right, bottom = monitor_work(self.root)
        top_w = self.top_widths[-1] if self.top_widths else self.top_width()
        # (the top bar's height as _measure found it: laying it out here redrew the shown window at every add)
        if not self.top_widths:
            self.top.update_idletasks()
            self.top_h = self.top.winfo_reqheight()
        top_h = self.top_h + s(2 * EDGE)
        self.root.minsize(min(max((min_w + s(2 * GAP)) * cols + s(2 * (EDGE - GAP)), top_w), right - left - s(20)),
                          min(top_h + (min_h + s(2 * GAP)) * rows + s(EDGE - GAP), bottom - top - s(40)))
        self.schedule_refit()  # (the calculators' size changed)

    def _grow(self) -> None:
        # A calculator added (or Max Calculators / Two Rows changed): the window widens (and gets taller for a
        # second row) up to what fits on the screen, so each pane keeps a usable size; it never shrinks by itself
        # (no layout first: it drew the window at its old size, then again at the new one, a third of an add's cost;
        # the size and place read here are the window's own, the minimum size never more than what it grows to)
        root = self.root
        if not root.winfo_ismapped():
            return
        counts = rows_of(len(self.panes), self.max_calcs(), self.two_rows())
        s = self.px
        want_w = max(s(PANE_W) * counts[0] + s(30), self.top_widths[0] if self.top_widths else self.top_width())
        want_h = s(TOP_H) + s(PANE_H) * len(counts)
        # (inside the work area of the monitor the window is on, never moved to another one)
        left, top, right, bottom = monitor_work(root)
        w, h = root.winfo_width(), root.winfo_height()
        nw, nh = max(w, min(want_w, right - left - s(20))), max(h, min(want_h, bottom - top - s(40)))
        if (nw, nh) == (w, h):
            return
        x = min(max(left, root.winfo_x()), max(left, right - nw))
        y = min(max(top, root.winfo_y()), max(top, bottom - nh - s(40)))
        root.geometry(f"{nw}x{nh}+{x}+{y}")

    # ---- keyboard

    def _on_key(self, event) -> None:
        if isinstance(event.widget, tk.Entry) or self.active is None:
            return  # (typing the Total or a percentage)
        if self.settings_window is not None and str(event.widget).startswith(str(self.settings_window.win)):
            return  # (keys in the Settings window are its own)
        if event.state & 0x4:
            # (keys with Ctrl type nothing; no shortcuts (user's) but Ctrl+C and Ctrl+V (user's, not in the README):
            # Copy and Paste on the active calculator, as its display's right-click menu; by the key, any layout)
            what = COPY_PASTE.get(event.char) or COPY_PASTE.get(getattr(event, "keycode", 0))
            if what is not None:
                getattr(self.active, what)()
            return
        key = KEYS.get(event.keysym)
        if key is None:
            ch = event.char
            if ch and ch in "0123456789":
                key = ch
            elif ch in ("*", "x", "X"):
                key = "×"
            elif ch == "/":
                key = "÷"
            elif ch == "-":
                key = "−"
            elif ch == "+":
                key = "+"
            elif ch == "=":
                key = "="
        if key is not None and key != "remove":
            self.active.press(key)

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    App().run()
