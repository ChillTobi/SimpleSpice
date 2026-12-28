"""Tests for the ngspice bridge.

If the ngspice shared library is not installed, these tests are skipped.
Set ``SIMPLESPICE_REQUIRE_NGSPICE=1`` (as CI does) to make a missing library a
failure instead.
"""

import math
import os

import pytest

from simplespice import ngspice

REQUIRE = os.environ.get("SIMPLESPICE_REQUIRE_NGSPICE") == "1"

RC_STEP = """RC step response
V1 in 0 PULSE(0 1 0 1n 1n 1 2)
R1 in out 1k
C1 out 0 1u
.tran 10u 5m
.end
"""


def _ngspice_or_skip():
    try:
        return ngspice.NgSpice.get()
    except ngspice.NgSpiceError as exc:
        if REQUIRE:
            pytest.fail(f"ngspice required but not usable: {exc}")
        pytest.skip("ngspice shared library not installed")


def _value_at(times, values, t):
    """Linear interpolation of ``values`` (sampled at ``times``) at time ``t``."""
    for (t0, v0), (t1, v1) in zip(zip(times, values), zip(times[1:], values[1:])):
        if t0 <= t <= t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    raise ValueError(f"time {t} outside the simulated range")


def test_rc_step_response_matches_analytic_solution():
    sim = _ngspice_or_skip()
    data = sim.run(RC_STEP, 5e-3, ["time", "v(out)"])
    times, vout = data["time"], data["v(out)"]

    assert len(times) > 100
    tau = 1e-3  # R * C = 1k * 1u
    for t in (0.5e-3, 1e-3, 2e-3, 4e-3):
        expected = 1 - math.exp(-t / tau)
        assert _value_at(times, vout, t) == pytest.approx(expected, abs=5e-3)


def test_runs_are_independent():
    sim = _ngspice_or_skip()
    first = sim.run(RC_STEP, 5e-3, ["time", "v(out)"])
    second = sim.run(RC_STEP, 5e-3, ["time", "v(out)"])
    assert first["v(out)"][-1] == pytest.approx(second["v(out)"][-1], abs=1e-9)


def test_missing_vector_raises():
    sim = _ngspice_or_skip()
    with pytest.raises(ngspice.NgSpiceError):
        sim.run(RC_STEP, 5e-3, ["v(does_not_exist)"])


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("R1 in", id="missing-node"),
        pytest.param("D1 in 0 nomodel", id="unknown-model"),
        pytest.param("X1 in 0 nosub", id="unknown-subcircuit"),
    ],
)
def test_invalid_netlist_raises_and_next_run_works(body):
    sim = _ngspice_or_skip()
    good = sim.run(RC_STEP, 5e-3, ["v(out)"])
    with pytest.raises(ngspice.NgSpiceError, match="netlist rejected"):
        sim.run(f"bad\nV1 in 0 1\n{body}\n.tran 1u 1m\n.end\n", 1e-3, ["time"])
    assert (sim.run(RC_STEP, 5e-3, ["v(out)"])["v(out)"] == good["v(out)"]).all()


def test_netlist_without_analysis_raises():
    sim = _ngspice_or_skip()
    with pytest.raises(ngspice.NgSpiceError):
        sim.run("no analysis\nV1 in 0 1\nR1 in 0 1k\n.end\n", 1e-3, ["time"])


def test_wrong_library_path_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv(ngspice.ENV_VAR, str(tmp_path / "missing.dll"))
    with pytest.raises(ngspice.NgSpiceError, match="Could not load"):
        ngspice._load_library()
