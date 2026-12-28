"""What the app needs on the desktop: its own button in the taskbar, errors that are seen although
there is no console, and a check that a built program works."""

import os
import platform
import sys
import time
import traceback
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox

APP_ID = "SimpleSpice.SimpleSpice"
DESKTOP_FILE = "simplespice"            # simplespice.desktop, on Linux
CHECK = "--check"
CHECK_CIRCUIT = "mixed_signal.asc"      # analog and logic


def set_identity() -> None:
    """Before the first window: its icon and its button belong to SimpleSpice, not to Python."""
    QApplication.setApplicationName("SimpleSpice")
    QApplication.setDesktopFileName(DESKTOP_FILE)
    # the .exe has an identity of its own; pinning it to the taskbar only works with that
    if platform.system() == "Windows" and not getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)


def show_errors() -> None:
    """An error in the program is shown in a window. The program goes on."""
    showing = False

    def hook(kind, value, trace) -> None:
        nonlocal showing
        text = "".join(traceback.format_exception(kind, value, trace))
        if sys.stderr is not None:              # there is none without a console
            sys.stderr.write(text)
        if issubclass(kind, KeyboardInterrupt):
            QApplication.exit(1)
        elif not showing and QApplication.instance() is not None:
            showing = True
            box = QMessageBox(QMessageBox.Warning, "SimpleSpice",
                              "Something went wrong inside SimpleSpice. Please save your circuit "
                              "under a new name.")
            box.setInformativeText(f"{kind.__name__}: {value}")
            box.setDetailedText(text)
            box.setTextInteractionFlags(Qt.TextSelectableByMouse)
            box.exec_()
            showing = False
    sys.excepthook = hook


def has_console() -> bool:
    if platform.system() != "Windows":
        return sys.stdout is not None and sys.stdout.isatty()
    import ctypes
    return bool(ctypes.windll.kernel32.GetConsoleWindow())


def _try_error_window() -> str:
    """Is an error really shown? Without a screen, Qt crashes on Windows when it shows one."""
    if QApplication.platformName() == "offscreen":
        return "no screen"
    seen = []

    def close() -> None:
        box = QApplication.activeModalWidget()
        if isinstance(box, QMessageBox):
            seen.append(box.informativeText())
            box.accept()
    QTimer.singleShot(500, close)
    stderr, sys.stderr = sys.stderr, None       # only a test, so nothing to report
    try:
        sys.excepthook(ValueError, ValueError("a test"), None)
    finally:
        sys.stderr = stderr
    return "shown" if seen == ["ValueError: a test"] else "missing"


def check(window, folder: Path, seconds: float = 60) -> int:
    """Run an example and write report.txt and window.png. 0: everything works."""
    from . import __version__
    from .app import EXAMPLES
    from .ngspice import BUNDLED

    seen = _try_error_window()
    errors: list[str] = []
    sys.excepthook = lambda *error: errors.append("".join(traceback.format_exception(*error)))
    folder.mkdir(parents=True, exist_ok=True)
    try:
        window.open_example(EXAMPLES / CHECK_CIRCUIT)
        end = time.time() + seconds
        while window.process is not None and time.time() < end:
            QApplication.processEvents()
            time.sleep(0.01)
        for _ in range(20):
            QApplication.processEvents()
            time.sleep(0.01)
    except Exception:
        errors.append(traceback.format_exc())
    result = window.result
    good = result is not None and result.points > 10 and len(window.scope.traces) > 0 and \
        not window.windowIcon().isNull() and not errors and seen != "missing"
    window.grab().save(str(folder / "window.png"))
    screen = QApplication.primaryScreen().grabWindow(0)
    if not screen.isNull():
        screen.save(str(folder / "screen.png"))
    lines = [f"SimpleSpice {__version__}: {'OK' if good else 'FAILED'}",
             f"system: {platform.platform()}, {QApplication.platformName()}",
             f"program: {sys.executable}, frozen: {getattr(sys, 'frozen', False)}, "
             f"console: {has_console()}",
             f"shipped ngspice: {sorted(p.name for p in BUNDLED.glob('*'))}",
             f"other ngspice: {os.environ.get('SIMPLESPICE_NGSPICE')}",
             f"points: {result.points if result else None}, "
             f"icon: {[size.width() for size in window.windowIcon().availableSizes()]}",
             f"error window: {seen}",
             window.log.toPlainText(), *errors]
    (folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if good else 1
