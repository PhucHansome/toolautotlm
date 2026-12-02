"""Bang nhan vat: do du lieu, cap nhat vang/trang thai.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UITable:
    def _populate_table(self, wins):
        # Dựng lại bảng phải chặn tín hiệu: các widget (radio, spin, check)
        # phát tín hiệu trong lúc dựng lại sẽ tự đổi cửa sổ MAIN.
        self.table.blockSignals(True)
        # Lưu trạng thái cũ để không mất cấu hình khi quét lại
        old = {}
        for hwnd in list(self.cycle_spins.keys()):
            try:
                old[hwnd] = {
                    'cycle': self.cycle_spins[hwnd].value(),
                    'heal': self.heal_checks[hwnd].isChecked(),
                }
            except Exception:
                pass

        for b in list(self.radio_group.buttons()):
            self.radio_group.removeButton(b)
        self.table.setRowCount(0)
        self.table_radios.clear()
        self.row_of_hwnd.clear()
        self.table_play_buttons.clear()
        self.table_stop_buttons.clear()
        self.table_pause_buttons.clear()
        self.table_sell_buttons.clear()
        self.table_close_buttons.clear()
        self.heal_checks.clear()
        self.cycle_spins.clear()

        for w in wins:
            r = self.table.rowCount()
            self.table.insertRow(r)
            hwnd = w["hwnd"]
            self.row_of_hwnd[hwnd] = r
            self.emu_hwnd[emu_id_for_hwnd(hwnd)] = hwnd
            prev = old.get(hwnd, {})

            # COL_TAB: Tab
            radio = QRadioButton()
            radio.setProperty("hwnd", hwnd)
            self.radio_group.addButton(radio)
            self.table.setCellWidget(r, COL_TAB, self._center_widget(radio))
            self.table_radios[hwnd] = radio

            # COL_NAME: Tên (kèm ID trong tooltip — bỏ cột ID cho gọn)
            name_item = QTableWidgetItem(
                self.account_names.get(hwnd) or f"0x{self._short_id(hwnd)}")
            name_item.setToolTip(
                f"0x{self._short_id(hwnd)} — {w['title']}")
            self.table.setItem(r, COL_NAME, name_item)

            # COL_GOLD: số vàng trong ví hiện tại (game)
            earned = self.account_money_earned.get(hwnd, 0)
            cur_gold = self.account_gold.get(hwnd)
            if cur_gold is not None:
                gold = QTableWidgetItem(_fmt_vang(cur_gold))
                gold.setForeground(QColor("#FBBF24"))
                tip = f"Ví hiện tại: {format_money(cur_gold)}"
            else:
                gold = QTableWidgetItem("—")
                gold.setForeground(QColor("#9CA3AF"))
                tip = "Ví: chưa đọc được"
            if earned:
                tip += f"\nTổng kiếm được: {format_money(earned)}"
            gold.setToolTip(tip)
            self.table.setItem(r, COL_GOLD, gold)

            # COL_HEAL: Trị liệu
            heal = QCheckBox()
            heal.setChecked(prev.get('heal', True))
            heal.setToolTip(
                "Tick = bật Trị liệu (P4 đi đường vòng qua NPC Trị liệu).\n"
                "Khoá khi có acc đang chạy.")
            heal.stateChanged.connect(
                lambda st, h=hwnd: self._on_healing_changed(h, st))
            self.table.setCellWidget(r, COL_HEAL, self._center_widget(heal))
            self.heal_checks[hwnd] = heal
            self.account_healing[hwnd] = heal.isChecked()

            # COL_CYCLE: Chu kì
            spin = QSpinBox()
            spin.setRange(MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES)
            spin.setValue(prev.get('cycle',
                                   self.account_cycles.get(
                                       hwnd, DEFAULT_CYCLE_MINUTES)))
            spin.setButtonSymbols(QSpinBox.NoButtons)
            spin.valueChanged.connect(
                lambda val, h=hwnd: self._on_cycle_changed(h, val))
            self.table.setCellWidget(r, COL_CYCLE, spin)
            self.cycle_spins[hwnd] = spin
            self.account_cycles[hwnd] = spin.value()

            # COL_STATUS
            running = hwnd in self.bots and self.bots[hwnd].isRunning()
            status = QTableWidgetItem(
                "⏱️ Đang chạy" if running else "Chưa Bật Auto")
            status.setForeground(QColor("#F59E0B" if running else "#9CA3AF"))
            self.table.setItem(r, COL_STATUS, status)

            # COL_TRAIN: pause + sell
            train_w = QWidget()
            train_l = QHBoxLayout(train_w)
            train_l.setContentsMargins(0, 0, 0, 0)
            train_l.setSpacing(2)
            btn_pause = QPushButton("⏸")
            btn_pause.setFixedSize(21, 22)
            btn_pause.setStyleSheet(DISABLED_BTN_STYLE)
            btn_pause.setEnabled(False)
            btn_pause.clicked.connect(
                lambda _, h=hwnd: self._toggle_pause_auto(h))
            btn_sell = QPushButton("💰")
            btn_sell.setFixedSize(21, 22)
            btn_sell.setStyleSheet(DISABLED_BTN_STYLE)
            btn_sell.setEnabled(False)
            btn_sell.clicked.connect(
                lambda _, h=hwnd: self._trigger_force_sell(h))
            train_l.addWidget(btn_pause)
            train_l.addWidget(btn_sell)
            self.table.setCellWidget(r, COL_TRAIN, train_w)
            self.table_pause_buttons[hwnd] = btn_pause
            self.table_sell_buttons[hwnd] = btn_sell

            # COL_ACTION: play + stop + close
            act_w = QWidget()
            act_l = QHBoxLayout(act_w)
            act_l.setContentsMargins(0, 0, 0, 0)
            act_l.setSpacing(2)
            btn_play = QPushButton("▶")
            btn_play.setFixedSize(21, 22)
            btn_play.setStyleSheet(
                DISABLED_BTN_STYLE if running else PLAY_ENABLED_STYLE)
            btn_play.setEnabled(not running)
            btn_play.clicked.connect(
                lambda _, h=hwnd: self._start_auto_worker(h))
            btn_stop = QPushButton("■")
            btn_stop.setFixedSize(21, 22)
            btn_stop.setStyleSheet(
                STOP_ENABLED_STYLE if running else DISABLED_BTN_STYLE)
            btn_stop.setEnabled(running)
            btn_stop.clicked.connect(
                lambda _, h=hwnd: self._stop_auto_worker(h))
            btn_close = QPushButton("✕")
            btn_close.setFixedSize(21, 22)
            btn_close.setStyleSheet(CLOSE_BTN_STYLE)
            btn_close.setToolTip(
                "Tắt hẳn client này: dừng bot (nếu đang chạy) rồi đóng "
                "cửa sổ game.")
            btn_close.clicked.connect(
                lambda _, h=hwnd: self._close_client(h))
            act_l.addWidget(btn_play)
            act_l.addWidget(btn_stop)
            act_l.addWidget(btn_close)
            self.table.setCellWidget(r, COL_ACTION, act_w)
            self.table_play_buttons[hwnd] = btn_play
            self.table_stop_buttons[hwnd] = btn_stop
            self.table_close_buttons[hwnd] = btn_close

        if self.selected_hwnd in self.table_radios:
            self.table_radios[self.selected_hwnd].setChecked(True)
        self.table.blockSignals(False)
        self._refresh_all_rows()
        self._refresh_pool_bar()
        self._sync_heal_all()
        # Bảng dựng lại (quét lại cửa sổ) → giữ acc con khớp màn hình chính.
        apply_sync = getattr(self, '_apply_sync_cfg', None)
        if apply_sync is not None and getattr(self, 'sync_cfg_enabled', False):
            apply_sync()
        refresh_one = getattr(self, '_refresh_auto_one_combo', None)
        if refresh_one is not None:
            refresh_one()
        # Cửa sổ trong bảng đổi → nạp lại Trị-liệu-tổ-đội + lời mời của
        # cửa sổ đang chọn ở vùng Cấu hình chuỗi Auto.
        sync_team = getattr(self, '_sync_team_cfg', None)
        if sync_team is not None:
            sync_team()

    def _place_heal_header_cb(self):
        """Neo checkbox tổng Trị liệu vào header cột COL_HEAL (góc trái)."""
        cb = getattr(self, 'chk_heal_all', None)
        if cb is None:
            return
        hdr = self.table.horizontalHeader()
        x = hdr.sectionViewportPosition(COL_HEAL) + 2
        y = max(0, (hdr.height() - cb.height()) // 2)
        cb.move(x, y)

    def _sync_heal_all(self):
        """Checkbox tổng chỉ tích khi MỌI acc đều tích Trị liệu."""
        cb = getattr(self, 'chk_heal_all', None)
        if cb is None or getattr(self, '_heal_all_syncing', False):
            return
        states = [c.isChecked() for c in self.heal_checks.values()]
        self._heal_all_syncing = True
        try:
            cb.blockSignals(True)
            cb.setChecked(bool(states) and all(states))
            cb.blockSignals(False)
        finally:
            self._heal_all_syncing = False

    def _on_heal_all_toggled(self, checked):
        if getattr(self, '_heal_all_syncing', False):
            return
        for cb in list(self.heal_checks.values()):
            if cb.isChecked() != checked:
                cb.setChecked(checked)   # stateChanged → _on_healing_changed
        self.append_log(
            f"🩹 Trị liệu → {'BẬT' if checked else 'TẮT'} toàn bộ "
            f"({len(self.heal_checks)} acc)", "ACTION")
        self._sync_heal_all()

    def _rebuild_chart_combo(self):
        self.cb_chart.blockSignals(True)
        self.cb_chart.clear()
        wins = list(self.windows)
        # Dồn vàng khoá: chỉ nhóm trưởng bán đồ → biểu đồ chỉ theo trưởng
        # (chốt 24/11, phụ không cần hiển thị).
        leader = getattr(self, 'pool_leader', None)
        if (getattr(self, 'pool_enabled', False)
                and any(w["hwnd"] == leader for w in wins)):
            wins = [w for w in wins if w["hwnd"] == leader]
        for w in wins:
            self.cb_chart.addItem(self._acc_label(w["hwnd"]), w["hwnd"])
        self.cb_chart.blockSignals(False)
        if self.cb_chart.count():
            self._on_chart_changed(self.cb_chart.currentIndex())
        else:
            self._update_chart(None)

    def _row_busy(self, hwnd):
        bot = self.bots.get(hwnd)
        return bot is not None and bot.isRunning()

    def _update_gold_cell(self, hwnd):
        row = self.row_of_hwnd.get(hwnd, -1)
        if row < 0:
            return
        earned = self.account_money_earned.get(hwnd, 0)
        item = self.table.item(row, COL_GOLD)
        if item is None:
            return
        cur = self.account_gold.get(hwnd)
        if cur is not None:
            item.setText(_fmt_vang(cur))
            item.setForeground(QColor("#FBBF24"))
            tip = f"Ví hiện tại: {format_money(cur)}"
        else:
            item.setText("—")
            item.setForeground(QColor("#9CA3AF"))
            tip = "Ví: chưa đọc được"
        if earned:
            tip += f"\nTổng kiếm được: {format_money(earned)}"
        item.setToolTip(tip)

    def _set_status(self, hwnd, text, color):
        row = self.row_of_hwnd.get(hwnd, -1)
        if row < 0 or row >= self.table.rowCount():
            return
        item = QTableWidgetItem(text)
        item.setForeground(QColor(color))
        item.setToolTip(text)   # trạng thái dài sẽ elide → xem đủ khi rê chuột
        self.table.setItem(row, COL_STATUS, item)

    def _refresh_all_rows(self):
        for hwnd in list(self.row_of_hwnd.keys()):
            self._refresh_row_buttons(hwnd)

    def _refresh_row_buttons(self, hwnd):
        running = self._row_busy(hwnd)
        pool_on = bool(getattr(self, 'pool_enabled', False))
        pool_sub = (pool_on
                    and hwnd in (getattr(self, 'pool_subs', None) or []))
        # Bật Dồn vàng khoá → chỉ nhóm đã cấu hình (1 trưởng + tối đa 5
        # phụ) được ▶; acc ngoài nhóm bị khoá nút (chốt 24/11).
        pool_outsider = (pool_on and not pool_sub
                         and hwnd != getattr(self, 'pool_leader', None))
        play = self.table_play_buttons.get(hwnd)
        stop = self.table_stop_buttons.get(hwnd)
        pause = self.table_pause_buttons.get(hwnd)
        sell = self.table_sell_buttons.get(hwnd)
        spin = self.cycle_spins.get(hwnd)

        if play:
            # Bật Dồn vàng khoá → ▶ ở tab phụ bị khoá (chỉ ▶ tab trưởng);
            # acc ngoài nhóm cũng khoá (phải thêm vào nhóm ở ⚙ Cấu hình).
            play.setEnabled(not running and not pool_sub and not pool_outsider)
            play.setStyleSheet(
                DISABLED_BTN_STYLE if (running or pool_sub or pool_outsider)
                else PLAY_ENABLED_STYLE)
            play.setToolTip(
                "Acc phụ khởi động cùng nhóm — bấm ▶ ở tab nhóm trưởng"
                if pool_sub else
                "Acc không thuộc nhóm Dồn vàng khoá — bấm ⚙ Cấu hình để "
                "thêm vào nhóm rồi ▶ ở tab trưởng"
                if pool_outsider else "Bật auto cho acc này")
        if stop:
            stop.setEnabled(running)
            stop.setStyleSheet(
                STOP_ENABLED_STYLE if running else DISABLED_BTN_STYLE)
        # Chu kì / Trị liệu chỉnh ĐỘC LẬP theo TỪNG dòng: acc này đang chạy
        # không khoá acc khác. Đổi vẫn đẩy "live" vào bot đang chạy
        # (_on_cycle_changed / _on_healing_changed).
        if spin:
            spin.setEnabled(True)
        cb = self.heal_checks.get(hwnd)
        if cb is not None:
            cb.setEnabled(True)

        bot = self.bots.get(hwnd)
        paused = bot.is_paused if bot else False
        train = self.account_train.get(hwnd, False)
        selling = self.account_selling.get(hwnd, False)
        # Trưởng đang rảnh chờ phụ: mở ⏸ (thao tác tay) + 💰 (ép phụ xin
        # lượt) dù không còn train — yêu cầu 2026-11-25.
        waiting = bool(getattr(bot, 'pool_waiting', False))

        if pause:
            if running and (not selling or waiting):
                pause.setEnabled(True)
                pause.setText("▶" if paused else "⏸")
                pause.setStyleSheet(
                    PLAY_ENABLED_STYLE if paused else PAUSE_ON_STYLE)
            else:
                pause.setEnabled(False)
                pause.setText("⏸")
                pause.setStyleSheet(DISABLED_BTN_STYLE)

        if sell:
            if running and not paused and ((train and not selling) or waiting):
                sell.setEnabled(True)
                sell.setStyleSheet(SELL_ON_STYLE)
            else:
                sell.setEnabled(False)
                sell.setStyleSheet(DISABLED_BTN_STYLE)
            if pool_sub:
                tip = "Về giao dịch với nhóm trưởng (thay vì bán đồ)"
            elif pool_on and hwnd == getattr(self, 'pool_leader', None):
                tip = ("Về bán đồ ngay — và ép toàn bộ phụ lần lượt về "
                       "giao dịch")
            else:
                tip = "Về bán đồ ngay (bỏ qua countdown)"
            sell.setToolTip(tip)

        self._refresh_config_lock()
        self._refresh_slot_labels()
