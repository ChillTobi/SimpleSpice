"""The settings of the plot are kept with the circuit."""

import json

import pytest
from test_app import finish, tick, window  # noqa: F401

from simplespice import app as app_module
from simplespice.plotfile import plot_file

TRAN = "t\nV1 a 0 SINE(0 5 1k) AC 1\nR1 a b 1k\nC1 b 0 100n\n.tran 5m\n.end\n"
AC = TRAN.replace(".tran 5m", ".ac dec 20 10 1Meg")


def run(window):  # noqa: F811
    window.run()
    finish(window)
    assert window.result is not None, window.log.toPlainText()


def reopen(window, path):  # noqa: F811
    window.new()
    assert window.scope.views == [] and window.plots.bar.choices == window.plots.bar.defaults
    window.open(path)
    run(window)


@pytest.fixture
def circuit(logic_sim, window, tmp_path):  # noqa: F811
    path = tmp_path / "filter.net"
    path.write_text(TRAN)
    window.open(str(path))
    run(window)
    return str(path)


def test_nothing_is_written_without_a_change(window, circuit):  # noqa: F811
    window.save()
    window.new()
    assert not plot_file(circuit).exists()


def test_views_and_axes_return(window, circuit):  # noqa: F811
    scope = window.scope
    tick(window, "I(R1)", True)
    tick(window, "V(a)", False)
    scope.move("I(R1)", ("into", 0))
    scope.set_range(0, "A", -0.01, 0.02)
    scope.set_time(1e-3, 3e-3)
    fft = window.plots.fft
    fft.choose("I(C1)")
    fft.window.setCurrentIndex(2)
    fft.bar.set_choice(False, "log")
    window.plots.setCurrentIndex(1)
    fft.scope.set_time(0, 5e3)
    fft.scope.set_step(-1, "", 1e3)
    scope.set_step(0, "V", 2.5)
    scope.set_step(-1, "", 5e-4)
    window.save()
    assert json.loads(plot_file(circuit).read_text())["version"] == 1

    reopen(window, circuit)
    assert window.shown == {"V(b)", "I(R1)"}
    assert scope.views[0][-1] == "I(R1)" and scope.views[0].ranges == {"A": (-0.01, 0.02)}
    assert [(p.unit, p.second) for p in scope.layout_panes()[0]] == [("V", False), ("A", True)]
    assert (scope.t0, scope.t1) == pytest.approx((1e-3, 3e-3))
    assert fft.signal.currentText() == "I(C1)" and fft.window.currentIndex() == 2
    assert fft.bar.choices[True][:2] == (0, "log")
    assert scope.views[0].steps == {"V": 2.5} and scope.step == 5e-4
    window.plots.setCurrentIndex(1)
    assert fft.scope.t1 == pytest.approx(5e3) and fft.scope.step == 1e3

    window.new()                                # the FFT was not looked at: it stays as it was
    window.open(circuit)
    window.plots.setCurrentIndex(0)
    run(window)
    scope.split_views(True)
    reopen(window, circuit)
    window.plots.setCurrentIndex(1)
    assert scope.separate and fft.scope.t1 == pytest.approx(5e3)


def test_saved_without_a_question_when_the_circuit_is_left(window, circuit):  # noqa: F811
    window.scope.split_views(True)
    window.plots.bar.set_choice(False, "log")
    assert not window.modified
    reopen(window, circuit)
    assert window.scope.separate and len(window.scope.views) == 2
    assert window.scope.scale == "log" and window.plots.bar.y.currentText() == "Log"
    window.scope.split_views(False)
    window.close()
    assert json.loads(plot_file(circuit).read_text())["plot"]["separate"] is False


def test_ac_analysis(logic_sim, window, tmp_path):  # noqa: F811
    path = tmp_path / "ac.net"
    path.write_text(AC)
    window.open(str(path))
    run(window)
    scope = window.scope
    scope.set_range(0, "V", -60, 10)
    scope.set_range(-1, "°", -100, 20)
    scope.set_time(100, 1e5)
    reopen(window, str(path))
    assert scope.views[0].ranges == {"V": (-60, 10)} and scope.phase_view.ranges
    assert (scope.t0, scope.t1) == pytest.approx((100, 1e5))
    window.editor.setPlainText(TRAN)            # dB and Hz do not fit to a run over time
    run(window)
    assert not scope.views[0].ranges and scope.shows_everything


def test_save_as_takes_the_settings_along(window, circuit, tmp_path):  # noqa: F811
    window.scope.split_views(True)
    window.save()
    for name, ran in (("two.net", True), ("three.net", False)):
        if not ran:
            window.open(circuit)
        assert window._write(str(tmp_path / name))
        assert plot_file(str(tmp_path / name)).read_text() == plot_file(circuit).read_text()


@pytest.mark.parametrize("text", [
    "", "{", "[]", "{}", '{"version": 1}', '{"version": 9}',
    '{"version": 1, "shown": [], "axes": 5, "plot": {"frequency": 0}, "fft": {}}'])
def test_a_broken_file_does_no_harm(window, circuit, text):  # noqa: F811
    window.new()
    plot_file(circuit).write_text(text)
    window.open(circuit)
    assert "could not be read" in window.statusBar().currentMessage()
    run(window)
    assert window.scope.traces and window.shown == {"V(a)", "V(b)"}


def test_wrong_ranges_are_not_used(window, circuit):  # noqa: F811
    window.scope.set_range(0, "V", -1, 1)
    window.save()
    good = plot_file(circuit).read_text()
    for low in ("NaN", "2", '"x"', "-Infinity"):
        window.new()
        text = good.replace("-1", low, 1)
        assert text != good
        plot_file(circuit).write_text(text)
        window.open(circuit)
        run(window)
        assert not window.scope.views[0].ranges


def test_drawing(logic_sim, window, tmp_path):  # noqa: F811
    window.open_example(app_module.EXAMPLES / "lm317_regulator.asc")
    finish(window)
    path = str(tmp_path / "supply.asc")
    window._write(path)
    window.scope.split_views(True)
    window.save()
    before = (tmp_path / "supply.asc").read_text()
    assert "views" not in before
    count = len(window.scope.views)
    reopen(window, path)
    assert window.scope.separate and len(window.scope.views) == count


def test_files_without_ticks(window, circuit):  # noqa: F811
    window.scope.set_range(0, "V", -1, 1)
    window.save()
    state = json.loads(plot_file(circuit).read_text())

    def strip(value):
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k not in ("ticks", "phase_ticks")}
        return [strip(v) for v in value] if isinstance(value, list) else value
    window.new()
    plot_file(circuit).write_text(json.dumps(strip(state)))
    window.open(circuit)
    run(window)
    assert window.scope.views[0].ranges == {"V": (-1, 1)} and window.scope.step is None


def test_an_example_comes_with_its_plot(window, tmp_path):  # noqa: F811
    path = app_module.EXAMPLES / "dac_sawtooth.asc"
    before = plot_file(str(path)).read_text()
    window.open_example(path)
    finish(window)
    assert window.shown == {"V(out)"} and window.path is None
    assert window.plot_saved["shown"] == ["V(out)"]
    assert plot_file(str(path)).read_text() == before
    # it is saved with a copy of the example, and the next circuit starts as usual
    copy = str(tmp_path / "mine.asc")
    assert window._write(copy)
    assert json.loads(plot_file(copy).read_text())["shown"] == ["V(out)"]
    window.open_example(app_module.EXAMPLES / "lm317_regulator.asc")
    finish(window)
    assert window.plot_saved is None
