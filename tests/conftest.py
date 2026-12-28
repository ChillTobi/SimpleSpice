import os
import tempfile

import pytest

# not the models that the person at this computer has added
os.environ["SIMPLESPICE_MODELS"] = tempfile.mkdtemp(prefix="simplespice-models-")

from simplespice import ngspice  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REQUIRE = os.environ.get("SIMPLESPICE_REQUIRE_NGSPICE") == "1"


@pytest.fixture
def logic_sim():
    """Skips the test if ngspice or its logic models are missing."""
    try:
        sim = ngspice.NgSpice.get()
        if sim.has_logic:
            return sim
        reason = "ngspice's logic models were not found"
    except ngspice.NgSpiceError as exc:
        reason = str(exc)
    if REQUIRE:
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture(scope="session")
def qapp():
    from PyQt5.QtWidgets import QApplication

    from simplespice.theme import apply_dark_theme
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    apply_dark_theme(app)
    return app
