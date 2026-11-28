"""Modal dialogs: projects, confirmation, quick add, settings."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..config import Settings, data_dir
from ..db.repository import PROJECT_COLORS
from ..search.aggregator import SCHOLARLY
from .theme import theme
from .widgets.common import push_button


class BaseDialog(QDialog):
    def __init__(self, parent: QWidget | None, title: str, subtitle: str = "", width: int = 460) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(width)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(24, 22, 24, 20)
        self.root.setSpacing(14)
        heading = QLabel(title)
        heading.setObjectName("DetailTitle")
        self.root.addWidget(heading)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("Muted")
            sub.setWordWrap(True)
            self.root.addWidget(sub)

    def add_buttons(self, ok_text: str = "Save", kind: str = "Primary") -> QPushButton:
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = push_button("Cancel")
        cancel.clicked.connect(self.reject)
        ok = push_button(ok_text, kind=kind)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        self.root.addSpacing(4)
        self.root.addLayout(row)
        return ok


class ProjectDialog(BaseDialog):
    def __init__(self, parent, name: str = "", description: str = "", color: str | None = None,
                 editing: bool = False) -> None:
        super().__init__(parent, "Edit project" if editing else "New project",
                         "Projects group the sources, notes and searches for one research question.")
        form = QVBoxLayout()
        form.setSpacing(6)
        lbl = QLabel("NAME")
        lbl.setObjectName("SectionLabel")
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("e.g. CRISPR delivery in vivo")
        form.addWidget(lbl)
        form.addWidget(self.name)
        form.addSpacing(6)
        lbl2 = QLabel("RESEARCH QUESTION / DESCRIPTION")
        lbl2.setObjectName("SectionLabel")
        self.desc = QPlainTextEdit(description)
        self.desc.setPlaceholderText("Optional")
        self.desc.setFixedHeight(80)
        form.addWidget(lbl2)
        form.addWidget(self.desc)
        form.addSpacing(6)
        lbl3 = QLabel("COLOUR")
        lbl3.setObjectName("SectionLabel")
        form.addWidget(lbl3)
        swatches = QHBoxLayout()
        swatches.setSpacing(8)
        self.group = QButtonGroup(self)
        self.color = color or PROJECT_COLORS[0]
        for c in PROJECT_COLORS:
            b = QPushButton()
            b.setCheckable(True)
            b.setFixedSize(26, 26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ background: {c}; border-radius: 13px; border: 2px solid transparent; }}"
                f"QPushButton:checked {{ border: 2px solid {theme.palette.text}; }}"
            )
            b.setChecked(c == self.color)
            b.clicked.connect(lambda _=False, c=c: setattr(self, "color", c))
            self.group.addButton(b)
            swatches.addWidget(b)
        swatches.addStretch(1)
        form.addLayout(swatches)
        self.root.addLayout(form)
        ok = self.add_buttons("Save" if editing else "Create project")
        ok.setEnabled(bool(name.strip()))
        self.name.textChanged.connect(lambda t: ok.setEnabled(bool(t.strip())))
        self.name.setFocus()

    def values(self) -> tuple[str, str, str]:
        return self.name.text().strip(), self.desc.toPlainText().strip(), self.color


def ask_project(parent, name: str = "", description: str = "", color: str | None = None,
                editing: bool = False) -> tuple[str, str, str] | None:
    dlg = ProjectDialog(parent, name, description, color, editing)
    return dlg.values() if dlg.exec() == QDialog.DialogCode.Accepted else None


def confirm(parent, title: str, text: str, ok_text: str = "OK", danger: bool = True) -> bool:
    dlg = BaseDialog(parent, title, text, width=420)
    dlg.add_buttons(ok_text, kind="Danger" if danger else "Primary")
    return dlg.exec() == QDialog.DialogCode.Accepted


def ask_text(parent, title: str, label: str, value: str = "", ok_text: str = "Save") -> str | None:
    dlg = BaseDialog(parent, title, width=420)
    lbl = QLabel(label.upper())
    lbl.setObjectName("SectionLabel")
    edit = QLineEdit(value)
    edit.selectAll()
    dlg.root.addWidget(lbl)
    dlg.root.addWidget(edit)
    dlg.add_buttons(ok_text)
    return edit.text().strip() if dlg.exec() == QDialog.DialogCode.Accepted else None


class QuickAddDialog(BaseDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent, "Add by identifier or link",
                         "Paste a DOI, an arXiv id or a web address. Research Desk fetches the metadata for you.")
        self.input = QLineEdit()
        self.input.setPlaceholderText("10.1038/s41586-021-03819-2   ·   2401.01234   ·   https://…")
        self.input.setMinimumWidth(460)
        self.root.addWidget(self.input)
        examples = QLabel("Tip: you can also drag PDF files anywhere onto the window to import them.")
        examples.setObjectName("Muted")
        self.root.addWidget(examples)
        ok = self.add_buttons("Add to library")
        ok.setEnabled(False)
        self.input.textChanged.connect(lambda t: ok.setEnabled(bool(t.strip())))

    def value(self) -> str:
        return self.input.text().strip()


class SettingsDialog(BaseDialog):
    def __init__(self, parent, settings: Settings) -> None:
        super().__init__(parent, "Settings", width=560)
        self.settings = settings

        sec = QLabel("SEARCH SOURCES")
        sec.setObjectName("SectionLabel")
        self.root.addWidget(sec)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        self.provider_boxes: dict[str, QCheckBox] = {}
        for i, cls in enumerate(SCHOLARLY):
            box = QCheckBox(cls.label)
            box.setToolTip(cls.description)
            box.setChecked(cls.key in settings.enabled_providers)
            self.provider_boxes[cls.key] = box
            desc = QLabel(cls.description)
            desc.setObjectName("Muted")
            grid.addWidget(box, i, 0)
            grid.addWidget(desc, i, 1)
        self.root.addLayout(grid)
        per = QHBoxLayout()
        per.addWidget(QLabel("Results per source"))
        self.per_provider = QSpinBox()
        self.per_provider.setRange(5, 50)
        self.per_provider.setValue(settings.results_per_provider)
        self.per_provider.setFixedWidth(70)
        per.addWidget(self.per_provider)
        per.addStretch(1)
        self.root.addLayout(per)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.palette.border};")
        self.root.addWidget(line)

        sec2 = QLabel("API ACCESS (OPTIONAL)")
        sec2.setObjectName("SectionLabel")
        self.root.addWidget(sec2)
        note = QLabel("These are stored only on this computer. They raise rate limits and unlock "
                      "Unpaywall's legal open-access PDF finder.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        self.root.addWidget(note)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.unpaywall = QLineEdit(settings.unpaywall_email)
        self.unpaywall.setPlaceholderText("you@university.edu: required by Unpaywall")
        self.ncbi = QLineEdit(settings.ncbi_api_key)
        self.ncbi.setPlaceholderText("Optional: raises PubMed limit to 10 req/s")
        self.openalex = QLineEdit(settings.openalex_api_key)
        self.openalex.setPlaceholderText("Optional: free key from openalex.org/settings/api")
        self.s2 = QLineEdit(settings.semantic_scholar_api_key)
        self.s2.setPlaceholderText("Optional: avoids Semantic Scholar rate limiting")
        for w in (self.ncbi, self.openalex, self.s2):
            w.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        form.addRow("Unpaywall email", self.unpaywall)
        form.addRow("NCBI API key", self.ncbi)
        form.addRow("OpenAlex API key", self.openalex)
        form.addRow("Semantic Scholar key", self.s2)
        self.root.addLayout(form)

        line2 = QFrame()
        line2.setFixedHeight(1)
        line2.setStyleSheet(f"background: {theme.palette.border};")
        self.root.addWidget(line2)
        storage = QHBoxLayout()
        where = QLabel(f"Library stored in  <b>{data_dir()}</b>")
        where.setObjectName("Muted")
        where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        storage.addWidget(where, 1)
        open_btn = push_button("Open folder", "folder")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir()))))
        storage.addWidget(open_btn)
        self.root.addLayout(storage)
        self.add_buttons("Save settings")

    def apply(self) -> None:
        s = self.settings
        s.enabled_providers = [k for k, b in self.provider_boxes.items() if b.isChecked()] or ["openalex"]
        s.results_per_provider = self.per_provider.value()
        s.unpaywall_email = self.unpaywall.text().strip()
        s.ncbi_api_key = self.ncbi.text().strip()
        s.openalex_api_key = self.openalex.text().strip()
        s.semantic_scholar_api_key = self.s2.text().strip()
        s.save()


