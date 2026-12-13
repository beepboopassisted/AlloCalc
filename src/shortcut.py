# Add To Start Menu (Settings), as DisplayDesktop does it: the shortcut "AlloCalc.lnk" in the user's Start menu
# "Programs" folder (CSIDL_PROGRAMS, wherever Windows has it), written through the shell's ShellLink COM object
# (ctypes) with a fixed AppUserModelID (without one the Start menu makes a new id for every new shortcut and keeps
# the old entry cached), the shell told (SHChangeNotify).
# Target: this Python's pythonw.exe by full path with -I -S -B "<repo>\AlloCalc.pyw"; else the Python launcher
# pyw.exe found in a PATH folder on a fixed drive (never the current folder, a relative entry or a network
# folder), full path, with -3 first; neither: OSError, it can't be turned on (a console python.exe would open a
# console window). Never the .pyw itself: the Start menu treats a shortcut to a document differently from an
# app's and may not show it. Its icon: src\app.ico (the window's too).
# The setting "StartMenu" (settings.json, off by default) decides: while on, every start ensure()s it (added if
# missing, rewritten if outdated: the repo moved, another Python); turning it off deletes it. Test mode
# (settings.DATA_ENV set): never touched. Loaded only when used (Settings window, ensure after start).
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import POINTER, WINFUNCTYPE, Structure, byref, c_long, c_ubyte, c_ulong, c_ushort, c_void_p, c_wchar_p

from . import settings

NAME = "AlloCalc"
LNK = NAME + ".lnk"
APP_ID = "AlloCalc.App"
DESCRIPTION = "Allocation Calculator"
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHER = os.path.join(REPO_DIR, "AlloCalc.pyw")
ICON = os.path.join(REPO_DIR, "src", "app.ico")
FLAGS = ("-I", "-S", "-B")
CSIDL_PROGRAMS = 0x0002
DRIVE_FIXED = 3


def _f(dll, name: str, restype, *argtypes):
    fn = dll[name]
    fn.restype, fn.argtypes = restype, list(argtypes)
    return fn


_ole32, _shell32, _kernel32 = ctypes.WinDLL("ole32"), ctypes.WinDLL("shell32"), ctypes.WinDLL("kernel32")
_SHGetFolderPathW = _f(_shell32, "SHGetFolderPathW", c_long, c_void_p, ctypes.c_int, c_void_p, ctypes.c_uint32,
                       c_wchar_p)
_SHChangeNotify = _f(_shell32, "SHChangeNotify", None, c_long, ctypes.c_uint, c_wchar_p, c_void_p)
_GetDriveTypeW = _f(_kernel32, "GetDriveTypeW", ctypes.c_uint, c_wchar_p)
SHCNE_CREATE, SHCNE_DELETE, SHCNE_UPDATEDIR, SHCNE_UPDATEITEM = 0x2, 0x4, 0x1000, 0x2000
SHCNF_PATHW, SHCNF_FLUSH = 0x5, 0x1000


def can_manage() -> bool:
    # never in test mode (a test's own data folder): the real Start menu stays untouched
    return not os.environ.get(settings.DATA_ENV)


# ---------------------------------------------------------------- what the shortcut runs

def pythonw_command() -> str | None:
    # this Python's pythonw.exe by full path (None: it has none)
    here = os.path.dirname(os.path.abspath(sys.executable))
    own = os.path.join(here, "pythonw.exe")
    if os.path.isfile(own):
        return own
    return os.path.abspath(sys.executable) if os.path.basename(sys.executable).lower() == "pythonw.exe" else None


def on_path(name: str) -> str | None:
    # `name` in a PATH folder with a drive letter on a fixed disk, full path (None: none): never the current
    # folder, a relative or drive-relative entry, nor a network/removable one (a dead share can't hang a start)
    for d in (os.environ.get("PATH") or "").split(os.pathsep):
        drive = os.path.splitdrive(d)[0]
        if len(drive) != 2 or drive[1] != ":" or not os.path.isabs(d) or _GetDriveTypeW(drive + "\\") != DRIVE_FIXED:
            continue
        f = os.path.join(d, name)
        if os.path.isfile(f):
            return os.path.abspath(f)
    return None


def launcher_args() -> str:
    return f'{" ".join(FLAGS)} "{LAUNCHER}"'


def target() -> tuple[str, str]:
    # (target, arguments) of the shortcut; OSError when nothing runs it without a console window
    exe = pythonw_command()
    if exe:
        return exe, launcher_args()
    launcher = on_path("pyw.exe")
    if launcher:
        return launcher, f"-3 {launcher_args()}"
    raise OSError("this Python has no pythonw.exe and no pyw.exe is on PATH")


def can_turn_on() -> bool:
    try:
        target()
    except OSError:
        return False
    return True


def same_command(got: str, want: str) -> bool:
    # shortcut arguments that run what `want` does: paths in any letter case, the flags exactly
    return got == want or (os.path.normcase(got) == os.path.normcase(want) and f" {' '.join(FLAGS)} " in f" {got} ")


# ---------------------------------------------------------------- COM: ShellLink + property store

class GUID(Structure):
    _fields_ = [("d1", c_ulong), ("d2", c_ushort), ("d3", c_ushort), ("d4", c_ubyte * 8)]

    @classmethod
    def of(cls, s: str) -> "GUID":
        g = cls()
        _CLSIDFromString(s, byref(g))
        return g


class PROPERTYKEY(Structure):
    _fields_ = [("fmtid", GUID), ("pid", c_ulong)]


class PROPVARIANT(Structure):
    _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort), ("ptr", c_void_p),
                ("pad", c_void_p)]


_CLSIDFromString = _f(_ole32, "CLSIDFromString", c_long, c_wchar_p, POINTER(GUID))
_CoInitializeEx = _f(_ole32, "CoInitializeEx", c_long, c_void_p, ctypes.c_uint32)
_CoUninitialize = _f(_ole32, "CoUninitialize", None)
_CoCreateInstance = _f(_ole32, "CoCreateInstance", c_long, POINTER(GUID), c_void_p, ctypes.c_uint32, POINTER(GUID),
                       POINTER(c_void_p))
_PropVariantClear = _f(_ole32, "PropVariantClear", c_long, POINTER(PROPVARIANT))

CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED = 0x1, 0x2
RPC_E_CHANGED_MODE = -2147417850  # (COM already set up differently on this thread: fine)
VT_LPWSTR, STGM_READ = 31, 0
CLSID_ShellLink = "{00021401-0000-0000-C000-000000000046}"
IID_IShellLinkW = "{000214F9-0000-0000-C000-000000000046}"
IID_IPersistFile = "{0000010B-0000-0000-C000-000000000046}"
IID_IPropertyStore = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"
PKEY_AppUserModel_ID = ("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}", 5)
# vtable slots (as DisplayDesktop's shortcut.py)
_QI, _RELEASE = 0, 2
_SL_GET_PATH, _SL_SET_DESCRIPTION, _SL_GET_WORKING_DIR, _SL_SET_WORKING_DIR = 3, 7, 8, 9
_SL_GET_ARGUMENTS, _SL_SET_ARGUMENTS, _SL_GET_ICON, _SL_SET_ICON, _SL_SET_PATH = 10, 11, 16, 17, 20
SLGP_RAWPATH = 0x4
_PF_LOAD, _PF_SAVE = 5, 6
_PS_GET_VALUE, _PS_SET_VALUE, _PS_COMMIT = 5, 6, 7


def _call(obj: c_void_p, slot: int, *args) -> None:
    # COM method `slot` of `obj`; args are (ctype, value) pairs; OSError on failure
    vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    fn = WINFUNCTYPE(c_long, c_void_p, *(t for t, _ in args))(vtbl[slot])
    hr = fn(obj, *(v for _, v in args))
    if hr < 0:
        raise OSError(f"COM call failed (0x{hr & 0xFFFFFFFF:08X})")


def _release(obj: c_void_p) -> None:
    if obj:
        vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        WINFUNCTYPE(c_ulong, c_void_p)(vtbl[_RELEASE])(obj)


def _query(obj: c_void_p, iid: str) -> c_void_p:
    out = c_void_p()
    _call(obj, _QI, (POINTER(GUID), byref(GUID.of(iid))), (POINTER(c_void_p), byref(out)))
    return out


def _app_id_key() -> PROPERTYKEY:
    return PROPERTYKEY(GUID.of(PKEY_AppUserModel_ID[0]), PKEY_AppUserModel_ID[1])


class _Com:
    # COM on this thread for a with-block
    def __enter__(self):
        hr = _CoInitializeEx(None, COINIT_APARTMENTTHREADED)
        self.owned = hr >= 0
        if hr < 0 and hr != RPC_E_CHANGED_MODE:
            raise OSError("COM could not be initialized")
        return self

    def __exit__(self, *exc):
        if self.owned:
            _CoUninitialize()


def _shell_link() -> c_void_p:
    link = c_void_p()
    if _CoCreateInstance(byref(GUID.of(CLSID_ShellLink)), None, CLSCTX_INPROC_SERVER,
                         byref(GUID.of(IID_IShellLinkW)), byref(link)) < 0:
        raise OSError("ShellLink not available")
    return link


def write_link(lnk: str, exe: str, args: str, work_dir: str) -> None:
    # writes the .lnk (overwrites), its icon ICON; OSError on failure
    with _Com():
        link = _shell_link()
        store = persist = c_void_p()
        try:
            _call(link, _SL_SET_PATH, (c_wchar_p, exe))
            _call(link, _SL_SET_ARGUMENTS, (c_wchar_p, args))
            _call(link, _SL_SET_WORKING_DIR, (c_wchar_p, work_dir))
            _call(link, _SL_SET_ICON, (c_wchar_p, ICON), (ctypes.c_int, 0))
            _call(link, _SL_SET_DESCRIPTION, (c_wchar_p, DESCRIPTION))
            store = _query(link, IID_IPropertyStore)
            text = ctypes.create_unicode_buffer(APP_ID)  # (SetValue copies it)
            pv = PROPVARIANT(vt=VT_LPWSTR, ptr=ctypes.cast(text, c_void_p))
            key = _app_id_key()
            _call(store, _PS_SET_VALUE, (POINTER(PROPERTYKEY), byref(key)), (POINTER(PROPVARIANT), byref(pv)))
            _call(store, _PS_COMMIT)
            persist = _query(link, IID_IPersistFile)
            _call(persist, _PF_SAVE, (c_wchar_p, lnk), (ctypes.c_int, 1))
        finally:
            _release(persist)
            _release(store)
            _release(link)


def read_link(lnk: str) -> dict[str, str]:
    # what the .lnk holds: exe, args, work_dir, icon (variables expanded), app_id ("" none); OSError if unreadable
    with _Com():
        link = _shell_link()
        store = persist = c_void_p()
        try:
            persist = _query(link, IID_IPersistFile)
            _call(persist, _PF_LOAD, (c_wchar_p, lnk), (ctypes.c_uint32, STGM_READ))
            n = 32768
            buf = ctypes.create_unicode_buffer(n)
            out: dict[str, str] = {}
            _call(link, _SL_GET_PATH, (c_wchar_p, ctypes.cast(buf, c_wchar_p)), (ctypes.c_int, n), (c_void_p, None),
                  (ctypes.c_uint32, SLGP_RAWPATH))
            out["exe"] = os.path.expandvars(buf.value)
            _call(link, _SL_GET_ARGUMENTS, (c_wchar_p, ctypes.cast(buf, c_wchar_p)), (ctypes.c_int, n))
            out["args"] = buf.value
            _call(link, _SL_GET_WORKING_DIR, (c_wchar_p, ctypes.cast(buf, c_wchar_p)), (ctypes.c_int, n))
            out["work_dir"] = os.path.expandvars(buf.value)
            index = ctypes.c_int()
            _call(link, _SL_GET_ICON, (c_wchar_p, ctypes.cast(buf, c_wchar_p)), (ctypes.c_int, n),
                  (POINTER(ctypes.c_int), byref(index)))
            out["icon"] = os.path.expandvars(buf.value)
            store = _query(link, IID_IPropertyStore)
            pv, key = PROPVARIANT(), _app_id_key()
            _call(store, _PS_GET_VALUE, (POINTER(PROPERTYKEY), byref(key)), (POINTER(PROPVARIANT), byref(pv)))
            try:
                out["app_id"] = ctypes.wstring_at(pv.ptr) if pv.vt == VT_LPWSTR and pv.ptr else ""
            finally:
                _PropVariantClear(byref(pv))
            return out
        finally:
            _release(persist)
            _release(store)
            _release(link)


# ---------------------------------------------------------------- the Start menu shortcut

def folder() -> str:
    # the user's Start menu "Programs" folder (wherever it is redirected to)
    buf = ctypes.create_unicode_buffer(520)
    if _SHGetFolderPathW(None, CSIDL_PROGRAMS, None, 0, buf) != 0 or not buf.value:
        raise OSError("Windows names no Start menu folder")
    return buf.value


def path() -> str:
    return os.path.join(folder(), LNK)


def exists() -> bool:
    try:
        return os.path.isfile(path())
    except OSError:
        return False


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def is_current(want: tuple[str, str]) -> bool:
    # the shortcut opens this copy the way create writes it (paths in any letter case); missing/unreadable = no
    try:
        got = read_link(path())
    except OSError:
        return False
    exe, args = want
    return (_same_path(got["exe"], exe) and same_command(got["args"], args)
            and _same_path(got["work_dir"], REPO_DIR) and _same_path(got["icon"], ICON) and got["app_id"] == APP_ID)


def _notify(event: int, lnk: str) -> None:
    # (the shell, and so the Start menu, told, as installers do)
    _SHChangeNotify(event, SHCNF_PATHW | SHCNF_FLUSH, lnk, None)
    _SHChangeNotify(SHCNE_UPDATEDIR, SHCNF_PATHW | SHCNF_FLUSH, os.path.dirname(lnk), None)


def create(want: tuple[str, str]) -> bool:
    # writes the shortcut; whether it is there now
    try:
        lnk = path()
        existed = os.path.isfile(lnk)
        write_link(lnk, want[0], want[1], REPO_DIR)
    except OSError:
        return False
    _notify(SHCNE_UPDATEITEM if existed else SHCNE_CREATE, lnk)
    return exists()


def remove() -> None:
    try:
        lnk = path()
        os.remove(lnk)
    except OSError:
        return  # (none there, or it can't go: exists() tells)
    _notify(SHCNE_DELETE, lnk)


def set_enabled(on: bool) -> bool:
    # Settings' Add To Start Menu: remembers the choice ("StartMenu"), then adds (or rewrites) or deletes the
    # shortcut. Returns whether the shortcut exists now. On with no target(): refused, the setting unchanged.
    # Test mode: nothing. Never raises
    if not can_manage():
        return exists()
    want = None
    if on:
        try:
            want = target()
        except OSError:
            return exists()
    settings.set("StartMenu", on)
    try:
        if on:
            return is_current(want) or create(want)
        remove()
    except Exception:  # noqa: BLE001 - the box shows what is there
        pass
    return exists()


def ensure() -> str:
    # At start, while Add To Start Menu is on: the shortcut added if missing, rewritten if outdated. Never
    # raises. Returns "added", "updated" or "" (nothing done: off, current, test mode, or it failed)
    try:
        if not can_manage() or not settings.get("StartMenu"):
            return ""
        want = target()
        if not exists():
            return "added" if create(want) else ""
        if not is_current(want):
            return "updated" if create(want) else ""
    except Exception:  # noqa: BLE001 - a Start menu entry must never stop the app
        pass
    return ""
