"""Shared Qt widgets and helpers."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .theme import STATUS_BG, STATUS_COLORS


class Worker(QThread):
    """Run a blocking function off the UI thread."""

    ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args: Any, parent=None, **kwargs: Any):
        super().__init__(parent)
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    def run(self) -> None:
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # surfaced in the UI, never silently swallowed
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.ok.emit(result)


class Card(QFrame):
    def __init__(self, title: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 14)
        self._layout.setSpacing(8)
        if title:
            label = QLabel(title)
            label.setObjectName("CardTitle")
            self._layout.addWidget(label)

    def layout(self) -> QVBoxLayout:  # type: ignore[override]
        return self._layout

    def add(self, widget: QWidget) -> None:
        self._layout.addWidget(widget)


def page_header(title: str, subtitle: str = "") -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 4)
    layout.setSpacing(2)
    label = QLabel(title)
    label.setObjectName("PageTitle")
    layout.addWidget(label)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("PageSubtitle")
        sub.setWordWrap(True)
        layout.addWidget(sub)
    return box


def primary_button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("Primary")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def danger_button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("Danger")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def ghost_button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("Ghost")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def status_badge(status: str) -> QLabel:
    label = QLabel(status.replace("_", " ").title())
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    color = STATUS_COLORS.get(status, STATUS_COLORS["UNABLE_TO_DETERMINE"])
    bg = STATUS_BG.get(status, STATUS_BG["UNABLE_TO_DETERMINE"])
    label.setStyleSheet(
        f"color:{color}; background:{bg}; border:1px solid {color};"
        "border-radius:8px; padding:5px 10px; font-weight:700; font-size:10.5pt;"
    )
    label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return label


def setup_table(table: QTableWidget, headers: list[str], stretch_column: int | None = None,
                select_rows: bool = True,
                column_widths: dict[int, int] | None = None) -> None:
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(
        QAbstractItemView.SelectionMode.SingleSelection if select_rows
        else QAbstractItemView.SelectionMode.NoSelection
    )
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(42)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    for column, width in (column_widths or {}).items():
        table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        table.setColumnWidth(column, width)
    if stretch_column is not None:
        table.horizontalHeader().setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
    table.setWordWrap(False)


def table_item(text: Any, user_data: Any = None, align_center: bool = False) -> QTableWidgetItem:
    item = QTableWidgetItem("" if text is None else str(text))
    if user_data is not None:
        item.setData(Qt.ItemDataRole.UserRole, user_data)
    if align_center:
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def selected_id(table: QTableWidget) -> int | None:
    row = table.currentRow()
    if row < 0:
        return None
    item = table.item(row, 0)
    if item is None:
        return None
    data = item.data(Qt.ItemDataRole.UserRole)
    return int(data) if data is not None else None


def bold_font(size: int = 10) -> QFont:
    font = QFont()
    font.setPointSize(size)
    font.setBold(True)
    return font


def set_status_item(item: QTableWidgetItem, status: str) -> None:
    color = STATUS_COLORS.get(status, STATUS_COLORS["UNABLE_TO_DETERMINE"])
    item.setForeground(QColor(color))
    font = item.font()
    font.setBold(True)
    item.setFont(font)
    item.setText(status.replace("_", " ").title())
