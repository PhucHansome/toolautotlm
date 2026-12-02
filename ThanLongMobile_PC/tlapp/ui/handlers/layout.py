"""Vi tri cua so: rect 1280x720, panel, compact, active.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UILayout:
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
        self._refresh_pool_bar()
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

    def _park_clients_now(self):
        arr = getattr(self, 'arranger', None)
        if arr is not None:
            try:
                arr.park_all_now()
            except Exception:
                pass
