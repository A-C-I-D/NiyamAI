"""All desktop pages: dashboard, projects, plan analysis, compliance, knowledge, settings."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__, config
from ..db import Database
from ..models import STATUS_LABELS
from ..plans.analyze import extraction_capabilities
from ..rag.llm import LLMClient
from ..rag.parameters import PARAMETER_DEFINITIONS, ParameterResolver
from ..seed import seed_demo, seed_official_udcpr
from ..services import AppService
from .dialogs import DocumentDialog, ParameterDialog, ProjectDialog
from .theme import BLUE, MUTED, NAVY, STATUS_BG, STATUS_COLORS
from .widgets import (
    Card,
    Worker,
    danger_button,
    page_header,
    primary_button,
    selected_id,
    setup_table,
    status_badge,
    table_item,
)

FIELD_PRETTY = {
    "plot_area": "Plot area",
    "plot_length": "Plot length",
    "plot_width": "Plot width",
    "road_width": "Road width",
    "floors": "Floors",
    "building_height": "Building height",
    "builtup_area": "Built-up area",
    "coverage_area": "Coverage area",
    "parking_provided": "Parking spaces",
    "front_setback": "Front setback",
    "side_setback_left": "Left side setback",
    "side_setback_right": "Right side setback",
    "rear_setback": "Rear setback",
}


class DashboardPage(QWidget):
    def __init__(self, db: Database, service: AppService,
                 on_new_project: Callable[[], None] | None = None,
                 on_try_sample_plan: Callable[[], None] | None = None,
                 on_seed: Callable[[], None] | None = None,
                 on_open_project: Callable[[int], None] | None = None,
                 on_open_knowledge: Callable[[], None] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.on_new_project = on_new_project
        self.on_try_sample_plan = on_try_sample_plan
        self.on_seed = on_seed
        self.on_open_project = on_open_project
        self.on_open_knowledge = on_open_knowledge
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 24)
        root.setSpacing(18)

        hero = QFrame()
        hero.setObjectName("HeroPanel")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(26, 22, 26, 22)
        hero_layout.setSpacing(24)
        hero_copy = QVBoxLayout()
        hero_copy.setSpacing(6)
        eyebrow = QLabel("LOCAL WORKSPACE  ·  PRELIMINARY REVIEW")
        eyebrow.setObjectName("HeroEyebrow")
        hero_copy.addWidget(eyebrow)
        hero_title = QLabel("Building plan review, made clearer.")
        hero_title.setObjectName("HeroTitle")
        hero_title.setWordWrap(True)
        hero_copy.addWidget(hero_title)
        hero_subtitle = QLabel(
            "Read drawing values, organize source documents, and review evidence before a check."
        )
        hero_subtitle.setObjectName("HeroSubtitle")
        hero_subtitle.setWordWrap(True)
        hero_copy.addWidget(hero_subtitle)
        hero_layout.addLayout(hero_copy, 1)
        hero_actions = QVBoxLayout()
        hero_actions.setSpacing(10)
        new_btn = primary_button("Create a project")
        new_btn.setMinimumWidth(220)
        new_btn.clicked.connect(lambda: self.on_new_project and self.on_new_project())
        hero_actions.addWidget(new_btn)
        sample_btn = QPushButton("Open sample drawing")
        sample_btn.setObjectName("HeroSecondary")
        sample_btn.setMinimumWidth(220)
        sample_btn.clicked.connect(lambda: self.on_try_sample_plan and self.on_try_sample_plan())
        hero_actions.addWidget(sample_btn)
        hero_layout.addLayout(hero_actions)
        root.addWidget(hero)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.stat_labels: dict[str, QLabel] = {}
        for key, label in (
            ("projects", "Building projects"),
            ("documents", "Regulatory documents"),
            ("parameters", "Verified / total parameters"),
            ("runs", "Compliance runs"),
        ):
            card = Card()
            card.setObjectName("MetricCard")
            value = QLabel("0")
            value.setObjectName("StatValue")
            text = QLabel(label)
            text.setObjectName("StatLabel")
            card.add(value)
            card.add(text)
            self.stat_labels[key] = value
            stats_row.addWidget(card, 1)
        root.addLayout(stats_row)

        body = QHBoxLayout()
        body.setSpacing(14)
        recent_card = Card("Recent projects")
        self.recent_table = QTableWidget(0, 4)
        setup_table(self.recent_table, ["Project", "Building type", "Latest status", "Open"],
                    stretch_column=0, column_widths={1: 135, 2: 145, 3: 72})
        self.recent_table.cellClicked.connect(self._open_recent)
        self.recent_empty = QLabel("No projects yet. Create a building project to get started.")
        self.recent_empty.setObjectName("EmptyState")
        self.recent_empty.setWordWrap(True)
        self.recent_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.recent_content = QStackedWidget()
        self.recent_content.addWidget(self.recent_table)
        self.recent_content.addWidget(self.recent_empty)
        recent_card.add(self.recent_content)
        body.addWidget(recent_card, 3)

        kb_card = Card("Regulatory data readiness")
        self.kb_summary = QLabel("")
        self.kb_summary.setWordWrap(True)
        kb_card.add(self.kb_summary)
        readiness_row = QHBoxLayout()
        self.readiness_label = QLabel("0% verified")
        self.readiness_label.setObjectName("ReadinessValue")
        readiness_row.addWidget(self.readiness_label)
        readiness_row.addStretch(1)
        kb_card.layout().addLayout(readiness_row)
        self.readiness_bar = QProgressBar()
        self.readiness_bar.setRange(0, 100)
        self.readiness_bar.setTextVisible(False)
        self.readiness_bar.setAccessibleName("Verified regulatory parameter coverage")
        kb_card.add(self.readiness_bar)
        self.kb_warning = QLabel("")
        self.kb_warning.setObjectName("NoticeWarning")
        self.kb_warning.setWordWrap(True)
        kb_card.add(self.kb_warning)
        kb_actions = QHBoxLayout()
        seed_btn = QPushButton("Load demo data")
        seed_btn.clicked.connect(lambda: self.on_seed and self.on_seed())
        kb_actions.addWidget(seed_btn)
        kb_btn = QPushButton("Open knowledge base")
        kb_btn.clicked.connect(lambda: self.on_open_knowledge and self.on_open_knowledge())
        kb_actions.addWidget(kb_btn)
        kb_card.layout().addLayout(kb_actions)
        hint = QLabel(
            "Upload official UDCPR documents in the Knowledge Base screen, verify each extracted "
            "parameter against its clause and page, then mark the document verified."
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        kb_card.add(hint)
        kb_card.layout().addStretch(1)
        body.addWidget(kb_card, 2)
        root.addLayout(body, 1)

        disclaimer = QLabel(
            "Preliminary assistance only. NiyamAI does not replace statutory approval or "
            "professional judgment. A project is never marked compliant while mandatory evidence "
            "or building information is missing."
        )
        disclaimer.setWordWrap(True)
        disclaimer.setObjectName("Muted")
        root.addWidget(disclaimer)

    def refresh(self) -> None:
        stats = self.db.stats()
        self.stat_labels["projects"].setText(str(stats["projects"]))
        self.stat_labels["documents"].setText(str(stats["documents"]))
        self.stat_labels["parameters"].setText(f"{stats['verified_parameters']} / {stats['parameters']}")
        self.stat_labels["runs"].setText(str(stats["runs"]))

        projects = self.db.list_projects()[:8]
        self.recent_table.setRowCount(0)
        for project in projects:
            row = self.recent_table.rowCount()
            self.recent_table.insertRow(row)
            item = table_item(project["name"], project["id"])
            item.setToolTip(project["name"])
            self.recent_table.setItem(row, 0, item)
            self.recent_table.setItem(row, 1, table_item(project["building_type"].title()))
            self.recent_table.setItem(row, 2, table_item(str(project["status"]).replace("_", " ").title()))
            open_item = QTableWidgetItem("Open")
            open_item.setData(Qt.ItemDataRole.UserRole, project["id"])
            open_item.setToolTip("Open this project’s compliance review")
            self.recent_table.setItem(row, 3, open_item)

        docs = self.db.list_documents(include_superseded=False)
        verified = [d for d in docs if d["status"] == "verified"]
        demo = [d for d in docs if d["status"] == "demo"]
        self.kb_summary.setText(
            f"{len(docs)} active document(s), {len(verified)} verified, {len(demo)} demonstration. "
            f"{stats['chunks']} indexed passages and {stats['parameters']} extracted parameters."
        )
        total = stats["parameters"]
        verified_parameters = stats["verified_parameters"]
        coverage = round(verified_parameters * 100 / total) if total else 0
        self.readiness_bar.setValue(coverage)
        self.readiness_label.setText(f"{coverage}% verified")
        self.recent_content.setCurrentWidget(self.recent_table if projects else self.recent_empty)
        if not docs:
            self.kb_warning.setText(
                "The knowledge base is empty. Compliance checks will return 'unable to determine' "
                "until official documents are ingested."
            )
        elif not verified:
            self.kb_warning.setText(
                "No verified regulatory documents are available. Results can use demonstration "
                "data only and are marked as not suitable for statutory use."
            )
        else:
            self.kb_warning.setText("")

    def _open_recent(self, row: int, _column: int) -> None:
        item = self.recent_table.item(row, 0)
        if item and self.on_open_project:
            self.on_open_project(int(item.data(Qt.ItemDataRole.UserRole)))


class ProjectsPage(QWidget):
    def __init__(self, db: Database, service: AppService,
                 notify: Callable[[], None] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.notify = notify
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(page_header(
            "Building projects",
            "Create and maintain building information. Plans can be analysed separately and "
            "applied only after confirmation."))
        header.addStretch(1)
        new_btn = primary_button("New project")
        new_btn.clicked.connect(self.new_project)
        header.addWidget(new_btn, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(header)

        toolbar = QHBoxLayout()
        edit = QPushButton("Edit selected")
        edit.clicked.connect(self.edit_selected)
        delete = danger_button("Delete selected")
        delete.clicked.connect(self.delete_selected)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        toolbar.addWidget(edit)
        toolbar.addWidget(delete)
        toolbar.addWidget(refresh)
        toolbar.addStretch(1)
        self.count_label = QLabel("")
        self.count_label.setObjectName("Muted")
        toolbar.addWidget(self.count_label)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 7)
        setup_table(self.table, ["Project", "Type", "Plot (sq.m)", "Road (m)", "Status", "Updated", "ID"],
                    stretch_column=0)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit_selected())
        root.addWidget(self.table, 1)

    def refresh(self) -> None:
        projects = self.db.list_projects()
        self.table.setRowCount(0)
        for project in projects:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, table_item(project["name"], project["id"]))
            self.table.setItem(row, 1, table_item(project["building_type"]))
            self.table.setItem(row, 2, table_item(project["plot_area"]))
            self.table.setItem(row, 3, table_item(project["road_width"]))
            self.table.setItem(row, 4, table_item(str(project["status"]).replace("_", " ").title()))
            self.table.setItem(row, 5, table_item(str(project["updated_at"])[:16].replace("T", " ")))
            self.table.setItem(row, 6, table_item(project["id"]))
        self.count_label.setText(f"{len(projects)} project(s)")

    def current_project_id(self) -> int | None:
        return selected_id(self.table)

    def new_project(self) -> None:
        dialog = ProjectDialog(self.db, None, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            if self.notify:
                self.notify()

    def edit_selected(self) -> None:
        project_id = self.current_project_id()
        if project_id is None:
            QMessageBox.information(self, "Select a project", "Select a project to edit.")
            return
        project = self.db.get_project(project_id)
        if not project:
            QMessageBox.warning(self, "Not found", "The project no longer exists.")
            self.refresh()
            return
        dialog = ProjectDialog(self.db, project, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            if self.notify:
                self.notify()

    def delete_selected(self) -> None:
        project_id = self.current_project_id()
        if project_id is None:
            QMessageBox.information(self, "Select a project", "Select a project to delete.")
            return
        project = self.db.get_project(project_id)
        if not project:
            return
        answer = QMessageBox.question(
            self, "Delete project",
            f"Delete '{project['name']}' and all of its compliance runs? This cannot be undone.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.db.delete_project(project_id)
            self.refresh()
            if self.notify:
                self.notify()

    def select_project(self, project_id: int) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == project_id:
                self.table.selectRow(row)
                return


class PlanPage(QWidget):
    def __init__(self, db: Database, service: AppService,
                 notify: Callable[[], None] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.notify = notify
        self.extraction = None
        self._thread: Worker | None = None
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        root.addWidget(page_header(
            "Plan analysis",
            "Review measurements read from a drawing. Nothing is written to a project until you confirm it."))

        controls = Card("Plan source")
        fields = QHBoxLayout()
        fields.setSpacing(16)
        project_field = QVBoxLayout()
        project_field.setSpacing(6)
        project_label = QLabel("Target project (optional)")
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(260)
        project_label.setBuddy(self.project_combo)
        self.project_combo.currentIndexChanged.connect(self._update_apply_state)
        project_field.addWidget(project_label)
        project_field.addWidget(self.project_combo)
        fields.addLayout(project_field, 2)

        file_field = QVBoxLayout()
        file_field.setSpacing(6)
        file_label = QLabel("Plan file")
        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("Choose a PDF, image, DXF or DWG file")
        self.file_edit.setClearButtonEnabled(True)
        self.file_edit.textChanged.connect(self.file_edit.setToolTip)
        file_label.setBuddy(self.file_edit)
        file_row = QHBoxLayout()
        file_row.setSpacing(8)
        file_row.addWidget(self.file_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        file_row.addWidget(browse)
        file_field.addWidget(file_label)
        file_field.addLayout(file_row)
        fields.addLayout(file_field, 5)
        controls.layout().addLayout(fields)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.sample_btn = QPushButton("Choose a test plan")
        self.sample_btn.setToolTip("Open the included test-plans folder and choose a labelled sample drawing.")
        self.sample_btn.clicked.connect(self._choose_sample)
        actions.addWidget(self.sample_btn)
        actions.addStretch(1)
        self.analyze_btn = primary_button("Analyze plan")
        self.analyze_btn.setMinimumWidth(150)
        self.analyze_btn.clicked.connect(self._analyze)
        actions.addWidget(self.analyze_btn)
        controls.layout().addLayout(actions)

        self.status = QLabel(
            "PDF text and DXF labels are supported. Image OCR needs Tesseract. Convert DWG to DXF first.")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        controls.add(self.status)
        root.addWidget(controls)

        self.analysis_summary = QLabel(
            "Ready to analyze a drawing\nChoose a labelled test plan to see the values NiyamAI can read.")
        self.analysis_summary.setObjectName("AnalysisState")
        self.analysis_summary.setProperty("state", "idle")
        self.analysis_summary.setWordWrap(True)
        self.analysis_summary.setMinimumHeight(66)
        root.addWidget(self.analysis_summary)
        self.analysis_progress = QProgressBar()
        self.analysis_progress.setRange(0, 0)
        self.analysis_progress.setTextVisible(False)
        self.analysis_progress.setAccessibleName("Plan analysis in progress")
        self.analysis_progress.hide()
        root.addWidget(self.analysis_progress)

        self.table = QTableWidget(0, 7)
        setup_table(self.table, ["Use", "Field", "Value", "Unit", "Confidence", "Source", "Review note"],
                    stretch_column=6,
                    column_widths={0: 48, 1: 155, 2: 105, 3: 78, 4: 100, 5: 190})
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.EditKeyPressed)
        root.addWidget(self.table, 1)

        self.warnings = QPlainTextEdit()
        self.warnings.setReadOnly(True)
        self.warnings.setMinimumHeight(54)
        self.warnings.setMaximumHeight(72)
        self.warnings.setPlaceholderText("Warnings and limitations for the selected drawing will appear here.")
        root.addWidget(self.warnings)

        buttons = QHBoxLayout()
        self.apply_btn = primary_button("Apply checked values to project")
        self.apply_btn.setEnabled(False)
        self.apply_btn.setToolTip("Only checked values are applied, and only after you choose a target project.")
        self.apply_btn.clicked.connect(self._apply)
        buttons.addWidget(self.apply_btn)
        hint = QLabel("Every suggested value needs human review.")
        hint.setObjectName("Muted")
        buttons.addWidget(hint)
        buttons.addStretch(1)
        self.extract_count = QLabel("")
        self.extract_count.setObjectName("Muted")
        buttons.addWidget(self.extract_count)
        root.addLayout(buttons)

    def _choose_sample(self) -> None:
        samples = Path(__file__).resolve().parents[2] / "test-plans"
        if not samples.is_dir():
            QMessageBox.information(
                self, "Test plans are not installed",
                "The test-plans folder is missing. In the repository, open the test-plans folder "
                "and use one of the included PDF or DXF examples.",
            )
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose an included test plan", str(samples),
            "Plan files (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp *.dxf *.dwg);;"
            "All files (*.*)",
        )
        if path:
            self.file_edit.setText(path)

    def set_plan_file(self, path: str | Path) -> None:
        self.file_edit.setText(str(path))

    def refresh(self) -> None:
        current = self.project_combo.currentData()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for project in self.db.list_projects():
            self.project_combo.addItem(f"{project['name']} (#{project['id']})", project["id"])
        if current is not None:
            index = self.project_combo.findData(current)
            if index >= 0:
                self.project_combo.setCurrentIndex(index)
        self.project_combo.blockSignals(False)
        self._update_apply_state()
        caps = extraction_capabilities()
        ocr = "available" if caps["ocr"] else "not installed; install Tesseract for image OCR"
        self.status.setText(
            f"PDF text: supported · OCR: {ocr} · DXF: labels and recognized layers · "
            "DWG: convert to DXF first"
        )

    def _update_apply_state(self, *_args) -> None:
        has_values = bool(self.extraction and self.extraction.candidates)
        self.apply_btn.setEnabled(has_values and self.project_combo.currentData() is not None)
        if has_values and self.project_combo.currentData() is None:
            self.extract_count.setText("Choose a target project before applying values.")
        elif not has_values:
            self.extract_count.setText("")

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select building plan", "",
            "Building plans (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp *.dxf *.dwg);;"
            "All files (*.*)")
        if path:
            self.file_edit.setText(path)

    def _analyze(self) -> None:
        path = self.file_edit.text().strip()
        if not path or not Path(path).exists():
            QMessageBox.warning(self, "Plan file required", "Choose an existing plan file, or select one of the included test plans.")
            self.file_edit.setFocus()
            return
        self.analyze_btn.setEnabled(False)
        self.status.setText("Reading drawing text and supported geometry…")
        self.analysis_progress.show()
        self.analysis_summary.setText("Analyzing plan\nThis may take a few seconds for larger drawings.")
        self.analysis_summary.setProperty("state", "busy")
        self.analysis_summary.style().unpolish(self.analysis_summary)
        self.analysis_summary.style().polish(self.analysis_summary)
        self._thread = Worker(self.service.analyze_plan, path)
        self._thread.ok.connect(self._show_extraction)
        self._thread.failed.connect(self._failed)
        self._thread.start()

    def _failed(self, message: str) -> None:
        self.analyze_btn.setEnabled(True)
        self.analysis_progress.hide()
        self.status.setText("Choose a readable PDF, image or DXF file, then try again.")
        self.analysis_summary.setText(f"Plan analysis failed\n{message}")
        self.analysis_summary.setProperty("state", "error")
        self.analysis_summary.style().unpolish(self.analysis_summary)
        self.analysis_summary.style().polish(self.analysis_summary)
        QMessageBox.critical(self, "Plan analysis failed", message)

    def _show_extraction(self, extraction) -> None:
        self.analyze_btn.setEnabled(True)
        self.analysis_progress.hide()
        self.extraction = extraction
        self.table.setRowCount(0)
        for candidate in extraction.candidates:
            row = self.table.rowCount()
            self.table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            check.setCheckState(Qt.CheckState.Checked)
            check.setData(Qt.ItemDataRole.UserRole, candidate["field"])
            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, table_item(FIELD_PRETTY.get(candidate["field"], candidate["field"])))
            self.table.setItem(row, 2, table_item(candidate["value"]))
            self.table.setItem(row, 3, table_item(candidate.get("unit", "")))
            self.table.setItem(row, 4, table_item(f"{float(candidate.get('confidence', 0)):.0%}"))
            self.table.setItem(row, 5, table_item(candidate.get("source", "")))
            self.table.setItem(row, 6, table_item(candidate.get("note", "")))
        review_lines = [f"• {warning}" for warning in extraction.warnings]
        if extraction.dimensions:
            review_lines.append("• Dimension callouts for manual review (not mapped to fields):")
            review_lines.extend(
                f"  {item.get('raw', item.get('value_m', ''))} — {item.get('source', 'drawing')}"
                for item in extraction.dimensions[:40]
            )
            if len(extraction.dimensions) > 40:
                review_lines.append(f"  … and {len(extraction.dimensions) - 40} more")
        self.warnings.setPlainText("\n".join(review_lines))
        if extraction.candidates:
            count = len(extraction.candidates)
            self.analysis_summary.setText(
                f"{count} candidate value(s) found\nReview each value against the original plan before applying it."
            )
            self.analysis_summary.setProperty("state", "success")
            self.extract_count.setText(f"{count} candidate value(s) · method: {extraction.method}")
        else:
            self.analysis_summary.setText(
                "The file opened, but no supported values were found\n"
                "Try a labelled test plan, or check the drawing’s notes and DXF layer names."
            )
            self.analysis_summary.setProperty("state", "warning")
            self.extract_count.setText("0 candidate values · nothing can be applied")
        self.analysis_summary.style().unpolish(self.analysis_summary)
        self.analysis_summary.style().polish(self.analysis_summary)
        self.status.setText(
            f"Format: {extraction.method} · {len(extraction.candidates)} candidate field(s) · "
            f"{len(extraction.dimensions)} dimension callout(s)"
        )
        self._update_apply_state()

    def _apply(self) -> None:
        project_id = self.project_combo.currentData()
        if project_id is None:
            QMessageBox.warning(self, "Select a project", "Select a target project before applying values.")
            return
        candidates = []
        for row in range(self.table.rowCount()):
            check = self.table.item(row, 0)
            if check is None or check.checkState() != Qt.CheckState.Checked:
                continue
            field = check.data(Qt.ItemDataRole.UserRole)
            value_item = self.table.item(row, 2)
            try:
                value = float(value_item.text().strip()) if value_item else None
            except ValueError:
                QMessageBox.warning(self, "Invalid value",
                                    f"Row {row + 1} has a non-numeric value.")
                return
            candidates.append({"field": field, "value": value})
        if not candidates:
            QMessageBox.information(self, "Nothing selected", "Select at least one extracted value.")
            return
        try:
            applied = self.service.apply_plan_candidates(int(project_id), candidates)
        except Exception as exc:
            QMessageBox.critical(self, "Could not apply values", str(exc))
            return
        QMessageBox.information(
            self, "Values applied",
            f"Updated {len(applied)} field(s) on the project: {', '.join(sorted(applied))}.\n\n"
            "The project now uses the confirmed values. Run the compliance check again.")
        if self.notify:
            self.notify()
class CompliancePage(QWidget):
    def __init__(self, db: Database, service: AppService,
                 notify: Callable[[], None] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.notify = notify
        self.report = None
        self._thread: Worker | None = None
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(12)
        root.addWidget(page_header(
            "Compliance check",
            "Run the deterministic rule engine. Every verdict is tied to a source document, "
            "clause and page; missing evidence blocks a compliant result."))

        controls = Card()
        row = QHBoxLayout()
        row.addWidget(QLabel("Project"))
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(320)
        self.project_combo.currentIndexChanged.connect(self._project_changed)
        row.addWidget(self.project_combo)
        self.run_btn = primary_button("Run compliance check")
        self.run_btn.clicked.connect(self._run)
        row.addWidget(self.run_btn)
        row.addStretch(1)
        self.pdf_btn = QPushButton("Generate PDF report")
        self.pdf_btn.clicked.connect(self._pdf)
        row.addWidget(self.pdf_btn)
        controls.layout().addLayout(row)
        root.addWidget(controls)

        self.banner = QLabel("No compliance check has been run for this project.")
        self.banner.setObjectName("Banner")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(
            f"background:{STATUS_BG['UNABLE_TO_DETERMINE']}; color:{STATUS_COLORS['UNABLE_TO_DETERMINE']}; "
            f"border:1px solid {STATUS_COLORS['UNABLE_TO_DETERMINE']}; border-radius:8px;"
            "padding:12px 14px; font-size:11pt; font-weight:700;")
        root.addWidget(self.banner)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setObjectName("Muted")
        root.addWidget(self.summary)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, 5)
        setup_table(self.table, ["Parameter", "Proposed", "Required / permissible", "Status", "Source"],
                    stretch_column=4, column_widths={0: 270, 1: 110, 2: 195, 3: 135})
        self.table.itemSelectionChanged.connect(self._show_selected_details)
        self.results_empty = QLabel("Choose a project, then run a compliance check to see the results here.")
        self.results_empty.setObjectName("EmptyState")
        self.results_empty.setWordWrap(True)
        self.results_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.results_content = QStackedWidget()
        self.results_content.addWidget(self.table)
        self.results_content.addWidget(self.results_empty)
        self.results_content.setCurrentWidget(self.results_empty)
        splitter.addWidget(self.results_content)
        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(True)
        self.details.setHtml(
            f"<p style='color:{MUTED}'>Select a result to see the explanation, evidence and "
            "corrective action.</p>")
        splitter.addWidget(self.details)
        splitter.setSizes([420, 240])
        root.addWidget(splitter, 1)

    # ------------------------------------------------------------------ refresh
    def refresh(self) -> None:
        current = self.project_combo.currentData()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for project in self.db.list_projects():
            self.project_combo.addItem(f"{project['name']} (#{project['id']})", project["id"])
        if current is not None:
            index = self.project_combo.findData(current)
            if index >= 0:
                self.project_combo.setCurrentIndex(index)
        self.project_combo.blockSignals(False)
        self._project_changed()

    def set_project(self, project_id: int) -> None:
        self.refresh()
        index = self.project_combo.findData(project_id)
        if index >= 0:
            self.project_combo.setCurrentIndex(index)

    def _project_changed(self) -> None:
        project_id = self.project_combo.currentData()
        if project_id is None:
            self.report = None
            self.run_btn.setEnabled(False)
            self.pdf_btn.setEnabled(False)
            self.banner.setText("Create a building project to start a compliance review.")
            self.banner.setStyleSheet(
                f"background:{STATUS_BG['UNABLE_TO_DETERMINE']}; "
                f"color:{STATUS_COLORS['UNABLE_TO_DETERMINE']}; "
                f"border:1px solid {STATUS_COLORS['UNABLE_TO_DETERMINE']}; "
                "border-radius:8px; padding:14px 16px; font-size:12pt; font-weight:700;")
            self.summary.setText("")
            self.table.setRowCount(0)
            self.results_content.setCurrentWidget(self.results_empty)
            self.details.setHtml(
                f"<p style='color:{MUTED}'>Create a project, then run a compliance check to review the evidence.</p>")
            return
        self.run_btn.setEnabled(True)
        report = self.service.latest_report(int(project_id))
        if report:
            self._show_report(report)
        else:
            self.report = None
            self.pdf_btn.setEnabled(False)
            self.banner.setText("No compliance check has been run for this project yet.")
            self.banner.setStyleSheet(
                f"background:{STATUS_BG['UNABLE_TO_DETERMINE']}; "
                f"color:{STATUS_COLORS['UNABLE_TO_DETERMINE']}; "
                f"border:1px solid {STATUS_COLORS['UNABLE_TO_DETERMINE']}; border-radius:8px;"
                "padding:14px 16px; font-size:12pt; font-weight:700;")
            self.summary.setText("")
            self.table.setRowCount(0)
            self.results_content.setCurrentWidget(self.results_empty)
            self.details.setHtml(f"<p style='color:{MUTED}'>Run a compliance check to see results.</p>")

    # ---------------------------------------------------------------------- run
    def _run(self) -> None:
        project_id = self.project_combo.currentData()
        if project_id is None:
            QMessageBox.warning(self, "No project", "Create a project first.")
            return
        self.run_btn.setEnabled(False)
        self.run_btn.setText("Running...")
        self._thread = Worker(self.service.check_project, int(project_id))
        self._thread.ok.connect(self._run_finished)
        self._thread.failed.connect(self._run_failed)
        self._thread.start()

    def _run_failed(self, message: str) -> None:
        self.run_btn.setEnabled(True)
        self.run_btn.setText("Run compliance check")
        QMessageBox.critical(self, "Compliance check failed", message)

    def _run_finished(self, report) -> None:
        self.run_btn.setEnabled(True)
        self.run_btn.setText("Run compliance check")
        self._show_report(report)
        if self.notify:
            self.notify()

    def _show_report(self, report) -> None:
        self.report = report
        self.pdf_btn.setEnabled(True)
        status = report.overall_status
        color = STATUS_COLORS.get(status, STATUS_COLORS["UNABLE_TO_DETERMINE"])
        bg = STATUS_BG.get(status, STATUS_BG["UNABLE_TO_DETERMINE"])
        label = STATUS_LABELS.get(status, status)
        demo = " | DEMONSTRATION DATA - not for statutory use" if report.demo_data_used else ""
        self.banner.setText(f"Overall status: {label}{demo}")
        self.banner.setStyleSheet(
            f"background:{bg}; color:{color}; border:1px solid {color}; border-radius:8px;"
            "padding:14px 16px; font-size:12pt; font-weight:700;")
        self.summary.setText(report.summary)

        self.table.setRowCount(0)
        for index, result in enumerate(report.results):
            row = self.table.rowCount()
            self.table.insertRow(row)
            title_item = table_item(result.title, index)
            self.table.setItem(row, 0, title_item)
            self.table.setItem(row, 1, table_item(result.proposed_display))
            self.table.setItem(row, 2, table_item(result.required_display))
            status_item = QTableWidgetItem(STATUS_LABELS.get(result.status, result.status))
            status_item.setForeground(QColor(STATUS_COLORS.get(
                result.status, STATUS_COLORS["UNABLE_TO_DETERMINE"])))
            font = status_item.font()
            font.setBold(True)
            status_item.setFont(font)
            self.table.setItem(row, 3, status_item)
            source = result.document_title or "No source"
            if result.clause:
                source += f", Cl. {result.clause}"
            self.table.setItem(row, 4, table_item(source))
        if report.results:
            self.results_content.setCurrentWidget(self.table)
            self.table.selectRow(0)
        else:
            self.results_content.setCurrentWidget(self.results_empty)

    def _show_selected_details(self) -> None:
        if not self.report:
            return
        row = self.table.currentRow()
        if row < 0:
            return
        item = self.table.item(row, 0)
        if item is None:
            return
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None or not (0 <= int(index) < len(self.report.results)):
            return
        result = self.report.results[int(index)]
        color = STATUS_COLORS.get(result.status, STATUS_COLORS["UNABLE_TO_DETERMINE"])
        parts = [
            f"<h2 style='color:{NAVY};margin-bottom:2px'>{html.escape(result.title)}</h2>",
            f"<p style='color:{color};font-weight:700;margin-top:0'>"
            f"{html.escape(STATUS_LABELS.get(result.status, result.status))}</p>",
            "<table cellspacing='0' cellpadding='4' width='100%'>",
            f"<tr><td width='28%'><b>Proposed</b></td><td>{html.escape(result.proposed_display)}</td></tr>",
            f"<tr><td><b>Required / permissible</b></td><td>{html.escape(result.required_display)}</td></tr>",
            f"<tr><td><b>Rule</b></td><td>{html.escape(result.rule_id)} "
            f"({html.escape(result.comparison)})</td></tr>",
            "</table>",
            f"<h3>Explanation</h3><p>{html.escape(result.explanation)}</p>",
        ]
        if result.corrective:
            parts.append(f"<h3>Possible corrective action</h3><p>{html.escape(result.corrective)}</p>")
        if result.missing:
            parts.append("<h3>Missing information</h3><p>" + html.escape(", ".join(result.missing)) + "</p>")
        parts.append("<h3>Evidence</h3>")
        if result.document_title:
            citation = result.document_title
            if result.clause:
                citation += f", Clause {result.clause}"
            if result.page:
                citation += f", p. {result.page}"
            parts.append(f"<p><b>Source:</b> {html.escape(citation)}</p>")
        if result.quote:
            parts.append(
                f"<p style='background:#F1F5F9;border-left:3px solid {BLUE};padding:8px'>"
                f"<i>{html.escape(result.quote)}</i></p>")
        chunks = [e for e in result.evidence if e.get("kind") == "chunk"][:2]
        for evidence in chunks:
            meta = evidence.get("document_title", "")
            if evidence.get("clause"):
                meta += f", Clause {evidence['clause']}"
            if evidence.get("page"):
                meta += f", p. {evidence['page']}"
            parts.append(
                f"<p><b>Retrieved context:</b> {html.escape(meta)}<br/>"
                f"<span style='color:{MUTED}'>{html.escape((evidence.get('text') or '')[:700])}</span></p>")
        self.details.setHtml("".join(parts))

    def _pdf(self) -> None:
        if not self.report:
            QMessageBox.information(self, "Run a check first",
                                    "Run a compliance check before generating the report.")
            return
        default = config.reports_dir() / f"compliance_project_{self.report.project.get('id', 'x')}.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Save compliance report", str(default),
                                              "PDF files (*.pdf)")
        if not path:
            return
        self.pdf_btn.setEnabled(False)
        self._thread = Worker(self.service.generate_report, self.report, path)
        self._thread.ok.connect(self._pdf_done)
        self._thread.failed.connect(self._pdf_failed)
        self._thread.start()

    def _pdf_done(self, path) -> None:
        self.pdf_btn.setEnabled(True)
        answer = QMessageBox.information(
            self, "Report generated",
            f"Compliance report saved to:\n{path}",
            QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Ok,
        )
        if answer == QMessageBox.StandardButton.Open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _pdf_failed(self, message: str) -> None:
        self.pdf_btn.setEnabled(True)
        QMessageBox.critical(self, "Report generation failed", message)


class KnowledgePage(QWidget):
    def __init__(self, db: Database, service: AppService,
                 notify: Callable[[], None] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.notify = notify
        self._thread: Worker | None = None
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(page_header(
            "Regulatory knowledge base",
            "Ingest official documents, inspect extracted parameters and verify them against "
            "the source. Supersession is explicit; newer uploads never override silently."))
        header.addStretch(1)
        upload = primary_button("Upload document")
        upload.clicked.connect(self.upload_document)
        header.addWidget(upload, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(header)

        toolbar = QHBoxLayout()
        add_param = QPushButton("Add / verify parameter")
        add_param.clicked.connect(self.add_parameter)
        seed = QPushButton("Seed demonstration data")
        seed.clicked.connect(self.seed_demo)
        official = QPushButton("Index official UDCPR source")
        official.setToolTip(
            "Index the bundled Maharashtra UDCPR consolidation for search. "
            "It does not verify or add regulatory values."
        )
        official.clicked.connect(self.seed_official)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        toolbar.addWidget(add_param)
        toolbar.addWidget(seed)
        toolbar.addWidget(official)
        toolbar.addWidget(refresh)
        toolbar.addStretch(1)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        toolbar.addWidget(self.status, 1)
        root.addLayout(toolbar)

        docs_card = Card("Documents")
        doc_buttons = QHBoxLayout()
        verify_doc = QPushButton("Mark document verified")
        verify_doc.clicked.connect(lambda: self._set_doc_status("verified"))
        supersede_doc = QPushButton("Mark superseded")
        supersede_doc.clicked.connect(lambda: self._set_doc_status("superseded"))
        delete_doc = danger_button("Delete document")
        delete_doc.clicked.connect(self._delete_document)
        doc_buttons.addWidget(verify_doc)
        doc_buttons.addWidget(supersede_doc)
        doc_buttons.addWidget(delete_doc)
        doc_buttons.addStretch(1)
        docs_card.layout().addLayout(doc_buttons)
        self.doc_table = QTableWidget(0, 7)
        setup_table(self.doc_table, ["Title", "Type", "Status", "Authority", "Version", "Pages", "ID"],
                    stretch_column=0)
        docs_card.add(self.doc_table)
        root.addWidget(docs_card, 2)

        params_card = Card("Extracted regulatory parameters")
        param_bar = QHBoxLayout()
        param_bar.addWidget(QLabel("Filter"))
        self.filter_combo = QComboBox()
        self.filter_combo.addItem("All parameters", None)
        for key, meta in PARAMETER_DEFINITIONS.items():
            self.filter_combo.addItem(f"{meta['label']} [{key}]", key)
        self.filter_combo.currentIndexChanged.connect(self.refresh_parameters)
        param_bar.addWidget(self.filter_combo, 1)
        verify = QPushButton("Verify selected")
        verify.clicked.connect(lambda: self._set_param_verified(True))
        unverify = QPushButton("Unverify")
        unverify.clicked.connect(lambda: self._set_param_verified(False))
        delete = danger_button("Delete parameter")
        delete.clicked.connect(self._delete_parameter)
        param_bar.addWidget(verify)
        param_bar.addWidget(unverify)
        param_bar.addWidget(delete)
        params_card.layout().addLayout(param_bar)
        self.param_table = QTableWidget(0, 8)
        setup_table(self.param_table,
                    ["Parameter", "Value", "Unit", "Clause", "Page", "Document", "Verified", "ID"],
                    stretch_column=5)
        params_card.add(self.param_table)
        root.addWidget(params_card, 3)

    # ------------------------------------------------------------------ refresh
    def refresh(self) -> None:
        docs = self.db.list_documents()
        self.doc_table.setRowCount(0)
        for doc in docs:
            row = self.doc_table.rowCount()
            self.doc_table.insertRow(row)
            self.doc_table.setItem(row, 0, table_item(doc["title"], doc["id"]))
            self.doc_table.setItem(row, 1, table_item(doc["doc_type"]))
            self.doc_table.setItem(row, 2, table_item(doc["status"]))
            self.doc_table.setItem(row, 3, table_item(doc.get("authority") or ""))
            self.doc_table.setItem(row, 4, table_item(doc.get("version_label") or ""))
            self.doc_table.setItem(row, 5, table_item(doc.get("page_count") or 0))
            self.doc_table.setItem(row, 6, table_item(doc["id"]))
        self.refresh_parameters()
        self.status.setText(
            f"{len(docs)} document(s), {self.db.count_chunks()} indexed passages, "
            f"{self.db.count_parameters()} extracted parameters.")

    def refresh_parameters(self) -> None:
        key = self.filter_combo.currentData()
        params = self.db.list_parameters(key, active_only=False)
        self.param_table.setRowCount(0)
        for param in params:
            row = self.param_table.rowCount()
            self.param_table.insertRow(row)
            label = param.get("label") or PARAMETER_DEFINITIONS.get(param["parameter_key"], {}).get(
                "label", param["parameter_key"])
            self.param_table.setItem(row, 0, table_item(label, param["id"]))
            self.param_table.setItem(row, 1, table_item(param.get("value_num")))
            self.param_table.setItem(row, 2, table_item(param.get("unit") or ""))
            self.param_table.setItem(row, 3, table_item(param.get("clause") or ""))
            self.param_table.setItem(row, 4, table_item(param.get("page") or ""))
            self.param_table.setItem(row, 5, table_item(param.get("document_title") or ""))
            verified = bool(param.get("verified")) or param.get("document_status") == "verified"
            self.param_table.setItem(row, 6, table_item("Yes" if verified else "No"))
            self.param_table.setItem(row, 7, table_item(param["id"]))

    # ------------------------------------------------------------------- upload
    def upload_document(self) -> None:
        dialog = DocumentDialog(self.db, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        payload = dialog.payload()
        self.status.setText("Ingesting document and building the retrieval index...")
        self._thread = Worker(self.service.ingest_document, payload)
        self._thread.ok.connect(self._ingest_done)
        self._thread.failed.connect(self._ingest_failed)
        self._thread.start()

    def _ingest_done(self, result) -> None:
        self.refresh()
        if self.notify:
            self.notify()
        warnings = "\n".join(f"- {w}" for w in result.warnings)
        QMessageBox.information(
            self, "Document ingested",
            f"{result.title}\n{result.pages} pages, {result.chunks} passages, "
            f"{result.parameters} extracted parameters."
            + (f"\n\nWarnings:\n{warnings}" if warnings else ""))
        self.status.setText("Document ingested. Verify extracted parameters before use.")

    def _ingest_failed(self, message: str) -> None:
        self.status.setText("Ingestion failed.")
        QMessageBox.critical(self, "Ingestion failed", message)

    def seed_demo(self) -> None:
        self.status.setText("Seeding demonstration knowledge base...")
        self._thread = Worker(seed_demo, self.db)
        self._thread.ok.connect(self._seed_done)
        self._thread.failed.connect(self._ingest_failed)
        self._thread.start()

    def seed_official(self) -> None:
        self.status.setText("Indexing the official UDCPR source for search...")
        self._thread = Worker(seed_official_udcpr, self.db)
        self._thread.ok.connect(self._official_done)
        self._thread.failed.connect(self._ingest_failed)
        self._thread.start()

    def _official_done(self, result) -> None:
        self.refresh()
        if self.notify:
            self.notify()
        warnings = "\n".join(f"- {w}" for w in result.get("warnings", []))
        QMessageBox.information(
            self, "Official source indexed",
            f"{result['title']}\n{result['status']} · {result.get('pages', 0)} pages · "
            f"{result.get('chunks', 0)} searchable passages\n\n"
            "No numeric parameters were extracted or verified. Check that this version "
            "applies to the project authority and that no later notification changes it."
            + (f"\n\nWarnings:\n{warnings}" if warnings else ""),
        )
        self.status.setText("Official source indexed for search only; no regulatory values were verified.")

    def _seed_done(self, results) -> None:
        self.refresh()
        if self.notify:
            self.notify()
        summary = "\n".join(f"- {item['title']}: {item['status']}" for item in results)
        QMessageBox.information(self, "Demonstration data", summary)

    # ------------------------------------------------------------------ actions
    def _selected_doc(self) -> int | None:
        return selected_id(self.doc_table)

    def _set_doc_status(self, status: str) -> None:
        doc_id = self._selected_doc()
        if doc_id is None:
            QMessageBox.information(self, "Select a document", "Select a document first.")
            return
        if status == "verified":
            answer = QMessageBox.question(
                self, "Confirm verification",
                "Only mark this document verified after checking its text, clauses, pages and "
                "parameter values against the official source. Continue?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.db.update_document(doc_id, status=status)
        self.db.audit("document_status", "document", doc_id, status)
        self.refresh()
        if self.notify:
            self.notify()

    def _delete_document(self) -> None:
        doc_id = self._selected_doc()
        if doc_id is None:
            QMessageBox.information(self, "Select a document", "Select a document first.")
            return
        doc = self.db.get_document(doc_id)
        if not doc:
            return
        answer = QMessageBox.question(
            self, "Delete document",
            f"Delete '{doc['title']}' and all of its indexed passages and parameters?")
        if answer == QMessageBox.StandardButton.Yes:
            self.db.delete_document(doc_id)
            self.db.audit("document_deleted", "document", doc_id, doc["title"])
            self.refresh()
            if self.notify:
                self.notify()

    def add_parameter(self) -> None:
        if not self.db.list_documents(include_superseded=False):
            QMessageBox.information(
                self, "No documents",
                "Upload a source document (or seed the demonstration data) first.")
            return
        dialog = ParameterDialog(self.db, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        payload = dialog.payload()
        try:
            ParameterResolver(self.db).add_manual_parameter(**payload)
        except Exception as exc:
            QMessageBox.critical(self, "Could not save parameter", str(exc))
            return
        self.refresh()
        if self.notify:
            self.notify()
        QMessageBox.information(self, "Parameter saved",
                                "The parameter is now available to the rule engine.")

    def _set_param_verified(self, verified: bool) -> None:
        param_id = selected_id(self.param_table)
        if param_id is None:
            QMessageBox.information(self, "Select a parameter", "Select a parameter first.")
            return
        if verified:
            answer = QMessageBox.question(
                self, "Confirm verification",
                "Confirm that the value, clause, page and quote match the official source?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.db.set_parameter_verified(param_id, verified)
        self.db.audit("parameter_verified", "parameter", param_id, str(verified))
        self.refresh_parameters()

    def _delete_parameter(self) -> None:
        param_id = selected_id(self.param_table)
        if param_id is None:
            QMessageBox.information(self, "Select a parameter", "Select a parameter first.")
            return
        if QMessageBox.question(self, "Delete parameter", "Delete the selected parameter?") \
                == QMessageBox.StandardButton.Yes:
            self.db.delete_parameter(param_id)
            self.refresh_parameters()


class SettingsPage(QWidget):
    def __init__(self, db: Database, service: AppService,
                 notify: Callable[[], None] | None = None,
                 on_seed: Callable[[], None] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.notify = notify
        self.on_seed = on_seed
        self._thread: Worker | None = None
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(12)
        root.addWidget(page_header(
            "Settings",
            "The application works fully offline. An LLM is optional and is used only for "
            "language parsing and grounded explanations, never for numeric verdicts."))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        llm_card = Card("Language model (optional)")
        form = QFormLayout()
        self.provider = QComboBox()
        self.provider.addItems(["none", "ollama", "openai"])
        form.addRow("Provider", self.provider)
        self.model = QLineEdit()
        self.model.setPlaceholderText("qwen3.5:9b / llama3.1 / local model name")
        form.addRow("Model", self.model)
        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("https://api.openai.com/v1 or http://localhost:11434")
        form.addRow("Base URL", self.base_url)
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("API key (stored locally in SQLite)")
        form.addRow("API key", self.api_key)
        self.timeout = QLineEdit()
        form.addRow("Timeout (seconds)", self.timeout)
        self.explanation_mode = QComboBox()
        self.explanation_mode.addItems(["template", "ai"])
        self.explanation_mode.setToolTip(
            "template = deterministic explanations; ai = add grounded LLM explanations for "
            "violations and unresolved rules.")
        form.addRow("Explanation mode", self.explanation_mode)
        llm_card.layout().addLayout(form)
        test_row = QHBoxLayout()
        test = QPushButton("Test connection")
        test.clicked.connect(self._test_llm)
        test_row.addWidget(test)
        self.test_status = QLabel("")
        self.test_status.setObjectName("Muted")
        test_row.addWidget(self.test_status, 1)
        llm_card.layout().addLayout(test_row)
        layout.addWidget(llm_card)

        evidence_card = Card("Evidence policy")
        self.require_verified = QCheckBox(
            "Require verified documents for every compliance result (recommended for real use)")
        self.allow_demo = QCheckBox(
            "Allow demonstration/unverified data (results are clearly marked)")
        evidence_card.add(self.require_verified)
        evidence_card.add(self.allow_demo)
        note = QLabel(
            "With 'require verified' enabled, any rule whose evidence is only demo/indexed will "
            "return 'unable to determine' instead of using an unverified value.")
        note.setWordWrap(True)
        note.setObjectName("Muted")
        evidence_card.add(note)
        layout.addWidget(evidence_card)

        system_card = Card("System")
        self.paths_label = QLabel("")
        self.paths_label.setWordWrap(True)
        self.paths_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        system_card.add(self.paths_label)
        self.capabilities_label = QLabel("")
        self.capabilities_label.setWordWrap(True)
        system_card.add(self.capabilities_label)
        buttons = QHBoxLayout()
        seed = QPushButton("Seed demonstration knowledge base")
        seed.clicked.connect(lambda: self.on_seed and self.on_seed())
        buttons.addWidget(seed)
        buttons.addStretch(1)
        system_card.layout().addLayout(buttons)
        layout.addWidget(system_card)

        disclaimer_card = Card("Disclaimer")
        disclaimer = QLabel(
            "NiyamAI is a preliminary compliance assistance tool. It does not replace official "
            "building-plan approval or the judgment of a competent authority. Regulatory values "
            "must be verified against the official UDCPR and applicable notifications. The "
            "software never certifies compliance when mandatory information or verified evidence "
            "is missing."
        )
        disclaimer.setWordWrap(True)
        disclaimer.setObjectName("Muted")
        disclaimer_card.add(disclaimer)
        layout.addWidget(disclaimer_card)
        layout.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        save_row = QHBoxLayout()
        save_row.addStretch(1)
        save = primary_button("Save settings")
        save.clicked.connect(self.save)
        save_row.addWidget(save)
        root.addLayout(save_row)

    def refresh(self) -> None:
        settings = self.db.all_settings()
        index = self.provider.findText(settings.get("llm_provider", "none"))
        self.provider.setCurrentIndex(max(index, 0))
        self.model.setText(settings.get("llm_model", ""))
        self.base_url.setText(settings.get("llm_base_url", ""))
        self.api_key.setText(settings.get("llm_api_key", ""))
        self.timeout.setText(settings.get("llm_timeout", "45"))
        index = self.explanation_mode.findText(settings.get("explanation_mode", "template"))
        self.explanation_mode.setCurrentIndex(max(index, 0))
        self.require_verified.setChecked(settings.get("require_verified_docs", "false") == "true")
        self.allow_demo.setChecked(settings.get("allow_demo_data", "true") == "true")
        caps = extraction_capabilities()
        self.paths_label.setText(
            f"Data directory: {config.data_dir()}\n"
            f"Database: {config.db_path()}\n"
            f"Regulations: {config.regulations_dir()}\n"
            f"Reports: {config.reports_dir()}\n"
            f"Plans: {config.plans_dir()}"
        )
        self.capabilities_label.setText(
            f"PDF text extraction: available | OCR: {'available' if caps['ocr'] else 'not installed'} | "
            f"DXF: available | DWG: {caps['dwg']} | Version: {__version__}"
        )

    def save(self) -> None:
        self.db.set_setting("llm_provider", self.provider.currentText())
        self.db.set_setting("llm_model", self.model.text().strip())
        self.db.set_setting("llm_base_url", self.base_url.text().strip())
        self.db.set_setting("llm_api_key", self.api_key.text().strip())
        self.db.set_setting("llm_timeout", self.timeout.text().strip() or "45")
        self.db.set_setting("explanation_mode", self.explanation_mode.currentText())
        self.db.set_setting("require_verified_docs", "true" if self.require_verified.isChecked() else "false")
        self.db.set_setting("allow_demo_data", "true" if self.allow_demo.isChecked() else "false")
        QMessageBox.information(self, "Settings saved", "Settings were saved locally.")
        if self.notify:
            self.notify()

    def _test_llm(self) -> None:
        self.test_status.setText("Testing...")
        self._thread = Worker(self._run_test)
        self._thread.ok.connect(lambda text: self.test_status.setText(f"Connected: {text[:80]}"))
        self._thread.failed.connect(lambda message: self.test_status.setText(f"Failed: {message}"))
        self._thread.start()

    def _run_test(self) -> str:
        cfg = LLMClient.from_db(self.db)
        client = LLMClient(cfg)
        if not client.available:
            raise RuntimeError("No provider is configured. Select ollama or openai.")
        return client.chat([
            {"role": "system", "content": "Reply with the single word OK."},
            {"role": "user", "content": "Connection test."},
        ])
