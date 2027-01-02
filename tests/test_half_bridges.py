"""Circuits with drivers and power MOSFETs run without ngspice getting stuck."""

import pytest
from test_library import run

from simplespice import simulate as module
from simplespice.library import library
from simplespice.logic import COARSE, HOLD, translate, with_options
from simplespice.ngspice import NgSpice, NgSpiceError


def switch(name: str, number: int, nets: str, source: str) -> str:
    mosfet = f".model {name} ".lower() in library().models_for([name]).lower()
    kind, bulk = ("M", f"{source} ") if mosfet else ("X", "")
    return f"{kind}q{number} {nets} {source} {bulk}{name}"


def half_bridge(driver: str, name: str, volts: float, gate: float, low: str, load: str) -> dict:
    """The top switch is on from 5.2 us to 9.2 us."""
    pulse = {"on": "PULSE(5 0 4.2u 10n 10n 6u 2)", "off": "PULSE(0 5 12u 10n 10n 6u 2)"}[low]
    return run(f"V1 v 0 15\nV2 p 0 {volts}\nVa a 0 PULSE(0 5 5.2u 10n 10n 4u 2)\nVb b 0 {pulse}\n"
               f"R1 sw c 80\nL1 c o 10u\nC1 o 0 1u\n{load}\nX1 a b v 0 vb ho sw lo {driver}\n"
               f"Cb vb sw 1u IC=14\nDb v vb DF\n.model DF D(Cjo=10p)\nRa ho gh {gate}\nRb lo gl {gate}\n"
               f"{switch(name, 1, 'p gh', 'sw')}\n{switch(name, 2, 'sw gl', '0')}\n.tran 0 15u 0 50n",
               driver, name)


@pytest.mark.parametrize("name", ["STP10NK60ZFP", "IRF840", "IRF540N", "IKW20N60H3"])
@pytest.mark.parametrize("driver", ["IR2110", "IRS2186"])
def test_half_bridge(logic_sim, driver, name):
    """With a limit of 1 nA for the currents, half of these got stuck."""
    for volts in (24, 90) if name == "IRF540N" else (24, 320):
        for gate in (10, 22):
            for low in ("on", "off"):
                out = half_bridge(driver, name, volts, gate, low, "Rl o 0 1k")["v(sw)"]
                assert 0.85 * volts < out.y[out.t.searchsorted(8e-6)] <= volts + 1


def test_half_bridge_without_a_load(logic_sim):
    """Nothing holds the output as long as both switches are off."""
    for name, volts, gate in (("STP10NK60ZFP", 90, 10), ("IRF840", 90, 22), ("IRF540N", 24, 22)):
        out = half_bridge("IRS2186", name, volts, gate, "on", "")["v(sw)"]
        assert 0.85 * volts < out.y[out.t.searchsorted(8e-6)] <= volts + 1


def test_driver_with_a_resistor_to_the_gate(logic_sim):
    """Without a capacitance at the output of the driver, every fourth of these got stuck."""
    for name, volts in (("IRF840", 320), ("STP10NK60ZFP", 170), ("IRF540N", 48)):
        for gate in (2, 10, 22, 47):
            for start in (1.1, 1.37, 1.64):
                out = run(f"V1 v 0 12\nV2 p 0 {volts}\n"
                          f"Va a 0 PULSE(0 5 {start}u 10n 10n 3u 6u)\n"
                          f"X1 a v 0 out UCC27517\nRg out g {gate}\n"
                          f"L1 p d {volts * 1.5}u\nD1 d o DX\n"
                          f".model DX D(Is=1n Rs=20m Cjo=50p)\nC1 o 0 1u IC={volts}\n"
                          f"Rl o 0 {volts * 2}\n"
                          f"{switch(name, 1, 'd g', '0')}\n.tran 0 20u 0 50n", "UCC27517", name)["v(d)"]
                assert out.y[out.t.searchsorted(3.5e-6)] < 10
                assert out.y.max() > volts


def test_drivers_get_the_coarser_limit_and_small_chips_do_not():
    for part, limit in (("IR2110", "100n"), ("IR2104", "100n"), ("UCC27517", "100n"),
                        ("IR2117", "100n"), ("UCC21540", "100n"), ("TPS3839G33", "1n"),
                        ("TLV7011", "1n")):
        text = f"t\nV1 a 0 1\n.tran 1u\n{library().models_for([part])}\n.end"
        assert f"\n.options abstol={limit}\n" in translate(text).netlist, part


class Stuck:
    """ngspice, but the first attempts get stuck."""

    def __init__(self, sim: NgSpice, times: int, where: str) -> None:
        self.sim, self.times, self.where, self.texts = sim, times, where, []

    def __getattr__(self, name: str):
        return getattr(self.sim, name)

    def simulate(self, text: str, **options) -> None:
        self.texts.append(text)
        if len(self.texts) <= self.times:
            raise NgSpiceError(f"doAnalyses: TRAN:  Timestep too small; {self.where}")
        self.sim.simulate(text, **options)


CIRCUIT = "t\nV1 a 0 5\nR1 a b 1k\nR2 b 0 1k\n{}\n.tran 1u 10u\n.end"


@pytest.mark.parametrize("where, word, option", [
    ("time = 1e-05", "got stuck", ".options abstol=1u"),
    ("initial timepoint", "no state", ".options rshunt=1e9")])
def test_second_attempt(logic_sim, monkeypatch, where, word, option):
    sim = Stuck(NgSpice.get(), 1, where)
    monkeypatch.setattr(module.NgSpice, "get", lambda: sim)
    result = module.simulate(CIRCUIT.format(""))
    assert result["V(b)"].y[-1] == pytest.approx(2.5, rel=1e-5)
    assert option not in sim.texts[0] and option in sim.texts[1]
    assert [word in note for note in result.warnings] == [True]


def test_a_second_attempt_that_fails_reports_the_first(logic_sim, monkeypatch):
    sim = Stuck(NgSpice.get(), 9, "time = 1e-05")
    monkeypatch.setattr(module.NgSpice, "get", lambda: sim)
    with pytest.raises(NgSpiceError, match="time = 1e-05"):
        module.simulate(CIRCUIT.format(""))
    assert len(sim.texts) == 2


def test_options_of_the_circuit_stay():
    netlist = translate(CIRCUIT.format(".options abstol=5p\n.options RELTOL=1m vntol=2u")).netlist
    text = with_options(netlist, COARSE)
    assert "1u" not in text.split(".options", 1)[1] and "vntol=10u" not in text
    assert text.count("chgtol") == 1 and ".options chgtol=1e-11" in text
    assert text.endswith("\n.end")
    both = CIRCUIT.format(".options abstol=5p vntol=1u chgtol=1e-13 rshunt=1e12")
    netlist = translate(both).netlist
    assert with_options(netlist, {**COARSE, **HOLD}) == netlist
