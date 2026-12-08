"""Identidade visual NeuraVision: tema escuro + ícones vetoriais."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

BG = "#0A121B"
PANEL = "#0E1620"
SURFACE = "#142130"
SURFACE_2 = "#1A2A3B"
BORDER = "#1B2E40"
TEXT = "#E6EDF4"
MUTED = "#8BA3B8"
ACCENT = "#17B0E8"
ACCENT_DARK = "#0F86B3"
OK = "#1FAA59"
WARN = "#F5B84A"
ERR = "#FF5C5C"

QSS = f"""
* {{ font-family: "Segoe UI", "Inter", "Roboto", sans-serif; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#Panel, QFrame#Panel {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; }}
QWidget#Header {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}
QLabel#Brand {{ font-size: 13pt; font-weight: 700; letter-spacing: 0.5px; }}
QLabel#BrandSub {{ color: {MUTED}; font-size: 9pt; }}
QLabel#Title {{ font-size: 12pt; font-weight: 600; }}
QLabel#Muted, QLabel[muted="true"] {{ color: {MUTED}; }}
QLabel#Hint {{ color: {MUTED}; background: {SURFACE}; border: 1px solid {BORDER};
               border-radius: 8px; padding: 10px; }}

QPushButton {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px;
               padding: 7px 14px; }}
QPushButton:hover {{ background: {SURFACE_2}; border-color: #2A4560; }}
QPushButton:pressed {{ background: {BORDER}; }}
QPushButton:disabled {{ color: #4E6275; background: {PANEL}; }}
QPushButton[primary="true"] {{ background: {ACCENT}; border-color: {ACCENT}; color: #04202C;
                               font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: #3CC2F2; }}
QPushButton[primary="true"]:disabled {{ background: #165A75; color: #6A93A6; }}
QPushButton[danger="true"]:hover {{ border-color: {ERR}; color: {ERR}; }}

QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 7px;
               padding: 5px; }}
QToolButton:hover {{ background: {SURFACE}; border-color: {BORDER}; }}
QToolButton:checked {{ background: #0F3347; border-color: {ACCENT}; }}

QToolButton#NavButton {{ padding: 8px 16px; font-weight: 600; color: {MUTED};
                         border-radius: 8px; }}
QToolButton#NavButton:checked {{ color: {TEXT}; background: {SURFACE}; border-color: {BORDER};
                                 border-bottom: 2px solid {ACCENT}; }}

QLineEdit, QSpinBox, QComboBox, QDateEdit, QTimeEdit, QDateTimeEdit {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 6px 8px; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus,
QDateTimeEdit:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER};
                               selection-background-color: #0F3347; }}
QSpinBox::up-button, QSpinBox::down-button, QTimeEdit::up-button, QTimeEdit::down-button {{
    width: 16px; border: none; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px;
                        border: 1px solid #2A4560; background: {SURFACE}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

QTreeWidget, QTableWidget, QListWidget {{ background: {PANEL}; border: none;
    alternate-background-color: #101B27; outline: 0; }}
QTreeWidget::item, QListWidget::item {{ padding: 5px 2px; border-radius: 6px; }}
QTreeWidget::item:hover, QListWidget::item:hover, QTableWidget::item:hover {{ background: {SURFACE}; }}
QTreeWidget::item:selected, QListWidget::item:selected, QTableWidget::item:selected {{
    background: #0F3347; color: {TEXT}; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: none;
    border-bottom: 1px solid {BORDER}; padding: 6px; font-weight: 600; }}
QTableWidget {{ gridline-color: {BORDER}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #22384D; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #22384D; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}

QProgressBar {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px;
                text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}

QSplitter::handle {{ background: {BG}; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: #0F3347; }}
QToolTip {{ background: {SURFACE}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
QCalendarWidget QWidget {{ alternate-background-color: {SURFACE}; }}
QCalendarWidget QAbstractItemView {{ background: {PANEL}; selection-background-color: {ACCENT};
                                     selection-color: #04202C; }}
QCalendarWidget QToolButton {{ color: {TEXT}; }}
QStatusBar {{ background: {PANEL}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QTextEdit, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 8px; margin-top: 14px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {MUTED}; }}
"""

# Ícones (traço 24x24). Nome → conteúdo SVG interno.
_ICONS = {
    "live": '<rect x="2" y="5" width="15" height="14" rx="2"/><path d="m17 10 5-3v10l-5-3"/>',
    "playback": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "devices": '<rect x="3" y="4" width="18" height="7" rx="1.5"/><rect x="3" y="13" width="18" height="7" rx="1.5"/><path d="M7 7.5h.01M7 16.5h.01"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    "camera": '<path d="M3 8a2 2 0 0 1 2-2h2l1.5-2h7L17 6h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><circle cx="12" cy="13" r="3.5"/>',
    "cctv": '<path d="M3 7.5 15.5 4l2 5L5 12.5z"/><path d="M8 12v3H4v5M17.5 9l3 1.5"/>',
    "dvr": '<rect x="2" y="7" width="20" height="10" rx="2"/><path d="M6 12h.01M10 12h.01M15 12h4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m14 6 4 4"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    "test": '<path d="M5 12.5 10 17 19 7"/>',
    "grid1": '<rect x="4" y="4" width="16" height="16" rx="1.5"/>',
    "grid4": '<rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M12 4v16M4 12h16"/>',
    "grid9": '<rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M9.3 4v16M14.7 4v16M4 9.3h16M4 14.7h16"/>',
    "grid16": '<rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M8 4v16M12 4v16M16 4v16M4 8h16M4 12h16M4 16h16"/>',
    "snapshot": '<path d="M3 8a2 2 0 0 1 2-2h2l1.5-2h7L17 6h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><circle cx="12" cy="13" r="3.5"/>',
    "fullscreen": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "stopall": '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    "play": '<path d="M7 4.5v15l12-7.5z" fill="currentColor"/>',
    "pause": '<path d="M8 5v14M16 5v14" stroke-width="3"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1.5" fill="currentColor"/>',
    "back": '<path d="M11 17 6 12l5-5M18 17l-5-5 5-5"/>',
    "fwd": '<path d="m13 17 5-5-5-5M6 17l5-5-5-5"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
    "download": '<path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 20h14"/>',
    "export": '<path d="M12 15V4m0 0L7.5 8.5M12 4l4.5 4.5M5 14v6h14v-6"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.6-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.6 4.5L20 16M20 20v-4h-4"/>',
    "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "openall": '<rect x="3" y="3" width="8" height="8" rx="1"/><rect x="13" y="3" width="8" height="8" rx="1"/><rect x="3" y="13" width="8" height="8" rx="1"/><rect x="13" y="13" width="8" height="8" rx="1"/>',
}


@lru_cache(maxsize=256)
def icon(name: str, color: str = TEXT, size: int = 20) -> QIcon:
    body = _ICONS.get(name, _ICONS["info"]).replace("currentColor", color)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
           f'stroke-linejoin="round">{body}</svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    ic = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(p, QRectF(0, 0, size * scale, size * scale))
        p.end()
        pm.setDevicePixelRatio(scale)
        ic.addPixmap(pm)
    return ic


LOGO_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#3CC2F2"/><stop offset="1" stop-color="{ACCENT_DARK}"/></linearGradient></defs>
<rect x="2" y="2" width="60" height="60" rx="14" fill="#0E1620" stroke="url(#g)" stroke-width="3"/>
<path d="M10 32s8-14 22-14 22 14 22 14-8 14-22 14-22-14-22-14z" fill="none" stroke="url(#g)" stroke-width="3.5"/>
<circle cx="32" cy="32" r="7.5" fill="url(#g)"/>
<circle cx="32" cy="32" r="2.6" fill="#0E1620"/>
<path d="M22 13l4 6M42 13l-4 6M32 9v8" stroke="url(#g)" stroke-width="2.5" stroke-linecap="round"/>
<circle cx="22" cy="12" r="2.2" fill="{ACCENT}"/><circle cx="42" cy="12" r="2.2" fill="{ACCENT}"/>
<circle cx="32" cy="8" r="2.2" fill="{ACCENT}"/>
</svg>"""


def logo_pixmap(size: int) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(LOGO_SVG.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, size * 2, size * 2))
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def logo_icon() -> QIcon:
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(logo_pixmap(s))
    return ic


KIND_COLORS = {"regular": QColor(ACCENT), "motion": QColor(WARN), "alarm": QColor(ERR)}
