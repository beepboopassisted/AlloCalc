# The Settings window (app.App: the gear in front of the Total) and its slider: loaded at the first opening, not
# at start (app.py is compiled at every start: -B)
import os
import tkinter as tk

from . import __version__, saves, settings
from . import app as A

THEME_LABELS = {"dark": "Dark", "light": "Light", "contrast": "High Contrast"}  # the Theme pulldown, in order
SEPARATOR_LABELS = {"comma": "Comma", "space": "Space", "none": "None"}  # the Thousands Separator pulldown
ADVANCED_EDGE = "#a01818"  # the Advanced box's 1 px border: deep red rgb(160, 24, 24), as DisplayDesktop's, AmbiMouse's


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


def short_path(p: str, most: int = 46) -> str:
    # a long path shortened in the middle ("C:\Users\...\Documents\AlloCalc")
    if len(p) <= most:
        return p
    head = most // 3
    return p[:head] + "…" + p[-(most - head - 1):]


class SettingsWindow:
    # Settings (the gear in front of the Total): Add To Start Menu (the Start menu shortcut: shortcut.py), Max
    # Calculators (a slider: 1..10, with Two Rows even 2..20) with Two Rows under it, Theme (Dark / Light /
    # High Contrast), Thousands Separator (Comma / Space / None), and last, a line above it, Show Advanced: its
    # Advanced box holds Save Calculators with its options under it, indented, while it is on (Save History, Save
    # Directory, Encrypt Save File: saves.py); each applied at once. One at a time; Esc or Close closes it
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
        # Theme and Thousands Separator (user's: comma, space or none): flat pulldowns (their menus: the choices, the
        # one in use ticked)
        self.theme_var, self.theme_menu, self.theme_items = self._pulldown(
            "Theme", THEME_LABELS, A.T.name, self._set_theme, (s(12), s(4)))
        self.sep_var, self.sep_menu, self.sep_items = self._pulldown(
            "Thousands Separator", SEPARATOR_LABELS, settings.get("Separator"), self._set_separator, (s(8), s(4)))
        # Show Advanced (as DisplayDesktop's and AmbiMouse's Settings: a line above it; off by default) shows the
        # Advanced box (a 1 px deep red border, ADVANCED_EDGE): Save Calculators (user's) with its options under it,
        # indented, shown only while it is on (all off by default)
        tk.Frame(w, bg=A.T.field_edge, height=max(1, s(1))).pack(fill="x", padx=s(24), pady=(s(14), s(6)))
        self.adv_var = tk.BooleanVar(w, value=settings.get("ShowAdvanced"))
        self.adv_icon, self.adv_box = self._check_row("Show Advanced", self.toggle_advanced, 0)
        self.adv_row = self.adv_icon.master
        box = self.advanced = tk.Frame(w, bg=A.T.pane, highlightthickness=max(1, s(1)),
                                       highlightbackground=ADVANCED_EDGE, highlightcolor=ADVANCED_EDGE)
        inner = s(10)  # (the rows inside the box: from its edges)
        self.save_var = tk.BooleanVar(w, value=settings.get("SaveCalcs"))
        self.save_icon, self.save_box = self._check_row("Save Calculators", self.toggle_save, s(8), box, inner, inner)
        self.save_row = self.save_icon.master
        opts = self.save_opts = tk.Frame(box, bg=A.T.pane)
        indent = inner + s(30)  # (under Save Calculators' text: past its box)
        self.hist_var = tk.BooleanVar(w, value=settings.get("SaveHistory"))
        self.hist_icon, self.hist_box = self._check_row("Save History", self.toggle_hist, 0, opts, indent, inner)
        row = self.dir_row = tk.Frame(opts, bg=A.T.pane)
        row.pack(fill="x", padx=(indent, inner), pady=(s(8), 0))
        tk.Label(row, text="Save Directory", bg=A.T.pane, fg=A.T.text, font=app.fonts["top"]).pack(side="left")
        self.dir_default = A.button(row, "Default", "func", self.default_dir, app.fonts["small"])
        self.dir_default.config(padx=s(10), pady=s(2))
        self.dir_default.box.pack(side="right")
        self.dir_browse = A.button(row, "Browse...", "func", self.browse_dir, app.fonts["small"])
        self.dir_browse.config(padx=s(10), pady=s(2))
        self.dir_browse.box.pack(side="right", padx=(s(16), s(6)))
        self.dir_label = tk.Label(opts, text="", bg=A.T.pane, fg=A.T.dim, font=app.fonts["small"], anchor="w")
        self.dir_label.pack(fill="x", padx=(indent, inner), pady=(s(2), 0))
        self.crypt_var = tk.BooleanVar(w, value=saves.read_key() is not None)
        self.crypt_icon, self.crypt_box = self._check_row("Encrypt Save File", self.toggle_crypt, (s(8), 0), opts,
                                                          indent, inner)
        self._show_advanced()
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

    def _check_row(self, text: str, toggle, pady, master=None, indent: int | None = None,
                   right: int | None = None) -> tuple[tk.Label, tk.Label]:
        # a checkbox row: the box drawn with the icon font (Tk's own box doesn't grow with the DPI) and its text;
        # a click on either toggles. master: the window (an option's: its frame), indent / right: from its edges
        s = self.app.px
        row = tk.Frame(master or self.win, bg=A.T.pane)
        row.pack(fill="x", padx=(s(24) if indent is None else indent, s(24) if right is None else right), pady=pady)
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

    def toggle_advanced(self) -> None:
        self.adv_var.set(not self.adv_var.get())
        settings.set("ShowAdvanced", self.adv_var.get())
        self._show_advanced()

    def _show_advanced(self) -> None:
        # Show Advanced ticked or not; the Advanced box under it only while on (the window grows, its top kept)
        on = self.adv_var.get()
        self._show_check(self.adv_icon, self.adv_box, on, True)
        if on:
            self.advanced.pack(fill="x", padx=self.app.px(20), pady=(self.app.px(6), 0), after=self.adv_row)
        else:
            self.advanced.pack_forget()
        self._show_save()

    def _show_save(self) -> None:
        # Save Calculators ticked or not; its options shown under it only while it is on, as they are
        on = self.save_var.get()
        self._show_check(self.save_icon, self.save_box, on, True)
        if not on:
            self.save_opts.pack_forget()
            return
        self.save_opts.pack(fill="x", pady=(0, self.app.px(8)), after=self.save_row)
        self._show_check(self.hist_icon, self.hist_box, self.hist_var.get(), True)
        self._show_check(self.crypt_icon, self.crypt_box, self.crypt_var.get(), True)
        self.dir_label.config(text=short_path(saves.folder()))
        A.set_enabled(self.dir_default, bool(settings.get("SaveDir")), A.T.func)

    def toggle_save(self) -> None:
        # on: saved now (a save already there: loaded or replaced, asked); off: the save deleted (asked)
        if not self.save_var.get():
            saves.turn_on(self.app, self.win)
            self.save_var.set(True)
        elif saves.turn_off(self.app, self.win):
            self.save_var.set(False)
        self._show_save()

    def toggle_hist(self) -> None:
        # Save History (user's): the calculations, histories and Total saved too, or no longer
        self.hist_var.set(not self.hist_var.get())
        saves.set_history(self.app, self.hist_var.get())
        self._show_save()

    def browse_dir(self) -> None:
        # the save directory picked (Windows' folder picker): the save moves there (saves.move_to)
        from tkinter import filedialog
        got = filedialog.askdirectory(parent=self.win, initialdir=saves.folder(), mustexist=True,
                                      title="Save Directory")
        if got:
            saves.move_to(self.app, self.win, os.path.normpath(got))
            self._show_save()

    def default_dir(self) -> None:
        if settings.get("SaveDir"):
            saves.move_to(self.app, self.win, "")
            self._show_save()

    def toggle_crypt(self) -> None:
        # on: a passcode asked (twice), the save encrypted with its key (dep's way); off: the save unencrypted, the key
        # file deleted
        if self.crypt_var.get():
            if saves.decrypt(self.app, self.win):
                self.crypt_var.set(False)
        else:
            passcode = ask_passcode(self)
            if passcode is not None:
                self.win.config(cursor="watch")  # (the key: scrypt, about half a second)
                self.win.update_idletasks()
                try:
                    if saves.encrypt(self.app, self.win, passcode):
                        self.crypt_var.set(True)
                finally:
                    self.win.config(cursor="")
        self._show_save()

    def _pulldown(self, text: str, labels: dict, current: str, command, pady) -> tuple:
        # a row: its name left, a flat pulldown right ("<choice>  ▾"; its menu: radio items, the one in use ticked);
        # command(name) at a pick. Returns (its variable, the pulldown, its menu)
        app, s, w = self.app, self.app.px, self.win
        row = tk.Frame(w, bg=A.T.pane)
        row.pack(fill="x", padx=s(24), pady=pady)
        tk.Label(row, text=text, bg=A.T.pane, fg=A.T.text, font=app.fonts["top"]).pack(side="left")
        var = tk.StringVar(w, value=labels[current])
        bg, fg, hover, _, hover_fg = A.look("func")
        menu = tk.Menubutton(
            row, text=f"{var.get()}  ▾", bg=bg, fg=fg, activebackground=hover,
            activeforeground=hover_fg, relief="flat", bd=0, highlightthickness=1 if A.T.key_edge else 0,
            highlightbackground=A.T.key_edge or bg, font=app.fonts["top"], padx=s(12), pady=s(4), takefocus=0,
            cursor="hand2")
        items = tk.Menu(menu, tearoff=0, bg=A.T.pane, fg=A.T.text, activebackground=A.T.accent,
                        activeforeground=A.T.accent_text, selectcolor=A.T.text, font=app.fonts["top"])
        for name, label in labels.items():
            items.add_radiobutton(label=label, value=label, variable=var, command=lambda n=name: command(n))
        menu["menu"] = items
        menu.pack(side="right", padx=(s(16), 0))
        return var, menu, items

    def _set_theme(self, name: str) -> None:
        # (after this menu callback returns: the switch rebuilds this window too)
        self.app.root.after_idle(lambda: self.app.set_theme(name))

    def _set_separator(self, name: str) -> None:
        self.app.set_separator(name)
        self.sep_menu.config(text=f"{SEPARATOR_LABELS[name]}  ▾")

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


class PasscodeDialog:
    # Encrypt Save File's passcode: typed twice (hidden), any length (no minimum: only blank isn't one); why not shown
    # as it is typed, OK greyed until it can be used; Esc, Cancel or closing it: none (`passcode` None)
    TEXT = "Another PC opens the save with the same passcode. Without it the save can't be opened."

    def __init__(self, owner: SettingsWindow):
        app = self.app = owner.app
        s = app.px
        w = self.win = tk.Toplevel(owner.win, bg=A.T.pane)
        if not app.shown:
            w.withdraw()  # (tests: never a window on screen)
        w.title("Encrypt Save File")
        w.resizable(False, False)
        w.transient(owner.win)
        w.protocol("WM_DELETE_WINDOW", self.cancel)
        w.bind("<Escape>", lambda e: self.cancel())
        w.bind("<Return>", lambda e: self.ok())
        self.passcode = None
        tk.Label(w, text=self.TEXT, bg=A.T.pane, fg=A.T.text, font=app.fonts["top"], justify="left",
                 wraplength=s(340)).pack(fill="x", padx=s(24), pady=(s(16), s(10)))
        self.vars, self.boxes = [], []
        for label in ("Passcode", "Again"):
            row = tk.Frame(w, bg=A.T.pane)
            row.pack(fill="x", padx=s(24), pady=(0, s(6)))
            tk.Label(row, text=label, bg=A.T.pane, fg=A.T.text, font=app.fonts["top"], width=9, anchor="w").pack(
                side="left")
            var = tk.StringVar(w)
            var.trace_add("write", lambda *a: self.check())
            box = A.field(row, textvariable=var, show="•", font=app.fonts["box"])
            box.config(justify="left")  # (the theme's boxes are right-aligned: numbers)
            box.pack(side="left", fill="x", expand=True, ipady=s(1))
            self.vars.append(var)
            self.boxes.append(box)
        self.status = tk.Label(w, text="", bg=A.T.pane, fg=A.T.dim, font=app.fonts["small"], anchor="w")
        self.status.pack(fill="x", padx=s(24))
        bottom = tk.Frame(w, bg=A.T.pane)
        bottom.pack(fill="x", padx=s(20), pady=(s(12), s(16)))
        cancel = A.button(bottom, "Cancel", "func", self.cancel, app.fonts["top"])
        cancel.config(padx=s(18), pady=s(4))
        cancel.box.pack(side="right")
        self.ok_button = A.button(bottom, "OK", "func", self.ok, app.fonts["top"])
        self.ok_button.config(padx=s(24), pady=s(4))
        self.ok_button.box.pack(side="right", padx=(0, s(8)))
        self.check()
        w.update_idletasks()
        ow = owner.win
        w.geometry(f"+{ow.winfo_rootx() + max(0, (ow.winfo_width() - w.winfo_reqwidth()) // 2)}"
                   f"+{ow.winfo_rooty() + max(0, (ow.winfo_height() - w.winfo_reqheight()) // 3)}")
        if app.shown:
            A.title_bar(w)

    def problem(self) -> str:
        # why what is typed can't be used ("": it can)
        first, again = (v.get() for v in self.vars)
        if not first:
            return ""
        if again != first:
            return "Type it again below." if not again else "The two don't match."
        return ""

    def check(self) -> bool:
        why = self.problem()
        self.status.config(text=why)
        ok = not why and bool(self.vars[0].get())
        A.set_enabled(self.ok_button, ok, A.T.func)
        return ok

    def ok(self) -> None:
        if self.check():
            self.passcode = self.vars[0].get()
            self.win.destroy()

    def cancel(self) -> None:
        self.win.destroy()


def ask_passcode(owner: SettingsWindow) -> str | None:
    # the passcode for Encrypt Save File, or None (cancelled); modal over Settings
    d = PasscodeDialog(owner)
    if owner.app.shown:
        d.win.grab_set()
        d.boxes[0].focus_set()
        owner.win.wait_window(d.win)
    return d.passcode
