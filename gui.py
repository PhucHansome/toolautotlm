"""
Module Giao diện Người dùng (PyQt5) - Universal Auto Bot v23.9
- v23.9: Thêm PHASE 7 (nút test) — gửi @GOTO → click link → arrival → train
         + Bật build @GOTO động từ combo Map + Bãi (bỏ hard-code)
         + Thêm preview label @GOTO + nút Phase 7 ở tab Hoạt động chính
         + Fix overlay: loại trừ cửa sổ CMD/BAT của tool
- v23.8: Gộp UI còn 2 tab: [🎯 Hoạt động chính] + [⚙️ Quản lý Giả lập & ADB]
- v23.7: AutoRunnerThread LẶP VÔ HẠN + cycle_signal + global stop flag
"""
import math
import os
import time
import logging
import numpy as np
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QTableWidget, QTableWidgetItem, QHeaderView, QTabWidget,
    QPushButton, QLabel, QLineEdit, QSpinBox, QDoubleSpinBox, QCheckBox, QComboBox,
    QPlainTextEdit, QGroupBox, QProgressBar, QMessageBox, QFrame,
    QFileDialog, QAbstractItemView, QSizePolicy
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread, QPropertyAnimation, QPoint, QEasingCurve
from PyQt5.QtGui import QFont, QColor, QIcon


# ⭐ v24.14: Signal bridge cho LicenseCheckerThread
class _LicenseSignalBridge(QObject):
    """Bridge để LicenseCheckerThread emit signal vào main thread."""
    invalid = pyqtSignal(str)
    check_done = pyqtSignal(bool, dict)


from config import (
    MAP_CONFIGS, DEFAULT_SETTINGS, APP_TITLE, APP_VERSION,
    TRAIN_LOCATIONS, DEFAULT_TRAIN_MAP, DEFAULT_CYCLE_MINUTES,
    MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES,
)
from bot_logic import BotWorkerThread
from adb_controller import ADBController
from team_manager import (
    set_global_stop, reset_global_stop, is_global_stop,
    set_current_emu, get_current_emu,
    set_hijack, is_hijacked, clear_hijack,   # ⭐ v23.35
    set_disconnect, is_disconnected, clear_disconnect, # ⭐ FIX: Import hàm xử lý mất kết nối
    set_train_spot, get_train_spot, has_train_spot, clear_train_spot, # ⭐ v25.3
    clear_all_screenshots,   # ⭐ v25.7
)

from PyQt5.QtGui import QPainter, QPen, QColor, QFont
from PyQt5.QtCore import QPointF

class LineChartWidget(QWidget):
    """Widget tự vẽ biểu đồ đường (Line Chart) chuẩn Dashboard"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = []  # List các tuple (x_giây, y_vàng)
        self.setMinimumHeight(300)
        self.setStyleSheet("background-color: #18181B; border-radius: 8px;")

    def setData(self, data):
        self.data = data
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        w = self.width()
        h = self.height()
        margin_left = 80
        margin_bottom = 40
        margin_top = 20
        margin_right = 30
        
        painter.fillRect(0, 0, w, h, QColor("#18181B"))
        
        if not self.data:
            painter.setPen(QColor("#71717A"))
            painter.drawText(0, 30, w, 30, Qt.AlignCenter, "Chưa có dữ liệu giao dịch (Đang chờ chu kỳ bán đầu tiên...)")

        # ⭐ FIX: TRỤC X THÔNG MINH (Tự động chọn mốc chia đẹp)
        max_data_x = max([d[0] for d in self.data]) if self.data else 0.0
        
        min_x = 0.0  # Luôn bắt đầu từ 00:00 ở mép trái
        
        # Thuật toán tìm khoảng chia đẹp (Nice Interval)
        if max_data_x <= 1.0:
            max_x = 1.0
            step = 0.2 # Chia mốc 12 phút (0.2h)
        else:
            # Chọn step sao cho số khoảng chia nằm trong khoảng 4 - 6
            raw_step = max_data_x / 5.0
            if raw_step <= 1: step = 1
            elif raw_step <= 2: step = 2
            elif raw_step <= 3: step = 3
            elif raw_step <= 6: step = 6
            elif raw_step <= 12: step = 12
            elif raw_step <= 24: step = 24
            else: step = math.ceil(raw_step / 24.0) * 24  # Nếu quá dài thì chia theo ngày
            
            # Kéo dài max_x lên mốc chia đẹp gần nhất
            max_x = math.ceil(max_data_x / step) * step
            if max_x == max_data_x:
                max_x += step

        # ⭐ Trục Y tự động scale mịn hơn (thêm mốc 20, 50)
        max_y_data = max([d[1] for d in self.data] + [10])
        if max_y_data <= 20: max_y = 20
        elif max_y_data <= 50: max_y = 50
        elif max_y_data <= 100: max_y = 100
        elif max_y_data <= 500: max_y = 500
        elif max_y_data <= 1000: max_y = 1000
        elif max_y_data <= 10000: max_y = 10000
        elif max_y_data <= 100000: max_y = 100000
        else: max_y = math.ceil(max_y_data / 100000) * 100000
        
        # Vẽ lưới
        painter.setPen(QPen(QColor("#27272A"), 1))
        
        # Trục Y
        for i in range(6):
            y_val = int(max_y * i / 5)
            y_pos = int(h - margin_bottom - ((h - margin_top - margin_bottom) * i / 5))
            painter.drawLine(margin_left, y_pos, w - margin_right, y_pos)
            painter.setPen(QColor("#A1A1AA"))
            
            if y_val >= 1000:
                y_str = f"{y_val//1000}k"
            else:
                y_str = str(y_val)
            painter.drawText(5, y_pos + 5, y_str)
            painter.setPen(QPen(QColor("#27272A"), 1))

        # Trục X (Sử dụng step đã tính ở trên để chia mốc cho đẹp)
        num_ticks = int(max_x / step) + 1
        for i in range(num_ticks):
            x_val = min_x + i * step
            
            # Tính vị trí pixel
            x_pos = int(margin_left + ((w - margin_left - margin_right) * (x_val / max_x)))
            painter.drawLine(x_pos, margin_top, x_pos, h - margin_bottom)
            painter.setPen(QColor("#A1A1AA"))
            
            # Đổi ra giờ và phút
            total_minutes = int(x_val * 60)
            hour = total_minutes // 60
            minute = total_minutes % 60
            painter.drawText(x_pos - 15, h - 10, f"{hour:02d}:{minute:02d}")
            painter.setPen(QPen(QColor("#27272A"), 1))

        # Vẽ đường biểu đồ
        pen = QPen(QColor("#F59E0B"), 2) 
        painter.setPen(pen)
        
        points = []
        for x_val, y_val in self.data:
            if x_val < min_x or x_val > max_x:
                continue
                
            # Tính tỷ lệ phần trăm vị trí của điểm so với khung
            ratio_x = (x_val - min_x) / (max_x - min_x)
            px = margin_left + ratio_x * (w - margin_left - margin_right)
            py = h - margin_bottom - (y_val / max_y) * (h - margin_top - margin_bottom)
            points.append(QPointF(px, py))
            
        if len(points) > 1:
            painter.drawPolyline(*points)
            
        if points:
            painter.setBrush(QColor("#F59E0B"))
            painter.drawEllipse(points[-1], 4, 4)

class MarqueeLabel(QWidget):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setMinimumHeight(32)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        
        self.label = QLabel(text, self)
        self.label.setStyleSheet("color: #22C55E; font-weight: bold; font-size: 14px; background: transparent;")
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents, True) 
        
        self._text = text
        self.label.setText(text)
        self.label.adjustSize()
        
        self.offset_x = self.width()
        
        # Sử dụng QTimer thay vì QPropertyAnimation để không bị ảnh hưởng bởi Overlay
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.timer.start(30) # 30ms ~ 33 FPS

    def setText(self, text):
        self._text = text
        self.label.setText(text)
        self.label.adjustSize()
        # KHÔNG reset offset_x ở đây để chữ không bị giật lùi về đầu mỗi giây

    def _step(self):
        w = self.width()
        tw = self.label.width()
        
        if w <= 0 or tw <= 0: return
        
        h = self.height()
        y_pos = (h - self.label.height()) // 2
        
        # ⭐ Chạy từ phải sang trái
        self.offset_x -= 2 
        
        # ⭐ Khi chữ chạy hết sang mép trái -> Reset về mép phải
        if self.offset_x < -tw:
            self.offset_x = w 
            
        self.label.move(self.offset_x, y_pos)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.offset_x = self.width()
        self._step()


class _QtLogHandler(logging.Handler):
    def __init__(self, emitter):
        super().__init__()
        self.emitter = emitter

    def emit(self, record):
        try:
            timestamp = time.strftime("%H:%M:%S", time.localtime(record.created))
            level_name = record.levelname
            if level_name == 'CRITICAL':
                level_name = 'ERROR'
            elif level_name == 'DEBUG':
                level_name = 'INFO'
            msg = self.format(record)
            self.emitter.log_signal.emit(timestamp, level_name, msg)
        except Exception:
            pass


class LogSignalEmitter(QObject):
    log_signal = pyqtSignal(str, str, str)
    status_signal = pyqtSignal(str, str, int, int, str, str)


# ====================================================================
# ⭐ v23.35: Exception nội bộ để nhảy vào vòng lặp chính khi hijack
# ====================================================================
class _HijackSkip(Exception):
    """Raise khi bị Phase 6 hijack — nhảy vào vòng lặp chính."""
    pass

# ====================================================================
# AUTO RUNNER THREAD
# ====================================================================
class AutoRunnerThread(QThread):
    phase_changed = pyqtSignal(str)
    finished_signal = pyqtSignal(str, str)
    countdown_signal = pyqtSignal(str, int)
    countdown_done = pyqtSignal(str)
    cycle_signal = pyqtSignal(str, str, str)
    # ⭐ v23.50: Signal phát khi worker dừng — kèm tổng tiền đã đãi
    money_sum_signal = pyqtSignal(str, int, int, list)
    # (emu_id, total_copper, num_cycles, deltas_list)
    # ⭐ Signal phát mỗi khi Phase 4 kết thúc — cập nhật cột "Vàng kiếm được"
    money_earned_signal = pyqtSignal(str, int)
    # (emu_id, delta_vang)
    train_state_signal = pyqtSignal(str, bool) # ⭐ MỚI

    def __init__(self, adb_ctrl, emulator_id, config, emitter):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.config = config
        self.emitter = emitter
        self.is_running = True
        self._phase56_thread = None   # ⭐ Gộp P5+P6
        # ⭐ v23.50: Lưu delta tiền mỗi chu kỳ P4
        self.money_deltas = []      # list[int] — mỗi phần tử là VÀNG kiếm được
        # ⭐ v24.27: Cache gold — không cần đọc lại money_before mỗi cycle
        self.last_known_gold = None
        # ⭐ Cờ Pause / Force Sell / Resume
        self.is_paused = False
        self.force_sell = False
        self.resume_pending = False  # ⭐ Cần chạy P1 → P2 trước khi train tiếp
        self._saved_elapsed = 0      # ⭐ Lưu giây đã đếm khi pause
        self.force_restart = False   # ⭐ FIX BUG: Khởi tạo cờ force_restart tránh lỗi AttributeError

    def _log(self, msg, level="INFO"):
        self.emitter.log_signal.emit(
            time.strftime("%H:%M:%S"), level, f"[AUTO {self.emu_id}] {msg}")

    @staticmethod
    def _fmt(sec):
        sec = int(max(0, sec))
        return f"{sec // 60:02d}:{sec % 60:02d}"

    def _emit_cycle(self, elapsed_sec, total_sec):
        self.cycle_signal.emit(self.emu_id, self._fmt(elapsed_sec), self._fmt(total_sec))

    def _should_stop(self):
        return (not self.is_running) or is_global_stop()

    def _sleep(self, seconds):
        end_time = time.time() + seconds
        while time.time() < end_time:
            if self._should_stop():
                return False
            # ⭐ v23.35: Thoát ngay khi bị Phase 6 hijack
            if is_hijacked(self.emu_id):
                return False
            time.sleep(0.1)
        return True

    def _sleep_or_hijack(self, seconds):
        """Sleep có xử lý hijack. Trả về True nếu OK, False nếu STOPPED, 'SKIP' nếu HIJACKED, 'DISCONNECTED' nếu mất mạng."""
        if not self._sleep(seconds):
            if is_hijacked(self.emu_id):
                h = self._handle_hijack()
                if h is False:
                    return False
                if h == "DISCONNECTED":
                    return "DISCONNECTED"
                return "SKIP"
            return False
        return True

    # ⭐ v23.35: Helper xử lý hijack
    def _handle_hijack(self, timeout=180.0):
        """
        Chờ Phase 6 clear hijack rồi chạy Phase 4.
        - Trả True  → đã chạy xong P4 (main nên continue/nhảy vòng lặp)
        - Trả False → user stop
        """
        self._log("⚡ BỊ HIJACK — chờ Phase 6 hồi sinh xong...", "WARNING")
        start = time.time()
        while is_hijacked(self.emu_id) and not self._should_stop():
            if time.time() - start > timeout:
                self._log("⚠️ Timeout chờ P6 — force clear hijack", "WARNING")
                clear_hijack(self.emu_id)
                break
            time.sleep(0.3)
        if self._should_stop():
            return False
        self._log("✅ Phase 6 xong — chạy Phase 4 đến bãi train")
        if not self._sleep(2.0):
            return False
        return self._run_phase_4()

    def _capture(self):
        """Chỉ capture đúng emulator của thread này — KHÔNG fallback."""
        if not self.emu_id:
            return None
        try:
            return self.adb.screencap(self.emu_id)
        except Exception:
            return None

    def _start_scanner(self, p5=True, p6=True):
        """⭐ Bật/Tắt linh hoạt P5 và P6."""
        try:
            if self._phase56_thread is not None:
                # Nếu đã chạy, chỉ cần cập nhật cờ (không cần tạo lại thread)
                self._phase56_thread.scan_p5 = p5
                self._phase56_thread.scan_p6 = p6
                return
            
            # ⭐ v24.5: Giãn interval khi nhiều acc
            n_acc = self.config.get('_running_acc_count', 1)
            interval = 4.0 if n_acc <= 5 else (5.0 if n_acc <= 7 else 6.0)
            self._phase56_thread = Phase56ScannerThread(
                self.adb, self.emu_id, self.emitter, loop_interval=interval,
                scan_p5=p5, scan_p6=p6)
            self._phase56_thread.start()
            self._log(f"👁️ Bật Scanner (P5={p5}, P6={p6}) (interval={interval}s, {n_acc} acc)")
        except Exception as e:
            self._log(f"⚠️ Không bật được Scanner: {e}", "WARNING")
            self._phase56_thread = None

    def _stop_scanner(self):
        """⭐ Tắt Phase56Scanner."""
        try:
            if self._phase56_thread is not None:
                self._phase56_thread.stop()
                # Chỉ đợi 1 giây, nếu không tắt được thì ép chết luôn
                if not self._phase56_thread.wait(1000):
                    self._log("⚠️ Phase56 bị kẹt (ADB lag) — Ép buộc tắt!", "WARNING")
                    self._phase56_thread.terminate()
                    self._phase56_thread.wait(500)
                else:
                    self._log("⏹ Đã tắt Phase56")
        except Exception as e:
            self._log(f"Lỗi khi tắt P56: {e}", "WARNING")
        self._phase56_thread = None

    def _run_phase_1(self):
        from team_manager import TeamManager
        self.phase_changed.emit("PHASE_1")
        self._emit_cycle(0, 0)
        self._log("🚀 PHASE 1 — Đồng Đội → Quân Đoàn → Xác nhận → [X]")
        tm = TeamManager(adb_ctrl=self.adb)
        # ⭐ Delay giữa các bước Phase 1 — 1.0s → 0.7s (nhanh hơn 1.2s/chu kỳ)
        STEP = 0.7
        frame = self._capture()
        if frame is None:
            self._log("❌ Không chụp được màn hình — bỏ qua Phase 1", "ERROR")
            return True
        cur_tab = tm.detect_active_tab(frame)
        if cur_tab == 'NHIEM_VU':
            self._log("➤ Đang ở tab Nhiệm Vụ — chuyển sang Đội Ngũ")
            tm.click_tab_doi_ngu(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
        elif cur_tab == 'DOI_NGU':
            self._log("✅ Đã ở tab Đội Ngũ")
        else:
            self._log("⚠️ Không xác định được tab — click Đội Ngũ")
            tm.click_tab_doi_ngu(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
        if not self._sleep(STEP): return False
        tm.click_diamond_quan_doan(
            client_mode='LDPLAYER', emu_id=self.emu_id, frame_bgr=frame)
        if not self._sleep(STEP): return False
        tm.click_xac_nhan_chu_nhan(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False
        tm.click_close_x_quan_doan(client_mode='LDPLAYER', emu_id=self.emu_id)
        self._log("✔ PHASE 1 hoàn tất")
        return True

    def _run_phase_2(self):
        from team_manager import (
            TeamManager, CHAT_INPUT_WAIT, CHAT_PASTE_SETTLE,
            has_train_spot, set_train_spot, get_train_spot)
        self.phase_changed.emit("PHASE_2")
        self._emit_cycle(0, 0)
        tm = TeamManager(adb_ctrl=self.adb)
        STEP = 0.7
        goto_text = self.config.get('goto_command', '@GOTO_3_221_186')
        # ⭐ v25.3: Train spot = phase7_goto_command (Đi đến) | fallback (Tại bãi)
        train_spot_cmd = (
            self.config.get('phase7_goto_command') or '@GOTO_2_291_171')

        _has_spot = has_train_spot(self.emu_id)

        if not _has_spot:
            # ═══════════════════════════════════════════════════════════
            # CHU KỲ 1 — 12 bước: capture train_spot_text qua Ctrl+A/C
            # ═══════════════════════════════════════════════════════════
            self._log(
                f"🚀 PHASE 2 (chu kỳ 1) — 12 bước, "
                f"đọc train_spot từ clipboard "
                f"(fallback='{train_spot_cmd}')", "ACTION")

            # [1] 3 chấm
            tm.click_chat_3_dots(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [2] Dropdown
            tm.click_chat_dropdown(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [3] Chi tiết QĐ
            tm.click_chat_dropdown_detail_quandoan(
                client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [4] Máy bay
            tm.click_chat_click_airplane(client_mode='LDPLAYER',
                                          emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [5] Click input box
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False

            # [6] Ctrl+A → Ctrl+C → đọc Clipboard → lưu train_spot_text
            # ⭐ Option B: KHÔNG paste ngầm — tin vào game auto-fill
            self._log("📋 [P2-C1] Đọc Clipboard verify train_spot...", "INFO")
            try:
                read_value = tm.select_all_and_copy(self.emu_id)
                if read_value:
                    read_value = (
                        read_value.strip()
                        .replace('\n', '')
                        .replace('\r', '')
                    )
                    if read_value.startswith('@GOTO_') or read_value.startswith('@'):
                        set_train_spot(self.emu_id, read_value)
                        self._log(
                            f"✅ [P2-C1] Đã lưu train_spot='{read_value}' "
                            f"(verify OK)", "ACTION")
                    else:
                        set_train_spot(self.emu_id, train_spot_cmd)
                        self._log(
                            f"⚠️ [P2-C1] Clipboard không phải @GOTO "
                            f"('{read_value}') → fallback '{train_spot_cmd}'",
                            "WARNING")
                else:
                    set_train_spot(self.emu_id, train_spot_cmd)
                    self._log(
                        f"⚠️ [P2-C1] Không đọc được Clipboard "
                        f"→ fallback '{train_spot_cmd}'", "WARNING")
            except Exception as e:
                set_train_spot(self.emu_id, train_spot_cmd)
                self._log(
                    f"⚠️ [P2-C1] Lỗi verify: {e} "
                    f"→ fallback '{train_spot_cmd}'", "WARNING")

            # [7] Gửi train_spot đã paste
            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [8] Input box lần 2
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False

            # [9] Paste @GOTO_2_218_199 (về Đại Lý)
            tm.paste_chat_text(goto_text, client_mode='LDPLAYER',
                                emu_id=self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE): return False

            # [10] Gửi
            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [11] Đóng popup
            tm.click_chat_click_close_popup_chat(
                client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [12] Tab QĐ
            tm.click_chat_click_turnon_tab_quandoan(
                client_mode='LDPLAYER', emu_id=self.emu_id)
            self._log("✔ PHASE 2 (chu kỳ 1) hoàn tất", "ACTION")
            return True
        else:
            # ═══════════════════════════════════════════════════════════
            # CHU KỲ 2+ — 11 bước: dùng train_spot_text đã lưu
            # ═══════════════════════════════════════════════════════════
            _saved_spot = get_train_spot(self.emu_id) or train_spot_cmd
            self._log(
                f"🚀 PHASE 2 (chu kỳ 2+) — 11 bước, "
                f"dùng train_spot='{_saved_spot}'", "ACTION")

            # [1] 3 chấm
            tm.click_chat_3_dots(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [2] Dropdown
            tm.click_chat_dropdown(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [3] Chi tiết QĐ (KHÔNG có bước Máy bay)
            tm.click_chat_dropdown_detail_quandoan(
                client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [4] Click input box
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False

            # [5] Paste train_spot đã lưu
            tm.paste_chat_text(_saved_spot, client_mode='LDPLAYER',
                                emu_id=self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE): return False

            # [6] Gửi
            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [7] Input box lần 2
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False

            # [8] Paste @GOTO_2_218_199 (về Đại Lý)
            tm.paste_chat_text(goto_text, client_mode='LDPLAYER',
                                emu_id=self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE): return False

            # [9] Gửi
            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [10] Đóng popup
            tm.click_chat_click_close_popup_chat(
                client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False

            # [11] Tab QĐ
            tm.click_chat_click_turnon_tab_quandoan(
                client_mode='LDPLAYER', emu_id=self.emu_id)
            self._log("✔ PHASE 2 (chu kỳ 2+) hoàn tất", "ACTION")
            return True

    def _run_phase_3(self):
        from team_manager import TeamManager
        self.phase_changed.emit("PHASE_3")
        self._emit_cycle(0, 0)
        self._log("🚀 PHASE 3 — Bổ sung A/B → CHECK → STEP1/2 → RETRY vô hạn")
        tm = TeamManager(adb_ctrl=self.adb)
        frame = self._capture()
        if frame is None:
            self._log("❌ Không chụp được màn hình — bỏ qua Phase 3", "ERROR")
            return True
        try:
            result = tm.execute_phase_3(
                client_mode='LDPLAYER', emu_id=self.emu_id, frame_bgr=frame,
                countdown_seconds=2.0, event_pump=None,
                run_phase_4_after=False, phase_4_use_ocr=True,
                phase_4_gate_interval=5.0, phase_4_gate_max_wait=300)
        except Exception as e:
            self._log(f"❌ PHASE 3 lỗi: {e}", "ERROR")
            return True

        status = result.get('status', 'UNKNOWN')
        if status == 'STOPPED':
            self._log("⏹ PHASE 3 bị dừng giữa chừng")
            return False
        if status == 'FAILED':
            self._log(f"❌ PHASE 3 thất bại: {result.get('reason')}", "ERROR")
            return True

        # ⭐ v24.2: Tắt P56 TRƯỚC khi vào P4 SHORT (nhân vật ở daily — an toàn)
        if self._phase56_thread is not None:
            self._log("⏹ Tắt P56 — chuẩn bị vào P4 SHORT")
            self._stop_scanner()

        # Chạy P4 short (2 click mở NPC + shop)
        self._log("🚀 P4 short — mở NPC + shop bán")
        try:
            tm.execute_phase_4_after_arrival(
                client_mode='LDPLAYER', emu_id=self.emu_id,
                event_pump=None)
        except Exception as e:
            self._log(f"⚠️ P4 short lỗi: {e}", "WARNING")

        self._log(f"✔ PHASE 3 hoàn tất (status={status})")
        return True

    def _run_phase_4(self):
        from team_manager import TeamManager
        self.phase_changed.emit("PHASE_4")
        self._emit_cycle(0, 0)
        self._log("🚀 PHASE 4 — 5 clicks + Bán (loop vô hạn) + 11 bước + post-arrival")

        tm = TeamManager(adb_ctrl=self.adb)

        # ⭐ v24.1: P5 đã gộp vào Phase56Scanner → không cần callback riêng
        # Phase56 được bật sẵn từ _start_scanner() ở vòng lặp chính

        # ⭐ Callback emit delta vàng SỚM (ngay sau khi bán, không chờ hết P4)
        def _emit_money_early(delta_vang):
            try:
                self.money_earned_signal.emit(self.emu_id, int(delta_vang))
                self._log(
                    f"💰 [Money] Cập nhật cột vàng sớm: {delta_vang:+d} vàng",
                    "ACTION")
            except Exception as e:
                self._log(f"⚠️ Lỗi emit money sớm: {e}", "WARNING")

        # ⭐ Bật P5 khi di chuyển, tắt P6
        def _start_p56_for_arrival():
            self._log("👁️ Bật P5 — di chuyển đến bãi train (tắt P6)")
            self._start_scanner(p5=True, p6=False)

        # ⭐ Đã đến bãi train: Tắt P5, Bật P6 (chuẩn bị train)
        def _stop_p56_after_arrival():
            self._log("👁️ Đến bãi train: Tắt P5, Bật P6")
            self._start_scanner(p5=False, p6=True)

        # ⭐ v24.5: Tính poll interval dựa số acc đang chạy
        n_acc = self.config.get('_running_acc_count', 1)
        poll = 2.0 if n_acc <= 4 else (3.0 if n_acc <= 7 else 4.0)
        self._log(f"⏱️ Arrival poll interval = {poll}s ({n_acc} acc)")

        # Chạy Phase 4 FULL
        result = None
        try:
            result = tm.wait_and_click_phase_4(
                client_mode='LDPLAYER',
                emu_id=self.emu_id,
                event_pump=None,
                on_chat_target_found=_start_p56_for_arrival,
                on_arrival_done=_stop_p56_after_arrival,
                on_map_changed=None,
                on_money_read=_emit_money_early,
                last_known_gold=self.last_known_gold,   # ⭐ v24.27
                arrival_poll_interval=poll,   # ⭐ v24.5
            )
        except Exception as e:
            self._log(f"❌ PHASE 4 lỗi: {e}", "ERROR")
        finally:
            # ⭐ Defensive: chắc chắn P56 tắt dù P4 crash
            if self._phase56_thread is not None:
                self._stop_scanner()

        # ⭐ v24.27: Cập nhật last_known_gold từ kết quả P4
        if result is not None:
            gold_after = result.get('gold_after')
            if gold_after is not None:
                self.last_known_gold = int(gold_after)
                self._log(
                    f"💰 [Money] last_known_gold = "
                    f"{self.last_known_gold:,} vàng", "INFO")

        # ⭐ v23.53: Track VÀNG (chỉ lưu vào list)
        if result is not None:
            try:
                gold_before = result.get('gold_before')
                gold_after = result.get('gold_after')
                if gold_after is not None and gold_before is not None:
                    delta = int(gold_after) - int(gold_before)
                    self.money_deltas.append(delta)
                    self._log(
                        f"P4 dai duoc: {delta:+d} vang "
                        f"(tong {len(self.money_deltas)} chu ky)", "ACTION")
            except Exception as e:
                self._log(f"Loi luu money delta: {e}", "WARNING")

        if result is None:
            return True
        status = result.get('status', 'UNKNOWN')
        if status == 'STOPPED':
            self._log("⏹ PHASE 4 bị dừng giữa chừng")
            return False
        if status == 'DISCONNECTED':
            self._log("🚨 PHASE 4 bị ngắt kết nối (Arrival) → Yêu cầu dừng Thread!", "ERROR")
            return "DISCONNECTED"
        if status == 'HIJACKED':
            # ⭐ v23.42: Bị HIJACK → return False để _run_phase_safe xử lý
            self._log("⚡ PHASE 4 bị HIJACK (Trọng Thương) — thoát ngay")
            return False
        if status == 'FAILED':
            self._log(f"❌ PHASE 4 thất bại: {result.get('reason')}", "ERROR")
        else:
            self._log(f"✔ PHASE 4 hoàn tất (status={status})")
        return True

    # ================================================================
    # PHASE 7 — Test flow: gửi @GOTO → click link → arrival → train
    # ================================================================
    def _run_phase_7(self):
        """
        PHASE 7 — Test:
          GĐ1: 8 bước gửi @GOTO vào chat QĐ
          GĐ2: Đọc chat line ROI (468, 686, 817, 707) → target
          GĐ3: Click link xanh (642, 698) + Bật Phase 5
          GĐ4: Chờ arrival (poll 5s, max 600s, loose ≤ 40px)
          GĐ5: Post-arrival (1078, 119) + (901, 115) + Tắt Phase 5
          GĐ6: Train countdown N phút
        """
        from team_manager import (
            TeamManager, CHAT_INPUT_WAIT, CHAT_PASTE_SETTLE)

        self.phase_changed.emit("PHASE_7")
        self._emit_cycle(0, 0)

        # ⭐ v23.38: Phase 7 đọc từ biến riêng (build từ UI)
        goto_text = self.config.get('phase7_goto_command', '')
        if not goto_text or not goto_text.startswith('@GOTO_'):
            self._log(
                f"❌ [PHASE 7] phase7_goto_command không hợp lệ: '{goto_text}'",
                "ERROR")
            return False

        self._log(f"🚀 PHASE 7 — Test gửi {goto_text} vào chat QĐ")
        tm = TeamManager(adb_ctrl=self.adb)
        STEP = 1.0

        # ========== GĐ1: 8 bước gửi chat ==========
        self._log("[PHASE 7] GĐ1 [1/8] Click 3 chấm (425, 675)")
        tm.click_chat_3_dots(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False

        self._log("[PHASE 7] GĐ1 [2/8] Click dropdown (127, 521)")
        tm.click_chat_dropdown(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False

        self._log("[PHASE 7] GĐ1 [3/8] Click Chi tiết QĐ (128, 490)")
        tm.click_chat_dropdown_detail_quandoan(
            client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False

        self._log("[PHASE 7] GĐ1 [4/8] Click ô nhập chat (77, 558)")
        tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(CHAT_INPUT_WAIT): return False

        self._log(f"[PHASE 7] GĐ1 [5/8] Paste {goto_text}")
        tm.paste_chat_text(goto_text, client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(CHAT_PASTE_SETTLE): return False

        self._log("[PHASE 7] GĐ1 [6/8] Click Gửi (362, 520)")
        tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False

        self._log("[PHASE 7] GĐ1 [7/8] Đóng popup (410, 108)")
        tm.click_chat_click_close_popup_chat(
            client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False

        self._log("[PHASE 7] GĐ1 [8/8] Bật Tab QĐ (762, 615)")
        tm.click_chat_click_turnon_tab_quandoan(
            client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(0.5): return False

        self._log("✔ [PHASE 7] GĐ1 — Đã gửi @GOTO")

        # ========== GĐ2: Đọc chat line ==========
        ROI_P7_CHAT = (468, 686, 817, 707)
        chat_target = None
        for attempt in range(3):
            if self._should_stop(): return False
            frame = self._capture()
            if frame is not None:
                chat_target = tm._read_location_from_roi(
                    frame_bgr=frame, roi_box=ROI_P7_CHAT, label="P7-Chat")
            if chat_target:
                break
            if not self._sleep(1.0): return False

        if chat_target:
            self._log(
                f"✔ [PHASE 7] GĐ2 — Target: {chat_target.get('map_name')} "
                f"({chat_target.get('x')}, {chat_target.get('y')})")
        else:
            self._log("⚠️ [PHASE 7] GĐ2 — Không đọc được target, vẫn tiếp tục")

        # ========== GĐ3: Click link xanh + Bật Phase 5 ==========
        self._log("[PHASE 7] GĐ3 — Click link xanh (642, 698)")
        tm._tap_at_720p(642, 698, client_mode='LDPLAYER', emulator_id=self.emu_id)
        if not self._sleep(2.0): return False

        # ⭐ Bật P5 (Chú ý) trong lúc di chuyển, tắt P6
        self._log("👁️ Bật P5 — bắt đầu di chuyển đến bãi train")
        self._start_scanner(p5=True, p6=False)

        try:
            # ========== GĐ4: Chờ arrival ==========
            if chat_target:
                self._log(
                    f"[PHASE 7] GĐ4 — Chờ arrival tới "
                    f"{chat_target.get('map_name')} "
                    f"({chat_target.get('x')}, {chat_target.get('y')})")
                if not self._sleep(5.0): return False

                # ⭐ v24.5: Giãn poll khi nhiều acc
                n_acc = self.config.get('_running_acc_count', 1)
                poll = 2.0 if n_acc <= 4 else (3.0 if n_acc <= 7 else 4.0)
                self._log(f"⏱️ Arrival poll interval = {poll}s ({n_acc} acc)")
                # ⭐ MỚI (P7 poll stuck-only, giống P4)
                arrival = tm.wait_for_arrival_stuck_only(
                    emulator_id=self.emu_id,
                    poll_interval=poll,
                    event_pump=None,
                    click_rescue_coord=(632, 700))

                if arrival.get('status') == 'STOPPED':
                    self._log("⏹ [PHASE 7] GĐ4 — User dừng")
                    return False
                elif arrival.get('status') == 'DISCONNECTED':
                    self._log("🚨 [PHASE 7] GĐ4 — Mất kết nối máy chủ!", "ERROR")
                    return "DISCONNECTED"
                elif arrival.get('status') == 'ARRIVED':
                    self._log(
                        f"✔ [PHASE 7] GĐ4 — Đã đến sau "
                        f"{arrival.get('attempts')} poll "
                        f"({arrival.get('elapsed', 0):.0f}s)")
                else:
                    self._log(
                        "⚠️ [PHASE 7] GĐ4 — TIMEOUT — chấp nhận chạy tiếp")
            else:
                self._log("[PHASE 7] GĐ4 — Không có target → chờ cố định 30s")
                if not self._sleep(30.0): return False

            # ⭐ v24.1: P56 đã bật từ đầu Phase 7 — không cần bật lại

            # ========== GĐ5: Post-arrival ==========
            # ⭐ Đã đến nơi → Tắt P5, Bật P6 để bảo vệ lúc cày quái
            self._log("👁️ Đến bãi train: Tắt P5, Bật P6")
            self._start_scanner(p5=False, p6=True)

            self._log("[PHASE 7] GĐ5 — Post-arrival (1078, 119)")
            tm._tap_at_720p(1078, 119, client_mode='LDPLAYER', emulator_id=self.emu_id)
            if not self._sleep(0.5): return False

            self._log("[PHASE 7] GĐ5 — Post-arrival (901, 115)")
            tm._tap_at_720p(901, 115, client_mode='LDPLAYER', emulator_id=self.emu_id)
        finally:
            # ⭐ FIX: GIỮ P56 BẬT (P6) để bảo vệ lúc train & bắt Disconnect
            self._start_scanner(p5=False, p6=True)

         # ========== GĐ6: Train countdown ==========
        # ⭐ FIX: Loop xử lý Pause/Resume/SELL trong P7
        # - RESUME → chạy P1 → P2 → countdown tiếp (giống mode Tại bãi)
        # - SELL   → trả "SELL_IN_P7" để _run_goto_mode skip P2 → chạy thẳng P3 → P4
        self._log("[PHASE 7] GĐ6 — Train countdown")
        while True:
            r_p7 = self._countdown_10min()
            if r_p7 is False:
                return False
            if r_p7 is True:
                break  # Countdown xong bình thường
            if r_p7 == "RESUME":
                # ⭐ Option A: giống mode Tại bãi — chạy P1 → P2 → countdown tiếp
                self._log(
                    "▶️ [P7] RESUME — chạy P1 → P2 → countdown tiếp từ điểm dừng",
                    "ACTION")
                r_p1 = self._run_phase_1()
                if r_p1 is False:
                    return False
                if not self._sleep(2.0):
                    return False
                r_p2 = self._run_phase_2()
                if r_p2 is False:
                    return False
                if not self._sleep(2.0):
                    return False
                # Loop → countdown tiếp (FIX BUG 3 tự dùng _saved_elapsed)
                continue
            if r_p7 == "SELL":
                # ⭐ Option A: skip P2, đi thẳng P3 → P4
                self._log(
                    "🛒 [P7] SELL — trả tín hiệu về _run_goto_mode để skip P2",
                    "ACTION")
                return "SELL_IN_P7"

        self._log("✔ [PHASE 7] Hoàn tất")
        self._stop_scanner()  # ⭐ FIX: Tắt Scanner khi đã xong Countdown
        # ⭐ KHÔNG gọi P2 ở đây — P2 sẽ chạy ở Giai đoạn 2
        return True

    def _countdown_10min(self, start_elapsed=0):
        # ⭐ FIX BUG 3: Nếu có _saved_elapsed (từ Pause trước), tự động dùng
        # → countdown tiếp tục từ đúng điểm dừng thay vì reset về 0
        if start_elapsed == 0 and self._saved_elapsed > 0:
            start_elapsed = self._saved_elapsed
            self._log(
                f"⏱️ Tiếp tục countdown từ điểm Pause ({start_elapsed}s = "
                f"{start_elapsed//60}:{start_elapsed%60:02d})", "INFO")
            self._saved_elapsed = 0   # Reset sau khi dùng (1 lần)

        cycle_min = self.config.get('cycle_minutes', DEFAULT_CYCLE_MINUTES)
        try:
            cycle_min = int(cycle_min)
        except Exception:
            cycle_min = DEFAULT_CYCLE_MINUTES
        if cycle_min < MIN_CYCLE_MINUTES:
            cycle_min = MIN_CYCLE_MINUTES
        if cycle_min > MAX_CYCLE_MINUTES:
            cycle_min = MAX_CYCLE_MINUTES

        # ⭐ v24.23: Random cycle ± %
        try:
            from config import CYCLE_JITTER_ENABLED, CYCLE_JITTER_PCT
            if CYCLE_JITTER_ENABLED:
                import random as _rand
                jitter = cycle_min * CYCLE_JITTER_PCT
                actual = _rand.uniform(cycle_min - jitter, cycle_min + jitter)
                total_seconds = int(actual * 60)
                self._log(
                    f"🎲 Random cycle: {cycle_min}p → {actual:.1f}p",
                    "INFO")
            else:
                total_seconds = cycle_min * 60
        except Exception:
            total_seconds = cycle_min * 60

        remaining_to_show = total_seconds - start_elapsed
        self._log(
            f"⏱️ Chờ {remaining_to_show//60} phút ({remaining_to_show}s) "
            f"trước khi chạy chu kỳ tiếp theo...")
        start = time.time() - start_elapsed
        self.countdown_signal.emit(self.emu_id, remaining_to_show)
        self._emit_cycle(start_elapsed, total_seconds)
        self.train_state_signal.emit(self.emu_id, True)
        
        from team_manager import TeamManager
        tm = TeamManager(adb_ctrl=self.adb)
        last_team_check = time.time()
        is_first_team_check = True  # ⭐ Cờ đánh dấu lần check đầu tiên

        while time.time() - start < total_seconds:
            if self._should_stop():
                self.train_state_signal.emit(self.emu_id, False)
                return False
            if is_hijacked(self.emu_id):
                self.train_state_signal.emit(self.emu_id, False)
                return False
                
            # ⭐ CHECK TEAM (Lần đầu 20s, các lần sau 60s)
            check_interval = 20.0 if is_first_team_check else 60.0
            if time.time() - last_team_check >= check_interval:
                last_team_check = time.time()  # ⭐ Fix: Cập nhật ở đây để không spam log
                is_first_team_check = False
                
                # ⭐ GUARD CLAUSE: Chỉ mời đội nếu còn > 75s (để đủ thời gian mời + chờ 60s)
                remaining_time = total_seconds - (time.time() - start)
                if remaining_time > 75.0:
                    self._log("👁️ [Team Check] Bắt đầu kiểm tra đội hình...", "INFO")
                    t0 = time.time()
                    try:
                        # ⭐ 1. CHUYỂN SANG TAB ĐỘI NGŨ
                        tm._tap_at_720p(128, 220, 'LDPLAYER', self.emu_id)
                        if not self._sleep(0.5): return False # Chờ UI load
                        
                        # ⭐ 2. CHỤP ẢNH & CHECK
                        frame = self._capture()
                        if frame is not None:
                            # Check Tạo Đội (Template Matching)
                            has_tao_doi = tm.detect_tao_doi(frame)
                            if has_tao_doi:
                                self._log("🤝 Phát hiện chưa có Đội (Tạo đội) → Click tạo đội", "ACTION")
                                tm._tap_at_720p(116, 333, 'LDPLAYER', self.emu_id)
                                if not self._sleep(2.0): return False
                                frame = self._capture() # Chụp lại frame mới sau khi tạo đội
                            
                            # Check số cờ
                            if frame is not None:
                                flag_count = tm.count_team_flags(frame)
                                self._log(f"👁️ [Team Check] Đếm được {flag_count}/6 cờ.", "INFO")
                                
                                if flag_count < 6:
                                    self._log(f"🤝 Đội chỉ có {flag_count}/6 người → Bắt đầu kêu gọi!", "ACTION")
                                    tm.execute_invite_team_14_steps('LDPLAYER', self.emu_id)
                                    
                                    # Chờ 60s sau khi mời (Có thể ngắt ngang nếu bấm SELL/PAUSE)
                                    self._log("⏳ Chờ 60s cho người vào đội (Có thể ngắt nếu bấm SELL/Pause)...", "INFO")
                                    wait_end = time.time() + 60.0
                                    while time.time() < wait_end:
                                        if self._should_stop(): return False
                                        if self.force_sell:
                                            self._log("⚡ Đã nhận lệnh SELL trong lúc chờ mời đội → Dừng chờ!", "WARNING")
                                            break
                                        if self.is_paused:
                                            self._log("⏸️ Đã nhận lệnh PAUSE trong lúc chờ mời đội → Dừng chờ!", "WARNING")
                                            break
                                        time.sleep(1.0)
                    except Exception as e:
                        self._log(f"⚠️ Lỗi check team: {e}", "WARNING")
                    finally:
                        # ⭐ 3. LUÔN GIỮ Ở TAB ĐỘI NGŨ (Dù thành công hay lỗi)
                        try: 
                            tm._tap_at_720p(128, 220, 'LDPLAYER', self.emu_id)
                            self._sleep(0.5)
                        except: pass
                    
                    # Bù thời gian đã dùng để check team vào Countdown Train
                    start += (time.time() - t0)
                    self._log("👁️ [Team Check] Hoàn tất kiểm tra.", "INFO")
                else:
                    self._log(f"⏭️ Còn {int(remaining_time)}s là hết giờ Train → Bỏ qua mời đội, ưu tiên về bán đồ.", "INFO")
                
            # ⭐ FIX CASE 2: Xử lý Disconnect trong lúc Train
            if is_disconnected(self.emu_id):
                clear_disconnect(self.emu_id)
                self._log("🚨 MẤT KẾT NỐI (đang Train) → Chờ 10s rồi bật lại Train...", "ERROR")
                for _ in range(10):
                    if self._should_stop(): return False
                    time.sleep(1.0)
                self.adb.tap_720p(self.emu_id, 1078, 119)
                time.sleep(0.5)
                self.adb.tap_720p(self.emu_id, 901, 115)
                self._log("✅ Đã bật lại Train sau Disconnect.", "ACTION")
                continue
                
            # ⭐ PAUSE — lưu giây đã đếm
            if self.is_paused:
                self._saved_elapsed = int(time.time() - start)
                time.sleep(0.5)
                start += 0.5
                continue
            
            # ⭐ RESUME — trả về để vòng lặp chính chạy P1 → P2 rồi quay lại
            if self.resume_pending:
                self.resume_pending = False
                return "RESUME"
                
            # ⭐ FORCE SELL — chỉ về P3 → P4 (không reset P1)
            if self.force_sell:
                self.force_sell = False
                self._log("🛒 Yêu cầu quay về bán đồ! Đếm ngược 3-2-1...", "WARNING")
                for i in [3, 2, 1]:
                    if self._should_stop():
                        self.train_state_signal.emit(self.emu_id, False)
                        return False
                    self.countdown_signal.emit(self.emu_id, i)
                    time.sleep(1.0)
                self.train_state_signal.emit(self.emu_id, False)
                return "SELL"

            elapsed = time.time() - start
            remaining = int(total_seconds - elapsed)
            self.countdown_signal.emit(self.emu_id, remaining)
            self._emit_cycle(elapsed, total_seconds)
            time.sleep(1.0)
            
        self.countdown_signal.emit(self.emu_id, 0)
        self._emit_cycle(total_seconds, total_seconds)
        self.train_state_signal.emit(self.emu_id, False)
        self.countdown_done.emit(self.emu_id)
        return True

    def run(self):
        set_current_emu(self.emu_id)       # ⭐ set ngữ cảnh thread
        reset_global_stop(self.emu_id)     # ⭐ chỉ reset cờ của chính nó
        self.is_running = True

        # ⭐ Nếu là mode "Đi đến" → chạy flow riêng
        if self.config.get('start_with_phase_7', False):
            self._run_goto_mode()
            return

        # ============ MODE "TẠI BÃI" — FLOW CŨ ============
        self._log("▶ BẮT ĐẦU CHUỖI AUTO (VÔ HẠN) — MODE TẠI BÃI")

        def _run_phase_safe(phase_fn, phase_name):
            res = phase_fn()
            if res == "DISCONNECTED":
                return "DISCONNECTED"
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False:
                        return False
                    if h == "DISCONNECTED":
                        return "DISCONNECTED"
                    return "SKIP"
                return False
            return True

        def _run_countdown_safe(start_elapsed=0):
            """⭐ Countdown có xử lý hijack + RESUME + SELL."""
            res = self._countdown_10min(start_elapsed=start_elapsed)
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False:
                        return False
                    if h == "DISCONNECTED":
                        return "DISCONNECTED"
                    return "SKIP"
                return False
            if res == "RESUME": return "RESUME"
            if res == "SELL":   return "SELL"
            return True

        try:
            is_first_cycle = True
            loop_count = 0
            
            while not self._should_stop():
                loop_count += 1
                self._log(f"🔁 ===== VÒNG LẶP #{loop_count} =====")

                # ⭐ FIX: Bật lại P56 (P6) đầu mỗi vòng lặp để bắt Disconnect lúc Train
                self._log("👁️ Bật P6 — chuẩn bị train")
                self._start_scanner(p5=False, p6=True)

                # ⭐ Chạy P1 nếu là lần đầu hoặc được yêu cầu RESET từ nút SELL
                if is_first_cycle or self.force_restart:
                    if self.force_restart:
                        self.force_restart = False
                        self._log("🔄 Nút SELL kích hoạt — Chạy lại từ P1 để đồng bộ trạng thái!", "ACTION")
                    else:
                        self._log("🚀 Chạy P1 lần đầu...")
                        
                    r = _run_phase_safe(self._run_phase_1, "P1")
                    if r is False: self._finish("stopped"); return
                    is_first_cycle = False

                # [2] Bật auto đánh TRƯỚC P2
                self._log("🎯 Bật auto đánh: (1078, 119) + (901, 115)")
                try:
                    self.adb.tap_720p(self.emu_id, 1078, 119)
                    res = self._sleep_or_hijack(0.5)
                    if res is False: self._finish("stopped"); return
                    if res == "SKIP":
                        if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                        continue
                    self.adb.tap_720p(self.emu_id, 901, 115)
                except Exception as e:
                    self._log(f"⚠️ Lỗi tap bật auto: {e}", "WARNING")

                # [3] Chờ 1s
                res = self._sleep_or_hijack(1.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

                # [4] P2 — Gửi @GOTO_2_218_199
                r = _run_phase_safe(self._run_phase_2, "P2")
                if r is False: self._finish("stopped"); return

                # [5] Countdown 10 phút
                r = _run_countdown_safe()
                if r is False: self._finish("stopped"); return
                if r == "DISCONNECTED": self._finish("disconnect"); return
                if r == "SKIP":
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "DISCONNECTED": self._finish("disconnect"); return
                    continue
                if r == "RESET":
                    self.force_restart = True  # ⭐ BẮT BUỘC SET CỜ NÀY
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "DISCONNECTED": self._finish("disconnect"); return
                    continue
                # ⭐ FIX BUG 1: Xử lý RESUME — chạy P1 → P2 → Countdown tiếp tục
                if r == "RESUME":
                    self._log("▶️ RESUME — chạy P1 → P2 → Countdown tiếp tục từ điểm dừng", "ACTION")
                    r2 = _run_phase_safe(self._run_phase_1, "P1")
                    if r2 is False: self._finish("stopped"); return
                    if r2 == "DISCONNECTED": self._finish("disconnect"); return
                    if r2 == "SKIP":
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "DISCONNECTED": self._finish("disconnect"); return
                        continue
                    # Vòng lặp mới sẽ tự: Bật auto → P2 → Countdown (dùng _saved_elapsed)
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "DISCONNECTED": self._finish("disconnect"); return
                    continue
                # ⭐ "SELL" không cần xử lý riêng — rơi xuống P3 → P4 đúng ý

                if self._should_stop(): self._finish("stopped"); return

                # [6] P3 — Về đại lý
                r = _run_phase_safe(self._run_phase_3, "P3")
                if r is False: self._finish("stopped"); return
                
                # [8] Chờ 2s
                if self._should_stop(): self._finish("stopped"); return
                res = self._sleep_or_hijack(2.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

                # [9] P4 full
                r = _run_phase_safe(self._run_phase_4, "P4")
                if r is False: self._finish("stopped"); return
                if r == "DISCONNECTED": self._finish("disconnect"); return

                # [10] Chờ 2s → quay lại
                res = self._sleep_or_hijack(2.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

        except Exception as e:
            import traceback
            self._log(f"❌ AutoRunnerThread exception: {e}", "ERROR")
            traceback.print_exc()
        finally:
            try: self._stop_scanner()
            except Exception: pass
            reset_global_stop(self.emu_id)
            self._finish("stopped")

    # ================================================================
    # MODE "ĐI ĐẾN" — Flow riêng
    # ================================================================
    def _run_goto_mode(self):
        """
        Flow mode "Đi đến":
        
        GIAI ĐOẠN 1 — Tạo QĐ + Di chuyển + Cày lần đầu (~11 phút):
          [P1] Tạo Quân Đoàn            (~4s)
          Chờ 1s
          [P7] Di chuyển + cày 10 phút  (~10-11 phút)
        
        GIAI ĐOẠN 2 — Gửi chat + Về đại lý (~5-15 phút):
          [P2] Gửi @GOTO_2_218_199      (~8.6s)
          [P3] Retry về đại lý           (~30-60s)
          Tắt P6
          [P4 short]                     (~25s)
          Chờ 2s
          [P4 full]                      (5-15 phút)
          Chờ 2s
        
        GIAI ĐOẠN 3 — Loop vô hạn:
          [P6 ON] → [P2] → Bật auto → Countdown 10p
          → [P3] → [P6 OFF] → [P4 short] → [P4 full] → Loop
        """
        self._log("▶ BẮT ĐẦU FLOW MODE 'ĐI ĐẾN'")

        def _run_phase_safe(phase_fn, phase_name):
            """Chạy phase — xử lý hijack tự động."""
            res = phase_fn()
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False:
                        return False
                    return "SKIP"
                return False
            return True

        def _run_countdown_safe(start_elapsed=0):
            """Countdown có xử lý hijack + RESUME + SELL."""
            res = self._countdown_10min(start_elapsed=start_elapsed)
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False:
                        return False
                    return "SKIP"
                return False
            if res == "RESUME": return "RESUME"
            if res == "SELL":   return "SELL"
            return True

        try:
            # ══════════════════════════════════════════════════════════
            # GIAI ĐOẠN 1 — Tạo QĐ + P7
            # ══════════════════════════════════════════════════════════
            self._log("═══ GIAI ĐOẠN 1 — Tạo QĐ + Di chuyển + Cày lần đầu ═══")

            # [P1] Tạo Quân Đoàn
            if self._should_stop(): self._finish("stopped"); return
            r = _run_phase_safe(self._run_phase_1, "P1")
            if r is False: self._finish("stopped"); return
            if r == "SKIP":
                self._log("⚡ P1 bị hijack — bỏ qua P7, vào giai đoạn 2")
            else:
                # ⭐ Chờ 1s sau P1
                res = self._sleep_or_hijack(1.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    self._log("⚡ Hijack trong lúc chờ P7 — bỏ qua P7, vào giai đoạn 2", "WARNING")
                    _p7_sell = False
                else:
                    # [P7] Di chuyển + cày 10 phút
                    if self._should_stop(): self._finish("stopped"); return
                    self._log("🚀 [P7] Bắt đầu di chuyển đến bãi train...")
                    _p7_sell = False   # ⭐ FIX: Cờ P7 vừa Sell → skip P2 Giai đoạn 2
                    try:
                        p7_result = self._run_phase_7()
                        if p7_result == "SELL_IN_P7":
                            _p7_sell = True
                            self._log(
                                "🛒 [P7 SELL] Chuyển sang skip P2 Giai đoạn 2",
                                "ACTION")
                        elif p7_result == "DISCONNECTED":
                            self._finish("disconnect")
                            return
                        elif not p7_result:
                            self._log("⚠️ P7 thất bại — chuyển sang Giai đoạn 2",
                                      "WARNING")
                    except Exception as e:
                        import traceback
                        self._log(f"❌ P7 lỗi: {e}", "ERROR")
                        traceback.print_exc()

            # ══════════════════════════════════════════════════════════
            # GIAI ĐOẠN 2 — P2 → P3 → P4 (hoặc skip P2 nếu P7 vừa Sell)
            # ══════════════════════════════════════════════════════════
            self._log("═══ GIAI ĐOẠN 2 — Gửi chat + Về đại lý bán đồ ═══")

            _skip_gd2_p3p4 = False   # ⭐ Cờ skip P3/P4 khi P2 hijack
            if _p7_sell:
                # ⭐ FIX: P7 vừa Sell → skip P2, chạy thẳng P3 → P4
                self._log(
                    "🛒 [P7 SELL] Skip P2 — chạy thẳng P3 → P4",
                    "ACTION")
            else:
                # [P2] Gửi @GOTO_2_218_199 (bình thường)
                if self._should_stop(): self._finish("stopped"); return
                r = _run_phase_safe(self._run_phase_2, "P2")
                if r is False: self._finish("stopped"); return
                if r == "SKIP":
                    self._log("⚡ P2 bị hijack — nhảy vào loop")
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "DISCONNECTED": self._finish("disconnect"); return
                    _skip_gd2_p3p4 = True

                if not _skip_gd2_p3p4:
                    # [P3] Retry về đại lý
                    if self._should_stop(): self._finish("stopped"); return
                    r = _run_phase_safe(self._run_phase_3, "P3")
                    if r is False: self._finish("stopped"); return

                    # ⭐ v24.2: Tắt P56 (P4 SHORT đã tắt bên trong _run_phase_3)
                    if self._phase56_thread is not None:
                        self._stop_scanner()

                    # [P4 full] (P4 short đã được P3 gọi nội bộ)
                    if self._should_stop(): self._finish("stopped"); return
                    
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    
                    if res == "SKIP":
                        if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    else:
                        r = _run_phase_safe(self._run_phase_4, "P4")
                        if r is False: self._finish("stopped"); return
                        
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            if not self._sleep_or_hijack(2.0): self._finish("stopped"); return

            # ══════════════════════════════════════════════════════════
            # GIAI ĐOẠN 3 — LOOP VÔ HẠN
            # [P6 ON] → Auto → Chờ 1s → P2 → Countdown → P3 → [P6 OFF] → P4 → 2s
            # ══════════════════════════════════════════════════════════
            self._log("═══ GIAI ĐOẠN 3 — LOOP VÔ HẠN ═══")
            loop_count = 1
            while not self._should_stop():
                loop_count += 1
                self._log(f"🔁 ===== VÒNG LẶP #{loop_count} =====")

                # [1] ⭐ Bật P6 đầu vòng lặp (chỉ quét Trọng Thương)
                self._log("👁️ Bật P6 — đầu vòng lặp")
                self._start_scanner(p5=False, p6=True)
                try:
                    if self._should_stop(): self._finish("stopped"); return

                    # [2] Bật auto đánh TRƯỚC P2
                    self._log("🎯 Bật auto đánh: (1078, 119) + (901, 115)")
                    try:
                        self.adb.tap_720p(self.emu_id, 1078, 119)
                        res = self._sleep_or_hijack(0.5)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                            continue
                        self.adb.tap_720p(self.emu_id, 901, 115)
                    except Exception as e:
                        self._log(f"⚠️ Lỗi tap bật auto: {e}", "WARNING")

                    # [3] Chờ 1s
                    res = self._sleep_or_hijack(1.0)
                    if res is False: self._finish("stopped"); return
                    if res == "SKIP":
                        if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                        continue

                    # [4] P2 — Gửi @GOTO_2_218_199
                    r = _run_phase_safe(self._run_phase_2, "P2")
                    if r is False: self._finish("stopped"); return
                    if r == "SKIP":
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            continue
                        continue

                    # [5] Countdown 10 phút
                    r = _run_countdown_safe()
                    if r is False: self._finish("stopped"); return
                    if r == "SKIP":
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            continue
                        continue
                    if r == "RESET":
                        self.force_restart = True  # ⭐ BẮT BUỘC SET CỜ NÀY
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            continue
                        continue
                    # ⭐ FIX BUG 2: Xử lý RESUME — chạy P1 → P2 → Countdown tiếp tục
                    if r == "RESUME":
                        self._log("▶️ RESUME — chạy P1 → P2 → Countdown tiếp tục từ điểm dừng", "ACTION")
                        r2 = _run_phase_safe(self._run_phase_1, "P1")
                        if r2 is False: self._finish("stopped"); return
                        if r2 == "SKIP":
                            res = self._sleep_or_hijack(2.0)
                            if res is False: self._finish("stopped"); return
                            if res == "SKIP":
                                continue
                            continue
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            continue
                        continue
                    # ⭐ "SELL" không cần xử lý riêng — rơi xuống P3 → P4 đúng ý
                    if self._should_stop(): 
                        self._finish("stopped"); return

                    # [6] P3 — Về đại lý
                    r = _run_phase_safe(self._run_phase_3, "P3")
                    if r is False: self._finish("stopped"); return
                    if r == "SKIP":
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            continue
                        continue
                finally:
                    pass  # ⭐ v24.2: P56 vẫn chạy sang P4

                # [8] Chờ 2s
                if self._should_stop(): self._finish("stopped"); return
                res = self._sleep_or_hijack(2.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

                # [9] P4 full
                r = _run_phase_safe(self._run_phase_4, "P4")
                if r is False: self._finish("stopped"); return

                # [10] Chờ 2s → quay lại
                res = self._sleep_or_hijack(2.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

        except Exception as e:
            import traceback
            self._log(f"❌ _run_goto_mode exception: {e}", "ERROR")
            traceback.print_exc()
        finally:
            try: self._stop_scanner()
            except Exception: pass
            reset_global_stop(self.emu_id)
            self._finish("stopped")

    def _finish(self, reason):
        # ⭐ v25.0: Guard — chỉ chạy 1 lần duy nhất (tránh double popup)
        if getattr(self, '_finished', False):
            return
        self._finished = True

        self._log(f"⏹ DỪNG AUTO — Lý do: {reason}", "WARNING")
        self.countdown_signal.emit(self.emu_id, 0)

        # ⭐ v23.50: Phát signal tổng kết tiền đãi vàng
        try:
            total = sum(self.money_deltas) if self.money_deltas else 0
            num_cycles = len(self.money_deltas)
            self.money_sum_signal.emit(
                self.emu_id, int(total), int(num_cycles),
                list(self.money_deltas))
        except Exception as e:
            self._log(f"⚠️ Lỗi emit money_sum: {e}", "WARNING")

        self.finished_signal.emit(self.emu_id, reason)

    def stop(self):
        set_global_stop(True, self.emu_id)   # ⭐ chỉ stop emu này
        self.is_running = False
        try:
            if getattr(self, '_phase56_thread', None) is not None:
                self._phase56_thread.stop()
        except Exception:
            pass

    def toggle_pause(self):
        self.is_paused = not self.is_paused
        if self.is_paused:
            self._log("⏸️ Đã TẠM DỪNG Auto. Tắt Scanner để nhường quyền thao tác.", "WARNING")
            self._stop_scanner()
        else:
            self._log("▶️ TIẾP TỤC Auto. Sẽ chạy lại P1 → P2 trước khi Train tiếp.", "ACTION")
            self.resume_pending = True  # ⭐ Đánh dấu cần chạy P1 → P2
            self._start_scanner(p5=False, p6=True)
        return self.is_paused

    def trigger_force_sell(self):
        self.force_sell = True
        if self.is_paused:
            self.is_paused = False # Tự động bỏ Pause để đi bán


# ====================================================================
# ⭐ v24.1: PHASE 5 + 6 SCANNER GỘP — 1 screencap → detect cả 2 popup
# ====================================================================
class Phase56ScannerThread(QThread):
    """
    Gộp Phase 5 (Chú ý) + Phase 6 (Trọng Thương) vào 1 thread.

    Cơ chế:
    - Mỗi vòng: 1 lần screencap DUY NHẤT
    - Check P6 TRƯỚC (nguy hiểm — cần hồi sinh ngay)
    - Nếu không có P6 → check P5
    - Nếu cả 2 không có → nghỉ LOOP_INTERVAL giây rồi lặp

    Lợi ích:
    - Giảm 50% số lần screencap so với chạy 2 thread riêng
    - Không lo race condition giữa 2 thread cùng tap
    - P6 vẫn hijack được main thread qua set_hijack/clear_hijack
    """
    scan_tick = pyqtSignal(str, int, bool, bool)  # emu_id, attempt, p5, p6
    finished_signal = pyqtSignal(str, str)
    LOOP_INTERVAL = 4.0   # ⭐ Có thể giảm còn 3s nếu muốn phản ứng nhanh hơn

    def __init__(self, adb_ctrl, emulator_id, emitter, loop_interval=None, scan_p5=True, scan_p6=True):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.emitter = emitter
        self.is_running = True
        self.scan_p5 = scan_p5  # ⭐ Cờ bật/tắt P5
        self.scan_p6 = scan_p6  # ⭐ Cờ bật/tắt P6
        # ⭐ v24.5: Cho phép override interval từ ngoài
        if loop_interval is not None:
            self.LOOP_INTERVAL = loop_interval

    def _log(self, msg, level="INFO"):
        self.emitter.log_signal.emit(
            time.strftime("%H:%M:%S"), level, f"[P56 {self.emu_id}] {msg}")

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running or is_global_stop():
                return False
            time.sleep(0.2)
        return True

    def run(self):
        from team_manager import TeamManager
        set_current_emu(self.emu_id)
        # ⭐ v24.12: Chỉ log 1 lần khi bắt đầu — không spam
        self._log(
            f"👁️ P56 Đang hoạt động — quét popup mỗi {self.LOOP_INTERVAL}s "
            f"(P5 Chú ý + P6 Trọng Thương)"
        )
        tm = TeamManager(adb_ctrl=self.adb)
        attempt = 0
        p5_count = 0
        p6_count = 0

        while self.is_running and not is_global_stop():
            attempt += 1

            # ── 1 lần chụp cho CẢ P5 + P6 ──
            frame_bgr = None
            try:
                frame_bgr = self.adb.screencap(self.emu_id)
            except Exception as e:
                self._log(f"❌ Lỗi chụp #{attempt}: {e}", "ERROR")

            if frame_bgr is None:
                if not self._interruptible_sleep(self.LOOP_INTERVAL):
                    break
                continue

            # ══════════════════════════════════════════════════════
            # P6 TRƯỚC — ưu tiên hồi sinh (nguy hiểm hơn P5)
            # ══════════════════════════════════════════════════════
            info6 = None
            if self.scan_p6:
                try:
                    info6 = tm.detect_phase_6_popup(frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi detect P6: {e}", "ERROR")

            if self.scan_p6 and info6 and info6.get('detected', False):
                p6_count += 1
                self._log(
                    f"✅ #{attempt} TRỌNG THƯƠNG → hồi sinh "
                    f"| tổng={p6_count}", "ACTION")
                try:
                    tm.handle_phase_6_once(
                        client_mode='LDPLAYER',
                        emu_id=self.emu_id,
                        frame_bgr=frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi P6 execute: {e}", "ERROR")
                # Nghỉ 2s sau P6 trước khi scan lại
                if not self._interruptible_sleep(2.0):
                    break
                continue

            # ══════════════════════════════════════════════════════
            # P5 SAU — chỉ check khi không có P6
            # ══════════════════════════════════════════════════════
            info5 = None
            if self.scan_p5:
                try:
                    info5 = tm.detect_phase_5_popup(frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi detect P5: {e}", "ERROR")

            if self.scan_p5 and info5 and info5.get('detected', False):
                p5_count += 1
                self._log(
                    f"✅ #{attempt} CHÚ Ý → click Xác nhận "
                    f"| tổng={p5_count}", "ACTION")
                try:
                    tm.handle_phase_5_once(
                        client_mode='LDPLAYER',
                        emu_id=self.emu_id,
                        frame_bgr=frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi P5 execute: {e}", "ERROR")
                if not self._interruptible_sleep(1.0):
                    break
                continue

            # ⭐ CHECK DISCONNECT SAU CÙNG (Tránh nhầm với P5)
            try:
                disc_info = tm.detect_disconnect_popup(frame_bgr)
                if disc_info.get('detected', False):
                    self._log(f"🚨 #{attempt} PHÁT HIỆN MẤT KẾT NỐI MÁY CHỦ!", "ERROR")
                    from team_manager import set_disconnect
                    set_disconnect(self.emu_id)
                    self.adb.tap_720p(self.emu_id, 569, 447) # Click Xác nhận
                    self._interruptible_sleep(2.0)
                    continue
            except Exception as e:
                self._log(f"❌ Lỗi check Disconnect: {e}", "ERROR")

            # ── Không có gì → emit tick + nghỉ ──
            self.scan_tick.emit(self.emu_id, attempt, False, False)
            if not self._interruptible_sleep(self.LOOP_INTERVAL):
                break

        self._log(
            f"⏹ Dừng — P5 xử lý {p5_count}, P6 xử lý {p6_count}",
            "WARNING")
        self.finished_signal.emit(self.emu_id, "stopped")

    def stop(self):
        self.is_running = False

# ====================================================================
# ⭐ v24.0: ADB HEALTH MONITOR — phát hiện LDPlayer crash
# ====================================================================
class ADBHealthMonitorThread(QThread):
    """
    Monitor ADB connection mỗi 30s.
    - Nếu device biến mất → emit signal device_lost
    - Nếu device quay lại → emit signal device_recovered
    """
    device_lost = pyqtSignal(str)         # emu_id
    device_recovered = pyqtSignal(str)    # emu_id
    device_status = pyqtSignal(str, bool) # (emu_id, is_alive)

    CHECK_INTERVAL = 30.0   # 30s

    def __init__(self, adb_ctrl, emulator_id, emitter, loop_interval=None):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.emitter = emitter
        self.is_running = True
        # ⭐ v24.5: Cho phép override interval từ ngoài
        if loop_interval is not None:
            self.LOOP_INTERVAL = loop_interval
        self._last_status = None   # None | True | False

    def _log(self, msg, level="INFO"):
        self.emitter.log_signal.emit(
            time.strftime("%H:%M:%S"), level,
            f"[Health {self.emu_id}] {msg}")

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running:
                return False
            time.sleep(0.5)
        return True

    def _is_device_alive(self):
        """Check device có trong danh sách ADB không."""
        try:
            devices = self.adb.get_devices()
            # Match cả dạng đầy đủ và rút gọn
            short_id = self.emu_id
            if self.emu_id.startswith("emulator-"):
                short_id = self.emu_id.replace("emulator-", "", 1)
            for d in devices:
                if d == self.emu_id:
                    return True
                if short_id in d:
                    return True
            return False
        except Exception:
            return False

    def run(self):
        from team_manager import set_current_emu
        set_current_emu(self.emu_id)
        self._log(f"👁️ Bắt đầu monitor ADB mỗi {self.CHECK_INTERVAL}s")

        while self.is_running:
            try:
                alive = self._is_device_alive()

                # ── Phát hiện thay đổi trạng thái ──
                if self._last_status is None:
                    # Lần đầu check
                    self._last_status = alive
                    if not alive:
                        self._log("⚠️ Device KHÔNG kết nối được (lần đầu)",
                                  "WARNING")
                elif self._last_status != alive:
                    if not alive:
                        # Vừa mất kết nối
                        self._log("🚨 MẤT KẾT NỐI ADB — LDPlayer có thể đã crash!",
                                  "ERROR")
                        self.device_lost.emit(self.emu_id)
                    else:
                        # Vừa khôi phục
                        self._log("✅ ADB kết nối LẠI — LDPlayer đã quay lại",
                                  "SUCCESS")
                        self.device_recovered.emit(self.emu_id)
                    self._last_status = alive

                # Emit status mỗi lần check
                self.device_status.emit(self.emu_id, alive)
            except Exception as e:
                self._log(f"Lỗi check: {e}", "WARNING")

            if not self._interruptible_sleep(self.CHECK_INTERVAL):
                break

        self._log("⏹ Dừng monitor")

    def stop(self):
        self.is_running = False


# ====================================================================
# CHAR INFO THREAD
# ====================================================================
class CharInfoThread(QThread):
    # ⭐ v23.18: signal (emu_id, name, level)
    info_signal = pyqtSignal(str, str, int)
    finished_signal = pyqtSignal(str)

    # ⭐ v24.5: Không cần refresh — đọc 1 lần là đủ
    # (tên + cấp độ nhân vật không đổi trong session)
    REFRESH_INTERVAL = 999999.0

    def __init__(self, adb_ctrl, emulator_id, emitter):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.emitter = emitter
        self.is_running = True
        # ⭐ v24.69: Cache — đọc 1 lần rồi thôi
        self._name_cached = ""
        self._level_cached = 0
        self._read_done = False   # True = đã đọc xong, không đọc lại

    def run(self):
        from team_manager import TeamManager
        tm = TeamManager(adb_ctrl=self.adb)

        # ⭐ Đọc lần đầu
        try:
            new_name = tm.read_char_name(emu_id=self.emu_id)
            if new_name:
                self._name_cached = new_name
            new_level = tm.read_char_level(emu_id=self.emu_id)
            if new_level > 0:
                self._level_cached = new_level
            self._read_done = True
            logging.info(
                f"[CharInfo {self.emu_id}] ✅ Đã đọc xong: "
                f"'{self._name_cached}' Lv{self._level_cached}")
        except Exception as e:
            logging.warning(f"[CharInfo {self.emu_id}] Lỗi đọc: {e}")

        # ⭐ Sau đó chỉ emit cache mỗi 1s — KHÔNG đọc lại
        while self.is_running:
            try:
                self.info_signal.emit(
                    self.emu_id,
                    self._name_cached or "—",
                    int(self._level_cached))
            except Exception:
                pass

            # Sleep 1s (10 × 0.1s)
            for _ in range(10):
                if not self.is_running:
                    break
                time.sleep(0.1)

        self.finished_signal.emit(self.emu_id)

    def stop(self):
        self.is_running = False


# ====================================================================
# MOUSE MONITOR
# ====================================================================
class MouseMonitorThread(QThread):
    user_click_signal = pyqtSignal()

    def __init__(self, emitter):
        super().__init__()
        self.emitter = emitter
        self.is_running = True
        self._prev_click = False
        self._start_time = time.time()
        self._grace_period = 2.0

    @staticmethod
    def _get_visible_ldplayer_client_rects():
        try:
            import win32gui
        except Exception:
            return []
        result = []

        def cb(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            if win32gui.IsIconic(hwnd):
                return True
            title = win32gui.GetWindowText(hwnd).lower()
            if 'ldplayer' in title or 'leidian' in title:
                try:
                    cr = win32gui.GetClientRect(hwnd)
                    tl = win32gui.ClientToScreen(hwnd, (cr[0], cr[1]))
                    br = win32gui.ClientToScreen(hwnd, (cr[2], cr[3]))
                    if (br[0] - tl[0]) > 500 and (br[1] - tl[1]) > 400:
                        result.append((tl, br))
                except Exception:
                    pass
            return True

        win32gui.EnumWindows(cb, None)
        return result

    def run(self):
        try:
            import win32api
            import win32gui
        except ImportError:
            self.emitter.log_signal.emit(
                time.strftime("%H:%M:%S"), "WARNING",
                "[MouseMonitor] Không import được win32api — tắt monitor.")
            return
        VK_LBUTTON = 0x01
        while self.is_running:
            try:
                if time.time() - self._start_time < self._grace_period:
                    time.sleep(0.1)
                    continue
                is_click = bool(win32api.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
                if is_click and not self._prev_click:
                    pos = win32gui.GetCursorPos()
                    inside_ld = False
                    for (tl, br) in self._get_visible_ldplayer_client_rects():
                        if (tl[0] <= pos[0] <= br[0]
                                and tl[1] <= pos[1] <= br[1]):
                            inside_ld = True
                            break
                    if inside_ld:
                        try:
                            hwnd_at = win32gui.WindowFromPoint(pos)
                            root = win32gui.GetAncestor(hwnd_at, 2)
                            title = (win32gui.GetWindowText(root) or "").lower()
                            if ("auto bot" in title
                                    or "auto pro" in title
                                    or "universal auto" in title):
                                pass
                            else:
                                self.user_click_signal.emit()
                        except Exception:
                            self.user_click_signal.emit()
                self._prev_click = is_click
            except Exception:
                pass
            time.sleep(0.05)   # ⭐ v23.21: 100ms → 50ms (phản ứng nhanh hơn)

    def stop(self):
        self.is_running = False


# ====================================================================
# ⭐ v23.32: FOREGROUND HOOK — chặn click vào LDPlayer acc đang auto
# ====================================================================
class ForegroundHookThread(QThread):
    """
    ⭐ v23.32: Win32 EVENT_SYSTEM_FOREGROUND hook.

    Cơ chế:
    - Cài SetWinEventHook cho EVENT_SYSTEM_FOREGROUND (WINEVENT_OUTOFCONTEXT)
    - Chạy message loop trong thread riêng (bắt buộc để hook fire)
    - Khi có cửa sổ nào lấy foreground → callback fire NGAY (0ms)
      → emit signal `foreground_changed(hwnd)` → main thread xử lý

    Mục đích:
    - Show overlay của acc đang auto NGAY khi user click vào LDPlayer đó
    - Chặn click rơi vào game (vì overlay on top, mousePressEvent nuốt click)
    - Nhanh hơn timer 30ms → chặn được click ĐẦU TIÊN
    """
    foreground_changed = pyqtSignal(int)   # hwnd (int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None

    def _callback(self, hWinEventHook, event, hwnd, idObject, idChild,
                  dwEventThread, dwmsEventTime):
        try:
            if hwnd:
                self.foreground_changed.emit(int(hwnd))
        except Exception:
            pass

    def run(self):
        try:
            import ctypes           # ⭐ SỬA: Dùng ctypes để gọi API hệ thống
            import ctypes.wintypes as wintypes  # ⭐ Thêm để dùng các kiểu dữ liệu Win32
            import win32gui
            import win32con
            import win32event
        except ImportError as e:
            logging.warning(f"[FGHook] Không import được win32: {e}")
            return

        # ── Cài hook ──
        # ⭐ v23.47: SetWinEventHook nằm trong win32api (KHÔNG phải win32gui)
        try:
            # ⭐ SỬA: Gọi qua ctypes.windll.user32
            user32 = ctypes.windll.user32
            # Định nghĩa kiểu callback cho WINEVENTPROC
            WINEVENTPROC = ctypes.WINFUNCTYPE(
                None,
                wintypes.HANDLE,   # HWINEVENTHOOK
                wintypes.DWORD,    # event
                wintypes.HWND,     # hwnd
                wintypes.LONG,     # idObject
                wintypes.LONG,     # idChild
                wintypes.DWORD,    # dwEventThread
                wintypes.DWORD,    # dwmsEventTime
            )
            # ⭐ QUAN TRỌNG: Giữ tham chiếu đến callback để tránh bị garbage collected
            self._win_event_proc = WINEVENTPROC(self._callback)

            self._hook = user32.SetWinEventHook(
                win32con.EVENT_SYSTEM_FOREGROUND,
                win32con.EVENT_SYSTEM_FOREGROUND,
                0,
                self._win_event_proc,  # Truyền con trỏ đã được giữ tham chiếu
                0, 0,
                win32con.WINEVENT_OUTOFCONTEXT
                | win32con.WINEVENT_SKIPOWNPROCESS,
            )
            if not self._hook:
                logging.warning("[FGHook] ⚠️ SetWinEventHook trả None")
                return
            logging.info("[FGHook] ✅ Hook foreground đã cài")
        except Exception as e:
            logging.error(f"[FGHook] ❌ Lỗi cài hook: {e}")
            return

        # ── Message loop (bắt buộc để hook fire) ──
        try:
            while self._running:
                # Chờ có message hoặc timeout 200ms
                win32event.MsgWaitForMultipleObjects(
                    [], False, 200, win32event.QS_ALLINPUT)
                # Pump toàn bộ message đang chờ
                while True:
                    try:
                        msg = win32gui.PeekMessage(
                            None, 0, 0, win32con.PM_REMOVE)
                        if not msg:
                            break
                        win32gui.TranslateMessage(msg)
                        win32gui.DispatchMessage(msg)
                    except Exception:
                        break
        except Exception as e:
            logging.warning(f"[FGHook] Message loop lỗi: {e}")

        # ── Gỡ hook ──
        # ⭐ v23.47: UnhookWinEvent nằm trong win32api
        try:
            if self._hook:
                ctypes.windll.user32.UnhookWinEvent(self._hook)
                self._hook = None
        except Exception:
            pass
        logging.info("[FGHook] ⏹ Hook đã dừng")

    def stop(self):
        """Dừng foreground hook — force thoát message loop."""
        self._running = False
        try:
            import ctypes
            # ⭐ Gửi WM_QUIT để break MsgWaitForMultipleObjects ngay
            tid = int(self.currentThreadId())
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)
        except Exception:
            pass


# ====================================================================
# ⭐ v23.33: MOUSE HOOK — chặn click tuyệt đối vào LDPlayer acc auto
# ====================================================================
class MouseBlockHookThread(QThread):
    """
    WH_MOUSE_LL (Low-Level Mouse Hook) — chặn WM_LBUTTONDOWN Ở INPUT LAYER.

    Khác Foreground Hook:
    - Foreground Hook: fire SAU khi Windows đã route click → trễ
    - Mouse Hook: fire TRƯỚC khi Windows route → chặn tuyệt đối

    Cơ chế:
    - Cursor nằm trên LDPlayer của acc đang auto?
      → return 1 (Windows không bao giờ thấy click) + emit signal show overlay
    - Cursor ngoài → CallNextHookEx → click đi tiếp bình thường

    Callback phải return RẤT NHANH (<1s) → chỉ check bounds, không xử lý UI.
    """
    blocked_click = pyqtSignal(int)   # hwnd LDPlayer bị chặn

    def __init__(self, auto_hwnds_set, parent=None):
        """
        auto_hwnds_set: set[int] chia sẻ với main thread (GIL an toàn).
        Main thread cập nhật set khi auto start/stop.
        """
        super().__init__(parent)
        self._running = True
        self._hook = None
        self._auto_hwnds = auto_hwnds_set  # reference, không copy

    def _call_next(self, nCode, wParam, lParam):
        try:
            import ctypes
            return ctypes.windll.user32.CallNextHookEx(
                self._hook, nCode, wParam, lParam)
        except Exception:
            return 0

    def _callback(self, nCode, wParam, lParam):
        """Callback chạy MỖI mouse event — phải cực nhanh."""
        if nCode < 0:
            return self._call_next(nCode, wParam, lParam)

        # ⭐ v24.11: Chặn TẤT CẢ sự kiện nhấn chuột
        BLOCKED_EVENTS = (
            0x0201,   # WM_LBUTTONDOWN     — nhấn chuột trái
            0x0203,   # WM_LBUTTONDBLCLK   — double-click trái
            0x0204,   # WM_RBUTTONDOWN     — nhấn chuột phải
            0x0206,   # WM_RBUTTONDBLCLK   — double-click phải
            0x0207,   # WM_MBUTTONDOWN     — nhấn chuột giữa
            0x0209,   # WM_MBUTTONDBLCLK   — double-click giữa
        )
        if wParam not in BLOCKED_EVENTS:
            return self._call_next(nCode, wParam, lParam)

        try:
            import ctypes
            from ctypes import wintypes

            class MSLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [
                    ("pt", wintypes.POINT),
                    ("mouseData", wintypes.DWORD),
                    ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
                ]

            info = ctypes.cast(
                lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            cx, cy = info.pt.x, info.pt.y

            # Snapshot set (tránh RuntimeError nếu main thread sửa giữa chừng)
            hwnds = list(self._auto_hwnds)
            if not hwnds:
                return self._call_next(nCode, wParam, lParam)

            import win32gui
            import win32process
            import os

            # ⭐ TÌM CỬA SỔ THỰC SỰ TẠI ĐIỂM CLICK (Xử lý cả lỗi DPI Scaling)
            topmost_hwnd = win32gui.WindowFromPoint((cx, cy))

            # ⭐⭐ FIX: Nếu click vào widget của CHÍNH TOOL (overlay, nút DỪNG,
            # tool window...) → CHO QUA. Không chặn.
            # Vì overlay SetParent làm con của LDPlayer → WindowFromPoint
            # trả về HWND của button/overlay (vẫn thuộc process tool).
            if topmost_hwnd:
                # ⭐ Check PID của topmost + tất cả ancestors
                # (phòng trường hợp overlay attach làm con của LDPlayer)
                try:
                    hwnd_check = int(topmost_hwnd)
                    for _ in range(6):
                        if not hwnd_check:
                            break
                        _, pid = win32process.GetWindowThreadProcessId(hwnd_check)
                        if pid == os.getpid():
                            # Thuộc process tool → cho qua
                            return self._call_next(nCode, wParam, lParam)
                        hwnd_check = win32gui.GetParent(hwnd_check)
                except Exception:
                    pass

            is_inside_ld = False
            target_hwnd = 0
            
            if topmost_hwnd:
                # Lấy cửa sổ gốc (phòng trường hợp click vào widget con bên trong game)
                GA_ROOT = 2
                root_hwnd = win32gui.GetAncestor(topmost_hwnd, GA_ROOT) or topmost_hwnd
                
                # ⭐ v25.0: Block TẤT CẢ click vào LDPlayer đang auto
                # (không còn nút DỪNG trên overlay → user dùng nút trên tool)
                if int(root_hwnd) in hwnds:
                    is_inside_ld = True
                    target_hwnd = int(root_hwnd)
                        
            # Nếu click vào vùng game -> Block tuyệt đối
            if is_inside_ld:
                try:
                    self.blocked_click.emit(target_hwnd)
                except Exception:
                    pass
                return 1

            # Các trường hợp khác → cho qua
            # (LDPlayer auto bị che, tool, Chrome, overlay, desktop...)
        except Exception:
            pass

        return self._call_next(nCode, wParam, lParam)

    def run(self):
        try:
            import ctypes
            from ctypes import wintypes
        except ImportError as e:
            logging.warning(f"[MouseHook] Không import được: {e}")
            return

        try:
            user32 = ctypes.windll.user32

            HOOKPROC = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_int,
                wintypes.WPARAM, wintypes.LPARAM)
            self._hook_proc = HOOKPROC(self._callback)

            WH_MOUSE_LL = 14
            self._hook = user32.SetWindowsHookExW(
                WH_MOUSE_LL, self._hook_proc, None, 0)

            if not self._hook:
                err = ctypes.get_last_error()
                logging.error(
                    f"[MouseHook] ❌ SetWindowsHookEx fail, err={err}")
                return
            logging.info("[MouseHook] ✅ Hook chuột đã cài")
        except Exception as e:
            logging.error(f"[MouseHook] ❌ Lỗi cài hook: {e}")
            return

        # Message loop — bắt buộc để hook fire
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

        # Gỡ hook
        try:
            if self._hook:
                user32.UnhookWindowsHookEx(self._hook)
                self._hook = None
        except Exception:
            pass
        logging.info("[MouseHook] ⏹ Hook đã dừng")

    def stop(self):
        """Dừng mouse hook — gửi WM_QUIT để thoát message loop NGAY."""
        self._running = False
        try:
            import ctypes
            # ⭐ Gửi WM_QUIT nhiều lần để chắc chắn message loop nhận được
            tid = int(self.currentThreadId())
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)
        except Exception:
            pass


# ====================================================================
# FULL WINDOW OVERLAY
# ====================================================================
class FullWindowOverlay(QWidget):
    """
    ⭐ v25.0: Overlay chỉ còn là VISUAL INDICATOR (viền xanh + label).
    - KHÔNG có nút DỪNG → user dùng nút ⏹ trên tool.
    - Transparent for mouse → mouse hook block click (không cần overlay nuốt).
    """
    stop_clicked = pyqtSignal()   # Giữ để tương thích, KHÔNG emit

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint |
            Qt.FramelessWindowHint |
            Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        # ⭐ v25.0: Transparent — mouse hook đã block click
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_AlwaysShowToolTips, True)

        # Viền xanh — visual indicator
        self._bg_frame = QFrame(self)
        self._bg_frame.setStyleSheet(
            "QFrame { background-color: rgba(0, 0, 0, 0);"
            " border: 3px solid rgba(76, 175, 80, 220); }")

        # ⭐ Label "ĐANG AUTO" ở góc trên trái
        self.lbl_status = QLabel("🔄 ĐANG AUTO", self)
        self.lbl_status.setStyleSheet(
            "QLabel { "
            "   background-color: rgba(34, 197, 94, 230); "
            "   color: white; "
            "   font-weight: bold; "
            "   font-size: 14px; "
            "   padding: 4px 12px; "
            "   border-radius: 4px; "
            "}")
        self.lbl_status.move(10, 10)

        # ⭐ THÊM THANH CHỮ LƯỚT (Marquee) LÊN OVERLAY (Nằm ở trên cùng, ngang giữa)
        self.lbl_marquee = MarqueeLabel("🔥 Tool đang hoạt động... 🔥", self)
        self.lbl_marquee.setStyleSheet(
            "QWidget { background-color: rgba(15, 23, 42, 230); border-bottom: 2px solid #22C55E; }"
            "QLabel { color: #22C55E; background: transparent; font-size: 14px; font-weight: bold; }"
        )

    def resizeEvent(self, event):
        self._bg_frame.setGeometry(0, 0, self.width(), self.height())
        self.lbl_status.adjustSize()
        self.lbl_status.move(10, 10)
        
        # ⭐ Căn chỉnh thanh chữ lướt đúng khung đỏ (tránh icon và nút X)
        if hasattr(self, 'lbl_marquee'):
            x_start = 310  # Điểm bắt đầu: Cách mép trái 310px (để tránh icon LDPlayer)
            x_end = self.width() - 450 # Điểm kết thúc: Cách mép phải 450px (tránh nút thu nhỏ/đóng)
            marquee_w = max(100, x_end - x_start) # Chiều rộng khung chữ
            
            # Đặt vị trí (x_start, y=2 để nằm giữa thanh tiêu đề)
            self.lbl_marquee.setGeometry(x_start, 2, marquee_w, 22)
            
        super().resizeEvent(event)

    # ⭐ v25.0: Giữ method cũ — không dùng nữa nhưng để tương thích
    def attach_to_ldplayer(self, ldplayer_hwnd):
        return False   # Không attach → dùng timer reposition

    def detach_from_ldplayer(self):
        pass           # Không có gì để detach


# ====================================================================
# ⭐ v24.24: REFRESH EMULATORS THREAD — không block GUI khi quét ADB
# ====================================================================
class RefreshEmulatorsThread(QThread):
    """
    Chạy adb.get_devices() trong thread riêng.
    get_devices() có thể mất 100s nếu ADB server không phản hồi
    → PHẢI chạy thread riêng để không treo GUI.
    """
    finished_signal = pyqtSignal(list)   # list[device_id]

    def __init__(self, adb_ctrl, parent=None):
        super().__init__(parent)
        self.adb = adb_ctrl

    def run(self):
        try:
            devices = self.adb.get_devices()
            self.finished_signal.emit(devices if devices else [])
        except Exception as e:
            logging.error(f"[Refresh] Lỗi get_devices: {e}")
            self.finished_signal.emit([])


# ====================================================================
# ⭐ v24.20: PRE-CHECK THREAD
# ====================================================================
class PreCheckThread(QThread):
    """
    Chạy pre-check (LDPlayer + Game ready) trong thread riêng.
    Không block main thread → GUI không bị "Not Responding".
    """
    finished_signal = pyqtSignal(str, bool, str, dict)
    # (emu_id, ok, reason, info)

    def __init__(self, adb_ctrl, emulator_id, parent=None):
        super().__init__(parent)
        self.adb = adb_ctrl
        self.emu_id = emulator_id

    def run(self):
        import logging as _log
        try:
            # ── Layer 1: Check LDPlayer đang chạy ──
            _log.info(f"[PreCheck {self.emu_id}] Layer 1: check LDPlayer...")
            check1 = self.adb.check_ldplayer_running(
                self.emu_id, retry_connect=True)
            if not check1['ok']:
                self.finished_signal.emit(
                    self.emu_id, False, check1['reason'], check1)
                return

            # ── Layer 2: Check game ready ──
            _log.info(f"[PreCheck {self.emu_id}] Layer 2: check game...")
            check2 = self.adb.check_game_ready(self.emu_id)
            if not check2['ok']:
                self.finished_signal.emit(
                    self.emu_id, False, check2['reason'], check2)
                return

            # ── Cả 2 pass ──
            _log.info(
                f"[PreCheck {self.emu_id}] ✅ Sẵn sàng "
                f"(white_ratio={check2.get('white_ratio', 0):.3f})")
            self.finished_signal.emit(self.emu_id, True, 'OK', check2)
        except Exception as e:
            import traceback
            _log.error(f"[PreCheck {self.emu_id}] Exception: {e}")
            traceback.print_exc()
            self.finished_signal.emit(
                self.emu_id, False, f'EXCEPTION: {e}', {})


# ====================================================================
# ⭐ v24.23: SESSION CHECKER THREAD — poll session mỗi 3 phút
# ====================================================================
class SessionCheckerThread(QThread):
    """
    Poll session token mỗi 3 phút. Nếu bị kick → emit signal.
    Network error → KHÔNG kick (tránh kick oan khi mất mạng).
    """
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
        import logging as _log
        _log.info(
            f"[Session] 👁️ Check mỗi {self.CHECK_INTERVAL}s "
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
                    _log.warning(
                        f"[Session] ⚠️ BỊ KICK — "
                        f"reason={result.get('reason')}")
                    self.session_kicked.emit(
                        result.get('reason', 'KICKED'), 'KICKED')
                    return
                else:
                    _log.debug(f"[Session] ✅ OK")
            except Exception as e:
                _log.warning(f"[Session] Check error: {e}")

        _log.info("[Session] ⏹ Dừng session checker")


# ====================================================================
# ⭐ v25.1: VERSION CHECK THREAD — Ép update lúc đang chạy
# ====================================================================
class VersionCheckThread(QThread):
    force_update_signal = pyqtSignal(str, str)

    def __init__(self, current_version):
        super().__init__()
        self.current_version = current_version
        self.is_running = True

    def run(self):
        # Đợi 3 phút trước khi check lần đầu để tool kịp load
        for _ in range(180):
            if not self.is_running: return
            time.sleep(1)
            
        while self.is_running:
            from api_client import check_app_version
            res = check_app_version(self.current_version)
            if res.get('status') == 'UPDATE_REQUIRED':
                self.force_update_signal.emit(res['msg'], res['url'])
                return
            # Nếu OK, ngủ 5 phút (300s) rồi check lại
            for _ in range(300):
                if not self.is_running: return
                time.sleep(1)

    def stop(self):
        self.is_running = False


# ====================================================================
# MAIN WINDOW
# ====================================================================
class MainWindow(QMainWindow):

    # ⭐ v23.19: Nút PLAY — xanh lá, tâm trắng (▲)
    PLAY_ENABLED_STYLE = (
        "background-color: #22C55E; color: #FFFFFF; "
        "font-weight: bold; border-radius: 4px; padding: 3px; "
        "font-size: 16px; border: 1px solid #16A34A;")
    # ⭐ v23.19: Nút STOP — đỏ, ô vuông trắng (■)
    STOP_ENABLED_STYLE = (
        "background-color: #EF4444; color: #FFFFFF; "
        "font-weight: bold; border-radius: 4px; padding: 3px; "
        "font-size: 16px; border: 1px solid #DC2626;")
    # ⭐ v23.19: Disabled — xám cho cả 2 nút
    DISABLED_BTN_STYLE = (
        "background-color: #6B7280; color: #D1D5DB; "
        "font-weight: bold; border-radius: 4px; padding: 3px; "
        "font-size: 16px; border: 1px solid #4B5563;")
    # Giữ alias cũ để không phá code khác
    PLAY_DISABLED_STYLE = DISABLED_BTN_STYLE
    STOP_DISABLED_STYLE = DISABLED_BTN_STYLE

    def __init__(self, is_admin=True, username="", password="",
                 tool_session_token=""):
        super().__init__()
        # ⭐ v24.7: Phân quyền
        self.is_admin = bool(is_admin)
        self.username = str(username or "")
        # ⭐ v24.14: Password + license checker
        self.password = str(password or "")
        self._license_thread = None
        self._license_bridge = None
        # ⭐ v24.23: Session token + thread
        self.tool_session_token = str(tool_session_token or "")
        self._session_thread = None
        # ⭐ v24.24: Refresh thread (chống Not Responding)
        self._refresh_thread = None

        self.setWindowTitle(f"{APP_TITLE} v{APP_VERSION} - Universal Auto Bot")
        
        # ⭐ FIX HIỂN THỊ LOGO TOOL
        try:
            from resource_helper import resource_path
            # Lấy đường dẫn tới file icon.ico
            icon_path = resource_path("icon.ico")
            if os.path.exists(icon_path):
                self.setWindowIcon(QIcon(icon_path))
                logging.info(f"[GUI] ✅ Đã load icon: {icon_path}")
            else:
                logging.warning(f"[GUI] ⚠️ Không tìm thấy file icon.ico tại: {icon_path}")
        except Exception as e:
            logging.warning(f"[GUI] Lỗi load icon: {e}")

        # ⭐ Kéo dài cửa sổ để xem Log rõ hơn
        self.resize(1200, 850)
        self.setMinimumSize(1150, 750)

        self.adb = ADBController()
        self.workers = {}
        self.auto_workers = {}
        self.phase5_workers = {}
        self.phase6_workers = {}
        self.table_play_buttons = {}
        self.table_stop_buttons = {}
        self.table_pause_buttons = {}
        self.table_sell_buttons = {}
        self.emitter = LogSignalEmitter()
        self.emitter.log_signal.connect(self.append_log)
        # ⭐ v23.18: Bỏ status_signal — không còn HP/MP

        self._busy = False
        self._action_buttons = []
        self._countdown_seconds = 0
        self._countdown_active = False

        self.char_info_thread = None
        self.mouse_monitor_thread = None
        # ⭐ v23.18: Bỏ HP/MP bars
        # ⭐ v23.32: Foreground hook — chặn click vào LDPlayer acc đang auto
        self._fg_hook_thread = None
        # ⭐ v23.33: Mouse hook — chặn click Ở INPUT LAYER (triệt để)
        self._mouse_hook_thread = None
        self._auto_hwnds_set = set()   # set[int] hwnd LDPlayer đang auto

        # ⭐ Multi-instance: overlay + charinfo per-emulator
        self.overlays = {}                 # {emu_id: FullWindowOverlay}
        self.overlay_pos_timers = {}       # {emu_id: QTimer}
        self.overlay_last_states = {}      # {emu_id: bool}
        self.char_info_threads = {}        # {emu_id: CharInfoThread}
        # ⭐ v24.0: ADB health monitor per-acc
        self.health_monitors = {}          # {emu_id: ADBHealthMonitorThread}
        self.countdown_labels = {}         # {emu_id: QLabel}  (trong table)
        # ⭐ v23.18: Mode radio (ComboBox) + storage
        self.table_mode_combos = {}        # {emu_id: QComboBox}
        self.account_modes = {}            # {emu_id: "stay" | "goto"}
        # ⭐ v23.19: Chu kỳ per-acc (spinbox trong bảng)
        self.table_cycle_spins = {}        # {emu_id: QSpinBox}
        self.account_cycles = {}           # {emu_id: int (phút)}
        # ⭐ v23.21: Ẩn/hiện LDPlayer per-acc
        self.table_eye_buttons = {}        # {emu_id: QPushButton}
        self.ld_hidden_states = {}         # {emu_id: bool} — True = đang ẩn
        self.ld_saved_positions = {}       # {emu_id: (L, T, R, B)} — vị trí gốc
        self.ld_hwnd_cache = {}            # {emu_id: hwnd} — cache HWND
        # ⭐ v23.26: HWND đã lưu khi ẩn — dùng lại khi hiện (chắc chắn đúng 100%)
        self.ld_saved_hwnds = {}           # {emu_id: hwnd}
        # ⭐ v23.28: Map + Bãi riêng mỗi acc (auto save từ combo vùng config)
        self.account_spots = {}            # {emu_id: (map_name, spot_name)}
         # ⭐ v23.50: Lưu tổng kết tiền per-acc (chờ popup khi stop)
        self.money_summary = {}            # {emu_id: {'total', 'cycles', 'deltas'}}
        # ⭐ MỚI: Lưu tổng vàng tích lũy per-acc để hiển thị trên cột UI
        self.account_money_earned = {}     # {emu_id: int}
        # ⭐ MỚI: Lưu lịch sử vàng để vẽ biểu đồ {emu_id: [(giây, vàng), ...]}
        self.account_money_history = {}
        # ⭐ MỚI: Lưu thời gian bắt đầu chạy của từng acc để tính TB 1h
        self.account_start_times = {}      # {emu_id: timestamp}
        # ⭐ v23.52: Flag đánh dấu đang stop-all → gộp popup
        self._stopping_all = False
        # ⭐ v24.72: Đếm thời gian sử dụng tool
        self._session_start_time = None   # None = chưa Play lần nào
        self._usage_timer = None           # QTimer update label

        self.apply_dark_theme()
        self.init_ui()
        self._setup_logging_bridge()
        
        # ⭐ Khởi động thread check version ngầm
        self._ver_thread = VersionCheckThread(APP_VERSION)
        self._ver_thread.force_update_signal.connect(self._on_force_update)
        self._ver_thread.start()
        
        # ⭐ v25.7: Xóa screenshots khi đăng nhập thành công (giảm dung lượng)
        clear_all_screenshots()
        
        QTimer.singleShot(200, self.refresh_emulators)

    def _setup_logging_bridge(self):
        try:
            import sys as _sys_gui
            _has_console = (
                _sys_gui.stdout is not None and
                hasattr(_sys_gui.stdout, 'isatty') and
                _sys_gui.stdout.isatty()
            )

            root_logger = logging.getLogger()
            root_logger.setLevel(logging.DEBUG if _has_console else logging.INFO)

            for h in root_logger.handlers:
                if isinstance(h, _QtLogHandler):
                    return

            bridge = _QtLogHandler(self.emitter)
            bridge.setLevel(logging.INFO)
            bridge.setFormatter(logging.Formatter('%(message)s'))
            root_logger.addHandler(bridge)

            # ⭐ Chỉ xóa StreamHandler nếu KHÔNG có console
            if not _has_console:
                for h in list(root_logger.handlers):
                    if h is bridge:
                        continue
                    if isinstance(h, logging.StreamHandler):
                        root_logger.removeHandler(h)
                logging.info("[GUI] ✅ Logging bridge OK (console OFF).")
            else:
                logging.info("[GUI] ✅ Logging bridge OK (console ON — DEBUG sẽ hiện trên PowerShell).")
        except Exception as e:
            print(f"[GUI] Lỗi setup logging bridge: {e}")

    def _register_action_buttons(self, buttons):
        self._action_buttons = [b for b in buttons if b is not None]

    def _set_busy(self, busy: bool, set_cursor: bool = True):
        """
        ⭐ Multi-instance: _busy giờ chỉ dùng cho blocking ops (refresh, connect).
        KHÔNG dùng cho auto worker nữa — vì mỗi emu cần bấm ▶/⏹ độc lập.
        """
        self._busy = bool(busy)
        # Không disable action buttons toàn cục nữa
        if busy:
            if set_cursor:
                QApplication.setOverrideCursor(Qt.WaitCursor)
        else:
            try:
                QApplication.restoreOverrideCursor()
            except Exception:
                pass
        QApplication.processEvents()

    # ==================================================================
    # OVERLAY
    # ==================================================================
    # ==================================================================
    # OVERLAY — MULTI-INSTANCE
    # ==================================================================
    @staticmethod
    def _find_all_ldplayer_windows():
        """Trả về list [(tl, br, w, h, hwnd)] của TẤT CẢ LDPlayer đang mở."""
        try:
            import win32gui
        except ImportError:
            return []
        windows = []

        def cb(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            if win32gui.IsIconic(hwnd):
                return True
            title = win32gui.GetWindowText(hwnd).lower()
            if 'ldplayer' in title or 'leidian' in title:
                # ⭐ v23.24: Loại trừ console/CMD
                exclude_kw = (
                    "administrator:", "cmd.exe",
                    "auto pro", "auto bot", "universal auto",
                    "than long mobile auto",
                    "ldplayer launcher",
                    "console", ".bat", ".py",
                )
                if any(kw in title for kw in exclude_kw):
                    return True
                try:
                    cr = win32gui.GetClientRect(hwnd)
                    tl = win32gui.ClientToScreen(hwnd, (cr[0], cr[1]))
                    br = win32gui.ClientToScreen(hwnd, (cr[2], cr[3]))
                    w = br[0] - tl[0]
                    h = br[1] - tl[1]
                    if w > 500 and h > 400:
                        windows.append((tl, br, w, h, hwnd))
                except Exception:
                    pass
            return True

        win32gui.EnumWindows(cb, None)
        # ⭐ v23.46: KHÔNG sort theo X nữa — giữ nguyên thứ tự EnumWindows
        # (Z-order). Việc match cụ thể được xử lý trong _find_window_for_emu
        # và _get_ldplayer_hwnd bằng cách so khớp title.
        return windows

    @staticmethod
    def _get_emu_index_from_id(emu_id):
        """
        ⭐ v23.46: Parse emu_id → index (0, 1, 2...).
        - emulator-5554 → 0
        - emulator-5556 → 1
        - 127.0.0.1:5555 → 0
        - 127.0.0.1:5557 → 1
        """
        try:
            if emu_id.startswith("emulator-"):
                port = int(emu_id.replace("emulator-", ""))
            elif ":" in emu_id:
                port = int(emu_id.rsplit(":", 1)[-1])
            else:
                return 0
            # LDPlayer base port = 5554, mỗi instance +2
            # Nhưng có tool dùng 5555, 5557 (LDPlayer cũ)
            if port >= 5556:
                idx = (port - 5554) // 2
            elif port == 5555:
                idx = 0
            elif port == 5557:
                idx = 1
            else:
                idx = max(0, (port - 5554) // 2)
            return max(0, idx)
        except Exception:
            return 0

    def _find_window_for_emu(self, emu_id):
        """
        ⭐ FIX: Map emu_id → LDPlayer window DỰA TRÊN TITLE 100%.
        Bỏ hoàn toàn fallback theo index để tránh nhầm cửa sổ khi mở nhiều acc.
        """
        windows = self._find_all_ldplayer_windows()
        if not windows:
            return None

        expected_idx = self._get_emu_index_from_id(emu_id)

        try:
            import win32gui
            for tl, br, w, h, hwnd in windows:
                title = win32gui.GetWindowText(hwnd).strip().lower()
                # Case 1: idx=0 → title chính xác là "ldplayer"
                if expected_idx == 0 and title == "ldplayer":
                    return (tl, br, w, h)
                if expected_idx > 0:
                    # Case 2: idx>0 → title "ldplayer-1", "ldplayer 1", "ldplayer1"
                    if (f"-{expected_idx}" in title
                            or f"ldplayer {expected_idx}" in title
                            or title == f"ldplayer{expected_idx}"):
                        return (tl, br, w, h)
        except Exception as e:
            logging.warning(f"[WinMap] Lỗi match title: {e}")

        # ⭐ NẾU KHÔNG KHỚP TÊN, TRẢ VỀ NONE ĐỂ TRÁNH VẼ NHẦM
        logging.warning(f"[WinMap] ⚠️ Không tìm thấy cửa sổ cho {emu_id} (Title không khớp)")
        return None

    def _show_overlay(self, emu_id):
        if emu_id not in self.overlays:
            ov = FullWindowOverlay()
            # ⭐ v25.0: Không connect stop_clicked — không có nút DỪNG trên overlay
            self.overlays[emu_id] = ov
        self.overlay_last_states[emu_id] = True

        ov = self.overlays[emu_id]
        ov.show()
        ov.raise_()
        self._position_overlay(emu_id)

        if emu_id not in self.overlay_pos_timers:
            t = QTimer(self)
            t.timeout.connect(lambda eid=emu_id: self._reposition_overlay(eid))
            t.start(10)
            self.overlay_pos_timers[emu_id] = t

    def _hide_overlay(self, emu_id):
        t = self.overlay_pos_timers.pop(emu_id, None)
        if t is not None:
            try:
                t.stop()
            except Exception:
                pass
        ov = self.overlays.pop(emu_id, None)
        if ov is not None:
            try:
                # ⭐ v24.0: Detach khỏi LDPlayer trước khi xóa
                ov.detach_from_ldplayer()
                ov.hide()
                ov.deleteLater()
            except Exception:
                pass
        self.overlay_last_states.pop(emu_id, None)

    def _reposition_overlay(self, emu_id):
        ov = self.overlays.get(emu_id)
        if ov is None or emu_id not in self.auto_workers:
            return
        try:
            import win32gui
            
            # ⭐ BẢO VỆ 1: Nếu Tool đang được click -> Ẩn Overlay tuyệt đối
            if self.isActiveWindow():
                if ov.isVisible(): 
                    ov.hide()
                return
            
            fg_hwnd = win32gui.GetForegroundWindow()
            if not fg_hwnd:
                return
                
            GA_ROOT = 2
            fg_root = win32gui.GetAncestor(fg_hwnd, GA_ROOT) or fg_hwnd
            tool_hwnd = int(self.winId())
            
            # ⭐ BẢO VỆ 2: Nếu cửa sổ gốc của Foreground chính là Tool -> Ẩn
            if int(fg_root) == tool_hwnd:
                if ov.isVisible(): 
                    ov.hide()
                return
            
            # ⭐ BẢO VỆ 3: Nếu Foreground KHÔNG PHẢI là LDPlayer -> Ẩn
            hwnd_ld = self._get_ldplayer_hwnd(emu_id)
            if hwnd_ld is None or (int(fg_root) != int(hwnd_ld) and int(fg_hwnd) != int(hwnd_ld)):
                if ov.isVisible(): 
                    ov.hide()
                return
                
            # 4. Nếu LDPlayer đang active -> Hiện và bám vị trí
            rect = self._find_window_for_emu(emu_id)
            if rect:
                tl, br, w, h = rect
                ov.setGeometry(tl[0], tl[1], w, h)
                if not ov.isVisible(): 
                    ov.show()
                ov.raise_()
        except Exception:
            pass

    def _position_overlay(self, emu_id):
        ov = self.overlays.get(emu_id)
        if ov is None:
            return
        rect = self._find_window_for_emu(emu_id)
        if rect is None:
            return
        tl, br, w, h = rect
        ov.setGeometry(tl[0], tl[1], w, h)

    def _on_overlay_stop(self, emu_id):
        self._stop_auto_worker(emu_id)

    # ==================================================================
    # ⭐ v23.32: FOREGROUND HOOK — chặn click vào LDPlayer acc đang auto
    # ==================================================================
    def _start_foreground_hook(self):
        """
        Khởi động foreground hook (chỉ 1 lần cho toàn app).
        Gọi lần đầu khi bắt đầu auto worker.
        """
        if self._fg_hook_thread is not None:
            return
        try:
            self._fg_hook_thread = ForegroundHookThread(self)
            self._fg_hook_thread.foreground_changed.connect(
                self._on_foreground_changed)
            self._fg_hook_thread.start()
            logging.info("[FGHook] 👁️ Đã khởi động foreground hook")
        except Exception as e:
            logging.warning(f"[FGHook] Không khởi động được: {e}")
            self._fg_hook_thread = None

    def _on_foreground_changed(self, hwnd):
        """
        Hook foreground — CHỈ show overlay nếu đang ẩn.
        - KHÔNG gọi activateWindow() (gây vòng lặp vô hạn).
        - KHÔNG gọi processEvents() (re-entrant nguy hiểm).
        - Throttle 500ms tránh spam.
        """
        if not self.auto_workers:
            return

        # ⭐ Throttle 500ms — tránh event storm khi click liên tục
        import time as _t
        now = _t.time()
        if now - getattr(self, '_last_fg_change_time', 0) < 0.5:
            return
        self._last_fg_change_time = now

        try:
            import win32gui

            # ── 1. Check có phải LDPlayer không ──
            fg_title = (win32gui.GetWindowText(hwnd) or "").lower()
            if not ('ldplayer' in fg_title or 'leidian' in fg_title):
                return
            exclude_kw = (
                "auto pro", "auto bot", "universal auto",
                "than long mobile auto", "ldplayer launcher",
                "cmd.exe", "administrator:", ".bat", ".py",
            )
            if any(kw in fg_title for kw in exclude_kw):
                return

            # ── 2. Tìm emu_id tương ứng hwnd ──
            matched_emu_id = None
            
            # 1. Check xem HWND này có nằm trong cache không
            for emu, cached_hwnd in list(self.ld_hwnd_cache.items()) + list(self.ld_saved_hwnds.items()):
                if cached_hwnd and int(cached_hwnd) == int(hwnd):
                    matched_emu_id = emu
                    break

            # 2. Nếu không có trong cache, phân tích Title để tìm ra emu_id
            if matched_emu_id is None:
                try:
                    import win32gui
                    import re
                    title = (win32gui.GetWindowText(hwnd) or "").strip().lower()
                    if "ldplayer" in title:
                        if title == "ldplayer":
                            idx = 0
                        else:
                            match = re.search(r'ldplayer[-\s]*(\d+)', title)
                            if match:
                                idx = int(match.group(1))
                            else:
                                return # Không khớp thì bỏ qua
                        
                        port = 5554 + (idx * 2)
                        candidate_emu = f"emulator-{port}"
                        if candidate_emu in self.auto_workers:
                            matched_emu_id = candidate_emu
                            self.ld_hwnd_cache[candidate_emu] = hwnd
                except Exception:
                    pass
                    
            if matched_emu_id is None:
                return # Không tìm ra chủ sở hữu thì thoát, không vẽ bậy

            # ── 3. Show overlay — CHỈ nếu đang ẩn ──
            ov = self.overlays.get(matched_emu_id)
            if ov is None:
                return

            # ⭐ Nếu đã visible → skip (tránh loop)
            if ov.isVisible():
                return

            self._position_overlay(matched_emu_id)
            ov.show()
            ov.raise_()
            # ⭐ KHÔNG activateWindow — nó steal foreground → recursion
            # ⭐ KHÔNG processEvents — dangerous inside signal handler
            self.overlay_last_states[matched_emu_id] = True

            logging.debug(
                f"[FGHook] 🛡️ Show overlay '{matched_emu_id}' "
                f"(hwnd={hwnd}, title='{fg_title}')")
        except Exception as e:
            logging.warning(f"[FGHook] Lỗi _on_foreground_changed: {e}")

    # ==================================================================
    # ⭐ v23.33: MOUSE HOOK — chặn click ở input layer
    # ==================================================================
    def _start_mouse_hook(self):
        """Khởi động mouse hook (chỉ 1 lần toàn app)."""
        if self._mouse_hook_thread is not None:
            return
        try:
            self._mouse_hook_thread = MouseBlockHookThread(
                self._auto_hwnds_set, self)
            self._mouse_hook_thread.blocked_click.connect(
                self._on_click_blocked)
            self._mouse_hook_thread.start()
            logging.info("[MouseHook] 👁️ Đã khởi động mouse hook")
        except Exception as e:
            logging.warning(f"[MouseHook] Không khởi động được: {e}")
            self._mouse_hook_thread = None

    def _on_click_blocked(self, hwnd):
        """
        Mouse hook đã chặn click → show overlay + đưa LDPlayer lên foreground.
        Chạy trong main thread.
        """
        try:
            import win32gui

            # Tìm emu_id tương ứng hwnd
            matched_emu_id = None
            
            # 1. Check xem HWND này có nằm trong cache không
            for emu, cached_hwnd in list(self.ld_hwnd_cache.items()) + list(self.ld_saved_hwnds.items()):
                if cached_hwnd and int(cached_hwnd) == int(hwnd):
                    matched_emu_id = emu
                    break

            # 2. Nếu không có trong cache, phân tích Title để tìm ra emu_id
            if matched_emu_id is None:
                try:
                    import win32gui
                    import re
                    title = (win32gui.GetWindowText(hwnd) or "").strip().lower()
                    if "ldplayer" in title:
                        if title == "ldplayer":
                            idx = 0
                        else:
                            match = re.search(r'ldplayer[-\s]*(\d+)', title)
                            if match:
                                idx = int(match.group(1))
                            else:
                                return # Không khớp thì bỏ qua
                        
                        port = 5554 + (idx * 2)
                        candidate_emu = f"emulator-{port}"
                        if candidate_emu in self.auto_workers:
                            matched_emu_id = candidate_emu
                            self.ld_hwnd_cache[candidate_emu] = hwnd
                except Exception:
                    pass
                    
            if matched_emu_id is None:
                return # Không tìm ra chủ sở hữu thì thoát, không vẽ bậy

            # Show overlay ngay
            ov = self.overlays.get(matched_emu_id)
            if ov is not None:
                self._position_overlay(matched_emu_id)
                ov.show()
                ov.raise_()
                self.overlay_last_states[matched_emu_id] = True
                QApplication.processEvents()

            # Đưa LDPlayer lên foreground (để overlay target đúng cửa sổ)
            try:
                if win32gui.IsIconic(hwnd):
                    import win32con
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                try:
                    win32gui.BringWindowToTop(hwnd)
                except Exception:
                    pass

            logging.debug(
                f"[MouseHook] 🛡️ Blocked click → "
                f"show overlay '{matched_emu_id}' (hwnd={hwnd})")
        except Exception as e:
            logging.warning(f"[MouseHook] Lỗi _on_click_blocked: {e}")

    # ==================================================================
    # COUNTDOWN + CYCLE
    # ==================================================================
    def _on_countdown_tick(self, emulator_id, remaining_seconds):
        """
        ⭐ v23.25: Status luôn hiển thị '⏱️ Cày XX:XX'.
        - Khi đang đếm → XX:XX = thời gian còn lại
        - Khi xong (remaining=0) → reset hiển thị về giá trị ban đầu
          (VD: cycle=10 → '⏱️ Cày 10:00')
        """
        try:
            # ⭐ Nếu đang Pause thì KHÔNG cập nhật đè trạng thái
            worker = self.auto_workers.get(emulator_id)
            if worker and worker.is_paused:
                return
            # Lấy cycle của emu này để reset hiển thị
            cycle_min = self.account_cycles.get(
                emulator_id, DEFAULT_CYCLE_MINUTES)
            try:
                cycle_min = int(cycle_min)
            except Exception:
                cycle_min = DEFAULT_CYCLE_MINUTES
            if cycle_min < MIN_CYCLE_MINUTES:
                cycle_min = MIN_CYCLE_MINUTES

            if remaining_seconds <= 0:
                # Reset hiển thị về giá trị ban đầu (không đếm)
                self._set_status_for_emu(
                    emulator_id,
                    f"⏱️ Cày {cycle_min:02d}:00",
                    "#FFD700")
            else:
                mm = remaining_seconds // 60
                ss = remaining_seconds % 60
                self._set_status_for_emu(
                    emulator_id,
                    f"⏱️ Cày {mm:02d}:{ss:02d}",
                    "#FFD700")
        except Exception as e:
            logging.warning(f"[Countdown UI] Lỗi: {e}")

    def _start_usage_timer(self):
        """
        ⭐ v24.72: Bắt đầu đếm thời gian sử dụng tool.
        Chỉ chạy lần đầu Play — các lần Play sau KHÔNG reset.
        """
        if self._session_start_time is not None:
            return   # đã start rồi, không làm gì
        self._session_start_time = time.time()
        if self._usage_timer is None:
            self._usage_timer = QTimer(self)
            self._usage_timer.timeout.connect(self._update_usage_label)
            self._usage_timer.start(1000)   # update mỗi 1s
        self._update_usage_label()
        logging.info("[Usage] ⏱️ Bắt đầu đếm thời gian sử dụng tool")

    def _update_usage_label(self):
        """⭐ Update label thời gian + cập nhật thanh chữ lướt mỗi 1s."""
        if self._session_start_time is None:
            return
        try:
            # 1. Cập nhật thời gian tổng của Tool
            elapsed = int(time.time() - self._session_start_time)
            h = elapsed // 3600
            m = (elapsed % 3600) // 60
            s = elapsed % 60
            time_str = f"{h:02d}:{m:02d}:{s:02d}"
            self.lbl_usage_time.setText(f"⏱️ {time_str}")

            # 2. Cập nhật thanh chữ lướt RIÊNG cho từng acc (trên LDPlayer)
            for emu_id, ov in self.overlays.items():
                if hasattr(ov, 'lbl_marquee'):
                    # Lấy tổng vàng của riêng acc này
                    acc_money = self.account_money_earned.get(emu_id, 0)
                    
                    # Lấy thời gian chạy của riêng acc này
                    acc_start = self.account_start_times.get(emu_id, self._session_start_time)
                    acc_elapsed = int(time.time() - acc_start) if acc_start else 0
                    
                    # Tính trung bình 1h cho riêng acc này
                    avg_money = 0
                    if acc_elapsed > 0 and acc_money > 0:
                        avg_money = int((acc_money / acc_elapsed) * 3600)
                    
                    # Hiển thị ID, Vàng và TB 1h riêng
                    marquee_text = (
                        f"🔥 {emu_id}   |   "
                        f"💰 Vàng kiếm được: {acc_money:,}   |   "
                        f"📈 TB 1h: {avg_money:,}   🔥"
                        f"          " # Thêm khoảng trống để kéo dài text
                    )
                    
                    if ov.lbl_marquee._text != marquee_text:
                        ov.lbl_marquee.setText(marquee_text)
                        
        except Exception:
            pass


    def _update_running_count_label(self):
        """
        ⭐ v23.17: Cập nhật label 'Tổng số acc đang chạy'.
        - 0 acc → màu xám
        - ≥1 acc → màu xanh lá + số acc
        """
        try:
            count = len(self.auto_workers)
            if count == 0:
                self.lbl_running_count.setText("0 acc đang chạy")
                self.lbl_running_count.setStyleSheet(
                    "color: #666666; font-weight: bold; font-size: 14px; "
                    "background-color: #1a1b1e; padding: 6px 12px; "
                    "border-radius: 4px; border: 1px solid #333;")
            else:
                self.lbl_running_count.setText(f"{count} acc đang chạy")
                self.lbl_running_count.setStyleSheet(
                    "color: #22C55E; font-weight: bold; font-size: 14px; "
                    "background-color: #14532D; padding: 6px 12px; "
                    "border-radius: 4px; border: 1px solid #22C55E;")
        except Exception as e:
            logging.warning(f"[RunningCount] Lỗi: {e}")

    def _reset_countdown_ui(self):
        """⭐ v23.17: Không còn dùng label countdown top-bar.
        Giữ method rỗng để không phải sửa các chỗ gọi cũ."""
        self._countdown_active = False
        self._countdown_seconds = 0
        # Không update label nữa — countdown đã chuyển vào cột Status của từng emu


    # ==================================================================
    # CHAR INFO
    # ==================================================================
    # ⭐ v23.20: Helper tìm row theo emu_id — so khớp cả dạng đầy đủ & rút gọn
    def _find_row_by_emu(self, emu_id):
        """Trả về row index khớp emu_id (hỗ trợ cả 'emulator-5554' và '5554')."""
        if not emu_id:
            return -1
        # Chuẩn hóa emu_id → dạng rút gọn để so sánh
        short_id = emu_id
        if emu_id.startswith("emulator-"):
            short_id = emu_id.replace("emulator-", "", 1)
        elif ":" in emu_id:
            short_id = emu_id.rsplit(":", 1)[-1]

        for row in range(self.table.rowCount()):
            item0 = self.table.item(row, 0)
            if not item0:
                continue
            cell_text = item0.text()
            if cell_text == emu_id or cell_text == short_id:
                return row
        return -1

    def _set_status_for_emu(self, emu_id, text, color_hex):
        row = self._find_row_by_emu(emu_id)
        if row < 0:
            return
        status_item = self.table.item(row, 6)   # Cột 6 = Trạng thái
        if status_item:
            status_item.setText(text)
            status_item.setForeground(QColor(color_hex))

    def _ensure_char_info_thread(self, emu_id):
        """Tạo CharInfoThread riêng cho từng emulator."""
        if not emu_id or emu_id.startswith("PC_"):
            return
        if emu_id in self.char_info_threads:
            return
        try:
            t = CharInfoThread(self.adb, emu_id, self.emitter)
            t.info_signal.connect(self._on_char_info_tick)
            t.start()
            self.char_info_threads[emu_id] = t
            self.append_log(
                time.strftime("%H:%M:%S"), "INFO",
                f"[CharInfo] 👁️ Bắt đầu đọc Tên/HP/MP cho {emu_id}")
        except Exception as e:
            self.append_log(
                time.strftime("%H:%M:%S"), "WARNING",
                f"[CharInfo] Không bật được cho {emu_id}: {e}")

    def _stop_char_info_thread(self, emu_id):
        t = self.char_info_threads.pop(emu_id, None)
        if t is not None:
            try:
                t.stop()
                t.wait(2000)
            except Exception:
                pass

    # ⭐ v24.0: ADB Health Monitor
    def _ensure_health_monitor(self, emu_id):
        """Tạo ADBHealthMonitorThread cho emu_id (nếu chưa có)."""
        if emu_id in self.health_monitors:
            return
        try:
            t = ADBHealthMonitorThread(self.adb, emu_id, self.emitter)
            t.device_lost.connect(self._on_device_lost)
            t.device_recovered.connect(self._on_device_recovered)
            t.start()
            self.health_monitors[emu_id] = t
            logging.info(f"[Health] 👁️ Bật monitor cho {emu_id}")
        except Exception as e:
            logging.warning(f"[Health] Không bật được cho {emu_id}: {e}")

    def _stop_health_monitor(self, emu_id):
        t = self.health_monitors.pop(emu_id, None)
        if t is not None:
            try:
                t.stop()
                t.wait(2000)
            except Exception:
                pass

    def _on_device_lost(self, emu_id):
        """Khi LDPlayer crash — log + thông báo + tùy chọn dừng auto."""
        self.append_log(
            time.strftime("%H:%M:%S"), "ERROR",
            f"🚨 [{emu_id}] Mất kết nối ADB — auto có thể treo!")

        # Set status cho row
        self._set_status_for_emu(emu_id, "🚨 Mất kết nối", "#EF4444")

        # Tùy chọn: auto-stop worker nếu muốn
        # (Nếu để auto → bot sẽ thử lại, có thể phục hồi khi LDPlayer tự restart)
        # self._stop_auto_worker(emu_id)

    def _on_device_recovered(self, emu_id):
        """Khi LDPlayer quay lại."""
        self.append_log(
            time.strftime("%H:%M:%S"), "SUCCESS",
            f"✅ [{emu_id}] ADB đã kết nối lại — auto tiếp tục")

    def _on_user_click_detected(self):
        if not self.auto_workers:
            return
        self.append_log(
            time.strftime("%H:%M:%S"), "ACTION",
            "🖱️ Phát hiện user thao tác — đang dừng Auto (đợi bước xong)...")
        if self.mouse_monitor_thread is not None:
            try:
                self.mouse_monitor_thread.stop()
            except Exception:
                pass
            self.mouse_monitor_thread = None
        for emu_id in list(self.auto_workers.keys()):
            self._stop_auto_worker(emu_id)

    # ==================================================================
    # AUTO RUNNER
    # ==================================================================
    def _refresh_table_buttons_for_auto(self, active_emulator_id=None):
        """
        ⭐ Multi-instance: mỗi emu có nút ▶/⏹ + ComboBox mode độc lập.
        - Emu đang chạy → ▶ disabled, ⏹ enabled, ComboBox disabled
        - Emu khác → ▶ enabled, ⏹ disabled, ComboBox enabled
        """
        running_ids = set(self.auto_workers.keys())

        for emu_id, btn in self.table_play_buttons.items():
            try:
                if emu_id in running_ids:
                    btn.setEnabled(False)
                    btn.setStyleSheet(self.PLAY_DISABLED_STYLE)
                else:
                    btn.setEnabled(True)
                    btn.setStyleSheet(self.PLAY_ENABLED_STYLE)
            except Exception:
                pass

        for emu_id, btn in self.table_stop_buttons.items():
            try:
                if emu_id in running_ids:
                    btn.setEnabled(True)
                    btn.setStyleSheet(self.STOP_ENABLED_STYLE)
                else:
                    btn.setEnabled(False)
                    btn.setStyleSheet(self.STOP_DISABLED_STYLE)
            except Exception:
                pass

        # ⭐ v23.18: Disable ComboBox mode khi auto đang chạy
        for emu_id, combo in self.table_mode_combos.items():
            try:
                combo.setEnabled(emu_id not in running_ids)
            except Exception:
                pass

        # ⭐ v23.19: Disable SpinBox chu kỳ khi auto đang chạy
        for emu_id, spin in self.table_cycle_spins.items():
            try:
                spin.setEnabled(emu_id not in running_ids)
            except Exception:
                pass

        # ⭐ v23.28: Sync nút ▶/⏹ ở vùng config
        try:
            self._refresh_config_toggle_btn()
        except Exception:
            pass

        QApplication.processEvents()

    # ⭐ v23.18: 3 method mới cho ComboBox mode + tên/cấp độ + map
    def _on_mode_changed(self, emu_id, idx):
        """Lưu mode khi user đổi ComboBox (0=Tại bãi, 1=Đi đến)."""
        mode = "stay" if idx == 0 else "goto"
        self.account_modes[emu_id] = mode
        logging.info(f"[Mode] {emu_id} → {mode}")
        # ⭐ v23.28: Refresh nút ▶/⏹ ở config nếu đang chọn acc này
        try:
            if hasattr(self, 'cb_config_emu'):
                short_id = emu_id
                if emu_id.startswith("emulator-"):
                    short_id = emu_id.replace("emulator-", "", 1)
                elif ":" in emu_id:
                    short_id = emu_id.rsplit(":", 1)[-1]
                if self.cb_config_emu.currentText() == short_id:
                    self._refresh_config_toggle_btn()
        except Exception:
            pass

    def _on_char_info_tick(self, emu_id, name, level):
        """Update tên + cấp độ cho đúng dòng emu_id."""
        try:
            row = self._find_row_by_emu(emu_id)
            if row < 0:
                return
            name_item = self.table.item(row, 1)
            if name_item:
                name_item.setText(name or "—")
            lv_item = self.table.item(row, 2)
            if lv_item:
                lv_item.setText(str(level) if level > 0 else "—")
        except Exception as e:
            logging.warning(f"[CharInfoTick] Lỗi: {e}")

    # ⭐ Đã xóa hàm _on_map_updated (bỏ cột Map)
    def _on_money_earned_update(self, emu_id, delta_vang):
        """
        ⭐ Cập nhật cột "Vàng kiếm được" mỗi khi Phase 4 kết thúc.
        Cộng dồn vào tổng tích lũy của acc.
        """
        try:
            current = self.account_money_earned.get(emu_id, 0)
            new_total = current + int(delta_vang)
            self.account_money_earned[emu_id] = new_total

            row = self._find_row_by_emu(emu_id)
            if row < 0:
                return
            item = self.table.item(row, 3)   # Cột 3 = Vàng kiếm được
            if item is None:
                return

            if new_total > 0:
                item.setText(f"+{new_total} vàng")
                item.setForeground(QColor("#22C55E"))
            elif new_total < 0:
                item.setText(f"{new_total} vàng")
                item.setForeground(QColor("#EF4444"))
            else:
                item.setText("0 vàng")
                item.setForeground(QColor("#94A3B8"))

            logging.info(
                f"[Money UI] {emu_id}: delta={delta_vang:+d} → "
                f"tổng={new_total:+d} vàng")

            # ⭐ FIX: Lưu mốc thời gian dựa trên số giờ đã trôi qua (Elapsed Time)
            if emu_id not in self.account_start_times:
                self.account_start_times[emu_id] = time.time()
                
            start_time = self.account_start_times[emu_id]
            elapsed_hours = (time.time() - start_time) / 3600.0
            
            if emu_id not in self.account_money_history:
                old_money = new_total - delta_vang
                # ⭐ Lưu mốc bắt đầu từ 0.0 (tương đương mốc 00:00)
                self.account_money_history[emu_id] = [(0.0, old_money)]
                
            self.account_money_history[emu_id].append((elapsed_hours, new_total))
            
            # Nếu đang mở tab biểu đồ của acc này thì vẽ lại ngay
            if hasattr(self, 'cb_chart_emu') and self.cb_chart_emu.currentText() == emu_id:
                self._update_chart(emu_id)
                
        except Exception as e:
            logging.warning(f"[Money UI] Lỗi update cột: {e}")
    
    def _update_chart(self, emu_id=None):
        """Cập nhật biểu đồ và bảng thông số mỗi khi có vàng mới"""
        if not hasattr(self, 'chart_widget'):
            return
        if not emu_id or emu_id.startswith("("):
            self.chart_widget.setData([])
            if hasattr(self, 'lbl_stats'):
                self.lbl_stats.setText("Chưa có dữ liệu")
            return
            
        data = self.account_money_history.get(emu_id, [])
        self.chart_widget.setData(data)
        
        if not hasattr(self, 'lbl_stats'):
            return
            
        # Lấy dữ liệu tính toán
        current_money = self.account_money_earned.get(emu_id, 0)
        start_time = self.account_start_times.get(emu_id)
        
        # ⭐ FIX: Nếu chưa chạy, vẫn cho hiển thị thông số mặc định thay vì return trắng
        if not start_time:
            html = f"""
            <table width='100%' cellpadding='8' cellspacing='0' style='font-size: 14px;'>
                <tr style='border-bottom: 1px solid #3F3F46;'>
                    <td width='30%'><b style='color:#22C55E;'>💰 Tổng vàng cày được:</b></td>
                    <td width='70%'><b style='font-size:18px; color:#F59E0B;'>0</b> vàng</td>
                </tr>
                <tr style='border-bottom: 1px solid #3F3F46;'>
                    <td><b>⚡ Tốc độ hiện tại:</b></td>
                    <td><b>0</b> vàng/giờ</td>
                </tr>
                <tr style='border-bottom: 1px solid #3F3F46;'>
                    <td><b>⏱️ Toàn thời gian:</b></td>
                    <td>Chạy được <b>0h 0p</b> | Đã bán <b>0</b> lượt</td>
                </tr>
                <tr>
                    <td><b>📅 24 giờ qua:</b></td>
                    <td>+<b>0</b> vàng | Đã bán <b>0</b> lượt</td>
                </tr>
            </table>
            """
            self.lbl_stats.setText(html)
            return
            
        elapsed_sec = int(time.time() - start_time)
        elapsed_hours = elapsed_sec / 3600.0
        
        # Tính tốc độ hiện tại (vàng/giờ)
        speed_per_hour = int(current_money / elapsed_hours) if elapsed_hours > 0 else 0
        
        # Đếm số lượt bán (số điểm trong history - 1)
        num_sells = max(0, len(data) - 1)
        
        # Thống kê 24h qua (Dữ liệu giờ hiện tại là float 0.0 -> 24.0)
        current_hour = data[-1][0] if data else 0.0
        
        money_24h_ago = 0
        sells_24h = 0
        
        for t, m in data:
            # Mốc 24h trước
            if t >= current_hour - 24.0:
                sells_24h += 1
            else:
                money_24h_ago = m
                
        if len(data) > 0 and sells_24h > 0:
            sells_24h -= 1
            
        money_24h = current_money - money_24h_ago
        
        # Format thời gian
        def fmt_duration(seconds):
            h = seconds // 3600
            m = (seconds % 3600) // 60
            return f"{h}h {m}p"
            
        # Tạo HTML Table
        html = f"""
        <table width='100%' cellpadding='8' cellspacing='0' style='font-size: 14px;'>
            <tr style='border-bottom: 1px solid #3F3F46;'>
                <td width='30%'><b style='color:#22C55E;'>💰 Tổng vàng cày được:</b></td>
                <td width='70%'><b style='font-size:18px; color:#F59E0B;'>{current_money:,}</b> vàng</td>
            </tr>
            <tr style='border-bottom: 1px solid #3F3F46;'>
                <td><b>⚡ Tốc độ hiện tại:</b></td>
                <td><b>{speed_per_hour:,}</b> vàng/giờ</td>
            </tr>
            <tr style='border-bottom: 1px solid #3F3F46;'>
                <td><b>⏱️ Toàn thời gian:</b></td>
                <td>Chạy được <b>{fmt_duration(elapsed_sec)}</b> | Đã bán <b>{num_sells}</b> lượt</td>
            </tr>
            <tr>
                <td><b>📅 24 giờ qua:</b></td>
                <td>+<b>{money_24h:,}</b> vàng | Đã bán <b>{sells_24h}</b> lượt</td>
            </tr>
        </table>
        """
        self.lbl_stats.setText(html)

    def _on_chart_emu_changed(self):
        if not hasattr(self, 'cb_chart_emu'):
            return
        # Lấy Full ID từ Data
        emu_id = self.cb_chart_emu.currentData()
        self._update_chart(emu_id)

    # ⭐ v23.19: Lưu chu kỳ per-acc khi user đổi spinbox
    def _on_cycle_changed(self, emu_id, value):
        """Lưu chu kỳ (phút) cho từng acc."""
        try:
            self.account_cycles[emu_id] = int(value)
            logging.info(f"[Cycle] {emu_id} → {value} phút")
        except Exception as e:
            logging.warning(f"[Cycle] Lỗi: {e}")

    # ================================================================
    # ⭐ v23.28: CONFIG PER-ACCOUNT (Map + Bãi riêng mỗi acc)
    # ================================================================
    def _on_config_emu_changed(self, emu_id):
        """Khi user đổi acc ở combo 'Giả lập ID' — load Map/Bãi của acc đó."""
        try:
            if not emu_id or emu_id.startswith("("):
                return

            # Block signals để tránh recursive
            self.cb_train_map.blockSignals(True)
            self.cb_train_spot.blockSignals(True)

            saved = self.account_spots.get(emu_id)
            if saved:
                map_name, spot_name = saved
                # Load Map
                idx_map = self.cb_train_map.findText(map_name)
                if idx_map >= 0:
                    self.cb_train_map.setCurrentIndex(idx_map)
                    # Load spots cho Map này
                    info = TRAIN_LOCATIONS.get(map_name, {})
                    self.cb_train_spot.clear()
                    for sp in info.get('spots', {}).keys():
                        self.cb_train_spot.addItem(sp)
                    # Load Spot
                    idx_spot = self.cb_train_spot.findText(spot_name)
                    if idx_spot >= 0:
                        self.cb_train_spot.setCurrentIndex(idx_spot)

            self.cb_train_map.blockSignals(False)
            self.cb_train_spot.blockSignals(False)

            self._update_goto_preview()
            self._refresh_config_toggle_btn()
            logging.info(f"[Config] Loaded config cho {emu_id}: {saved}")
        except Exception as e:
            logging.warning(f"[Config] Lỗi _on_config_emu_changed: {e}")

    def _on_train_spot_changed(self, spot_name):
        """Khi user đổi Bãi → auto save + update preview."""
        try:
            self._save_current_config_to_account()
            self._update_goto_preview()
        except Exception as e:
            logging.warning(f"[Config] Lỗi _on_train_spot_changed: {e}")

    def _save_current_config_to_account(self):
        """Lưu Map + Bãi hiện tại vào account_spots[acc_đang_chọn]."""
        try:
            if not hasattr(self, 'cb_config_emu'):
                return
            emu_id = self.cb_config_emu.currentText()
            if not emu_id or emu_id.startswith("("):
                return
            map_name = self.cb_train_map.currentText()
            spot_name = self.cb_train_spot.currentText()
            if not map_name or map_name.startswith("("):
                return
            if not spot_name or spot_name.startswith("("):
                return
            self.account_spots[emu_id] = (map_name, spot_name)
            logging.debug(
                f"[Config] Saved cho {emu_id}: {map_name} / {spot_name}")
        except Exception as e:
            logging.warning(f"[Config] Lỗi save: {e}")

    def _short_to_full_emu_id(self, short_id):
        """⭐ v23.31: Map short id → full id. VD: '5554' → 'emulator-5554'."""
        if not short_id or short_id.startswith("("):
            return None
        try:
            for dev in self.adb.get_devices():
                # Match full id trực tiếp
                if dev == short_id:
                    return dev
                # Match emulator-XXXX
                if dev.startswith("emulator-"):
                    if dev.replace("emulator-", "", 1) == short_id:
                        return dev
                # Match 127.0.0.1:XXXX
                if ":" in dev:
                    if dev.rsplit(":", 1)[-1] == short_id:
                        return dev
        except Exception:
            pass
        return None

    def _on_config_toggle_clicked(self):
        try:
            if not hasattr(self, 'cb_config_emu'):
                return
            # ⭐ v23.31: Convert short → full id
            emu_id_short = self.cb_config_emu.currentText()
            if not emu_id_short or emu_id_short.startswith("("):
                QMessageBox.warning(
                    self, "Chưa chọn acc",
                    "Vui lòng chọn acc ở combo 'Giả lập ID' trước.")
                return
            emu_id = self._short_to_full_emu_id(emu_id_short)
            if not emu_id:
                QMessageBox.warning(
                    self, "Không tìm thấy acc",
                    f"Không tìm thấy LDPlayer cho acc '{emu_id_short}'.\n"
                    f"Vui lòng bấm '🔍 Quét LDPlayer / ADB' để refresh.")
                return

            # ⭐ Đang chạy → bấm là dừng
            if emu_id in self.auto_workers:
                self._stop_auto_worker(emu_id)
                return

            mode = self.account_modes.get(emu_id, "stay")
            if mode != "goto":
                msg = QMessageBox(self)
                msg.setIcon(QMessageBox.Warning)
                msg.setWindowTitle("Cần đổi chế độ")
                msg.setText(
                    f"⚠ Acc {emu_id_short} đang ở chế độ 'Tại bãi'.\n\n"
                    f"Để dùng nút 'Đi đến bãi', vui lòng:")
                msg.setInformativeText(
                    f"1. Tìm dòng acc {emu_id_short} trong bảng ở trên.\n"
                    f"2. Đổi cột 'Chế độ' từ 'Tại bãi' → 'Đi đến'.\n"
                    f"3. Nút ở đây sẽ tự chuyển màu xanh.\n"
                    f"4. Bấm lại nút để bắt đầu Auto.")
                msg.setStandardButtons(QMessageBox.Ok)
                msg.exec_()
                return

            self._start_auto_worker(emu_id)
        except Exception as e:
            logging.warning(f"[Config] Lỗi toggle: {e}")

    def _refresh_config_toggle_btn(self):
        try:
            if not hasattr(self, 'btn_config_toggle'):
                return
            if not hasattr(self, 'cb_config_emu'):
                return
            emu_id_short = self.cb_config_emu.currentText()

            if not emu_id_short or emu_id_short.startswith("("):
                self.btn_config_toggle.setEnabled(False)
                self.btn_config_toggle.setText("▶ Đi đến bãi")
                self.btn_config_toggle.setStyleSheet(self.DISABLED_BTN_STYLE)
                self.btn_config_toggle.setToolTip(
                    "Chưa chọn acc — vui lòng chọn acc ở combo 'Giả lập ID'.")
                return

            # ⭐ v23.31: Convert short → full
            emu_id = self._short_to_full_emu_id(emu_id_short)
            if not emu_id:
                self.btn_config_toggle.setEnabled(False)
                self.btn_config_toggle.setText("▶ Đi đến bãi")
                self.btn_config_toggle.setStyleSheet(self.DISABLED_BTN_STYLE)
                self.btn_config_toggle.setToolTip(
                    f"Không tìm thấy LDPlayer cho acc '{emu_id_short}'.")
                return

            mode = self.account_modes.get(emu_id, "stay")
            is_running = emu_id in self.auto_workers

            if is_running:
                self.btn_config_toggle.setEnabled(True)
                self.btn_config_toggle.setText("■ Dừng Auto")
                self.btn_config_toggle.setStyleSheet(self.STOP_ENABLED_STYLE)
                self.btn_config_toggle.setToolTip(
                    f"Acc {emu_id_short} đang chạy — bấm để dừng.")
            elif mode != "goto":
                self.btn_config_toggle.setEnabled(True)
                self.btn_config_toggle.setText("⚠ Đi đến bãi")
                self.btn_config_toggle.setStyleSheet(
                    "background-color: #F59E0B; color: #FFFFFF; "
                    "font-weight: bold; border-radius: 4px; padding: 6px; "
                    "font-size: 14px; border: 1px solid #D97706;")
                self.btn_config_toggle.setToolTip(
                    f"⚠ Acc {emu_id_short} đang ở chế độ 'Tại bãi'.\n"
                    f"Bấm để xem hướng dẫn đổi chế độ sang 'Đi đến'.")
            else:
                self.btn_config_toggle.setEnabled(True)
                self.btn_config_toggle.setText("▶ Đi đến bãi")
                self.btn_config_toggle.setStyleSheet(
                    "background-color: #22C55E; color: #FFFFFF; "
                    "font-weight: bold; border-radius: 4px; padding: 6px; "
                    "font-size: 14px; border: 1px solid #16A34A;")
                self.btn_config_toggle.setToolTip(
                    f"Bắt đầu Auto cho acc {emu_id_short} (mode 'Đi đến').")
        except Exception as e:
            logging.warning(f"[Config] Lỗi refresh btn: {e}")

    def _get_ldplayer_hwnd(self, emu_id):
        """
        ⭐ FIX: Lấy HWND của LDPlayer tương ứng emu_id CHỈ DỰA VÀO TITLE.
        """
        # Check cache
        if emu_id in self.ld_hwnd_cache:
            try:
                import win32gui
                hwnd = self.ld_hwnd_cache[emu_id]
                if win32gui.IsWindow(hwnd):
                    return hwnd
            except Exception:
                pass
            self.ld_hwnd_cache.pop(emu_id, None)

        try:
            import win32gui
        except ImportError:
            return None

        windows = []
        def cb(hwnd, _):
            if win32gui.IsIconic(hwnd):
                return True
            title = win32gui.GetWindowText(hwnd).lower()
            if 'ldplayer' in title or 'leidian' in title:
                exclude_kw = ("administrator:", "cmd.exe", "auto pro", "auto bot", "universal auto", 
                              "than long mobile auto", "ldplayer launcher", "console", ".bat", ".py")
                if any(kw in title for kw in exclude_kw):
                    return True
                try:
                    cr = win32gui.GetClientRect(hwnd)
                    w = cr[2] - cr[0]
                    h = cr[3] - cr[1]
                    if w > 500 and h > 400:
                        windows.append(hwnd)
                except Exception:
                    pass
            return True

        win32gui.EnumWindows(cb, None)
        expected_idx = self._get_emu_index_from_id(emu_id)

        try:
            for hwnd_candidate in windows:
                title = win32gui.GetWindowText(hwnd_candidate).strip().lower()
                match = False
                if expected_idx == 0 and title == "ldplayer":
                    match = True
                elif expected_idx > 0:
                    if (f"-{expected_idx}" in title
                            or f"ldplayer {expected_idx}" in title
                            or title == f"ldplayer{expected_idx}"):
                        match = True
                        
                if match:
                    self.ld_hwnd_cache[emu_id] = hwnd_candidate
                    return hwnd_candidate
        except Exception as e:
            logging.warning(f"[LDVis] Lỗi match title: {e}")

        return None

    def _toggle_ld_visibility(self, emu_id):
        """Toggle ẩn/hiện cửa sổ LDPlayer của emu_id."""
        try:
            import win32gui
            import win32api
            import win32con
        except ImportError:
            QMessageBox.warning(
                self, "Lỗi",
                "Thiếu module win32gui — không thể ẩn/hiện LDPlayer.")
            return

        is_hidden = self.ld_hidden_states.get(emu_id, False)

        # ⭐ v23.26: Ưu tiên HWND đã lưu khi ẩn
        # Tránh bug: LD ở X=-3000 → _get_ldplayer_hwnd không tìm thấy
        hwnd = None

        # Nếu đang ẨN → dùng HWND đã lưu (chắc chắn đúng)
        if is_hidden:
            hwnd = self.ld_saved_hwnds.get(emu_id)
            # Verify HWND còn valid
            if hwnd is not None:
                try:
                    if not win32gui.IsWindow(hwnd):
                        logging.warning(
                            f"[LDVis] ⚠️ HWND đã lưu không còn valid: {hwnd}")
                        hwnd = None
                        self.ld_saved_hwnds.pop(emu_id, None)
                except Exception:
                    hwnd = None

        # Nếu chưa có (hoặc đang HIỆN) → tìm mới / dùng cache
        if hwnd is None:
            hwnd = self._get_ldplayer_hwnd(emu_id)

        if hwnd is None:
            QMessageBox.warning(
                self, "Không tìm thấy",
                f"Không tìm thấy cửa sổ LDPlayer cho {emu_id}.\n\n"
                f"Vui lòng bấm '🔍 Quét LDPlayer / ADB' để refresh.")
            return

        if not is_hidden:
            # ── ẨN: lưu vị trí gốc → move off-screen ──
            try:
                import win32con

                # ⭐ v23.27: Nếu LDPlayer đang MINIMIZE → restore trước
                # (Windows để cửa sổ minimized ở tọa độ -32000,-32000)
                if win32gui.IsIconic(hwnd):
                    logging.info(
                        f"[LDVis] ↻ LDPlayer {emu_id} đang minimized → restore")
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    time.sleep(0.3)   # Chờ Windows restore xong

                rect = win32gui.GetWindowRect(hwnd)   # (L, T, R, B)
                l, t, r, b = rect
                w = r - l
                h = b - t

                # ⭐ v23.28: Validate vị trí — nếu vẫn là minimized artifact
                # (-32000, -32000) hoặc size quá nhỏ → dùng fallback
                if l < -5000 or t < -5000 or w < 300 or h < 300:
                    logging.warning(
                        f"[LDVis] ⚠️ Vị trí không hợp lệ {rect} → dùng fallback")
                    # ⭐ Fallback về giữa màn hình chính (nhất quán với nhánh HIỆN)
                    try:
                        screen_w = win32api.GetSystemMetrics(0)
                        screen_h = win32api.GetSystemMetrics(1)
                        w, h = 960, 540
                        l = (screen_w - w) // 2
                        t = (screen_h - h) // 2
                    except Exception:
                        l, t, w, h = 100, 100, 960, 540
                    rect = (l, t, l + w, t + h)

                self.ld_saved_positions[emu_id] = rect
                self.ld_saved_hwnds[emu_id] = hwnd

                # Move sang trái xa (-3000) — vẫn giữ size
                win32gui.MoveWindow(hwnd, -3000, t, w, h, True)
                self.ld_hidden_states[emu_id] = True
                self._update_eye_button_style(emu_id)
                logging.info(
                    f"[LDVis] 👁️ Đã ẩn LDPlayer {emu_id} "
                    f"(hwnd={hwnd}, saved_pos={rect})")
            except Exception as e:
                logging.warning(f"[LDVis] Lỗi ẩn: {e}")
        else:
            # ── HIỆN: restore vị trí ──
            try:
                import win32con

                saved = self.ld_saved_positions.get(emu_id)
                if saved:
                    l, t, r, b = saved
                    w = r - l
                    h = b - t
                else:
                    # Fallback
                    # ⭐ v23.27: Fallback về giữa màn hình chính
                    try:
                        screen_w = win32api.GetSystemMetrics(0)   # SM_CXSCREEN
                        screen_h = win32api.GetSystemMetrics(1)   # SM_CYSCREEN
                        w, h = 960, 540
                        l = (screen_w - w) // 2
                        t = (screen_h - h) // 2
                    except Exception:
                        l, t, w, h = 100, 100, 960, 540

                # ⭐ v23.27: Validate saved position — nếu là minimized artifact
                # (-32000) hoặc size quá nhỏ → dùng fallback
                if l < -5000 or t < -5000 or w < 300 or h < 300:
                    logging.warning(
                        f"[LDVis] ⚠️ Saved position không hợp lệ "
                        f"({l}, {t}, {w}x{h}) → dùng fallback")
                    # ⭐ v23.27: Fallback về giữa màn hình chính
                    try:
                        screen_w = win32api.GetSystemMetrics(0)   # SM_CXSCREEN
                        screen_h = win32api.GetSystemMetrics(1)   # SM_CYSCREEN
                        w, h = 960, 540
                        l = (screen_w - w) // 2
                        t = (screen_h - h) // 2
                    except Exception:
                        l, t, w, h = 100, 100, 960, 540

                # ⭐ v23.27: Nếu LD đang minimized → restore trước
                if win32gui.IsIconic(hwnd):
                    logging.info(
                        f"[LDVis] ↻ LDPlayer {emu_id} đang minimized → restore")
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    time.sleep(0.2)

                # ⭐ Cập nhật vị trí Overlay, nhưng KHÔNG ép buộc show()
                if emu_id in self.auto_workers:
                    ov = self.overlays.get(emu_id)
                    if ov is not None:
                        try:
                            ov.setGeometry(l, t, w, h)
                            # Không gọi ov.show() ở đây để tránh đè lên Tool
                            self.overlay_last_states[emu_id] = True
                            logging.info(
                                f"[LDVis] 🛡️ Đã cập nhật vị trí Overlay "
                                f"({l}, {t}, {w}x{h}) cho {emu_id}")
                        except Exception as e:
                            logging.warning(f"[LDVis] Lỗi force overlay: {e}")

                # ⭐ MoveWindow LDPlayer về vị trí gốc
                win32gui.MoveWindow(hwnd, l, t, w, h, True)

                # ⭐ v23.27: Đảm bảo LDPlayer hiện rõ (không minimize)
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
                # ⭐ Không dùng SW_RESTORE nữa vì đã restore ở trên

                # ⭐ Đưa LDPlayer lên foreground — CÁCH AN TOÀN
                # SetForegroundWindow có thể bị Windows block → dùng trick
                try:
                    # Trick: Đưa 1 cửa sổ khác lên trước rồi mới đưa LD lên
                    # Điều này bypass được giới hạn của Windows
                    win32gui.SetForegroundWindow(hwnd)
                except Exception:
                    try:
                        win32gui.BringWindowToTop(hwnd)
                    except Exception:
                        pass

                self.ld_hidden_states[emu_id] = False
                self._update_eye_button_style(emu_id)
                logging.info(
                    f"[LDVis] 👁️ Đã hiện LDPlayer {emu_id} "
                    f"tại ({l}, {t}, {w}x{h})")
            except Exception as e:
                logging.warning(f"[LDVis] Lỗi hiện: {e}")

    def _update_eye_button_style(self, emu_id):
        """Cập nhật style nút 👁 theo trạng thái ẩn/hiện."""
        btn = self.table_eye_buttons.get(emu_id)
        if btn is None:
            return
        is_hidden = self.ld_hidden_states.get(emu_id, False)
        if is_hidden:
            # Đang ẩn → nút hiển thị "🚫", màu xám (bấm để HIỆN)
            btn.setText("🚫")
            btn.setToolTip(f"LDPlayer [{emu_id}] đang ẨN — bấm để HIỆN")
            btn.setStyleSheet(
                "background-color: #6B7280; color: #FFFFFF; "
                "font-weight: bold; border-radius: 4px; padding: 3px; "
                "font-size: 14px; border: 1px solid #4B5563;")
        else:
            # Đang hiện → nút hiển thị "👁", màu vàng (bấm để ẨN)
            btn.setText("👁")
            btn.setToolTip(f"LDPlayer [{emu_id}] đang HIỆN — bấm để ẨN")
            btn.setStyleSheet(
                "background-color: #F59E0B; color: #FFFFFF; "
                "font-weight: bold; border-radius: 4px; padding: 3px; "
                "font-size: 14px; border: 1px solid #D97706;")
    
    def _rescue_all_ldplayer(self):
        """
        ⭐ v23.26: Cứu hộ — force hiện TẤT CẢ LDPlayer đang ẩn.
        Dùng khi bug khiến LD biến mất không hiện lại được.
        """
        try:
            import win32gui
        except ImportError:
            QMessageBox.warning(self, "Lỗi", "Thiếu module win32gui.")
            return

        # ⭐ Cách 1: Thử MoveWindow tất cả LDPlayer về 100,100
        rescued = 0
        try:
            def cb(hwnd, _):
                nonlocal rescued
                if win32gui.IsIconic(hwnd):
                    return True
                title = win32gui.GetWindowText(hwnd).lower()
                if 'ldplayer' in title or 'leidian' in title:
                    # Skip console
                    if any(kw in title for kw in (
                            "administrator:", "cmd.exe",
                            "auto pro", "auto bot", "universal auto",
                            "than long mobile auto", "ldplayer launcher",
                            "console", ".bat", ".py")):
                        return True
                    try:
                        cr = win32gui.GetClientRect(hwnd)
                        w = cr[2] - cr[0]
                        h = cr[3] - cr[1]
                        if w > 500 and h > 400:
                            # Force hiện ra giữa màn hình
                            win32gui.MoveWindow(hwnd, 100, 100, w, h, True)
                            win32gui.ShowWindow(hwnd, 5)  # SW_SHOW
                            rescued += 1
                            logging.info(
                                f"[Rescue] 🔧 Đã cứu hộ LDPlayer "
                                f"hwnd={hwnd} title='{title}'")
                    except Exception as e:
                        logging.warning(f"[Rescue] Lỗi: {e}")
                return True

            win32gui.EnumWindows(cb, None)
        except Exception as e:
            logging.warning(f"[Rescue] EnumWindows lỗi: {e}")

        # ⭐ Reset state của tất cả acc
        for emu_id in list(self.ld_hidden_states.keys()):
            self.ld_hidden_states[emu_id] = False
            self.ld_saved_hwnds.pop(emu_id, None)
            self.ld_saved_positions.pop(emu_id, None)
            self.ld_hwnd_cache.pop(emu_id, None)
            self._update_eye_button_style(emu_id)

        if rescued > 0:
            QMessageBox.information(
                self, "Cứu Hộ Thành Công",
                f"Đã force hiện {rescued} LDPlayer về vị trí (100, 100).\n\n"
                f"Bấm '🔍 Quét LDPlayer / ADB' nếu cần refresh.")
        else:
            QMessageBox.warning(
                self, "Không Có LDPlayer",
                "Không tìm thấy LDPlayer nào đang chạy.\n\n"
                "Có thể LDPlayer đã bị đóng — vui lòng mở lại.")
    
    # ==================================================================
    # ⭐ v24.20 FIX: PRE-CHECK chạy trong THREAD RIÊNG → không treo GUI
    # ==================================================================
    def _precheck_before_start_async(self, emulator_id):
        """
        Chạy pre-check trong thread riêng.
        Khi xong → tự động gọi _on_precheck_done().
        """
        if emulator_id in getattr(self, '_precheck_threads', {}):
            logging.info(f"[PreCheck] {emulator_id} đang check — bỏ qua")
            return

        if not hasattr(self, '_precheck_threads'):
            self._precheck_threads = {}

        self._set_status_for_emu(emulator_id, "🔍 Đang kiểm tra...", "#FBBF24")

        thread = PreCheckThread(self.adb, emulator_id, self)
        thread.finished_signal.connect(self._on_precheck_done)
        thread.finished.connect(
            lambda eid=emulator_id: self._precheck_threads.pop(eid, None))
        self._precheck_threads[emulator_id] = thread
        thread.start()

    def _on_precheck_done(self, emulator_id, ok, reason, info):
        """Callback khi pre-check xong — chạy trên main thread."""
        import logging as _log

        if not ok:
            self._set_status_for_emu(emulator_id, "⚠️ Không sẵn sàng", "#EF4444")
            _log.warning(f"[PreCheck] {emulator_id} FAIL — reason={reason}")

            if reason == 'DEVICE_NOT_FOUND':
                msg = QMessageBox(self)
                msg.setIcon(QMessageBox.Warning)
                msg.setWindowTitle("LDPlayer chưa chạy")
                msg.setText(
                    f"⚠ Không tìm thấy LDPlayer [{emulator_id}].\n\n"
                    f"Vui lòng kiểm tra:")
                msg.setInformativeText(
                    f"1. LDPlayer đã được mở chưa?\n"
                    f"2. ADB Debug đã bật trong LDPlayer chưa?\n"
                    f"   (Settings → Other → ADB Debugging → ON)\n"
                    f"3. Đã bấm '🔍 Quét LDPlayer / ADB' chưa?\n\n"
                    f"Thiết bị ADB hiện có: "
                    f"{info.get('devices', []) or '(không có)'}"
                )
                msg.setStandardButtons(QMessageBox.Ok)
                msg.exec_()

            elif reason == 'GAME_NOT_LOADED':
                msg = QMessageBox(self)
                msg.setIcon(QMessageBox.Warning)
                msg.setWindowTitle("Game chưa vào màn hình chơi")
                msg.setText(
                    f"⚠ Game trên LDPlayer [{emulator_id}] chưa vào "
                    f"màn hình chơi.\n\nVui lòng:")
                msg.setInformativeText(
                    f"1. Đăng nhập vào game Thần Long Mobile.\n"
                    f"2. Đợi vào màn hình chính (thấy nhân vật + HUD).\n"
                    f"3. Bấm lại ▶ để bắt đầu Auto.\n\n"
                    f"Chi tiết: white_ratio="
                    f"{info.get('white_ratio', 0):.3f}"
                )
                msg.setStandardButtons(QMessageBox.Ok)
                msg.exec_()

            elif (reason.startswith('ADB_ERROR')
                  or reason.startswith('CHECK_ERROR')
                  or reason.startswith('EXCEPTION')):
                QMessageBox.critical(
                    self, "Lỗi kiểm tra",
                    f"❌ Lỗi khi kiểm tra [{emulator_id}]:\n\n{reason}")
            else:
                QMessageBox.warning(
                    self, "Không sẵn sàng",
                    f"⚠ [{emulator_id}] không sẵn sàng: {reason}")
            return

        _log.info(f"[PreCheck] ✅ {emulator_id} sẵn sàng — bắt đầu Auto")
        self._set_status_for_emu(emulator_id, "✅ Sẵn sàng", "#22C55E")
        self._start_auto_worker_after_precheck(emulator_id)

    def _start_auto_worker(self, emulator_id):
        """
        ⭐ v24.20 FIX: Wrapper — precheck async.
        ⭐ v24.23: Warning khi chạy acc thứ 4 trở lên.
        """
        if emulator_id in self.auto_workers:
            return
        if not emulator_id or emulator_id.startswith("PC_"):
            QMessageBox.warning(
                self, "Không hỗ trợ",
                "Auto Runner chỉ hỗ trợ giả lập LDPlayer (ADB).")
            return

        if self.ld_hidden_states.get(emulator_id, False):
            QMessageBox.warning(
                self, "LDPlayer đang ẩn",
                f"LDPlayer [{emulator_id}] đang bị ẩn khỏi màn hình.\n\n"
                f"Vui lòng bấm nút 🚫 để HIỆN LDPlayer trước khi bắt đầu Auto.")
            return

        # ⭐ v24.23: Warning khi đang có ≥3 acc chạy (acc thứ 4 trở lên)
        if len(self.auto_workers) >= 3:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Warning)
            msg.setWindowTitle("⚠️ Cảnh báo rủi ro")
            msg.setText("CẢNH BÁO SỬ DỤNG NHIỀU TÀI KHOẢN")
            msg.setInformativeText(
                f"Bạn đang có <b>{len(self.auto_workers)}</b> tài khoản "
                f"chạy auto cùng lúc.\n\n"
                f"⚠️ <b>Nhà phát hành sẽ biết bạn đang sử dụng tool,</b> "
                f"gây ảnh hưởng đến account của bạn.\n\n"
                f"Bạn có chắc chắn vẫn muốn sử dụng &gt; 3 tài khoản?"
            )
            msg.setTextFormat(Qt.RichText)
            msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
            msg.setDefaultButton(QMessageBox.Cancel)
            msg.button(QMessageBox.Ok).setText("Vẫn chạy")
            msg.button(QMessageBox.Cancel).setText("Hủy")
            if msg.exec_() != QMessageBox.Ok:
                self.append_log(
                    time.strftime("%H:%M:%S"), "WARNING",
                    f"⏹ User hủy chạy acc thứ {len(self.auto_workers)+1} "
                    f"({emulator_id})")
                return

        # ⭐ v24.20: Gọi precheck async
        self._precheck_before_start_async(emulator_id)

    def _start_auto_worker_after_precheck(self, emulator_id):
        """
        ⭐ v24.20: Logic start auto THẬT (sau khi precheck OK).
        Chạy trên main thread.
        """
        if emulator_id in self.auto_workers:
            return

        # ⭐ v24.72: Bắt đầu đếm thời gian sử dụng (chỉ lần đầu Play)
        self._start_usage_timer()

        # ⭐ v23.18: Đọc mode từ ComboBox
        mode = self.account_modes.get(emulator_id, "stay")
        use_train_ui = (mode == "goto")
        # ⭐ v23.19: Đọc chu kỳ per-acc
        cycle_min = self.account_cycles.get(
            emulator_id, DEFAULT_CYCLE_MINUTES)
        logging.info(f"[Start] {emulator_id} mode={mode} cycle={cycle_min}p")

        # ⭐ v23.28: Truyền emu_id để build @GOTO từ account_spots[emu_id]
        config = self.get_current_config(
            use_train_ui=use_train_ui, cycle_min=cycle_min,
            emu_id=emulator_id)
        # ⭐ v24.5: Truyền số acc đang chạy để worker tự điều chỉnh
        config['_running_acc_count'] = len(self.auto_workers) + 1
        if use_train_ui:
            config['start_with_phase_7'] = True

        worker = AutoRunnerThread(self.adb, emulator_id, config, self.emitter)
        worker.finished_signal.connect(self._on_auto_worker_finished)
        worker.countdown_signal.connect(self._on_countdown_tick)
        worker.money_sum_signal.connect(self._on_money_sum_received)
        worker.money_earned_signal.connect(self._on_money_earned_update)
        worker.train_state_signal.connect(self._on_train_state_changed) # ⭐ Kết nối
        self.auto_workers[emulator_id] = worker
        worker.start()

        # ⭐ Lưu thời gian bắt đầu của acc này để tính TB 1h
        self.account_start_times[emulator_id] = time.time()

        # ⭐ KHÔNG reset vàng khi bấm Play. Giữ nguyên số vàng đã cộng dồn trước đó.
        _row = self._find_row_by_emu(emulator_id)
        if _row >= 0:
            _item = self.table.item(_row, 3)
            if _item:
                current_money = self.account_money_earned.get(emulator_id, 0)
                if current_money > 0:
                    _item.setText(f"+{current_money} vàng")
                    _item.setForeground(QColor("#22C55E"))
                elif current_money < 0:
                    _item.setText(f"{current_money} vàng")
                    _item.setForeground(QColor("#EF4444"))
                else:
                    _item.setText("0 vàng")
                    _item.setForeground(QColor("#94A3B8"))

        self._refresh_table_buttons_for_auto()

        # Status ban đầu = '⏱️ Cày {cycle}:00'
        try:
            cycle_init = int(self.account_cycles.get(
                emulator_id, DEFAULT_CYCLE_MINUTES))
        except Exception:
            cycle_init = DEFAULT_CYCLE_MINUTES
        if cycle_init < MIN_CYCLE_MINUTES:
            cycle_init = MIN_CYCLE_MINUTES
        self._set_status_for_emu(
            emulator_id,
            f"⏱️ Cày {cycle_init:02d}:00",
            "#FFD700")
        self._ensure_char_info_thread(emulator_id)

        # Health monitor khi ≤ 7 acc
        if len(self.auto_workers) <= 7:
            self._ensure_health_monitor(emulator_id)

        # Foreground hook
        self._start_foreground_hook()

        # Đăng ký HWND + mouse hook
        try:
            hwnd = (self.ld_hwnd_cache.get(emulator_id)
                    or self.ld_saved_hwnds.get(emulator_id)
                    or self._get_ldplayer_hwnd(emulator_id))
            if hwnd:
                self._auto_hwnds_set.add(int(hwnd))
                logging.info(
                    f"[MouseHook] ➕ Đăng ký hwnd={hwnd} cho {emulator_id} "
                    f"(tổng auto hwnd: {len(self._auto_hwnds_set)})")
        except Exception as e:
            logging.warning(f"[MouseHook] Không đăng ký được hwnd: {e}")
        self._start_mouse_hook()

        self._show_overlay(emulator_id)
        self._update_running_count_label()

    def _stop_auto_worker(self, emulator_id):
        worker = self.auto_workers.get(emulator_id)
        if worker is None:
            return
        worker.stop()
        
        # ⭐ v25.7: Clear train_spot_text khi Stop
        # → Lần Play sau sẽ chạy P2 chu kỳ 1, đọc lại vị trí MỚI từ UI
        try:
            clear_train_spot(emu_id=emulator_id)
            logging.info(
                f"[Stop] 🗑️ Đã xóa train_spot_text của {emulator_id} "
                f"(Play lại sẽ lưu vị trí mới từ UI)")
        except Exception as e:
            logging.warning(f"[Stop] Lỗi clear train_spot: {e}")

    def _on_train_state_changed(self, emu_id, is_training):
        pause_btn = self.table_pause_buttons.get(emu_id)
        sell_btn = self.table_sell_buttons.get(emu_id)
        
        if is_training:
            if pause_btn:
                pause_btn.setEnabled(True)
                # ⭐ FIX: Thêm padding 0px
                pause_btn.setStyleSheet("background-color: #F59E0B; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
            if sell_btn:
                sell_btn.setEnabled(True)
                # ⭐ FIX: Thêm padding 0px
                sell_btn.setStyleSheet("background-color: #EF4444; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
        else:
            if pause_btn:
                pause_btn.setEnabled(False)
                pause_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
                pause_btn.setText("⏸") # Đổi lại Emoji
            if sell_btn:
                sell_btn.setEnabled(False)
                sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")

    def _toggle_pause_auto(self, emu_id):
        worker = self.auto_workers.get(emu_id)
        if not worker: return
        
        is_now_paused = worker.toggle_pause()
        btn = self.table_pause_buttons.get(emu_id)
        sell_btn = self.table_sell_buttons.get(emu_id)
        
        if is_now_paused:
            self._hide_overlay(emu_id)
            try:
                hwnd = (self.ld_hwnd_cache.get(emu_id) or self.ld_saved_hwnds.get(emu_id))
                if hwnd:
                    self._auto_hwnds_set.discard(int(hwnd))
            except Exception: pass
            
            if btn:
                btn.setText("▶") # ⭐ FIX: Dùng icon Play
                btn.setStyleSheet(self.PLAY_ENABLED_STYLE + " padding: 0px; text-align: center;")
                btn.setToolTip("Tiếp tục Auto")
            if sell_btn:
                sell_btn.setEnabled(False)
                sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE)
            self._set_status_for_emu(emu_id, "⏸️ Tạm dừng (thao tác)", "#F59E0B")
        else:
            self._show_overlay(emu_id)
            
            # ⭐ v25.8 (Option B): BƯỚC 1 — Cập nhật config MỚI từ UI
            # → P2 cycle 1 sẽ dùng Map+Bãi mới nếu user đã đổi trong lúc Pause
            try:
                mode = self.account_modes.get(emu_id, "stay")
                use_train_ui = (mode == "goto")
                cycle_min = self.account_cycles.get(emu_id, DEFAULT_CYCLE_MINUTES)
                
                new_config = self.get_current_config(
                    use_train_ui=use_train_ui, cycle_min=cycle_min, emu_id=emu_id)
                new_config['_running_acc_count'] = max(len(self.auto_workers), 1)
                if use_train_ui:
                    new_config['start_with_phase_7'] = True
                
                # So sánh config cũ vs mới (chỉ log khi có thay đổi)
                old_spot = (worker.config.get('phase7_goto_command') or 
                           worker.config.get('goto_command') or '—')
                new_spot = (new_config.get('phase7_goto_command') or 
                           new_config.get('goto_command') or '—')
                
                worker.config = new_config
                
                if old_spot != new_spot:
                    logging.warning(
                        f"[Resume] 🔄 Config ĐÃ ĐỔI cho {emu_id}: "
                        f"{old_spot} → {new_spot}")
                else:
                    logging.info(
                        f"[Resume] 🔄 Cập nhật config cho {emu_id} "
                        f"(spot không đổi: {new_spot})")
            except Exception as e:
                logging.warning(f"[Resume] Lỗi cập nhật config: {e}")
            
            # ⭐ v25.8 (Option B): BƯỚC 2 — Clear train_spot
            # → P2 cycle 1 sẽ chạy lại (12 bước) và dùng config MỚI
            try:
                clear_train_spot(emu_id=emu_id)
                logging.info(
                    f"[Resume] 🗑️ Clear train_spot → P2 sẽ đọc từ config mới")
            except Exception:
                pass
            
            try:
                hwnd = (self.ld_hwnd_cache.get(emu_id) or self.ld_saved_hwnds.get(emu_id))
                if hwnd:
                    self._auto_hwnds_set.add(int(hwnd))
            except Exception: pass
            
            if btn:
                btn.setText("II") 
                # ⭐ FIX BUG: Disable nút Pause khi đang chạy P1 -> P2 (chờ train)
                btn.setEnabled(False) 
                btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
                btn.setToolTip("Đang chạy P1 -> P2, vui lòng chờ...")
            if sell_btn:
                # ⭐ FIX: Không bật Sell ngay. Chờ chạy xong P1, P2 thì thread sẽ gửi signal để bật
                sell_btn.setEnabled(False)
                sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            
            # ⭐ Cập nhật status báo hiệu đang chạy lại P1 → P2
            self._set_status_for_emu(emu_id, "▶️ Resume: Đang chạy P1 → P2...", "#38BDF8")

    def _trigger_force_sell(self, emu_id):
        """
        Bấm nút 💰 SELL:
        - Disable NGAY nút SELL + PAUSE (trước khi worker đếm 3-2-1)
        - Nếu đang Pause → khôi phục overlay + mouse hook
        - Đổi status ngay → rồi mới trigger worker
        """
        worker = self.auto_workers.get(emu_id)
        if not worker:
            return

        was_paused = worker.is_paused

        # ⭐ Disable NGAY nút SELL (tránh user bấm lại)
        sell_btn = self.table_sell_buttons.get(emu_id)
        if sell_btn:
            sell_btn.setEnabled(False)
            sell_btn.setStyleSheet(
                self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")

        # ⭐ Disable NGAY nút PAUSE (không cho pause khi đang bán)
        pause_btn = self.table_pause_buttons.get(emu_id)
        if pause_btn:
            pause_btn.setEnabled(False)
            pause_btn.setStyleSheet(
                self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            if was_paused:
                pause_btn.setText("II")   # Đổi icon về trạng thái "đang chạy"

        # ⭐ Nếu đang Pause → khôi phục overlay + mouse hook
        if was_paused:
            self._show_overlay(emu_id)
            try:
                hwnd = (self.ld_hwnd_cache.get(emu_id)
                        or self.ld_saved_hwnds.get(emu_id))
                if hwnd:
                    self._auto_hwnds_set.add(int(hwnd))
            except Exception:
                pass

        # ⭐ Đổi status ngay lập tức
        self._set_status_for_emu(emu_id, "🛒 Đang về bán đồ...", "#F59E0B")

        # ⭐ Trigger worker (set force_sell = True, tự unpause)
        worker.trigger_force_sell()

    def _on_money_sum_received(self, emu_id, total_copper, num_cycles, deltas):
        """Nhận tổng kết VÀNG từ worker — lưu để hiện popup khi stop."""
        self.money_summary[emu_id] = {
            'total': total_copper,
            'cycles': num_cycles,
            'deltas': deltas,
        }
        logging.info(
            f"[Money] 📊 Nhận tổng kết {emu_id}: "
            f"{total_copper:+d} vàng qua {num_cycles} chu kỳ")

    def _show_all_money_summary(self):
        """⭐ v23.52: Popup tổng kết VÀNG TẤT CẢ acc sau khi bấm DỪNG TẤT CẢ."""
        self._stopping_all = False   # Reset flag

        logging.info(
            f"[Money] 📊 _show_all_money_summary — "
            f"có {len(self.money_summary)} acc trong summary")

        # ── Trường hợp 1: Không có data ──
        if not self.money_summary:
            QMessageBox.information(
                self, "⏹ Đã dừng tất cả",
                "Đã dừng Auto cho tất cả tài khoản.\n\n"
                "(Chưa có dữ liệu vàng để tổng kết)")
            return

        # ── Trường hợp 2: Có data → build bảng tổng kết ──
        lines = []
        grand_total = 0
        num_accs = len(self.money_summary)

        for emu_id in sorted(self.money_summary.keys()):
            info = self.money_summary[emu_id]
            total = info['total']
            cycles = info['cycles']
            grand_total += total

            if total > 0:
                color = "#22C55E"
            elif total < 0:
                color = "#EF4444"
            else:
                color = "#94A3B8"

            lines.append(
                f"• <b>{emu_id}</b> — {cycles} chu ky: "
                f"<span style='color:{color}; font-weight:bold;'>"
                f"{total:+d} vang</span>"
            )

        gt_color = "#FBBF24" if grand_total > 0 else "#94A3B8"
        body = (
            f"<b style='color:#22C55E;'>DA DUNG AUTO TAT CA</b><br>"
            f"<span style='color:#94A3B8;'>Tong {num_accs} tai khoan</span>"
            f"<br><br>"
            + "<br>".join(lines)
            + f"<br><br>"
            f"<b style='color:{gt_color}; font-size:15px;'>"
            f"GRAND TOTAL: {grand_total:+d} vang</b>"
        )

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle(f"💰 Tổng Kết Đãi Vàng — {num_accs} Acc")
        msg.setTextFormat(Qt.RichText)
        msg.setText(body)
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec_()

        self.money_summary.clear()

    def _show_money_summary_popup(self, emu_id):
        """
        Popup tổng kết VÀNG cho 1 acc.
        - CHỈ hiển thị: Tên acc + Số chu kỳ + TỔNG VÀNG
        - Màu TỔNG VÀNG thay đổi theo kết quả:
            + Dương → xanh lá (#22C55E)
            + Âm    → đỏ      (#EF4444)
            + Bằng 0 → xám    (#94A3B8)
        """
        info = self.money_summary.pop(emu_id, None)
        if info is None:
            return

        total = info['total']
        cycles = info['cycles']

        if total > 0:
            color = "#22C55E"
        elif total < 0:
            color = "#EF4444"
        else:
            color = "#94A3B8"

        if cycles == 0:
            body = (
                f"Acc <b>{emu_id}</b><br><br>"
                f"<span style='color:#94A3B8;'>"
                f"Chưa trải qua chu kỳ bán nào.</span>"
            )
        else:
            body = (
                f"<b>Acc:</b> {emu_id}<br>"
                f"<b>Số chu kỳ:</b> {cycles}<br><br>"
                f"<b style='color:{color}; font-size:16px;'>"
                f"TỔNG VÀNG: {total:+d} vàng</b>"
            )

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle(f"💰 Tổng Kết Vàng — {emu_id}")
        msg.setTextFormat(Qt.RichText)
        msg.setText(body)
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec_()

    def _on_auto_worker_finished(self, emulator_id, reason):
        if emulator_id in self.auto_workers:
            try:
                w = self.auto_workers[emulator_id]
                if w.isRunning():
                    w.wait(500)
            except Exception:
                pass
            try:
                del self.auto_workers[emulator_id]
                # ⭐ Xóa thời gian chạy của acc này
                self.account_start_times.pop(emulator_id, None)
            except Exception:
                pass

        self._refresh_table_buttons_for_auto()             # ⭐ tự tính theo running set
        self._set_status_for_emu(emulator_id, "Chưa Bật Auto", "#94A3B8")

         # ⭐ Chỉ ẩn overlay + dừng charinfo của emu này
        self._hide_overlay(emulator_id)
        self._stop_char_info_thread(emulator_id)
        # ⭐ v24.0: Dừng health monitor
        self._stop_health_monitor(emulator_id)

        # ⭐ v23.33: Gỡ HWND khỏi set auto
        try:
            hwnd = (self.ld_hwnd_cache.get(emulator_id)
                    or self.ld_saved_hwnds.get(emulator_id))
            if hwnd:
                self._auto_hwnds_set.discard(int(hwnd))
                logging.info(
                    f"[MouseHook] ➖ Gỡ hwnd={hwnd} của {emulator_id} "
                    f"(còn auto hwnd: {len(self._auto_hwnds_set)})")
        except Exception:
            pass

        self.append_log(
            time.strftime("%H:%M:%S"), "WARNING",
            f"⏹ Auto Runner [{emulator_id}] đã dừng ({reason}).")
        self._update_running_count_label()
        # ⭐ FIX CASE 2: Kiểm tra nếu dừng do Disconnect
        if reason == "disconnect":
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Critical)
            msg.setWindowTitle("🚨 MẤT KẾT NỐI MÁY CHỦ")
            msg.setText(f"TÀI KHOẢN [{emulator_id}] ĐÃ BỊ NGẮT KẾT NỐI!")
            msg.setInformativeText(
                f"Tool đã dừng Auto cho tài khoản này.\n\n"
                f"Vui lòng thao tác thủ công:\n"
                f"1. Mở LDPlayer, đăng nhập lại vào game.\n"
                f"2. Chờ vào màn hình chơi.\n"
                f"3. Bấm nút ▶ (Play) trên Tool để chạy lại."
            )
            msg.setStandardButtons(QMessageBox.Ok)
            msg.exec_()
            return # Bỏ qua popup tổng kết vàng

        # ⭐ v23.52: Nếu đang stop-ALL → KHÔNG hiện popup riêng
        if not getattr(self, '_stopping_all', False):
            QTimer.singleShot(300, lambda eid=emulator_id:
                        self._show_money_summary_popup(eid))
    # ==================================================================
    # UI
    # ==================================================================
    @staticmethod
    def _ui_sleep(seconds: float, step: float = 0.05):
        if seconds <= 0:
            return
        end_time = time.time() + seconds
        while time.time() < end_time:
            QApplication.processEvents()
            remaining = end_time - time.time()
            if remaining <= 0:
                break
            time.sleep(min(step, remaining))

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        top_bar = self.create_top_control_bar()
        main_layout.addWidget(top_bar)

        character_table_box = self.create_character_table()

        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self.create_tab_main_activity(), "🎯 Hoạt động chính")
        self.tab_widget.addTab(self.create_tab_chart(), "📈 Biểu đồ Vàng")
        self.tab_widget.addTab(self.create_tab_debug(), "⚙️ Quản lý Giả lập & ADB")

        # ⭐ v24.25: Layout khác nhau cho admin vs user
        if self.is_admin:
            # Admin: bảng nhỏ (120), tab chiếm phần lớn (log)
            main_layout.addWidget(character_table_box, stretch=0)
            main_layout.addWidget(self.tab_widget, stretch=1)
        else:
            # User: bảng rộng (chiếm 60%), tab gọn (40%)
            main_layout.addWidget(character_table_box, stretch=3)
            main_layout.addWidget(self.tab_widget, stretch=2)

    def create_top_control_bar(self):
        frame = QFrame()
        frame.setObjectName("topBar")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(10, 6, 10, 6)

        title_label = QLabel(f"<b>{APP_TITLE}</b>")
        title_label.setStyleSheet("font-size: 15px; color: #4CAF50;")
        layout.addWidget(title_label)

        # --- 1. Thông tin User ---
        user_display = self.username if self.username else "(chưa rõ)"
        role_display = "👑 Admin" if self.is_admin else "👤 User"
        self.lbl_user_info = QLabel(f"{role_display}  <b>{user_display}</b>")
        self.lbl_user_info.setToolTip(f"Đang đăng nhập: {user_display} ({role_display})")
        self.lbl_user_info.setStyleSheet(
            "color: #38BDF8; font-weight: bold; font-size: 13px; "
            "background-color: #0F172A; padding: 6px 12px; "
            "border-radius: 4px; border: 1px solid #1E40AF;")
        layout.addWidget(self.lbl_user_info)

        # --- 2. Số acc đang chạy (Đã khôi phục) ---
        self.lbl_running_count = QLabel("🎮 0 acc đang chạy")
        self.lbl_running_count.setToolTip("Số tài khoản LDPlayer đang chạy Auto (cập nhật realtime)")
        self.lbl_running_count.setStyleSheet(
            "color: #666666; font-weight: bold; font-size: 14px; "
            "background-color: #1a1b1e; padding: 6px 12px; "
            "border-radius: 4px; border: 1px solid #333;")
        layout.addWidget(self.lbl_running_count)

        # --- 3. Thời gian sử dụng ---
        self.lbl_usage_time = QLabel("⏱️ 00:00:00")
        self.lbl_usage_time.setToolTip("Thời gian sử dụng tool kể từ khi bắt đầu Play.")
        self.lbl_usage_time.setStyleSheet(
            "color: #FBBF24; font-weight: bold; font-size: 14px; "
            "background-color: #1a1b1e; padding: 6px 12px; "
            "border-radius: 4px; border: 1px solid #FBBF24;")
        layout.addWidget(self.lbl_usage_time)

        # Đẩy các nút về bên phải
        layout.addStretch()

        # --- 5. Các nút chức năng ---
        self.btn_refresh = QPushButton("🔍 Quét LDPlayer")
        self.btn_refresh.setMinimumWidth(110)
        self.btn_refresh.setToolTip("Quét lại danh sách LDPlayer / ADB")
        self.btn_refresh.clicked.connect(self.refresh_emulators)
        layout.addWidget(self.btn_refresh)

        self.btn_rescue_ld = QPushButton("👁 Hiện All LD")
        self.btn_rescue_ld.setMinimumWidth(120)
        self.btn_rescue_ld.setToolTip("Force hiện TẤT CẢ LDPlayer đang bị ẩn về vị trí gốc.")
        self.btn_rescue_ld.setStyleSheet(
            "background-color: #DC2626; color: white; font-weight: bold; "
            "padding: 6px 12px; border-radius: 4px;")
        self.btn_rescue_ld.clicked.connect(self._rescue_all_ldplayer)
        layout.addWidget(self.btn_rescue_ld)

        self.btn_stop_all = QPushButton("⏹ DỪNG HẾT")
        self.btn_stop_all.setMinimumWidth(120)
        self.btn_stop_all.setObjectName("btnStop")
        self.btn_stop_all.setToolTip("Dừng tất cả tài khoản đang chạy Auto")
        self.btn_stop_all.clicked.connect(self.stop_all_bots)
        layout.addWidget(self.btn_stop_all)

        self.btn_logout = QPushButton("Thoát")
        self.btn_logout.setMinimumWidth(75)
        self.btn_logout.setToolTip("Đăng xuất tài khoản và quay lại màn hình đăng nhập")
        self.btn_logout.setStyleSheet(
            "background-color: #6B7280; color: white; font-weight: bold; "
            "padding: 6px 12px; border-radius: 4px; border: 1px solid #4B5563;")
        self.btn_logout.clicked.connect(self._on_logout_clicked)
        layout.addWidget(self.btn_logout)

        return frame

    def create_character_table(self):
        box = QGroupBox("Thông Tin Nhân Vật & Giả Lập Đang Chạy (LDPlayer)")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(4, 4, 4, 4)   # ⭐ Giảm margin
        layout.setSpacing(4)
        self.table = QTableWidget(0, 9)

        # ⭐ v24.25: Max height khác nhau cho admin vs user
        if self.is_admin:
            self.table.setMaximumHeight(120)   # Admin: nhỏ để dành chỗ cho log
        else:
            # User: cho phép bảng cao (chỉ giới hạn trên để tránh quá dài)
            self.table.setMaximumHeight(400)
            # ⭐ Mở rộng chiều cao dòng cho dễ đọc
            self.table.verticalHeader().setDefaultSectionSize(32)
            self.table.verticalHeader().setMinimumSectionSize(28)
        # ⭐ 9 cột — đã bỏ cột Map
        headers = [
            "ID",                 # 0
            "Tên Nhân Vật",       # 1
            "Cấp độ",             # 2
            "Vàng kiếm được",     # 3
            "Chế độ",             # 4
            "Chu kỳ",             # 5
            "Trạng Thái",         # 6
            "Action In Train",    # 7 ⭐ Cột mới
            "Action",             # 8
        ]
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        # ⭐ v23.20: Không cho user edit các ô text (Tên NV, Cấp độ, Map, Trạng thái)
        # → Tool tự động update, không phải input của user
        # (ComboBox "Chế độ" và SpinBox "Chu kỳ" vẫn dùng được bình thường)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table)
        return box

    # ------------------------------------------------------------------
    # TAB 1 — HOẠT ĐỘNG CHÍNH
    # ------------------------------------------------------------------
    def create_tab_main_activity(self):
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setSpacing(8)

        input_box = QGroupBox("⚙️ Cấu hình chuỗi Auto (per-account)")
        grid = QGridLayout(input_box)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        # ⭐ v23.28: Row 0 — Combo chọn acc + Nút ▶/⏹ (chỉ cho mode "Đi đến")
        grid.addWidget(QLabel("<b>🎮 Giả lập ID:</b>"), 0, 0)
        self.cb_config_emu = QComboBox()
        self.cb_config_emu.setMinimumWidth(200)
        self.cb_config_emu.setToolTip(
            "Chọn acc để cấu hình Map + Bãi riêng.\n"
            "Mỗi acc có Map + Bãi riêng — tự lưu khi đổi.")
        self.cb_config_emu.currentTextChanged.connect(
            self._on_config_emu_changed)
        grid.addWidget(self.cb_config_emu, 0, 1)

        # ⭐ v23.28: Nút ▶/⏹ ở vùng config — CHỈ dùng cho mode "Đi đến"
        self.btn_config_toggle = QPushButton("▶ Đi đến bãi")
        self.btn_config_toggle.setMinimumWidth(160)
        self.btn_config_toggle.setFixedHeight(34)
        self.btn_config_toggle.setToolTip(
            "Nút này CHỈ dùng khi acc được chọn có chế độ 'Đi đến'.\n"
            "Với chế độ 'Tại bãi' → vui lòng bấm ▶ ở bảng.")
        self.btn_config_toggle.clicked.connect(self._on_config_toggle_clicked)
        grid.addWidget(self.btn_config_toggle, 0, 3)

        # Row 1 — Địa điểm train (Map + Bãi)
        grid.addWidget(QLabel("<b>📍 Địa điểm Train — Map:</b>"), 1, 0)
        self.cb_train_map = QComboBox()
        self.cb_train_map.setMinimumWidth(200)
        map_names = list(TRAIN_LOCATIONS.keys()) if TRAIN_LOCATIONS else ["(chưa có data)"]
        self.cb_train_map.addItems(map_names)
        if DEFAULT_TRAIN_MAP in map_names:
            self.cb_train_map.setCurrentText(DEFAULT_TRAIN_MAP)
        self.cb_train_map.currentTextChanged.connect(self._on_train_map_changed)
        grid.addWidget(self.cb_train_map, 1, 1)

        grid.addWidget(QLabel("<b>🎯 Bãi con:</b>"), 1, 2)
        self.cb_train_spot = QComboBox()
        self.cb_train_spot.setMinimumWidth(220)
        self.cb_train_spot.currentTextChanged.connect(
            self._on_train_spot_changed)
        grid.addWidget(self.cb_train_spot, 1, 3)

         # ⭐ v24.15: Row 2 — Preview @GOTO (CHỈ ADMIN THẤY)
        if self.is_admin:
            grid.addWidget(QLabel("<b>📋 Lệnh @GOTO:</b>"), 2, 0)
            self.lbl_goto_preview = QLabel("— chưa chọn —")
            self.lbl_goto_preview.setStyleSheet(
                "color: #38BDF8; font-weight: bold; font-size: 13px; "
                "background-color: #0F172A; padding: 6px 12px; "
                "border-radius: 4px; border: 1px solid #1E40AF;")
            self.lbl_goto_preview.setMaximumHeight(38)   # ⭐ Giới hạn chiều cao
            grid.addWidget(self.lbl_goto_preview, 2, 1, 1, 3)
        else:
            # User thường: tạo label ẩn (không add vào layout)
            self.lbl_goto_preview = QLabel("")
            self.lbl_goto_preview.setVisible(False)

        # Row 3 — Hint
        lbl_hint = QLabel(
            "<span style='color:#94A3B8;'>"
            "※ Map + Bãi riêng mỗi acc. Chế độ + Chu kỳ chỉnh trong bảng ở trên."
            "</span>")
        grid.addWidget(lbl_hint, 3, 0, 1, 4)

        outer.addWidget(input_box)

        # Load spot cho map default + preview
        self._on_train_map_changed(self.cb_train_map.currentText())
        self._update_goto_preview()

        # ============ VÙNG 3: LOG BOX (CHỈ ADMIN) ============
        if self.is_admin:
            log_box = QGroupBox("📜 Nhật ký hoạt động")
            log_layout = QVBoxLayout(log_box)
            log_toolbar = QHBoxLayout()
            log_toolbar.addWidget(QLabel("Log realtime (đã tắt console):"))
            log_toolbar.addStretch()
            clear_btn = QPushButton("🗑 Xóa Log")
            clear_btn.clicked.connect(lambda: self.log_box.clear())
            log_toolbar.addWidget(clear_btn)
            log_layout.addLayout(log_toolbar)

            self.log_box = QPlainTextEdit()
            self.log_box.setReadOnly(True)
            self.log_box.setMaximumBlockCount(1500)
            self.log_box.setMinimumHeight(260)
            self.log_box.setStyleSheet(
                "background-color: #121212; color: #00FF66; "
                "font-family: Consolas, monospace; font-size: 12px;")
            log_layout.addWidget(self.log_box)

            # Admin: log chiếm phần lớn tab
            outer.addWidget(log_box, stretch=1)
        else:
            # ⭐ v24.25: User KHÔNG add log box vào layout → tab gọn hoàn toàn
            # Tạo widget rỗng (không add) → giữ reference cho code khác không crash
            self.log_box = QPlainTextEdit()
            self.log_box.setReadOnly(True)
            self.log_box.setVisible(False)
            # ⭐ KHÔNG gọi outer.addWidget(log_box) → không chiếm chỗ

            # ⭐ Thêm stretch đẩy config box lên trên, tab không bị trống
            outer.addStretch(1)

        # ⭐ v24.13: Chỉ còn btn_refresh
        self._register_action_buttons([
            self.btn_refresh,
        ])
        return tab

    def _on_train_map_changed(self, map_name):
        """Load danh sách bãi con theo map được chọn + auto save."""
        try:
            self.cb_train_spot.blockSignals(True)
            self.cb_train_spot.clear()
            info = TRAIN_LOCATIONS.get(map_name)
            if not info:
                self.cb_train_spot.addItem("(không có bãi)")
                return
            spots = info.get('spots', {})
            for spot_name in spots.keys():
                self.cb_train_spot.addItem(spot_name)
            if self.cb_train_spot.count() > 0:
                self.cb_train_spot.setCurrentIndex(0)
        except Exception as e:
            logging.warning(f"[TrainMap] Lỗi load spots: {e}")
        finally:
            try:
                self.cb_train_spot.blockSignals(False)
            except Exception:
                pass
            # ⭐ v23.28: Auto save vào account_spots
            self._save_current_config_to_account()
            self._update_goto_preview()
            try:
                self.cb_train_spot.blockSignals(False)
            except Exception:
                pass
            self._update_goto_preview()

    def _build_goto_from_map_spot(self, map_name, spot_name):
        """⭐ v23.28: Build @GOTO từ tên Map + Spot trực tiếp (không dùng combo)."""
        try:
            if not map_name or map_name.startswith("("):
                return None
            info = TRAIN_LOCATIONS.get(map_name)
            if not info:
                return None
            map_id = info.get('goto_map_id')
            if map_id is None or not isinstance(map_id, int):
                return None
            if not spot_name or spot_name.startswith("("):
                return None
            spots = info.get('spots', {})
            if spot_name not in spots:
                return None
            coord = spots[spot_name]
            if not isinstance(coord, tuple) or len(coord) != 2:
                return None
            x, y = coord
            goto_cmd = f"@GOTO_{map_id}_{x}_{y}"
            return goto_cmd
        except Exception as e:
            logging.error(f"[Goto] Lỗi build from map/spot: {e}")
            return None

    def _build_goto_from_train_ui(self):
        """Từ combo Map + Bãi → build @GOTO_<map_id>_<x>_<y>."""
        try:
            map_name = self.cb_train_map.currentText()
            spot_name = self.cb_train_spot.currentText()

            if not map_name or map_name.startswith("("):
                logging.warning(f"[Goto] Map không hợp lệ: '{map_name}'")
                return None

            info = TRAIN_LOCATIONS.get(map_name)
            if not info:
                logging.warning(f"[Goto] Không tìm thấy map '{map_name}' trong TRAIN_LOCATIONS")
                return None

            map_id = info.get('goto_map_id')
            if map_id is None or not isinstance(map_id, int):
                logging.warning(f"[Goto] Map '{map_name}' thiếu goto_map_id (int)")
                return None

            if not spot_name or spot_name.startswith("("):
                logging.warning(f"[Goto] Bãi không hợp lệ: '{spot_name}'")
                return None

            spots = info.get('spots', {})
            if spot_name not in spots:
                logging.warning(
                    f"[Goto] Bãi '{spot_name}' không có trong map '{map_name}'. "
                    f"Các bãi hợp lệ: {list(spots.keys())}")
                return None

            coord = spots[spot_name]
            if not isinstance(coord, tuple) or len(coord) != 2:
                logging.warning(f"[Goto] Toạ độ sai format: {coord}")
                return None

            x, y = coord
            goto_cmd = f"@GOTO_{map_id}_{x}_{y}"
            logging.debug(f"[Goto] Built: {goto_cmd} from {map_name} / {spot_name}")
            return goto_cmd

        except Exception as e:
            logging.error(f"[Goto] Lỗi build @GOTO: {e}")
            return None

    def _update_goto_preview(self):
        """Cập nhật label preview @GOTO khi user đổi combo Map/Bãi."""
        try:
            if not hasattr(self, 'lbl_goto_preview'):
                return
            # ⭐ v24.15: Bỏ qua nếu user thường (label ẩn)
            if not getattr(self, 'is_admin', True):
                return
            if not self.lbl_goto_preview.isVisible():
                return
            goto_cmd = self._build_goto_from_train_ui()
            if goto_cmd:
                self.lbl_goto_preview.setText(goto_cmd)
                self.lbl_goto_preview.setStyleSheet(
                    "color: #38BDF8; font-weight: bold; font-size: 13px; "
                    "background-color: #0F172A; padding: 6px 12px; "
                    "border-radius: 4px; border: 1px solid #1E40AF;")
            else:
                self.lbl_goto_preview.setText("⚠️ Chưa chọn Map + Bãi")
                self.lbl_goto_preview.setStyleSheet(
                    "color: #F59E0B; font-weight: bold; font-size: 13px; "
                    "background-color: #1a1b1e; padding: 6px 12px; "
                    "border-radius: 4px; border: 1px solid #F59E0B;")
        except Exception as e:
            logging.warning(f"[GotoPreview] Lỗi: {e}")

    def _start_phase_7_test(self):
        """Bấm nút Phase 7 → khởi động AutoRunnerThread với flag start_with_phase_7."""
        emulator_id = self.get_selected_emulator_id()
        if not emulator_id or emulator_id.startswith("PC_"):
            QMessageBox.warning(self, "Không hỗ trợ",
                "Phase 7 chỉ hỗ trợ giả lập LDPlayer (ADB).")
            return

        goto_cmd = self._build_goto_from_train_ui()
        if not goto_cmd:
            QMessageBox.warning(self, "Chưa chọn",
                "Vui lòng chọn Map + Bãi con trước khi chạy Phase 7.")
            return

        if emulator_id in self.auto_workers:
            QMessageBox.information(self, "Đang chạy",
                "Auto Runner đang chạy — dừng trước khi test Phase 7.")
            return

        config = self.get_current_config(use_train_ui=True)
        config['start_with_phase_7'] = True

        self.append_log(
            time.strftime("%H:%M:%S"), "ACTION",
            f"🧪 [PHASE 7] Đang precheck trước khi test...")

        # ⭐ v24.20 FIX: Precheck async trước khi start
        if emulator_id in getattr(self, '_precheck_threads', {}):
            QMessageBox.information(self, "Đang check",
                "Đang kiểm tra LDPlayer + Game, vui lòng đợi...")
            return
        if not hasattr(self, '_precheck_threads'):
            self._precheck_threads = {}

        self._set_status_for_emu(emulator_id, "🔍 Đang kiểm tra...", "#FBBF24")

        thread = PreCheckThread(self.adb, emulator_id, self)
        thread.finished_signal.connect(
            lambda eid, ok, reason, info: self._on_precheck_done_phase7(
                eid, ok, reason, info, config))
        thread.finished.connect(
            lambda eid=emulator_id: self._precheck_threads.pop(eid, None))
        self._precheck_threads[emulator_id] = thread
        thread.start()

    def _on_precheck_done_phase7(self, emulator_id, ok, reason, info, config):
        """Callback riêng cho Phase 7 — sau precheck OK → start với config P7."""
        if not ok:
            self._on_precheck_done(emulator_id, ok, reason, info)
            return

        self._set_status_for_emu(emulator_id, "✅ Sẵn sàng", "#22C55E")
        self.append_log(
            time.strftime("%H:%M:%S"), "ACTION",
            f"🧪 [PHASE 7] Bắt đầu test — {config.get('phase7_goto_command')} "
            f"→ {emulator_id}")

        worker = AutoRunnerThread(self.adb, emulator_id, config, self.emitter)
        worker.finished_signal.connect(self._on_auto_worker_finished)
        worker.countdown_signal.connect(self._on_countdown_tick)
        worker.money_earned_signal.connect(self._on_money_earned_update)
        worker.train_state_signal.connect(self._on_train_state_changed) # ⭐ Kết nối
        self.auto_workers[emulator_id] = worker
        worker.start()

        self._refresh_table_buttons_for_auto()
        try:
            cycle_init = int(self.account_cycles.get(
                emulator_id, DEFAULT_CYCLE_MINUTES))
        except Exception:
            cycle_init = DEFAULT_CYCLE_MINUTES
        if cycle_init < MIN_CYCLE_MINUTES:
            cycle_init = MIN_CYCLE_MINUTES
        self._set_status_for_emu(
            emulator_id,
            f"⏱️ Cày {cycle_init:02d}:00",
            "#FFD700")
        self._ensure_char_info_thread(emulator_id)
        self._show_overlay(emulator_id)
        self._update_running_count_label()

    def create_tab_chart(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # Thanh công cụ trên biểu đồ
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("<b>📈 Chọn tài khoản để xem biểu đồ:</b>"))
        
        self.cb_chart_emu = QComboBox()
        self.cb_chart_emu.setMinimumWidth(200)
        self.cb_chart_emu.currentIndexChanged.connect(self._on_chart_emu_changed)
        top_bar.addWidget(self.cb_chart_emu)
        
        top_bar.addStretch()
        layout.addLayout(top_bar)
        
        # Widget vẽ biểu đồ
        self.chart_widget = LineChartWidget()
        layout.addWidget(self.chart_widget, stretch=1)
        
        # Vùng thông số (Stats)
        self.stats_group = QGroupBox("📊 Thông số cày vàng")
        stats_layout = QVBoxLayout(self.stats_group)
        
        self.lbl_stats = QLabel("")
        self.lbl_stats.setTextFormat(Qt.RichText)
        self.lbl_stats.setStyleSheet("font-size: 14px; color: #D4D4D8; padding: 10px;")
        stats_layout.addWidget(self.lbl_stats)
        
        layout.addWidget(self.stats_group)
        
        return tab
    
    # ------------------------------------------------------------------
    # TAB 2 — QUẢN LÝ GIẢ LẬP & ADB
    # ------------------------------------------------------------------
    def create_tab_debug(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)
        adb_group_box = QGroupBox("Cấu Hình Kết Nối ADB LDPlayer")
        adb_grid_layout = QGridLayout(adb_group_box)
        adb_grid_layout.addWidget(QLabel("<b>Đường dẫn file adb.exe:</b>"), 0, 0)
        self.txt_adb_path = QLineEdit(
            self.adb.adb_path or r"D:\LDPlayer\LDPlayer14\adb.exe")
        self.txt_adb_path.setStyleSheet(
            "background-color: #0F172A; color: #38BDF8; font-weight: bold; "
            "font-size: 12px; padding: 5px;")
        adb_grid_layout.addWidget(self.txt_adb_path, 0, 1)
        adb_button_bar = QHBoxLayout()
        browse_button = QPushButton("📂 Duyệt File...")
        browse_button.clicked.connect(self.browse_adb_path)
        adb_button_bar.addWidget(browse_button)
        auto_find_button = QPushButton("🔍 Tự Quét ADB")
        auto_find_button.clicked.connect(self.auto_detect_adb)
        adb_button_bar.addWidget(auto_find_button)
        test_adb_button = QPushButton("⚡ Kiểm Tra Kết Nối")
        test_adb_button.setStyleSheet(
            "background-color: #0284C7; color: white; "
            "font-weight: bold; padding: 5px 12px;")
        test_adb_button.clicked.connect(self.test_adb_conn)
        adb_button_bar.addWidget(test_adb_button)
        connect_port_button = QPushButton("🔗 Kết Nối (127.0.0.1:5555)")
        connect_port_button.setStyleSheet(
            "background-color: #059669; color: white; "
            "font-weight: bold; padding: 5px 12px;")
        connect_port_button.clicked.connect(self.connect_ld_manual)
        adb_button_bar.addWidget(connect_port_button)
        adb_grid_layout.addLayout(adb_button_bar, 0, 2)
        layout.addWidget(adb_group_box)

        layout.addStretch()
        return tab

    def get_selected_emulator_id(self):
        try:
            device_ids = self.adb.get_devices()
            if device_ids:
                for device_id in device_ids:
                    if 'emulator' in device_id:
                        return device_id
                return device_ids[0]
            if self.table.rowCount() > 0:
                cell_item = self.table.item(0, 0)
                if cell_item and cell_item.text().strip():
                    return cell_item.text().strip()
        except Exception:
            pass
        return None

    # ⭐ v24.34: XOÁ method test_click_game — không còn dùng

    # ⭐ v24.34: XOÁ method test_detect_dai_ly — không còn dùng

    def browse_adb_path(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Chọn file adb.exe", r"C:\LDPlayer\LDPlayer9",
            "File Thực Thi ADB (adb.exe);;Tất Cả Tệp (*.*)")
        if file_path:
            self.txt_adb_path.setText(file_path)
            self.adb.adb_path = file_path
            self.test_adb_conn()

    def auto_detect_adb(self):
        detected_adb_path = self.adb.find_ldplayer_adb()
        if os.path.exists(detected_adb_path):
            self.txt_adb_path.setText(detected_adb_path)
            self.adb.adb_path = detected_adb_path
            QMessageBox.information(self, "Tìm Thấy ADB",
                f"Đã định vị được file ADB: {detected_adb_path}")
            self.test_adb_conn()
        else:
            QMessageBox.warning(self, "Chưa Tìm Thấy",
                "Chưa tìm thấy tự động trong các ổ đĩa C, D, E.")

    def connect_ld_manual(self):
        adb_path = self.txt_adb_path.text().strip()
        if os.path.exists(adb_path) or adb_path == "adb":
            self.adb.adb_path = adb_path
            self.adb.connect_ldplayer()
            device_ids = self.adb.get_devices()
            if device_ids:
                QMessageBox.information(self, "Kết Nối Thành Công",
                    f"Đã kết nối: {', '.join(device_ids)}")
            else:
                QMessageBox.warning(self, "Chưa Nhận Tín Hiệu",
                    "Chưa thấy LDPlayer phản hồi!")
        else:
            QMessageBox.warning(self, "Lỗi Đường Dẫn",
                "Đường dẫn file adb.exe không tồn tại!")

    def append_log(self, timestamp, level, message):
        # ⭐ v24.7: User thường không thấy log → skip để tiết kiệm CPU
        if not getattr(self, 'is_admin', True):
            return
        color = "#00FF66"
        if level == "WARNING": color = "#FFC107"
        elif level == "ERROR": color = "#FF5252"
        elif level == "ACTION": color = "#40C4FF"
        log_html = (
            f"<span style='color:#888;'>[{timestamp}]</span> "
            f"<b style='color:{color};'>[{level}]</b> {message}")
        try:
            self.log_box.appendHtml(log_html)
        except Exception:
            pass

    # ==================================================================
    # REFRESH EMULATORS
    # ==================================================================
    def refresh_emulators(self):
        """
        ⭐ v24.24: Wrapper — chạy get_devices() trong THREAD RIÊNG.
        Phần build UI được tách sang _on_refresh_done() (main thread).
        """
        # Nếu đang có thread chạy → bỏ qua
        if getattr(self, '_refresh_thread', None) is not None:
            if self._refresh_thread.isRunning():
                return

        # Đổi text + disable nút để user biết đang quét
        try:
            self.btn_refresh.setEnabled(False)
            self.btn_refresh.setText("⏳ Đang quét...")
            QApplication.processEvents()
        except Exception:
            pass

        self.append_log(
            time.strftime("%H:%M:%S"), "INFO",
            "[Refresh] 🔍 Đang quét LDPlayer / ADB (thread riêng)...")

        self._refresh_thread = RefreshEmulatorsThread(self.adb, self)
        self._refresh_thread.finished_signal.connect(self._on_refresh_done)
        self._refresh_thread.start()

    def _on_refresh_done(self, raw_device_ids):
        """
        ⭐ v24.24: Callback khi thread quét xong — chạy trên MAIN thread.
        Phần này KHÔNG gọi ADB nữa, chỉ build UI → nhanh.
        """
        # Restore nút refresh
        try:
            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("🔍 Quét LDPlayer / ADB")
        except Exception:
            pass

        timestamp = time.strftime("%H:%M:%S")
        self.table.setRowCount(0)
        self.table_play_buttons.clear()
        self.table_stop_buttons.clear()
        self.table_mode_combos.clear()
        self.table_eye_buttons.clear()

        # Lọc bỏ 127.0.0.1:xxx nếu có emulator-xxx
        filtered_device_ids = []
        has_emulator_device = any('emulator' in d for d in raw_device_ids)
        for device_id in raw_device_ids:
            if has_emulator_device and (
                    device_id.startswith('127.0.0.1')
                    or device_id.startswith('localhost')):
                continue
            filtered_device_ids.append(device_id)
        # ⭐ XÓA 4 DÒNG LẶP — chỉ giữ 1 vòng lặp duy nhất

        if len(filtered_device_ids) == 0:
            self.append_log(timestamp, "WARNING",
                "Không tìm thấy Giả Lập LDPlayer (ADB). "
                "Hãy bật Debug ADB trong LDPlayer → Restart.")
            return

        if self.auto_workers:
            self.append_log(timestamp, "WARNING",
                f"⚠️ Có {len(self.auto_workers)} acc đang auto — "
                f"bảng refresh nhưng auto KHÔNG bị dừng")

        # ⭐ v23.28: Populate combo "Giả lập ID" ở vùng config
        try:
            if hasattr(self, 'cb_config_emu'):
                self.cb_config_emu.blockSignals(True)
                prev_selection = self.cb_config_emu.currentText()
                self.cb_config_emu.clear()
                for dev in filtered_device_ids:
                    short_id = dev
                    if dev.startswith("emulator-"):
                        short_id = dev.replace("emulator-", "", 1)
                    elif ":" in dev:
                        short_id = dev.rsplit(":", 1)[-1]
                    self.cb_config_emu.addItem(short_id)
                # Restore selection nếu có
                if prev_selection:
                    idx = self.cb_config_emu.findText(prev_selection)
                    if idx >= 0:
                        self.cb_config_emu.setCurrentIndex(idx)
                self.cb_config_emu.blockSignals(False)
                # Load config cho acc đang chọn (nếu có)
                cur = self.cb_config_emu.currentText()
                if cur:
                    self._on_config_emu_changed(cur)
                    
            # ⭐ Populate combo cho Tab Biểu đồ
            if hasattr(self, 'cb_chart_emu'):
                self.cb_chart_emu.blockSignals(True)
                self.cb_chart_emu.clear()
                for dev in filtered_device_ids:
                    short_id = dev
                    if dev.startswith("emulator-"):
                        short_id = dev.replace("emulator-", "", 1)
                    elif ":" in dev:
                        short_id = dev.rsplit(":", 1)[-1]
                    self.cb_chart_emu.addItem(dev, short_id) # Lưu full ID, hiển thị short ID
                
                # ⭐ FIX: Tự động chọn acc đầu tiên và load biểu đồ (khung mặc định)
                if self.cb_chart_emu.count() > 0:
                    self.cb_chart_emu.setCurrentIndex(0)
                    first_emu_id = self.cb_chart_emu.currentData()
                    if first_emu_id:
                        self._update_chart(first_emu_id)
                self.cb_chart_emu.blockSignals(False)
        except Exception as e:
            logging.warning(f"[Config] Lỗi populate combo emu: {e}")

        row_index = 0
        for device_id in filtered_device_ids:
            is_running = device_id in self.auto_workers

            # ⭐ v23.20: Rút gọn ID — bỏ prefix "emulator-"
            # emulator-5554 → 5554  |  127.0.0.1:5555 → 5555  |  giữ nguyên nếu khác
            display_id = device_id
            if device_id.startswith("emulator-"):
                display_id = device_id.replace("emulator-", "", 1)
            elif ":" in device_id:
                # VD: 127.0.0.1:5555 → 5555
                display_id = device_id.rsplit(":", 1)[-1]

            self.table.insertRow(row_index)
            # Cột 0: ID (hiển thị rút gọn, KHÔNG phải key chính)
            self.table.setItem(row_index, 0, QTableWidgetItem(display_id))
            # Cột 1: Tên NV (update từ CharInfoThread)
            self.table.setItem(row_index, 1, QTableWidgetItem("—"))
            # Cột 2: Cấp độ (update từ CharInfoThread)
            self.table.setItem(row_index, 2, QTableWidgetItem("—"))
            # ⭐ Cột 3: Vàng kiếm được (cập nhật khi Phase 4 kết thúc)
            saved_earned = self.account_money_earned.get(device_id, 0)
            earned_item = QTableWidgetItem("—")
            if saved_earned > 0:
                earned_item.setText(f"+{saved_earned} vàng")
                earned_item.setForeground(QColor("#22C55E"))
            elif saved_earned < 0:
                earned_item.setText(f"{saved_earned} vàng")
                earned_item.setForeground(QColor("#EF4444"))
            else:
                earned_item.setForeground(QColor("#94A3B8"))
            self.table.setItem(row_index, 3, earned_item)

            # ⭐ Cột 4: ComboBox chế độ
            mode_combo = QComboBox()
            mode_combo.addItems(["Tại bãi", "Đi đến"])
            saved_mode = self.account_modes.get(device_id, "stay")
            mode_combo.setCurrentIndex(0 if saved_mode == "stay" else 1)
            mode_combo.setToolTip(
                "Tại bãi  → nhân vật đã ở bãi, chạy cày ngay\n"
                "Đi đến   → nhân vật ở thành, tự di chuyển đến bãi (Phase 7)")
            mode_combo.currentIndexChanged.connect(
                lambda idx, dev=device_id: self._on_mode_changed(dev, idx))
            if is_running:
                mode_combo.setEnabled(False)
            self.table.setCellWidget(row_index, 4, mode_combo)   # 4 → 5
            self.table_mode_combos[device_id] = mode_combo

            # ⭐ v23.19 Cột 5: SpinBox chu kỳ (per-acc)
            cycle_spin = QSpinBox()
            cycle_spin.setRange(MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES)
            saved_cycle = self.account_cycles.get(
                device_id, DEFAULT_CYCLE_MINUTES)
            cycle_spin.setValue(int(saved_cycle))
            cycle_spin.setSuffix(" p")
            cycle_spin.setToolTip(
                f"Chu kỳ về bán (phút) — tối thiểu {MIN_CYCLE_MINUTES}\n"
                f"Chỉ chỉnh khi Auto đang dừng")
            cycle_spin.setStyleSheet(
                "QSpinBox { background-color: #141517; color: #fff; "
                "border: 1px solid #373a40; border-radius: 4px; "
                "padding: 2px 4px; font-size: 11px; }")
            cycle_spin.valueChanged.connect(
                lambda v, dev=device_id: self._on_cycle_changed(dev, v))
            if is_running:
                cycle_spin.setEnabled(False)
            self.table.setCellWidget(row_index, 5, cycle_spin)
            self.table_cycle_spins[device_id] = cycle_spin

            # ⭐ Cột 6: Trạng thái
            if is_running:
                # ⭐ v23.25: Đang chạy → hiển thị '⏱️ Cày {cycle}:00' (ban đầu)
                # Countdown tick sẽ tự cập nhật lại giá trị đúng trong 1s tiếp theo
                try:
                    cycle_init = int(self.account_cycles.get(
                        device_id, DEFAULT_CYCLE_MINUTES))
                except Exception:
                    cycle_init = DEFAULT_CYCLE_MINUTES
                if cycle_init < MIN_CYCLE_MINUTES:
                    cycle_init = MIN_CYCLE_MINUTES
                status_item = QTableWidgetItem(
                    f"⏱️ Cày {cycle_init:02d}:00")
                status_item.setForeground(QColor("#FFD700"))
            else:
                status_item = QTableWidgetItem("Chưa Bật Auto")
                status_item.setForeground(QColor("#94A3B8"))
            self.table.setItem(row_index, 6, status_item)

            # ⭐ Cột 7: Nút Action In Train (Pause + Sell)
            train_action_widget = QWidget()
            train_action_layout = QHBoxLayout(train_action_widget)
            train_action_layout.setContentsMargins(1, 1, 1, 1)
            train_action_layout.setSpacing(2)

            # ⭐ FIX: Đổi sang Emoji + Thêm padding:0 để không bị mất chữ
            pause_btn = QPushButton("⏸") 
            pause_btn.setFixedSize(32, 26) 
            pause_btn.setToolTip("Tạm dừng đếm ngược để thao tác tay")
            pause_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            pause_btn.clicked.connect(lambda _checked=False, captured_dev=device_id: self._toggle_pause_auto(captured_dev))
            train_action_layout.addWidget(pause_btn)
            self.table_pause_buttons[device_id] = pause_btn

            sell_btn = QPushButton("💰") 
            sell_btn.setFixedSize(32, 26) 
            sell_btn.setToolTip("Về đại lý bán đồ ngay lập tức")
            sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            sell_btn.clicked.connect(lambda _checked=False, captured_dev=device_id: self._trigger_force_sell(captured_dev))
            train_action_layout.addWidget(sell_btn)
            self.table_sell_buttons[device_id] = sell_btn

            # ⭐ FIX BUG: Khôi phục trạng thái nút nếu acc đang chạy ngầm
            if is_running:
                worker = self.auto_workers.get(device_id)
                if worker:
                    if worker.is_paused:
                        pause_btn.setText("▶")
                        pause_btn.setEnabled(True)
                        pause_btn.setStyleSheet(self.PLAY_ENABLED_STYLE + " padding: 0px; text-align: center;")
                        sell_btn.setEnabled(False)
                        sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
                    else:
                        # Nếu đang chạy bình thường -> Bật 2 nút này lên
                        pause_btn.setEnabled(True)
                        pause_btn.setStyleSheet("background-color: #F59E0B; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
                        sell_btn.setEnabled(True)
                        sell_btn.setStyleSheet("background-color: #EF4444; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
            else:
                # Nếu không chạy thì để xám
                pause_btn.setEnabled(False)
                sell_btn.setEnabled(False)

            train_action_layout.addStretch()
            self.table.setCellWidget(row_index, 7, train_action_widget)

            # ⭐ Cột 8: Nút ▶ + ⏹ (Action cũ)
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(1, 1, 1, 1)   # ⭐ 2 → 1
            action_layout.setSpacing(2)                     # ⭐ 4 → 2

            # ⭐ Nút PLAY — hình tam giác trắng, nền xanh lá
            play_btn = QPushButton("▶")
            play_btn.setFixedSize(30, 26)      # ⭐ 34x28 → 30x26
            play_btn.setToolTip("Bắt đầu chuỗi Auto")
            if is_running:
                play_btn.setEnabled(False)
                play_btn.setStyleSheet(self.PLAY_DISABLED_STYLE)
            else:
                play_btn.setEnabled(True)
                play_btn.setStyleSheet(self.PLAY_ENABLED_STYLE)
            play_btn.clicked.connect(
                lambda _checked=False, captured_dev=device_id:
                    self._start_auto_worker(captured_dev))
            action_layout.addWidget(play_btn)

            # ⭐ Nút STOP — hình vuông trắng, nền đỏ
            stop_btn = QPushButton("■")
            stop_btn.setFixedSize(30, 26)      # ⭐
            stop_btn.setToolTip("Dừng chuỗi Auto")
            if is_running:
                stop_btn.setEnabled(True)
                stop_btn.setStyleSheet(self.STOP_ENABLED_STYLE)
            else:
                stop_btn.setEnabled(False)
                stop_btn.setStyleSheet(self.STOP_DISABLED_STYLE)
            stop_btn.clicked.connect(
                lambda _checked=False, captured_dev=device_id:
                    self._stop_auto_worker(captured_dev))
            action_layout.addWidget(stop_btn)

            # ⭐ v23.21: Nút 👁 ẩn/hiện LDPlayer (per-acc)
            eye_btn = QPushButton("👁")
            eye_btn.setFixedSize(30, 26)       # ⭐
            eye_btn.setToolTip("Ẩn/Hiện cửa sổ LDPlayer")
            eye_btn.setStyleSheet(
                "background-color: #F59E0B; color: #FFFFFF; "
                "font-weight: bold; border-radius: 4px; padding: 3px; "
                "font-size: 14px; border: 1px solid #D97706;")
            eye_btn.clicked.connect(
                lambda _checked=False, captured_dev=device_id:
                    self._toggle_ld_visibility(captured_dev))
            action_layout.addWidget(eye_btn)
            self.table_eye_buttons[device_id] = eye_btn

            action_layout.addStretch()
            self.table.setCellWidget(row_index, 8, action_widget)
            self.table_play_buttons[device_id] = play_btn
            self.table_stop_buttons[device_id] = stop_btn
            # ⭐ Restore style nút 👁 theo state hiện tại (nếu đang ẩn)
            self._update_eye_button_style(device_id)
            row_index += 1

        self.append_log(timestamp, "INFO",
            f"Đã kết nối {len(filtered_device_ids)} thiết bị LDPlayer qua ADB.")

        # ⭐ v24.69: User bấm "Quét LDPlayer / ADB" → RESET cache tên
        # → Stop hết CharInfoThread cũ → tạo mới → đọc lại tên
        for emu_id in list(self.char_info_threads.keys()):
            try:
                self._stop_char_info_thread(emu_id)
                logging.info(f"[CharInfo {emu_id}] 🔄 Reset cache tên")
            except Exception:
                pass

        for dev_id in filtered_device_ids:
            self._ensure_char_info_thread(dev_id)

    def toggle_single_bot(self, emulator_id):
        if emulator_id in self.workers and self.workers[emulator_id].isRunning():
            self.stop_bot(emulator_id)
        else:
            self.start_bot(emulator_id)

    def start_bot(self, emulator_id):
        config = self.get_current_config()
        worker = BotWorkerThread(emulator_id, config, self.emitter)
        self.workers[emulator_id] = worker
        worker.start()

    def stop_bot(self, emulator_id):
        if emulator_id in self.workers:
            self.workers[emulator_id].stop()
            del self.workers[emulator_id]

    def start_all_bots(self):
        """Bật auto cho tất cả LDPlayer đang kết nối."""
        devices = self.adb.get_devices()
        # Bỏ qua dòng PC_ (không hỗ trợ auto runner)
        devices = [d for d in devices if not d.startswith("PC_")]
        if not devices:
            QMessageBox.warning(
                self, "Chưa có thiết bị",
                "Không tìm thấy LDPlayer nào đang chạy.")
            return
        for device_id in devices:
            if device_id not in self.auto_workers:
                self._start_auto_worker(device_id)
        self.append_log(
            time.strftime("%H:%M:%S"), "ACTION",
            f"▶ Bắt đầu Auto cho {len(devices)} tài khoản")

    def stop_all_bots(self):
        # ⭐ v23.52: Đánh dấu đang stop-all → gộp popup
        has_running = bool(self.auto_workers)
        self._stopping_all = True

        # ⭐ v23.52: SNAPSHOT vàng TRỰC TIẾP từ workers TRƯỚC KHI stop
        if has_running:
            for emu_id, worker in list(self.auto_workers.items()):
                try:
                    deltas = list(getattr(worker, 'money_deltas', []))
                    total = sum(deltas) if deltas else 0
                    cycles = len(deltas)
                    self.money_summary[emu_id] = {
                        'total': int(total),
                        'cycles': int(cycles),
                        'deltas': deltas,
                    }
                    logging.info(
                        f"[Money] 📸 Snapshot {emu_id}: "
                        f"{cycles} chu kỳ, tổng {total:+d} vàng")
                except Exception as e:
                    logging.warning(f"[Money] Lỗi snapshot {emu_id}: {e}")

        # ⭐ Stop tất cả auto workers
        for emu_id in list(self.auto_workers.keys()):
            self._stop_auto_worker(emu_id)

        # ⭐ Stop tất cả charinfo threads
        for emu_id in list(self.char_info_threads.keys()):
            self._stop_char_info_thread(emu_id)

        # ⭐ Ẩn overlay TỪNG emu
        for emu_id in list(self.overlays.keys()):
            self._hide_overlay(emu_id)

        # Dọn các worker cũ (BotWorkerThread)
        for device_id in list(self.workers.keys()):
            self.stop_bot(device_id)

        if self.mouse_monitor_thread is not None:
            try:
                self.mouse_monitor_thread.stop()
                self.mouse_monitor_thread.wait(2000)
            except Exception:
                pass
            self.mouse_monitor_thread = None

        self._update_running_count_label()

        # ⭐ v23.52: Hiện popup gộp
        if has_running:
            QTimer.singleShot(500, self._show_all_money_summary)
        else:
            self._stopping_all = False
            QMessageBox.information(
                self, "⏹ Đã dừng",
                "Không có tài khoản nào đang chạy Auto.")

    def _on_force_update(self, msg, url):
        """Khi có bản update mới, đá user ra và bắt tải lại."""
        # 1. Dừng tất cả auto
        self.stop_all_bots()
        
        # 2. Hiện Popup
        import webbrowser
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("🚨 BẮT BUỘC CẬP NHẬT")
        box.setText("TOOL ĐÃ CÓ BẢN CẬP NHẬT MỚI")
        box.setInformativeText(msg)
        
        btn_download = box.addButton("Mở link tải bản mới", QMessageBox.ActionRole)
        box.addButton("Thoát Tool", QMessageBox.RejectRole)
        box.exec_()
        
        if box.clickedButton() == btn_download:
            webbrowser.open(url)
            
        # 3. Tắt tool
        import os
        os._exit(0)

    def trigger_sell_now(self):
        QMessageBox.information(
            self, "Tính năng tạm khóa",
            "RESET VỀ BÁN ĐỒ NGAY chưa hỗ trợ cho AutoRunner mới.\n"
            "Vui lòng bấm ⏹ để dừng rồi bấm ▶ để chạy lại.")

    def get_current_config(self, use_train_ui=False, cycle_min=None, emu_id=None):
        """
        ⭐ v23.28: Thêm param emu_id — build @GOTO từ account_spots[emu_id].
        - use_train_ui=False (Tại bãi): dùng @GOTO cũ
        - use_train_ui=True (Đi đến): lấy từ account_spots[emu_id] (fallback combo)
        - cycle_min: nếu None → DEFAULT_CYCLE_MINUTES
        - emu_id: id acc cần lấy config
        """
        adb_path = (self.txt_adb_path.text().strip()
                    if hasattr(self, 'txt_adb_path') else "")
        if not adb_path or adb_path == "adb":
            adb_path = self.adb.adb_path

        # ⭐ Cycle: nếu không truyền vào, dùng default
        if cycle_min is None or int(cycle_min) < MIN_CYCLE_MINUTES:
            cycle_min = DEFAULT_CYCLE_MINUTES
        cycle_min = int(cycle_min)

        # ⭐ v23.38: P2 LUÔN dùng hard-code @GOTO_2_218_199 (cả 2 mode)
        goto_cmd = '@GOTO_2_218_199'

        # ⭐ v23.38: Biến riêng cho Phase 7 (chỉ mode "Đi đến")
        # - Mode "Đi đến": build từ UI (combo Map+Bãi hoặc account_spots)
        # - Mode "Tại bãi": = None (không có P7)
        phase7_goto_cmd = None

        train_map = DEFAULT_TRAIN_MAP
        train_spot = ""

        if use_train_ui:
            # ⭐ Mode "Đi đến": build @GOTO RIÊNG cho Phase 7 từ UI
            short_id = emu_id
            if emu_id:
                if emu_id.startswith("emulator-"):
                    short_id = emu_id.replace("emulator-", "", 1)
                elif ":" in emu_id:
                    short_id = emu_id.rsplit(":", 1)[-1]

            saved = None
            if short_id:
                saved = self.account_spots.get(short_id)
            if not saved and emu_id:
                saved = self.account_spots.get(emu_id)

            if saved:
                map_name, spot_name = saved
                cmd_from_saved = self._build_goto_from_map_spot(
                    map_name, spot_name)
                if cmd_from_saved:
                    phase7_goto_cmd = cmd_from_saved
                    train_map = map_name
                    train_spot = spot_name

            # Fallback: build từ combo hiện tại
            if not phase7_goto_cmd:
                cmd_from_combo = self._build_goto_from_train_ui()
                if cmd_from_combo:
                    phase7_goto_cmd = cmd_from_combo
                    train_map = (self.cb_train_map.currentText()
                                 if hasattr(self, 'cb_train_map')
                                 else DEFAULT_TRAIN_MAP)
                    train_spot = (self.cb_train_spot.currentText()
                                  if hasattr(self, 'cb_train_spot') else "")
                else:
                    # Fallback cuối: dùng luôn @GOTO_2_218_199
                    phase7_goto_cmd = '@GOTO_2_218_199'

        return {
            'adb_path': adb_path,
            'map_id': 'daily',
            'goto_command': goto_cmd,                  # ⭐ P2 dùng (hard-code)
            'phase7_goto_command': phase7_goto_cmd,    # ⭐ P7 dùng (từ UI)
            'goto_sell_command': '@GOTO_2_160_160',
            'cycle_minutes': cycle_min,
            'train_map_name': train_map,
            'train_spot_name': train_spot,
            'sell_slot_delay': 5.0,
            'sell_slot_count': 12,
            'return_interval_min': cycle_min,
            'auto_heal_hp': False,
            'hp_threshold': 35,
            'auto_create_guild': True,
            'auto_reject_trade': True,
            'auto_reject_invite': True,
            'disable_tap_move': True,
            'disable_double_tap': True,
            'auto_tool': True,
        }

    def test_adb_conn(self):
        import shutil
        adb_path = self.txt_adb_path.text().strip()
        if not os.path.exists(adb_path):
            which_path = shutil.which(adb_path)
            if which_path:
                adb_path = which_path
                self.txt_adb_path.setText(which_path)
            else:
                auto_path = self.adb.find_ldplayer_adb()
                if os.path.exists(auto_path):
                    adb_path = auto_path
                    self.txt_adb_path.setText(auto_path)
                else:
                    QMessageBox.warning(self, "Lỗi Đường Dẫn ADB",
                        "Đường dẫn adb.exe không tồn tại!"); return
        self.adb.adb_path = adb_path
        self.adb.connect_ldplayer()
        device_ids = self.adb.get_devices()
        if device_ids:
            device_list_str = "\n".join([f"• {d}" for d in device_ids])
            QMessageBox.information(self, "ADB Kết Nối Thành Công",
                f"✅ Đã nhận diện {len(device_ids)} thiết bị:\n{device_list_str}")
        else:
            QMessageBox.warning(self, "Chưa Có Tín Hiệu LDPlayer",
                "Chưa tìm thấy giả lập LDPlayer đang chạy!")

    # ==================================================================
    # ⭐ v24.14: LICENSE CHECKER — kiểm tra license mỗi 30 phút
    # ==================================================================
    def start_license_checker(self, password=""):
        """Khởi động thread kiểm tra license."""
        if self._license_thread is not None:
            logging.info("[License] Thread đã chạy rồi")
            return

        try:
            from license_checker import LicenseCheckerThread
        except ImportError as e:
            logging.warning(f"[License] Không import được module: {e}")
            return

        # Bridge signal
        self._license_bridge = _LicenseSignalBridge()
        self._license_bridge.invalid.connect(self._on_license_invalid)
        self._license_bridge.check_done.connect(self._on_license_check_done)

        # Tạo thread
        self._license_thread = LicenseCheckerThread(
            username=self.username,
            password=password or self.password,
            on_invalid_callback=self._license_bridge.invalid.emit,
            on_check_callback=lambda ok, info: self._license_bridge.check_done.emit(ok, info),
        )
        self._license_thread.start()
        logging.info(
            f"[License] 👁️ Khởi động check license cho '{self.username}' "
            f"(mỗi 30 phút)")

    def _on_license_check_done(self, valid, info):
        """Callback khi check license xong."""
        if valid:
            days_left = info.get('days_left', 0)
            if days_left and days_left <= 3:
                # Cảnh báo sắp hết hạn
                self.append_log(
                    time.strftime("%H:%M:%S"), "WARNING",
                    f"⚠️ License sắp hết hạn — còn {days_left} ngày")
                QMessageBox.warning(
                    self, "⚠️ License sắp hết hạn",
                    f"Tài khoản của bạn chỉ còn {days_left} ngày.\n\n"
                    f"Vui lòng gia hạn để tiếp tục sử dụng tool.")
        # Không log gì thêm khi valid bình thường

    def _on_license_invalid(self, message):
        """
        Xử lý khi license hết hạn — dừng tất cả auto + thông báo.
        Được gọi từ main thread qua signal.
        """
        logging.warning(f"[License] ❌ License hết hạn: {message}")

        # ── 1. Dừng tất cả auto worker ──
        try:
            for emu_id in list(self.auto_workers.keys()):
                try:
                    self._stop_auto_worker(emu_id)
                except Exception:
                    pass
        except Exception:
            pass

        # ── 2. Hiện dialog thông báo ──
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("🔒 License hết hạn")
        msg.setText("TÀI KHOẢN ĐÃ HẾT HẠN")
        msg.setInformativeText(
            f"{message}\n\n"
            f"• Tool đã dừng tất cả Auto.\n"
            f"• Vui lòng liên hệ admin để gia hạn.\n"
            f"• Sau khi gia hạn, đăng nhập lại để tiếp tục."
        )
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec_()

        # ── 3. Tự động đăng xuất ──
        try:
            self._logout_in_progress = True
            import sys as _sys_lic
            import subprocess as _sub_lic
            import os as _os_lic

            _sub_lic.Popen(
                [_sys_lic.executable, "main.py"],
                cwd=_os_lic.getcwd(),
                creationflags=0x00000008,
            )
        except Exception:
            pass

        QApplication.quit()

    def stop_license_checker(self):
        """Dừng license checker (gọi khi logout hoặc đóng tool)."""
        if self._license_thread is not None:
            try:
                self._license_thread.stop()
            except Exception:
                pass
            self._license_thread = None
            logging.info("[License] ⏹ Đã dừng license checker")

    # ==================================================================
    # ⭐ v24.14: LICENSE CHECKER — check license mỗi 30 phút
    # ==================================================================
    def start_license_checker(self, password=""):
        """Khởi động thread check license (chỉ cho user thường)."""
        if self.is_admin:
            logging.info("[License] 👑 Admin — không cần check license")
            return
        if self._license_thread is not None:
            logging.info("[License] Thread đã chạy")
            return

        try:
            from license_checker import LicenseCheckerThread
        except ImportError as e:
            logging.warning(f"[License] Không import được: {e}")
            return

        # Bridge để thread emit signal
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
        logging.info(
            f"[License] 👁️ Đã khởi động cho user '{self.username}'")

    def _on_license_check_done(self, valid, info):
        """Callback sau mỗi lần check."""
        if valid:
            # Không log gì — chỉ im lặng khi OK
            pass
        # Không cần xử lý thêm — invalid sẽ gọi _on_license_invalid

    def _on_license_invalid(self, message):
        """License hết hạn → dừng auto + thông báo + logout."""
        logging.warning(f"[License] ❌ {message}")

        # 1. Dừng tất cả auto worker
        try:
            for emu_id in list(self.auto_workers.keys()):
                try:
                    self._stop_auto_worker(emu_id)
                except Exception:
                    pass
        except Exception:
            pass

        # 2. Dialog thông báo
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("🔒 License không hợp lệ")
        msg.setText("TÀI KHOẢN ĐÃ HẾT HẠN / BỊ KHOÁ")
        msg.setInformativeText(
            f"{message}\n\n"
            f"• Tool đã dừng tất cả Auto.\n"
            f"• Vui lòng liên hệ admin: 0349108527 (SĐT/Zalo).\n"
            f"• Sau khi gia hạn, đăng nhập lại để tiếp tục."
        )
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec_()

        # 3. Tự động đăng xuất (mở lại tool mới → về login)
        try:
            self._logout_in_progress = True
            import sys as _sys_lic
            import subprocess as _sub_lic
            import os as _os_lic

            _sub_lic.Popen(
                [_sys_lic.executable, "main.py"],
                cwd=_os_lic.getcwd(),
                creationflags=0x00000008,
            )
        except Exception as e:
            logging.warning(f"[License] Không restart được: {e}")

        QApplication.quit()

    def stop_license_checker(self):
        """Dừng license checker."""
        if self._license_thread is not None:
            try:
                self._license_thread.stop()
            except Exception:
                pass
            self._license_thread = None
            logging.info("[License] ⏹ Đã dừng license checker")

    # ==================================================================
    # ⭐ v24.13: ĐĂNG XUẤT — dừng hết auto + restart tool để về login
    # ==================================================================
    def _on_logout_clicked(self):
        """Đăng xuất — dừng hết auto, GỠ HOOK, đóng tool, mở lại login dialog."""
        # ── 1. Xác nhận ──
        reply = QMessageBox.question(
            self, "🚪 Đăng xuất",
            "Bạn có chắc muốn đăng xuất?\n\n"
            "⚠️ Tất cả Auto đang chạy sẽ bị DỪNG.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No)
        if reply != QMessageBox.Yes:
            return

        logging.info(f"[Logout] User '{self.username}' yêu cầu đăng xuất")

        # ⭐ Đánh dấu logout SỚM để closeEvent biết
        self._logout_in_progress = True

        # ⭐ v24.16: ẨN tool NGAY để user thấy phản hồi tức thì
        self.hide()
        QApplication.processEvents()

        # ══════════════════════════════════════════════════════════
        # BƯỚC 1: GỠ MOUSE HOOK + FOREGROUND HOOK (QUAN TRỌNG NHẤT)
        # - Gỡ trước khi làm gì khác → không khựng chuột
        # ══════════════════════════════════════════════════════════
        try:
            if self._mouse_hook_thread is not None:
                self._mouse_hook_thread.stop()
                # ⭐ Chờ ngắn — nếu không thoát thì force terminate
                if not self._mouse_hook_thread.wait(300):
                    logging.warning(
                        "[Logout] MouseHook không thoát kịp — force terminate")
                    self._mouse_hook_thread.terminate()
                    self._mouse_hook_thread.wait(200)
                self._mouse_hook_thread = None
                logging.info("[Logout] ✅ Đã gỡ mouse hook")
        except Exception as e:
            logging.warning(f"[Logout] Lỗi stop mouse hook: {e}")

        try:
            if self._fg_hook_thread is not None:
                self._fg_hook_thread.stop()
                if not self._fg_hook_thread.wait(300):
                    logging.warning(
                        "[Logout] FGHook không thoát kịp — force terminate")
                    self._fg_hook_thread.terminate()
                    self._fg_hook_thread.wait(200)
                self._fg_hook_thread = None
                logging.info("[Logout] ✅ Đã gỡ foreground hook")
        except Exception as e:
            logging.warning(f"[Logout] Lỗi stop fg hook: {e}")

        # ══════════════════════════════════════════════════════════
        # BƯỚC 2: Dừng license checker
        # ══════════════════════════════════════════════════════════
        try:
            self.stop_license_checker()
        except Exception:
            pass

        # ══════════════════════════════════════════════════════════
        # BƯỚC 3: Dừng tất cả auto worker + ĐỢI kết thúc
        # ══════════════════════════════════════════════════════════
        for emu_id in list(self.auto_workers.keys()):
            try:
                self._stop_auto_worker(emu_id)
            except Exception:
                pass

        # ⭐ Đợi tất cả worker thoát hẳn (max 2s mỗi worker)
        try:
            for emu_id, worker in list(self.auto_workers.items()):
                try:
                    if worker.isRunning():
                        worker.wait(2000)
                except Exception:
                    pass
        except Exception:
            pass

        # ⭐ Gỡ hết overlay trước khi đóng
        for emu_id in list(self.overlays.keys()):
            try:
                self._hide_overlay(emu_id)
            except Exception:
                pass

        # ⭐ Đợi 1 khoảng ngắn cho mọi thứ settle
        try:
            import time as _t_logout
            _t_logout.sleep(0.5)
        except Exception:
            pass

        # ══════════════════════════════════════════════════════════
        # BƯỚC 4: Khởi động process mới (nhưng ĐỢI 1.5s trước khi chạy)
        # - Đợi process cũ thoát hẳn → tránh 2 hook cùng chạy
        # ══════════════════════════════════════════════════════════
        try:
            import sys as _sys_logout
            import subprocess as _subprocess
            import os as _os_logout

            python_exe = _sys_logout.executable
            cwd = _os_logout.getcwd()

            logging.info(
                f"[Logout] Sẽ restart sau khi process cũ thoát: "
                f"{python_exe} main.py")

            # Đợi 1s cho process cũ nhả file/DLL
            import time as _t_logout
            _t_logout.sleep(1.0) 

            # Kiểm tra xem đang chạy .exe (frozen) hay chạy .py
            if getattr(_sys_logout, 'frozen', False):
                # Đang chạy file .exe -> Dùng os.startfile để mở lại chính file .exe đó
                _os_logout.startfile(_sys_logout.executable)
            else:
                # Đang chạy file .py -> Dùng subprocess mở main.py
                _subprocess.Popen([_sys_logout.executable, "main.py"], cwd=_os_logout.getcwd())
        except Exception as e:
            logging.warning(f"[Logout] Không restart được: {e}")
            QMessageBox.information(
                self, "Đăng xuất",
                "Đã đăng xuất.\n"
                "Vui lòng mở lại tool để đăng nhập bằng tài khoản khác.")

        # ══════════════════════════════════════════════════════════
        # BƯỚC 5: Thoát process hiện tại NGAY
        # ══════════════════════════════════════════════════════════
        logging.info("[Logout] Thoát process cũ...")

        # ⭐ v24.16: Dùng os._exit() để thoát NGAY — không chờ cleanup
        # (mọi thứ cần thiết đã được gỡ ở các bước trên)
        try:
            import os as _os_exit
            _os_exit._exit(0)
        except Exception:
            # Fallback nếu os._exit lỗi
            QApplication.quit()

    # ==================================================================
    # ⭐ v24.23: SESSION CHECKER
    # ==================================================================
    def start_session_checker(self, username, token):
        if self._session_thread is not None:
            logging.info("[Session] Thread đã chạy")
            return
        if not username or not token:
            logging.warning("[Session] Thiếu username/token")
            return

        self._session_thread = SessionCheckerThread(
            username, token, self)
        self._session_thread.session_kicked.connect(self._on_session_kicked)
        self._session_thread.start()
        logging.info(f"[Session] 👁️ Đã khởi động cho '{username}'")

    def stop_session_checker(self):
        if self._session_thread is not None:
            try:
                self._session_thread.stop()
                self._session_thread.wait(2000)
            except Exception:
                pass
            self._session_thread = None
            logging.info("[Session] ⏹ Đã dừng")

    def _on_session_kicked(self, reason, _msg):
        """Bị kick → dừng auto + popup [OK về login / Cancel tắt tool]."""
        logging.warning(f"[Session] ❌ BỊ KICK — reason={reason}")

        # Dừng tất cả auto
        for emu_id in list(self.auto_workers.keys()):
            try:
                self._stop_auto_worker(emu_id)
            except Exception:
                pass

        # Dừng license + session checker
        try:
            self.stop_license_checker()
        except Exception:
            pass
        try:
            self.stop_session_checker()
        except Exception:
            pass

        # Popup
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("⚠️ Tài khoản đăng nhập ở nơi khác")
        msg.setText("TÀI KHOẢN VỪA ĐĂNG NHẬP Ở THIẾT BỊ KHÁC")
        msg.setInformativeText(
            f"Tài khoản <b>{self.username}</b> vừa được đăng nhập "
            f"ở một thiết bị khác.\n\n"
            f"• Auto đã được DỪNG.\n\n"
            f"Bấm <b>OK</b> để về màn hình đăng nhập.<br>"
            f"Bấm <b>Cancel</b> để thoát tool."
        )
        msg.setTextFormat(Qt.RichText)
        msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        msg.setDefaultButton(QMessageBox.Ok)
        result = msg.exec_()

        if result == QMessageBox.Ok:
            self._restart_to_login()
        else:
            self._force_quit_tool()

    def _restart_to_login(self):
        """Restart tool về màn hình login."""
        logging.info("[Session] 🔄 Restart về login...")

        # Gỡ hook
        try:
            if self._mouse_hook_thread is not None:
                self._mouse_hook_thread.stop()
                if not self._mouse_hook_thread.wait(300):
                    self._mouse_hook_thread.terminate()
                self._mouse_hook_thread = None
        except Exception:
            pass
        try:
            if self._fg_hook_thread is not None:
                self._fg_hook_thread.stop()
                if not self._fg_hook_thread.wait(300):
                    self._fg_hook_thread.terminate()
                self._fg_hook_thread = None
        except Exception:
            pass

        # Gỡ overlay
        for emu_id in list(self.overlays.keys()):
            try:
                self._hide_overlay(emu_id)
            except Exception:
                pass

        # ⭐ v24.26: Restart process — đợi process cũ chết HẲN trước
        try:
            import sys as _sys
            import subprocess as _sub
            import os as _os
            import time as _t

            _t.sleep(0.5)
            python_exe = _sys.executable
            cwd = _os.getcwd()
            current_pid = _os.getpid()   # ⭐ PID hiện tại

            # ⭐ Command: đợi process cũ chết → kill leftover python → mở tool mới
            cmd = (
                f'echo off && '
                f'timeout /t 2 /nobreak >nul && '
                f'taskkill /F /IM python.exe /FI "PID ne {current_pid}" >nul 2>&1 & '
                f'taskkill /F /IM pythonw.exe >nul 2>&1 & '
                f'timeout /t 2 /nobreak >nul && '
                f'start "" "{python_exe}" "{cwd}\\main.py"'
            )
            _sub.Popen(cmd, shell=True, cwd=cwd,
                       creationflags=0x00000008)
        except Exception as e:
            logging.warning(f"[Session] Restart lỗi: {e}")

        # ⭐ Thoát process hiện tại
        try:
            import os as _os_exit
            _os_exit._exit(0)
        except Exception:
            QApplication.quit()

    def _force_quit_tool(self):
        """Tắt tool ngay."""
        logging.info("[Session] 🚪 User chọn Thoát")

        try:
            if self._mouse_hook_thread is not None:
                self._mouse_hook_thread.stop()
                if not self._mouse_hook_thread.wait(300):
                    self._mouse_hook_thread.terminate()
                self._mouse_hook_thread = None
        except Exception:
            pass
        try:
            if self._fg_hook_thread is not None:
                self._fg_hook_thread.stop()
                if not self._fg_hook_thread.wait(300):
                    self._fg_hook_thread.terminate()
                self._fg_hook_thread = None
        except Exception:
            pass

        try:
            import os as _os_exit
            _os_exit._exit(0)
        except Exception:
            QApplication.quit()

    # ==================================================================
    # ⭐ v23.32: Cleanup khi tắt tool
    # ==================================================================
    def closeEvent(self, event):
        """Dừng hook + auto worker khi đóng tool — ẩn nhanh, không khựng chuột."""
        # ⭐ BƯỚC 0: Dừng license checker
        try:
            self.stop_license_checker()
        except Exception:
            pass

        # ⭐ v24.23: Dừng session checker
        try:
            self.stop_session_checker()
        except Exception:
            pass

        # ⭐ BƯỚC 1: ẨN tool NGAY để user thấy phản hồi tức thì
        self.hide()
        QApplication.processEvents()

        # ⭐ BƯỚC 2: Stop mouse hook — timeout ngắn để không khựng chuột
        try:
            if self._mouse_hook_thread is not None:
                self._mouse_hook_thread.stop()
                # ⭐ Chờ tối đa 300ms — nếu chưa thoát → force terminate
                if not self._mouse_hook_thread.wait(300):
                    logging.warning(
                        "[MouseHook] ⚠️ Không thoát kịp — force terminate")
                    self._mouse_hook_thread.terminate()
                    self._mouse_hook_thread.wait(200)
                self._mouse_hook_thread = None
                logging.info("[MouseHook] Đã dừng hook")
        except Exception as e:
            logging.warning(f"[MouseHook] Lỗi stop hook: {e}")

        # ⭐ BƯỚC 3: Stop foreground hook — timeout ngắn
        try:
            if self._fg_hook_thread is not None:
                self._fg_hook_thread.stop()
                if not self._fg_hook_thread.wait(300):
                    logging.warning(
                        "[FGHook] ⚠️ Không thoát kịp — force terminate")
                    self._fg_hook_thread.terminate()
                    self._fg_hook_thread.wait(200)
                self._fg_hook_thread = None
                logging.info("[FGHook] Đã dừng hook")
        except Exception as e:
            logging.warning(f"[FGHook] Lỗi stop hook: {e}")

        # ⭐ BƯỚC 4: Stop auto workers (không block UI)
        try:
            for emu_id in list(self.auto_workers.keys()):
                self._stop_auto_worker(emu_id)
        except Exception:
            pass

        super().closeEvent(event)

    def apply_dark_theme(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #1a1b1e; color: #e0e0e0; }
            QWidget { background-color: #1a1b1e; color: #e0e0e0; font-family: 'Segoe UI', Arial; }
            QGroupBox { border: 1px solid #333945; border-radius: 6px; margin-top: 10px; font-weight: bold; color: #4CAF50; padding: 10px; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; }
            QTableWidget { background-color: #141517; gridline-color: #2c2e33; border: 1px solid #2c2e33; border-radius: 4px; }
            QHeaderView::section { background-color: #25262b; color: #a6a7ab; padding: 6px; border: 1px solid #2c2e33; font-weight: bold; }
            QTabWidget::pane { border: 1px solid #2c2e33; background: #1a1b1e; }
            QTabBar::tab { background: #25262b; color: #909296; padding: 8px 16px; border-top-left-radius: 4px; border-top-right-radius: 4px; margin-right: 2px; }
            QTabBar::tab:selected { background: #333945; color: #4CAF50; font-weight: bold; }
            QPushButton { background-color: #25262b; border: 1px solid #373a40; color: #e0e0e0; border-radius: 4px; padding: 6px 14px; font-weight: bold; }
            QPushButton:hover { background-color: #2c2e33; border-color: #4CAF50; }
            QPushButton:disabled { background-color: #2a2a2a; color: #666666; border-color: #3a3a3a; }
            QPushButton#btnStart { background-color: #2b8a3e; border: none; color: white; }
            QPushButton#btnStart:hover { background-color: #2f9e44; }
            QPushButton#btnStop { background-color: #EF4444; border: none; color: white; }
            QPushButton#btnStop:hover { background-color: #F87171; }
            QLineEdit, QSpinBox, QComboBox { background-color: #141517; border: 1px solid #373a40; color: #fff; padding: 5px; border-radius: 4px; }
            QCheckBox { color: #c1c2c5; spacing: 8px; }
            QCheckBox::indicator { width: 16px; height: 16px; }
        """)