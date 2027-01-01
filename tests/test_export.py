# ruff: noqa: E501 - netlists are easier to read in long lines
"""Signals go into files, and a source can follow them."""

import wave

import numpy as np
import pytest

from simplespice import export, sourcefiles, sources
from simplespice.logic import NetlistError
from simplespice.simulate import Signal, simulate

T = np.linspace(0, 1e-3, 101)
WAVE = Signal("V(out)", "voltage", T, 2 * T * 1e3)
CURRENT = Signal("I(R1)", "current", np.array([0, 1e-3]), np.array([0, 1e-3]))
BIT = Signal("q0", "logic", np.array([0, 2.5e-4, 7.5e-4]), np.array([np.nan, 1.0, 0.0]))


def rows(path, encoding="utf-8", separator=","):
    return [line.split(separator) for line in path.read_text(encoding=encoding).splitlines()]


def follow(value, stop="1m"):
    found = simulate(f"t\nV1 a 0 {value}\nR1 a 0 1k\n.tran 1u {stop}\n.end")
    return found["V(a)"]


def at(signal, time):
    return float(np.interp(time, signal.t, signal.y))


def test_tables_in_english_and_german(tmp_path):
    path = tmp_path / "a.csv"
    export.write_signals(str(path), [WAVE, CURRENT, BIT])
    found = rows(path)
    assert found[0] == ["time (s)", "V(out) (V)", "I(R1) (A)", "q0"]
    assert found[1] == ["0", "0", "0", "U"] and found[-1] == ["0.001", "2", "0.001", "0"]
    export.write_signals(str(path), [WAVE, CURRENT, BIT], "temperature (°C)", export.GERMAN)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    found = rows(path, "utf-8-sig", ";")
    assert found[0][0] == "temperature (°C)" and found[2] == ["1e-05", "0,02", "1e-05", "U"]


def test_a_part_of_the_time_and_equal_steps(tmp_path):
    path = tmp_path / "a.csv"
    export.write_signals(str(path), [WAVE, BIT], limits=(2.05e-4, 4e-4))
    found = rows(path)[1:]
    assert float(found[0][0]) == 2.05e-4 and float(found[0][1]) == pytest.approx(.41)
    assert float(found[-1][0]) == 4e-4 and len(found) == 22      # one before the edge
    export.write_signals(str(path), [WAVE, BIT], step=1e-4)
    assert [float(r[0]) for r in rows(path)[1:]] == pytest.approx(np.arange(11) * 1e-4)
    for wrong in ({"limits": (2, 3)}, {"step": 1e-12}):
        with pytest.raises(export.ExportError):
            export.write_signals(str(path), [WAVE], **wrong)


def test_ac_analysis(tmp_path):
    path = tmp_path / "a.csv"
    f = np.logspace(1, 3, 21)
    export.write_complex(str(path), [Signal("V(a)", "voltage", f, 1 / (1 + 1j * f / 100))], limits=(90, 1000))
    found = rows(path)
    assert found[0] == ["frequency (Hz)", "V(a) (V)", "V(a) phase (deg)"]
    assert [float(v) for v in found[1]] == pytest.approx([100, .70711, -45], rel=1e-4) and len(found) == 12


def test_points_for_a_source(tmp_path):
    """They start at zero, and the edges of a logic signal stay steep."""
    path = tmp_path / "with space.txt"
    export.write_points(str(path), WAVE, (5e-4, 1e-3))
    found = follow(f'PWL file="{path.as_posix()}"', "0.5m")
    assert [at(found, t) for t in (0, 2.5e-4, 5e-4)] == pytest.approx([1, 1.5, 2], abs=1e-4)
    export.write_points(str(path), BIT)
    found = follow(f'PWL file="{path.as_posix()}"')
    assert [at(found, t) for t in (2.49e-4, 2.51e-4, 7.49e-4, 7.51e-4)] == pytest.approx([0, 1, 1, 0], abs=1e-4)


@pytest.mark.parametrize("style", [export.ENGLISH, export.GERMAN])
def test_a_source_follows_a_column(tmp_path, style):
    path = tmp_path / "a.csv"
    export.write_signals(str(path), [CURRENT, WAVE], style=style)
    for column in ("2", "V(out)", '"V(out)"', '"V(out) (V)"'):
        assert at(follow(f'PWL file="{path.as_posix()}" col={column}'), 5e-4) == pytest.approx(1, abs=1e-4)
    assert at(follow(f'PWL value_scale_factor=3k file="{path.as_posix()}"'), 1e-3) == pytest.approx(3, abs=1e-4)
    for column in ("3", "V(x)"):
        with pytest.raises(NetlistError, match=r"Line 2: .* has no column .*2: V\(out\)"):
            follow(f'PWL file="{path.as_posix()}" col={column}')


@pytest.mark.parametrize("text, values", [
    ("0 0\n1m 5\n", (2.5, 5)), ("0\t0\n0,001\t5\n", (2.5, 5)), ("# note\n0,0\n0.001,5\n", (2.5, 5)),
    ("0 1\n0.5m 1\n0.5m 3\n1m 3\n", (None, 3)), ("t v\n0,0 0,0\n0,001 0,5\n", (.25, .5)),
    ("0.2m 4\n", (4, 4))])
def test_ways_to_write_points(tmp_path, text, values):
    path = tmp_path / "p.txt"
    path.write_text(text)
    found = follow(f"PWL file={path.as_posix()}")
    for time, value in zip((5e-4, 1e-3), values, strict=True):
        assert value is None or at(found, time) == pytest.approx(value, abs=1e-3)


@pytest.mark.parametrize("text, problem", [
    ("", "no lines"), ("frequency (Hz),V(a) (V)\n1,2\n", "over the frequency"),
    ("0 1\n1m x\n", "no row of numbers"), ("1m 1\n0 2\n", "go back")])
def test_files_that_do_not_fit(tmp_path, text, problem):
    path = tmp_path / "p.txt"
    path.write_text(text)
    with pytest.raises(NetlistError, match=f"Line 2: .*{problem}"):
        follow(f'PWL file="{path.as_posix()}"')
    with pytest.raises(NetlistError, match=r"Line 2: .*missing"):
        follow('PWL file="nothing.txt"')
    path.with_suffix(".wav").write_bytes(b"no sound")
    with pytest.raises(NetlistError, match="no WAV"):
        follow(f'wavefile="{path.with_suffix(".wav").as_posix()}"')


def test_a_current_source_and_ac_behind_it(tmp_path):
    path = tmp_path / "p.txt"
    path.write_text("0 0\n1m 2m\n")
    found = simulate(f't\nI1 0 a PWL file="{path.as_posix()}" AC 1\nR1 a 0 1k\n.tran 1u 1m\n.end')
    assert at(found["V(a)"], 1e-3) == pytest.approx(2, abs=1e-3)
    # ngspice's and comment lines stay as they are
    assert sourcefiles.expand('t\n* V1 a 0 PWL file="x"\n') == 't\n* V1 a 0 PWL file="x"\n'


def test_sound(tmp_path):
    """A tone keeps its size and frequency, and one above half the rate does not come back as another."""
    t = np.arange(0, .11, 2e-6)
    path = tmp_path / "a.wav"

    def tone(f, name="V(a)"):
        return Signal(name, "voltage", t, 2.5 + 2 * np.sin(2 * np.pi * f * t))

    assert export.write_sound(str(path), [tone(1000), tone(3000, "V(b)")], 8000) == pytest.approx(2, rel=.05)     # it starts suddenly
    with wave.open(str(path)) as file:
        assert (file.getnchannels(), file.getframerate(), file.getsampwidth()) == (2, 8000, 2)
        assert file.getnframes() == pytest.approx(880, abs=2)
    for channel, f in ((0, 1000), (1, 3000)):
        times, y = sourcefiles.read_sound(str(path), channel)
        size = np.abs(np.fft.rfft(y[:800])) / 400
        assert np.argmax(size) == f / 10 and size.max() == pytest.approx(1, abs=.06)
    export.write_sound(str(path), [tone(7000)], 8000, full=2)
    assert np.abs(sourcefiles.read_sound(str(path))[1][50:-50]).max() < .01
    export.write_sound(str(path), [tone(1000)], 8000, full=5, centred=False)
    assert sourcefiles.read_sound(str(path))[1].mean() == pytest.approx(.5, abs=.01)
    with pytest.raises(export.ExportError, match="shorter"):
        export.write_sound(str(path), [tone(1000)], 8000, limits=(0, 1e-5))


def test_a_source_plays_a_sound(tmp_path):
    path = tmp_path / "a.wav"
    t = np.arange(0, .01, 1e-5)
    export.write_sound(str(path), [Signal("V(a)", "voltage", t, k * np.sin(2e3 * np.pi * t)) for k in (1, .5)], 48000)
    for channel, size in ((0, 1), (1, .5)):
        found = follow(f'wavefile="{path.as_posix()}" chan={channel}', "5m")
        assert found.y.max() == pytest.approx(size, abs=.02) and at(found, 2.25e-3) == pytest.approx(size, abs=.02)
    with pytest.raises(NetlistError, match="has 2 channels"):
        follow(f'wavefile="{path.as_posix()}" chan=2')


@pytest.mark.parametrize("width, kind, scale", [(1, "u1", 127), (3, None, 2 ** 23), (4, "<i4", 2 ** 31)])
def test_other_sample_sizes(tmp_path, width, kind, scale):
    values = np.array([0, .5, -.5, .25])
    if width == 3:
        data = b"".join(int(v * scale).to_bytes(3, "little", signed=True) for v in values)
    else:
        data = ((values * scale + (128 if width == 1 else 0)).round()).astype(kind).tobytes()
    with wave.open(str(tmp_path / "a.wav"), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(width)
        file.setframerate(1000)
        file.writeframes(data)
    assert sourcefiles.read_sound(str(tmp_path / "a.wav"))[1] == pytest.approx(values, abs=.01)


def test_thinned_points_stay_close():
    t = np.linspace(0, 1, 5001)
    for y in (np.sin(5 * t), np.sign(np.sin(40 * t)), t * 0, t ** 2):
        a, b = sourcefiles.thinned(t, y)
        assert np.abs(np.interp(t, a, b) - y).max() <= 2.1e-6
    assert len(sourcefiles.thinned(t, 3 * t)[0]) == 2
    assert len(sourcefiles.thinned(t, np.sign(t - .5))[0]) <= 6


def read_raw(path):
    """The heading and the numbers, by LTspice's rules."""
    data = path.read_bytes()
    mark = "Binary:\n".encode("utf-16-le")
    place = data.index(mark)
    head = data[:place].decode("utf-16-le").splitlines()
    info = dict(line.split(": ", 1) for line in head if ": " in line)
    names = [line.split("\t")[2] for line in head if line.startswith("\t")]
    count, points, body = len(names), int(info["No. Points"]), data[place + len(mark):]
    if "complex" in info["Flags"]:
        table = np.frombuffer(body, "<c16").reshape(points, count)
    else:
        assert len(body) == points * (8 + 4 * (count - 1))
        kind = np.dtype([("x", "<f8"), ("y", "<f4", (count - 1,))])
        found = np.frombuffer(body, kind)
        table = np.column_stack([found["x"], found["y"]])
    return info, dict(zip(names, table.T, strict=True))


def test_raw(tmp_path):
    path = tmp_path / "a.raw"
    power = Signal("P(R1)", "power", T, T)
    assert export.write_raw(str(path), [WAVE, CURRENT, BIT, power], "test") == 3
    info, found = read_raw(path)
    assert info["Flags"] == "real forward" and list(found) == ["time", "V(out)", "I(R1)", "V(q0)"]
    assert np.interp(5e-4, found["time"], found["V(out)"]) == pytest.approx(1)
    assert np.interp([2.49e-4, 2.51e-4], found["time"], found["V(q0)"]) == pytest.approx([0, 1], abs=1e-6)
    f = np.logspace(1, 3, 21)
    export.write_raw(str(path), [Signal("V(x1.a)", "voltage", f, 1 / (1 + 1j * f / 100))], ac=True)
    info, found = read_raw(path)
    assert info["Flags"] == "complex forward log" and found["V(x1:a)"][10] == pytest.approx(.5 - .5j)
    with pytest.raises(export.ExportError):
        export.write_raw(str(path), [power])


def test_raw_with_several_runs(tmp_path):
    runs = [Signal(f"V(out) R={k}k", "voltage", T, k * T, "V(out)", f"R={k}k") for k in (1, 2)]
    export.write_raw(str(tmp_path / "a.raw"), runs)
    info, found = read_raw(tmp_path / "a.raw")
    assert info["Flags"] == "real forward stepped" and len(found["time"]) == 202
    assert np.flatnonzero(np.diff(found["time"]) < 0).tolist() == [100]
    assert found["V(out)"][-1] == pytest.approx(2e-3)


@pytest.mark.parametrize("value, parts", [
    ('PWL file="a b.txt"', ["a b.txt", "1"]), ('PWL file="a.csv" col=3', ["a.csv", "3"]),
    ('PWL file="a.csv" col="V(out) R=1k"', ["a.csv", "V(out) R=1k"]),
    ('wavefile="a.wav"', ["a.wav", "1"]), ('wavefile="a.wav" chan=1', ["a.wav", "2"])])
def test_values_of_a_source(value, parts):
    assert sources.parse(value) == ("FILE", parts) and sources.build("FILE", parts) == value
    # other ways of LTspice stay as text
    assert sources.parse('PWL value_scale_factor=2 file="a.txt"') is None


def netlist(value, *more, run=".tran 1u 1m"):
    return "\n".join(["t", f"V1 a 0 {value}", "R1 a 0 1k", *more, run, ".end"])


def test_decibels_keep_their_sign(tmp_path):
    path = tmp_path / "a.csv"
    f = np.logspace(1, 3, 3)
    gain = Signal("gain", "math", f, np.array([-3.0, -6.0, -9.0]), math_unit="dB")
    export.write_complex(str(path), [Signal("V(a)", "voltage", f, f * 1j), gain])
    assert rows(path)[0] == ["frequency (Hz)", "V(a) (V)", "V(a) phase (deg)", "gain (dB)"]
    assert rows(path)[1] == ["10", "10", "90", "-3"]


def test_range_of_an_ac_analysis(tmp_path):
    path = str(tmp_path / "a")
    found = [Signal("V(a)", "voltage", np.array([20.0, 200, 2000]), np.ones(3, complex))]
    export.write_complex(path, found, limits=(20 * (1 + 2e-16), 2000 * (1 - 2e-16)))
    assert len(rows(tmp_path / "a")) == 4
    for write in (export.write_complex, lambda *a, **k: export.write_raw(*a, ac=True, **k)):
        with pytest.raises(export.ExportError, match="no frequency"):
            write(path, found, limits=(300, 310))


def test_logic_keeps_its_level_to_the_end(tmp_path):
    path = tmp_path / "a.csv"
    bit = export.held(Signal("en", "logic", np.array([0, 1e-3]), np.array([0.0, 1.0])), 1e-2)
    export.write_signals(str(path), [bit], limits=(5e-3, 8e-3))
    assert [r[1] for r in rows(path)[1:]] == ["1", "1"]
    export.write_signals(str(path), [bit], step=1e-3)
    assert len(rows(path)) == 12
    steady = export.held(Signal("on", "logic", np.array([0.0]), np.array([1.0])), 1e-2)
    export.write_sound(str(path), [steady])


def test_a_table_of_logic_has_steep_edges(tmp_path):
    path = tmp_path / "a.csv"
    bit = Signal("q", "logic", np.array([0, 1e-4, 5e-4]), np.array([0.0, 1, 0]))
    export.write_signals(str(path), [export.held(bit, 1e-3)])
    found = follow(f'PWL file="{path}" col="q"')
    assert [round(at(found, t), 3) for t in (5e-5, 2e-4, 4.5e-4, 7e-4)] == [0, 1, 1, 0]


def test_late_times_have_enough_digits(tmp_path):
    path = tmp_path / "a.csv"
    export.write_signals(str(path), [Signal("V(a)", "voltage", np.array([0.0, 20]), np.zeros(2))],
                         limits=(12, 12 + 5e-9), step=1e-9)
    assert len({r[0] for r in rows(path)[1:]}) == 6


def test_too_large_a_table(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "MOST_VALUES", 100)
    with pytest.raises(export.ExportError, match="columns"):
        export.write_signals(str(tmp_path / "a"), [WAVE])


def test_sound_of_what_is_constant_or_has_gaps(tmp_path):
    path = str(tmp_path / "a.wav")
    t = np.sort(np.random.default_rng(1).uniform(0, .05, 500))
    export.write_sound(path, [Signal("V(a)", "voltage", t, np.full(500, 3.3))])
    _, silent = sourcefiles.read_sound(path)
    assert not silent.any()
    y = np.sin(2 * np.pi * 440 * t)
    y[[0, 250]] = np.nan, np.inf
    assert .5 < export.write_sound(path, [Signal("f", "math", t, y)]) < 1.1
    assert sourcefiles.read_sound(path)[1].max() > .9
    export.write_points(path, Signal("f", "math", t, y))
    assert len(rows(tmp_path / "a.wav", separator="\t")) == 499       # the first one is held from zero on
    with pytest.raises(export.ExportError):
        export.write_sound(path, [Signal("f", "math", t, y * np.nan)])


def test_names_in_raw(tmp_path):
    path = tmp_path / "a.raw"
    names = ["V(3.3v)", "V(x1.x2.out)", "I(v.x1.V9)", "V(out)"]
    export.write_raw(str(path), [Signal(n, "voltage", T, T) for n in names])
    head = path.read_bytes().split("Binary:\n".encode("utf-16-le"))[0].decode("utf-16-le")
    assert [line.split("\t")[2] for line in head.splitlines()[-4:]] == [
        "V(3.3v)", "V(x1:x2:out)", "I(v:x1:V9)", "V(out)"]


@pytest.mark.parametrize("text, times, values", [
    ('time (s),"min(V(a),V(b)) (V)",V(a) (V)\n0,1,5\n1e-3,1,7\n', [0, 1e-3], [5, 7]),
    ("-1m 0\n1m 2\n", [0, 1e-3], [1, 2]),
    ("0 0\n+0.25m 1\n+0.25m 3\n", [0, 2.5e-4, 5e-4], [0, 1, 3]),
    ("+0.0 +1\n+0.25m +2\n+0.5m +0\n", [0, 2.5e-4, 5e-4], [1, 2, 0]),
    ("0 0\n0,001 2,5\n", [0, 1e-3], [0, 2.5]),
    ("0 0 ; start\n0.5m 5 ; top\n1m 1\n", [0, 5e-4, 1e-3], [0, 5, 1]),
    ("0;0\n0,001;2,5\n", [0, 1e-3], [0, 2.5]),
    ("time (s);V(a) (V)\n0;0 ; start\n0,001;5,5\n", [0, 1e-3], [0, 5.5]),
    ("0,0,start\n1m,5,top\n", [0, 1e-3], [0, 5]),
    ('time, "max(a,b)", V(a), d\n0, 1, 2, 3\n1m, 1, 4, 3\n', [0, 1e-3], [2, 4]),
    ('"time" "V(b) x" "V(a)" "d"\n0  1\t2 3\n1m 1 4 3\n', [0, 1e-3], [2, 4]),
    ("+1m 1\n+1m 5\n+1m 0\n", [1e-3, 2e-3, 3e-3], [1, 5, 0]),
    ("time;V(a);note\n0,0000;8;edge\n0,0050;-7;\n", [0, 5e-3], [8, -7]),
    ("-1.0E-3,+1,0\n+0.0E0,+2,1\n+1.0E-3,+3,0\n", [0, 1e-3], [2, 3]),
    ("+0,000;0\n+0,001;+1\n+0,002;-2\n", [0, 1e-3, 2e-3], [0, 1, -2]),
    ("-1m 5\n0 1\n+1m 2\n", [0, 1e-3], [1, 2]),
    ("Zeit;V(a);Bemerkung\n0;1,5;\n0,001;2,5;Flanke\n", [0, 1e-3], [1.5, 2.5]),
    ("time,V(a),b\n0,1,\n1m,2,5\n", [0, 1e-3], [1, 2]),
    ("time,b,V(a)\n0,1,\n1m,2,5\n2m,2,6\n", [1e-3, 2e-3], [5, 6]),
    ("X,V(a),Start = 0,Increment = 1m\n0,1\n1m,2\n", [0, 1e-3], [1, 2]),
    ("12V 5A converter, load step\n0 0\n1m 5\n", [0, 1e-3], [0, 5]),
    ("24V 2A load step\ntime V\n0 0\n1m 5\n", [0, 1e-3], [0, 5]),
    ("1000,2,points\ntime,V(a)\n0,0\n1m,5\n", [0, 1e-3], [0, 5]),
    ("+0 +0\n+1e-3 +0\n+1e-3 +5\n+2e-3 -5\n", [0, 1e-3, 1e-3, 2e-3], [0, 0, 5, -5]),
])
def test_what_files_look_like(tmp_path, text, times, values):
    path = tmp_path / "a.txt"
    path.write_text(text)
    words = sourcefiles.points(*sourcefiles.read_points(str(path), "V(a)" if "V(a)" in text else "1")).split()
    assert [float(w) for w in words[::2]] == pytest.approx(times)
    assert [float(w) for w in words[1::2]] == pytest.approx(values)


@pytest.mark.parametrize("after", [1e-12, 3e-13, 1e-15, 1e-18, 5e-4])
def test_edges_close_to_the_next_point(after):
    t = np.array([0, 1e-3, 1e-3, 1e-3, 1e-3 + after, 2e-3])
    words = sourcefiles.points(t, np.array([0.0, 0, 5, 7, 3, 1])).split()
    times = [float(w) for w in words[::2]]
    assert all(b > a for a, b in zip(times, times[1:]))
    assert times[-1] == 2e-3


@pytest.mark.parametrize("text", [
    netlist('5 ; PWL file="no.txt"'), netlist('5 ; wavefile="no.wav"'),
    netlist("5", '* V2 b 0 PWL file="no.txt"'),
    netlist("5") + '\nV2 b 0 PWL file="no.txt"', netlist("5").replace("t\n", "V PWL file=no.txt\n", 1)])
def test_files_in_comments_are_left_alone(text):
    assert sourcefiles.expand(text) == text
    assert at(simulate(text)["V(a)"], 5e-4) == pytest.approx(5)


def test_a_comment_behind_a_file(tmp_path):
    (tmp_path / "a;b.txt").write_text("0 1\n1m 3\n")
    found = simulate(netlist(f'PWL file="{tmp_path}/a;b.txt" ; old: wavefile="no.wav"'))
    assert at(found["V(a)"], 5e-4) == pytest.approx(2, rel=1e-3)


def test_the_end_of_the_simulation(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("0 0\n1m 1\n2m 5\n9m 5\n10m 0\n")
    found = simulate(netlist(f'PWL file="{path}"', run=".tran 1u\n+ 10m"))
    assert at(found["V(a)"], 5e-3) == pytest.approx(5)
    noise = np.random.default_rng(1).uniform(-1, 1, 10 * 44100)
    with wave.open(str(tmp_path / "a.wav"), "wb") as file:
        file.setparams((1, 2, 44100, 0, "NONE", ""))
        file.writeframes((noise * 32000).astype("<i2").tobytes())
    found = simulate(netlist(f'wavefile="{tmp_path}/a.wav" AC 1', run=".ac dec 5 10 1k"))
    assert abs(found["V(a)"].y[0]) == pytest.approx(1)
    with pytest.raises(NetlistError, match="plain numbers"):
        simulate(netlist(f'wavefile="{tmp_path}/a.wav"', ".param T=1m", run=".tran {T}"))


def test_folders_as_windows_writes_them(tmp_path):
    (tmp_path / "a.txt").write_text("0 2\n1m 2\n")
    name = str(tmp_path / "a.txt").replace("/", "\\")
    assert at(follow(f'PWL file="{name}"'), 5e-4) == pytest.approx(2)


def test_sound_with_a_long_header_and_floats(tmp_path):
    """As other programs write 24 bits. Python's own module refuses them before 3.12."""
    path = tmp_path / "a.wav"

    def write(kind, bits, data):
        head = b"".join(v.to_bytes(n, "little") for v, n in (
            (0xFFFE, 2), (1, 2), (8000, 4), (8000 * bits // 8, 4), (bits // 8, 2), (bits, 2),
            (22, 2), (bits, 2), (4, 4), (kind, 2))) + bytes(14)
        body = b"WAVEfmt " + len(head).to_bytes(4, "little") + head + b"LIST\x03\0\0\0abc\0" \
            + b"data" + len(data).to_bytes(4, "little") + data
        path.write_bytes(b"RIFF" + len(body).to_bytes(4, "little") + body)
    write(1, 24, b"\0\0\x40\0\0\xc0")
    assert sourcefiles.read_sound(str(path))[1].tolist() == [.5, -.5]
    write(3, 32, np.array([.25, -1], "<f4").tobytes())
    assert sourcefiles.read_sound(str(path))[1].tolist() == [.25, -1]
    write(6, 8, b"ab")
    with pytest.raises(sourcefiles.FileProblem, match="plain samples"):
        sourcefiles.read_sound(str(path))


def test_names_of_files_in_the_source_panel():
    for name in ("mains ac 230V.csv", "measured AC mains voltage.csv", "a ac 1"):
        value = sources.build("FILE", [name, "1"])
        assert sources.split_ac(value, "") == (value, "", "")
        assert sources.split_ac(value, "AC 1 90") == (value, "1", "90")
    assert sources.parse('PWL file="a.csv" col="V(scaled)"') == ("FILE", ["a.csv", "V(scaled)"])
    assert sources.parse('PWL time_scale_factor=2 file="a.csv"') is None


def test_a_formula_without_a_value_at_first(tmp_path):
    """The points stay at their times."""
    path = tmp_path / "a.txt"
    signal = Signal("r", "math", np.array([0, 1e-3, 3e-3, 4e-3, 5e-3]), np.array([np.nan, np.nan, 2, 6, np.nan]))
    for limits, late in ((None, 0), ((1e-3, 5e-3), 1e-3)):
        export.write_points(str(path), signal, limits)
        t, y = sourcefiles.read_points(str(path))
        assert np.interp([0, 3e-3 - late, 4e-3 - late], t, y) == pytest.approx([2, 2, 6])
        assert (t[0], t[-1]) == (0, pytest.approx(5e-3 - late))


def test_logic_over_the_temperature_has_no_extra_row(tmp_path):
    path = tmp_path / "a.csv"
    export.write_signals(str(path), [Signal("q", "logic", np.array([-40.0, 20, 85]), np.array([0.0, 0, 1]))],
                         "temperature (°C)")
    assert [r[0] for r in rows(path)[1:]] == ["-40", "20", "85"]


def test_late_sound(tmp_path):
    path = str(tmp_path / "a.wav")
    t = np.linspace(0, 1000, 20001)
    steady = Signal("V(a)", "voltage", t, np.full(len(t), 3.3))
    for rate, limits in ((44100, (900, 901)), (192000, (190, 190.5))):
        export.write_sound(path, [steady], rate, limits=limits)
        assert not sourcefiles.read_sound(path)[1].any()
    t = np.r_[0, 99, np.arange(99.0001, 100, 1e-5)]
    y = 3 + np.sin(2 * np.pi * 1000 * t)
    assert export.write_sound(path, [Signal("V(a)", "voltage", t, y)], limits=(99.5, 99.6)) == pytest.approx(1, abs=.01)
    assert export.write_sound(path, [Signal("V(a)", "voltage", t, y)], limits=(99.5, 99.6),
                              centred=False) == pytest.approx(4, abs=.01)


def test_notes_behind_a_file(tmp_path):
    (tmp_path / "a.txt").write_text("0 2\n1m 2\n")
    for value in (f'PWL file="{tmp_path}/a.txt" $ note', f"PWL file={tmp_path}/a.txt $ note",
                  f'PWL(file="{tmp_path}/a.txt") $ note', f'PWL (file="{tmp_path}/a.txt" ) ; note'):
        assert at(follow(value), 5e-4) == pytest.approx(2)


def test_headings_that_are_not_clear(tmp_path):
    (tmp_path / "a.txt").write_text("time (s) b c\n0 1 2\n1m 1 2\n")
    with pytest.raises(sourcefiles.FileProblem, match="by its number"):
        sourcefiles.read_points(str(tmp_path / "a.txt"), "b")
    assert sourcefiles.read_points(str(tmp_path / "a.txt"), "2")[1].tolist() == [2, 2]
