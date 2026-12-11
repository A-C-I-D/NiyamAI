"""Application theme and Qt stylesheet."""

from __future__ import annotations

from pathlib import Path

NAVY = "#1E3A8A"
NAVY_LIGHT = "#1E40AF"
BLUE = "#1E40AF"
BLUE_HOVER = "#1E3A8A"
AMBER_ACCENT = "#B45309"
BG = "#F8FAFC"
CARD = "#FFFFFF"
TEXT = "#0F172A"
MUTED = "#475569"
BORDER = "#CBD5E1"
GREEN = "#166534"
RED = "#B91C1C"
AMBER = "#92400E"
GREY = "#334155"
PURPLE = "#6B21A8"
COMBO_ARROW = (Path(__file__).parent / "assets" / "icons" / "chevron-down.png").as_posix()
CHECK_ICON = (Path(__file__).parent / "assets" / "icons" / "check-white.png").as_posix()

STATUS_COLORS = {
    "COMPLIANT": GREEN,
    "NON_COMPLIANT": RED,
    "INCOMPLETE": AMBER,
    "UNABLE_TO_DETERMINE": GREY,
    "CONFLICT": PURPLE,
}

STATUS_BG = {
    "COMPLIANT": "#DCFCE7",
    "NON_COMPLIANT": "#FEE2E2",
    "INCOMPLETE": "#FEF3C7",
    "UNABLE_TO_DETERMINE": "#E9EEF5",
    "CONFLICT": "#F3E8FF",
}

QSS = f"""
* {{
    font-family: "Lato", "Segoe UI", Arial, sans-serif;
    font-size: 12pt;
}}
QMainWindow, QWidget#Root {{ background: {BG}; }}
QWidget {{ color: {TEXT}; }}

/* Keep modal forms compact and independent from the host OS dark palette. */
QDialog {{ background: {BG}; color: {TEXT}; }}
QDialog QLabel#PageTitle {{ font-size: 22pt; }}
QDialog QLabel#PageSubtitle {{ font-size: 11.5pt; }}
QDialog QLineEdit, QDialog QComboBox, QDialog QSpinBox, QDialog QDoubleSpinBox,
QDialog QPlainTextEdit, QDialog QTextEdit {{
    background: white; color: {TEXT}; border: 1px solid #94A3B8;
    border-radius: 6px; padding: 5px 8px; min-height: 20px;
    selection-background-color: {BLUE}; selection-color: white;
}}
QDialog QLabel#Muted, QDialog QLabel#PageSubtitle {{ font-size: 11.5pt; }}
QDialog QLineEdit:focus, QDialog QComboBox:focus, QDialog QSpinBox:focus,
QDialog QDoubleSpinBox:focus, QDialog QPlainTextEdit:focus, QDialog QTextEdit:focus {{
    border: 2px solid {NAVY};
}}
QDialog QPushButton {{ padding: 6px 12px; min-height: 32px; }}
QDialog QGroupBox {{ background: white; }}
QDialog QGroupBox::title {{ font-size: 11.5pt; }}
QDialog QTabBar::tab {{ padding: 7px 12px; font-size: 11.5pt; }}
QDialog QCheckBox {{ spacing: 7px; }}
QDialog QCheckBox::indicator {{
    width: 17px; height: 17px; background: white;
    border: 1px solid #64748B; border-radius: 3px;
}}
QDialog QCheckBox::indicator:checked {{ background: {NAVY}; border-color: {NAVY}; image: url("{CHECK_ICON}"); }}
QDialog QScrollArea#DialogFormScroll, QDialog QScrollArea#DialogFormScroll QWidget {{
    background: {BG};
}}
QDialog QScrollBar:vertical {{ background: transparent; width: 10px; }}
QDialog QScrollBar::handle:vertical {{ background: #CBD5E1; border-radius: 4px; min-height: 28px; }}

#Sidebar {{ background: {NAVY}; }}
#Sidebar QLabel {{ color: #E2E8F0; }}
#Sidebar QLabel#Brand {{ color: white; font-family: "EB Garamond"; font-size: 22pt; font-weight: 600; }}
#Sidebar QLabel#BrandSub {{ color: #DBEAFE; font-size: 10pt; }}
#Sidebar QLabel#SidebarSection {{ color: #BFDBFE; font-size: 10pt; font-weight: 700; letter-spacing: 1px; }}
#Sidebar QLabel#SidebarStatus {{ color: #DBEAFE; font-size: 9.5pt; }}
QPushButton#NavButton {{
    text-align: left;
    min-height: 42px;
    padding: 9px 12px;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: 3px;
    color: #E2E8F0;
    background: transparent;
}}
QPushButton#NavButton:hover {{ background: #294A91; color: white; }}
QPushButton#NavButton:checked {{
    background: #1E40AF; color: white; font-weight: 700;
    border-left-color: #FBBF24;
}}
QPushButton#NavButton:focus {{ border: 2px solid #FDE68A; }}

QFrame#Card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#MetricCard {{ background: {CARD}; border: 1px solid {BORDER}; border-top: 3px solid {AMBER_ACCENT}; border-radius: 12px; }}
QFrame#HeroPanel {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #172B4D,stop:1 #1E40AF); border: none; border-left: 5px solid #FBBF24; border-radius: 14px; }}
QLabel#HeroEyebrow {{ color: #FDE68A; font-size: 10pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#HeroTitle {{ color: white; font-family: "EB Garamond"; font-size: 29pt; font-weight: 600; }}
QLabel#HeroSubtitle {{ color: #E2E8F0; font-size: 12pt; }}
QPushButton#HeroSecondary {{ color: white; background: #294A91; border: 1px solid #93C5FD; font-weight: 700; }}
QPushButton#HeroSecondary:hover {{ background: #3559A0; }}
QLabel#CardTitle {{ font-size: 13pt; font-weight: 700; color: {TEXT}; }}
QLabel#PageTitle {{ font-family: "EB Garamond"; font-size: 28pt; font-weight: 600; color: {NAVY}; }}
QLabel#PageSubtitle {{ color: {MUTED}; font-size: 12pt; }}
QLabel#StatValue {{ font-size: 24pt; font-weight: 700; color: {NAVY}; }}
QLabel#StatLabel {{ color: {MUTED}; font-size: 10.5pt; }}
QLabel#ReadinessValue {{ color: {NAVY}; font-size: 12pt; font-weight: 700; }}
QLabel#EmptyState {{ color: {MUTED}; background: #F8FAFC; border: 1px dashed #94A3B8; border-radius: 8px; padding: 24px; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Banner {{ border-radius: 8px; padding: 14px 16px; font-size: 12pt; font-weight: 700; }}
QLabel#AnalysisState {{ border: 1px solid {BORDER}; border-left: 4px solid {BLUE}; border-radius: 8px; padding: 14px 16px; font-size: 12pt; font-weight: 700; background: #EFF6FF; color: #1E3A8A; }}
QLabel#AnalysisState[state="busy"] {{ background: #EFF6FF; color: #1E3A8A; border-left-color: {BLUE}; }}
QLabel#AnalysisState[state="success"] {{ background: #DCFCE7; color: #14532D; border-left-color: {GREEN}; }}
QLabel#AnalysisState[state="warning"] {{ background: #FEF3C7; color: #78350F; border-left-color: {AMBER_ACCENT}; }}
QLabel#AnalysisState[state="error"] {{ background: #FEE2E2; color: #7F1D1D; border-left-color: {RED}; }}
QLabel#NoticeWarning {{ background: #FEF3C7; color: #78350F; border: 1px solid #FCD34D; border-left: 4px solid {AMBER_ACCENT}; border-radius: 6px; padding: 14px; font-size: 11.5pt; font-weight: 600; }}

QPushButton {{
    background: white;
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 15px;
    min-height: 40px;
    color: {TEXT};
}}
QPushButton:hover {{ background: #F1F5F9; border-color: #94A3B8; }}
QPushButton:pressed {{ background: #E2E8F0; }}
QPushButton:focus {{ border: 2px solid {NAVY}; }}
QPushButton:disabled {{ color: #475569; background: #F1F5F9; border-color: #CBD5E1; }}
QPushButton#Primary {{ background: {AMBER_ACCENT}; color: white; border: 1px solid {AMBER_ACCENT}; font-weight: 700; }}
QPushButton#Primary:hover {{ background: #92400E; border-color: #92400E; }}
QPushButton#Primary:focus {{ border: 3px solid #FDE68A; }}
QPushButton#Danger {{ background: white; color: {RED}; border: 1px solid #FCA5A5; }}
QPushButton#Danger:hover {{ background: #FEF2F2; border-color: {RED}; }}
QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; color: {BLUE}; padding: 4px 6px; }}
QPushButton#Ghost:hover {{ background: #EFF6FF; text-decoration: underline; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit, QTextBrowser {{
    background: white;
    border: 1px solid #94A3B8;
    border-radius: 6px;
    padding: 9px 11px;
    min-height: 28px;
    selection-background-color: {BLUE};
    selection-color: white;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus, QTextBrowser:focus {{ border: 2px solid {NAVY}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    color: #475569; background: #F1F5F9;
}}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; width: 28px; border-left: 1px solid {BORDER}; }}
QComboBox::down-arrow {{ image: url("{COMBO_ARROW}"); width: 12px; height: 12px; }}
QComboBox::down-arrow:on {{ top: 1px; }}
QComboBox QAbstractItemView {{
    background: white; border: 1px solid {BORDER}; selection-background-color: #DBEAFE;
    selection-color: {TEXT};
}}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; background: white; border: 1px solid #64748B; border-radius: 3px; }}
QCheckBox::indicator:checked {{ background: {NAVY}; border-color: {NAVY}; image: url("{CHECK_ICON}"); }}
QCheckBox:focus {{ color: {BLUE}; }}

QTableWidget, QTableView {{
    background: white;
    border: 1px solid {BORDER};
    border-radius: 8px;
    gridline-color: #E2E8F0;
    selection-background-color: #DBEAFE;
    selection-color: {TEXT};
    alternate-background-color: #F8FAFC;
}}
QHeaderView::section {{
    background: #E9EEF5;
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 9px 8px;
    font-weight: 700;
    color: #334155;
}}
QTableWidget::item {{ padding: 8px; }}
QTableWidget {{ font-size: 11.5pt; }}
QHeaderView::section {{ min-height: 38px; font-size: 11pt; }}
QProgressBar {{ background: #E9EEF5; border: 1px solid {BORDER}; border-radius: 5px; height: 12px; text-align: center; }}
QProgressBar::chunk {{ background: {GREEN}; border-radius: 4px; }}
QTableWidget::item:focus {{ border: 2px solid {NAVY}; }}

QGroupBox {{
    border: 1px solid {BORDER}; border-radius: 8px; margin-top: 12px;
    background: white; font-weight: 700;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 5px; color: {NAVY}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 8px; background: white; }}
QTabBar::tab {{ background: transparent; padding: 9px 16px; color: {MUTED}; border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {NAVY}; background: #EFF6FF; }}
QTabBar::tab:selected {{ color: {NAVY}; border-bottom: 2px solid {AMBER_ACCENT}; font-weight: 700; }}
QTabBar::tab:focus {{ border: 2px solid {NAVY}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #CBD5E1; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #94A3B8; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #CBD5E1; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QStatusBar {{ background: white; border-top: 1px solid {BORDER}; color: {MUTED}; }}
QMessageBox {{ background: white; }}
QToolTip {{ background: {NAVY}; color: white; border: none; padding: 6px 8px; }}
"""
