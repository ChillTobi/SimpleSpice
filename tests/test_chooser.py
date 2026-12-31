"""Choose Component: the list in the properties, and the models of manufacturers."""

import pytest
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QMessageBox
from test_canvas import place, window  # noqa: F401
from test_modelfile import DARLINGTON as PAIR
from test_modelfile import TRANSISTOR

from simplespice import panels
from simplespice.chooser import ModelDialog
from simplespice.library import KINDS, library, own
from simplespice.library.modelfile import ModelFileError

DARLINGTON = PAIR.replace("X1 1 4 3 second", "Q2 1 4 3 inner")


@pytest.fixture
def mosfet(window):  # noqa: F811
    comp = place(window.view, "GNMOS", 208, 208)
    window.component.fields["Choose Component"].click()
    return comp


def settle():
    for _ in range(3):
        QApplication.processEvents()


def test_new_components_are_generic(window):  # noqa: F811
    generic = {kind.generic for kind in KINDS.values()}
    for menu in window.part_menus:
        for action in menu.actions():
            for part in library().parts.values():
                if part.kind and part.title == action.text():
                    assert part.id in generic
    QTest.keyClick(window.view, Qt.Key_D)
    QTest.mouseClick(window.view.viewport() if hasattr(window.view, "viewport") else window.view,
                     Qt.LeftButton, Qt.NoModifier, QPoint(208, 208))
    comp = window.view.document.components[0]
    window.view.document.exchange(comp, library().parts["1N4148"])
    QTest.keyClick(window.view, Qt.Key_D)
    QTest.mouseClick(window.view.viewport() if hasattr(window.view, "viewport") else window.view,
                     Qt.LeftButton, Qt.NoModifier, QPoint(400, 208))
    assert window.view.document.components[1].part.id == "D"


def test_type_and_component_are_shown(window):  # noqa: F811
    place(window.view, "BC547", 208, 208)
    fields = window.component.fields
    assert fields["Type"].currentText() == "NPN transistor" and fields["Component"].text() == "BC547"
    assert window.component.chooser is None                 # until the button is clicked
    fields["Choose Component"].click()
    shown = window.component.chooser.shown()
    assert "BC547" in shown and "BC557" not in shown


def test_motor(window):  # noqa: F811
    """Choose a 775 by its values, and read all of them in the properties."""
    comp = place(window.view, "MOTOR", 208, 208)
    assert window.component.fields["Type"].currentText() == "DC motor"
    window.component.fields["Choose Component"].click()
    chooser = window.component.chooser
    chooser.ranges["Vmot"][0].setText("16")
    chooser.ranges["Vmot"][1].setText("18")
    chooser.ranges["Nmot"][0].setText("17k")
    assert set(chooser.shown()) == {"RS_755WC_8017", "RS_775VC_8015", "RS_775WC_8514"}
    title = library().parts["RS_775WC_8514"].title
    item, = chooser.table.findItems(title, Qt.MatchExactly)
    chooser.table.itemClicked.emit(item, 0)
    settle()
    assert comp.part.id == "RS_775WC_8514"
    data = next(label for label in window.component.findChildren(QLabel)
                if "Voltage 18 V" in label.text())
    assert "19500 rpm" in data.text() and data.height() >= data.heightForWidth(data.width())


def test_search(window, mosfet):  # noqa: F811
    chooser = window.component.chooser
    every = len(chooser.shown())
    chooser.search.setText("irf5")
    named = {p.id for p in library().parts.values() if p.kind == "N-MOSFET" and "irf5" in p.id.lower()}
    assert {"IRF510", "IRF520N", "IRF530N", "IRF540N"} <= named
    assert not named & {"IRF840", "IRFZ44N", "IRF5305"}
    assert set(chooser.shown()) == named
    chooser.search.clear()
    chooser.ranges["VDS"][0].setText("100")
    chooser.ranges["RDSon"][1].setText("40m")
    found = {p.id for p in library().parts.values() if p.kind == "N-MOSFET"
             and p.specs.get("VDS", 0) >= 100 and p.specs.get("RDSon", 1) <= 0.04}
    assert {"IRF540N", "CSD19536KCS", "IRFB4110", "NTHL045N065SC1"} < found and "IRFZ44N" not in found
    assert set(chooser.shown()) == found
    chooser.ranges["VGSth"][1].setText("abc")               # marked, and ignored
    assert "border" in chooser.ranges["VGSth"][1].styleSheet() and len(chooser.shown()) == len(found)
    chooser.clear.click()
    assert len(chooser.shown()) == every


def test_choose_keeps_the_search(window, mosfet):  # noqa: F811
    panel = window.component
    panel.chooser.ranges["VDS"][0].setText("400")
    panel.chooser.search.setText("irf")
    item, = panel.chooser.table.findItems("IRF840", Qt.MatchExactly)
    panel.chooser.table.itemClicked.emit(item, 0)
    settle()
    assert mosfet.part.id == "IRF840" and panel.fields["Component"].text() == "IRF840"
    expected = {k for k, p in library().parts.items() if p.kind == "N-MOSFET"
                and "irf" in k.lower() and p.specs["VDS"] >= 400}
    assert {"IRF740", "IRF840"} <= expected and "IRF540N" not in expected
    assert set(panel.chooser.shown()) == expected
    assert panel.chooser.table.currentItem().text(0) == "IRF840"
    window.view.undo()
    assert window.view.document.components[0].part.id == "GNMOS"


def test_sort(window, mosfet):  # noqa: F811
    chooser = window.component.chooser
    column = 1 + chooser.keys.index("RDSon")
    chooser._sort(column)
    values = [library().parts[k].specs.get("RDSon") for k in chooser.shown()]
    known = [v for v in values if v is not None]
    assert values == sorted(known) + [None] * (len(values) - len(known))
    assert len(known) < len(values)
    chooser._sort(column)
    values = [library().parts[k].specs.get("RDSon") for k in chooser.shown()]
    known = [v for v in values if v is not None]
    assert values == sorted(known, reverse=True) + [None] * (len(values) - len(known))
    assert len(known) < len(values)


@pytest.fixture
def clean():
    yield
    for part in [p for p in library().parts.values() if p.source]:
        library().remove_model(part.id)


def wait_for(window, key):  # noqa: F811
    for _ in range(200):
        QTest.qWait(10)
        if key not in window.waiting:
            break
    settle()


def test_model_of_the_manufacturer(window, monkeypatch, clean):  # noqa: F811
    comp = place(window.view, "2N3904", 208, 208)
    asked = []

    def download(url):
        asked.append(url)
        return TRANSISTOR.replace("Qtest", "Q2n3904").encode()
    monkeypatch.setattr(own, "download", download)
    combo = window.component.fields["Model from"]
    assert [combo.itemText(i) for i in range(combo.count())] == ["SimpleSpice", "onsemi (download)"]
    combo.setCurrentIndex(1)
    combo.activated.emit(1)
    wait_for(window, "2N3904")
    assert asked == [library().offers["2N3904"].url]
    assert comp.get("Value") == "2N3904_onsemi" and comp.part.title == "2N3904 (onsemi)"
    combo = window.component.fields["Model from"]
    assert combo.currentText() == "onsemi"
    combo.setCurrentIndex(0)                                # and back
    combo.activated.emit(0)
    settle()
    assert comp.part.id == "2N3904" and len(asked) == 1


def test_no_network(window, monkeypatch, clean):  # noqa: F811
    comp = place(window.view, "OPA365", 208, 208)
    shown = []

    def download(_url):
        raise ModelFileError("The model could not be downloaded: no network")
    monkeypatch.setattr(own, "download", download)
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text: shown.append(text))
    window.get_model(comp, "OPA365")
    wait_for(window, "OPA365")
    assert comp.part.id == "OPA365" and "no network" in shown[0] and "www.ti.com" in shown[0]
    assert window.component.fields["Model from"].currentText() == "SimpleSpice"


def test_add_and_remove_a_file(window, monkeypatch, tmp_path, clean):  # noqa: F811
    from simplespice import app
    comp = place(window.view, "NPN", 208, 208)
    path = tmp_path / "pair.lib"
    path.write_text(DARLINGTON, encoding="utf-8")
    monkeypatch.setattr(app.QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(app.ModelDialog, "exec_", lambda self: ModelDialog.Accepted)
    window.add_model(comp, "NPN transistor")
    settle()
    assert comp.symbol == "npnd" and comp.part.title == "pair (own model)"
    window.component.fields["Remove This Model"].click()
    settle()
    assert comp.part.id == "NPND" and "pair_own" not in library().parts


def test_model_dialog(qapp):
    text = DARLINGTON.replace("1 2 3\n", "3 1 2\n", 1).replace("Q1 1 2 4", "Q1 1 2 4")
    dialog = ModelDialog(None, "a.lib", text.encode())
    assert dialog.kind.currentText() == "NPN Darlington"
    assert [c.currentText() for c in dialog.pins] == ["1", "2", "3"]        # from the comments
    ok = dialog.buttons.button(dialog.buttons.Ok)
    assert ok.isEnabled()
    dialog.pins[0].setCurrentIndex(dialog.pins[1].currentIndex())
    assert not ok.isEnabled() and "Two pins" in dialog.problem.text()
    with pytest.raises(ModelFileError):
        ModelDialog(None, "a.lib", b".model x RES R=1")


def test_part_list_draws_each_symbol_once(window, monkeypatch):  # noqa: F811
    """With a picture for every part of its own, the start took seven seconds."""
    drawn = []
    draw = panels.symbol_icon
    monkeypatch.setattr(panels, "symbol_icon", lambda name: drawn.append(name) or draw(name))
    panels.PartList()
    assert len(drawn) == len(set(drawn)) == len({p.symbol for p in library().parts.values()})
