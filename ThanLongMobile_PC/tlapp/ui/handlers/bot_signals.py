"""Slot nhan tin hieu tu PCAutoThread.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UIBotSignals:
    def _on_bot_log(self, t, level, msg):
        self.append_log(f"[{t}] {msg}", level)

    def _hide_progress_of(self, hwnd):
        """Dồn vàng khoá → chỉ hiện dòng tiến trình của nhóm trưởng."""
        return (hwnd is not None
                and getattr(self, 'pool_enabled', False)
                and hwnd != getattr(self, 'pool_leader', None))

    def _on_user_log(self, t, msg, is_step, hwnd=None):
        if self._hide_progress_of(hwnd):
            return
        self.append_progress(f"[{t}] {msg}", is_step)

    def _on_phase(self, phase, hwnd=None):
        if self._hide_progress_of(hwnd):
            return
        self.append_progress(f"→ {phase}", is_step=True)

    def _on_request_activate(self, emu_id):
        # Bot xin đưa cửa sổ của mình lên — nhưng KHÔNG đổi MAIN đang xem.
        # Arranger tự đặt cửa sổ acc phụ ở nền (HWND_BOTTOM, click-through).
        logging.debug(f"[Activate] yêu cầu hiển thị {emu_id} — giữ MAIN")

    def _on_p4_turn(self, emu_id, acquired):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        if acquired:
            self._set_status(hwnd, "🎫 Đến lượt bán đồ", "#FBBF24")
        else:
            self._set_status(hwnd, "🏁 Đã bán xong", "#38BDF8")

    def _on_countdown(self, emu_id, elapsed, total):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self._set_status(hwnd, f"⏳ {elapsed} / {total}", "#F59E0B")

    def _on_train_state(self, emu_id, is_training):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self.account_train[hwnd] = bool(is_training)
        if is_training:
            self.account_selling[hwnd] = False
        else:
            self.account_selling[hwnd] = True
        self._refresh_row_buttons(hwnd)

    def _on_money_earned(self, emu_id, delta):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        try:
            new_total = self.account_money_earned.get(hwnd, 0) + int(delta)
            self.account_money_earned[hwnd] = new_total
            self._update_gold_cell(hwnd)

            start = self.account_start_times.setdefault(hwnd, time.time())
            elapsed_hours = (time.time() - start) / 3600.0
            history = self.account_money_history.setdefault(hwnd, [(0.0, 0.0)])
            history.append((elapsed_hours, money_in_vang(new_total)))

            if self.cb_chart.currentData() == hwnd:
                self._update_chart(hwnd)
        except Exception as e:
            logging.warning(f"[Money UI] lỗi: {e}")

    def _on_money_sum(self, emu_id, total, cycles, deltas):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self.money_summary[hwnd] = {
            'total': total, 'cycles': cycles, 'deltas': deltas}
        logging.info(f"[Money] tổng kết 0x{self._short_id(hwnd)}: "
                     f"{format_money(total)} / {cycles} chu kỳ")

    def _on_gold_update(self, emu_id, gold):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        self.account_gold[hwnd] = int(gold)
        self._update_gold_cell(hwnd)

    def _on_char_info(self, emu_id, info):
        hwnd = self._hwnd_for_emu(emu_id)
        if hwnd is None:
            return
        name = info.get('name')
        if name:
            self.account_names[hwnd] = name
            row = self.row_of_hwnd.get(hwnd, -1)
            if row >= 0:
                item = self.table.item(row, COL_NAME)
                if item is not None:
                    item.setText(name)
            idx = self.cb_chart.findData(hwnd)
            if idx >= 0:
                self.cb_chart.setItemText(idx, self._acc_label(hwnd))
            one_cb = getattr(self, 'cb_auto_one_win', None)
            if one_cb is not None:
                i = one_cb.findData(hwnd)
                if i >= 0:
                    one_cb.setItemText(i, self._auto_one_tag(hwnd))
                self._refresh_auto_one_label()
        if info.get('gold') is not None:
            self.account_gold[hwnd] = int(info['gold'])
            self._update_gold_cell(hwnd)

    def _on_bot_finished(self, emu_id):
        hwnd = self._hwnd_for_emu(emu_id)
        bot = self.bots.get(hwnd) if hwnd is not None else None
        if bot is not None:
            try:
                if bot.isRunning():
                    bot.wait(500)
            except Exception:
                pass
            self.bots.pop(hwnd, None)
        self.account_train.pop(hwnd, None)
        self.account_selling.pop(hwnd, None)
        self.account_start_times.pop(hwnd, None)
        self._sync_click_block()

        if hwnd is not None:
            self._set_status(hwnd, "Chưa Bật Auto", "#9CA3AF")
            self._refresh_row_buttons(hwnd)
            self.append_progress(f"✔ Kết thúc 0x{self._short_id(hwnd)}")

        # Dừng tab trưởng = dừng cả nhóm (bot_control._stop_auto_worker):
        # chờ đủ thành viên rồi hiện MỘT popup tổng hợp của nhóm, không
        # popup lẻ từng acc (chốt 29/11).
        pending_all = hwnd in self._stop_pending
        pending_group = hwnd in self._stop_group_pending
        if pending_all:
            self._stop_pending.discard(hwnd)
        if pending_group:
            self._stop_group_pending.discard(hwnd)

        if pending_all:
            if not self._stop_pending and self._stopping_all:
                self._stopping_all = False
                self._stop_group_pending.clear()
                self._stop_group_members = set()
                QTimer.singleShot(300, self._show_all_money_summary)
            return

        if pending_group:
            if not self._stop_group_pending:
                members = set(self._stop_group_members)
                self._stop_group_members = set()
                QTimer.singleShot(
                    300,
                    lambda m=members: self._show_all_money_summary(
                        header="ĐÃ DỪNG AUTO CẢ NHÓM", only=m))
            return

        if not self._stopping_all and hwnd is not None:
            QTimer.singleShot(
                350, lambda h=hwnd: self._show_money_summary_popup(h))
