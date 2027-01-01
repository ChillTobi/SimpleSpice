"""Writes src/simplespice/library/more_tubes.lib: more electron tubes, set to an operating point.

The operating points are typical ones from memory, not checked against a datasheet, and so are the
ratings. The capacitances are rough values. The models are TRIODE, PENTODE and RECTUBE of tubes.lib.
Run it again after a change: python tools/make_more_tubes.py
"""

import math
from dataclasses import dataclass
from pathlib import Path

FILE = Path(__file__).parents[1] / "src/simplespice/library/more_tubes.lib"
HEADER = """\
* More electron tubes for SimpleSpice. Written by tools/make_more_tubes.py, do not edit.
* Each is set to a typical operating point from memory (current, transconductance and gain).
"""
# A glow discharge: lights at Vstrike, then holds Vhold and R for each ampere more.
GLOW = """\
.subckt GLOWTUBE a k params: Vhold=147 R=170 Vstrike=160
Bv v 0 V=V(a,k)
A1 v 0 0 0 0 0 s 0 SCHMITT Vt={(Vstrike+Vhold*0.9)/2} Vh={(Vstrike-Vhold*0.9)/2} Trise=5u
Bi a k I=V(s)*max(V(a,k)-{Vhold},0)/{R}
Rp a k 1G
Ca a k 3p
.ends
"""


@dataclass(frozen=True)
class Triode:
    use: str
    mu: float
    anode: float            # volts
    grid: float
    current: float          # mA
    gm: float               # mS
    most: tuple             # volts and watts
    caps: tuple = (1.5, 1.8, 0.5)      # pF: grid to anode, grid to cathode, anode to cathode
    other: str = ""
    twin: bool = True


@dataclass(frozen=True)
class Pentode:
    use: str
    anode: float
    screen: float
    grid: float
    current: float
    screen_current: float
    gm: float
    ohms: float             # of the anode
    most: tuple
    caps: tuple = (0.5, 10, 6)
    other: str = ""
    knee: float = 14        # volts at which the anode takes over


SMALL, DRIVE, POWER, RADIO = ("small signals", "drivers and small signals",
                              "the output of amplifiers", "radio")
TRIODES = {
    "12BH7A": Triode(DRIVE, 16.5, 250, -10.5, 11.5, 3.1, (300, 3.5), (2.6, 3.2, 0.5)),
    "5751": Triode(SMALL, 70, 250, -3, 1.1, 1.2, (300, 0.8), (1.4, 1.4, 0.46)),
    "5814A": Triode(DRIVE, 17, 250, -8.5, 10.5, 2.2, (300, 2.75), (1.5, 1.6, 0.5)),
    "6922": Triode(SMALL, 33, 90, -1.3, 15, 12.5, (220, 1.5), (1.4, 3.3, 1.8), "E88CC"),
    "6N1P": Triode(SMALL, 35, 250, -4.5, 7.5, 4.35, (300, 2.2), (1.6, 3.1, 1.6)),
    "6N2P": Triode(SMALL, 100, 250, -1.5, 2.3, 2.1, (300, 1), (0.7, 2.25, 2.5)),
    "6N6P": Triode(DRIVE, 20, 120, -2, 30, 11, (300, 4.8), (3.5, 4.4, 1.7)),
    "6SL7GT": Triode(SMALL, 70, 250, -2, 2.3, 1.6, (300, 1), (2.8, 3, 3.8)),
    "6J5": Triode(DRIVE, 20, 250, -8, 9, 2.6, (300, 2.5), (3.4, 3.4, 3.6), twin=False),
    "6C4": Triode(DRIVE, 17, 250, -8.5, 10.5, 2.2, (300, 3.5), (1.6, 1.8, 1.3), "EC90", False),
    "6CG7": Triode(DRIVE, 20, 250, -8, 9, 2.6, (300, 3.5), (4, 2.3, 2.2), "6FQ7"),
    "6BQ7A": Triode(RADIO, 38, 150, -2, 9, 6.4, (250, 2), (1.2, 2.6, 1.2)),
    "ECC85": Triode(RADIO, 57, 250, -2.3, 10, 5.9, (300, 2.5), (1.5, 3, 1.2), "6AQ8"),
    "ECC99": Triode(DRIVE, 22, 150, -4, 18, 9.5, (400, 5), (5.1, 5.8, 0.9)),
    "5687": Triode(DRIVE, 17, 180, -7, 23, 8.5, (300, 4.2), (4, 4, 0.6)),
    "6AS7G": Triode("voltage regulators", 2, 135, -31, 125, 7, (250, 13), (11, 8, 3), "6080"),
    "6BX7GT": Triode(DRIVE, 10, 250, -16.5, 42, 7.6, (500, 10), (4.2, 5, 3.4)),
    "6BL7GT": Triode(DRIVE, 15, 250, -9, 40, 7, (500, 10), (4.2, 4.4, 0.9)),
    "12B4A": Triode(DRIVE, 6.5, 150, -17.5, 34, 6.3, (550, 5.5), (4.8, 5, 1.5), twin=False),
    "6AV6": Triode(SMALL, 100, 250, -2, 1.2, 1.6, (300, 0.5), (2, 2.2, 0.8), "EBC91", False),
    "6AT6": Triode(SMALL, 70, 250, -3, 1, 1.2, (300, 0.5), (2, 2.3, 1.1), "EBC90", False),
    "5670": Triode(RADIO, 35, 150, -2, 8.2, 5.5, (300, 1.5), (1.1, 2.2, 1)),
    "76": Triode(SMALL, 13.8, 250, -13.5, 5, 1.45, (250, 1.4), (2.8, 3.5, 2.5), twin=False),
    "45": Triode(POWER, 3.5, 250, -50, 34, 2.175, (275, 10), (7, 4, 3), twin=False),
    "50": Triode(POWER, 3.8, 450, -84, 55, 2.1, (450, 25), (7.1, 4.2, 3.4), twin=False),
    "71A": Triode(POWER, 3, 180, -40.5, 20, 1.7, (180, 5), (7.4, 3.2, 2.9), twin=False),
    "801A": Triode(POWER, 8, 600, -55, 30, 1.84, (600, 20), (6, 4.5, 1.5), twin=False),
    "211": Triode(POWER, 12, 1250, -80, 60, 3.3, (1250, 75), (14.5, 6, 5.5), twin=False),
    "845": Triode(POWER, 5.3, 1000, -155, 65, 3.1, (1250, 75), (13.5, 6, 6.5), twin=False),
}
PENTODES = {
    "5881": Pentode(POWER, 250, 250, -14, 75, 4.3, 6.1, 30e3, (400, 23), (0.4, 10.8, 7.5)),
    "6AQ5A": Pentode(POWER, 250, 250, -12.5, 45, 4.5, 4.1, 52e3, (275, 12), (0.4, 8, 8.5), "EL90"),
    "KT66": Pentode(POWER, 250, 250, -15, 85, 6.3, 6.3, 22.5e3, (500, 25), (1.1, 14.5, 10)),
    "EL95": Pentode(POWER, 250, 250, -9, 24, 4.5, 5, 80e3, (300, 6), (0.4, 5.3, 3.5), "6DL5"),
    "EL82": Pentode(POWER, 170, 170, -10.4, 53, 10, 9, 20e3, (300, 9), (1, 12, 6)),
    "EL86": Pentode(POWER, 170, 170, -12.5, 70, 5, 10, 23e3, (250, 12), (0.6, 13, 6.8), "6CW5"),
    "ECL82_P": Pentode(POWER, 170, 170, -11.5, 41, 8, 7.5, 16e3, (300, 7), (0.3, 9.3, 8), "6BM8"),
    "ECL86_P": Pentode(POWER, 250, 250, -7, 36, 6, 10, 48e3, (300, 9), (0.4, 10, 9.5), "6GW8"),
    "7189": Pentode(POWER, 250, 250, -7.3, 48, 5.5, 11.3, 38e3, (400, 12), (0.5, 10.8, 6.5)),
    "7591A": Pentode(POWER, 300, 300, -10, 60, 8, 10.2, 29e3, (550, 19), (0.25, 10, 5)),
    "6973": Pentode(POWER, 250, 250, -15, 46, 3.5, 4.8, 73e3, (440, 12), (0.4, 6, 6)),
    "50C5": Pentode(POWER, 110, 110, -7.5, 49, 4, 7.5, 10e3, (135, 5.5), (0.6, 13, 8.5)),
    "6F6": Pentode(POWER, 250, 250, -16.5, 34, 6.5, 2.5, 80e3, (375, 11), (0.2, 6.5, 13)),
    "6K6GT": Pentode(POWER, 250, 250, -18, 32, 5.5, 2.3, 90e3, (315, 8.5), (0.5, 5.5, 6)),
    "47": Pentode(POWER, 250, 250, -16.5, 31, 6, 2.5, 60e3, (250, 8), (1.2, 8.6, 13)),
    "807": Pentode("the output of amplifiers and transmitters", 250, 250, -14, 72, 5, 6, 22.5e3,
                   (600, 25), (0.2, 12, 7)),
    "6CB6": Pentode(RADIO, 200, 150, -2.2, 9.5, 2.8, 6.2, 600e3, (300, 2), (0.02, 6.5, 2)),
    "6AU6": Pentode(RADIO, 250, 150, -1, 10.6, 4.3, 5.2, 1e6, (300, 3), (0.004, 5.5, 5), "EF94"),
    "6AK5": Pentode(RADIO, 180, 120, -2, 7.7, 2.4, 5.1, 500e3, (180, 1.7), (0.02, 4, 2.8), "EF95"),
    "6SJ7": Pentode(SMALL, 250, 100, -3, 3, 0.8, 1.65, 1e6, (300, 2.5), (0.005, 6, 7)),
    "EF80": Pentode(RADIO, 170, 170, -2, 10, 2.5, 7.4, 500e3, (300, 2.5), (0.007, 7.5, 3.3), "6BX6"),
    "EF184": Pentode(RADIO, 200, 200, -2.5, 10, 4.1, 15, 380e3, (250, 2.5), (0.005, 10, 3), "6EJ7"),
    "EF91": Pentode(RADIO, 250, 250, -2, 10, 2.55, 7.65, 1e6, (300, 2.5), (0.008, 7, 2), "6AM6"),
    "12BY7A": Pentode("video amplifiers", 250, 180, -3.2, 26, 5.75, 11, 93e3, (400, 6.25),
                      (0.063, 10.2, 3.5)),
    "6CL6": Pentode("video amplifiers", 250, 150, -3, 30, 7, 11, 90e3, (300, 7.5), (0.12, 11, 5.5)),
    "6AG7": Pentode("video amplifiers", 300, 150, -3, 30, 7, 11, 130e3, (300, 9), (0.06, 13, 7.5)),
    "5879": Pentode("small signals with little noise", 250, 100, -3, 1.8, 0.4, 1, 2e6, (300, 1.25),
                    (0.11, 2.7, 2.4)),
}
# volts lost at mA, largest reverse voltage, mA
RECTIFIERS = {
    "5V4G": (25, 175, 1400, 175, ""), "5R4GY": (67, 250, 2800, 250, ""),
    "5U4G": (44, 225, 1550, 225, ""), "6X5GT": (22, 70, 1250, 70, "EZ35"),
    "EZ80": (20, 90, 1000, 90, "6V4"), "80": (60, 125, 1400, 125, ""),
    "6AX5GT": (50, 125, 1250, 125, ""),
}
# volts at the smallest and the largest current, these currents in mA, volts to light it
GLOWS = {
    "0A2": (149, 152, 5, 30, 160, "OA2"), "0B2": (107, 109, 5, 30, 125, "OB2"),
    "0A3": (73, 78, 5, 40, 100, "VR75"), "0B3": (88, 92, 5, 30, 110, "VR90"),
    "0C3": (106, 109, 5, 40, 115, "VR105"), "0D3": (149, 153, 5, 40, 160, "VR150"),
    "85A2": (84, 88, 1, 10, 115, "0G3"), "5651": (86, 89, 1.5, 3.5, 107, ""),
}


def softplus(x: float) -> float:
    return x if x > 40 else math.log1p(math.exp(x))


def triode_current(mu, ex, kg, kp, anode, grid) -> float:
    drive = kp * (1 / mu + grid / math.sqrt(300 + anode * anode))
    return 2 * (anode / kp * softplus(drive)) ** ex / kg


def triode(name: str, t: Triode) -> str:
    """Current and transconductance are exact, MU and EX are chosen so that the gain fits best."""
    best = None
    for ex in (1.4, 1.35, 1.45, 1.3, 1.5, 1.25):
        for step in range(-20, 21):
            mu = t.mu * (1 + step / 100)

            def at(kp, anode=t.anode, grid=t.grid, mu=mu, ex=ex):
                return triode_current(mu, ex, 1, kp, anode, grid)

            def steep(kp, at=at):
                return (at(kp, grid=t.grid + 0.01) - at(kp, grid=t.grid - 0.01)) / 0.02 / at(kp)
            low, high, wanted = 10.0, 3000.0, t.gm / t.current
            if (steep(low) - wanted) * (steep(high) - wanted) > 0:
                continue
            falling = steep(low) > steep(high)
            for _ in range(60):
                middle = math.sqrt(low * high)
                if (steep(middle) > wanted) == falling:
                    low = middle
                else:
                    high = middle
            gain = steep(low) * 2 / ((at(low, t.anode + 1) - at(low, t.anode - 1)) / at(low))
            error = abs(math.log(gain / t.mu)) + 0.02 * abs(ex - 1.4)
            if best is None or error < best[0]:
                best = error, mu, ex, at(low) / (t.current * 1e-3), low
    assert best, name
    error, mu, ex, kg, kp = best
    assert error < 0.17, (name, error)
    a, b, c = t.caps
    return (f".subckt {name} p g k\nX1 p g k TRIODE MU={mu:.4g} EX={ex} KG={kg:.4g} KP={kp:.4g} KVB=300 "
            f"Cgp={a}p Cgk={b}p Cpk={c}p\n.ends\n")


def pentode(name: str, t: Pentode) -> str:
    """The drive at the grid follows from the current and the transconductance."""
    ex = 1.35
    mu = 1.12 * t.screen / (ex * t.current / t.gm - t.grid)
    wanted = t.gm / t.current

    def flow(kp, grid=t.grid):
        return (t.screen / kp * softplus(kp * (1 / mu + grid / t.screen))) ** ex

    def steep(kp):
        return (flow(kp, t.grid + 0.01) - flow(kp, t.grid - 0.01)) / 0.02 / flow(kp)
    # the part of the current through Rp does not follow the grid
    ohms = max(t.ohms, 50 / (0.045 * t.current * 1e-3))
    share = 1 - t.anode / ohms / (t.current * 1e-3)
    wanted /= share
    kp = min((10 * 1.02 ** n for n in range(290)), key=lambda kp: abs(math.log(steep(kp) / wanted)))
    assert abs(steep(kp) / wanted - 1) < 0.03, (name, steep(kp) / wanted)
    kg = 2 * flow(kp) * math.atan(t.anode / t.knee) / (t.current * 1e-3 * share)
    kg2 = (t.grid + t.screen / mu) ** 1.5 / (t.screen_current * 1e-3)
    a, b, c = t.caps
    return (f".subckt {name} p g2 g1 k\nX1 p g2 g1 k PENTODE MU={mu:.4g} EX={ex} KG={kg:.4g} "
            f"KG2={kg2:.4g} KP={kp:.4g} KVB={t.knee} Rp={ohms:.4g} Cgp={a}p Cgk={b}p Cpk={c}p\n.ends\n")


def library() -> str:
    texts = [HEADER, *(triode(*item) for item in TRIODES.items()),
             *(pentode(*item) for item in PENTODES.items())]
    for name, (volts, amps, *_) in RECTIFIERS.items():
        texts.append(f".subckt {name} a1 a2 k\nX1 a1 a2 k RECTUBE I={amps}m Vf={volts}\n.ends\n")
    texts.append(GLOW)
    for name, (low, high, least, most, strike, _) in GLOWS.items():
        ohms = (high - low) / (most - least) * 1e3
        texts.append(f".subckt {name} a k\nX1 a k GLOWTUBE Vhold={low - ohms * least * 1e-3:.5g} "
                     f"R={ohms:.4g} Vstrike={strike}\n.ends\n")
    return "".join(texts)


if __name__ == "__main__":
    FILE.write_text(library(), encoding="utf-8", newline="\n")
    print(FILE)
