"""Quét P5/P6 định kỳ cho 1 cửa sổ game.

Tách từ pc_bot.py — logic giữ nguyên.
"""
from tlapp.bot.context import *  # noqa: F401,F403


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

            if not self._sleep(self.loop_interval):
                break
        self._emit(f"[Scanner] Dừng — P5 xử lý {self.p5_count}, "
                   f"P6 xử lý {self.p6_count}", "WARNING")

    def stop(self):
        self.is_running = False

