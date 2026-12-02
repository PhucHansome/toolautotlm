"""Tab 'Setting ban đầu' — nhấn ngầm số 1 + thiết lập đồng bộ màn hình con.

Nhấn ngầm = PostMessage click vào ô kỹ năng số 1 trên thanh phím tắt góc
phải (dưới nút AUTO, hệ 720) của từng cửa sổ game đã tick — không chiếm
chuột, không cần focus.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


# Ô kỹ năng số 1 trên thanh phím tắt góc phải (dưới nút AUTO), đo trên
# frame 1280x720 người dùng khoanh đỏ 28/11: khung đỏ 1121-1180 × 165-231,
# tâm ô (1152,198). Đây là chỗ nhấn ngầm, không phải nút (995,688) cũ.
AUTO_ONE_BTN_720 = (1152, 198)


class UIInitial:
    # ── nhấn ngầm số 1 (tick theo TỪNG màn hình) ─────────────────
    def _auto_one_targets(self):
        """Các hwnd còn trong bảng nhân vật và đã tick nhấn ngầm."""
        return [h for h in (self.auto_one_participants or [])
                if h in self.row_of_hwnd]

    def _auto_one_selected(self):
        cb = getattr(self, 'cb_auto_one_win', None)
        if cb is None or cb.currentIndex() < 0:
            return None
        return cb.currentData()

    def _auto_one_tag(self, hwnd):
        """Nhãn dễ nhận: 'Sub2 — blUEsK (0x507F4)'.

        Ưu tiên tên nhân vật (quét được khi chạy), chưa có thì lấy tên đăng
        nhập trong tiêu đề cửa sổ game; kèm vị trí tab Main/Sub.
        """
        title = ""
        for w in self.windows:
            if w["hwnd"] == hwnd:
                title = (w.get("title") or "").strip()
                break
        who = (self.account_names.get(hwnd) or title[:18]
               or f"0x{int(hwnd):X}")
        slot_fn = getattr(self, '_slot_name', None)
        slot = slot_fn(hwnd) if slot_fn is not None else ""
        if slot in ("", "—"):
            return f"{who} (0x{int(hwnd):X})"
        return f"{slot} — {who} (0x{int(hwnd):X})"

    def _auto_one_short(self, hwnd):
        """Bản ngắn của nhãn (bỏ '(0x…)') để nhét vào dòng trạng thái."""
        return self._auto_one_tag(hwnd).split(" (0x")[0]

    def _refresh_auto_one_combo(self):
        """Nạp lại danh sách màn hình, giữ màn hình đang chọn."""
        cb = getattr(self, 'cb_auto_one_win', None)
        if cb is None:
            return
        self._auto_one_syncing = True
        try:
            cur = cb.currentData()
            cb.blockSignals(True)
            cb.clear()
            for w in self.windows:
                cb.addItem(self._auto_one_tag(w["hwnd"]), w["hwnd"])
            if cur is not None:
                idx = cb.findData(cur)
                if idx >= 0:
                    cb.setCurrentIndex(idx)
            cb.blockSignals(False)
        finally:
            self._auto_one_syncing = False
        # Bỏ acc đã đóng khỏi danh sách tick để trạng thái khớp bảng.
        live = {w["hwnd"] for w in self.windows}
        parts = [h for h in (self.auto_one_participants or []) if h in live]
        if parts != (self.auto_one_participants or []):
            self.auto_one_participants = parts
        if (self.auto_one_controller is not None
                and self.auto_one_controller not in live):
            self.auto_one_controller = None
        # Danh sách 🎥 Đồng bộ góc nhìn cũng bỏ acc đã đóng.
        wparts = [h for h in (self.win_sync_participants or []) if h in live]
        if wparts != (self.win_sync_participants or []):
            self.win_sync_participants = wparts
        if (self.win_sync_controller is not None
                and self.win_sync_controller not in live):
            self.win_sync_controller = None
        if not parts and self._auto_one_timer.isActive():
            self._auto_one_timer.stop()
        self._sync_auto_one_check()
        self._refresh_auto_one_label()

    def _sync_auto_one_check(self):
        """Ô tick hiển thị đúng trạng thái của MÀN HÌNH đang chọn."""
        cb = getattr(self, 'chk_auto_one', None)
        hwnd = self._auto_one_selected()
        if cb is None or getattr(self, '_auto_one_syncing', False):
            return
        self._auto_one_syncing = True
        try:
            cb.blockSignals(True)
            cb.setEnabled(hwnd is not None)
            cb.setChecked(hwnd is not None
                          and hwnd in (self.auto_one_participants or []))
            cb.blockSignals(False)
        finally:
            self._auto_one_syncing = False

    def _on_auto_one_win_changed(self, index):
        if getattr(self, '_auto_one_syncing', False):
            return
        self._sync_auto_one_check()
        self._refresh_auto_one_label()

    def _on_auto_one_toggled(self, on):
        hwnd = self._auto_one_selected()
        if hwnd is None:
            self._revert_auto_one_check()
            self.append_log(
                "⚠️ Nhấn ngầm số 1: chưa có màn hình nào để chọn",
                "WARNING")
            self._refresh_auto_one_label()
            return
        parts = list(self.auto_one_participants or [])
        if on:
            if hwnd not in parts:
                parts.append(hwnd)
            self.append_log(
                f"🔢 Nhấn ngầm số 1: BẬT cho {self._auto_one_tag(hwnd)} "
                f"({len(parts)} màn hình, mỗi "
                f"{self.spin_auto_one.value():.1f}s)", "ACTION")
        else:
            if hwnd in parts:
                parts.remove(hwnd)
            if hwnd == self.auto_one_controller:
                # Người điều khiển phải luôn nằm trong nhóm được tick.
                self.auto_one_controller = None
            self.append_log(
                f"🔢 Nhấn ngầm số 1: TẮT cho {self._auto_one_tag(hwnd)} "
                f"(còn {len(parts)} màn hình)", "ACTION")
        self.auto_one_participants = parts
        if parts:
            self._auto_one_timer.start(
                int(self.spin_auto_one.value() * 1000))
        else:
            self._auto_one_timer.stop()
        self._refresh_auto_one_label()

    def _revert_auto_one_check(self):
        self.chk_auto_one.blockSignals(True)
        self.chk_auto_one.setChecked(False)
        self.chk_auto_one.blockSignals(False)

    def _on_auto_one_interval_changed(self, value):
        if self._auto_one_timer.isActive():
            self._auto_one_timer.start(int(value * 1000))
        self._refresh_auto_one_label()

    def _auto_one_tick(self):
        targets = self._auto_one_targets()
        if not targets:
            self._auto_one_timer.stop()
            self._revert_auto_one_check()
            self.append_log(
                "⚠️ Nhấn ngầm số 1 dừng: không còn màn hình nào trong "
                "bảng nhân vật", "WARNING")
            self._refresh_auto_one_label()
            return
        x, y = AUTO_ONE_BTN_720
        for hwnd in targets:
            try:
                ctrl = controller_for_hwnd(hwnd)
                ctrl.click_mode = "background"
                ctrl.allow_screen_fallback = False
                ctrl.click_720(x, y)
            except Exception as e:
                self.append_log(
                    f"⚠️ Nhấn số 1 lỗi 0x{self._short_id(hwnd)}: {e}",
                    "WARNING")

    def _refresh_auto_one_label(self):
        lbl = getattr(self, 'lbl_auto_one', None)
        if lbl is None:
            return
        targets = self._auto_one_targets()
        on = self._auto_one_timer.isActive() if self._auto_one_timer else False
        state = ("<span style='color:#22C55E;'>ĐANG NHẤN</span>" if on
                 else "<span style='color:#94A3B8;'>đang tắt</span>")
        if not targets:
            lbl.setText(f"{state} — chưa màn hình nào được tích.")
            return
        ctrl = self.auto_one_controller
        ctrl_txt = (self._auto_one_tag(ctrl) if ctrl in targets
                    else "chưa chọn")
        names = ", ".join(self._auto_one_short(h) for h in targets[:4])
        more = f" +{len(targets) - 4}" if len(targets) > 4 else ""
        lbl.setText(
            f"{state} — {len(targets)} màn hình ({names}{more}), mỗi "
            f"{self.spin_auto_one.value():.1f}s • Người điều khiển: "
            f"{ctrl_txt}")

    # ── đồng bộ setting acc con theo màn hình chính ──────────────
    def _sync_cfg_rows(self):
        """(hwnd màn hình chính, [hwnd acc con]) — chỉ acc có trong bảng."""
        rows = list(getattr(self, 'row_of_hwnd', {}).keys())
        main = getattr(self, 'main_hwnd', None)
        if main not in rows:
            main = None
            for h in rows:
                radio = self.table_radios.get(h)
                if radio is not None and radio.isChecked():
                    main = h
                    break
        if main is None and rows:
            main = rows[0]
        return main, [h for h in rows if h != main]

    def _on_sync_cfg_toggled(self, on):
        self.sync_cfg_enabled = bool(on)
        if on:
            self._apply_sync_cfg()
            self.append_log(
                "🔗 Đồng bộ setting: BẬT — acc con lấy Trị liệu / Chu kì / "
                "Tổ đội theo màn hình chính", "ACTION")
        else:
            self.append_log("🔗 Đồng bộ setting: TẮT", "ACTION")

    def _apply_sync_cfg(self):
        """Chép Trị liệu / Chu kì / Tổ đội của màn hình chính sang acc con.

        Chỉ chạm widget của acc con; tín hiệu của chúng tự cập nhật
        account_healing / account_cycles / account_invite và đẩy cờ cho
        bot đang chạy — giống người dùng tick tay từng dòng.
        """
        if not getattr(self, 'sync_cfg_enabled', False):
            return
        main, subs = self._sync_cfg_rows()
        if main is None or not subs:
            return
        try:
            heal = self.heal_checks[main].isChecked()
            cycle = self.cycle_spins[main].value()
        except KeyError:
            return
        team = bool(self.account_invite.get(main, False))
        changed = 0
        for h in subs:
            try:
                if self.heal_checks[h].isChecked() != heal:
                    self.heal_checks[h].setChecked(heal)
                    changed += 1
                if self.cycle_spins[h].value() != cycle:
                    self.cycle_spins[h].setValue(cycle)
                    changed += 1
            except KeyError:
                continue
            if bool(self.account_invite.get(h, False)) != team:
                self._on_team_invite_changed(h, 2 if team else 0)
                changed += 1
        if changed:
            self.append_log(
                f"🔗 Đồng bộ setting: {len(subs)} acc con ← "
                f"Trị liệu {'BẬT' if heal else 'TẮT'} | Chu kì {cycle}p | "
                f"Tổ đội {'BẬT' if team else 'TẮT'} ({changed} mục đổi)",
                "ACTION")

    # ── thiết lập đồng bộ (popup giống Dồn vàng khoá) ────────────
    def _open_sync_config(self):
        """Dialog chọn màn hình đồng bộ + đúng 1 'Người điều khiển'."""
        from PyQt5.QtWidgets import QDialog, QDialogButtonBox

        wins = list(self.windows)
        if not wins:
            self._info_popup("Chưa có acc",
                             "Bấm 🔍 Quét để tìm cửa sổ game trước.",
                             QMessageBox.Information)
            return False

        dlg = QDialog(self)
        dlg.setWindowTitle("⚙ Thiết lập đồng bộ — Setting ban đầu")
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)

        hint = QLabel(
            "Tick 'Tham gia' cho các màn hình sẽ đồng bộ góc nhìn in-game, "
            "chọn đúng <b>1 Người điều khiển</b> (radio — cửa sổ tham chiếu). "
            "Phần này ĐỘC LẬP với 'Nhấn ngầm số 1'.")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        tbl = QTableWidget(len(wins), 4)
        tbl.setHorizontalHeaderLabels(
            ["Tham gia", "Điều khiển", "Acc", "Trạng thái"])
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

        ctrl_grp = QButtonGroup(dlg)
        ctrl_grp.setExclusive(True)
        checks, ctrl_rbs = {}, {}
        for r, w in enumerate(wins):
            hwnd = w["hwnd"]
            cb = QCheckBox()
            cb.setChecked(hwnd in (self.win_sync_participants or []))
            tbl.setCellWidget(r, 0, self._center_widget(cb))
            rb = QRadioButton()
            rb.setChecked(hwnd == self.win_sync_controller)
            ctrl_grp.addButton(rb)
            tbl.setCellWidget(r, 1, self._center_widget(rb))
            tbl.setItem(r, 2, QTableWidgetItem(self._auto_one_tag(hwnd)))
            running = (hwnd in self.bots
                       and self.bots[hwnd].isRunning())
            tbl.setItem(r, 3, QTableWidgetItem(
                "⏱️ Đang chạy" if running else "Chưa Bật Auto"))
            checks[hwnd] = cb
            ctrl_rbs[hwnd] = rb
        lay.addWidget(tbl, 1)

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

        def _controller():
            for w in wins:
                if ctrl_rbs[w["hwnd"]].isChecked():
                    return w["hwnd"]
            return None

        def _refresh():
            chosen = _chosen()
            ctrl = _controller()
            err = ""
            if not chosen:
                err = "Chưa chọn màn hình nào."
            elif ctrl is None:
                err = "Phải chọn đúng 1 'Người điều khiển' (radio)."
            elif ctrl not in chosen:
                err = "Người điều khiển phải là màn hình đã tick 'Tham gia'."
            lbl_warn.setText(err)
            btns.button(QDialogButtonBox.Save).setEnabled(not err)

        def _on_tick(h, on):
            if not on:
                rb = ctrl_rbs[h]
                if rb.isChecked():
                    ctrl_grp.setExclusive(False)
                    rb.setChecked(False)
                    ctrl_grp.setExclusive(True)
            _refresh()

        def _on_ctrl(h, on):
            if on:
                checks[h].setChecked(True)
            _refresh()

        for w in wins:
            hwnd = w["hwnd"]
            checks[hwnd].toggled.connect(
                lambda on, h=hwnd: _on_tick(h, on))
            ctrl_rbs[hwnd].toggled.connect(
                lambda on, h=hwnd: _on_ctrl(h, on))
        _refresh()

        def _save():
            chosen = _chosen()
            self.win_sync_controller = _controller()
            self.win_sync_participants = list(chosen)
            ctrl_txt = (self._auto_one_tag(self.win_sync_controller)
                        if self.win_sync_controller is not None else "—")
            self.append_log(
                f"🎥 Đồng bộ góc nhìn: {len(chosen)} màn hình • Người điều "
                f"khiển: {ctrl_txt}", "ACTION")
            dlg.accept()

        btns.accepted.connect(_save)
        btns.rejected.connect(dlg.reject)

        # Cùng cách tính kích thước với popup Dồn vàng khoá: rộng = panel
        # tool, cao tối đa = panel để không tràn khỏi màn hình.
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
            dlg.resize(dlg.width(), hfw)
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
        self._sync_cfg_dlg = dlg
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
            self._sync_cfg_dlg = None
            self._modal_popup = False
            dlg.deleteLater()
        if ok:
            # Dialog này chỉ cấu hình 🎥 Đồng bộ góc nhìn (win_sync_*), KHÔNG
            # đụng 'Nhấn ngầm số 1' — bật/tắt auto-1 do ô riêng ở Tab quản lý.
            if hasattr(self, 'btn_window_sync'):
                self.btn_window_sync.setToolTip(
                    self._win_sync_tooltip())
        return ok

    # ── bật "Điều khiển đồng bộ PC" của game cho acc phụ + acc trưởng ──
    def _win_sync_tooltip(self):
        """Mô tả ngắn cấu hình 🎥 hiện tại để gắn vào tooltip nút."""
        parts = list(self.win_sync_participants or [])
        ctrl = self.win_sync_controller
        ctrl_txt = self._auto_one_tag(ctrl) if ctrl is not None else "chưa chọn"
        if parts:
            names = ", ".join(self._auto_one_short(h) for h in parts[:4])
            more = f" +{len(parts) - 4}" if len(parts) > 4 else ""
            head = f"{len(parts)} màn hình ({names}{more})"
        else:
            head = "chưa chọn màn hình nào"
        return ("Chat hội tụ + bật 'Điều khiển đồng bộ PC' của game cho "
                + head + f" • Người điều khiển: {ctrl_txt}.\n"
                "Acc trưởng gửi vị trí hiện tại lên kênh Đoàn; acc phụ dán "
                "lệnh + click dòng chat mới nhất để chạy về sát trưởng, rồi "
                "bỏ 'Chạm để di chuyển' + Bật Sync.\n"
                "Acc trưởng sau cùng: tích 'Chạm để di chuyển' + 'Đặt cửa "
                "sổ này điều khiển'. Click ngầm, KHÔNG chiếm chuột. Chỉ "
                "chạy cho acc đang KHÔNG Play.")

    def _run_window_sync(self):
        """Chat hội tụ phụ về trưởng rồi bật đồng bộ góc nhìn in-game.

        Thứ tự: trưởng gửi vị trí lên Đoàn → từng phụ dán lệnh + click
        link chạy về sát trưởng + bật Sync → trưởng đặt điều khiển sau
        cùng. Dùng đúng danh sách 'Tham gia' + 'Người điều khiển' đã chọn
        ở nút '🔗 Thiết lập đồng bộ…' (win_sync_*, tách khỏi 'Nhấn ngầm
        số 1'). Chỉ chạy cho acc đang KHÔNG Play (setup trước khi đi Phó
        Bản). Click ngầm.
        """
        thr = self._window_sync_thread
        if thr is not None and thr.isRunning():
            self.append_log("🎥 Đồng bộ góc nhìn đang chạy — chờ xong đã",
                            "WARNING")
            logging.warning("[WindowSync] bấm khi lượt trước chưa xong")
            return
        controller = self.win_sync_controller
        parts = list(self.win_sync_participants or [])
        if controller is None or controller not in parts:
            self.append_log(
                "⚠️ Đồng bộ góc nhìn: chưa đặt 'Người điều khiển' — bấm "
                "'🔗 Thiết lập đồng bộ…' để chọn", "WARNING")
            logging.warning("[WindowSync] chưa đặt 'Người điều khiển' "
                            "(danh sách=%d)", len(parts))
            return
        live = {w['hwnd'] for w in self.windows}

        def _running(h):
            return h in self.bots and self.bots[h].isRunning()

        subs = [h for h in parts
                if h != controller and h in live and not _running(h)]
        skipped = [h for h in parts if _running(h)]
        if skipped:
            names = ", ".join(self._auto_one_short(h) for h in skipped)
            self.append_log(
                f"⚠️ Đồng bộ góc nhìn: bỏ qua acc đang Play — {names}",
                "WARNING")
        main_ok = controller in live and not _running(controller)
        if not main_ok:
            self.append_log(
                f"⚠️ Đồng bộ góc nhìn: acc trưởng "
                f"{self._auto_one_short(controller)} không chạy được "
                f"(đã đóng / đang Play)", "WARNING")
        if not subs and not main_ok:
            self.append_log(
                "⚠️ Đồng bộ góc nhìn: không có màn hình nào để chạy",
                "WARNING")
            logging.warning("[WindowSync] không có màn hình nào để chạy")
            return

        thr = WindowSyncThread(
            subs, controller if main_ok else None,
            tag_fn=self._auto_one_tag, parent=self)
        thr.log_line.connect(self.append_log)
        thr.finished_run.connect(self._on_window_sync_done)
        self._window_sync_thread = thr
        if hasattr(self, 'btn_window_sync'):
            self.btn_window_sync.setEnabled(False)
        self.append_log(
            f"🎥 Chat hội tụ + đồng bộ góc nhìn in-game: {len(subs)} acc "
            f"phụ + acc trưởng — bắt đầu…", "ACTION")
        thr.start()

    def _on_window_sync_done(self, ok):
        if hasattr(self, 'btn_window_sync'):
            self.btn_window_sync.setEnabled(True)
        self.append_log(
            "🎥 Đồng bộ góc nhìn in-game xong" + (
                " ✅" if ok else " (có bước lỗi ⚠️)"),
            "ACTION" if ok else "WARNING")
        (logging.info if ok else logging.warning)(
            "[WindowSync] kết thúc — %s", "tất cả OK" if ok else "có bước lỗi")