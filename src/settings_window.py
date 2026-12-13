# The Settings window (app.App: the gear in front of the Total) and its slider: loaded at the first opening, not
# at start (app.py is compiled at every start: -B)
import tkinter as tk

from . import __version__, settings
from . import app as A

THEME_LABELS = {"dark": "Dark", "light": "Light", "contrast": "High Contrast"}  # the Theme pulldown, in order


class Slider(tk.Canvas):
    # A slider like Windows 11's: a track, the part up to the value in the accent colour, a round thumb with an
    # accent dot (bigger under the mouse). The track runs from `start` (default lo) to hi, in steps of `step` from
    # start; values lo..hi (two rows: a 0..20 track, values 2..20, so 10 sits in the middle; one row: 0..10, values
    # 1..10, 5 in the middle). Click or drag anywhere
    # on it (the nearest step); with focus Left/Down and Right/Up a step, PageUp/PageDown about 5, Home/End to the
    # ends. command(value): a key's every change, a click or drag once, at its release (code review: a drag 8 → 4 → 8
    # applied 4 on the way and closed calculators 5-8 for good); preview(value) while the mouse moves it
    def __init__(self, master, app: "A.App", lo: int, hi: int, value: int, command, step: int = 1,
                 start: int | None = None, preview=None):
        s = app.px
        super().__init__(master, height=s(32), bg=A.T.pane, highlightthickness=0, bd=0, takefocus=1, cursor="hand2")
        self.app, self.command, self.preview = app, command, preview
        self.lo, self.hi, self.step, self.start, self.value = lo, hi, step, lo if start is None else start, lo
        self.value = self.applied = self._snap(value)  # (applied: the value command last got)
        self.pad, self.hot = s(12), False
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", lambda e: self.set(self.value_at(e.x), False))
        self.bind("<ButtonRelease-1>", lambda e: self._apply())
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        for key, steps in (("Left", -1), ("Down", -1), ("Right", 1), ("Up", 1), ("Prior", 5), ("Next", -5)):
            self.bind(f"<{key}>", lambda e, k=steps: self.set(self.value + self._delta(k)))
        self.bind("<Home>", lambda e: self.set(self.lo))
        self.bind("<End>", lambda e: self.set(self.hi))

    def _delta(self, k: int) -> int:
        # an arrow (k = ±1): one step; PageUp/PageDown (±5): about 5, in whole steps (4 with even steps)
        if abs(k) == 1:
            return k * self.step
        return (1 if k > 0 else -1) * max(self.step, 5 // self.step * self.step)

    def _snap(self, value: int) -> int:
        # into lo..hi, onto a step (between two: up)
        value = min(self.hi, max(self.lo, int(value)))
        return min(self.hi, max(self.lo, self.start + -(-(value - self.start) // self.step) * self.step))

    def set_range(self, lo: int, hi: int, step: int, start: int, value: int) -> None:
        # another range (Two Rows switched), the value shown without calling the command
        self.lo, self.hi, self.step, self.start = lo, hi, step, start
        self.value = self.applied = self._snap(value)
        self.draw()

    def x_of(self, value: int) -> float:
        # where a value sits on the track
        x0, x1 = self.pad, self.winfo_width() - self.pad
        return x0 + (x1 - x0) * (value - self.start) / max(1, self.hi - self.start)

    def _press(self, event) -> None:
        self.focus_set()
        self.set(self.value_at(event.x), False)

    def _hover(self, on: bool) -> None:
        self.hot = on
        self.draw()

    def value_at(self, x: int) -> int:
        # the step nearest to x (the track's ends: its ends)
        span = max(1, self.winfo_width() - 2 * self.pad)
        f = min(1.0, max(0.0, (x - self.pad) / span))
        return max(self.lo, self.start + int(f * (self.hi - self.start) / self.step + 0.5) * self.step)

    def set(self, value: int, final: bool = True) -> None:
        # the value shown; final: applied now (a key), else previewed until the mouse lets go (_apply)
        value = self._snap(value)
        if value != self.value:
            self.value = value
            self.draw()
            if not final and self.preview is not None:
                self.preview(value)
        if final:
            self._apply()

    def _apply(self) -> None:
        if self.value != self.applied:
            self.applied = self.value
            self.command(self.value)

    def draw(self) -> None:
        s, w, h = self.app.px, self.winfo_width(), self.winfo_height()
        self.delete("all")
        if w <= 2 * self.pad:
            return  # (not laid out yet)
        y, x0, x1 = h // 2, self.pad, w - self.pad
        x = self.x_of(self.value)
        self.create_line(x0, y, x1, y, fill=A.T.field_edge, width=s(4), capstyle="round")
        self.create_line(x0, y, x, y, fill=A.T.accent, width=s(4), capstyle="round")
        r, dot = s(10), s(7) if self.hot else s(5)
        self.create_oval(x - r, y - r, x + r, y + r, fill=A.T.key, outline=A.T.field_edge, width=max(1, s(1)))
        self.create_oval(x - dot, y - dot, x + dot, y + dot, fill=A.T.accent, outline="")


class SettingsWindow:
    # Settings (the gear in front of the Total): Add To Start Menu (the Start menu shortcut: shortcut.py), Max
    # Calculators (a slider: 1..10, with Two Rows even 2..20) with Two Rows under it, and Theme (Dark / Light /
    # High Contrast); each applied
    # at once. One at a time; Esc or Close closes it
    def __init__(self, app: "A.App", at: tuple[int, int] | None = None):
        from . import shortcut  # (loaded only now: COM)
        self.app, self.shortcut = app, shortcut
        s = app.px
        w = self.win = tk.Toplevel(app.root, bg=A.T.pane)
        if not app.shown:
            w.withdraw()  # (tests: never a window on screen)
        w.title("AlloCalc Settings")
        w.resizable(False, False)
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda e: self.close())
        w.minsize(s(300), 0)
        tk.Label(w, text=f"AlloCalc {__version__}", bg=A.T.pane, fg=A.T.text, font=app.fonts["head"]).pack(
            padx=s(24), pady=(s(16), s(12)))
        # Add To Start Menu: ticked = the setting (as DisplayDesktop shows it)
        self.menu_var = tk.BooleanVar(w, value=bool(settings.get("StartMenu")) if shortcut.can_manage() else False)
        self.menu_icon, self.menu_box = self._check_row("Add To Start Menu", self.toggle_menu, s(4))
        self._menu_usable()
        # Max Calculators: its name and number, a slider 1..MAX_LIMIT under them; Two Rows under that (greyed at 1)
        row = tk.Frame(w, bg=A.T.pane)
        row.pack(fill="x", padx=s(24), pady=(s(12), 0))
        tk.Label(row, text="Max Calculators", bg=A.T.pane, fg=A.T.text, font=app.fonts["top"]).pack(side="left")
        self.max_label = tk.Label(row, text=str(app.max_calcs()), bg=A.T.pane, fg=A.T.text, font=app.fonts["top"])
        self.max_label.pack(side="right")
        lo, hi, step, start = app.slider_range()
        self.max_slider = Slider(w, app, lo, hi, app.max_calcs(), self._set_max, step, start,
                                 preview=lambda n: self.max_label.config(text=str(n)))
        self.max_slider.pack(fill="x", padx=s(24) - self.max_slider.pad)  # (the track lined up with the text)
        self.rows_var = tk.BooleanVar(w, value=app.two_rows())
        self.rows_icon, self.rows_box = self._check_row("Two Rows", self.toggle_rows, (0, s(4)))
        self._rows_usable()
        # Theme: a flat pulldown (its menu: the themes, the one in use ticked)
        row = tk.Frame(w, bg=A.T.pane)
        row.pack(fill="x", padx=s(24), pady=(s(12), s(4)))
        tk.Label(row, text="Theme", bg=A.T.pane, fg=A.T.text, font=app.fonts["top"]).pack(side="left")
        self.theme_var = tk.StringVar(w, value=THEME_LABELS[A.T.name])
        bg, fg, hover, _, hover_fg = A.look("func")
        menu = self.theme_menu = tk.Menubutton(
            row, text=f"{self.theme_var.get()}  ▾", bg=bg, fg=fg, activebackground=hover,
            activeforeground=hover_fg, relief="flat", bd=0, highlightthickness=1 if A.T.key_edge else 0,
            highlightbackground=A.T.key_edge or bg, font=app.fonts["top"], padx=s(12), pady=s(4), takefocus=0,
            cursor="hand2")
        items = self.theme_items = tk.Menu(menu, tearoff=0, bg=A.T.pane, fg=A.T.text, activebackground=A.T.accent,
                        activeforeground=A.T.accent_text, selectcolor=A.T.text, font=app.fonts["top"])
        for label in THEME_LABELS.values():
            items.add_radiobutton(label=label, value=label, variable=self.theme_var,
                                  command=lambda lb=label: self._set_theme(lb))
        menu["menu"] = items
        menu.pack(side="right", padx=(s(16), 0))
        # the bottom row: Check For Updates left, Close right (as DisplayDesktop's Settings)
        bottom = tk.Frame(w, bg=A.T.pane)
        bottom.pack(side="bottom", fill="x", padx=s(20), pady=(s(14), s(16)))
        self.update_button = A.button(bottom, "Check For Updates", "func", lambda: app.open_update(w), app.fonts["top"])
        self.update_button.config(padx=s(14), pady=s(4))
        self.update_button.box.pack(side="left")
        close = A.button(bottom, "Close", "func", self.close, app.fonts["top"])
        close.config(padx=s(18), pady=s(4))
        close.box.pack(side="right")
        w.update_idletasks()
        if at is None:  # (over the main window's middle)
            r = app.root
            at = (r.winfo_rootx() + max(0, (r.winfo_width() - w.winfo_reqwidth()) // 2),
                  r.winfo_rooty() + max(0, (r.winfo_height() - w.winfo_reqheight()) // 3))
        w.geometry(f"+{at[0]}+{at[1]}")
        if app.shown:
            A.title_bar(w)
            w.focus_set()

    def _check_row(self, text: str, toggle, pady) -> tuple[tk.Label, tk.Label]:
        # a checkbox row: the box drawn with the icon font (Tk's own box doesn't grow with the DPI) and its text;
        # a click on either toggles
        s = self.app.px
        row = tk.Frame(self.win, bg=A.T.pane)
        row.pack(fill="x", padx=s(24), pady=pady)
        icon = tk.Label(row, bg=A.T.pane, font=self.app.icon_font, disabledforeground=A.T.off_text)
        icon.pack(side="left")
        box = tk.Label(row, text=text, bg=A.T.pane, fg=A.T.text, font=self.app.fonts["top"],
                       disabledforeground=A.T.off_text)
        box.pack(side="left", padx=(s(8), 0))
        for lb in (icon, box):
            lb.bind("<Button-1>", lambda e: toggle())
        return icon, box

    def _show_check(self, icon: tk.Label, box: tk.Label, checked: bool, usable: bool) -> None:
        icon.config(text=self.app.checkbox[1] if checked else self.app.checkbox[0],
                    fg=A.T.accent if checked else A.T.text)
        for lb in (icon, box):
            lb.config(state="normal" if usable else "disabled", cursor="hand2" if usable else "arrow")

    def _menu_usable(self) -> None:
        # the box as it is now; greyed in test mode, or while off with nothing that runs AlloCalc without a
        # console window (on, it stays clickable so it can be turned off)
        sc = self.shortcut
        on = sc.can_manage() and (self.menu_var.get() or sc.can_turn_on())
        self._show_check(self.menu_icon, self.menu_box, self.menu_var.get(), on)

    def _rows_usable(self) -> None:
        # Two Rows: usable from a max of 2 (greyed at 1, its choice kept)
        self._show_check(self.rows_icon, self.rows_box, self.rows_var.get(), self.max_slider.value >= 2)

    def toggle_rows(self) -> None:
        if self.rows_box.cget("state") == "disabled":
            return
        self.rows_var.set(not self.rows_var.get())
        app = self.app
        app.set_two_rows(self.rows_var.get())
        self.max_slider.set_range(*app.slider_range(), app.max_calcs())  # (even steps to 20, or 1..10)
        self.max_label.config(text=str(app.max_calcs()))
        self._rows_usable()

    def _set_max(self, n: int) -> None:
        # the slider moved: the number shown, the max applied at once
        self.max_label.config(text=str(n))
        self.app.set_max(n)
        self._rows_usable()

    def toggle_menu(self) -> None:
        # a click on the box or its text: the shortcut added or deleted; the box then shows whether it is there
        if self.menu_box.cget("state") == "disabled":
            return
        self.menu_var.set(self.shortcut.set_enabled(not self.menu_var.get()))
        self._menu_usable()

    def _set_theme(self, label: str) -> None:
        name = next(k for k, v in THEME_LABELS.items() if v == label)
        # (after this menu callback returns: the switch rebuilds this window too)
        self.app.root.after_idle(lambda: self.app.set_theme(name))

    def position(self) -> tuple[int, int]:
        return self.win.winfo_x(), self.win.winfo_y()

    def close(self) -> None:
        if self.app.update_window is not None:
            self.app.update_window.close()  # (owned by this window: goes with it)
        if self.app.settings_window is self:
            self.app.settings_window = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass
