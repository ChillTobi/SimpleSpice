import gc
import os
import sys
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


@pytest.fixture(autouse=True)
def free_windows():
    """Deletes the windows of a test. A closed one keeps its 110 MB, too much for all tests together."""
    yield
    if "PyQt5.QtWidgets" not in sys.modules:
        return
    from PyQt5.QtCore import QEvent
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance()
    windows = [w for w in app.topLevelWidgets() if w.parent() is None] if app else []
    if not windows:
        return
    for window in windows:
        window.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    gc.collect()


@pytest.fixture(scope="session")
def qapp():
    from PyQt5.QtWidgets import QApplication

    from simplespice.theme import apply_dark_theme
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    apply_dark_theme(app)
    return app
