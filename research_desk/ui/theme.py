"""Colour palettes, typography and the application stylesheet."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str           # window background
    sidebar: str      # sidebar background
    surface: str      # cards, panels
    surface2: str     # inputs, hover
    surface3: str     # pressed, selected rows
    border: str
    border_strong: str
    text: str
    text2: str        # secondary text
    muted: str        # tertiary text
    accent: str
    accent_hover: str
    accent_soft: str  # translucent accent for selections
    accent_text: str  # text on accent
    success: str
    warning: str
    danger: str
    info: str
    shadow: str

    def q(self, attr: str) -> QColor:
        return QColor(getattr(self, attr))


def rgba(color: str, alpha: float) -> str:
    """CSS rgba() for stylesheets (Qt treats 8-digit hex as #AARRGGBB)."""
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha:.3f})"


DARK = Palette(
    name="dark",
    bg="#0e1015", sidebar="#0b0d11", surface="#151820", surface2="#1b1f29", surface3="#232836",
    border="#232733", border_strong="#2f3544",
    text="#e8eaf0", text2="#b4bac8", muted="#7d8598",
    accent="#7c6cf2", accent_hover="#9083f5", accent_soft="#297c6cf2", accent_text="#ffffff",
    success="#3ecf8e", warning="#f5a524", danger="#f0506e", info="#38bdf8", shadow="#000000",
)

LIGHT = Palette(
    name="light",
    bg="#f5f6f8", sidebar="#eef0f3", surface="#ffffff", surface2="#f1f3f6", surface3="#e7eaf0",
    border="#e2e5eb", border_strong="#d3d8e0",
    text="#151922", text2="#3f4757", muted="#6b7385",
    accent="#5b4be0", accent_hover="#4a3bd0", accent_soft="#1f5b4be0", accent_text="#ffffff",
    success="#159a62", warning="#c27c0e", danger="#d93556", info="#0284c7", shadow="#1b2030",
)

PALETTES = {"dark": DARK, "light": LIGHT}

FONT_CANDIDATES = ["Inter", "Inter Variable", "Noto Sans", "Cantarell", "Segoe UI", "Helvetica Neue", "Arial"]
MONO_CANDIDATES = ["JetBrains Mono", "Noto Sans Mono", "DejaVu Sans Mono", "Monospace"]


def _pick(candidates: list[str]) -> str:
    families = set(QFontDatabase.families())
    return next((f for f in candidates if f in families), QFont().defaultFamily())


class ThemeManager(QObject):
    changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.palette: Palette = DARK
        self.font_family = "Sans Serif"
        self.mono_family = "Monospace"

    def apply(self, app: QApplication, name: str) -> None:
        self.palette = PALETTES.get(name, DARK)
        self.font_family = _pick(FONT_CANDIDATES)
        self.mono_family = _pick(MONO_CANDIDATES)
        font = QFont(self.font_family, 10)
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        app.setFont(font)
        app.setPalette(self._qpalette())
        app.setStyleSheet(stylesheet(self.palette, self.font_family, self.mono_family))
        self.changed.emit(self.palette)

    def _qpalette(self) -> QPalette:
        p = self.palette
        qp = QPalette()
        role = QPalette.ColorRole
        qp.setColor(role.Window, QColor(p.bg))
        qp.setColor(role.WindowText, QColor(p.text))
        qp.setColor(role.Base, QColor(p.surface))
        qp.setColor(role.AlternateBase, QColor(p.surface2))
        qp.setColor(role.Text, QColor(p.text))
        qp.setColor(role.Button, QColor(p.surface2))
        qp.setColor(role.ButtonText, QColor(p.text))
        qp.setColor(role.Highlight, QColor(p.accent))
        qp.setColor(role.HighlightedText, QColor(p.accent_text))
        qp.setColor(role.ToolTipBase, QColor(p.surface3))
        qp.setColor(role.ToolTipText, QColor(p.text))
        qp.setColor(role.PlaceholderText, QColor(p.muted))
        qp.setColor(role.Link, QColor(p.accent))
        qp.setColor(role.Mid, QColor(p.border))
        qp.setColor(QPalette.ColorGroup.Disabled, role.Text, QColor(p.muted))
        qp.setColor(QPalette.ColorGroup.Disabled, role.ButtonText, QColor(p.muted))
        return qp


theme = ThemeManager()


def stylesheet(p: Palette, font: str, mono: str) -> str:
    return f"""
* {{ outline: none; }}
QWidget {{ color: {p.text}; font-family: "{font}"; font-size: 10pt; }}
QMainWindow, #Root {{ background: {p.bg}; }}
QToolTip {{ background: {p.surface3}; color: {p.text}; border: 1px solid {p.border_strong};
           border-radius: 6px; padding: 5px 8px; }}

/* ---------- Sidebar ---------- */
#Sidebar {{ background: {p.sidebar}; border-right: 1px solid {p.border}; }}
#Sidebar QListWidget {{ background: transparent; border: none; }}
#AppTitle {{ font-size: 12.5pt; font-weight: 650; letter-spacing: 0.2px; }}
#AppSubtitle {{ color: {p.muted}; font-size: 8.5pt; }}
#SidebarHeader {{ color: {p.muted}; font-size: 8pt; font-weight: 650; letter-spacing: 0.8px; }}

/* ---------- Typography ---------- */
#PageTitle {{ font-size: 17pt; font-weight: 700; }}
#PageSubtitle {{ color: {p.muted}; }}
#HeroTitle {{ font-size: 26pt; font-weight: 750; }}
#HeroSubtitle {{ color: {p.text2}; font-size: 11pt; }}
#DetailTitle {{ font-size: 14.5pt; font-weight: 700; }}
#DetailMeta {{ color: {p.text2}; }}
#SectionLabel {{ color: {p.muted}; font-size: 8pt; font-weight: 650; letter-spacing: 0.8px; }}
#Muted {{ color: {p.muted}; }}
#EmptyTitle {{ font-size: 13pt; font-weight: 650; }}
#EmptyText {{ color: {p.muted}; }}
#Kbd {{ color: {p.muted}; background: {p.surface2}; border: 1px solid {p.border_strong};
        border-radius: 4px; padding: 1px 5px; font-family: "{mono}"; font-size: 8pt; }}

/* ---------- Panels ---------- */
#Panel, #DetailPanel {{ background: {p.surface}; border-left: 1px solid {p.border}; }}
#Card {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 12px; }}
#Toolbar {{ background: {p.bg}; border-bottom: 1px solid {p.border}; }}
#TldrBox {{ background: {p.accent_soft}; border-radius: 10px; }}
QSplitter::handle {{ background: {p.border}; }}
QSplitter::handle:horizontal {{ width: 1px; }}

/* ---------- Inputs ---------- */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
    background: {p.surface2}; border: 1px solid {p.border}; border-radius: 8px;
    padding: 6px 10px; selection-background-color: {p.accent}; selection-color: {p.accent_text};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color: {p.border_strong}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {p.accent}; }}
#SearchHero {{ font-size: 12.5pt; padding: 12px 14px 12px 40px; border-radius: 12px;
              background: {p.surface}; border: 1px solid {p.border_strong}; }}
#SearchHero:focus {{ border-color: {p.accent}; }}
#SearchSmall {{ padding-left: 32px; border-radius: 8px; }}
#NoteEditor {{ font-family: "{mono}"; font-size: 10pt; background: {p.surface};
               border: 1px solid {p.border}; padding: 10px; line-height: 140%; }}
#NotePreview {{ background: {p.surface}; border: 1px solid {p.border}; padding: 6px; }}
#UrlBar {{ border-radius: 16px; padding: 6px 14px; }}
#TagInput {{ background: transparent; border: 1px dashed {p.border_strong}; border-radius: 11px;
             padding: 2px 9px; font-size: 9pt; min-height: 18px; }}
#TagInput:focus {{ border-style: solid; border-color: {p.accent}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: none; width: 0; }}
QComboBox QAbstractItemView {{ background: {p.surface}; border: 1px solid {p.border_strong};
    border-radius: 8px; padding: 4px; selection-background-color: {p.accent_soft}; selection-color: {p.text}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

/* ---------- Buttons ---------- */
QPushButton {{ background: {p.surface2}; border: 1px solid {p.border}; border-radius: 8px;
               padding: 6px 13px; font-weight: 550; }}
QPushButton:hover {{ background: {p.surface3}; border-color: {p.border_strong}; }}
QPushButton:pressed {{ background: {p.border_strong}; }}
QPushButton:disabled {{ color: {p.muted}; background: {p.surface}; }}
QPushButton#Primary {{ background: {p.accent}; color: {p.accent_text}; border: 1px solid {p.accent}; }}
QPushButton#Primary:hover {{ background: {p.accent_hover}; border-color: {p.accent_hover}; }}
QPushButton#Primary:disabled {{ background: {p.surface3}; border-color: {p.surface3}; color: {p.muted}; }}
QPushButton#Ghost, QToolButton#Ghost {{ background: transparent; border: 1px solid transparent; }}
QPushButton#Ghost:hover, QToolButton#Ghost:hover {{ background: {p.surface2}; border-color: {p.border}; }}
QPushButton#Danger {{ color: {p.danger}; }}
QPushButton#Danger:hover {{ background: {p.danger}; color: white; border-color: {p.danger}; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 5px; }}
QToolButton:hover {{ background: {p.surface2}; border-color: {p.border}; }}
QToolButton:pressed, QToolButton:checked {{ background: {p.surface3}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QPushButton#Chip {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 14px;
                   padding: 4px 12px; font-weight: 500; color: {p.text2}; }}
QPushButton#Chip:hover {{ border-color: {p.border_strong}; color: {p.text}; }}
QPushButton#Chip:checked {{ background: {p.accent_soft}; border-color: {p.accent}; color: {p.text}; }}
QPushButton#Segment {{ background: transparent; border: none; border-radius: 7px; padding: 5px 14px;
                      color: {p.text2}; font-weight: 600; }}
QPushButton#Segment:checked {{ background: {p.surface3}; color: {p.text}; }}
#SegmentBar {{ background: {p.surface2}; border: 1px solid {p.border}; border-radius: 9px; }}
QPushButton#SidebarButton {{ background: transparent; border: none; text-align: left; padding: 7px 10px;
                            color: {p.text2}; border-radius: 8px; font-weight: 500; }}
QPushButton#SidebarButton:hover {{ background: {p.surface2}; color: {p.text}; }}

/* ---------- Lists, tabs, menus ---------- */
QListView, QListWidget, QTreeView {{ background: transparent; border: none; }}
QListView#NoteList::item {{ padding: 8px 10px; border-radius: 8px; margin: 1px 0; color: {p.text2}; }}
QListView#NoteList::item:selected {{ background: {p.accent_soft}; color: {p.text}; }}
QListView#NoteList::item:hover:!selected {{ background: {p.surface2}; }}
QTabWidget::pane {{ border: none; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; color: {p.muted}; padding: 8px 2px; margin-right: 18px;
                border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {p.text}; border-bottom-color: {p.accent}; }}
QTabBar::tab:hover:!selected {{ color: {p.text2}; }}
QMenu {{ background: {p.surface}; border: 1px solid {p.border_strong}; border-radius: 10px; padding: 5px; }}
QMenu::item {{ padding: 6px 26px 6px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p.accent_soft}; }}
QMenu::item:disabled {{ color: {p.muted}; }}
QMenu::separator {{ height: 1px; background: {p.border}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 8px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {p.border_strong};
                       background: {p.surface2}; }}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; }}

/* ---------- Scrollbars ---------- */
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p.border_strong}; border-radius: 3px; min-height: 30px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: {p.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p.border_strong}; border-radius: 3px; min-width: 30px; margin: 2px 0; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- Dialogs & overlays ---------- */
QDialog {{ background: {p.surface}; }}
#Palette {{ background: {p.surface}; border: 1px solid {p.border_strong}; border-radius: 14px; }}
#PaletteInput {{ background: transparent; border: none; border-bottom: 1px solid {p.border};
                 border-radius: 0; font-size: 12pt; padding: 14px 16px; }}
#Toast {{ background: {p.surface3}; border: 1px solid {p.border_strong}; border-radius: 10px; }}
#ToastText {{ color: {p.text}; }}
#StatusBar {{ background: {p.sidebar}; border-top: 1px solid {p.border}; }}
#StatusText {{ color: {p.muted}; font-size: 8.5pt; }}
QProgressBar {{ background: {p.surface2}; border: none; border-radius: 2px; max-height: 3px; }}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 2px; }}
"""
