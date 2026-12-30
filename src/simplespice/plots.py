"""The two screens beside the drawing: the simulated signals, and the FFT of one of them."""

from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .plotfile import positive
from .scope import SCALES, ScopeView, Trace
from .simulate import Result, Signal
from .smith import GRIDS, SmithChart, curves, suggestion
from .spectrum import WINDOWS, spectrum
from .temperature import over_temperature, run_temperature, signal_and_values, temperature_curves
from .theme import COLORS, rainbow
from .tolerancepage import TolerancePage
from .units import si_number

VIEWS = (("Magnitude and phase", "magnitude", True), ("Magnitude", "magnitude", False),
         ("Real part", "real", False), ("Imaginary part", "imaginary", False))
MEASURED = (("At the end", "end"), ("Mean", "mean"), ("RMS", "rms"), ("Minimum", "min"),
            ("Maximum", "max"), ("Peak to peak", "pkpk"))
FREQUENCIES = ("All", "Visible in Signals")
RANGES = ("Whole time", "Visible time", "Between T1 and T2")


def _choice(entries, tip: str) -> QComboBox:
    combo = QComboBox()
    combo.addItems(list(entries))
    combo.setToolTip(tip)
    return combo


def _span(choice: QComboBox, source: ScopeView, result: Result) -> tuple[float, float]:
    """The times that are chosen with one of RANGES."""
    if choice.currentIndex() == 2 and source.cursors is not None:
        return min(source.cursors), max(source.cursors)
    if choice.currentIndex():
        return source.t0, source.t1
    return result.tstart, result.tstop


class Row(QWidget):
    """Choices with their labels in one line. It never makes the window wider."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumWidth(1)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(8, 3, 8, 0)
        self.row.addStretch(1)

    def add(self, text: str, combo: QComboBox, chosen) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("color: #aab2bd;")
        self.row.addWidget(label)
        self.row.addWidget(combo)
        combo.activated.connect(chosen)
        return label


class AxisBar(Row):
    """Linear or logarithmic axes, and what is shown of complex values. The choice is kept
    for times and for frequencies."""

    def __init__(self, scope: ScopeView, frequency: bool) -> None:
        super().__init__()
        self.scope = scope
        # {frequency axis?: (logarithmic x, scale of y, index in VIEWS)}
        self.defaults = {False: (0, "linear", 0), True: (1, "dB", 1 if frequency else 0)}
        self.choices = dict(self.defaults)
        self.x = _choice(("Linear", "Log"), "Horizontal axis")
        self.y = _choice((), "Vertical axis")
        self.view = _choice((title for title, *_ in VIEWS), "What is shown of an AC signal")
        self.view_label = self.add("Show:", self.view, self._chosen)
        self.add("X:", self.x, self._chosen)
        self.add("Y:", self.y, self._chosen)
        self.set_frequency(frequency)

    def set_frequency(self, on: bool) -> None:
        self.frequency = on
        log_x, scale, view = self.choices[on]
        self.y.clear()
        for name in SCALES if on else SCALES[:2]:
            self.y.addItem({"linear": "Linear", "log": "Log"}.get(name, name), name)
        self.x.setCurrentIndex(log_x)
        self.y.setCurrentIndex(self.y.findData(scale))
        self.view.setCurrentIndex(view)
        self.view.setVisible(on)
        self.view_label.setVisible(on)
        self._apply()

    def state(self) -> dict:
        return {"time": self.choices[False], "frequency": self.choices[True]}

    def restore(self, state: dict | None, frequency: bool) -> None:
        """The choices from a file; None: the usual ones."""
        choices = dict(self.defaults)
        for on, name in ((False, "time"), (True, "frequency")) if state else ():
            log_x, scale, view = state[name]
            if scale not in (SCALES if on else SCALES[:2]) or view not in range(len(VIEWS)):
                raise ValueError(f"no such axis: {state[name]}")
            choices[on] = int(bool(log_x)), scale, view
        self.choices = choices
        self.set_frequency(frequency)

    def set_choice(self, log_x: bool, scale: str) -> None:
        self.x.setCurrentIndex(int(log_x))
        self.y.setCurrentIndex(self.y.findData(scale))
        self._chosen()

    def _chosen(self) -> None:
        self.choices[self.frequency] = (self.x.currentIndex(), self.y.currentData(),
                                        self.view.currentIndex())
        self._apply()

    def _apply(self) -> None:
        log_x, scale, view = self.choices[self.frequency]
        _, part, phase = VIEWS[view]
        self.scope.set_axes(bool(log_x), scale, part, phase)


class SpectrumPage(QWidget):
    def __init__(self, source: ScopeView) -> None:
        super().__init__()
        self.source = source                    # its visible time and cursors can be the range
        self.result: Result | None = None
        self.colors: dict[str, str] = {}
        self.scope = ScopeView()
        self.scope.decades = 7
        self.scope.frequency = True
        self.scope.hint = "Run a simulation, then choose a signal"
        self.bar = AxisBar(self.scope, True)
        self.signal = _choice((), "The signal whose spectrum is shown")
        self.window = _choice(WINDOWS, "Hann suits most signals. Flat top shows the height of a peak "
                                       "exactly, Blackman-Harris small peaks beside large ones. None "
                                       "needs a time of whole periods.")
        self.range = _choice(RANGES, "The part of the signal that is used")
        choices = Row()
        choices.add("Signal:", self.signal, self.refresh)
        choices.add("Window:", self.window, self.refresh)
        choices.add("Time:", self.range, self.refresh)
        self.signal.setMinimumContentsLength(10)
        self.signal.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        box.addWidget(choices)
        box.addWidget(self.bar)
        box.addWidget(self.scope, 1)
        source.view_changed.connect(self._source_moved)
        self.scope.dropped.connect(self._dropped)
        self.scope.hide_requested.connect(self._removed)
        self.shown: Signal | None = None
        self._last: tuple | None = None
        self._wanted = ""               # the signal from a file, until there is a result

    def state(self) -> dict:
        return {"signal": self.signal.currentText() or self._wanted,
                "window": self.window.currentText(), "time": self.range.currentIndex(),
                "axes": self.bar.state(), "plot": self.scope.state()}

    def restore(self, state: dict | None) -> None:
        self.scope.reset_views()
        self.bar.restore(state and state["axes"], True)
        window = self.window.findText(state["window"]) if state else 0
        time = state["time"] if state else 0
        if window < 0 or time not in range(len(RANGES)):
            raise ValueError("no such window or time")
        self.window.setCurrentIndex(window)
        self.range.setCurrentIndex(time)
        self._wanted = str(state["signal"]) if state else ""
        if state:
            self.scope.restore(state["plot"])

    def set_result(self, result: Result | None, colors: dict[str, str]) -> None:
        chosen = self._wanted or self.signal.currentText()
        self.result, self.colors, self._last = result, colors, None
        self.signal.clear()
        if result is not None and not result.ac:
            self.signal.addItems([s.name for s in result.signals if s.kind != "logic"])
            self.signal.setCurrentIndex(max(0, self.signal.findText(chosen)))
            self._wanted = ""
        if self.isVisible():
            self.refresh()

    def choose(self, name: str) -> None:
        if (at := self.signal.findText(name)) >= 0:
            self.signal.setCurrentIndex(at)

    def _dropped(self, name: str, _place: object) -> None:
        self.choose(name)
        self.refresh()

    def _removed(self, _name: str) -> None:
        self.signal.setCurrentIndex(-1)
        self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def _source_moved(self) -> None:
        if self.isVisible() and self.range.currentIndex():
            self.refresh()

    def span(self) -> tuple[float, float]:
        return _span(self.range, self.source, self.result)

    def refresh(self) -> None:
        name = self.signal.currentText()
        if self.result is None or not name:
            self.shown = self._last = None
            self.scope.set_traces([], 0.0, 0.0, True)
            return
        job = (name, *self.span(), self.window.currentText())
        if job == self._last:
            return
        self._last = job
        try:
            self.shown = spectrum(self.result[name], *job[1:])
        except ValueError:
            self.shown = None
            self.scope.set_traces([], 0.0, 0.0, True)
            return
        self.scope.set_traces([Trace(self.shown, self.colors[name])], 0.0,
                              float(self.shown.t[-1]), True)


class TemperaturePage(QWidget):
    """One value of every shown signal over the temperature, if there are several of them."""

    def __init__(self, source: ScopeView) -> None:
        super().__init__()
        self.source = source                    # its visible time and cursors can be the range
        self.result: Result | None = None
        self.names: set[str] = set()            # the signals that are shown, with their runs
        self.colors: dict[str, str] = {}
        self.scope = ScopeView()
        self.scope.temperature = True
        self.scope.hint = "Tick a signal in the list"
        self.value = _choice((title for title, _ in MEASURED),
                             "The value of every signal that is drawn. Logic signals: always at "
                             "the end")
        self.range = _choice(RANGES, "The part of the time that is used")
        self.y = _choice(("Linear", "Log"), "Vertical axis")
        choices = Row()
        choices.add("Value:", self.value, self.refresh)
        choices.add("Time:", self.range, self.refresh)
        choices.add("Y:", self.y, self._scaled)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        box.addWidget(choices)
        box.addWidget(self.scope, 1)
        source.view_changed.connect(self._source_moved)

    def state(self) -> dict:
        return {"value": MEASURED[self.value.currentIndex()][1], "time": self.range.currentIndex(),
                "log": bool(self.y.currentIndex()), "plot": self.scope.state()}

    def restore(self, state: dict | None) -> None:
        self.scope.reset_views()
        value = [key for _, key in MEASURED].index(state["value"]) if state else 0
        time = state["time"] if state else 0
        if time not in range(len(RANGES)):
            raise ValueError("no such time")
        self.value.setCurrentIndex(value)
        self.range.setCurrentIndex(time)
        self.y.setCurrentIndex(int(bool(state and state["log"])))
        self._scaled()
        if state:
            self.scope.restore(state["plot"])

    def _scaled(self) -> None:
        self.scope.set_axes(scale=SCALES[self.y.currentIndex()])

    def show_signals(self, result: Result | None, names: set[str]) -> None:
        self.result, self.names = result, set(names)
        self.refresh()

    def _source_moved(self) -> None:
        if self.range.currentIndex():
            self.refresh()

    def refresh(self) -> None:
        result = self.result
        if result is None or not over_temperature(result):
            self.scope.set_traces([], 0.0, 0.0)
            return
        span = _span(self.range, self.source, result)
        value = MEASURED[self.value.currentIndex()][1]
        wanted = {signal_and_values(s) for s in result.signals if s.name in self.names}
        signals = [s for s in temperature_curves(result, value, *span) if (s.base, s.run) in wanted]
        values = list(dict.fromkeys(signal_and_values(s)[1] for s in result.signals))
        for signal in signals:
            if signal.run:              # from blue to red, as in the other tab
                self.colors[signal.name] = rainbow(values.index(signal.run), len(values))
            else:
                self.colors.setdefault(signal.name, COLORS[len(self.colors) % len(COLORS)])
        ends = [t for name in result.runs if (t := run_temperature(name)) is not None]
        self.scope.set_traces([Trace(s, self.colors[s.name]) for s in signals],
                              min(ends), max(ends))


class SmithPage(QWidget):
    """An impedance of the circuit in the Smith chart, after an AC analysis."""

    TRACE = "S11"
    math_wanted = pyqtSignal(str, str)          # a math signal to be made: name, formula

    def __init__(self, source: ScopeView) -> None:
        super().__init__()
        self.source = source                    # has the visible frequencies and the cursors
        self.result: Result | None = None
        self.netlist = ""
        self.chart = SmithChart()
        self.voltage = _choice((), "The voltage at the connection whose impedance is shown")
        self.current = _choice((), "The current into this connection. With a minus: the current of a "
                                   "voltage source, which counts into its + pin")
        for combo in (self.voltage, self.current):
            combo.setMinimumContentsLength(8)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.z0 = QLineEdit("50")
        self.z0.setToolTip("The reference impedance in Ω: the middle of the chart")
        self.z0.setFixedWidth(60)
        self.z0.editingFinished.connect(self._entered)
        self.grid = _choice(GRIDS, "The lines of the chart")
        self.limit = _choice(("None", "1.5", "2", "3"), "A circle: inside, the match is better than "
                                                        "this VSWR")
        self.range = _choice(FREQUENCIES, "The part of the curve that is drawn")
        first, second = Row(), Row()
        first.add("Impedance = Voltage:", self.voltage, self.refresh)
        first.add("/ Current:", self.current, self.refresh)
        label = QLabel("Z0 (Ω):")
        label.setStyleSheet("color: #aab2bd;")
        first.row.addWidget(label)
        first.row.addWidget(self.z0)
        self.trace = QPushButton("S11 over Frequency")
        self.trace.setToolTip("Show the reflection as a curve in dB, in the tab Signals")
        self.trace.clicked.connect(self._make_trace)
        second.row.insertWidget(0, self.trace)
        second.add("Lines:", self.grid, self.refresh)
        second.add("VSWR circle:", self.limit, self.refresh)
        second.add("Frequency:", self.range, self.refresh)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        box.addWidget(first)
        box.addWidget(second)
        box.addWidget(self.chart, 1)
        source.view_changed.connect(self.refresh)
        self.chart.moved.connect(self._cursor_moved)
        self._wanted: tuple[str, str] | None = None     # from a file, until there is a result

    def state(self) -> dict:
        voltage, current = self._wanted or (self.voltage.currentText(), self.current.currentText())
        return {"voltage": voltage, "current": current, "z0": self.chart.z0,
                "lines": self.grid.currentIndex(), "vswr": self.limit.currentIndex(),
                "frequency": self.range.currentIndex()}

    def restore(self, state: dict | None) -> None:
        entry = state or {"voltage": "", "current": "", "z0": 50.0, "lines": 0, "vswr": 0,
                          "frequency": 0}
        z0 = positive(entry["z0"])
        choices = (self.grid, "lines"), (self.limit, "vswr"), (self.range, "frequency")
        if any(entry[key] not in range(combo.count()) for combo, key in choices):
            raise ValueError("no such choice")
        for combo, key in choices:
            combo.setCurrentIndex(entry[key])
        self.chart.z0 = z0
        self.z0.setText(f"{z0:g}")
        self.voltage.clear()
        self.current.clear()
        self._wanted = (str(entry["voltage"]), str(entry["current"])) if entry["voltage"] else None
        self.chart.fit()

    def set_result(self, result: Result | None, netlist: str) -> None:
        """Keep what was chosen; at first, the source with an AC value."""
        if result is None or not result.ac:
            self.result = None
            self.refresh()
            return
        self.result = result
        chosen = self._wanted or (self.voltage.currentText(), self.current.currentText())
        self._wanted = None
        volts = dict.fromkeys(s.base for s in result.signals if s.kind == "voltage" or
                              s.kind == "math" and s.unit == "V")
        amps = dict.fromkeys(s.base for s in result.signals if s.kind == "current" or
                             s.kind == "math" and s.unit == "A")
        usual = suggestion(netlist, self.chart.z0) or ("", "")
        for combo, names, name, other in (
                (self.voltage, list(volts), chosen[0], usual[0]),
                (self.current, [sign + n for n in amps for sign in ("", "-")], chosen[1], usual[1])):
            combo.clear()
            combo.addItems(names)
            at = combo.findText(name) if name else -1
            combo.setCurrentIndex(max(0, at if at >= 0 else combo.findText(other, Qt.MatchFixedString)))
        self.refresh()

    def _entered(self) -> None:
        try:
            self.chart.z0 = positive(si_number(self.z0.text(), "Ω"))
        except ValueError:
            self.z0.setText(f"{self.chart.z0:g}")       # as it was
        self.refresh()

    def refresh(self, *_) -> None:
        chart = self.chart
        chart.curves, chart.cursors = [], self.source.cursors
        chart.grid = self.grid.currentText()
        chart.limit = float(self.limit.currentText()) if self.limit.currentIndex() else 0.0
        chart.hint = "The Smith chart needs an AC analysis (F6) with an AC value at a source"
        self.trace.setEnabled(False)
        if self.result is not None:
            voltage, current = self.voltage.currentText(), self.current.currentText()
            chart.title = f"Z = {voltage} / {current}"
            chart.hint = "Choose a voltage and a current"
            found = curves(self.result, voltage, current, chart.z0)
            first, last = self.source.t0, self.source.t1
            for curve in found if self.range.currentIndex() else ():
                inside = (curve.f >= first * (1 - 1e-9)) & (curve.f <= last * (1 + 1e-9))
                curve.f, curve.z, curve.gamma = (v[inside] for v in (curve.f, curve.z, curve.gamma))
            chart.curves = [c for c in found if len(c.f)]
            self.trace.setEnabled(bool(chart.curves))
        chart.update()

    def _cursor_moved(self, which: int, f: float) -> None:
        self.source.cursors[which] = f
        self.source.view_changed.emit()
        self.source.update()

    def _make_trace(self) -> None:
        z, z0 = f"{self.voltage.currentText()}/({self.current.currentText()})", f"{self.chart.z0:g}"
        self.math_wanted.emit(self.TRACE, f"({z}-{z0})/({z}+{z0})")

    # what the window wants from every screen
    @property
    def cursors(self) -> list[float] | None:
        return self.source.cursors

    def set_cursors(self, on: bool) -> None:
        self.source.set_cursors(on)

    def zoom(self, factor: float) -> None:
        self.chart.zoom(factor)

    def fit(self) -> None:
        self.chart.fit()


class Plots(QTabWidget):
    """The screens as tabs. ``changed``: another screen, its visible part, or its cursors."""

    changed = pyqtSignal()
    math_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setDocumentMode(True)
        self.scope = ScopeView()
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        self.bar = AxisBar(self.scope, False)
        for at, (text, on, tip) in enumerate((
                ("Split", True, "A view for every signal. Or drag the names from view to view"),
                ("Join", False, "One view for the voltages and one for the currents"))):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(lambda _c=False, on=on: self.scope.split_views(on))
            self.bar.row.insertWidget(at, button)
        self.math = QPushButton("Math...")
        self.math.setToolTip("A new signal from a formula, such as V(in)-V(out)")
        self.math.clicked.connect(lambda: self.math_requested.emit())
        self.math.setEnabled(False)
        self.bar.row.insertWidget(2, self.math)
        box.addWidget(self.bar)
        box.addWidget(self.scope, 1)
        self.fft = SpectrumPage(self.scope)
        self.addTab(page, "Signals")
        self.addTab(self.fft, "FFT")
        self.temperature = TemperaturePage(self.scope)
        self.addTab(self.temperature, "Temperature")
        self.setTabToolTip(2, "The signals over the temperature, after a simulation over time with "
                              "several temperatures")
        self.setTabEnabled(2, False)
        self.smith = SmithPage(self.scope)
        self.addTab(self.smith, "Smith Chart")
        self.setTabToolTip(3, "An impedance in the Smith chart, after an AC analysis")
        self.setTabEnabled(3, False)
        self.tolerance = TolerancePage()
        self.addTab(self.tolerance, "Worst Case")
        self.setTabToolTip(4, "What the tolerances do to a signal, after a worst case or Monte Carlo "
                              "analysis (F8)")
        self.setTabEnabled(4, False)
        self._question = ""                     # the last analysis with tolerances
        self._temperatures: list[str] = []      # the runs of the last result
        self.scope.view_changed.connect(self.changed)
        self.fft.scope.view_changed.connect(self.changed)
        self.temperature.scope.view_changed.connect(self.changed)
        self.currentChanged.connect(self.changed)

    @property
    def current(self) -> ScopeView | SmithPage:
        return (self.scope, self.fft.scope, self.temperature.scope,
                self.smith, self.scope)[max(0, self.currentIndex())]

    @property
    def screens(self) -> tuple[ScopeView, ScopeView, ScopeView]:
        return self.scope, self.fft.scope, self.temperature.scope

    def state(self) -> dict:
        return {"axes": self.bar.state(), "plot": self.scope.state(), "fft": self.fft.state(),
                "temperature": self.temperature.state(),
                "smith": self.smith.state()}

    def restore(self, state: dict | None) -> None:
        """The settings from a file, before the results come; None: the usual ones."""
        self.scope.reset_views()
        self.bar.restore(state and state["axes"], bool(state and state["plot"]["frequency"]))
        if state:
            self.scope.restore(state["plot"])
        self.fft.restore(state and state["fft"])
        self.temperature.restore(state and state.get("temperature"))    # not in older files
        self.smith.restore(state and state.get("smith"))
        self._temperatures = []

    def set_result(self, result: Result | None, colors: dict[str, str],
                   netlist: str = "") -> None:
        ac = result is not None and result.ac
        if result is not None and ac != self.bar.frequency:
            self.bar.set_frequency(ac)
        if self.currentIndex() == (1 if ac else 3):     # before Qt chooses another tab
            self.setCurrentIndex(0)
        self.setTabEnabled(1, not ac)
        self.setTabEnabled(3, ac)
        self.smith.set_result(result, netlist)
        self.math.setEnabled(result is not None)
        self.fft.set_result(result, colors)
        warm = result is not None and over_temperature(result)
        runs = list(result.runs) if warm else []
        if not warm and self.currentIndex() == 2:       # before Qt chooses another tab
            self.setCurrentIndex(0)
        self.setTabEnabled(2, warm)
        if warm and runs != self._temperatures:         # new temperatures: that is the question
            self.setCurrentIndex(2)
        if result is not None:
            self._temperatures = runs
        report = result.tolerance if result is not None else None
        if report is None and self.currentIndex() == 4:
            self.setCurrentIndex(0)
        self.setTabEnabled(4, report is not None)
        self.tolerance.set_report(report)
        if report is not None:
            self.setTabText(4, "Monte Carlo" if report.plan.random else "Worst Case")
            if report.plan.line() != self._question:
                self.setCurrentIndex(4)
        if result is not None:
            self._question = report.plan.line() if report else ""
