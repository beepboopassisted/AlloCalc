# AlloCalc: double-click this file, or `run` (run.cmd: pythonw -I -S -B). Checks Python 3.10+ first (a box
# under pythonw: there is no console), then opens the window; an error before the window exists is shown too
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)  # (-I leaves the script's directory off sys.path)


def _box(text: str) -> None:
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "AlloCalc", 0x10)
    except Exception:  # noqa: BLE001 - not Windows: the console
        print(text, file=sys.stderr)


if sys.version_info < (3, 10):
    _box("AlloCalc needs Python 3.10 or newer.\n\nThis is Python %d.%d." % sys.version_info[:2])
    sys.exit(1)

try:
    from src.app import main
    main()
except Exception as exc:  # noqa: BLE001
    import traceback
    _box("AlloCalc could not start:\n\n" + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)[-6:]))
    sys.exit(1)
