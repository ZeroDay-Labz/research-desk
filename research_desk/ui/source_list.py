"""Card-style list of sources used by both the search results and the library."""

from __future__ import annotations

import json

from PySide6.QtCore import (
    QAbstractListModel,
    QMimeData,
    QModelIndex,
    QPersistentModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from ..db.models import Source
from .icons import pixmap
from .theme import theme

MIME = "application/x-researchdesk-sources"
SourceRole = Qt.ItemDataRole.UserRole + 1

PROVIDER_LABELS = {
    "openalex": "OpenAlex", "pubmed": "PubMed", "arxiv": "arXiv", "europepmc": "Europe PMC",
    "crossref": "Crossref", "semantic_scholar": "Semantic Scholar", "web": "Web", "clip": "Clipped",
    "import": "Imported",
}


class SourceListModel(QAbstractListModel):
    def __init__(self, mode: str = "library") -> None:
        super().__init__()
        self.mode = mode  # "library" | "search"
        self.sources: list[Source] = []
        self.library_keys: set[str] = set()

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.sources)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        src = self.sources[index.row()]
        if role == SourceRole:
            return src
        if role == Qt.ItemDataRole.DisplayRole:
            return src.title
        if role == Qt.ItemDataRole.ToolTipRole:
            return None
        return None

    def flags(self, index: QModelIndex):
        base = super().flags(index)
        if index.isValid() and self.mode == "library":
            base |= Qt.ItemFlag.ItemIsDragEnabled
        return base

    def mimeTypes(self) -> list[str]:  # noqa: N802
        return [MIME]

    def mimeData(self, indexes) -> QMimeData:  # noqa: N802
        md = QMimeData()
        ids = [self.sources[i.row()].id for i in indexes if self.sources[i.row()].id is not None]
        md.setData(MIME, json.dumps(ids).encode())
        md.setText("\n".join(self.sources[i.row()].title for i in indexes))
        return md

    def supportedDragActions(self):  # noqa: N802
        return Qt.DropAction.CopyAction | Qt.DropAction.LinkAction

    def set_sources(self, sources: list[Source], library_keys: set[str] | None = None) -> None:
        self.beginResetModel()
        self.sources = sources
        if library_keys is not None:
            self.library_keys = library_keys
        self.endResetModel()

    def in_library(self, src: Source) -> bool:
        return src.id is not None or src.dedupe_key() in self.library_keys or (
            Source(title=src.title, year=src.year).dedupe_key() in self.library_keys)

    def refresh_row(self, row: int) -> None:
        idx = self.index(row)
        self.dataChanged.emit(idx, idx)

    def row_of(self, source_id: int) -> int:
        return next((i for i, s in enumerate(self.sources) if s.id == source_id), -1)


def _layout_lines(text: str, font: QFont, width: float, max_lines: int) -> list[tuple[str, float]]:
    """Wrap text to width; elide the last line. Returns (line_text, height) pairs."""
    fm = QFontMetrics(font)
    layout = QTextLayout(text, font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(opt)
    layout.beginLayout()
    lines = []
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        lines.append((line.textStart(), line.textLength()))
    layout.endLayout()
    out = []
    for i, (start, length) in enumerate(lines[:max_lines]):
        chunk = text[start:start + length].rstrip("\n")
        if i == max_lines - 1 and len(lines) > max_lines:
            chunk = fm.elidedText(text[start:].replace("\n", " "), Qt.TextElideMode.ElideRight, int(width))
        out.append((chunk.rstrip(), fm.height()))
    return out


class SourceCardDelegate(QStyledItemDelegate):
    PAD_X = 16
    PAD_Y = 13
    MARGIN_X = 10
    MARGIN_Y = 4

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.title_font = QFont(theme.font_family, 10)
        self.title_font.setWeight(QFont.Weight.DemiBold)
        self.meta_font = QFont(theme.font_family, 9)
        self.body_font = QFont(theme.font_family, 9)
        self.badge_font = QFont(theme.font_family, 8)
        self.badge_font.setWeight(QFont.Weight.DemiBold)

    def refresh_fonts(self) -> None:
        for f in (self.title_font, self.meta_font, self.body_font, self.badge_font):
            f.setFamily(theme.font_family)

    # --------------------------------------------------------------- geometry
    def _content_width(self, option_rect: QRect) -> float:
        return option_rect.width() - 2 * (self.MARGIN_X + self.PAD_X) - 28

    def _snippet(self, src: Source, mode: str) -> str:
        text = src.tldr or src.abstract
        if not text and src.full_text:
            text = src.full_text[:400]
        return text

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        src: Source = index.data(SourceRole)
        model = index.model()
        mode = getattr(model, "mode", "library")
        width = max(200, self._content_width(option.rect) if option.rect.width() > 0 else 520)
        h = 2 * (self.MARGIN_Y + self.PAD_Y)
        h += sum(lh for _, lh in _layout_lines(src.title, self.title_font, width, 2))
        h += 4 + QFontMetrics(self.meta_font).height()
        snippet = self._snippet(src, mode)
        if snippet:
            h += 6 + sum(lh for _, lh in _layout_lines(snippet, self.body_font, width, 2 if mode == "search" else 1))
        h += 10 + 20  # badges row
        return QSize(option.rect.width(), int(h))

    # --------------------------------------------------------------- painting
    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        src: Source = index.data(SourceRole)
        model = index.model()
        mode = getattr(model, "mode", "library")
        p = theme.palette
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        card = QRectF(option.rect).adjusted(self.MARGIN_X, self.MARGIN_Y, -self.MARGIN_X, -self.MARGIN_Y)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        path = QPainterPath()
        path.addRoundedRect(card, 11, 11)
        fill = QColor(p.surface)
        if selected:
            fill = QColor(p.accent)
            fill.setAlphaF(0.13 if p.name == "dark" else 0.09)
            painter.fillPath(path, QColor(p.surface))
        elif hover:
            fill = QColor(p.surface2)
        painter.fillPath(path, fill)
        border = QColor(p.accent) if selected else QColor(p.border_strong if hover else p.border)
        painter.setPen(QPen(border, 1.2 if selected else 1.0))
        painter.drawPath(path)

        x = card.left() + self.PAD_X
        y = card.top() + self.PAD_Y
        width = card.width() - 2 * self.PAD_X - 28

        # unread indicator
        if mode == "library" and src.read_status == "unread":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p.accent))
            painter.drawEllipse(QPointF(card.left() + 7, y + 9), 3, 3)

        # star / in-library marker, top-right
        corner = QRectF(card.right() - self.PAD_X - 18, y, 18, 18)
        if mode == "library":
            if src.starred:
                painter.drawPixmap(corner.toRect(), pixmap("star-filled", p.warning, 18))
        elif model.in_library(src):
            painter.drawPixmap(corner.toRect(), pixmap("check", p.success, 18, stroke=2.4))

        # title
        painter.setPen(QColor(p.text))
        painter.setFont(self.title_font)
        for line, lh in _layout_lines(src.title, self.title_font, width, 2):
            painter.drawText(QRectF(x, y, width, lh), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
            y += lh

        # meta line
        y += 4
        meta_bits = [b for b in (src.short_authors(3), src.venue, str(src.year) if src.year else "") if b]
        meta = "  ·  ".join(meta_bits) or src.link
        painter.setFont(self.meta_font)
        painter.setPen(QColor(p.text2))
        fm = QFontMetrics(self.meta_font)
        painter.drawText(QRectF(x, y, width + 24, fm.height()), Qt.AlignmentFlag.AlignLeft,
                         fm.elidedText(meta, Qt.TextElideMode.ElideRight, int(width + 24)))
        y += fm.height()

        # snippet
        snippet = self._snippet(src, mode)
        if snippet:
            y += 6
            painter.setFont(self.body_font)
            painter.setPen(QColor(p.muted))
            for line, lh in _layout_lines(snippet, self.body_font, width + 24, 2 if mode == "search" else 1):
                painter.drawText(QRectF(x, y, width + 24, lh), Qt.AlignmentFlag.AlignLeft, line)
                y += lh

        # badges
        y += 10
        bx = x
        badges: list[tuple[str, str, str | None]] = []  # text, color, icon
        badges.append((src.type_label, p.info if src.source_type == "preprint" else p.text2, None))
        if src.is_open_access:
            badges.append(("Open access", p.success, "unlock"))
        if src.pdf_path:
            badges.append(("PDF", p.danger, "file-text"))
        if src.citation_count:
            badges.append((f"{src.citation_count:,} cited", p.warning, "quote-cite"))
        if mode == "search":
            if model.in_library(src):
                badges.append(("In library", p.success, "check"))
            providers = ", ".join(PROVIDER_LABELS.get(k, k) for k in src.providers[:3])
            if providers:
                badges.append((providers, p.muted, None))
        else:
            for t in src.tags[:4]:
                badges.append((f"# {t}", p.accent, None))
        painter.setFont(self.badge_font)
        bfm = QFontMetrics(self.badge_font)
        right_limit = card.right() - self.PAD_X
        for text, color, icon_name in badges:
            tw = bfm.horizontalAdvance(text)
            w = tw + 16 + (14 if icon_name else 0)
            if bx + w > right_limit:
                break
            rect = QRectF(bx, y, w, 20)
            bg = QColor(color)
            bg.setAlphaF(0.13)
            pill = QPainterPath()
            pill.addRoundedRect(rect, 10, 10)
            painter.fillPath(pill, bg)
            tx = rect.left() + 8
            if icon_name:
                painter.drawPixmap(QRect(int(tx), int(rect.top() + 4), 12, 12), pixmap(icon_name, color, 12, stroke=2.2))
                tx += 14
            painter.setPen(QColor(color))
            painter.drawText(QRectF(tx, rect.top(), tw + 2, 20), Qt.AlignmentFlag.AlignVCenter, text)
            bx += w + 6

        painter.restore()


class SourceListView(QListView):
    def __init__(self, mode: str = "library") -> None:
        super().__init__()
        self.source_model = SourceListModel(mode)
        self.setModel(self.source_model)
        self.delegate = SourceCardDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(18)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSpacing(0)
        self.setFrameShape(QListView.Shape.NoFrame)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.viewport().setAutoFillBackground(False)
        if mode == "library":
            self.setDragEnabled(True)
            self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
            self.setDefaultDropAction(Qt.DropAction.CopyAction)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.scheduleDelayedItemsLayout()  # recompute wrapped heights

    def current_source(self) -> Source | None:
        idx = self.currentIndex()
        return idx.data(SourceRole) if idx.isValid() else None

    def selected_sources(self) -> list[Source]:
        rows = sorted({i.row() for i in self.selectionModel().selectedIndexes()})
        return [self.source_model.sources[r] for r in rows]

    def select_source_id(self, source_id: int) -> None:
        row = self.source_model.row_of(source_id)
        if row >= 0:
            self.setCurrentIndex(self.source_model.index(row))

    def persistent(self, row: int) -> QPersistentModelIndex:
        return QPersistentModelIndex(self.source_model.index(row))
