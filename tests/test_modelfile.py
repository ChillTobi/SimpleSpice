"""Model files of manufacturers. The files here are written for the tests, in their style."""

import io
import zipfile

import pytest

from simplespice.library import Library, library, own
from simplespice.library.modelfile import (
    ModelFileError,
    main_models,
    read_models,
    unpack,
)
from simplespice.simulate import simulate

TRANSISTOR = """* A transistor
.MODEL Qtest npn
+IS=1e-14 BF=150 ; gain
* in between
+NF=1 VAF=100
"""
DARLINGTON = """.SUBCKT pair 1 2 3
* External node designations
* Node 1 -> Collect
* Node 2 -> Base
* Node 3 -> Emitter
Q1 1 2 4 inner
X1 1 4 3 second
.MODEL inner NPN (BF=100)
.ENDS
.SUBCKT second c b e
Q1 c b e shared
.ENDS
.MODEL shared NPN BF=50
"""
MOSFET = """.SUBCKT fet 20 10 30
*  Drain(20) Gate(10) Source(30)
.PARAM kk 0.5
.PARAM twice = {2*{kk}}
M1 20 10 30 30 mm L=1u W=1u
E1 9 0 VALUE = { IF(V(10,30) > 2, 1, 0) }
R1 9 0 1k
.MODEL mm NMOS (LEVEL=1 VTO={1+{twice}*0.5} KP=2)
.ENDS fet
"""
SWITCH = """.SUBCKT sw a k
S1 a k a k smooth
R1 a k 1G
.MODEL smooth VSWITCH (RON=1 ROFF=1MEG VON=2 VOFF=1)
.ENDS
"""


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv("SIMPLESPICE_MODELS", str(tmp_path / "models"))
    library.cache_clear()
    yield library()
    library.cache_clear()


def add(lib, title, kind, text, order=None):
    models = read_models(text)
    return lib.add_model(title, kind, models, main_models(models)[0], order)


def last(circuit, name):
    return float(simulate(circuit + "\n.tran 10u\n.end")[name].y[-1])


def test_read():
    model, = read_models(TRANSISTOR.replace("\n", "\r\n"))
    assert (model.name, model.type) == ("Qtest", "NPN")
    assert model.text.split() == ".MODEL Qtest npn IS=1e-14 BF=150 NF=1 VAF=100".split()
    models = read_models(DARLINGTON)
    main, = main_models(models)
    assert main.name == "pair" and main.pins == ["1", "2", "3"]
    assert "Node 2 -> Base" in main.notes


@pytest.mark.parametrize("text, message", [
    ("just text", "no .model"), ("", "no .model"),
    ("$CDNENCSTART\n0a1b2c\n$CDNENCFINISH\n", "encrypted"), (".subckt a b c\nR1 b c 1", "no .model")])
def test_useless_files(text, message):
    with pytest.raises(ModelFileError, match=message):
        read_models(text)


def test_zip():
    inner, outer = io.BytesIO(), io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("folder/part.LIB", TRANSISTOR)
        z.writestr("picture.png", b"x")
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("inner.zip", inner.getvalue())
        z.writestr("readme.txt", "Hello")
    assert set(unpack(outer.getvalue())) == {"part.LIB", "readme.txt"}
    assert own.pick(outer.getvalue(), "x.zip", "QTEST")[1].name == "Qtest"
    with pytest.raises(ModelFileError, match="cannot be read"):
        unpack(b"PK\x03\x04 broken")
    with pytest.raises(ModelFileError, match="other is not in the file"):
        own.pick(outer.getvalue(), "x.zip", "other")


def test_model_is_kept(logic_sim, lib):
    part = add(lib, "BC547", "NPN transistor", TRANSISTOR)
    assert part.id == "BC547_own" and part.base == "BC547"
    assert part.specs == lib.parts["BC547"].specs           # it can be found by the values
    circuit = f"t\nI1 0 b 1u\nV1 c 0 5\nQ1 c b 0 {part.value}\n"
    assert last(circuit + Library().models_for([part.value]), "Ic(Q1)") == pytest.approx(155e-6, rel=.05)
    assert Library().parts[part.id] == part                 # the next start of the program
    lib.remove_model(part.id)
    assert part.id not in lib.parts and part.id not in Library().parts
    assert "bc547_own" not in lib.models


def test_darlington_with_helpers(logic_sim, lib):
    part = add(lib, "My pair", "NPN Darlington", DARLINGTON)
    text = lib.models_for([part.value])
    assert "My_pair_own__second" in text and "My_pair_own__shared" in text
    ic = last(f"t\nI1 0 b 1u\nV1 c 0 5\nXQ1 c b 0 {part.value}\n{text}", "Ic(Q1)")
    assert ic == pytest.approx((100 + 101 * 50) * 1e-6, rel=0.05)


def test_pspice(logic_sim, lib):
    """Braces in braces, .PARAM without =, IF() and the drain that is not the first pin."""
    part = add(lib, "fet", "N-MOSFET", MOSFET, [0, 1, 2])
    circuit = "t\nV1 g 0 3\nV2 d 0 5\nXM1 d g 0 {}\n"
    text = lib.models_for([part.value])
    assert last(circuit.format(part.value) + text, "Id(M1)") == pytest.approx(2.25, rel=0.01)
    swapped = add(lib, "fet2", "N-MOSFET", MOSFET, [1, 0, 2])
    assert lib.header(swapped.value)[2:] == ["10", "20", "30"]
    # the other parts work as before in the next simulation
    assert last(f"t\nI1 0 a 1m\nD1 a 0 1N4148\n{lib.models_for(['1N4148'])}", "V(a)") > 0.5


def test_smooth_switch(logic_sim, lib):
    part = add(lib, "sw", "Diode", SWITCH)
    text = lib.models_for([part.value])
    currents = [last(f"t\nV1 a 0 {v}\nXD1 a 0 {part.value}\n{text}", "I(D1)") for v in (1, 1.5, 2)]
    assert currents == pytest.approx([1e-6, 1.5e-3, 2], rel=0.01)


def test_damaged_files_are_left_out(lib):
    add(lib, "good", "NPN transistor", TRANSISTOR)
    folder = own.folder()
    (folder / "bad.json").write_text("{", encoding="utf-8")
    (folder / "odd.json").write_text('{"part": {"id": "odd", "what": 1}, "model": "x"}',
                                     encoding="utf-8")
    (folder / "D.json").write_text('{"part": {"id": "D", "title": "x", "category": "Diodes", '
                                   '"symbol": "res", "kind": "Diode"}, "model": "x"}', encoding="utf-8")
    again = Library()
    assert "good_own" in again.parts and "odd" not in again.parts
    assert again.parts["D"].symbol == "diode"               # nobody replaces our own


def test_download_refuses(monkeypatch):
    with pytest.raises(ModelFileError, match="https"):
        own.download("http://example.com/a.lib")
    monkeypatch.setattr(own.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"<!DOCTYPE html><p>"))
    with pytest.raises(ModelFileError, match="web page"):
        own.download("https://example.com/a.lib")

    def broken(*_a, **_k):
        raise own.urllib.error.URLError("no network")
    monkeypatch.setattr(own.urllib.request, "urlopen", broken)
    with pytest.raises(ModelFileError, match="no network"):
        own.download("https://example.com/a.lib")
