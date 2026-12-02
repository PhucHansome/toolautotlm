"""P3 — về Đại Lý (nhận diện UI bằng template).

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMP3:
    def detect_ui_state_details(self, frame_bgr,
                                 inventory_tmpl_path=TEMPLATE_INVENTORY_PATH,
                                 skill_tmpl_path=TEMPLATE_SKILL_PATH,
                                 threshold=None, roi_box=ROI_HUD_ICON_SLOT,
                                 save_debug=False):
        """
        ⭐ v23.58: CÙNG 1 ROI — 2 icon thay phiên nhau.
        - Khi mở TÚI ĐỒ → slot hiển thị icon_inventory
        - Khi mở SKILL  → slot hiển thị icon_skill
        → Match cả 2 template trên cùng ROI, chọn score CAO HƠN.
        """
        threshold = self.P3_MATCH_THRESHOLD if threshold is None else threshold
        result = {"state": "UNKNOWN", "score_inv": 0.0,
                  "score_skill": 0.0, "center": None}
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ── Cắt ROI (mới 36×36) với padding ──
        ox = oy = 0
        roi = frame_bgr
        if roi_box is not None:
            x1, y1, x2, y2 = roi_box
            p = self.P3_ROI_PAD
            x1 = max(0, x1 - p); y1 = max(0, y1 - p)
            x2 = min(1280, x2 + p); y2 = min(720, y2 + p)
            roi = frame_bgr[y1:y2, x1:x2]
            ox, oy = x1, y1

        if roi.size == 0:
            return result

        # ── Match CẢ 2 template trên cùng ROI ──
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        s_inv, c_inv = self._match_icon(
            gray, inventory_tmpl_path, self.P3_SCALES)
        s_skl, c_skl = self._match_icon(
            gray, skill_tmpl_path, self.P3_SCALES)

        result["score_inv"] = s_inv
        result["score_skill"] = s_skl

        # ── Chọn template có score CAO HƠN (không cần margin) ──
        if s_inv >= threshold and s_inv > s_skl:
            result["state"] = "IN_INVENTORY"
            result["center"] = (c_inv[0] + ox, c_inv[1] + oy)
        elif s_skl >= threshold and s_skl > s_inv:
            result["state"] = "IN_SKILL_AREA"
            result["center"] = (c_skl[0] + ox, c_skl[1] + oy)
        else:
            result["state"] = "UNKNOWN"

        return result

    def detect_ui_state_by_template(self, frame_bgr, **kwargs):
        return self.detect_ui_state_details(frame_bgr, **kwargs)["state"]

    def execute_phase_3(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
                        countdown_seconds=2.0, event_pump=None,
                        run_phase_4_after=True, phase_4_use_ocr=True,
                        phase_4_gate_interval=PHASE_4_GATE_INTERVAL,
                        phase_4_gate_max_wait=PHASE_4_GATE_MAX_WAIT,
                        phase_4_gate_on_tick=None, **_ignored):
        """
        PHASE 3 — RETRY VÔ HẠN cho đến khi:
          - User bấm ⏹ (overlay hoặc tool) → is_global_stop() == True → thoát
          - Hoặc detect được đại lý → chạy Phase 4 short rồi thoát

        Mỗi vòng retry:
          - LUÔN capture frame MỚI (không dùng frame cũ)
          - Check đại lý NGAY ĐẦU vòng
          - Check is_global_stop() mọi bước
        """
        retry_attempt = 0
        while not is_global_stop():
            # ⭐ FIX: Thoát ngay lập tức nếu bị P6 gọi (Hijack)
            if is_hijacked():
                logging.info("[PHASE 3] ⚡ Bị HIJACK (Trọng thương) — dừng P3 ngay!")
                return {"status": "HIJACKED", "phase": "PHASE_3", "retry_attempt": retry_attempt}

            retry_attempt += 1
            logging.info(f"⚡ [PHASE 3] ==== Attempt {retry_attempt} (loop vô hạn) ====")

            # ✅ Capture frame MỚI đầu mỗi vòng
            fresh_frame = None
            if self.adb_ctrl and emu_id:
                try:
                    fresh_frame = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass
            if fresh_frame is None:
                fresh_frame = frame_bgr
            frame_bgr = fresh_frame

            # ✅ Check đại lý TRƯỚC
            if frame_bgr is not None:
                pre_daily = self.detect_dai_ly_location(
                    frame_bgr, use_ocr=phase_4_use_ocr)
                if pre_daily.get('detected', False):
                    logging.info("[PHASE 3] ✅ Đã ở đại lý → Phase 4 short")
                    if run_phase_4_after:
                        return self.execute_phase_4_after_arrival(
                            client_mode=client_mode, emu_id=emu_id,
                            event_pump=event_pump)
                    return {"status": "SUCCESS", "phase": "PHASE_3",
                            "state": "ALREADY_AT_DAILY",
                            "retry_attempt": retry_attempt}

            ui_info = self.detect_ui_state_details(frame_bgr)
            ui_state = ui_info["state"]
            result = {"status": "SUCCESS", "phase": "PHASE_3",
                      "state": ui_state, "retry_attempt": retry_attempt,
                      "score_inv": ui_info["score_inv"],
                      "score_skill": ui_info["score_skill"]}

            # ── Hình 0: ô HUD hiện "↩" = menu phải đang mở → đóng trước.
            #    Đóng xong UI rơi vào hình 1 (thanh skill thu gọn) hoặc
            #    hình 2 (thanh skill đã mở sẵn) — nhánh dưới tự xử lý.
            if ui_state == 'IN_INVENTORY':
                for close_try in range(2):
                    ix, iy = COORD_INVENTORY_ACTION_720
                    self._tap_at_720p(ix, iy, client_mode, emu_id)
                    result["inventory_click"] = (ix, iy)
                    self._sleep_with_event_pump(1.0, event_pump)
                    if is_global_stop():
                        return {"status": "STOPPED", "phase": "PHASE_3"}
                    frame_close = None
                    if self.adb_ctrl and emu_id:
                        try:
                            frame_close = self.adb_ctrl.screencap(emu_id)
                        except Exception:
                            pass
                    if frame_close is None:
                        continue
                    ui_info = self.detect_ui_state_details(frame_close)
                    ui_state = ui_info["state"]
                    if ui_state != 'IN_INVENTORY':
                        logging.info(
                            f"[PHASE 3] ✅ Đã đóng menu phải "
                            f"(lần {close_try + 1}) → "
                            f"{'hình 2: thanh skill mở sẵn' if self._has_skill_bar_expanded(frame_close) else 'hình 1: thanh skill thu gọn'}")
                        break
                if ui_state == 'IN_INVENTORY':
                    # Bấm "Mở rộng" lúc này sẽ trúng icon "Phúc lợi" của menu
                    # → bỏ vòng, không click bừa.
                    logging.warning(
                        "[PHASE 3] ❌ Menu phải vẫn mở sau 2 lần đóng — "
                        "thử lại vòng sau (không bấm Mở rộng để tránh "
                        "mở nhầm Phúc lợi)")
                    self._sleep_with_event_pump(1.0, event_pump)
                    continue
            elif ui_state == 'IN_SKILL_AREA':
                pass
            elif ui_state == 'UNKNOWN':
                logging.warning("[PHASE 3] UI state UNKNOWN — vẫn tiếp tục")

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            pa_x, pa_y = COORD_PHASE_3_PRE_A_720
            self._tap_at_720p(pa_x, pa_y, client_mode, emu_id)
            self._sleep_with_event_pump(PHASE_3_PRE_A_DELAY, event_pump)

            pb_x, pb_y = COORD_PHASE_3_PRE_B_720
            self._tap_at_720p(pb_x, pb_y, client_mode, emu_id)
            self._sleep_with_event_pump(PHASE_3_PRE_B_DELAY, event_pump)

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            frame_check = None
            if self.adb_ctrl and emu_id:
                try:
                    frame_check = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass
            has_bar = (self._has_skill_bar_expanded(frame_check)
                       if frame_check is not None else False)
            # ── Hình 2: thanh skill đã mở sẵn → click 2 skill luôn.
            # ── Hình 1: thanh skill thu gọn → bấm "Mở rộng" rồi XÁC MINH lại;
            #    nếu vẫn thu gọn thì KHÔNG click 2 ô skill (sẽ trúng đất →
            #    nhân vật chạy loạn), bỏ vòng và thử lại.
            if has_bar:
                logging.info("[PHASE 3] 🔎 Hình 2 — thanh skill đã mở sẵn → "
                             "click Ẩn Độn + Phù về Đại Lý")
            else:
                logging.info("[PHASE 3] 🔎 Hình 1 — thanh skill thu gọn → "
                             f"bấm Mở rộng {COORD_EXPAND_BUTTON_720}")
                self._tap_at_720p(COORD_EXPAND_BUTTON_720[0],
                                  COORD_EXPAND_BUTTON_720[1],
                                  client_mode, emu_id)
                self._sleep_with_event_pump(EXPAND_BUTTON_WAIT, event_pump)

                if is_global_stop():
                    return {"status": "STOPPED", "phase": "PHASE_3"}

                frame_bar = None
                for _cap in range(2):
                    if self.adb_ctrl and emu_id:
                        try:
                            frame_bar = self.adb_ctrl.screencap(
                                emu_id, force_refresh=True)
                        except Exception:
                            frame_bar = None
                    if frame_bar is not None:
                        break
                    self._sleep_with_event_pump(0.5, event_pump)

                if frame_bar is None:
                    logging.warning(
                        "[PHASE 3] ⚠️ Không chụp được frame sau khi Mở rộng — "
                        "vẫn click Ẩn Độn/Phù về Đại Lý (không xác minh được thanh)")
                elif not self._has_skill_bar_expanded(frame_bar):
                    logging.warning(
                        "[PHASE 3] ❌ Bấm Mở rộng nhưng thanh skill vẫn thu gọn "
                        "→ KHÔNG click Ẩn Độn/Phù về Đại Lý (sẽ trúng đất), "
                        "thử lại vòng sau")
                    self._sleep_with_event_pump(1.0, event_pump)
                    continue
                else:
                    logging.info("[PHASE 3] ✅ Mở rộng xong — thanh skill đã hiện 2 skill")

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            s1x, s1y = COORD_SKILL_AREA_STEP1_720
            logging.info(f"[PHASE 3] 🎯 Click Ẩn Độn ({s1x}, {s1y}) — chờ 1.5s")
            self._tap_at_720p(s1x, s1y, client_mode, emu_id)
            self._sleep_with_event_pump(1.5, event_pump)  # ⭐ Giảm từ 2.0s → 1.5s

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            s2x, s2y = COORD_SKILL_AREA_STEP2_720
            logging.info(f"[PHASE 3] 🌀 Click Phù về Đại Lý ({s2x}, {s2y}) — "
                         f"chờ {PHASE_3_STEP2_POST_WAIT}s")
            self._tap_at_720p(s2x, s2y, client_mode, emu_id)
            self._sleep_with_event_pump(PHASE_3_STEP2_POST_WAIT, event_pump)

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            # ⭐ FIX v27.x: Retry check DAILY 3 lần × 2s delay
            # - Chống screenshot lag + animation "phù về thành" chưa render xong
            # - Dùng force_refresh=True để bypass cache 400ms
            at_daily = False
            for _check_retry in range(3):
                frame_check2 = None
                if self.adb_ctrl and emu_id:
                    try:
                        frame_check2 = self.adb_ctrl.screencap(
                            emu_id, force_refresh=True)
                    except Exception:
                        pass
                if frame_check2 is not None:
                    daily_info = self.detect_dai_ly_location(
                        frame_check2, use_ocr=phase_4_use_ocr)
                    at_daily = bool(daily_info.get('detected', False))
                    if at_daily:
                        if _check_retry > 0:
                            logging.info(
                                f"[PHASE 3] ✅ Check lần {_check_retry+1} → DAILY "
                                f"(method={daily_info.get('method')})")
                        break
                if not at_daily and _check_retry < 2:
                    logging.info(
                        f"[PHASE 3] ⏳ Check lần {_check_retry+1} chưa thấy DAILY — chờ 2s...")
                    self._sleep_with_event_pump(2.0, event_pump)
                    if is_global_stop():
                        return {"status": "STOPPED", "phase": "PHASE_3"}

            if not at_daily:
                logging.warning(f"[Phase 3] ❌ Không ở đại lý — RETRY lần {retry_attempt}")
                
                # R1: Click (823, 361) — chờ 0.5s
                rx1, ry1 = PHASE_3_RETRY_STEP1_720
                logging.info(f"[PHASE 3]   [R1] Click ({rx1}, {ry1}) — chờ {PHASE_3_RETRY_STEP1_WAIT}s")
                self._tap_at_720p(rx1, ry1, client_mode, emu_id)
                self._sleep_with_event_pump(PHASE_3_RETRY_STEP1_WAIT, event_pump)
                if is_global_stop():
                    return {"status": "STOPPED", "phase": "PHASE_3"}

                # Chờ thêm 1s (không click)
                logging.info(f"[PHASE 3]   [R1b] Chờ {PHASE_3_RETRY_MID_WAIT}s")
                self._sleep_with_event_pump(PHASE_3_RETRY_MID_WAIT, event_pump)
                if is_global_stop():
                    return {"status": "STOPPED", "phase": "PHASE_3"}

                # R2: Click (1080, 199) — chờ 1s
                rx2, ry2 = PHASE_3_RETRY_STEP2_720
                logging.info(f"[PHASE 3]   [R2] Click ({rx2}, {ry2}) — chờ {PHASE_3_RETRY_STEP2_WAIT}s")
                self._tap_at_720p(rx2, ry2, client_mode, emu_id)
                self._sleep_with_event_pump(PHASE_3_RETRY_STEP2_WAIT, event_pump)
                if is_global_stop():
                    return {"status": "STOPPED", "phase": "PHASE_3"}

                # R3: Click (903, 115) — Dùng Stuck Detection
                rx3, ry3 = PHASE_3_RETRY_STEP3_720
                logging.info(f"[PHASE 3]   [R3] Click ({rx3}, {ry3}) — Stuck Detection (threshold=2) cho nhân vật chạy về đại lý")
                self._tap_at_720p(rx3, ry3, client_mode, emu_id)
                stuck_res = self.wait_for_arrival_stuck_only(
                    emulator_id=emu_id, poll_interval=2.0, event_pump=event_pump,
                    target_location=None, click_rescue_coord=(632, 700),
                    stuck_threshold=2, max_wait=150.0, check_daily_rescue=False,
                    client_mode=client_mode)

                # ⭐ FIX v27.x: Nếu Stuck Detection xác nhận character ở DAILY
                # → NHẢY THẲNG Phase 4 SHORT (không cần loop Attempt mới)
                if stuck_res.get('status') == 'ARRIVED':
                    last_loc = stuck_res.get('last_current_location') or {}
                    last_map_norm = (last_loc.get('map_norm') or '').upper()
                    if ('DAILY' in last_map_norm
                            or 'DAILI' in last_map_norm
                            or 'DAI1Y' in last_map_norm):
                        logging.info(
                            f"[PHASE 3] ✅ Stuck xác nhận DAILY "
                            f"(Map='{last_loc.get('map_name')}' "
                            f"coord=({last_loc.get('x')},{last_loc.get('y')})) "
                            f"→ NHẢY THẲNG PHASE 4 SHORT")
                        if run_phase_4_after:
                            p4_result = self.execute_phase_4_after_arrival(
                                client_mode=client_mode, emu_id=emu_id,
                                event_pump=event_pump)
                            result["phase_4"] = p4_result
                        return result

                # ⭐ Stuck có thể ARRIVED khi đang đứng ở map train (frame chụp
                # trước khi phù kịp về Đại Lý) → re-check Đại Lý trước khi
                # chạy lại toàn bộ chuỗi click R1/R2/R3.
                for _recheck in range(3):
                    _fb = None
                    if self.adb_ctrl and emu_id:
                        try:
                            _fb = self.adb_ctrl.screencap(emu_id)
                        except Exception:
                            pass
                    if _fb is not None and self.detect_dai_ly_location(
                            _fb, use_ocr=phase_4_use_ocr).get('detected', False):
                        logging.info(
                            "[PHASE 3] ✅ Re-check sau Stuck: đã ở Đại Lý "
                            "→ Phase 4 short")
                        if run_phase_4_after:
                            p4_result = self.execute_phase_4_after_arrival(
                                client_mode=client_mode, emu_id=emu_id,
                                event_pump=event_pump)
                            result["phase_4"] = p4_result
                        return result
                    if is_global_stop():
                        return {"status": "STOPPED", "phase": "PHASE_3"}
                    self._sleep_with_event_pump(2.0, event_pump)
                continue   #🔁 quay lại đầu vòng while → KHÔNG giới hạn số lần

            # ✅ Đã ở đại lý
            if run_phase_4_after:
                p4_result = self.execute_phase_4_after_arrival(
                    client_mode=client_mode, emu_id=emu_id,
                    event_pump=event_pump)
                result["phase_4"] = p4_result
            return result

        # Thoát khi is_global_stop() == True
        self._cleanup_debug_screenshots()
        return {"status": "STOPPED", "phase": "PHASE_3",
                "reason": "USER_STOPPED", "retry_attempt": retry_attempt}
