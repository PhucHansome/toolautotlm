"""Theo doi cua so foreground + overlay che game.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UIForeground:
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
