"""P6 — popup Trọng Thương (hồi sinh) và luồng chạy tới vị trí trị liệu.

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMP6:
    @staticmethod
    def _phase6_title_red_ratio(patch_bgr):
        if patch_bgr is None or patch_bgr.size == 0:
            return 0.0
        hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
        m1 = cv2.inRange(hsv, PHASE_6_TITLE_RED_LOW_1, PHASE_6_TITLE_RED_HIGH_1)
        m2 = cv2.inRange(hsv, PHASE_6_TITLE_RED_LOW_2, PHASE_6_TITLE_RED_HIGH_2)
        mask = cv2.bitwise_or(m1, m2)
        total = patch_bgr.shape[0] * patch_bgr.shape[1]
        return float(np.count_nonzero(mask)) / total if total > 0 else 0.0

    @staticmethod
    def _phase6_btn_yellow_ratio(patch_bgr):
        if patch_bgr is None or patch_bgr.size == 0:
            return 0.0
        hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, PHASE_6_BTN_YELLOW_LOW, PHASE_6_BTN_YELLOW_HIGH)
        total = patch_bgr.shape[0] * patch_bgr.shape[1]
        return float(np.count_nonzero(mask)) / total if total > 0 else 0.0

    def detect_phase_6_popup(self, frame_bgr):
        """
        ⭐ v23.40: Detect popup "Trọng thương" bằng TEMPLATE MATCHING (2 template).
        - Title "Trọng thương" phải khớp
        - Popup full phải khớp
        - Cả 2 khớp → detected = True

        Fallback patch màu (đỏ + vàng) nếu thiếu file template.
        """
        result = {'detected': False,
                  'title_ok': False, 'title_score': 0.0,
                  'popup_ok': False, 'popup_score': 0.0,
                  'title_info': None, 'popup_info': None,
                  # Fallback fields (giữ để không phá code cũ)
                  'title_red_ratio': 0.0, 'button_yellow_ratio': 0.0,
                  'button_ok': False, 'title_patch': None, 'button_patch': None}
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ── Resolve đường dẫn 2 template ──
        title_tmpl = self._resolve_asset_path(TEMPLATE_PHASE6_TITLE_PATH)
        popup_tmpl = self._resolve_asset_path(TEMPLATE_PHASE6_POPUP_PATH)
        has_title = os.path.exists(title_tmpl)
        has_popup = os.path.exists(popup_tmpl)

        # ── Fallback nếu thiếu template ──
        if not (has_title and has_popup):
            logging.warning(
                "[P6 Detect] ⚠️ Thiếu template → fallback patch màu.\n"
                f"  title: {'✓' if has_title else '✗'} ({TEMPLATE_PHASE6_TITLE_PATH})\n"
                f"  popup: {'✓' if has_popup else '✗'} ({TEMPLATE_PHASE6_POPUP_PATH})")
            return self._detect_phase_6_patch_fallback(frame_bgr, result)

        # ⭐ CẮT ROI TRƯỚC KHI XỬ LÝ ĐỂ TỐI ƯU CPU
        x1, y1, x2, y2 = ROI_PHASE_6_POPUP_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return result
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result
        ox, oy = x1, y1

        gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        # ── BƯỚC 1: Match TITLE ──
        s_title, c_title = self._match_icon(
            gray_roi, title_tmpl, PHASE_6_MATCH_SCALES)
        result['title_score'] = float(s_title)
        result['title_ok'] = s_title >= PHASE_6_TITLE_THRESHOLD
        
        if c_title:
            c_title = (c_title[0] + ox, c_title[1] + oy)
        result['title_info'] = {'score': s_title, 'center': c_title}

        # ── BƯỚC 2: Match POPUP FULL ──
        s_popup, c_popup = self._match_icon(
            gray_roi, popup_tmpl, PHASE_6_MATCH_SCALES)
        result['popup_score'] = float(s_popup)
        result['popup_ok'] = s_popup >= PHASE_6_MATCH_THRESHOLD
        
        if c_popup:
            c_popup = (c_popup[0] + ox, c_popup[1] + oy)
        result['popup_info'] = {'score': s_popup, 'center': c_popup}

        # ── BƯỚC 3: Kết luận ──
        result['detected'] = (result['title_ok'] and result['popup_ok'])

        if result['detected']:
            logging.warning(
                f"[P6 Detect] DETECTED ✓ "
                f"title={s_title:.3f} popup={s_popup:.3f}")
        else:
            logging.debug(
                f"[P6 Detect] skip "
                f"title={s_title:.3f} popup={s_popup:.3f}")

        # ⭐ Save debug ảnh khi không detect
        if PHASE_6_SAVE_DEBUG_MATCH and not result['detected']:
            try:
                debug_frame = frame_bgr.copy()
                if c_title:
                    cv2.circle(debug_frame, c_title, 30, (0, 255, 255), 3)
                if c_popup:
                    cv2.circle(debug_frame, c_popup, 30, (0, 255, 0), 3)
                # ⭐ v27.x: Thêm emu_id vào tên file để không đè nhau
                _eid = get_current_emu() or "unknown"
                _sfx = _eid.replace("emulator-", "").replace(":", "_")
                self._save_debug_image(f"debug_phase6_detect_{_sfx}.png", debug_frame)
            except Exception:
                pass

        return result

    def _detect_phase_6_patch_fallback(self, frame_bgr, result):
        """Fallback: patch màu đỏ + vàng (giống bản cũ)."""
        tx, ty = COORD_PHASE_6_TITLE_720
        bx, by = COORD_PHASE_6_BTN_OPEN_CHAT_720
        t_info = self._patch_analysis(frame_bgr, tx, ty,
                                       radius=PHASE_6_PATCH_RADIUS)
        if t_info.get('patch') is not None:
            result['title_patch'] = t_info['patch']
            tr = self._phase6_title_red_ratio(t_info['patch'])
            result['title_red_ratio'] = tr
            result['title_ok'] = tr >= PHASE_6_MIN_TITLE_RED
        b_info = self._patch_analysis(frame_bgr, bx, by,
                                       radius=PHASE_6_PATCH_RADIUS)
        if b_info.get('patch') is not None:
            result['button_patch'] = b_info['patch']
            by_r = self._phase6_btn_yellow_ratio(b_info['patch'])
            result['button_yellow_ratio'] = by_r
            result['button_ok'] = by_r >= PHASE_6_MIN_BTN_YELLOW
        result['detected'] = result['title_ok'] and result['button_ok']
        logging.debug(f"[P6 Detect-Patch-Fallback] detected={result['detected']}")
        return result

    def handle_phase_6_once(self, client_mode='LDPLAYER', emu_id=None,
                             frame_bgr=None, is_paused_callback=None,
                             stop_after_revive=False,
                             skip_hijack_mgmt=False):
        if frame_bgr is None and self.adb_ctrl and emu_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception as e:
                logging.warning(f"[P6] Lỗi chụp: {e}")
        info = self.detect_phase_6_popup(frame_bgr)
        if PHASE_6_SAVE_PATCH_DEBUG:
            try:
                # ⭐ v27.x: Thêm emu_id vào tên file để không đè nhau
                _eid = get_current_emu() or "unknown"
                _sfx = _eid.replace("emulator-", "").replace(":", "_")
                if info.get('title_patch') is not None:
                    self._save_debug_image(f"debug_phase6_title_patch_{_sfx}.png",
                                            info['title_patch'])
                if info.get('button_patch') is not None:
                    self._save_debug_image(f"debug_phase6_button_patch_{_sfx}.png",
                                            info['button_patch'])
            except Exception:
                pass
        if not info['detected']:
            info['executed'] = False
            info['click_coord'] = None
            return info

        # ⭐ v25.3: Chọn flow dựa trên train_spot_text
        train_spot = get_train_spot(emu_id) or ""
        has_spot = bool(train_spot)
        if has_spot:
            logging.warning(
                f"[P6] 🚨 TRỌNG THƯƠNG (CÓ train_spot='{train_spot}') "
                f"→ flow 14 bước")
            steps = PHASE_6_STEPS_WITH_TRAIN
            check_after_step = 11   # NPC hồi sinh ở bước 11 (flow 14)
        else:
            logging.warning(
                "[P6] 🚨 TRỌNG THƯƠNG (CHƯA có train_spot) "
                "→ flow 13 bước")
            steps = PHASE_6_STEPS
            check_after_step = 10   # NPC hồi sinh ở bước 10 (flow 13)

        # ⭐ v23.35: Set hijack → main thread thoát phase hiện tại
        # ⭐ NEW: skip_hijack_mgmt=True → main thread đã xử lý hijack, không set lại
        if not skip_hijack_mgmt:
            set_hijack(emu_id)
        try:
            logging.warning(f"[P6] Chạy {len(steps)} bước hồi sinh...")
            for idx, step_tuple in enumerate(steps, start=1):
                if is_global_stop():
                    break
                    
                # ⭐ FIX: Ngắt P6 ngay lập tức nếu bị Pause
                if is_paused_callback and is_paused_callback():
                    logging.warning(f"[P6] ⏸️ Bị TẠM DỪNG tại bước {idx}. Ngắt P6!")
                    return info # Trả về kết quả sớm, clear_hijack sẽ được gọi ở finally

                action = step_tuple[0]
                cx = step_tuple[1]
                cy = step_tuple[2]
                delay = step_tuple[3]
                text = step_tuple[4] if len(step_tuple) > 4 else None

                if action == "click":
                    self._tap_at_720p(cx, cy, client_mode, emu_id,
                                       ignore_hijack=True)
                elif action == "paste":
                    # Click + type (dùng cho flow 13 bước)
                    self._tap_at_720p(cx, cy, client_mode, emu_id,
                                       ignore_hijack=True)
                    if delay > 0:
                        self._sleep_p6_only(2.0)
                    if text:
                        if text == "{TRAIN_SPOT}":
                            text = train_spot
                        if text:
                            self._type_text(text, client_mode, emu_id)
                elif action == "type":
                    # CHỈ type (không click) — dùng cho flow 14 bước
                    if text:
                        if text == "{TRAIN_SPOT}":
                            text = train_spot
                        if text:
                            self._type_text(text, client_mode, emu_id)

                if delay > 0:
                    self._sleep_p6_only(delay)
                elif idx == len(steps):
                    # ⭐ BƯỚC CUỐI: Chạy bộ về bãi -> Dùng Stuck Detection
                    # (4s khởi động chung ARRIVAL_STARTUP_SECONDS nằm trong
                    # wait_for_arrival_stuck_only)
                    logging.info(f"[P6] 🏃 Bước {idx} (Chạy bộ) — chờ 4s khởi động rồi mới poll...")

                    logging.info(f"[P6] 🏃 Bắt đầu quét Stuck Detection (threshold=2, interval=4s)...")
                    self.wait_for_arrival_stuck_only(
                        emulator_id=emu_id, poll_interval=4.0, event_pump=None,
                        target_location=None, click_rescue_coord=(632, 700),
                        stuck_threshold=2, max_wait=None, check_daily_rescue=False,
                        ignore_hijack=True, client_mode=client_mode) # ⭐ FIX: Bỏ qua cờ hijack do chính P6 set, để chạy quét thật

                # ⭐ v23.56 + v25.3: Detect UI state sau bước NPC hồi sinh
                if idx == check_after_step:
                    try:
                        logging.info(f"[P6] [B{idx}.5] Detect UI state...")
                        frame_check = None
                        if self.adb_ctrl and emu_id:
                            try:
                                frame_check = self.adb_ctrl.screencap(emu_id)
                            except Exception:
                                pass

                        ui_info = self.detect_ui_state_details(frame_check) \
                            if frame_check is not None else {"state": "UNKNOWN"}
                        ui_state = ui_info.get("state", "UNKNOWN")
                        logging.info(f"[P6] [B{idx}.5] UI state = {ui_state}")

                        if ui_state == "IN_INVENTORY":
                            ix, iy = COORD_INVENTORY_ACTION_720
                            logging.info(
                                f"[P6] [B{idx}.5] IN_INVENTORY → "
                                f"click ({ix}, {iy}) đóng túi đồ")
                            self._tap_at_720p(ix, iy, client_mode, emu_id,
                                               ignore_hijack=True)
                        elif ui_state == "IN_SKILL_AREA":
                            logging.info(
                                f"[P6] [B{idx}.5] IN_SKILL_AREA → không làm gì")
                        else:
                            logging.info(
                                f"[P6] [B{idx}.5] {ui_state} → không làm gì")

                        logging.info(f"[P6] [B{idx}.5] Chờ 3s...")
                        self._sleep_p6_only(3.0)
                    except Exception as e:
                        logging.warning(f"[P6] [B{idx}.5] Lỗi: {e}")

                    # ⭐ Stop sau revive: nhân vật VẪN đứng ở Địa Phủ →
                    # PC phải lên ngựa + bấm link vị trí trị liệu trong
                    # chat để tự chạy tới NPC trị liệu (icon "..."), rồi
                    # mới giao lại cho thread chính trị liệu + về bãi.
                    if stop_after_revive:
                        arr_status = None
                        if client_mode == 'PC_OFFICIAL':
                            arr_status = self._pc_p6_mount_and_goto_healer(
                                client_mode, emu_id)
                        info['pc_arrival_status'] = arr_status
                        info['pc_at_healer'] = (arr_status == 'ARRIVED')
                        logging.warning(
                            f"[P6] 🛑 Stop after revive (bước {idx}/{len(steps)}) — "
                            f"đã hồi sinh"
                            + (f", poll NPC={arr_status}" if arr_status else "")
                            + ", giao lại để trị liệu + về bãi")
                        if arr_status == 'STOPPED':
                            return info
                        break

            logging.info("[P6] Chờ 4s sau hồi sinh...")
            self._sleep_p6_only(4.0)

            info['executed'] = True
            info['click_coord'] = COORD_PHASE_6_BTN_OPEN_CHAT_720
            info['flow_used'] = 'WITH_TRAIN' if has_spot else 'NO_TRAIN'
            logging.warning(
                f"[P6] ✅ Xong Phase 6 ({len(steps)} bước) + 4s — clear hijack.")
        finally:
            if not skip_hijack_mgmt:
                clear_hijack(emu_id)
        return info

    def _pc_p6_mount_and_goto_healer(self, client_mode, emu_id):
        # Bước 11 của flow gốc (tab Quân đoàn) KHÔNG chạy trên nhánh PC vì
        # vòng lặp break ngay sau NPC hồi sinh → phải bấm tab ở đây, trước
        # khi dò link @GOTO vị trí trị liệu trong chat.
        tx, ty = COORD_PC_P6_CHAT_TAB_DOAN_720
        logging.warning(f"[P6] 💬 Mở kênh Quân đoàn trong chat ({tx}, {ty})")
        self._tap_at_720p(tx, ty, client_mode, emu_id, ignore_hijack=True)
        self._sleep_p6_only(2.0)

        frame = self._pc_p6_screencap(emu_id)
        if frame is not None and self._pc_p6_mount_visible(frame):
            mx, my = COORD_PC_P6_MOUNT_720
            logging.warning(f"[P6] 🐎 Lên ngựa tại ({mx}, {my})")
            self._tap_at_720p(mx, my, client_mode, emu_id, ignore_hijack=True)
            # Thanh "Đang triệu hồi" ~2.1s + animation → chờ 4s mới bấm link
            self._sleep_p6_only(4.0)
        else:
            logging.warning(
                "[P6] 🐎 Không thấy nút Ngựa (UI đang ở chế độ khác) — "
                "bỏ qua, link chat tự cho nhân vật lên ngựa")

        cx, cy = PC_P6_CHAT_LINK_FALLBACK_720
        frame = self._pc_p6_screencap(emu_id)
        found = self._pc_p6_find_heal_chat_link(frame) if frame is not None else None
        if found is not None:
            cx, cy = found
        else:
            logging.warning("[P6] ⚠️ OCR không thấy link vị trí trị liệu — "
                            "bấm dòng mới nhất")

        logging.warning(f"[P6] 🖱️ Bấm link vị trí trị liệu ({cx}, {cy})")
        self._tap_at_720p(cx, cy, client_mode, emu_id, ignore_hijack=True)

        # Mốc "đã tới": icon "..." hiện 2 vòng + HUD đứng yên 2 vòng liên
        # tiếp (lệch ≤1 px) — luồng P6 thường, giữ như cũ.
        logging.warning("[P6] ⏳ Chờ icon '...' + đứng yên 2 vòng tại NPC "
                        "trị liệu...")
        arr = self.wait_for_npc_button(
            client_mode=client_mode, emu_id=emu_id,
            click_coord=(cx, cy), event_pump=None, label='P6-Trị liệu')
        status = (arr or {}).get('status')
        if status == 'ARRIVED':
            logging.warning("[P6] ✅ Đã tới NPC trị liệu — giao lại trị liệu")
        elif status == 'STOPPED':
            logging.warning("[P6] ⏹️ Dừng theo yêu cầu khi đang chờ NPC")
        else:
            logging.warning(
                f"[P6] ⚠️ Chờ tới NPC {status} — thread chính sẽ chat "
                "lại vị trí trị liệu")
        return status

    def _pc_p6_screencap(self, emu_id):
        if not (self.adb_ctrl and emu_id):
            return None
        try:
            return self.adb_ctrl.screencap(emu_id, force_refresh=True)
        except Exception:
            return None

    def _pc_p6_mount_visible(self, frame_bgr):
        """Nút Ngựa chỉ tồn tại ở chế độ skill bar mở rộng — dò quầng vàng."""
        roi = self._crop_roi_720p(self._normalize_to_720p(frame_bgr),
                                  PC_P6_MOUNT_ROI_720)
        if roi is None or roi.size == 0:
            return False
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([15, 80, 140]),
                           np.array([40, 255, 255]))
        return (mask.mean() / 255.0) >= PC_P6_MOUNT_GOLD_MIN

    def _pc_p6_find_heal_chat_link(self, frame_bgr):
        """Dò 3 dòng chat (dưới → trên) tìm link vị trí trị liệu.

        Ưu tiên dòng đọc ra ĐÚNG toạ độ trị liệu (±COORD_TOLERANCE) vì
        dòng bán Đại Lý cũ có thể còn trong 3 dòng. OCR hụt số → lấy dòng
        map Đại Lý gần nhất (dòng mình vừa đăng nằm ở ĐÁY).
        """
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        fallback = None
        for roi_box in PC_P6_CHAT_LINE_ROIS:
            x1, y1, x2, y2 = roi_box
            roi = self._crop_roi_720p(frame_bgr, roi_box)
            if roi is None or roi.size == 0:
                continue
            try:
                gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
                big = cv2.resize(gray, None, fx=4.0, fy=4.0,
                                 interpolation=cv2.INTER_CUBIC)
                big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                         cv2.BORDER_CONSTANT, value=0)
                txt = pytesseract.image_to_string(
                    big, lang='vie', config='--psm 7 --oem 1').strip()
            except Exception:
                continue
            if not txt:
                continue
            loc = self._parse_location_from_text(txt)
            if not loc:
                continue
            lx = loc.get('x', -1)
            ly = loc.get('y', -1)
            exact = (abs(lx - PC_P6_HEAL_COORD[0]) <= COORD_TOLERANCE
                     and abs(ly - PC_P6_HEAL_COORD[1]) <= COORD_TOLERANCE)
            is_daily = (loc.get('map_norm') or '').startswith('DAIL')
            if not exact and not is_daily:
                continue

            # Bấm giữa dải chữ xanh của link: vị trí link lệch theo tên người gửi
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array([70, 60, 120]),
                               np.array([100, 255, 255]))
            ys, xs = np.nonzero(mask)
            if len(xs) >= 30:
                cx = x1 + (int(xs.min()) + int(xs.max())) // 2
                cy = y1 + (int(ys.min()) + int(ys.max())) // 2
            else:
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            if exact:
                logging.warning(
                    f"[P6] 📍 Link trị liệu '{loc.get('map_name')}' "
                    f"({lx}, {ly}) → bấm ({cx}, {cy})")
                return cx, cy
            if fallback is None:
                fallback = (cx, cy)
        if fallback is not None:
            logging.warning(f"[P6] 📍 Không đọc được đúng toạ độ trị liệu — "
                            f"bấm link Đại Lý gần nhất {fallback}")
        return fallback
