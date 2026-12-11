"""Dialogs: project editor, free-text import, document ingestion, manual parameter."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..db import Database
from ..rag.llm import LLMClient
from ..rag.nl_extract import FIELD_LABELS, extract_building_info
from ..rag.parameters import PARAMETER_DEFINITIONS
from ..rules.engine import validate_project
from .theme import MUTED
from .widgets import Worker, primary_button, setup_table

BUILDING_TYPES = ["residential", "commercial", "industrial", "mixed-use"]

PROJECT_FIELDS = [
    ("plot_area", "Plot area (sq.m)"),
    ("plot_length", "Plot length (m)"),
    ("plot_width", "Plot width (m)"),
    ("road_width", "Abutting road width (m)"),
    ("floors", "Number of floors"),
    ("building_height", "Building height (m)"),
    ("builtup_area", "Total built-up area (sq.m)"),
    ("coverage_area", "Ground coverage area (sq.m)"),
    ("parking_provided", "Parking spaces provided"),
]


class ProjectDialog(QDialog):
    def __init__(self, db: Database, project: dict[str, Any] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.project = project or {}
        self.saved_project_id: int | None = None
        self.inputs: dict[str, QLineEdit] = {}
        self.setWindowTitle("Edit project" if project else "New building project")
        self.setMinimumSize(860, 650)
        self._build()
        if project:
            self._load(project)

    # ------------------------------------------------------------------ build
    def _line(self, key: str, placeholder: str = "") -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        self.inputs[key] = edit
        return edit

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(8)

        title = QLabel("Building project")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        subtitle = QLabel(
            "Enter the project information. Optional fields may be left blank; the compliance "
            "report will list them as missing instead of assuming values."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self._build_details_tab()
        self._build_floors_tab()

        buttons = QHBoxLayout()
        self.import_btn = QPushButton("Import from text description")
        self.import_btn.clicked.connect(self._import_text)
        buttons.addWidget(self.import_btn)
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = primary_button("Save project")
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        root.addLayout(buttons)

    def _build_details_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setObjectName("DialogFormScroll")
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setSpacing(12)

        basic = QGroupBox("Project and location")
        form = QFormLayout(basic)
        form.setSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Residential building - Kothrud")
        form.addRow("Project name *", self.name_edit)
        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText("Short description, scope or notes")
        self.description_edit.setFixedHeight(64)
        form.addRow("Description", self.description_edit)
        self.building_type = QComboBox()
        self.building_type.addItems(BUILDING_TYPES)
        form.addRow("Building type *", self.building_type)
        self.occupancy = QLineEdit()
        self.occupancy.setPlaceholderText("e.g. residential apartments, offices, warehouse")
        form.addRow("Occupancy / use", self.occupancy)
        self.location = QLineEdit()
        self.location.setPlaceholderText("City / district / address")
        form.addRow("Location", self.location)
        self.local_authority = QLineEdit()
        self.local_authority.setPlaceholderText("e.g. Pune Municipal Corporation")
        form.addRow("Local authority", self.local_authority)
        grid.addWidget(basic, 0, 0)

        plot = QGroupBox("Plot and building")
        form = QFormLayout(plot)
        form.setSpacing(8)
        for key, label in PROJECT_FIELDS:
            form.addRow(label, self._line(key))
        grid.addWidget(plot, 0, 1)

        setbacks = QGroupBox("Setbacks / open spaces")
        form = QFormLayout(setbacks)
        form.setSpacing(8)
        form.addRow("Front setback (m)", self._line("front_setback"))
        form.addRow("Left side setback (m)", self._line("side_setback_left"))
        form.addRow("Right side setback (m)", self._line("side_setback_right"))
        form.addRow("Rear setback (m)", self._line("rear_setback"))
        hint = QLabel("Leave a field blank if the value is not known. Blank values are reported, not assumed.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{MUTED}; font-size:11.5pt;")
        form.addRow(hint)
        grid.addWidget(setbacks, 1, 0)

        info = QGroupBox("Evidence policy")
        info_layout = QVBoxLayout(info)
        text = QLabel(
            "Compliance is calculated only from regulatory values that exist in the knowledge base "
            "with a document, clause, page and supporting quote. If a value is missing or "
            "conflicting, the application reports that it cannot determine compliance."
        )
        text.setWordWrap(True)
        text.setStyleSheet(f"color:{MUTED}; font-size:11.5pt;")
        info_layout.addWidget(text)
        grid.addWidget(info, 1, 1)
        grid.setRowStretch(2, 1)

        scroll.setWidget(content)
        self.tabs.addTab(scroll, "Project details")

    def _build_floors_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        hint = QLabel(
            "Optional floor-wise areas. If provided, their sum becomes the total built-up area "
            "used for FSI and parking calculations."
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        layout.addWidget(hint)
        self.floor_table = QTableWidget(0, 2)
        setup_table(self.floor_table, ["Floor label", "Area (sq.m)"], stretch_column=0, select_rows=False)
        self.floor_table.setEditTriggers(QTableWidget.EditTrigger.DoubleClicked
                                         | QTableWidget.EditTrigger.EditKeyPressed)
        layout.addWidget(self.floor_table, 1)
        buttons = QHBoxLayout()
        add = QPushButton("Add floor")
        add.clicked.connect(lambda: self.floor_table.insertRow(self.floor_table.rowCount()))
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self._remove_floor)
        buttons.addWidget(add)
        buttons.addWidget(remove)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.tabs.addTab(page, "Floor areas")

    def _remove_floor(self) -> None:
        row = self.floor_table.currentRow()
        if row >= 0:
            self.floor_table.removeRow(row)

    # ------------------------------------------------------------------- data
    def _load(self, project: dict[str, Any]) -> None:
        self.name_edit.setText(project.get("name") or "")
        self.description_edit.setPlainText(project.get("description") or "")
        index = self.building_type.findText(project.get("building_type") or "residential")
        self.building_type.setCurrentIndex(max(index, 0))
        self.occupancy.setText(project.get("occupancy") or "")
        self.location.setText(project.get("location") or "")
        self.local_authority.setText(project.get("local_authority") or "")
        for key in self.inputs:
            value = project.get(key)
            if value is not None:
                self.inputs[key].setText(str(value))
        floors = self.db.get_floor_areas(int(project["id"]))
        self.floor_table.setRowCount(0)
        for floor in floors:
            row = self.floor_table.rowCount()
            self.floor_table.insertRow(row)
            self.floor_table.setItem(row, 0, QTableWidgetItem(floor["floor_label"]))
            self.floor_table.setItem(row, 1, QTableWidgetItem(str(floor["area"])))

    def _number(self, key: str) -> float | None:
        raw = self.inputs[key].text().strip().replace(",", "")
        if not raw:
            return None
        return float(raw)

    def _integer(self, key: str) -> int | None:
        value = self._number(key)
        return int(value) if value is not None else None

    def _collect(self) -> dict[str, Any]:
        return {
            "name": self.name_edit.text().strip(),
            "description": self.description_edit.toPlainText().strip(),
            "building_type": self.building_type.currentText(),
            "occupancy": self.occupancy.text().strip(),
            "location": self.location.text().strip(),
            "local_authority": self.local_authority.text().strip(),
            "plot_area": self._number("plot_area"),
            "plot_length": self._number("plot_length"),
            "plot_width": self._number("plot_width"),
            "road_width": self._number("road_width"),
            "floors": self._integer("floors"),
            "building_height": self._number("building_height"),
            "builtup_area": self._number("builtup_area"),
            "coverage_area": self._number("coverage_area"),
            "parking_provided": self._integer("parking_provided"),
            "front_setback": self._number("front_setback"),
            "side_setback_left": self._number("side_setback_left"),
            "side_setback_right": self._number("side_setback_right"),
            "rear_setback": self._number("rear_setback"),
            "source": self.project.get("source") or "manual",
        }

    def _floor_rows(self) -> list[tuple[str, float]]:
        rows: list[tuple[str, float]] = []
        for index in range(self.floor_table.rowCount()):
            label_item = self.floor_table.item(index, 0)
            area_item = self.floor_table.item(index, 1)
            label = (label_item.text().strip() if label_item else "")
            raw = (area_item.text().strip() if area_item else "").replace(",", "")
            if not raw:
                continue
            try:
                area = float(raw)
            except ValueError:
                raise ValueError(f"Floor area '{raw}' is not numeric.")
            rows.append((label or f"Floor {index + 1}", area))
        return rows

    def _save(self) -> None:
        try:
            fields = self._collect()
            floors = self._floor_rows()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid value", str(exc))
            return
        errors = validate_project(fields, require_core=False)
        if errors:
            QMessageBox.warning(self, "Please check the project data", "\n".join(f"- {e}" for e in errors))
            return
        try:
            if self.project.get("id"):
                project_id = int(self.project["id"])
                self.db.update_project(project_id, **fields)
            else:
                project_id = self.db.create_project(**fields)
            if floors:
                self.db.set_floor_areas(project_id, floors)
            self.saved_project_id = project_id
            self.db.audit("project_saved", "project", project_id, fields["name"])
        except Exception as exc:
            QMessageBox.critical(self, "Could not save project", str(exc))
            return
        self.accept()

    # ------------------------------------------------------------ text import
    def _import_text(self) -> None:
        dialog = TextImportDialog(self.db, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._apply_fields(dialog.selected_fields())
            for note in dialog.notes:
                if note:
                    self.description_edit.appendPlainText(("" if not self.description_edit.toPlainText()
                                                           else "\n") + "Import note: " + note)

    def _apply_fields(self, fields: dict[str, Any]) -> None:
        for key, value in fields.items():
            if key == "building_type":
                index = self.building_type.findText(str(value))
                if index >= 0:
                    self.building_type.setCurrentIndex(index)
            elif key in self.inputs and value not in (None, ""):
                self.inputs[key].setText(str(value))
            elif key == "name" and value:
                self.name_edit.setText(str(value))


class TextImportDialog(QDialog):
    def __init__(self, db: Database, parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.llm = LLMClient.from_db(db)
        self._result: dict[str, Any] = {}
        self.notes: list[str] = []
        self._thread: Worker | None = None
        self.setWindowTitle("Import building information from text")
        self.setMinimumSize(720, 560)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(9)
        title = QLabel("Describe the building")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        hint = QLabel(
            "Example: “Residential building on a 500 sq.m plot facing a 15 m wide road, "
            "four floors, built-up area 800 sq.m, height 12 m, parking 6, front setback 2.5 m.”"
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        layout.addWidget(hint)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Type or paste the building description...")
        layout.addWidget(self.text, 1)

        row = QHBoxLayout()
        self.extract_btn = primary_button("Extract information")
        self.extract_btn.clicked.connect(self._extract)
        row.addWidget(self.extract_btn)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        row.addWidget(self.status, 1)
        layout.addLayout(row)

        self.table = QTableWidget(0, 4)
        setup_table(self.table, ["Use", "Field", "Value", "Confidence / note"], stretch_column=3,
                    select_rows=False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.DoubleClicked
                                   | QTableWidget.EditTrigger.EditKeyPressed)
        layout.addWidget(self.table, 1)

        self.notes_label = QLabel("")
        self.notes_label.setWordWrap(True)
        self.notes_label.setObjectName("Muted")
        layout.addWidget(self.notes_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.use_btn = primary_button("Use selected values")
        self.use_btn.setEnabled(False)
        self.use_btn.clicked.connect(self._accept)
        buttons.addWidget(self.use_btn)
        layout.addLayout(buttons)

    def _extract(self) -> None:
        text = self.text.toPlainText().strip()
        if len(text) < 10:
            QMessageBox.information(self, "Description needed", "Please enter a building description first.")
            return
        self.extract_btn.setEnabled(False)
        self.status.setText("Extracting...")
        self._thread = Worker(extract_building_info, text, self.llm)
        self._thread.ok.connect(self._show_result)
        self._thread.failed.connect(self._show_error)
        self._thread.start()

    def _show_error(self, message: str) -> None:
        self.extract_btn.setEnabled(True)
        self.status.setText("Extraction failed.")
        QMessageBox.critical(self, "Extraction failed", message)

    def _show_result(self, result: dict[str, Any]) -> None:
        self.extract_btn.setEnabled(True)
        self._result = result or {}
        fields = self._result.get("fields", {})
        confidence = self._result.get("confidence", {})
        self.notes = list(self._result.get("notes", []))
        self.table.setRowCount(0)
        for key, value in fields.items():
            row = self.table.rowCount()
            self.table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            check.setCheckState(Qt.CheckState.Checked)
            check.setData(Qt.ItemDataRole.UserRole, key)
            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, QTableWidgetItem(FIELD_LABELS.get(key, key)))
            self.table.setItem(row, 2, QTableWidgetItem(str(value)))
            note = f"{float(confidence.get(key, 0)):.0%} confidence"
            self.table.setItem(row, 3, QTableWidgetItem(note))
        self.status.setText(
            f"Extracted {len(fields)} field(s) using {self._result.get('method', 'parser')}. "
            "Review every value before using it."
        )
        self.notes_label.setText(" • ".join(self.notes) if self.notes else "")
        self.use_btn.setEnabled(bool(fields))

    def selected_fields(self) -> dict[str, Any]:
        fields: dict[str, Any] = {}
        for row in range(self.table.rowCount()):
            check = self.table.item(row, 0)
            if check is None or check.checkState() != Qt.CheckState.Checked:
                continue
            key = check.data(Qt.ItemDataRole.UserRole)
            value_item = self.table.item(row, 2)
            if not key or value_item is None:
                continue
            raw = value_item.text().strip()
            if raw == "":
                continue
            if key in ("plot_area", "plot_length", "plot_width", "road_width", "building_height",
                       "builtup_area", "coverage_area", "front_setback", "side_setback_left",
                       "side_setback_right", "rear_setback"):
                try:
                    fields[key] = float(raw.replace(",", ""))
                except ValueError:
                    continue
            elif key in ("floors", "parking_provided"):
                try:
                    fields[key] = int(float(raw))
                except ValueError:
                    continue
            else:
                fields[key] = raw
        return fields

    def _accept(self) -> None:
        if not self.selected_fields():
            QMessageBox.information(self, "No values selected", "Select at least one value to use.")
            return
        self.accept()


class DocumentDialog(QDialog):
    def __init__(self, db: Database, parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.file_path = ""
        self.setWindowTitle("Upload regulatory document")
        self.setMinimumSize(700, 620)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        title = QLabel("Ingest a regulatory document")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        note = QLabel(
            "Use official UDCPR documents, amendments, corrigenda, government resolutions or "
            "local-authority notifications. The document is indexed for retrieval and its "
            "parameters are extracted as candidates for verification."
        )
        note.setWordWrap(True)
        note.setObjectName("Muted")
        layout.addWidget(note)

        form_content = QWidget()
        form = QFormLayout(form_content)
        form.setSpacing(8)
        file_row = QHBoxLayout()
        self.file_edit = QLineEdit()
        self.file_edit.setReadOnly(True)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        file_row.addWidget(self.file_edit, 1)
        file_row.addWidget(browse)
        form.addRow("File (PDF/TXT/MD) *", file_row)

        self.title_edit = QLineEdit()
        form.addRow("Document title *", self.title_edit)
        self.type_combo = QComboBox()
        self.type_combo.addItems(["udcpr", "amendment", "corrigendum", "circular", "notification",
                                  "supplementary", "local-authority"])
        form.addRow("Document type", self.type_combo)
        self.authority_edit = QLineEdit()
        self.authority_edit.setPlaceholderText("e.g. Urban Development Department, Government of Maharashtra")
        form.addRow("Issuing authority", self.authority_edit)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://...")
        form.addRow("Source URL", self.url_edit)
        self.date_edit = QLineEdit()
        self.date_edit.setPlaceholderText("YYYY-MM-DD")
        form.addRow("Publication date", self.date_edit)
        self.version_edit = QLineEdit()
        self.version_edit.setPlaceholderText("e.g. UDCPR 2020, Amendment No. 2 (2023)")
        form.addRow("Version / amendment", self.version_edit)
        self.status_combo = QComboBox()
        self.status_combo.addItems(["indexed", "verified", "demo"])
        self.status_combo.setToolTip(
            "indexed = retrieved but unverified; verified = checked against the source by an "
            "administrator; demo = illustrative, never used for statutory results."
        )
        form.addRow("Evidence status", self.status_combo)
        self.authoritative = QCheckBox("This is an authoritative official source")
        form.addRow("", self.authoritative)
        self.supersedes = QComboBox()
        self.supersedes.addItem("Does not supersede any document", None)
        for doc in self.db.list_documents(include_superseded=False):
            self.supersedes.addItem(f"{doc['title']} ({doc['status']})", doc["id"])
        form.addRow("Supersedes", self.supersedes)
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setFixedHeight(60)
        form.addRow("Notes", self.notes_edit)
        form_scroll = QScrollArea()
        form_scroll.setObjectName("DialogFormScroll")
        form_scroll.setWidgetResizable(True)
        form_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        form_scroll.setWidget(form_content)
        layout.addWidget(form_scroll, 1)

        warning = QLabel(
            "Do not mark a document verified until its text, clause numbers, pages and parameter "
            "values have been checked against the official source."
        )
        warning.setWordWrap(True)
        warning.setStyleSheet("color:#78350F; font-size:11.5pt; font-weight:600;")
        layout.addWidget(warning)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = primary_button("Ingest document")
        save.clicked.connect(self._accept)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select regulatory document", "",
            "Regulatory documents (*.pdf *.txt *.md *.markdown);;All files (*.*)")
        if path:
            self.file_path = path
            self.file_edit.setText(path)
            if not self.title_edit.text().strip():
                from pathlib import Path
                self.title_edit.setText(Path(path).stem.replace("_", " "))

    def _accept(self) -> None:
        if not self.file_path:
            QMessageBox.warning(self, "File required", "Select a PDF, TXT or Markdown document.")
            return
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "Title required", "Enter a document title.")
            return
        if self.status_combo.currentText() == "verified" and not self.authoritative.isChecked():
            answer = QMessageBox.question(
                self, "Verified but not authoritative?",
                "You selected 'verified' without marking the document authoritative. Continue?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.accept()

    def payload(self) -> dict[str, Any]:
        return {
            "path": self.file_path,
            "title": self.title_edit.text().strip(),
            "doc_type": self.type_combo.currentText(),
            "authority": self.authority_edit.text().strip(),
            "source_url": self.url_edit.text().strip(),
            "publication_date": self.date_edit.text().strip(),
            "version_label": self.version_edit.text().strip(),
            "status": self.status_combo.currentText(),
            "is_authoritative": self.authoritative.isChecked(),
            "notes": self.notes_edit.toPlainText().strip(),
            "supersedes_id": self.supersedes.currentData(),
        }


class ParameterDialog(QDialog):
    def __init__(self, db: Database, parent: QWidget | None = None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Add / verify regulatory parameter")
        self.setMinimumSize(680, 590)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(9)
        title = QLabel("Regulatory parameter")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        hint = QLabel(
            "Add a numeric requirement with its source document, clause, page and a verbatim quote. "
            "This is how a value enters the deterministic rule engine."
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        layout.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(8)
        self.doc_combo = QComboBox()
        for doc in self.db.list_documents(include_superseded=False):
            self.doc_combo.addItem(f"{doc['title']} ({doc['status']})", doc["id"])
        form.addRow("Source document *", self.doc_combo)
        self.key_combo = QComboBox()
        for key, meta in PARAMETER_DEFINITIONS.items():
            self.key_combo.addItem(f"{meta['label']}  [{key}]", key)
        self.key_combo.currentIndexChanged.connect(self._update_unit)
        form.addRow("Parameter *", self.key_combo)
        self.value_edit = QLineEdit()
        form.addRow("Numeric value *", self.value_edit)
        self.unit_edit = QLineEdit()
        form.addRow("Unit", self.unit_edit)
        self.clause_edit = QLineEdit()
        form.addRow("Clause", self.clause_edit)
        self.page_edit = QLineEdit()
        form.addRow("Page", self.page_edit)
        self.quote_edit = QPlainTextEdit()
        self.quote_edit.setFixedHeight(90)
        self.quote_edit.setPlaceholderText("Paste the exact supporting sentence from the source document.")
        form.addRow("Verbatim quote", self.quote_edit)
        self.conditions_edit = QLineEdit()
        self.conditions_edit.setPlaceholderText(
            '{"building_types":["residential"],"min_road_width":9,"max_road_width":12}')
        form.addRow("Applicability conditions (JSON)", self.conditions_edit)
        self.verified = QCheckBox("Verified against the source document")
        form.addRow("", self.verified)
        layout.addLayout(form)
        layout.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = primary_button("Save parameter")
        save.clicked.connect(self._accept)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        self._update_unit()

    def _update_unit(self) -> None:
        key = self.key_combo.currentData()
        unit = PARAMETER_DEFINITIONS.get(key, {}).get("unit", "")
        if unit:
            self.unit_edit.setText(unit)

    def _accept(self) -> None:
        if self.doc_combo.currentData() is None:
            QMessageBox.warning(self, "Document required", "Ingest a source document first.")
            return
        try:
            value = float(self.value_edit.text().strip().replace(",", ""))
        except ValueError:
            QMessageBox.warning(self, "Invalid value", "Enter a numeric parameter value.")
            return
        conditions_raw = self.conditions_edit.text().strip() or "{}"
        try:
            conditions = json.loads(conditions_raw)
            if not isinstance(conditions, dict):
                raise ValueError("conditions must be a JSON object")
        except (json.JSONDecodeError, ValueError) as exc:
            QMessageBox.warning(self, "Invalid conditions", f"Conditions JSON is invalid: {exc}")
            return
        page = None
        if self.page_edit.text().strip():
            try:
                page = int(self.page_edit.text().strip())
            except ValueError:
                QMessageBox.warning(self, "Invalid page", "Page must be a whole number.")
                return
        if not self.quote_edit.toPlainText().strip():
            answer = QMessageBox.question(
                self, "No supporting quote",
                "No verbatim quote was provided. Save the parameter as unverified?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            self.verified.setChecked(False)
        self._payload = {
            "document_id": int(self.doc_combo.currentData()),
            "parameter_key": self.key_combo.currentData(),
            "value_num": value,
            "unit": self.unit_edit.text().strip() or None,
            "clause": self.clause_edit.text().strip() or None,
            "page": page,
            "quote": self.quote_edit.toPlainText().strip() or None,
            "conditions": conditions,
            "verified": self.verified.isChecked(),
        }
        self.accept()

    def payload(self) -> dict[str, Any]:
        return getattr(self, "_payload", {})
