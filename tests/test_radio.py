"""The parts of radio.lib do what their descriptions and datasheets say."""

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from test_chips import at, crossings, mean
from test_library import run
from test_rf import level, tone

from simplespice.library import library

ROOT = Path(__file__).parents[1]
FILE = ROOT / "src/simplespice/library/radio.lib"
NAMES = set(
    re.findall(
        r"^\.(?:subckt|model) (\S+)",
        re.sub(r"(?ms)^(\.subckt \S+).*?^\.ends", r"\1", FILE.read_text(encoding="utf-8")),
        re.M,
    )
)
PARTS = [p for p in library().parts.values() if p.value in NAMES]


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind in kinds], ids=lambda p: p.id)


def test_every_part_is_in_the_catalogue():
    assert {n for n in NAMES if not n.startswith("SSP_")} == {p.value for p in PARTS}
    assert len(PARTS) == 326


def test_the_file_is_up_to_date():
    code = (
        "import sys; sys.path.insert(0, 'tools'); import make_radio as m; "
        "sys.exit(m.text() != m.LIB.read_text(encoding='utf-8'))"
    )
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False).returncode == 0


def ac(net, node, frequency, *models):
    found = run(f"{net}\n.ac lin 1 {frequency} {frequency}", *models)
    return complex(np.asarray(found[node].y)[0])


@of("NPN transistor", "PNP transistor")
def test_transition_frequency(part):
    """The current gain at a tenth of it is about ten, at 8 V and the usual current."""
    sign = 1 if part.kind[0] == "N" else -1
    found = []
    for amps in np.array([0.05, 0.1, 0.2, 0.35, 0.55]) * part.specs["IC"]:
        f = part.specs["fT"] / 10
        gain = abs(
            ac(
                f"Vc c 0 {8 * sign}\nI1 0 b DC {sign * amps / part.specs['hFE']} AC 1\nQ1 c "
                f"b 0 {part.value}",
                "i(vc)",
                f,
                part.value,
            )
        )
        found.append(gain * f)
    assert max(found) > 0.85 * part.specs["fT"] and min(found) < 1.15 * part.specs["fT"]


@of("Dual-gate MOSFET")
def test_second_gate_sets_the_gain(part):
    def gm(volts, amps=0.01):
        return abs(
            ac(
                "Vd v 0 10\nL1 v d 1\nV1 g 0 DC 0 AC 1\nV3 q 0 0\nC1 d q 1\nV4 g2 s "
                f"{volts}\nI1 s 0 {amps}\n"
                f"C2 s 0 1\nX1 d g2 g s {part.value}",
                "i(v3)",
                1e6,
                part.value,
            )
        )

    assert gm(4) == pytest.approx(part.specs["Gm"], rel=0.12)
    off = run(f"Vd d 0 10\nV1 g 0 0\nV4 g2 0 -5\nX1 d g2 g 0 {part.value}\n.tran 1u", part.value)
    assert abs(off["i(vd)"].y[-1]) < 1e-4


POWER = {
    "MRF134": (0.1, 0.1, 7, 2.3, 28),
    "MRF136": (0.5, 0.5, 24, 5.5, 28),
    "MRF137": (0.75, 0.5, 62, 11, 28),
    "MRF150": (6, 5, 400, 40, 50),
    "MRF151": (6, 5, 350, 15, 50),
    "BLF177": (6.2, 5, 480, 14, 50),
    "SD2931": (6, 10, 480, 18, 50),
    "ATF-54143": (0.41, 0.06, 1.99, 0.255, 3),
    "SAV-541": (0.39, 0.06, 1.95, 0.25, 3),
    "ATF-55143": (0.22, 0.01, 0.78, 0.16, 2.7),
    "ATF-34143": (0.23, 0.06, 0.96, 0.16, 4),
    "CGH40010": (0.7, 0.6, 4.5, 0.2, 28),
    "CGH40025": (1.4, 1.2, 9, 0.4, 28),
}


@pytest.mark.parametrize("name", POWER)
def test_transistors_of_transmitters_and_receivers(name):
    """Transconductance and capacitances."""
    gm, amps, ciss, crss, volts = POWER[name]
    net = f"Vd d 0 {volts}\nV1 g q AC 1\nVq q 0 {{}}\nM1 d g 0 0 {name}"
    low, high = -4.0, 10.0
    for _ in range(30):
        middle = (low + high) / 2
        drain = -run(net.format(middle) + "\n.tran 1u", name)["i(vd)"].y[-1]
        low, high = (middle, high) if drain < amps else (low, middle)
    bias = net.format(middle)
    assert abs(ac(bias, "i(vd)", 1e5, name)) == pytest.approx(gm, rel=0.15)
    off = net.format(-5 if "CGH" in name or "34143" in name else 0)
    w = 2 * np.pi * 1e6 * 1e-12
    assert abs(ac(off, "i(v1)", 1e6, name)) / w == pytest.approx(ciss, rel=0.15)
    assert abs(ac(off, "i(vd)", 1e6, name)) / w == pytest.approx(crss, rel=0.25)


@of("RF amplifier")
def test_amplifier(part):
    volts, amps = part.specs["Vout"], part.specs["Iq"]
    f, ohms = 1e8, 7 / amps
    net = (f"Vcc v 0 {volts + 7}\nRb v w {ohms}\nL1 w c 100u\n"
           f"C1 a i 10n\nX1 i c 0 {part.value}\nC2 c o 10n\nR2 o 0 50")
    gain = 20 * np.log10(level(net, "o", f, part.value))
    assert gain == pytest.approx(part.specs["GdB"], abs=0.6)
    assert level(net, "a", f, part.value) == pytest.approx(1, abs=0.1)  # matched
    found = run(f"{net}\nR9 a 0 50\n.tran 20u 40u 0 10n", part.value)
    assert -found["i(vcc)"].y[-1] == pytest.approx(amps, rel=0.05)
    assert found["v(c)"].y[-1] == pytest.approx(volts, rel=0.05)


@pytest.mark.parametrize("name", ["MMIC", "MAR-6", "ERA-5", "PGA-103"])
def test_compression(name):
    part = library().parts[name]
    p1, gain = part.specs["P1dB"], part.specs["GdB"]
    drive = np.sqrt(0.1 * 10 ** ((p1 - gain + 1) / 10)) * 2
    found = run(
        f"V9 s 0 SIN(0 {drive} 100Meg)\nR9 s a 50\nVc v 0 {part.specs['Vout']}\nL1 v c 1u\nC1 a i 100p\n"
        f"X1 i c 0 {name}\nC2 c o 100p\nR2 o 0 50\n.tran 0 1.5u 0 0.1n",
        name,
    )["v(o)"]
    assert 10 * np.log10(tone(found, 1e8, 1e-6) ** 2 / 0.1) == pytest.approx(p1, abs=0.6)


@of("RF mixer")
def test_mixer(part):
    lo = np.sqrt(0.1 * 10 ** (part.specs["LO"] / 10)) * 2
    found = run(
        f"V1 x 0 SIN(0 {lo} 100Meg)\nR1 x l 50\nV2 y 0 SIN(0 0.02 110Meg)\nR2 y r "
        f"50\nX1 l r i {part.value}\n"
        "R3 i 0 50\n.tran 0 600n 0 0.1n",
        part.value,
    )["v(i)"]
    assert 20 * np.log10(tone(found, 1e7, 1e-7) / 0.01) == pytest.approx(-part.specs["ILoss"], abs=0.5)
    assert tone(found, 1.1e8, 1e-7) < 2e-4


@of("RF transformer")
def test_transformer(part):
    ratio = part.specs["Zratio"]
    net = f"X1 a 0 b c d {part.value}\nR2 b d {50 * ratio}\nE1 q 0 b d 1"
    middle = (part.specs["Flo"] * part.specs["Fhi"]) ** 0.5
    assert level(net, "q", middle, part.value) == pytest.approx(ratio**0.5, rel=0.015)
    for f in (part.specs["Flo"], part.specs["Fhi"]):
        assert 0.6 * ratio**0.5 < level(net, "q", f, part.value) < 0.97 * ratio**0.5


@of("RF filter")
def test_filter(part):
    f, width, loss, ohms = (part.specs[k] for k in ("F", "Width", "ILoss", "Z0"))

    def db(at_):
        net = f"V1 s 0 AC 2\nR1 s a {ohms}\nX1 a b 0 {part.value}\nR2 b 0 {ohms}"
        return 20 * np.log10(abs(ac(net, "v(b)", f"{at_:.12g}", part.value)))

    assert db(f) == pytest.approx(-loss, abs=0.15)
    edges = [(f * f + width * width / 4) ** 0.5 + s * width / 2 for s in (-1, 1)]
    assert [db(e) for e in edges] == pytest.approx([-loss - 3] * 2, abs=0.35)
    assert db(f + 3 * width) < -loss - 35


@of("Varactor")
def test_varactor(part):
    c = [float(x) for x in re.findall(r"([\d.]+) pF at", part.info)]
    v = [float(x) for x in re.findall(r"pF at ([\d.]+) V", part.info)]
    steep = library().header(part.value)
    for pf, volts in zip(c, v, strict=True):
        amps = abs(
            ac(
                f"V1 k 0 DC {volts} AC 1\n{'X' if steep else 'D'}1 0 k {part.value}",
                "i(v1)",
                1e6,
                part.value,
            )
        )
        assert amps / (2 * np.pi * 1e6) * 1e12 == pytest.approx(pf, rel=0.01)


@of("PIN diode")
def test_pin_diode(part):
    def ohms(amps):
        return ac(f"I1 0 a DC {amps} AC 1\nX1 a 0 {part.value}", "v(a)", 1e8, part.value).real

    assert ohms(0.01) == pytest.approx(part.specs["Rs10"], rel=0.15)
    assert ohms(1e-4) > 3 * ohms(0.01)


def test_detector_diodes():
    """Diodes without bias see small signals, a silicon diode does not."""

    def volts(name):
        return mean(
            run(
                f"V1 a 0 SIN(0 0.1 1Meg)\nD1 a b {name}\nC1 b 0 1n\nR1 b 0 100k\n.tran 0 300u 250u 20n",
                name,
            )["v(b)"],
            250e-6,
        )

    assert volts("SMS7630") > 0.03 and volts("1N34A") > 0.02 and volts("HSMS-2850") > 0.03
    assert volts("1N4148") < 0.005


LOGS = {
    "AD8307": (0.025, -84),
    "AD8310": (0.024, -108),
    "AD8313": (0.018, -100),
    "AD8317": (-0.022, 15),
    "AD8318": (-0.025, 20),
    "AD8319": (-0.022, 15),
}


@pytest.mark.parametrize("name", LOGS)
def test_logarithmic_detector(name):
    slope, zero = LOGS[name]
    for dbm in (-45, -15):
        volts = 2 * np.sqrt(0.1 * 10 ** (dbm / 10))
        out = run(
            f"V9 s 0 SIN(0 {volts} 50Meg)\nR9 s a 50\nR8 a 0 {1 / (1 / 50 - 1 / 1100)}\nVc v 0 5\n"
            f"X1 a 0 v 0 o {name}\n.tran 0 1u 0 0.5n",
            name,
        )["v(o)"]
        assert mean(out, 8e-7) == pytest.approx(slope * (dbm - zero), abs=abs(slope) * 1)


def test_rms_detector():
    """A sine and a square wave with the same effective value give the same."""
    for wave in ("SIN(0 0.28284 50Meg)", "PULSE(-0.2 0.2 0 0.1n 0.1n 9.9n 20n)"):
        out = run(f"V1 a 0 {wave}\nVc v 0 5\nX1 a 0 o v AD8361\n.tran 0 1u 0 0.5n", "AD8361")["v(o)"]
        assert mean(out, 6e-7) == pytest.approx(1.5, rel=0.02)


@pytest.mark.parametrize(
    "name, control, gain",
    [
        ("AD603", 0.5, 30),
        ("AD603", 0, 10),
        ("AD603", -0.5, -10),
        ("AD8367", 0.95, 42.5),
        ("AD8367", 0.1, 0),
        ("VCA810", 0, -40),
        ("VCA810", -1, 0),
        ("VCA810", -2, 40),
    ],
)
def test_gain_follows_a_voltage(name, control, gain):
    part = {
        "AD603": "X1 c 0 i 0 n o p AD603",
        "AD8367": "X1 i c 0 o p AD8367",
        "VCA810": "X1 i 0 c 0 n o p VCA810",
    }
    net = (f"Vc c 0 {control}\nVp p 0 5\nVn n 0 -5\nV1 a 0 AC"
           f" 1m\nC1 a i 1\nR1 i 0 1Meg\n{part[name]}\nR2 o 0 10k")
    assert 20 * np.log10(abs(ac(net, "v(o)", 1e5, name)) * 1e3) == pytest.approx(gain, abs=0.3)


def db(net, node, f, *models):
    return 20 * np.log10(level(net, node, f, *models) + 1e-12)


def test_antenna_switches():
    for name, loss, apart, volts in (
        ("PE4259", 0.35, 30, 3),
        ("ADG918", 0.8, 43, 2.5),
        ("ADG919", 0.8, 37, 2.5),
        ("HMC349", 0.9, 55, 5),
    ):
        for high in (0, 1):
            net = f"Vd v 0 {volts}\nVc c 0 {high * volts}\nX1 a x y c v 0 {name}\nR1 x 0 50\nR2 y 0 50"
            on, off = ("y", "x") if high else ("x", "y")
            assert db(net, on, 1e9, name) == pytest.approx(-loss, abs=0.15)
            assert db(net, off, 1e9, name) == pytest.approx(-apart, abs=1.5)
    net = "Va p 0 {}\nVb q 0 {}\nX1 a x y p q AS179\nR1 x 0 50\nR2 y 0 50"
    assert (
        db(net.format(3, 0), "x", 1e9, "AS179") > -0.4 and db(net.format(3, 0), "y", 1e9, "AS179") < -24
    )
    assert (
        db(net.format(0, 3), "y", 1e9, "AS179") > -0.4 and db(net.format(0, 3), "x", 1e9, "AS179") < -24
    )


@pytest.mark.parametrize(
    "bits, loss",
    [
        (0, 0),
        (0b000001, 0.5),
        (0b000010, 1),
        (0b000100, 2),
        (0b001000, 4),
        (0b010000, 8),
        (0b100000, 16),
        (0b111111, 31.5),
    ],
)
def test_digital_attenuators(bits, loss):
    pins = " ".join("v" if bits >> k & 1 else "0" for k in range(5, -1, -1))
    other = " ".join("0" if bits >> k & 1 else "v" for k in range(5, -1, -1))
    for line in (f"Vd v 0 3\nX1 a b {pins} v 0 PE4302", f"Vd v 0 5\nX1 a b {other} v 0 HMC472"):
        name = line.split()[-1]
        assert db(line + "\nR1 b 0 50", "b", 1e8, name) == pytest.approx(-1.5 - loss, abs=0.05)
        assert level(line + "\nR1 b 0 50", "a", 1e8, name) == pytest.approx(1, abs=0.01)
        assert db(line.replace("X1 a b", "X1 b a") + "\nR1 b 0 50", "b", 1e8, name) == pytest.approx(
            -1.5 - loss, abs=0.05
        )


@pytest.mark.parametrize(
    "name, pins, by",
    [
        ("MB506", "0 0", 256),
        ("MB506", "v 0", 128),
        ("MB506", "0 v", 128),
        ("MB506", "v v", 64),
        ("MC12080", "0 0 0", 80),
        ("MC12080", "v 0 0", 40),
        ("MC12080", "v v 0", 20),
        ("MC12080", "v v v", 10),
    ],
)
def test_prescaler(logic_sim, name, pins, by):
    turns = 3.3 * by
    out = run(
        f"V1 s 0 SIN(0 0.2 500Meg)\nC1 s i 1n\nVc v 0 5\nX1 i {pins} v 0 o {name}\n"
        f".tran 0 {turns / 5e8} 0 0.1n",
        name,
    )["v(o)"]
    times = crossings(out, (out.y[len(out.y) // 4 :].max() + out.y[len(out.y) // 4 :].min()) / 2)
    assert np.ptp(out.y) > 1.2
    assert np.diff(times)[-1] * 5e8 == pytest.approx(by, abs=0.1)


def test_sa612():
    """About 17 dB from 50 ohm matched to 1.5 kohm, and the oscillator with a coil."""
    net = (
        "Vc v 0 6\nC1 r ina 10n\nC2 inb 0 10n\nV2 r 0 SIN(0 2m 45Meg)\nC3 l ob "
        "10n\nV3 l 0 SIN(0 0.3 44Meg)\n"
        "X1 ina inb 0 oa ob oe ob2 v SA612\n.tran 0 4u 0 1n"
    )
    found = run(net, "SA612")
    sizes = [tone(found["v(oa)"], f, 2e-6) / 2e-3 for f in (1e6, 89e6, 45e6)]
    assert 3 < sizes[0] < 12 and sizes[2] < 0.15 * sizes[0]
    assert -mean(found["i(vc)"], 2e-6) == pytest.approx(2.4e-3, rel=0.25)
    wave = run(
        "Vc v 0 PWL(0 0 1u 6)\nL1 v x 1u\nC0 x ob 10n\nC1 ob oe 68p\nC2 oe 0 68p\n"
        "C4 ina 0 10n\nC5 inb 0 10n\n"
        "X1 ina inb 0 oa ob oe ob2 v SA612\n.tran 0 30u 0 2n",
        "SA612",
    )["v(oe)"]
    tail = wave.y[wave.t > 25e-6]
    assert np.ptp(tail) > 0.2


def test_mc1496():
    """1 mA of bias, 1 kohm between the gain pins: the gain is RL / (RE + 2 re) for each product."""
    net = (
        "Vp p 0 12\nVe e 0 -8\nR1 p oa 3.9k\nR2 p ob 3.9k\nR3 bias 0 6.8k\nR4 g1 "
        "g2 1k\nV1 sp 0 SIN(0 50m 10k)\n"
        "V2 sn 0 0\nV3 cp 6 0\nVm 6 0 6\nV4 cn 6 SIN(0 0.3 1Meg)\n.tran 0 200u 0 20n\n"
        "X1 sp g1 g2 sn bias oa cp cn ob e MC1496"
    )
    found = run(net, "MC1496")["v(oa)"]
    sides = [tone(found, f, 1e-4) for f in (0.99e6, 1.01e6)]
    assert sides[0] == pytest.approx(sides[1], rel=0.05)
    assert sides[0] == pytest.approx(3900 / (1000 + 52) * 50e-3 * 2 / np.pi, rel=0.2)
    assert tone(found, 1e6, 1e-4) < 0.15 * sides[0]


def test_ca3046_mirror():
    found = run(
        "V1 v 0 5\nR1 v c3 4.3k\nX1 c1 c3 0 b2 c2 c3 c3 0 b4 c4 e4 b5 c5 e5 CA3046\nV2 c1 0 5\n"
        "R2 b2 0 1Meg\nR3 c2 0 1Meg\nR4 b4 0 1Meg\nR5 b5 0 1Meg\nR6 c4 0 1Meg\nR7 c5 0 1Meg\n"
        "R8 e4 0 1Meg\nR9 e5 0 1Meg\n.tran 1u",
        "CA3046",
    )
    assert -found["i(v2)"].y[-1] == pytest.approx(1e-3, rel=0.1)


def test_antennas():
    for name, ohms in (("DIPOLE", 73), ("FOLDED", 292), ("GROUNDPLANE", 36.5)):
        z = ac(f"I1 0 a AC 1\nX1 a 0 {name}", "v(a)", 145e6, name)
        assert z == pytest.approx(ohms, rel=0.01)
    # 1 mV per metre on half a metre, behind 10 pF with 10 pF across it
    assert abs(ac("X1 a 0 WHIP\nC1 a 0 10p", "v(a)", 1e7, "WHIP")) == pytest.approx(
        0.25e-3 * 2**0.5, rel=0.01
    )


def test_ferrite_rod():
    """In resonance the voltage is Q times the one that the field induces."""
    c = 1 / ((2 * np.pi * 1e6) ** 2 * 330e-6)
    found = [
        abs(ac(f"X1 a 0 c 0 FERRITEROD\nC1 a 0 {c}", n, 1e6, "FERRITEROD")) for n in ("v(a)", "v(c)")
    ]
    assert found[0] == pytest.approx(150 * 1e-5 * 2**0.5, rel=0.03)
    assert found[1] == pytest.approx(found[0] * 0.05 * 0.9, rel=0.03)


def test_coils_over_a_distance():
    volts = abs(ac("I1 0 a AC 1\nX1 a 0 c 0 COILLINK", "v(c)", 13.56e6, "COILLINK"))
    assert volts == pytest.approx(2 * np.pi * 13.56e6 * 0.1 * (1.2e-6 * 2.5e-6) ** 0.5, rel=0.01)


def test_if_transformer():
    peak = [abs(ac("I1 0 p AC 1u\nX1 p t 0 s 0 IFT", n, 455e3, "IFT")) for n in ("v(p)", "v(t)", "v(s)")]
    assert peak[0] == pytest.approx(70 / (2 * np.pi * 455e3 * 180e-12) * 1e-6, rel=0.02)
    assert peak[1] / peak[0] == pytest.approx(0.3, rel=0.01) and peak[2] / peak[0] == pytest.approx(
        0.05, rel=0.03
    )
    side = abs(ac("I1 0 p AC 1u\nX1 p t 0 s 0 IFT", "v(p)", 455e3 * (1 + 0.5 / 70), "IFT"))
    assert side == pytest.approx(peak[0] / 2**0.5, rel=0.03)


def impedance(net, f=1e6):
    """From the line with an open and with a shorted end."""
    both = [
        ac(f"I1 0 a AC 1\nX1 a 0 b 0 {net}\nR1 b 0 {r}", "v(a)", f, net.split()[0]) for r in ("1G", "1u")
    ]
    return abs((both[0] * both[1]) ** 0.5)


@pytest.mark.parametrize(
    "net, ohms",
    [
        ("STRIPLINE W=0.3m B=0.8m Er=4.4 Len=1", 55.5),
        ("STRIPLINE W=1.5m B=1m Er=1 Len=1", 48.5),
        ("COPLANAR W=1m S=1m Er=1 Len=1", 150.7),
        ("COPLANAR W=1m S=0.2m Er=4.4 Len=1", 56.8),
        ("COAXLINE Len=1", 47.5),
        ("COAXLINE Di=1m Do=3.5m Er=1 Len=1", 75.1),
        ("TWOWIRE Len=1", 442),
    ],
)
def test_lines_from_their_dimensions(net, ohms):
    assert impedance(net, 3e7) == pytest.approx(ohms, rel=0.03)


@of("Cable")
def test_cable(part):
    """Loss, match, and the delay of 10 m."""
    ohms, speed, loss = (part.specs[k] for k in ("Z0", "Vel", "Att"))
    s = run(
        f"V1 s 0 0 AC 2\nR1 s a {ohms}\nX1 a 0 b 0 {part.value} Len=10\nR2 b 0 "
        f"{ohms}\n.ac lin 3 99.9Meg 100.1Meg",
        part.value,
    )
    y = np.asarray(s["v(b)"].y)
    assert -20 * np.log10(abs(y[0])) == pytest.approx(loss / 10, rel=0.03, abs=0.01)
    assert abs(np.asarray(s["v(a)"].y)[0]) == pytest.approx(1, abs=0.002)
    delay = -np.angle(y[-1] / y[0]) / (2 * np.pi * 0.2e6)
    assert delay == pytest.approx(10 / (speed / 100 * 299792458), rel=0.06)


def test_radio_jfet():
    assert at(run("V1 d 0 10\nJ1 d 0 0 U310\n.tran 1u", "U310")["i(v1)"], 5e-7) == pytest.approx(
        -0.0365, rel=0.15
    )
