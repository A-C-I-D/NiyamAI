"""Main window and application bootstrap."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, APP_TAGLINE, __version__, config
from ..db import Database
from ..services import AppService
from .pages import (
    CompliancePage,
    DashboardPage,
    KnowledgePage,
    PlanPage,
    ProjectsPage,
    SettingsPage,
)
from .theme import BG, BLUE, BORDER, MUTED, NAVY, QSS, TEXT

NAV_ITEMS = [
    ("Dashboard", "Overview and recent activity"),
    ("Projects", "Building information"),
    ("Plan Analysis", "Extract plan measurements"),
    ("Compliance", "Run checks and reports"),
    ("Knowledge Base", "Documents and parameters"),
    ("Settings", "LLM and evidence policy"),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.service = AppService(self.db)
        self.setWindowTitle(f"{APP_NAME} - {APP_TAGLINE}")
        self.resize(1320, 860)
        self.setMinimumSize(1120, 720)
        self._build()

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar())
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.projects_page = ProjectsPage(self.db, self.service, notify=self.notify)
        self.plan_page = PlanPage(self.db, self.service, notify=self.notify)
        self.compliance_page = CompliancePage(self.db, self.service, notify=self.notify)
        self.knowledge_page = KnowledgePage(self.db, self.service, notify=self.notify)
        self.settings_page = SettingsPage(self.db, self.service, notify=self.notify,
                                          on_seed=self.knowledge_page.seed_demo)
        self.dashboard_page = DashboardPage(
            self.db, self.service,
            on_new_project=self.projects_page.new_project,
            on_try_sample_plan=self.open_sample_plan,
            on_seed=self.knowledge_page.seed_demo,
            on_open_project=self.open_project,
            on_open_knowledge=lambda: self.go_to(4),
        )
        self.pages = [
            self.dashboard_page,
            self.projects_page,
            self.plan_page,
            self.compliance_page,
            self.knowledge_page,
            self.settings_page,
        ]
        for page in self.pages:
            self.stack.addWidget(page)

        self.statusBar().showMessage(
            f"Local single-user app · No account required · Data: {config.data_dir()} | Version {__version__}")
        self.go_to(0)

    def _sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(252)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 16)
        layout.setSpacing(6)

        brand = QLabel(APP_NAME)
        brand.setObjectName("Brand")
        layout.addWidget(brand)
        sub = QLabel(APP_TAGLINE)
        sub.setObjectName("BrandSub")
        layout.addWidget(sub)
        layout.addSpacing(18)

        section = QLabel("WORKSPACE")
        section.setObjectName("SidebarSection")
        layout.addWidget(section)
        layout.addSpacing(2)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for index, (label, tooltip) in enumerate(NAV_ITEMS):
            button = QPushButton(label)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setToolTip(tooltip)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, i=index: self.go_to(i))
            self.nav_group.addButton(button, index)
            self.nav_buttons.append(button)
            layout.addWidget(button)
        self.nav_buttons[0].setChecked(True)

        layout.addStretch(1)
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet(f"color:{BORDER};")
        layout.addWidget(divider)
        self.kb_label = QLabel("Knowledge base: loading...")
        self.kb_label.setObjectName("SidebarStatus")
        self.kb_label.setWordWrap(True)
        layout.addWidget(self.kb_label)
        self.llm_label = QLabel("LLM: not configured")
        self.llm_label.setObjectName("SidebarStatus")
        self.llm_label.setWordWrap(True)
        layout.addWidget(self.llm_label)
        version = QLabel(f"v{__version__} | offline-first")
        version.setObjectName("SidebarStatus")
        layout.addWidget(version)
        return sidebar

    def go_to(self, index: int) -> None:
        if not (0 <= index < len(self.pages)):
            return
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setChecked(True)
        page = self.pages[index]
        if hasattr(page, "refresh"):
            page.refresh()
        self.update_sidebar()

    def open_project(self, project_id: int) -> None:
        self.compliance_page.set_project(project_id)
        self.go_to(3)

    def open_sample_plan(self) -> None:
        sample = Path(__file__).resolve().parents[2] / "test-plans" / "niyamai-labelled-residential-500sqm.dxf"
        if sample.is_file():
            self.plan_page.set_plan_file(sample)
        self.go_to(2)

    def notify(self) -> None:
        self.dashboard_page.refresh()
        self.update_sidebar()

    def update_sidebar(self) -> None:
        stats = self.db.stats()
        self.kb_label.setText(
            f"Knowledge base: {stats['documents']} docs, "
            f"{stats['verified_documents']} verified, {stats['chunks']} passages"
        )
        provider = self.db.get_setting("llm_provider", "none") or "none"
        mode = self.db.get_setting("explanation_mode", "template")
        self.llm_label.setText(f"LLM: {provider} | explanations: {mode}")

    def closeEvent(self, event) -> None:  # noqa: N802
        super().closeEvent(event)


def _apply_light_palette(app: QApplication) -> None:
    palette = QPalette()
    for role, color in {
        QPalette.ColorRole.Window: BG,
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: "#FFFFFF",
        QPalette.ColorRole.AlternateBase: "#F1F5F9",
        QPalette.ColorRole.ToolTipBase: NAVY,
        QPalette.ColorRole.ToolTipText: "#FFFFFF",
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.Button: "#FFFFFF",
        QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.BrightText: "#B91C1C",
        QPalette.ColorRole.Highlight: BLUE,
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
        QPalette.ColorRole.Link: BLUE,
        QPalette.ColorRole.LinkVisited: "#6B21A8",
        QPalette.ColorRole.Light: "#FFFFFF",
        QPalette.ColorRole.Midlight: "#E2E8F0",
        QPalette.ColorRole.Mid: BORDER,
        QPalette.ColorRole.Dark: "#64748B",
        QPalette.ColorRole.Shadow: "#334155",
        QPalette.ColorRole.PlaceholderText: "#64748B",
    }.items():
        palette.setColor(role, QColor(color))
    for role, color in {
        QPalette.ColorRole.WindowText: MUTED,
        QPalette.ColorRole.Text: MUTED,
        QPalette.ColorRole.ButtonText: MUTED,
        QPalette.ColorRole.Base: "#F1F5F9",
        QPalette.ColorRole.Button: "#F1F5F9",
    }.items():
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(color))
    app.setPalette(palette)


def run_gui() -> int:
    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(APP_NAME)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    _apply_light_palette(app)
    font_dir = Path(__file__).parent / "assets" / "fonts"
    for font_file in ("Lato-Regular.ttf", "Lato-Bold.ttf", "EBGaramond-Variable.ttf"):
        QFontDatabase.addApplicationFont(str(font_dir / font_file))
    body_font = QFont("Lato")
    body_font.setPointSizeF(12)
    app.setFont(body_font)
    app.setStyleSheet(QSS)
    window = MainWindow()
    window.show()
    return app.exec()
