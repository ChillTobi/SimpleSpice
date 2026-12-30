"""Step-up converters, controllers, motor drivers, IGBTs, sensors and diode pairs."""

import re

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library

PARTS = list(library().parts.values())


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind in kinds and p.specs],
                                   ids=lambda p: p.id)


def named(*names):
    return pytest.mark.parametrize("part", [library().parts[n] for n in names],
                                   ids=lambda p: p.id)


def mean(signal, start, end):
    t = np.linspace(start, end, 20001)
    return float(np.interp(t, signal.t, signal.y).mean())


def pulses(signal, start, end, level):
    """Frequency and the share of the time above the level."""
    t = np.linspace(start, end, 200001)
    high = np.interp(t, signal.t, signal.y) > level
    return (np.diff(high.astype(int)) > 0).sum() / (end - start), high.mean()


STEP_UP = {     # circuit around SW and FB, wanted voltage, the time to simulate
    "BOOST": ("V1 in 0 5\nL1 in sw 47u Rser=30m\nX1 in sw 0 fb in BOOST\nD1 sw out SB560\n"
              "C1 out 0 100u Rser=30m\nR1 out fb 87.8k\nR2 fb 0 10k\nRl out 0 24", 12, 6e-3),
    "LM2587_ADJ": ("V1 in 0 5\nL1 in sw 22u Rser=20m\nX1 in sw 0 fb c LM2587_ADJ\nRc c cc 2k\n"
                   "Cc cc 0 220n\nD1 sw out SB560\nC1 out 0 680u Rser=20m\nR1 out fb 48.75k\n"
                   "R2 fb 0 5.62k\nRl out 0 24", 11.9, 10e-3),
    "TLV61046A": ("V1 in 0 5\nL1 in sw 10u Rser=100m\nX1 in sw 0 fb in out TLV61046A\n"
                  "C1 out 0 4.7u Rser=5m\nR1 out fb 141k\nR2 fb 0 10k\nRl out 0 200", 12, 1.5e-3),
    "TPS61040": ("V1 in 0 3.3\nL1 in sw 10u Rser=100m\nX1 in sw 0 fb in TPS61040\n"
                 "D1 sw out SS14\nC1 out 0 2.2u Rser=5m\nCf out fb 22p\nR1 out fb 1.29Meg\n"
                 "R2 fb 0 150k\nRl out 0 2k", 11.84, 1.5e-3)}


@pytest.mark.parametrize("name", STEP_UP)
def test_step_up_converter(logic_sim, name):
    circuit, volts, end = STEP_UP[name]
    s = run(f"{circuit}\n.tran {end}", name, "SB560", "SS14")
    out = s["v(out)"]
    assert mean(out, 0.8 * end, end) == pytest.approx(volts, rel=0.03)
    late = out.t > 0.8 * end
    assert np.ptp(out.y[late]) < 0.03 * volts


def test_step_up_switched_off(logic_sim):
    s = run("V1 in 0 5\nL1 in sw 47u Rser=30m\nX1 in sw 0 fb 0 BOOST\nD1 sw out SB560\n"
            "C1 out 0 10u\nR1 out fb 87.8k\nR2 fb 0 10k\nRl out 0 100\n.tran 1m", "BOOST", "SB560")
    assert last(s, "v(out)") == pytest.approx(4.7, abs=0.2)


MC34063 = {
    "down": ("V1 in 0 12\nX1 p sw t 0 fb in p p MC34063A\nRsc in p 0.22\nCt t 0 470p\n"
             "D1 0 sw 1N5819\nL1 sw out 220u Rser=100m\nC1 out 0 220u Rser=50m\nR1 out fb 3.6k\n"
             "R2 fb 0 1.2k\nRl out 0 15", 5, 5e-3),
    "up": ("V1 in 0 12\nX1 sw 0 t 0 fb in p d MC34063A\nRsc in p 0.22\nRd p d 180\n"
           "L1 p sw 170u Rser=100m\nCt t 0 1.5n\nD1 sw out 1N5819\nC1 out 0 68u Rser=50m\n"
           "R1 out fb 47k\nR2 fb 0 2.2k\nRl out 0 160", 28, 10e-3),
    "inverting": ("V1 in 0 5\nX1 p sw t out fb in p p MC34063A\nRsc in p 0.24\nCt t 0 1n\n"
                  "D1 out sw 1N5819\nL1 sw 0 88u Rser=100m\nC1 0 out 100u Rser=50m\nR1 0 fb 8.2k\n"
                  "R2 fb out 953\nRl out 0 120", -12, 10e-3)}


@pytest.mark.parametrize("mode", MC34063)
def test_mc34063(logic_sim, mode):
    circuit, volts, end = MC34063[mode]
    s = run(f"{circuit}\n.tran {end}", "MC34063A", "1N5819")
    assert mean(s["v(out)"], 0.75 * end, end) == pytest.approx(volts, rel=0.03)


@named("UC3842", "UC3843", "UC3844", "UC3845")
def test_pwm_controller(logic_sim, part):
    """Without a signal at CS the output runs at its largest duty cycle, 1.72/(RT CT)."""
    supply = 12 if part.specs["Vstart"] < 12 else 20
    s = run(f"V1 v 0 {supply}\nX1 c 0 0 t 0 g v ref {part.value}\nRt ref t 10k\nCt t 0 3.3n\n"
            "Rg g 0 10k\nCr ref 0 100n\n.tran 1.5m", part.value)
    rate, _ = pulses(s["v(t)"], 0.5e-3, 1.5e-3, 2)
    assert rate == pytest.approx(1.72 / (10e3 * 3.3e-9), rel=0.08)
    out, on = pulses(s["v(g)"], 0.5e-3, 1.5e-3, 5)
    half = part.specs["Dmax"] < 60
    assert out == pytest.approx(rate / (2 if half else 1), rel=0.05)
    assert on * 100 == pytest.approx(part.specs["Dmax"], abs=5)
    assert mean(s["v(ref)"], 1e-3, 1.5e-3) == pytest.approx(5, abs=0.05)


@named("UC3842", "UC3843", "UC3844", "UC3845")
def test_controller_starts_and_stops(logic_sim, part):
    s = run(f"V1 v 0 PWL(0 0 1m 20 2m 0)\nX1 c 0 0 t 0 g v ref {part.value}\nRt ref t 10k\n"
            "Ct t 0 1n\nRg g 0 10k\nRr ref 0 10k\n.tran 2m", part.value)
    ref = s["v(ref)"]
    v = np.interp(ref.t, s["v(v)"].t, s["v(v)"].y)
    on = ref.t[(ref.y > 2.5) & (ref.t < 1e-3)][0]
    off = ref.t[(ref.y > 2.5) & (ref.t > 1e-3)][-1]
    assert np.interp(on, ref.t, v) == pytest.approx(part.specs["Vstart"], abs=0.3)
    assert np.interp(off, ref.t, v) == pytest.approx(part.specs["Vstop"], abs=0.3)


def test_controller_limits_the_current(logic_sim):
    """A volt at CS ends the pulse."""
    s = run("V1 v 0 12\nX1 c 0 cs t 0 g v ref UC3843\nRt ref t 10k\nCt t 0 3.3n\nRg g 0 10k\n"
            "B1 cs 0 V=V(t)*0.6\n.tran 1m", "UC3843")
    assert 0.1 < pulses(s["v(g)"], 0.4e-3, 1e-3, 5)[1] < 0.75


@pytest.mark.parametrize("oc, share", [("ref", 1), ("0", 2)])
def test_tl494(logic_sim, oc, share):
    """1.1/(RT CT). With OC high, both outputs take turns."""
    s = run(f"V1 in 0 15\nVc c 0 1.7\nX1 0 ref c 0 t r 0 a 0 0 b in {oc} ref ref 0 TL494\n"
            "Rt r 0 10k\nCt t 0 1n\nR1 in a 1k\nR2 in b 1k\n.tran 1m", "TL494")
    rate, _ = pulses(s["v(t)"], 0.3e-3, 1e-3, 1.5)
    assert rate == pytest.approx(110e3, rel=0.06)
    a, low = pulses(s["v(a)"], 0.3e-3, 1e-3, 7)
    assert a == pytest.approx(rate / (3 - share), rel=0.05)
    both_on = [np.interp(np.linspace(3e-4, 1e-3, 50001), s[n].t, s[n].y) < 7
               for n in ("v(a)", "v(b)")]
    assert (both_on[0] & both_on[1]).any() == (share == 2)
    assert s["v(a)"].y.min() < 1.3


@pytest.mark.parametrize("name, amps, upper, lower", [
    ("L293D", 0.6, 1.4, 1.2), ("L293", 1, 1.4, 1.2), ("L298", 2, 2, 1.7)])
def test_bridge_drops(logic_sim, name, amps, upper, lower):
    s = run("V1 vs 0 24\nV2 vl 0 5\nV3 in 0 PULSE(0 5 0 10n 10n 50u 100u)\n"
            f"X1 in vl vl vs 0 o {name}\nRl o m {10.7 / amps}\nVm m 0 12\n.tran 200u", name)
    out = s["v(o)"]
    assert 24 - np.interp(140e-6, out.t, out.y) == pytest.approx(upper, abs=0.2)
    assert np.interp(190e-6, out.t, out.y) == pytest.approx(lower, abs=0.2)


def test_bridge_switched_off(logic_sim):
    s = run("V1 vs 0 24\nV2 vl 0 5\nX1 vl 0 vl vs 0 o L293D\nR1 vs o 10k\nR2 o 0 10k\n.tran 100u",
            "L293D")
    assert last(s, "v(o)") == pytest.approx(12, abs=0.3)


def test_drv8871(logic_sim):
    """Both directions, and 64 kV/RILIM as the limit of the current."""
    s = run("V1 vm 0 24\nV2 a 0 PULSE(0 3 0.5m 10n 10n 2m)\nV3 b 0 PULSE(0 3 3m 10n 10n 1.5m)\n"
            "X1 vm a b il 0 o1 o2 DRV8871\nRi il 0 32k\nRl o1 x 4\nL1 x o2 1m\n.tran 4.5m",
            "DRV8871")
    amps = s["i(l1)"]
    assert abs(np.interp(0.4e-3, amps.t, amps.y)) < 0.01
    assert mean(amps, 1.2e-3, 2.4e-3) == pytest.approx(1.9, abs=0.15)
    assert mean(amps, 3.8e-3, 4.4e-3) == pytest.approx(-1.9, abs=0.15)
    assert amps.y.max() < 2.15


def test_uln2003(logic_sim):
    """1.1 V at 350 mA; the diode takes the current of a coil."""
    s = run("V1 v 0 24\nV2 i 0 PULSE(0 5 10u 10n 10n 5m 10m)\nX1 i o v 0 ULN2003A\nL1 v x 20m\n"
            "R1 x o 65\n.tran 8m", "ULN2003A")
    out = s["v(o)"]
    assert np.interp(4.9e-3, out.t, out.y) == pytest.approx(1.1, abs=0.2)
    assert 24.5 < out.y.max() < 26.5


@of("IGBT")
def test_igbt(logic_sim, part):
    amps = float((re.search(r"V at ([\d.]+) A", part.info) or [0, 20])[1])
    s = run(f"V1 g 0 15\nI1 0 c {amps}\nX1 c g 0 {part.value}\n.tran 10u", part.value)
    assert last(s, "v(c)") == pytest.approx(part.specs["VCEsat"], rel=0.15)
    s = run(f"V1 g 0 0\nI1 c 0 {amps}\nX1 c g 0 {part.value}\n.tran 10u", part.value)
    if "without diode" in part.info:
        assert last(s, "v(c)") < -20
    else:
        assert -6 < last(s, "v(c)") < -1
    s = run(f"V1 g 0 {part.specs['VGEth']}\nV2 c 0 10\nX1 c g 0 {part.value}\n.tran 10u",
            part.value)
    assert 1e-5 < -last(s, "i(v2)") < 2
    s = run(f"V1 p 0 400\nV2 d 0 PULSE(0 15 1u 10n 10n 5u 20u)\nRg d g 10\nX1 c g 0 {part.value}\n"
            f"L1 p c {4e-3 / amps} IC={amps}\nD1 c p MUR460\n.tran 0 10u 0 5n uic",
            part.value, "MUR460")
    # the mean, as the calculated voltage can ripple from step to step
    on, off = (np.interp(np.linspace(start, start + 2e-6, 2001), s["v(c)"].t, s["v(c)"].y).mean()
               for start in (3e-6, 7.9e-6))
    assert on < 5 and off > 395


def test_sensors(logic_sim):
    s = run("V1 v 0 5\nX1 v a 0 LM35\nX2 v b 0 TMP36\nX3 v h 0 DRV5053VA Field=5\nR3 h 0 10k\n"
            "X4 p n v o f 0 ACS712_05B\nI1 0 p 3\nRn n 0 1m\nX5 0 k BPV10\nR5 k v 10k\n"
            "X6 v e PHOTOTR\nR6 e 0 1k\n.temp 27\n.tran 1m",
            "LM35", "TMP36", "DRV5053VA", "ACS712_05B", "BPV10", "PHOTOTR")
    assert last(s, "v(a)") == pytest.approx(0.27, abs=0.003)
    assert last(s, "v(b)") == pytest.approx(0.77, abs=0.005)
    assert last(s, "v(h)") == pytest.approx(1 - 5 * 0.09, abs=0.15)
    assert last(s, "v(o)") == pytest.approx(2.5 + 3 * 0.185, abs=0.02)
    assert last(s, "v(k)") == pytest.approx(5 - 0.7, abs=0.1)
    assert 1 < last(s, "v(e)") < 4


def test_temperature_sensor_follows_its_own_temperature(logic_sim):
    s = run("V1 v 0 5\nX1 v a 0 LM35 dT=40\n.temp 20\n.tran 1u", "LM35")
    assert last(s, "v(a)") == pytest.approx(0.6, abs=0.005)


def test_transformers(logic_sim):
    s = run("V1 p 0 SIN(0 325.3 50)\nX1 p 0 a 0 TRAFO\nR1 a 0 14.4\nX2 p 0 b 0 TRAFO\n"
            "R2 b 0 1Meg\nX3 p 0 c 0 d TRAFO_CT\nR3 c 0 14.4\nR4 d 0 14.4\n.tran 0 100m 0 0.1m",
            "TRAFO", "TRAFO_CT")

    def rms(name):
        t = np.linspace(80e-3, 100e-3, 5001)
        return float(np.sqrt((np.interp(t, s[name].t, s[name].y) ** 2).mean()))
    assert rms("v(a)") == pytest.approx(12, rel=0.04)
    assert rms("v(a)") < rms("v(b)") < 1.2 * rms("v(a)")            # higher without a load
    assert rms("v(c)") == pytest.approx(rms("v(d)"), rel=0.01)
    t = 95e-3
    assert np.interp(t, s["v(c)"].t, s["v(c)"].y) == pytest.approx(
        -np.interp(t, s["v(d)"].t, s["v(d)"].y), rel=0.02)


def test_contacts(logic_sim):
    s = run("V1 v 0 5\nX1 v a BUTTON On=1m For=2m\nR1 a 0 1k\nX2 v b c CHANGEOVER Ton=1m Toff=3m\n"
            "R2 b 0 1k\nR3 c 0 1k\n.tran 4m", "BUTTON", "CHANGEOVER")
    for name, levels in {"v(a)": (0, 5, 0), "v(b)": (5, 0, 5), "v(c)": (0, 5, 0)}.items():
        found = [np.interp(t, s[name].t, s[name].y) for t in (0.5e-3, 2e-3, 3.5e-3)]
        assert found == pytest.approx(levels, abs=0.02)


def test_solar_and_supercapacitor(logic_sim):
    s = run("X1 a 0 SOLARPANEL\nV1 a 0 PWL(0 0 1m 22)\nX3 c 0 SUPERCAP\nI3 0 c 10\n.tran 1m",
            "SOLARPANEL", "SUPERCAP")
    power = s["v(a)"].y * s["i(v1)"].y
    assert power.max() == pytest.approx(50, rel=0.05)
    assert 16 < s["v(a)"].y[power.argmax()] < 19
    assert last(s, "v(c)") > 0


def test_lm386(logic_sim):
    """Gain 20, or 200 with a capacitor between its two gain pins."""
    s = run("V1 v 0 9\nX1 g 0 i 0 o v b h LM386\nVi i 0 SIN(0 10m 1k)\nCo o l 220u\n"
            "Xl l 0 SPEAKER\nCb b 0 10u\nX2 g2 0 i 0 o2 v b h2 LM386\nCg g2 h2 10u\nR2 o2 0 1Meg\n"
            ".tran 60m", "LM386", "SPEAKER")

    def swing(name):
        y = s[name]
        return np.ptp(y.y[y.t > 55e-3])
    assert swing("v(l)") / 20e-3 == pytest.approx(17.5, abs=3)      # the capacitor takes a part
    assert swing("v(o2)") / 20e-3 == pytest.approx(200, rel=0.06)
    assert mean(s["v(o)"], 50e-3, 60e-3) == pytest.approx(4.5, abs=0.1)


@of("Diode pair in series", "Diode pair, common cathode", "Diode pair, common anode")
def test_diode_pairs(logic_sim, part):
    amps, limit = part.specs["IF"], part.specs["VR"]
    if "series" in part.kind:
        circuit = f"I1 0 a {amps}\nR1 k 0 1m\nX1 k a m {part.value}\n.tran 1u"
        drops = [last(s := run(circuit, part.value), "v(a)") - last(s, "v(m)"),
                 last(s, "v(m)") - last(s, "v(k)")]
        back = f"V1 k 0 {limit * 0.9}\nX1 k 0 m {part.value}\nR1 m 0 1Meg\n.tran 1u"
    else:
        sign = "" if "cathode" in part.kind else "-"
        circuit = (f"I1 0 x {sign}{amps}\nI2 0 y {sign}{amps}\nX1 x y 0 {part.value}\n.tran 1u")
        s = run(circuit, part.value)
        drops = [abs(last(s, "v(x)")), abs(last(s, "v(y)"))]
        back = f"V1 0 x {sign}{limit * 0.9}\nX1 x x 0 {part.value}\n.tran 1u"
    assert drops == pytest.approx([part.specs["VF"]] * 2, rel=0.08)
    assert abs(last(run(back, part.value), "i(v1)")) < 1e-3
