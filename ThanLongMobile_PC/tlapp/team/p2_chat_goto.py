"""P2 — chat @GOTO để chạy tới bãi train và lưu toạ độ.

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMP2:
    def verify_and_calibrate_chat_3_dots_coord(self, **kw):
        return self._resolve_coord("chat_3_dots", '720P')

    def verify_and_calibrate_chat_dropdown_coord(self, **kw):
        return self._resolve_coord("chat_dropdown", '720P')

    def verify_and_calibrate_chat_dropdown_detail_quandoan_coord(self, **kw):
        return self._resolve_coord("chat_detail_quandoan", '720P')

    def verify_and_calibrate_chat_airplane_coord(self, **kw):
        return self._resolve_coord("chat_airplane", '720P')

    def verify_and_calibrate_chat_send_coord(self, **kw):
        return self._resolve_coord("chat_send", '720P')

    def verify_and_calibrate_chat_input_box_coord(self, **kw):
        return self._resolve_coord("chat_input_box", '720P')

    def verify_and_calibrate_close_popup_chat_coord(self, **kw):
        return self._resolve_coord("chat_close_popup", '720P')

    def verify_and_calibrate_turnon_tab_quandoan_chat_coord(self, **kw):
        return self._resolve_coord("chat_turnon_tab_quandoan", '720P')

    def click_chat_3_dots(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None):
        return self._click_element("chat_3_dots", client_mode, emu_id)

    def click_chat_dropdown(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None):
        return self._click_element("chat_dropdown", client_mode, emu_id)

    def click_chat_dropdown_detail_quandoan(self, client_mode='LDPLAYER',
                                             emu_id=None, frame_bgr=None):
        return self._click_element("chat_detail_quandoan", client_mode, emu_id)

    def click_chat_dropdown_detail_thegi(self, client_mode='LDPLAYER',
                                          emu_id=None, frame_bgr=None):
        return self._click_element("chat_detail_thegi", client_mode, emu_id)

    def detect_tao_doi(self, frame_bgr):
        """Dùng Template Matching kiểm tra xem có chữ 'Tạo đội' không"""
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return False
        x1, y1, x2, y2 = ROI_TAO_DOI_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return False
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        tmpl_path = self._resolve_asset_path(TEMPLATE_TAO_DOI_PATH)
        if not os.path.exists(tmpl_path):
            logging.warning(f"[Team] ⚠️ Không có template: {TEMPLATE_TAO_DOI_PATH} → bỏ qua check Tạo Đội")
            return False
        score, _ = self._match_icon(gray, tmpl_path, (0.9, 0.95, 1.0, 1.05, 1.1))
        return score >= 0.7

    def count_team_flags(self, frame_bgr):
        """Đếm số ô hình thoi (cờ) trong đội dựa vào viền màu vàng"""
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return 0
        x1, y1, x2, y2 = ROI_TEAM_FLAGS_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return 0
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        lower_yellow = np.array([15, 100, 100])
        upper_yellow = np.array([40, 255, 255])
        mask = cv2.inRange(hsv, lower_yellow, upper_yellow)
        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.dilate(mask, kernel, iterations=1)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        count = 0
        for c in contours:
            area = cv2.contourArea(c)
            if 100 < area < 2000:
                count += 1
        return count

    def execute_invite_team_14_steps(self, client_mode='LDPLAYER', emu_id=None,
                                     event_pump=None, chat_text=None):
        """Chạy đúng 14 bước kêu gọi lên kênh Thế Giới.

        chat_text: lời mời tuỳ chỉnh riêng từng acc (rỗng/None → mặc định).
        """
        text = (chat_text or "").strip() or "Dai Vang AE oi MTD"
        logging.info("🤝 [Mời Team] Bắt đầu 14 bước kêu gọi Kênh Thế Giới "
                     f"({text})...")
        steps = [
            ("click", 425, 675, 0.7),
            ("click", 127, 521, 0.7),
            ("click", 115, 351, 0.7),
            ("click", 77,  558, 1.0),
            ("type",  77,  558, 1.0, text),
            ("click", 38,  520, 0.7),
            ("click", 38,  520, 0.7),
            ("click", 38,  520, 0.7),
            ("click", 38,  520, 0.7),
            ("click", 362, 520, 0.7),
            ("click", 127, 521, 0.7),
            ("click", 128, 490, 0.7),
            ("click", 410, 108, 0.7),
            ("click", 762, 615, 0.0),
        ]
        for step_data in steps:
            if is_global_stop(): return
            action = step_data[0]
            cx = step_data[1]
            cy = step_data[2]
            delay = step_data[3]
            text = step_data[4] if len(step_data) > 4 else None

            if action == "click":
                self._tap_at_720p(cx, cy, client_mode, emu_id)
            elif action == "type":
                self._tap_at_720p(cx, cy, client_mode, emu_id) # Click ô chat
                if delay > 0:
                    self._sleep_with_event_pump(0.3, event_pump)
                if text:
                    self._type_text(text, client_mode, emu_id) # Gõ chữ

            if delay > 0:
                self._sleep_with_event_pump(delay, event_pump)
        logging.info("✅ [Mời Team] Hoàn tất 14 bước.")

    def click_chat_click_airplane(self, client_mode='LDPLAYER', emu_id=None,
                                   frame_bgr=None):
        return self._click_element("chat_airplane", client_mode, emu_id)

    def click_chat_click_send(self, client_mode='LDPLAYER', emu_id=None,
                               frame_bgr=None):
        return self._click_element("chat_send", client_mode, emu_id)

    def click_chat_input_box(self, client_mode='LDPLAYER', emu_id=None,
                              frame_bgr=None):
        return self._click_element("chat_input_box", client_mode, emu_id)

    def paste_chat_text(self, text=CHAT_GOTO_TEXT, client_mode='LDPLAYER',
                        emu_id=None):
        return self._type_text(text, client_mode, emu_id)

    def click_chat_click_close_popup_chat(self, client_mode='LDPLAYER',
                                           emu_id=None, frame_bgr=None):
        return self._click_element("chat_close_popup", client_mode, emu_id)

    def click_chat_click_turnon_tab_quandoan(self, client_mode='LDPLAYER',
                                              emu_id=None, frame_bgr=None):
        return self._click_element("chat_turnon_tab_quandoan",
                                    client_mode, emu_id)

    # ── Tab "Đoàn" của khung chat HUD: bật + kiểm tra nút đỏ ─────────
    def chat_doan_tab_state(self):
        """(tab Đoàn đang bật, có hàng tab chat) từ 1 khung chụp; None nếu lỗi."""
        if not self.hwnd:
            return None
        try:
            from pc_controller import controller_for_hwnd
            frame = controller_for_hwnd(self.hwnd).capture()
        except Exception:
            return None
        if frame is None:
            return None
        h, w = frame.shape[:2]
        sx, sy = w / 1280.0, h / 720.0

        def _roi(roi):
            x1, y1, x2, y2 = roi
            return frame[int(y1 * sy):int(y2 * sy),
                         int(x1 * sx):int(x2 * sx)].astype(np.int32)

        bar = _roi(ROI_CHAT_TAB_BAR_720)
        if bar.size == 0:
            return None
        b, g, r = bar[:, :, 0], bar[:, :, 1], bar[:, :, 2]
        luma = (0.114 * b + 0.587 * g + 0.299 * r).mean()
        bar_present = bool(luma < CHAT_TAB_BAR_LUMA_MAX)
        tab = _roi(ROI_CHAT_DOAN_TAB_720)
        if tab.size == 0:
            return None
        b, g, r = tab[:, :, 0], tab[:, :, 1], tab[:, :, 2]
        red = ((r > 140) & (g < 95) & (b < 95) & ((r - g) > 60))
        active = bar_present and float(red.mean()) >= CHAT_DOAN_TAB_RED_MIN
        return active, bar_present

    def select_chat_doan_tab(self, client_mode='LDPLAYER', emu_id=None,
                             tries=3, event_pump=None):
        """Bật tab "Đoàn" của khung chat HUD, bấm rồi chụp lại kiểm tra.

        Chốt 28/11: chat xong phải bấm qua tab Đoàn thì 3 dòng đang hiện
        mới là kênh Quân Đoàn — dòng đáy mới là @GOTO của mình. Bấm mù 1
        lần dễ bị nuốt lúc popup chat đang đóng (panel rơi về "T.Bộ" toàn
        bộ kênh, dòng đáy là chat [Thế giới]) → click link không chạy.
        Không thấy hàng tab trên HUD thì KHÔNG bấm (click rơi xuống map,
        nhân vật đi bộ). Trả True nếu tab đã bật (kể cả đã bật sẵn).
        """
        if not self.hwnd:
            # LD không có hwnd để chụp kiểm tra — giữ nguyên bước bấm tab
            # mù trong CHAT_STEPS, không bấm thêm.
            return True
        state = self.chat_doan_tab_state()
        if state and state[0]:
            logging.info("📑 Tab chat đang ở 'Đoàn'")
            return True
        for i in range(1, tries + 1):
            if state is not None and not state[1]:
                logging.warning("📑 Không thấy hàng tab chat trên HUD — "
                                "bỏ bấm tab 'Đoàn'")
                return False
            self._click_element("chat_turnon_tab_quandoan",
                                client_mode, emu_id)
            self._sleep_with_event_pump(0.6, event_pump)
            state = self.chat_doan_tab_state()
            if state and state[0]:
                logging.info(f"📑 Bấm tab chat 'Đoàn' (lần {i})")
                return True
        logging.warning(f"📑 Bấm {tries} lần vẫn không thấy tab 'Đoàn' "
                        "sáng — link có thể không chạy")
        return False

    def execute_combined_chat_3_dots_and_dropdown(
            self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
            countdown_seconds=STEP_DELAY, goto_text=None):
        # ⭐ Log BẮT ĐẦU Phase 2 với thông tin quan trọng
        goto_display = goto_text if goto_text else CHAT_GOTO_TEXT
        logging.info(f"🚀 [PHASE 2] Bắt đầu gửi chat — "
                     f"goto={goto_display} | {len(CHAT_STEPS)} bước")
        result = {"status": "SUCCESS", "phase": "PHASE_2"}
        last = len(CHAT_STEPS)
        for step_index, (action, target, result_key, wait_after) in enumerate(
                CHAT_STEPS, start=1):
            if is_global_stop():
                logging.warning("[PHASE 2] ⏹ Bị dừng giữa chừng")
                return {"status": "STOPPED", "phase": "PHASE_2"}
            if action == 'click':
                result[result_key] = self._click_element(target, client_mode, emu_id)
            else:
                text = goto_text if goto_text is not None else target
                self.paste_chat_text(text, client_mode, emu_id)
                result[result_key] = text
            if step_index < last:
                w = countdown_seconds if wait_after is None else wait_after
                self._wait(w, f"sau bước {step_index}")
        result["countdown_seconds_between_steps"] = countdown_seconds
        # ⭐ Log KẾT THÚC Phase 2
        logging.info(f"✔ [PHASE 2] Hoàn tất — đã gửi {goto_display} lên kênh Đoàn")
        return result

    def execute_phase_2(self, client_mode='LDPLAYER', emu_id=None,
                        frame_bgr=None, countdown_seconds=STEP_DELAY,
                        goto_text=None):
        return self.execute_combined_chat_3_dots_and_dropdown(
            client_mode, emu_id, frame_bgr, countdown_seconds, goto_text)
