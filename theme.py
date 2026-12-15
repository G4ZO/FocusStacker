"""Dark, modern look for the app."""
from PySide6.QtGui import QPalette, QColor, QFont

ACCENT = '#F2C200'
ACCENT_HOVER = '#FFD43B'
BG = '#16171A'
PANEL = '#1F2125'
CARD = '#25272C'
FIELD = '#2C2F35'
BORDER = '#34373F'
TEXT = '#E6E8EC'
MUTED = '#8C94A1'

QSS = f"""
* {{
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    font-size: 10pt;
    color: {TEXT};
}}
QMainWindow, QDockWidget > QWidget, QScrollArea, QScrollArea > QWidget > QWidget {{
    background: {PANEL};
}}
QStackedWidget, QSplitter {{ background: {BG}; }}
QDockWidget::title {{
    background: {PANEL};
    padding: 10px 12px 4px 12px;
    font-weight: 600;
    color: {MUTED};
}}
QMainWindow::separator {{ background: {BG}; width: 4px; height: 4px; }}
QScrollArea {{ border: none; }}

QGroupBox {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
    margin-top: 22px;
    padding: 14px 10px 10px 10px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 6px;
    color: {MUTED};
    font-weight: 600;
    font-size: 9pt;
}}
QLabel {{ background: transparent; }}
QLabel#hint {{ color: {MUTED}; font-size: 9pt; }}
QLabel#paneHeader {{
    background: {PANEL};
    color: {MUTED};
    font-weight: 600;
    padding: 6px;
    border-bottom: 1px solid {BORDER};
}}
QLabel#liveTitle {{ font-size: 15pt; font-weight: 600; padding: 10px; }}
QLabel#caption {{ color: {MUTED}; padding: 4px; }}

QPushButton {{
    background: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 14px;
}}
QPushButton:hover {{ background: #353941; border-color: #434854; }}
QPushButton:pressed {{ background: #2A2D33; }}
QPushButton:disabled {{ color: #5E646E; background: #23252A; border-color: #2C2F35; }}
QPushButton#primary {{
    background: {ACCENT};
    border: none;
    color: #15161A;
    font-weight: 600;
    padding: 9px 16px;
}}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #4A4220; color: #9C9270; }}

QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 4px 8px;
    min-height: 22px;
}}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: #4A4F5A; }}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background: {FIELD};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT};
    selection-color: #15161A;
    outline: none;
    padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 16px; border: none; }}

QListWidget, QPlainTextEdit {{
    background: #1B1D21;
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 4px;
}}
QPlainTextEdit {{ color: {MUTED}; font-family: "Cascadia Mono", "Consolas", monospace; font-size: 9pt; }}
QListWidget::item {{ padding: 5px 8px; border-radius: 6px; }}
QListWidget::item:hover {{ background: #2A2D33; }}
QListWidget::item:selected {{ background: {ACCENT}; color: #15161A; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border-radius: 5px;
    border: 1px solid #4A4F5A;
    background: {FIELD};
}}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QCheckBox:disabled {{ color: #5E646E; }}

QSlider::groove:horizontal {{ height: 4px; background: #3A3E46; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::add-page:horizontal {{ background: #3A3E46; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: white;
    width: 14px; height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{ background: #FFF3C4; }}

QProgressBar {{
    background: {FIELD};
    border: none;
    border-radius: 9px;
    min-height: 18px;
    max-height: 18px;
    text-align: center;
    color: {TEXT};
    font-weight: 700;
    font-size: 9pt;
}}
QProgressBar::chunk {{
    border-radius: 9px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 #FF8A00);
}}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: #3C4049; border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: #4A4F5A; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QWidget#tabRow {{ background: {BG}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: {PANEL};
    color: {MUTED};
    border: 1px solid {BORDER};
    border-bottom: none;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    padding: 7px 12px;
    margin-right: 3px;
    min-width: 110px;
    max-width: 280px;
}}
QTabBar::tab:hover:!selected {{ background: #2A2D33; color: {TEXT}; }}
QTabBar::tab:selected {{
    background: {CARD};
    color: {TEXT};
    border-top: 2px solid {ACCENT};
    font-weight: 600;
}}
QTabBar::tab:disabled {{ color: #5E646E; }}
QToolButton#tabclose {{
    background: transparent;
    border: none;
    color: #FFFFFF;
    font-size: 15pt;
    font-weight: 400;
    padding: 0 0 2px 0;
}}
QToolButton#tabclose:hover {{ color: #FFFFFF; background: transparent; }}
QToolButton#tabclose:pressed {{ color: {MUTED}; }}
QToolButton#newtab {{
    background: transparent;
    border: none;
    border-radius: 8px;
    color: {MUTED};
    font-size: 15pt;
    font-weight: 700;
    min-width: 30px; min-height: 28px;
}}
QToolButton#newtab:hover {{ background: {FIELD}; color: {ACCENT}; }}
QSplitter::handle {{ background: {BORDER}; }}
QSplitter::handle:horizontal {{ width: 2px; }}
QToolButton#step {{
    background: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 7px;
    min-width: 26px; min-height: 26px;
    font-weight: 700;
}}
QToolButton#step:hover {{ border-color: {ACCENT}; }}
QToolButton#step:pressed {{ background: {ACCENT}; color: #15161A; }}

QMenuBar {{ background: {BG}; padding: 2px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 6px; background: transparent; }}
QMenuBar::item:selected {{ background: {FIELD}; }}
QMenu {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {ACCENT}; color: #15161A; }}

QStatusBar {{ background: {BG}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar::item {{ border: none; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px; border-radius: 6px; }}
QMessageBox {{ background: {PANEL}; }}
"""


def apply(app):
    app.setStyle('Fusion')
    pal = QPalette()
    for role, c in ((QPalette.ColorRole.Window, PANEL), (QPalette.ColorRole.WindowText, TEXT),
                    (QPalette.ColorRole.Base, FIELD), (QPalette.ColorRole.AlternateBase, CARD),
                    (QPalette.ColorRole.Text, TEXT), (QPalette.ColorRole.Button, FIELD),
                    (QPalette.ColorRole.ButtonText, TEXT), (QPalette.ColorRole.Highlight, ACCENT),
                    (QPalette.ColorRole.HighlightedText, '#15161A'), (QPalette.ColorRole.ToolTipBase, CARD),
                    (QPalette.ColorRole.ToolTipText, TEXT), (QPalette.ColorRole.PlaceholderText, MUTED)):
        pal.setColor(role, QColor(c))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
