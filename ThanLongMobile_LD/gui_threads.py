import os
import time
import logging
import numpy as np
import cv2
from PyQt5.QtCore import QThread, pyqtSignal, QObject

# Import các hàm từ team_manager và adb_controller để các Thread sử dụng
from adb_controller import ADBController
from team_manager import (
    set_global_stop, reset_global_stop, is_global_stop,
    set_current_emu, get_current_emu,
    set_hijack, is_hijacked, clear_hijack,
    set_disconnect, is_disconnected, clear_disconnect,
    set_train_spot, get_train_spot, has_train_spot, clear_train_spot,
)

# ====================================================================
# SIGNAL & LOGGING
# ====================================================================
class _LicenseSignalBridge(QObject):
    """Bridge để LicenseCheckerThread emit signal vào main thread."""
    invalid = pyqtSignal(str)
    check_done = pyqtSignal(bool, dict)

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
    user_log_signal = pyqtSignal(str, str, str, bool)

class _HijackSkip(Exception):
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
    money_sum_signal = pyqtSignal(str, int, int, list)
    money_earned_signal = pyqtSignal(str, int)
    train_state_signal = pyqtSignal(str, bool)

    def __init__(self, adb_ctrl, emulator_id, config, emitter):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.config = config
        self.emitter = emitter
        self.is_running = True
        self._phase56_thread = None
        self.money_deltas = []
        self.last_known_gold = None
        self.is_paused = False
        self.force_sell = False
        self.resume_pending = False
        self._saved_elapsed = 0
        self.force_restart = False
        self.was_hijacked = False
        self._step_count = 0
        self._cycle_num = 0

    def _log(self, msg, level="INFO"):
        self.emitter.log_signal.emit(
            time.strftime("%H:%M:%S"), level, f"[AUTO {self.emu_id}] {msg}")

    def _user_step(self, step_name, detail=""):
        try:
            self._step_count += 1
            step_str = f"🔄 Bước {self._step_count}: {step_name}"
            if detail:
                step_str += f" → {detail}"
            self.emitter.user_log_signal.emit(
                time.strftime("%H:%M:%S"), self.emu_id, step_str, True)
        except Exception:
            pass

    def _user_info(self, msg):
        try:
            self.emitter.user_log_signal.emit(
                time.strftime("%H:%M:%S"), self.emu_id, msg, False)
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
            if is_hijacked(self.emu_id):
                return False
            time.sleep(0.1)
        return True

    def _sleep_or_hijack(self, seconds):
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

    def _handle_hijack(self, timeout=180.0):
        self._log("⚡ BỊ HIJACK — chờ Phase 6 hồi sinh xong...", "WARNING")
        start = time.time()
        while is_hijacked(self.emu_id) and not self._should_stop():
            if time.time() - start > timeout:
                self._log("⚠️ Timeout chờ P6 — force clear hijack", "WARNING")
                clear_hijack(self.emu_id)
                break
            time.sleep(0.3)
        self.was_hijacked = False
        if self._should_stop():
            return False
        self._log("✅ Phase 6 xong — chạy Phase 4 đến bãi train")
        if not self._sleep(2.0):
            return False
        return self._run_phase_4()

    def _capture(self):
        if not self.emu_id:
            return None
        try:
            return self.adb.screencap(self.emu_id)
        except Exception:
            return None

    def _start_scanner(self, p5=True, p6=True):
        try:
            if self._phase56_thread is not None:
                self._phase56_thread.scan_p5 = p5
                self._phase56_thread.scan_p6 = p6
                return
            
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
        try:
            if self._phase56_thread is not None:
                self._phase56_thread.stop()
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
        tm.click_diamond_quan_doan(client_mode='LDPLAYER', emu_id=self.emu_id, frame_bgr=frame)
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
        train_spot_cmd = (self.config.get('phase7_goto_command') or '@GOTO_2_291_171')

        _has_spot = has_train_spot(self.emu_id)

        if not _has_spot:
            self._log(f"🚀 PHASE 2 (chu kỳ 1) — 12 bước, đọc train_spot từ clipboard (fallback='{train_spot_cmd}')", "ACTION")
            self._user_step("Lưu tọa độ bãi train + gửi @GOTO về Đại Lý")

            tm.click_chat_3_dots(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_dropdown(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_dropdown_detail_quandoan(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_click_airplane(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False

            self._log("📋 [P2-C1] Đọc Clipboard verify train_spot...", "INFO")
            try:
                read_value = tm.select_all_and_copy(self.emu_id)
                if read_value:
                    read_value = (read_value.strip().replace('\n', '').replace('\r', ''))
                    if read_value.startswith('@GOTO_') or read_value.startswith('@'):
                        if "218_199" in read_value:
                            set_train_spot(self.emu_id, train_spot_cmd)
                            self._log(f"⚠️ [P2-C1] Clipboard là lệnh Đại Lý ('{read_value}') → Dùng fallback '{train_spot_cmd}'", "WARNING")
                        else:
                            set_train_spot(self.emu_id, read_value)
                            self._log(f"✅ [P2-C1] Đã lưu train_spot='{read_value}' (verify OK)", "ACTION")
                    else:
                        set_train_spot(self.emu_id, train_spot_cmd)
                        self._log(f"⚠️ [P2-C1] Clipboard không phải @GOTO ('{read_value}') → fallback '{train_spot_cmd}'", "WARNING")
                else:
                    set_train_spot(self.emu_id, train_spot_cmd)
                    self._log(f"⚠️ [P2-C1] Không đọc được Clipboard → fallback '{train_spot_cmd}'", "WARNING")
            except Exception as e:
                set_train_spot(self.emu_id, train_spot_cmd)
                self._log(f"⚠️ [P2-C1] Lỗi verify: {e} → fallback '{train_spot_cmd}'", "WARNING")

            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False
            tm.paste_chat_text(goto_text, client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE): return False
            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_click_close_popup_chat(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_click_turnon_tab_quandoan(client_mode='LDPLAYER', emu_id=self.emu_id)
            self._log("✔ PHASE 2 (chu kỳ 1) hoàn tất", "ACTION")
            return True
        else:
            _saved_spot = get_train_spot(self.emu_id) or train_spot_cmd
            self._log(f"🚀 PHASE 2 (chu kỳ 2+) — 11 bước, dùng train_spot='{_saved_spot}'", "ACTION")
            self._user_step("Đi đến bãi train + gửi @GOTO về Đại Lý")

            tm.click_chat_3_dots(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_dropdown(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_dropdown_detail_quandoan(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False
            tm.paste_chat_text(_saved_spot, client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE): return False
            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_input_box(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT): return False
            tm.paste_chat_text(goto_text, client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE): return False
            tm.click_chat_click_send(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_click_close_popup_chat(client_mode='LDPLAYER', emu_id=self.emu_id)
            if not self._sleep(STEP): return False
            tm.click_chat_click_turnon_tab_quandoan(client_mode='LDPLAYER', emu_id=self.emu_id)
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

        if self._phase56_thread is not None:
            self._log("⏹ Tắt P56 — chuẩn bị vào P4 SHORT")
            self._stop_scanner()

        self._log("🚀 P4 short — mở NPC + shop bán")
        try:
            tm.execute_phase_4_after_arrival(client_mode='LDPLAYER', emu_id=self.emu_id, event_pump=None)
        except Exception as e:
            self._log(f"⚠️ P4 short lỗi: {e}", "WARNING")

        self._log(f"✔ PHASE 3 hoàn tất (status={status})")
        return True

    def _run_phase_4(self):
        from team_manager import TeamManager
        self.phase_changed.emit("PHASE_4")
        self._emit_cycle(0, 0)
        self._log("🚀 PHASE 4 — 5 clicks + Bán (loop vô hạn) + 11 bước + post-arrival")
        self._user_step("Bán đồ tại Đại Lý")

        tm = TeamManager(adb_ctrl=self.adb)

        def _emit_money_early(delta_vang):
            try:
                self.money_earned_signal.emit(self.emu_id, int(delta_vang))
                self._log(f"💰 [Money] Cập nhật cột vàng sớm: {delta_vang:+d} vàng", "ACTION")
                self._user_info(f"💰 Bán đồ hoàn tất: +{delta_vang:,} vàng")
            except Exception as e:
                self._log(f"⚠️ Lỗi emit money sớm: {e}", "WARNING")

        def _start_p56_for_arrival():
            self._log("👁️ Bật P5 — di chuyển đến bãi train (tắt P6)")
            self._start_scanner(p5=True, p6=False)
            self._user_step("Về bãi train", detail="chuẩn bị chu kỳ mới")

        def _stop_p56_after_arrival():
            self._log("👁️ Đến bãi train: Tắt P5, Bật P6")
            self._start_scanner(p5=False, p6=True)

        n_acc = self.config.get('_running_acc_count', 1)
        poll = 2.0 if n_acc <= 4 else (3.0 if n_acc <= 7 else 4.0)
        self._log(f"⏱️ Arrival poll interval = {poll}s ({n_acc} acc)")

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
                last_known_gold=self.last_known_gold,
                arrival_poll_interval=poll,
            )
        except Exception as e:
            self._log(f"❌ PHASE 4 lỗi: {e}", "ERROR")
        finally:
            if self._phase56_thread is not None:
                self._stop_scanner()

        if result is not None:
            gold_after = result.get('gold_after')
            if gold_after is not None:
                self.last_known_gold = int(gold_after)
                self._log(f"💰 [Money] last_known_gold = {self.last_known_gold:,} vàng", "INFO")

        if result is not None:
            try:
                gold_before = result.get('gold_before')
                gold_after = result.get('gold_after')
                if gold_after is not None and gold_before is not None:
                    delta = int(gold_after) - int(gold_before)
                    self.money_deltas.append(delta)
                    self._log(f"P4 dai duoc: {delta:+d} vang (tong {len(self.money_deltas)} chu ky)", "ACTION")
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
            self._log("⚡ PHASE 4 bị HIJACK (Trọng Thương) — thoát ngay")
            return False
        if status == 'FAILED':
            self._log(f"❌ PHASE 4 thất bại: {result.get('reason')}", "ERROR")
        else:
            self._log(f"✔ PHASE 4 hoàn tất (status={status})")
        return True

    def _run_phase_7(self):
        from team_manager import (TeamManager, CHAT_INPUT_WAIT, CHAT_PASTE_SETTLE)

        self.phase_changed.emit("PHASE_7")
        self._emit_cycle(0, 0)

        goto_text = self.config.get('phase7_goto_command', '')
        if not goto_text or not goto_text.startswith('@GOTO_'):
            self._log(f"❌ [PHASE 7] phase7_goto_command không hợp lệ: '{goto_text}'", "ERROR")
            return False

        self._log(f"🚀 PHASE 7 — Test gửi {goto_text} vào chat QĐ")
        tm = TeamManager(adb_ctrl=self.adb)
        STEP = 1.0

        self._log("[PHASE 7] GĐ1 [1/8] Click 3 chấm (425, 675)")
        tm.click_chat_3_dots(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False
        self._log("[PHASE 7] GĐ1 [2/8] Click dropdown (127, 521)")
        tm.click_chat_dropdown(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False
        self._log("[PHASE 7] GĐ1 [3/8] Click Chi tiết QĐ (128, 490)")
        tm.click_chat_dropdown_detail_quandoan(client_mode='LDPLAYER', emu_id=self.emu_id)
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
        tm.click_chat_click_close_popup_chat(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(STEP): return False
        self._log("[PHASE 7] GĐ1 [8/8] Bật Tab QĐ (762, 615)")
        tm.click_chat_click_turnon_tab_quandoan(client_mode='LDPLAYER', emu_id=self.emu_id)
        if not self._sleep(0.5): return False

        self._log("✔ [PHASE 7] GĐ1 — Đã gửi @GOTO")

        ROI_P7_CHAT = (468, 686, 817, 707)
        chat_target = None
        for attempt in range(3):
            if self._should_stop(): return False
            frame = self._capture()
            if frame is not None:
                chat_target = tm._read_location_from_roi(frame_bgr=frame, roi_box=ROI_P7_CHAT, label="P7-Chat")
            if chat_target:
                break
            if not self._sleep(1.0): return False

        if chat_target:
            self._log(f"✔ [PHASE 7] GĐ2 — Target: {chat_target.get('map_name')} ({chat_target.get('x')}, {chat_target.get('y')})")
        else:
            self._log("⚠️ [PHASE 7] GĐ2 — Không đọc được target, vẫn tiếp tục")

        self._log("[PHASE 7] GĐ3 — Click link xanh (642, 698)")
        tm._tap_at_720p(642, 698, client_mode='LDPLAYER', emulator_id=self.emu_id)
        if not self._sleep(2.0): return False

        self._log("👁️ Bật P5 — bắt đầu di chuyển đến bãi train")
        self._start_scanner(p5=True, p6=False)

        try:
            if chat_target:
                self._log(f"[PHASE 7] GĐ4 — Chờ arrival tới {chat_target.get('map_name')} ({chat_target.get('x')}, {chat_target.get('y')})")
                if not self._sleep(5.0): return False
                n_acc = self.config.get('_running_acc_count', 1)
                poll = 2.0 if n_acc <= 4 else (3.0 if n_acc <= 7 else 4.0)
                self._log(f"⏱️ Arrival poll interval = {poll}s ({n_acc} acc)")
                
                arrival = tm.wait_for_arrival_stuck_only(
                    emulator_id=self.emu_id, poll_interval=poll,
                    event_pump=None, click_rescue_coord=(632, 700))

                if arrival.get('status') == 'STOPPED':
                    self._log("⏹ [PHASE 7] GĐ4 — User dừng")
                    return False
                elif arrival.get('status') == 'DISCONNECTED':
                    self._log("🚨 [PHASE 7] GĐ4 — Mất kết nối máy chủ!", "ERROR")
                    return "DISCONNECTED"
                elif arrival.get('status') == 'ARRIVED':
                    self._log(f"✔ [PHASE 7] GĐ4 — Đã đến sau {arrival.get('attempts')} poll ({arrival.get('elapsed', 0):.0f}s)")
                else:
                    self._log("⚠️ [PHASE 7] GĐ4 — TIMEOUT — chấp nhận chạy tiếp")
            else:
                self._log("[PHASE 7] GĐ4 — Không có target → chờ cố định 30s")
                if not self._sleep(30.0): return False

            self._log("👁️ Đến bãi train: Tắt P5, Bật P6")
            self._start_scanner(p5=False, p6=True)

            self._log("[PHASE 7] GĐ5 — Post-arrival (1078, 119)")
            tm._tap_at_720p(1078, 119, client_mode='LDPLAYER', emulator_id=self.emu_id)
            if not self._sleep(0.5): return False
            self._log("[PHASE 7] GĐ5 — Post-arrival (901, 115)")
            tm._tap_at_720p(901, 115, client_mode='LDPLAYER', emulator_id=self.emu_id)
        finally:
            self._start_scanner(p5=False, p6=True)

        self._log("[PHASE 7] GĐ6 — Train countdown")
        while True:
            r_p7 = self._countdown_10min()
            if r_p7 is False:
                return False
            if r_p7 is True:
                break
            if r_p7 == "RESUME":
                self._log("▶️ [P7] RESUME — chạy P1 → P2 → countdown tiếp từ điểm dừng", "ACTION")
                r_p1 = self._run_phase_1()
                if r_p1 is False: return False
                if not self._sleep(2.0): return False
                r_p2 = self._run_phase_2()
                if r_p2 is False: return False
                if not self._sleep(2.0): return False
                continue
            if r_p7 == "SELL":
                self._log("🛒 [P7] SELL — trả tín hiệu về _run_goto_mode để skip P2", "ACTION")
                return "SELL_IN_P7"

        self._log("✔ [PHASE 7] Hoàn tất")
        self._stop_scanner()
        return True

    def _countdown_10min(self, start_elapsed=0):
        if start_elapsed == 0 and self._saved_elapsed > 0:
            start_elapsed = self._saved_elapsed
            self._log(f"⏱️ Tiếp tục countdown từ điểm Pause ({start_elapsed}s = {start_elapsed//60}:{start_elapsed%60:02d})", "INFO")
            self._saved_elapsed = 0

        cycle_min = self.config.get('cycle_minutes', 10)
        try: cycle_min = int(cycle_min)
        except: cycle_min = 10
        if cycle_min < 1: cycle_min = 1
        if cycle_min > 60: cycle_min = 60

        try:
            from config import CYCLE_JITTER_ENABLED, CYCLE_JITTER_PCT
            if CYCLE_JITTER_ENABLED:
                import random as _rand
                jitter = cycle_min * CYCLE_JITTER_PCT
                actual = _rand.uniform(cycle_min - jitter, cycle_min + jitter)
                total_seconds = int(actual * 60)
                self._log(f"🎲 Random cycle: {cycle_min}p → {actual:.1f}p", "INFO")
            else:
                total_seconds = cycle_min * 60
        except Exception:
            total_seconds = cycle_min * 60

        remaining_to_show = total_seconds - start_elapsed
        self._log(f"⏱️ Chờ {remaining_to_show//60} phút ({remaining_to_show}s) trước khi chạy chu kỳ tiếp theo...")
        if start_elapsed == 0:
            self._user_step(f"Bắt đầu cày {cycle_min} phút")
        start = time.time() - start_elapsed
        self.countdown_signal.emit(self.emu_id, remaining_to_show)
        self._emit_cycle(start_elapsed, total_seconds)
        self.train_state_signal.emit(self.emu_id, True)
        
        from team_manager import TeamManager
        tm = TeamManager(adb_ctrl=self.adb)
        last_team_check = time.time()
        is_first_team_check = True

        while time.time() - start < total_seconds:
            if self._should_stop():
                self.train_state_signal.emit(self.emu_id, False)
                return False
            if is_hijacked(self.emu_id):
                self.was_hijacked = True
                self.train_state_signal.emit(self.emu_id, False)
                return False

            if self.was_hijacked:
                self.was_hijacked = False
                self._log("⚡ Đã phát hiện P6 trước đó (đã xong) → Chạy P4 để về bãi train!", "WARNING")
                h = self._handle_hijack()
                if h is False: return False
                if h == "DISCONNECTED": return "DISCONNECTED"
                return "SKIP"
            
            if self.is_paused:
                self._saved_elapsed = int(time.time() - start)
                time.sleep(0.5)
                start += 0.5
                continue
                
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
                last_team_check = time.time()
                is_first_team_check = True 
                continue

            auto_invite = self.config.get('auto_invite_team', False)
            if auto_invite:
                check_interval = 20.0 if is_first_team_check else 60.0
                if time.time() - last_team_check >= check_interval:
                    last_team_check = time.time()
                    is_first_team_check = False
                    remaining_time = total_seconds - (time.time() - start)
                    if remaining_time > 75.0:
                        self._log("👁️ [Team Check] Bắt đầu kiểm tra đội hình...", "INFO")
                        t0 = time.time()
                        try:
                            tm._tap_at_720p(128, 220, 'LDPLAYER', self.emu_id)
                            if not self._sleep(0.5): return False
                            frame = self._capture()
                            if frame is not None:
                                has_tao_doi = tm.detect_tao_doi(frame)
                                if has_tao_doi:
                                    self._log("🤝 Phát hiện chưa có Đội (Tạo đội) → Click tạo đội", "ACTION")
                                    tm._tap_at_720p(116, 333, 'LDPLAYER', self.emu_id)
                                    if not self._sleep(2.0): return False
                                    frame = self._capture()
                                if frame is not None:
                                    flag_count = tm.count_team_flags(frame)
                                    self._log(f"👁️ [Team Check] Đếm được {flag_count}/6 cờ.", "INFO")
                                    if flag_count < 6:
                                        self._log(f"🤝 Đội chỉ có {flag_count}/6 người → Bắt đầu kêu gọi!", "ACTION")
                                        def _pump_time():
                                            elapsed_now = time.time() - start
                                            remaining_now = int(total_seconds - elapsed_now)
                                            if remaining_now < 0: remaining_now = 0
                                            self.countdown_signal.emit(self.emu_id, remaining_now)
                                            self._emit_cycle(elapsed_now, total_seconds)
                                        tm.execute_invite_team_14_steps('LDPLAYER', self.emu_id, event_pump=_pump_time)
                        except Exception as e:
                            self._log(f"⚠️ Lỗi check team: {e}", "WARNING")
                        finally:
                            try: 
                                tm._tap_at_720p(128, 220, 'LDPLAYER', self.emu_id)
                                self._sleep(0.5)
                            except: pass
                        start += (time.time() - t0)
                        self._log("👁️ [Team Check] Hoàn tất kiểm tra.", "INFO")
                    else:
                        self._log(f"⏭️ Còn {int(remaining_time)}s là hết giờ Train → Bỏ qua mời đội, ưu tiên về bán đồ.", "INFO")
                
            if self.resume_pending:
                self.resume_pending = False
                return "RESUME"
                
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
        set_current_emu(self.emu_id)
        reset_global_stop(self.emu_id)
        self.is_running = True

        if self.config.get('start_with_phase_7', False):
            self._run_goto_mode()
            return

        self._log("▶ BẮT ĐẦU CHUỖI AUTO (VÔ HẠN) — MODE TẠI BÃI")

        def _run_phase_safe(phase_fn, phase_name):
            res = phase_fn()
            if res == "DISCONNECTED": return "DISCONNECTED"
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False: return False
                    if h == "DISCONNECTED": return "DISCONNECTED"
                    return "SKIP"
                return False
            return True

        def _run_countdown_safe(start_elapsed=0):
            res = self._countdown_10min(start_elapsed=start_elapsed)
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False: return False
                    if h == "DISCONNECTED": return "DISCONNECTED"
                    return "SKIP"
                return False
            if res == "RESUME": return "RESUME"
            if res == "SELL": return "SELL"
            if res == "SKIP": return "SKIP"
            return True

        try:
            is_first_cycle = True
            loop_count = 0
            
            while not self._should_stop():
                loop_count += 1
                self._log(f"🔁 ===== VÒNG LẶP #{loop_count} =====")
                self._cycle_num = loop_count
                self._step_count = 0
                self._user_info(f"🔁 ═══ Bắt đầu chu kỳ #{loop_count} ═══")

                self._log("👁️ Bật P6 — chuẩn bị train")
                self._start_scanner(p5=False, p6=True)

                if is_first_cycle or self.force_restart:
                    if self.force_restart:
                        self.force_restart = False
                        self._log("🔄 Nút SELL kích hoạt — Chạy lại từ P1 để đồng bộ trạng thái!", "ACTION")
                    else:
                        self._log("🚀 Chạy P1 lần đầu...")
                    r = _run_phase_safe(self._run_phase_1, "P1")
                    if r is False: self._finish("stopped"); return
                    is_first_cycle = False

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

                res = self._sleep_or_hijack(1.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

                r = _run_phase_safe(self._run_phase_2, "P2")
                if r is False: self._finish("stopped"); return

                r = _run_countdown_safe()
                if r is False: self._finish("stopped"); return
                if r == "DISCONNECTED": self._finish("disconnect"); return
                if r == "SKIP":
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "DISCONNECTED": self._finish("disconnect"); return
                    continue
                if r == "RESET":
                    self.force_restart = True
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "DISCONNECTED": self._finish("disconnect"); return
                    continue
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
                    res = self._sleep_or_hijack(2.0)
                    if res is False: self._finish("stopped"); return
                    if res == "DISCONNECTED": self._finish("disconnect"); return
                    continue

                if self._should_stop(): self._finish("stopped"); return

                r = _run_phase_safe(self._run_phase_3, "P3")
                if r is False: self._finish("stopped"); return
                
                if self._should_stop(): self._finish("stopped"); return
                res = self._sleep_or_hijack(2.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

                r = _run_phase_safe(self._run_phase_4, "P4")
                if r is False: self._finish("stopped"); return
                if r == "DISCONNECTED": self._finish("disconnect"); return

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

    def _run_goto_mode(self):
        self._log("▶ BẮT ĐẦU FLOW MODE 'ĐI ĐẾN'")

        def _run_phase_safe(phase_fn, phase_name):
            res = phase_fn()
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False: return False
                    return "SKIP"
                return False
            return True

        def _run_countdown_safe(start_elapsed=0):
            res = self._countdown_10min(start_elapsed=start_elapsed)
            if res is False:
                if is_hijacked(self.emu_id):
                    h = self._handle_hijack()
                    if h is False: return False
                    return "SKIP"
                return False
            if res == "RESUME": return "RESUME"
            if res == "SELL": return "SELL"
            if res == "SKIP": return "SKIP"
            return True

        try:
            self._log("═══ GIAI ĐOẠN 1 — Tạo QĐ + Di chuyển + Cày lần đầu ═══")
            if self._should_stop(): self._finish("stopped"); return
            r = _run_phase_safe(self._run_phase_1, "P1")
            if r is False: self._finish("stopped"); return
            if r == "SKIP":
                self._log("⚡ P1 bị hijack — bỏ qua P7, vào giai đoạn 2")
            else:
                res = self._sleep_or_hijack(1.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    self._log("⚡ Hijack trong lúc chờ P7 — bỏ qua P7, vào giai đoạn 2", "WARNING")
                    _p7_sell = False
                else:
                    if self._should_stop(): self._finish("stopped"); return
                    self._log("🚀 [P7] Bắt đầu di chuyển đến bãi train...")
                    _p7_sell = False
                    try:
                        p7_result = self._run_phase_7()
                        if p7_result == "SELL_IN_P7":
                            _p7_sell = True
                            self._log("🛒 [P7 SELL] Chuyển sang skip P2 Giai đoạn 2", "ACTION")
                        elif p7_result == "DISCONNECTED":
                            self._finish("disconnect")
                            return
                        elif not p7_result:
                            self._log("⚠️ P7 thất bại — chuyển sang Giai đoạn 2", "WARNING")
                    except Exception as e:
                        import traceback
                        self._log(f"❌ P7 lỗi: {e}", "ERROR")
                        traceback.print_exc()

            self._log("═══ GIAI ĐOẠN 2 — Gửi chat + Về đại lý bán đồ ═══")
            _skip_gd2_p3p4 = False
            if _p7_sell:
                self._log("🛒 [P7 SELL] Skip P2 — chạy thẳng P3 → P4", "ACTION")
            else:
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
                    if self._should_stop(): self._finish("stopped"); return
                    r = _run_phase_safe(self._run_phase_3, "P3")
                    if r is False: self._finish("stopped"); return

                    if self._phase56_thread is not None:
                        self._stop_scanner()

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

            self._log("═══ GIAI ĐOẠN 3 — LOOP VÔ HẠN ═══")
            loop_count = 1
            while not self._should_stop():
                loop_count += 1
                self._log(f"🔁 ===== VÒNG LẶP #{loop_count} =====")
                self._cycle_num = loop_count
                self._step_count = 0
                self._user_info(f"🔁 ═══ Bắt đầu chu kỳ #{loop_count} ═══")

                self._log("👁️ Bật P6 — đầu vòng lặp")
                self._start_scanner(p5=False, p6=True)
                try:
                    if self._should_stop(): self._finish("stopped"); return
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

                    res = self._sleep_or_hijack(1.0)
                    if res is False: self._finish("stopped"); return
                    if res == "SKIP":
                        if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                        continue

                    r = _run_phase_safe(self._run_phase_2, "P2")
                    if r is False: self._finish("stopped"); return
                    if r == "SKIP":
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP": continue
                        continue

                    r = _run_countdown_safe()
                    if r is False: self._finish("stopped"); return
                    if r == "SKIP":
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP": continue
                        continue
                    if r == "RESET":
                        self.force_restart = True
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP": continue
                        continue
                    if r == "RESUME":
                        self._log("▶️ RESUME — chạy P1 → P2 → Countdown tiếp tục từ điểm dừng", "ACTION")
                        r2 = _run_phase_safe(self._run_phase_1, "P1")
                        if r2 is False: self._finish("stopped"); return
                        if r2 == "SKIP":
                            res = self._sleep_or_hijack(2.0)
                            if res is False: self._finish("stopped"); return
                            if res == "SKIP": continue
                            continue
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP": continue
                        continue
                    if self._should_stop(): 
                        self._finish("stopped"); return

                    r = _run_phase_safe(self._run_phase_3, "P3")
                    if r is False: self._finish("stopped"); return
                    if r == "SKIP":
                        res = self._sleep_or_hijack(2.0)
                        if res is False: self._finish("stopped"); return
                        if res == "SKIP": continue
                        continue
                finally:
                    pass

                if self._should_stop(): self._finish("stopped"); return
                res = self._sleep_or_hijack(2.0)
                if res is False: self._finish("stopped"); return
                if res == "SKIP":
                    if not self._sleep_or_hijack(2.0): self._finish("stopped"); return
                    continue

                r = _run_phase_safe(self._run_phase_4, "P4")
                if r is False: self._finish("stopped"); return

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
        if getattr(self, '_finished', False): return
        self._finished = True
        self._log(f"⏹ DỪNG AUTO — Lý do: {reason}", "WARNING")
        self.countdown_signal.emit(self.emu_id, 0)
        try:
            total = sum(self.money_deltas) if self.money_deltas else 0
            num_cycles = len(self.money_deltas)
            self.money_sum_signal.emit(self.emu_id, int(total), int(num_cycles), list(self.money_deltas))
        except Exception as e:
            self._log(f"⚠️ Lỗi emit money_sum: {e}", "WARNING")
        self.finished_signal.emit(self.emu_id, reason)

    def stop(self):
        set_global_stop(True, self.emu_id)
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
            self.resume_pending = True
            self._start_scanner(p5=False, p6=True)
        return self.is_paused

    def trigger_force_sell(self):
        self.force_sell = True
        if self.is_paused:
            self.is_paused = False


# ====================================================================
# PHASE 5 + 6 SCANNER THREAD
# ====================================================================
class Phase56ScannerThread(QThread):
    scan_tick = pyqtSignal(str, int, bool, bool)
    finished_signal = pyqtSignal(str, str)
    LOOP_INTERVAL = 4.0

    def __init__(self, adb_ctrl, emulator_id, emitter, loop_interval=None, scan_p5=True, scan_p6=True):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.emitter = emitter
        self.is_running = True
        self.scan_p5 = scan_p5
        self.scan_p6 = scan_p6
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
        self._log(f"👁️ P56 Đang hoạt động — quét popup mỗi {self.LOOP_INTERVAL}s (P5 Chú ý + P6 Trọng Thương)")
        tm = TeamManager(adb_ctrl=self.adb)
        attempt = 0
        p5_count = 0
        p6_count = 0

        while self.is_running and not is_global_stop():
            attempt += 1
            frame_bgr = None
            try:
                frame_bgr = self.adb.screencap(self.emu_id)
            except Exception as e:
                self._log(f"❌ Lỗi chụp #{attempt}: {e}", "ERROR")

            if frame_bgr is None:
                if not self._interruptible_sleep(self.LOOP_INTERVAL): break
                continue

            info6 = None
            if self.scan_p6:
                try:
                    info6 = tm.detect_phase_6_popup(frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi detect P6: {e}", "ERROR")

            if self.scan_p6 and info6 and info6.get('detected', False):
                p6_count += 1
                self._log(f"✅ #{attempt} TRỌNG THƯƠNG → hồi sinh | tổng={p6_count}", "ACTION")
                try:
                    tm.handle_phase_6_once(client_mode='LDPLAYER', emu_id=self.emu_id, frame_bgr=frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi P6 execute: {e}", "ERROR")
                if not self._interruptible_sleep(2.0): break
                continue

            info5 = None
            if self.scan_p5:
                try:
                    info5 = tm.detect_phase_5_popup(frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi detect P5: {e}", "ERROR")

            if self.scan_p5 and info5 and info5.get('detected', False):
                p5_count += 1
                self._log(f"✅ #{attempt} CHÚ Ý → click Xác nhận | tổng={p5_count}", "ACTION")
                try:
                    tm.handle_phase_5_once(client_mode='LDPLAYER', emu_id=self.emu_id, frame_bgr=frame_bgr)
                except Exception as e:
                    self._log(f"❌ Lỗi P5 execute: {e}", "ERROR")
                if not self._interruptible_sleep(1.0): break
                continue

            try:
                disc_info = tm.detect_disconnect_popup(frame_bgr)
                if disc_info.get('detected', False):
                    self._log(f"🚨 #{attempt} PHÁT HIỆN MẤT KẾT NỐI MÁY CHỦ!", "ERROR")
                    from team_manager import set_disconnect
                    set_disconnect(self.emu_id)
                    self.adb.tap_720p(self.emu_id, 569, 447)
                    self._interruptible_sleep(2.0)
                    continue
            except Exception as e:
                self._log(f"❌ Lỗi check Disconnect: {e}", "ERROR")

            self.scan_tick.emit(self.emu_id, attempt, False, False)
            if not self._interruptible_sleep(self.LOOP_INTERVAL): break

        self._log(f"⏹ Dừng — P5 xử lý {p5_count}, P6 xử lý {p6_count}", "WARNING")
        self.finished_signal.emit(self.emu_id, "stopped")

    def stop(self):
        self.is_running = False


# ====================================================================
# ADB HEALTH MONITOR
# ====================================================================
class ADBHealthMonitorThread(QThread):
    device_lost = pyqtSignal(str)
    device_recovered = pyqtSignal(str)
    device_status = pyqtSignal(str, bool)
    CHECK_INTERVAL = 30.0

    def __init__(self, adb_ctrl, emulator_id, emitter, loop_interval=None):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.emitter = emitter
        self.is_running = True
        if loop_interval is not None: self.LOOP_INTERVAL = loop_interval
        self._last_status = None

    def _log(self, msg, level="INFO"):
        self.emitter.log_signal.emit(time.strftime("%H:%M:%S"), level, f"[Health {self.emu_id}] {msg}")

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running: return False
            time.sleep(0.5)
        return True

    def _is_device_alive(self):
        try:
            devices = self.adb.get_devices()
            short_id = self.emu_id
            if self.emu_id.startswith("emulator-"): short_id = self.emu_id.replace("emulator-", "", 1)
            for d in devices:
                if d == self.emu_id: return True
                if short_id in d: return True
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
                if self._last_status is None:
                    self._last_status = alive
                    if not alive: self._log("⚠️ Device KHÔNG kết nối được (lần đầu)", "WARNING")
                elif self._last_status != alive:
                    if not alive:
                        self._log("🚨 MẤT KẾT NỐI ADB — LDPlayer có thể đã crash!", "ERROR")
                        self.device_lost.emit(self.emu_id)
                    else:
                        self._log("✅ ADB kết nối LẠI — LDPlayer đã quay lại", "SUCCESS")
                        self.device_recovered.emit(self.emu_id)
                    self._last_status = alive
                self.device_status.emit(self.emu_id, alive)
            except Exception as e:
                self._log(f"Lỗi check: {e}", "WARNING")
            if not self._interruptible_sleep(self.CHECK_INTERVAL): break
        self._log("⏹ Dừng monitor")

    def stop(self):
        self.is_running = False


# ====================================================================
# CHAR INFO THREAD
# ====================================================================
class CharInfoThread(QThread):
    info_signal = pyqtSignal(str, str, int)
    finished_signal = pyqtSignal(str)
    REFRESH_INTERVAL = 999999.0

    def __init__(self, adb_ctrl, emulator_id, emitter):
        super().__init__()
        self.adb = adb_ctrl
        self.emu_id = emulator_id
        self.emitter = emitter
        self.is_running = True
        self._name_cached = ""
        self._level_cached = 0
        self._read_done = False

    def run(self):
        from team_manager import TeamManager
        tm = TeamManager(adb_ctrl=self.adb)
        try:
            new_name = tm.read_char_name(emu_id=self.emu_id)
            if new_name: self._name_cached = new_name
            self._read_done = True
            logging.info(f"[CharInfo {self.emu_id}] ✅ Đã đọc xong tên: '{self._name_cached}'")
        except Exception as e:
            logging.warning(f"[CharInfo {self.emu_id}] Lỗi đọc: {e}")

        while self.is_running:
            try:
                self.info_signal.emit(self.emu_id, self._name_cached or "—", 0)
            except Exception:
                pass
            for _ in range(10):
                if not self.is_running: break
                time.sleep(0.1)
        self.finished_signal.emit(self.emu_id)

    def stop(self):
        self.is_running = False


# ====================================================================
# MOUSE MONITOR THREAD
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
            if not win32gui.IsWindowVisible(hwnd): return True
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
            self.emitter.log_signal.emit(time.strftime("%H:%M:%S"), "WARNING", "[MouseMonitor] Không import được win32api — tắt monitor.")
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
                        if (tl[0] <= pos[0] <= br[0] and tl[1] <= pos[1] <= br[1]):
                            inside_ld = True
                            break
                    if inside_ld:
                        try:
                            hwnd_at = win32gui.WindowFromPoint(pos)
                            root = win32gui.GetAncestor(hwnd_at, 2)
                            title = (win32gui.GetWindowText(root) or "").lower()
                            if not ("auto bot" in title or "auto pro" in title or "universal auto" in title):
                                self.user_click_signal.emit()
                        except Exception:
                            self.user_click_signal.emit()
                self._prev_click = is_click
            except Exception:
                pass
            time.sleep(0.05)

    def stop(self):
        self.is_running = False


# ====================================================================
# FOREGROUND HOOK THREAD
# ====================================================================
class ForegroundHookThread(QThread):
    foreground_changed = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None

    def _callback(self, hWinEventHook, event, hwnd, idObject, idChild, dwEventThread, dwmsEventTime):
        try:
            if hwnd: self.foreground_changed.emit(int(hwnd))
        except Exception:
            pass

    def run(self):
        try:
            import ctypes
            import ctypes.wintypes as wintypes
            import win32gui
            import win32con
            import win32event
        except ImportError as e:
            logging.warning(f"[FGHook] Không import được win32: {e}")
            return

        try:
            user32 = ctypes.windll.user32
            WINEVENTPROC = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
            self._win_event_proc = WINEVENTPROC(self._callback)

            self._hook = user32.SetWinEventHook(
                win32con.EVENT_SYSTEM_FOREGROUND, win32con.EVENT_SYSTEM_FOREGROUND,
                0, self._win_event_proc, 0, 0,
                win32con.WINEVENT_OUTOFCONTEXT | win32con.WINEVENT_SKIPOWNPROCESS)
            if not self._hook:
                logging.warning("[FGHook] ⚠️ SetWinEventHook trả None")
                return
            logging.info("[FGHook] ✅ Hook foreground đã cài")
        except Exception as e:
            logging.error(f"[FGHook] ❌ Lỗi cài hook: {e}")
            return

        try:
            while self._running:
                win32event.MsgWaitForMultipleObjects([], False, 200, win32event.QS_ALLINPUT)
                while True:
                    try:
                        msg = win32gui.PeekMessage(None, 0, 0, win32con.PM_REMOVE)
                        if not msg: break
                        win32gui.TranslateMessage(msg)
                        win32gui.DispatchMessage(msg)
                    except Exception:
                        break
        except Exception as e:
            logging.warning(f"[FGHook] Message loop lỗi: {e}")

        try:
            if self._hook:
                ctypes.windll.user32.UnhookWinEvent(self._hook)
                self._hook = None
        except Exception:
            pass
        logging.info("[FGHook] ⏹ Hook đã dừng")

    def stop(self):
        self._running = False
        try:
            import ctypes
            tid = int(self.currentThreadId())
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)
        except Exception:
            pass


# ====================================================================
# MOUSE HOOK THREAD
# ====================================================================
class MouseBlockHookThread(QThread):
    blocked_click = pyqtSignal(int)

    def __init__(self, auto_hwnds_set, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None
        self._auto_hwnds = auto_hwnds_set

    def _call_next(self, nCode, wParam, lParam):
        try:
            import ctypes
            return ctypes.windll.user32.CallNextHookEx(self._hook, nCode, wParam, lParam)
        except Exception:
            return 0

    def _callback(self, nCode, wParam, lParam):
        if nCode < 0: return self._call_next(nCode, wParam, lParam)

        BLOCKED_EVENTS = (0x0201, 0x0203, 0x0204, 0x0206, 0x0207, 0x0209)
        if wParam not in BLOCKED_EVENTS: return self._call_next(nCode, wParam, lParam)

        try:
            import ctypes
            from ctypes import wintypes

            class MSLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))]

            info = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            cx, cy = info.pt.x, info.pt.y
            hwnds = list(self._auto_hwnds)
            if not hwnds: return self._call_next(nCode, wParam, lParam)

            import win32gui
            import win32process
            import os

            topmost_hwnd = win32gui.WindowFromPoint((cx, cy))

            if topmost_hwnd:
                try:
                    hwnd_check = int(topmost_hwnd)
                    for _ in range(6):
                        if not hwnd_check: break
                        _, pid = win32process.GetWindowThreadProcessId(hwnd_check)
                        if pid == os.getpid():
                            return self._call_next(nCode, wParam, lParam)
                        hwnd_check = win32gui.GetParent(hwnd_check)
                except Exception:
                    pass

            is_inside_ld = False
            target_hwnd = 0
            
            if topmost_hwnd:
                GA_ROOT = 2
                root_hwnd = win32gui.GetAncestor(topmost_hwnd, GA_ROOT) or topmost_hwnd
                if int(root_hwnd) in hwnds:
                    is_inside_ld = True
                    target_hwnd = int(root_hwnd)
                        
            if is_inside_ld:
                try: self.blocked_click.emit(target_hwnd)
                except Exception: pass
                return 1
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
            HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
            self._hook_proc = HOOKPROC(self._callback)

            WH_MOUSE_LL = 14
            self._hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._hook_proc, None, 0)

            if not self._hook:
                err = ctypes.get_last_error()
                logging.error(f"[MouseHook] ❌ SetWindowsHookEx fail, err={err}")
                return
            logging.info("[MouseHook] ✅ Hook chuột đã cài")
        except Exception as e:
            logging.error(f"[MouseHook] ❌ Lỗi cài hook: {e}")
            return

        try:
            msg = wintypes.MSG()
            while self._running:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret == 0 or ret == -1: break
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
        logging.info("[MouseHook] ⏹ Hook đã dừng")

    def stop(self):
        self._running = False
        try:
            import ctypes
            tid = int(self.currentThreadId())
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)
        except Exception:
            pass


# ====================================================================
# WINDOW ARRANGER THREAD
# ====================================================================
class WindowArrangerThread(QThread):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._running = True
        self._original_styles = {}
        self._original_exstyles = {}

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self._running: return False
            time.sleep(0.05)
        return True

    @staticmethod
    def _make_borderless(hwnd, state_dict_styles, state_dict_ex):
        try:
            import win32gui
            import win32con
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            exstyle = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)

            if hwnd not in state_dict_styles:
                state_dict_styles[hwnd] = style
                state_dict_ex[hwnd] = exstyle

            new_style = style & ~(win32con.WS_CAPTION | win32con.WS_THICKFRAME | win32con.WS_SYSMENU | win32con.WS_MAXIMIZEBOX)
            if new_style != style:
                win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, new_style)
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED)
        except Exception:
            pass

    @staticmethod
    def _restore_border(hwnd, state_dict_styles, state_dict_ex):
        try:
            import win32gui
            import win32con
            if hwnd in state_dict_styles:
                win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, state_dict_styles[hwnd])
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, state_dict_ex[hwnd])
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
                if (not mw.isVisible() or mw.isMinimized() or not mw.dashboard_mode or not mw.main_emu_id or getattr(mw, '_is_ld_hidden_by_focus', False)):
                    self._interruptible_sleep(0.2)
                    continue
                
                if mw.isMinimized():
                    self._interruptible_sleep(0.2)
                    continue
                
                import win32gui
                import win32con
                fg_hwnd = win32gui.GetForegroundWindow()
                root_hwnd = win32gui.GetAncestor(fg_hwnd, win32con.GA_ROOT)
                if not root_hwnd: root_hwnd = fg_hwnd

                rects = mw._calculate_dashboard_rects()
                if rects is None:
                    self._interruptible_sleep(0.2)
                    continue

                main_emu = mw.main_emu_id
                if not main_emu:
                    self._interruptible_sleep(0.2)
                    continue
                    
                arranged_hwnds = set()

                if main_emu:
                    hwnd_main = mw._get_ldplayer_hwnd(main_emu)
                    if hwnd_main:
                        if win32gui.IsIconic(hwnd_main):
                            win32gui.ShowWindow(hwnd_main, win32con.SW_RESTORE)
                            self._original_styles.pop(hwnd_main, None)
                            self._original_exstyles.pop(hwnd_main, None)
                            
                        x, y, w, h = rects['main']
                        self._make_borderless(hwnd_main, self._original_styles, self._original_exstyles)
                        
                        try:
                            win32gui.SetWindowPos(hwnd_main, 0, x, y, w, h, win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER)
                        except Exception as e:
                            logging.warning(f"[Arranger] ⚠️ SetWindowPos FAIL (main) hwnd={hwnd_main}: {e}")
                        arranged_hwnds.add(hwnd_main)

                sub_emu_list = mw.get_sub_emu_ids()[:3]
                sub_keys = ['sub1', 'sub2', 'sub3']
                for idx, emu_id in enumerate(sub_emu_list):
                    if idx >= len(sub_keys): break
                    hwnd_sub = mw._get_ldplayer_hwnd(emu_id)
                    
                    if not hwnd_sub or hwnd_sub == hwnd_main: continue
                        
                    if win32gui.IsIconic(hwnd_sub):
                        win32gui.ShowWindow(hwnd_sub, win32con.SW_RESTORE)
                        
                    x, y, w, h = rects[sub_keys[idx]]
                    self._make_borderless(hwnd_sub, self._original_styles, self._original_exstyles)
                        
                    try:
                        win32gui.SetWindowPos(hwnd_sub, 0, x, y, w, h, win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED)
                    except Exception as e:
                        logging.warning(f"[Arranger] ⚠️ SetWindowPos FAIL (sub) hwnd={hwnd_sub}: {e}")
                    arranged_hwnds.add(hwnd_sub)

            except Exception as e:
                logging.debug(f"[Arranger] Lỗi vòng lặp: {e}")

            if not self._interruptible_sleep(0.2): break

        try:
            for hwnd in list(self._original_styles.keys()):
                self._restore_border(hwnd, self._original_styles, self._original_exstyles)
        except Exception:
            pass
        logging.info("[Arranger] ⏹ Window Arranger stopped")

    def stop(self):
        self._running = False
        try:
            import win32gui
            import win32con
            for hwnd in list(self._original_styles.keys()):
                win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        except Exception:
            pass


# ====================================================================
# UTILITY THREADS (Refresh, PreCheck, Session, Version)
# ====================================================================
class RefreshEmulatorsThread(QThread):
    finished_signal = pyqtSignal(list)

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

class PreCheckThread(QThread):
    finished_signal = pyqtSignal(str, bool, str, dict)

    def __init__(self, adb_ctrl, emulator_id, parent=None):
        super().__init__(parent)
        self.adb = adb_ctrl
        self.emu_id = emulator_id

    def run(self):
        import logging as _log
        try:
            _log.info(f"[PreCheck {self.emu_id}] Layer 1: check LDPlayer...")
            check1 = self.adb.check_ldplayer_running(self.emu_id, retry_connect=True)
            if not check1['ok']:
                self.finished_signal.emit(self.emu_id, False, check1['reason'], check1)
                return

            _log.info(f"[PreCheck {self.emu_id}] Layer 2: check game...")
            check2 = self.adb.check_game_ready(self.emu_id)
            if not check2['ok']:
                self.finished_signal.emit(self.emu_id, False, check2['reason'], check2)
                return

            _log.info(f"[PreCheck {self.emu_id}] ✅ Sẵn sàng (white_ratio={check2.get('white_ratio', 0):.3f})")
            self.finished_signal.emit(self.emu_id, True, 'OK', check2)
        except Exception as e:
            import traceback
            _log.error(f"[PreCheck {self.emu_id}] Exception: {e}")
            traceback.print_exc()
            self.finished_signal.emit(self.emu_id, False, f'EXCEPTION: {e}', {})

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

    def stop(self): self.is_running = False

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running: return False
            time.sleep(1.0)
        return True

    def run(self):
        import logging as _log
        _log.info(f"[Session] 👁️ Check mỗi {self.CHECK_INTERVAL}s cho user='{self.username}'")
        while self.is_running:
            if not self._interruptible_sleep(self.CHECK_INTERVAL): break
            if not self.is_running: break
            try:
                from api_client import check_tool_session
                result = check_tool_session(self.username, self.token)
                if not result.get('valid', True):
                    _log.warning(f"[Session] ⚠️ BỊ KICK — reason={result.get('reason')}")
                    self.session_kicked.emit(result.get('reason', 'KICKED'), 'KICKED')
                    return
                else:
                    _log.debug(f"[Session] ✅ OK")
            except Exception as e:
                _log.warning(f"[Session] Check error: {e}")
        _log.info("[Session] ⏹ Dừng session checker")

class VersionCheckThread(QThread):
    force_update_signal = pyqtSignal(str, str)

    def __init__(self, current_version):
        super().__init__()
        self.current_version = current_version
        self.is_running = True

    def run(self):
        for _ in range(180):
            if not self.is_running: return
            time.sleep(1)
        while self.is_running:
            from api_client import check_app_version
            res = check_app_version(self.current_version)
            if res.get('status') == 'UPDATE_REQUIRED':
                self.force_update_signal.emit(res['msg'], res['url'])
                return
            for _ in range(300):
                if not self.is_running: return
                time.sleep(1)

    def stop(self): self.is_running = False