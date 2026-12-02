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
)

from config import (APP_TITLE, APP_VERSION, DEFAULT_CYCLE_MINUTES,
                    MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES)
from pc_controller import get_controller, controller_for_hwnd
from pc_capture import emu_id_for_hwnd
from pc_bot import PCAutoThread, IdleGuardThread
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
COL_TEAM = 5
COL_STATUS = 6
COL_TRAIN = 7      # ⏸ + 💰
COL_ACTION = 8     # ▶ + ■
TABLE_COLS = ["Tab", "Tên", "Vàng", "Trị liệu", "Chu kì", "Tổ đội",
              "Status", "Train", "Action"]

PANEL_MIN_W = 440       # bề rộng tối thiểu khối tool
PANEL_RATIO = 0.30      # 30% bên trái là tool — đủ chỗ cột Status/đồng hồ


# ====================================================================
# CHỮ CHẠY (Marquee) — port từ bản LD
# ====================================================================
class MarqueeLabel(QWidget):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setMinimumHeight(22)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.label = QLabel(text, self)
        self.label.setStyleSheet(
            "color:#22C55E; font-weight:bold; font-size:13px;"
            "background:transparent;")
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._text = text
        self.label.adjustSize()
        self.offset_x = self.width()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.timer.start(30)

    def setText(self, text):
        if text == self._text:
            return
        self._text = text
        self.label.setText(text)
        self.label.adjustSize()

    def text(self):
        return self._text

    def _step(self):
        w, tw = self.width(), self.label.width()
        if w <= 0 or tw <= 0:
            return
        self.offset_x -= 2
        if self.offset_x < -tw:
            self.offset_x = w
        self.label.move(self.offset_x, (self.height() - self.label.height()) // 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.offset_x = self.width()
        self._step()


# ====================================================================
# KHUNG NỀN KHU VỰC GAME (main + sub, kiểu dashboard LD)
# ====================================================================
class GameSlot(QFrame):
    """Khung nền cho 1 ô game.

    Ô SUB chỉ HIỂN THỊ nội dung acc phụ (mirror PrintWindow). Chuyển acc
    thực hiện bằng radio ở cột [Tab] của bảng nhân vật — bấm vào ô game
    không còn đổi cửa sổ nữa.

    Game PC không co nhỏ được (Unity luôn ép 1280x720) nên không thể nhét
    cửa sổ thật vào ô SUB. Thay vào đó mirror nội dung cửa sổ (PrintWindow)
    vào ô để vẫn nhìn thấy giao diện game của acc phụ.
    """

    _LBL_EMPTY = "color:#565b66; font-size:11px; background:transparent;"
    _LBL_BADGE = ("color:#E5E7EB; font-size:11px; background:rgba(0,0,0,170);"
                  " padding:2px 6px; border-radius:3px;")

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("gameslot")
        self.setStyleSheet(
            "QFrame#gameslot { background-color:#06060a;"
            " border:1px dashed #2c2e33; }")
        self.slot_hwnd = None
        self.preview_hwnd = None
        self._pix = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = QLabel(self)
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setStyleSheet("background:#05050a;")
        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.view.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.view)
        self.lbl = QLabel(title, self)
        self.lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl.setStyleSheet(self._LBL_EMPTY)

    def set_preview(self, hwnd, pixmap):
        self.preview_hwnd = hwnd
        self._pix = pixmap
        self._relayout()
        self._apply_pixmap()

    def clear_preview(self, hwnd=None):
        if hwnd is not None and self.preview_hwnd not in (None, hwnd):
            return
        self.preview_hwnd = None
        self._pix = None
        self.view.clear()
        self._relayout()

    def _relayout(self):
        if self._pix is None:
            self.lbl.setStyleSheet(self._LBL_EMPTY)
            self.lbl.setAlignment(Qt.AlignCenter)
            self.lbl.setGeometry(0, 0, self.width(), self.height())
            return
        self.lbl.setStyleSheet(self._LBL_BADGE)
        self.lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl.adjustSize()
        self.lbl.move(4, 4)

    def _apply_pixmap(self):
        if self._pix is None or self.width() <= 2 or self.height() <= 2:
            return
        self.view.setPixmap(self._pix.scaled(
            self.width(), self.height(), Qt.KeepAspectRatio,
            Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()
        self._apply_pixmap()


# ====================================================================
# OVERLAY BÁM CỬA SỔ GAME (chỉ hiện khi acc đang auto)
# ====================================================================
class GameOverlay(QWidget):
    """Lớp phủ chỉ để HIỂN THỊ: viền xanh + badge + dòng chữ chạy.

    Topmost + click-through ở mức OS (WS_EX_TRANSPARENT) → không chặn chuột,
    không giành focus, bot vẫn điều khiển nhân vật bình thường.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint
                            | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self._bg_frame = QFrame(self)
        self._bg_frame.setStyleSheet(
            "QFrame { background-color: rgba(0,0,0,0);"
            " border: 2px solid rgba(76,175,80,210); }")
        self._bg_frame.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.lbl_status = QLabel("🔄 ĐANG AUTO", self)
        self.lbl_status.setStyleSheet(
            "QLabel { background-color: rgba(34,197,94,230); color:white;"
            " font-weight:bold; font-size:13px; padding:3px 10px;"
            " border-radius:4px; }")
        self.lbl_status.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_status.move(8, 8)

        self.lbl_marquee = MarqueeLabel("🔥 Tool đang hoạt động... 🔥", self)
        self.lbl_marquee.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_marquee.setStyleSheet(
            "QWidget { background-color: rgba(15,23,42,225);"
            " border-bottom: 2px solid #22C55E; }")

    def apply_click_through(self):
        """Cho chuột THẬT xuyên qua overlay ở mức Windows."""
        if win32gui is None:
            return
        try:
            hwnd = int(self.winId())
            ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            ex |= win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
            ex |= win32con.WS_EX_NOACTIVATE
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex)
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self.apply_click_through()

    def resizeEvent(self, event):
        self._bg_frame.setGeometry(0, 0, self.width(), self.height())
        self.lbl_status.adjustSize()
        self.lbl_status.move(8, 8)
        x_start = 200
        marquee_w = max(120, self.width() - x_start - 40)
        self.lbl_marquee.setGeometry(x_start, 6, marquee_w, 22)
        super().resizeEvent(event)


# ====================================================================
# PANEL TOOL NỔI (dùng cho màn hình nhỏ, không đủ chỗ 1280 + panel)
# ====================================================================
class FloatingToolPanel(QWidget):
    COLLAPSED_W = 34

    def __init__(self, inner, parent=None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint
                         | Qt.WindowStaysOnTopHint)
        self._inner = inner
        self._normal_w = PANEL_MIN_W
        self._collapsed = False
        self._drag_off = None
        self.setStyleSheet(DARK_QSS)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.bar = QFrame()
        self.bar.setStyleSheet("background:#15161a; border-bottom:1px solid #2f6f4f;")
        bl = QHBoxLayout(self.bar)
        bl.setContentsMargins(2, 2, 2, 2)
        bl.setSpacing(4)
        self.btn_collapse = QPushButton("◀")
        self.btn_collapse.setFixedWidth(26)
        self.btn_collapse.setToolTip("Thu gọn / mở panel tool")
        self.btn_collapse.clicked.connect(self.toggle_collapsed)
        bl.addWidget(self.btn_collapse)
        self.lbl_title = QLabel("Thần Long Auto — Panel")
        self.lbl_title.setStyleSheet("color:#7fd8a8; font-weight:bold;")
        bl.addWidget(self.lbl_title)
        bl.addStretch()
        lay.addWidget(self.bar)
        lay.addWidget(inner, stretch=1)

    def toggle_collapsed(self):
        self._collapsed = not self._collapsed
        if self._collapsed:
            self._inner.setVisible(False)
            self.lbl_title.setVisible(False)
            self.btn_collapse.setText("▶")
            self.setFixedWidth(self.COLLAPSED_W)
        else:
            self.lbl_title.setVisible(True)
            self._inner.setVisible(True)
            self.btn_collapse.setText("◀")
            self.setMinimumWidth(30)
            self.setMaximumWidth(16777215)
            self.resize(self._normal_w, self.height())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.pos().y() <= 30:
            self._drag_off = event.globalPos() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_off is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_off)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_off = None
        super().mouseReleaseEvent(event)



# ====================================================================
# BRIDGE cho license checker (thread Python thuần → Qt main thread)
# ====================================================================
class _LicenseSignalBridge(QObject):
    invalid = pyqtSignal(str)
    check_done = pyqtSignal(bool, dict)


# ====================================================================
# BIỂU ĐỒ VÀNG
# ====================================================================
class LineChartWidget(QWidget):
    """Widget tự vẽ biểu đồ đường (giờ, vàng) — port từ bản LD."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = []
        self.setMinimumHeight(260)
        self.setStyleSheet("background-color:#18181B; border-radius:8px;")

    def setData(self, data):
        self.data = list(data or [])
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        margin_left, margin_bottom, margin_top, margin_right = 80, 40, 20, 30

        painter.fillRect(0, 0, w, h, QColor("#18181B"))

        if not self.data:
            painter.setPen(QColor("#71717A"))
            painter.drawText(0, 30, w, 30, Qt.AlignCenter,
                             "Chưa có dữ liệu giao dịch (đang chờ chu kỳ bán đầu tiên...)")

        max_data_x = max([d[0] for d in self.data]) if self.data else 0.0
        min_x = 0.0

        if max_data_x <= 1.0:
            max_x = 1.0
            step = 0.2
        else:
            raw_step = max_data_x / 5.0
            if raw_step <= 1:
                step = 1
            elif raw_step <= 2:
                step = 2
            elif raw_step <= 3:
                step = 3
            elif raw_step <= 6:
                step = 6
            elif raw_step <= 12:
                step = 12
            elif raw_step <= 24:
                step = 24
            else:
                step = math.ceil(raw_step / 24.0) * 24
            max_x = math.ceil(max_data_x / step) * step
            if max_x == max_data_x:
                max_x += step

        max_y_data = max([d[1] for d in self.data] + [10])
        if max_y_data <= 20:
            max_y = 20
        elif max_y_data <= 50:
            max_y = 50
        elif max_y_data <= 100:
            max_y = 100
        elif max_y_data <= 500:
            max_y = 500
        elif max_y_data <= 1000:
            max_y = 1000
        elif max_y_data <= 10000:
            max_y = 10000
        elif max_y_data <= 100000:
            max_y = 100000
        else:
            max_y = math.ceil(max_y_data / 100000) * 100000

        painter.setPen(QPen(QColor("#27272A"), 1))
        for i in range(6):
            y_val = int(max_y * i / 5)
            y_pos = int(h - margin_bottom -
                        ((h - margin_top - margin_bottom) * i / 5))
            painter.drawLine(margin_left, y_pos, w - margin_right, y_pos)
            painter.setPen(QColor("#A1A1AA"))
            y_str = f"{y_val // 1000}k" if y_val >= 1000 else str(y_val)
            painter.drawText(5, y_pos + 5, y_str)
            painter.setPen(QPen(QColor("#27272A"), 1))

        num_ticks = int(max_x / step) + 1
        for i in range(num_ticks):
            x_val = min_x + i * step
            x_pos = int(margin_left + ((w - margin_left - margin_right) *
                                       (x_val / max_x)))
            painter.drawLine(x_pos, margin_top, x_pos, h - margin_bottom)
            painter.setPen(QColor("#A1A1AA"))
            total_minutes = int(x_val * 60)
            painter.drawText(x_pos - 15, h - 10,
                             f"{total_minutes // 60:02d}:{total_minutes % 60:02d}")
            painter.setPen(QPen(QColor("#27272A"), 1))

        painter.setPen(QPen(QColor("#F59E0B"), 2))
        points = []
        for x_val, y_val in self.data:
            if x_val < min_x or x_val > max_x:
                continue
            ratio_x = (x_val - min_x) / (max_x - min_x)
            px = margin_left + ratio_x * (w - margin_left - margin_right)
            py = h - margin_bottom - (y_val / max_y) * (h - margin_top - margin_bottom)
            points.append(QPointF(px, py))

        if len(points) > 1:
            painter.drawPolyline(*points)
        if points:
            painter.setBrush(QColor("#F59E0B"))
            painter.drawEllipse(points[-1], 4, 4)


# ====================================================================
# THREAD XẾP CỬA SỔ GAME ĐÈ LÊN KHU VỰC GAME
# ====================================================================
class PCWindowArranger(QThread):
    """Giữ MỌI cửa sổ game đúng 1280x720 tại CÙNG rect, xếp chồng nhau.

    Game PC (Unity) kẹp cửa sổ ở đúng 1280x720 — SetWindowPos nhỏ hơn bị
    game trả về 1280x720, nên không thể "thu nhỏ vào ô SUB". Vì vậy:

    - MAIN (acc đang chọn): 1280x720 tại ô game, nằm trên cùng, nhận chuột.
    - Các acc khác: cùng rect, đẩy xuống ĐÁY z-order + click-through →
      PrintWindow vẫn chụp được, PostMessage vẫn điều khiển được, nhưng
      không bao giờ nuốt click chuột và không che MAIN.
    - Bấm thẻ SUB trong tool = đổi acc active (chỉ đổi khung hiển thị,
      KHÔNG gửi thao tác vào nhân vật).
    - Tool bị minimize / người dùng sang app khác → đẩy toàn bộ game ra
      ngoài màn hình.
    """

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._running = True
        self._orig_styles = {}
        self._orig_exstyles = {}
        self._orig_rects = {}
        self._orig_zoomed = {}
        self._ensured = set()
        self._lock = threading.Lock()
        self._pending_restore = set()
        self._parked = set()
        self._active_last = None

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self._running:
                return False
            time.sleep(0.05)
        return True

    def _make_borderless(self, hwnd, click_through=False):
        try:
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            exstyle = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if hwnd not in self._orig_styles:
                self._orig_styles[hwnd] = style
                self._orig_exstyles[hwnd] = exstyle
                self._orig_rects[hwnd] = win32gui.GetWindowRect(hwnd)
                try:
                    show_cmd = win32gui.GetWindowPlacement(hwnd)[1]
                    self._orig_zoomed[hwnd] = (
                        show_cmd == win32con.SW_SHOWMAXIMIZED)
                except Exception:
                    self._orig_zoomed[hwnd] = False
            new_style = style & ~(win32con.WS_CAPTION
                                  | win32con.WS_THICKFRAME
                                  | win32con.WS_SYSMENU
                                  | win32con.WS_MAXIMIZEBOX)
            # Cửa sổ game LUÔN nhận chuột thật (không click-through) để người
            # dùng vẫn thao tác nhân vật khi acc đang auto; lớp overlay phủ
            # bên trên mới là click-through. Bot bấm bằng PostMessage.
            new_exstyle = exstyle | win32con.WS_EX_LAYERED
            if click_through:
                new_exstyle |= win32con.WS_EX_TRANSPARENT
            else:
                new_exstyle &= ~win32con.WS_EX_TRANSPARENT
            changed = False
            if new_style != style:
                win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, new_style)
                changed = True
            if new_exstyle != exstyle:
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, new_exstyle)
                changed = True
            if changed:
                # SWP_NOACTIVATE: đổi style KHÔNG được kéo focus sang cửa sổ
                # game (nếu không, mỗi lần đổi acc focus nhảy khỏi tool).
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                                      win32con.SWP_NOZORDER |
                                      win32con.SWP_NOACTIVATE |
                                      win32con.SWP_FRAMECHANGED)
                try:
                    win32gui.SetLayeredWindowAttributes(
                        hwnd, 0, 255, win32con.LWA_ALPHA)
                except Exception:
                    pass
        except Exception:
            pass

    def _restore_window(self, hwnd):
        try:
            if hwnd not in self._orig_styles:
                return
            win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE,
                                   self._orig_styles[hwnd])
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE,
                                   self._orig_exstyles[hwnd])
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                                  win32con.SWP_NOACTIVATE |
                                  win32con.SWP_FRAMECHANGED)
            rect = self._orig_rects.get(hwnd)
            if rect:
                # GetWindowRect trả (left, top, right, bottom) — phải quy ra
                # kích thước, nếu không cửa sổ sẽ phình to mỗi lần khôi phục.
                l, t, r, b = rect
                win32gui.SetWindowPos(hwnd, 0, l, t, r - l, b - t,
                                      win32con.SWP_NOACTIVATE |
                                      win32con.SWP_FRAMECHANGED)
            if self._orig_zoomed.get(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            self._orig_styles.pop(hwnd, None)
            self._orig_exstyles.pop(hwnd, None)
            self._orig_rects.pop(hwnd, None)
            self._orig_zoomed.pop(hwnd, None)
            self._parked.discard(hwnd)
        except Exception:
            pass

    def restore_now(self, hwnd):
        with self._lock:
            self._pending_restore.add(hwnd)

    def promote_now(self, hwnd):
        """Đưa NGAY cửa sổ vừa chọn lên MAIN (không chờ vòng lặp 100ms).

        Chỉ đụng tới cửa sổ MỚI + cửa sổ VỪA MẤT active. Trước đây hàm này
        đặt lại z-order + style cho cả 6 cửa sổ Unity (layered 1280x720) ngay
        trong nhịp click → DWM phải dựng lại toàn bộ, thấy rõ hiện tượng
        khựng mỗi lần đổi tab. Các acc còn lại đã ở đáy + click-through từ
        trước; vòng lặp arranger tự chỉnh nếu có cửa sổ bị lệch.
        """
        if win32gui is None or not hwnd:
            return
        mw = self.main_window
        try:
            if not win32gui.IsWindow(hwnd):
                return
            rect = mw.main_rect()
            if rect is None:
                return
            x, y = rect[0], rect[1]
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
            prev = self._active_last
            if prev == hwnd and not self._needs_place(hwnd, x, y):
                # Bấm lại đúng acc đang xem → chỉ cần bảo đảm nó nằm trên.
                win32gui.SetWindowPos(
                    hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                    win32con.SWP_NOACTIVATE)
            else:
                self._place_exact(hwnd, win32con.HWND_TOP, x, y)
                self._make_borderless(hwnd, click_through=False)
                if prev and prev != hwnd and win32gui.IsWindow(prev):
                    self._place_exact(prev, win32con.HWND_BOTTOM, x, y)
                    self._make_borderless(prev, click_through=True)
            self._active_last = hwnd
            self._parked.discard(hwnd)
        except Exception as e:
            logging.debug(f"[Arranger] promote_now: {e}")

    @staticmethod
    def _needs_place(hwnd, x, y):
        """True nếu cửa sổ lệch vị trí / sai cỡ client / chưa TOPMOST.

        Gọi SetWindowPos(HWND_TOPMOST) mỗi 100ms sẽ đẩy cửa sổ game lên
        ĐẦU dải topmost → che mất overlay (viền xanh + chữ chạy) của tool.
        """
        try:
            r = win32gui.GetWindowRect(hwnd)
            if (r[0], r[1]) != (x, y):
                return True
            ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if not (ex & win32con.WS_EX_TOPMOST):
                return True
            cw, ch = controller_for_hwnd(hwnd).client_size()
            return (cw, ch) != (GAME_FIXED_W, GAME_FIXED_H)
        except Exception:
            return True

    @staticmethod
    def _needs_place_bottom(hwnd, x, y):
        """True nếu cửa sổ phụ chưa đúng rect / vẫn còn TOPMOST.

        Gọi SetWindowPos(HWND_BOTTOM) mỗi 100ms cho mọi acc phụ làm Windows
        xếp lại z-order + repaint liên tục (dễ thấy chớp khi thao tác tay).
        Chỉ đặt lại khi thật sự lệch.
        """
        try:
            r = win32gui.GetWindowRect(hwnd)
            if (r[0], r[1]) != (x, y):
                return True
            ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if ex & win32con.WS_EX_TOPMOST:
                return True
            cw, ch = controller_for_hwnd(hwnd).client_size()
            return (cw, ch) != (GAME_FIXED_W, GAME_FIXED_H)
        except Exception:
            return True

    def _place_exact(self, hwnd, insert_after, x, y):
        """Đặt cửa sổ sao cho CLIENT đúng 1280x720 (bù sai số viền).

        HWND_TOP → dùng dải TOPMOST để cửa sổ game luôn nổi trên cửa sổ tool
        (Qt vẽ đè lên vùng game khi được kích hoạt).
        HWND_BOTTOM → giữ nguyên ở đáy z-order (acc phụ, bị MAIN che).
        """
        if insert_after == win32con.HWND_TOP:
            insert_after = win32con.HWND_TOPMOST
        flags = win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE
        try:
            win32gui.SetWindowPos(hwnd, insert_after, x, y,
                                  GAME_FIXED_W, GAME_FIXED_H, flags)
            for _ in range(2):
                cw, ch = controller_for_hwnd(hwnd).client_size()
                if (cw, ch) == (GAME_FIXED_W, GAME_FIXED_H):
                    break
                r = win32gui.GetWindowRect(hwnd)
                ww, wh = r[2] - r[0], r[3] - r[1]
                win32gui.SetWindowPos(
                    hwnd, insert_after, x, y,
                    ww + (GAME_FIXED_W - cw), wh + (GAME_FIXED_H - ch), flags)
        except Exception as e:
            logging.debug(f"[Arranger] place_exact: {e}")

    def _park_offscreen(self, hwnd):
        """Ẩn cửa sổ game (đẩy ra ngoài màn hình) mà vẫn render được.

        Đồng thời BỎ TOPMOST để cửa sổ game không thể nổi lên trên ứng dụng
        khác khi người dùng alt-tab (TOPMOST nằm ngoài màn hình vẫn có thể
        chớp lên trước trong lúc chuyển cửa sổ).
        """
        try:
            # Cửa sổ minimize -> PrintWindow chỉ trả ảnh 1x1 và bot không chụp
            # được màn hình. Bỏ minimize (không kích hoạt) rồi đẩy ra ngoài.
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
            elif hwnd in self._parked:
                # Game có thể tự kéo cửa sổ về desktop → kiểm tra lại thực tế,
                # nếu đã nằm trong màn hình thì đẩy ra lần nữa.
                try:
                    r = win32gui.GetWindowRect(hwnd)
                    if r[0] <= -19000 and r[1] <= -19000:
                        return
                except Exception:
                    return
            win32gui.SetWindowPos(
                hwnd, win32con.HWND_NOTOPMOST, -20000, -20000,
                GAME_FIXED_W, GAME_FIXED_H,
                win32con.SWP_NOACTIVATE)
            self._parked.add(hwnd)
        except Exception:
            pass

    def park_all_now(self):
        """Ẩn NGAY toàn bộ client (đẩy ra ngoài màn hình) khi mất focus tool."""
        if win32gui is None:
            return
        mw = self.main_window
        try:
            if getattr(mw, 'show_all_mode', False):
                return
            hwnds = mw.game_hwnds()
        except Exception:
            return
        with self._lock:
            for hwnd in hwnds:
                self._park_offscreen(hwnd)

    def run(self):
        if win32gui is None:
            logging.warning("[Arranger] Không import được win32 — dừng")
            return
        logging.info("[Arranger] started — dashboard MAIN + 3 SUB")

        while self._running:
            try:
                with self._lock:
                    pending = list(self._pending_restore)
                    self._pending_restore.clear()
                for hwnd in pending:
                    self._restore_window(hwnd)

                mw = self.main_window
                hwnds = mw.game_hwnds()
                if not mw.isVisible() or mw.isMinimized() or not hwnds:
                    for hwnd in hwnds:
                        self._park_offscreen(hwnd)
                    self._interruptible_sleep(0.1)
                    continue

                if mw.show_all_mode:
                    for hwnd in hwnds:
                        self._restore_window(hwnd)
                    self._interruptible_sleep(0.4)
                    continue

                alive = [h for h in hwnds if win32gui.IsWindow(h)]
                if not alive:
                    self._interruptible_sleep(0.1)
                    continue

                if not mw.game_area_visible():
                    for hwnd in alive:
                        self._park_offscreen(hwnd)
                    self._interruptible_sleep(0.1)
                    continue

                rect = mw.main_rect()
                if rect is None:
                    self._interruptible_sleep(0.1)
                    continue

                active = mw.active_hwnd
                if active not in alive:
                    active = alive[0]
                x, y = rect[0], rect[1]

                for hwnd in alive:
                    if win32gui.IsIconic(hwnd):
                        # KHÔNG dùng SW_RESTORE: nó kích hoạt cửa sổ game và
                        # giật focus khỏi tool khi người dùng vừa alt-tab về.
                        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)

                # MAIN đúng 1280x720, trên cùng + NHẬN chuột thật
                # Đang mở popup của tool: KHÔNG đụng z-order nữa, nếu không
                # SetWindowPos(HWND_TOPMOST) mỗi 100ms sẽ đẩy cửa sổ game
                # lên trên popup (popup bị che).
                modal = bool(getattr(mw, '_modal_popup', False))
                if not modal:
                    if self._needs_place(active, x, y):
                        self._place_exact(active, win32con.HWND_TOP, x, y)

                    # Các acc khác: giữ NGUYÊN 1280x720 tại CÙNG rect nhưng
                    # đẩy xuống ĐÁY z-order + click-through. Nhờ vậy:
                    #   - PrintWindow vẫn chụp được (cửa sổ nằm trong màn hình)
                    #   - PostMessage vẫn điều khiển được
                    #   - Không bao giờ nuốt click chuột của người dùng
                    #   - Không che MAIN (cùng rect, MAIN nằm trên)
                    for hwnd in alive:
                        if (hwnd != active
                                and self._needs_place_bottom(hwnd, x, y)):
                            self._place_exact(hwnd, win32con.HWND_BOTTOM, x, y)
                for hwnd in alive:
                    self._parked.discard(hwnd)

                # Chuẩn hoá kiểu cửa sổ SAU khi đã về đúng vị trí trên màn hình
                for hwnd in alive:
                    if hwnd not in self._ensured:
                        self._ensured.add(hwnd)
                        try:
                            controller_for_hwnd(hwnd).ensure_windowed()
                        except Exception:
                            pass
                    # Chỉ cửa sổ đang active nhận chuột; các acc khác
                    # click-through để click luôn rơi vào MAIN.
                    self._make_borderless(hwnd, click_through=(hwnd != active))
            except Exception as e:
                logging.debug(f"[Arranger] lỗi vòng lặp: {e}")

            if not self._interruptible_sleep(0.1):
                break

        for hwnd in list(self._orig_styles.keys()):
            self._restore_window(hwnd)
        logging.info("[Arranger] stopped")

    def stop(self):
        self._running = False


# ====================================================================
# THREAD MIRROR NỘI DUNG CỬA SỔ ACC PHỤ VÀO Ô SUB
# ====================================================================
class SubPreviewThread(QThread):
    """Chụp định kỳ cửa sổ các acc SUB để hiển thị trong ô SUB.

    Dùng PrintWindow (chỉ ĐỌC): không cần cửa sổ hiển thị, không đụng
    chuột, không giành focus, bot vẫn chạy bình thường.
    """

    frame_ready = pyqtSignal(int, object)   # hwnd, ảnh BGR đã thu nhỏ

    def __init__(self, window, interval=0.4, preview_w=640, parent=None):
        super().__init__(parent)
        self.window = window
        self.interval = float(interval)
        self.preview_w = int(preview_w)
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        while self._running:
            try:
                if not getattr(self.window, '_preview_on', False):
                    self.msleep(200)
                    continue
                subs = [h for h in list(self.window.sub_hwnds)
                        if win32gui is None or win32gui.IsWindow(h)]
                if not subs:
                    self.msleep(300)
                    continue
                for hwnd in subs:
                    if not self._running:
                        break
                    frame = controller_for_hwnd(hwnd)._capture_printwindow()
                    if frame is None or float(frame.mean()) <= 5.0:
                        continue
                    h, w = frame.shape[:2]
                    nh = max(1, int(h * self.preview_w / max(1, w)))
                    small = cv2.resize(frame, (self.preview_w, nh),
                                       interpolation=cv2.INTER_AREA)
                    self.frame_ready.emit(hwnd, small)
            except Exception as e:
                logging.debug(f"[SubPreview] lỗi vòng lặp: {e}")
            self.msleep(int(self.interval * 1000))


# ====================================================================
# QUÉT TÊN NHÂN VẬT SAU KHI QUÉT CỬA SỔ
# ====================================================================
class CharNameScanThread(QThread):
    """OCR tên nhân vật của từng cửa sổ ngay sau khi Quét.

    Trước đây tên chỉ được đọc khi bấm ▶ (trong PCAutoThread) nên bảng
    toàn hiện 0x… không biết acc nào là acc nào. Luồng này chạy nền, chỉ
    ĐỌC frame bằng PrintWindow — không click, không cướp focus.
    """

    name_ready = pyqtSignal(int, str)     # hwnd, tên nhân vật

    def __init__(self, hwnds, parent=None):
        super().__init__(parent)
        self.hwnds = [int(h) for h in hwnds]
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        tm = TeamManager()
        for hwnd in self.hwnds:
            if not self._running:
                return
            try:
                frame = controller_for_hwnd(hwnd)._capture_printwindow()
            except Exception:
                frame = None
            if frame is None or float(frame.mean()) <= 5.0:
                continue
            try:
                name = (tm.read_char_name(frame_bgr=frame) or "").strip()
            except Exception as e:
                logging.debug(f"[Scan] đọc tên 0x{hwnd:X} lỗi: {e}")
                continue
            if len(name) >= 2:
                self.name_ready.emit(hwnd, name)


# ====================================================================
# CHẶN CHUỘT TRÊN CỬA SỔ GAME ĐANG AUTO (port MouseBlockHookThread bản LD)
# ====================================================================
if wintypes is not None:
    class _MSLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("pt", wintypes.POINT),
            ("mouseData", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
        ]


class GameClickBlocker(QThread):
    """WH_MOUSE_LL — nuốt click rơi vào cửa sổ game đang auto.

    Tương đương MouseBlockHookThread của bản LDPlayer:
    - Hook chạy TRƯỚC khi Windows route click → chặn tuyệt đối.
    - Chỉ chặn 6 sự kiện nhấn chuột (trái/phải/giữa + double-click).
    - Click vào cửa sổ thuộc process tool (tool, overlay, nút) → cho qua.
    - KHÔNG di chuyển con trỏ, KHÔNG cướp focus → bot vẫn PostMessage bình
      thường, người dùng vẫn dùng chuột ở app khác.

    Callback phải trả về RẤT NHANH: chỉ check WindowFromPoint + set.
    """

    blocked_click = pyqtSignal(int)

    BLOCKED_EVENTS = (
        0x0201,   # WM_LBUTTONDOWN
        0x0203,   # WM_LBUTTONDBLCLK
        0x0204,   # WM_RBUTTONDOWN
        0x0206,   # WM_RBUTTONDBLCLK
        0x0207,   # WM_MBUTTONDOWN
        0x0209,   # WM_MBUTTONDBLCLK
    )

    def __init__(self, hwnds, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None
        self._hook_proc = None
        self._tid = 0
        self._hwnds = hwnds      # set[int] — dùng chung với MainWindow
        self._my_pid = os.getpid()

    def _call_next(self, nCode, wParam, lParam):
        try:
            return ctypes.windll.user32.CallNextHookEx(
                self._hook, nCode, wParam, lParam)
        except Exception:
            return 0

    def _belongs_to_tool(self, hwnd):
        try:
            h = int(hwnd)
            for _ in range(6):
                if not h:
                    return False
                _, pid = win32process.GetWindowThreadProcessId(h)
                if pid == self._my_pid:
                    return True
                h = win32gui.GetParent(h)
        except Exception:
            pass
        return False

    def _callback(self, nCode, wParam, lParam):
        if nCode < 0 or wParam not in self.BLOCKED_EVENTS:
            return self._call_next(nCode, wParam, lParam)
        if not self._hwnds:
            return self._call_next(nCode, wParam, lParam)
        try:
            info = ctypes.cast(
                lParam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
            top = win32gui.WindowFromPoint((info.pt.x, info.pt.y))
            if not top:
                return self._call_next(nCode, wParam, lParam)
            if self._belongs_to_tool(top):
                return self._call_next(nCode, wParam, lParam)
            root = int(win32gui.GetAncestor(top, 2) or top)
            if root in self._hwnds:
                try:
                    self.blocked_click.emit(root)
                except Exception:
                    pass
                return 1          # Windows không bao giờ thấy click này
        except Exception:
            pass
        return self._call_next(nCode, wParam, lParam)

    def run(self):
        if win32gui is None or wintypes is None:
            logging.warning("[MouseHook] Thiếu pywin32 — không chặn được click")
            return
        if not self._running:      # đã bị stop() trước khi thread kịp chạy
            return
        try:
            user32 = ctypes.windll.user32
            # Lưu thread id THẬT của hook để stop() post WM_QUIT đúng chỗ
            # (QThread.currentThreadId() trả về thread của người GỌI).
            self._tid = int(ctypes.windll.kernel32.GetCurrentThreadId())
            HOOKPROC = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
            self._hook_proc = HOOKPROC(self._callback)
            WH_MOUSE_LL = 14
            self._hook = user32.SetWindowsHookExW(
                WH_MOUSE_LL, self._hook_proc, None, 0)
            if not self._hook:
                logging.error(
                    f"[MouseHook] SetWindowsHookEx fail, err="
                    f"{ctypes.get_last_error()}")
                return
            logging.info("[MouseHook] ✅ Đã cài hook chặn click vùng game auto")
        except Exception as e:
            logging.error(f"[MouseHook] Lỗi cài hook: {e}")
            return

        try:
            msg = wintypes.MSG()
            while self._running:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret == 0 or ret == -1:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            logging.warning(f"[MouseHook] Message loop lỗi: {e}")

        try:
            if self._hook:
                user32.UnhookWindowsHookEx(self._hook)
                self._hook = None
        except Exception:
            pass
        logging.info("[MouseHook] ⏹ Đã gỡ hook chặn click")

    def stop(self):
        self._running = False
        if not self._tid:
            return
        try:
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(
                    self._tid, 0x0012, 0, 0)   # WM_QUIT
        except Exception:
            pass


class ForegroundWatcher(QThread):
    """SetWinEventHook(EVENT_SYSTEM_FOREGROUND) — báo NGAY khi đổi cửa sổ.

    Dùng để ẩn overlay tức thời khi người dùng alt-tab sang app khác, thay vì
    chờ timer 150ms + debounce 0.8s (overlay TOPMOST sẽ nổi lơ lửng trên app).
    """

    foreground_changed = pyqtSignal(int)

    EVENT_SYSTEM_FOREGROUND = 0x0003
    WINEVENT_OUTOFCONTEXT = 0x0000
    WINEVENT_SKIPOWNPROCESS = 0x0002

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None
        self._proc = None
        self._tid = 0

    def _callback(self, hook, event, hwnd, id_object, id_child,
                  id_thread, ms_time):
        try:
            if event == self.EVENT_SYSTEM_FOREGROUND and hwnd:
                self.foreground_changed.emit(int(hwnd))
        except Exception:
            pass

    def run(self):
        if win32gui is None or wintypes is None:
            return
        if not self._running:
            return
        try:
            self._tid = int(ctypes.windll.kernel32.GetCurrentThreadId())
            WINPROC = ctypes.WINFUNCTYPE(
                None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
            self._proc = WINPROC(self._callback)
            # Handle 64-bit: khai báo restype/argtypes, nếu không ctypes cắt
            # HWINEVENTHOOK về int 32-bit và UnhookWinEvent sẽ thất bại.
            u32 = ctypes.windll.user32
            u32.SetWinEventHook.restype = ctypes.c_void_p
            u32.SetWinEventHook.argtypes = [
                wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE,
                WINPROC, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
            self._hook = u32.SetWinEventHook(
                self.EVENT_SYSTEM_FOREGROUND, self.EVENT_SYSTEM_FOREGROUND,
                0, self._proc, 0, 0,
                self.WINEVENT_OUTOFCONTEXT | self.WINEVENT_SKIPOWNPROCESS)
            if not self._hook:
                logging.warning("[Foreground] SetWinEventHook fail")
                return
            logging.info("[Foreground] ✅ Theo dõi đổi cửa sổ (ẩn overlay ngay)")
        except Exception as e:
            logging.warning(f"[Foreground] Lỗi cài hook: {e}")
            return
        try:
            user32 = ctypes.windll.user32
            msg = wintypes.MSG()
            while self._running:
                r = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            logging.warning(f"[Foreground] Message loop lỗi: {e}")
        try:
            if self._hook:
                u32 = ctypes.windll.user32
                u32.UnhookWinEvent.argtypes = [ctypes.c_void_p]
                u32.UnhookWinEvent(self._hook)
                self._hook = None
        except Exception:
            pass

    def stop(self):
        self._running = False
        if not self._tid:
            return
        try:
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(
                    self._tid, 0x0012, 0, 0)   # WM_QUIT
        except Exception:
            pass


# ====================================================================
# SESSION / VERSION CHECKER (port từ bản LD)
# ====================================================================
class SessionCheckerThread(QThread):
    session_kicked = pyqtSignal(str, str)

    def __init__(self, username, token, parent=None):
        super().__init__(parent)
        self.username = username
        self.token = token
        self.is_running = True
        try:
            from config import SESSION_CHECK_INTERVAL
            self.CHECK_INTERVAL = float(SESSION_CHECK_INTERVAL)
        except Exception:
            self.CHECK_INTERVAL = 180.0

    def stop(self):
        self.is_running = False

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running:
                return False
            time.sleep(1.0)
        return True

    def run(self):
        logging.info(f"[Session] check mỗi {self.CHECK_INTERVAL}s "
                     f"cho user='{self.username}'")
        while self.is_running:
            if not self._interruptible_sleep(self.CHECK_INTERVAL):
                break
            if not self.is_running:
                break
            try:
                from api_client import check_tool_session
                result = check_tool_session(self.username, self.token)
                if not result.get('valid', True):
                    logging.warning(
                        f"[Session] BỊ KICK — reason={result.get('reason')}")
                    self.session_kicked.emit(
                        result.get('reason', 'KICKED'), 'KICKED')
                    return
            except Exception as e:
                logging.warning(f"[Session] check error: {e}")
        logging.info("[Session] dừng")


class VersionCheckThread(QThread):
    force_update_signal = pyqtSignal(str, str)

    def __init__(self, current_version):
        super().__init__()
        self.current_version = current_version
        self.is_running = True

    def run(self):
        for _ in range(180):
            if not self.is_running:
                return
            time.sleep(1)
        while self.is_running:
            from api_client import check_app_version
            res = check_app_version(self.current_version)
            if res.get('status') == 'UPDATE_REQUIRED':
                self.force_update_signal.emit(res['msg'], res['url'])
                return
            for _ in range(300):
                if not self.is_running:
                    return
                time.sleep(1)

    def stop(self):
        self.is_running = False


# ====================================================================
# CỬA SỔ CHÍNH
# ====================================================================
class MainWindow(QMainWindow):
    def __init__(self, is_admin=True, username="admin", password="",
                 tool_session_token="", end_date=None, days_left=0):
        super().__init__()
        self.is_admin = bool(is_admin)
        self.username = str(username or "")
        self.password = str(password or "")
        self.tool_session_token = str(tool_session_token or "")
        # ── license: ngày kết thúc + số ngày còn lại (server trả lúc login) ──
        self.license_end_date = end_date
        self.license_days_left = days_left or 0
        self._license_day_shown = None

        self.setWindowTitle(f"{APP_TITLE} v{APP_VERSION} — Bản PC (Client)")
        # Không dùng title bar hệ thống: không có nút Restore/Maximize,
        # không kéo di chuyển được — chỉ điều khiển bằng thanh công cụ.
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setMinimumSize(1150, 760)
        try:
            from resource_helper import resource_path
            icon_path = resource_path("icon.ico")
            if os.path.exists(icon_path):
                self.setWindowIcon(QIcon(icon_path))
        except Exception:
            pass
        self.apply_dark_theme()

        # ── cửa sổ game ──
        self.windows = []
        self.main_hwnd = None
        self.sub_hwnds = []
        self.active_hwnd = None
        self.show_all_mode = False
        self._modal_popup = False      # popup của tool đang mở (giữ client)
        self._fallback_mode = False
        self.selected_hwnd = None
        self._start_time = time.time()
        self._resolution_warned = set()

        # ── bot ──
        self.bots = {}                 # hwnd -> PCAutoThread
        self.idle_guards = {}          # hwnd -> IdleGuardThread (canh P5/P6)
        self.emu_hwnd = {}             # emu_id -> hwnd
        self._start_queue_tail = 0.0
        self._stopping_all = False
        self._stop_pending = set()

        # ── chặn chuột vùng game đang auto (WH_MOUSE_LL, port bản LD) ──
        self._block_hwnds = set()      # hwnd đang auto (bot chạy, không pause)
        self._click_blocker = None
        self._block_toast_at = {}      # hwnd -> lần cuối báo "đã chặn click"
        self._name_scan = None         # CharNameScanThread đang chạy

        # ── widget theo hwnd ──
        self.table_radios = {}
        self.row_of_hwnd = {}
        self.table_play_buttons = {}
        self.table_stop_buttons = {}
        self.table_pause_buttons = {}
        self.table_sell_buttons = {}
        self.heal_checks = {}
        self.team_checks = {}
        self.cycle_spins = {}
        self.account_healing = {}      # hwnd -> bool
        self.account_invite = {}       # hwnd -> bool
        self.account_cycles = {}       # hwnd -> int
        self.account_team_group = {}   # hwnd -> int
        self.account_sync = {}         # hwnd -> bool
        self.account_names = {}        # hwnd -> tên nhân vật
        self.account_gold = {}         # hwnd -> vàng hiện tại
        self.account_train = {}        # hwnd -> bool đang train
        self.account_selling = {}      # hwnd -> bool đang bán
        self.account_money_earned = {} # hwnd -> tổng vàng kiếm được
        self.account_money_history = {}
        self.account_start_times = {}
        self.money_summary = {}        # hwnd -> {total, cycles, deltas}

        self.radio_group = QButtonGroup(self)
        self.radio_group.setExclusive(True)
        self.radio_group.buttonClicked.connect(self._on_radio_clicked)

        # ── license / session / version ──
        self._license_thread = None
        self._license_bridge = None
        self._session_thread = None
        self._ver_thread = None
        self._logout_in_progress = False

        self.init_ui()
        self._setup_logging()

        self.arranger = PCWindowArranger(self)
        self.arranger.start()

        # Mirror giao diện game của các acc SUB vào ô SUB (game PC không co
        # nhỏ được nên không nhét cửa sổ thật vào ô được).
        self._preview_on = False
        self._preview_thread = SubPreviewThread(self)
        self._preview_thread.frame_ready.connect(self._on_sub_frame)
        self._preview_thread.start()
        self._preview_flag_timer = QTimer(self)
        self._preview_flag_timer.timeout.connect(self._update_preview_flag)
        self._preview_flag_timer.start(500)

        # Ẩn overlay tức thời khi alt-tab sang app khác (WinEvent, ~0ms)
        self._fg_watcher = ForegroundWatcher(self)
        self._fg_watcher.foreground_changed.connect(self._on_foreground_event)
        self._fg_watcher.start()

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start(1000)

        # ⭐ Overlay bám cửa sổ game — chỉ hiện khi acc đang auto
        self.overlay = None
        self._overlay_fg_lost_at = 0.0
        self._overlay_geom = None
        self._overlay_timer = QTimer(self)
        self._overlay_timer.timeout.connect(self._update_overlay)
        self._overlay_timer.start(150)

        self._auto_scan_timer = QTimer(self)
        self._auto_scan_timer.timeout.connect(self._auto_rescan)
        self._auto_scan_timer.start(3000)

        self.start_version_checker()
        self.scan_windows()

    # ----------------------------------------------------------
    def apply_dark_theme(self):
        self.setStyleSheet(DARK_QSS)

    def _auto_rescan(self):
        if win32gui is None:
            self._auto_scan_timer.stop()
            return
        if not self.windows:
            self.scan_windows()
            return
        self._prune_dead_windows()
        # Tự thêm cửa sổ mới (client vừa mở lại) — chỉ khi KHÔNG có bot chạy
        # và không ở chế độ Hiện All, tránh làm xáo trộn phiên đang auto.
        if self.bots or self.show_all_mode or self._fallback_mode:
            return
        try:
            live = {w["hwnd"] for w in get_controller().list_windows()
                    if w["is_game"]}
        except Exception:
            return
        # Chỉ quét lại khi có cửa sổ MỚI. Cửa sổ đã chết do _prune_dead_windows
        # dọn, nên không cần quét lại chỉ vì lần liệt kê này thiếu 1 cửa sổ.
        known = {w["hwnd"] for w in self.windows}
        if live - known:
            self.scan_windows()

    def _prune_dead_windows(self):
        """Bỏ các dòng của cửa sổ game đã đóng (client thoát / crash).

        Bảng nhân vật chỉ được vẽ lại khi bấm Quét, nên nếu người dùng đóng
        bớt client thì các dòng cũ vẫn nằm đó như "tab ma". Dọn mỗi 3 giây.
        """
        dead = [w for w in self.windows if not win32gui.IsWindow(w["hwnd"])]
        if not dead:
            return
        dead_hwnds = {w["hwnd"] for w in dead}
        for hwnd in dead_hwnds:
            bot = self.bots.pop(hwnd, None)
            if bot is not None:
                try:
                    bot.stop()
                except Exception:
                    pass
            self.account_train.pop(hwnd, None)
            self.account_selling.pop(hwnd, None)
            self.account_start_times.pop(hwnd, None)
            self.emu_hwnd.pop(emu_id_for_hwnd(hwnd), None)
            self._block_toast_at.pop(hwnd, None)

        self.windows = [w for w in self.windows if w["hwnd"] not in dead_hwnds]
        alive = [w["hwnd"] for w in self.windows]
        if self.active_hwnd in dead_hwnds or self.active_hwnd not in alive:
            self.active_hwnd = alive[0] if alive else None
        if self.selected_hwnd in dead_hwnds or self.selected_hwnd not in alive:
            self.selected_hwnd = self.active_hwnd
        self.main_hwnd = self.active_hwnd
        self.sub_hwnds = [h for h in alive if h != self.active_hwnd]

        ordered = sorted(self.windows,
                         key=lambda x: (-(x["w"] * x["h"]), x["hwnd"]))
        self._populate_table(ordered)
        self._rebuild_win_combo()
        self._rebuild_chart_combo()
        self._refresh_slot_labels()
        self._sync_click_block()
        self.append_log(
            "🧹 Đã bỏ {} cửa sổ đã đóng: {}".format(
                len(dead_hwnds),
                ", ".join(f"0x{h:X}" for h in sorted(dead_hwnds))),
            "WARNING")

    # ----------------------------------------------------------
    # CHẶN CHUỘT VÙNG GAME AUTO
    # ----------------------------------------------------------
    def _desired_block_hwnds(self):
        """Cửa sổ cần chặn click: MAIN khi acc của nó đang auto (không pause)."""
        hwnd = self.active_hwnd
        bot = self.bots.get(hwnd) if hwnd is not None else None
        if bot is None or getattr(bot, "is_paused", False):
            return set()
        try:
            if win32gui is None or not win32gui.IsWindow(hwnd):
                return set()
        except Exception:
            return set()
        return {int(hwnd)}

    def _sync_click_block(self):
        """Cập nhật cửa sổ bị chặn chuột + bật/tắt hook.

        Chỉ chặn cửa sổ ĐANG HIỂN THỊ (MAIN). Các cửa sổ còn lại nằm cùng
        rect nhưng đã click-through (WS_EX_TRANSPARENT) nên không nhận click
        của người dùng.
        """
        active = self._desired_block_hwnds()
        had = bool(self._block_hwnds)
        # Sửa TẠI CHỖ: thread hook đang giữ tham chiếu tới set này.
        self._block_hwnds.clear()
        self._block_hwnds.update(active)
        if active and not had:
            self._start_click_blocker()
        elif not active and had:
            self._stop_click_blocker()

    def _start_click_blocker(self):
        if win32gui is None:
            return
        if (self._click_blocker is not None
                and self._click_blocker.isRunning()):
            return
        self._click_blocker = None
        try:
            self._click_blocker = GameClickBlocker(self._block_hwnds, self)
            self._click_blocker.blocked_click.connect(self._on_game_click_blocked)
            self._click_blocker.start()
        except Exception as e:
            logging.warning(f"[MouseHook] Không khởi động được: {e}")
            self._click_blocker = None

    def _stop_click_blocker(self):
        blocker = self._click_blocker
        if blocker is None:
            return
        self._click_blocker = None
        try:
            blocker.stop()
            if not blocker.wait(500):
                blocker.terminate()
                blocker.wait(200)
        except Exception:
            pass

    def _on_game_click_blocked(self, hwnd):
        """Hook đã nuốt 1 click trên cửa sổ đang auto (chạy ở main thread)."""
        now = time.time()
        if now - self._block_toast_at.get(hwnd, 0) < 5.0:
            return
        self._block_toast_at[hwnd] = now
        self.append_progress(
            f"🔒 0x{self._short_id(hwnd)} đang auto — đã chặn click "
            f"(bấm ⏸ Pause nếu muốn thao tác tay)")

    # ----------------------------------------------------------
    # UI
    # ----------------------------------------------------------
    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        self._root_layout = QVBoxLayout(central)
        root = self._root_layout
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        # ── Khối tool (top bar + bảng + tabs) — dùng chung cho 2 kiểu layout ──
        self.tool_root = QWidget()
        tl = QVBoxLayout(self.tool_root)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        tl.addWidget(self.create_top_control_bar())
        tl.addWidget(self.create_character_table())
        tl.addWidget(self.create_tabs(), stretch=1)

        self.compact_mode = False
        self.panel_window = None

        # ── Layout chuẩn: GAME 3/4 bên TRÁI | tool 1/4 bên PHẢI ──
        #   Bên trong khu game: MAIN chiếm 75% trên (đúng 1280x720 tuyệt đối)
        #   + dải 3 SUB chia đều 25% dưới (cửa sổ co theo ô, click vẫn scale).
        self._dashboard_splitter = QSplitter(Qt.Horizontal)
        self._dashboard_splitter.setChildrenCollapsible(False)

        self.game_panel = QWidget()
        self.game_panel.setStyleSheet("background-color:#05050a;")
        self.game_panel.setMinimumWidth(GAME_FIXED_W)
        self.game_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        gp = QVBoxLayout(self.game_panel)
        gp.setContentsMargins(0, 0, 0, 0)
        gp.setSpacing(2)

        self.main_slot = GameSlot(
            "MAIN — chọn acc ở bảng bên phải để đưa lên đây")
        self.main_slot.setMinimumSize(GAME_FIXED_W, GAME_FIXED_H)
        gp.addWidget(self.main_slot, stretch=3)
        self.lbl_placeholder = self.main_slot.lbl

        self.sub_strip = QWidget()
        sh = QHBoxLayout(self.sub_strip)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(2)
        self.sub_slots = []
        for _i in range(3):
            slot = GameSlot(f"SUB {_i + 1}")
            slot.setMinimumHeight(80)
            slot.setToolTip(
                "Chỉ hiển thị acc phụ.\n"
                "Chuyển acc bằng radio ở cột [Tab] của bảng nhân vật.")
            sh.addWidget(slot, 1)
            self.sub_slots.append(slot)
        gp.addWidget(self.sub_strip, stretch=1)

        self._dashboard_splitter.addWidget(self.game_panel)
        self._dashboard_splitter.setStretchFactor(0, 3)
        self._dashboard_splitter.addWidget(self.tool_root)
        self._dashboard_splitter.setStretchFactor(1, 1)

        root.addWidget(self._dashboard_splitter, stretch=1)

        # Áp layout NGAY (trước show) để cửa sổ frameless mở thẳng maximized/
        # fullscreen, không chớp qua kích thước mặc định.
        self._setup_layout_mode()

    # ----------------------------------------------------------
    # LAYOUT: chuẩn (side-by-side) hoặc thu gọn (panel nổi)
    # ----------------------------------------------------------
    def _setup_layout_mode(self):
        """Màn hình hẹp (< 1280 + panel) → panel tool thành cửa sổ nổi.

        Cửa sổ game vẫn luôn đúng 1280x720 tuyệt đối; chỉ cách bố trí
        panel thay đổi để không phải co nhỏ game. Dùng màn hình chứa tool
        (không phải luôn màn hình chính) để chia layout đúng máy.
        """
        scr = self.screen() or QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else None
        if (avail is not None and
                (avail.width() < GAME_FIXED_W + PANEL_MIN_W + 40
                 or avail.height() < GAME_FIXED_H + 140)):
            self._enter_compact_mode(avail)
            return
        self.showMaximized()
        QTimer.singleShot(400, self._apply_panel_ratio)

    def _apply_panel_ratio(self):
        if self.compact_mode:
            return
        total = self._dashboard_splitter.width()
        if total <= 0:
            return
        tool_w = max(PANEL_MIN_W, int(total * PANEL_RATIO))
        tool_w = min(tool_w, max(PANEL_MIN_W, total - GAME_FIXED_W))
        self._dashboard_splitter.setSizes([max(1, total - tool_w), tool_w])

    def _enter_compact_mode(self, avail):
        self.compact_mode = True
        # Bỏ khối tool ra khỏi splitter → chuyển sang cửa sổ nổi bên phải
        self.tool_root.setParent(None)
        self.game_panel.setParent(None)
        self._dashboard_splitter.setParent(None)
        self._dashboard_splitter.hide()
        # Màn hình hẹp: chỉ đủ chỗ cho main 1280x720 → ẩn dải sub
        self.sub_strip.setVisible(False)
        self.main_slot.setMinimumSize(0, 0)
        self.game_panel.setMinimumWidth(0)
        # Toàn bộ cửa sổ = đúng khu game 1280x720, không margin
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)
        self._root_layout.addWidget(self.game_panel, stretch=1)

        self.panel_window = FloatingToolPanel(self.tool_root)
        self.panel_window.show()
        self._place_panel_window(avail)

        self.setMinimumSize(0, 0)
        if not (self.windowFlags() & Qt.FramelessWindowHint):
            self.setWindowFlag(Qt.FramelessWindowHint, True)
        # Fullscreen để khung game đúng 1280x720 tại (0,0), không bị taskbar che
        self.showFullScreen()
        logging.info(
            f"[Layout] Màn hình {avail.width()}x{avail.height()} → chế độ "
            f"THU GỌN: game full 1280x720, panel tool nổi bên phải "
            f"(bấm ◀ để thu về {FloatingToolPanel.COLLAPSED_W}px).")
        if avail.width() < GAME_FIXED_W or avail.height() < GAME_FIXED_H:
            logging.warning(
                f"[Layout] Màn hình nhỏ hơn 1280x720 — cửa sổ game sẽ bị "
                f"cắt bớt. Cần độ phân giải tối thiểu 1280x720.")

    def _place_panel_window(self, avail=None):
        pw = self.panel_window
        if pw is None:
            return
        if avail is None:
            scr = QApplication.primaryScreen()
            avail = scr.availableGeometry() if scr is not None else None
        if avail is None:
            return
        w = max(PANEL_MIN_W, min(avail.width() - 60, int(avail.width() * 0.33)))
        pw._normal_w = w
        pw.resize(w, avail.height())
        pw.move(avail.right() - w + 1, avail.top())


    def game_hwnds(self):
        seen, out = set(), []
        for h in ([self.main_hwnd] + list(self.sub_hwnds)):
            if h and h not in seen:
                seen.add(h)
                out.append(h)
        return out

    def _slot_rect(self, widget):
        """Rect vật lý (screen px) của 1 widget, đã nhân devicePixelRatio."""
        try:
            if widget is None or not widget.isVisible():
                return None
            tl = widget.mapToGlobal(widget.rect().topLeft())
            try:
                dpr = float(widget.devicePixelRatioF())
            except Exception:
                dpr = 1.0
            if dpr <= 0:
                dpr = 1.0
            return (int(round(tl.x() * dpr)), int(round(tl.y() * dpr)),
                    int(round(widget.width() * dpr)),
                    int(round(widget.height() * dpr)))
        except Exception as e:
            logging.debug(f"[Dashboard] slot_rect: {e}")
            return None

    def main_rect(self):
        """Rect để đặt cửa sổ MAIN — luôn đúng 1280x720, căn giữa ô main."""
        area = self._slot_rect(self.game_panel if self.compact_mode
                               else self.main_slot)
        if area is None:
            return None
        x, y, aw, ah = area
        off_x = max(0, (aw - GAME_FIXED_W) // 2)
        off_y = max(0, (ah - GAME_FIXED_H) // 2)
        return (x + off_x, y + off_y, GAME_FIXED_W, GAME_FIXED_H)

    def game_rect(self):
        """Giữ tên cũ: rect của cửa sổ MAIN (1:1 tuyệt đối)."""
        return self.main_rect()

    def game_area_visible(self):
        """True nếu khu game nên hiển thị (tool đang dùng, không bị ẩn).

        Ẩn khi: tool minimize, hoặc người dùng chuyển sang ứng dụng KHÁC
        (alt-tab / click cửa sổ app khác).

        Cửa sổ game nằm trong ô game của tool nên vẫn tính là "đang dùng
        tool". Trước đây chỗ này loại trừ cửa sổ game → mỗi lần click vào
        nhân vật (foreground = cửa sổ game) arranger tưởng người dùng đã
        rời tool và đẩy client ra ngoài màn hình → màn hình chớp liên tục
        khi thao tác tay.

        Popup của chính tool (tổng kết vàng cuối chu kì…) cũng tính là
        "đang dùng": client phải hiển thị CÙNG popup, không bị đẩy ra
        ngoài màn hình.
        """
        if not self.isVisible() or self.isMinimized():
            return False
        if self.show_all_mode:
            return False
        return self._fg_matches_windows()

    # ----------------------------------------------------------
    def create_top_control_bar(self):
        bar = QFrame()
        bar.setObjectName("topBar")
        outer = QVBoxLayout(bar)
        outer.setContentsMargins(6, 4, 6, 4)
        outer.setSpacing(4)

        # Hàng 1: tiêu đề + tài khoản
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(6)
        self.lbl_title = QLabel(
            f"<b>{APP_TITLE}</b> "
            f"<span style='color:#4CAF50;'>v{APP_VERSION}</span>")
        self.lbl_title.setObjectName("title")
        self.lbl_title.setToolTip(f"{APP_TITLE} v{APP_VERSION} — Bản PC Client")
        self.lbl_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row1.addWidget(self.lbl_title, stretch=1)

        role = "👑" if self.is_admin else "👤"
        self.lbl_user_info = QLabel(f"{role} <b>{self.username}</b>")
        self.lbl_user_info.setObjectName("badge")
        row1.addWidget(self.lbl_user_info)

        self.btn_logout = QPushButton("🚪")
        self.btn_logout.setObjectName("btnLogout")
        self.btn_logout.setToolTip("Đăng xuất")
        self.btn_logout.setMaximumWidth(34)
        self.btn_logout.clicked.connect(self._on_logout_clicked)
        row1.addWidget(self.btn_logout)

        self.btn_min = QPushButton("—")
        self.btn_min.setObjectName("btnMin")
        self.btn_min.setToolTip("Thu nhỏ tool xuống taskbar")
        self.btn_min.setMaximumWidth(30)
        self.btn_min.clicked.connect(self.showMinimized)
        row1.addWidget(self.btn_min)

        self.btn_exit = QPushButton("✕")
        self.btn_exit.setObjectName("btnExit")
        self.btn_exit.setToolTip("Thoát tool")
        self.btn_exit.setMaximumWidth(30)
        self.btn_exit.clicked.connect(self.close)
        row1.addWidget(self.btn_exit)
        outer.addLayout(row1)

        # Hàng 2: trạng thái + thao tác
        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(6)
        self.lbl_running_count = QLabel("🎮 0 acc")
        row2.addWidget(self.lbl_running_count)

        self.lbl_usage_time = QLabel("⏱️ 00:00:00")
        self.lbl_usage_time.setObjectName("timer")
        row2.addWidget(self.lbl_usage_time)
        row2.addStretch(1)

        self.btn_refresh = QPushButton("🔍 Quét")
        self.btn_refresh.setToolTip("Quét cửa sổ game (mỗi cửa sổ = 1 acc)")
        self.btn_refresh.clicked.connect(self.scan_windows)
        row2.addWidget(self.btn_refresh)

        self.btn_stop_all = QPushButton("⏹ Dừng")
        self.btn_stop_all.setObjectName("btnStop")
        self.btn_stop_all.setToolTip("Dừng tất cả acc đang auto")
        self.btn_stop_all.clicked.connect(self.stop_all_bots)
        row2.addWidget(self.btn_stop_all)
        outer.addLayout(row2)

        # Hàng 3: hạn license — còn bao nhiêu ngày + ngày kết thúc
        self.lbl_license = QLabel("")
        self.lbl_license.setStyleSheet("font-size:12px; padding:0 2px;")
        outer.addWidget(self.lbl_license)
        self._refresh_license_label()
        return bar

    # ----------------------------------------------------------
    def create_character_table(self):
        box = QGroupBox("🎮 Bảng nhân vật (mỗi cửa sổ game = 1 acc)")
        v = QVBoxLayout(box)
        v.setContentsMargins(4, 4, 4, 4)

        self.table = QTableWidget(0, len(TABLE_COLS))
        self.table.setHorizontalHeaderLabels(TABLE_COLS)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Fixed)
        hdr.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        hdr.setMinimumSectionSize(22)
        # Header chữ nhỏ + padding hẹp để "Trị liệu" / "Tổ đội" hiện đủ chữ
        hdr.setStyleSheet(
            "QHeaderView::section { font-size:10px; padding:1px 2px; }")
        for col, w in [(COL_TAB, 24), (COL_GOLD, 50), (COL_CYCLE, 36),
                       (COL_STATUS, 118), (COL_TRAIN, 46), (COL_ACTION, 46)]:
            self.table.setColumnWidth(col, w)
        # 2 cột tick: co theo nội dung header để không bị cắt chữ
        hdr.setSectionResizeMode(COL_HEAL, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(COL_TEAM, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setAlternatingRowColors(True)
        # Không cho chọn dòng: chỉ radio ở cột [Tab] mới đổi acc. Bấm vào
        # bất kỳ ô nào khác trên dòng (Tên, Vàng, Chu kì…) không đổi tab.
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        # Không cần kéo ngang: mọi nút luôn hiển thị trong 1/4 màn hình
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setWordWrap(False)
        self.table.setMaximumHeight(240)

        # ⭐ Nút cuộn gắn ở mép phải bảng (▲ trên, ▼ dưới): bấm là cuộn, không
        # cần lăn chuột — wheel trong vùng tool dễ lọt sang cửa sổ game MAIN.
        self.btn_scroll_up = QToolButton()
        self.btn_scroll_up.setText("▲")
        self.btn_scroll_up.setToolTip("Cuộn bảng nhân vật lên (giữ để cuộn tiếp)")
        self.btn_scroll_up.setFixedSize(22, 20)
        self.btn_scroll_up.setAutoRepeat(True)
        self.btn_scroll_up.setAutoRepeatDelay(400)
        self.btn_scroll_up.setAutoRepeatInterval(70)
        self.btn_scroll_up.clicked.connect(lambda: self._scroll_table(-1))
        self.btn_scroll_down = QToolButton()
        self.btn_scroll_down.setText("▼")
        self.btn_scroll_down.setToolTip("Cuộn bảng nhân vật xuống (giữ để cuộn tiếp)")
        self.btn_scroll_down.setFixedSize(22, 20)
        self.btn_scroll_down.setAutoRepeat(True)
        self.btn_scroll_down.setAutoRepeatDelay(400)
        self.btn_scroll_down.setAutoRepeatInterval(70)
        self.btn_scroll_down.clicked.connect(lambda: self._scroll_table(1))

        table_row = QHBoxLayout()
        table_row.setContentsMargins(0, 0, 0, 0)
        table_row.setSpacing(2)
        table_row.addWidget(self.table, 1)
        # Cột nút cao đúng bằng bảng → ▲ ở mép trên, ▼ ở mép dưới của bảng
        side_w = QWidget()
        side_w.setMaximumHeight(self.table.maximumHeight())
        side = QVBoxLayout(side_w)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(0)
        side.addWidget(self.btn_scroll_up)
        side.addStretch(1)
        side.addWidget(self.btn_scroll_down)
        table_row.addWidget(side_w)
        v.addLayout(table_row)

        # ── Thanh đồng bộ cho acc đang chọn (thay 2 cột Sync/Team) ──
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 2, 0, 0)
        bar.setSpacing(6)
        self.chk_sync = QCheckBox("Đồng bộ")
        self.chk_sync.setToolTip(
            "Đồng bộ Trị liệu / Chu kì / Tổ đội sang các acc cùng nhóm "
            "(chỉ áp dụng cho acc đang chọn)")
        self.chk_sync.stateChanged.connect(self._on_sync_changed)
        bar.addWidget(self.chk_sync)
        bar.addWidget(QLabel("Nhóm:"))
        self.cb_group = QComboBox()
        self.cb_group.addItems(["—", "Nhóm 1", "Nhóm 2", "Nhóm 3"])
        self.cb_group.setMaximumWidth(96)
        self.cb_group.currentIndexChanged.connect(self._on_team_group_changed)
        bar.addWidget(self.cb_group)
        bar.addStretch()
        v.addLayout(bar)

        sb = self.table.verticalScrollBar()
        sb.valueChanged.connect(self._update_scroll_buttons)
        sb.rangeChanged.connect(self._update_scroll_buttons)
        self._update_scroll_buttons()
        return box

    # ----------------------------------------------------------
    def _scroll_table(self, direction):
        """Cuộn bảng nhân vật đúng 1 dòng, không đụng tới cửa sổ game."""
        if getattr(self, 'table', None) is None:
            return
        sb = self.table.verticalScrollBar()
        step = 1
        if self.table.verticalScrollMode() == QAbstractItemView.ScrollPerPixel:
            step = self.table.verticalHeader().defaultSectionSize() or 30
        sb.setValue(sb.value() + direction * step)

    def _update_scroll_buttons(self, *_):
        if getattr(self, 'btn_scroll_up', None) is None:
            return
        sb = self.table.verticalScrollBar()
        self.btn_scroll_up.setEnabled(sb.value() > sb.minimum())
        self.btn_scroll_down.setEnabled(sb.value() < sb.maximum())

    # ----------------------------------------------------------
    def create_tabs(self):
        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self.create_tab_main_activity(),
                               "🎯 Hoạt động chính")
        self.tab_widget.addTab(self.create_tab_chart(), "📈 Biểu đồ Vàng")
        self.tab_widget.addTab(self.create_tab_system(), "⚙️ Hệ thống")
        return self.tab_widget

    def create_tab_main_activity(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        cfg = QGroupBox("⚙️ Cấu hình chuỗi Auto")
        g = QGridLayout(cfg)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(6)

        # ⭐ Mode cố định "Tại bãi" (giống bản LD) — bỏ toàn bộ cấu hình
        # map/bãi/lệnh @GOTO thừa; Trị liệu / Chu kì / Tổ đội chỉnh ở bảng.
        lbl_mode = QLabel("Tại bãi")
        lbl_mode.setStyleSheet(
            "color:#22C55E; font-weight:bold; font-size:13px;"
            "background-color:#14532D; padding:5px 12px; border-radius:4px;"
            "border:1px solid #22C55E;")
        lbl_mode.setMaximumWidth(120)
        g.addWidget(QLabel("🎯 Mode:"), 0, 0)
        g.addWidget(lbl_mode, 0, 1)

        self.cb_config_win = QComboBox()
        self.cb_config_win.currentIndexChanged.connect(self._on_config_win_changed)
        g.addWidget(QLabel("🎮 Cửa sổ:"), 0, 2)
        g.addWidget(self.cb_config_win, 0, 3)

        self.lbl_hint = QLabel(
            "<span style='color:#94A3B8;'>"
            "※ Mode 'Tại bãi' — nhân vật đã ở bãi, chạy cày ngay. "
            "Trị liệu / Chu kì / Tổ đội chỉnh trực tiếp trong bảng ở trên."
            "</span>")
        self.lbl_hint.setWordWrap(True)
        g.addWidget(self.lbl_hint, 1, 0, 1, 4)

        lay.addWidget(cfg)

        prog = QGroupBox("📋 Tiến trình hoạt động")
        pv = QVBoxLayout(prog)
        pv.setContentsMargins(4, 4, 4, 4)
        self.user_log_box = QPlainTextEdit()
        self.user_log_box.setReadOnly(True)
        self.user_log_box.setMaximumHeight(120)
        self.user_log_box.setMaximumBlockCount(600)
        self.user_log_box.setStyleSheet(
            "background-color:#0f172a; color:#93c5fd; border:1px solid #1E40AF;"
            "border-radius:5px; font-family:Consolas,monospace; font-size:12px;")
        pv.addWidget(self.user_log_box)
        lay.addWidget(prog)

        # Nhật ký kỹ thuật chỉ dành cho Admin — user thường ẩn hẳn để panel
        # gọn và không lộ chi tiết toạ độ/phase.
        self.log_box = None
        if self.is_admin:
            log = QGroupBox("📜 Nhật ký chi tiết (Admin)")
            lv = QVBoxLayout(log)
            lv.setContentsMargins(4, 4, 4, 4)
            self.log_box = QPlainTextEdit()
            self.log_box.setReadOnly(True)
            self.log_box.setMaximumBlockCount(2000)
            self.log_box.setStyleSheet(
                "background-color:#0a0f0a; color:#22C55E;"
                "border:1px solid #2f6f4f; border-radius:5px;"
                "font-family:Consolas,monospace; font-size:12px;")
            lv.addWidget(self.log_box)
            lay.addWidget(log, stretch=1)
        else:
            lay.addStretch(1)
        return w

    def create_tab_chart(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)

        top = QHBoxLayout()
        top.addWidget(QLabel("<b>📈 Acc:</b>"))
        self.cb_chart = QComboBox()
        self.cb_chart.setMinimumWidth(120)
        self.cb_chart.currentIndexChanged.connect(self._on_chart_changed)
        top.addWidget(self.cb_chart, stretch=1)
        lay.addLayout(top)

        self.chart_widget = LineChartWidget()
        lay.addWidget(self.chart_widget, stretch=1)

        stats = QGroupBox("📊 Thông số cày vàng")
        sv = QVBoxLayout(stats)
        self.lbl_stats = QLabel("")
        self.lbl_stats.setTextFormat(Qt.RichText)
        self.lbl_stats.setStyleSheet("font-size:13px; color:#D4D4D8; padding:8px;")
        sv.addWidget(self.lbl_stats)
        lay.addWidget(stats)
        return w

    def create_tab_system(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        info = QGroupBox("🖥️ Thông tin hệ thống")
        iv = QVBoxLayout(info)
        self.lbl_sysinfo = QLabel("")
        self.lbl_sysinfo.setTextFormat(Qt.RichText)
        self.lbl_sysinfo.setWordWrap(True)
        self.lbl_sysinfo.setStyleSheet("color:#D4D4D8; font-size:12px;")
        iv.addWidget(self.lbl_sysinfo)
        lay.addWidget(info)

        tools = QGroupBox("🔧 Công cụ kiểm tra")
        tv = QVBoxLayout(tools)

        btn_hook = QPushButton("🧪 Test hook Frida")
        btn_hook.clicked.connect(self._test_hook)
        tv.addWidget(btn_hook)

        btn_cap = QPushButton("📸 Test chụp màn hình")
        btn_cap.clicked.connect(self._test_capture)
        tv.addWidget(btn_cap)

        btn_reg = QPushButton("📐 Đọc registry độ phân giải")
        btn_reg.clicked.connect(self._read_resolution_info)
        tv.addWidget(btn_reg)

        btn_restore = QPushButton("↩️ Trả cửa sổ về vị trí gốc")
        btn_restore.clicked.connect(self._restore_windows_now)
        tv.addWidget(btn_restore)
        lay.addWidget(tools)

        note = QLabel(
            "Bản PC không dùng ADB/LDPlayer. Cửa sổ game được điều khiển bằng "
            "PostMessage + hook GetCursorPos (Frida) nên chuột thật KHÔNG bị chiếm. "
            "Mọi cửa sổ luôn ở 1280x720 để tọa độ tuyệt đối 1:1.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#888; font-size:12px;")
        lay.addWidget(note)
        lay.addStretch(1)
        self._refresh_sysinfo()
        return w

    # ----------------------------------------------------------
    def _center_widget(self, w):
        c = QWidget()
        l = QHBoxLayout(c)
        l.setContentsMargins(0, 0, 0, 0)
        l.setAlignment(Qt.AlignCenter)
        l.addWidget(w)
        return c

    def _short_id(self, hwnd):
        # Hiển thị ĐẦY ĐỦ handle: cắt 16 bit làm 2 cửa sổ khác nhau
        # (0x1604CC và 0x604CC) cùng hiện "04CC" → trùng tên acc.
        return f"{int(hwnd):X}"

    def _acc_label(self, hwnd):
        name = self.account_names.get(hwnd) or ""
        base = f"0x{self._short_id(hwnd)}"
        return f"{name} ({base})" if name else base

    def _hwnd_for_emu(self, emu_id):
        return self.emu_hwnd.get(emu_id)

    # ----------------------------------------------------------
    def _setup_logging(self):
        handler = _GuiLogHandler(self)
        handler.setFormatter(logging.Formatter("%H:%M:%S %(levelname)s %(message)s"))
        root = logging.getLogger()
        root.addHandler(handler)
        if root.level > logging.INFO or root.level == logging.NOTSET:
            root.setLevel(logging.INFO)

    def append_log(self, text, level="INFO"):
        color = "#22C55E"
        if level == "WARNING":
            color = "#F59E0B"
        elif level in ("ERROR", "CRITICAL"):
            color = "#EF4444"
        elif level == "ACTION":
            color = "#38BDF8"
        html = f"<span style='color:{color};'>[{level}]</span> {text}"
        if getattr(self, 'log_box', None) is None:
            return
        try:
            self.log_box.appendHtml(html)
            sb = self.log_box.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    def append_progress(self, text, is_step=False):
        color = "#FBBF24" if is_step else "#93C5FD"
        try:
            self.user_log_box.appendHtml(
                f"<span style='color:{color};'>{text}</span>")
            sb = self.user_log_box.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    # ----------------------------------------------------------
    # QUÉT CỬA SỔ
    # ----------------------------------------------------------
    def scan_windows(self):
        self.show_all_mode = False
        ctrl = get_controller()
        try:
            all_wins = ctrl.list_windows()
        except Exception as e:
            self.append_log(f"Quét cửa sổ thất bại: {e}", "ERROR")
            return

        game_wins = [w for w in all_wins if w["is_game"]]
        if game_wins:
            wins = game_wins
            self._fallback_mode = False
        else:
            # Không nhận diện được client game → chỉ liệt kê cửa sổ CÓ THỂ là
            # game; loại hẳn app desktop (Edge/VS Code/cmd/Explorer…) để bảng
            # nhân vật không sinh dòng rác khi đã tắt hết client.
            wins = [w for w in all_wins
                    if not ctrl.is_non_game_window(w.get("title"),
                                                   w.get("exe"))]
            self._fallback_mode = bool(wins)

        if all_wins:
            preview = " | ".join(w["title"][:24] for w in all_wins[:8])
            self.append_log(f"Ứng viên ({len(all_wins)}): {preview}")

        # Lần quét này có thể không thấy 1 cửa sổ (client đang nạp map /
        # minimize / đang đổi độ phân giải). Không được xoá nó khỏi bảng,
        # nếu không "2 tab" sẽ tụt còn 1 và acc đó mất khỏi arranger/bot.
        if not self._fallback_mode:
            seen = {w["hwnd"] for w in wins}
            kept = []
            for w in self.windows:
                h = w["hwnd"]
                if h in seen or not win32gui.IsWindow(h):
                    continue
                kept.append(w)
                seen.add(h)
            if kept:
                wins = wins + kept
                self.append_log(
                    "Giữ lại cửa sổ đã biết (lần quét này không thấy): "
                    + ", ".join(f"0x{w['hwnd']:X}" for w in kept), "WARNING")

        self.windows = wins
        if not wins:
            self.main_hwnd = None
            self.sub_hwnds = []
            self.active_hwnd = None
            self.lbl_placeholder.setVisible(True)
            self._populate_table([])
            self._rebuild_win_combo()
            self._rebuild_chart_combo()
            self.append_log(
                "Không thấy cửa sổ game nào — hãy mở game trước"
                + (f" (đã bỏ qua {len(all_wins)} cửa sổ app khác)."
                   if all_wins else "."),
                "WARNING")
            self._stop_all_idle_guards()
            return

        self.lbl_placeholder.setVisible(False)
        ordered = sorted(wins, key=lambda x: (-(x["w"] * x["h"]), x["hwnd"]))
        hwnds = [w["hwnd"] for w in ordered]
        logging.info("[Scan] %d cửa sổ game: %s", len(hwnds),
                     ", ".join(f"0x{h:X}" for h in hwnds))

        if self._fallback_mode:
            if self.active_hwnd not in hwnds:
                self.main_hwnd = None
                self.sub_hwnds = []
                self.active_hwnd = None
            self.append_log(
                "Không tự nhận diện được tên game — liệt kê tất cả cửa sổ. "
                "Chọn đúng cửa sổ game ở cột [Tab] để đưa vào KHU VỰC GAME.",
                "WARNING")
        else:
            if self.active_hwnd not in hwnds:
                self.active_hwnd = hwnds[0]
            self.main_hwnd = self.active_hwnd
            self.sub_hwnds = [h for h in hwnds if h != self.active_hwnd]
            if self.selected_hwnd is None:
                self.selected_hwnd = self.active_hwnd

            try:
                ctrl = controller_for_hwnd(self.active_hwnd)
                cw, ch = ctrl.client_size()
                if ((cw, ch) != (GAME_FIXED_W, GAME_FIXED_H)
                        and self.active_hwnd not in self._resolution_warned):
                    self._resolution_warned.add(self.active_hwnd)
                    if ctrl.write_resolution(GAME_FIXED_W, GAME_FIXED_H):
                        self.append_log(
                            f"Game đang {cw}x{ch} — đã ghi registry "
                            f"1280x720, cần restart game 1 lần.", "WARNING")
            except Exception:
                pass

        self._update_capture_mode()
        self._populate_table(ordered)
        self._rebuild_win_combo()
        self._rebuild_chart_combo()
        self._refresh_sysinfo()
        main_txt = (f"0x{self.active_hwnd:X}" if self.active_hwnd
                    else "(chưa chọn)")
        self.append_log(
            f"Quét thấy {len(wins)} cửa sổ. Đang hiển thị: {main_txt} "
            f"({len(self.game_hwnds())} cửa sổ: 1 MAIN + "
            f"{min(3, max(0, len(self.game_hwnds()) - 1))} SUB).")
        self._refresh_slot_labels()
        self._sync_click_block()
        self._sync_idle_guards()
        self._scan_char_names(hwnds)

    def _update_capture_mode(self):
        hwnds = self.game_hwnds()
        multi = len(hwnds) > 1
        for h in hwnds:
            try:
                controller_for_hwnd(h).allow_screen_fallback = not multi
            except Exception:
                pass

    # ----------------------------------------------------------
    # GUARD P5/P6 CHO ACC CHƯA BẤM PLAY
    # ----------------------------------------------------------
    def _sync_idle_guards(self):
        """Bật canh P5/P6 cho mọi cửa sổ game chưa chạy bot."""
        if getattr(self, '_fallback_mode', False):
            # Không nhận diện được cửa sổ game → tuyệt đối không click mù
            self._stop_all_idle_guards()
            return
        try:
            hwnds = self.game_hwnds()
        except Exception:
            return
        for hwnd in list(self.idle_guards.keys()):
            alive = hwnd in hwnds
            if alive and win32gui is not None:
                try:
                    alive = bool(win32gui.IsWindow(hwnd))
                except Exception:
                    alive = False
            if not alive:
                self._stop_idle_guard(hwnd)

        n = len(hwnds)
        interval = 5.0 if n <= 4 else (7.0 if n <= 8 else 10.0)
        for hwnd in hwnds:
            if hwnd in self.idle_guards:
                continue
            if win32gui is not None:
                try:
                    if not win32gui.IsWindow(hwnd):
                        continue
                except Exception:
                    continue
            try:
                g = IdleGuardThread(
                    hwnd, loop_interval=interval,
                    is_busy_fn=lambda h=hwnd: self._row_busy(h))
                g.log.connect(self._on_guard_log)
                self.idle_guards[hwnd] = g
                g.start()
                self.append_log(
                    f"🛡️ Canh P5/P6 cho 0x{self._short_id(hwnd)} "
                    f"(acc chưa chạy auto)")
            except Exception as e:
                logging.warning(f"[Guard] không tạo được 0x{hwnd:X}: {e}")

    def _stop_idle_guard(self, hwnd):
        g = self.idle_guards.pop(hwnd, None)
        if g is None:
            return
        try:
            g.stop()
            if not g.wait(800):
                g.terminate()
                g.wait(500)
        except Exception:
            pass

    def _stop_all_idle_guards(self):
        for hwnd in list(self.idle_guards.keys()):
            self._stop_idle_guard(hwnd)

    def _on_guard_log(self, t, level, msg):
        self.append_log(f"[{t}] {msg}", level)

    def _restore_windows_now(self):
        for hwnd in self.game_hwnds():
            try:
                self.arranger.restore_now(hwnd)
            except Exception:
                pass

    def _set_active(self, hwnd):
        """Chuyển cửa sổ hiển thị (swap). Mọi cửa sổ vẫn giữ 1280x720."""
        if hwnd is None:
            return
        # Radio/table/combo có thể bắn lại cùng hwnd (vd. bảng vừa dựng lại);
        # bỏ qua phần cập nhật trạng thái nhưng VẪN đưa cửa sổ lên trên ngay
        # (có thể nó đang bị cửa sổ khác che sau khi người dùng thao tác khác).
        if (not self._fallback_mode
                and hwnd == self.active_hwnd and hwnd == self.main_hwnd):
            self._promote_active_now(hwnd)
            return
        old_list = set(self.game_hwnds())
        if self._fallback_mode:
            new_list = [hwnd]
        else:
            new_list = [w["hwnd"] for w in self.windows]
            if hwnd not in new_list:
                new_list = [hwnd]
        self.active_hwnd = hwnd
        self.main_hwnd = hwnd
        self.sub_hwnds = [h for h in new_list if h != hwnd]
        self.selected_hwnd = hwnd
        for h in old_list - set(self.game_hwnds()):
            try:
                self.arranger.restore_now(h)
            except Exception:
                pass
        self._update_capture_mode()
        self._sync_config_win()
        radio = self.table_radios.get(hwnd)
        if radio:
            radio.setChecked(True)
        self.lbl_placeholder.setVisible(False)
        title = ""
        for w in self.windows:
            if w["hwnd"] == hwnd:
                title = w["title"]
                break
        self.append_log(
            f"Đang hiển thị 0x{hwnd:X} '{title[:32]}' — 1280x720, tọa độ 1:1.",
            "ACTION")
        self._refresh_sync_bar()
        self._refresh_slot_labels()
        self._sync_click_block()
        self._overlay_raised_at = 0.0   # swap acc → đưa overlay lên lại ngay
        # Đổi cửa sổ NGAY trong nhịp bấm chuột, không đợi arranger (100ms).
        self._promote_active_now(hwnd)
        logging.info("[Active] hiển thị 0x%X", int(hwnd))

    def _promote_active_now(self, hwnd):
        arr = getattr(self, 'arranger', None)
        if arr is None:
            return
        try:
            arr.promote_now(hwnd)
        except Exception as e:
            logging.debug(f"[Active] promote: {e}")

    def _refresh_slot_labels(self):
        """Ghi tên acc + trạng thái vào thẻ MAIN/SUB (SUB chỉ để bấm đổi)."""
        if not hasattr(self, 'sub_slots'):
            return
        main_txt = "MAIN — chưa có cửa sổ game"
        if self.active_hwnd:
            main_txt = f"MAIN — {self._acc_label(self.active_hwnd)}"
        self.lbl_placeholder.setText(main_txt)
        # Luôn hiện: cửa sổ game (topmost) che mất khi đang hiển thị, còn khi
        # game bị ẩn tạm thì vẫn thấy tên acc thay vì ô trống.
        self.lbl_placeholder.setVisible(True)
        subs = [h for h in self.game_hwnds() if h != self.active_hwnd]
        for i, slot in enumerate(self.sub_slots):
            if i < len(subs):
                hwnd = subs[i]
                slot.slot_hwnd = hwnd
                if slot.preview_hwnd not in (None, hwnd):
                    slot.clear_preview()
                slot.lbl.setText(
                    f"SUB {i + 1} — {self._acc_label(hwnd)}\n"
                    f"{self._slot_state_text(hwnd)}")
                slot._relayout()
            else:
                slot.slot_hwnd = None
                slot.clear_preview()
                slot.lbl.setText(f"SUB {i + 1}")

    def _update_preview_flag(self):
        """Bật/tắt mirror ô SUB theo trạng thái tool (tiết kiệm CPU)."""
        slots = getattr(self, 'sub_slots', None) or []
        strip_ok = getattr(self, 'sub_strip', None) is not None \
            and self.sub_strip.isVisible()
        self._preview_on = bool(slots and strip_ok and self.isVisible()
                                and not self.isMinimized()
                                and not self.show_all_mode
                                and self._fg_matches_windows())

    def _on_sub_frame(self, hwnd, frame):
        slot = None
        for s in self.sub_slots:
            if s.slot_hwnd == hwnd:
                slot = s
                break
        if slot is None:
            return
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            img = QImage(rgb.data, w, h, int(rgb.strides[0]),
                         QImage.Format_RGB888).copy()
            slot.set_preview(hwnd, QPixmap.fromImage(img))
        except Exception:
            pass

    def _slot_state_text(self, hwnd):
        bot = self.bots.get(hwnd)
        if bot is not None and getattr(bot, 'is_paused', False):
            return "⏸ Tạm dừng"
        if bot is not None:
            return "⏱️ Đang chạy"
        return "⏹ Chưa chạy"

    def _slot_name(self, hwnd):
        hwnds = self.game_hwnds()
        if not hwnds:
            return "—"
        if hwnd == hwnds[0]:
            return "Main"
        try:
            return f"Sub{hwnds.index(hwnd)}"
        except ValueError:
            return "—"

    # ----------------------------------------------------------
    def _populate_table(self, wins):
        # Dựng lại bảng phải chặn tín hiệu: các widget (radio, spin, check)
        # phát tín hiệu trong lúc dựng lại sẽ tự đổi cửa sổ MAIN.
        self.table.blockSignals(True)
        # Lưu trạng thái cũ để không mất cấu hình khi quét lại
        old = {}
        for hwnd in list(self.cycle_spins.keys()):
            try:
                old[hwnd] = {
                    'cycle': self.cycle_spins[hwnd].value(),
                    'heal': self.heal_checks[hwnd].isChecked(),
                    'team': self.team_checks[hwnd].isChecked(),
                }
            except Exception:
                pass

        for b in list(self.radio_group.buttons()):
            self.radio_group.removeButton(b)
        self.table.setRowCount(0)
        self.table_radios.clear()
        self.row_of_hwnd.clear()
        self.table_play_buttons.clear()
        self.table_stop_buttons.clear()
        self.table_pause_buttons.clear()
        self.table_sell_buttons.clear()
        self.heal_checks.clear()
        self.team_checks.clear()
        self.cycle_spins.clear()

        for w in wins:
            r = self.table.rowCount()
            self.table.insertRow(r)
            hwnd = w["hwnd"]
            self.row_of_hwnd[hwnd] = r
            self.emu_hwnd[emu_id_for_hwnd(hwnd)] = hwnd
            prev = old.get(hwnd, {})

            # COL_TAB: Tab
            radio = QRadioButton()
            radio.setProperty("hwnd", hwnd)
            self.radio_group.addButton(radio)
            self.table.setCellWidget(r, COL_TAB, self._center_widget(radio))
            self.table_radios[hwnd] = radio

            # COL_NAME: Tên (kèm ID trong tooltip — bỏ cột ID cho gọn)
            name_item = QTableWidgetItem(
                self.account_names.get(hwnd) or f"0x{self._short_id(hwnd)}")
            name_item.setToolTip(
                f"0x{self._short_id(hwnd)} — {w['title']}")
            self.table.setItem(r, COL_NAME, name_item)

            # COL_GOLD: số vàng trong ví hiện tại (game)
            earned = self.account_money_earned.get(hwnd, 0)
            cur_gold = self.account_gold.get(hwnd)
            if cur_gold is not None:
                gold = QTableWidgetItem(_fmt_vang(cur_gold))
                gold.setForeground(QColor("#FBBF24"))
                tip = f"Ví hiện tại: {format_money(cur_gold)}"
            else:
                gold = QTableWidgetItem("—")
                gold.setForeground(QColor("#9CA3AF"))
                tip = "Ví: chưa đọc được"
            if earned:
                tip += f"\nTổng kiếm được: {format_money(earned)}"
            gold.setToolTip(tip)
            self.table.setItem(r, COL_GOLD, gold)

            # COL_HEAL: Trị liệu
            heal = QCheckBox()
            heal.setChecked(prev.get('heal', True))
            heal.setToolTip(
                "Tick = bật Trị liệu (P4 đi đường vòng qua NPC Trị liệu).\n"
                "Áp dụng ngay cho acc đang chạy (từ chu kỳ kế tiếp).")
            heal.stateChanged.connect(
                lambda st, h=hwnd: self._on_healing_changed(h, st))
            self.table.setCellWidget(r, COL_HEAL, self._center_widget(heal))
            self.heal_checks[hwnd] = heal
            self.account_healing[hwnd] = heal.isChecked()

            # COL_CYCLE: Chu kì
            spin = QSpinBox()
            spin.setRange(MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES)
            spin.setValue(prev.get('cycle',
                                   self.account_cycles.get(
                                       hwnd, DEFAULT_CYCLE_MINUTES)))
            spin.setButtonSymbols(QSpinBox.NoButtons)
            spin.valueChanged.connect(
                lambda val, h=hwnd: self._on_cycle_changed(h, val))
            self.table.setCellWidget(r, COL_CYCLE, spin)
            self.cycle_spins[hwnd] = spin
            self.account_cycles[hwnd] = spin.value()

            # COL_TEAM: Tổ đội
            team = QCheckBox()
            team.setChecked(prev.get('team', False))
            team.setToolTip(
                "Tick = tự mời Tổ Đội khi train (kiểm tra mỗi 20-60s).\n"
                "Áp dụng ngay cho acc đang chạy (không cần bật lại bot).")
            team.stateChanged.connect(
                lambda st, h=hwnd: self._on_team_invite_changed(h, st))
            self.table.setCellWidget(r, COL_TEAM, self._center_widget(team))
            self.team_checks[hwnd] = team
            self.account_invite[hwnd] = team.isChecked()

            # COL_STATUS
            running = hwnd in self.bots and self.bots[hwnd].isRunning()
            status = QTableWidgetItem(
                "⏱️ Đang chạy" if running else "Chưa Bật Auto")
            status.setForeground(QColor("#F59E0B" if running else "#9CA3AF"))
            self.table.setItem(r, COL_STATUS, status)

            # COL_TRAIN: pause + sell
            train_w = QWidget()
            train_l = QHBoxLayout(train_w)
            train_l.setContentsMargins(0, 0, 0, 0)
            train_l.setSpacing(2)
            btn_pause = QPushButton("⏸")
            btn_pause.setFixedSize(21, 22)
            btn_pause.setStyleSheet(DISABLED_BTN_STYLE)
            btn_pause.setEnabled(False)
            btn_pause.clicked.connect(
                lambda _, h=hwnd: self._toggle_pause_auto(h))
            btn_sell = QPushButton("💰")
            btn_sell.setFixedSize(21, 22)
            btn_sell.setStyleSheet(DISABLED_BTN_STYLE)
            btn_sell.setEnabled(False)
            btn_sell.clicked.connect(
                lambda _, h=hwnd: self._trigger_force_sell(h))
            train_l.addWidget(btn_pause)
            train_l.addWidget(btn_sell)
            self.table.setCellWidget(r, COL_TRAIN, train_w)
            self.table_pause_buttons[hwnd] = btn_pause
            self.table_sell_buttons[hwnd] = btn_sell

            # COL_ACTION: play + stop
            act_w = QWidget()
            act_l = QHBoxLayout(act_w)
            act_l.setContentsMargins(0, 0, 0, 0)
            act_l.setSpacing(2)
            btn_play = QPushButton("▶")
            btn_play.setFixedSize(21, 22)
            btn_play.setStyleSheet(
                DISABLED_BTN_STYLE if running else PLAY_ENABLED_STYLE)
            btn_play.setEnabled(not running)
            btn_play.clicked.connect(
                lambda _, h=hwnd: self._start_auto_worker(h))
            btn_stop = QPushButton("■")
            btn_stop.setFixedSize(21, 22)
            btn_stop.setStyleSheet(
                STOP_ENABLED_STYLE if running else DISABLED_BTN_STYLE)
            btn_stop.setEnabled(running)
            btn_stop.clicked.connect(
                lambda _, h=hwnd: self._stop_auto_worker(h))
            act_l.addWidget(btn_play)
            act_l.addWidget(btn_stop)
            self.table.setCellWidget(r, COL_ACTION, act_w)
            self.table_play_buttons[hwnd] = btn_play
            self.table_stop_buttons[hwnd] = btn_stop

        if self.selected_hwnd in self.table_radios:
            self.table_radios[self.selected_hwnd].setChecked(True)
        self.table.blockSignals(False)
        self._refresh_all_rows()
        self._refresh_sync_bar()

    def _rebuild_win_combo(self):
        self.cb_config_win.blockSignals(True)
        self.cb_config_win.clear()
        for w in self.windows:
            label = (f"{self._slot_name(w['hwnd'])} — {w['title'][:18]} "
                     f"(0x{w['hwnd']:X})")
            self.cb_config_win.addItem(label, w["hwnd"])
        if self.selected_hwnd:
            for i in range(self.cb_config_win.count()):
                if self.cb_config_win.itemData(i) == self.selected_hwnd:
                    self.cb_config_win.setCurrentIndex(i)
                    break
        self.cb_config_win.blockSignals(False)

    def _rebuild_chart_combo(self):
        self.cb_chart.blockSignals(True)
        self.cb_chart.clear()
        for w in self.windows:
            self.cb_chart.addItem(self._acc_label(w["hwnd"]), w["hwnd"])
        self.cb_chart.blockSignals(False)
        if self.cb_chart.count():
            self._on_chart_changed(self.cb_chart.currentIndex())

    def _sync_config_win(self):
        if self.selected_hwnd is None:
            return
        self.cb_config_win.blockSignals(True)
        for i in range(self.cb_config_win.count()):
            if self.cb_config_win.itemData(i) == self.selected_hwnd:
                self.cb_config_win.setCurrentIndex(i)
                break
        self.cb_config_win.blockSignals(False)

    # ----------------------------------------------------------
    # CHỌN CỬA SỔ
    # ----------------------------------------------------------
    def _on_radio_clicked(self, btn):
        hwnd = btn.property("hwnd")
        if hwnd is None:
            return
        self._set_active(hwnd)

    def _on_config_win_changed(self, idx):
        if idx < 0:
            return
        hwnd = self.cb_config_win.itemData(idx)
        if hwnd:
            self._set_active(hwnd)

    # ----------------------------------------------------------
    # CẬP NHẬT ĐỊNH KỲ
    # ----------------------------------------------------------
    def _update_clock(self):
        sec = int(time.time() - self._start_time)
        self.lbl_usage_time.setText(
            f"⏱️ {sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}")
        running = sum(1 for b in self.bots.values() if b.isRunning())
        self.lbl_running_count.setText(f"🎮 {running} acc")
        self._update_overlay_marquee()
        # Tự phục hồi hook chặn chuột: QThread.start() là bất đồng bộ nên lần
        # sync ngay sau start có thể thấy bot "chưa chạy" và gỡ hook oan.
        cur = next(iter(self._block_hwnds), None)
        want = next(iter(self._desired_block_hwnds()), None)
        if cur != want:
            self._sync_click_block()
        # Qua ngày mới → đếm lại số ngày license còn lại
        today = date.today()
        if today != self._license_day_shown:
            self._license_day_shown = today
            self._refresh_license_label()

    # ----------------------------------------------------------
    # OVERLAY TRÊN CỬA SỔ GAME (chỉ khi acc đang auto)
    # ----------------------------------------------------------
    def _fg_matches_windows(self, fg=None, include_game=True):
        """Foreground có thuộc tool (và game) không — so theo ROOT ancestor.

        Windows có thể trả về cửa sổ CHILD của game (Unity render window)
        hoặc của Qt; so trực tiếp hwnd sẽ trượt → overlay hide/show liên
        tục (nhấp nháy). Quy về root rồi so.

        include_game=False → KHÔNG tính cửa sổ game là "đang dùng tool"
        (dùng cho việc hiện/ẩn client: click vào client thì client phải
        ẩn đi, không nổi lên trên app khác).
        """
        if win32gui is None:
            return True
        try:
            if fg is None:
                fg = win32gui.GetForegroundWindow()
            if not fg:
                return True
            root = int(win32gui.GetAncestor(int(fg), win32con.GA_ROOT) or fg)
        except Exception:
            return True
        ours = set()

        def _add(h):
            try:
                h = int(h)
            except Exception:
                return
            try:
                ours.add(int(win32gui.GetAncestor(h, win32con.GA_ROOT) or h))
            except Exception:
                ours.add(h)

        for w in (self, getattr(self, "panel_window", None),
                  getattr(self, "overlay", None)):
            if w is None:
                continue
            try:
                _add(w.winId())
            except Exception:
                pass
        if include_game:
            for h in self.game_hwnds():
                _add(h)
        if root in ours:
            return True
        # Popup của chính tool (QMessageBox tổng kết vàng, menu ngữ cảnh,
        # tooltip…) là cửa sổ top-level riêng, không nằm trong danh sách
        # hwnd ở trên. Nếu không nhận ra, arranger tưởng người dùng alt-tab
        # sang app khác và đẩy cửa sổ game ra ngoài màn hình → client biến
        # mất ngay khi popup hoàn tất chu kì hiện lên.
        try:
            _, pid = win32process.GetWindowThreadProcessId(root)
            if int(pid) == os.getpid():
                return True
        except Exception:
            pass
        return False

    def _ui_is_foreground(self):
        """True nếu foreground là tool / panel / overlay (KHÔNG tính game).

        Dùng cho overlay: khi người dùng chuyển sang app khác (Qoder, Chrome…)
        overlay phải ẩn NGAY, nếu không nó là cửa sổ TOPMOST sẽ nổi lơ lửng
        trên app đó (lỗi "overlay hiện ra bên ngoài").
        """
        return self._fg_matches_windows(include_game=False)

    def _hide_overlay_now(self):
        overlay = getattr(self, 'overlay', None)
        if overlay is not None and overlay.isVisible():
            overlay.hide()

    def _on_foreground_event(self, fg_hwnd):
        """WinEvent báo đổi foreground → ẩn/hiện overlay TỨC THỜI.

        Cửa sổ game vẫn tính là thuộc tool: click vào nhân vật để thao tác
        tay không được đẩy client ra ngoài màn hình (gây chớp màn hình).
        """
        if fg_hwnd and not self._fg_matches_windows(fg_hwnd, include_game=True):
            # App khác (Qoder/Chrome/...) vừa được focus: ẩn overlay + client
            # ngay, không chờ vòng lặp arranger (100ms).
            self._overlay_fg_lost_at = time.time()
            self._hide_overlay_now()
            self._park_clients_now()
            return
        self._overlay_fg_lost_at = 0.0
        self._overlay_raised_at = 0.0   # buộc raise lại ngay khi vào game
        self._update_overlay()

    def _update_overlay(self):
        hwnd = self.active_hwnd
        overlay = getattr(self, 'overlay', None)
        bot = self.bots.get(hwnd) if hwnd is not None else None
        now = time.time()

        # Mất foreground: nếu foreground là 1 cửa sổ CỤ THỂ của app khác thì
        # ẩn NGAY (yêu cầu "gần như tức thời"). Chỉ giữ hysteresis ~120ms
        # cho trường hợp foreground rỗng (đang chuyển tiếp giữa 2 cửa sổ).
        # Tính cả cửa sổ game: đang thao tác nhân vật thì overlay vẫn phải
        # hiện (không ẩn/hiện liên tục gây nháy).
        fg_ok = self._fg_matches_windows(include_game=True)
        if fg_ok:
            self._overlay_fg_lost_at = 0.0
            fg_lost_long = False
        else:
            try:
                fg_hwnd = int(win32gui.GetForegroundWindow()) if win32gui else 0
            except Exception:
                fg_hwnd = 0
            if fg_hwnd:
                self._overlay_fg_lost_at = now
                fg_lost_long = True
            else:
                if not getattr(self, '_overlay_fg_lost_at', 0.0):
                    self._overlay_fg_lost_at = now
                fg_lost_long = (now - self._overlay_fg_lost_at) >= 0.12

        if (hwnd is None or self.isMinimized() or not self.isVisible()
                or self.show_all_mode
                or bot is None or not bot.isRunning()
                or getattr(bot, "is_paused", False)
                or fg_lost_long):
            if overlay is not None and overlay.isVisible():
                overlay.hide()
            return

        rect = self.game_rect()
        if rect is None:
            return
        try:
            dpr = float(self.game_panel.devicePixelRatioF()) or 1.0
        except Exception:
            dpr = 1.0
        if overlay is None:
            self.overlay = GameOverlay()
            overlay = self.overlay
        geom = (int(round(rect[0] / dpr)), int(round(rect[1] / dpr)),
                int(round(GAME_FIXED_W / dpr)), int(round(GAME_FIXED_H / dpr)))
        moved = geom != getattr(self, '_overlay_geom', None)
        if moved:
            overlay.setGeometry(*geom)
            self._overlay_geom = geom
        if not overlay.isVisible():
            overlay.show()
            moved = True
        # Cửa sổ game được arranger đẩy TOPMOST liên tục nên có thể nằm TRÊN
        # overlay. Nháy màn hình là do raise_() quá dày (150ms) → chỉ raise
        # khi vừa show/đổi vị trí, còn lại raise định kỳ thưa (0.6s).
        if moved:
            overlay.raise_()
            self._overlay_raised_at = time.time()
        elif time.time() - getattr(self, '_overlay_raised_at', 0.0) >= 0.6:
            overlay.raise_()
            self._overlay_raised_at = time.time()

    def _update_overlay_marquee(self):
        overlay = getattr(self, 'overlay', None)
        if overlay is None or not overlay.isVisible():
            return
        hwnd = self.active_hwnd
        if hwnd is None:
            return
        name = self.account_names.get(hwnd) or self._acc_label(hwnd)
        earned = int(self.account_money_earned.get(hwnd, 0))
        start = self.account_start_times.get(hwnd)
        elapsed = int(time.time() - start) if start else 0
        avg = int(earned / elapsed * 3600) if elapsed > 0 and earned > 0 else 0
        hh, mm, ss = elapsed // 3600, (elapsed % 3600) // 60, elapsed % 60
        overlay.lbl_marquee.setText(
            f"🔥 {name}   |   💰 Vàng kiếm được: {_fmt_vang(earned)}   |   "
            f"📈 TB 1h: {_fmt_vang(avg)}   |   ⏱️ {hh:02d}:{mm:02d}:{ss:02d}   🔥"
            f"            ")
        row = self.row_of_hwnd.get(hwnd, -1)
        status = self.table.item(row, COL_STATUS) if row >= 0 else None
        if status is not None:
            overlay.lbl_status.setText(f"🔄 ĐANG AUTO — {status.text()}")

    # ----------------------------------------------------------
    # Ô BẢNG: CALLBACK
    # ----------------------------------------------------------
    def _row_busy(self, hwnd):
        bot = self.bots.get(hwnd)
        return bot is not None and bot.isRunning()

    def _push_live_flags(self, hwnd):
        """Ghi Trị liệu / Tổ đội vào config của bot đang chạy (live)."""
        bot = self.bots.get(hwnd)
        if bot is None or not bot.isRunning():
            return False
        try:
            heal = bool(self.account_healing.get(hwnd, True))
            team = bool(self.account_invite.get(hwnd, False))
            cfg = getattr(bot, 'config', None)
            if not isinstance(cfg, dict):
                return False
            cfg['auto_healing'] = heal
            cfg['auto_invite_team'] = team
            self.append_log(
                f"⚙️ 0x{self._short_id(hwnd)} → Trị liệu: "
                f"{'BẬT' if heal else 'TẮT'} | Tổ đội: "
                f"{'BẬT' if team else 'TẮT'} (áp dụng ngay)")
            return True
        except Exception:
            return False

    def _on_healing_changed(self, hwnd, state):
        self.account_healing[hwnd] = bool(state)
        self._push_live_flags(hwnd)
        if self.account_sync.get(hwnd):
            self._propagate_group(hwnd)

    def _on_cycle_changed(self, hwnd, value):
        self.account_cycles[hwnd] = int(value)
        if self.account_sync.get(hwnd):
            self._propagate_group(hwnd)

    def _on_team_invite_changed(self, hwnd, state):
        self.account_invite[hwnd] = bool(state)
        self._push_live_flags(hwnd)
        if self.account_sync.get(hwnd):
            self._propagate_group(hwnd)

    def _on_team_group_changed(self, idx):
        hwnd = self.selected_hwnd
        if hwnd is None or idx < 0:
            return
        self.account_team_group[hwnd] = int(idx)

    def _on_sync_changed(self, state):
        hwnd = self.selected_hwnd
        if hwnd is None:
            return
        if state and self._row_busy(hwnd):
            self.chk_sync.blockSignals(True)
            self.chk_sync.setChecked(False)
            self.chk_sync.blockSignals(False)
            self.account_sync[hwnd] = False
            self.append_log(
                f"⛔ Không thể bật Sync khi 0x{self._short_id(hwnd)} đang chạy.",
                "WARNING")
            return
        self.account_sync[hwnd] = bool(state)
        if state:
            self._propagate_group(hwnd)

    def _refresh_sync_bar(self):
        """Thanh Sync/Nhóm luôn phản ánh acc đang chọn."""
        hwnd = self.selected_hwnd
        has = hwnd is not None and hwnd in self.row_of_hwnd
        busy = has and self._row_busy(hwnd)
        self.chk_sync.blockSignals(True)
        self.cb_group.blockSignals(True)
        self.chk_sync.setEnabled(has and not busy)
        self.cb_group.setEnabled(has and not busy)
        self.chk_sync.setChecked(bool(has and self.account_sync.get(hwnd)))
        self.cb_group.setCurrentIndex(
            int(self.account_team_group.get(hwnd, 0)) if has else 0)
        self.chk_sync.blockSignals(False)
        self.cb_group.blockSignals(False)

    def _propagate_group(self, source_hwnd):
        """Đồng bộ cấu hình sang các acc cùng nhóm (Team) chưa chạy."""
        group = self.account_team_group.get(source_hwnd, 0)
        heal = self.account_healing.get(source_hwnd, True)
        cycle = self.account_cycles.get(source_hwnd, DEFAULT_CYCLE_MINUTES)
        invite = self.account_invite.get(source_hwnd, False)
        count = 0
        for hwnd in list(self.cycle_spins.keys()):
            if hwnd == source_hwnd:
                continue
            if self._row_busy(hwnd):
                continue
            if self.account_team_group.get(hwnd, 0) != group:
                continue
            try:
                self.heal_checks[hwnd].blockSignals(True)
                self.heal_checks[hwnd].setChecked(heal)
                self.heal_checks[hwnd].blockSignals(False)
                self.cycle_spins[hwnd].blockSignals(True)
                self.cycle_spins[hwnd].setValue(cycle)
                self.cycle_spins[hwnd].blockSignals(False)
                self.team_checks[hwnd].blockSignals(True)
                self.team_checks[hwnd].setChecked(invite)
                self.team_checks[hwnd].blockSignals(False)
                self.account_healing[hwnd] = heal
                self.account_cycles[hwnd] = cycle
                self.account_invite[hwnd] = invite
                count += 1
            except Exception:
                pass
        if count:
            self.append_log(
                f"🔗 Sync 0x{self._short_id(source_hwnd)} → {count} acc "
                f"cùng nhóm {group if group else 'mặc định'}.")

    # ----------------------------------------------------------
    # ĐIỀU KHIỂN BOT
    # ----------------------------------------------------------
    def _mode_key(self):
        """Tool PC chỉ chạy mode 'Tại bãi' (giống bản LD)."""
        return "full"

    def _build_config(self, hwnd):
        cycle = int(self.account_cycles.get(hwnd, DEFAULT_CYCLE_MINUTES))
        return {
            'adb_path': '',
            'map_id': 'daily',
            'goto_command': GOTO_DAILY_CMD,
            'goto_sell_command': '@GOTO_2_160_160',
            'cycle_minutes': cycle,
            'sell_slot_delay': 5.0,
            'sell_slot_count': 12,
            'return_interval_min': cycle,
            'auto_heal_hp': False,
            'hp_threshold': 35,
            'auto_create_guild': True,
            'auto_reject_trade': True,
            'auto_reject_invite': True,
            'disable_tap_move': True,
            'disable_double_tap': True,
            'auto_tool': True,
            'auto_invite_team': bool(
                self.account_invite.get(hwnd, False)),
            'auto_healing': bool(
                self.account_healing.get(hwnd, True)),
            'team_group': int(self.account_team_group.get(hwnd, 0)),
            'running_acc_count': max(len(self.bots), 1),
        }

    def _start_auto_worker(self, hwnd):
        if hwnd is None:
            self._info_popup("Chưa chọn", "Chọn 1 cửa sổ game trước.",
                             QMessageBox.Warning)
            return
        old = self.bots.get(hwnd)
        if old is not None and old.isRunning():
            self._info_popup("Đang chạy", "Cửa sổ này đang chạy bot.")
            return
        if len(self.bots) >= MAX_ACCOUNTS:
            self._info_popup(
                "Giới hạn",
                f"Tối đa {MAX_ACCOUNTS} acc cùng lúc. Hãy dừng bớt acc.",
                QMessageBox.Warning)
            return

        if self.account_sync.get(hwnd):
            self._propagate_group(hwnd)

        # KHÔNG đổi MAIN: chạy acc phụ vẫn giữ tab đang xem (vd tab 1).
        # Cửa sổ acc phụ đã được arranger đặt nền + click ngầm.
        now = time.time()
        delay = max(0.0, self._start_queue_tail - now)
        self._start_queue_tail = max(now, self._start_queue_tail) + START_STAGGER_SEC
        if delay > 0.1:
            self._set_status(hwnd, f"⏳ Chờ {int(delay)}s...", "#38BDF8")
            self.append_progress(
                f"⏳ 0x{self._short_id(hwnd)} xếp hàng khởi động sau "
                f"{int(delay)}s (giãn cách clipboard)")
            QTimer.singleShot(int(delay * 1000),
                              lambda h=hwnd: self._do_start_bot(h))
        else:
            self._do_start_bot(hwnd)

    def _do_start_bot(self, hwnd):
        if hwnd not in self.row_of_hwnd:
            return
        old = self.bots.get(hwnd)
        if old is not None and old.isRunning():
            return
        mode = self._mode_key()
        ctrl = controller_for_hwnd(hwnd)
        ctrl.click_mode = "background"      # tuyệt đối không chiếm chuột
        ctrl.allow_screen_fallback = len(self.game_hwnds()) <= 1
        try:
            controller_for_hwnd(hwnd).ensure_windowed()
        except Exception:
            pass

        emu_id = emu_id_for_hwnd(hwnd)
        self.emu_hwnd[emu_id] = hwnd
        config = self._build_config(hwnd)

        bot = PCAutoThread(hwnd, config, mode)
        bot.log.connect(self._on_bot_log)
        bot.phase_changed.connect(self._on_phase)
        bot.user_log.connect(self._on_user_log)
        bot.finished_ok.connect(self._on_bot_finished)
        bot.countdown.connect(self._on_countdown)
        bot.money_earned.connect(self._on_money_earned)
        bot.money_sum.connect(self._on_money_sum)
        bot.train_state.connect(self._on_train_state)
        bot.gold_update.connect(self._on_gold_update)
        bot.char_info.connect(self._on_char_info)
        bot.request_activate.connect(self._on_request_activate)
        bot.p4_turn.connect(self._on_p4_turn)

        self.bots[hwnd] = bot
        self.account_train[hwnd] = False
        self.account_selling[hwnd] = False
        self.account_start_times.setdefault(hwnd, time.time())

        bot.start()
        self._set_status(hwnd, "⏱️ Đang chạy", "#F59E0B")
        self._refresh_row_buttons(hwnd)
        self._sync_click_block()
        self.append_progress(
            f"▶ Chạy [{mode}] trên 0x{self._short_id(hwnd)} "
            f"(click=background)")

    def _stop_auto_worker(self, hwnd):
        bot = self.bots.get(hwnd)
        if bot is not None and bot.isRunning():
            bot.stop()
            self.append_progress(f"■ Gửi lệnh dừng 0x{self._short_id(hwnd)}...")
        try:
            clear_train_spot(emu_id=emu_id_for_hwnd(hwnd))
        except Exception:
            pass

    def stop_all_bots(self):
        if not self.bots:
            self.append_log("Không có acc nào đang chạy.", "WARNING")
            return
        self._stopping_all = True
        self._stop_pending = set(self.bots.keys())
        for hwnd in list(self.bots.keys()):
            self._stop_auto_worker(hwnd)
        self.append_log("Đã gửi lệnh DỪNG HẾT.", "WARNING")
        QTimer.singleShot(800, self._maybe_finish_stop_all)

    def _maybe_finish_stop_all(self):
        if not self._stopping_all:
            return
        alive = [h for h, b in self.bots.items() if b.isRunning()]
        if alive:
            QTimer.singleShot(800, self._maybe_finish_stop_all)
            return
        self._stop_pending.clear()
        self._stopping_all = False
        self._show_all_money_summary()

    # ----------------------------------------------------------
    def _toggle_pause_auto(self, hwnd):
        bot = self.bots.get(hwnd)
        if not bot or not bot.isRunning():
            return
        if self.account_selling.get(hwnd, False):
            self.append_log(
                f"⛔ Không thể Pause 0x{self._short_id(hwnd)} — đang bán đồ",
                "WARNING")
            return

        if bot.is_paused:
            try:
                bot.config = self._build_config(hwnd)
                bot.config['running_acc_count'] = max(len(self.bots), 1)
                clear_train_spot(emu_id=bot.emu_id)
            except Exception as e:
                logging.warning(f"[Resume] lỗi reload config: {e}")
            bot.resume()
            self._set_status(hwnd, "▶ Đang chạy lại...", "#38BDF8")
        else:
            bot.pause()
            self._set_status(hwnd, "⏸ Tạm dừng (thao tác tay)", "#F59E0B")
        self._sync_click_block()      # pause → nhả chuột vùng game
        self._refresh_row_buttons(hwnd)

    def _trigger_force_sell(self, hwnd):
        bot = self.bots.get(hwnd)
        if not bot or not bot.isRunning():
            return
        if self.account_selling.get(hwnd, False):
            self.append_log(
                f"⛔ 0x{self._short_id(hwnd)} đang bán đồ — bỏ qua", "WARNING")
            return
        self.account_selling[hwnd] = True
        bot.sell_now()
        self._set_status(hwnd, "🛒 Đang về bán đồ...", "#F59E0B")
        self._refresh_row_buttons(hwnd)
        self.append_progress(
            f"🛒 Yêu cầu về bán đồ ngay — 0x{self._short_id(hwnd)}",
            is_step=True)

    # ----------------------------------------------------------
    # SIGNAL TỪ BOT
    # ----------------------------------------------------------
    def _on_bot_log(self, t, level, msg):
        self.append_log(f"[{t}] {msg}", level)

    def _on_user_log(self, t, msg, is_step):
        self.append_progress(f"[{t}] {msg}", is_step)

    def _on_phase(self, phase):
        self.append_progress(f"→ {phase}", is_step=True)

    def _on_request_activate(self, emu_id):
        # Bot xin đưa cửa sổ của mình lên — nhưng KHÔNG đổi MAIN đang xem.
        # Arranger tự đặt cửa sổ acc phụ ở nền (HWND_BOTTOM, click-through).
        logging.debug(f"[Activate] yêu cầu hiển thị {emu_id} — giữ MAIN")

    def _on_p4_turn(self, emu_id, acquired):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        if acquired:
            self._set_status(hwnd, "🎫 Đến lượt bán đồ", "#FBBF24")
        else:
            self._set_status(hwnd, "🏁 Đã bán xong", "#38BDF8")

    def _on_countdown(self, emu_id, elapsed, total):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self._set_status(hwnd, f"⏳ {elapsed} / {total}", "#F59E0B")

    def _on_train_state(self, emu_id, is_training):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self.account_train[hwnd] = bool(is_training)
        if is_training:
            self.account_selling[hwnd] = False
        else:
            self.account_selling[hwnd] = True
        self._refresh_row_buttons(hwnd)

    def _on_money_earned(self, emu_id, delta):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        try:
            new_total = self.account_money_earned.get(hwnd, 0) + int(delta)
            self.account_money_earned[hwnd] = new_total
            self._update_gold_cell(hwnd)

            start = self.account_start_times.setdefault(hwnd, time.time())
            elapsed_hours = (time.time() - start) / 3600.0
            history = self.account_money_history.setdefault(hwnd, [(0.0, 0.0)])
            history.append((elapsed_hours, money_in_vang(new_total)))

            if self.cb_chart.currentData() == hwnd:
                self._update_chart(hwnd)
        except Exception as e:
            logging.warning(f"[Money UI] lỗi: {e}")

    def _on_money_sum(self, emu_id, total, cycles, deltas):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self.money_summary[hwnd] = {
            'total': total, 'cycles': cycles, 'deltas': deltas}
        logging.info(f"[Money] tổng kết 0x{self._short_id(hwnd)}: "
                     f"{format_money(total)} / {cycles} chu kỳ")

    def _on_gold_update(self, emu_id, gold):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self.account_gold[hwnd] = int(gold)
        self._update_gold_cell(hwnd)

    def _on_char_info(self, emu_id, info):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        name = info.get('name')
        if name:
            self.account_names[hwnd] = name
            row = self.row_of_hwnd.get(hwnd, -1)
            if row >= 0:
                item = self.table.item(row, COL_NAME)
                if item is not None:
                    item.setText(name)
            idx = self.cb_chart.findData(hwnd)
            if idx >= 0:
                self.cb_chart.setItemText(idx, self._acc_label(hwnd))
        if info.get('gold') is not None:
            self.account_gold[hwnd] = int(info['gold'])
            self._update_gold_cell(hwnd)

    def _scan_char_names(self, hwnds):
        """Đọc tên nhân vật ngay sau Quét (chạy nền, chỉ đọc frame)."""
        old = getattr(self, '_name_scan', None)
        if old is not None:
            try:
                old.stop()
            except Exception:
                pass
            self._name_scan = None
        targets = [h for h in hwnds if not self._row_busy(h)]
        if not targets:
            return
        t = CharNameScanThread(targets, self)
        t.name_ready.connect(self._on_char_name_scanned)
        self._name_scan = t
        t.start()
        self.append_progress(
            f"🔍 Đang đọc tên {len(targets)} nhân vật...")

    def _on_char_name_scanned(self, hwnd, name):
        self.account_names[int(hwnd)] = name
        row = self.row_of_hwnd.get(hwnd, -1)
        if row >= 0:
            item = self.table.item(row, COL_NAME)
            if item is not None:
                item.setText(name)
        idx = self.cb_chart.findData(hwnd)
        if idx >= 0:
            self.cb_chart.setItemText(idx, self._acc_label(hwnd))
        self._refresh_slot_labels()

    def _on_bot_finished(self, emu_id):
        hwnd = self._hwnd_for_emu(emu_id)
        bot = self.bots.get(hwnd) if hwnd is not None else None
        if bot is not None:
            try:
                if bot.isRunning():
                    bot.wait(500)
            except Exception:
                pass
            self.bots.pop(hwnd, None)
        self.account_train.pop(hwnd, None)
        self.account_selling.pop(hwnd, None)
        self.account_start_times.pop(hwnd, None)
        self._sync_click_block()

        if hwnd is not None:
            self._set_status(hwnd, "Chưa Bật Auto", "#9CA3AF")
            self._refresh_row_buttons(hwnd)
            self.append_progress(f"✔ Kết thúc 0x{self._short_id(hwnd)}")

        if hwnd in self._stop_pending:
            self._stop_pending.discard(hwnd)
            if not self._stop_pending and self._stopping_all:
                self._stopping_all = False
                QTimer.singleShot(300, self._show_all_money_summary)
            return

        if not self._stopping_all and hwnd is not None:
            QTimer.singleShot(
                350, lambda h=hwnd: self._show_money_summary_popup(h))

    # ----------------------------------------------------------
    def _update_gold_cell(self, hwnd):
        row = self.row_of_hwnd.get(hwnd, -1)
        if row < 0:
            return
        earned = self.account_money_earned.get(hwnd, 0)
        item = self.table.item(row, COL_GOLD)
        if item is None:
            return
        cur = self.account_gold.get(hwnd)
        if cur is not None:
            item.setText(_fmt_vang(cur))
            item.setForeground(QColor("#FBBF24"))
            tip = f"Ví hiện tại: {format_money(cur)}"
        else:
            item.setText("—")
            item.setForeground(QColor("#9CA3AF"))
            tip = "Ví: chưa đọc được"
        if earned:
            tip += f"\nTổng kiếm được: {format_money(earned)}"
        item.setToolTip(tip)

    def _set_status(self, hwnd, text, color):
        row = self.row_of_hwnd.get(hwnd, -1)
        if row < 0 or row >= self.table.rowCount():
            return
        item = QTableWidgetItem(text)
        item.setForeground(QColor(color))
        item.setToolTip(text)   # trạng thái dài sẽ elide → xem đủ khi rê chuột
        self.table.setItem(row, COL_STATUS, item)

    def _refresh_all_rows(self):
        for hwnd in list(self.row_of_hwnd.keys()):
            self._refresh_row_buttons(hwnd)

    def _refresh_row_buttons(self, hwnd):
        running = self._row_busy(hwnd)
        play = self.table_play_buttons.get(hwnd)
        stop = self.table_stop_buttons.get(hwnd)
        pause = self.table_pause_buttons.get(hwnd)
        sell = self.table_sell_buttons.get(hwnd)
        spin = self.cycle_spins.get(hwnd)

        if play:
            play.setEnabled(not running)
            play.setStyleSheet(
                DISABLED_BTN_STYLE if running else PLAY_ENABLED_STYLE)
        if stop:
            stop.setEnabled(running)
            stop.setStyleSheet(
                STOP_ENABLED_STYLE if running else DISABLED_BTN_STYLE)
        if spin:
            spin.setEnabled(not running)

        bot = self.bots.get(hwnd)
        paused = bot.is_paused if bot else False
        train = self.account_train.get(hwnd, False)
        selling = self.account_selling.get(hwnd, False)

        if pause:
            if running and not selling:
                pause.setEnabled(True)
                pause.setText("▶" if paused else "⏸")
                pause.setStyleSheet(
                    PLAY_ENABLED_STYLE if paused else PAUSE_ON_STYLE)
            else:
                pause.setEnabled(False)
                pause.setText("⏸")
                pause.setStyleSheet(DISABLED_BTN_STYLE)

        if sell:
            if running and train and not paused and not selling:
                sell.setEnabled(True)
                sell.setStyleSheet(SELL_ON_STYLE)
            else:
                sell.setEnabled(False)
                sell.setStyleSheet(DISABLED_BTN_STYLE)

        self._refresh_slot_labels()

    # ----------------------------------------------------------
    # BIỂU ĐỒ + TỔNG KẾT
    # ----------------------------------------------------------
    def _on_chart_changed(self, idx):
        if idx < 0:
            return
        hwnd = self.cb_chart.itemData(idx)
        self._update_chart(hwnd)

    def _update_chart(self, hwnd=None):
        if not hasattr(self, 'chart_widget'):
            return
        if hwnd is None:
            self.chart_widget.setData([])
            self.lbl_stats.setText("Chưa có dữ liệu")
            return

        data = self.account_money_history.get(hwnd, [])
        self.chart_widget.setData(data)

        # history lưu theo VÀNG → mọi thống kê bên dưới cùng đơn vị.
        current_money = money_in_vang(self.account_money_earned.get(hwnd, 0))
        start_time = self.account_start_times.get(hwnd)
        self.lbl_stats.setTextFormat(Qt.RichText)

        if not start_time:
            self.lbl_stats.setText(self._stats_html(0, 0, 0, 0, 0, 0))
            return

        elapsed_sec = int(time.time() - start_time)
        elapsed_hours = elapsed_sec / 3600.0
        speed = current_money / elapsed_hours if elapsed_hours > 0 else 0.0
        num_sells = max(0, len(data) - 1)

        current_hour = data[-1][0] if data else 0.0
        money_24h_ago = 0
        sells_24h = 0
        for t, m in data:
            if t >= current_hour - 24.0:
                sells_24h += 1
            else:
                money_24h_ago = m
        if data and sells_24h > 0:
            sells_24h -= 1
        money_24h = current_money - money_24h_ago

        self.lbl_stats.setText(self._stats_html(
            current_money, speed, elapsed_sec, num_sells,
            money_24h, sells_24h))

    @staticmethod
    def _stats_html(money, speed, elapsed_sec, num_sells, money_24h, sells_24h):
        h = elapsed_sec // 3600
        m = (elapsed_sec % 3600) // 60
        return f"""
        <table width='100%' cellpadding='6' cellspacing='0' style='font-size:13px;'>
          <tr><td width='34%'><b style='color:#22C55E;'>💰 Tổng vàng cày được:</b></td>
              <td><b style='font-size:17px; color:#F59E0B;'>{money:,.0f}</b> vàng</td></tr>
          <tr><td><b>⚡ Tốc độ hiện tại:</b></td>
              <td><b>{speed:,.2f}</b> vàng/giờ</td></tr>
          <tr><td><b>⏱️ Toàn thời gian:</b></td>
              <td>Chạy được <b>{h}h {m}p</b> | Đã bán <b>{num_sells}</b> lượt</td></tr>
          <tr><td><b>📅 24 giờ qua:</b></td>
              <td>+<b>{money_24h:,.0f}</b> vàng | Đã bán <b>{sells_24h}</b> lượt</td></tr>
        </table>
        """

    def _place_popup(self, msg):
        """Đặt popup ngay trên panel tool, KHÔNG đè lên cửa sổ game.

        Popup là cửa sổ topmost; cửa sổ game cũng topmost và được arranger
        đưa lên mỗi 100ms, nên nếu để popup nằm trong vùng 1280x720 game
        sẽ bị game che/nháy. Neo popup vào panel tool để luôn hiển thị
        cùng client.
        """
        try:
            msg.adjustSize()
            anchor = self.panel_window if (
                self.compact_mode and self.panel_window is not None
            ) else self.tool_root
            # Không cho popup rộng hơn panel tool → không tràn sang vùng game
            max_w = max(320, anchor.width() - 16)
            if msg.width() > max_w:
                msg.setMaximumWidth(max_w)
                msg.adjustSize()
            top_left = anchor.mapToGlobal(QPoint(0, 0))
            x = top_left.x() + max(0, (anchor.width() - msg.width()) // 2)
            y = top_left.y() + max(0, (anchor.height() - msg.height()) // 3)
            scr = QApplication.primaryScreen()
            if scr is not None:
                avail = scr.availableGeometry()
                x = min(max(avail.left() + 8, x),
                        avail.right() - msg.width() - 8)
                y = min(max(avail.top() + 8, y),
                        avail.bottom() - msg.height() - 8)
            msg.move(x, y)
        except Exception:
            pass

    def _exec_popup(self, msg):
        """Hiện QMessageBox NỔI TRÊN cửa sổ game + neo vào panel tool.

        Cửa sổ game là topmost nên popup thường (không topmost) bị che;
        ngoài ra arranger đẩy game lên mỗi 100ms → bật _modal_popup để
        arranger tạm ngừng đụng z-order trong lúc popup mở.
        """
        msg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self._place_popup(msg)
        self._modal_popup = True
        try:
            return msg.exec_()
        finally:
            self._modal_popup = False
            msg.deleteLater()

    def _info_popup(self, title, text, icon=QMessageBox.Information,
                    informative=""):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        if informative:
            msg.setInformativeText(informative)
        msg.setStandardButtons(QMessageBox.Ok)
        return self._exec_popup(msg)

    def _ask_yes_no(self, title, text, informative="",
                    icon=QMessageBox.Question, default=QMessageBox.No):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        if informative:
            msg.setInformativeText(informative)
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.setDefaultButton(default)
        return self._exec_popup(msg) == QMessageBox.Yes

    def _show_all_money_summary(self):
        if not self.money_summary:
            self._info_popup(
                "⏹ Đã dừng tất cả",
                "Đã dừng Auto cho tất cả tài khoản.\n\n"
                "(Chưa có dữ liệu vàng để tổng kết)")
            return

        lines = []
        grand_total = 0
        for hwnd in sorted(self.money_summary.keys(),
                           key=lambda h: self._short_id(h)):
            info = self.money_summary[hwnd]
            total = info['total']
            cycles = info['cycles']
            grand_total += total
            color = "#22C55E" if total > 0 else (
                "#EF4444" if total < 0 else "#94A3B8")
            lines.append(
                f"• <b>{self._acc_label(hwnd)}</b> — {cycles} chu kỳ: "
                f"<span style='color:{color}; font-weight:bold;'>"
                f"+{format_money(total)}</span>")

        gt_color = "#FBBF24" if grand_total > 0 else "#94A3B8"
        body = (
            f"<b style='color:#22C55E;'>ĐÃ DỪNG AUTO TẤT CẢ</b><br>"
            f"<span style='color:#94A3B8;'>Tổng {len(self.money_summary)} "
            f"tài khoản</span><br><br>"
            + "<br>".join(lines)
            + f"<br><br><b style='color:{gt_color}; font-size:15px;'>"
              f"GRAND TOTAL: +{format_money(grand_total)}</b>")

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle("💰 Tổng Kết Đãi Vàng")
        msg.setTextFormat(Qt.RichText)
        msg.setText(body)
        msg.setStandardButtons(QMessageBox.Ok)
        self._exec_popup(msg)
        self.money_summary.clear()

    def _show_money_summary_popup(self, hwnd):
        info = self.money_summary.pop(hwnd, None)
        if info is None:
            return
        total = info['total']
        cycles = info['cycles']
        color = "#22C55E" if total > 0 else (
            "#EF4444" if total < 0 else "#94A3B8")

        if cycles == 0:
            body = (f"Acc <b>{self._acc_label(hwnd)}</b><br><br>"
                    f"<span style='color:#94A3B8;'>Chưa trải qua chu kỳ bán "
                    f"nào.</span>")
        else:
            body = (f"<b>Acc:</b> {self._acc_label(hwnd)}<br>"
                    f"<b>Số chu kỳ:</b> {cycles}<br><br>"
                    f"<b style='color:{color}; font-size:16px;'>"
                    f"TỔNG: +{format_money(total)}</b>")

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle("💰 Tổng Kết Vàng")
        msg.setTextFormat(Qt.RichText)
        msg.setText(body)
        msg.setStandardButtons(QMessageBox.Ok)
        self._exec_popup(msg)

    # ----------------------------------------------------------
    # TAB HỆ THỐNG
    # ----------------------------------------------------------
    def _refresh_sysinfo(self):
        try:
            hwnds = self.game_hwnds()
            try:
                import pc_inject
                frida = "✅ sẵn sàng" if pc_inject else "❌ lỗi"
            except Exception as e:
                frida = f"❌ {e}"
            self.lbl_sysinfo.setText(
                f"<b>Python:</b> {sys.version.split()[0]} &nbsp;|&nbsp; "
                f"<b>OS:</b> {sys.platform}<br>"
                f"<b>Cửa sổ game:</b> {len(hwnds)} &nbsp;|&nbsp; "
                f"<b>Acc đang chạy:</b> {len(self.bots)}<br>"
                f"<b>Frida virtual cursor:</b> {frida}<br>"
                f"<b>Mô hình click:</b> PostMessage + GetCursorPos hook — "
                f"chuột thật không bị chiếm")
        except Exception:
            pass

    def _read_resolution_info(self):
        hwnd = self.selected_hwnd or self.active_hwnd
        if hwnd is None:
            self.append_log("Chưa chọn cửa sổ game.", "WARNING")
            return
        ctrl = controller_for_hwnd(hwnd)
        try:
            reg = ctrl._read_registry_resolution()
            cw, ch = ctrl.client_size()
            detected = ctrl.detect_render_resolution()
            self.append_log(
                f"0x{hwnd:X}: client={cw}x{ch} | registry={reg} | "
                f"render={detected}", "ACTION")
        except Exception as e:
            self.append_log(f"Đọc độ phân giải lỗi: {e}", "ERROR")

    def _test_hook(self):
        hwnd = self.selected_hwnd or self.active_hwnd
        if hwnd is None:
            self.append_log("Chưa chọn cửa sổ game.", "WARNING")
            return
        ctrl = controller_for_hwnd(hwnd)
        try:
            hook = ctrl._get_hook()
            if hook is None:
                self.append_log(
                    "Hook Frida CHƯA active — lần click đầu tiên sẽ tự cài.",
                    "WARNING")
            else:
                self.append_log("Hook Frida đang active (virtual cursor).",
                                "ACTION")
        except Exception as e:
            self.append_log(f"Test hook lỗi: {e}", "ERROR")

    def _test_capture(self):
        hwnd = self.selected_hwnd or self.active_hwnd
        if hwnd is None:
            self.append_log("Chưa chọn cửa sổ game.", "WARNING")
            return
        frame = controller_for_hwnd(hwnd).capture()
        if frame is None:
            self.append_log(
                "Chụp thất bại (PrintWindow đen + fallback tắt vì nhiều "
                "cửa sổ).", "ERROR")
            return
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "_capture_test.png")
        try:
            cv2.imwrite(path, frame)
        except Exception:
            pass
        self.append_log(
            f"Chụp OK shape={frame.shape} → {os.path.basename(path)}", "ACTION")

    # ----------------------------------------------------------
    # LICENSE / SESSION / VERSION
    # ----------------------------------------------------------
    def _license_end_date_obj(self):
        """end_date server (ISO 'YYYY-MM-DD...' hoặc 'DD/MM/YYYY') → date."""
        txt = str(self.license_end_date or "").strip()
        if not txt:
            return None
        m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", txt)
        if m:
            try:
                return date(int(m.group(1)), int(m.group(2)),
                            int(m.group(3)))
            except ValueError:
                return None
        m = re.match(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", txt)
        if m:
            try:
                return date(int(m.group(3)), int(m.group(2)),
                            int(m.group(1)))
            except ValueError:
                return None
        return None

    def _refresh_license_label(self):
        """Cập nhật dòng license: còn N ngày — hết hạn ngày nào."""
        lbl = getattr(self, 'lbl_license', None)
        if lbl is None:
            return
        if self.is_admin:
            lbl.setText("👑 Admin — không giới hạn thời hạn license")
            lbl.setStyleSheet("font-size:12px; padding:0 2px; color:#22C55E;")
            lbl.setToolTip("Tài khoản admin không bị giới hạn ngày sử dụng.")
            return

        end = self._license_end_date_obj()
        days = None
        if end is not None:
            # end_date là nguồn chuẩn: tự đếm lại mỗi ngày, không cần server
            self.license_days_left = (end - date.today()).days
            days = self.license_days_left
        else:
            # Không có end_date thì chỉ tin days_left khi server trả số dương
            # (days_left=0 lúc chưa biết sẽ bị hiểu nhầm là đã hết hạn).
            try:
                raw_days = float(self.license_days_left)
            except (TypeError, ValueError):
                raw_days = None
            if raw_days is not None and raw_days > 0:
                days = int(raw_days)

        end_txt = ""
        if end is not None:
            end_txt = end.strftime("%d/%m/%Y")
        elif self.license_end_date:
            end_txt = str(self.license_end_date)[:10]

        if days is None:
            text, color = "🔑 License: chưa có thông tin hạn dùng", "#9CA3AF"
        elif days <= 0:
            text = "⛔ License đã HẾT HẠN"
            color = "#EF4444"
        elif days <= 3:
            text = f"⚠️ License còn {days} ngày"
            color = "#EF4444"
        elif days <= 7:
            text = f"🔑 License còn {days} ngày"
            color = "#F59E0B"
        else:
            text = f"🔑 License còn {days} ngày"
            color = "#22C55E"
        if days is not None and end_txt:
            text += f" — hết hạn {end_txt}"

        lbl.setText(text)
        lbl.setStyleSheet(f"font-size:12px; padding:0 2px; color:{color};")
        lbl.setToolTip(
            f"Tài khoản: {self.username}\n"
            f"Còn lại: {days if days is not None else '?'} ngày\n"
            f"Ngày kết thúc license: {end_txt or 'không rõ'}")

    def start_license_checker(self, password=""):
        if self.is_admin:
            logging.info("[License] Admin — bỏ qua check license")
            return
        if self._license_thread is not None:
            return
        try:
            from license_checker import LicenseCheckerThread
        except ImportError as e:
            logging.warning(f"[License] không import được: {e}")
            return

        self._license_bridge = _LicenseSignalBridge()
        self._license_bridge.invalid.connect(self._on_license_invalid)
        self._license_bridge.check_done.connect(self._on_license_check_done)

        self._license_thread = LicenseCheckerThread(
            username=self.username,
            password=password or self.password,
            on_invalid_callback=self._license_bridge.invalid.emit,
            on_tick_callback=lambda ok, info:
                self._license_bridge.check_done.emit(ok, info),
        )
        self._license_thread.start()
        logging.info(f"[License] khởi động cho '{self.username}'")

    def _on_license_check_done(self, valid, info):
        if not valid:
            return
        if isinstance(info, dict):
            if info.get('end_date'):
                self.license_end_date = info.get('end_date')
            if info.get('days_left') is not None:
                self.license_days_left = info.get('days_left')
            self._refresh_license_label()
            try:
                days_left = int(self.license_days_left)
            except (TypeError, ValueError):
                days_left = 0
            if 0 < days_left <= 3:
                self.append_log(
                    f"⚠️ License sắp hết hạn — còn {days_left} ngày", "WARNING")

    def _on_license_invalid(self, message):
        logging.warning(f"[License] hết hạn: {message}")
        for hwnd in list(self.bots.keys()):
            try:
                self._stop_auto_worker(hwnd)
            except Exception:
                pass
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("🔒 License hết hạn")
        msg.setText("TÀI KHOẢN ĐÃ HẾT HẠN")
        msg.setInformativeText(
            f"{message}\n\n• Tool đã dừng tất cả Auto.\n"
            f"• Vui lòng liên hệ admin để gia hạn.")
        self._exec_popup(msg)
        self._logout_in_progress = True
        self._restart_process(restart=False)
        QApplication.quit()

    def stop_license_checker(self):
        if self._license_thread is not None:
            try:
                self._license_thread.stop()
            except Exception:
                pass
            self._license_thread = None

    def start_session_checker(self, username, token):
        if self._session_thread is not None:
            return
        if not username or not token:
            logging.warning("[Session] thiếu username/token")
            return
        self._session_thread = SessionCheckerThread(username, token, self)
        self._session_thread.session_kicked.connect(self._on_session_kicked)
        self._session_thread.start()
        logging.info(f"[Session] khởi động cho '{username}'")

    def stop_session_checker(self):
        if self._session_thread is not None:
            try:
                self._session_thread.stop()
                self._session_thread.wait(2000)
            except Exception:
                pass
            self._session_thread = None

    def _on_session_kicked(self, reason, _msg):
        logging.warning(f"[Session] BỊ KICK — reason={reason}")
        for hwnd in list(self.bots.keys()):
            try:
                self._stop_auto_worker(hwnd)
            except Exception:
                pass
        self.stop_license_checker()
        self.stop_session_checker()

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("⚠️ Tài khoản đăng nhập ở nơi khác")
        msg.setText("TÀI KHOẢN VỪA ĐĂNG NHẬP Ở THIẾT BỊ KHÁC")
        msg.setTextFormat(Qt.RichText)
        msg.setInformativeText(
            f"Tài khoản <b>{self.username}</b> vừa được đăng nhập ở thiết bị "
            f"khác.<br><br>• Auto đã được DỪNG.<br><br>"
            f"Bấm <b>OK</b> để về màn hình đăng nhập.<br>"
            f"Bấm <b>Cancel</b> để thoát tool.")
        msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        msg.setDefaultButton(QMessageBox.Ok)
        result = self._exec_popup(msg)

        self._logout_in_progress = True
        self._restart_process(restart=(result == QMessageBox.Ok))
        QApplication.quit()

    def start_version_checker(self):
        self._ver_thread = VersionCheckThread(APP_VERSION)
        self._ver_thread.force_update_signal.connect(self._on_force_update)
        self._ver_thread.start()

    def _on_force_update(self, msg_text, url):
        self.stop_all_bots()
        import webbrowser
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("🚨 BẮT BUỘC CẬP NHẬT")
        box.setText("TOOL ĐÃ CÓ BẢN CẬP NHẬT MỚI")
        box.setInformativeText(msg_text)
        btn_download = box.addButton("Mở link tải bản mới",
                                     QMessageBox.ActionRole)
        box.addButton("Thoát Tool", QMessageBox.RejectRole)
        self._exec_popup(box)
        if box.clickedButton() == btn_download:
            webbrowser.open(url)
        os._exit(0)

    def _shutdown_bots(self, wait_ms=2000):
        for hwnd in list(self.bots.keys()):
            try:
                self.bots[hwnd].stop()
            except Exception:
                pass
        for hwnd, bot in list(self.bots.items()):
            try:
                if bot.isRunning():
                    bot.wait(wait_ms)
            except Exception:
                pass
        self.bots.clear()
        self._sync_click_block()

    def _restart_process(self, restart=True):
        """Thoát process hiện tại; restart=True → mở lại main.py (về login)."""
        self._logout_in_progress = True
        try:
            self._stop_timers_and_arranger()
        except Exception:
            pass
        if restart:
            try:
                cwd = os.path.dirname(os.path.abspath(__file__))
                if getattr(sys, 'frozen', False):
                    os.startfile(sys.executable)
                else:
                    import subprocess
                    subprocess.Popen(
                        [sys.executable, "main.py"], cwd=cwd,
                        creationflags=0x00000008)
            except Exception as e:
                logging.warning(f"[Logout] không restart được: {e}")
        try:
            os._exit(0)
        except Exception:
            QApplication.quit()

    def _on_logout_clicked(self):
        if not self._ask_yes_no(
                "🚪 Đăng xuất",
                "Bạn có chắc muốn đăng xuất?",
                informative="⚠️ Tất cả Auto đang chạy sẽ bị DỪNG."):
            return
        logging.info(f"[Logout] user '{self.username}' đăng xuất")
        self.hide()
        QApplication.processEvents()
        self.stop_license_checker()
        self.stop_session_checker()
        if self._ver_thread:
            try:
                self._ver_thread.stop()
            except Exception:
                pass
        self._shutdown_bots()
        self._restart_process(restart=True)

    # ----------------------------------------------------------
    def _stop_timers_and_arranger(self):
        try:
            self._auto_scan_timer.stop()
            self._clock_timer.stop()
            self._overlay_timer.stop()
            self._preview_flag_timer.stop()
        except Exception:
            pass
        try:
            self._preview_thread.stop()
            self._preview_thread.wait(1000)
        except Exception:
            pass
        try:
            if self._name_scan is not None:
                self._name_scan.stop()
                self._name_scan.wait(1000)
                self._name_scan = None
        except Exception:
            pass
        self._stop_click_blocker()
        try:
            self._fg_watcher.stop()
            self._fg_watcher.wait(500)
        except Exception:
            pass
        try:
            if getattr(self, 'overlay', None) is not None:
                self.overlay.hide()
        except Exception:
            pass
        try:
            if getattr(self, 'panel_window', None) is not None:
                self.panel_window.close()
        except Exception:
            pass
        try:
            self.arranger.stop()
            self.arranger.wait(1500)
        except Exception:
            pass

    def changeEvent(self, event):
        """Ẩn overlay NGAY khi tool mất kích hoạt (dự phòng cho WinEvent)."""
        try:
            if event.type() == QEvent.WindowDeactivate:
                # Kiểm tra ở vòng lặp kế tiếp: nếu foreground mới vẫn là
                # tool/panel/game thì giữ overlay (tránh nháy khi bấm panel).
                QTimer.singleShot(0, self._hide_overlay_if_external)
        except Exception:
            pass
        super().changeEvent(event)

    def _hide_overlay_if_external(self):
        try:
            if not self._fg_matches_windows():
                self._overlay_fg_lost_at = time.time()
                self._hide_overlay_now()
                self._park_clients_now()
        except Exception:
            pass

    def _park_clients_now(self):
        arr = getattr(self, 'arranger', None)
        if arr is not None:
            try:
                arr.park_all_now()
            except Exception:
                pass

    def closeEvent(self, event):
        self._stop_timers_and_arranger()
        self.stop_license_checker()
        self.stop_session_checker()
        if self._ver_thread:
            try:
                self._ver_thread.stop()
            except Exception:
                pass
        try:
            self._stop_all_idle_guards()
        except Exception:
            pass
        self._shutdown_bots(1500)
        super().closeEvent(event)


# ====================================================================
class _GuiLogHandler(logging.Handler):
    def __init__(self, window):
        super().__init__()
        self.window = window

    def emit(self, record):
        try:
            self.window.append_log(self.format(record), record.levelname)
        except Exception:
            pass


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
