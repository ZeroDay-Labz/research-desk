"""Application entry point."""

from __future__ import annotations

import os
import sys
import warnings


def main() -> int:
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("ignore", message=".*SOCKS support.*")
    # QtWebEngine must be imported before QApplication is created
    from PySide6 import QtWebEngineWidgets  # noqa: F401
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from . import APP_NAME, ORG_NAME, __version__
    from .config import Settings, database_path
    from .db.repository import Repository
    from .ui.context import AppContext
    from .ui.icons import app_icon
    from .ui.main_window import MainWindow
    from .ui.theme import theme

    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(ORG_NAME)
    QApplication.setApplicationVersion(__version__)
    QApplication.setDesktopFileName("research-desk")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())

    settings = Settings.load()
    theme.apply(app, settings.theme)
    repo = Repository(database_path())
    ctx = AppContext(repo, settings)
    window = MainWindow(ctx)
    window.show()
    code = app.exec()
    ctx.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
