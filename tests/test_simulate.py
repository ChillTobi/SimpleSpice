"""The simulation in its own process."""

import time

import numpy as np
import pytest

from simplespice.library import library
from simplespice.logic import NetlistError
from simplespice.simulate import SimulationProcess, simulate

RC = "rc\nV1 a 0 PULSE(0 1 0 1n 1n 1 2)\nR1 a b 1k\nC1 b 0 1u\n.tran {}\n.end"


def wait(process, seconds=30):
    messages = []
    end = time.time() + seconds
    while time.time() < end:
        message = process.poll()
        if message is None:
            time.sleep(0.01)
            continue
        messages.append(message)
        if message[0] != "progress":
            return messages
    pytest.fail("no result")


def test_result(logic_sim):
    process = SimulationProcess(RC.format("5m"))
    kind, result = wait(process)[-1]
    process.stop()
    assert kind == "done", result
    assert result["V(b)"].y[-1] == pytest.approx(1, abs=0.01)


def test_error_text(logic_sim):
    process = SimulationProcess("t\nA1 a 0 0 0 0 0 q 0 NAND\n.tran 1m\n.end")
    kind, text = wait(process)[-1]
    process.stop()
    assert kind == "error" and "NAND" in text


def test_include_is_relative_to_the_netlist(logic_sim, tmp_path):
    (tmp_path / "part.inc").write_text("R1 a 0 2\n")
    process = SimulationProcess("t\nV1 a 0 1\n.include part.inc\n.tran 1u\n.end", str(tmp_path))
    kind, result = wait(process)[-1]
    process.stop()
    assert kind == "done", result
    assert result["I(V1)"].y[-1] == pytest.approx(-0.5)


def test_a_long_run_reports_progress_and_can_be_stopped(logic_sim):
    process = SimulationProcess(RC.format("1u 30"))     # ngspice asks for 1.3 GB, but does not use it
    end = time.time() + 30
    message = None
    while message is None and time.time() < end:
        message = process.poll()
        time.sleep(0.01)
    assert message is not None and message[0] == "progress"
    started = time.time()
    process.stop()
    assert time.time() - started < 5
    assert not process._process.is_alive()


@pytest.mark.parametrize("stop", ["100n", "200n", "300n", "1u", "1.3u", "70n"])
@pytest.mark.parametrize("step", ["", "0 1n", "0 7.7n"])
@pytest.mark.parametrize("wave", ["PULSE(0 1 100n 100n 100n 1 2)", "PULSE(0 1 0 1n 1n 50n 100n)"])
def test_runs_that_end_on_a_corner(logic_sim, wave, stop, step):
    s = simulate(f"t\nI1 0 a {wave}\nR1 a 0 1\n.tran 0 {stop} {step}\n.end")
    assert s.signals[0].t[-1] == pytest.approx(s.tstop, rel=1e-12)


def at(result, name, frequency):
    signal = result[name]
    return signal.y[np.argmin(abs(signal.t - frequency))]


def test_ac_analysis(logic_sim):
    """A low-pass with its corner at 1 kHz."""
    result = simulate("t\nV1 a 0 SINE(0 1 1k) AC 1\nR1 a b 1k\nC1 b 0 159.155n\n"
                      ".ac dec 10 10 100k\n.end")
    assert result.ac and (result.tstart, result.tstop) == pytest.approx((10, 1e5))
    assert at(result, "V(b)", 1000) == pytest.approx(0.5 - 0.5j, abs=1e-3)
    assert at(result, "I(R1)", 1000) == pytest.approx(0.5e-3 + 0.5e-3j, abs=1e-6)
    assert at(result, "I(C1)", 1000) == pytest.approx(at(result, "I(R1)", 1000))
    assert not result.warnings


def test_ac_of_an_amplifier_and_of_parasitics(logic_sim):
    result = simulate("t\nV1 b 0 0.65 AC 1m\nV2 c 0 5\nRc c d 1k\nQ1 d b 0 n\n.model n NPN(Bf=200)\n"
                      "C1 b 0 1u Rser=10 Lser=1n\n.ac dec 10 10 100k\n.end")
    current, voltage = at(result, "Ic(Q1)", 1000), at(result, "V(d)", 1000)
    assert voltage == pytest.approx(-1000 * current, rel=1e-3) and current.real > 0
    assert at(result, "I(C1)", 1e5) == pytest.approx(1e-3 / (10 + 1 / (2j * np.pi * 0.1)), rel=1e-2)
    assert not any("ssx" in s.name for s in result.signals)


@pytest.mark.parametrize("circuit, text", [
    ("V1 a 0 1\nR1 a 0 50", "no source has an AC value"),
    ("V1 a 0 3 AC 1\nA1 a 0 0 0 0 0 q 0 BUF Vhigh=5\nR1 q 0 1k", "Logic parts hold their level")])
def test_ac_warnings(logic_sim, circuit, text):
    result = simulate(f"t\n{circuit}\n.ac dec 10 10 100k\n.end")
    assert text in result.warnings[0]


@pytest.mark.parametrize("line, text", [
    (".ac list 10", "needs dec, oct or lin"), (".ac dec 10 0 1k", "above zero"),
    (".ac dec 1.5 1 1k", "whole number"), (".ac dec x 1 1k", "plain numbers"),
    (".tran 1m\n.ac dec 10 1 1k", "more than one"), ("", "nothing to simulate")])
def test_wrong_ac_lines(logic_sim, line, text):
    with pytest.raises(NetlistError, match=text):
        simulate(f"t\nV1 a 0 AC 1\nR1 a 0 1\n{line}\n.end")


@pytest.mark.parametrize("model, low, high", [("TL074", 4e6, 6e6), ("LM358", 0.5e6, 1.5e6)])
def test_bandwidth_of_op_amps(logic_sim, model, low, high):
    """Unity gain, open loop, from the datasheets: TL07xH 5.25 MHz, LM358 0.7 MHz to 1 MHz."""
    result = simulate(f"t\nV1 p 0 0 AC 1\nVp vp 0 15\nVn vn 0 -15\nL1 o n 1k\nC1 n 0 1k\n"
                      f"X1 p n vp vn o {model}\nR1 o 0 10k\n{library().models_for([model])}\n"
                      ".ac dec 50 1 100Meg\n.end")
    out = result["V(o)"]
    assert low < out.t[np.argmin(abs(abs(out.y) - 1))] < high


@pytest.mark.parametrize("stop", [n / 3 * 1e-6 for n in (1, 2, 4, 5, 7, 10, 11, 13)])
def test_an_end_time_with_many_digits(logic_sim, stop):
    result = simulate(f"t\nV1 a 0 PULSE(0 1 {stop / 4} 1n 1n 1 2)\nR1 a b 1k\nC1 b 0 10p\n"
                      f".tran 0 {stop!r} 0 {stop / 800!r}\n.end")
    assert result["V(b)"].t[-1] == pytest.approx(stop)


def test_nets_that_begin_with_a_digit(logic_sim):
    net = ("t\nV1 {v} 0 20\nV2 {i} 0 PULSE(0 1 1u 1n 1n 1u 2u)\n"
           "A1 {i} 0 0 0 0 0 {q} 0 BUF\nR1 {q} 0 1k\n"
           "XU1 {i} 0 {v} 0 o OPA365\nR2 o 0 1k\n.tran 5u\n")
    found = []
    for names in (dict(v="12V", i="5in", q="7q"), dict(v="V12", i="in5", q="q7")):
        result = simulate(net.format(**names) + library().models_for(["OPA365"]) + "\n.end")
        shown = {s.name: s for s in result.signals}
        assert all(f"V({name})" in shown for name in names.values())
        found.append((sorted(n for n in shown if n[0] != "V"), result.warnings))
    assert found[0] == found[1] and found[0][1]
