"""The motor drivers of more_drivers.lib: every row of their logic tables, resistance and limits."""

import numpy as np
import pytest
from test_chips import at
from test_library import run

COAST, COAST_HIGH = ("ZZ", "LH", "HL", "LL"), ("ZZ", "LH", "HL", "HH")  # for 00, 01, 10, 11
DIRECT, PHASE = ("LL", "LH", "HL", "HH"), ("ZZ", "LH", "ZZ", "HL")
PHASE_BRAKE = ("LL", "LH", "LL", "HL")
BUFFERED = "v a b r s 0 o1 o2"
BRIDGES = [  # name, supply, pins, table, resistance of both switches
    *(
        (name, 24, BUFFERED, PHASE, ohms)
        for name, ohms in (
            ("DRV8802", 1.28),
            ("DRV8812", 1.28),
            ("DRV8813", 0.4),
            ("DRV8814", 0.4),
            ("DRV8828", 0.65),
            ("DRV8829", 0.2),
            ("DRV8840", 0.2),
            ("DRV8881E", 0.63),
        )
    ),
    ("DRV8841", 24, BUFFERED, DIRECT, 0.4),
    ("DRV8842", 24, BUFFERED, DIRECT, 0.2),
    ("DRV8843", 24, BUFFERED, COAST, 0.4),
    ("DRV8848", 12, BUFFERED, COAST, 0.9),
    ("DRV8800", 24, "v a b s 0 o1 o2", PHASE_BRAKE, 0.83),
    ("DRV8801", 24, "v a b s 0 o1 o2", PHASE_BRAKE, 0.83),
    *(
        (name, 5, "v a b l s 0 o1 o2", COAST, ohms)
        for name, ohms in (("DRV8833C", 1.735), ("DRV8411", 0.4), ("DRV8847", 0.97))
    ),
    ("DRV8213", 5, "v a b r i 0 o1 o2", COAST, 0.24),
    ("DRV8411A", 5, "v a b r i 0 o1 o2", COAST, 0.4),
    ("DRV8262", 24, "v a b r i 0 o1 o2", COAST_HIGH, 0.1),
    ("DRV8256P", 24, "v a b r 0 o1 o2", DIRECT, 0.165),
    ("DRV8837C", 5, "v l a b l 0 o1 o2", COAST, 1),
    ("DRV8836", 5, "v a b 0 o1 o2", COAST, 0.305),
    *(
        (name, 24, "v a b l s 0 o1 o2", DIRECT, ohms)
        for name, ohms in (
            ("L6201", 0.6),
            ("L6202", 0.6),
            ("L6203", 0.6),
            ("L6205", 0.62),
            ("L6206", 0.62),
            ("L6225", 1.47),
            ("L6226", 1.47),
        )
    ),
    *(
        (name, 24, "v a b l r s 0 o1 o2", DIRECT, ohms)
        for name, ohms in (("L6207", 0.62), ("L6227", 1.47))
    ),
    *(
        (name, volts, "v a b l r s 0 o1 o2", PHASE_BRAKE, ohms)
        for name, volts, ohms in (("STSPIN240", 5, 0.4), ("STSPIN250", 5, 0.2), ("STSPIN840", 24, 1))
    ),
    *(
        (name, 12, "v a b l l i 0 o1 o2", DIRECT, ohms)
        for name, ohms in (
            ("VNH2SP30", 0.019),
            ("VNH5019A", 0.018),
            ("VNH5050A", 0.046),
            ("VNH5180A", 0.1685),
        )
    ),
    ("VNH3SP30", 12, "v a b l l 0 o1 o2", DIRECT, 0.034),
    ("LMD18200", 24, "v a 0 b i 0 o1 o2", ("LL", "LH", "HH", "HL"), 0.66),
    ("LMD18201", 24, "v a 0 b s 0 o1 o2", ("LL", "LH", "HH", "HL"), 0.66),
]
SOURCES = "Vl l 0 3.3\nRi i 0 100\n"


def digit(pin, levels, length, high=3.3):
    points = [(0, high * levels[0])]
    for k, (a, b) in enumerate(zip(levels, levels[1:], strict=False), 1):
        points += [(k * length, high * a), (k * length + 1e-8, high * b)]
    return f"V{pin} {pin} 0 PWL({' '.join(f'{t:g} {v:g}' for t, v in points)})\n"


def resting(signals, volts, time):
    """H, L, or Z when the two equal resistors hold the output in the middle."""
    return "".join(
        "H"
        if at(signals[f"v({o})"], time) > 0.85 * volts
        else "L"
        if at(signals[f"v({o})"], time) < 0.15 * volts
        else "Z"
        for o in ("o1", "o2")
    )


@pytest.mark.parametrize("name, volts, pins, table, ohms", BRIDGES, ids=[b[0] for b in BRIDGES])
def test_logic_and_resistance(logic_sim, name, volts, pins, table, ohms):
    """All four rows, with a resistor and a coil between the outputs that take half an ampere."""
    load, length = 2 * volts, 0.4e-3
    weak = "".join(f"Ru{o} v {o} 20k\nRd{o} {o} 0 20k\n" for o in ("o1", "o2"))
    s = run(
        f"V1 v 0 {volts}\n{SOURCES}Vr r 0 2\nRs s 0 1m\n{digit('a', [0, 0, 1, 1], length)}"
        f"{digit('b', [0, 1, 0, 1], length)}X1 {pins} {name}\nR1 o1 x {load}\nL1 x y {load * 10}u\n"
        f"Vm y o2 0\n{weak}.tran 0 {4 * length} 0 1u",
        name,
    )
    for k, wanted in enumerate(table):
        time = (k + 0.97) * length
        assert resting(s, volts, time) == wanted, k
        amps = {"HL": 1, "LH": -1}.get(wanted, 0) * volts / (load + ohms)
        assert at(s["i(vm)"], time) == pytest.approx(amps, abs=0.004)
        if amps:
            high, low = ("o1", "o2") if amps > 0 else ("o2", "o1")
            drop = at(s["v(v)"], time) - at(s[f"v({high})"], time) + at(s[f"v({low})"], time)
            assert drop / abs(amps) == pytest.approx(ohms, rel=0.05, abs=0.003)


LIMITS = [  # name, VREF, resistor at ISEN or IPROPI, current
    *(
        (name, 2.5, 0.5, 1)
        for name in (
            "DRV8802",
            "DRV8812",
            "DRV8813",
            "DRV8814",
            "DRV8828",
            "DRV8829",
            "DRV8840",
            "DRV8841",
            "DRV8842",
            "DRV8843",
        )
    ),
    ("DRV8881E", 3.3, 0.5, 1),
    ("DRV8848", 3.3, 0.5, 1),
    ("DRV8800", 0, 0.5, 1),
    ("DRV8801", 0, 0.5, 1),
    ("DRV8833C", 0, 0.4, 0.5),
    ("DRV8411", 0, 0.2, 1),
    ("DRV8847", 0, 0.3, 0.5),
    ("DRV8213", 1, 4878, 1),
    ("DRV8411A", 1, 5000, 1),
    ("DRV8262", 2, 4717, 2),
    ("DRV8256P", 1.32, 0, 2),
    ("L6207", 0.5, 0.5, 1),
    ("L6227", 0.5, 0.5, 1),
    ("STSPIN240", 0.3, 0.3, 1),
    ("STSPIN250", 0.3, 0.3, 1),
    ("STSPIN840", 0.5, 0.5, 1),
]


@pytest.mark.parametrize("name, vref, sense, amps", LIMITS, ids=[b[0] for b in LIMITS])
def test_limit_of_the_current(logic_sim, name, vref, sense, amps):
    """A coil and a small resistor: the current rises to the limit and stays a little below it."""
    _, volts, pins, table, _ = next(b for b in BRIDGES if b[0] == name)
    a, b = divmod(table.index("HL"), 2)
    coil = volts * 30e-6 / (0.1 * amps)
    s = run(
        f"V1 v 0 {volts}\nVl l 0 3.3\nRi i 0 {sense or 1e3}\nRs s 0 {sense or 1e3}\nVr r 0 {vref}\n"
        f"Va a 0 {3.3 * a}\nVb b 0 {3.3 * b}\nX1 {pins} {name}\nR1 o1 x {0.4 * volts / amps}\n"
        f"L1 x y {coil}\nVm y o2 0\n.tran 0 1.2m 0 500n",
        name,
    )
    late = s["i(vm)"].y[s["i(vm)"].t > 0.8e-3]
    assert late.max() == pytest.approx(amps, rel=0.06)
    assert late.min() > 0.7 * amps


@pytest.mark.parametrize(
    "name, ratio",
    [
        ("VNH2SP30", 11370),
        ("VNH5019A", 7030),
        ("VNH5050A", 5030),
        ("VNH5180A", 810),
        ("LMD18200", 1 / 377e-6),
    ],
)
def test_current_sense(logic_sim, name, ratio):
    _, volts, pins, table, _ = next(b for b in BRIDGES if b[0] == name)
    a, b = divmod(table.index("HL"), 2)
    s = run(
        f"V1 v 0 {volts}\nVl l 0 3.3\nRi i 0 500\nVa a 0 {3.3 * a}\nVb b 0 {3.3 * b}\nX1 {pins} {name}\n"
        f"R1 o1 x {volts / 2}\nVm x o2 0\n.tran 200u",
        name,
    )
    assert at(s["v(i)"], 190e-6) / 500 * ratio == pytest.approx(at(s["i(vm)"], 190e-6), rel=0.02)


def test_pwm_of_the_low_sides(logic_sim):
    """INA high and INB low: with PWM low only the high side of A is on."""
    s = run(
        "V1 v 0 12\nVl l 0 5\nVp p 0 PULSE(0 5 50u 10n 10n 100u 400u)\nRi i 0 1k\n"
        "X1 v l 0 l p i 0 o1 o2 VNH5019A\nR1 o1 o2 6\n.tran 200u",
        "VNH5019A",
    )
    assert (
        at(s["v(o2)"], 45e-6) > 11.5 and at(s["v(o2)"], 140e-6) < 0.05 and at(s["v(o2)"], 190e-6) > 11.5
    )


@pytest.mark.parametrize("name", ["LMD18200", "LMD18201"])
def test_brake_input(logic_sim, name):
    """BRAKE with PWM high: both outputs follow DIR. With PWM low everything is off."""
    s = run(
        "V1 v 0 24\nVb b 0 5\nRi i 0 100\n"
        + digit("a", [1, 0, 0], 1e-4, 5)
        + digit("p", [1, 1, 0], 1e-4, 5)
        + f"X1 v a b p i 0 o1 o2 {name}\n"
        + "".join(f"Ru{o} v {o} 20k\nRd{o} {o} 0 20k\n" for o in ("o1", "o2"))
        + ".tran 300u",
        name,
    )
    assert [resting(s, 24, t) for t in (90e-6, 190e-6, 290e-6)] == ["HH", "LL", "ZZ"]


HALVES = [
    ("DRV8313", 24, 0.24, 0.24),
    ("DRV8816", 24, 0.48, 0.35),
    ("DRV8844", 24, 0.24, 0.24),
    ("DRV8952", 24, 0.05, 0.05),
    ("DRV8962", 24, 0.05, 0.05),
    ("L6234", 24, 0.3, 0.3),
    ("L6230", 24, 0.73, 0.73),
    ("DRV8839", 5, 0.14, 0.14),
    ("BTS7960", 12, 0.007, 0.009),
]


@pytest.mark.parametrize("name, volts, high, low", HALVES)
def test_half_bridge(logic_sim, name, volts, high, low):
    """Half an ampere out of the high side and into the low side, and nothing while EN is low."""
    pins = {"DRV8839": "a b l v 0 o", "BTS7960": "a b i v 0 o"}.get(name, "v a b 0 o")
    s = run(
        f"V1 v 0 {volts}\n{SOURCES}{digit('a', [0, 1, 1], 2e-4)}{digit('b', [1, 1, 0], 2e-4)}"
        f"X1 {pins} {name}\n"
        f"R1 o m {volts}\nVm m 0 {volts / 2}\n.tran 600u",
        name,
    )
    assert at(s["v(o)"], 190e-6) == pytest.approx(low / 2 * volts / (volts + low), rel=0.03)
    assert volts - at(s["v(o)"], 390e-6) == pytest.approx(high / 2 * volts / (volts + high), rel=0.03)
    assert at(s["v(o)"], 590e-6) == pytest.approx(volts / 2, abs=0.05)
    if name == "BTS7960":
        assert at(s["v(i)"], 390e-6) == pytest.approx(50 / 8500, rel=0.02)
        assert at(s["v(i)"], 190e-6) == pytest.approx(0, abs=1e-4)


STEPPERS = {
    "DRV8424": (24, 1, 1),
    "DRV8425": (24, 1, 1),
    "DRV8426": (24, 1, 1),
    "DRV8428": (24, 1, 1),
    "DRV8434": (24, 1, 1),
    "DRV8436": (24, 1, 1),
    "DRV8452": (24, 1, 1),
    "DRV8461": (24, 1, 1),
    "DRV8811": (24, 0, 1),
    "DRV8818": (24, 0, 1),
    "DRV8824": (24, 0, 1),
    "DRV8834": (9, 0, 1),
    "DRV8846": (12, 0, 1),
    "DRV8880": (24, 1, 0),
    "DRV8884": (24, 1, 0),
    "DRV8885": (24, 1, 0),
    "DRV8886": (24, 1, 0),
    "STSPIN220": (9, 1, 1),
    "STSPIN820": (24, 1, 1),
    "L6208": (24, 1, 1),
    "L6228": (24, 1, 1),
}  # supply, level at EN for on, on while EN is open


@pytest.mark.parametrize("name", STEPPERS)
def test_stepper_driver(logic_sim, name):
    """Two steps of a quarter turn of the currents, and EN in all three ways."""
    volts, active, when_open = STEPPERS[name]
    for source, working in (
        (f"Ve en 0 {5 * active}", 1),
        (f"Ve en 0 {5 - 5 * active}", 0),
        ("", when_open),
    ):
        s = run(
            f"V1 v 0 {volts}\nVs st 0 PULSE(0 3.3 1m 10n 10n 10u 1m 2)\n{source}\n"
            f"X1 v 0 st 0 en a1 a2 b1 b2 {name} I=0.5\n"
            f"Ra a1 x 2\nVa x a2 0\nRb b1 y 2\nVb y b2 0\n.tran 3m",
            name,
            "STEPDRV",
        )
        for time, a, b in ((0.9e-3, 0.5, 0), (1.9e-3, 0, 0.5), (2.9e-3, -0.5, 0)):
            assert at(s["i(va)"], time) == pytest.approx(a * working, abs=0.02)
            assert abs(at(s["i(vb)"], time)) == pytest.approx(b * working, abs=0.02)


@pytest.mark.parametrize(
    "name, load, amps, drop, volts",
    [
        ("TPL7407L", 24, 0.2, 0.42, 3.3),
        ("TPL7407LA", 24, 0.2, 0.43, 3.3),
        ("ULN2003LV", 5, 0.1, 0.4, 3.3),
        ("ULN2003B", 24, 0.1, 0.95, 5),
    ],
)
def test_array_of_switches(logic_sim, name, load, amps, drop, volts):
    s = run(
        f"V1 v 0 {load}\nV2 i 0 PULSE(0 {volts} 10u 10n 10n 50u 1)\nX1 i o v 0 {name}\n"
        f"R1 v x {(load - drop) / amps}\nL1 x o {load * 100}u\n.tran 150u",
        name,
    )
    assert at(s["v(o)"], 5e-6) > load - 0.05
    assert at(s["v(o)"], 59e-6) == pytest.approx(drop, rel=0.15)
    assert load + 0.3 < s["v(o)"].y.max() < load + 1.6 and at(s["v(o)"], 149e-6) > load - 0.1


def test_tpl7407l_needs_its_supply(logic_sim):
    s = run("V1 v 0 5\nV2 i 0 3.3\nX1 i o v 0 TPL7407L\nR1 v o 50\n.tran 50u", "TPL7407L")
    assert at(s["v(o)"], 49e-6) > 4.5


def test_drv8803(logic_sim):
    s = run(
        "V1 v 0 24\nV2 i 0 PULSE(0 3.3 10u 10n 10n 200u 1)\nVe e 0 PULSE(0 3.3 100u 10n 10n 1 2)\n"
        "X1 i e v 0 o v DRV8803\nR1 v x 24\nL1 x o 200u\n.tran 200u",
        "DRV8803",
    )
    assert at(s["v(o)"], 95e-6) == pytest.approx(0.5, rel=0.06)
    assert 24.5 < s["v(o)"].y.max() < 26 and at(s["v(o)"], 190e-6) > 23.9


def outputs(s, time, names):
    """1 for every output that switches its resistor to ground."""
    return [int(at(s[f"v({n})"], time) < 2) for n in names]


@pytest.mark.parametrize("name, ohms", [("TPIC6B259", 5), ("TPIC6259", 1.3), ("TPIC6A259", 1)])
def test_power_latches(logic_sim, name, ohms):
    """Output 5 and 2 are written, 5 is taken back, then clear, then a demultiplexer."""
    step, high = 2e-6, 5
    address = [5, 2, 5, 6, 0, 3, 3]
    data, gate, clear = [1, 1, 0, 1, 1, 1, 1], [0, 0, 0, 1, 1, 0, 1], [1, 1, 1, 1, 0, 0, 0]
    lines = "".join(digit(f"s{n}", [a >> n & 1 for a in address], step, high) for n in range(3))
    points = [(0, high)]  # G is low in the middle of a step only
    for k, g in enumerate(gate):
        if not g:
            points += [
                (k * step + 0.5e-6, high),
                (k * step + 0.51e-6, 0),
                (k * step + 1.5e-6, 0),
                (k * step + 1.51e-6, high),
            ]
    lines += "Vg g 0 PWL(" + " ".join(f"{t:g} {v:g}" for t, v in points) + ")\n"
    outs = [f"d{k}" for k in range(8)]
    s = run(
        f"V1 v 0 24\nV2 c 0 5\nV3 clr 0 PWL(0 0 50n 0 60n 5 {4 * step} 5 {4 * step + 1e-8} 0)\n{lines}"
        + digit("d", data, step, high)
        + "".join(f"R{o} v {o} 240\n" for o in outs)
        + f"X1 s0 s1 s2 d g clr {' '.join(outs)} c 0 {name}\n.tran {7 * step}",
        name,
    )
    assert clear[4] == 0
    wanted = [[5], [5, 2], [2], [2], [], [], []]
    for k, on in enumerate(wanted):
        assert outputs(s, (k + 0.95) * step, outs) == [int(n in on) for n in range(8)], k
    assert outputs(s, 5.6 * step, outs) == [int(n == 3) for n in range(8)]
    drop = at(s["v(d2)"], 3.9 * step)
    assert drop / (24 - drop) * 240 == pytest.approx(ohms, rel=0.03)


@pytest.mark.parametrize("name, clamp", [("TPIC6B273", 50), ("TPIC6273", 45)])
def test_power_register(logic_sim, name, clamp):
    pins = ["c", "0", "c", "c", "0", "0", "0", "c"]
    outs = [f"d{k}" for k in range(1, 9)]
    s = run(
        "V1 v 0 24\nV2 c 0 5\nVk k 0 PULSE(0 5 2u 10n 10n 1u 50u)\n"
        "Vc clr 0 PULSE(5 0 20u 10n 10n 10u 50u)\n"
        + "".join(f"R{o} v {o} 240\n" for o in outs[:7])
        + "L8 v d8 5m\n"
        + f"X1 {' '.join(pins)} k clr {' '.join(outs)} c 0 {name}\n.tran 0 40u 0 50n",
        name,
    )
    assert outputs(s, 1.9e-6, outs) == [0] * 8
    assert outputs(s, 10e-6, outs) == [int(p == "c") for p in pins]
    assert outputs(s, 35e-6, outs[:7]) == [0] * 7
    assert s["v(d8)"].y.max() == pytest.approx(clamp, abs=1.5)
    assert np.all(np.isfinite(s["v(d8)"].y))
