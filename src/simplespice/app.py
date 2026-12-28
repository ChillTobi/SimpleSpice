"""SimpleSpice's window: SimpleCAD's layout, SimpleLog's screen."""

from __future__ import annotations

import csv
import multiprocessing
import platform
import re
import sys
from pathlib import Path

import numpy as np
from PyQt5.QtCore import QSettings, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QPixmap, QTextCursor
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QDockWidget,
    QFileDialog,
    QGridLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QSplitter,
    QTextEdit,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .measure import QUANTITIES, compute, cut
from .scope import ScopeView, Trace, value_at
from .simulate import Result, Signal, SimulationProcess
from .theme import COLORS, _DarkTitleBarFilter, apply_dark_theme, icon
from .units import si

EXAMPLES = Path(__file__).with_name("examples")
FILTER = "Netlists (*.net *.cir *.sp);;All files (*)"
NEW_NETLIST = """New circuit
V1 in 0 PULSE(0 5 1m 1u 1u 5m 10m)
R1 in out 1k
C1 out 0 1u
.tran 20m
.end
"""
# as a style sheet, because the theme sets the font of all widgets that way
MONOSPACE = "font-family: Consolas, 'DejaVu Sans Mono', monospace; font-size: 10pt;"
GROUPS = (("voltage", "Voltages"), ("current", "Currents"), ("logic", "Logic"))
SHOWN_AT_FIRST = {"voltage": 4, "current": 0, "logic": 8}


def read_netlist(path: str) -> str:
    """LTspice writes UTF-8, UTF-16 or the Windows character set."""
    data = Path(path).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n")


def swatch(color: str) -> QIcon:
    pixmap = QPixmap(12, 12)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


class SignalList(QTreeWidget):
    """All signals of the simulation; the ticked ones are on the screen."""

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderLabel("☑ = on the screen")
        self.setIndentation(14)
        self.setMinimumWidth(220)
        self.setStyleSheet("""
            QTreeView::indicator { width: 13px; height: 13px; border: 2px solid #1cc6fb;
                                   border-radius: 3px; background: #171a1f; image: none; }
            QTreeView::indicator:checked { background: #1cc6fb; image: none; }""")

    def fill(self, signals: list[Signal], shown: set[str], colors: dict[str, str]) -> None:
        self.blockSignals(True)
        self.clear()
        for kind, title in GROUPS:
            group = [s for s in signals if s.kind == kind]
            if not group:
                continue
            top = QTreeWidgetItem(self, [title])
            top.setFlags(Qt.ItemIsEnabled)
            for signal in group:
                item = QTreeWidgetItem(top, [signal.name])
                item.setData(0, Qt.UserRole, signal.name)
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                item.setCheckState(0, Qt.Checked if signal.name in shown else Qt.Unchecked)
                item.setIcon(0, swatch(colors[signal.name]))
            top.setExpanded(True)
        self.blockSignals(False)

    def items(self) -> list[QTreeWidgetItem]:
        return [self.topLevelItem(i).child(k) for i in range(self.topLevelItemCount())
                for k in range(self.topLevelItem(i).childCount())]


class PropertiesPanel(QWidget):
    """Measurements of the selected signal."""

    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 6, 8, 6)
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: bold;")
        self.where = QLabel()
        self.where.setStyleSheet("color: #aab2bd;")
        box.addWidget(self.title)
        box.addWidget(self.where)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        self.values: dict[str, QLabel] = {}
        rows = [*QUANTITIES, ("t1", "At T1"), ("t2", "At T2"), ("diff", "T2 − T1")]
        for row, (key, label) in enumerate(rows):
            name = QLabel(label + ":")
            name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            name.setStyleSheet("color: #aab2bd;")
            value = QLabel("—")
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(name, row, 0)
            grid.addWidget(value, row, 1)
            self.values[key] = value
        grid.setColumnStretch(1, 1)
        box.addLayout(grid)
        box.addStretch(1)
        self.show_signal(None, (0, 0), None)

    def show_signal(self, signal: Signal | None, span: tuple[float, float],
                    cursors: list[float] | None) -> None:
        for label in self.values.values():
            label.setText("—")
        if signal is None:
            self.title.setText("Properties")
            self.where.setText("Select a signal")
            return
        self.title.setText(signal.name)
        self.where.setText("between T1 and T2" if cursors else "visible time")
        held = signal.kind == "logic"
        values = compute(*cut(signal.t, signal.y, *span, held), held)
        units = {"freq": "Hz", "period": "s"}
        for key, _ in QUANTITIES:
            value = values[key]
            self.values[key].setText("—" if np.isnan(value) else f"{value * 100:.4g} %"
                                     if key == "duty" else
                                     si(value, units.get(key, signal.unit), 5))
        if cursors:
            a, b = (value_at(signal, t) for t in cursors)
            for key, value in (("t1", a), ("t2", b), ("diff", b - a)):
                self.values[key].setText(si(value, signal.unit, 5))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("SimpleSpice", "SimpleSpice")
        self.path: str | None = None
        self.result: Result | None = None
        self.process: SimulationProcess | None = None
        self.shown: set[str] | None = None      # names of the ticked signals; None: not chosen
        self.colors: dict[str, str] = {}
        self.setWindowIcon(icon("app"))
        self.resize(1400, 860)
        self._build_docks()
        self._build_actions()
        self._build_status()
        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self._poll)
        self.set_text(NEW_NETLIST, None)
        geometry, state = self.settings.value("geometry"), self.settings.value("state")
        if geometry is not None:
            self.restoreGeometry(geometry)
        if state is not None:
            self.restoreState(state)

    # -- layout -------------------------------------------------------------
    def _dock(self, title: str, name: str, widget: QWidget, area) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _build_docks(self) -> None:
        self.scope = ScopeView()
        self.scope.view_changed.connect(self._update_properties)
        self.setCentralWidget(self.scope)
        self.setCorner(Qt.BottomLeftCorner, Qt.LeftDockWidgetArea)

        self.list = SignalList()
        self.list.itemChanged.connect(self._ticked)
        self.list.currentItemChanged.connect(lambda *_: self._update_properties())
        self.properties = PropertiesPanel()
        side = QSplitter(Qt.Vertical)
        side.addWidget(self.list)
        side.addWidget(self.properties)
        side.setStretchFactor(0, 1)
        self.dock_signals = self._dock("Signals", "dock_signals", side, Qt.LeftDockWidgetArea)

        self.editor = QPlainTextEdit()
        self.editor.setStyleSheet(MONOSPACE)
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.editor.setMinimumWidth(260)
        self.editor.document().modificationChanged.connect(lambda _: self._update_title())
        self.editor.textChanged.connect(lambda: self.editor.setExtraSelections([]))
        self.dock_netlist = self._dock("Netlist", "dock_netlist", self.editor,
                                       Qt.RightDockWidgetArea)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet(MONOSPACE)
        self.dock_log = self._dock("Messages", "dock_messages", self.log, Qt.BottomDockWidgetArea)
        self.resizeDocks([self.dock_signals, self.dock_netlist], [250, 400], Qt.Horizontal)
        self.resizeDocks([self.dock_log], [120], Qt.Vertical)

    def _action(self, text: str, slot, image: str | None = None, shortcut=None,
                checkable: bool = False) -> QAction:
        action = QAction(text, self)
        if image:
            action.setIcon(icon(image))
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            keys = action.shortcut().toString(QKeySequence.NativeText)
            action.setToolTip(f"{text.replace('&', '').rstrip('.')} ({keys})")
        action.setStatusTip(text.replace("&", "").rstrip("."))
        action.setCheckable(checkable)
        if checkable:
            action.toggled.connect(slot)
        else:
            action.triggered.connect(lambda _checked=False: slot())
        return action

    def _build_actions(self) -> None:
        new = self._action("&New", self.new, "new_file", QKeySequence.New)
        open_ = self._action("&Open...", self.open, "open", QKeySequence.Open)
        save = self._action("&Save", self.save, "save", QKeySequence.Save)
        save_as = self._action("Save &As...", self.save_as, "save_as", "Ctrl+Shift+S")
        export = self._action("Export &CSV...", self.export_csv, "export", "Ctrl+E")
        shot = self._action("Save &Picture...", self.save_picture, "screenshot", "Ctrl+P")
        undo = self._action("&Undo", self.editor.undo, "undo", QKeySequence.Undo)
        redo = self._action("&Redo", self.editor.redo, "redo", QKeySequence.Redo)
        self.a_run = self._action("&Run", self.run, "start", "F5")
        self.a_stop = self._action("S&top", self.stop, "stop", "Shift+F5")
        fit = self._action("&Fit All", self.scope.fit, "fit", "Ctrl+F")
        zoom_in = self._action("Zoom &In", lambda: self.scope.zoom(0.5), "zoom_in", "Ctrl++")
        zoom_out = self._action("Zoom &Out", lambda: self.scope.zoom(2.0), "zoom_out", "Ctrl+-")
        self.a_cursors = self._action("&Cursors T1 / T2", self.scope.set_cursors, "cursor_t",
                                      "Ctrl+T", checkable=True)
        self.a_stop.setEnabled(False)
        self.result_actions = (export, shot, fit, zoom_in, zoom_out, self.a_cursors)
        for action in self.result_actions:
            action.setEnabled(False)

        bars = (("File", (new, open_, save, save_as, export, None, undo, redo)),
                ("Simulation", (self.a_run, self.a_stop)),
                ("Screen", (fit, zoom_in, zoom_out, self.a_cursors, shot)))
        self.toolbars = []
        for i, (title, actions) in enumerate(bars):
            bar = QToolBar(title, self)
            bar.setObjectName(f"tb_{title.lower()}")
            bar.setIconSize(QSize(34, 34))
            for action in actions:
                bar.addSeparator() if action is None else bar.addAction(action)
            self.addToolBar(bar)
            if i == 0:
                self.addToolBarBreak()
            self.toolbars.append(bar)

        menu = self.menuBar().addMenu("&File")
        menu.addActions([new, open_])
        examples = menu.addMenu("&Examples")
        for path in sorted(EXAMPLES.glob("*.net")):
            title = path.read_text(encoding="utf-8").splitlines()[0]
            examples.addAction(self._action(title, lambda p=path: self.open_example(p)))
        menu.addSeparator()
        menu.addActions([save, save_as])
        menu.addSeparator()
        menu.addActions([export, shot])
        menu.addSeparator()
        menu.addAction(self._action("E&xit", self.close, "exit", "Ctrl+Q"))
        self.menuBar().addMenu("&Edit").addActions([undo, redo])
        menu = self.menuBar().addMenu("&Simulation")
        menu.addActions([self.a_run, self.a_stop])
        menu = self.menuBar().addMenu("&View")
        menu.addActions([fit, zoom_in, zoom_out, self.a_cursors])
        menu.addSeparator()
        for part in (self.dock_signals, self.dock_netlist, self.dock_log, *self.toolbars):
            menu.addAction(part.toggleViewAction())
        menu = self.menuBar().addMenu("&Help")
        menu.addAction(self._action("&Mouse and Keys", self.help, "documentation", "F1"))
        menu.addAction(self._action("&About", self.about, "about"))

    def _build_status(self) -> None:
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setFixedWidth(180)
        self.progress.hide()
        self.info = QLabel()
        self.info.setStyleSheet("padding: 0 8px; color: #aab2bd;")
        self.statusBar().addPermanentWidget(self.info)
        self.statusBar().addPermanentWidget(self.progress)

    # -- files --------------------------------------------------------------
    def set_text(self, text: str, path: str | None) -> None:
        self.stop()
        self.editor.setPlainText(text)
        self.editor.document().setModified(False)
        self.path = path
        self.shown = None
        self.colors.clear()
        self._show_result(None)
        self.log.clear()
        self._update_title()

    def _update_title(self) -> None:
        name = Path(self.path).name if self.path else "untitled"
        star = " *" if self.editor.document().isModified() else ""
        self.setWindowTitle(f"SimpleSpice — {name}{star}")

    def _may_discard(self) -> bool:
        if not self.editor.document().isModified():
            return True
        answer = QMessageBox.question(
            self, "SimpleSpice", "The netlist has unsaved changes. Save them?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        return self.save() if answer == QMessageBox.Save else answer == QMessageBox.Discard

    def new(self) -> None:
        if self._may_discard():
            self.set_text(NEW_NETLIST, None)

    def open_example(self, path: Path) -> None:
        """Examples open as a new, unnamed netlist, so that they stay as they are."""
        if self._may_discard():
            self.set_text(path.read_text(encoding="utf-8"), None)
            self.run()

    def open(self, path: str | None = None) -> None:
        if not self._may_discard():
            return
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Open netlist", self._folder(), FILTER)
            if not path:
                return
        try:
            text = read_netlist(path)
        except OSError as exc:
            QMessageBox.warning(self, "SimpleSpice", f"Could not open the file:\n{exc}")
            return
        self.settings.setValue("folder", str(Path(path).parent))
        self.set_text(text, path)

    def save(self) -> bool:
        return self._write(self.path) if self.path else self.save_as()

    def save_as(self) -> bool:
        start = self.path or str(Path(self._folder()) / "circuit.net")
        path, _ = QFileDialog.getSaveFileName(self, "Save netlist", start, FILTER)
        return bool(path) and self._write(path)

    def _write(self, path: str) -> bool:
        try:
            Path(path).write_text(self.editor.toPlainText(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "SimpleSpice", f"Could not save the file:\n{exc}")
            return False
        self.path = path
        self.settings.setValue("folder", str(Path(path).parent))
        self.editor.document().setModified(False)
        self._update_title()
        return True

    def _folder(self) -> str:
        return self.settings.value("folder", str(Path.home()))

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export the shown signals", str(Path(self._folder()) / "signals.csv"),
            "CSV (*.csv)")
        if path:
            try:
                self.write_csv(path)
            except OSError as exc:
                QMessageBox.warning(self, "SimpleSpice", f"Could not save the file:\n{exc}")

    def write_csv(self, path: str) -> None:
        """The shown signals over the whole time, one row for every time of any of them."""
        signals = [t.signal for t in self.scope.traces]
        times = np.unique(np.concatenate([s.t for s in signals])) if signals else np.empty(0)
        columns = []
        for s in signals:
            if s.kind == "logic":
                columns.append(s.y[np.maximum(np.searchsorted(s.t, times, side="right") - 1, 0)])
            else:
                columns.append(np.interp(times, s.t, s.y))
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["time (s)"] + [f"{s.name} ({s.unit})" if s.unit else s.name
                                            for s in signals])
            for row in zip(times, *columns):
                writer.writerow(["U" if np.isnan(v) else f"{v:.10g}" for v in row])

    def save_picture(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save picture", str(Path(self._folder()) / "signals.png"), "PNG (*.png)")
        if path and not self.scope.grab().save(path):
            QMessageBox.warning(self, "SimpleSpice", "Could not save the picture.")

    # -- simulation -----------------------------------------------------------
    def run(self) -> None:
        self.stop()
        self.editor.setExtraSelections([])
        self.log.setPlainText("Simulating ...")
        folder = str(Path(self.path).parent) if self.path else None
        self.process = SimulationProcess(self.editor.toPlainText(), folder)
        self.a_stop.setEnabled(True)
        self.progress.setValue(0)
        self.progress.show()
        self.timer.start()

    def stop(self) -> None:
        if self.process is not None:
            self._finish()
            self.log.setPlainText("Stopped.")

    def _finish(self) -> None:
        self.timer.stop()
        self.process.stop()
        self.process = None
        self.a_stop.setEnabled(False)
        self.progress.hide()

    def _poll(self) -> None:
        while self.process is not None and (message := self.process.poll()) is not None:
            kind, value = message
            if kind == "progress":
                self.progress.setValue(int(value * 1000))
                continue
            self._finish()
            if kind == "done":
                self._show_result(value)
                text = f"Done: {value.points} points in {value.elapsed:.2f} s."
                self.log.setPlainText("\n".join([text, *(f"Warning: {w}" for w in value.warnings)]))
            else:
                self.log.setPlainText(f"Error: {value}")
                self.dock_log.show()
                self._mark_line(value)

    def _mark_line(self, text: str) -> None:
        """Highlight the line of the netlist that an error message names."""
        match = re.match(r"Line (\d+):", text)
        if not match:
            return
        block = self.editor.document().findBlockByNumber(int(match[1]) - 1)
        cursor = QTextCursor(block)
        self.editor.setTextCursor(cursor)
        mark = QTextEdit.ExtraSelection()
        mark.cursor = cursor
        mark.format.setBackground(QColor("#5a1c1e"))
        mark.format.setProperty(mark.format.FullWidthSelection, True)
        self.editor.setExtraSelections([mark])

    # -- signals --------------------------------------------------------------
    def _show_result(self, result: Result | None) -> None:
        self.result = result
        for action in self.result_actions:
            action.setEnabled(result is not None)
        if result is None:
            self.list.clear()
            self.a_cursors.setChecked(False)
            self.scope.set_traces([], 0.0, 0.0)
            self.info.setText("")
            return
        selected = self.list.currentItem()
        selected = selected.data(0, Qt.UserRole) if selected else None
        for signal in result.signals:
            self.colors.setdefault(signal.name, COLORS[len(self.colors) % len(COLORS)])
        names = {s.name for s in result.signals}
        if self.shown is None or not self.shown & names:
            self.shown = self._first_choice(result)
        self.list.fill(result.signals, self.shown, self.colors)
        for item in self.list.items():
            if item.data(0, Qt.UserRole) == selected:
                self.list.setCurrentItem(item)
        self.info.setText(f"{result.points} points · {si(result.tstop, 's')}")
        self._update_traces()

    @staticmethod
    def _first_choice(result: Result) -> set[str]:
        chosen = set()
        for kind, count in SHOWN_AT_FIRST.items():
            moving = [s.name for s in result.signals
                      if s.kind == kind and (kind == "logic" or np.ptp(s.y) > 0)]
            chosen.update(moving[:count])
        return chosen or {s.name for s in result.signals[:1]}

    def _ticked(self, item: QTreeWidgetItem, _column: int) -> None:
        name = item.data(0, Qt.UserRole)
        if name is None or self.shown is None:
            return
        (self.shown.add if item.checkState(0) == Qt.Checked else self.shown.discard)(name)
        self._update_traces()

    def _update_traces(self) -> None:
        traces = [Trace(s, self.colors[s.name]) for s in self.result.signals
                  if s.name in self.shown]
        self.scope.set_traces(traces, self.result.tstart, self.result.tstop)

    def _update_properties(self) -> None:
        item = self.list.currentItem()
        name = item.data(0, Qt.UserRole) if item is not None else None
        signal = self.result[name] if name and self.result is not None else None
        self.properties.show_signal(signal, self.scope.measured_range(), self.scope.cursors)

    # -- help -------------------------------------------------------------------
    def help(self) -> None:
        QMessageBox.information(self, "Mouse and Keys", """<table cellspacing="6">
            <tr><td><b>Mouse wheel</b></td><td>zoom the time around the mouse</td></tr>
            <tr><td><b>Ctrl + wheel</b></td><td>zoom the axis of a pane</td></tr>
            <tr><td><b>Shift + wheel, drag</b></td><td>move along the time</td></tr>
            <tr><td><b>Right-drag</b></td><td>zoom to a time range</td></tr>
            <tr><td><b>Double-click, Ctrl+F</b></td><td>show everything</td></tr>
            <tr><td><b>Ctrl+T</b></td><td>cursors T1 / T2, drag them with the mouse</td></tr>
            <tr><td><b>F5 · Shift+F5</b></td><td>run · stop the simulation</td></tr></table>""")

    def about(self) -> None:
        QMessageBox.about(self, "About SimpleSpice", f"""<h3>SimpleSpice {__version__}</h3>
            <p>Analog, logic and mixed-signal circuit simulation.</p>
            <p>Licensed under the GNU General Public License v3.0. The simulation is done by
            <b>ngspice</b> (ngspice.sourceforge.io). Look and screen are based on SimpleCAD
            and SimpleLog.</p>""")

    def closeEvent(self, event) -> None:
        if not self._may_discard():
            event.ignore()
            return
        if self.process is not None:
            self._finish()
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState())
        event.accept()


def main() -> int:
    multiprocessing.freeze_support()        # the simulation process in a built .exe
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_dark_theme(app)
    if platform.system() == "Windows":
        app._title_bar_filter = _DarkTitleBarFilter(app)
        app.installEventFilter(app._title_bar_filter)
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1:
        window.open(sys.argv[1])
    return app.exec_()
