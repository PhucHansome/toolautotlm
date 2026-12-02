"""P3 — về Đại Lý.

Tách từ pc_bot.py — logic giữ nguyên.
"""
from tlapp.bot.context import *  # noqa: F401,F403


class BotP3:
    def _run_phase_3(self):
        self.phase_changed.emit("PHASE_3")
        self._log("🚀 P3 — về Đại Lý")
        frame = self._capture()
        if frame is None:
            self._log("⚠️ Không chụp được màn hình — bỏ qua P3", "WARNING")
            if self._scanner is not None:
                self._stop_scanner()
            return True
        try:
            result = self.tm.execute_phase_3(
                client_mode=CLIENT_MODE, emu_id=self.emu_id, frame_bgr=frame,
                countdown_seconds=2.0, event_pump=self._pump_pause,
                run_phase_4_after=False, phase_4_use_ocr=True,
                phase_4_gate_interval=5.0, phase_4_gate_max_wait=300)
        except Exception as e:
            self._log(f"❌ P3 lỗi: {e}", "ERROR")
            if self._scanner is not None:
                self._stop_scanner()
            return True
        status = result.get('status', 'UNKNOWN')
        if status == 'STOPPED':
            return False
        if status == 'HIJACKED':
            self._log("⚡ P3 bị HIJACK (Trọng Thương)", "WARNING")
            raise _HijackNow()
        # ⭐ Đang ở Đại Lý → tắt hẳn P5 lẫn P6 (kể cả khi P3 báo FAILED,
        # tránh quét nhầm popup trong lúc bán). P4 sẽ tự bật lại P5 khi
        # rời Đại Lý và P6 khi tới bãi train.
        if self._scanner is not None:
            self._log("🔕 Tại Đại Lý — tắt quét P5/P6 (bật lại khi rời Đại Lý)")
            self._stop_scanner()
        if status == 'FAILED':
            self._log(f"❌ P3 thất bại: {result.get('reason')}", "ERROR")
            return True
        try:
            # Mode dồn vàng khoá: P4-Short chốt tới nơi bằng "đứng yên 2
            # vòng" (điểm chờ không có NPC); luồng thường giữ mốc icon.
            p4_short = self.tm.execute_phase_4_after_arrival(
                client_mode=CLIENT_MODE, emu_id=self.emu_id,
                event_pump=None, stuck_arrive=self._pool_enabled())
            if (isinstance(p4_short, dict)
                    and p4_short.get('status') not in (None, 'SUCCESS')):
                self._log(
                    f"⚠️ P4 short chưa xác nhận tới NPC bán "
                    f"({p4_short.get('status')})", "WARNING")
        except Exception as e:
            self._log(f"⚠️ P4 short lỗi: {e}", "WARNING")
        self._log(f"✔ P3 hoàn tất ({status})")
        return True
