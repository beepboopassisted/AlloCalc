# The Check For Updates dialog (Settings' Check For Updates button), as DisplayDesktop's: asks GitHub for the latest
# release (update.fetch, on a thread of its own so the window never freezes; Tk is only ever called from its own
# thread: the worker sets an Event, the window looks every POLL_MS) and says what it found:
# - a newer release: the button is enabled;
# - the same version: "You are on the latest: <version>", the button greyed;
# - this version newer than the latest release: it can't be a real one (corrupt): the button enabled to replace it;
# - no answer (offline, GitHub unreachable, no release yet): why, the button greyed.
# The button is "Update Now" (selfupdate: download, check, unpack, swap the files after the app quits, start it
# again) where this copy can update itself, else "Download Latest" (the release zip opened in the browser). Update
# Now failing makes it "Download Now" (the same zip: the user reinstalls from it), in that dialog only.
# Close (Esc, Enter) closes it. One at a time (App.open_update). Loaded only by that click (with update.py).
from __future__ import annotations

import os
import threading
import tkinter as tk

from . import update

REPO_PAGE = f"https://github.com/{update.REPO}"
POLL_MS = 100
INFO, WARNING = "", ""  # Segoe Fluent Icons / MDL2 Assets ("ℹ" / "⚠" without them)
TEXTS = {  # (DisplayDesktop's words)
    "title": "Check For Updates",
    "checking": "Checking GitHub for the latest version...",
    "newer": "A newer version is available: {0}\n\nYou have {1}.",
    "same": "You are on the latest: {0}",
    "older": "Your version ({0}) is newer than the latest version ({1}).  Your version is corrupt.  "
             "Download the latest and replace this one.",
    "failed": "Couldn't check for updates: {0}",
    "download": "Download Latest",
    "now": "Update Now",
    "downloading": "Downloading and checking {0}...",
    "restarting": "Restarting to finish the update to {0}...",
    # (user's: Update Now failing here makes the button Download Now, this time only)
    "updateFailed": "Update failed. Something is wrong. Download Now gets a new zip: reinstall AlloCalc from it.",
    "downloadNow": "Download Now",
    # (AlloCalc's own: DisplayDesktop runs once; code review: the files were swapped under a second window)
    "others": "Another AlloCalc window is open. Close it, then click Update Now again.",
}


class Job:
    # Update Now's download (selfupdate.prepare on a thread): one per app (App.update_job) until it ends, whichever
    # dialog shows it: closed during the download, a reopened dialog's Update Now follows it (code review: the thread
    # went on unwatched and a second prepare worked on the same update folder at once); `owner` = the dialog shown it
    # (closed: when it ends, its update folder is removed: nobody to restart)
    # `lines`: its log so far (selfupdate.prepare's `log`; appended on its thread, shown by _follow)
    __slots__ = ("latest", "work", "result", "owner", "lines")

    def __init__(self, latest):
        self.latest, self.work, self.result, self.owner, self.lines = latest, threading.Event(), None, None, []


def _follow(app, job: Job) -> None:
    # (the app's thread, every POLL_MS) its new log lines to the dialog showing it; the download ended: to that
    # dialog, or (closed) its update folder removed
    w = job.owner
    if w is not None and w.alive():
        w._add_job_lines(job)
    try:
        if not job.work.is_set():
            app.root.after(POLL_MS, _follow, app, job)
            return
    except tk.TclError:
        return  # (the app is gone)
    app.update_job = None
    if w is not None and w.alive():
        w._add_job_lines(job)
        w._prepared = job.result
        w._on_prepared()
    elif not isinstance(job.result, BaseException):
        import shutil
        shutil.rmtree(job.result, ignore_errors=True)


def stamp(text: str) -> str:
    # a log line the dialog adds itself (as selfupdate._Log writes them)
    import time
    return f"{time.strftime('%H:%M:%S')}  {text}"


def why(exc: BaseException):
    # a failure in words: an OSError's text, never "[Errno n]" / "[WinError n]"
    return getattr(exc, "strerror", None) or getattr(exc, "reason", None) or exc


def outcome(current: str, result) -> tuple[str, bool, bool]:
    # What the dialog says for a check's result (an update.Latest, or the exception it raised): (text, the button
    # enabled, a warning)
    if isinstance(result, BaseException):
        return TEXTS["failed"].format(why(result)), False, True
    try:
        how = update.compare(current, result.version)
    except ValueError as exc:
        return TEXTS["failed"].format(exc), False, True
    if how == update.NEWER:
        return TEXTS["newer"].format(result.version, current), True, False
    if how == update.SAME:
        return TEXTS["same"].format(current), False, False
    return TEXTS["older"].format(current, result.version), True, True


class UpdateWindow:
    def __init__(self, app, owner, fetch=None, can_update: bool | None = None):
        # Opens over `owner` (the Settings window) and starts the check (`fetch`: update.fetch; tests give their
        # own). `can_update`: Update Now (True) or Download Latest (False); None: selfupdate.mode decides, on the
        # check's thread
        from . import __version__
        from . import app as A
        self.app, self._A = app, A
        self._version = __version__
        self._fetch = fetch or update.fetch
        # how this copy updates itself (selfupdate.FILES / GIT / ELEVATE; None: Download Latest); "?" until the
        # check's thread has found out
        self._how = "?" if can_update is None else ("files" if can_update else None)
        self.can_update = bool(can_update)
        self._result = None  # the check's result (an update.Latest, or the exception), once done
        self._latest = None  # the release the button gets (an update.Latest), once found
        self._prepared = None  # Update Now: the update folder, or the exception (its Job's result: _follow)
        self._checked_work = threading.Event()  # (set by the check's thread)
        self.checked, self.prepared = threading.Event(), threading.Event()  # (shown: tests wait on them)
        T, s = A.T, app.px
        w = self.win = tk.Toplevel(owner, bg=T.pane)
        if not app.shown:
            w.withdraw()  # (tests: never a window on screen)
        w.title(TEXTS["title"])
        w.resizable(False, False)
        w.transient(owner)
        w.protocol("WM_DELETE_WINDOW", self.close)
        for key in ("<Escape>", "<Return>", "<KP_Enter>"):
            w.bind(key, lambda e: self.close())
        # the version, a link to the project page (as Settings' title in DisplayDesktop)
        self.link = tk.Label(w, text=f"AlloCalc {__version__}", bg=T.pane, fg=T.accent, font=app.fonts["link"],
                             cursor="hand2")
        self.link.bind("<Button-1>", lambda e: self.open_page())
        self.link.pack(padx=s(24), pady=(s(16), s(12)))
        row = tk.Frame(w, bg=T.pane)
        row.pack(fill="x", padx=s(20))
        self.icon = tk.Label(row, bg=T.pane, font=app.status_icon[0])
        self.icon.pack(side="left", anchor="n", padx=(0, s(14)))
        self.text = tk.Label(row, text="", bg=T.pane, fg=T.text, font=app.fonts["top"], justify="left", anchor="nw",
                             wraplength=s(300))
        self.text.pack(side="left", fill="both", expand=True)
        # (room for the longest thing it can say: the size never changes as the answers come)
        long_why = "the network can't be reached right now (no answer)"
        tall, wide = 1, 1
        for t in (TEXTS["checking"], TEXTS["newer"].format("99.99.99", self._version),
                  TEXTS["same"].format(self._version), TEXTS["older"].format(self._version, "99.99.99"),
                  TEXTS["failed"].format(long_why), TEXTS["downloading"].format("99.99.99"),
                  TEXTS["restarting"].format("99.99.99"), TEXTS["updateFailed"], TEXTS["others"]):
            self.text.config(text=t)
            self.text.update_idletasks()
            tall = max(tall, round(self.text.winfo_reqheight() / max(1, app.fonts["top"].metrics("linespace"))))
            wide = max(wide, self.text.winfo_reqwidth())
        self.text.config(height=tall, width=-(-wide // max(1, app.fonts["top"].measure("0"))))  # (in "0"s)
        self._say(TEXTS["checking"], False)
        bottom = tk.Frame(w, bg=T.pane)
        bottom.pack(side="bottom", fill="x", padx=s(20), pady=(s(16), s(16)))
        close = A.button(bottom, "Close", "func", self.close, app.fonts["top"])
        close.config(padx=s(18), pady=s(4))
        close.box.pack(side="right")
        self.button = A.button(bottom, TEXTS["now"], "func", self.press, app.fonts["top"])
        self.button.config(padx=s(14), pady=s(4))
        self.button.box.pack(side="right", padx=(0, s(8)))
        A.set_enabled(self.button, False, T.func)
        # Update Now's log (user's: a scrollable log of exactly what the update does, so a failed one can be
        # debugged): under the text once Update Now starts (_show_log), read-only, the newest line in view
        self.log_frame = tk.Frame(w, bg=T.pane)
        from tkinter import font as tkfont
        self._log_font = tkfont.Font(w, family=app.family, size=9)
        self.log = tk.Text(self.log_frame, height=14, width=1, wrap="word", font=self._log_font, bg=T.field,
                           fg=T.text, relief="flat", bd=0, highlightthickness=1, highlightbackground=T.field_edge,
                           highlightcolor=T.field_edge, padx=s(6), pady=s(4), state="disabled", takefocus=0,
                           cursor="arrow")
        bar = tk.Scrollbar(self.log_frame, command=self.log.yview)
        self.log.config(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self._logged = 0  # (the lines of its download shown so far)
        w.update_idletasks()
        o = owner
        w.geometry(f"+{o.winfo_rootx() + max(0, (o.winfo_width() - w.winfo_reqwidth()) // 2)}"
                   f"+{o.winfo_rooty() + max(0, (o.winfo_height() - w.winfo_reqheight()) // 3)}")
        if app.shown:
            A.title_bar(w)
            w.focus_set()
        threading.Thread(target=self._check, daemon=True, name="update-check").start()
        self._poll(self._checked_work, self._show_result)

    # ---- the check

    def _check(self) -> None:
        # On its own thread: the request (and how this copy can update itself); the window shows it (_poll)
        try:
            self._result = self._fetch()
        except Exception as exc:  # noqa: BLE001 - every failure is shown, never raised
            self._result = exc
        if self._how == "?":
            try:
                from . import selfupdate
                self._how = selfupdate.mode()[0]
            except Exception:  # noqa: BLE001 - can't tell: the manual download
                self._how = None
        self._checked_work.set()

    def _poll(self, done: threading.Event, then) -> None:
        if not self.alive():
            return
        if done.is_set():
            then()
        else:
            # (on the app's root, not this window: closed while checking, its pending call's command went with it
            # and Tk showed "invalid command name" in an Application Error box: code review)
            self.app.root.after(POLL_MS, self._poll, done, then)

    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def _show_log(self) -> None:
        if not self.log_frame.winfo_manager():
            self.log_frame.pack(side="top", fill="x", padx=self.app.px(20), pady=(self.app.px(14), 0))

    def _add_log(self, lines) -> None:
        # lines at the end of the log, the newest in view
        if not lines:
            return
        self._show_log()
        self.log.config(state="normal")
        self.log.insert("end", "".join(line + "\n" for line in lines))
        self.log.config(state="disabled")
        self.log.see("end")

    def _add_job_lines(self, job) -> None:
        # the download's log lines not shown yet (its thread appends them)
        new = job.lines[self._logged:]
        self._logged += len(new)
        self._add_log(new)

    def _log_line(self, line: str) -> None:
        self._add_log([line])

    def log_text(self) -> str:
        return self.log.get("1.0", "end-1c")

    def _say(self, text: str, warn: bool) -> None:
        T = self._A.T
        font, glyphs = self.app.status_icon
        self.icon.config(text=glyphs[1] if warn else glyphs[0], fg=T.bad if warn else T.accent)
        self.text.config(text=text)

    def _show_result(self) -> None:
        text, can, warn = outcome(self._version, self._result)
        self._latest = self._result if can else None
        self.can_update = self._how not in (None, "?")
        self.button.config(text=TEXTS["now"] if self.can_update else TEXTS["download"])
        self._say(text, warn)
        self._A.set_enabled(self.button, can, self._A.T.func)
        self.checked.set()

    # ---- the button

    def press(self) -> None:
        # Update Now, or Download Latest (nothing without a release found)
        if self._latest is None:
            return
        if self.can_update:
            self.update_now()
        else:
            self.download()

    def download(self) -> None:
        # Download Latest: the newest release's zip, opened in the browser (it downloads it); a github.com link only
        url = self._latest.url if self._latest is not None else ""
        if url.startswith("https://github.com/"):
            os.startfile(url)

    def open_page(self) -> None:
        os.startfile(REPO_PAGE)

    def update_now(self, prepare=None) -> None:
        # Update Now: download, check and unpack on a thread (selfupdate.prepare), then restart (_on_prepared); not
        # while another copy of this folder's AlloCalc runs (its files would change under it: app.other_copies)
        if self._A.other_copies():
            self._say(TEXTS["others"], True)
            return
        job = self.app.update_job
        new = job is None  # (else the one still running, started by a dialog closed since: this one follows it)
        if new:
            job = self.app.update_job = Job(self._latest)
        job.owner = self
        self._latest = job.latest
        self._A.set_enabled(self.button, False, self._A.T.func)
        self._say(TEXTS["downloading"].format(job.latest.version), False)
        self.prepared.clear()
        self._logged = 0  # (its whole log, also when following one started by a dialog closed since)
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")
        self._show_log()
        if new:
            how = self._how

            def work():
                try:
                    from . import selfupdate
                    job.result = (prepare or selfupdate.prepare)(job.latest, how=how, log=job.lines.append)
                except Exception as exc:  # noqa: BLE001 - shown; nothing was changed
                    job.result = exc
                    job.lines.append(stamp(f"FAILED: {why(exc)}"))
                job.work.set()
            threading.Thread(target=work, daemon=True, name="update-download").start()
            _follow(self.app, job)

    def _failed(self) -> None:
        # (user's) Update Now failed: the button becomes Download Now (the release zip, opened in the browser: the
        # user reinstalls from it), in this dialog only: the next Check For Updates offers Update Now again
        self.can_update = False
        self.button.config(text=TEXTS["downloadNow"])
        self._say(TEXTS["updateFailed"], True)
        self._A.set_enabled(self.button, True, self._A.T.func)

    def _on_prepared(self, start=None) -> None:
        done = self._prepared
        if isinstance(done, BaseException):
            self._failed()
            self.prepared.set()
            return
        from . import selfupdate
        if self._A.other_copies():  # (again: one started during the download; code review)
            import shutil
            shutil.rmtree(done, ignore_errors=True)
            self._log_line(stamp("stopped: another AlloCalc window is open; the download removed"))
            self._say(TEXTS["others"], True)
            self._A.set_enabled(self.button, True, self._A.T.func)
            self.prepared.set()
            return
        self._say(TEXTS["restarting"].format(self._latest.version), False)
        self.prepared.set()
        try:
            # (the app quits; the helper swaps the files and starts it again; ELEVATE: UAC over this window)
            (start or selfupdate.start)(done, self.app.quit, hwnd=self.hwnd(), log=self._log_line)
        except Exception as exc:  # noqa: BLE001 - shown, never stuck on "Restarting"
            import shutil
            shutil.rmtree(done, ignore_errors=True)
            self._log_line(stamp(f"FAILED: {why(exc)}; the update folder removed"))
            self._failed()

    def hwnd(self) -> int:
        try:
            return int(self.win.wm_frame(), 16)
        except (tk.TclError, ValueError):
            return 0

    def close(self) -> None:
        if self.app.update_window is self:
            self.app.update_window = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass
