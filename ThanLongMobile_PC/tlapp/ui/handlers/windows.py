"""Quet cua so game, slot preview, combo chon.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UIWindows:
    def _auto_rescan(self):
        if win32gui is None:
            self._auto_scan_timer.stop()
            return
        if not self.windows:
            self.scan_windows()
            return
        self._prune_dead_windows()
        # Tự thêm cửa sổ mới (client vừa mở lại) — chỉ khi KHÔNG có bot chạy
        # và không ở chế độ Hiện All, tránh làm xáo trộn phiên đang auto.
        if self.bots or self.show_all_mode or self._fallback_mode:
            return
        try:
            live = {w["hwnd"] for w in get_controller().list_windows()
                    if w["is_game"]}
        except Exception:
            return
        # Chỉ quét lại khi có cửa sổ MỚI. Cửa sổ đã chết do _prune_dead_windows
        # dọn, nên không cần quét lại chỉ vì lần liệt kê này thiếu 1 cửa sổ.
        known = {w["hwnd"] for w in self.windows}
        if live - known:
            self.scan_windows()

    def _prune_dead_windows(self):
        """Bỏ các dòng của cửa sổ game đã đóng (client thoát / crash).

        Bảng nhân vật chỉ được vẽ lại khi bấm Quét, nên nếu người dùng đóng
        bớt client thì các dòng cũ vẫn nằm đó như "tab ma". Dọn mỗi 3 giây.
        """
        dead = [w for w in self.windows if not win32gui.IsWindow(w["hwnd"])]
        if not dead:
            return
        dead_hwnds = {w["hwnd"] for w in dead}
        for hwnd in dead_hwnds:
            bot = self.bots.pop(hwnd, None)
            if bot is not None:
                try:
                    bot.stop()
                except Exception:
                    pass
            self.account_train.pop(hwnd, None)
            self.account_selling.pop(hwnd, None)
            self.account_start_times.pop(hwnd, None)
            self.emu_hwnd.pop(emu_id_for_hwnd(hwnd), None)
            self._block_toast_at.pop(hwnd, None)

        self.windows = [w for w in self.windows if w["hwnd"] not in dead_hwnds]
        alive = [w["hwnd"] for w in self.windows]
        if self.active_hwnd in dead_hwnds or self.active_hwnd not in alive:
            self.active_hwnd = alive[0] if alive else None
        if self.selected_hwnd in dead_hwnds or self.selected_hwnd not in alive:
            self.selected_hwnd = self.active_hwnd
        self.main_hwnd = self.active_hwnd
        self.sub_hwnds = [h for h in alive if h != self.active_hwnd]

        ordered = sorted(self.windows,
                         key=lambda x: (-(x["w"] * x["h"]), x["hwnd"]))
        self._populate_table(ordered)
        self._rebuild_win_combo()
        self._rebuild_chart_combo()
        self._refresh_slot_labels()
        self._sync_click_block()
        self.append_log(
            "🧹 Đã bỏ {} cửa sổ đã đóng: {}".format(
                len(dead_hwnds),
                ", ".join(f"0x{h:X}" for h in sorted(dead_hwnds))),
            "WARNING")

    def scan_windows(self):
        self.show_all_mode = False
        ctrl = get_controller()
        try:
            all_wins = ctrl.list_windows()
        except Exception as e:
            self.append_log(f"Quét cửa sổ thất bại: {e}", "ERROR")
            return

        game_wins = [w for w in all_wins if w["is_game"]]
        if game_wins:
            wins = game_wins
            self._fallback_mode = False
        else:
            # Không nhận diện được client game → chỉ liệt kê cửa sổ CÓ THỂ là
            # game; loại hẳn app desktop (Edge/VS Code/cmd/Explorer…) để bảng
            # nhân vật không sinh dòng rác khi đã tắt hết client.
            wins = [w for w in all_wins
                    if not ctrl.is_non_game_window(w.get("title"),
                                                   w.get("exe"))]
            self._fallback_mode = bool(wins)

        if all_wins:
            preview = " | ".join(w["title"][:24] for w in all_wins[:8])
            self.append_log(f"Ứng viên ({len(all_wins)}): {preview}")

        # Lần quét này có thể không thấy 1 cửa sổ (client đang nạp map /
        # minimize / đang đổi độ phân giải). Không được xoá nó khỏi bảng,
        # nếu không "2 tab" sẽ tụt còn 1 và acc đó mất khỏi arranger/bot.
        if not self._fallback_mode:
            seen = {w["hwnd"] for w in wins}
            kept = []
            for w in self.windows:
                h = w["hwnd"]
                if h in seen or not win32gui.IsWindow(h):
                    continue
                kept.append(w)
                seen.add(h)
            if kept:
                wins = wins + kept
                self.append_log(
                    "Giữ lại cửa sổ đã biết (lần quét này không thấy): "
                    + ", ".join(f"0x{w['hwnd']:X}" for w in kept), "WARNING")

        self.windows = wins
        if not wins:
            self.main_hwnd = None
            self.sub_hwnds = []
            self.active_hwnd = None
            self.lbl_placeholder.setVisible(True)
            self._populate_table([])
            self._rebuild_win_combo()
            self._rebuild_chart_combo()
            self.append_log(
                "Không thấy cửa sổ game nào — hãy mở game trước"
                + (f" (đã bỏ qua {len(all_wins)} cửa sổ app khác)."
                   if all_wins else "."),
                "WARNING")
            return

        self.lbl_placeholder.setVisible(False)
        ordered = sorted(wins, key=lambda x: (-(x["w"] * x["h"]), x["hwnd"]))
        hwnds = [w["hwnd"] for w in ordered]
        logging.info("[Scan] %d cửa sổ game: %s", len(hwnds),
                     ", ".join(f"0x{h:X}" for h in hwnds))

        if self._fallback_mode:
            if self.active_hwnd not in hwnds:
                self.main_hwnd = None
                self.sub_hwnds = []
                self.active_hwnd = None
            self.append_log(
                "Không tự nhận diện được tên game — liệt kê tất cả cửa sổ. "
                "Chọn đúng cửa sổ game ở cột [Tab] để đưa vào KHU VỰC GAME.",
                "WARNING")
        else:
            if self.active_hwnd not in hwnds:
                self.active_hwnd = hwnds[0]
            self.main_hwnd = self.active_hwnd
            self.sub_hwnds = [h for h in hwnds if h != self.active_hwnd]
            if self.selected_hwnd is None:
                self.selected_hwnd = self.active_hwnd

            # Ép MỌI tab về đúng khung 1280x720 ngay khi bấm Quét (yêu cầu
            # 2026-11-24). Game có thể tự đổi cỡ (fullscreen / đổi độ phân
            # giải) trong lúc arranger tạm nhường (chế độ Hiện All, tool ẩn);
            # ép tại đây để lần chụp/click đầu tiên đã đúng hệ 720. Chỉ
            # SetWindowPos + SWP_NOACTIVATE → không chiếm chuột/focus.
            sizes = {}
            changed, failed = [], []
            for h in hwnds:
                try:
                    c = controller_for_hwnd(h)
                    ok, (cw0, ch0), (cw, ch) = c.force_client_size(
                        GAME_FIXED_W, GAME_FIXED_H)
                except Exception:
                    continue
                sizes[h] = (cw, ch)
                if ok:
                    if (cw, ch) != (cw0, ch0):
                        changed.append(h)
                        self.append_log(
                            f"📐 0x{h:X}: ép khung {cw0}x{ch0} → {cw}x{ch}")
                else:
                    failed.append(h)
                    self.append_log(
                        f"⚠️ 0x{h:X}: chưa ép được {GAME_FIXED_W}x"
                        f"{GAME_FIXED_H} (đang {cw}x{ch})", "WARNING")
                    if h not in self._resolution_warned:
                        self._resolution_warned.add(h)
                        try:
                            if c.write_resolution(GAME_FIXED_W,
                                                  GAME_FIXED_H):
                                self.append_log(
                                    f"Đã ghi registry 1280x720 cho 0x{h:X} "
                                    f"— cần restart game 1 lần.", "WARNING")
                        except Exception:
                            pass
            for w in wins:
                if w["hwnd"] in sizes:
                    w["w"], w["h"] = sizes[w["hwnd"]]
            if changed or failed:
                self.append_log(
                    f"📐 Khung hình: {len(hwnds) - len(failed)}/"
                    f"{len(hwnds)} tab đúng {GAME_FIXED_W}x{GAME_FIXED_H}"
                    + (f", vừa chỉnh {len(changed)}" if changed else ""),
                    "WARNING" if failed else "ACTION")

        self._update_capture_mode()
        self._populate_table(ordered)
        self._rebuild_win_combo()
        self._rebuild_chart_combo()
        main_txt = (f"0x{self.active_hwnd:X}" if self.active_hwnd
                    else "(chưa chọn)")
        self.append_log(
            f"Quét thấy {len(wins)} cửa sổ. Đang hiển thị: {main_txt} "
            f"({len(self.game_hwnds())} cửa sổ: 1 MAIN + "
            f"{min(5, max(0, len(self.game_hwnds()) - 1))} SUB).")
        self._refresh_slot_labels()
        self._sync_click_block()
        self._scan_char_names(hwnds)

    def _update_capture_mode(self):
        hwnds = self.game_hwnds()
        multi = len(hwnds) > 1
        for h in hwnds:
            try:
                controller_for_hwnd(h).allow_screen_fallback = not multi
            except Exception:
                pass

    def _refresh_slot_labels(self):
        """Ghi tên acc + trạng thái vào thẻ MAIN/SUB (SUB chỉ để bấm đổi)."""
        if not hasattr(self, 'sub_slots'):
            return
        main_txt = "MAIN — chưa có cửa sổ game"
        if self.active_hwnd:
            crown = ""
            if (getattr(self, 'pool_enabled', False)
                    and self.active_hwnd == getattr(self, 'pool_leader', None)):
                crown = "👑 "
            main_txt = f"{crown}MAIN — {self._acc_label(self.active_hwnd)}"
        self.lbl_placeholder.setText(main_txt)
        # Luôn hiện: cửa sổ game (topmost) che mất khi đang hiển thị, còn khi
        # game bị ẩn tạm thì vẫn thấy tên acc thay vì ô trống.
        self.lbl_placeholder.setVisible(True)
        others = [h for h in self.game_hwnds() if h != self.active_hwnd]
        pool = getattr(self, 'pool_subs', None) or []
        if getattr(self, 'pool_enabled', False) and pool:
            # Phụ của nhóm đứng trước theo đúng thứ tự cấu hình; acc ngoài
            # nhóm (vd acc 7) lấp các ô còn trống để vẫn xem được.
            subs = [h for h in pool if h in others]
            subs += [h for h in others if h not in subs]
        else:
            subs = others
        for i, slot in enumerate(self.sub_slots):
            if i < len(subs):
                hwnd = subs[i]
                slot.slot_hwnd = hwnd
                if slot.preview_hwnd not in (None, hwnd):
                    slot.clear_preview()
                slot.lbl.setText(
                    f"SUB {i + 1} — {self._acc_label(hwnd)}\n"
                    f"{self._slot_state_text(hwnd)}")
                slot._relayout()
            else:
                slot.slot_hwnd = None
                slot.clear_preview()
                slot.lbl.setText(f"SUB {i + 1}")

    def _update_preview_flag(self):
        """Bật/tắt mirror ô SUB theo trạng thái tool (tiết kiệm CPU)."""
        slots = getattr(self, 'sub_slots', None) or []
        strip_ok = getattr(self, 'sub_strip', None) is not None \
            and self.sub_strip.isVisible()
        self._preview_on = bool(slots and strip_ok and self.isVisible()
                                and not self.isMinimized()
                                and not self.show_all_mode
                                and self._fg_matches_windows())

    def _on_sub_frame(self, hwnd, frame):
        slot = None
        for s in self.sub_slots:
            if s.slot_hwnd == hwnd:
                slot = s
                break
        if slot is None:
            return
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            img = QImage(rgb.data, w, h, int(rgb.strides[0]),
                         QImage.Format_RGB888).copy()
            slot.set_preview(hwnd, QPixmap.fromImage(img))
        except Exception:
            pass

    def _slot_state_text(self, hwnd):
        bot = self.bots.get(hwnd)
        if bot is not None and getattr(bot, 'is_paused', False):
            return "⏸ Tạm dừng"
        if bot is not None:
            return "⏱️ Đang chạy"
        return "⏹ Chưa chạy"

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
        sync = getattr(self, '_sync_team_cfg', None)
        if sync is not None:
            sync()

    def _sync_config_win(self):
        if self.selected_hwnd is None:
            return
        self.cb_config_win.blockSignals(True)
        for i in range(self.cb_config_win.count()):
            if self.cb_config_win.itemData(i) == self.selected_hwnd:
                self.cb_config_win.setCurrentIndex(i)
                break
        self.cb_config_win.blockSignals(False)

    def _on_config_win_changed(self, idx):
        if idx < 0:
            return
        hwnd = self.cb_config_win.itemData(idx)
        if hwnd:
            self._set_active(hwnd)
        sync = getattr(self, '_sync_team_cfg', None)
        if sync is not None:
            sync(hwnd)

    def _on_radio_clicked(self, btn):
        hwnd = btn.property("hwnd")
        if hwnd is None:
            return
        self._set_active(hwnd)
