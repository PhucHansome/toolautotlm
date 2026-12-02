"""Sysinfo, test hook/chup, license, session, version, thoat.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UISystem:
    def _update_clock(self):
        sec = int(time.time() - self._start_time)
        self.lbl_usage_time.setText(
            f"⏱️ {sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}")
        running = sum(1 for b in self.bots.values() if b.isRunning())
        self.lbl_running_count.setText(f"🎮 {running} acc")
        self._update_overlay_marquee()
        # Tự phục hồi hook chặn chuột: QThread.start() là bất đồng bộ nên lần
        # sync ngay sau start có thể thấy bot "chưa chạy" và gỡ hook oan.
        cur = next(iter(self._block_hwnds), None)
        want = next(iter(self._desired_block_hwnds()), None)
        if cur != want:
            self._sync_click_block()
        # Qua ngày mới → đếm lại số ngày license còn lại
        today = date.today()
        if today != self._license_day_shown:
            self._license_day_shown = today
            self._refresh_license_label()

    def _license_end_date_obj(self):
        """end_date server (ISO 'YYYY-MM-DD...' hoặc 'DD/MM/YYYY') → date."""
        txt = str(self.license_end_date or "").strip()
        if not txt:
            return None
        m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", txt)
        if m:
            try:
                return date(int(m.group(1)), int(m.group(2)),
                            int(m.group(3)))
            except ValueError:
                return None
        m = re.match(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", txt)
        if m:
            try:
                return date(int(m.group(3)), int(m.group(2)),
                            int(m.group(1)))
            except ValueError:
                return None
        return None

    def _refresh_license_label(self):
        """Cập nhật dòng license: còn N ngày — hết hạn ngày nào."""
        lbl = getattr(self, 'lbl_license', None)
        if lbl is None:
            return
        if self.is_admin:
            lbl.setText("👑 Admin — không giới hạn thời hạn license")
            lbl.setStyleSheet("font-size:12px; padding:0 2px; color:#22C55E;")
            lbl.setToolTip("Tài khoản admin không bị giới hạn ngày sử dụng.")
            return

        end = self._license_end_date_obj()
        days = None
        if end is not None:
            # end_date là nguồn chuẩn: tự đếm lại mỗi ngày, không cần server
            self.license_days_left = (end - date.today()).days
            days = self.license_days_left
        else:
            # Không có end_date thì chỉ tin days_left khi server trả số dương
            # (days_left=0 lúc chưa biết sẽ bị hiểu nhầm là đã hết hạn).
            try:
                raw_days = float(self.license_days_left)
            except (TypeError, ValueError):
                raw_days = None
            if raw_days is not None and raw_days > 0:
                days = int(raw_days)

        end_txt = ""
        if end is not None:
            end_txt = end.strftime("%d/%m/%Y")
        elif self.license_end_date:
            end_txt = str(self.license_end_date)[:10]

        if days is None:
            text, color = "🔑 License: chưa có thông tin hạn dùng", "#9CA3AF"
        elif days <= 0:
            text = "⛔ License đã HẾT HẠN"
            color = "#EF4444"
        elif days <= 3:
            text = f"⚠️ License còn {days} ngày"
            color = "#EF4444"
        elif days <= 7:
            text = f"🔑 License còn {days} ngày"
            color = "#F59E0B"
        else:
            text = f"🔑 License còn {days} ngày"
            color = "#22C55E"
        if days is not None and end_txt:
            text += f" — hết hạn {end_txt}"

        lbl.setText(text)
        lbl.setStyleSheet(f"font-size:12px; padding:0 2px; color:{color};")
        lbl.setToolTip(
            f"Tài khoản: {self.username}\n"
            f"Còn lại: {days if days is not None else '?'} ngày\n"
            f"Ngày kết thúc license: {end_txt or 'không rõ'}")

    def start_license_checker(self, password=""):
        if self.is_admin:
            logging.info("[License] Admin — bỏ qua check license")
            return
        if self._license_thread is not None:
            return
        try:
            from license_checker import LicenseCheckerThread
        except ImportError as e:
            logging.warning(f"[License] không import được: {e}")
            return

        self._license_bridge = _LicenseSignalBridge()
        self._license_bridge.invalid.connect(self._on_license_invalid)
        self._license_bridge.check_done.connect(self._on_license_check_done)

        self._license_thread = LicenseCheckerThread(
            username=self.username,
            password=password or self.password,
            on_invalid_callback=self._license_bridge.invalid.emit,
            on_tick_callback=lambda ok, info:
                self._license_bridge.check_done.emit(ok, info),
        )
        self._license_thread.start()
        logging.info(f"[License] khởi động cho '{self.username}'")

    def _on_license_check_done(self, valid, info):
        if not valid:
            return
        if isinstance(info, dict):
            if info.get('end_date'):
                self.license_end_date = info.get('end_date')
            if info.get('days_left') is not None:
                self.license_days_left = info.get('days_left')
            self._refresh_license_label()
            try:
                days_left = int(self.license_days_left)
            except (TypeError, ValueError):
                days_left = 0
            if 0 < days_left <= 3:
                self.append_log(
                    f"⚠️ License sắp hết hạn — còn {days_left} ngày", "WARNING")

    def _on_license_invalid(self, message):
        logging.warning(f"[License] hết hạn: {message}")
        for hwnd in list(self.bots.keys()):
            try:
                self._stop_auto_worker(hwnd)
            except Exception:
                pass
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("🔒 License hết hạn")
        msg.setText("TÀI KHOẢN ĐÃ HẾT HẠN")
        msg.setInformativeText(
            f"{message}\n\n• Tool đã dừng tất cả Auto.\n"
            f"• Vui lòng liên hệ admin để gia hạn.")
        self._exec_popup(msg)
        self._logout_in_progress = True
        self._restart_process(restart=False)
        QApplication.quit()

    def stop_license_checker(self):
        if self._license_thread is not None:
            try:
                self._license_thread.stop()
            except Exception:
                pass
            self._license_thread = None

    def start_session_checker(self, username, token):
        if self._session_thread is not None:
            return
        if not username or not token:
            logging.warning("[Session] thiếu username/token")
            return
        self._session_thread = SessionCheckerThread(username, token, self)
        self._session_thread.session_kicked.connect(self._on_session_kicked)
        self._session_thread.start()
        logging.info(f"[Session] khởi động cho '{username}'")

    def stop_session_checker(self):
        if self._session_thread is not None:
            try:
                self._session_thread.stop()
                self._session_thread.wait(2000)
            except Exception:
                pass
            self._session_thread = None

    def _on_session_kicked(self, reason, _msg):
        logging.warning(f"[Session] BỊ KICK — reason={reason}")
        for hwnd in list(self.bots.keys()):
            try:
                self._stop_auto_worker(hwnd)
            except Exception:
                pass
        self.stop_license_checker()
        self.stop_session_checker()

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("⚠️ Tài khoản đăng nhập ở nơi khác")
        msg.setText("TÀI KHOẢN VỪA ĐĂNG NHẬP Ở THIẾT BỊ KHÁC")
        msg.setTextFormat(Qt.RichText)
        msg.setInformativeText(
            f"Tài khoản <b>{self.username}</b> vừa được đăng nhập ở thiết bị "
            f"khác.<br><br>• Auto đã được DỪNG.<br><br>"
            f"Bấm <b>OK</b> để về màn hình đăng nhập.<br>"
            f"Bấm <b>Cancel</b> để thoát tool.")
        msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        msg.setDefaultButton(QMessageBox.Ok)
        result = self._exec_popup(msg)

        self._logout_in_progress = True
        self._restart_process(restart=(result == QMessageBox.Ok))
        QApplication.quit()

    def start_version_checker(self):
        self._ver_thread = VersionCheckThread(APP_VERSION)
        self._ver_thread.force_update_signal.connect(self._on_force_update)
        self._ver_thread.start()

    def _on_force_update(self, msg_text, url):
        self.stop_all_bots()
        import webbrowser
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("🚨 BẮT BUỘC CẬP NHẬT")
        box.setText("TOOL ĐÃ CÓ BẢN CẬP NHẬT MỚI")
        box.setInformativeText(msg_text)
        btn_download = box.addButton("Mở link tải bản mới",
                                     QMessageBox.ActionRole)
        box.addButton("Thoát Tool", QMessageBox.RejectRole)
        self._exec_popup(box)
        if box.clickedButton() == btn_download:
            webbrowser.open(url)
        os._exit(0)

    def _shutdown_bots(self, wait_ms=2000):
        for hwnd in list(self.bots.keys()):
            try:
                self.bots[hwnd].stop()
            except Exception:
                pass
        for hwnd, bot in list(self.bots.items()):
            try:
                if bot.isRunning():
                    bot.wait(wait_ms)
            except Exception:
                pass
        self.bots.clear()
        self._sync_click_block()

    def _restart_process(self, restart=True):
        """Thoát process hiện tại; restart=True → mở lại main.py (về login)."""
        self._logout_in_progress = True
        try:
            self._stop_timers_and_arranger()
        except Exception:
            pass
        if restart:
            try:
                cwd = APP_ROOT
                if getattr(sys, 'frozen', False):
                    os.startfile(sys.executable)
                else:
                    import subprocess
                    subprocess.Popen(
                        [sys.executable, "main.py"], cwd=cwd,
                        creationflags=0x00000008)
            except Exception as e:
                logging.warning(f"[Logout] không restart được: {e}")
        try:
            os._exit(0)
        except Exception:
            QApplication.quit()

    def _on_logout_clicked(self):
        if not self._ask_yes_no(
                "🚪 Đăng xuất",
                "Bạn có chắc muốn đăng xuất?",
                informative="⚠️ Tất cả Auto đang chạy sẽ bị DỪNG."):
            return
        logging.info(f"[Logout] user '{self.username}' đăng xuất")
        self.hide()
        QApplication.processEvents()
        self.stop_license_checker()
        self.stop_session_checker()
        if self._ver_thread:
            try:
                self._ver_thread.stop()
            except Exception:
                pass
        self._shutdown_bots()
        self._restart_process(restart=True)

    def _stop_timers_and_arranger(self):
        try:
            self._auto_scan_timer.stop()
            self._clock_timer.stop()
            self._overlay_timer.stop()
            self._preview_flag_timer.stop()
        except Exception:
            pass
        try:
            self._preview_thread.stop()
            self._preview_thread.wait(1000)
        except Exception:
            pass
        try:
            if self._name_scan is not None:
                self._name_scan.stop()
                self._name_scan.wait(1000)
                self._name_scan = None
        except Exception:
            pass
        self._stop_click_blocker()
        try:
            self._fg_watcher.stop()
            self._fg_watcher.wait(500)
        except Exception:
            pass
        try:
            if getattr(self, 'overlay', None) is not None:
                self.overlay.hide()
        except Exception:
            pass
        try:
            if getattr(self, 'panel_window', None) is not None:
                self.panel_window.close()
        except Exception:
            pass
        try:
            self.arranger.stop()
            self.arranger.wait(1500)
        except Exception:
            pass

    def closeEvent(self, event):
        self._stop_timers_and_arranger()
        self.stop_license_checker()
        self.stop_session_checker()
        if self._ver_thread:
            try:
                self._ver_thread.stop()
            except Exception:
                pass
        self._shutdown_bots(1500)
        super().closeEvent(event)
