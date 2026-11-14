"""
gui.py — Giao diện bản PC (Thần Long Mobile) bố cục Y HỆT bản gốc LDPlayer.

- Header: title + badge Admin + số acc + timer + nút (Quét cửa sổ game,
  Hiện All, DỪNG HẾT, Thoát)
- Trái: KHU VỰC GAME — các cửa sổ game THẬT được xếp ĐÈ LÊN khung này
  (SetWindowPos, không SetParent) giống cách bản gốc nhúng LDPlayer.
  Cửa sổ lớn nhất = Main (1280x720), tối đa 3 cửa sổ còn lại = Sub (dưới).
- Phải: bảng nhân vật (12 cột) + 3 tab (Hoạt động chính / Biểu đồ Vàng / ADB).
  Tab "Hoạt động chính" chứa cấu hình chuỗi Auto + Tiến trình hoạt động
  + Nhật ký chi tiết (Admin).
"""

import sys
import time
import math
import logging
import threading

import cv2
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QObject, QPointF
from PyQt5.QtGui import QFont, QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QComboBox,
    QTextEdit, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QSplitter,
    QMessageBox, QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QTabWidget, QSizePolicy, QAbstractItemView, QPlainTextEdit, QFrame,
    QRadioButton, QButtonGroup, QSpinBox, QCheckBox,
)

from config import (TRAIN_LOCATIONS, make_goto_cmd, APP_TITLE, APP_VERSION,
                    DEFAULT_CYCLE_MINUTES, MIN_CYCLE_MINUTES,
                    MAX_CYCLE_MINUTES)
from pc_controller import get_controller, controller_for_hwnd
from pc_bot import PCAutoThread

try:
    import win32gui
    import win32con
except ImportError:
    win32gui = win32con = None


# Kích thước game CỐ ĐỊNH chuẩn 720p — tọa độ map 1:1, dễ thao tác
GAME_FIXED_W = 1280
GAME_FIXED_H = 720

# Style nút theo trạng thái (giống bản gốc)
PLAY_ENABLED_STYLE = ("background-color:#22C55E; color:#ffffff;"
                      "font-weight:bold; border-radius:4px; padding:3px 8px;")
STOP_ENABLED_STYLE = ("background-color:#EF4444; color:#ffffff;"
                      "font-weight:bold; border-radius:4px; padding:3px 8px;")
DISABLED_BTN_STYLE = ("background-color:#6B7280; color:#d1d5db;"
                      "border-radius:4px; padding:3px 8px;")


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
QComboBox, QLineEdit, QSpinBox { background:#24262a; border:1px solid #3a3d42;
                                 border-radius:4px; padding:4px; color:#d8d8d8; }
QComboBox QAbstractItemView { background:#24262a; selection-background-color:#2f6f4f; }
QTableWidget { background:#141517; border:1px solid #2c2e33; gridline-color:#2c2e33; }
QTableWidget::item:selected { background:#2f6f4f; }
QHeaderView::section { background:#24262a; border:1px solid #2c2e33; padding:4px;
                       color:#d8d8d8; }
QTabWidget::pane { border:1px solid #2c2e33; }
QTabBar::tab { background:#24262a; color:#d8d8d8; padding:6px 12px;
               border:1px solid #2c2e33; }
QTabBar::tab:selected { background:#2f6f4f; color:#eafff2; font-weight:bold; }
QSplitter::handle { background-color:#373a40; width:2px; }
QScrollBar:vertical { background:#1e1f22; width:10px; }
QScrollBar::handle:vertical { background:#3a3d42; border-radius:5px; }
"""


# ============================================================
# THREAD XẾP CỬA SỔ GAME ĐÈ LÊN KHU VỰC GAME (giống bản gốc)
# ============================================================
class PCWindowArranger(QThread):
    """Giữ MỌI cửa sổ game đúng 1280x720 tại CÙNG một rect, xếp chồng nhau.

    - Cửa sổ đang chọn nằm trên cùng -> mọi click 720p là 1:1 tuyệt đối.
    - Các cửa sổ khác nằm ngay dưới (vẫn render, PrintWindow chụp được).
    - Tất cả đều borderless + click-through: chuột thật không bị chiếm.
    """

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._running = True
        self._orig_styles = {}     # hwnd -> GWL_STYLE gốc
        self._orig_exstyles = {}   # hwnd -> GWL_EXSTYLE gốc
        self._orig_rects = {}      # hwnd -> (x, y, w, h) gốc
        self._orig_zoomed = {}     # hwnd -> bool (đang maximize gốc)
        self._ensured = set()      # hwnd đã đưa về windowed
        self._lock = threading.Lock()
        self._pending_restore = set()

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self._running:
                return False
            time.sleep(0.05)
        return True

    def _make_borderless(self, hwnd):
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
            # Click-through: cửa sổ game KHÔNG nhận chuột THẬT
            # (chuột người dùng xuyên qua cửa sổ game). PostMessage click
            # vẫn hoạt động vì gửi thẳng vào hàng đợi message, không qua hit-test.
            new_exstyle = exstyle | win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
            changed = False
            if new_style != style:
                win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, new_style)
                changed = True
            if new_exstyle != exstyle:
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, new_exstyle)
                changed = True
            if changed:
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                                      win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED)
                # Layered + TRANSPARENT: chuột thật xuyên qua game (không chiếm
                # chuột) nhưng cửa sổ vẫn ĐỤC (alpha 255) để nhìn thấy game.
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
                x, y, w, h = rect
                win32gui.SetWindowPos(hwnd, 0, x, y, w, h,
                                      win32con.SWP_NOACTIVATE |
                                      win32con.SWP_FRAMECHANGED)
            if self._orig_zoomed.get(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            self._orig_styles.pop(hwnd, None)
            self._orig_exstyles.pop(hwnd, None)
            self._orig_rects.pop(hwnd, None)
            self._orig_zoomed.pop(hwnd, None)
        except Exception:
            pass

    def restore_now(self, hwnd):
        """Yêu cầu trả 1 cửa sổ về trạng thái gốc (an toàn giữa 2 thread)."""
        with self._lock:
            self._pending_restore.add(hwnd)

    def run(self):
        if win32gui is None:
            logging.warning("[Arranger] Không import được win32 — dừng")
            return
        logging.info("[Arranger] Window Arranger started (chế độ 1280x720 tuyệt đối)")

        while self._running:
            try:
                with self._lock:
                    pending = list(self._pending_restore)
                    self._pending_restore.clear()
                for hwnd in pending:
                    self._restore_window(hwnd)

                mw = self.main_window
                hwnds = mw.game_hwnds()
                if (not mw.isVisible() or mw.isMinimized() or not hwnds):
                    self._interruptible_sleep(0.1)
                    continue

                if mw.show_all_mode:
                    for hwnd in hwnds:
                        self._restore_window(hwnd)
                    self._interruptible_sleep(0.4)
                    continue

                rect = mw.game_rect()
                if rect is None:
                    self._interruptible_sleep(0.1)
                    continue

                alive = [h for h in hwnds if win32gui.IsWindow(h)]
                if not alive:
                    self._interruptible_sleep(0.1)
                    continue

                active = mw.active_hwnd
                if active not in alive:
                    active = alive[0]
                x, y, w, h = rect

                # Chuẩn bị + xếp: active trên cùng, các cửa sổ khác ngay dưới.
                for hwnd in alive:
                    if hwnd not in self._ensured:
                        self._ensured.add(hwnd)
                        try:
                            controller_for_hwnd(hwnd).ensure_windowed()
                        except Exception:
                            pass
                    if win32gui.IsIconic(hwnd):
                        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    self._make_borderless(hwnd)

                win32gui.SetWindowPos(
                    active, win32con.HWND_TOP, x, y, w, h,
                    win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE)
                below = active
                for hwnd in alive:
                    if hwnd == active:
                        continue
                    win32gui.SetWindowPos(
                        hwnd, below, x, y, w, h,
                        win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE)
                    below = hwnd
            except Exception as e:
                logging.debug(f"[Arranger] Lỗi vòng lặp: {e}")

            if not self._interruptible_sleep(0.1):
                break

        # Cleanup — phục hồi toàn bộ cửa sổ
        for hwnd in list(self._orig_styles.keys()):
            self._restore_window(hwnd)
        logging.info("[Arranger] Window Arranger stopped")

    def stop(self):
        self._running = False


# ============================================================
# CỬA SỔ CHÍNH
# ============================================================
class MainWindow(QMainWindow):
    def __init__(self, is_admin=True, username="admin"):
        super().__init__()
        self.is_admin = is_admin
        self.username = username
        self.setWindowTitle(f"{APP_TITLE} v{APP_VERSION} — Bản PC")
        self.resize(GAME_FIXED_W + 480, GAME_FIXED_H + 140)
        self.apply_dark_theme()

        self.windows = []       # list[dict] kết quả quét
        self.main_hwnd = None   # cửa sổ đang hiển thị (active)
        self.sub_hwnds = []     # các cửa sổ game còn lại (xếp dưới, cùng rect)
        self.active_hwnd = None # cửa sổ nằm trên cùng trong khu vực game
        self.show_all_mode = False   # True = trả mọi cửa sổ về vị trí gốc
        self.bots = {}          # hwnd -> PCAutoThread
        self.selected_hwnd = None
        self._fallback_mode = False   # True khi không tự nhận diện được game
        self._start_time = time.time()

        # widget theo hwnd (bảng nhân vật)
        self.table_radios = {}        # hwnd -> QRadioButton
        self.table_play_buttons = {}  # hwnd -> QPushButton
        self.table_stop_buttons = {}  # hwnd -> QPushButton
        self.row_of_hwnd = {}         # hwnd -> row index

        self.radio_group = QButtonGroup(self)
        self.radio_group.setExclusive(True)
        self.radio_group.buttonClicked.connect(self._on_radio_clicked)

        self.init_ui()
        self._setup_logging()

        # Thread xếp cửa sổ game đè lên khu vực game
        self.arranger = PCWindowArranger(self)
        self.arranger.start()

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start(1000)

        # Tự quét lại mỗi 3s cho tới khi thấy cửa sổ (game có thể chưa mở xong)
        self._auto_scan_timer = QTimer(self)
        self._auto_scan_timer.timeout.connect(self._auto_rescan)
        self._auto_scan_timer.start(3000)

        self.scan_windows()

    def _auto_rescan(self):
        if not self.windows:
            self.scan_windows()
        else:
            self._auto_scan_timer.stop()

    # ----------------------------------------------------------
    def apply_dark_theme(self):
        self.setStyleSheet(DARK_QSS)

    # ----------------------------------------------------------
    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        root.addWidget(self.create_top_control_bar())

        self._dashboard_splitter = QSplitter(Qt.Horizontal)

        # Khu vực game — placeholder, cửa sổ game thật đè lên
        self.game_panel = QWidget()
        self.game_panel.setStyleSheet(
            "background-color:#0a0a0f; border:2px dashed #2c2e33;")
        self.game_panel.setMinimumSize(GAME_FIXED_W, GAME_FIXED_H)
        self.game_panel.setSizePolicy(QSizePolicy.Expanding,
                                      QSizePolicy.Expanding)
        gl = QVBoxLayout(self.game_panel)
        gl.setContentsMargins(0, 0, 0, 0)
        self.lbl_placeholder = QLabel(
            "🎮 KHU VỰC GAME\n\n"
            "Cửa sổ Thần Long Mobile sẽ được đưa vào đây khi bấm\n"
            "[🔍 Quét cửa sổ game] (luôn đúng 1280x720).\n\n"
            "Mọi cửa sổ đều giữ nguyên 1280x720 — chọn nhân vật ở bảng\n"
            "bên phải hoặc ô [Cửa sổ] để chuyển cửa sổ hiển thị (tuyệt đối 1:1).",
            self.game_panel)
        self.lbl_placeholder.setObjectName("placeholder")
        self.lbl_placeholder.setAlignment(Qt.AlignCenter)
        gl.addWidget(self.lbl_placeholder)
        self._dashboard_splitter.addWidget(self.game_panel)

        # Bảng điều khiển (phải)
        tool_panel = QWidget()
        tool_panel.setMinimumWidth(340)
        tl = QVBoxLayout(tool_panel)
        tl.setContentsMargins(2, 2, 2, 2)
        tl.setSpacing(4)
        tl.addWidget(self.create_character_table())
        tl.addWidget(self.create_tabs())
        self._dashboard_splitter.addWidget(tool_panel)

        self._dashboard_splitter.setStretchFactor(0, 7)
        self._dashboard_splitter.setStretchFactor(1, 3)
        self._dashboard_splitter.setChildrenCollapsible(False)
        root.addWidget(self._dashboard_splitter, stretch=1)

    def game_hwnds(self):
        """Danh sách cửa sổ đang được nhúng vào khu vực game."""
        seen, out = set(), []
        for h in ([self.main_hwnd] + list(self.sub_hwnds)):
            if h and h not in seen:
                seen.add(h)
                out.append(h)
        return out

    def game_rect(self):
        """Rect tuyệt đối 1280x720 của khu vực game trên màn hình."""
        try:
            if not self.game_panel or not self.game_panel.isVisible():
                return None
            gp_tl = self.game_panel.mapToGlobal(self.game_panel.rect().topLeft())
            return (gp_tl.x(), gp_tl.y(), GAME_FIXED_W, GAME_FIXED_H)
        except Exception as e:
            logging.debug(f"[Dashboard] game_rect: {e}")
            return None

    # ----------------------------------------------------------
    def create_top_control_bar(self):
        bar = QFrame()
        bar.setObjectName("topBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(8)

        self.lbl_title = QLabel(
            f"<b>{APP_TITLE}</b> "
            f"<span style='color:#4CAF50;'>v{APP_VERSION}</span> — Universal Auto Bot")
        self.lbl_title.setObjectName("title")
        lay.addWidget(self.lbl_title)

        self.lbl_user_info = QLabel(f"👑 Admin  <b>{self.username}</b>")
        self.lbl_user_info.setObjectName("badge")
        lay.addWidget(self.lbl_user_info)

        self.lbl_running_count = QLabel("🎮 0 acc đang chạy")
        lay.addWidget(self.lbl_running_count)

        self.lbl_usage_time = QLabel("⏱️ 00:00:00")
        self.lbl_usage_time.setObjectName("timer")
        lay.addWidget(self.lbl_usage_time)
        lay.addStretch(1)

        self.btn_refresh = QPushButton("🔍 Quét cửa sổ game")
        self.btn_refresh.clicked.connect(self.scan_windows)
        lay.addWidget(self.btn_refresh)

        self.btn_show_all = QPushButton("👁 Hiện All")
        self.btn_show_all.setStyleSheet(
            "background:#8f3f3f; border-color:#b05050; color:#ffeaea;"
            "border-radius:5px; padding:6px 12px; font-weight:bold;")
        self.btn_show_all.clicked.connect(self._toggle_show_all)
        lay.addWidget(self.btn_show_all)

        self.btn_stop_all = QPushButton("⏹ DỪNG HẾT")
        self.btn_stop_all.setObjectName("btnStop")
        self.btn_stop_all.clicked.connect(self.stop_all_bots)
        lay.addWidget(self.btn_stop_all)

        self.btn_exit = QPushButton("Thoát")
        self.btn_exit.clicked.connect(self.close)
        lay.addWidget(self.btn_exit)
        return bar

    # ----------------------------------------------------------
    def create_character_table(self):
        box = QGroupBox("🎮 Bảng nhân vật")
        v = QVBoxLayout(box)
        v.setContentsMargins(4, 4, 4, 4)

        self.table = QTableWidget(0, 12)
        self.table.setHorizontalHeaderLabels(
            ["Tab", "ID", "Tên", "Vàng", "Trị liệu", "Chu kì", "Tổ đội",
             "Status", "Action Train", "Action", "Sync", "Team"])
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        for col, w in [(0, 42), (1, 50), (3, 50), (4, 62), (5, 72),
                       (6, 55), (7, 112), (8, 92), (9, 100), (10, 50),
                       (11, 60)]:
            self.table.setColumnWidth(col, w)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setMaximumHeight(160)
        self.table.itemSelectionChanged.connect(self._on_table_select)
        v.addWidget(self.table)
        return box

    # ----------------------------------------------------------
    def create_tabs(self):
        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self.create_tab_main_activity(),
                               "🎯 Hoạt động chính")
        self.tab_widget.addTab(self._build_tab_chart(), "📈 Biểu đồ Vàng")
        self.tab_widget.addTab(self._build_tab_adb(), "⚙️ ADB")
        return self.tab_widget

    def create_tab_main_activity(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        # ── Cấu hình chuỗi Auto ──
        cfg = QGroupBox("⚙️ Cấu hình chuỗi Auto")
        g = QGridLayout(cfg)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(6)

        self.cb_mode = QComboBox()
        self.cb_mode.addItems([
            "🚀 Chạy Full (P1→P2→Train)",
            "⚔️ P1 — Tạo quân đoàn",
            "💬 P2 — Chat @GOTO",
            "🐎 Auto Train",
        ])
        self.cb_mode.setStyleSheet("color:#7fd8a8; font-weight:bold;")
        g.addWidget(QLabel("Mode:"), 0, 0)
        g.addWidget(self.cb_mode, 0, 1)

        self.cb_config_win = QComboBox()
        self.cb_config_win.currentIndexChanged.connect(self._on_config_win_changed)
        g.addWidget(QLabel("Cửa sổ:"), 0, 2)
        g.addWidget(self.cb_config_win, 0, 3)

        self.cb_map = QComboBox()
        self.cb_map.addItems(sorted(TRAIN_LOCATIONS.keys()))
        self.cb_map.currentIndexChanged.connect(self._update_spots)
        g.addWidget(QLabel("Map:"), 1, 0)
        g.addWidget(self.cb_map, 1, 1)

        self.cb_spot = QComboBox()
        self.cb_spot.currentIndexChanged.connect(self._update_goto)
        g.addWidget(QLabel("Bãi train:"), 1, 2)
        g.addWidget(self.cb_spot, 1, 3)

        self.le_goto = QLineEdit()
        self.le_goto.setReadOnly(True)
        self.le_goto.setStyleSheet(
            "background-color:#3a3520; color:#ffe08a; font-weight:bold;")
        g.addWidget(QLabel("Lệnh di chuyển:"), 2, 0)
        g.addWidget(self.le_goto, 2, 1, 1, 3)

        self.cb_click = QComboBox()
        self.cb_click.addItems(["🖱️ Ngầm (không chiếm chuột)", "🎯 Thật (foreground)"])
        g.addWidget(QLabel("Chế độ click:"), 3, 0)
        g.addWidget(self.cb_click, 3, 1)

        self.btn_test = QPushButton("🔍 Test click")
        self.btn_test.clicked.connect(self._test_click)
        g.addWidget(self.btn_test, 3, 2)

        self.lbl_hint = QLabel(
            "Chọn cửa sổ (radio/Tab ở bảng) → chọn Mode → bấm ▶ Play ở cột Action.")
        self.lbl_hint.setWordWrap(True)
        self.lbl_hint.setStyleSheet("color:#888; font-size:12px;")
        g.addWidget(self.lbl_hint, 4, 0, 1, 4)

        lay.addWidget(cfg)

        # ── Tiến trình hoạt động (user) ──
        prog = QGroupBox("📋 Tiến trình hoạt động")
        pv = QVBoxLayout(prog)
        pv.setContentsMargins(4, 4, 4, 4)
        self.user_log_box = QPlainTextEdit()
        self.user_log_box.setReadOnly(True)
        self.user_log_box.setMaximumHeight(110)
        self.user_log_box.setStyleSheet(
            "background-color:#0f172a; color:#93c5fd; border:1px solid #1E40AF;"
            "border-radius:5px; font-family:Consolas,monospace; font-size:12px;")
        pv.addWidget(self.user_log_box)
        lay.addWidget(prog)

        # ── Nhật ký chi tiết (Admin) ──
        log = QGroupBox("📜 Nhật ký chi tiết (Admin)")
        lv = QVBoxLayout(log)
        lv.setContentsMargins(4, 4, 4, 4)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setStyleSheet(
            "background-color:#0a0f0a; color:#22C55E; border:1px solid #2f6f4f;"
            "border-radius:5px; font-family:Consolas,monospace; font-size:12px;")
        lv.addWidget(self.log_box)
        lay.addWidget(log, stretch=1)

        self._update_spots()
        return w

    def _build_tab_chart(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("📈 Biểu đồ Vàng (chưa triển khai cho bản PC)."))
        lay.addStretch(1)
        return w

    def _build_tab_adb(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("⚙️ Cài đặt ADB không dùng cho bản PC. "
                             "Dùng tab [Hoạt động chính] để chạy."))
        lay.addStretch(1)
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
        return f"{(hwnd & 0xFFFF):04X}"

    # ----------------------------------------------------------
    def _setup_logging(self):
        handler = _GuiLogHandler(self)
        handler.setFormatter(logging.Formatter("%H:%M:%S %(levelname)s %(message)s"))
        root = logging.getLogger()
        root.addHandler(handler)
        root.setLevel(logging.INFO)

    def append_log(self, text, level="INFO"):
        """Log chi tiết vào ô xanh (Admin)."""
        color = "#22C55E"
        if level == "WARNING":
            color = "#F59E0B"
        elif level in ("ERROR", "CRITICAL"):
            color = "#EF4444"
        elif level == "ACTION":
            color = "#38BDF8"
        html = f"<span style='color:{color};'>[{level}]</span> {text}"
        try:
            self.log_box.appendHtml(html)
            sb = self.log_box.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    def append_progress(self, text, is_step=False):
        """Log tiến trình thân thiện vào ô xanh dương (user)."""
        color = "#FBBF24" if is_step else "#93C5FD"
        html = f"<span style='color:{color};'>{text}</span>"
        try:
            self.user_log_box.appendHtml(html)
            sb = self.user_log_box.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    # ----------------------------------------------------------
    # QUÉT CỬA SỔ GAME
    # ----------------------------------------------------------
    def scan_windows(self):
        self.show_all_mode = False
        self.btn_show_all.setText("👁 Hiện All")
        ctrl = get_controller()
        try:
            all_wins = ctrl.list_windows()
        except Exception as e:
            self.append_log(f"Quét cửa sổ thất bại: {e}", "ERROR")
            return

        # Ưu tiên cửa sổ nhận diện là game; nếu không có thì liệt kê TẤT CẢ
        # cửa sổ để người dùng tự chọn (client game có thể đặt tên khác).
        game_wins = [w for w in all_wins if w["is_game"]]
        self._fallback_mode = not game_wins
        wins = game_wins if game_wins else all_wins

        if all_wins:
            preview = " | ".join(w["title"][:24] for w in all_wins[:8])
            self.append_log(f"Ứng viên ({len(all_wins)}): {preview}")

        self.windows = wins
        if not wins:
            self.main_hwnd = None
            self.sub_hwnds = []
            self.active_hwnd = None
            self.lbl_placeholder.setVisible(True)
            self._populate_table([])
            self._rebuild_win_combo()
            self.append_log("Không thấy cửa sổ nào — hãy mở game trước.",
                            "WARNING")
            return

        self.lbl_placeholder.setVisible(False)
        ordered = sorted(wins, key=lambda x: -(x["w"] * x["h"]))
        hwnds = [w["hwnd"] for w in ordered]

        if self._fallback_mode:
            # Không nhận diện được tên game -> không tự nhúng. Người dùng
            # chọn đúng cửa sổ game ở bảng/ô [Cửa sổ] thì cửa sổ đó được
            # đưa vào khu vực game (1280x720 tuyệt đối).
            if self.active_hwnd not in hwnds:
                self.main_hwnd = None
                self.sub_hwnds = []
                self.active_hwnd = None
            self.append_log(
                "Không tự nhận diện được tên game — đã liệt kê tất cả cửa sổ. "
                "Chọn đúng cửa sổ game ở cột [Tab] để đưa vào KHU VỰC GAME.",
                "WARNING")
        else:
            if self.active_hwnd not in hwnds:
                self.active_hwnd = hwnds[0]
            self.main_hwnd = self.active_hwnd
            self.sub_hwnds = [h for h in hwnds if h != self.active_hwnd]
            if self.selected_hwnd is None:
                self.selected_hwnd = self.active_hwnd

            # Ép mọi cửa sổ game render đúng 1280x720 (registry, cần restart
            # game 1 lần để Unity áp dụng).
            try:
                if controller_for_hwnd(self.active_hwnd).write_resolution(
                        GAME_FIXED_W, GAME_FIXED_H):
                    self.append_log(
                        "Đã ghi registry 1280x720 windowed — restart game 1 "
                        "lần để render đúng chuẩn 720p.")
            except Exception:
                pass

        self._update_capture_mode()
        self._populate_table(ordered)
        self._rebuild_win_combo()
        main_txt = (f"0x{self.active_hwnd:X}" if self.active_hwnd
                    else "(chưa chọn)")
        self.append_log(
            f"Quét thấy {len(wins)} cửa sổ. Đang hiển thị: {main_txt} "
            f"({len(self.game_hwnds())} cửa sổ xếp chồng 1280x720).")

    def _update_capture_mode(self):
        """Nhiều cửa sổ xếp chồng -> cấm fallback chụp màn hình (tránh
        chụp nhầm cửa sổ đang nổi lên trên)."""
        hwnds = self.game_hwnds()
        multi = len(hwnds) > 1
        for h in hwnds:
            try:
                controller_for_hwnd(h).allow_screen_fallback = not multi
            except Exception:
                pass

    def _toggle_show_all(self):
        self.show_all_mode = not self.show_all_mode
        if self.show_all_mode:
            self.btn_show_all.setText("👁 Nhúng lại")
            self.append_log(
                "Đã trả tất cả cửa sổ game về vị trí gốc. Bấm [Nhúng lại] "
                "để xếp lại vào khu vực game.", "WARNING")
        else:
            self.btn_show_all.setText("👁 Hiện All")
            self.append_log("Đã nhúng lại các cửa sổ game vào khu vực game.")

    def _set_active(self, hwnd):
        """Chuyển cửa sổ hiển thị (swap). Mọi cửa sổ vẫn giữ 1280x720."""
        if hwnd is None:
            return
        if self.show_all_mode:
            self.show_all_mode = False
            self.btn_show_all.setText("👁 Hiện All")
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

    def _populate_table(self, wins):
        for b in list(self.radio_group.buttons()):
            self.radio_group.removeButton(b)
        self.table.setRowCount(0)
        self.table_radios.clear()
        self.table_play_buttons.clear()
        self.table_stop_buttons.clear()
        self.row_of_hwnd.clear()

        for w in wins:
            r = self.table.rowCount()
            self.table.insertRow(r)
            hwnd = w["hwnd"]
            self.row_of_hwnd[hwnd] = r

            # 0: Tab (radio chọn cửa sổ)
            radio = QRadioButton()
            radio.setProperty("hwnd", hwnd)
            self.radio_group.addButton(radio)
            self.table.setCellWidget(r, 0, self._center_widget(radio))
            self.table_radios[hwnd] = radio

            # 1: ID
            self.table.setItem(r, 1, QTableWidgetItem(self._short_id(hwnd)))

            # 2: Tên
            self.table.setItem(r, 2, QTableWidgetItem(w["title"]))

            # 3: Vàng
            gold = QTableWidgetItem("—")
            gold.setForeground(QColor("#9CA3AF"))
            self.table.setItem(r, 3, gold)

            # 4: Trị liệu
            heal = QCheckBox()
            heal.setChecked(True)
            self.table.setCellWidget(r, 4, self._center_widget(heal))

            # 5: Chu kì
            spin = QSpinBox()
            spin.setRange(1, 120)
            spin.setValue(10)
            spin.setSuffix(" p")
            self.table.setCellWidget(r, 5, spin)

            # 6: Tổ đội
            self.table.setCellWidget(r, 6, self._center_widget(QCheckBox()))

            # 7: Status
            running = (hwnd in self.bots) and self.bots[hwnd].isRunning()
            status = QTableWidgetItem("⏱️ Đang chạy" if running else "Chưa Bật Auto")
            status.setForeground(QColor("#F59E0B" if running else "#9CA3AF"))
            self.table.setItem(r, 7, status)

            # 8: Action Train (pause + sell) — chưa triển khai
            train_w = QWidget()
            train_l = QHBoxLayout(train_w)
            train_l.setContentsMargins(0, 0, 0, 0)
            train_l.setSpacing(2)
            for txt in ("⏸", "💰"):
                b = QPushButton(txt)
                b.setEnabled(False)
                b.setStyleSheet(DISABLED_BTN_STYLE)
                train_l.addWidget(b)
            self.table.setCellWidget(r, 8, train_w)

            # 9: Action (play + stop)
            act_w = QWidget()
            act_l = QHBoxLayout(act_w)
            act_l.setContentsMargins(0, 0, 0, 0)
            act_l.setSpacing(2)
            btn_play = QPushButton("▶")
            btn_play.setStyleSheet(PLAY_ENABLED_STYLE)
            btn_play.clicked.connect(lambda _, h=hwnd: self._start_auto_worker(h))
            btn_stop = QPushButton("■")
            btn_stop.setStyleSheet(STOP_ENABLED_STYLE)
            btn_stop.clicked.connect(lambda _, h=hwnd: self._stop_auto_worker(h))
            act_l.addWidget(btn_play)
            act_l.addWidget(btn_stop)
            self.table.setCellWidget(r, 9, act_w)
            self.table_play_buttons[hwnd] = btn_play
            self.table_stop_buttons[hwnd] = btn_stop

            # 10: Sync
            sync = QCheckBox()
            sync.setEnabled(False)
            self.table.setCellWidget(r, 10, self._center_widget(sync))

            # 11: Team (ẩn — bản PC chưa cần)
            team_combo = QComboBox()
            team_combo.setVisible(False)
            self.table.setCellWidget(r, 11, team_combo)

        if self.selected_hwnd in self.table_radios:
            self.table_radios[self.selected_hwnd].setChecked(True)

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

    def _on_table_select(self):
        row = self.table.currentRow()
        if row < 0:
            return
        for hwnd, r in self.row_of_hwnd.items():
            if r == row:
                self._set_active(hwnd)
                break

    # ----------------------------------------------------------
    # CẬP NHẬT ĐỊNH KỲ
    # ----------------------------------------------------------
    def _update_clock(self):
        sec = int(time.time() - self._start_time)
        self.lbl_usage_time.setText(
            f"⏱️ {sec//3600:02d}:{(sec%3600)//60:02d}:{sec%60:02d}")
        running = sum(1 for b in self.bots.values() if b.isRunning())
        self.lbl_running_count.setText(f"🎮 {running} acc đang chạy")

    # ----------------------------------------------------------
    # MAP / SPOT -> @GOTO
    # ----------------------------------------------------------
    def _update_spots(self):
        self.cb_spot.clear()
        info = TRAIN_LOCATIONS.get(self.cb_map.currentText())
        if info:
            for name in sorted(info["spots"].keys()):
                self.cb_spot.addItem(name)
        self._update_goto()

    def _update_goto(self):
        info = TRAIN_LOCATIONS.get(self.cb_map.currentText())
        spot = self.cb_spot.currentText()
        if info and spot in info["spots"]:
            x, y = info["spots"][spot]
            self.le_goto.setText(make_goto_cmd(info["goto_map_id"], x, y))
        else:
            self.le_goto.setText("")

    # ----------------------------------------------------------
    # ĐIỀU KHIỂN BOT
    # ----------------------------------------------------------
    def _mode_key(self):
        return ["full", "p1", "p2", "train"][self.cb_mode.currentIndex()]

    def _click_mode(self):
        return "background" if self.cb_click.currentIndex() == 0 else "real"

    def _start_auto_worker(self, hwnd):
        if hwnd is None:
            QMessageBox.warning(self, "Chưa chọn",
                                "Chọn 1 cửa sổ game trước.")
            return
        old = self.bots.get(hwnd)
        if old is not None and old.isRunning():
            QMessageBox.information(self, "Đang chạy", "Cửa sổ này đang chạy bot.")
            return
        ctrl = controller_for_hwnd(hwnd)
        ctrl.click_mode = self._click_mode()
        goto = self.le_goto.text().strip() or "@GOTO_64_85_252"
        bot = PCBotThread(hwnd, goto, self._mode_key())
        bot.log.connect(self._on_bot_log)
        bot.phase_changed.connect(self._on_phase)
        bot.finished_ok.connect(lambda r, h=hwnd: self._on_bot_done(h, r))
        self.bots[hwnd] = bot
        bot.start()
        self._set_status(hwnd, "⏱️ Đang chạy", "#F59E0B")
        self._set_buttons_running(hwnd, True)
        self.append_progress(
            f"▶ Chạy [{self._mode_key()}] trên 0x{hwnd:X} (click={ctrl.click_mode})")

    def _stop_auto_worker(self, hwnd):
        bot = self.bots.get(hwnd)
        if bot is not None and bot.isRunning():
            bot.stop()
            self.append_progress(f"■ Gửi lệnh dừng 0x{hwnd:X}...")

    def stop_all_bots(self):
        for hwnd in list(self.bots.keys()):
            self._stop_auto_worker(hwnd)
        self.append_log("Đã gửi lệnh DỪNG HẾT.", "WARNING")

    def _test_click(self):
        if self.selected_hwnd is None:
            QMessageBox.warning(self, "Chưa chọn", "Chọn 1 cửa sổ game trước.")
            return
        ctrl = controller_for_hwnd(self.selected_hwnd)
        ctrl.click_mode = self._click_mode()
        self.append_progress(
            f"Test click tâm màn hình (mode={ctrl.click_mode})...")
        ok = ctrl.click_720(640, 360, hold=0.08)
        self.append_log(
            f"Test click ({ctrl.click_mode}) -> {'OK' if ok else 'LỖI'}",
            "ACTION")

    def _on_bot_log(self, t, level, msg):
        self.append_log(f"[{t}] {msg}", level)

    def _on_phase(self, phase):
        self.append_progress(f"→ {phase}", is_step=True)

    def _on_bot_done(self, hwnd, reason):
        self.append_progress(f"✔ Kết thúc 0x{hwnd:X} ({reason})")
        self._set_status(hwnd, "Chưa Bật Auto", "#9CA3AF")
        self._set_buttons_running(hwnd, False)

    def _set_status(self, hwnd, text, color):
        r = self.row_of_hwnd.get(hwnd)
        if r is None or r >= self.table.rowCount():
            return
        item = QTableWidgetItem(text)
        item.setForeground(QColor(color))
        self.table.setItem(r, 7, item)

    def _set_buttons_running(self, hwnd, running):
        play = self.table_play_buttons.get(hwnd)
        stop = self.table_stop_buttons.get(hwnd)
        if play:
            play.setEnabled(not running)
            play.setStyleSheet(DISABLED_BTN_STYLE if running else PLAY_ENABLED_STYLE)
        if stop:
            stop.setEnabled(running)
            stop.setStyleSheet(STOP_ENABLED_STYLE if running else DISABLED_BTN_STYLE)

    # ----------------------------------------------------------
    def closeEvent(self, event):
        try:
            self._auto_scan_timer.stop()
            self._clock_timer.stop()
        except Exception:
            pass
        try:
            self.arranger.stop()
            self.arranger.wait(1500)
        except Exception:
            pass
        try:
            for bot in list(self.bots.values()):
                bot.stop()
        except Exception:
            pass
        super().closeEvent(event)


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
