# A calculator's history (app.CalcPane: its icon at the display's top right): loaded at the first opening, not at
# start (app.py is compiled at every start: -B)
import tkinter as tk

from . import app as A
from .engine import group

HISTORY_SIZES = (18, 16, 14, 12, 11, 10)  # an entry's result: the largest font that fits


class HistoryPanel(tk.Frame):
    # A calculator's history over its percentage row and keypad (Windows' Calculator in a narrow window: its
    # history flyout); the display stays visible. Newest first, each entry its sum (dim, small) over its result;
    # under the mouse lit (high contrast: inverted). Click: the entry back in the calculator, the panel closed;
    # right-click: Delete; the bin at the bottom right (only with entries): Clear all; empty: "There's no history
    # yet". Scrolls with the mouse wheel. It never changes the pane's size (no geometry propagation)
    def __init__(self, pane: "A.CalcPane"):
        app = self.app = pane.app
        s = app.px
        super().__init__(pane, bg=A.T.pane, highlightthickness=1, highlightbackground=A.T.field_edge,
                         highlightcolor=A.T.field_edge)
        self.pane = pane
        self.pack_propagate(False)
        self.grid(row=4, rowspan=len(A.KEYPAD) + 1, column=0, columnspan=4, sticky="nsew", padx=s(1), pady=s(1))
        self.lift()
        self.bottom = tk.Frame(self, bg=A.T.pane)
        self.bottom.pack(side="bottom", fill="x")
        font, glyph = app.bin
        self.clear_button = A.button(self.bottom, glyph, "icon", pane.clear_history, font)
        self.clear_button.config(padx=s(8), pady=s(4))
        self.canvas = tk.Canvas(self, bg=A.T.pane, highlightthickness=0, bd=0, yscrollincrement=s(20))
        self.canvas.pack(side="top", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=A.T.pane)
        self.window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self._fit(e.width))
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        for w in (self, self.canvas, self.inner):
            w.bind("<MouseWheel>", self._wheel)
        self.entries: list[tuple[tk.Frame, tk.Label, tk.Label]] = []
        self.entry_menu: tk.Menu | None = None  # (right-click: Delete; made once)
        self.fill()

    def fill(self) -> None:
        # the entries as the engine has them now
        app, s = self.app, self.app.px
        for w in self.inner.winfo_children():
            w.destroy()
        self.entries = []
        history = self.pane.engine.history
        if not history:
            empty = tk.Label(self.inner, text="There's no history yet", bg=A.T.pane, fg=A.T.text, font=app.fonts["top"],
                             anchor="w")
            empty.pack(fill="x", padx=s(12), pady=s(12))
            empty.bind("<MouseWheel>", self._wheel)
            self.clear_button.box.pack_forget()
        else:
            for i, (expr, raw, _) in enumerate(history):
                row = tk.Frame(self.inner, bg=A.T.pane, cursor="hand2")
                # (with the thousands separator in use: A.shown)
                sum_ = tk.Label(row, text=A.shown(expr), bg=A.T.pane, fg=A.T.dim, font=app.fonts["expr"], anchor="e",
                                justify="right", cursor="hand2")
                result = tk.Label(row, text=A.shown(group(raw)), bg=A.T.pane, fg=A.T.text,
                                  font=app.number_font(HISTORY_SIZES[0]), anchor="e", cursor="hand2")
                sum_.pack(fill="x", padx=s(10), pady=(s(6), 0))
                result.pack(fill="x", padx=s(10), pady=(0, s(6)))
                for w in (row, sum_, result):
                    w.bind("<Enter>", lambda e, r=row: self.light(r, True))
                    w.bind("<Leave>", lambda e, r=row: self.light(r, False))
                    w.bind("<Button-1>", lambda e, n=i: self.pane.recall(n))
                    w.bind("<Button-3>", lambda e, n=i: self.menu(e, n))
                    w.bind("<MouseWheel>", self._wheel)
                row.pack(fill="x")
                self.entries.append((row, sum_, result))
            self.clear_button.box.pack(side="right", padx=s(6), pady=s(6))
        self.canvas.yview_moveto(0)
        self._fit(self.canvas.winfo_width())

    def light(self, row: tk.Frame, on: bool) -> None:
        # an entry under the mouse (func_hover; high contrast: cyan, black text) or as it was
        for r, sum_, result in self.entries:
            if r is row:
                bg = A.T.func_hover if on else A.T.pane
                r.config(bg=bg)
                sum_.config(bg=bg, fg=(A.T.hover_text or A.T.dim) if on else A.T.dim)
                result.config(bg=bg, fg=(A.T.hover_text or A.T.text) if on else A.T.text)

    def menu(self, event, i: int) -> None:
        # right-click on an entry: Delete
        if self.entry_menu is None:
            self.entry_menu = tk.Menu(self, tearoff=0, bg=A.T.pane, fg=A.T.text, activebackground=A.T.accent,
                                      activeforeground=A.T.accent_text, font=self.app.fonts["top"])
            self.entry_menu.add_command(label="Delete")
        self.entry_menu.entryconfigure(0, command=lambda: self.delete(i))
        self.entry_menu.tk_popup(event.x_root, event.y_root)

    def delete(self, i: int) -> None:
        self.pane.engine.forget(i)
        self.app.changed()
        self.fill()

    def _fit(self, width: int) -> None:
        # the entries as wide as the panel: long sums wrap, each result in the largest font that fits
        if width <= 1:
            return
        s = self.app.px
        self.canvas.itemconfigure(self.window, width=width)
        for _, sum_, result in self.entries:
            sum_.config(wraplength=max(1, width - s(20)))
            f = self.app.fit_font(result.cget("text"), width - s(20) - 4, HISTORY_SIZES)
            if result.cget("font") != str(f):
                result.config(font=f)

    def _wheel(self, event) -> None:
        # (only when the entries are taller than the panel)
        if self.inner.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")
