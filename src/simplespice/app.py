"""SimpleSpice's window: SimpleCAD's layout, the drawing area and SimpleLog's screen."""

from __future__ import annotations

import csv
import platform
import re
import sys
from collections.abc import Iterable
from pathlib import Path

import numpy as np
from PyQt5.QtCore import QMimeData, QSettings, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QPixmap, QTextCursor
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QBoxLayout,
    QDockWidget,
    QFileDialog,
    QGridLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QSplitter,
    QTextEdit,
    QToolBar,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__, desktop, heat, plotfile, smith
from .canvas import SchematicView, symbol_icon, tool_icon
from .chooser import Download, ModelDialog
from .formula import Formula, add_all
from .heat import mean
from .heatdialog import HeatSinkDialog
from .library import KINDS, Part, library, symbols
from .library.modelfile import ModelFileError
from .logic import NetlistError, temperature_line
from .mathdialog import MathDialog
from .measure import QUANTITIES, compute, cut
from .panels import (
    AnalysisDialog,
    AxesPanel,
    ComponentPanel,
    CouplingDialog,
    PartList,
    TextDialog,
    ValuesDialog,
    is_type,
    values,
    with_analysis,
)
from .parteditor import PartEditor
from .plots import Plots
from .schematic import Component, Coupling, Flag, Schematic, Text, shown_name
from .scope import SIGNAL, ScopeView, Trace, drag_data, value_at
from .simulate import Result, Signal, SimulationProcess, base_name
from .sweepdialog import SweepDialog, set_sweep
from .symbols import read_text
from .temperature import signal_and_values
from .theme import COLORS, _DarkTitleBarFilter, apply_dark_theme, icon, rainbow
from .titles import THICK, TitleBar
from .tolerance import CASES
from .tolerancedialog import ExtremesDialog, ToleranceDialog
from .units import si

EXAMPLES = Path(__file__).with_name("examples")
FILTER = "Circuits (*.asc *.net *.cir *.sp);;All files (*)"
DRAWING, NETLIST = "Drawings (*.asc)", "Netlists (*.net *.cir *.sp)"
# the buttons that place parts: (title, category or parts)
BUTTONS = (("Resistor", ("resistor", "pot", "Real resistors")),
           ("Capacitor", ("capacitor", "polcap", "Real capacitors")),
           ("Inductor", ("inductor", "Real inductors", "Transformers and chokes")), ("Diode", "Diodes"),
           ("Zener diode", "Zener diodes"), ("Transistor", "Transistors"), ("Tube", "Tubes"),
           ("Transmission line and RF block", ("Transmission lines", "RF blocks", "RF chips")),
           ("Source", "Sources"), ("Switch", "Switches"), ("Part", "Parts"),
           ("Voltage regulator and reference", ("Voltage regulators", "Voltage references")),
           ("Logic", ("Logic", "74HC logic", "74HCT logic", "74AHC logic", "74AHCT logic", "74AC logic",
                     "74ACT logic", "74LV logic", "74LVC logic", "74LS logic", "CD4000 logic")),
           ("Optocoupler and thyristor", ("Optocouplers", "Thyristors")),
           ("Motor and driver", ("Motors and loads", "Motor drivers", "Gate drivers")),
           ("Signal and control block", "Signals and control"),
           ("ADC and DAC", "Converters"),
           ("Crystal and oscillator", "Crystals and oscillators"),
           ("Everyday parts and sensors", ("Everyday parts", "Sensors")))
PLACE_KEYS = {"Capacitor": "C", "Inductor": "L", "Diode": "D"}
NEW_NETLIST = """New circuit
V1 in 0 PULSE(0 5 1m 1u 1u 5m 10m)
R1 in out 1k
C1 out 0 1u
.tran 20m
.end
"""
# as a style sheet, because the theme sets the font of all widgets that way
MONOSPACE = "font-family: Consolas, 'DejaVu Sans Mono', monospace; font-size: 10pt;"
GROUPS = (("math", "Math"), ("voltage", "Voltages"), ("current", "Currents"),
          ("power", "Power loss"), ("logic", "Logic"))
SHOWN_AT_FIRST = {"voltage": 4, "current": 0, "logic": 8}


def _drift(result: Result, base: str) -> float:
    """How far the curves of a signal are apart between the runs, in coarse steps."""
    signals = [s for s in result.signals if s.base == base and len(s.t)]
    if not signals:
        return 0.0
    if not swept(result.runs):          # temperatures: where they end
        size = max(np.ptp(s.y) for s in signals)
        return round(float(np.ptp([abs(s.y[-1]) for s in signals])) / size, 3) if size else 0.0
    grid = np.linspace(result.tstart, result.tstop, 400)
    if result.ac and result.tstart > 0:
        grid = np.geomspace(result.tstart, result.tstop, 400)
    curves = np.array([np.interp(grid, s.t, np.nan_to_num(np.abs(s.y) if result.ac else s.y))
                       for s in signals])
    size = np.ptp(curves)
    return round(float(np.max(np.ptp(curves, axis=0)) / size), 2) if size else 0.0


def swept(runs: Iterable[str]) -> bool:
    """Are there several values, and not only several temperatures?"""
    return any("=" in run or run in CASES for run in runs)


def swatch(color: str) -> QIcon:
    pixmap = QPixmap(12, 12)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


def example_title(path: Path) -> str:
    if path.suffix == ".net":
        return f"Netlist: {path.read_text(encoding='utf-8').splitlines()[0]}"
    texts = Schematic.parse(read_text(path)).texts
    return next((t.text.split("\n")[0] for t in texts if not t.directive), path.stem)


class SignalList(QTreeWidget):
    """All signals of the simulation; the ticked ones are on the screen."""

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderLabel("☑ = on the screen")
        self.setIndentation(14)
        self.setMinimumWidth(220)
        self.setDragDropMode(QTreeWidget.DragOnly)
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
            homes: dict[str, QTreeWidgetItem] = {}
            for signal in group:
                home = top
                if signal.run:                  # several values: one item for all of them
                    home = homes.get(signal.base)
                    if home is None:
                        home = homes[signal.base] = QTreeWidgetItem(top, [signal.base])
                        home.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
                item = QTreeWidgetItem(home, [signal.run or signal.name])
                item.setData(0, Qt.UserRole, signal.name)
                item.setData(0, Qt.UserRole + 1, signal.kind)
                item.setData(0, Qt.UserRole + 2, signal.base)
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable |
                              Qt.ItemIsDragEnabled)
                item.setCheckState(0, Qt.Checked if signal.name in shown else Qt.Unchecked)
                item.setIcon(0, swatch(colors[signal.name]))
            top.setExpanded(True)
            for home in homes.values():         # what is on the screen can be seen in the list
                home.setExpanded(home.checkState(0) != Qt.Unchecked)
        self.blockSignals(False)

    def mimeTypes(self) -> list[str]:
        return [SIGNAL]

    def mimeData(self, items: list[QTreeWidgetItem]) -> QMimeData:
        return drag_data(items[0].data(0, Qt.UserRole), items[0].data(0, Qt.UserRole + 1))

    def items(self) -> list[QTreeWidgetItem]:
        """The items of the signals, without the titles."""
        found, look = [], [self.topLevelItem(i) for i in range(self.topLevelItemCount())]
        while look:
            item = look.pop(0)
            if item.childCount():
                look = [item.child(k) for k in range(item.childCount())] + look
            elif item.data(0, Qt.UserRole) is not None:
                found.append(item)
        return found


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
        self.names: dict[str, QLabel] = {}
        rows = [*QUANTITIES, ("t1", "At T1"), ("t2", "At T2"), ("diff", "T2 − T1")]
        for row, (key, label) in enumerate(rows):
            name = QLabel(label + ":")
            name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            name.setStyleSheet("color: #aab2bd;")
            value = QLabel("—")
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(name, row, 0)
            grid.addWidget(value, row, 1)
            self.values[key], self.names[key] = value, name
        grid.setColumnStretch(1, 1)
        box.addLayout(grid)
        box.addStretch(1)
        self.show_signal(None, None)

    def show_signal(self, signal: Signal | None, scope: ScopeView | None) -> None:
        for label in self.values.values():
            label.setText("—")
        if signal is None:
            self.title.setText("Properties")
            self.where.setText("Select a signal")
            return
        cursors, span = scope.cursors, scope.measured_range()
        one, two = ("f1", "f2") if scope.frequency else ("T1", "T2")
        for key, text in (("t1", f"At {one}:"), ("t2", f"At {two}:"), ("diff", f"{two} − {one}:")):
            self.names[key].setText(text)
        self.title.setText(signal.name)
        if scope.temperature:
            self._show_temperature(signal, scope)
            return
        if np.iscomplexobj(signal.y):
            self._show_complex(signal, scope)
            return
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

    def _show_temperature(self, signal: Signal, scope: ScopeView) -> None:
        """Of a curve over the temperature: its limits and where they are, and the cursors."""
        first, last = scope.measured_range()
        self.where.setText("between T1 and T2" if scope.cursors else "visible temperatures")
        inside = (signal.t >= first) & (signal.t <= last) & np.isfinite(signal.y)
        if inside.any():
            t, y = signal.t[inside], signal.y[inside]
            for key, at in (("min", y.argmin()), ("max", y.argmax())):
                self.values[key].setText(f"{si(y[at], signal.unit, 5)} at {t[at]:.4g} °C")
            self.values["pkpk"].setText(si(np.ptp(y), signal.unit, 5))
        if scope.cursors:
            a, b = (value_at(signal, t) for t in scope.cursors)
            for key, value in (("t1", a), ("t2", b), ("diff", b - a)):
                self.values[key].setText(si(value, signal.unit, 5))

    def _show_complex(self, signal: Signal, scope: ScopeView) -> None:
        """Of an AC analysis or a spectrum: the largest and smallest value, and the cursors."""
        first, last = scope.measured_range()
        self.where.setText("between f1 and f2" if scope.cursors else "visible frequencies")
        inside = (signal.t >= first) & (signal.t <= last)
        if inside.any():
            t, y = signal.t[inside], scope.shown_part(signal.y[inside])
            for key, at in (("min", y.argmin()), ("max", y.argmax())):
                self.values[key].setText(f"{si(y[at], signal.unit, 5)} at {si(t[at], 'Hz', 5)}")
        if scope.cursors:
            a, b = (value_at(signal, f) for f in scope.cursors)
            for key, value in (("t1", a), ("t2", b)):
                size, *more = scope.text(value, signal.unit).split("  ")
                if more:                # one of the two sizes, for the small space, and the phase
                    size = f"{size if scope.scale == 'linear' else more[0]}  {more[1]}"
                self.values[key].setText(size)
            if scope.part != "magnitude":
                self.values["diff"].setText(scope.text(b - a, signal.unit))
            elif a and b:
                self.values["diff"].setText(f"{20 * np.log10(abs(b) / abs(a)):.2f} dB")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("SimpleSpice", "SimpleSpice")
        self.path: str | None = None
        self.drawing = True                     # or a netlist that was written by hand
        self.result: Result | None = None
        self.process: SimulationProcess | None = None
        self.plot_saved: dict | None = None     # see _load_plot
        self.plot_start: dict | None = None
        self.shown: set[str] | None = None      # names of the ticked signals; None: not chosen
        self.runs_shown, self.before_sweep = None, set()
        self.colors: dict[str, str] = {}
        self.formulas: list[Formula] = []       # the math signals
        self.simulated = ""                     # the netlist of the result
        self.setWindowIcon(icon("app"))
        self.resize(1400, 860)
        self._build_docks()
        self._build_actions()
        self._build_status()
        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self._poll)
        self.set_drawing(Schematic(), None)
        geometry, state = self.settings.value("geometry"), self.settings.value("state3")
        if geometry is not None:
            self.restoreGeometry(geometry)
        if state is not None:
            self.restoreState(state)
        self.plot_known = (plot := self.settings.value("plot_state")) is not None
        if self.plot_known:
            self.middle.restoreState(plot)
            self.dock_plot.hide()               # comes with the first result

    # -- layout -------------------------------------------------------------
    def _dock(self, title: str, name: str, widget: QWidget, area) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _build_docks(self) -> None:
        self.plots = Plots()
        self.scope = self.plots.scope
        self.plots.changed.connect(self._update_properties)
        self.plots.changed.connect(self._update_losses)
        self.plots.math_requested.connect(self.edit_math)
        self.plots.currentChanged.connect(self._screen_changed)
        self.view = SchematicView()
        self.view.changed.connect(self._drawing_changed)
        self.view.edit_requested.connect(self._edit_item)
        self.view.details_requested.connect(self.edit_values)
        self.view.probed.connect(self._probed)
        self.view.hint.connect(lambda text: self.statusBar().showMessage(text))
        self.scope.dropped.connect(self._dropped)
        self.scope.picked.connect(self._picked)
        self.scope.hide_requested.connect(lambda name: self._tick(name, False))
        self.scope.math_requested.connect(self.edit_math)
        self.plots.smith.math_wanted.connect(self._smith_math)
        warm = self.plots.temperature.scope     # a curve there is one signal of many runs
        warm.dropped.connect(self._dropped_warm)
        warm.picked.connect(lambda name: self._picked(self._runs_of(name)[0]))
        warm.hide_requested.connect(self._hide_warm)
        warm.math_requested.connect(self.edit_math)
        # The drawing with the plot on one of its sides. A window in the window, so the plot
        # does not mix with the panels when it is moved.
        self.middle = QMainWindow()
        self.middle.setWindowFlags(Qt.Widget)
        self.middle.setContextMenuPolicy(Qt.NoContextMenu)
        self.title_drawing = TitleBar("Schematic", ("minimize", "maximize"))
        self.pane_drawing = QWidget()
        box = self.box_drawing = QBoxLayout(QBoxLayout.TopToBottom, self.pane_drawing)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.title_drawing)
        box.addWidget(self.view, 1)
        self.middle.setCentralWidget(self.pane_drawing)
        self.dock_plot = QDockWidget("Plot", self.middle)
        self.dock_plot.setObjectName("dock_plot")
        page = QWidget()                        # stays, so that a minimized dock keeps its width
        inside = QBoxLayout(QBoxLayout.TopToBottom, page)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self.plots)
        self.dock_plot.setWidget(page)
        self.title_plot = TitleBar("Plot", ("minimize", "maximize", "float", "close"))
        self.dock_plot.setTitleBarWidget(self.title_plot)
        self.arranged: tuple[str, str] | None = None        # see arrange()
        self.title_drawing.pressed.connect(lambda name: self.arrange("drawing", name))
        self.title_drawing.double_clicked.connect(lambda: self.arrange("drawing", "maximize"))
        self.title_plot.pressed.connect(self._plot_button)
        self.title_plot.double_clicked.connect(lambda: self._plot_button("maximize"))
        for scope in self.plots.screens:
            scope.close_requested.connect(self.dock_plot.hide)
            scope.said.connect(lambda text: self.statusBar().showMessage(text))
        self.middle.addDockWidget(Qt.BottomDockWidgetArea, self.dock_plot)
        self.dock_plot.dockLocationChanged.connect(self._plot_moved)
        self.dock_plot.topLevelChanged.connect(self._plot_moved)
        self.dock_plot.visibilityChanged.connect(self._plot_shown)
        self.setCentralWidget(self.middle)
        self.setCorner(Qt.BottomLeftCorner, Qt.LeftDockWidgetArea)

        self.list = SignalList()
        self.list.itemChanged.connect(self._ticked)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        self.list.itemDoubleClicked.connect(self._list_double_clicked)
        self.list.currentItemChanged.connect(lambda *_: self._update_properties())
        self.properties = PropertiesPanel()
        side = QSplitter(Qt.Vertical)
        side.addWidget(self.list)
        side.addWidget(self.properties)
        side.setStretchFactor(0, 1)
        self.dock_signals = self._dock("Signals", "dock_signals", side, Qt.LeftDockWidgetArea)
        self.parts = PartList()
        self.parts.chosen.connect(self.view.place)
        self.parts.edit_requested.connect(self.edit_part)
        self.parts.remove_requested.connect(self.remove_part)
        self.part_editor: PartEditor | None = None
        self.dock_parts = self._dock("Parts", "dock_parts", self.parts, Qt.LeftDockWidgetArea)
        self.tabifyDockWidget(self.dock_parts, self.dock_signals)
        self.dock_parts.raise_()

        self.editor = QPlainTextEdit()
        self.editor.setStyleSheet(MONOSPACE)
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.editor.setMinimumWidth(260)
        self.editor.document().modificationChanged.connect(lambda _: self._update_title())
        self.editor.textChanged.connect(lambda: self.editor.setExtraSelections([]))
        self.dock_netlist = self._dock("Netlist", "dock_netlist", self.editor,
                                       Qt.RightDockWidgetArea)
        self.component = ComponentPanel(self.view)
        self.component.details_requested.connect(self.edit_values)
        self.component.coupling_requested.connect(self.couple)
        self.component.sweep_requested.connect(self.edit_sweep)
        self.component.tolerance_requested.connect(self.edit_tolerances)
        self.component.sink_requested.connect(self.edit_heat_sink)
        self.component.problem.connect(self.statusBar().showMessage)
        self.component.download_requested.connect(self.get_model)
        self.component.model_requested.connect(self.add_model)
        self.component.remove_requested.connect(self.remove_model)
        self.component.edit_requested.connect(self.edit_part)
        self.download = Download(self)
        self.download.finished.connect(self._downloaded)
        self.waiting: dict[str, list] = {}      # {part: components that wait for its model}
        self.dock_component = self._dock("Properties", "dock_component", self.component,
                                         Qt.RightDockWidgetArea)
        self.tabifyDockWidget(self.dock_component, self.dock_netlist)
        self.axes = AxesPanel()
        self.axes.follow(self.scope)
        for scope in self.plots.screens:
            scope.axis_requested.connect(self._edit_axis)
        self.dock_axes = self._dock("Axes", "dock_axes", self.axes, Qt.RightDockWidgetArea)
        self.tabifyDockWidget(self.dock_netlist, self.dock_axes)
        self.dock_component.raise_()

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet(MONOSPACE)
        self.dock_log = self._dock("Messages", "dock_messages", self.log, Qt.BottomDockWidgetArea)
        self.resizeDocks([self.dock_parts, self.dock_component], [250, 330], Qt.Horizontal)
        self.resizeDocks([self.dock_log], [100], Qt.Vertical)

    def _action(self, text: str, slot, image: str | QIcon | None = None, shortcut=None,
                checkable: bool = False, drawing: bool = False) -> QAction:
        """drawing: the key works only in the drawing area, not while text is written."""
        action = QAction(text, self)
        if image:
            action.setIcon(icon(image) if isinstance(image, str) else image)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            keys = action.shortcut().toString(QKeySequence.NativeText)
            action.setToolTip(f"{text.replace('&', '').rstrip('.')} ({keys})")
        action.setStatusTip(text.replace("&", "").rstrip("."))
        if drawing:
            action.setShortcutContext(Qt.WidgetShortcut)
            self.view.addAction(action)
        action.setCheckable(checkable)
        if checkable:
            action.toggled.connect(slot)
        else:
            action.triggered.connect(lambda _checked=False: slot())
        return action

    def _build_actions(self) -> None:
        new = self._action("&New Drawing", self.new, "new_file", QKeySequence.New)
        new_netlist = self._action("New Netlis&t", self.new_netlist)
        export_netlist = self._action("Export &Netlist...", self.export_netlist)
        open_ = self._action("&Open...", self.open, "open", QKeySequence.Open)
        save = self._action("&Save", self.save, "save", QKeySequence.Save)
        save_as = self._action("Save &As...", self.save_as, "save_as", "Ctrl+Shift+S")
        export = self._action("Export &CSV...", self.export_csv, "export")
        shot = self._action("Save &Picture...", self.save_picture, "screenshot", "Ctrl+P")
        undo = self._action("&Undo", self.undo, "undo", QKeySequence.Undo)
        redo = self._action("&Redo", self.redo, "redo", QKeySequence.Redo)
        self.a_run = self._action("&Run", self.run, "start", "F5")
        self.a_stop = self._action("S&top", self.stop, "stop", "Shift+F5")
        settings = self._action("Simulation &Settings...", self.edit_analysis, "settings", "F6")
        self.a_sweep = self._action("&Parameter Sweep...", self.edit_sweep, tool_icon("sweep"), "F7")
        self.a_sweep.setToolTip("Simulate with several values of a part, and show all curves (F7)")
        self.a_extremes = self._action("&Worst Case and Monte Carlo...", self.edit_extremes,
                                       tool_icon("extremes"), "F8")
        self.a_extremes.setToolTip("What the tolerances of the parts do to a signal (F8)")
        fit = self._action("&Fit All", self.fit, "fit", "Ctrl+F")
        zoom_in = self._action("Zoom &In", lambda: self.plots.current.zoom(0.5), "zoom_in", "Ctrl++")
        zoom_out = self._action("Zoom &Out", lambda: self.plots.current.zoom(2.0), "zoom_out", "Ctrl+-")
        self.a_cursors = self._action("&Cursors T1 / T2",
                                      lambda on: self.plots.current.set_cursors(on), "cursor_t",
                                      "Ctrl+T", checkable=True)
        self.a_fft = self._action("&FFT of the Signal", self.show_fft, "fft", "Ctrl+Shift+F")
        self.a_smith = self._action("S&mith Chart", self.show_smith, tool_icon("smith"))
        self.a_smith.setToolTip("An impedance in the Smith chart, after an AC analysis")
        self.a_math = self._action("New &Math Signal...", self.edit_math, "math", "Ctrl+M")
        self.a_losses = self._action("Show Power &Loss", self._losses_switched, "power",
                                     checkable=True)
        self.a_heat = self._action("Show &Temperature", self._losses_switched, "temperature",
                                   checkable=True)
        self.a_losses.setToolTip("The power loss of the parts, in the drawing")
        self.a_heat.setToolTip("The temperature of the chips, in the drawing. Red: too hot")
        self.a_net_names = self._action("Show &Net Names", self._net_names_switched, "net_names",
                                        checkable=True)
        self.a_net_names.setToolTip("The automatic names of the nets, such as N001, in grey. Names "
                                    "that you have set are always there")
        for action, key, usual in ((self.a_losses, "losses", True), (self.a_heat, "temperatures", True),
                                   (self.a_net_names, "net_names", False)):
            action.blockSignals(True)           # not a change by the user
            action.setChecked(self.settings.value(key, usual, type=bool))
            action.blockSignals(False)
        self.view.net_names = self.a_net_names.isChecked()
        self.a_stop.setEnabled(False)
        self.result_actions = (export, shot, zoom_in, zoom_out, self.a_cursors, self.a_fft,
                               self.a_smith, self.a_math)
        for action in self.result_actions:
            action.setEnabled(False)
        fit.setEnabled(True)
        self._build_drawing_actions()

        bars = (("File", (new, open_, save, save_as, export, None, undo, redo)),
                ("Simulation", (self.a_run, self.a_stop, settings, self.a_sweep, self.a_extremes)),
                ("Screen", (fit, zoom_in, zoom_out, self.a_cursors, self.a_fft, self.a_smith,
                            self.a_math,
                            self.a_losses, self.a_heat,
                            self.a_net_names, shot)),
                ("Change", (*self.change_actions, self.a_part)))
        self.toolbars = []
        for title, actions in bars:
            bar = QToolBar(title, self)
            bar.setObjectName(f"tb_{title.lower()}")
            bar.setIconSize(QSize(34, 34))
            for action in actions:
                bar.addSeparator() if action is None else bar.addAction(action)
            self.addToolBar(bar)
            self.toolbars.append(bar)
        self.addToolBarBreak()
        self.toolbars.append(self._build_drawing_bar())

        menu = self.menuBar().addMenu("&File")
        menu.addActions([new, new_netlist, open_])
        examples = menu.addMenu("&Examples")
        for path in (*sorted(EXAMPLES.glob("*.asc")), *sorted(EXAMPLES.glob("*.net"))):
            title = example_title(path)
            examples.addAction(self._action(title, lambda p=path: self.open_example(p)))
        menu.addSeparator()
        menu.addActions([save, save_as])
        menu.addSeparator()
        menu.addActions([export_netlist, export, shot])
        menu.addSeparator()
        menu.addAction(self._action("E&xit", self.close, "exit", "Ctrl+Q"))
        menu = self.menuBar().addMenu("&Edit")
        menu.addActions([undo, redo])
        menu.addSeparator()
        menu.addActions(self.edit_actions)
        menu = self.menuBar().addMenu("&Draw")
        menu.addActions([*self.draw_actions, self.a_part])
        menu.addSeparator()
        menu.addActions(self.place_actions)
        menu.addSeparator()
        for parts in self.part_menus:
            menu.addMenu(parts)
        menu = self.menuBar().addMenu("&Simulation")
        menu.addActions([self.a_run, self.a_stop, settings, self.a_sweep, self.a_extremes])
        menu = self.menuBar().addMenu("&View")
        menu.addActions([fit, zoom_in, zoom_out, self.a_cursors, self.a_fft, self.a_smith,
                         self.a_math])
        menu.addSeparator()
        menu.addActions([self.a_losses, self.a_heat, self.a_net_names])
        menu.addSeparator()
        split = self._action("A View for Every &Signal", lambda: self.scope.split_views(True))
        join = self._action("&Join the Views", lambda: self.scope.split_views(False))
        menu.addActions([split, join])
        place = menu.addMenu("&Plot")
        for text, area in (("&Below the Drawing", Qt.BottomDockWidgetArea),
                           ("Be&side the Drawing", Qt.RightDockWidgetArea),
                           ("In Its &Own Window", None)):
            place.addAction(self._action(text, lambda a=area: self.place_plot(a)))
        axes = self._action("Set the A&xes...", lambda: self._edit_axis(-1, ""))
        menu.addAction(axes)
        self.result_actions += (split, join, axes, *place.actions())
        for action in self.result_actions:
            action.setEnabled(False)
        menu.addSeparator()
        for part in (self.dock_parts, self.dock_signals, self.dock_component, self.dock_netlist,
                     self.dock_axes,
                     self.dock_log, self.dock_plot, *self.toolbars):
            menu.addAction(part.toggleViewAction())
        menu = self.menuBar().addMenu("&Help")
        menu.addAction(self._action("&Mouse and Keys", self.help, "documentation", "F1"))
        menu.addAction(self._action("&About", self.about, "about"))

    def _build_drawing_actions(self) -> None:
        view = self.view
        self.tools: dict[str, QAction] = {}

        def tool(name: str, text: str, image, key: str | None, slot=None) -> QAction:
            action = self._action(text, slot or (lambda: self._use_tool(name)), image, key,
                                  drawing=True)
            action.setCheckable(True)
            self.tools[name] = action
            return action

        select = tool("select", "Select", "select", None)
        wire = tool("wire", "&Wire", tool_icon("wire"), "W")
        self.ground = self._action("&Ground", lambda: view.place_flag("0"), tool_icon("ground"),
                                   "G", drawing=True)
        label = self._action("&Net Name...", self.place_label, tool_icon("label"), "N",
                             drawing=True)
        comment = self._action("&Comment...", lambda: self.place_text(False), "text", "T",
                               drawing=True)
        command = self._action("Netlist C&ommand...", lambda: self.place_text(True),
                               tool_icon("command"), "S", drawing=True)
        self.a_couple = self._action("C&ouple Inductors...", self.couple, tool_icon("couple"), "K",
                                     drawing=True)
        self.a_probe = tool("probe", "&Probe: show the signal", tool_icon("probe"), "P")
        self.a_part = self._action("Part &Editor...", self.edit_part, tool_icon("part"), "Ctrl+E")
        self.draw_actions = [select, wire, self.ground, label, comment, command,
                             self.a_couple, self.a_probe]
        rotate = self._action("&Rotate 90°", view.rotate, tool_icon("rotate"), "R", drawing=True)
        flip_x = self._action("Flip Around &X Axis", view.flip_x, "mirror_horizontal", "X",
                              drawing=True)
        flip_y = self._action("Flip Around &Y Axis", view.flip_y, "mirror_vertical", "Y",
                              drawing=True)
        delete = self._action("&Delete", view.delete, "delete_selected", QKeySequence.Delete,
                              drawing=True)
        self.change_actions = [rotate, flip_x, flip_y, delete]
        cut_ = self._action("Cu&t", view.cut, None, QKeySequence.Cut, drawing=True)
        copy_ = self._action("&Copy", view.copy, None, QKeySequence.Copy, drawing=True)
        paste = self._action("&Paste", self._paste, None, QKeySequence.Paste, drawing=True)
        every = self._action("Select &All", view.select_all, None, QKeySequence.SelectAll,
                             drawing=True)
        self.edit_actions = [cut_, copy_, paste, every, *self.change_actions]
        view.tool_changed.connect(self._show_tool)
        view.selection_changed.connect(self._selection_changed)

    def _build_drawing_bar(self) -> QToolBar:
        bar = QToolBar("Draw", self)
        bar.setObjectName("tb_draw")
        bar.setIconSize(QSize(34, 34))
        bar.addActions(self.draw_actions)
        bar.addSeparator()
        self.part_menus: list[QMenu] = []
        self.place_actions: list[QAction] = []
        for title, choice in BUTTONS:
            known = library().categories
            names = (choice,) if isinstance(choice, str) else choice
            groups = [(name, known[name]) for name in names if name in known]
            single = [library().parts[key] for key in names if key not in known]
            if single:
                groups.insert(0, (title, single))
            parts = [part for _, group in groups for part in group]
            button = QToolButton()
            menu = QMenu(title, self)
            for name, group in groups:
                target = menu.addMenu(name) if len(groups) > 1 else menu
                for part in filter(is_type, group):
                    action = target.addAction(symbol_icon(part.symbol), part.title)
                    action.setToolTip(part.info)
                    action.triggered.connect(
                        lambda _c=False, p=part, b=button: self._place(b, p))
            if len(parts) > 1:
                button.setMenu(menu)
                button.setPopupMode(QToolButton.MenuButtonPopup)
            self.part_menus.append(menu)
            button.clicked.connect(lambda _c=False, b=button: self._place(b, b.property("part")))
            if key := PLACE_KEYS.get(title):    # places the part that the button shows
                button.setProperty("key", key)
                action = self._action(f"Place {title}", button.click, None, key, drawing=True)
                self.place_actions.append(action)
            self._show_part(button, parts[0])
            bar.addWidget(button)
        self.addToolBar(bar)
        return bar

    @staticmethod
    def _show_part(button: QToolButton, part: Part) -> None:
        button.setProperty("part", part)
        button.setIcon(symbol_icon(part.symbol))
        key = button.property("key")
        button.setToolTip(f"{part.title} ({key})" if key else part.title)

    def _place(self, button: QToolButton, part: Part) -> None:
        self._show_part(button, part)           # the button places it again
        self.view.place(part)

    def _use_tool(self, name: str) -> None:
        self.view.set_tool(name)
        self.view.setFocus()

    def _show_tool(self, name: str) -> None:
        for key, action in self.tools.items():
            action.setChecked(key == name)

    def _selection_changed(self) -> None:
        if self.view.selection:
            self.dock_component.raise_()

    # -- models of manufacturers and of the user -------------------------------
    def _use_part(self, comps: list, part: Part) -> None:
        """Components get another part, as one undo step."""
        here = [c for c in comps if c in self.view.document.components]
        for comp in here:
            self.view.document.exchange(comp, part)
        if here:
            self.view.commit()
        self.parts.fill()
        self.component.refresh()

    def get_model(self, comp, key: str) -> None:
        maker = library().offers[key].maker
        self.statusBar().showMessage(f"Downloading the model of the {key} from {maker}...")
        if key in self.waiting:
            self.waiting[key].append(comp)
            return
        self.waiting[key] = [comp]
        self.download.start(key)

    def _downloaded(self, key: str, data: object) -> None:
        comps = self.waiting.pop(key, [])
        offer = library().offers[key]
        try:
            if isinstance(data, Exception):
                raise data
            part = library().fetch(key, data)
        except (ModelFileError, OSError) as error:
            self.statusBar().clearMessage()
            self.component.refresh()
            QMessageBox.warning(self, "SimpleSpice", f"There is no model of the {key} from "
                                f"{offer.maker}:\n{error}\n\nThe address is {offer.url}\nYou can also "
                                "open it in a browser and add the file with Choose Component, Add "
                                "Model File.")
            return
        self._use_part(comps, part)
        self.statusBar().showMessage(f"{part.title}: the model is now on this computer")

    def add_model(self, comp, kind: str = "") -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Add a model file", self._folder(),
            "SPICE models (*.lib *.mod *.mdl *.sub *.cir *.ckt *.spi *.spice *.prm *.txt *.zip);;"
            "All files (*)")
        if not path:
            return
        try:
            dialog = ModelDialog(self, path, Path(path).read_bytes(), kind)
        except (ModelFileError, OSError) as error:
            QMessageBox.warning(self, "SimpleSpice", f"The model cannot be used:\n{error}")
            return
        if dialog.exec_() != ModelDialog.Accepted:
            return
        try:
            part = dialog.add(Path(path).name)
        except OSError as error:
            QMessageBox.warning(self, "SimpleSpice", f"The model could not be saved:\n{error}")
            return
        self._use_part([comp], part)
        self.statusBar().showMessage(f"{part.title} is now in the library")

    def remove_model(self, comp) -> None:
        part = comp.part
        try:
            library().remove_model(part.id)
        except OSError as error:
            QMessageBox.warning(self, "SimpleSpice", f"The model could not be removed:\n{error}")
            return
        users = [c for c in self.view.document.components if c.get("Value") == part.value]
        self._use_part(users, library().parts[part.base or KINDS[part.kind].generic])
        self.statusBar().showMessage(f"{part.title} is no longer in the library")

    # -- parts of the user --------------------------------------------------------
    def edit_part(self, key: str = "") -> None:
        """Open the part editor, with a part of the user's own or an empty one."""
        editor = self.part_editor
        if editor is not None and editor.isVisible():
            if key and key != editor.key and editor._may_discard():
                editor.open(key)
        else:
            editor = self.part_editor = PartEditor(self, key or "")
            editor.saved.connect(self._part_saved)
        editor.show()
        editor.raise_()
        editor.activateWindow()

    def _part_saved(self, part: Part, before) -> None:
        self.parts.fill()
        if before is not None and self.view.document.follow_symbol(part.symbol, before):
            self.view.commit()
        self.view.update()
        self.component.refresh()
        self.statusBar().showMessage(f"{part.title} is now in the library {part.category}")

    def remove_part(self, key: str) -> None:
        part = library().parts[key]
        if any(c.symbol.lower() == part.symbol.lower() for c in self.view.document.components):
            QMessageBox.information(self, "SimpleSpice", f"{part.title} is used in this drawing. "
                                    "Delete it there first.")
            return
        if QMessageBox.question(
                self, "SimpleSpice", f"Remove {part.title} from the library? Drawings that use it "
                "can then no longer be simulated.") != QMessageBox.Yes:
            return
        try:
            library().remove_model(key)
        except OSError as error:
            QMessageBox.warning(self, "SimpleSpice", f"The part could not be removed:\n{error}")
            return
        self.parts.fill()
        self.statusBar().showMessage(f"{part.title} is no longer in the library")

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
        """Show a netlist that is edited as text."""
        self._set_mode(False, path)
        self.editor.setPlainText(text)
        self.editor.document().setModified(False)
        self._update_title()

    def set_drawing(self, document: Schematic, path: str | None) -> None:
        self._set_mode(True, path)
        self.view.set_document(document)
        self._update_title()

    def _set_mode(self, drawing: bool, path: str | None) -> None:
        self.stop()
        self._save_plot()
        self.drawing = drawing
        self.path = path
        symbols().drawing_folder = Path(path).parent if path else None
        self.shown = None
        self.runs_shown, self.before_sweep = None, set()
        self.formulas, self.simulated = [], ""
        self.colors.clear()
        self._show_result(None)
        self.log.clear()
        self.arrange()
        self.pane_drawing.setVisible(drawing)
        for name in ("minimize", "maximize"):   # a netlist has only the plot
            self.title_plot.buttons[name].setVisible(drawing)
        self.dock_plot.setVisible(not drawing)  # comes with the first result
        self._load_plot()
        self.editor.setReadOnly(drawing)
        for part in (self.dock_component, self.toolbars[-1]):
            part.setEnabled(drawing)
        for action in (*self.edit_actions, *self.draw_actions, *self.place_actions):
            action.setEnabled(drawing)
        (self.dock_component if drawing else self.dock_netlist).raise_()
        (self.dock_parts if drawing else self.dock_signals).raise_()
        (self.view if drawing else self.editor).setFocus()      # its keys work right away

    @property
    def modified(self) -> bool:
        return self.view.modified if self.drawing else self.editor.document().isModified()

    def _update_title(self) -> None:
        name = Path(self.path).name if self.path else "untitled"
        self.setWindowTitle(f"SimpleSpice — {name}{' *' if self.modified else ''}")

    def _may_discard(self) -> bool:
        if not self.modified:
            return True
        answer = QMessageBox.question(
            self, "SimpleSpice", "The circuit has unsaved changes. Save them?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        return self.save() if answer == QMessageBox.Save else answer == QMessageBox.Discard

    def new(self) -> None:
        if self._may_discard():
            self.set_drawing(Schematic(), None)

    def new_netlist(self) -> None:
        if self._may_discard():
            self.set_text(NEW_NETLIST, None)

    def open_example(self, path: Path) -> None:
        """Examples open as a new, unnamed circuit, so that they stay as they are."""
        if self._may_discard():
            self._load(str(path), None)
            self._load_plot(str(path))          # some come with their views
            self.run()

    def _load(self, source: str, path: str | None) -> None:
        if source.lower().endswith(".asc"):
            self.set_drawing(Schematic.load(source), path)
        else:
            self.set_text(read_text(source), path)

    def open(self, path: str | None = None) -> None:
        if not self._may_discard():
            return
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Open circuit", self._folder(), FILTER)
            if not path:
                return
        try:
            self._load(path, path)
        except (OSError, NetlistError) as exc:
            QMessageBox.warning(self, "SimpleSpice", f"Could not open the file:\n{exc}")
            return
        self.settings.setValue("folder", str(Path(path).parent))

    def save(self) -> bool:
        return self._write(self.path) if self.path else self.save_as()

    def save_as(self) -> bool:
        suffix = ".asc" if self.drawing else ".net"
        start = self.path or str(Path(self._folder()) / f"circuit{suffix}")
        path, _ = QFileDialog.getSaveFileName(self, "Save circuit", start,
                                              DRAWING if self.drawing else NETLIST)
        if path and not Path(path).suffix:
            path += suffix
        return bool(path) and self._write(path)

    # The settings of the plot are not a change of the circuit: they are saved with it, and
    # without a question when it is left.
    def _load_plot(self, circuit: str | None = None) -> None:
        circuit = circuit or self.path
        self.plot_saved = self.plot_start = None    # in the file; as it was at first
        self.plots.restore(None)
        if not circuit:
            return
        try:
            state = plotfile.load(circuit)
            if state is not None:
                shown = {str(name) for name in state["shown"]}
                # not in the files of the first versions
                formulas = [Formula(str(name), str(text)) for name, text in state.get("math", [])]
                self.plots.restore(state)
                self.shown, self.plot_saved, self.formulas = shown, state, formulas
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            self.plots.restore(None)
            self.statusBar().showMessage(f"The settings of the plot could not be read: {exc}")

    def _plot_state(self) -> dict | None:
        if self.result is None:                 # not run yet, so nothing was changed
            return self.plot_saved
        return plotfile.plain({"version": plotfile.VERSION, "shown": sorted(self.shown),
                               "math": [[f.name, f.text] for f in self.formulas],
                               **self.plots.state()})

    def _save_plot(self, copy: bool = False) -> None:
        """copy: the circuit was saved under another name."""
        state = self._plot_state()
        if not self.path or state is None or state == self.plot_saved and not copy:
            return
        # nothing was changed; but a file of another circuit with this name has to go
        if state == self.plot_start and self.plot_saved is None and \
                not (copy and plotfile.plot_file(self.path).exists()):
            return
        try:
            plotfile.save(self.path, state)
            self.plot_saved = state
        except OSError as exc:
            self.statusBar().showMessage(f"The settings of the plot could not be saved: {exc}")

    def _write(self, path: str) -> bool:
        try:
            text = self.view.document.to_text() if self.drawing else self.editor.toPlainText()
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "SimpleSpice", f"Could not save the file:\n{exc}")
            return False
        copy, self.path = path != self.path, path
        self._save_plot(copy)
        self.settings.setValue("folder", str(Path(path).parent))
        symbols().drawing_folder = Path(path).parent
        self.editor.document().setModified(False)
        self.view.set_saved()
        self._update_title()
        return True

    def export_netlist(self) -> None:
        """With all models, so that LTspice can run it too."""
        try:
            text = self.view.document.netlist().text if self.drawing else self.editor.toPlainText()
        except NetlistError as exc:
            QMessageBox.warning(self, "SimpleSpice", str(exc))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export netlist", str(Path(self._folder()) / "circuit.net"), NETLIST)
        if path:
            try:
                Path(path).write_text(text, encoding="utf-8")
            except OSError as exc:
                QMessageBox.warning(self, "SimpleSpice", f"Could not save the file:\n{exc}")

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
        if self.plots.current is self.plots.smith:
            smith.write_csv(path, self.plots.smith.chart.curves)
            return
        signals = [t.signal for t in self.plots.current.traces]
        if any(np.iscomplexobj(s.y) for s in signals):
            self._write_complex(path, signals)
            return
        times = np.unique(np.concatenate([s.t for s in signals])) if signals else np.empty(0)
        columns = []
        for s in signals:
            if s.kind == "logic":
                columns.append(s.y[np.maximum(np.searchsorted(s.t, times, side="right") - 1, 0)])
            else:
                columns.append(np.interp(times, s.t, s.y))
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            axis = "temperature (°C)" if self.plots.current.temperature else "time (s)"
            writer.writerow([axis] + [f"{s.name} ({s.unit})" if s.unit else s.name
                                            for s in signals])
            for row in zip(times, *columns):
                writer.writerow(["U" if np.isnan(v) else f"{v:.10g}" for v in row])

    @staticmethod
    def _write_complex(path: str, signals: list[Signal]) -> None:
        columns = [np.r_[s.t] for s in signals[:1]]
        header = ["frequency (Hz)"]
        for s in signals:
            header += [f"{s.name} ({s.unit})", f"{s.name} phase (deg)"]
            columns += [np.abs(s.y), np.degrees(np.angle(s.y))]
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(header)
            writer.writerows([f"{v:.10g}" for v in row] for row in zip(*columns))

    def save_picture(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save picture", str(Path(self._folder()) / "signals.png"), "PNG (*.png)")
        if path and not self.plots.current.grab().save(path):
            QMessageBox.warning(self, "SimpleSpice", "Could not save the picture.")

    # -- drawing --------------------------------------------------------------
    def undo(self) -> None:
        self.view.undo() if self.drawing else self.editor.undo()

    def redo(self) -> None:
        self.view.redo() if self.drawing else self.editor.redo()

    def fit(self) -> None:
        self.view.fit()
        self.plots.current.fit()

    def place_plot(self, area: Qt.DockWidgetArea | None) -> None:
        """Move the plot to a side of the drawing, or into a window of its own (None)."""
        self.arrange()
        self.plot_known = True
        self.dock_plot.show()
        self.dock_plot.setFloating(area is None)
        if area is None:
            return
        self.middle.addDockWidget(area, self.dock_plot)
        if area == Qt.BottomDockWidgetArea:
            self.middle.resizeDocks([self.dock_plot], [int(self.middle.height() * 0.45)],
                                    Qt.Vertical)
        else:
            self.middle.resizeDocks([self.dock_plot], [self.middle.width() // 2], Qt.Horizontal)

    # The drawing and the plot share the middle of the window. One of them can be minimized to its
    # title, or maximized, so that the other one is hidden.
    def arrange(self, part: str = "", how: str = "") -> None:
        """part "drawing" or "plot", how "minimize" or "maximize". The same again, or nothing:
        back to both of them."""
        dock, before = self.dock_plot, self.arranged
        now = (part, how) if part and (part, how) != before else None
        if now == before:
            return
        beside = self.middle.dockWidgetArea(dock) in (Qt.LeftDockWidgetArea,
                                                      Qt.RightDockWidgetArea)
        if before is None:
            self.plot_size = dock.size()
        self.arranged = now
        small = {name: now == (name, "minimize") for name in ("drawing", "plot")}
        self.title_drawing.show_state(how if now and part == "drawing" else None,
                                      small["drawing"] and beside)
        self.title_plot.show_state(how if now and part == "plot" else None, small["plot"] and beside)
        dock.setFeatures(QDockWidget.AllDockWidgetFeatures | (
            QDockWidget.DockWidgetVerticalTitleBar if small["plot"] and beside
            else QDockWidget.NoDockWidgetFeatures))
        self.view.setVisible(not small["drawing"])
        self.plots.setVisible(not small["plot"])
        self.pane_drawing.setVisible(self.drawing and now != ("plot", "maximize"))
        # a minimized part is as thin as its title, and the other one gets the rest
        for widget, name in ((self.pane_drawing, "drawing"), (dock, "plot")):
            size = QSize(THICK if small[name] and beside else 16777215,
                         THICK if small[name] and not beside else 16777215)
            widget.setMaximumSize(size)
        if before == ("drawing", "maximize") or now == ("drawing", "maximize"):
            dock.setVisible(now != ("drawing", "maximize"))
        way = Qt.Horizontal if beside else Qt.Vertical
        size = {None: self.plot_size.width() if beside else self.plot_size.height(),
                ("plot", "minimize"): THICK}.get(now, 100000)
        if not dock.isFloating():
            self.middle.resizeDocks([dock], [size], way)
        self._plot_moved()

    def _plot_button(self, name: str) -> None:
        dock = self.dock_plot
        if name == "close":
            dock.hide()
        elif name == "float":
            self.arrange()
            dock.setFloating(not dock.isFloating())
        elif not dock.isFloating():
            if self.drawing:
                self.arrange("plot", name)
        elif name == "maximize":                # in its own window
            dock.showNormal() if dock.isMaximized() else dock.showMaximized()
            self.title_plot.show_state("maximize" if dock.isMaximized() else None)
        else:
            dock.showMinimized()

    def _plot_shown(self, *_) -> None:
        """Without the plot, the drawing must not stay minimized or hidden."""
        if self.dock_plot.isHidden() and self.arranged in (("drawing", "minimize"),
                                                           ("plot", "maximize")):
            self.arrange()

    def _plot_moved(self, *_) -> None:
        """The drawing has another size now. Keep all of it in view."""
        if self.drawing:
            QTimer.singleShot(0, self.view.fit)

    def show_fft(self) -> None:
        """The spectrum of the selected signal, or of the first one that is shown."""
        item = self.list.currentItem()
        name = item.data(0, Qt.UserRole) if item is not None else None
        if name is None or self.result[name].kind == "logic":
            name = next((t.signal.name for t in self.scope.traces if t.signal.kind != "logic"), "")
        self.plots.fft.choose(name)
        self.plots.setCurrentIndex(1)
        self.plots.fft.refresh()

    def show_smith(self) -> None:
        self.plots.setCurrentIndex(3)

    def _smith_math(self, name: str, text: str) -> None:
        """S11 as a curve. Pressed again, it follows what is chosen now."""
        old = next((f for f in self.formulas if f.name == name), None)
        self.set_math(old, Formula(name, text))
        for signal in self.result.signals:
            if signal.base == name:
                self._tick(signal.name, True)
        self.plots.setCurrentIndex(0)

    def _screen_changed(self) -> None:
        self.a_cursors.setChecked(self.plots.current.cursors is not None)
        shared = self.plots.current is self.plots.smith
        self.axes.follow(self.scope if shared else self.plots.current)

    def _edit_axis(self, view: int, unit: str) -> None:
        """Set the start and the end of an axis."""
        self.dock_axes.show()
        self.dock_axes.raise_()
        self.axes.edit(view, unit)

    def _paste(self) -> None:
        self.view.paste()

    def _drawing_changed(self) -> None:
        if not self.drawing:
            return
        self._update_title()
        try:
            self.editor.setPlainText(self.view.document.netlist().text)
        except NetlistError as exc:
            self.editor.setPlainText(f"* {exc}")
        self._update_losses()

    def place_label(self) -> None:
        name, ok = QInputDialog.getText(self, "Net Name", "Name of the net:")
        name = re.sub(r"\s+", "_", name.strip())
        if ok and name:
            self.view.place_flag(name)

    def place_text(self, directive: bool) -> None:
        """Ask for a comment or a netlist command. Then a click places it."""
        dialog = TextDialog(self, directive, has_analysis=self.view.document.analysis() is not None)
        if dialog.exec_() and dialog.text:
            self.view.place_text(dialog.text, dialog.directive)

    def _edit_item(self, item: object) -> None:
        if isinstance(item, (Component, Flag)):
            self.dock_component.show()
            self.dock_component.raise_()
            self.component.focus_value()
        elif isinstance(item, Text) and item is self.view.document.analysis():
            self.edit_analysis()
        elif isinstance(item, Text) and (found := [k for k in self.view.document.couplings()
                                                   if k.text is item and k.line == item.text]):
            self.couple(coupling=found[0])
        elif isinstance(item, Text):
            analysis = self.view.document.analysis()
            dialog = TextDialog(self, item.directive, item, analysis not in (None, item))
            if dialog.exec_():
                item.text, item.directive = dialog.text, dialog.directive
                if not item.text:
                    self.view.document.remove({item.id})
                self.view.commit()

    def couple(self, comp: Component | None = None, coupling: Coupling | None = None) -> None:
        """The dialog for the coupling of the selected inductors, or for a new one."""
        document = self.view.document
        coils = document.inductors()
        if len(coils) < 2:
            self.statusBar().showMessage("Place at least two inductors first, then couple them")
            return
        chosen = [comp] if comp else [c for c in coils if c.id in self.view.selection]
        names = {c.name for c in chosen}
        if coupling is None:
            found = [k for k in map(document.coupling_of, chosen) if k]
            coupling = found[0] if found else None
        if coupling is not None:
            names |= set(coupling.coils)
        elif not names and len(coils) == 2:
            names = {c.name for c in coils}
        dialog = CouplingDialog(self, coils, names, coupling)
        if dialog.exec_():
            document.set_coupling(coupling, dialog.coils(), dialog.factor.text().strip())
            self.view.commit()

    def edit_heat_sink(self, comp: Component) -> None:
        document, name = self.view.document, shown_name(comp)
        chosen = heat.settings("\n".join(document._lines()))
        sink = chosen.sinks.pop(name.lower(), None)
        data = heat.thermal(name, comp.get("Value"), chosen)
        if data is None:
            return
        watts, air = None, heat.USUAL
        if self.result is not None:
            air = self.result.air(next(iter(self.result.runs), ""), name)
            found = [heat.mean(s.t, s.y) for s in heat.powers(self.result)
                     if s.base[2:-1].lower() == name.lower() and len(s.t) > 1]
            watts = max(found, default=None)
        dialog = HeatSinkDialog(self, name, data, sink, watts, air)
        if dialog.exec_():
            new = dialog.sink()
            if new != sink:
                document.set_part_line("heatsink", name, None if new is None else str(new))
                self.view.commit()
                self.component.refresh()

    def edit_values(self, comp: Component) -> None:
        """The dialog of a right-click. Parts without such values show their properties."""
        if not values(comp):
            self._edit_item(comp)
            return
        dialog = ValuesDialog(self, comp)
        if dialog.exec_() and dialog.line() != comp.get("SpiceLine"):
            comp.attributes["SpiceLine"] = dialog.line()
            self.view.commit()

    def edit_analysis(self) -> bool:
        """The settings of the simulation. False if they were cancelled."""
        if not self.drawing:
            QMessageBox.information(self, "SimpleSpice",
                                    "The .tran or .ac line of the netlist holds the settings.")
            return False
        document = self.view.document
        text = document.analysis()
        before = document.temperature()
        dialog = AnalysisDialog(self, text.text if text else "", before, document.heating)
        if not dialog.exec_():
            return False
        self.set_analysis(dialog.line(), dialog.temperature.text().strip() if
                          dialog.temperature.text().strip() != before else None,
                          dialog.heating.isChecked())
        return True

    def edit_sweep(self, comp: Component | None = None) -> None:
        """Several values of a part, or no sweep any more."""
        if not self.drawing:
            QMessageBox.information(self, "SimpleSpice", "In a netlist, write the sweep as a line, "
                                    "such as .step param R list 1k 2.2k 4.7k, and {R} in the value.")
            return
        document = self.view.document
        if comp is None:
            selected = [c for c in document.components if c.id in self.view.selected]
            comp = selected[0] if len(selected) == 1 else None
        dialog = SweepDialog(self, document, comp)
        chosen = dialog.exec_()
        if chosen:
            set_sweep(document, *((None, []) if chosen == 2 else (dialog.target, dialog.values())))
            self.view.commit()
            self.component.refresh()

    def edit_extremes(self) -> None:
        """A worst case or Monte Carlo analysis, or none any more."""
        if not self.drawing:
            QMessageBox.information(self, "SimpleSpice", "In a netlist, write lines such as\n\n"
                                    "*@tolerance resistors 1%\n*@tolerance C1 -20%/+80%\n"
                                    "*@worstcase V(out) max")
            return
        document = self.view.document
        known = [s.base for s in self.result.signals if s.kind in ("voltage", "current", "power")] \
            if self.result is not None and self.simulated == self.editor.toPlainText() else []
        dialog = ExtremesDialog(self, document, list(dict.fromkeys(known)))
        chosen = dialog.exec_()
        if chosen:
            dialog.apply(chosen == 2)
            self.view.commit()
            self.component.refresh()
            if chosen == 1:
                self.statusBar().showMessage("Run the simulation (F5) to see the result")

    def edit_tolerances(self, comp: Component) -> None:
        dialog = ToleranceDialog(self, self.view.document, comp)
        if dialog.exec_():
            self.view.document.set_tolerances(comp, dialog.chosen())
            self.view.commit()
            self.component.refresh()

    def set_analysis(self, line: str, temperature: str | None = None,
                     heating: bool | None = None) -> None:
        """temperature: "85", "25 85" or "-50 to 150 step 25"; None: it stays."""
        document = self.view.document
        text = document.analysis()
        if text is not None:
            text.text = with_analysis(text.text, line)
        else:
            rect = self.view.contents()
            document.texts.append(Text(int(rect.left() // 16) * 16,
                                       int(rect.bottom() // 16) * 16 + 32, line, True))
        if temperature is not None:
            document.set_temperature(temperature_line(temperature))
        if heating is not None:
            document.set_heating(heating)
        self.view.commit()

    def _probed(self, kind: str, name: str) -> None:
        """Show or hide the signal of a wire or part."""
        if self.result is None:
            self.statusBar().showMessage("Run the simulation first (F5)")
            return
        names = [f"V({name})", name] if kind == "net" else [f"P({name})"] if kind == "power" else \
            [f"{q}({name})" for q in ("I", "Ic", "Id")]
        names = [n.lower() for n in names]
        items = [i for i in self.list.items() if i.data(0, Qt.UserRole + 2).lower() in names]
        if items:                               # one for every temperature
            on = all(item.checkState(0) == Qt.Checked for item in items)
            for item in items:
                item.setCheckState(0, Qt.Unchecked if on else Qt.Checked)
            self.list.setCurrentItem(items[0])
            return
        self.statusBar().showMessage("Ground is always 0 V" if name == "0"
                                     else f"There is no signal for {name}")

    # -- power loss in the drawing ----------------------------------------------
    def _losses_switched(self, on: bool) -> None:
        self.settings.setValue("losses", self.a_losses.isChecked())
        self.settings.setValue("temperatures", self.a_heat.isChecked())
        self._update_losses()

    def _net_names_switched(self, on: bool) -> None:
        self.settings.setValue("net_names", on)
        self.view.show_net_names(on)

    def _update_losses(self) -> None:
        """Only while the drawing is still the simulated one."""
        wanted = (self.a_losses.isChecked() or self.a_heat.isChecked()) and \
            self.drawing and self.result is not None and \
            self.editor.toPlainText() == self.simulated
        self.view.show_losses(self._losses() if wanted else {})

    def _losses(self) -> dict[str, tuple[str, bool]]:
        """{part: (text, too hot?)}: power, temperature or both. It is the mean
        between T1 and T2, or over the whole time. Of
        several temperatures, the one with the hottest chip or the largest loss."""
        span = self.scope.measured_range() if self.scope.cursors else None
        result, watt, warm = self.result, self.a_losses.isChecked(), self.a_heat.isChecked()
        worst: dict[str, tuple[float, float, float]] = {}
        for signal in result.signals:
            if signal.kind != "power" or len(signal.t) < 2:
                continue
            name = signal.base[2:-1]
            watts = mean(*(cut(signal.t, signal.y, *span, False) if span else (signal.t, signal.y)))
            data, air = result.thermal.get(name), result.air(signal.run, name)
            rise = result.rises.get((signal.run, name),
                                    data.rise(max(0.0, watts), air) if data else 0.0)
            if name not in worst or (air + rise, abs(watts)) > (worst[name][0], abs(worst[name][1])):
                worst[name] = air + rise, watts, rise
        found = {}
        for name, (hot, watts, rise) in worst.items():
            data, texts = result.thermal.get(name), []
            own = any(name.lower() in temperatures for temperatures in result.own.values())
            if watt:
                texts.append(f"supplies {si(-watts, 'W', 3)}" if name[0] in "vViI" and watts < 0 else
                             "0 W" if abs(watts) < 1e-9 else si(watts, "W", 3))
            if warm and (own or data and (rise >= 1 or not watt)):
                texts.append(f"{hot:.0f} °C" if hot < 1000 else "> 1000 °C")
            if texts:
                found[name.lower()] = " · ".join(texts), bool(warm and data and hot > data.limit)
        return found

    # -- math -----------------------------------------------------------------
    def edit_math(self, name: str = "") -> None:
        """The dialog for a new math signal, or for the one with this name."""
        if self.result is None:
            self.statusBar().showMessage("Run the simulation first (F5)")
            return
        old = next((f for f in self.formulas if f.name == name), None)
        taken = {s.base.lower() for s in self.result.signals} - ({name.lower()} if old else set())
        dialog = MathDialog(self, self.result, old, taken)
        if dialog.exec_():
            self.set_math(old, dialog.formula())

    def set_math(self, old: Formula | None, new: Formula | None) -> None:
        """Add (old is None), change or delete (new is None) a math signal."""
        if new is None:
            self.formulas.remove(old)
        elif old is None:
            self.formulas.append(new)
        else:
            self.formulas[self.formulas.index(old)] = new
        before = {s.name: s.base for s in self.result.signals if s.kind == "math"}
        problems = add_all(self.formulas, self.result)
        after = [s for s in self.result.signals if s.kind == "math"]
        if old is not None and new is not None:         # it stays where it is on the screen
            for name in [n for n, base in before.items() if base == old.name]:
                other = new.name + name[len(old.name):]
                self.colors.setdefault(other, self.colors[name])
                self.scope.rename(name, other)
                if name in self.shown:
                    self.shown = self.shown - {name} | {other}
        elif new is not None:
            self.shown |= {s.name for s in after if s.base == new.name}
        self._fill_signals()
        for item in self.list.items():
            if new is not None and item.data(0, Qt.UserRole + 2) == new.name:
                self.list.setCurrentItem(item)
                break
        self.dock_plot.show()
        self.dock_signals.raise_()
        self.statusBar().showMessage(" ".join(problems))

    def _list_menu(self, pos) -> None:
        item = self.list.itemAt(pos)
        menu = QMenu(self)
        menu.addAction(self.a_math)
        base = item.data(0, Qt.UserRole + 2) if item is not None else None
        formula = next((f for f in self.formulas if f.name == base), None)
        if formula is not None:
            menu.addAction("Change the Formula...", lambda: self.edit_math(formula.name))
            menu.addAction("Delete", lambda: self.set_math(formula, None))
        menu.exec_(self.list.viewport().mapToGlobal(pos))

    def _list_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if item.data(0, Qt.UserRole + 1) == "math":
            self.edit_math(item.data(0, Qt.UserRole + 2))

    # -- simulation -----------------------------------------------------------
    def run(self) -> None:
        self.stop()
        self.editor.setExtraSelections([])
        self.notes: list[str] = []
        if self.drawing:
            symbols().drawing_folder = symbols().drawing_folder     # symbols added since
            if self.view.document.components and self.view.document.analysis() is None \
                    and not self.edit_analysis():
                return
            try:
                netlist = self.view.document.netlist()
            except NetlistError as exc:
                self.log.setPlainText(f"Error: {exc}")
                self.dock_log.show()
                return
            self.notes = netlist.warnings
            self.editor.setPlainText(netlist.text)
        self.log.setPlainText("Simulating ...")
        folder = str(Path(self.path).parent) if self.path else None
        self.simulated = self.editor.toPlainText()
        self.process = SimulationProcess(self.simulated, folder)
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
                notes = [*self.notes, *value.warnings]
                self.log.setPlainText("\n".join([text, *(f"Warning: {w}" for w in notes)]))
            else:
                self.log.setPlainText("\n".join([f"Error: {value}",
                                                 *(f"Warning: {w}" for w in self.notes)]))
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
            self.plots.set_result(None, self.colors)
            self.scope.set_traces([], 0.0, 0.0)
            self.info.setText("")
            self.view.show_losses({})
            return
        if self.drawing:                        # not what is inside the parts
            result.signals = [s for s in result.signals if "." not in s.base]
            if self.arranged == ("drawing", "maximize"):
                self.arrange()                  # there is something to see in the plot
            if self.dock_plot.isHidden():
                self.dock_plot.show()
                if not self.plot_known:
                    self.place_plot(Qt.BottomDockWidgetArea)
                self._plot_moved()
            self.dock_signals.raise_()
        result.warnings += add_all(self.formulas, result)
        names = {s.name for s in result.signals}
        runs, before = list(result.runs), self.runs_shown
        # the signal of a worst case analysis is what the user wants to see
        asked = result.tolerance.plan.signal.lower() if result.tolerance else ""
        asked = {s.base for s in result.signals if s.base.lower() == asked}
        if self.shown is not None and (
                not self.shown & names if before is None else before != runs):
            # the same signals, if only the values or temperatures are others
            shown = {base_name(name) for name in self.shown}
            if swept(runs) and not swept(before or []):
                # a sweep is new: the same curve many times over helps nobody
                changing = asked or {base for base in shown if _drift(result, base)}
                self.before_sweep = shown - changing if changing else set()
                shown = changing or shown
            elif not swept(runs):
                shown |= self.before_sweep
                self.before_sweep = set()
            self.shown = {s.name for s in result.signals if (s.base or s.name) in shown}
        self.runs_shown = runs
        if not self.shown:
            self.shown = self._first_choice(result)
        wanted = {s.name for s in result.signals if s.base in asked}
        if not wanted & self.shown:
            self.shown |= wanted
        self.info.setText(f"{result.points} points · " + (
            f"{si(result.tstart, 'Hz')} to {si(result.tstop, 'Hz')}" if result.ac
            else si(result.tstop, "s")))
        self._fill_signals()
        self.a_fft.setEnabled(not result.ac)
        self.a_smith.setEnabled(result.ac)
        self._update_losses()
        if self.plot_start is None:
            self.plot_start = self._plot_state()

    def _fill_signals(self) -> None:
        """The signals of the result have changed, or there are other math signals."""
        selected = self.list.currentItem()
        selected = selected.data(0, Qt.UserRole) if selected else None
        for signal in self.result.signals:
            self.colors.setdefault(signal.name, COLORS[len(self.colors) % len(COLORS)])
        if swept(self.result.runs):
            runs = list(self.result.runs)       # from blue to red, in the order of the values
            for signal in self.result.signals:
                self.colors[signal.name] = rainbow(runs.index(signal.run), len(runs))
        self.list.fill(self.result.signals, self.shown, self.colors)
        for item in self.list.items():
            if item.data(0, Qt.UserRole) == selected:
                self.list.setCurrentItem(item)
        self.plots.set_result(self.result, self.colors, self.simulated)
        self._update_traces()

    @staticmethod
    def _first_choice(result: Result) -> set[str]:
        if result.tolerance is not None:
            wanted = result.tolerance.plan.signal.lower()
            return {s.name for s in result.signals if s.base.lower() == wanted}
        chosen = set()
        # only nets with a name, if there are any
        named = [s for s in result.signals if s.kind != "voltage" or
                 not re.fullmatch(r"V\(N\d+\)", s.base)]
        signals = named if any(s.kind == "voltage" for s in named) else result.signals
        runs = max(1, len(result.runs))
        for kind, count in SHOWN_AT_FIRST.items():
            moving = dict.fromkeys(s.base for s in signals
                                   if s.kind == kind and (kind == "logic" or np.ptp(s.y) > 0))
            if runs > 1:                # first what changes with the temperature
                drift = {base: _drift(result, base) for base in moving}
                moving = sorted(moving, key=lambda base: -drift[base])
                if swept(result.runs) and any(drift.values()):
                    moving = [base for base in moving if drift[base]]
            chosen.update(list(moving)[:max(2, count // runs) if count else 0])
        chosen = chosen or {s.base for s in result.signals[:1]}
        return {s.name for s in result.signals if s.base in chosen}

    def _ticked(self, item: QTreeWidgetItem, _column: int) -> None:
        name = item.data(0, Qt.UserRole)
        if name is None or self.shown is None:
            return
        (self.shown.add if item.checkState(0) == Qt.Checked else self.shown.discard)(name)
        self._update_traces()

    def _tick(self, name: str, on: bool) -> None:
        for item in self.list.items():
            if item.data(0, Qt.UserRole) == name:
                item.setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def _picked(self, name: str) -> None:
        """A click on a name in the plot selects the signal in the list."""
        for item in self.list.items():
            if item.data(0, Qt.UserRole) == name:
                self.list.setCurrentItem(item)

    def _dropped(self, name: str, place: tuple) -> None:
        """A signal was dragged from the list into the plot."""
        self.scope.move(name, place)
        self._tick(name, True)

    def _runs_of(self, name: str) -> list[str]:
        """The signals behind a curve over the temperature."""
        return [s.name for s in self.result.signals
                if " ".join(filter(None, signal_and_values(s))) == name]

    def _hide_warm(self, name: str) -> None:
        self.shown -= set(self._runs_of(name))
        self._fill_signals()

    def _dropped_warm(self, name: str, place: tuple) -> None:
        curve = " ".join(filter(None, signal_and_values(self.result[name])))
        self.plots.temperature.scope.move(curve, place)
        self.shown |= set(self._runs_of(curve))
        self._fill_signals()

    def _update_traces(self) -> None:
        traces = [Trace(s, self.colors[s.name]) for s in self.result.signals
                  if s.name in self.shown]
        self.scope.set_traces(traces, self.result.tstart, self.result.tstop, self.result.ac)
        self.plots.temperature.show_signals(self.result, self.shown)

    def _update_properties(self) -> None:
        item = self.list.currentItem()
        name = item.data(0, Qt.UserRole) if item is not None else None
        signal = next((s for s in self.result.signals if s.name == name), None) \
            if name and self.result is not None else None
        scope = self.plots.current
        if scope is self.plots.smith:           # it shares the frequencies
            scope = self.scope
        if scope is self.plots.fft.scope:
            signal = self.plots.fft.shown
        elif scope.temperature and signal is not None:
            key = signal_and_values(signal)
            signal = next((t.signal for t in scope.traces
                           if (t.signal.base, t.signal.run) == key), None)
        self.properties.show_signal(signal, scope)

    # -- help -------------------------------------------------------------------
    def help(self) -> None:
        QMessageBox.information(self, "Mouse and Keys", """<h3>Drawing</h3>
            <table cellspacing="6">
            <tr><td><b>Click · right-click</b></td><td>select · deselect, or end a tool</td></tr>
            <tr><td><b>Right-click on a part</b></td><td>its values, such as the ESR of a
            capacitor or the frequency of a PWM source</td></tr>
            <tr><td><b>Drag</b></td><td>move the selection; from an empty place: select a
            region</td></tr>
            <tr><td><b>Shift + click</b></td><td>add to the selection</td></tr>
            <tr><td><b>R</b></td><td>rotate 90° clockwise</td></tr>
            <tr><td><b>X · Y</b></td><td>flip around the x axis · y axis</td></tr>
            <tr><td><b>Del</b></td><td>delete</td></tr>
            <tr><td><b>Mouse wheel · middle drag</b></td><td>zoom · move the view</td></tr>
            <tr><td><b>W · G · N</b></td><td>wire · ground · net name</td></tr>
            <tr><td><b>Right-click or Esc in a wire</b></td><td>ends it and keeps what you have
            clicked. A wire drawn through a part goes into the part, it does not short
            it</td></tr>
            <tr><td><b>C · L · D</b></td><td>capacitor · inductor · diode, the type last chosen in
            the toolbar</td></tr>
            <tr><td><b>Ctrl+C</b></td><td>copy: every click places a copy of what is selected.
            If nothing is selected, first click a part. Esc or right-click ends it</td></tr>
            <tr><td><b>Ctrl+X</b></td><td>cut: takes the selection off its wires, a click puts it
            down. If nothing is selected, first click a part. Esc or right-click puts it
            back</td></tr>
            <tr><td><b>T · S</b></td><td>comment · netlist command, such as .param</td></tr>
            <tr><td><b>K</b></td><td>couple the selected inductors</td></tr>
            <tr><td><b>Ctrl+E</b></td><td>part editor: draw a part of your own</td></tr>
            <tr><td><b>P</b></td><td>probe: a click on a wire or part shows its voltage or
            current in the plot, Shift + click on a part its power</td></tr>
            <tr><td><b>Double-click</b></td><td>edit a part or text</td></tr></table>
            <h3>Signals</h3><table cellspacing="6">
            <tr><td><b>Mouse wheel</b></td><td>zoom the time around the mouse</td></tr>
            <tr><td><b>Drag a name</b></td><td>move the signal: into the middle of a view, or
            to its edge for a new view. Also from the list of signals</td></tr>
            <tr><td><b>Right-click on a name</b></td><td>own view, remove</td></tr>
            <tr><td><b>Click · Ctrl + click</b></td><td>select a signal · several</td></tr>
            <tr><td><b>Del</b></td><td>remove the selected signals. If none is selected, the
            mouse turns into a red X: click a signal, or an empty place to remove the view or
            the plot. Esc or right-click ends it</td></tr>
            <tr><td><b>Double-click on a title</b></td><td>maximize the drawing or the plot,
            and back</td></tr>
            <tr><td><b>Drag the title "Plot"</b></td><td>move the plot below or beside the
            drawing, or into its own window</td></tr>
            <tr><td><b>Double-click on the numbers of an axis</b></td><td>set its start,
            its end and its ticks</td></tr>
            <tr><td><b>Ctrl + wheel, wheel on the numbers</b></td><td>zoom the axis of a
            view</td></tr>
            <tr><td><b>Shift + wheel, drag</b></td><td>move along the time</td></tr>
            <tr><td><b>Right-drag</b></td><td>zoom to a time range</td></tr>
            <tr><td><b>Double-click, Ctrl+F</b></td><td>show everything</td></tr>
            <tr><td><b>Ctrl+T</b></td><td>cursors T1 / T2, drag them with the mouse</td></tr>
            <tr><td><b>Ctrl+Shift+F</b></td><td>FFT of the selected signal</td></tr>
            <tr><td><b>Ctrl+M</b></td><td>math: a new signal from a formula. Double-click it in the
            list to change it</td></tr>
            <tr><td><b>F5 · Shift+F5 · F6</b></td><td>run · stop · settings of the
            simulation</td></tr>
            <tr><td><b>F7 · F8</b></td><td>parameter sweep · worst case and Monte
            Carlo</td></tr></table>""")

    def about(self) -> None:
        QMessageBox.about(self, "About SimpleSpice", f"""<h3>SimpleSpice {__version__}</h3>
            <p>Analog, logic and mixed-signal circuit simulation.</p>
            <p>Licensed under the GNU General Public License v3.0. The simulation is done by
            <b>ngspice</b> (ngspice.sourceforge.io). Look and screen are based on SimpleCAD
            and SimpleLog.</p>""")

    def closeEvent(self, event) -> None:
        editor = self.part_editor
        if editor is not None and editor.isVisible() and not editor.close() or not self._may_discard():
            event.ignore()
            return
        if self.process is not None:
            self._finish()
        self._save_plot()
        self.arrange()
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state3", self.saveState())
        if self.plot_known:
            self.settings.setValue("plot_state", self.middle.saveState())
        event.accept()


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    desktop.set_identity()
    app = QApplication(sys.argv)
    desktop.show_errors()
    app.setStyle("Fusion")
    apply_dark_theme(app)
    if platform.system() == "Windows":
        app._title_bar_filter = _DarkTitleBarFilter(app)
        app.installEventFilter(app._title_bar_filter)
    window = MainWindow()
    window.show()
    if sys.argv[1:2] == [desktop.CHECK]:        # --check FOLDER, for a built program
        return desktop.check(window, Path(sys.argv[2] if len(sys.argv) > 2 else "check"))
    if len(sys.argv) > 1:
        window.open(sys.argv[1])
    return app.exec_()
