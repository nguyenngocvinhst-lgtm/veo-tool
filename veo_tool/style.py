"""Giao diện sáng, bo tròn, nút dạng viên thuốc nhiều màu."""

QSS = """
* { font-family: "Segoe UI", "Inter", "DejaVu Sans"; font-size: 13px; color: #2d3436; }
QMainWindow, QDialog { background: #eef1f7; }
QFrame#card { background: #ffffff; border: 1px solid #dfe4ee; border-radius: 10px; }
QFrame#guideCard { background: #ffffff; border: 1px solid #e3e8f2; border-radius: 10px; }
QLabel#guideTitle { font-size: 15px; font-weight: 700; color: #1e3a8a; }
QLabel#secTitle { font-size: 14px; font-weight: 700; color: #1e293b; }
QLabel#step { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 4px 8px; }
QLabel#muted { color: #8a94a6; }
QLabel#infoKey { font-weight: 700; }
QLabel#infoVal { background: #f1f4f9; border-radius: 4px; padding: 2px 6px; }

QTabWidget::pane { border: 1px solid #dfe4ee; border-radius: 10px; background: #ffffff; top: -1px; }
QTabBar::tab { background: #f1f3f8; border: 1px solid #dfe4ee; border-radius: 8px; padding: 6px 9px;
               margin-right: 4px; margin-bottom: 4px; color: #475569; }
QTabBar::tab:selected { background: #ffffff; color: #111827; font-weight: 700; border-color: #c7cfe0; }
QTabBar::tab:hover { background: #e7ebf5; }

QPlainTextEdit, QListWidget, QTableWidget, QLineEdit, QSpinBox, QComboBox {
    background: #ffffff; border: 1px solid #d8deea; border-radius: 8px; padding: 4px 6px; }
QPlainTextEdit { background: #f4f6fa; padding: 10px; }
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid #6c5ce7; }
QComboBox::drop-down { border: none; width: 22px; }
QTableWidget { gridline-color: #eef1f6; selection-background-color: #dbe4ff; selection-color: #111827; }
QHeaderView::section { background: #f4f6fb; border: none; border-bottom: 1px solid #e3e8f2; padding: 6px; font-weight: 700; }

QPushButton { background: #ffffff; border: 1px solid #d8deea; border-radius: 8px; padding: 6px 12px; }
QPushButton:hover { background: #f3f5fb; }
QPushButton:disabled { color: #aab2c0; background: #f2f3f6; }
QPushButton[pill="primary"] { background: #6c5ce7; color: white; font-weight: 700; font-size: 14px;
                              border: none; border-radius: 8px; padding: 10px 16px; }
QPushButton[pill="primary"]:hover { background: #5b4bd6; }
QPushButton[pill="primary"]:disabled { background: #b8b0f0; color: #f4f2ff; }
QPushButton[pill="cyan"] { background: #17b6d3; color: white; font-weight: 700; border: none; padding: 10px 16px; }
QPushButton[pill="cyan"]:hover { background: #12a2bd; }
QPushButton[pill="green"] { background: #00b894; color: white; font-weight: 700; border: none; padding: 10px 16px; }
QPushButton[pill="green"]:hover { background: #00a383; }
QPushButton[pill="blue"]   { background: #e6f0ff; color: #1d4ed8; border: 1px solid #c9dcff; font-weight: 600; }
QPushButton[pill="lime"]   { background: #e9f9ef; color: #15803d; border: 1px solid #c4ecd2; font-weight: 600; }
QPushButton[pill="violet"] { background: #f2ecff; color: #6d28d9; border: 1px solid #ddd0ff; font-weight: 600; }
QPushButton[pill="teal"]   { background: #e0f7f1; color: #0f766e; border: 1px solid #bfeadf; font-weight: 600; }
QPushButton[pill="red"]    { background: #ffe8e8; color: #dc2626; border: 1px solid #ffcaca; font-weight: 600; }
QPushButton[pill="sky"]    { background: #e8f6ff; color: #0369a1; border: 1px solid #c6e8fb; font-weight: 600; }
QPushButton[pill="stop"]   { background: #f1f2f6; color: #475569; font-weight: 700; padding: 10px 16px; }

QGroupBox { background: #ffffff; border: 1px solid #dfe4ee; border-radius: 10px; margin-top: 14px; padding: 10px 8px 8px 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #2563eb; font-weight: 600; }
QCheckBox { spacing: 6px; }
QStatusBar { background: #ffffff; border-top: 1px solid #dfe4ee; }
QSplitter::handle { background: #eef1f7; width: 6px; }
QScrollArea { border: none; background: transparent; }
QProgressBar { border: none; border-radius: 4px; background: #e5e7eb; text-align: center; color: #1f2937; font-weight: 700; }
QProgressBar::chunk { background: #22c55e; border-radius: 4px; }
"""


def pill(btn, kind: str):
    btn.setProperty("pill", kind)
    btn.style().unpolish(btn)
    btn.style().polish(btn)
    return btn
