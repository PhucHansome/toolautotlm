"""Chan click vao cua so game dang chay.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UIClickBlock:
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
