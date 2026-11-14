"""
pc_bot.py — Luồng chạy bot bản PC, đầy đủ chức năng như bản LDPlayer.

Mỗi PCAutoThread gắn với 1 cửa sổ game (hwnd) và chạy các phase dùng chung
với bản LD qua TeamManager (client_mode='PC_OFFICIAL'), với adapter chụp/
tap riêng (pc_capture.PCCaptureAdapter).

Chuỗi đầy đủ (mode 'full' — mode duy nhất của tool PC):
  P1 (Tạo quân đoàn) → P2 (chat @GOTO + lưu bãi train) → bật auto
  → countdown N phút → P3 (về Đại Lý) → P4 (bán đồ + về bãi) → lặp vô hạn.
P6 (Trọng Thương) bật suốt chuỗi; P5 (Chú ý) chỉ bật lúc di chuyển về bãi
trong P4; mất kết nối được quét chung với P6.
Acc CHƯA bấm Play được IdleGuardThread canh P5/P6 để hồi sinh tại chỗ.
"""

import os
import time
import logging
import threading

from PyQt5.QtCore import QThread, pyqtSignal

import team_manager as TM
from team_manager import (
    TeamManager, set_current_emu, reset_global_stop, is_global_stop,
    is_hijacked, is_disconnected, clear_disconnect, set_disconnect,
    set_hijack, clear_hijack, set_p6_detected, is_p6_detected,
    clear_p6_detected, acquire_p4_turn, release_p4_turn,
    has_train_spot, set_train_spot, get_train_spot,
    resolve_map_id,
    CHAT_INPUT_WAIT, CHAT_PASTE_SETTLE, STEP_DELAY,
)
from config import (
    DEFAULT_CYCLE_MINUTES, MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES,
    make_goto_cmd,
)
from pc_capture import PCCaptureAdapter, emu_id_for_hwnd
from pc_controller import controller_for_hwnd

CLIENT_MODE = "PC_OFFICIAL"


class _HijackNow(BaseException):
    """Báo hiệu P6 (Trọng Thương) chen ngang — bỏ phase hiện tại an toàn.

    `_sleep()` raise khi cờ hijack bật lên; vòng lặp chính bắt lấy để chạy
    hồi sinh rồi đi tiếp chu kỳ, thay vì kết thúc luồng auto (lỗi cũ khiến
    nhân vật chết mà tool không hồi sinh được).

    Kế thừa BaseException (không phải Exception) để các khối
    `except Exception` rải rác trong phase không nuốt mất tín hiệu này.
    """

# Toạ độ 720p dùng chung (giống bản LD)
AUTO_MENU_COORD = (1078, 119)
AUTO_FIGHT_COORD = (901, 115)
TEAM_TAB_COORD = (128, 220)
CREATE_TEAM_COORD = (116, 333)
DISCONNECT_OK_COORD = (569, 447)


# ============================================================
# SCANNER P5 / P6 / DISCONNECT (giống Phase56ScannerThread bản LD)
# ============================================================
class PCScannerThread(QThread):
    log = pyqtSignal(str, str, str)     # time, level, msg

    def __init__(self, adapter, emu_id, loop_interval=4.0,
                 scan_p5=True, scan_p6=True, hwnd=None, parent=None):
        super().__init__(parent)
        self.adapter = adapter
        self.emu_id = emu_id
        self.hwnd = hwnd
        self.loop_interval = loop_interval
        self.scan_p5 = scan_p5
        self.scan_p6 = scan_p6
        self.is_running = True
        self.is_paused = False
        self.p5_count = 0
        self.p6_count = 0

    def _emit(self, msg, level="INFO"):
        self.log.emit(time.strftime("%H:%M:%S"), level, msg)

    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running or is_global_stop(self.emu_id):
                return False
            time.sleep(0.2)
        return True

    def run(self):
        set_current_emu(self.emu_id)
        # ⭐ Bắt buộc truyền hwnd: click P5/P6 phải nhắm đúng cửa sổ game
        tm = TeamManager(adb_ctrl=self.adapter, hwnd=self.hwnd)
        self._emit(f"[Scanner] Bật quét P5/P6 mỗi {self.loop_interval:.0f}s")
        attempt = 0
        while self.is_running and not is_global_stop(self.emu_id):
            if self.is_paused:
                time.sleep(0.3)
                continue
            attempt += 1
            frame = self.adapter.screencap(self.emu_id)
            if frame is None:
                if not self._sleep(self.loop_interval):
                    break
                continue

            info6 = None
            if self.scan_p6:
                try:
                    info6 = tm.detect_phase_6_popup(frame)
                except Exception as e:
                    self._emit(f"[Scanner] Lỗi detect P6: {e}", "WARNING")
            if self.scan_p6 and info6 and info6.get('detected', False):
                # ⭐ Tự lành: cờ p6_detected có thể còn sót từ lần chạy trước
                # (luồng cũ chết giữa P6) → hijack=False nghĩa là chưa ai
                # nhận xử lý, phải set lại mới hồi sinh được.
                if (not is_p6_detected(self.emu_id)
                        or not is_hijacked(self.emu_id)):
                    if not is_p6_detected(self.emu_id):
                        self.p6_count += 1
                        self._emit(
                            f"[Scanner] PHÁT HIỆN TRỌNG THƯƠNG — chờ main "
                            f"xử lý (tổng {self.p6_count})", "ACTION")
                    set_p6_detected(self.emu_id)
                    set_hijack(self.emu_id)
                if not self._sleep(2.0):
                    break
                continue

            info5 = None
            if self.scan_p5:
                try:
                    info5 = tm.detect_phase_5_popup(frame)
                except Exception as e:
                    self._emit(f"[Scanner] Lỗi detect P5: {e}", "WARNING")
            if self.scan_p5 and info5 and info5.get('detected', False):
                self.p5_count += 1
                self._emit(f"[Scanner] CHÚ Ý → Xác nhận (tổng {self.p5_count})",
                           "ACTION")
                try:
                    tm.handle_phase_5_once(
                        client_mode=CLIENT_MODE, emu_id=self.emu_id,
                        frame_bgr=frame)
                except Exception as e:
                    self._emit(f"[Scanner] Lỗi P5: {e}", "ERROR")
                if not self._sleep(1.0):
                    break
                continue

            try:
                disc = tm.detect_disconnect_popup(frame)
                if disc.get('detected', False):
                    self._emit("[Scanner] MẤT KẾT NỐI MÁY CHỦ!", "ERROR")
                    set_disconnect(self.emu_id)
                    tm._tap_at_720p(DISCONNECT_OK_COORD[0],
                                    DISCONNECT_OK_COORD[1],
                                    CLIENT_MODE, self.emu_id)
                    if not self._sleep(2.0):
                        break
                    continue
            except Exception as e:
                self._emit(f"[Scanner] Lỗi check Disconnect: {e}", "WARNING")

            if not self._sleep(self.loop_interval):
                break

        self._emit(f"[Scanner] Dừng — P5 xử lý {self.p5_count}, "
                   f"P6 xử lý {self.p6_count}", "WARNING")

    def stop(self):
        self.is_running = False


# ============================================================
# GUARD P5 / P6 cho acc CHƯA bấm Play
# ============================================================
class IdleGuardThread(QThread):
    """Canh P6 (Trọng Thương) / P5 (Chú ý) / mất kết nối cho cửa sổ game
    KHÔNG chạy luồng auto.

    Tab chưa nhấn ▶ vẫn có thể chết; không có luồng chính để hijack nên
    guard xử lý tại chỗ: hồi sinh (P6), bấm Xác nhận (P5), bấm OK (mất kết
    nối). GUI tự dừng guard khi acc đó bắt đầu chạy bot (callback busy).
    """
    log = pyqtSignal(str, str, str)

    def __init__(self, hwnd, loop_interval=5.0, is_busy_fn=None,
                 parent=None):
        super().__init__(parent)
        self.hwnd = hwnd
        self.emu_id = emu_id_for_hwnd(hwnd)
        self.loop_interval = loop_interval
        self.is_busy_fn = is_busy_fn
        self.adapter = PCCaptureAdapter(hwnd)
        self.is_running = True
        self.p5_count = 0
        self.p6_count = 0

    def _emit(self, msg, level="INFO"):
        self.log.emit(time.strftime("%H:%M:%S"), level,
                      f"[Guard 0x{self.hwnd:X}] {msg}")

    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running:
                return False
            time.sleep(0.2)
        return True

    def _busy(self):
        try:
            return bool(self.is_busy_fn and self.is_busy_fn())
        except Exception:
            return True

    def run(self):
        set_current_emu(self.emu_id)
        # Xoá cờ cũ (nếu luồng auto trước kết thúc giữa lúc hijack P6) —
        # không có cờ này P5 sẽ bị _tap_at_720p bỏ qua vĩnh viễn.
        reset_global_stop(self.emu_id)
        clear_hijack(self.emu_id)
        clear_p6_detected(self.emu_id)
        tm = TeamManager(adb_ctrl=self.adapter, hwnd=self.hwnd)
        self._emit("Bật canh Trọng Thương / Chú ý (acc chưa chạy auto)")
        while self.is_running:
            if self._busy():
                if not self._sleep(1.0):
                    break
                continue

            # ⭐ Acc vừa dừng auto: cờ hijack/p6 do luồng bot để lại sẽ
            # khiến _tap_at_720p bỏ qua click → guard dọn trước khi canh.
            clear_hijack(self.emu_id)
            clear_p6_detected(self.emu_id)
            reset_global_stop(self.emu_id)

            frame = self.adapter.screencap(self.emu_id)
            if frame is None:
                if not self._sleep(self.loop_interval):
                    break
                continue

            # P6 trước — ưu tiên hồi sinh
            try:
                info6 = tm.detect_phase_6_popup(frame)
            except Exception as e:
                self._emit(f"Lỗi detect P6: {e}", "WARNING")
                info6 = None
            if info6 and info6.get('detected', False):
                if self._busy():
                    continue
                self.p6_count += 1
                self._emit(f"TRỌNG THƯƠNG → hồi sinh "
                           f"(tổng {self.p6_count})", "ACTION")
                try:
                    tm.handle_phase_6_once(
                        client_mode=CLIENT_MODE, emu_id=self.emu_id,
                        frame_bgr=frame, stop_after_revive=True,
                        skip_hijack_mgmt=True)
                except Exception as e:
                    self._emit(f"Lỗi P6: {e}", "ERROR")
                if not self._sleep(8.0):
                    break
                continue

            # P5
            try:
                info5 = tm.detect_phase_5_popup(frame)
            except Exception as e:
                self._emit(f"Lỗi detect P5: {e}", "WARNING")
                info5 = None
            if info5 and info5.get('detected', False):
                self.p5_count += 1
                self._emit(f"CHÚ Ý → Xác nhận (tổng {self.p5_count})",
                           "ACTION")
                try:
                    tm.handle_phase_5_once(
                        client_mode=CLIENT_MODE, emu_id=self.emu_id,
                        frame_bgr=frame)
                except Exception as e:
                    self._emit(f"Lỗi P5: {e}", "ERROR")
                if not self._sleep(3.0):
                    break
                continue

            # Mất kết nối
            try:
                disc = tm.detect_disconnect_popup(frame)
                if disc.get('detected', False):
                    self._emit("MẤT KẾT NỐI MÁY CHỦ → OK", "ERROR")
                    set_disconnect(self.emu_id)
                    tm._tap_at_720p(DISCONNECT_OK_COORD[0],
                                    DISCONNECT_OK_COORD[1],
                                    CLIENT_MODE, self.emu_id)
                    if not self._sleep(8.0):
                        break
                    continue
            except Exception as e:
                self._emit(f"Lỗi check Disconnect: {e}", "WARNING")

            if not self._sleep(self.loop_interval):
                break

    def stop(self):
        self.is_running = False


# ============================================================
# AUTO RUNNER 1 CỬA SỔ
# ============================================================
class PCAutoThread(QThread):
    log = pyqtSignal(str, str, str)          # time, level, msg
    phase_changed = pyqtSignal(str)
    user_log = pyqtSignal(str, str, bool)    # time, msg, is_step
    finished_ok = pyqtSignal(str)            # emu_id
    countdown = pyqtSignal(str, str, str)    # emu, elapsed, total
    money_earned = pyqtSignal(str, int)
    money_sum = pyqtSignal(str, int, int, list)
    train_state = pyqtSignal(str, bool)
    gold_update = pyqtSignal(str, int)
    char_info = pyqtSignal(str, dict)
    request_activate = pyqtSignal(str)       # emu — GUI đưa cửa sổ lên trên
    p4_turn = pyqtSignal(str, bool)          # emu, acquired

    MODE_FULL = "full"
    MODE_P1 = "p1"
    MODE_P2 = "p2"
    MODE_TRAIN = "train"
    MODE_SELL = "sell"

    def __init__(self, hwnd, config, mode="full", parent=None):
        super().__init__(parent)
        self.hwnd = hwnd
        self.emu_id = emu_id_for_hwnd(hwnd)
        self.config = dict(config or {})
        self.mode = mode
        self.adapter = PCCaptureAdapter(hwnd)
        self.tm = TeamManager(adb_ctrl=self.adapter, hwnd=hwnd)
        self.is_running = True
        self.is_paused = False
        self.force_sell = False
        self.resume_pending = False
        self.force_restart = False
        self.money_deltas = []
        self.last_known_gold = None
        self._saved_elapsed = 0
        self._skip_next_p2 = False
        self._force_sell_now = False
        self._step_count = 0
        self._scanner = None
        self._scanner_lock = threading.Lock()
        self._last_frame = None
        self._resume_after_pause = False

    # ---------------------------------------------------------
    # TIỆN ÍCH
    # ---------------------------------------------------------
    def _log(self, msg, level="INFO"):
        logging.log(getattr(logging, level, logging.INFO), msg)
        self.log.emit(time.strftime("%H:%M:%S"), level, msg)

    def _user_info(self, msg):
        self.user_log.emit(time.strftime("%H:%M:%S"), msg, False)

    def _user_step(self, msg, detail=""):
        self._step_count += 1
        text = f"🔄 Bước {self._step_count}: {msg}"
        if detail:
            text += f" → {detail}"
        self.user_log.emit(time.strftime("%H:%M:%S"), text, True)

    @staticmethod
    def _fmt(sec):
        sec = int(max(0, sec))
        return f"{sec // 60:02d}:{sec % 60:02d}"

    def _capture(self):
        frame = self.adapter.screencap(self.emu_id)
        if frame is not None:
            self._last_frame = frame
        return frame

    def _should_stop(self):
        return (not self.is_running) or is_global_stop(self.emu_id)

    def _pump_pause(self):
        return self.is_paused

    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self._should_stop():
                return False
            if is_hijacked(self.emu_id):
                raise _HijackNow()
            if self.is_paused:
                pause_start = time.time()
                while self.is_paused:
                    if self._should_stop():
                        return False
                    time.sleep(0.3)
                end += time.time() - pause_start
            time.sleep(0.1)
        return True

    def _sleep_or_hijack(self, seconds):
        try:
            return True if self._sleep(seconds) else False
        except _HijackNow:
            h = self._handle_hijack()
            if h is False:
                return False
            if h == "DISCONNECTED":
                return "DISCONNECTED"
            return "SKIP"

    # ---------------------------------------------------------
    # ĐIỀU KHIỂN TỪ GUI
    # ---------------------------------------------------------
    def stop(self):
        self.is_running = False
        TM.set_global_stop(True, self.emu_id)
        self._stop_scanner()

    def pause(self):
        # Giống bản LD: tạm dừng → tắt scanner để nhường quyền thao tác tay
        self.is_paused = True
        self._stop_scanner()

    def resume(self):
        self._resume_after_pause = True
        self.is_paused = False
        # Giống bản LD: chạy lại → bật P6 để tiếp tục canh Trọng Thương
        self._start_scanner(p5=False, p6=True)

    def sell_now(self):
        self.force_sell = True
        self.is_paused = False

    # ---------------------------------------------------------
    # SCANNER
    # ---------------------------------------------------------
    def _start_scanner(self, p5=True, p6=True):
        # Gọi được từ cả luồng bot lẫn GUI (pause/resume) → cần khoá
        with self._scanner_lock:
            if self._scanner is not None:
                self._scanner.scan_p5 = p5
                self._scanner.scan_p6 = p6
                return
            n_acc = self.config.get('running_acc_count', 1)
            interval = 4.0 if n_acc <= 5 else (6.0 if n_acc < 8 else 8.0)
            # ⭐ Scanner mới = chưa ai nhận xử lý → xoá cờ hijack/p6 cũ,
            # tránh trường hợp cờ kẹt khiến lần phát hiện sau bị bỏ qua.
            clear_hijack(self.emu_id)
            clear_p6_detected(self.emu_id)
            self._scanner = PCScannerThread(self.adapter, self.emu_id,
                                            loop_interval=interval,
                                            scan_p5=p5, scan_p6=p6,
                                            hwnd=self.hwnd)
            self._scanner.log.connect(
                lambda t, lv, m: self.log.emit(t, lv, f"[P56] {m}"))
            self._scanner.start()

    def _stop_scanner(self):
        with self._scanner_lock:
            if self._scanner is not None:
                self._scanner.stop()
                if not self._scanner.wait(1500):
                    self._scanner.terminate()
                    self._scanner.wait(500)
                self._scanner = None

    # ---------------------------------------------------------
    # RUN
    # ---------------------------------------------------------
    def run(self):
        set_current_emu(self.emu_id)
        reset_global_stop(self.emu_id)
        # ⭐ Xoá cờ sót từ lần chạy trước: nếu luồng cũ chết giữa P6 thì
        # p6_detected/hijack vẫn bật → scanner thấy popup mà không re-arm,
        # _tap_at_720p cũng bỏ qua click → nhân vật chết không hồi sinh.
        clear_hijack(self.emu_id)
        clear_p6_detected(self.emu_id)
        clear_disconnect(self.emu_id)
        if self.mode == self.MODE_FULL:
            # Play mới = bắt đầu lại từ vị trí hiện tại: xoá bãi train của
            # lần chạy trước, P2 chu kỳ 1 sẽ đọc lại HUD (tránh paste lại
            # @GOTO cũ, kể cả toạ độ thành đã lỡ lưu).
            TM.clear_train_spot(self.emu_id)
        self.is_running = True
        self.request_activate.emit(self.emu_id)
        ctrl = controller_for_hwnd(self.hwnd)
        ctrl.allow_screen_fallback = False

        self._log(f"▶ BẮT ĐẦU [{self.mode}] — {self.emu_id} "
                  f"(hwnd=0x{self.hwnd:X}, 1280x720 tuyệt đối)", "ACTION")

        try:
            # Đọc tên nhân vật + vàng ban đầu
            frame = self._capture()
            if frame is not None:
                self._read_char_info(frame)

            # ⭐ Giống bản LD: P6 bật suốt chuỗi (train + P2), P5 chỉ bật
            # lúc di chuyển (callback trong P4) — xem _run_classic_mode.
            self._start_scanner(p5=False, p6=True)

            if self.mode == self.MODE_P1:
                self._run_phase_1()
            elif self.mode == self.MODE_P2:
                self._run_phase_2()
            elif self.mode == self.MODE_TRAIN:
                while not self._should_stop():
                    try:
                        self._turn_on_auto()
                        self._countdown()
                        break
                    except _HijackNow:
                        if self._should_stop():
                            break
                        if self._handle_hijack() is False:
                            break
                        self._log("⚡ Hồi sinh xong — bật lại auto train")
                        self._start_scanner(p5=False, p6=True)
            elif self.mode == self.MODE_SELL:
                self._run_phase_3_and_4()
            else:
                self._run_classic_mode()
        except _HijackNow:
            # Hijack lọt ra tới đây (mode không tự xử lý) → vẫn phải hồi sinh
            if not self._should_stop():
                self._log("⚡ Trọng Thương chen ngang — hồi sinh", "WARNING")
                try:
                    self._handle_hijack()
                except _HijackNow:
                    pass
                except Exception as e:
                    self._log(f"❌ Lỗi xử lý P6: {e}", "ERROR")
        except Exception as e:
            logging.exception("Lỗi luồng auto PC")
            self._log(f"❌ Lỗi luồng auto: {e}", "ERROR")
        finally:
            try:
                self._stop_scanner()
            except Exception:
                pass
            reset_global_stop(self.emu_id)
            self.train_state.emit(self.emu_id, False)
            self._emit_money_summary()
            self._log("⏹ Kết thúc luồng auto", "WARNING")
            self.finished_ok.emit(self.emu_id)

    def _read_char_info(self, frame=None):
        if frame is None:
            frame = self._last_frame
        if frame is None:
            return
        info = {}
        try:
            name = self.tm.read_char_name(frame_bgr=frame)
            if name:
                info['name'] = name
        except Exception as e:
            logging.debug(f"[CharInfo] đọc tên lỗi: {e}")
        try:
            gold = self.tm.read_money(frame_bgr=frame)
            if gold is not None:
                info['gold'] = int(gold)
                self.last_known_gold = int(gold)
                self.gold_update.emit(self.emu_id, int(gold))
        except Exception as e:
            logging.debug(f"[CharInfo] đọc vàng lỗi: {e}")
        if info:
            self.char_info.emit(self.emu_id, info)

    def _emit_money_summary(self):
        total = sum(self.money_deltas)
        self.money_sum.emit(self.emu_id, total, len(self.money_deltas),
                            list(self.money_deltas))

    # ---------------------------------------------------------
    # MODE FULL (TẠI BÃI) — giống AutoRunnerThread.run
    # ---------------------------------------------------------
    def _run_classic_mode(self):
        self._log("▶ CHUỖI AUTO VÔ HẠN — MODE TẠI BÃI")
        first_cycle = True
        loop = 0
        while not self._should_stop():
            loop += 1
            self._step_count = 0
            self._log(f"🔁 ===== VÒNG LẶP #{loop} =====", "ACTION")
            self._user_info(f"🔁 ═══ Bắt đầu chu kỳ #{loop} ═══")
            # ⭐ Giống bản LD: đầu chu kỳ bật P6 (train + P2 về Đại Lý)
            self._start_scanner(p5=False, p6=True)

            try:
                if first_cycle:
                    self._user_step("Tạo Quân Đoàn")
                    if self._run_phase_1() is False:
                        break
                    self._user_step("Gửi @GOTO + lưu bãi train")
                    if self._run_phase_2() is False:
                        break
                    if not self._force_sell_now:
                        if not self._turn_on_auto():
                            break
                    first_cycle = False
                else:
                    if not self._turn_on_auto():
                        break
                    if self.force_restart:
                        self.force_restart = False
                        self._log("🔄 Chạy lại P1 để đồng bộ trạng thái",
                                  "ACTION")
                        if self._run_phase_1() is False:
                            break
                    if self._skip_next_p2:
                        self._skip_next_p2 = False
                        self._log("⏭️ Skip P2 (vừa chạy lúc resume)")
                    else:
                        self._user_step("Gửi @GOTO về Đại Lý")
                        if self._run_phase_2() is False:
                            break

                if self._force_sell_now:
                    if self._force_sell_cycle():
                        break
                    continue

                r = self._countdown()
                if r is False:
                    break
                if r == "SKIP":
                    if not self._sleep_or_hijack(2.0):
                        break
                    continue
                if r == "RESUME":
                    # Resume = chọn bãi train MỚI → P2 phải chạy kiểu chu kỳ 1
                    # (đọc HUD + lưu train_spot mới), và chỉ chạy đúng 1 lần.
                    self._log("▶ RESUME — P1 → P2 (lấy bãi train mới) rồi "
                              "cày tiếp", "ACTION")
                    if self._run_phase_1() is False:
                        break
                    if self._run_phase_2(force_first_cycle=True) is False:
                        break
                    self._skip_next_p2 = True
                    continue

                if not self._acquire_turn():
                    break
                try:
                    healing = bool(self.config.get('auto_healing', False))
                    self._user_step("Về Đại Lý")
                    if self._run_phase_3() is False:
                        break
                    if not self._sleep_or_hijack(2.0):
                        break
                    self._user_step("Bán đồ tại Đại Lý")
                    if self._run_phase_4(healing_snapshot=healing) is False:
                        break
                    if not self._sleep_or_hijack(2.0):
                        break
                finally:
                    self._release_turn()
            except _HijackNow:
                loop -= 1
                if self._should_stop():
                    break
                if self._handle_hijack() is False:
                    break
                self._user_info("⚡ Trọng Thương xong — chạy lại chu kỳ")
                continue


    # ---------------------------------------------------------
    # P4 TURN LOCK
    # ---------------------------------------------------------
    def _acquire_turn(self):
        if not acquire_p4_turn(self.emu_id, self._should_stop):
            return False
        self.p4_turn.emit(self.emu_id, True)
        self._user_info("🎫 Đã đến lượt bán đồ")
        return True

    def _release_turn(self):
        release_p4_turn(self.emu_id)
        self.p4_turn.emit(self.emu_id, False)
        self._user_info("🏁 Đã bán xong — nhường lượt cho acc khác")

    def _force_sell_cycle(self):
        """Không có bãi train (đang ở thành) → ép về bán đồ ngay.

        Bán bằng chính luồng P4 (nút mở shop bán 790,155) thay vì gửi
        @GOTO thành rồi cày trong thành. Trả về True nếu phải dừng luồng
        (bán xong vẫn không xác định được bãi train).
        """
        self._force_sell_now = False
        self._log("🛒 Ép về bán đồ — chưa có bãi train", "ACTION")
        self._user_step("Ép về bán đồ tại Đại Lý")
        if not self._acquire_turn():
            return True
        try:
            if not self._sleep_or_hijack(2.0):
                return True
            # Vẫn chạy P3 (về Đại Lý + P4 short tới NPC bán) như một chu kỳ
            # thường, chỉ bỏ countdown — nếu không, P4 click toạ độ cố định
            # khi nhân vật còn đang chạy sẽ bấm sai chỗ.
            self._user_step("Về Đại Lý")
            if self._run_phase_3() is False:
                return True
            if not self._sleep_or_hijack(2.0):
                return True
            self._run_phase_4(
                healing_snapshot=bool(self.config.get('auto_healing', False)))
        finally:
            self._release_turn()
        if not has_train_spot(self.emu_id):
            return True
        return False

    # ---------------------------------------------------------
    # PHASE 1
    # ---------------------------------------------------------
    def _run_phase_1(self):
        self.phase_changed.emit("PHASE_1")
        self._log("🚀 P1 — Đội Ngũ → Quân Đoàn → Xác nhận → [X]")
        self._user_step("Tạo Quân Đoàn")
        frame = self._capture()
        if frame is None:
            self._log("⚠️ Không chụp được màn hình — bỏ qua P1", "WARNING")
            return True
        step = 0.7
        try:
            panel_open = self.tm.is_quan_doan_panel_open(frame)
            if panel_open is False:
                self._user_step("Mở rộng panel trái")
                self._log("📂 Panel trái đang thu gọn — bấm nút mở rộng",
                          "ACTION")
                self.tm.click_panel_expand(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
                new_frame = self._capture()
                if new_frame is not None:
                    frame = new_frame
                if self.tm.is_quan_doan_panel_open(frame) is False:
                    self._log("⚠️ Bấm mở rộng nhưng panel vẫn thu gọn",
                              "WARNING")
            elif panel_open is None:
                self._log("⚠️ Không nhận diện được panel trái đang mở hay "
                          "thu gọn — giữ nguyên", "WARNING")
            cur = self.tm.detect_active_tab(frame)
            if cur != 'DOI_NGU':
                self.tm.click_tab_doi_ngu(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
            else:
                self._log("✅ Đã ở tab Đội Ngũ")
            if not self._sleep(step):
                return False
            self.tm.click_diamond_quan_doan(CLIENT_MODE, self.emu_id, frame)
            if not self._sleep(step):
                return False
            self.tm.click_xac_nhan_chu_nhan(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            self.tm.click_close_x_quan_doan(CLIENT_MODE, self.emu_id)
            self._log("✔ P1 hoàn tất")
            return True
        except Exception as e:
            self._log(f"❌ P1 lỗi: {e}", "ERROR")
            return True

    # ---------------------------------------------------------
    # PHASE 2 (12 bước chu kỳ 1 / 11 bước chu kỳ sau)
    # ---------------------------------------------------------
    def _pc_open_chat_for_spot(self, send_spot=True):
        """PC: đóng popup cũ → mở popup → (tuỳ chọn) bấm máy bay.

        Máy bay tự điền @GOTO vị trí hiện tại vào ô nhập nên KHÔNG cần
        Ctrl+A/C nữa — chỉ bấm Gửi ở bước sau. Toạ độ lưu train_spot lấy
        từ HUD (ổn định hơn clipboard và không cướp focus).

        send_spot=False khi HUD không phải bãi train (đang ở thành): bỏ
        bước máy bay để không gửi toạ độ thành vào chat như lệnh bãi.

        Popup chat phải bắt đầu ở trạng thái ĐÓNG, nếu không nút 3 chấm sẽ
        làm đổi bố cục và cả chuỗi click sau đó lệch hết.
        """
        tm = self.tm
        tm.ensure_chat_popup_closed(CLIENT_MODE, self.emu_id)
        steps = [(tm.click_chat_3_dots, 1.0),
                 (tm.click_chat_dropdown, 1.0),
                 (tm.click_chat_dropdown_detail_quandoan, 1.0)]
        if send_spot:
            steps.append((tm.click_chat_click_airplane, 1.2))
        for fn, wait in steps:
            fn(CLIENT_MODE, self.emu_id)
            if not self._sleep(wait):
                return False
        return True

    def _pc_read_hud_spot(self, tries=3):
        """Đọc tên map + toạ độ đang đứng trên HUD → '@GOTO_<id>_<x>_<y>'.

        Không dùng clipboard: Ctrl+C buộc phải đưa cửa sổ game lên trước
        (cướp focus khi người dùng alt-tab). HUD chụp bằng PrintWindow nên
        đọc được cả khi cửa sổ bị ẩn.
        """
        tm = self.tm
        self._hud_spot_city = False
        for attempt in range(max(1, tries)):
            if self._should_stop():
                return None
            frame = self._capture()
            if frame is not None:
                loc = tm._read_current_location_2line(frame)
                if loc and loc.get('x', -1) >= 0 and loc.get('y', -1) >= 0:
                    # ⚠️ Tên map lấy từ chat/cache là toạ độ ĐÍCH đã gửi,
                    # không phải vị trí đang đứng → ghép với toạ độ HUD sẽ
                    # tạo ra @GOTO sai (bug: lưu @GOTO_2_135_119 khi đang
                    # train Miêu Cương).
                    if loc.get('name_source', 'hud') != 'hud':
                        self._log(
                            f"⚠️ Tên map đọc từ chat/cache "
                            f"('{loc.get('map_name')}') — không dùng để lưu "
                            f"bãi train (lần {attempt + 1}/{tries})", "WARNING")
                    else:
                        map_id = resolve_map_id(loc.get('map_norm'))
                        if map_id is not None:
                            if TM.is_city_map_id(map_id):
                                self._hud_spot_city = True
                                self._log(
                                    f"⚠️ '{loc.get('map_name')}' là thành — "
                                    "không lưu làm bãi train", "WARNING")
                                return None
                            cmd = make_goto_cmd(map_id, loc['x'], loc['y'])
                            self._log(f"📍 HUD hiện tại: {loc.get('map_name')} "
                                      f"({loc.get('x')}, {loc.get('y')}) → {cmd}")
                            return cmd
                        self._log(
                            f"⚠️ Không nhận ra map '{loc.get('map_name')}' "
                            f"(lần {attempt + 1}/{tries})", "WARNING")
            if not self._sleep(1.0):
                return None
        return None

    def _run_phase_2(self, force_first_cycle=False):
        self.phase_changed.emit("PHASE_2")
        step = 0.7
        goto_text = self.config.get('goto_command') or '@GOTO_2_218_199'
        tm = self.tm
        try:
            if force_first_cycle or not has_train_spot(self.emu_id):
                if force_first_cycle:
                    self._log("🚀 P2 (resume) — lấy lại bãi train MỚI "
                              "(HUD → máy bay)")
                else:
                    self._log("🚀 P2 chu kỳ 1 — lấy train_spot từ HUD")
                self._user_step("Lưu bãi train + gửi @GOTO về Đại Lý")

                train_cmd = None
                plane_filled = False   # máy bay đã điền @GOTO vào ô nhập
                if CLIENT_MODE == 'PC_OFFICIAL':
                    # 1) Đọc HUD TRƯỚC (ngầm, không cướp focus): đọc được
                    #    tên map + toạ độ thì không cần máy bay/clipboard.
                    train_cmd = self._pc_read_hud_spot()
                    hud_city = bool(getattr(self, '_hud_spot_city', False))
                    # 2) HUD không đọc được TÊN map → luồng LD: mở popup →
                    #    bấm máy bay (tự điền @GOTO vị trí ĐANG ĐỨNG) →
                    #    click ô chat → Ctrl+A/Ctrl+C đọc vị trí → GỬI.
                    #    Copy lỗi thì BỎ QUA (không thử lại Ctrl+A/C), vẫn
                    #    gửi lệnh máy bay để ô nhập trống trước khi nhập
                    #    toạ độ Đại Lý ở bước sau.
                    #    HUD báo đang ở thành thì KHÔNG bấm máy bay (tránh
                    #    gửi toạ độ thành như lệnh bãi train).
                    need_airplane = (not train_cmd) and (not hud_city)
                    if not self._pc_open_chat_for_spot(
                            send_spot=bool(train_cmd) or need_airplane):
                        return False
                    if need_airplane:
                        plane_filled = True
                        self._log("📋 HUD không rõ tên map — đọc vị trí "
                                  "hiện tại bằng máy bay", "ACTION")
                        tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
                        if not self._sleep(CHAT_INPUT_WAIT):
                            return False
                        value = tm.select_all_and_copy(
                            self.emu_id, retries=1)
                        import re as _re
                        found = _re.findall(
                            r'@[Gg][Oo][Tt][Oo]_\d+_\d+_\d+',
                            (value or '').strip())
                        if found:
                            # Máy bay có thể nối thêm vào ô nhập cũ →
                            # lấy lệnh CUỐI (mới nhất).
                            candidate = found[-1]
                            if TM.is_city_train_spot(candidate):
                                self._hud_spot_city = True
                                self._log(
                                    f"⚠️ Máy bay trả về toạ độ THÀNH "
                                    f"'{candidate}' — không lưu bãi train",
                                    "WARNING")
                            else:
                                train_cmd = candidate
                        else:
                            self._log(
                                "⚠️ Không đọc được @GOTO từ ô chat — bỏ "
                                "qua, chỉ gửi lệnh máy bay", "WARNING")
                else:
                    tm.click_chat_3_dots(CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False
                    tm.click_chat_dropdown(CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False
                    tm.click_chat_dropdown_detail_quandoan(
                        CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False
                    tm.click_chat_click_airplane(CLIENT_MODE, self.emu_id)
                    if not self._sleep(1.0):
                        return False
                    tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
                    if not self._sleep(2.0):
                        return False

                    self._log("📋 Đọc clipboard train_spot...")
                    value = tm.select_all_and_copy(self.emu_id)
                    if value:
                        import re
                        found = re.findall(
                            r'@[Gg][Oo][Tt][Oo]_\d+_\d+_\d+', value.strip())
                        if found:
                            # Máy bay có thể nối thêm lệnh vào ô nhập cũ
                            # → lấy lệnh cuối cùng (mới nhất).
                            value = found[-1]
                            if TM.is_city_train_spot(value):
                                self._log(
                                    f"⚠️ Bỏ qua '{value}' — toạ độ trong "
                                    f"THÀNH, không lưu làm bãi train",
                                    "WARNING")
                            else:
                                train_cmd = value
                        else:
                            self._log(
                                f"⚠️ Sai cú pháp @GOTO ('{value[:60]}') — "
                                f"không lưu", "WARNING")

                if train_cmd:
                    set_train_spot(self.emu_id, train_cmd)
                    self._log(f"✅ Lưu train_spot='{train_cmd}'", "ACTION")
                    self._user_info(f"📍 Bãi train: {train_cmd}")
                else:
                    if getattr(self, '_hud_spot_city', False):
                        self._force_sell_now = True
                    if plane_filled:
                        self._log(
                            "⚠️ Không lưu được bãi train — gửi lệnh máy "
                            "bay rồi về Đại Lý bán", "WARNING")
                    else:
                        self._log(
                            "⚠️ Không có bãi train hợp lệ (đang ở thành?) — "
                            "KHÔNG gửi lệnh bãi, chỉ về Đại Lý bán", "WARNING")

                # Máy bay: luôn bấm Gửi (copy lỗi vẫn gửi) để ô nhập trống,
                # tránh dính lệnh máy bay vào toạ độ Đại Lý ở bước sau.
                if plane_filled or train_cmd:
                    tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False

                tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_INPUT_WAIT):
                    return False
                tm.paste_chat_text(goto_text, CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_PASTE_SETTLE):
                    return False
                tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
                tm.click_chat_click_close_popup_chat(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
                tm.click_chat_click_turnon_tab_quandoan(CLIENT_MODE, self.emu_id)
                self._log("✔ P2 chu kỳ 1 hoàn tất")
                return True

            saved = get_train_spot(self.emu_id)
            if saved:
                self._log(f"🚀 P2 — dùng train_spot='{saved}'")
            else:
                self._force_sell_now = True
                self._log("⚠️ Chưa có train_spot — bỏ lệnh bãi, chỉ về Đại Lý",
                          "WARNING")
            self._user_step("Đi đến bãi train + gửi @GOTO về Đại Lý")

            tm.click_chat_3_dots(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_dropdown(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_dropdown_detail_quandoan(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            if saved:
                tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_INPUT_WAIT):
                    return False
                tm.paste_chat_text(saved, CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_PASTE_SETTLE):
                    return False
                tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
            tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT):
                return False
            tm.paste_chat_text(goto_text, CLIENT_MODE, self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE):
                return False
            tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_click_close_popup_chat(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_click_turnon_tab_quandoan(CLIENT_MODE, self.emu_id)
            self._log("✔ P2 hoàn tất")
            return True
        except Exception as e:
            self._log(f"❌ P2 lỗi: {e}", "ERROR")
            return True

    # ---------------------------------------------------------
    # PHASE 3
    # ---------------------------------------------------------
    def _run_phase_3(self):
        self.phase_changed.emit("PHASE_3")
        self._log("🚀 P3 — về Đại Lý")
        frame = self._capture()
        if frame is None:
            self._log("⚠️ Không chụp được màn hình — bỏ qua P3", "WARNING")
            return True
        try:
            result = self.tm.execute_phase_3(
                client_mode=CLIENT_MODE, emu_id=self.emu_id, frame_bgr=frame,
                countdown_seconds=2.0, event_pump=self._pump_pause,
                run_phase_4_after=False, phase_4_use_ocr=True,
                phase_4_gate_interval=5.0, phase_4_gate_max_wait=300)
        except Exception as e:
            self._log(f"❌ P3 lỗi: {e}", "ERROR")
            return True
        status = result.get('status', 'UNKNOWN')
        if status == 'STOPPED':
            return False
        if status == 'HIJACKED':
            self._log("⚡ P3 bị HIJACK (Trọng Thương)", "WARNING")
            raise _HijackNow()
        if status == 'FAILED':
            self._log(f"❌ P3 thất bại: {result.get('reason')}", "ERROR")
            return True
        # ⭐ Giống bản LD: tắt P56 trước P4 SHORT (nhân vật đang ở Đại Lý,
        # an toàn); P4 FULL sẽ tự bật lại P5 khi di chuyển về bãi.
        if self._scanner is not None:
            self._stop_scanner()
        try:
            self.tm.execute_phase_4_after_arrival(
                client_mode=CLIENT_MODE, emu_id=self.emu_id, event_pump=None)
        except Exception as e:
            self._log(f"⚠️ P4 short lỗi: {e}", "WARNING")
        self._log(f"✔ P3 hoàn tất ({status})")
        return True

    def _run_phase_3_and_4(self):
        if not self._acquire_turn():
            return
        try:
            if self._run_phase_3() is False:
                return
            if not self._sleep_or_hijack(2.0):
                return
            self._run_phase_4(
                healing_snapshot=bool(self.config.get('auto_healing', False)))
        finally:
            self._release_turn()

    # ---------------------------------------------------------
    # PHASE 4
    # ---------------------------------------------------------
    def _run_phase_4(self, healing_snapshot=False):
        self.phase_changed.emit("PHASE_4")
        self._log("🚀 P4 — bán đồ + về bãi train")
        self.user_log.emit(time.strftime("%H:%M:%S"),
                           "💰 Bán đồ tại Đại Lý", True)

        def _on_money(delta):
            self.money_earned.emit(self.emu_id, int(delta))
            self.money_deltas.append(int(delta))
            self._log(
                f"💰 Bán đồ: +{TM.format_money(delta)}", "ACTION")
            self._user_info(
                f"💰 Bán đồ hoàn tất: +{TM.format_money(delta)}")

        def _start_p5():
            self._start_scanner(p5=True, p6=False)

        def _stop_p5():
            self._start_scanner(p5=False, p6=True)

        def _release_early():
            try:
                release_p4_turn(self.emu_id)
            except Exception:
                pass

        n_acc = self.config.get('running_acc_count', 1)
        poll = 2.0 if n_acc <= 4 else (3.0 if n_acc <= 7 else 4.0)
        result = None
        try:
            result = self.tm.wait_and_click_phase_4(
                client_mode=CLIENT_MODE, emu_id=self.emu_id,
                event_pump=self._pump_pause,
                on_chat_target_found=_start_p5,
                on_arrival_done=_stop_p5,
                on_money_read=_on_money,
                arrival_poll_interval=poll,
                on_p4_release=_release_early,
                auto_healing=healing_snapshot)
        except Exception as e:
            self._log(f"❌ P4 lỗi: {e}", "ERROR")
        finally:
            if self._scanner is not None:
                self._stop_scanner()

        if result is None:
            return True
        wallet_now = result.get('gold_after')
        if wallet_now is None and result.get('gold_before_reliable'):
            wallet_now = result.get('gold_before')
        if wallet_now is not None:
            self.last_known_gold = int(wallet_now)
            self.gold_update.emit(self.emu_id, self.last_known_gold)
        status = result.get('status', 'UNKNOWN')
        if status == 'STOPPED':
            return False
        if status == 'DISCONNECTED':
            return False
        if status == 'HIJACKED':
            # P6 (Trọng Thương) cắt ngang lúc bán: nhả lượt để _handle_hijack
            # xin lại lock, hồi sinh xong sẽ tự chạy lại P4 sell + heal.
            self._log("⚡ P4 bị hijack — hồi sinh rồi bán lại", "WARNING")
            release_p4_turn(self.emu_id)
            h = self._handle_hijack()
            return h is not False
        if status == 'NO_TRAIN_SPOT':
            self._log("⛔ Đã bán xong nhưng chưa có bãi train — dừng để "
                      "không cày trong thành", "ERROR")
            self._user_info("⛔ Dừng: hãy đưa nhân vật ra bãi train rồi bấm ▶")
            return False
        if status == 'FAILED':
            self._log(f"❌ P4 thất bại: {result.get('reason')}", "ERROR")
        else:
            self._log(f"✔ P4 hoàn tất ({status})")
        return True

    # ---------------------------------------------------------
    # COUNTDOWN
    # ---------------------------------------------------------
    def _countdown(self, start_elapsed=0):
        if start_elapsed == 0 and self._saved_elapsed > 0:
            start_elapsed = self._saved_elapsed
            self._log(f"⏱️ Tiếp tục countdown từ {start_elapsed}s")
        self._saved_elapsed = 0

        try:
            cycle_min = int(self.config.get('cycle_minutes',
                                            DEFAULT_CYCLE_MINUTES))
        except Exception:
            cycle_min = DEFAULT_CYCLE_MINUTES
        cycle_min = max(MIN_CYCLE_MINUTES, min(MAX_CYCLE_MINUTES, cycle_min))

        try:
            from config import CYCLE_JITTER_ENABLED, CYCLE_JITTER_PCT
            if CYCLE_JITTER_ENABLED:
                import random
                jitter = cycle_min * CYCLE_JITTER_PCT
                actual = random.uniform(cycle_min - jitter, cycle_min + jitter)
                total = int(actual * 60)
                self._log(f"🎲 Random cycle: {cycle_min}p → {actual:.1f}p")
            else:
                total = cycle_min * 60
        except Exception:
            total = cycle_min * 60

        self._log(f"⏱️ Cày {cycle_min} phút rồi về bán đồ")
        self.user_log.emit(time.strftime("%H:%M:%S"),
                           f"⏳ Bắt đầu cày {cycle_min} phút", True)
        start = time.time() - start_elapsed
        self.train_state.emit(self.emu_id, True)
        self.countdown.emit(self.emu_id, self._fmt(total - start_elapsed),
                            self._fmt(total))

        last_team_check = time.time()
        first_team_check = True

        while time.time() - start < total:
            if self._should_stop():
                self.train_state.emit(self.emu_id, False)
                return False
            if is_hijacked(self.emu_id):
                self.train_state.emit(self.emu_id, False)
                raise _HijackNow()

            if self.is_paused:
                self._saved_elapsed = int(time.time() - start)
                time.sleep(0.5)
                start += 0.5
                continue

            if self.force_sell:
                self.force_sell = False
                self._log("🛒 Yêu cầu về bán đồ (3-2-1)", "WARNING")
                for i in (3, 2, 1):
                    if self._should_stop():
                        self.train_state.emit(self.emu_id, False)
                        return False
                    self.countdown.emit(self.emu_id, str(i), self._fmt(total))
                    time.sleep(1.0)
                self.train_state.emit(self.emu_id, False)
                return "SELL"

            if is_disconnected(self.emu_id):
                clear_disconnect(self.emu_id)
                self._log("🚨 Mất kết nối khi train — chờ 10s bật lại",
                          "ERROR")
                for _ in range(10):
                    if self._should_stop():
                        return False
                    time.sleep(1.0)
                self.tm._tap_at_720p(AUTO_MENU_COORD[0], AUTO_MENU_COORD[1],
                                     CLIENT_MODE, self.emu_id)
                time.sleep(0.5)
                self.tm._tap_at_720p(AUTO_FIGHT_COORD[0], AUTO_FIGHT_COORD[1],
                                     CLIENT_MODE, self.emu_id)
                first_team_check = True
                last_team_check = time.time()
                continue

            # Đọc lại mỗi vòng → tick/bỏ tick Tổ đội có hiệu lực ngay
            if bool(self.config.get('auto_invite_team', False)):
                interval = 20.0 if first_team_check else 60.0
                if time.time() - last_team_check >= interval:
                    last_team_check = time.time()
                    first_team_check = False
                    remaining = total - (time.time() - start)
                    if remaining > 75.0:
                        self._check_team()
                        start += 2.0

            if self._resume_after_pause:
                self._resume_after_pause = False
                self._saved_elapsed = int(time.time() - start)
                self.train_state.emit(self.emu_id, False)
                return "RESUME"

            elapsed = time.time() - start
            self.countdown.emit(self.emu_id,
                                self._fmt(total - elapsed), self._fmt(total))
            time.sleep(1.0)

        self._saved_elapsed = 0
        self.countdown.emit(self.emu_id, "00:00", self._fmt(total))
        self.train_state.emit(self.emu_id, False)
        return True

    def _check_team(self):
        tm = self.tm
        self._log("👁️ Kiểm tra đội hình...")
        try:
            tm._tap_at_720p(TEAM_TAB_COORD[0], TEAM_TAB_COORD[1],
                            CLIENT_MODE, self.emu_id)
            if not self._sleep(0.5):
                return
            frame = self._capture()
            if frame is None:
                return
            if tm.detect_tao_doi(frame):
                self._log("🤝 Chưa có đội → tạo đội", "ACTION")
                tm._tap_at_720p(CREATE_TEAM_COORD[0], CREATE_TEAM_COORD[1],
                                CLIENT_MODE, self.emu_id)
                if not self._sleep(2.0):
                    return
                frame = self._capture()
            if frame is None:
                return
            flags = tm.count_team_flags(frame)
            self._log(f"👁️ Đội có {flags}/6 người")
            if flags < 6:
                self._user_info(f"🤝 Đội {flags}/6 → mời thêm")
                tm.execute_invite_team_14_steps(
                    CLIENT_MODE, self.emu_id, event_pump=None)
        except Exception as e:
            self._log(f"⚠️ Lỗi check team: {e}", "WARNING")
        finally:
            try:
                tm._tap_at_720p(TEAM_TAB_COORD[0], TEAM_TAB_COORD[1],
                                CLIENT_MODE, self.emu_id)
                self._sleep(0.3)
            except Exception:
                pass

    # ---------------------------------------------------------
    # BẬT AUTO ĐÁNH
    # ---------------------------------------------------------
    def _turn_on_auto(self):
        self._log("🎯 Bật auto đánh quái")
        try:
            self.tm._tap_at_720p(AUTO_MENU_COORD[0], AUTO_MENU_COORD[1],
                                 CLIENT_MODE, self.emu_id)
            ok = self._sleep_or_hijack(0.5)
            if ok is False:
                return False
            if ok == "SKIP":
                if not self._sleep_or_hijack(2.0):
                    return False
                return True
            self.tm._tap_at_720p(AUTO_FIGHT_COORD[0], AUTO_FIGHT_COORD[1],
                                 CLIENT_MODE, self.emu_id)
            return self._sleep_or_hijack(1.0) is not False
        except Exception as e:
            self._log(f"⚠️ Lỗi bật auto: {e}", "WARNING")
            return True

    # ---------------------------------------------------------
    # HIJACK (P6 Trọng Thương / resume)
    # ---------------------------------------------------------
    def _handle_hijack(self):
        if self.resume_pending:
            self.resume_pending = False
            clear_hijack(self.emu_id)
            self._saved_elapsed = 0
            self._log("▶ RESUME — chạy P1 → P2 (lấy bãi train mới)", "ACTION")
            self._run_phase_1()
            self._run_phase_2(force_first_cycle=True)
            self._skip_next_p2 = True
            return "SKIP"

        is_from_p6 = is_p6_detected(self.emu_id)
        if not is_from_p6:
            self._log("⚡ Bị hijack (không phải P6) — chờ clear...", "WARNING")
            start = time.time()
            while is_hijacked(self.emu_id) and not self._should_stop():
                if time.time() - start > 180:
                    clear_hijack(self.emu_id)
                    break
                time.sleep(0.3)
            return "SKIP"

        self._log("⚡ HIJACK P6 — xin lượt xử lý...", "WARNING")
        if not acquire_p4_turn(self.emu_id, self._should_stop):
            clear_p6_detected(self.emu_id)
            clear_hijack(self.emu_id)
            return False
        self.p4_turn.emit(self.emu_id, True)
        try:
            clear_p6_detected(self.emu_id)
            clear_hijack(self.emu_id)
            self._stop_scanner()
            if self._should_stop():
                return False
            self._log("🚀 P6 hồi sinh (giữ lock)")
            frame = self._capture()
            if frame is None:
                self._log("⚠️ Không chụp được — bỏ qua P6", "WARNING")
                return True
            try:
                self.tm.handle_phase_6_once(
                    client_mode=CLIENT_MODE, emu_id=self.emu_id,
                    frame_bgr=frame, is_paused_callback=self._pump_pause,
                    stop_after_revive=True, skip_hijack_mgmt=True)
            except Exception as e:
                self._log(f"❌ Lỗi P6: {e}", "ERROR")
            if self._should_stop():
                return False
            if not self._sleep(2.0):
                return False
            self._log("✅ P6 xong — chạy P4 sell + heal")
            return self._run_phase_4(healing_snapshot=True)
        finally:
            release_p4_turn(self.emu_id)
            self.p4_turn.emit(self.emu_id, False)


# Tương thích tên cũ
PCBotThread = PCAutoThread
