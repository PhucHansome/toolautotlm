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
    QTableWidget, QTableWidgetItem, QHeaderView, QTabWidget, QSplitter,
    QPushButton, QLabel, QLineEdit, QSpinBox, QDoubleSpinBox, QCheckBox, QComboBox,
    QPlainTextEdit, QGroupBox, QProgressBar, QMessageBox, QFrame,
    QFileDialog, QAbstractItemView, QSizePolicy, QRadioButton, QButtonGroup
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread, QPropertyAnimation, QPoint, QEasingCurve, QEvent
from PyQt5.QtGui import QFont, QColor, QIcon, QPainter, QPen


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
    # ⭐ v25.9: Signal riêng cho user log (đơn giản, thân thiện)
    user_log_signal = pyqtSignal(str, str, str, bool)  # (timestamp, emu_id, msg, is_step)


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
    # ⭐ v27.x: Watchdog timeout cho P4 — 10 phút (600s)
    # Nếu quá 10 phút chưa có _emit_money_early → coi như KẸT BÁN
    P4_WATCHDOG_TIMEOUT = 600.0
    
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
    # ⭐ v27.x: P4 Turn Lock signals
    p4_turn_acquired = pyqtSignal(str)
    p4_turn_released = pyqtSignal(str)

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
        self.was_hijacked = False    # ⭐ FIX: Ghi nhớ đã từng bị P6 gọi để chạy P4
        self._skip_next_p2 = False   # ⭐ FIX: Skip P2 ở loop kế tiếp sau Resume
        # ⭐ v25.9: Đếm bước + chu kỳ cho user log
        self._step_count = 0
        self._cycle_num = 0
        # ⭐ v27.x: P4 Watchdog — phát hiện kẹt bán đồ > 10 phút
        self._p4_watchdog_timer = None
        self._p4_success_event = None
        self._p4_started_at = 0.0
        

    def _log(self, msg, level="INFO"):
        self.emitter.log_signal.emit(
            time.strftime("%H:%M:%S"), level, f"[AUTO {self.emu_id}] {msg}")

    # ⭐ v25.9: User log helpers
    def _user_step(self, step_name, detail=""):
        """Emit 1 bước cho user (đánh số tự động trong cycle)."""
        try:
            self._step_count += 1
            step_str = f"🔄 Bước {self._step_count}: {step_name}"
            if detail:
                step_str += f" → {detail}"
            self.emitter.user_log_signal.emit(
                time.strftime("%H:%M:%S"),
                self.emu_id,
                step_str,
                True
            )
        except Exception:
            pass

    def _user_info(self, msg):
        """Emit info cho user (không đánh số)."""
        try:
            self.emitter.user_log_signal.emit(
                time.strftime("%H:%M:%S"),
                self.emu_id,
                msg,
                False
            )
        except Exception:
            pass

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
                
            # ⭐ FIX: Block (đóng băng) khi đang Tạm Dừng
            if self.is_paused:
                pause_start = time.time()
                self._log("⏸️ [Sleep] Đang tạm dừng, chờ Resume...", "INFO")
                while self.is_paused:
                    if self._should_stop():
                        return False
                    time.sleep(0.5)
                # Bù lại thời gian đã tạm dừng
                end_time += (time.time() - pause_start)
                
            time.sleep(0.1)
        return True

    def _pump_pause(self):
        """⭐ Hàm hỗ trợ truyền vào TeamManager để check Pause"""
        return self.is_paused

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
        Xử lý hijack:
        - P6 (Trọng Thương) → acquire P4 lock → chạy P6 14 bước → chạy P4 → release
        - Nguồn khác (resume) → xử lý như cũ
        """
        # ⭐ FIX: XỬ LÝ RESUME ĐẶT LÊN ĐẦU TIÊN
        if self.resume_pending:
            self.resume_pending = False
            self.was_hijacked = False
            clear_hijack(self.emu_id)
            # ⭐ FIX: Reset _saved_elapsed vì Resume = cycle mới (train_spot mới → cày đủ N phút)
            self._saved_elapsed = 0
            
            # ⭐ v28.x: STAGGER — giãn cách khi nhiều acc cùng resume
            # Tránh 12 acc cùng chạy P1→P2 → nghẽn ADB + tranh Clipboard lock
            n_acc = self.config.get('_running_acc_count', 1)
            if n_acc > 3:
                import random as _rand
                # Random 0 → n_acc*2 giây (VD 12 acc → 0-24s)
                stagger = _rand.uniform(0, min(n_acc * 2, 24))
                self._log(
                    f"⏱️ STAGGER {stagger:.1f}s trước khi Resume "
                    f"(tránh tranh ADB/Clipboard với {n_acc} acc)",
                    "INFO")
                # Chờ stagger có check stop
                if not self._sleep(stagger):
                    return False
            
            self._log(
                "▶️ RESUME — Chạy P1 → P2 (đọc vị trí mới), countdown reset từ 0",
                "ACTION")
            self._run_phase_1()
            self._run_phase_2()   # ← P2 chu kỳ 1 chạy 1 lần duy nhất ở đây
            # ⭐ FIX: Flag để main loop SKIP P2 ở loop kế tiếp (tránh P2 chạy 2 lần)
            self._skip_next_p2 = True
            return "SKIP"

        from team_manager import (
            is_p6_detected, clear_p6_detected,
            acquire_p4_turn, release_p4_turn, TeamManager)
        _is_from_p6 = is_p6_detected(self.emu_id)

        # ══════════════════════════════════════════════════════════
        # NHÁNH A: Hijack KHÔNG phải P6 (resume / pause / nguồn khác)
        # ══════════════════════════════════════════════════════════
        if not _is_from_p6:
            self._log("⚡ BỊ HIJACK (không phải P6) — chờ clear...", "WARNING")
            start = time.time()
            while is_hijacked(self.emu_id) and not self._should_stop():
                if time.time() - start > timeout:
                    self._log("⚠️ Timeout chờ hijack — force clear", "WARNING")
                    clear_hijack(self.emu_id)
                    break
                time.sleep(0.3)
            self.was_hijacked = False
            if self._should_stop():
                return False
            if self.is_paused:
                self._log("⏸️ Bị ngắt do TẠM DỪNG — Chờ Resume...", "WARNING")
                return "SKIP"
            return "SKIP"

        # ══════════════════════════════════════════════════════════
        # NHÁNH B: Hijack từ P6 → acquire lock → P6 → P4 tuần tự
        # ══════════════════════════════════════════════════════════
        self._log("⚡ BỊ HIJACK (P6 Trọng Thương) — xin lượt xử lý...", "WARNING")

        if not acquire_p4_turn(self.emu_id, self._should_stop):
            clear_p6_detected(self.emu_id)
            clear_hijack(self.emu_id)
            return False
        self.p4_turn_acquired.emit(self.emu_id)
        self._user_info("🎫 Đã đến lượt hồi sinh + bán đồ")

        try:
            clear_p6_detected(self.emu_id)
            clear_hijack(self.emu_id)
            self.was_hijacked = False

            # ⭐ FIX: Tắt Scanner để không detect lại P6 trong lúc P6/P4 đang chạy
            # - Scanner có 2s window trước khi P6 click bước 1 đóng popup
            # - Nếu detect lại → set_hijack → sau P6 _sleep(2.0) return False → acc STOP
            self._stop_scanner()
            self._log("⏹ Tắt Scanner — tránh detect lại P6 trong lúc xử lý", "INFO")

            if self._should_stop():
                return False
            if self.is_paused:
                return "SKIP"

            # ⭐ Chạy P6 14 bước (main thread, tuần tự, không tranh ADB)
            self._log("🚀 Chạy P6 hồi sinh (đang giữ lock)...")
            tm = TeamManager(adb_ctrl=self.adb)
            frame = self._capture()
            if frame is None:
                self._log("⚠️ Không chụp được màn hình — bỏ qua P6", "WARNING")
                return True

            try:
                tm.handle_phase_6_once(
                    client_mode='LDPLAYER',
                    emu_id=self.emu_id,
                    frame_bgr=frame,
                    is_paused_callback=lambda: self.is_paused,
                    stop_after_revive=True,
                    skip_hijack_mgmt=True)
            except Exception as e:
                self._log(f"❌ Lỗi P6: {e}", "ERROR")

            if self._should_stop():
                return False
            if self.is_paused:
                return "SKIP"

            # ⭐ Chạy P4 sell + heal + return (LUÔN heal)
            self._log("✅ P6 xong — chạy P4 sell + heal")
            if not self._sleep(2.0):
                return False
            return self._run_phase_4(healing_snapshot=True)
        finally:
            release_p4_turn(self.emu_id)
            self.p4_turn_released.emit(self.emu_id)
            self._user_info("🏁 Đã bán xong — nhường lượt cho acc khác")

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
            # ⭐ v26.x: >= 8 acc → interval = 8s (chống nghẽn khi chạy 12 acc)
            n_acc = self.config.get('_running_acc_count', 1)
            if n_acc <= 5:
                interval = 4.0
            elif n_acc <= 7:
                interval = 5.0
            elif n_acc < 8:
                interval = 6.0
            else:
                interval = 8.0   # 8-12 acc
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
        self._user_step("Tạo Quân Đoàn")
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
            self._user_step("Lưu tọa độ bãi train + gửi @GOTO về Đại Lý")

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
            tm.click_chat_click_airplane(client_mode='LDPLAYER', emu_id=self.emu_id)
            self._sleep(1.0)  # Chờ game phản hồi nút Máy bay

            # [5] Click input box → chờ text auto-fill vào ô chat
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            self._sleep(2.0)  # Chờ 2s để text fill xong + ổn định

            # [6] Copy text (CHỈ 1 LẦN — fail thì chu kỳ sau bấm Máy bay lại)
            self._log("📋 [P2-C1] Đọc Clipboard train_spot...", "INFO")
            read_value = tm.select_all_and_copy(self.emu_id)

            import re as _re_p2
            if read_value:
                read_value = read_value.strip()
                # ⭐ CHỈ CHẤP NHẬN đúng cú pháp: @GOTO_<id>_<x>_<y>
                # VD hợp lệ: @GOTO_42_40_17, @goto_68_62_183
                if _re_p2.match(r'^@[Gg][Oo][Tt][Oo]_\d+_\d+_\d+$', read_value):
                    set_train_spot(self.emu_id, read_value)
                    self._log(f"✅ [P2-C1] Đã lưu train_spot='{read_value}'", "ACTION")
                else:
                    self._log(
                        f"⚠️ [P2-C1] Sai cú pháp @GOTO_<id>_<x>_<y> ('{read_value[:80]}') "
                        f"— Không lưu, chu kỳ sau bấm Máy bay lại", "WARNING")
            else:
                # ⭐ Không lưu được train_spot → Chu kỳ sau has_train_spot=False
                # → Tool tự động chạy lại 12 bước (bấm Máy bay) để copy lại.
                self._log("⚠️ [P2-C1] Copy thất bại — bỏ qua lưu, chu kỳ sau sẽ bấm Máy bay lại", "WARNING")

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
            self._user_step("Đi đến bãi train + gửi @GOTO về Đại Lý")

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
        self._user_step("Di chuyển về Đại Lý")
        tm = TeamManager(adb_ctrl=self.adb)
        frame = self._capture()
        if frame is None:
            self._log("❌ Không chụp được màn hình — bỏ qua Phase 3", "ERROR")
            return True
        try:
            result = tm.execute_phase_3(
                client_mode='LDPLAYER', emu_id=self.emu_id, frame_bgr=frame,
                countdown_seconds=2.0, event_pump=self._pump_pause,
                run_phase_4_after=False, phase_4_use_ocr=True,
                phase_4_gate_interval=5.0, phase_4_gate_max_wait=300)
        except Exception as e:
            self._log(f"❌ PHASE 3 lỗi: {e}", "ERROR")
            return True

        status = result.get('status', 'UNKNOWN')
        if status == 'STOPPED':
            self._log("⏹ PHASE 3 bị dừng giữa chừng")
            return False
            
        # ⭐ FIX: Nhận tín hiệu HIJACKED từ team_manager để nhảy sang xử lý P6
        if status == 'HIJACKED':
            self._log("⚡ PHASE 3 bị HIJACK (Trọng Thương) — thoát ngay để chạy P6", "WARNING")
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

    def _run_phase_4(self, healing_snapshot=False):
        from team_manager import TeamManager
        import threading as _thr_wd
        self.phase_changed.emit("PHASE_4")
        self._emit_cycle(0, 0)
        self._log("🚀 PHASE 4 — 5 clicks + Bán (loop vô hạn) + 11 bước + post-arrival")
        self._user_step("Bán đồ tại Đại Lý")

        tm = TeamManager(adb_ctrl=self.adb)

        # ⭐ v24.1: P5 đã gộp vào Phase56Scanner → không cần callback riêng
        # Phase56 được bật sẵn từ _start_scanner() ở vòng lặp chính

        # ═══════════════════════════════════════════════════════════
        # ⭐ v27.x: P4 WATCHDOG — phát hiện kẹt bán đồ > 10 phút
        # Cơ chế: threading.Event + threading.Timer(600s)
        # - _emit_money_early fire → set event + cancel timer
        # - Timer fire mà chưa set event → KẸT → stop acc
        # ═══════════════════════════════════════════════════════════
        self._p4_success_event = _thr_wd.Event()
        self._p4_started_at = time.time()

        if self._p4_watchdog_timer is not None:
            try:
                self._p4_watchdog_timer.cancel()
            except Exception:
                pass
            self._p4_watchdog_timer = None

        def _p4_watchdog_fire():
            """Callback chạy trên thread riêng khi timeout 10 phút."""
            try:
                # 1. Đã bán xong (money callback fire) → KHÔNG kẹt
                if (self._p4_success_event is not None
                        and self._p4_success_event.is_set()):
                    return

                # 2. Thread đã bị stop (user/global) → không xử lý
                if not self.is_running:
                    return

                # 3. Đang Pause → skip, tạo lại timer 5 phút sau
                if self.is_paused:
                    self._log(
                        "⚠️ P4 watchdog fire nhưng đang Pause — "
                        "check lại sau 5 phút", "WARNING")
                    try:
                        self._p4_watchdog_timer = _thr_wd.Timer(
                            300.0, _p4_watchdog_fire)
                        self._p4_watchdog_timer.daemon = True
                        self._p4_watchdog_timer.start()
                    except Exception:
                        pass
                    return

                # 4. THỰC SỰ KẸT → stop acc + finish với reason đặc biệt
                elapsed = time.time() - self._p4_started_at
                self._log(
                    f"🚨 P4 KẸT {elapsed:.0f}s "
                    f"(>{self.P4_WATCHDOG_TIMEOUT:.0f}s) — "
                    f"chưa có cập nhật vàng → TỰ ĐỘNG DỪNG ACC",
                    "ERROR")
                self.stop()
                self._finish("p4_stuck")
            except Exception as e:
                try:
                    self._log(f"Lỗi watchdog P4: {e}", "ERROR")
                except Exception:
                    pass

        try:
            self._p4_watchdog_timer = _thr_wd.Timer(
                self.P4_WATCHDOG_TIMEOUT, _p4_watchdog_fire)
            self._p4_watchdog_timer.daemon = True
            self._p4_watchdog_timer.start()
            self._log(
                f"🐕 P4 watchdog bật — timeout "
                f"{self.P4_WATCHDOG_TIMEOUT/60:.0f} phút", "INFO")
        except Exception as e:
            self._log(f"⚠️ Không bật được P4 watchdog: {e}", "WARNING")
            self._p4_watchdog_timer = None

        # ⭐ Callback emit delta vàng SỚM (ngay sau khi bán, không chờ hết P4)
        def _emit_money_early(delta_vang):
            try:
                # ⭐ v27.x: SET EVENT + cancel watchdog → báo "đã bán xong"
                if self._p4_success_event is not None:
                    self._p4_success_event.set()
                if self._p4_watchdog_timer is not None:
                    try:
                        self._p4_watchdog_timer.cancel()
                    except Exception:
                        pass

                self.money_earned_signal.emit(self.emu_id, int(delta_vang))
                self._log(
                    f"💰 [Money] Cập nhật cột vàng sớm: {delta_vang:+d} vàng",
                    "ACTION")
                # ⭐ v25.9: User log kèm số vàng
                self._user_info(
                    f"💰 Bán đồ hoàn tất: +{delta_vang:,} vàng")
            except Exception as e:
                self._log(f"⚠️ Lỗi emit money sớm: {e}", "WARNING")

        # ⭐ v27.x: Release P4 lock NGAY SAU B10 — acc kế tiếp vào P3 song song
        # CHỈ release lock, KHÔNG emit signal (signal sẽ emit ở finally ngoài
        # run()/_run_goto_mode() như cũ — tránh log "🏁 Đã bán xong" 2 lần)
        _p4_release_done = [False]  # List để closure có thể mutate

        def _do_release_p4():
            if _p4_release_done[0]:
                return  # Đã release rồi — skip
            _p4_release_done[0] = True
            try:
                from team_manager import release_p4_turn as _rel_early
                _rel_early(self.emu_id)
                self._log(
                    f"🔓 P4 lock released sớm sau B10 — "
                    f"acc kế tiếp vào P3 bán song song", "INFO")
            except Exception as e:
                self._log(f"⚠️ Lỗi release P4 sớm: {e}", "WARNING")

        # ⭐ Bật P5 khi di chuyển, tắt P6
        def _start_p56_for_arrival():
            self._log("👁️ Bật P5 — di chuyển đến bãi train (tắt P6)")
            self._start_scanner(p5=True, p6=False)
            # ⭐ v25.9: User step cuối cycle
            self._user_step("Về bãi train", detail="chuẩn bị chu kỳ mới")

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
                event_pump=self._pump_pause,
                on_chat_target_found=_start_p56_for_arrival,
                on_arrival_done=_stop_p56_after_arrival,
                on_map_changed=None,
                on_money_read=_emit_money_early,
                last_known_gold=self.last_known_gold,   # ⭐ v24.27
                arrival_poll_interval=poll,   # ⭐ v24.5
                on_p4_release=_do_release_p4,   # ⭐ v27.x: release lock sớm sau B10
                auto_healing=healing_snapshot,   # ⭐ FIX: Truyền cờ Trị liệu từ config xuống P4
            )
        except Exception as e:
            self._log(f"❌ PHASE 4 lỗi: {e}", "ERROR")
        finally:
            # ⭐ v27.x: Cancel watchdog (dù crash/stop/xong)
            if self._p4_watchdog_timer is not None:
                try:
                    self._p4_watchdog_timer.cancel()
                except Exception:
                    pass
                self._p4_watchdog_timer = None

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
        # ⭐ v25.9: Chỉ emit step khi KHÔNG phải resume từ pause
        if start_elapsed == 0:
            self._user_step(f"Bắt đầu cày {cycle_min} phút")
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
                self.was_hijacked = True
                self.train_state_signal.emit(self.emu_id, False)
                return False

            # ⭐ FIX: Nếu đã từng bị hijack (dù P6 đã xong) → phải chạy P4 trước
            if self.was_hijacked:
                self.was_hijacked = False  # Reset cờ
                self._log("⚡ Đã phát hiện P6 trước đó (đã xong) → Chạy P4 để về bãi train!", "WARNING")
                h = self._handle_hijack()
                if h is False:
                    return False
                if h == "DISCONNECTED":
                    return "DISCONNECTED"
                return "SKIP"
            
            # ⭐ PAUSE — ĐƯA LÊN ĐẦU VÒNG LẶP ĐỂ ƯU TIÊN CAO NHẤT
            if self.is_paused:
                self._saved_elapsed = int(time.time() - start)
                time.sleep(0.5)
                start += 0.5
                continue
                
            # ⭐ FORCE SELL — ĐƯA LÊN ĐẦU ĐỂ ƯU TIÊN CAO NHẤT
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
                
            # ⭐ XỬ LÝ DISCONNECT (Ưu tiên cao hơn Check Team)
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
                
                # ⭐ FIX: Reset bộ đếm để 20s sau mới check đội lại
                last_team_check = time.time()
                is_first_team_check = True 
                continue

            # ⭐ CHECK TEAM (CHỈ KHI user đã tick checkbox Mời Tổ Đội)
            auto_invite = self.config.get('auto_invite_team', False)
            if auto_invite:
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
                                        
                                        # ⭐ FIX KHỰNG TIME: Tạo hàm cập nhật thời gian liên tục
                                        # (Sẽ được truyền vào làm event_pump cho 14 bước)
                                        def _pump_time():
                                            elapsed_now = time.time() - start
                                            remaining_now = int(total_seconds - elapsed_now)
                                            if remaining_now < 0:
                                                remaining_now = 0
                                            self.countdown_signal.emit(self.emu_id, remaining_now)
                                            self._emit_cycle(elapsed_now, total_seconds)
                                        
                                        # Truyền _pump_time vào event_pump để nó cập nhật liên tục
                                        tm.execute_invite_team_14_steps(
                                            'LDPLAYER', self.emu_id, event_pump=_pump_time)
                                        
                                        # ⭐ ĐÃ XÓA KHỐI CHỜ 60s TẠI ĐÂY
                                        # Tool sẽ chạy xong 14 bước là quay lại đếm ngược ngay.
                                        # 60s sau Poll sẽ tự động check lại đội.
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
                
            # ⭐ RESUME — trả về để vòng lặp chính chạy P1 → P2 rồi quay lại
            if self.resume_pending:
                self.resume_pending = False
                return "RESUME"
                
            elapsed = time.time() - start
            remaining = int(total_seconds - elapsed)
            self.countdown_signal.emit(self.emu_id, remaining)
            self._emit_cycle(elapsed, total_seconds)
            time.sleep(1.0)
            
        # ⭐ FIX: Clear _saved_elapsed để chu kỳ sau bắt đầu từ 0
        # (tránh stale value từ pause trước nếu resume không-resync)
        self._saved_elapsed = 0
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
            if res == "SKIP":   return "SKIP"  # ⭐ FIX: Phải trả về SKIP để vòng lặp chính continue
            return True

        try:
            is_first_cycle = True
            loop_count = 0
            
            while not self._should_stop():
                loop_count += 1
                self._log(f"🔁 ===== VÒNG LẶP #{loop_count} =====")
                # ⭐ v25.9: Reset bước + emit cycle info
                self._cycle_num = loop_count
                self._step_count = 0
                self._user_info(f"🔁 ═══ Bắt đầu chu kỳ #{loop_count} ═══")

                # ⭐ FIX: Bật lại P56 (P6) đầu mỗi vòng lặp để bắt Disconnect lúc Train
                self._log("👁️ Bật P6 — chuẩn bị train")
                self._start_scanner(p5=False, p6=True)

                if is_first_cycle:
                    # ⭐ v27.x: CHU KỲ 1 — P1 -> P2 -> Bật Auto
                    self._log("🚀 Chạy P1 lần đầu...")
                    r = _run_phase_safe(self._run_phase_1, "P1")
                    if r is False: self._finish("stopped"); return
                    
                    # P2
                    r = _run_phase_safe(self._run_phase_2, "P2")
                    if r is False: self._finish("stopped"); return
                    
                    # Bật auto đánh SAU P2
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

                    # Chờ 1s
                    res = self._sleep_or_hijack(1.0)
                    if res is False: self._finish("stopped"); return
                    if res == "SKIP":
                        if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                        continue
                    
                    is_first_cycle = False
                else:
                    # ⭐ v27.x: CHU KỲ 2+ — Bật Auto -> P1 (nếu reset) -> P2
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

                    # Chờ 1s
                    res = self._sleep_or_hijack(1.0)
                    if res is False: self._finish("stopped"); return
                    if res == "SKIP":
                        if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                        continue

                    # Chạy P1 nếu được yêu cầu RESET từ nút SELL
                    if self.force_restart:
                        self.force_restart = False
                        self._log("🔄 Nút SELL kích hoạt — Chạy lại từ P1 để đồng bộ trạng thái!", "ACTION")
                        r = _run_phase_safe(self._run_phase_1, "P1")
                        if r is False: self._finish("stopped"); return

                    # ⭐ FIX: Skip P2 nếu vừa chạy ở _handle_hijack Resume
                    # (tránh P2 chạy 2 lần: chu kỳ 1 + chu kỳ 2+ liên tiếp)
                    if getattr(self, '_skip_next_p2', False):
                        self._skip_next_p2 = False
                        self._log(
                            "⏭️ Skip P2 — vừa chạy ở Resume (_handle_hijack). "
                            "Train_spot đã lưu: " + str(get_train_spot(self.emu_id)))
                    else:
                        # P2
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

                # ⭐ v27.x: LẤY LƯỢT P4 — chỉ 1 acc bán tại 1 thời điểm
                from team_manager import acquire_p4_turn, release_p4_turn
                if not acquire_p4_turn(self.emu_id, self._should_stop):
                    self._finish("stopped"); return
                self.p4_turn_acquired.emit(self.emu_id)
                self._user_info("🎫 Đã đến lượt bán đồ")
                
                try:
                    # ⭐ CHỤP LẠI TRẠNG THÁI TRỊ LIỆU NGAY TRƯỚC KHI P3 BẮT ĐẦU
                    _current_healing = self.config.get('auto_healing', False)
                    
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

                    # [9] P4 full (Truyền biến snapshot vào)
                    r = _run_phase_safe(lambda: self._run_phase_4(healing_snapshot=_current_healing), "P4")
                    if r is False: self._finish("stopped"); return
                    if r == "DISCONNECTED": self._finish("disconnect"); return

                    # [10] Chờ 2s → quay lại
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "SKIP":
                        if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                        continue
                finally:
                    release_p4_turn(self.emu_id)
                    self.p4_turn_released.emit(self.emu_id)
                    self._user_info("🏁 Đã bán xong — nhường lượt cho acc khác")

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
            if res == "SKIP":   return "SKIP"  # ⭐ FIX: Phải trả về SKIP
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
                    # ⭐ v27.x: LẤY LƯỢT P4
                    from team_manager import acquire_p4_turn, release_p4_turn
                    if not acquire_p4_turn(self.emu_id, self._should_stop):
                        self._finish("stopped"); return
                    self.p4_turn_acquired.emit(self.emu_id)
                    self._user_info("🎫 Đã đến lượt bán đồ")
                    
                    _current_healing = self.config.get('auto_healing', False) # ⭐ Snapshot
                    
                    try:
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
                        
                        if res != "SKIP":
                            r = _run_phase_safe(lambda: self._run_phase_4(healing_snapshot=_current_healing), "P4")
                            if r is False: self._finish("stopped"); return
                            
                            res = self._sleep_or_hijack(2.0)
                            if res is False: self._finish("stopped"); return
                    finally:
                        release_p4_turn(self.emu_id)
                        self.p4_turn_released.emit(self.emu_id)
                        self._user_info("🏁 Đã bán xong — nhường lượt cho acc khác")

            # ══════════════════════════════════════════════════════════
            # GIAI ĐOẠN 3 — LOOP VÔ HẠN
            # [P6 ON] → Auto → Chờ 1s → P2 → Countdown → P3 → [P6 OFF] → P4 → 2s
            # ══════════════════════════════════════════════════════════
            self._log("═══ GIAI ĐOẠN 3 — LOOP VÔ HẠN ═══")
            loop_count = 1
            while not self._should_stop():
                loop_count += 1
                self._log(f"🔁 ===== VÒNG LẶP #{loop_count} =====")
                self._cycle_num = loop_count
                self._step_count = 0
                self._user_info(f"🔁 ═══ Bắt đầu chu kỳ #{loop_count} ═══")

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

                    # ⭐ v27.x: LẤY LƯỢT P4
                    from team_manager import acquire_p4_turn, release_p4_turn
                    if not acquire_p4_turn(self.emu_id, self._should_stop):
                        self._finish("stopped"); return
                    self.p4_turn_acquired.emit(self.emu_id)
                    self._user_info("🎫 Đã đến lượt bán đồ")
                    
                    _current_healing = self.config.get('auto_healing', False) # ⭐ Snapshot
                    
                    try:
                        # [6] P3 — Về đại lý
                        r = _run_phase_safe(self._run_phase_3, "P3")
                        if r is False: self._finish("stopped"); return
                        if r == "SKIP":
                            res = self._sleep_or_hijack(2.0)
                            if res is False: self._finish("stopped"); return
                            continue

                        # [8] Chờ 2s
                        if self._should_stop(): self._finish("stopped"); return
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                            continue

                        # [9] P4 full
                        r = _run_phase_safe(lambda: self._run_phase_4(healing_snapshot=_current_healing), "P4")
                        if r is False: self._finish("stopped"); return

                        # [10] Chờ 2s → quay lại
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP":
                            if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                            continue
                    finally:
                        release_p4_turn(self.emu_id)
                        self.p4_turn_released.emit(self.emu_id)
                        self._user_info("🏁 Đã bán xong — nhường lượt cho acc khác")
                finally:
                    pass  # ⭐ v24.2: P56 vẫn chạy sang P4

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

    def toggle_pause(self, trigger_resync=True):
        self.is_paused = not self.is_paused
        if self.is_paused:
            self._log("⏸️ Đã TẠM DỪNG Auto. Tắt Scanner để nhường quyền thao tác.", "WARNING")
            if getattr(self, '_phase56_thread', None):
                self._phase56_thread.is_paused = True
            self._stop_scanner()
        else:
            self._log("▶️ TIẾP TỤC Auto. Bật lại P6 để tiếp tục quét...", "ACTION")
            self.was_hijacked = False
            self._start_scanner(p5=False, p6=True)
            
            # ⭐ FIX: Chỉ trigger P1+P2 resync khi config thực sự đổi
            if trigger_resync:
                self._log("▶️ RESUME — Config đổi, sẽ chạy P1 → P2 để đồng bộ...", "ACTION")
                self.resume_pending = True
                set_hijack(self.emu_id)
            else:
                self._log("▶️ RESUME — Config không đổi, countdown tiếp tục từ điểm dừng", "ACTION")
                # KHÔNG set hijack, KHÔNG resume_pending
                # → Countdown tự nhiên tiếp tục (start += 0.5 mỗi tick pause)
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
        self.is_paused = False  # ⭐ Cờ Tạm Dừng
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
            # ⭐ FIX: Dừng quét nếu đang Tạm Dừng
            if self.is_paused:
                time.sleep(0.5)
                continue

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
                # ⭐ NEW: Chỉ set flag + hijack. KHÔNG chạy 14 bước P6 tại đây.
                # Main thread sẽ acquire P4 lock → chạy P6 tuần tự → chạy P4.
                # → Chỉ 1 acc xử lý P6+P4 tại 1 thời điểm → không lag ADB.
                from team_manager import (
                    is_p6_detected, set_p6_detected, set_hijack)
                
                if not is_p6_detected(self.emu_id):
                    p6_count += 1
                    self._log(
                        f"✅ #{attempt} TRỌNG THƯƠNG → set flag, "
                        f"chờ main thread xử lý | tổng={p6_count}", "ACTION")
                    set_p6_detected(self.emu_id)
                    set_hijack(self.emu_id)
                else:
                    self._log(
                        f"⏳ #{attempt} TRỌNG THƯƠNG vẫn hiện — "
                        f"chờ main thread xử lý", "INFO")
                
                # Nghỉ 2s trước khi scan lại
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

        # ⭐ Đọc lần đầu (chỉ đọc Tên)
        try:
            new_name = tm.read_char_name(emu_id=self.emu_id)
            if new_name:
                self._name_cached = new_name
            self._read_done = True
            logging.info(
                f"[CharInfo {self.emu_id}] ✅ Đã đọc xong tên: "
                f"'{self._name_cached}'")
        except Exception as e:
            logging.warning(f"[CharInfo {self.emu_id}] Lỗi đọc: {e}")

        # ⭐ Sau đó chỉ emit cache mỗi 1s — KHÔNG đọc lại
        while self.is_running:
            try:
                self.info_signal.emit(
                    self.emu_id,
                    self._name_cached or "—",
                    0)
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
            # ⭐ FIX: KHÔNG bỏ qua cửa sổ minimized (IsIconic) để có thể tìm thấy và kéo vào Dashboard
            # if win32gui.IsIconic(hwnd):
            #     return True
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
    sync_click_signal = pyqtSignal(int, int, int, int) # (rel_x, rel_y, client_w, client_h)

    def __init__(self, auto_hwnds_set, main_window=None, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None
        self._auto_hwnds = auto_hwnds_set
        self.mw = main_window # Truyền MainWindow vào để check sync state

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
                GA_ROOT = 2
                root_hwnd = win32gui.GetAncestor(topmost_hwnd, GA_ROOT) or topmost_hwnd
                target_hwnd = int(root_hwnd)
                
                # ⭐ CHECK SYNC MODE
                if self.mw and getattr(self.mw, 'sync_enabled', False):
                    # Lấy HWND hiện tại của Tab Chính
                    current_main_hwnd = self.mw.ld_hwnd_cache.get(self.mw.main_emu_id)
                    if current_main_hwnd is None:
                        current_main_hwnd = self.mw._get_ldplayer_hwnd(self.mw.main_emu_id)
                    
                    # Nếu target_hwnd khớp với Tab Chính hiện tại (ép kiểu int để so sánh)
                    if int(target_hwnd) == int(current_main_hwnd or 0):
                        try:
                            left, top, right, bot = win32gui.GetClientRect(target_hwnd)
                            pt = win32gui.ScreenToClient(target_hwnd, (cx, cy))
                            rel_x, rel_y = pt[0], pt[1]
                            w, h = right - left, bot - top
                            if w > 0 and h > 0:
                                self.sync_click_signal.emit(rel_x, rel_y, w, h)
                        except Exception:
                            pass
                        return self._call_next(nCode, wParam, lParam)

                if target_hwnd in hwnds:
                    is_inside_ld = True
                        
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
            " border: 2px solid rgba(76, 175, 80, 220); }") # ⭐ Giảm từ 3px xuống 2px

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
        
        # ⭐ FIX: Tự động ẩn thanh chữ lướt và thu nhỏ Label khi là Tab Phụ
        if hasattr(self, 'lbl_marquee'):
            if self.width() < 600:
                self.lbl_marquee.hide()
                self.lbl_status.setStyleSheet(
                    "QLabel { "
                    "   background-color: rgba(34, 197, 94, 230); "
                    "   color: white; "
                    "   font-weight: bold; "
                    "   font-size: 11px; "
                    "   padding: 2px 6px; "
                    "   border-radius: 4px; "
                    "}")
            else:
                self.lbl_marquee.show()
                self.lbl_status.setStyleSheet(
                    "QLabel { "
                    "   background-color: rgba(34, 197, 94, 230); "
                    "   color: white; "
                    "   font-weight: bold; "
                    "   font-size: 14px; "
                    "   padding: 4px 12px; "
                    "   border-radius: 4px; "
                    "}")
                # Căn chỉnh thanh chữ lướt đúng khung đỏ (tránh icon và nút X)
                x_start = 310  # Điểm bắt đầu: Cách mép trái 310px
                x_end = self.width() - 450 # Điểm kết thúc: Cách mép phải 450px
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
# ⭐ v26.0: SWAP OVERLAY — Lớp phủ trong suốt cho Tab Phụ
# - Phủ lên cửa sổ LDPlayer của Tab Phụ
# - Bắt sự kiện double-click → emit swap_requested(emu_id)
# - Chặn click đơn để tránh user vô tình click vào game
# ====================================================================
class SwapOverlay(QWidget):
    swap_requested = pyqtSignal(str)   # emu_id

    def __init__(self, emu_id, parent=None):
        super().__init__(parent)
        self.emu_id = emu_id
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint |
            Qt.FramelessWindowHint |
            Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)

        # Label hướng dẫn (mờ)
        self._hint = QLabel(
            f"Tab Phụ - Acc {emu_id}\n\n🖱️ Click Radio [Tab {emu_id}] để đưa lên Tab Chính",
            self)
        self._hint.setAlignment(Qt.AlignCenter)
        self._hint.setStyleSheet(
            "QLabel { color: rgba(255,255,255,180); "
            "background-color: rgba(0,0,0,90); "
            "font-size: 16px; font-weight: bold; "
            "border: 2px solid rgba(34,197,94,150); "
            "border-radius: 6px; padding: 10px; }")
        self._hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._hint.setGeometry(0, 0, self.width(), self.height())

    def mouseDoubleClickEvent(self, event):
        # ⭐ FIX: Vô hiệu hóa double-click để tránh việc user click nhầm
        # làm Tool tự động swap tab liên tục. Việc đổi tab sẽ do nút Radio đảm nhận.
        pass


# ====================================================================
# ⭐ v26.0: WINDOW ARRANGER THREAD — Ép vị trí LDPlayer vào khung Dashboard
# - Chạy mỗi 200ms
# - Lấy toạ độ khung Game từ MainWindow
# - Ép từng cửa sổ LDPlayer vào đúng vị trí Main/Sub
# - Loại bỏ title bar (Borderless) để khít khung
# ====================================================================
class WindowArrangerThread(QThread):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._running = True
        self._original_styles = {}   # {hwnd: original_style}
        self._original_exstyles = {}

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self._running:
                return False
            time.sleep(0.05)
        return True

    @staticmethod
    def _make_borderless(hwnd, state_dict_styles, state_dict_ex):
        """Loại bỏ title bar + border + resize frame."""
        try:
            import win32gui
            import win32con
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            exstyle = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)

            if hwnd not in state_dict_styles:
                state_dict_styles[hwnd] = style
                state_dict_ex[hwnd] = exstyle

            # Bỏ CAPTION, THICKFRAME — KHÔNG DÙNG WS_POPUP (để có thể minimize)
            new_style = style & ~(win32con.WS_CAPTION
                                   | win32con.WS_THICKFRAME
                                   | win32con.WS_SYSMENU
                                   | win32con.WS_MAXIMIZEBOX)
            # ⭐ FIX: CHỈ apply khi style thực sự thay đổi → tránh chớp mỗi 200ms
            if new_style != style:
                win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, new_style)
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                                      win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED)
        except Exception:
            pass

    @staticmethod
    def _restore_border(hwnd, state_dict_styles, state_dict_ex):
        """Phục hồi title bar gốc."""
        try:
            import win32gui
            import win32con
            if hwnd in state_dict_styles:
                win32gui.SetWindowLong(
                    hwnd, win32con.GWL_STYLE, state_dict_styles[hwnd])
                win32gui.SetWindowLong(
                    hwnd, win32con.GWL_EXSTYLE, state_dict_ex[hwnd])
                state_dict_styles.pop(hwnd, None)
                state_dict_ex.pop(hwnd, None)
        except Exception:
            pass

    def run(self):
        try:
            import win32gui
            import win32con
        except ImportError:
            logging.warning("[Arranger] Không import được win32 — dừng")
            return

        logging.info("[Arranger] 👁️ Window Arranger started")

        while self._running:
            try:
                mw = self.main_window
                # Chỉ chạy khi tool đang visible, KHÔNG minimize + có ít nhất 1 acc
                # ⭐ FIX: Nếu đang ẩn LD do click app khác (_is_ld_hidden_by_focus=True) 
                # thì TUYỆT ĐỐI KHÔNG gọi SetWindowPos (tránh SWP_SHOWWINDOW bật lại)
                if (not mw.isVisible() or mw.isMinimized()
                        or not mw.dashboard_mode
                        or not mw.main_emu_id
                        or getattr(mw, '_is_ld_hidden_by_focus', False)):
                    self._interruptible_sleep(0.2)
                    continue
                
                # ⭐ FIX: Không làm gì cả nếu Tool đang Minimize
                if mw.isMinimized():
                    self._interruptible_sleep(0.2)
                    continue
                
                # ⭐ FIX: Nếu chuyển sang App khác, gỡ TOPMOST
                import win32gui
                import win32con
                fg_hwnd = win32gui.GetForegroundWindow()
                if not win32gui.IsWindow(fg_hwnd):
                    self._interruptible_sleep(0.2)
                    continue
                    
                root_hwnd = win32gui.GetAncestor(fg_hwnd, win32con.GA_ROOT)
                if not root_hwnd or not win32gui.IsWindow(root_hwnd):
                    root_hwnd = fg_hwnd
                    
                fg_title = (win32gui.GetWindowText(fg_hwnd) or "").lower()
                root_title = (win32gui.GetWindowText(root_hwnd) or "").lower()
                
                is_fg_ours = ('ldplayer' in fg_title or 'leidian' in fg_title or 
                              'ldplayer' in root_title or 'leidian' in root_title or 
                              int(root_hwnd) == int(mw.winId()) or int(fg_hwnd) == int(mw.winId()))
                
                # ⭐ FIX: Không can thiệp TOPMOST trong Thread liên tục để tránh chớp nháy.
                # Việc bật/tắt TOPMOST do _on_foreground_changed quản lý.

                rects = mw._calculate_dashboard_rects()
                if rects is None:
                    self._interruptible_sleep(0.2)
                    continue

                main_emu = mw.main_emu_id
                # ⭐ FIX: Nếu chưa có main_emu (lúc mới quét) thì bỏ qua không ép vị trí
                if not main_emu:
                    self._interruptible_sleep(0.2)
                    continue
                    
                # Tập hợp các acc cần xếp
                arranged_hwnds = set()

                # ── 1. Ép Main ──
                if main_emu:
                    hwnd_main = mw._get_ldplayer_hwnd(main_emu)
                    if hwnd_main:
                        # ⭐ Phục hồi nếu đang bị thu nhỏ
                        if win32gui.IsIconic(hwnd_main):
                            win32gui.ShowWindow(hwnd_main, win32con.SW_RESTORE)
                            # Xóa cache ép _make_borderless chạy lại (chống khoảng đen)
                            self._original_styles.pop(hwnd_main, None)
                            self._original_exstyles.pop(hwnd_main, None)
                            
                        x, y, w, h = rects['main']
                        self._make_borderless(
                            hwnd_main, self._original_styles,
                            self._original_exstyles)
                        
                        try:
                            # ⭐ FIX: Dùng SWP_NOZORDER để không thay đổi thứ tự hiển thị
                            # (Tránh việc kéo LDPlayer đè lên Overlay gây chớp nháy)
                            win32gui.SetWindowPos(
                                hwnd_main, 0, x, y, w, h,
                                win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
                            )
                        except Exception as e:
                            logging.warning(
                                f"[Arranger] ⚠️ SetWindowPos FAIL (main) "
                                f"hwnd={hwnd_main}: {e} — có thể do Tool chạy "
                                f"quyền Admin nhưng LDPlayer chạy quyền User")
                        arranged_hwnds.add(hwnd_main)

                # ── 2. Ép các Sub ──
                sub_emu_list = mw.get_sub_emu_ids()[:3]
                sub_keys = ['sub1', 'sub2', 'sub3']
                for idx, emu_id in enumerate(sub_emu_list):
                    if idx >= len(sub_keys):
                        break
                    hwnd_sub = mw._get_ldplayer_hwnd(emu_id)
                    
                    # ⭐ FIX: Nếu cửa sổ Sub bị trùng HWND với cửa sổ Main (do lỗi nhận diện)
                    # thì bỏ qua, tuyệt đối không kéo cửa sổ Main xuống vị trí Sub
                    if not hwnd_sub or hwnd_sub == hwnd_main:
                        continue
                        
                    if win32gui.IsIconic(hwnd_sub):
                        win32gui.ShowWindow(hwnd_sub, win32con.SW_RESTORE)
                        
                    x, y, w, h = rects[sub_keys[idx]]
                    self._make_borderless(
                        hwnd_sub, self._original_styles,
                        self._original_exstyles)
                        
                    try:
                        # ⭐ FIX: Thêm SWP_FRAMECHANGED để ép cửa sổ tính toán lại vùng hiển thị khít hoàn toàn
                        win32gui.SetWindowPos(
                            hwnd_sub, 0, x, y, w, h,
                            win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED
                        )
                    except Exception as e:
                        logging.warning(
                            f"[Arranger] ⚠️ SetWindowPos FAIL (sub) "
                            f"hwnd={hwnd_sub}: {e} — có thể do Tool chạy "
                            f"quyền Admin nhưng LDPlayer chạy quyền User")
                    arranged_hwnds.add(hwnd_sub)

                # ── 3. Ẩn các LDPlayer không có slot (không thuộc main/sub) ──
                # CHỈ ẩn khi không có slot — tránh user bị bất ngờ
                # (Bỏ qua để không xung đột với logic _toggle_ld_visibility)

            except Exception as e:
                logging.debug(f"[Arranger] Lỗi vòng lặp: {e}")

            if not self._interruptible_sleep(0.2):
                break

        # Cleanup — restore border cho tất cả
        try:
            for hwnd in list(self._original_styles.keys()):
                self._restore_border(
                    hwnd, self._original_styles, self._original_exstyles)
        except Exception:
            pass
        logging.info("[Arranger] ⏹ Window Arranger stopped")

    def stop(self):
        self._running = False
        # ⭐ FIX: Gỡ TOPMOST khỏi tất cả LDPlayer khi dừng
        try:
            import win32gui
            import win32con
            for hwnd in list(self._original_styles.keys()):
                win32gui.SetWindowPos(
                    hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
                )
        except Exception:
            pass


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

        self.setMinimumSize(1150, 750)
        self.showMaximized()
        
        # ⭐ Chặn nút Phóng to / Thu nhỏ (Disable Maximize/Minimize Box)
        QTimer.singleShot(100, self._disable_max_min_buttons)
        
        # ⭐ Ép lại tỷ lệ chia màn hình (3 lần để chắc chắn không bị QSplitter tự động điều chỉnh)
        QTimer.singleShot(500, self._apply_splitter_ratio)
        QTimer.singleShot(1500, self._apply_splitter_ratio)
        QTimer.singleShot(3000, self._apply_splitter_ratio)

        self.adb = ADBController()
        self.workers = {}
        self.auto_workers = {}
        self.phase5_workers = {}
        self.phase6_workers = {}
        self.table_play_buttons = {}
        self.table_stop_buttons = {}
        self.table_pause_buttons = {}
        self.table_sell_buttons = {}
        self.table_radios = {}          # ⭐ Lưu Radio Button
        self.radio_group = QButtonGroup(self) # ⭐ THÊM: Nhóm Radio để đảm bảo chỉ 1 nút được chọn
        self.visible_emu_ids = []       # ⭐ Danh sách tối đa 4 tab hiển thị
        self.emitter = LogSignalEmitter()
        self.emitter.log_signal.connect(self.append_log)
        # ⭐ v25.9: Connect user log
        self.emitter.user_log_signal.connect(self.append_user_log)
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
        # ⭐ UI mới: Chỉ còn mode "Tại bãi" — Checkbox Trị liệu thay cho ComboBox mode
        self.table_healing_checkboxes = {}   # {emu_id: QCheckBox}
        self.table_mode_combos = {}          # giữ rỗng để không phá code cũ
        self.account_modes = {}              # luôn = "stay"
        # ⭐ v23.19: Chu kỳ per-acc (spinbox trong bảng)
        self.table_cycle_spins = {}        # {emu_id: QSpinBox}
        self.account_cycles = {}           # {emu_id: int (phút)}
        # ⭐ MỚI: Checkbox Mời Tổ Đội per-acc
        self.table_team_invite_checkboxes = {}   # {emu_id: QCheckBox}
        self.account_team_invite = {}            # {emu_id: bool}
        self.account_healing_states = {}         # ⭐ MỚI: Lưu trạng thái Trị liệu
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
        # ⭐ v27.x: Cờ đánh dấu acc đang bán đồ → disable Pause + Sell
        self.account_is_selling = {}       # {emu_id: bool}
        # ⭐ v27.x: Lưu trạng thái Train (để enable/disable nút Pause + Sell)
        self.account_train_states = {}     # {emu_id: bool}
        # ⭐ MỚI: Lưu lịch sử vàng để vẽ biểu đồ {emu_id: [(giây, vàng), ...]}
        self.account_money_history = {}
        # ⭐ MỚI: Lưu thời gian bắt đầu chạy của từng acc để tính TB 1h
        self.account_start_times = {}      # {emu_id: timestamp}
        # ⭐ v23.52: Flag đánh dấu đang stop-all → gộp popup
        self._stopping_all = False
        # ⭐ v24.72: Đếm thời gian sử dụng tool
        self._session_start_time = None   # None = chưa Play lần nào
        self._usage_timer = None           # QTimer update label

        # ⭐ v26.0: DASHBOARD STATE
        self.dashboard_mode = True          # True = Dashboard 3/4-1/4
        self.main_emu_id = None             # Acc đang ở Tab Chính
        self.sub_emu_ids = []               # Danh sách acc ở Tab Phụ (tối đa 3)
        self.detected_devices = []          # Danh sách acc vừa quét thấy (dùng để xếp trước khi Play)
        self.swap_overlays = {}             # {emu_id: SwapOverlay}
        self._window_arranger_thread = None # WindowArrangerThread
        self.game_panel = None              # Widget vùng Game (3/4 trái)
        self.tool_panel = None              # Widget vùng Tool (1/4 phải)
        self._dashboard_splitter = None     # QSplitter chính
        # ⭐ Auto-scan timer: tự dò LDPlayer mỗi 10s nếu chưa có acc
        self._auto_scan_timer = None
        self._is_topmost = True # ⭐ Mặc định bật TOPMOST
        self._last_minimized_state = False # ⭐ Lưu trạng thái Minimize trước đó
        self._is_handling_event = False # ⭐ Cờ chống đệ quy Minimize
        self._is_ld_hidden_by_focus = False # ⭐ Cờ ẩn LD khi click app khác
        self._is_swapping = False # ⭐ Cờ chống loop khi Swap Tab
        self._is_popup_open = False # ⭐ Cờ chống ẩn LD khi có popup
        
        # ⭐ SYNC INPUT STATE
        self.sync_enabled = False
        self.sync_main_hwnd = None
        self.sync_last_click_time = 0.0
        self.table_sync_checkboxes = {}
        self.table_team_combos = {}
        self.sync_master_checkbox = None

        self.apply_dark_theme()
        self.init_ui()
        self._setup_logging_bridge()
        
        # ⭐ Khởi động thread check version ngầm
        self._ver_thread = VersionCheckThread(APP_VERSION)
        self._ver_thread.force_update_signal.connect(self._on_force_update)
        self._ver_thread.start()
        
        # ⭐ v25.7: Xóa screenshots khi đăng nhập thành công (giảm dung lượng)
        clear_all_screenshots()
        
        # ⭐ v27.x: Check ADB ngay khi khởi động
        if not os.path.exists(self.adb.adb_path):
            QTimer.singleShot(500, lambda: QMessageBox.warning(
                self, "Lỗi kết nối ADB", 
                f"Không tìm thấy file adb.exe tại:\n{self.adb.adb_path}\n\n"
                f"Vui lòng vào tab [⚙️ ADB] để trỏ đường dẫn đúng!"))
        
        # ⭐ FIX: Tăng lên 1500ms để chờ giao diện PyQt render xong kích thước khung Game
        # trước khi tiến hành quét và tự động sắp xếp LDPlayer
        QTimer.singleShot(1500, self.refresh_emulators)
        # ⭐ Auto-scan định kỳ 10s/lần: nếu LDPlayer được mở SAU khi tool
        # đã chạy → tự phát hiện và xếp vào Dashboard mà không cần bấm Quét
        self._auto_scan_timer = QTimer(self)
        self._auto_scan_timer.timeout.connect(self._auto_scan_if_needed)
        self._auto_scan_timer.start(10000)
        
        # ⭐ FIX: Timer "tuần tra" Foreground liên tục (đề phòng Hook miss event)
        self._fg_poll_timer = QTimer(self)
        self._fg_poll_timer.timeout.connect(self._poll_foreground_focus)
        self._fg_poll_timer.start(200)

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
            # ⭐ FIX: Bỏ check IsWindowVisible và IsIconic để tìm được cả cửa sổ Minimize/Hidden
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
                    # ⭐ FIX: Hạ kích thước tối thiểu để không bị bỏ sót cửa sổ Sub
                    if w > 100 and h > 100:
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
        ⭐ FIX: Map emu_id → LDPlayer window DỰA TRÊN TITLE (startswith).
        - Nếu chỉ có ĐÚNG 1 cửa sổ LDPlayer đang mở → trả về luôn (bỏ qua check title).
        - Ngược lại: match theo idx với startswith("ldplayer").
        """
        windows = self._find_all_ldplayer_windows()
        if not windows:
            return None

        # ⭐ Nếu chỉ có đúng 1 cửa sổ LDPlayer đang mở → trả về luôn
        if len(windows) == 1:
            tl, br, w, h, hwnd = windows[0]
            logging.info(f"[WinMap] Chỉ có 1 LDPlayer → auto-match cho {emu_id}")
            return (tl, br, w, h)

        expected_idx = self._get_emu_index_from_id(emu_id)

        try:
            import win32gui, re
            for tl, br, w, h, hwnd in windows:
                title = win32gui.GetWindowText(hwnd).strip().lower()
                if "ldplayer" not in title:
                    continue
                # ⭐ v27.x: Tìm HWND bằng Regex (Hỗ trợ tiêu đề có chữ "Thần Long")
                m = re.search(r'ldplayer[-_ ]?(\d*)', title)
                if not m:
                    continue
                actual_idx = int(m.group(1)) if m.group(1) else 0
                if actual_idx == expected_idx:
                    return (tl, br, w, h)
        except Exception as e:
            logging.warning(f"[WinMap] Lỗi match title: {e}")

        logging.warning(f"[WinMap] ⚠️ Không tìm thấy cửa sổ cho {emu_id} (Title không khớp)")
        return None

    def _show_overlay(self, emu_id):
        # ⭐ FIX: Xóa cờ ẩn do mất focus (nếu có) để Overlay không bị tự động hide
        self._is_ld_hidden_by_focus = False
        
        if emu_id not in self.overlays:
            ov = FullWindowOverlay()
            # ⭐ v25.0: Không connect stop_clicked — không có nút DỪNG trên overlay
            self.overlays[emu_id] = ov
        self.overlay_last_states[emu_id] = True

        ov = self.overlays[emu_id]
        # ⭐ FIX: Đặt vị trí TRƯỚC khi show → overlay xuất hiện đúng chỗ, không nhảy
        self._reposition_overlay(emu_id)
        if not ov.isVisible():
            ov.show()
            ov.raise_()

        if emu_id not in self.overlay_pos_timers:
            t = QTimer(self)
            t.timeout.connect(lambda eid=emu_id: self._reposition_overlay(eid))
            # ⭐ v26.x: Giãn interval khi >= 10 acc — tránh đơ UI do dồn 10+ QTimer
            n_acc = len(self.auto_workers)
            if n_acc < 10:
                interval_ms = 100   # nhẹ nhàng
            elif n_acc < 12:
                interval_ms = 200   # 10-11 acc
            else:
                interval_ms = 300   # 12 acc — giãn tối đa
            t.start(interval_ms)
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
        """
        ⭐ FIX: Bám vào khung Dashboard, luôn hiển thị nếu Tool không bị thu nhỏ.
        """
        ov = self.overlays.get(emu_id)
        if ov is None or emu_id not in self.auto_workers:
            return
        try:
            # BẢO VỆ 1: Tool minimize / ẩn / MẤT FOCUS → ẩn overlay
            # ⭐ FIX: Thêm check _is_ld_hidden_by_focus để Timer ko tự show lại
            if (self.isMinimized() or not self.isVisible() 
                    or getattr(self, '_is_ld_hidden_by_focus', False)):
                if ov.isVisible():
                    ov.hide()
                return

            # BÁM VÀO KHUNG DASHBOARD
            rects = self._calculate_dashboard_rects()
            if rects is None:
                return

            # Xác định vị trí khung của emu này
            if emu_id == self.main_emu_id:
                slot_rect = rects.get('main')
            else:
                sub_keys = ['sub1', 'sub2', 'sub3']
                try:
                    idx = self.sub_emu_ids.index(emu_id)
                except ValueError:
                    if ov.isVisible():
                        ov.hide()
                    return
                if idx >= len(sub_keys):
                    if ov.isVisible():
                        ov.hide()
                    return
                slot_rect = rects.get(sub_keys[idx])

            if slot_rect is None:
                return
            x, y, w, h = slot_rect
            try:
                from PyQt5.QtCore import QRect
                new_geom = QRect(x, y, w, h)
                # ⭐ FIX: Chỉ setGeometry khi vị trí THAY ĐỔI thật (tránh repaint 50ms)
                if ov.geometry() != new_geom:
                    ov.setGeometry(new_geom)
                if not ov.isVisible():
                    ov.show()
                    ov.raise_()
                
                # ⭐ FIX: Ép Overlay lên HWND_TOPMOST bằng Win32 để không bị LDPlayer đè
                import win32gui, win32con
                win32gui.SetWindowPos(int(ov.winId()), win32con.HWND_TOPMOST, 0, 0, 0, 0, 
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW)
            except Exception:
                pass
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

    def _set_ld_topmost(self, topmost=True, force=False):
        """Bật/Tắt TOPMOST cho tất cả LDPlayer (có cờ chống spam)."""
        if not force and getattr(self, '_is_topmost', None) == topmost:
            return  # ⭐ Skip khi trạng thái không đổi (trừ khi force=True)
        self._is_topmost = topmost
        
        try:
            import win32gui
            import win32con
            flag = win32con.HWND_TOPMOST if topmost else win32con.HWND_NOTOPMOST
            active_ids = set(self.auto_workers.keys()) | set(getattr(self, 'detected_devices', []))
            for emu_id in active_ids:
                hwnd_ld = self.ld_hwnd_cache.get(emu_id) or self._get_ldplayer_hwnd(emu_id)
                if hwnd_ld:
                    try:
                        win32gui.SetWindowPos(
                            hwnd_ld, flag, 0, 0, 0, 0,
                            win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
                    except Exception:
                        pass
        except Exception:
            pass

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

    def _force_tool_foreground(self):
        """Ép Tool lên trên cùng (vượt qua Foreground Lock của Windows)"""
        try:
            import win32gui
            import win32process
            import win32api
            
            tool_hwnd = int(self.winId())
            fg_hwnd = win32gui.GetForegroundWindow()
            
            # Thủ thuật AttachThreadInput để vượt rào chặn của Windows
            fg_thread = win32process.GetWindowThreadProcessId(fg_hwnd)[0]
            cur_thread = win32api.GetCurrentThreadId()
            
            if fg_thread != cur_thread:
                win32process.AttachThreadInput(fg_thread, cur_thread, True)
                
            win32gui.SetForegroundWindow(tool_hwnd)
            win32gui.BringWindowToTop(tool_hwnd)
            
            if fg_thread != cur_thread:
                win32process.AttachThreadInput(fg_thread, cur_thread, False)
        except Exception:
            self.activateWindow()
            self.raise_()

    def _poll_foreground_focus(self):
        """Chạy mỗi 200ms: Tự động ẩn LDPlayer nếu phát hiện click sang app khác"""
        if not self.auto_workers:
            return
        if getattr(self, '_is_swapping', False):
            return
        if getattr(self, '_is_popup_open', False):
            return

        try:
            import win32gui
            import win32con
            
            fg_hwnd = win32gui.GetForegroundWindow()
            if not fg_hwnd:
                return
                
            root_hwnd = win32gui.GetAncestor(fg_hwnd, win32con.GA_ROOT) or fg_hwnd
            fg_title = (win32gui.GetWindowText(fg_hwnd) or "").lower()
            root_title = (win32gui.GetWindowText(root_hwnd) or "").lower()
            
            is_ld = ('ldplayer' in fg_title or 'leidian' in fg_title or 
                     'ldplayer' in root_title or 'leidian' in root_title)
            is_tool = (int(root_hwnd) == int(self.winId()) or int(fg_hwnd) == int(self.winId()))
            
            # Nếu không phải Tool và cũng không phải LDPlayer => Đang ở app khác
            if not is_ld and not is_tool:
                if not getattr(self, '_is_ld_hidden_by_focus', False):
                    self._hide_ld_for_focus()
        except Exception:
            pass

    def _hide_ld_for_focus(self):
        """Ẩn LDPlayer khi click sang app khác (giả lập Tool bị minimize)"""
        if getattr(self, '_is_ld_hidden_by_focus', False):
            return # Đã ẩn rồi thì bỏ qua
            
        self._is_ld_hidden_by_focus = True
        try:
            import win32gui
            import win32con
            # ⭐ FIX: Force gỡ Topmost để chắc chắn bị ẩn xuống dưới cùng
            self._set_ld_topmost(False, force=True)
            
            # Ẩn TOÀN BỘ Overlay (viền xanh đang auto)
            for ov in self.overlays.values():
                try: ov.hide()
                except Exception: pass
                
            for ov in self.swap_overlays.values():
                try: ov.hide()
                except Exception: pass

            active_ids = (set(self.auto_workers.keys())
                          | set(getattr(self, 'detected_devices', [])))
            for emu_id in active_ids:
                hwnd = (self.ld_hwnd_cache.get(emu_id)
                        or self._get_ldplayer_hwnd(emu_id))
                if hwnd:
                    try:
                        if win32gui.IsIconic(hwnd):
                            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                        win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
                    except Exception:
                        pass
        except Exception as e:
            logging.warning(f"[FocusHide] Lỗi: {e}")

    def _show_ld_for_focus(self, force=False):
        """Hiện lại LDPlayer khi click vào Tool hoặc LDPlayer"""
        # ⭐ FIX: Nếu force=True (lúc khởi động) thì bỏ qua cờ _is_ld_hidden_by_focus
        if not force and not getattr(self, '_is_ld_hidden_by_focus', False):
            return
        self._is_ld_hidden_by_focus = False
        try:
            import win32gui
            import win32con
            self._set_ld_topmost(True)
            rects = self._calculate_dashboard_rects()
            # ⭐ FIX: Chỉ hiển thị tối đa 4 tab (những tab có trong visible_emu_ids)
            for emu_id in self.visible_emu_ids:
                hwnd = (self.ld_hwnd_cache.get(emu_id)
                        or self._get_ldplayer_hwnd(emu_id))
                if not hwnd:
                    continue
                try:
                    # ⭐ FIX: Phục hồi cửa sổ từ Minimize/Hidden trước khi show
                    if win32gui.IsIconic(hwnd):
                        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
                    if rects is not None:
                        if emu_id == self.main_emu_id:
                            x, y, w, h = rects['main']
                        else:
                            sub_keys = ['sub1', 'sub2', 'sub3']
                            try:
                                idx = self.sub_emu_ids.index(emu_id)
                                x, y, w, h = rects[sub_keys[idx]]
                            except (ValueError, IndexError):
                                continue
                        win32gui.SetWindowPos(
                            hwnd, win32con.HWND_TOPMOST, x, y, w, h,
                            win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE)
                except Exception:
                    pass
                    
            # ⭐ FIX: Hiện lại Overlay auto
            for emu_id in list(self.overlays.keys()):
                self._reposition_overlay(emu_id)
                
            QTimer.singleShot(100, self._position_swap_overlays)
        except Exception as e:
            logging.warning(f"[FocusShow] Lỗi: {e}")

    def _on_foreground_changed(self, hwnd):
        # ⭐ FIX: Chống đệ quy bằng cách so sánh HWND (chính xác hơn debounce 0.5s)
        if hwnd == getattr(self, '_last_fg_hwnd', None):
            return
        self._last_fg_hwnd = hwnd

        # ⭐ Bỏ qua nếu đang trong quá trình Swap Tab (tránh kích hoạt vòng lặp vô hạn)
        if getattr(self, '_is_swapping', False):
            return

        # ⭐ Bỏ qua nếu đang có popup (tránh ẩn LDPlayer khi hiện thông báo)
        if getattr(self, '_is_popup_open', False):
            return

        try:
            import win32gui
            import win32con
            
            # ⭐ FIX CRASH: Kiểm tra HWND còn tồn tại không trước khi GetAncestor
            if not win32gui.IsWindow(hwnd):
                return
                
            fg_title = (win32gui.GetWindowText(hwnd) or "").lower()
            tool_hwnd = int(self.winId())
            
            # ⭐ FIX: Lấy cửa sổ gốc để check chính xác (kể cả khi click vào nút con)
            root_hwnd = win32gui.GetAncestor(hwnd, win32con.GA_ROOT)
            if not root_hwnd:
                root_hwnd = hwnd
            root_title = (win32gui.GetWindowText(root_hwnd) or "").lower()
            
            is_ld = ('ldplayer' in fg_title or 'leidian' in fg_title or 
                     'ldplayer' in root_title or 'leidian' in root_title)
            is_tool = (int(root_hwnd) == tool_hwnd or int(hwnd) == tool_hwnd)

            # ⭐ FIX: Bỏ qua nếu đang trong quá trình Swap Tab
            if getattr(self, '_is_swapping', False):
                return

            # ⭐ FIX: Ẩn/Hiện LDPlayer theo focus
            if is_tool:
                return

            if is_ld:
                # ⭐ FIX: Bỏ qua nếu đang có auto chạy (tránh tự hiển thị đè lên web)
                if self.auto_workers:
                    return
                self._show_ld_for_focus()
                self._set_ld_topmost(True)
                
                active_ids = list(self.auto_workers.keys())
                for d in getattr(self, 'detected_devices', []):
                    if d not in active_ids:
                        active_ids.append(d)
                        
                for emu_id in active_ids:
                    hwnd_ld = self.ld_hwnd_cache.get(emu_id) or self._get_ldplayer_hwnd(emu_id)
                    if hwnd_ld and win32gui.IsIconic(hwnd_ld):
                        try: win32gui.ShowWindow(hwnd_ld, win32con.SW_RESTORE)
                        except Exception: pass
                QTimer.singleShot(150, self._position_swap_overlays)
                return

            # ⭐ App khác được click -> Ẩn LDPlayer
            self._hide_ld_for_focus()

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
            self._mouse_hook_thread.sync_click_signal.connect(self._on_sync_click)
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
                # ⭐ FIX: Đảm bảo LDPlayer luôn nằm trên cùng
                win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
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
                
            # ⭐ FIX KHỰNG: Nếu remaining == -1 -> Hiển thị trạng thái mời đội
            if remaining_seconds == -1:
                self._set_status_for_emu(emulator_id, "🤝 Đang mời đội...", "#F59E0B")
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
            item1 = self.table.item(row, 1) # ⭐ Đổi sang cột 1
            if not item1:
                continue
            cell_text = item1.text()
            if cell_text == emu_id or cell_text == short_id:
                return row
        return -1

    def _set_status_for_emu(self, emu_id, text, color_hex):
        row = self._find_row_by_emu(emu_id)
        if row < 0:
            return
        status_item = self.table.item(row, 7)   # Cột 7 = Trạng thái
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

        # ⭐ Đồng bộ Radio
        self._sync_radio_buttons()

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

        # ⭐ Phân quyền: Khóa Pause/Sell/Mode/Cycle ở Tab Phụ
        for emu_id, btn in self.table_pause_buttons.items():
            try:
                is_main = (emu_id == self.main_emu_id)
                is_running = (emu_id in running_ids)
                is_selling = self.account_is_selling.get(emu_id, False)  # ⭐ v27.x
                is_training = self.account_train_states.get(emu_id, False) # ⭐ v27.x
                worker = self.auto_workers.get(emu_id)
                is_paused = worker.is_paused if worker else False

                # ⭐ v27.x: Chỉ enable khi đang Train + KHÔNG bán đồ
                if is_running and is_main and not is_selling and is_training:
                    btn.setEnabled(True)
                    if is_paused:
                        btn.setText("▶")
                        btn.setStyleSheet(self.PLAY_ENABLED_STYLE + " padding: 0px; text-align: center;")
                    else:
                        btn.setText("II")
                        btn.setStyleSheet("background-color: #F59E0B; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
                else:
                    btn.setEnabled(False)
                    btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            except Exception:
                pass

        for emu_id, btn in self.table_sell_buttons.items():
            try:
                is_main = (emu_id == self.main_emu_id)
                is_running = (emu_id in running_ids)
                is_selling = self.account_is_selling.get(emu_id, False)  # ⭐ v27.x
                is_training = self.account_train_states.get(emu_id, False) # ⭐ v27.x
                worker = self.auto_workers.get(emu_id)
                is_paused = worker.is_paused if worker else False
                
                # ⭐ v27.x: Sell enable khi đang Train + KHÔNG pause + KHÔNG bán
                if is_running and is_main and not is_paused and not is_selling and is_training:
                    btn.setEnabled(True)
                    btn.setStyleSheet("background-color: #EF4444; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
                else:
                    btn.setEnabled(False)
                    btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            except Exception:
                pass

        for emu_id, spin in self.table_cycle_spins.items():
            try:
                is_main = (emu_id == self.main_emu_id)
                is_running = (emu_id in running_ids)
                if is_main and not is_running:
                    spin.setEnabled(True) # Chỉ mở khóa khi là Tab Chính VÀ chưa chạy
                else:
                    spin.setEnabled(False)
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

    # ⭐ v23.19: Lưu chu kỳ per-acc khi user đổi spinbox
    def _on_cycle_changed(self, emu_id, value):
        """Lưu chu kỳ (phút) cho từng acc."""
        try:
            self.account_cycles[emu_id] = int(value)
            # ⭐ Live update vào worker đang chạy (nếu có)
            worker = self.auto_workers.get(emu_id)
            if worker is not None:
                worker.config['cycle_minutes'] = int(value)
            logging.info(f"[Cycle] {emu_id} → {value} phút")
        except Exception as e:
            logging.warning(f"[Cycle] Lỗi: {e}")

    def _on_healing_checkbox_changed(self, emu_id, state):
        """Lưu state Trị liệu cho acc cụ thể (từ checkbox trong bảng)."""
        if not emu_id:
            return
        
        checked = (state == Qt.Checked)
        self.account_healing_states[emu_id] = checked
        
        # Live update vào worker đang chạy (nếu có)
        worker = self.auto_workers.get(emu_id)
        if worker is not None:
            worker.config['auto_healing'] = checked
        logging.info(f"[Trị Liệu] {emu_id} → {'ON ✅' if checked else 'OFF ❌'}")

    # ⭐ MỚI: User tick/bỏ tick checkbox Mời Tổ Đội
    def _on_team_invite_changed(self, emu_id, checked):
        """Lưu state Mời Tổ Đội + live update vào worker đang chạy."""
        try:
            self.account_team_invite[emu_id] = bool(checked)
            # ⭐ Live update vào worker đang chạy (nếu có)
            worker = self.auto_workers.get(emu_id)
            if worker is not None:
                worker.config['auto_invite_team'] = bool(checked)
            logging.info(
                f"[Team Invite] {emu_id} → "
                f"{'ON ✅' if checked else 'OFF ❌'}")
        except Exception as e:
            logging.warning(f"[Team Invite] Lỗi: {e}")

    def _on_char_info_tick(self, emu_id, name, level):
        """Update tên cho đúng dòng emu_id (Bỏ cấp độ).
        ⭐ v26.x: Double-check cột ID của dòng — chống gán nhầm tên khi 12 acc."""
        try:
            row = self._find_row_by_emu(emu_id)
            if row < 0:
                return

            # ⭐ v26.x: Đọc lại cột ID (cột 1) và verify khớp emu_id trước khi gán
            id_item = self.table.item(row, 1)
            if id_item is None:
                return
            cell_id = id_item.text().strip()

            # Chuẩn hóa emu_id để so sánh (hỗ trợ cả dạng đầy đủ & rút gọn)
            short_id = emu_id
            if emu_id.startswith("emulator-"):
                short_id = emu_id.replace("emulator-", "", 1)
            elif ":" in emu_id:
                short_id = emu_id.rsplit(":", 1)[-1]

            if cell_id not in (emu_id, short_id):
                logging.warning(
                    f"[CharInfoTick] ⚠️ Row {row} không khớp ID: "
                    f"cell='{cell_id}' vs emu='{emu_id}' → BỎ QUA gán tên")
                return

            name_item = self.table.item(row, 2)
            if name_item:
                name_item.setText(name or "—")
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
        # ⭐ v27.x FIX: currentData() trả về short_id, cần map ra full_id
        short_id = self.cb_chart_emu.currentData()
        emu_id = self._short_to_full_emu_id(short_id) or short_id
        self._update_chart(emu_id)

    def _set_status_for_emu(self, emu_id, text, color_hex):
        row = self._find_row_by_emu(emu_id)
        if row < 0:
            return
        status_item = self.table.item(row, 7)   # Cột 7 = Trạng thái
        if status_item:
            status_item.setText(text)
            status_item.setForeground(QColor(color_hex))

    # ================================================================
    # ⭐ v23.28: CONFIG PER-ACCOUNT (Map + Bãi riêng mỗi acc)
    # ================================================================
    def _on_config_emu_changed(self, emu_id):
        """Khi user đổi acc ở combo 'Giả lập ID' — chỉ log, không load Map/Bãi nữa."""
        try:
            if not emu_id or emu_id.startswith("("):
                return
            logging.debug(f"[Config] Đã chọn acc: {emu_id}")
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
            # ⭐ FIX: Bỏ check IsWindowVisible để tìm được cả cửa sổ Minimize/Hidden
            title = win32gui.GetWindowText(hwnd).lower()
            
            # ⭐ v27.x FIX: Chỉ cần chứa 'ldplayer' hoặc 'leidian' là được
            # (Vì khi vào game, title đổi thành "Thần Long Mobile - LDPlayer-1")
            if 'ldplayer' not in title and 'leidian' not in title:
                return True
                
            exclude_kw = ("administrator:", "cmd.exe", "auto pro", "auto bot", "universal auto", 
                          "than long mobile auto", "ldplayer launcher", "console", ".bat", ".py")
            if any(kw in title for kw in exclude_kw):
                return True
            try:
                cr = win32gui.GetClientRect(hwnd)
                w = cr[2] - cr[0]
                h = cr[3] - cr[1]
                # ⭐ FIX: Hạ kích thước tối thiểu xuống 100px vì cửa sổ Sub có thể bị thu nhỏ
                if w > 100 and h > 100:
                    windows.append(hwnd)
            except Exception:
                pass
            return True

        win32gui.EnumWindows(cb, None)

        # ⭐ FIX: XÓA BỎ HOÀN TOÀN LOGIC AUTO-MATCH.
        # Việc auto-match khi chỉ thấy 1 cửa sổ dẫn đến việc gán NHẦM HWND
        # cho acc chưa mở (ví dụ 5556 bị gán nhầm HWND của 5554).
        # Tool sẽ chỉ dựa vào Title để tìm chính xác cửa sổ.

        expected_idx = self._get_emu_index_from_id(emu_id)

        try:
            for hwnd_candidate in windows:
                title = win32gui.GetWindowText(hwnd_candidate).strip().lower()
                if 'ldplayer' not in title:
                    continue
                match = False
                if expected_idx == 0:
                    # Khớp với "LDPlayer" hoặc "Thần Long... - LDPlayer"
                    if "ldplayer" in title and "ldplayer-" not in title and "ldplayer " not in title:
                        match = True
                    elif title == "ldplayer":
                        match = True
                elif expected_idx > 0:
                    # Khớp với "LDPlayer-1" hoặc "Thần Long... - LDPlayer-1"
                    if (f"ldplayer-{expected_idx}" in title 
                        or f"ldplayer {expected_idx}" in title
                        or f"ldplayer{expected_idx}" in title):
                        match = True
                        
                if match:
                    self.ld_hwnd_cache[emu_id] = hwnd_candidate
                    return hwnd_candidate
        except Exception as e:
            logging.warning(f"[LDVis] Lỗi match title: {e}")

        return None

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
        ⭐ v26.x: Chặn CỨNG khi đã đạt 12 acc.
        """
        if emulator_id in self.auto_workers:
            return
        if not emulator_id or emulator_id.startswith("PC_"):
            QMessageBox.warning(
                self, "Không hỗ trợ",
                "Auto Runner chỉ hỗ trợ giả lập LDPlayer (ADB).")
            return

        # ⭐ v26.x: CHẶN CỨNG — tối đa 12 acc (thay vì chỉ warning từ acc 4)
        if len(self.auto_workers) >= 12:
            self.append_log(
                time.strftime("%H:%M:%S"), "WARNING",
                f"⛔ Đã đạt giới hạn 12 acc — từ chối chạy thêm {emulator_id}")
            QMessageBox.warning(
                self, "Đã đạt giới hạn",
                f"Tool đã chạy tối đa <b>12 tài khoản</b> cùng lúc.\n\n"
                f"Vui lòng bấm ⏹ dừng bớt acc trước khi chạy thêm.")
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
                f"⚠️ <b>Hệ thống có thể hiển thị Captcha khi sử dụng, "
                f"nên yêu cầu bạn phải sử dụng Fake IP để chạy nhé!</b>\n\n"
                f"⚠️ <i>Nếu có bug thì không phải do tool nhé!</i>\n\n"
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

        # ⭐ FIX: Delay 5s nếu có acc khác vừa mới start (tránh tranh chấp clipboard)
        now = time.time()
        last_start = getattr(self, '_last_worker_start_time', 0)
        
        if len(self.auto_workers) > 0 and (now - last_start < 5.0):
            delay = 5.0 - (now - last_start)
            self._set_status_for_emu(emulator_id, f"⏳ Chờ {delay:.1f}s...", "#F59E0B")
            self.append_log(
                time.strftime("%H:%M:%S"), "INFO",
                f"[Start] ⏳ Delay {delay:.1f}s cho {emulator_id} (tránh trùng lặp clipboard)")
            
            # Dùng QTimer để không block UI
            QTimer.singleShot(int(delay * 1000), lambda: self._start_auto_worker_after_precheck(emulator_id))
            return
            
        self._last_worker_start_time = now

        # ⭐ v24.72: Bắt đầu đếm thời gian sử dụng (chỉ lần đầu Play)
        self._start_usage_timer()

        # ⭐ v23.19: Đọc chu kỳ per-acc
        cycle_min = self.account_cycles.get(
            emulator_id, DEFAULT_CYCLE_MINUTES)
        logging.info(f"[Start] {emulator_id} mode=Tại bãi cycle={cycle_min}p")

        config = self.get_current_config(
            use_train_ui=False, cycle_min=cycle_min,
            emu_id=emulator_id)
        # ⭐ v24.5: Truyền số acc đang chạy để worker tự điều chỉnh
        config['_running_acc_count'] = len(self.auto_workers) + 1
        config['auto_invite_team'] = self.account_team_invite.get(
            emulator_id, False)
        config['auto_healing'] = self.account_healing_states.get(emulator_id, True)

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
        self.account_train_states[emulator_id] = False  # Ban đầu chưa Train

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

        # ⭐ FIX: Đảm bảo LDPlayer và Overlay được hiển thị ngay lập tức
        self._is_ld_hidden_by_focus = False
        self._show_ld_for_focus(force=True)
        self._show_overlay(emulator_id)
        self._update_running_count_label()

        # ⭐ v26.0: Cập nhật Dashboard slots
        self._assign_dashboard_slots()
        self._start_window_arranger()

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
        self.account_train_states[emu_id] = is_training
        pause_btn = self.table_pause_buttons.get(emu_id)
        sell_btn = self.table_sell_buttons.get(emu_id)
        
        if is_training:
            # ⭐ v27.x: Đang train → reset cờ selling (đã quay về bãi)
            self.account_is_selling[emu_id] = False
            
            if pause_btn:
                pause_btn.setEnabled(True)
                pause_btn.setStyleSheet("background-color: #F59E0B; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
            if sell_btn:
                sell_btn.setEnabled(True)
                sell_btn.setStyleSheet("background-color: #EF4444; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
        else:
            # ⭐ v27.x: Rời khỏi train → đánh dấu đang bán đồ
            # (countdown xong / user SELL / P6 hijack → đều vào P3/P4)
            self.account_is_selling[emu_id] = True
            
            # Disable CẢ 2 nút bất kể tab chính hay phụ
            if pause_btn:
                pause_btn.setEnabled(False)
                pause_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
                if pause_btn.text() == "▶":
                    pause_btn.setText("⏸")  # Reset Emoji
            if sell_btn:
                sell_btn.setEnabled(False)
                sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")

    def _toggle_pause_auto(self, emu_id):
        worker = self.auto_workers.get(emu_id)
        if not worker:
            return
        
        # ⭐ v27.x: Chặn Pause khi đang bán đồ
        if self.account_is_selling.get(emu_id, False):
            self.append_log(
                time.strftime("%H:%M:%S"), "WARNING",
                f"⛔ Không thể Pause {emu_id} — đang bán đồ")
            return
        
        # ⭐ FIX: Nếu đang Pause (sắp Resume) — check config TRƯỚC toggle_pause
        # → Chỉ chạy P1+P2 nếu config thực sự thay đổi (Map/Bãi/Trị liệu)
        _needs_resync = False
        was_paused = worker.is_paused
        if was_paused:
            try:
                cycle_min = self.account_cycles.get(emu_id, DEFAULT_CYCLE_MINUTES)
                
                new_config = self.get_current_config(
                    use_train_ui=False, cycle_min=cycle_min, emu_id=emu_id)
                new_config['_running_acc_count'] = max(len(self.auto_workers), 1)
                new_config['auto_invite_team'] = self.account_team_invite.get(
                    emu_id, False)
                new_config['auto_healing'] = self.account_healing_states.get(emu_id, True)
                
                worker.config = new_config
                
                # ⭐ FIX: LUÔN resync P1+P2 khi Resume — bỏ so sánh config
                # (vì old_spot/new_spot đều hard-code @GOTO_2_218_199 → luôn giống nhau)
                # User có thể đã di chuyển char sang bãi khác khi Pause → phải đọc lại
                _needs_resync = True
                logging.info(
                    f"[Resume] 🔄 Resume → chạy P1 + P2 để đọc vị trí MỚI từ clipboard")
                
                try:
                    clear_train_spot(emu_id=emu_id)
                    logging.info(
                        f"[Resume] 🗑️ Clear train_spot cũ → P2 sẽ ghi đè vị trí MỚI")
                except Exception:
                    pass
            except Exception as e:
                _needs_resync = True  # Safe default
                logging.warning(f"[Resume] Lỗi check config: {e}")
        
        # Toggle pause với trigger_resync (chỉ khi config đổi)
        is_now_paused = worker.toggle_pause(trigger_resync=_needs_resync)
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
                btn.setText("▶")
                btn.setStyleSheet(self.PLAY_ENABLED_STYLE + " padding: 0px; text-align: center;")
                btn.setToolTip("Tiếp tục Auto")
            if sell_btn:
                sell_btn.setEnabled(False)
                sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE)
            self._set_status_for_emu(emu_id, "⏸️ Tạm dừng (thao tác)", "#F59E0B")
        else:
            self._show_overlay(emu_id)
            
            try:
                hwnd = (self.ld_hwnd_cache.get(emu_id) or self.ld_saved_hwnds.get(emu_id))
                if hwnd:
                    self._auto_hwnds_set.add(int(hwnd))
            except Exception: pass
            
            if btn:
                btn.setText("II") 
                if emu_id == self.main_emu_id:
                    btn.setEnabled(True)
                    btn.setStyleSheet("background-color: #F59E0B; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
                    btn.setToolTip("Tạm dừng đếm ngược để thao tác tay")
                else:
                    btn.setEnabled(False) 
                    btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
                    btn.setToolTip("Chỉ Tab Chính mới được Pause")
            if sell_btn:
                sell_btn.setEnabled(False)
                sell_btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            
            # Status: phân biệt resync vs resume thường
            if _needs_resync:
                self._set_status_for_emu(emu_id, "▶️ Resume: Đang chạy P1 → P2...", "#38BDF8")
            else:
                self._set_status_for_emu(emu_id, "▶️ Tiếp tục countdown...", "#38BDF8")

    def _trigger_force_sell(self, emu_id):
        """
        Bấm nút 💰 SELL:
        - Đánh dấu đang bán → disable Pause + Sell
        - Nếu đang Pause → khôi phục overlay + mouse hook
        - Đổi status ngay → rồi mới trigger worker
        """
        worker = self.auto_workers.get(emu_id)
        if not worker:
            return

        # ⭐ v27.x: Chặn double-click khi đang bán đồ
        if self.account_is_selling.get(emu_id, False):
            self.append_log(
                time.strftime("%H:%M:%S"), "WARNING",
                f"⛔ Đang bán đồ rồi ({emu_id}) — bỏ qua")
            return

        # ⭐ v27.x: Đánh dấu acc đang bán đồ → Pause + Sell disable
        self.account_is_selling[emu_id] = True
        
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
        
        # ⭐ MỚI: Di chuyển sang phải, ép TOPMOST và chặn ẩn LDPlayer
        msg.setWindowFlags(msg.windowFlags() | Qt.WindowStaysOnTopHint)
        geo = self.geometry()
        msg.move(geo.right() - 450, geo.top() + (geo.height() // 2) - 100)
        
        self._is_popup_open = True
        try:
            msg.exec_()
        finally:
            self._is_popup_open = False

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
        
        # ⭐ MỚI: Di chuyển sang phải, ép TOPMOST và chặn ẩn LDPlayer
        msg.setWindowFlags(msg.windowFlags() | Qt.WindowStaysOnTopHint)
        geo = self.geometry()
        msg.move(geo.right() - 450, geo.top() + (geo.height() // 2) - 100)
        
        self._is_popup_open = True
        try:
            msg.exec_()
        finally:
            self._is_popup_open = False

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
                # ⭐ v27.x: Xóa cờ selling và training khi acc dừng
                self.account_is_selling.pop(emulator_id, None)
                self.account_train_states.pop(emulator_id, None)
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

        # ⭐ v26.1: Reassign Dashboard slot sau khi 1 acc dừng
        # → Nếu main bị stop, tự đẩy 1 sub lên làm main
        try:
            self._assign_dashboard_slots()
        except Exception as e:
            logging.warning(f"[Dashboard] Lỗi reassign sau stop: {e}")

        # ⭐ v27.x: Xử lý KẸT BÁN ĐỒ (watchdog P4 timeout 10 phút)
        if reason == "p4_stuck":
            self._set_status_for_emu(
                emulator_id, "🚨 Kẹt bán — đã dừng", "#EF4444")

            self.append_log(
                time.strftime("%H:%M:%S"), "ERROR",
                f"🚨 [{emulator_id}] KẸT BÁN ĐỒ > 10 PHÚT "
                f"— TỰ ĐỘNG DỪNG ACC")

            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Critical)
            msg.setWindowTitle("🚨 KẸT BÁN ĐỒ")
            msg.setText(
                f"TÀI KHOẢN [{emulator_id}] BỊ KẸT BÁN ĐỒ > 10 PHÚT!")
            msg.setInformativeText(
                f"Tool đã TỰ ĐỘNG DỪNG acc này để nhường lượt P4 "
                f"cho acc khác.\n\n"
                f"⚠️ Nguyên nhân có thể:\n"
                f"  • Grid bán đồ không bao giờ rỗng (nhiễu ROI)\n"
                f"  • OCR đọc vàng fail 3 lần liên tục\n"
                f"  • ADB tap fail liên tục (LDPlayer lag/treo)\n"
                f"  • Sell loop bị kẹt vô hạn\n"
                f"  • LDPlayer bị đóng băng / không phản hồi\n\n"
                f"✅ Việc cần làm:\n"
                f"  1. Mở cửa sổ LDPlayer [{emulator_id}] để xem màn hình\n"
                f"  2. Kiểm tra nhân vật đang ở đâu, có bị kẹt không\n"
                f"  3. Restart LDPlayer nếu bị treo\n"
                f"  4. Bấm ▶ trên tool để chạy lại acc này\n\n"
                f"💡 Acc khác trong queue P4 vẫn chạy bình thường."
            )
            msg.setStandardButtons(QMessageBox.Ok)
            msg.setWindowFlags(msg.windowFlags() | Qt.WindowStaysOnTopHint)
            geo = self.geometry()
            msg.move(geo.right() - 500,
                     geo.top() + (geo.height() // 2) - 150)

            # ⭐ FIX v27.x: Chuyển sang dạng Non-blocking (không chặn UI)
            # Dùng show() thay vì exec_() để các acc khác vẫn chạy bình thường
            msg.setModal(False)
            msg.setAttribute(Qt.WA_DeleteOnClose)
            self._is_popup_open = False  # Không khóa việc ẩn/hiện LDPlayer
            
            # Lưu reference để QMessageBox không bị Garbage Collector xóa mất
            if not hasattr(self, '_stuck_popups'):
                self._stuck_popups = []
            self._stuck_popups.append(msg)
            
            # Tự động xóa khỏi bộ nhớ khi user bấm OK
            msg.finished.connect(
                lambda _, m=msg: self._stuck_popups.remove(m) 
                if m in getattr(self, '_stuck_popups', []) else None)
            
            msg.show()
            msg.raise_()
            msg.activateWindow()

            return  # Skip popup tổng kết vàng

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
            
            # ⭐ FIX v27.x: Chuyển sang Non-blocking (không chặn UI)
            msg.setModal(False)
            msg.setAttribute(Qt.WA_DeleteOnClose)
            if not hasattr(self, '_stuck_popups'):
                self._stuck_popups = []
            self._stuck_popups.append(msg)
            msg.finished.connect(
                lambda _, m=msg: self._stuck_popups.remove(m) 
                if m in getattr(self, '_stuck_popups', []) else None)
            msg.show()
            msg.raise_()
            msg.activateWindow()
            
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
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(4)

        top_bar = self.create_top_control_bar()
        main_layout.addWidget(top_bar, stretch=0)

        # ⭐ v26.0: DASHBOARD LAYOUT — QSplitter Horizontal
        # [Game 3/4 trái]  |  [Tool 1/4 phải]
        self._dashboard_splitter = QSplitter(Qt.Horizontal)
        self._dashboard_splitter.setStyleSheet(
            "QSplitter::handle { background-color: #373a40; width: 2px; }")

        # ── VÙNG TRÁI: GAME (3/4) ──
        # Chỉ là placeholder — cửa sổ LDPlayer thật sẽ được MoveWindow đè lên
        self.game_panel = QWidget()
        self.game_panel.setStyleSheet(
            "background-color: #0a0a0f; "
            "border: 2px dashed #2c2e33;")
        # ⭐ Hạ minimum width xuống để QSplitter có thể ép đúng tỷ lệ 70/30
        self.game_panel.setMinimumWidth(400) 
        self.game_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding) 
        game_layout = QVBoxLayout(self.game_panel)
        game_layout.setContentsMargins(0, 0, 0, 0)
        game_layout.setSpacing(0)
        self.lbl_game_placeholder = QLabel(
            "🎮 KHU VỰC GAME (3/4)\n\n"
            "Cửa sổ LDPlayer sẽ tự động xếp vào đây\n"
            "khi bấm ▶ Play hoặc 🔍 Quét LDPlayer",
            self.game_panel)
        self.lbl_game_placeholder.setAlignment(Qt.AlignCenter)
        self.lbl_game_placeholder.setStyleSheet(
            "color: #666; font-size: 16px; font-weight: bold; "
            "background: transparent; border: none;")
        game_layout.addWidget(self.lbl_game_placeholder)

        # ── VÙNG PHẢI: TOOL (1/4) ──
        self.tool_panel = QWidget()
        self.tool_panel.setMinimumWidth(250) # ⭐ Ép Tool panel nhỏ lại
        self.tool_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        tool_layout_inner = QVBoxLayout(self.tool_panel)
        tool_layout_inner.setContentsMargins(2, 2, 2, 2)
        tool_layout_inner.setSpacing(4)

        character_table_box = self.create_character_table()

        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(
            self.create_tab_main_activity(), "🎯 Hoạt động chính")
        self.tab_widget.addTab(
            self.create_tab_chart(), "📈 Biểu đồ Vàng")
        self.tab_widget.addTab(
            self.create_tab_debug(), "⚙️ ADB")

        tool_layout_inner.addWidget(character_table_box, stretch=0)
        tool_layout_inner.addWidget(self.tab_widget, stretch=1)

        # ── Gắn vào Splitter ──
        self._dashboard_splitter.addWidget(self.game_panel)
        self._dashboard_splitter.addWidget(self.tool_panel)

        # Tỷ lệ Game : Tool = 70/30
        self._dashboard_splitter.setStretchFactor(0, 7)
        self._dashboard_splitter.setStretchFactor(1, 3)
        self._dashboard_splitter.setChildrenCollapsible(False)

        # ── Nối signal splitterMoved để update vị trí LDPlayer khi user kéo ──
        self._dashboard_splitter.splitterMoved.connect(
            self._on_splitter_moved)

        main_layout.addWidget(self._dashboard_splitter, stretch=1)

    def _apply_splitter_ratio(self):
        """Tự động tính toán lại kích thước chuẩn xác theo độ phân giải màn hình thực tế."""
        try:
            if not hasattr(self, '_dashboard_splitter'):
                return
            total_w = self._dashboard_splitter.width()
            if total_w > 0:
                # ⭐ Tỷ lệ Game 60% - Tool 40%
                game_w = int(total_w * 0.60)
                tool_w = total_w - game_w
                
                # Gỡ bỏ giới hạn MaxWidth (tránh lỗi vùng đen bên phải)
                self.game_panel.setMaximumWidth(16777215)
                self.tool_panel.setMaximumWidth(16777215)
                
                self._dashboard_splitter.setSizes([game_w, tool_w])
                logging.info(f"[Dashboard] Đã chia tỷ lệ: Game {game_w}px | Tool {tool_w}px")
        except Exception as e:
            logging.warning(f"[Dashboard] Lỗi ép tỷ lệ: {e}")

    # ==================================================================
    # ⭐ v26.2: KHÓA MAXIMIZE — Tool luôn full màn hình
    # ==================================================================

    # ==================================================================
    # ⭐ v26.0: DASHBOARD MANAGEMENT METHODS
    # ==================================================================
    def _on_splitter_moved(self, pos, index):
        """User kéo thanh chia → arranger tự động update vị trí."""
        # Không cần làm gì — arranger thread đã chạy mỗi 200ms

    def _calculate_dashboard_rects(self):
        """
        Tính toạ độ các khung Game dựa vào vị trí cửa sổ Tool.
        Trả về dict {'main': (x,y,w,h), 'sub1':..., 'sub2':..., 'sub3':...}.
        """
        try:
            if not self.game_panel or not self.game_panel.isVisible():
                return None
                
            # ⭐ FIX: Kích thước khung Game phải lớn hơn 100px mới tính (tránh lỗi lúc mới khởi động)
            if self.game_panel.width() < 100 or self.game_panel.height() < 100:
                return None

            # Lấy toạ độ tuyệt đối (trên màn hình) của game_panel
            gp = self.game_panel
            gp_tl = gp.mapToGlobal(gp.rect().topLeft())
            gw = gp.width()
            gh = gp.height()

            gx, gy = gp_tl.x(), gp_tl.y()

            # ⭐ FIX TRÀN TASKBAR: Cắt chiều cao không cho vượt quá màn hình khả dụng
            screen = QApplication.primaryScreen()
            if screen:
                work_area = screen.availableGeometry()
                max_bottom = work_area.y() + work_area.height()
                if gy + gh > max_bottom:
                    gh = max_bottom - gy

            if gw < 100 or gh < 100:
                return None

            # ⭐ FIX: Luôn mặc định chia khung 75% (Main) và 25% (Sub)
            # Không tự động full màn hình khi chỉ có 1 tab
            main_h = int(gh * 0.75)
            sub_h = gh - main_h
            
            # ⭐ FIX: Luôn chia khu vực Sub thành 3 cột bằng nhau. 
            # Nếu chỉ có 1 hoặc 2 acc, cửa sổ vẫn nằm gọn ở góc trái, 
            # nhường phần còn lại cho khoảng trống (không bị kéo dãn).
            sub_w = gw // 3
            
            return {
                'main': (gx, gy, gw, main_h),
                'sub1': (gx, gy + main_h, sub_w, sub_h),
                'sub2': (gx + sub_w, gy + main_h, sub_w, sub_h),
                'sub3': (gx + sub_w * 2, gy + main_h, sub_w, sub_h),
            }
        except Exception as e:
            logging.warning(f"[Dashboard] _calculate_dashboard_rects: {e}")
            return None

    def get_sub_emu_ids(self):
        """Trả về danh sách emu_id ở Tab Phụ (loại trừ main_emu_id)."""
        # ⭐ FIX: Gộp cả acc đang chạy và acc đã quét thấy
        active_ids = list(self.auto_workers.keys())
        for d in getattr(self, 'detected_devices', []):
            if d not in active_ids:
                active_ids.append(d)
            
        subs = [e for e in active_ids if e != self.main_emu_id]
        return subs[:3]

    def _assign_dashboard_slots(self):
        """
        Gán acc vào Tab Chính / Tab Phụ.
        - Ưu tiên lấy các acc đang chạy auto_workers
        - Nếu không có, lấy danh sách acc vừa quét được (detected_devices)
        """
        try:
            # ⭐ FIX: Ưu tiên thứ tự trong detected_devices (Record 1 đứng đầu)
            active_ids = list(getattr(self, 'detected_devices', []))
            for emu_id in self.auto_workers.keys():
                if emu_id not in active_ids:
                    active_ids.append(emu_id)

            if not active_ids:
                self.main_emu_id = None
                self.sub_emu_ids = []
                self._cleanup_swap_overlays()
                if hasattr(self, 'lbl_game_placeholder'):
                    self.lbl_game_placeholder.setVisible(True)
                return

            if self.main_emu_id not in active_ids:
                self.main_emu_id = active_ids[0]

            self.sub_emu_ids = [e for e in active_ids if e != self.main_emu_id][:3]

            # ⭐ Cập nhật danh sách hiển thị (tối đa 4 tab)
            self.visible_emu_ids = [self.main_emu_id] + self.sub_emu_ids

            if hasattr(self, 'lbl_game_placeholder'):
                self.lbl_game_placeholder.setVisible(False)

            # ⭐ FIX: Đồng bộ nút Radio ngay lập tức để tự động tích chọn Tab Chính
            self._sync_radio_buttons()

            # Cập nhật SwapOverlay cho từng Sub
            self._refresh_swap_overlays()

            logging.info(
                f"[Dashboard] Main='{self.main_emu_id}' | "
                f"Sub={self.sub_emu_ids}")
        except Exception as e:
            logging.warning(f"[Dashboard] _assign_dashboard_slots: {e}")

    def _refresh_swap_overlays(self):
        """Tạo / xóa SwapOverlay cho các Tab Phụ."""
        try:
            # Xóa overlay không còn cần HOẶC acc không chạy auto nữa
            active_subs = set(self.sub_emu_ids)
            for emu_id in list(self.swap_overlays.keys()):
                # ⭐ FIX 3: Chỉ giữ overlay cho acc đang chạy auto
                if emu_id not in active_subs or emu_id not in self.auto_workers:
                    ov = self.swap_overlays.pop(emu_id)
                    try:
                        ov.hide()
                        ov.deleteLater()
                    except Exception:
                        pass

            # Tạo overlay mới cho sub CHẠY AUTO mà chưa có
            for emu_id in self.sub_emu_ids:
                # ⭐ FIX 3: Chỉ tạo SwapOverlay cho acc đang chạy auto
                if emu_id in self.auto_workers and emu_id not in self.swap_overlays:
                    ov = SwapOverlay(emu_id)
                    ov.swap_requested.connect(self._swap_to_main)
                    self.swap_overlays[emu_id] = ov

            # Update position cho overlay
            self._position_swap_overlays()
        except Exception as e:
            logging.warning(f"[Dashboard] _refresh_swap_overlays: {e}")

    def _position_swap_overlays(self):
        """Set geometry cho tất cả SwapOverlay theo khung Sub tương ứng."""
        try:
            rects = self._calculate_dashboard_rects()
            if rects is None:
                return
            sub_keys = ['sub1', 'sub2', 'sub3']
            for idx, emu_id in enumerate(self.sub_emu_ids):
                if idx >= len(sub_keys):
                    break
                ov = self.swap_overlays.get(emu_id)
                if ov is None:
                    continue
                x, y, w, h = rects[sub_keys[idx]]
                ov.setGeometry(x, y, w, h)
                # Chỉ show khi tool đang visible và không minimize
                if self.isVisible() and not self.isMinimized():
                    if not ov.isVisible():
                        ov.show()
                    ov.raise_()
                else:
                    if ov.isVisible():
                        ov.hide()
        except Exception as e:
            logging.warning(f"[Dashboard] _position_swap_overlays: {e}")

    def _cleanup_swap_overlays(self):
        """Xóa tất cả SwapOverlay."""
        for emu_id in list(self.swap_overlays.keys()):
            ov = self.swap_overlays.pop(emu_id, None)
            if ov is not None:
                try:
                    ov.hide()
                    ov.deleteLater()
                except Exception:
                    pass

    def _swap_to_main(self, emu_id):
        """
        Đổi acc ở Tab Phụ lên Tab Chính.
        Acc cũ ở Tab Chính → xuống Tab Phụ (vị trí của acc vừa swap).
        """
        try:
            if emu_id == self.main_emu_id:
                return
            
            self._is_swapping = True # ⭐ Bật cờ chống loop
                
            # ⭐ FIX: Phải GỘP cả acc đang chạy và acc đã quét thấy
            # Nếu không gộp, acc chưa chạy (chưa Play) sẽ bị từ chối swap
            active_ids = list(self.auto_workers.keys())
            for d in getattr(self, 'detected_devices', []):
                if d not in active_ids:
                    active_ids.append(d)
                
            if emu_id not in active_ids:
                return

            old_main = self.main_emu_id
            self.main_emu_id = emu_id
            
            # Acc cũ xuống sub — tự động tính lại sub list
            self.sub_emu_ids = [e for e in active_ids if e != emu_id][:3]

            # Overlay cần update (acc cũ xuống sub → tạo overlay, acc mới lên main → xóa overlay)
            self._refresh_swap_overlays()

            # Reposition overlay của các acc đang auto (Overlay "ĐANG AUTO" viền xanh)
            for eid in list(self.overlays.keys()):
                try:
                    self._reposition_overlay(eid)
                except Exception:
                    pass

            # ⭐ FIX: Cập nhật lại trạng thái Enable/Disable của toàn bộ các nút
            # để Tab mới lên Main lập tức mở khóa Pause/Sell, Tab cũ bị khóa lại
            self._refresh_table_buttons_for_auto()

            # ⭐ Cập nhật lại HWND cho Sync nếu đang bật
            if self.sync_enabled:
                self.sync_main_hwnd = self.ld_hwnd_cache.get(self.main_emu_id) or self._get_ldplayer_hwnd(self.main_emu_id)
                # Gỡ overlay của acc mới lên Main
                self._hide_overlay(self.main_emu_id)
                # Nếu acc cũ có chạy auto thì bật lại overlay
                if old_main in self.auto_workers:
                    self._show_overlay(old_main)

            # ⭐ FIX: Ép LDPlayer TOPMOST để không bị nền đen của Tool che khuất
            self._set_ld_topmost(True, force=True)

            logging.info(
                f"[Dashboard] 🔄 Swap: {old_main} → Main | "
                f"{emu_id} → lên Main")
        except Exception as e:
            logging.warning(f"[Dashboard] _swap_to_main: {e}")
        finally:
            QTimer.singleShot(500, lambda: setattr(self, '_is_swapping', False)) # ⭐ Tắt cờ

    def _on_radio_group_clicked(self, button):
        """Xử lý khi click Radio chọn Tab Chính (Chỉ kích hoạt khi user click chuột)"""
        emu_id = button.property("emu_id")
        if emu_id and emu_id != self.main_emu_id:
            self._swap_to_main(emu_id)

    def _sync_radio_buttons(self):
        """Đồng bộ trạng thái Radio theo main_emu_id hiện tại"""
        if not hasattr(self, 'table_radios'):
            return
        
        # ⭐ FIX: Tạm ngắt kết nối signal của Group để không kích hoạt swap
        try:
            self.radio_group.buttonClicked.disconnect(self._on_radio_group_clicked)
        except Exception:
            pass
            
        for emu_id, radio in self.table_radios.items():
            radio.blockSignals(True)
            radio.setChecked(emu_id == self.main_emu_id)
            radio.blockSignals(False)
            
        # Kết nối lại signal
        try:
            self.radio_group.buttonClicked.connect(self._on_radio_group_clicked)
        except Exception:
            pass

    def _start_window_arranger(self):
        """Khởi động WindowArrangerThread (1 lần duy nhất)."""
        if self._window_arranger_thread is not None:
            return
        try:
            self._window_arranger_thread = WindowArrangerThread(self)
            self._window_arranger_thread.start()
            logging.info("[Arranger] 👁️ Đã khởi động Window Arranger")
        except Exception as e:
            logging.warning(f"[Arranger] Không khởi động được: {e}")
            self._window_arranger_thread = None

    def _stop_window_arranger(self):
        """Dừng WindowArrangerThread."""
        if self._window_arranger_thread is not None:
            try:
                self._window_arranger_thread.stop()
                if not self._window_arranger_thread.wait(1000):
                    self._window_arranger_thread.terminate()
                    self._window_arranger_thread.wait(500)
            except Exception:
                pass
            self._window_arranger_thread = None
            logging.info("[Arranger] ⏹ Đã dừng Window Arranger")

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
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        
        # ⭐ SYNC TOOLBAR
        sync_bar = QHBoxLayout()
        self.sync_master_checkbox = QCheckBox("🖱️ Bật Đồng Bộ Thao Tác")
        self.sync_master_checkbox.setStyleSheet("font-weight: bold; color: #F59E0B;")
        self.sync_master_checkbox.stateChanged.connect(self._on_sync_master_changed)
        sync_bar.addWidget(self.sync_master_checkbox)
        sync_bar.addStretch()
        layout.addLayout(sync_bar)

        self.table = QTableWidget(0, 12) # ⭐ Tăng lên 12 cột

        # ⭐ v24.25: Max height khác nhau cho admin vs user
        if self.is_admin:
            self.table.setMaximumHeight(120)   # Admin: nhỏ để dành chỗ cho log
        else:
            # User: cho phép bảng cao (chỉ giới hạn trên để tránh quá dài)
            self.table.setMaximumHeight(400)
            # ⭐ Mở rộng chiều cao dòng cho dễ đọc
            self.table.verticalHeader().setDefaultSectionSize(32)
            self.table.verticalHeader().setMinimumSectionSize(28)
        # ⭐ 10 cột — Thu gọn tên
        headers = [
            "Tab",          # 0 (Radio)
            "ID",           # 1
            "Tên",          # 2
            "Vàng",         # 3
            "Trị liệu",     # 4 (Checkbox)
            "Chu kì",       # 5
            "Tổ đội",       # 6 (Cột cũ - mời đội)
            "Status",       # 7
            "Action Train", # 8
            "Action",       # 9
            "Sync",         # 10 (Checkbox Đồng bộ)
            "Team"          # 11 (ComboBox Team 1/2)
        ]
        self.table.setHorizontalHeaderLabels(headers)
        # ⭐ FIX: Dùng Interactive thay vì Stretch để bảng không ép khung Tool phình to
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.setColumnWidth(1, 50)
        self.table.setColumnWidth(2, 80)
        self.table.setColumnWidth(3, 70)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents) # ⭐ Thêm dòng này để thu gọn cột Trị liệu
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeToContents)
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

        input_box = QGroupBox("⚙️ Cấu hình chuỗi Auto")
        grid = QGridLayout(input_box)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        # Row 0 — Mode (label tĩnh) + Giả lập ID
        grid.addWidget(QLabel("<b>🎯 Mode:</b>"), 0, 0)
        self.lbl_mode = QLabel("Tại bãi")
        self.lbl_mode.setStyleSheet(
            "color: #22C55E; font-weight: bold; font-size: 13px; "
            "background-color: #14532D; padding: 6px 12px; "
            "border-radius: 4px; border: 1px solid #22C55E;")
        self.lbl_mode.setMaximumWidth(150)
        grid.addWidget(self.lbl_mode, 0, 1)

        grid.addWidget(QLabel("<b>🎮 Giả lập ID:</b>"), 0, 2)
        self.cb_config_emu = QComboBox()
        self.cb_config_emu.setMinimumWidth(150)
        self.cb_config_emu.setToolTip(
            "Chọn acc để xem thông tin.\n"
            "Trị liệu + Chu kỳ + Mời đội: chỉnh trực tiếp trong bảng ở trên.")
        self.cb_config_emu.currentTextChanged.connect(
            self._on_config_emu_changed)
        grid.addWidget(self.cb_config_emu, 0, 3)

        # Row 1 — Hint
        lbl_hint = QLabel(
            "<span style='color:#94A3B8;'>"
            "※ Mode 'Tại bãi' — nhân vật đã ở bãi, chạy cày ngay. "
            "Trị liệu + Chu kỳ + Mời đội chỉnh trong bảng ở trên."
            "</span>")
        grid.addWidget(lbl_hint, 1, 0, 1, 4)

        outer.addWidget(input_box)

        # ═══════════════════════════════════════════════════════════
        # ⭐ v25.9: USER LOG BOX — Hiển thị cho CẢ ADMIN và USER
        # ═══════════════════════════════════════════════════════════
        user_log_group = QGroupBox("📋 Tiến trình hoạt động")
        user_log_layout = QVBoxLayout(user_log_group)
        user_log_layout.setContentsMargins(6, 6, 6, 6)
        
        user_log_toolbar = QHBoxLayout()
        user_log_toolbar.addWidget(QLabel(
            "<span style='color:#94A3B8;'>"
            "Các bước Tool đang thực hiện:"
            "</span>"))
        user_log_toolbar.addStretch()
        clear_user_btn = QPushButton("🗑 Xóa")
        clear_user_btn.setFixedWidth(80)
        clear_user_btn.clicked.connect(
            lambda: self.user_log_box.clear())
        user_log_toolbar.addWidget(clear_user_btn)
        user_log_layout.addLayout(user_log_toolbar)
        
        self.user_log_box = QPlainTextEdit()
        self.user_log_box.setReadOnly(True)
        self.user_log_box.setMaximumBlockCount(500)
        self.user_log_box.setMinimumHeight(150)
        self.user_log_box.setStyleSheet(
            "background-color: #0F172A; color: #E0E0E0; "
            "font-family: 'Segoe UI', Arial; font-size: 13px; "
            "border: 1px solid #1E40AF; border-radius: 4px; "
            "padding: 8px;")
        user_log_layout.addWidget(self.user_log_box)
        
        if self.is_admin:
            # Admin: user log nhỏ (180px) → dành chỗ cho admin log
            user_log_group.setMaximumHeight(200)
            outer.addWidget(user_log_group, stretch=0)
        else:
            # User: user log chiếm toàn bộ không gian còn lại
            outer.addWidget(user_log_group, stretch=1)

        # ============ VÙNG 3: LOG BOX CHI TIẾT (CHỈ ADMIN) ============
        if self.is_admin:
            log_box = QGroupBox("📜 Nhật ký chi tiết (Admin)")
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
        adb_button_bar.addStretch() # Đẩy nút sang trái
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
        # ⭐ v26.x: Lọc bớt log acc phụ khi >= 10 acc — chống đơ UI
        # Luật: >= 10 acc → chỉ giữ ERROR/WARNING của mọi acc + mọi log của Main
        try:
            n_acc = len(self.auto_workers)
            if n_acc >= 10:
                # Chỉ giữ ERROR/WARNING của acc phụ
                if level not in ("ERROR", "WARNING", "CRITICAL"):
                    # Check xem message có chứa emu_id của acc phụ không
                    is_main_log = False
                    has_emu_id = False
                    main_eid = self.main_emu_id or ""
                    for eid in self.auto_workers.keys():
                        if eid and eid in message:
                            has_emu_id = True
                            if main_eid and eid == main_eid:
                                is_main_log = True
                            break
                    # Log acc phụ (có emu_id nhưng không phải main) → skip
                    if has_emu_id and not is_main_log:
                        return
        except Exception:
            pass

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
    def append_user_log(self, timestamp, emu_id, message, is_step=False):
        """
        ⭐ v25.9: Log tiến trình thân thiện cho USER (không phải admin).
        Format: [HH:MM:SS] [EMU_ID] 🔄 Bước X: Tên bước
        """
        try:
            # Rút gọn emu_id
            short_id = emu_id
            if emu_id.startswith("emulator-"):
                short_id = emu_id.replace("emulator-", "", 1)
            elif ":" in emu_id:
                short_id = emu_id.rsplit(":", 1)[-1]
            
            if is_step:
                # Bước: highlight VÀNG
                html = (
                    f"<span style='color:#666;'>[{timestamp}]</span> "
                    f"<b style='color:#38BDF8;'>[{short_id}]</b> "
                    f"<b style='color:#FBBF24;'>{message}</b>"
                )
            else:
                # Info: highlight XANH LÁ
                html = (
                    f"<span style='color:#666;'>[{timestamp}]</span> "
                    f"<b style='color:#38BDF8;'>[{short_id}]</b> "
                    f"<span style='color:#22C55E;'>{message}</span>"
                )
            
            if not hasattr(self, 'user_log_box'):
                return
            
            self.user_log_box.appendHtml(html)
            # Auto scroll to bottom
            sb = self.user_log_box.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    # ==================================================================
    # REFRESH EMULATORS
    # ==================================================================
    def _auto_scan_if_needed(self):
        """
        ⭐ Tự động quét LDPlayer mỗi 10s nếu:
        - Tool đang visible, không minimize
        - Chưa có acc nào được detect (detected_devices rỗng)
        - Chưa có worker nào chạy
        - Có ít nhất 1 cửa sổ LDPlayer đang mở
        - Không đang có thread scan nào chạy
        """
        try:
            if not self.isVisible() or self.isMinimized():
                return
            if getattr(self, '_refresh_thread', None) is not None:
                if self._refresh_thread.isRunning():
                    return
            if self.detected_devices or self.auto_workers:
                return
            windows = self._find_all_ldplayer_windows()
            if windows:
                logging.info(
                    f"[AutoScan] Phát hiện {len(windows)} LDPlayer "
                    f"nhưng chưa detect → tự quét lại")
                self.refresh_emulators()
        except Exception as e:
            logging.warning(f"[AutoScan] Lỗi: {e}")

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
        self.table_healing_checkboxes.clear()
        self.table_eye_buttons.clear()
        self.table_team_invite_checkboxes.clear()
        
        # ⭐ FIX: Xóa sạch Radio cũ để tránh lỗi lệch Radio Group
        self.table_radios.clear()
        for btn in self.radio_group.buttons():
            self.radio_group.removeButton(btn)
            
        # (self.account_team_invite KHÔNG clear — giữ state per-acc của user)

        # Lọc bỏ 127.0.0.1:xxx nếu có emulator-xxx
        filtered_device_ids = []
        has_emulator_device = any('emulator' in d for d in raw_device_ids)
        for device_id in raw_device_ids:
            if has_emulator_device and (
                    device_id.startswith('127.0.0.1')
                    or device_id.startswith('localhost')):
                continue
            filtered_device_ids.append(device_id)
            
        # ⭐ FIX: Sắp xếp lại danh sách theo ID (Record 1 - 5554 luôn đứng đầu)
        def _extract_port(dev_id):
            try:
                if dev_id.startswith("emulator-"):
                    return int(dev_id.replace("emulator-", ""))
                elif ":" in dev_id:
                    return int(dev_id.rsplit(":", 1)[-1])
            except Exception:
                pass
            return 999999
        filtered_device_ids.sort(key=_extract_port)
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

        # ⭐ FIX: Quét và lưu HWND ngay từ lúc này (khi title vẫn còn là LDPlayer)
        try:
            import win32gui
            all_ld_windows = self._find_all_ldplayer_windows()
            for idx, dev_id in enumerate(filtered_device_ids):
                expected_idx = self._get_emu_index_from_id(dev_id)
                for tl, br, w, h, hwnd in all_ld_windows:
                    title = win32gui.GetWindowText(hwnd).strip().lower()
                    # ⭐ v27.x: Tìm HWND bằng Regex (Hỗ trợ tiêu đề có chữ "Thần Long")
                    import re
                    m = re.search(r'ldplayer[-_ ]?(\d*)', title)
                    if m:
                        actual_idx = int(m.group(1)) if m.group(1) else 0
                        if actual_idx == expected_idx:
                            self.ld_hwnd_cache[dev_id] = hwnd
            logging.info(f"[Refresh] Đã cache HWND cho các acc: {list(self.ld_hwnd_cache.keys())}")
        except Exception as e:
            logging.warning(f"[Refresh] Lỗi cache HWND: {e}")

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
            
            # ⭐ Cột 0: Radio chọn Tab Chính
            radio_widget = QWidget()
            radio_layout = QHBoxLayout(radio_widget)
            radio_layout.setContentsMargins(0, 0, 0, 0)
            radio_layout.setAlignment(Qt.AlignCenter)
            
            radio_btn = QRadioButton()
            radio_btn.setProperty("emu_id", device_id)
            
            # ⭐ FIX: Đưa vào QButtonGroup để tự động Exclusive
            self.radio_group.addButton(radio_btn)
            # Kết nối sự kiện click vào group thay vì từng nút
            self.radio_group.buttonClicked.connect(self._on_radio_group_clicked)
            
            radio_layout.addWidget(radio_btn)
            self.table.setCellWidget(row_index, 0, radio_widget)
            self.table_radios[device_id] = radio_btn

            # Cột 1: ID
            self.table.setItem(row_index, 1, QTableWidgetItem(display_id))
            # Cột 2: Tên NV
            self.table.setItem(row_index, 2, QTableWidgetItem("—"))
            # ⭐ Cột 3: Vàng kiếm được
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

            # ⭐ Cột 4: Checkbox Trị liệu (thay cho ComboBox chế độ)
            healing_widget = QWidget()
            healing_layout = QHBoxLayout(healing_widget)
            healing_layout.setContentsMargins(0, 0, 0, 0)
            healing_layout.setSpacing(0)
            healing_layout.setAlignment(Qt.AlignCenter)

            healing_checkbox = QCheckBox()
            healing_checkbox.setToolTip(
                "✅ Tick → Acc ghé NPC Trị Liệu trước khi về bãi train\n"
                "❌ Bỏ tick → Chạy thẳng về bãi train, không ghé Trị Liệu")
            saved_healing = self.account_healing_states.get(device_id, True)
            healing_checkbox.setChecked(bool(saved_healing))
            healing_checkbox.stateChanged.connect(
                lambda state, dev=device_id: self._on_healing_checkbox_changed(dev, state))
            healing_layout.addWidget(healing_checkbox)
            self.table.setCellWidget(row_index, 4, healing_widget)
            self.table_healing_checkboxes[device_id] = healing_checkbox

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

            # ⭐ MỚI Cột 6: Checkbox Mời Tổ Đội
            team_invite_widget = QWidget()
            team_invite_layout = QHBoxLayout(team_invite_widget)
            team_invite_layout.setContentsMargins(0, 0, 0, 0)
            team_invite_layout.setSpacing(0)
            team_invite_layout.setAlignment(Qt.AlignCenter)

            team_invite_checkbox = QCheckBox()
            team_invite_checkbox.setToolTip(
                "✅ Tick → Tự động mời tổ đội khi train (chỉ khi còn >75s)\n"
                "❌ Bỏ tick → Không mời tổ đội")
            saved_invite = self.account_team_invite.get(device_id, False)
            team_invite_checkbox.setChecked(bool(saved_invite))
            team_invite_checkbox.stateChanged.connect(
                lambda state, dev=device_id: self._on_team_invite_changed(
                    dev, state == Qt.Checked))
            team_invite_layout.addWidget(team_invite_checkbox)
            self.table.setCellWidget(row_index, 6, team_invite_widget)
            self.table_team_invite_checkboxes[device_id] = team_invite_checkbox

            # ⭐ Cột 7: Trạng thái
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
            self.table.setItem(row_index, 7, status_item)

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
            self.table.setCellWidget(row_index, 8, train_action_widget)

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

            action_layout.addStretch()
            self.table.setCellWidget(row_index, 9, action_widget)
            self.table_play_buttons[device_id] = play_btn
            self.table_stop_buttons[device_id] = stop_btn

            # ⭐ CỘT 10: SYNC CHECKBOX
            sync_widget = QWidget()
            sync_layout = QHBoxLayout(sync_widget)
            sync_layout.setContentsMargins(0, 0, 0, 0)
            sync_layout.setAlignment(Qt.AlignCenter)
            
            sync_cb = QCheckBox()
            sync_cb.setProperty("emu_id", device_id)
            sync_cb.stateChanged.connect(self._on_sync_checkbox_changed)
            sync_layout.addWidget(sync_cb)
            self.table.setCellWidget(row_index, 10, sync_widget)
            self.table_sync_checkboxes[device_id] = sync_cb

            # ⭐ CỘT 11: TEAM COMBOBOX
            team_combo = QComboBox()
            team_combo.addItems(["Team 1", "Team 2"])
            team_combo.setStyleSheet("background-color: #141517; color: #fff; border: 1px solid #373a40; padding: 2px;")
            self.table.setCellWidget(row_index, 11, team_combo)
            self.table_team_combos[device_id] = team_combo

            row_index += 1

        self.append_log(timestamp, "INFO",
            f"Đã kết nối {len(filtered_device_ids)} thiết bị LDPlayer qua ADB.")

        # ⭐ Ẩn cột Team nếu số lượng acc <= 6
        if len(filtered_device_ids) <= 6:
            self.table.setColumnHidden(11, True)
        else:
            self.table.setColumnHidden(11, False)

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

        # ⭐ v26.0: Gán Dashboard slot + khởi động arranger
        self.detected_devices = list(filtered_device_ids)  # Lưu lại để xếp khung
        self._assign_dashboard_slots()
        if filtered_device_ids:
            self._start_window_arranger()
            self._set_ld_topmost(True)
            
            # ⭐ FIX 1 & 2: Khởi động Hook ngay khi vừa quét xong (kể cả chưa Play)
            self._start_foreground_hook()
            
            # ⭐ FIX: Force hiện LDPlayer ngay lập tức khi khởi động
            self._is_ld_hidden_by_focus = False
            
            # ⭐ FIX BỔ SUNG: Restore các cửa sổ LDPlayer đang bị thu nhỏ (Iconic) trước khi kéo
            import win32gui
            import win32con
            for emu_id in self.visible_emu_ids:
                hwnd = (self.ld_hwnd_cache.get(emu_id) or self._get_ldplayer_hwnd(emu_id))
                if hwnd and win32gui.IsIconic(hwnd):
                    try:
                        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    except Exception:
                        pass
                        
            self._show_ld_for_focus(force=True)
            
            # ⭐ MỚI: Ép lại 2 lần (sau 500ms và 1500ms) để chờ QSplitter render xong
            QTimer.singleShot(500, lambda: self._show_ld_for_focus(force=True) if self.visible_emu_ids else None)
            QTimer.singleShot(1500, lambda: self._show_ld_for_focus(force=True) if self.visible_emu_ids else None)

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

        # ⭐ v26.0: Cleanup Dashboard
        try:
            self._cleanup_swap_overlays()
            self.main_emu_id = None
            self.sub_emu_ids = []
            self.detected_devices = []  # Reset danh sách đã quét
            if hasattr(self, 'lbl_game_placeholder'):
                self.lbl_game_placeholder.setVisible(True)
        except Exception:
            pass

        # Dọn các worker cũ (BotWorkerThread)
        for device_id in list(self.workers.keys()):
            self.stop_bot(device_id)

        # Reset biến delay khi dừng tất cả
        self._last_worker_start_time = 0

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

        # ⭐ v23.38: P2 LUÔN dùng hard-code @GOTO_2_218_199
        goto_cmd = '@GOTO_2_218_199'

        return {
            'adb_path': adb_path,
            'map_id': 'daily',
            'goto_command': goto_cmd,
            'goto_sell_command': '@GOTO_2_160_160',
            'cycle_minutes': cycle_min,
            'train_map_name': DEFAULT_TRAIN_MAP,
            'train_spot_name': "",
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
            'auto_invite_team': False,
            'auto_healing': self.account_healing_states.get(emu_id, True),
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
    # ⭐ Vô hiệu hóa nút Phóng to / Thu nhỏ
    # ==================================================================
    def _disable_max_min_buttons(self):
        try:
            import win32gui, win32con
            hwnd = int(self.winId())
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            
            # CHỈ gỡ bỏ thuộc tính Maximize. Giữ nguyên Minimize.
            style &= ~win32con.WS_MAXIMIZEBOX
            
            win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, style)
            
            # Ép Windows vẽ lại thanh tiêu đề để nút Maximize bị mờ đi
            win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | 
                                  win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED)
            logging.info("[MainWindow] Đã vô hiệu hóa nút Maximize, giữ nguyên Minimize")
        except Exception as e:
            logging.warning(f"[MainWindow] Lỗi chặn nút Maximize: {e}")

    # ==================================================================
    # ⭐ Tự động cập nhật lại tỷ lệ khi thay đổi kích thước cửa sổ
    # ==================================================================
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_dashboard_splitter'):
            QTimer.singleShot(10, self._apply_splitter_ratio)

    # ==================================================================
    # ⭐ Chặn Double-click & Chặn nhấn giữ kéo thanh tiêu đề (Title Bar)
    # ==================================================================
    def nativeEvent(self, eventType, message):
        if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            import ctypes
            from ctypes import wintypes
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            
            # 1. Chặn double-click thanh tiêu đề (WM_NCLBUTTONDBLCLK)
            if msg.message == 0x00A3:
                return True, 0
                
            # 2. Chặn nhấn giữ chuột trái vào thanh tiêu đề (WM_NCLBUTTONDOWN)
            if msg.message == 0x00A1:
                if msg.wParam == 2: # HTCAPTION (Vùng thanh tiêu đề)
                    return True, 0
                    
            # 3. Chặn lệnh di chuyển cửa sổ (WM_SYSCOMMAND -> SC_MOVE)
            if msg.message == 0x0112:
                if (msg.wParam & 0xFFF0) == 0xF010: # SC_MOVE (Di chuyển)
                    return True, 0
                
        return super().nativeEvent(eventType, message)

    # ==================================================================
    # ⭐ FIX: Bắt sự kiện Tool được Focus (click vào Tool) để hiện lại LDPlayer
    # ==================================================================
    def event(self, event):
        if event.type() == QEvent.WindowActivate:
            # Nếu LD đang bị ẩn do mất focus trước đó -> Hiện lại ngay
            if getattr(self, '_is_ld_hidden_by_focus', False):
                self._show_ld_for_focus()
            else:
                # ⭐ FIX: Khi click vào Tool, đảm bảo LDPlayer luôn nổi lên trên (không bị nền đen che khuất)
                self._set_ld_topmost(True)
        return super().event(event)

    # ==================================================================
    # ⭐ v26.0: CHANGE EVENT — Bắt Minimize / Restore để ẩn/hiện LDPlayer
    # ==================================================================
    def changeEvent(self, event):
        try:
            if event.type() == QEvent.WindowStateChange:
                # ⭐ Nếu bị Right-click Taskbar chọn "Restore" (về dạng cửa sổ nhỏ)
                # hoặc kéo thả -> Ép nó trở lại Maximized ngay lập tức
                if not self.isMinimized() and not self.isMaximized():
                    self.showMaximized()
                    return

                if getattr(self, '_is_handling_event', False):
                    return super().changeEvent(event)
                
                self._is_handling_event = True
                try:
                    current_minimized = self.isMinimized()
                    # ⭐ CHỈ xử lý khi trạng thái THỰC SỰ thay đổi
                    if current_minimized != getattr(self, '_last_minimized_state', False):
                        self._last_minimized_state = current_minimized
                        # ⭐ FIX: 2 dòng if/elif PHẢI nằm TRONG block trên (indent 4 spaces)
                        if current_minimized:
                            self._on_window_minimized()
                            self._is_ld_hidden_by_focus = True
                        elif self.isVisible():
                            self._on_window_restored()
                            self._is_ld_hidden_by_focus = False
                finally:
                    self._is_handling_event = False
        except Exception as e:
            logging.warning(f"[ChangeEvent] Lỗi: {e}")
        super().changeEvent(event)

    def _on_window_minimized(self):
        """
        ⭐ Ẩn HOÀN TOÀN tất cả LDPlayer khỏi Taskbar bằng SW_HIDE.
        Đây chính là cơ chế nút "Ẩn LD" cũ — icon LD sẽ biến mất khỏi Taskbar.
        """
        try:
            import win32gui
            import win32con
        except ImportError:
            return

        logging.info(
            "[Dashboard] 🗕 Tool Minimize → Ẩn HOÀN TOÀN LDPlayer (SW_HIDE)")
        for ov in self.swap_overlays.values():
            try: ov.hide()
            except Exception: pass

        # ⭐ Gỡ TOPMOST để không đè lên app khác
        self._set_ld_topmost(False)

        active_ids = (set(self.auto_workers.keys())
                      | set(getattr(self, 'detected_devices', [])))
        for emu_id in active_ids:
            hwnd = (self.ld_hwnd_cache.get(emu_id)
                    or self._get_ldplayer_hwnd(emu_id))
            if hwnd:
                try:
                    # Nếu đang minimize → restore trước để lấy trạng thái chuẩn
                    if win32gui.IsIconic(hwnd):
                        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    # SW_HIDE = ẩn hoàn toàn, icon biến mất khỏi Taskbar
                    win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
                except Exception:
                    pass

    # (Đã xóa hàm _check_ld_minimized để tránh xung đột trạng thái cửa sổ)
    def _on_window_restored(self):
        """
        ⭐ Hiện lại TẤT CẢ LDPlayer (SW_SHOWNOACTIVATE) + kéo về đúng khung Dashboard.
        """
        if self.isMinimized():
            return
        import time as _t
        now = _t.time()
        if now - getattr(self, '_last_restore_time', 0) < 1.0:
            return
        self._last_restore_time = now

        try:
            import win32gui
            import win32con
        except ImportError:
            return

        logging.info("[Dashboard] 🗖 Tool Restore → Hiện lại TOÀN BỘ LDPlayer")

        self._set_ld_topmost(True)

        # Tính vị trí khung Dashboard
        rects = self._calculate_dashboard_rects()

        active_ids = (set(self.auto_workers.keys())
                      | set(getattr(self, 'detected_devices', [])))
        for emu_id in active_ids:
            hwnd = (self.ld_hwnd_cache.get(emu_id)
                    or self._get_ldplayer_hwnd(emu_id))
            if not hwnd:
                continue
            try:
                # SW_SHOWNOACTIVATE: hiện ra nhưng KHÔNG cướp focus của Tool
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)

                # Kéo về đúng khung dashboard (nếu biết slot)
                if rects is not None:
                    if emu_id == self.main_emu_id:
                        x, y, w, h = rects['main']
                    else:
                        sub_keys = ['sub1', 'sub2', 'sub3']
                        try:
                            idx = self.sub_emu_ids.index(emu_id)
                            x, y, w, h = rects[sub_keys[idx]]
                        except (ValueError, IndexError):
                            continue
                    win32gui.SetWindowPos(
                        hwnd, win32con.HWND_TOPMOST, x, y, w, h,
                        win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE
                        | win32con.SWP_FRAMECHANGED)
            except Exception:
                pass

        # Xóa cache arranger để nó ép lại border ngay
        if self._window_arranger_thread:
            self._window_arranger_thread._original_styles.clear()
            self._window_arranger_thread._original_exstyles.clear()

        QTimer.singleShot(100, self._position_swap_overlays)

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

        # ⭐ v26.0: Stop arranger + cleanup swap overlays
        try:
            self._stop_window_arranger()
            self._cleanup_swap_overlays()
        except Exception:
            pass

        super().closeEvent(event)

    # ==================================================================
    # ⭐ TÍNH NĂNG ĐỒNG BỘ THAO TÁC (SYNC INPUT)
    # ==================================================================
    def _on_sync_master_changed(self, state):
        self.sync_enabled = (state == Qt.Checked)
        
        # Cập nhật lại HWND của Tab Chính
        if self.sync_enabled:
            self.sync_main_hwnd = self.ld_hwnd_cache.get(self.main_emu_id) or self._get_ldplayer_hwnd(self.main_emu_id)
            if not self.sync_main_hwnd:
                self.append_log(time.strftime("%H:%M:%S"), "WARNING", "⚠️ Chưa chọn Tab Chính hoặc không tìm thấy HWND để đồng bộ!")
                self.sync_master_checkbox.setChecked(False)
                return
                
            self.append_log(time.strftime("%H:%M:%S"), "ACTION", f"🖱️ Đã BẬT Đồng Bộ. Tab Chính: {self.main_emu_id}")
            # Gỡ overlay Tab Chính (nếu có)
            self._hide_overlay(self.main_emu_id)
            
            # ⭐ FIX: Khởi động Mouse Hook nếu chưa chạy
            self._start_mouse_hook()
        else:
            self.sync_main_hwnd = None
            self.append_log(time.strftime("%H:%M:%S"), "INFO", "🖱️ Đã TẮT Đồng Bộ")
            # Nếu Tab Chính đang auto thì hiện lại overlay
            if self.main_emu_id in self.auto_workers:
                self._show_overlay(self.main_emu_id)

        self._refresh_table_buttons_for_auto()

    def _on_sync_checkbox_changed(self, state):
        cb = self.sender()
        if not cb: return
        emu_id = cb.property("emu_id")
        if state == Qt.Checked:
            # Nếu acc này đang auto -> cấm tích
            if emu_id in self.auto_workers:
                cb.setChecked(False)
                self.append_log(time.strftime("%H:%M:%S"), "WARNING", f"⛔ Không thể Sync acc {emu_id} vì đang chạy Auto!")
                return
        self._refresh_table_buttons_for_auto()

    def _on_sync_click(self, rel_x, rel_y, client_w, client_h):
        if not self.sync_enabled or not client_w or not client_h:
            return
            
        # Rate limit 5 clicks / 1s (0.2s)
        now = time.time()
        if now - self.sync_last_click_time < 0.2:
            return
        self.sync_last_click_time = now

        # Đổi tọa độ sang chuẩn 1280x720 (ADB)
        tap_x = int(rel_x * 1280 / client_w)
        tap_y = int(rel_y * 720 / client_h)
        
        # Lấy danh sách acc đang sync
        sync_accs = []
        for emu_id, cb in self.table_sync_checkboxes.items():
            if cb.isChecked() and emu_id != self.main_emu_id:
                sync_accs.append(emu_id)

        if not sync_accs:
            return # Không có acc nào được tích Sync

        # Log để kiểm tra xem Tool có nhận được tín hiệu click không
        logging.info(f"[Sync] 🖱️ Click ({tap_x}, {tap_y}) → Gửi tới {len(sync_accs)} acc")
        
        # Xếp hàng gửi lệnh ADB với delay 0.2s mỗi acc
        for i, emu_id in enumerate(sync_accs):
            delay_ms = int((i + 1) * 200) # 200ms, 400ms, 600ms...
            QTimer.singleShot(delay_ms, lambda eid=emu_id, x=tap_x, y=tap_y: self.adb.tap_720p(eid, x, y))

    def _refresh_table_buttons_for_auto(self, active_emulator_id=None):
        running_ids = set(self.auto_workers.keys())

        for emu_id, btn in self.table_play_buttons.items():
            try:
                if emu_id in running_ids:
                    btn.setEnabled(False)
                    btn.setStyleSheet(self.PLAY_DISABLED_STYLE)
                else:
                    # Nếu bật sync và acc này đang tích Sync -> Khóa Play
                    is_sync = self.table_sync_checkboxes.get(emu_id, QCheckBox()).isChecked()
                    if self.sync_enabled and (is_sync or emu_id == self.main_emu_id):
                        btn.setEnabled(False)
                        btn.setStyleSheet(self.PLAY_DISABLED_STYLE)
                    else:
                        btn.setEnabled(True)
                        btn.setStyleSheet(self.PLAY_ENABLED_STYLE)
            except Exception:
                pass
        
        # Đồng bộ checkbox: Acc nào đang Auto thì Disable Sync
        for emu_id, cb in self.table_sync_checkboxes.items():
            if emu_id in running_ids:
                cb.setChecked(False)
                cb.setEnabled(False)
            else:
                cb.setEnabled(True)
                
            # Acc Main thì luôn Disable Sync (vì nó là nguồn phát)
            if emu_id == self.main_emu_id:
                cb.setChecked(False)
                cb.setEnabled(False)

        # Đồng bộ Radio
        self._sync_radio_buttons()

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

        # (Giữ nguyên phần còn lại của hàm _refresh_table_buttons_for_auto)
        for emu_id, btn in self.table_pause_buttons.items():
            try:
                is_main = (emu_id == self.main_emu_id)
                is_running = (emu_id in running_ids)
                is_selling = self.account_is_selling.get(emu_id, False)
                is_training = self.account_train_states.get(emu_id, False)
                worker = self.auto_workers.get(emu_id)
                is_paused = worker.is_paused if worker else False

                if is_running and is_main and not is_selling and is_training:
                    btn.setEnabled(True)
                    if is_paused:
                        btn.setText("▶")
                        btn.setStyleSheet(self.PLAY_ENABLED_STYLE + " padding: 0px; text-align: center;")
                    else:
                        btn.setText("II")
                        btn.setStyleSheet("background-color: #F59E0B; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
                else:
                    btn.setEnabled(False)
                    btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            except Exception:
                pass

        for emu_id, btn in self.table_sell_buttons.items():
            try:
                is_main = (emu_id == self.main_emu_id)
                is_running = (emu_id in running_ids)
                is_selling = self.account_is_selling.get(emu_id, False)
                is_training = self.account_train_states.get(emu_id, False)
                worker = self.auto_workers.get(emu_id)
                is_paused = worker.is_paused if worker else False
                
                if is_running and is_main and not is_paused and not is_selling and is_training:
                    btn.setEnabled(True)
                    btn.setStyleSheet("background-color: #EF4444; color: white; border-radius: 4px; font-weight: bold; font-size: 14px; padding: 0px; text-align: center;")
                else:
                    btn.setEnabled(False)
                    btn.setStyleSheet(self.DISABLED_BTN_STYLE + " padding: 0px; text-align: center;")
            except Exception:
                pass

        for emu_id, spin in self.table_cycle_spins.items():
            try:
                is_main = (emu_id == self.main_emu_id)
                is_running = (emu_id in running_ids)
                if is_main and not is_running:
                    spin.setEnabled(True)
                else:
                    spin.setEnabled(False)
            except Exception:
                pass

        QApplication.processEvents()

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