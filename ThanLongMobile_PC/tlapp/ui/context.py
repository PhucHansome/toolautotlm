"""
gui.py — Giao diện bản PC (Thần Long Mobile) đầy đủ chức năng như bản LDPlayer.

Điểm khác biệt so với bản LD:
- Không dùng ADB/LDPlayer: mỗi cửa sổ game PC là 1 "acc".
- MỌI cửa sổ game được giữ đúng 1280x720 tại CÙNG một rect (game_panel) và
  xếp chồng: cửa sổ đang chọn ở trên cùng → click 720p là 1:1 TUYỆT ĐỐI.
- Cửa sổ game là borderless + layered + transparent → chuột THẬT xuyên qua
  (100% không chiếm chuột), click gửi bằng PostMessage + Frida virtual cursor.

Toàn bộ chức năng bản LD đã port sang:
  Quét cửa sổ • Play/Stop/Pause/Sell từng acc • Dừng hết • Chạy Full/Goto/Phase
  riêng • Trị liệu • Chu kì • Mời đội • Nhóm (Team) • Sync cấu hình •
  Tiến trình + Nhật ký • Biểu đồ vàng + thông số • Tổng kết vàng • License •
  Session checker • Ép update • Đăng xuất.
"""

import os
import sys
import re
import time
from datetime import date
import math
import logging
import threading

import cv2
from PyQt5.QtCore import (Qt, QTimer, QThread, pyqtSignal, QObject, QPointF,
                          QPoint, QEvent)
from PyQt5.QtGui import (QFont, QColor, QIcon, QPainter, QPen, QPixmap,
                         QImage)
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QComboBox,
    QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QSplitter,
    QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QTabWidget, QSizePolicy, QAbstractItemView, QPlainTextEdit, QFrame,
    QRadioButton, QButtonGroup, QSpinBox, QCheckBox, QToolButton,
    QDoubleSpinBox, QLineEdit,
)

from config import (APP_TITLE, APP_VERSION, DEFAULT_CYCLE_MINUTES,
                    MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES)
from pc_controller import get_controller, controller_for_hwnd
from pc_capture import emu_id_for_hwnd
from pc_bot import PCAutoThread
from team_manager import (TeamManager, clear_train_spot, format_money,
                          money_in_vang)


def _fmt_vang(vang):
    """Số vàng → chuỗi '173' cho các cột/biểu đồ ghi 'vàng'."""
    return f"{int(vang):,}"

import ctypes
from ctypes import wintypes

try:
    import win32gui
    import win32con
    import win32process
except ImportError:
    win32gui = win32con = win32process = None


# ====================================================================
# HẰNG SỐ
# ====================================================================
GAME_FIXED_W = 1280
GAME_FIXED_H = 720
MAX_ACCOUNTS = 12

# P2 luôn chat lệnh này để "đứng yên" tại Đại Lý (giống bản LD)
GOTO_DAILY_CMD = "@GOTO_2_218_199"
# Lời mời Tổ đội mặc định (bước "type" trong 14 bước kêu gọi Thế Giới).
# Mỗi acc có thể đổi riêng (account_invite_text).
DEFAULT_TEAM_INVITE_TEXT = "Dai Vang AE oi MTD"
START_STAGGER_SEC = 5.0     # giãn cách khởi động (tránh tranh clipboard)

# Style nút
PLAY_ENABLED_STYLE = ("background-color:#22C55E; color:#ffffff;"
                      "font-weight:bold; border-radius:4px; padding:1px 0px;")
STOP_ENABLED_STYLE = ("background-color:#EF4444; color:#ffffff;"
                      "font-weight:bold; border-radius:4px; padding:1px 0px;")
DISABLED_BTN_STYLE = ("background-color:#6B7280; color:#d1d5db;"
                      "border-radius:4px; padding:1px 0px;")
PAUSE_ON_STYLE = ("background-color:#F59E0B; color:#ffffff;"
                  "font-weight:bold; border-radius:4px; padding:1px 0px;")
SELL_ON_STYLE = ("background-color:#EF4444; color:#ffffff;"
                 "font-weight:bold; border-radius:4px; padding:1px 0px;")
CLOSE_BTN_STYLE = ("background-color:#7F1D1D; color:#ffffff;"
                   "font-weight:bold; border-radius:4px; padding:1px 0px;")


DARK_QSS = """QMainWindow, QWidget { background-color:#1e1f22; color:#d8d8d8; font-size:13px; }
QFrame#topBar { background-color:#15161a; border-bottom:2px solid #2f6f4f; }
QLabel#title { color:#7fd8a8; font-weight:bold; font-size:15px; }
QLabel#badge { background:#2f4f6f; border-radius:4px; padding:3px 8px; color:#d0e4ff; }
QLabel#timer { background:#3a3520; border-radius:4px; padding:3px 8px; color:#ffe08a; }
QLabel#placeholder { color:#666; }
QGroupBox { border:1px solid #2c2e33; border-radius:6px; margin-top:12px;
            padding-top:8px; font-weight:bold; color:#4CAF50; }
QGroupBox::title { subcontrol-origin:margin; left:10px; padding:0 4px; color:#4CAF50; }
QPushButton { background:#2c2e33; border:1px solid #3a3d42; border-radius:5px;
              padding:6px 12px; color:#d8d8d8; }
QPushButton:hover { background:#3a3d42; }
QPushButton:disabled { color:#666; background:#222; }
QPushButton#btnStop { background:#6f2f2f; border-color:#8f3f3f; color:#ffeaea;
                      font-weight:bold; }
QPushButton#btnLogout { background:#3a3520; border-color:#6b5f30; color:#ffe08a;
                        font-weight:bold; }
QPushButton#btnMin { background:#2c2e33; border-color:#3a3d42; padding:4px 0; }
QPushButton#btnMin:hover { background:#3a3d42; }
QPushButton#btnExit { background:#3a2b2b; border-color:#6b3030; color:#ffdede;
                      font-weight:bold; padding:4px 0; }
QPushButton#btnExit:hover { background:#5a2f2f; }
QComboBox, QLineEdit, QSpinBox { background:#24262a; border:1px solid #3a3d42;
                                 border-radius:4px; padding:4px; color:#d8d8d8; }
QComboBox QAbstractItemView { background:#24262a; selection-background-color:#2f6f4f; }
QTableWidget { background:#141517; border:1px solid #2c2e33; gridline-color:#2c2e33;
               alternate-background-color:#191a1d; }
QTableWidget::item:selected { background:#2f6f4f; }
QHeaderView::section { background:#24262a; border:1px solid #2c2e33; padding:4px;
                       color:#d8d8d8; }
QTabWidget::pane { border:1px solid #2c2e33; }
QTabBar::tab { background:#24262a; color:#d8d8d8; padding:6px 12px;
               border:1px solid #2c2e33; }
QTabBar::tab:selected { background:#2f6f4f; color:#eafff2; font-weight:bold; }
QSplitter::handle { background-color:#373a40; width:4px; }
QScrollBar:vertical { background:#1e1f22; width:10px; }
QScrollBar::handle:vertical { background:#3a3d42; border-radius:5px; }
QCheckBox { spacing:4px; }
"""

# ── Cột bảng nhân vật (gọn để vừa khối tool, không cần kéo ngang) ──
COL_TAB = 0
COL_NAME = 1
COL_GOLD = 2
COL_HEAL = 3
COL_CYCLE = 4
COL_STATUS = 5
COL_TRAIN = 6      # ⏸ + 💰
COL_ACTION = 7     # ▶ + ■ + ✕
TABLE_COLS = ["Tab", "Tên", "Vàng", "Trị liệu", "Chu kì",
              "Status", "Train", "Action"]

PANEL_MIN_W = 440       # bề rộng tối thiểu khối tool
# Tỉ lệ panel tool — chốt theo kích cỡ user kéo trên 1920x1080 (2026-11-22):
# panel ~492px (trước là 30% ≈ 573px).
PANEL_RATIO = 0.2575


# ====================================================================
# CHỮ CHẠY (Marquee) — port từ bản LD
# ====================================================================

from tlapp.paths import (APP_ROOT, RESOURCE_ROOT,  # noqa: E402
                           resource_path, writable_path)


__all__ = [n for n in dir() if not n.startswith('__')]
