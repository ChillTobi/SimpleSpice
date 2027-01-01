"""Writes more_drivers.lib: bridges for DC motors, stepper drivers and low-side drivers.

Own models with the typical values of the makers' datasheets. Run it from anywhere:
python3 tools/make_motor_drivers.py
"""

from pathlib import Path

HEADER = """* More motor drivers for SimpleSpice, own models with the typical values of the datasheets.
* Written by tools/make_motor_drivers.py, change the values there.
"""

BRIDGE = "vm in1 in2"
# what the high sides h1, h2 and the low sides l1, l2 do, from the inputs as 0 or 1
COAST = ("V(a)*(1-V(b))", "V(b)", "V(b)*(1-V(a))", "V(a)")  # 00 off, 11 both low
COAST_HIGH = ("V(a)", "V(b)*(1-V(a))", "V(b)", "V(a)*(1-V(b))")  # 00 off, 11 both high
DIRECT = ("V(a)", "1-V(a)", "V(b)", "1-V(b)")  # each output follows its input
PHASE = ("V(a)*V(b)", "(1-V(a))*V(b)", "(1-V(a))*V(b)", "V(a)*V(b)")  # a is the direction, b is on
PHASE_BRAKE = ("V(a)*V(b)", "1-V(a)*V(b)", "(1-V(a))*V(b)", "1-(1-V(a))*V(b)")  # b = 0: both low


def leg(
    name: str,
    high: str,
    low: str,
    sense: str,
    rh: float,
    rl: float,
    amps: float,
    dead: str,
    rise: str,
    stop: bool = False,
) -> str:
    """One half-bridge: the commands high and low become currents of two switches with diodes."""
    k = name
    return f"""Bp{k} p{k} 0 V={high}
Bq{k} q{k} 0 V={low}
Ah{k} p{k} ok{" nd 0" if stop else " 0 0"} 0 0 h{k} 0 AND Td={dead} Trise={rise}
Ag{k} q{k} {"n" if stop else "0"} 0 0 0 0 g{k} 0 OR Td=1n
Al{k} g{k} ok 0 0 0 0 l{k} 0 AND Td={dead} Trise={rise}
Bh{k} hi{k} o{k} I={amps:g}*max(V(h{k})-V(l{k}),0)*tanh(V(hi{k},o{k})/{amps * rh:.4g})
Vh{k} vm hi{k} 0
Bl{k} o{k} s{k} I={amps:g}*max(V(l{k})-V(h{k}),0)*tanh(V(o{k},s{k})/{amps * rl:.4g})
Vs{k} s{k} {sense} 0
Dh{k} o{k} vm DB
Dl{k} {sense} o{k} DB
Rb{k} o{k} gnd 1Meg
Co{k} o{k} x{k} 200p
Rx{k} x{k} gnd 50
Vo{k} o{k} out{"" if k == "0" else k} 0"""


def head(name: str, pins: str, on: float, off: float, quiet: str) -> str:
    return f""".subckt {name} {pins}
X1 vm gnd ok0 SSP_UVLO Von={on:g} Voff={off:g}
* everything is off for the first microsecond, so that the limit of the current starts well
Vst st 0 PWL(0 0 1u 1)
Bq vm gnd I={quiet}*tanh(max(V(vm,gnd),0))"""


def level(pin: str, node: str, threshold: float, hysteresis: float = 0.1, pull: str = "100k") -> str:
    return (
        f"Ri{node} {pin} gnd {pull}\n"
        f"Ai{node} {pin} gnd 0 0 0 0 {node} 0 SCHMITT Vt={threshold:g} Vh={hysteresis:g} Td=20n"
    )


def limited(excess: str, delay: str, pause: str) -> str:
    """Both outputs are low for a time when the excess of the current is above zero."""
    return f"""Bs s0 0 V={excess}
Rs0 s0 s 1k
Cs0 s 0 300p
A1 s 0 0 0 0 0 trip 0 SCHMITT Vt=0 Vh=1m Td={delay}
A2 trip 0 0 0 0 0 td 0 BUF Td={pause}
* set and reset never meet: the reset waits until the current is below the limit
A3 trip 0 0 0 0 0 set 0 BUF Td=5n
A4 trip set 0 0 0 low 0 0 OR Td=1n
A5 td low 0 0 0 0 res 0 AND Td=1n
A6 set res 0 0 0 0 dec 0 SRFLOP Td=5n
A7 dec 0 0 0 0 nd 0 0 BUF Td=1n"""


def bridge(
    name: str,
    pins: str,
    logic: tuple[str, str, str, str],
    ron: tuple[float, float],
    amps: float,
    *,
    uvlo: tuple[float, float] = (7.6, 7.3),
    threshold: float = 1.4,
    inputs: str = "in1 in2",
    enable: str = "",
    sense: str = "gnd",
    excess: str = "",
    delay: str = "3u",
    pause: str = "20u",
    dead: str = "300n",
    rise: str = "150n",
    quiet: str = "3m",
    extra: str = "",
    logic_supply: bool = False,
    switching: float | None = None,
) -> str:
    """A full bridge. Without an excess there is no limit of the current."""
    first, second = inputs.split()
    lines = [head(name, pins, *uvlo, quiet), level(first, "a", threshold), level(second, "b", threshold)]
    if logic_supply:
        lines.append("X2 vcc gnd ok1 SSP_UVLO Von=1.7 Voff=1.6")
    on = "ok0 st" + (" ok1" if logic_supply else "")
    if enable:
        lines.append(level(enable, "e", threshold))
        on += " e"
    lines.append(f"A0 {on} {'0 ' * (5 - len(on.split()))}0 ok 0 AND Td=10n")
    h1, l1, h2, l2 = logic
    if excess:
        lines.append(limited(excess, delay, pause))
        lines.append(
            f"Bi any 0 V=max(max({h1},{l1}),max({h2},{l2}))\nAn dec any 0 0 0 0 n 0 AND Td=1n Trise=10n"
        )
    amps = switching or amps * 2
    lines += [
        leg("1", h1, l1, sense, *ron, amps, dead, rise, bool(excess)),
        leg("2", h2, l2, sense, *ron, amps, dead, rise, bool(excess)),
    ]
    if sense != "gnd":
        lines.append(f"Rl {sense} gnd 1Meg\nCl {sense} gnd 100p")
    if extra:
        lines.append(extra)
    return "\n".join([*lines, ".model DB D(Is=1e-12 Rs=0.05 Cjo=100p)", ".ends"])


def half(
    name: str,
    ron: tuple[float, float],
    amps: float,
    *,
    uvlo: tuple[float, float] = (7.6, 7.3),
    pins: str = "vm in en gnd out",
    threshold: float = 1.4,
    dead: str = "300n",
    rise: str = "150n",
    quiet: str = "1.5m",
    extra: str = "",
    logic_supply: bool = False,
) -> str:
    """One half-bridge: EN switches it on and IN chooses the high or the low side."""
    on = "ok0 st e" + (" ok1" if logic_supply else "")
    lines = [head(name, pins, *uvlo, quiet), level("in", "a", threshold), level("en", "e", threshold)]
    if logic_supply:
        lines.append("X2 vcc gnd ok1 SSP_UVLO Von=1.7 Voff=1.6")
    lines += [
        f"A0 {on} {'0 ' * (5 - len(on.split()))}0 ok 0 AND Td=10n",
        leg("0", "V(a)", "1-V(a)", "gnd", *ron, amps * 2, dead, rise),
    ]
    if extra:
        lines.append(extra)
    return "\n".join([*lines, ".model DB D(Is=1e-12 Rs=0.05 Cjo=100p)", ".ends"])


REFERENCE = "Rvr vref gnd 5Meg"


def dc_motors() -> list[str]:
    found = []
    # PHASE and ENABLE, limit VREF / (5 RISEN)
    for name, ohms, amps, gain, start in (
        ("DRV8802", (0.63, 0.65), 1.6, 5, 7.8),
        ("DRV8812", (0.63, 0.65), 1.6, 5, 7.8),
        ("DRV8813", (0.2, 0.2), 2.5, 5, 7.8),
        ("DRV8814", (0.2, 0.2), 2.5, 5, 7.6),
        ("DRV8828", (0.32, 0.33), 3, 5, 7.8),
        ("DRV8829", (0.1, 0.1), 5, 5, 7.8),
        ("DRV8840", (0.1, 0.1), 5, 5, 7.8),
        ("DRV8881E", (0.33, 0.3), 2.5, 6.6, 6.2),
    ):
        found.append(
            bridge(
                name,
                "vm ph en vref isen gnd out1 out2",
                PHASE,
                ohms,
                amps,
                inputs="ph en",
                uvlo=(start, start - 0.3),
                sense="isen",
                excess=f"V(isen,gnd)-V(vref,gnd)/{gain:g}",
                extra=REFERENCE,
            )
        )
    for name, ohms, amps, gain, start, logic in (
        ("DRV8841", (0.2, 0.2), 2.5, 5, 7.8, DIRECT),
        ("DRV8842", (0.1, 0.1), 5, 5, 7.8, DIRECT),
        ("DRV8843", (0.2, 0.2), 2.5, 5, 7.8, COAST),
        ("DRV8848", (0.55, 0.35), 2, 6.6, 3.8, COAST),
    ):
        found.append(
            bridge(
                name,
                f"{BRIDGE} vref isen gnd out1 out2",
                logic,
                ohms,
                amps,
                uvlo=(start, start - 0.3),
                sense="isen",
                excess=f"V(isen,gnd)-V(vref,gnd)/{gain:g}",
                extra=REFERENCE,
            )
        )
    found += [
        bridge(
            name,
            "vm ph en isen gnd out1 out2",
            PHASE_BRAKE,
            (0.48, 0.35),
            2.8,
            inputs="ph en",
            uvlo=(6.5, 6.2),
            sense="isen",
            excess="V(isen,gnd)-0.5",
            dead="600n",
            quiet="6m",
        )
        for name in ("DRV8800", "DRV8801")
    ]
    for name, ohms, amps, volts, start in (
        ("DRV8833C", (1.005, 0.73), 1, 0.2, 2.6),
        ("DRV8411", (0.2, 0.2), 4, 0.2, 1.6),
        ("DRV8847", (0.52, 0.45), 1, 0.15, 2.6),
    ):
        found.append(
            bridge(
                name,
                f"{BRIDGE} nsleep isen gnd out1 out2",
                COAST,
                ohms,
                amps,
                threshold=1.1,
                enable="nsleep",
                uvlo=(start, start - 0.1),
                sense="isen",
                excess=f"V(isen,gnd)-{volts:g}",
                quiet="1.5m",
            )
        )
    low_sides = "(max(I(Vs1),0)+max(I(Vs2),0))"
    for name, ohms, amps, gain, start, logic, pause, current in (
        ("DRV8213", (0.12, 0.12), 4, 205, 1.6, COAST, "20u", low_sides),
        ("DRV8411A", (0.2, 0.2), 4, 200, 1.6, COAST, "20u", low_sides),
        ("DRV8262", (0.05, 0.05), 8, 212, 4.35, COAST_HIGH, "16u", "(max(I(Vh1),0)+max(I(Vh2),0))"),
    ):
        found.append(
            bridge(
                name,
                f"{BRIDGE} vref ipropi gnd out1 out2",
                logic,
                ohms,
                amps,
                threshold=1.1,
                uvlo=(start, start - 0.1),
                excess="V(ipropi,gnd)-V(vref,gnd)",
                delay="2u",
                pause=pause,
                extra=f"""{REFERENCE}
Vip vip gnd 5
Bip vip ipropi I={gain}u*{current}*tanh(max(V(vip,ipropi),0)*20)
Rcs ipropi gnd 1Meg""",
            )
        )
    found.append(
        bridge(
            "DRV8256P",
            f"{BRIDGE} vref gnd out1 out2",
            DIRECT,
            (0.083, 0.082),
            6.4,
            threshold=1.1,
            uvlo=(4.35, 4.25),
            excess=f"{low_sides}-V(vref,gnd)/0.66",
            delay="1.5u",
            pause="16u",
            quiet="5m",
            extra=REFERENCE,
        )
    )
    found += [
        bridge(
            "DRV8837C",
            "vm vcc in1 in2 nsleep gnd out1 out2",
            COAST,
            (0.5, 0.5),
            1,
            threshold=0.9,
            enable="nsleep",
            uvlo=(0.1, 0.05),
            logic_supply=True,
            quiet="0.3m",
            dead="150n",
        ),
        bridge(
            "DRV8836",
            "vm in1 in2 gnd out1 out2",
            COAST,
            (0.153, 0.152),
            1.5,
            threshold=0.9,
            uvlo=(1.9, 1.8),
            quiet="0.7m",
            dead="150n",
        ),
    ]
    # the limits of L6207 and L6227 are VREF at the sense resistor
    for name, ohms, amps in (("L6201", 0.3, 1), ("L6202", 0.3, 1.5), ("L6203", 0.3, 4)):
        found.append(
            bridge(
                name,
                f"{BRIDGE} en isen gnd out1 out2",
                DIRECT,
                (ohms, ohms),
                amps,
                enable="en",
                uvlo=(11, 10),
                sense="isen",
                quiet="10m",
                switching=6,
            )
        )
    for name, high, low, amps in (
        ("L6205", 0.34, 0.28, 2.8),
        ("L6206", 0.34, 0.28, 2.8),
        ("L6225", 0.74, 0.73, 1.4),
        ("L6226", 0.74, 0.73, 1.4),
    ):
        found.append(
            bridge(
                name,
                f"{BRIDGE} en isen gnd out1 out2",
                DIRECT,
                (high, low),
                amps,
                enable="en",
                uvlo=(7, 6),
                sense="isen",
                quiet="5m",
                dead="1u",
            )
        )
    for name, high, low, amps in (("L6207", 0.34, 0.28, 2.8), ("L6227", 0.74, 0.73, 1.4)):
        found.append(
            bridge(
                name,
                f"{BRIDGE} en vref isen gnd out1 out2",
                DIRECT,
                (high, low),
                amps,
                enable="en",
                uvlo=(7, 6),
                sense="isen",
                excess="V(isen,gnd)-V(vref,gnd)",
                delay="1.5u",
                pause="20u",
                quiet="5m",
                dead="1u",
                extra=REFERENCE,
            )
        )
    for name, ohms, amps, start in (
        ("STSPIN240", 0.2, 1.3, 1.7),
        ("STSPIN250", 0.1, 2.6, 1.7),
        ("STSPIN840", 0.5, 1.5, 6),
    ):
        found.append(
            bridge(
                name,
                "vm ph pwm en vref isen gnd out1 out2",
                PHASE_BRAKE,
                (ohms, ohms),
                amps,
                inputs="ph pwm",
                enable="en",
                uvlo=(start, start - 0.1),
                sense="isen",
                excess="V(isen,gnd)-V(vref,gnd)",
                delay="1.5u",
                pause="37u",
                quiet="1.5m",
                dead="150n",
                extra=REFERENCE,
            )
        )
    return found


def lmd18200(name: str, sense: bool) -> str:
    """DIR, BRAKE and PWM. Brake uses both high sides or both low sides, as DIR says."""
    high = "V(p)*(1-V(b))"  # a normal drive
    brake = "max((1-V(p))*(1-V(b)),V(p)*V(b))"  # PWM low, or BRAKE and PWM high
    logic = (
        f"{high}*V(a)+{brake}*V(a)",
        f"{high}*(1-V(a))+{brake}*(1-V(a))",
        f"{high}*(1-V(a))+{brake}*V(a)",
        f"{high}*V(a)+{brake}*(1-V(a))",
    )
    pins = "vm dir brake pwm cs gnd out1 out2" if sense else "vm dir brake pwm isen gnd out1 out2"
    extra = (
        ""
        if not sense
        else """
Vip vip gnd 12
Bip vip cs I=377u*(max(I(Vh1),0)+max(I(Vh2),0))*tanh(max(V(vip,cs),0)*20)
Rcs cs gnd 10Meg
Ccs cs gnd 100p"""
    )
    return bridge(
        name,
        pins,
        logic,
        (0.33, 0.33),
        3,
        inputs="dir brake",
        uvlo=(9.5, 9),
        sense="gnd" if sense else "isen",
        dead="300n",
        quiet="13m",
        extra=level("pwm", "p", 1.4) + extra,
    )


def automotive() -> list[str]:
    """INA and INB choose the sides, PWM lets the low sides work."""
    found = []
    logic = ("V(a)", "(1-V(a))*V(p)", "V(b)", "(1-V(b))*V(p)")
    for name, high, low, amps, ratio, threshold in (
        ("VNH2SP30", 0.014, 0.005, 30, 11370, 2.2),
        ("VNH3SP30", 0.023, 0.011, 30, 0, 2.4),
        ("VNH5019A", 0.012, 0.006, 30, 7030, 1.5),
        ("VNH5050A", 0.026, 0.02, 30, 5030, 1.5),
        ("VNH5180A", 0.115, 0.0535, 8, 810, 1.5),
    ):
        pins = f"vm ina inb en pwm {'cs ' if ratio else ''}gnd out1 out2"
        extra = level("pwm", "p", threshold)
        if ratio:
            extra += f"""
Vip vip gnd 5
Bip vip cs I=(max(I(Vh1),0)*V(a)*(1-V(b))+max(I(Vh2),0)*V(b)*(1-V(a)))/{ratio}*tanh(max(V(vip,cs),0)*20)
Rcs cs gnd 10Meg
Ccs cs gnd 100p"""
        found.append(
            bridge(
                name,
                pins,
                logic,
                (high, low),
                amps,
                threshold=threshold,
                inputs="ina inb",
                enable="en",
                uvlo=(5.4, 4.9),
                dead="1u",
                rise="500n",
                quiet="5m",
                extra=extra,
            )
        )
    return found


def halves() -> list[str]:
    found = [
        half(name, ohms, amps, uvlo=(start, start - 0.3), dead=dead)
        for name, ohms, amps, start, dead in (
            ("DRV8313", (0.24, 0.24), 2.5, 7.6, "300n"),
            ("DRV8816", (0.48, 0.35), 2.8, 6.5, "500n"),
            ("DRV8844", (0.24, 0.24), 2.5, 7.6, "300n"),
            ("DRV8952", (0.05, 0.05), 5, 4.35, "200n"),
            ("DRV8962", (0.05, 0.05), 5, 4.35, "200n"),
            ("L6234", (0.3, 0.3), 4, 6.5, "300n"),
            ("L6230", (0.73, 0.73), 1.4, 7, "1u"),
        )
    ]
    found.append(
        half(
            "DRV8839",
            (0.14, 0.14),
            1.8,
            pins="in en vcc vm gnd out",
            threshold=0.9,
            uvlo=(0.1, 0.05),
            dead="150n",
            quiet="0.3m",
            logic_supply=True,
        )
    )
    found.append(
        half(
            "BTS7960",
            (0.007, 0.009),
            43,
            pins="in en is vm gnd out",
            uvlo=(5.4, 4.9),
            threshold=1.6,
            dead="2u",
            rise="500n",
            quiet="2m",
            extra="""Vip vip gnd 5
Bip vip is I=max(I(Vh0),0)/8500*V(h0)*tanh(max(V(vip,is),0)*20)
Rcs is gnd 10Meg
Ccs is gnd 100p""",
        )
    )
    return found


# name, resistance of one switch, on while EN is low
STEPPERS = (
    ("DRV8424", 0.165, 0),
    ("DRV8425", 0.275, 0),
    ("DRV8426", 0.45, 0),
    ("DRV8428", 0.75, 0),
    ("DRV8434", 0.165, 0),
    ("DRV8436", 0.45, 0),
    ("DRV8452", 0.05, 0),
    ("DRV8461", 0.15, 0),
    ("DRV8811", 0.5, 1),
    ("DRV8818", 0.185, 1),
    ("DRV8824", 0.64, 1),
    ("DRV8834", 0.153, 1),
    ("DRV8846", 0.45, 1),
    ("DRV8880", 0.315, 2),
    ("DRV8884", 0.7, 2),
    ("DRV8885", 0.43, 2),
    ("DRV8886", 0.275, 2),
    ("STSPIN220", 0.2, 0),
    ("STSPIN820", 0.5, 0),
    ("L6208", 0.31, 0),
    ("L6228", 0.735, 0),
)


def stepper(name: str, ohms: float, kind: int) -> str:
    """Kind 0: on while EN is open or high, 1: open or low, 2: only while it is high."""
    enable = {
        0: "",
        1: "Ren en gnd 100k\nBe2 e2 gnd V=2.5-2.5*tanh(5*(V(en,gnd)-1.4))\n",
        2: "Ren en gnd 100k\n",
    }[kind]
    return (
        f".subckt {name} vm gnd step dir en a1 a2 b1 b2 params: I=1 Micro=1\n{enable}"
        f"X1 vm gnd step dir {'e2' if kind == 1 else 'en'} a1 a2 b1 b2 STEPDRV I={{I}} Micro={{Micro}} "
        f"Ron={ohms:g}\n.ends"
    )


def switch(out: str, command: str, ohms: float, clamp: float) -> str:
    """A MOSFET to ground that clamps its voltage."""
    return (
        f"Bo{out} {out} gnd I=V({out},gnd)*(V({command})/{ohms:g}+0.1n)"
        f"+(V({out},gnd)>{clamp:g} ? (V({out},gnd)-{clamp:g})/2 : 0)\n"
        f"Dg{out} gnd {out} DB\nCo{out} {out} gnd 40p"
    )


def latches(name: str, ohms: float, clamp: float) -> str:
    """The 259: S0 to S2 choose the output that takes D while G is low."""
    lines = [f".subckt {name} s0 s1 s2 d g clr {' '.join(f'd{k}' for k in range(8))} vcc gnd"]
    for pin in ("s0", "s1", "s2", "d", "g", "clr"):
        lines += [
            f"R{pin} {pin} gnd 100Meg",
            f"A{pin} {pin} gnd 0 0 0 n{pin} x{pin} 0 SCHMITT Vt=1.5 Vh=0.2 Td=5n",
        ]
    for k in range(8):
        chosen = " ".join(("x" if k >> n & 1 else "n") + f"s{n}" for n in range(3))
        # with CLR low the others are off, and the chosen one follows D while G is low
        lines += [
            f"As{k} {chosen} ng xd 0 set{k} 0 AND Td=20n",
            f"Ar{k} {chosen} ng nd 0 rs{k} 0 AND Td=20n",
            f"Bc{k} c{k} 0 V=max(V(rs{k}),V(nclr)*(1-V(set{k})))",
            f"Af{k} set{k} c{k} 0 0 0 0 h{k} 0 SRFLOP Td=40n",
            f"Ab{k} h{k} 0 0 0 0 0 w{k} 0 BUF Td=30n Trise=200n",
            switch(f"d{k}", f"w{k}", ohms, clamp),
        ]
    lines += ["Bq vcc gnd I=20u*tanh(max(V(vcc,gnd),0))", ".model DB D(Is=1e-12 Rs=0.5)", ".ends"]
    return "\n".join(lines)


def register(name: str, ohms: float, clamp: float) -> str:
    """The 273: eight flip-flops."""
    lines = [
        f".subckt {name} {' '.join(f'i{k}' for k in range(1, 9))} clk clr "
        f"{' '.join(f'd{k}' for k in range(1, 9))} vcc gnd",
        "Rk clk gnd 100Meg",
        "Ak clk gnd 0 0 0 0 ck 0 SCHMITT Vt=1.5 Vh=0.2 Td=5n",
        "Rc clr gnd 100Meg",
        "Ac clr gnd 0 0 0 nclr 0 0 SCHMITT Vt=1.5 Vh=0.2 Td=5n",
    ]
    for k in range(1, 9):
        lines += [
            f"Ri{k} i{k} gnd 100Meg",
            f"Ai{k} i{k} gnd 0 0 0 0 x{k} 0 SCHMITT Vt=1.5 Vh=0.2 Td=5n",
            f"Af{k} x{k} 0 ck 0 nclr 0 h{k} 0 DFLOP Td=40n",
            f"Ab{k} h{k} 0 0 0 0 0 w{k} 0 BUF Td=30n Trise=200n",
            switch(f"d{k}", f"w{k}", ohms, clamp),
        ]
    lines += ["Bq vcc gnd I=20u*tanh(max(V(vcc,gnd),0))", ".model DB D(Is=1e-12 Rs=0.5)", ".ends"]
    return "\n".join(lines)


def low_sides() -> list[str]:
    found = []
    # name, resistance, threshold, lowest voltage at COM, resistance at the input
    for name, ohms, threshold, supply, pull in (
        ("TPL7407L", 2.1, 1.2, 7, "1Meg"),
        ("TPL7407LA", 2.15, 1.2, 5.5, "1Meg"),
    ):
        found.append(f""".subckt {name} in out com gnd
Rp in gnd {pull}
Dz in z DZ
Rz z gnd 50k
Bx x 0 V=(0.5+0.5*tanh((V(in,gnd)-{threshold})*12))*(0.5+0.5*tanh((V(com,gnd)-{supply})*2))
Ax x 0 0 0 0 0 w 0 BUF Td=200n Trise=100n
Bo out gnd I=V(w)*0.6*tanh(V(out,gnd)/{0.6 * ohms:g})
D1 out com DC
D2 gnd out DC
Rq com gnd 2Meg
.model DC D(Is=1e-10 N=1.6 Rs=1.6)
.model DZ D(Is=1e-14 Bv=6.4 Ibv=10u)
.ends""")
    found.append(""".subckt ULN2003LV in out com gnd
Rp in gnd 300k
Bx x 0 V=0.5+0.5*tanh((V(in,gnd)-1.1)*10)
Ax x 0 0 0 0 0 w 0 BUF Td=25n Trise=10n
Bo out gnd I=V(w)*0.2*tanh(V(out,gnd)/0.8)
D1 out com DC
D2 gnd out DC
.model DC D(Is=1e-10 N=1.6 Rs=2)
.ends""")
    found.append(""".subckt ULN2003B in out com gnd
Rb in b 2.7k
Q1 out b x QD 0.3
Q2 out x gnd QD
R1 b x 7.2k
R2 x gnd 3k
D1 out com DC
D2 gnd out DC
.model QD NPN(Is=2e-14 Bf=110 Vaf=100 Ikf=1 Rc=0.8 Re=0.95 Cje=30p Cjc=15p Tf=2n Tr=100n)
.model DC D(Is=1e-12 N=1.3 Rs=1.5)
.ends""")
    found.append(f""".subckt DRV8803 in en clamp gnd out vm
{level("in", "a", 1.4)}
{level("en", "e", 1.4)}
X1 vm gnd ok SSP_UVLO Von=7.8 Voff=7.5
Bx x 0 V=V(a)*(1-V(e))*V(ok)
Ax x 0 0 0 0 0 w 0 BUF Td=150n Trise=150n
Bo out gnd I=V(w)*4*tanh(V(out,gnd)/2)
D1 out clamp DC
D2 gnd out DC
Ro out gnd 10Meg
Bq vm gnd I=1.6m*tanh(max(V(vm,gnd),0))
.model DC D(Is=1e-10 N=1.5 Rs=0.15)
.ends""")
    found += [
        latches("TPIC6B259", 5, 50),
        latches("TPIC6259", 1.3, 45),
        latches("TPIC6A259", 1, 50),
        register("TPIC6B273", 5, 50),
        register("TPIC6273", 1.3, 45),
    ]
    return found


def models() -> str:
    parts = [
        *dc_motors(),
        lmd18200("LMD18200", True),
        lmd18200("LMD18201", False),
        *automotive(),
        *halves(),
        *(stepper(*row) for row in STEPPERS),
        *low_sides(),
    ]
    return HEADER + "\n".join(parts) + "\n"


if __name__ == "__main__":
    target = Path(__file__).parents[1] / "src/simplespice/library/more_drivers.lib"
    target.write_text(models(), encoding="utf-8", newline="\n")
    print(target, target.read_text(encoding="utf-8").count(".subckt"))
