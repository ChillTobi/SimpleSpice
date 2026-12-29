"""The two screens beside the drawing: the simulated signals, and the FFT of one of them."""

from __future__ import annotations

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .scope import SCALES, ScopeView, Trace
from .simulate import Result, Signal
from .spectrum import WINDOWS, spectrum
from .temperature import over_temperature, run_temperature, signal_and_values, temperature_curves
from .theme import COLORS, rainbow

VIEWS = (("Magnitude and phase", "magnitude", True), ("Magnitude", "magnitude", False),
         ("Real part", "real", False), ("Imaginary part", "imaginary", False))
MEASURED = (("At the end", "end"), ("Mean", "mean"), ("RMS", "rms"), ("Minimum", "min"),
            ("Maximum", "max"), ("Peak to peak", "pkpk"))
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
        self._temperatures: list[str] = []      # the runs of the last result
        self.scope.view_changed.connect(self.changed)
        self.fft.scope.view_changed.connect(self.changed)
        self.temperature.scope.view_changed.connect(self.changed)
        self.currentChanged.connect(self.changed)

    @property
    def current(self) -> ScopeView:
        return (self.scope, self.fft.scope, self.temperature.scope)[max(0, self.currentIndex())]

    @property
    def screens(self) -> tuple[ScopeView, ScopeView, ScopeView]:
        return self.scope, self.fft.scope, self.temperature.scope

    def state(self) -> dict:
        return {"axes": self.bar.state(), "plot": self.scope.state(), "fft": self.fft.state(),
                "temperature": self.temperature.state()}

    def restore(self, state: dict | None) -> None:
        """The settings from a file, before the results come; None: the usual ones."""
        self.scope.reset_views()
        self.bar.restore(state and state["axes"], bool(state and state["plot"]["frequency"]))
        if state:
            self.scope.restore(state["plot"])
        self.fft.restore(state and state["fft"])
        self.temperature.restore(state and state.get("temperature"))    # not in older files
        self._temperatures = []

    def set_result(self, result: Result | None, colors: dict[str, str]) -> None:
        ac = result is not None and result.ac
        if result is not None and ac != self.bar.frequency:
            self.bar.set_frequency(ac)
        self.setTabEnabled(1, not ac)
        self.math.setEnabled(result is not None)
        if ac:
            self.setCurrentIndex(0)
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
