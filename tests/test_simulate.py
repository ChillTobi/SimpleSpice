"""The simulation in its own process."""

import time

import pytest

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
    process = SimulationProcess(RC.format("1u 100"))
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
