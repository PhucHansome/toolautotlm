"""Nut dieu khien bot + cau hinh + dong bo nhom.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


# 💰 tab trưởng = cả nhóm lần lượt về giao dịch (yêu cầu 2026-11-25).
# Giãn cách để trưởng kịp nhận phụ kế trước khi phụ tiếp theo xin lượt.
POOL_SELL_CASCADE_S = 2.0
# ⏸/▶ tab trưởng = ⏸/▶ cả nhóm. Giãn nhỏ vì pause() phải dừng scanner
# từng acc (chạy trên UI thread) — đóng băng gần như tức thời.
POOL_PAUSE_CASCADE_S = 0.3


class UIBotControl:
    def _push_live_flags(self, hwnd):
        """Ghi Trị liệu / Tổ đội vào config của bot đang chạy (live)."""
        bot = self.bots.get(hwnd)
        if bot is None or not bot.isRunning():
            return False
        try:
            heal = bool(self.account_healing.get(hwnd, True))
            team = bool(self.account_invite.get(hwnd, False))
            cfg = getattr(bot, 'config', None)
            if not isinstance(cfg, dict):
                return False
            cfg['auto_healing'] = heal
            cfg['auto_invite_team'] = team
            cfg['team_invite_text'] = self._invite_text_for(hwnd)
            self.append_log(
                f"⚙️ 0x{self._short_id(hwnd)} → Trị liệu: "
                f"{'BẬT' if heal else 'TẮT'} | Tổ đội: "
                f"{'BẬT' if team else 'TẮT'} (áp dụng ngay)")
            return True
        except Exception:
            return False

    def _on_healing_changed(self, hwnd, state):
        self.account_healing[hwnd] = bool(state)
        self._push_live_flags(hwnd)
        self._sync_heal_all()
        self._sync_cfg_from_main(hwnd)

    def _on_cycle_changed(self, hwnd, value):
        self.account_cycles[hwnd] = int(value)
        # Đẩy "live" vào bot đang chạy → chu kì kế tiếp dùng ngay số mới
        # (bot đọc config['cycle_minutes'] đầu mỗi countdown).
        bot = self.bots.get(hwnd)
        if bot is not None and bot.isRunning():
            cfg = getattr(bot, 'config', None)
            if isinstance(cfg, dict):
                cfg['cycle_minutes'] = int(value)
                cfg['return_interval_min'] = int(value)
        self._sync_cfg_from_main(hwnd)

    def _on_team_invite_changed(self, hwnd, state):
        self.account_invite[hwnd] = bool(state)
        self._push_live_flags(hwnd)
        self._sync_cfg_from_main(hwnd)

    def _sync_cfg_from_main(self, hwnd):
        """Đổi setting ở CHÍNH màn hình chính → chép sang acc con (nếu tick)."""
        if not getattr(self, 'sync_cfg_enabled', False):
            return
        if hwnd != getattr(self, 'main_hwnd', None):
            return
        self._apply_sync_cfg()

    # ── Tổ đội (vùng Cấu hình chuỗi Auto) — theo CỬA SỔ đang chọn ──
    def _config_hwnd(self):
        cb = getattr(self, 'cb_config_win', None)
        if cb is None or cb.currentIndex() < 0:
            return None
        return cb.currentData()

    def _invite_text_for(self, hwnd):
        if hwnd is None:
            return DEFAULT_TEAM_INVITE_TEXT
        return (self.account_invite_text.get(hwnd)
                or DEFAULT_TEAM_INVITE_TEXT)

    def _sync_team_cfg(self, hwnd=None):
        """Nạp Trị-liệu-tổ-đội + lời mời của cửa sổ đang chọn vào ô cấu hình."""
        chk = getattr(self, 'chk_team_cfg', None)
        if chk is None:
            return
        if hwnd is None:
            hwnd = self._config_hwnd()
        self._team_cfg_syncing = True
        try:
            on = bool(hwnd is not None
                      and self.account_invite.get(hwnd, False))
            chk.blockSignals(True)
            chk.setChecked(on)
            chk.setEnabled(hwnd is not None)
            chk.blockSignals(False)
            btn = getattr(self, 'btn_team_text', None)
            if btn is not None:
                btn.setEnabled(hwnd is not None)
                if hwnd is None:
                    btn.setText("✏ Lời mời…")
                    btn.setToolTip("Chọn 'Cửa sổ' để sửa lời mời Tổ đội")
                else:
                    txt = self._invite_text_for(hwnd)
                    short = txt if len(txt) <= 20 else txt[:19] + "…"
                    btn.setText(f"✏ Lời mời: {short}")
                    btn.setToolTip(f"Lời mời hiện tại:\n{txt}")
        finally:
            self._team_cfg_syncing = False

    def _on_team_cfg_changed(self, state):
        if getattr(self, '_team_cfg_syncing', False):
            return
        hwnd = self._config_hwnd()
        if hwnd is None:
            return
        on = bool(state)
        self.account_invite[hwnd] = on
        self._push_live_flags(hwnd)
        self._sync_cfg_from_main(hwnd)
        self.append_log(
            f"🤝 Tổ đội 0x{self._short_id(hwnd)} → "
            f"{'BẬT' if on else 'TẮT'}", "ACTION")

    def _push_live_team_text(self, hwnd):
        bot = self.bots.get(hwnd)
        if bot is None or not bot.isRunning():
            return
        cfg = getattr(bot, 'config', None)
        if isinstance(cfg, dict):
            cfg['team_invite_text'] = self._invite_text_for(hwnd)

    def _edit_team_text(self):
        """Popup nhập lời mời Tổ đội cho cửa sổ đang chọn (lưu riêng/acc)."""
        from PyQt5.QtWidgets import QDialog, QDialogButtonBox
        hwnd = self._config_hwnd()
        if hwnd is None:
            self._info_popup("Chưa chọn cửa sổ",
                             "Chọn 'Cửa sổ' ở trên trước khi sửa lời mời.",
                             QMessageBox.Warning)
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("✏ Lời mời Tổ đội")
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)
        hint = QLabel(
            f"Nhập lời mời cho <b>{self._acc_label(hwnd)}</b> "
            "(gửi lên kênh Thế Giới khi tự mời đội):")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        edt = QLineEdit(self._invite_text_for(hwnd))
        edt.setPlaceholderText(DEFAULT_TEAM_INVITE_TEXT)
        lay.addWidget(edt)
        btns = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("💾 Lưu")
        btns.button(QDialogButtonBox.Cancel).setText("Hủy")
        lay.addWidget(btns)
        try:
            dlg.setFixedWidth(max(320, int(self.tool_root.width()) - 40))
        except Exception:
            dlg.setFixedWidth(360)
        edt.setFocus()
        edt.selectAll()

        def _save():
            text = (edt.text() or "").strip() or DEFAULT_TEAM_INVITE_TEXT
            self.account_invite_text[hwnd] = text
            self._push_live_team_text(hwnd)
            self._push_live_flags(hwnd)
            self._sync_team_cfg(hwnd)
            self.append_log(
                f"✏ Lời mời Tổ đội 0x{self._short_id(hwnd)}: \"{text}\"",
                "ACTION")
            dlg.accept()

        btns.accepted.connect(_save)
        btns.rejected.connect(dlg.reject)
        self._modal_popup = True
        try:
            dlg.exec_()
        finally:
            self._modal_popup = False
            dlg.deleteLater()

    # ── Nút ✕: tắt hẳn client (dừng bot rồi đóng cửa sổ game) ──
    def _close_client(self, hwnd):
        if hwnd is None:
            return
        # Dừng RIÊNG bot của cửa sổ này (không cascade nhóm) rồi đóng client.
        bot = self.bots.get(hwnd)
        if bot is not None and bot.isRunning():
            bot.stop()
        try:
            clear_train_spot(emu_id=emu_id_for_hwnd(hwnd))
        except Exception:
            pass
        try:
            if win32gui is None or win32con is None:
                self.append_log("⚠️ Thiếu win32 — không đóng được client",
                                "WARNING")
                return
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            self.append_log(
                f"✕ Đóng client 0x{self._short_id(hwnd)}", "WARNING")
        except Exception as e:
            self.append_log(
                f"⚠️ Không đóng được client 0x{self._short_id(hwnd)}: {e}",
                "WARNING")

    # ══════════════════════════════════════════════════════════════
    # Dồn vàng khoá — đúng 1 nhóm: 1 👑 trưởng + tối đa 5 phụ.
    # Acc ngoài nhóm (vd acc 7) vẫn Play/Stop/đổi tab bình thường.
    # Phase UI: mới lưu cấu hình + hiển thị, CHƯA đổi luồng bot.
    # ══════════════════════════════════════════════════════════════

    def _pool_valid(self):
        return (self.pool_leader is not None
                and 1 <= len(self.pool_subs) <= 5)

    def _pool_summary(self):
        if not self._pool_valid():
            return "chưa cấu hình"
        return f"👑 {self._acc_label(self.pool_leader)}"

    # ── Khoá cấu hình khi có acc đang chạy (chốt 2026-11-24) ───────
    # Có acc đang chạy (dù thủ công hay do ▶ trưởng tự bật cả nhóm) →
    # không đổi được nhóm/phân vai/cấu hình dòng. Chỉ mở khoá khi KHÔNG
    # còn acc nào chạy.
    def _any_bot_running(self):
        return any(b.isRunning() for b in self.bots.values())

    def _refresh_config_lock(self):
        locked = self._any_bot_running()
        btn = getattr(self, 'btn_pool_cfg', None)
        if btn is not None:
            btn.setEnabled(not locked)
            btn.setToolTip(
                "⛔ Đang có acc chạy — bấm ⏹ Dừng hết rồi mới sửa cấu hình"
                if locked else "Chọn nhóm trưởng + tối đa 5 acc phụ")
        chk = getattr(self, 'chk_pool', None)
        if chk is not None:
            chk.setEnabled(not locked)
            chk.setToolTip(
                "⛔ Đang có acc chạy — không thể bật/tắt Dồn vàng khoá"
                if locked else
                "Bật = các acc trong nhóm dồn trang bị trong túi về acc "
                "nhóm trưởng; chỉ trưởng bán đồ.\n"
                "▶ tab trưởng = tự ▶ toàn bộ acc phụ (giãn cách "
                f"{START_STAGGER_SEC:.0f}s/acc).")
        sync_chk = getattr(self, 'chk_sync_cfg', None)
        if sync_chk is not None:
            sync_chk.setEnabled(not locked)
        heal_all = getattr(self, 'chk_heal_all', None)
        if heal_all is not None:
            heal_all.setEnabled(not locked and bool(self.heal_checks))
            heal_all.setToolTip(
                "⛔ Đang có acc chạy — không thể bật/tắt Trị liệu hàng loạt"
                if locked else
                "Bật/tắt Trị liệu cho TOÀN BỘ acc.\n"
                "Chỉ tự tích khi mọi acc đều tích — thiếu 1 acc là chưa tích.")

    def _autostart_pool_subs(self):
        """▶ tab trưởng → tự ▶ toàn bộ phụ, giãn cách y như ▶ thủ công."""
        subs = [h for h in (getattr(self, 'pool_subs', None) or [])
                if not self._row_busy(h)]
        if not subs:
            return
        self.append_log(
            f"▶ Nhóm trưởng → tự ▶ {len(subs)} acc phụ "
            f"(giãn cách {START_STAGGER_SEC:.0f}s/acc)", "ACTION")
        self.append_progress(
            f"▶ Dồn vàng khoá: trưởng + {len(subs)} phụ khởi động lần lượt")
        for h in subs:
            self._start_auto_worker(h, _from_leader=True)

    def _on_pool_toggled(self, state):
        want = bool(state)
        cur = bool(getattr(self, 'pool_enabled', False))
        if want != cur and self._any_bot_running():
            self.chk_pool.blockSignals(True)
            self.chk_pool.setChecked(cur)
            self.chk_pool.blockSignals(False)
            self._info_popup(
                "Đang chạy",
                "Có acc đang chạy — bấm ⏹ Dừng hết rồi mới bật/tắt "
                "Dồn vàng khoá.",
                QMessageBox.Warning)
            return
        if want and not self._pool_valid():
            # Chưa có nhóm hợp lệ → bắt buộc mở dialog cấu hình trước.
            self.chk_pool.blockSignals(True)
            self.chk_pool.setChecked(False)
            self.chk_pool.blockSignals(False)
            self.pool_enabled = False
            self._refresh_pool_bar()
            if not self._open_pool_config():
                return
            self.chk_pool.blockSignals(True)
            self.chk_pool.setChecked(True)
            self.chk_pool.blockSignals(False)
            want = True

        self.pool_enabled = want
        if want:
            self.append_log(
                f"🔒 Dồn vàng khoá: BẬT — {self._pool_summary()}", "ACTION")
            # Trưởng là "tab còn lại": đưa lên MAIN để 5 phụ nằm đủ SUB 1..5.
            if self.pool_leader in self.row_of_hwnd:
                self._set_active(self.pool_leader)
        else:
            self.append_log("🔓 Dồn vàng khoá: TẮT", "ACTION")
            if self.pool_leader is not None:
                self.append_log(
                    "ℹ️ Acc đang dở giao dịch/bán sẽ làm xong lượt hiện "
                    "tại rồi mới về luồng thường.", "INFO")
        self._refresh_pool_bar()
        self._refresh_all_rows()      # ▶ tab phụ bật/khoá theo trạng thái
        self._rebuild_chart_combo()   # biểu đồ vàng: chỉ trưởng khi bật
        self._refresh_slot_labels()

    def _refresh_pool_bar(self):
        """Dòng trạng thái nhóm luôn phản ánh cấu hình thực tế."""
        if getattr(self, 'chk_pool', None) is None:
            return
        known = set(self.game_hwnds())
        if self.pool_leader is not None and self.pool_leader not in known:
            self.append_log(
                "⚠️ Cửa sổ nhóm trưởng đã đóng — nhóm Dồn vàng khoá bị xoá.",
                "WARNING")
            self.pool_leader = None
            self.pool_subs = []
        dropped = [h for h in self.pool_subs if h not in known]
        if dropped:
            self.pool_subs = [h for h in self.pool_subs if h in known]
            self.append_log(
                "⚠️ Bỏ " + ", ".join(self._acc_label(h) for h in dropped)
                + " khỏi nhóm (cửa sổ đã đóng).", "WARNING")
        if not self._pool_valid():
            if self.pool_enabled:
                self.pool_enabled = False
                self.chk_pool.blockSignals(True)
                self.chk_pool.setChecked(False)
                self.chk_pool.blockSignals(False)
            self.lbl_pool.setText("Chưa chọn nhóm — bấm ⚙ Cấu hình")
            self.lbl_pool.setToolTip("")
            self.lbl_pool.setStyleSheet(
                "color:#94A3B8; font-size:12px;")
            self._refresh_config_lock()
            return
        self.chk_pool.blockSignals(True)
        self.chk_pool.setChecked(bool(self.pool_enabled))
        self.chk_pool.blockSignals(False)
        summary = self._pool_summary()
        self.lbl_pool.setText(
            f"{summary} ({len(self.pool_subs)}/5)"
            + ("  ✅ đang bật" if self.pool_enabled else "  ⏸ chưa bật"))
        mode_txt = ("cùng train" if getattr(
            self, 'pool_train_with_leader', False) else "không train")
        self.lbl_pool.setToolTip(
            f"{summary}\nTrưởng: {mode_txt} | Điểm chờ: "
            f"{getattr(self, 'pool_wait_cmd', '')}")
        self.lbl_pool.setStyleSheet(
            "color:#22C55E; font-size:12px; font-weight:bold;"
            if self.pool_enabled else "color:#94A3B8; font-size:12px;")
        self._refresh_config_lock()

    def _cfg_dlg(self):
        """Dialog cấu hình đang mở (nhóm Dồn vàng khoá hoặc Đồng bộ)."""
        return (getattr(self, '_pool_cfg_dlg', None)
                or getattr(self, '_sync_cfg_dlg', None))

    def _on_app_state_changed(self, state):
        """Alt+Tab sang app khác → ẩn popup cấu hình; quay lại → hiện lại.

        Dialog có WindowStaysOnTopHint (để không bị cửa sổ game che), nên
        không tự đi theo app khi mất foreground — phải ẩn/hiện tay.
        """
        dlg = self._cfg_dlg()
        if dlg is None:
            return
        if state == Qt.ApplicationActive:
            self._show_pool_cfg_dlg()
        else:
            dlg.hide()
            QTimer.singleShot(300, self._poll_pool_cfg_foreground)

    def _show_pool_cfg_dlg(self):
        dlg = self._cfg_dlg()
        if dlg is None or dlg.isVisible():
            return
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _poll_pool_cfg_foreground(self):
        """Click lại vào tool → hiện popup.

        Cửa sổ chính bị khoá bởi exec_() nên signal activation có thể không
        bắn; so PID cửa sổ foreground với PID tool là chắc chắn nhất.
        """
        dlg = self._cfg_dlg()
        if dlg is None or dlg.isVisible():
            return
        try:
            fg = ctypes.windll.user32.GetForegroundWindow()
            fg_pid = wintypes.DWORD()
            ctypes.windll.user32.GetWindowThreadProcessId(
                fg, ctypes.byref(fg_pid))
            same = fg_pid.value == os.getpid()
        except Exception:
            same = False
        if same:
            self._show_pool_cfg_dlg()
        else:
            QTimer.singleShot(300, self._poll_pool_cfg_foreground)

    def _open_pool_config(self):
        """Dialog chọn nhóm: tick tham gia + tick 👑 cho đúng 1 trưởng."""
        from PyQt5.QtWidgets import QDialog, QDialogButtonBox

        wins = list(self.windows)
        if not wins:
            self._info_popup("Chưa có acc",
                             "Bấm 🔍 Quét để tìm cửa sổ game trước.",
                             QMessageBox.Information)
            return False

        # Khoá cấu hình khi BẤT KỲ acc nào đang chạy (chốt 2026-11-24).
        if self._any_bot_running():
            self._info_popup(
                "Đang chạy",
                "Đang có acc chạy — bấm ⏹ Dừng hết rồi mới mở lại "
                "cấu hình nhóm.\n"
                "Lưu ý: ■ Dừng tab trưởng = dừng toàn bộ thành viên nhóm.",
                QMessageBox.Warning)
            return False

        dlg = QDialog(self)
        dlg.setWindowTitle("⚙ Cấu hình nhóm — Dồn vàng khoá")
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)

        hint = QLabel(
            "Chỉ dùng <b>1 nhóm</b>: tick 'Tham gia' cho tối đa <b>6 acc</b>, "
            "chọn 👑 cho đúng <b>1 trưởng</b> (radio).<br>"
            "Acc không tick (vd acc 7) vẫn Play / Dừng / đổi tab bình "
            "thường, chỉ không tham gia dồn vàng.")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        tbl = QTableWidget(len(wins), 4)
        tbl.setHorizontalHeaderLabels(
            ["Tham gia", "Trưởng", "Acc", "Trạng thái"])
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tbl.setSelectionMode(QAbstractItemView.NoSelection)
        hdr = tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        tbl.setMinimumHeight(min(260, 30 + 28 * len(wins)))
        tbl.setMaximumHeight(320)

        leader_grp = QButtonGroup(dlg)
        leader_grp.setExclusive(True)
        checks, leader_rbs = {}, {}
        for r, w in enumerate(wins):
            hwnd = w["hwnd"]
            cb = QCheckBox()
            cb.setChecked(hwnd == self.pool_leader
                          or hwnd in self.pool_subs)
            tbl.setCellWidget(r, 0, self._center_widget(cb))
            rb = QRadioButton()
            rb.setChecked(hwnd == self.pool_leader)
            leader_grp.addButton(rb)
            tbl.setCellWidget(r, 1, self._center_widget(rb))
            tbl.setItem(r, 2, QTableWidgetItem(self._acc_label(hwnd)))
            running = (hwnd in self.bots
                       and self.bots[hwnd].isRunning())
            tbl.setItem(r, 3, QTableWidgetItem(
                "⏱️ Đang chạy" if running else "Chưa Bật Auto"))
            checks[hwnd] = cb
            leader_rbs[hwnd] = rb
        lay.addWidget(tbl, 1)

        from tlapp.bot.p_pool import (POOL_WAIT_CMDS, POOL_WAIT_CMD_DEFAULT,
                                      normalize_wait_cmd)

        def _wait_cmd_from_text(text):
            m = re.search(r'@[Gg][Oo][Tt][Oo]_\d+_\d+_\d+', text or '')
            return m.group(0) if m else None

        chk_train = QCheckBox(
            "Nhóm trưởng cùng train (có chu kì riêng; cuối chu kì mới ra "
            "điểm chờ nhận phụ)")
        chk_train.setChecked(bool(
            getattr(self, 'pool_train_with_leader', False)))
        chk_train.setToolTip(
            "Bật = trưởng cày như acc thường, hết chu kì bán lô của mình "
            "rồi nhận các phụ đã xếp lượt.\n"
            "Tắt = trưởng không train, đứng điểm chờ nhận phụ vô hạn.")
        lay.addWidget(chk_train)

        wait_row = QHBoxLayout()
        wait_row.addWidget(QLabel("Điểm chờ:"))
        combo_wait = QComboBox()
        combo_wait.setEditable(True)
        combo_wait.setInsertPolicy(QComboBox.NoInsert)
        for cmd in POOL_WAIT_CMDS:
            p = cmd.split('_')
            label = (f"Đại Lý ({p[2]}, {p[3]})" if len(p) == 4 else cmd)
            combo_wait.addItem(f"{label} — {cmd}", cmd)
        cur_wait = (getattr(self, 'pool_wait_cmd', None)
                    or POOL_WAIT_CMD_DEFAULT)
        idx = combo_wait.findData(cur_wait)
        if idx >= 0:
            combo_wait.setCurrentIndex(idx)
        else:
            combo_wait.setEditText(cur_wait)
        combo_wait.setToolTip(
            "Chỗ trưởng đứng chờ nhận đồ TRONG ĐẠI LÝ. Chọn preset hoặc tự "
            "gõ toạ độ dạng @GOTO_2_x_y (map id 2 = Đại Lý).\n"
            "Phụ chat @GOTO về đúng điểm này để giao dịch.")
        wait_row.addWidget(combo_wait, 1)
        lay.addLayout(wait_row)

        hint_flow = QLabel(
            "Trưởng đứng <b>điểm chờ trong Đại Lý</b> khi rảnh. Phụ hết "
            "chu kì / bấm 💰 → chờ trưởng sẵn sàng → tắt auto → về Đại Lý "
            "(P3) → chat @GOTO điểm chờ → giao dịch → trị liệu → về bãi. "
            "Trưởng nhận xong → <b>Bỏ Lương</b> bán → về lại điểm chờ.")
        hint_flow.setWordWrap(True)
        hint_flow.setStyleSheet("color:#94A3B8; font-size:12px;")
        lay.addWidget(hint_flow)

        lbl_warn = QLabel("")
        lbl_warn.setStyleSheet("color:#F87171; font-size:12px;")
        lbl_warn.setWordWrap(True)
        lay.addWidget(lbl_warn)

        btns = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("💾 Lưu")
        btns.button(QDialogButtonBox.Cancel).setText("Hủy")
        lay.addWidget(btns)

        def _chosen():
            return [w["hwnd"] for w in wins if checks[w["hwnd"]].isChecked()]

        def _leader():
            for w in wins:
                if leader_rbs[w["hwnd"]].isChecked():
                    return w["hwnd"]
            return None

        def _refresh():
            chosen = _chosen()
            leader = _leader()
            err = ""
            if not chosen:
                err = "Chưa chọn acc nào."
            elif len(chosen) > 6:
                err = f"Nhóm tối đa 6 acc (đang chọn {len(chosen)})."
            elif leader is None:
                err = "Phải tick 👑 cho đúng 1 acc (nhóm trưởng)."
            elif leader not in chosen:
                err = "Trưởng phải là acc đã tick 'Tham gia'."
            elif len(chosen) < 2:
                err = "Cần ít nhất 1 trưởng + 1 phụ."
            if not err:
                if normalize_wait_cmd(
                        _wait_cmd_from_text(combo_wait.currentText())) is None:
                    err = ("Điểm chờ phải là @GOTO_2_x_y trong Đại Lý "
                           "(map id 2).")
            lbl_warn.setText(err)
            btns.button(QDialogButtonBox.Save).setEnabled(not err)
            # Đủ 6 acc tham gia → khoá checkbox acc thứ 7 và khoá luôn
            # radio của dòng chưa tham gia (Trưởng chỉ chọn trong 6 acc).
            full = len(chosen) >= 6
            for w in wins:
                h = w["hwnd"]
                cb = checks[h]
                cb.setEnabled(not full or cb.isChecked())
                leader_rbs[h].setEnabled(cb.isChecked() or not full)

        def _on_tick(h, on):
            if not on:
                # Trưởng không còn tham gia → bỏ chọn radio của dòng đó.
                # QRadioButton trong group exclusive bỏ qua setChecked(False)
                # nên phải tạm tắt exclusive rồi bật lại.
                rb = leader_rbs[h]
                if rb.isChecked():
                    leader_grp.setExclusive(False)
                    rb.setChecked(False)
                    leader_grp.setExclusive(True)
            _refresh()

        def _on_leader(h, on):
            if on:
                checks[h].setChecked(True)
            _refresh()

        for w in wins:
            hwnd = w["hwnd"]
            checks[hwnd].toggled.connect(
                lambda on, h=hwnd: _on_tick(h, on))
            leader_rbs[hwnd].toggled.connect(
                lambda on, h=hwnd: _on_leader(h, on))
        combo_wait.currentTextChanged.connect(lambda _t: _refresh())
        _refresh()

        def _save():
            chosen = _chosen()
            leader = _leader()
            self.pool_leader = leader
            self.pool_subs = [h for h in chosen if h != leader]
            self.pool_train_with_leader = bool(chk_train.isChecked())
            self.pool_wait_cmd = (
                normalize_wait_cmd(
                    _wait_cmd_from_text(combo_wait.currentText()))
                or POOL_WAIT_CMD_DEFAULT)
            mode_txt = ("cùng train (chu kì riêng)" if
                        self.pool_train_with_leader else "không train")
            self.append_log(
                f"👑 Nhóm Dồn vàng khoá: {self._pool_summary()}"
                f" | Trưởng: {mode_txt} | Điểm chờ: "
                f"{self.pool_wait_cmd}", "ACTION")
            dlg.accept()

        btns.accepted.connect(_save)
        btns.rejected.connect(dlg.reject)

        # Kích thước popup tính THEO MÁY ĐANG CHẠY, không hard-code:
        #  - Máy 1920: panel tool ~490px → popup rộng ~484px.
        #  - Máy khách 1280x720: chế độ thu gọn, panel nổi bên phải
        #    (~33% bề ngang, tối thiểu 440px) → popup theo đúng panel đó.
        # Bề rộng phải chốt = bề rộng panel: QTableWidget có sizeHint mặc
        # định 256px nên adjustSize() một mình sẽ thu popup nhỏ, cắt chữ.
        anchor = (self.panel_window if (
            self.compact_mode and self.panel_window is not None
        ) else self.tool_root)
        panel_w = int(anchor.width())
        if panel_w <= 0:
            panel_w = 480
        dlg.setFixedWidth(max(280, panel_w - 6))
        dlg.adjustSize()
        hfw = dlg.layout().heightForWidth(dlg.width())
        if hfw > 0 and dlg.height() < hfw:
            dlg.resize(dlg.width(), hfw)   # đủ chỗ cho hint word-wrap
        # Cao tối đa = panel, đồng thời không vượt vùng khả dụng màn hình
        # (máy 1280x720: panel nổi cao đúng bằng màn hình).
        cap_h = max(240, int(anchor.height()) - 16)
        try:
            scr = anchor.screen()
        except Exception:
            scr = None
        scr = scr or QApplication.primaryScreen()
        if scr is not None:
            cap_h = min(cap_h, max(240, scr.availableGeometry().height() - 24))
        if dlg.height() > cap_h:
            dlg.setMaximumHeight(cap_h)
            dlg.adjustSize()
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        dlg.move(
            top_left.x() + max(0, (anchor.width() - dlg.width()) // 2),
            top_left.y() + max(0, (anchor.height() - dlg.height()) // 2))
        self._modal_popup = True
        app = QApplication.instance()
        self._pool_cfg_dlg = dlg
        if app is not None:
            app.applicationStateChanged.connect(self._on_app_state_changed)
        try:
            ok = dlg.exec_() == QDialog.Accepted
        finally:
            if app is not None:
                try:
                    app.applicationStateChanged.disconnect(
                        self._on_app_state_changed)
                except TypeError:
                    pass
            self._pool_cfg_dlg = None
            self._modal_popup = False
            dlg.deleteLater()
        if ok:
            self._refresh_pool_bar()
            self._refresh_all_rows()
            self._rebuild_chart_combo()
            self._refresh_slot_labels()
            if (self.pool_enabled
                    and self.pool_leader in self.row_of_hwnd):
                self._set_active(self.pool_leader)
        return ok

    def _mode_key(self):
        """Tool PC chỉ chạy mode 'Tại bãi' (giống bản LD)."""
        return "full"

    def _build_config(self, hwnd):
        cycle = int(self.account_cycles.get(hwnd, DEFAULT_CYCLE_MINUTES))
        pool_enabled = bool(getattr(self, 'pool_enabled', False))
        pool_subs = list(getattr(self, 'pool_subs', None) or [])
        pool_role = None
        pool_index = 0
        if pool_enabled:
            if hwnd == getattr(self, 'pool_leader', None):
                pool_role = 'leader'
            elif hwnd in pool_subs:
                pool_role = 'sub'
                pool_index = pool_subs.index(hwnd)
        from tlapp.bot.p_pool import POOL_WAIT_CMD_DEFAULT, normalize_wait_cmd
        wait_cmd = (normalize_wait_cmd(getattr(self, 'pool_wait_cmd', None))
                    or POOL_WAIT_CMD_DEFAULT)
        return {
            'adb_path': '',
            'map_id': 'daily',
            'goto_command': (wait_cmd if pool_role == 'sub'
                             else GOTO_DAILY_CMD),
            'goto_sell_command': '@GOTO_2_160_160',
            'cycle_minutes': cycle,
            'sell_slot_delay': 5.0,
            'sell_slot_count': 12,
            'return_interval_min': cycle,
            'auto_heal_hp': False,
            'hp_threshold': 35,
            'auto_create_guild': True,
            'auto_reject_trade': True,
            'auto_reject_invite': True,
            'disable_tap_move': True,
            'disable_double_tap': True,
            'auto_tool': True,
            'auto_invite_team': bool(
                self.account_invite.get(hwnd, False)),
            'team_invite_text': self._invite_text_for(hwnd),
            'auto_healing': bool(
                self.account_healing.get(hwnd, True)),
            'running_acc_count': max(len(self.bots), 1),
            'pool_enabled': pool_enabled,
            'pool_role': pool_role,
            'pool_train_with_leader': bool(
                getattr(self, 'pool_train_with_leader', False)),
            'pool_wait_cmd': wait_cmd,
            'pool_index': pool_index,
            'pool_subs_total': len(pool_subs),
        }

    def _start_auto_worker(self, hwnd, _from_leader=False):
        if hwnd is None:
            self._info_popup("Chưa chọn", "Chọn 1 cửa sổ game trước.",
                             QMessageBox.Warning)
            return
        old = self.bots.get(hwnd)
        if old is not None and old.isRunning():
            self._info_popup("Đang chạy", "Cửa sổ này đang chạy bot.")
            return
        # Yêu cầu 2026-11-24: bật Dồn vàng khoá → phụ chỉ khởi động từ
        # ▶ ở tab nhóm trưởng (trưởng tự bật lần lượt, giãn cách 5s).
        if (_from_leader is False
                and getattr(self, 'pool_enabled', False)
                and hwnd in (getattr(self, 'pool_subs', None) or [])):
            self._info_popup(
                "Dồn vàng khoá",
                "Acc phụ khởi động cùng nhóm — bấm ▶ ở tab nhóm trưởng "
                f"(trưởng tự bật lần lượt, giãn cách "
                f"{START_STAGGER_SEC:.0f}s/acc).",
                QMessageBox.Warning)
            return
        # Chốt 24/11: bật Dồn vàng khoá → chỉ nhóm đã cấu hình (trưởng +
        # tối đa 5 phụ) được chạy; acc ngoài nhóm không ▶ được.
        if (_from_leader is False
                and getattr(self, 'pool_enabled', False)
                and hwnd != getattr(self, 'pool_leader', None)
                and hwnd not in (getattr(self, 'pool_subs', None) or [])):
            self._info_popup(
                "Dồn vàng khoá",
                "Acc này không thuộc nhóm Dồn vàng khoá. Mở ⚙ Cấu hình để "
                "thêm vào nhóm (1 trưởng + tối đa 5 phụ) rồi bấm ▶ ở tab "
                "nhóm trưởng.",
                QMessageBox.Warning)
            return
        if len(self.bots) >= MAX_ACCOUNTS:
            self._info_popup(
                "Giới hạn",
                f"Tối đa {MAX_ACCOUNTS} acc cùng lúc. Hãy dừng bớt acc.",
                QMessageBox.Warning)
            return

        # KHÔNG đổi MAIN: chạy acc phụ vẫn giữ tab đang xem (vd tab 1).
        # Cửa sổ acc phụ đã được arranger đặt nền + click ngầm.
        now = time.time()
        delay = max(0.0, self._start_queue_tail - now)
        self._start_queue_tail = max(now, self._start_queue_tail) + START_STAGGER_SEC
        if delay > 0.1:
            self._set_status(hwnd, f"⏳ Chờ {int(delay)}s...", "#38BDF8")
            self.append_progress(
                f"⏳ 0x{self._short_id(hwnd)} xếp hàng khởi động sau "
                f"{int(delay)}s (giãn cách clipboard)")
            QTimer.singleShot(int(delay * 1000),
                              lambda h=hwnd: self._do_start_bot(h))
        else:
            self._do_start_bot(hwnd)

        # Yêu cầu 2026-11-24: ▶ tab trưởng khi bật Dồn vàng khoá → tự
        # ▶ toàn bộ phụ, dùng đúng hàng đợi giãn cách ở trên.
        if (_from_leader is False
                and hwnd == getattr(self, 'pool_leader', None)
                and getattr(self, 'pool_enabled', False)):
            self._autostart_pool_subs()

    def _do_start_bot(self, hwnd):
        if hwnd not in self.row_of_hwnd:
            return
        old = self.bots.get(hwnd)
        if old is not None and old.isRunning():
            return
        mode = self._mode_key()
        ctrl = controller_for_hwnd(hwnd)
        ctrl.click_mode = "background"      # tuyệt đối không chiếm chuột
        ctrl.allow_screen_fallback = len(self.game_hwnds()) <= 1
        try:
            controller_for_hwnd(hwnd).ensure_windowed()
        except Exception:
            pass

        emu_id = emu_id_for_hwnd(hwnd)
        self.emu_hwnd[emu_id] = hwnd
        config = self._build_config(hwnd)

        bot = PCAutoThread(hwnd, config, mode)
        bot.log.connect(self._on_bot_log)
        # Dồn vàng khoá: "dòng chữ chạy" chỉ hiện của nhóm trưởng (chốt
        # 24/11) — 6 acc trộn lẫn thì không đọc được của ai.
        bot.phase_changed.connect(
            lambda ph, _h=hwnd: self._on_phase(ph, _h))
        bot.user_log.connect(
            lambda t, msg, step, _h=hwnd: self._on_user_log(t, msg, step, _h))
        bot.finished_ok.connect(self._on_bot_finished)
        bot.countdown.connect(self._on_countdown)
        bot.money_earned.connect(self._on_money_earned)
        bot.money_sum.connect(self._on_money_sum)
        bot.train_state.connect(self._on_train_state)
        bot.gold_update.connect(self._on_gold_update)
        bot.char_info.connect(self._on_char_info)
        bot.request_activate.connect(self._on_request_activate)
        bot.p4_turn.connect(self._on_p4_turn)

        self.bots[hwnd] = bot
        self.account_train[hwnd] = False
        self.account_selling[hwnd] = False
        # Chốt 29/11 (user): ▶ mới (Play lại) → biểu đồ vàng vẽ lại từ đầu,
        # không nối tiếp phiên trước. ⏸/▶ resume dùng bot.resume() nên
        # không đi qua đây — đồ thị giữ nguyên.
        self.account_money_earned[hwnd] = 0
        self.account_money_history[hwnd] = [(0.0, 0.0)]
        self.account_start_times[hwnd] = time.time()
        if self.cb_chart.currentData() == hwnd:
            self._update_chart(hwnd)

        bot.start()
        self._set_status(hwnd, "⏱️ Đang chạy", "#F59E0B")
        self._refresh_row_buttons(hwnd)
        self._sync_click_block()
        self.append_progress(
            f"▶ Chạy [{mode}] trên 0x{self._short_id(hwnd)} "
            f"(click=background)")

    def _stop_auto_worker(self, hwnd):
        bot = self.bots.get(hwnd)
        if bot is not None and bot.isRunning():
            bot.stop()
            self.append_progress(f"■ Gửi lệnh dừng 0x{self._short_id(hwnd)}...")
        try:
            clear_train_spot(emu_id=emu_id_for_hwnd(hwnd))
        except Exception:
            pass

        # ■ Dừng tab trưởng = dừng toàn bộ thành viên nhóm (chốt 2026-11-22).
        if (hwnd == getattr(self, 'pool_leader', None)
                and getattr(self, 'pool_enabled', False)
                and not self._stopping_all):
            subs = [h for h in (self.pool_subs or []) if h != hwnd]
            if subs:
                self.append_log(
                    "■ Dừng tab trưởng → dừng toàn bộ thành viên nhóm.",
                    "WARNING")
                # Chốt 29/11 (user): cả nhóm dừng thì chờ đủ thành viên rồi
                # hiện MỘT popup tổng hợp (trưởng + phụ), không popup lẻ.
                group = {h for h in [hwnd] + subs if h in self.bots}
                self._stop_group_pending |= group
                self._stop_group_members |= group
                for h in subs:
                    self._stop_auto_worker(h)

    def stop_all_bots(self):
        if not self.bots:
            self.append_log("Không có acc nào đang chạy.", "WARNING")
            return
        self._stopping_all = True
        self._stop_pending = set(self.bots.keys())
        # Dừng hết đã bao cả nhóm → bỏ trạng thái dừng-nhóm đang treo.
        self._stop_group_pending.clear()
        self._stop_group_members = set()
        for hwnd in list(self.bots.keys()):
            self._stop_auto_worker(hwnd)
        self.append_log("Đã gửi lệnh DỪNG HẾT.", "WARNING")
        QTimer.singleShot(800, self._maybe_finish_stop_all)

    def _maybe_finish_stop_all(self):
        if not self._stopping_all:
            return
        alive = [h for h, b in self.bots.items() if b.isRunning()]
        if alive:
            QTimer.singleShot(800, self._maybe_finish_stop_all)
            return
        self._stop_pending.clear()
        self._stopping_all = False
        self._stop_group_pending.clear()
        self._stop_group_members = set()
        self._show_all_money_summary()

    def _toggle_pause_auto(self, hwnd):
        bot = self.bots.get(hwnd)
        if not bot or not bot.isRunning():
            return
        # Trưởng đang rảnh chờ phụ (chỉ chờ popup, không click) → cho phép
        # ⏸ để thao tác tay dù cờ "đang bán đồ" còn bật từ cuối chu kì.
        waiting = bool(getattr(bot, 'pool_waiting', False))
        if self.account_selling.get(hwnd, False) and not waiting:
            self.append_log(
                f"⛔ Không thể Pause 0x{self._short_id(hwnd)} — đang bán đồ",
                "WARNING")
            return

        resuming = bool(bot.is_paused)
        if resuming:
            try:
                bot.config = self._build_config(hwnd)
                bot.config['running_acc_count'] = max(len(self.bots), 1)
                if not self._in_pool_group(hwnd):
                    # Nhóm Dồn vàng khoá phải GIỮ train_spot để cày nốt chu
                    # kì rồi còn chat về bãi (resume không lấy bãi mới).
                    clear_train_spot(emu_id=bot.emu_id)
            except Exception as e:
                logging.warning(f"[Resume] lỗi reload config: {e}")
            bot.resume()
            self._set_status(hwnd, "▶ Đang chạy lại...", "#38BDF8")
        else:
            bot.pause()
            self._set_status(hwnd, "⏸ Tạm dừng (thao tác tay)", "#F59E0B")
        self._sync_click_block()      # pause → nhả chuột vùng game
        self._refresh_row_buttons(hwnd)

        # ⏸/▶ tab trưởng = ⏸/▶ cả nhóm (yêu cầu 2026-11-25): phụ ngưng đếm
        # thời gian chờ, ▶ lại thì cày nốt đúng phần còn lại.
        if (hwnd == getattr(self, 'pool_leader', None)
                and getattr(self, 'pool_enabled', False)):
            self._cascade_pool_pause(hwnd, pause=not resuming)

    def _in_pool_group(self, hwnd):
        if not getattr(self, 'pool_enabled', False):
            return False
        return (hwnd == getattr(self, 'pool_leader', None)
                or hwnd in (getattr(self, 'pool_subs', None) or []))

    def _cascade_pool_pause(self, leader_hwnd, pause):
        subs = [h for h in (getattr(self, 'pool_subs', None) or [])
                if h != leader_hwnd]
        if not subs:
            return
        self.append_log(
            ("⏸ Tạm dừng tab trưởng → tạm dừng cả nhóm (đồng hồ dừng)."
             if pause else
             "▶ Chạy lại tab trưởng → chạy lại cả nhóm (cày nốt phần còn lại)."),
            "WARNING" if pause else "ACTION")
        for i, h in enumerate(subs):
            QTimer.singleShot(
                int(POOL_PAUSE_CASCADE_S * 1000) * (i + 1),
                lambda _h=h: self._pause_one_from_leader(_h, pause))

    def _pause_one_from_leader(self, hwnd, pause):
        bot = self.bots.get(hwnd)
        if not bot or not bot.isRunning():
            return
        if pause:
            if bot.is_paused:
                return
            bot.pause()
            self._set_status(hwnd, "⏸ Tạm dừng (theo nhóm trưởng)",
                             "#F59E0B")
        else:
            if not bot.is_paused:
                return
            try:
                bot.config = self._build_config(hwnd)
                bot.config['running_acc_count'] = max(len(self.bots), 1)
            except Exception as e:
                logging.warning(f"[Resume nhóm] lỗi reload config: {e}")
            bot.resume()
            self._set_status(hwnd, "▶ Chạy lại (theo nhóm trưởng)", "#38BDF8")
        self._sync_click_block()
        self._refresh_row_buttons(hwnd)

    def _trigger_force_sell(self, hwnd):
        bot = self.bots.get(hwnd)
        if not bot or not bot.isRunning():
            return
        # Yêu cầu 2026-11-24: 💰 ở tab phụ = xin giao dịch với nhóm trưởng
        # (không bán) — phụ về ĐIỂM CHỜ trong Đại Lý nộp đồ. sell_now() →
        # countdown trả "SELL" → nhánh _pool_sub_mode của _run_classic_mode
        # → _run_pool_sub_trip.
        pool_on = bool(getattr(self, 'pool_enabled', False))
        is_sub = pool_on and hwnd in (getattr(self, 'pool_subs', None) or [])
        is_leader = pool_on and hwnd == getattr(self, 'pool_leader', None)
        # Trưởng đang rảnh chờ phụ xin lượt (trưởng không train) → nó không
        # còn gì để bán; 💰 chỉ để kéo phụ xin lượt.
        leader_waiting = is_leader and bool(getattr(bot, 'pool_waiting', False))
        if self.account_selling.get(hwnd, False) and not leader_waiting:
            self.append_log(
                f"⛔ 0x{self._short_id(hwnd)} đang bán đồ — bỏ qua", "WARNING")
            return

        if leader_waiting:
            self._set_status(hwnd, "🛒 Ép cả nhóm về giao dịch...", "#F59E0B")
            self.append_progress(
                f"🛒 💰 tab trưởng — trưởng đang rảnh, chỉ ép phụ xin lượt "
                f"giao dịch", is_step=True)
        else:
            self.account_selling[hwnd] = True
            bot.sell_now()
            if is_sub:
                self._set_status(hwnd, "🤝 Về giao dịch với trưởng...",
                                 "#F59E0B")
                self.append_progress(
                    f"🤝 Yêu cầu về giao dịch với nhóm trưởng "
                    f"(không bán) — 0x{self._short_id(hwnd)}", is_step=True)
            else:
                self._set_status(hwnd, "🛒 Đang về bán đồ...", "#F59E0B")
                self.append_progress(
                    f"🛒 Yêu cầu về bán đồ ngay — 0x{self._short_id(hwnd)}",
                    is_step=True)
        self._refresh_row_buttons(hwnd)

        # 💰 tab trưởng = cả nhóm lần lượt về giao dịch theo thứ tự tab.
        if is_leader:
            self._cascade_pool_sell(hwnd)

    def _cascade_pool_sell(self, leader_hwnd):
        subs = [h for h in (getattr(self, 'pool_subs', None) or [])
                if h != leader_hwnd]
        if not subs:
            return
        self.append_log(
            f"🛒 💰 tab trưởng → {len(subs)} acc phụ lần lượt về giao dịch "
            f"(giãn {POOL_SELL_CASCADE_S:.0f}s/acc).", "ACTION")
        for i, h in enumerate(subs):
            QTimer.singleShot(
                int(POOL_SELL_CASCADE_S * 1000) * (i + 1),
                lambda _h=h: self._force_sell_from_leader(_h))

    def _force_sell_from_leader(self, hwnd):
        bot = self.bots.get(hwnd)
        if not bot or not bot.isRunning():
            self.append_log(
                f"⏭️ 0x{self._short_id(hwnd)} chưa chạy — bỏ qua lệnh 💰 nhóm",
                "WARNING")
            return
        if bot.is_paused:
            self.append_log(
                f"⏸ 0x{self._short_id(hwnd)} đang tạm dừng — bỏ qua lệnh "
                f"💰 nhóm (nhấn ▶ để chạy tiếp)", "WARNING")
            return
        self._trigger_force_sell(hwnd)

    def _scan_char_names(self, hwnds):
        """Đọc tên nhân vật ngay sau Quét (chạy nền, chỉ đọc frame)."""
        old = getattr(self, '_name_scan', None)
        if old is not None:
            try:
                old.stop()
            except Exception:
                pass
            self._name_scan = None
        targets = [h for h in hwnds if not self._row_busy(h)]
        if not targets:
            return
        t = CharNameScanThread(targets, self)
        t.name_ready.connect(self._on_char_name_scanned)
        self._name_scan = t
        t.start()
        self.append_progress(
            f"🔍 Đang đọc tên {len(targets)} nhân vật...")

    def _on_char_name_scanned(self, hwnd, name):
        self.account_names[int(hwnd)] = name
        row = self.row_of_hwnd.get(hwnd, -1)
        if row >= 0:
            item = self.table.item(row, COL_NAME)
            if item is not None:
                item.setText(name)
        idx = self.cb_chart.findData(hwnd)
        if idx >= 0:
            self.cb_chart.setItemText(idx, self._acc_label(hwnd))
        self._refresh_slot_labels()
        one_cb = getattr(self, 'cb_auto_one_win', None)
        if one_cb is not None:
            i = one_cb.findData(hwnd)
            if i >= 0:
                one_cb.setItemText(i, self._auto_one_tag(hwnd))
            self._refresh_auto_one_label()
