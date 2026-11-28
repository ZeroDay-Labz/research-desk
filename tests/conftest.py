import os
import tempfile

# Isolate UI tests from the real library/settings and run Qt headless.
_TMP = tempfile.mkdtemp(prefix="rd-tests-")
os.environ["XDG_DATA_HOME"] = os.path.join(_TMP, "data")
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TMP, "config")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from PySide6 import QtWebEngineWidgets  # noqa: E402,F401  (must load before QApplication)

from research_desk.db.repository import Repository  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def repo():
    r = Repository(":memory:")
    yield r
    r.close()


@pytest.fixture
def fixture_text():
    return lambda name: (FIXTURES / name).read_text(encoding="utf-8")
