"""P4 — bán đồ tại Đại Lý, xử lý Phó Bản, quay lại bãi.

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403

_unreachable_toast_tpl = None


def _load_unreachable_toast_tpl():
    global _unreachable_toast_tpl
    if _unreachable_toast_tpl is None:
        tpl = cv2.imread(resource_path(TEMPLATE_UNREACHABLE_TOAST_PATH),
                         cv2.IMREAD_GRAYSCALE)
        _unreachable_toast_tpl = tpl if tpl is not None else False
    return _unreachable_toast_tpl


def parse_goto_coords(goto_text):
    """'@GOTO_1000_66_107' → {'x': 66, 'y': 107, ...} (None nếu sai định dạng)."""
    m = re.search(r'@[Gg][Oo][Tt][Oo]_\d+_(\d+)_(\d+)',
                  (goto_text or '').strip())
    if not m:
        return None
    return {'x': int(m.group(1)), 'y': int(m.group(2)),
            'map_norm': '', 'map_name': ''}


class TMP4:
    def detect_npc_action_buttons(self, frame_bgr, min_count=1):
        """Tìm TẤT CẢ icon "..." trong ROI (không chỉ điểm khớp nhất).

        Icon "..." không ẩn mà nhấp nháy sáng/mờ (~1.4s/chu kỳ), ngưỡng
        khớp đặt ở mức pha mờ nên lần poll nào cũng thấy icon. Đứng sát
        Đại Lý có thể thấy cả icon NPC bán ("Bỏ Lương") lẫn NPC Trị liệu.
        """
        result = {'detected': False, 'count': 0, 'dots': [],
                  'best_score': 0.0}
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result
        x1, y1, x2, y2 = ROI_NPC_ACTION_DOT_SEARCH_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        tg, tm = self._load_template(TEMPLATE_NPC_ACTION_DOT_PATH)
        if tg is None:
            return result
        rh, rw = gray.shape[:2]
        peaks = []
        for scale in NPC_ACTION_DOT_SCALES:
            tw = int(round(tg.shape[1] * scale))
            th = int(round(tg.shape[0] * scale))
            if tw < 8 or th < 8 or tw > rw or th > rh:
                continue
            interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
            rt = cv2.resize(tg, (tw, th), interpolation=interp)
            if tm is not None:
                rm = cv2.resize(tm, (tw, th), interpolation=cv2.INTER_NEAREST)
                mr = cv2.matchTemplate(gray, rt, cv2.TM_CCORR_NORMED, mask=rm)
            else:
                mr = cv2.matchTemplate(gray, rt, cv2.TM_CCOEFF_NORMED)
            mr = np.nan_to_num(mr, nan=0.0, posinf=0.0, neginf=0.0)
            ys, xs = np.where(mr >= NPC_ACTION_DOT_MATCH_THRESHOLD)
            for yy, xx in zip(ys.tolist(), xs.tolist()):
                peaks.append((float(mr[yy, xx]), xx + tw // 2,
                              yy + th // 2))
        peaks.sort(key=lambda p: -p[0])

        # Gộp các đỉnh sát nhau (cùng 1 icon ở các scale khác nhau).
        sep = NPC_ACTION_DOT_DISTINCT_MIN_PX
        dots = []
        for score, cx, cy in peaks:
            if any((cx - dx) ** 2 + (cy - dy) ** 2 <= sep * sep
                   for _, dx, dy in dots):
                continue
            dots.append((score, cx, cy))

        result['count'] = len(dots)
        result['dots'] = [((cx + x1, cy + y1), score)
                          for score, cx, cy in dots]
        result['best_score'] = dots[0][0] if dots else 0.0
        result['detected'] = len(dots) >= min_count
        return result

    def detect_npc_action_button(self, frame_bgr):
        """Icon "..." khớp nhất (API cũ, dùng cho log/kiểm tra nhanh)."""
        res = self.detect_npc_action_buttons(frame_bgr, min_count=1)
        return {'detected': res['detected'], 'score': res['best_score'],
                'center': res['dots'][0][0] if res['dots'] else None}

    def detect_unreachable_toast(self, frame_bgr):
        """Toast "Vị trí này không thể đến được!" có trên frame?

        Game chỉ báo câu này khi bấm link tới ĐÚNG chỗ nhân vật đang
        đứng → nhân vật đã ở đích, chat/bấm lại link là vô nghĩa.
        Chốt 29/11 (user): thấy toast thì coi như ĐÃ TỚI NƠI.
        """
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return False
        tpl = _load_unreachable_toast_tpl()
        if tpl is False:
            return False
        x1, y1, x2, y2 = ROI_UNREACHABLE_TOAST_720
        hsv = cv2.cvtColor(frame_bgr[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (80, 60, 160), (105, 255, 255))
        if mask.shape[0] < tpl.shape[0] or mask.shape[1] < tpl.shape[1]:
            return False
        score = cv2.matchTemplate(
            mask, tpl, cv2.TM_CCOEFF_NORMED).max()
        return float(score) >= UNREACHABLE_TOAST_THRESHOLD

    def wait_for_npc_button(self, client_mode='LDPLAYER', emu_id=None,
                            click_coord=COORD_PHASE_4_AFTER_ARRIVAL_STEP2_720,
                            poll_interval=NPC_ACTION_DOT_POLL_INTERVAL,
                            max_wait=NPC_ACTION_DOT_MAX_WAIT,
                            stuck_threshold=NPC_ACTION_DOT_STUCK_REQUIRED,
                            min_dots=NPC_ACTION_DOT_MIN_COUNT,
                            confirm_polls=NPC_ACTION_DOT_CONFIRM_POLLS,
                            startup_seconds=ARRIVAL_STARTUP_SECONDS,
                            stuck_arrive=False,
                            require_icon=False,
                            arrive_coord=None,
                            arrive_tol=NPC_ACTION_DOT_ARRIVE_TOL,
                            max_reclicks=0,
                            event_pump=None, label='NPC'):
        """Chờ nhân vật tới nơi rồi chốt ARRIVED — 2 chế độ.

        stuck_arrive=False (mặc định — mọi luồng THƯỜNG: P4 Short của acc
        thường, P4 NPC bán, Trị liệu, P6): chốt khi icon "..." hiện
        `confirm_polls` vòng liên tiếp VÀ toạ độ HUD đứng yên
        `stuck_threshold` vòng (lệch tối đa
        `NPC_ACTION_DOT_COORD_TOLERANCE` px mỗi trục). Đứng yên mà KHÔNG
        thấy icon → bấm lại link 1 lần (có thể kẹt giữa đường).

        stuck_arrive=True (CHỈ mode dồn vàng khoá — user chốt 29/11):
        đứng yên `stuck_threshold` vòng liên tiếp là ĐÃ TỚI NƠI, KHÔNG
        cần icon và KHÔNG bấm lại link. Điểm chờ trong Đại Lý không có
        NPC nên icon không bao giờ hiện; đòi icon sẽ bấm lại link mãi
        (live 15:16 phụ đứng đúng (240,217) mà bị bấm lại link 59 lần).
        Trong lúc chờ (và sau lần bấm lại link cứu hộ) dò toast "Vị trí
        này không thể đến được!" — game chỉ báo khi vừa bấm link tới
        ĐÚNG chỗ đang đứng, tức ĐÃ TỚI ĐÍCH → chốt ARRIVED luôn.

        require_icon=True (chỉ dùng cùng stuck_arrive, mode dồn vàng
        khoá): đích có NPC thật (Bỏ Lương, Trị liệu, Truyền) nên phải
        thấy icon "..." `confirm_polls` vòng liên tiếp + đứng yên
        `stuck_threshold` vòng mới chốt (user chốt 29/11). Điểm chờ
        (không NPC) giữ require_icon=False. KHÁC điểm chờ, đích NPC có
        cứu hộ (chốt 29/11): đứng yên mà lệch `arrive_coord` quá
        `arrive_tol` px VÀ chưa thấy icon nào (auto-walk dừng non) thì
        bấm lại `click_coord`, tối đa `max_reclicks` lần.

        Cả 2 chế độ: trước khi poll chờ `startup_seconds` (mặc định 4s)
        để nhân vật lấy đà chạy; không đọc được toạ độ HUD
        `NPC_ACTION_DOT_UNREADABLE_RECLICK` vòng VÀ không thấy icon nào
        thì bấm lại link 1 lần cứu hộ.
        """

        def _shot():
            if self.adb_ctrl and emu_id:
                try:
                    return self.adb_ctrl.screencap(emu_id, force_refresh=True)
                except Exception:
                    return None
            return None

        def _toast_arrived():
            # Toast chỉ là bằng chứng cho mode dồn vàng khoá.
            if not stuck_arrive:
                return False
            frame = _shot()
            if frame is None:
                return False
            try:
                return self.detect_unreachable_toast(frame)
            except Exception:
                return False

        def _startup_wait(seconds):
            """Chờ khởi động, ngắt ngay nếu game báo 'không thể đến được!'.

            Toast chỉ sống ~2 s sau cú bấm link — chờ hết 4 s rồi mới poll
            thì đã lỡ mất (live 29/11: phụ đứng đúng (240,217) mà toast
            hiện rồi vẫn bấm lại link 37 lần).
            """
            end = time.time() + max(0.0, seconds)
            while True:
                if is_global_stop():
                    return 'STOP'
                if is_hijacked(emu_id):
                    return 'HIJACK'
                if _toast_arrived():
                    return 'TOAST'
                if time.time() >= end:
                    return 'OK'
                self._sleep_with_event_pump(0.3, event_pump)

        if startup_seconds > 0:
            logging.info(
                f"[{label}] ⏳ Chờ {startup_seconds:.0f}s khởi động sau khi "
                "click link rồi mới bắt đầu poll...")
        woke = _startup_wait(startup_seconds)
        if woke == 'TOAST':
            logging.warning(
                f"[{label}] ✅ Game báo 'Vị trí này không thể đến được!' "
                f"— nhân vật đã ở đích; chốt ARRIVED, không bấm lại link")
            return {'status': 'ARRIVED', 'polls': 0, 'score': 0.0,
                    'dots': [], 'center': None,
                    'reason': 'UNREACHABLE_TOAST', 'elapsed': 0.0}
        if woke == 'STOP':
            return {'status': 'STOPPED', 'polls': 0}
        if woke == 'HIJACK':
            return {'status': 'HIJACKED', 'polls': 0}

        start = time.time()
        polls = 0
        last_coord = None
        stuck_count = 0
        match_streak = 0
        unreadable = 0
        unreadable_clicked = False
        reclicks = 0
        best_score = 0.0

        while True:
            if is_global_stop():
                return {'status': 'STOPPED', 'polls': polls}
            if is_hijacked(emu_id):
                return {'status': 'HIJACKED', 'polls': polls}
            elapsed = time.time() - start
            if max_wait is not None and elapsed > max_wait:
                if stuck_arrive and not require_icon:
                    logging.warning(
                        f"[{label}] ⏱️ Quá {max_wait:.0f}s chưa chốt được "
                        f"đứng yên {stuck_threshold} vòng (vị trí "
                        f"{last_coord}) — bỏ chờ, đi tiếp")
                else:
                    logging.warning(
                        f"[{label}] ⏱️ Quá {max_wait:.0f}s chưa đủ mốc "
                        f"tới NPC (icon '...' {confirm_polls} vòng + đứng "
                        f"yên {stuck_threshold} vòng, vị trí {last_coord}) "
                        f"— bỏ chờ, đi tiếp")
                return {'status': 'TIMEOUT', 'polls': polls,
                        'elapsed': elapsed, 'score': best_score}

            polls += 1
            frame = _shot()
            hit = self.detect_npc_action_buttons(frame, min_count=min_dots)
            if (hit['count'] < min_dots
                    and (not stuck_arrive or require_icon)):
                # Icon nhấp nháy sáng/mờ ~1.4 s/chu kỳ → chụp thêm 1 lần
                # sau 0.35 s để không bỏ lỡ pha sáng.
                self._sleep_with_event_pump(0.35, event_pump)
                frame2 = _shot()
                hit2 = self.detect_npc_action_buttons(frame2,
                                                       min_count=min_dots)
                if hit2['best_score'] > hit['best_score']:
                    hit = hit2
                    if frame2 is not None:
                        frame = frame2
            best_score = max(best_score, hit['best_score'])
            if hit['count'] >= min_dots:
                match_streak += 1
            else:
                match_streak = 0

            cur = (self.read_current_location(frame)
                   if frame is not None else None)
            coord = None
            # Chỉ tin toạ độ HUD; toạ độ đọc từ chat là vị trí ĐÍCH đã gửi.
            if cur and cur.get('name_source', 'hud') == 'hud':
                x, y = cur.get('x', -1), cur.get('y', -1)
                if x >= 0 and y >= 0:
                    coord = (x, y)

            if coord is None:
                unreadable += 1
                last_coord = None
                stuck_count = 0
                # Không đọc được toạ độ HUD = không chứng minh được "đứng
                # yên" → chưa chốt. Chỉ cứu hộ click lại link sau
                # NPC_ACTION_DOT_UNREADABLE_RECLICK vòng không đọc nổi.
            else:
                unreadable = 0
                unreadable_clicked = False
                same = (last_coord is not None
                        and abs(coord[0] - last_coord[0])
                        <= NPC_ACTION_DOT_COORD_TOLERANCE
                        and abs(coord[1] - last_coord[1])
                        <= NPC_ACTION_DOT_COORD_TOLERANCE)
                stuck_count = stuck_count + 1 if same else 0
                last_coord = coord

            if stuck_arrive:
                # Mode dồn vàng khoá (user chốt 29/11): đứng yên
                # `stuck_threshold` vòng liên tiếp = ĐÃ TỚI NƠI. Điểm chờ
                # (require_icon=False) KHÔNG đòi icon "..." (không có NPC
                # nên icon không bao giờ hiện) và KHÔNG bấm lại link —
                # live 15:16 phụ đứng đúng (240,217) mà vẫn bị bấm lại 59
                # lần. Đích có NPC thật (Bỏ Lương/Trị liệu/Truyền,
                # require_icon=True) phải thấy icon "..." đủ
                # `confirm_polls` vòng như luồng thường, vẫn không bấm lại.
                icon_ok = (not require_icon
                           or (hit['count'] >= min_dots
                               and match_streak >= confirm_polls))
                icon_note = (f", {match_streak}/{confirm_polls} vòng"
                             if require_icon else '')
                if stuck_count >= stuck_threshold and icon_ok:
                    logging.warning(
                        f"[{label}] ✅ Đứng yên {stuck_count} vòng tại "
                        f"{coord} (icon {hit['count']}/{min_dots}"
                        f"{icon_note}, score max {best_score:.2f}) — đã "
                        "tới nơi, chốt ARRIVED")
                    return {'status': 'ARRIVED', 'polls': polls,
                            'score': best_score, 'dots': hit['dots'],
                            'center': (hit['dots'][0][0]
                                       if hit['dots'] else None),
                            'reason': ('STUCK' if not require_icon
                                       else 'STUCK_NPC_ICON'),
                            'elapsed': time.time() - start}
            else:
                # Luồng thường: icon "..." hiện đủ `confirm_polls` vòng VÀ
                # toạ độ HUD đứng yên `stuck_threshold` vòng mới chốt.
                if (stuck_count >= stuck_threshold
                        and match_streak >= confirm_polls):
                    logging.warning(
                        f"[{label}] ✅ Đã tới NPC — icon '...' "
                        f"{match_streak}/{confirm_polls} vòng + đứng yên "
                        f"{stuck_count}/{stuck_threshold} vòng tại {coord} "
                        f"(score max {best_score:.2f})")
                    return {'status': 'ARRIVED', 'polls': polls,
                            'score': best_score, 'dots': hit['dots'],
                            'center': (hit['dots'][0][0]
                                       if hit['dots'] else None),
                            'reason': 'NPC_ICON',
                            'elapsed': time.time() - start}

            # OCR không đọc nổi toạ độ: cứu hộ 1 lần cho tới khi đọc lại
            # được (tránh spam link chạy khi HUD bị che/mất). Luồng thường
            # còn bấm lại link khi đã đứng yên mà không thấy icon (có thể
            # kẹt giữa đường); mode dồn vàng khoá điểm chờ (require_icon=
            # False) KHÔNG bấm lại — đứng yên là đã tới nơi.
            # Cứu hộ đích NPC trong mode dồn vàng khoá: auto-walk dừng non
            # (live 29/11 trưởng dừng (224,204) còn Bỏ Lương ở (218,199))
            # nên icon "..." không hiện → trước đây chờ đủ 300s rồi bỏ lượt
            # bán. Nay đứng yên mà lệch đích quá `arrive_tol` VÀ chưa thấy
            # icon thì bấm lại dòng chat, tối đa `max_reclicks` lần.
            npc_rescue = bool(
                stuck_arrive and require_icon and arrive_coord is not None
                and coord is not None
                and hit['count'] < min_dots
                and stuck_count >= stuck_threshold
                and reclicks < max_reclicks
                and (abs(coord[0] - arrive_coord[0]) > arrive_tol
                     or abs(coord[1] - arrive_coord[1]) > arrive_tol))
            ocr_rescue = (hit['count'] == 0
                          and unreadable >= NPC_ACTION_DOT_UNREADABLE_RECLICK
                          and not unreadable_clicked)
            stuck_no_icon = (not stuck_arrive
                             and hit['count'] == 0
                             and stuck_count >= stuck_threshold)
            if ocr_rescue or stuck_no_icon or npc_rescue:
                if npc_rescue:
                    why = (f"Đứng yên {stuck_count} vòng tại {coord} lệch "
                           f"đích {arrive_coord} quá {arrive_tol} px và "
                           f"chưa thấy icon '...' (cứu hộ "
                           f"{reclicks + 1}/{max_reclicks})")
                elif ocr_rescue:
                    why = (f"Không đọc được vị trí {unreadable} vòng và "
                           f"chưa thấy icon '...'")
                else:
                    why = (f"Đứng yên {stuck_count} vòng nhưng chưa thấy "
                           f"icon '...'")
                logging.warning(
                    f"[{label}] 🔁 {why} → click lại {click_coord} "
                    f"rồi poll tiếp")
                self._tap_at_720p(click_coord[0], click_coord[1],
                                  client_mode, emu_id)
                if npc_rescue:
                    reclicks += 1
                unreadable_clicked = True
                unreadable = 0
                last_coord = None
                stuck_count = 0
                match_streak = 0
                woke = _startup_wait(
                    max(startup_seconds, ARRIVAL_STARTUP_SECONDS))
                if woke == 'TOAST':
                    logging.warning(
                        f"[{label}] ✅ Bấm lại link nhưng game báo 'Vị trí "
                        f"này không thể đến được!' — nhân vật đã ở đích; "
                        f"chốt ARRIVED (không bấm lại nữa)")
                    return {'status': 'ARRIVED', 'polls': polls,
                            'score': best_score, 'dots': [],
                            'center': None,
                            'reason': 'UNREACHABLE_TOAST',
                            'elapsed': time.time() - start}
                if woke == 'STOP':
                    return {'status': 'STOPPED', 'polls': polls}
                if woke == 'HIJACK':
                    return {'status': 'HIJACKED', 'polls': polls}
                continue

            if stuck_arrive:
                logging.info(
                    f"[{label}] ⏳ Chưa tới nơi (poll #{polls}, đứng yên "
                    f"{stuck_count}/{stuck_threshold}, icon "
                    f"{hit['count']}/{min_dots} ({match_streak}/"
                    f"{confirm_polls} vòng), score max "
                    f"{best_score:.2f}, vị trí {coord}) — chờ tiếp")
            else:
                logging.info(
                    f"[{label}] ⏳ Chưa đủ mốc tới NPC (poll #{polls}, "
                    f"icon {hit['count']}/{min_dots} "
                    f"({match_streak}/{confirm_polls} vòng), đứng yên "
                    f"{stuck_count}/{stuck_threshold}, score max "
                    f"{best_score:.2f}, vị trí {coord}) — chờ tiếp")
            self._sleep_with_event_pump(poll_interval, event_pump)

    def detect_mount_loading(self, frame_bgr):
        """Điểm khớp thanh loading 'Đang triệu hồi' trên hàng tab."""
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return 0.0
        x1, y1, x2, y2 = ROI_P4_MOUNT_LOADING_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return 0.0
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        score, _ = self._match_icon(gray, TEMPLATE_P4_MOUNT_LOADING_PATH,
                                    P4_MOUNT_LOADING_SCALES)
        return score

    def wait_for_mount_loading(self, emu_id=None, event_pump=None,
                               label='P4 Short'):
        """Quan sát thanh loading "Đang triệu hồi" sau khi bấm nút Ngựa.

        Trả về (ok, elapsed). KHÔNG bấm lại: đo live cho thấy bấm lần 2 khi
        đang cưỡi không hiện thanh loading mà còn làm xuống ngựa.
        """
        start = time.time()
        score = 0.0
        while time.time() - start < P4_MOUNT_LOADING_WAIT:
            if is_global_stop():
                return False, time.time() - start
            frame = None
            if self.adb_ctrl and emu_id:
                try:
                    frame = self.adb_ctrl.screencap(
                        emu_id, force_refresh=True)
                except Exception:
                    frame = None
            score = self.detect_mount_loading(frame)
            if score >= P4_MOUNT_LOADING_THRESHOLD:
                logging.info(
                    f"[{label}] ✅ Thanh loading 'Đang triệu hồi' đã hiện "
                    f"(score={score:.2f}) sau {time.time() - start:.1f}s")
                return True, time.time() - start
            self._sleep_with_event_pump(P4_MOUNT_LOADING_POLL, event_pump)
        logging.warning(
            f"[{label}] ⚠️ Không thấy thanh 'Đang triệu hồi' sau "
            f"{P4_MOUNT_LOADING_WAIT:.0f}s (score {score:.2f}) — có thể đã "
            f"cưỡi sẵn; không bấm lại (bấm lại sẽ xuống ngựa), "
            f"vẫn chờ đủ {PHASE_4_AFTER_ARRIVAL_DELAY1:.0f}s rồi đi tiếp")
        return False, time.time() - start

    def execute_phase_4_after_arrival(self, client_mode='LDPLAYER',
                                       emu_id=None, event_pump=None,
                                       stuck_arrive=False):
        logging.info("🚀 [PHASE 4 - SHORT]")
        clicks = []
        s1x, s1y = COORD_PHASE_4_AFTER_ARRIVAL_STEP1_720
        self._tap_at_720p(s1x, s1y, client_mode, emu_id)
        clicks.append((s1x, s1y))

        # ⭐ P4 SHORT: bấm nút Ngựa đúng 1 lần rồi xác nhận thanh loading
        # "Đang triệu hồi" đã hiện (không bấm lại — bấm lại khi đang cưỡi
        # sẽ xuống ngựa), sau đó chờ nốt cho tổng thời gian lên ngựa =
        # PHASE_4_AFTER_ARRIVAL_DELAY1.
        mount_ok, waited = self.wait_for_mount_loading(
            emu_id=emu_id, event_pump=event_pump)
        remain = max(0.0, PHASE_4_AFTER_ARRIVAL_DELAY1 - waited)
        logging.info(
            f"[P4 Short] 🐎 {'Đã lên ngựa' if mount_ok else 'Chưa xác nhận lên ngựa'}"
            f" — chờ {remain:.1f}s nữa")
        self._sleep_with_event_pump(remain, event_pump, jitter_mode='none')

        s2x, s2y = COORD_PHASE_4_AFTER_ARRIVAL_STEP2_720
        self._tap_at_720p(s2x, s2y, client_mode, emu_id)
        clicks.append((s2x, s2y))
        
        # ⭐ Mốc ĐÃ TỚI NƠI: mode dồn vàng khoá (stuck_arrive) = đứng yên 2
        # vòng (toạ độ HUD lệch ≤1 px), không cần icon; luồng thường = icon
        # "..." hiện 2 vòng + đứng yên 2 vòng như cũ.
        if stuck_arrive:
            logging.info(
                "[P4 Short] 🔎 Chờ đứng yên 2 vòng (không cần icon '...')...")
        else:
            logging.info(
                "[P4 Short] 🔎 Chờ icon '...' hiện + đứng yên 2 vòng...")
        arrival = self.wait_for_npc_button(
            client_mode=client_mode, emu_id=emu_id,
            click_coord=(s2x, s2y), event_pump=event_pump,
            min_dots=NPC_ACTION_DOT_MIN_COUNT,
            stuck_arrive=stuck_arrive,
            label='P4 Short')
        status = arrival.get('status', 'TIMEOUT')
        if status in ('STOPPED', 'HIJACKED'):
            final_status = status
        elif status == 'ARRIVED':
            final_status = 'SUCCESS'
        else:
            final_status = 'ARRIVAL_TIMEOUT'

        return {'status': final_status, 'phase': 'PHASE_4_SHORT',
                'clicks': clicks,
                'clicked_coord': clicks[-1] if clicks else None,
                'arrival_result': arrival}

    def _try_phase_4_branch_teleport(self, client_mode='LDPLAYER',
                                      emu_id=None, event_pump=None,
                                      chat_info=None, require_icon=False):
        """Truyền về gần bãi theo bảng 7 map. `chat_info` đã đọc sẵn (pool
        tự đọc dòng chat khớp toạ độ bãi) thì dùng luôn, không đọc lại.

        require_icon=True (mode dồn vàng khoá, bước "Truyền"): sau khi
        chọn trạm, đứng yên phải kèm icon "..." mới chốt tới nơi (user
        chốt 29/11); luồng thường giữ đứng yên đơn thuần.
        """
        if chat_info is None:
            logging.info(
                "[P4 Branch] 🔍 Bắt đầu đọc Chat để check Map Teleport...")
            chat_info = self.read_chat_target_location(emulator_id=emu_id)
        else:
            logging.info(
                "[P4 Branch] 🔍 Dùng dòng chat đã đọc sẵn để check Map "
                "Teleport...")
        if not chat_info:
            logging.warning("[P4 Branch] ⏭ Bỏ qua Teleport: Không đọc được toạ độ từ Chat (có thể chat đã đóng hoặc OCR fail).")
            return None
            
        map_norm = (chat_info.get('map_norm') or '').strip().upper()
        logging.info(f"[P4 Branch] 📖 Đọc được từ Chat: Map='{chat_info.get('map_name')}' (Norm: '{map_norm}') | Toạ độ: ({chat_info.get('x')}, {chat_info.get('y')})")
        
        matched_key = None
        # Khớp khoá DÀI trước để tên dài không bị tên ngắn nuốt (vd
        # BACHSADIEMKHANH trước DIEMHO).
        for key in sorted(PHASE_4_BRANCH_FINAL_STEPS, key=len, reverse=True):
            if key in map_norm:
                matched_key = key
                break
                
        if matched_key is None:
            logging.info(f"[P4 Branch] ⏭ Bỏ qua Teleport: Map '{map_norm}' không có trong danh sách hỗ trợ.")
            return None
            
        final_steps = PHASE_4_BRANCH_FINAL_STEPS[matched_key]
        logging.info(f"[P4 Branch] ⭐ MATCH Map '{matched_key}' → BẮT ĐẦU TELEPORT!")
        
        for cx, cy, delay in PHASE_4_BRANCH_COMMON_PRE:
            if is_global_stop():
                return {'matched': matched_key, 'final_steps': final_steps,
                        'final_count': len(final_steps), 'stopped': True}
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            if delay > 0:
                self._sleep_with_event_pump(delay, event_pump)
            elif cx == 970 and cy == 381:
                # ⭐ Stuck Detection cho bước chọn trạm đích trên Mini Map
                logging.info("[P4 Teleport] 🏃 Chạy tới trạm đích — Stuck Detection (threshold=2)...")
                
                # ⭐ Chỉ chờ nhân vật dừng lại sau khi teleport — KHÔNG truyền
                # toạ độ bãi (kết quả không dùng để chốt arrival; bước 11 mới
                # đối chiếu toạ độ đích thật).
                self.wait_for_arrival_stuck_only(
                    emulator_id=emu_id, poll_interval=2.0, event_pump=event_pump,
                    target_location=None, click_rescue_coord=(632, 700),
                    stuck_threshold=2, max_wait=None, check_daily_rescue=True,
                    client_mode=client_mode, require_icon=require_icon)
                
        if matched_key in PHASE_4_BRANCH_SCROLL_MAPS:
            if is_global_stop():
                return {'matched': matched_key, 'final_steps': final_steps,
                        'final_count': len(final_steps), 'stopped': True}
            logging.info(
                f"[P4 Branch] ↕ Kéo danh sách lên để thấy nút '{matched_key}'")
            self._drag_at_720p(*PHASE_4_BRANCH_SCROLL_DRAG,
                               client_mode=client_mode, emulator_id=emu_id)
            self._sleep_with_event_pump(1.0, event_pump)

        for idx, (fcx, fcy, fdelay) in enumerate(final_steps, start=1):
            if is_global_stop():
                break
            self._tap_at_720p(fcx, fcy, client_mode, emu_id)
            if fdelay > 0:
                self._sleep_with_event_pump(fdelay, event_pump)
                
        logging.info(f"[P4 Branch] ✅ Đã click xong các trạm Teleport cho Map '{matched_key}'")
        return {'matched': matched_key, 'final_steps': final_steps,
                'final_count': len(final_steps)}

    def execute_post_arrival_steps(self, client_mode='LDPLAYER',
                                    emu_id=None, event_pump=None):
        clicks_done = []
        for idx, (cx, cy, delay_after) in enumerate(POST_ARRIVAL_STEPS, start=1):
            if is_global_stop():
                break
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            clicks_done.append((cx, cy))
            if delay_after > 0:
                self._sleep_with_event_pump(delay_after, event_pump)
        return {'status': 'SUCCESS', 'clicks': clicks_done,
                'count': len(clicks_done)}

    def wait_for_arrival_stuck_only(self, emulator_id=None, poll_interval=3.0, event_pump=None, target_location=None, click_rescue_coord=(632, 649), stuck_threshold=3, max_wait=1000.0, check_daily_rescue=True, ignore_hijack=False, client_mode='LDPLAYER', require_map_norm=None, startup_seconds=ARRIVAL_STARTUP_SECONDS, require_startup_move=False, require_icon=False):
        attempt_count = 0
        last_stuck_coord = None
        stuck_count = 0
        ocr_fail_clicked = False
        none_streak = 0
        anchor_coord = None          # vị trí lúc bắt đầu poll (chỗ vừa click link)
        moved_since_click = False    # nhân vật đã chạy khỏi anchor chưa
        reclick_count = 0
        icon_miss_cycles = 0         # đứng yên nhưng chưa thấy icon "..."

        start_wait_time = time.time()
        STUCK_COUNT_THRESHOLD_OCR_FAIL = 4
        STUCK_COUNT_THRESHOLD_AFTER_CLICK = 2
        STUCK_COUNT_THRESHOLD_NORMAL = stuck_threshold
        MAX_RECLICKS = 5
        # require_icon (mode dồn vàng khoá, đích "Truyền"): đứng yên mà
        # không thấy icon "..." thì chờ thêm tối đa chừng này lượt chốt
        # (mỗi lượt = stuck_threshold vòng) rồi vẫn nhận đứng yên để
        # luồng không treo vĩnh viễn khi ROI icon trượt.
        ICON_MISS_CYCLES_MAX = 4
        NONE_STREAK_MAX = max(12, int(60.0 / max(poll_interval, 0.5)))   # poll liên tiếp không đọc được vị trí → thoát (tối thiểu ~60s cho màn hình loading)

        target_x = target_location.get('x', -1) if target_location else -1
        target_y = target_location.get('y', -1) if target_location else -1
        target_map_norm = target_location.get('map_norm', '') if target_location else ''

        def _require_ok(cur):
            """Chỉ nhận ARRIVED khi map hiện tại khớp map yêu cầu (nếu có).

            Map đọc từ chat/cache là toạ độ ĐÍCH chứ không phải vị trí hiện
            tại → không được dùng để xác nhận đã tới nơi.
            """
            if not require_map_norm:
                return True
            if (cur.get('name_source', 'hud') != 'hud'):
                return False
            return map_names_match(cur.get('map_norm', ''),
                                   normalize_map_name(require_map_norm))

        # ⭐ Sau khi click link, nhân vật cần vài giây "khởi động" mới bắt đầu
        # chạy — chờ 4s (ARRIVAL_STARTUP_SECONDS) trước khi poll để không
        # đếm nhầm là đứng yên.
        if startup_seconds > 0:
            logging.info(
                f"[Arrival] ⏳ Chờ {startup_seconds:.0f}s khởi động sau khi click "
                "link rồi mới bắt đầu poll...")
            if ignore_hijack:
                # P6 tự set cờ hijack → dùng sleep chỉ check stop.
                self._sleep_p6_only(startup_seconds)
            else:
                self._sleep_with_event_pump(startup_seconds, event_pump)

        while True:
            if is_global_stop(): return {'status': 'STOPPED', 'stuck_count': stuck_count}
            if not ignore_hijack and is_hijacked(): return {'status': 'HIJACKED', 'stuck_count': stuck_count}
            
            if max_wait is not None and time.time() - start_wait_time > max_wait:
                logging.warning(f"[Arrival] ⏱️ Timeout {max_wait}s — trả về TIMEOUT")
                return {'status': 'TIMEOUT', 'stuck_count': stuck_count, 'last_current_location': None}
            
            attempt_count += 1
            frame_bgr = self.adb_ctrl.screencap(emulator_id) if self.adb_ctrl else None
            cur = self.read_current_location(frame_bgr)

            if cur:
                none_streak = 0
                cur_map_name = cur.get('map_name', '')
                cur_map_norm = cur.get('map_norm', '')
                cur_coord = (cur.get('x'), cur.get('y'))
                is_ocr_fail = (cur_coord[0] == -1 or cur_coord[1] == -1)

                # CASE 3: SO SÁNH CẢ TÊN MAP + TỌA ĐỘ ĐÍCH (Chốt tuyệt đối 100%)
                if not is_ocr_fail and target_x != -1 and target_y != -1:
                    dx = abs(cur_coord[0] - target_x)
                    dy = abs(cur_coord[1] - target_y)
                    is_map_match = map_names_match(cur_map_norm, normalize_map_name(target_map_norm)) if target_map_norm else True
                    
                    if dx == 0 and dy == 0 and is_map_match:
                        logging.warning(f"[Arrival] 🎯 CASE 3: TRÙNG KHỚP 100% TỌA ĐỘ ĐÍCH ({cur_coord[0]},{cur_coord[1]}) tại Map '{cur_map_name}' → ĐÃ ĐẾN BÃI TRAIN!")
                        return {'status': 'ARRIVED', 'last_current_location': cur, 'stuck_count': stuck_count}
                
                # CASE 1 & 2: XỬ LÝ ĐỨNG YÊN
                if is_ocr_fail:
                    # CASE 2: OCR LỖI TỌA ĐỘ
                    cur_state = (cur_map_name, -1, -1)
                    if last_stuck_coord == cur_state:
                        stuck_count += 1
                        if not ocr_fail_clicked and stuck_count >= STUCK_COUNT_THRESHOLD_OCR_FAIL:
                            logging.warning(f"[Arrival] ⚠️ OCR lỗi {stuck_count} lần → Click {click_rescue_coord} cứu hộ...")
                            self._tap_at_720p(click_rescue_coord[0], click_rescue_coord[1], client_mode, emulator_id)
                            ocr_fail_clicked = True
                            stuck_count = 0
                            last_stuck_coord = None
                            self._sleep_with_event_pump(1.5, event_pump)
                            continue 
                            
                        if ocr_fail_clicked and stuck_count >= STUCK_COUNT_THRESHOLD_AFTER_CLICK:
                            if _require_ok(cur):
                                logging.warning(f"[Arrival] ⚠️ Sau cứu hộ vẫn lỗi thêm {stuck_count} lần → Đã đến bãi!")
                                return {'status': 'ARRIVED', 'last_current_location': cur, 'stuck_count': stuck_count}
                            logging.warning(
                                f"[Arrival] ⚠️ Đứng yên {stuck_count} lần nhưng map hiện tại "
                                f"'{cur_map_name}' ≠ map đích '{require_map_norm}' → chưa tới nơi, chờ tiếp")
                            last_stuck_coord = None
                            stuck_count = 0
                    else:
                        last_stuck_coord = cur_state
                        stuck_count = 0
                else:
                    # CASE 1: ĐỌC TỌA ĐỘ BÌNH THƯỜNG
                    ocr_fail_clicked = False
                    if anchor_coord is None:
                        anchor_coord = cur_coord
                    elif (not moved_since_click
                          and (abs(cur_coord[0] - anchor_coord[0]) > 2
                               or abs(cur_coord[1] - anchor_coord[1]) > 2)):
                        moved_since_click = True
                        reclick_count = 0

                    if last_stuck_coord is not None and isinstance(last_stuck_coord, tuple) and len(last_stuck_coord) == 2:
                        if abs(cur_coord[0] - last_stuck_coord[0]) <= 2 and abs(cur_coord[1] - last_stuck_coord[1]) <= 2:
                            stuck_count += 1
                            if stuck_count >= STUCK_COUNT_THRESHOLD_NORMAL:
                                # ⭐ Đang đứng ở đúng chỗ vừa click link (đã
                                # teleport sẵn tới bãi) thì vẫn chốt.
                                at_target = (
                                    target_x != -1 and target_y != -1
                                    and abs(cur_coord[0] - target_x) <= COORD_TOLERANCE
                                    and abs(cur_coord[1] - target_y) <= COORD_TOLERANCE)
                                need_start = (require_startup_move
                                              and not moved_since_click
                                              and not at_target)
                                if need_start:
                                    reclick_count += 1
                                    if reclick_count > MAX_RECLICKS:
                                        logging.warning(
                                            f"[Arrival] ❌ Đứng yên tại {cur_coord} — đã click "
                                            f"lại link {MAX_RECLICKS} lần vẫn chưa chạy → TIMEOUT")
                                        return {'status': 'TIMEOUT',
                                                'stuck_count': stuck_count,
                                                'last_current_location': cur}
                                    logging.warning(
                                        f"[Arrival] ⚠️ Đứng yên tại {cur_coord} (chưa chạy khỏi "
                                        f"chỗ click) → click lại link {click_rescue_coord} "
                                        f"({reclick_count}/{MAX_RECLICKS}), chờ "
                                        f"{max(startup_seconds, ARRIVAL_STARTUP_SECONDS):.0f}s khởi động")
                                    self._tap_at_720p(click_rescue_coord[0],
                                                      click_rescue_coord[1],
                                                      client_mode, emulator_id)
                                    self._sleep_with_event_pump(
                                        max(startup_seconds, ARRIVAL_STARTUP_SECONDS), event_pump)
                                elif not _require_ok(cur):
                                    logging.warning(
                                        f"[Arrival] ⚠️ Đứng yên {stuck_count} lần tại '{cur_map_name}' "
                                        f"nhưng chưa phải map đích '{require_map_norm}' → chờ tiếp")
                                else:
                                    icon_ok = True
                                    if require_icon:
                                        icon_hit = self.detect_npc_action_buttons(
                                            frame_bgr, min_count=1)
                                        icon_ok = bool(icon_hit.get('detected'))
                                    if icon_ok:
                                        logging.warning(
                                            f"[Arrival] ⚠️ Đứng yên tại "
                                            f"{cur_coord} → Đã đến bãi!")
                                        return {'status': 'ARRIVED',
                                                'last_current_location': cur,
                                                'stuck_count': stuck_count}
                                    if icon_miss_cycles >= ICON_MISS_CYCLES_MAX:
                                        logging.warning(
                                            f"[Arrival] ⚠️ Đứng yên tại "
                                            f"{cur_coord} nhưng vẫn không "
                                            f"thấy icon '...' sau "
                                            f"{icon_miss_cycles} lượt — "
                                            "vẫn chốt đứng yên để không "
                                            "treo luồng")
                                        return {'status': 'ARRIVED',
                                                'last_current_location': cur,
                                                'stuck_count': stuck_count}
                                    icon_miss_cycles += 1
                                    logging.warning(
                                        f"[Arrival] ⏳ Đứng yên tại "
                                        f"{cur_coord} nhưng chưa thấy icon "
                                        f"'...' ({icon_miss_cycles}/"
                                        f"{ICON_MISS_CYCLES_MAX}) — chờ "
                                        "tiếp")
                                last_stuck_coord = None
                                stuck_count = 0
                        else:
                            last_stuck_coord = cur_coord
                            stuck_count = 0
                    else:
                        last_stuck_coord = cur_coord
                        stuck_count = 0
                        
                # Log hiển thị
                if is_ocr_fail:
                    thresh = STUCK_COUNT_THRESHOLD_AFTER_CLICK if ocr_fail_clicked else STUCK_COUNT_THRESHOLD_OCR_FAIL
                    status_str = f"OCR_LỖI({stuck_count}/{thresh})"
                else:
                    status_str = f"BÌNH_THƯỜNG({stuck_count}/{STUCK_COUNT_THRESHOLD_NORMAL})"
                    
                logging.info(f"[Arrival] Poll #{attempt_count}: Map='{cur_map_name}' ({cur_coord[0]},{cur_coord[1]}) | {status_str}")
            else:
                last_stuck_coord = None; stuck_count = 0
                none_streak += 1
                logging.warning(
                    f"[Arrival] Poll #{attempt_count}: cur=None "
                    f"({none_streak}/{NONE_STREAK_MAX})")
                if none_streak >= NONE_STREAK_MAX:
                    logging.warning(
                        f"[Arrival] ⚠️ Không đọc được vị trí {none_streak} lần liên tiếp "
                        "→ trả về TIMEOUT")
                    return {'status': 'TIMEOUT', 'stuck_count': stuck_count,
                            'last_current_location': None}
                
            self._sleep_with_event_pump(poll_interval, event_pump)

    def _verify_phoban_gate(self, gate_target, client_mode='LDPLAYER',
                            emu_id=None, event_pump=None,
                            max_wait=12.0, poll_interval=1.5):
        """Xác nhận đang đứng ĐÚNG NPC cổng Phó Bản.

        Đủ cả hai mới trả True: toạ độ HUD khớp toạ độ cổng trong
        `goto_npc_cmd` (sai số COORD_TOLERANCE) VÀ thấy icon tương tác
        "...". Không click gì thêm — sai thì trả False để flow dừng,
        tránh bấm NPC/map vào khoảng không.
        """
        deadline = time.time() + max_wait
        while time.time() < deadline:
            if is_global_stop() or is_hijacked():
                return False
            frame_bgr = None
            if self.adb_ctrl and emu_id:
                try:
                    frame_bgr = self.adb_ctrl.screencap(
                        emu_id, force_refresh=True)
                except Exception:
                    frame_bgr = None
            if frame_bgr is None:
                self._sleep_with_event_pump(poll_interval, event_pump)
                continue
            cur = self.read_current_location(frame_bgr)
            icon = self.detect_npc_action_buttons(frame_bgr, min_count=1)
            if cur:
                dx = abs(int(cur.get('x', -1)) - gate_target['x'])
                dy = abs(int(cur.get('y', -1)) - gate_target['y'])
            else:
                dx = dy = -1
            coord_ok = (dx >= 0 and dy >= 0
                        and dx <= COORD_TOLERANCE
                        and dy <= COORD_TOLERANCE)
            if coord_ok and icon.get('detected'):
                logging.warning(
                    f"[Phó Bản] ✅ Xác nhận đúng NPC cổng: HUD "
                    f"({cur.get('x')},{cur.get('y')}) ≈ "
                    f"({gate_target['x']},{gate_target['y']}) + icon '...'")
                return True
            logging.info(
                f"[Phó Bản] ⏳ Chưa xác nhận NPC cổng — HUD "
                f"({cur.get('x') if cur else '?'},"
                f"{cur.get('y') if cur else '?'}) lệch ({dx},{dy}), "
                f"icon={'có' if icon.get('detected') else 'không'}")
            self._sleep_with_event_pump(poll_interval, event_pump)
        return False

    def _execute_phoban_flow(self, client_mode, emu_id, event_pump, train_spot_text, phoban_config, on_link_click=None, post_arrival_steps=True, pool_mode=False):
        """
        ⭐ v25.5: Luồng 12 bước riêng cho Phó Bản (Dùng config linh hoạt)

        post_arrival_steps=False: tới bãi KHÔNG bấm auto (trưởng Dồn vàng
        khoá vào nhận đồ — không bao giờ train).
        pool_mode=True: chỉ mode Dồn vàng khoá — chọn kênh Quân đoàn trong
        popup chat + bật tab "Đoàn" trước khi bấm link. Luồng P4 thường
        giữ nguyên 12 bước gốc.
        """
        name = phoban_config.get("name_display", "Phó Bản")
        logging.warning(f"[Phó Bản] 🏯 Bắt đầu luồng 12 bước cho [{name}]. Train spot: {train_spot_text}")
        gate_target = parse_goto_coords(phoban_config.get("goto_npc_cmd", ""))
        
        # Bước 1: Mở chat
        self._tap_at_720p(425, 673, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)

        # Bước 1b (chốt 28/11 đợt 10 — CHỈ mode Dồn vàng khoá): chọn kênh
        # Quân đoàn trong popup chat (dropdown → Quân đoàn) như
        # `_pool_chat_send`. Không chọn thì lệnh @GOTO rơi vào kênh mặc
        # định ("Gần"/Thế giới) → tab Đoàn không có dòng của mình.
        if pool_mode:
            self._tap_at_720p(127, 521, client_mode, emu_id)
            self._sleep_with_event_pump(1.0, event_pump)
            self._tap_at_720p(128, 490, client_mode, emu_id)
            self._sleep_with_event_pump(1.0, event_pump)

        # Bước 2: Gõ lệnh đến Cổng Phó Bản (Đọc từ config)
        self._tap_at_720p(76, 555, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)
        self._type_text(phoban_config["goto_npc_cmd"], client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)
        
        # Bước 3: Gửi
        self._tap_at_720p(365, 518, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)
        
        # Bước 4: Đóng chat
        self._tap_at_720p(409, 107, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)

        # Bước 4b (CHỈ mode Dồn vàng khoá): panel chat có thể đang ở
        # "T.Bộ"/kênh khác; phải bật tab "Đoàn" (kiểm tra nút đỏ) thì dòng
        # đáy mới là lệnh @GOTO của mình để bấm link chạy.
        if pool_mode:
            self.select_chat_doan_tab(client_mode, emu_id,
                                      event_pump=event_pump)

        # Bước 5: Click link di chuyển đến Cổng
        self._tap_at_720p(632, 700, client_mode, emu_id)
        if on_link_click is not None:
            on_link_click()
        # ⭐ Chờ 4s khởi động chung (ARRIVAL_STARTUP_SECONDS) bên trong
        # wait_for_arrival_stuck_only rồi mới poll.
        logging.info(f"[Phó Bản] 🏃 Chạy tới NPC cổng — Stuck Detection (threshold=2)...")
        arrival_npc = self.wait_for_arrival_stuck_only(
            emulator_id=emu_id, poll_interval=2.0, event_pump=event_pump,
            target_location=None, click_rescue_coord=(632, 700),
            stuck_threshold=2,
            max_wait=None,
            check_daily_rescue=False,
            client_mode=client_mode,
            require_startup_move=True)
        if arrival_npc.get('status') in ('STOPPED', 'HIJACKED'):
            return arrival_npc
        logging.info(
            f"[Phó Bản] 🔎 Đã dừng chạy (status={arrival_npc.get('status')}) "
            "— xác minh NPC cổng trước khi click")

        # ⭐ Mục 3: chỉ click NPC/map khi đã xác nhận đứng ĐÚNG cổng
        # (toạ độ HUD khớp goto_npc_cmd + icon "..."). Không xác nhận được
        # thì dừng, KHÔNG bấm mù vào NPC/map.
        if gate_target is None:
            logging.error(
                "[Phó Bản] ⛔ Không đọc được toạ độ cổng từ "
                f"'{phoban_config.get('goto_npc_cmd')}' — không click mù")
            return {'status': 'GATE_NOT_REACHED', 'phase': 'PHOBAN_GATE',
                    'reason': 'NO_GATE_TARGET'}
        if not self._verify_phoban_gate(
                gate_target, client_mode=client_mode, emu_id=emu_id,
                event_pump=event_pump):
            logging.error(
                "[Phó Bản] ⛔ Chưa xác nhận đúng NPC cổng "
                f"({gate_target['x']},{gate_target['y']} + icon '...') "
                "— KHÔNG click NPC/map, dừng để tránh bấm mù")
            return {'status': 'GATE_NOT_REACHED', 'phase': 'PHOBAN_GATE',
                    'reason': 'GATE_NOT_VERIFIED',
                    'gate_target': gate_target,
                    'last_current_location':
                        arrival_npc.get('last_current_location')}

        # Bước 6: Mở NPC Cổng Phó Bản (Đọc từ config)
        self._tap_at_720p(phoban_config["npc_coord"][0], phoban_config["npc_coord"][1], client_mode, emu_id)
        self._sleep_with_event_pump(phoban_config["wait_after_npc"], event_pump)
        
        # Bước 7: Click vào map Phó bản (Đọc từ config)
        self._tap_at_720p(phoban_config["enter_coord"][0], phoban_config["enter_coord"][1], client_mode, emu_id)
        self._sleep_with_event_pump(phoban_config["wait_after_enter"], event_pump)
        
        # Bước 8: Mở chat (trong Phó bản)
        self._tap_at_720p(425, 673, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)

        # Bước 8b (CHỈ mode Dồn vàng khoá): chọn kênh Quân đoàn trong popup
        # chat trước khi gõ train_spot. Thiếu bước này lệnh @GOTO rơi vào
        # kênh mặc định → tab Đoàn không có dòng của mình.
        if pool_mode:
            self._tap_at_720p(127, 521, client_mode, emu_id)
            self._sleep_with_event_pump(1.0, event_pump)
            self._tap_at_720p(128, 490, client_mode, emu_id)
            self._sleep_with_event_pump(1.0, event_pump)

        # Bước 9: Gõ lệnh Train spot đã lưu
        self._tap_at_720p(76, 555, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)
        self._type_text(train_spot_text, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)
        
        # Bước 10: Gửi
        self._tap_at_720p(365, 518, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)
        
        # Bước 11: Đóng chat
        self._tap_at_720p(409, 107, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)

        # Bước 11b (CHỈ mode Dồn vàng khoá): bật tab "Đoàn" trước khi bấm
        # link bãi train trong Phó Bản — nếu không, dòng đáy là chat
        # [Thế giới] và link không chạy.
        if pool_mode:
            self.select_chat_doan_tab(client_mode, emu_id,
                                      event_pump=event_pump)

        # Bước 12: Click link di chuyển đến vị trí đánh quái
        self._tap_at_720p(632, 700, client_mode, emu_id)
        if on_link_click is not None:
            on_link_click()
        # ⭐ Chờ 4s khởi động chung (ARRIVAL_STARTUP_SECONDS) bên trong
        # wait_for_arrival_stuck_only rồi mới poll (threshold=2, KHÔNG timeout).
        # ⭐ Phải đối chiếu toạ độ đích lấy từ train_spot (VD '@GOTO_1000_66_107'):
        # nếu chỉ dựa vào "đứng yên" thì đứng ở cổng Phó Bản cũng bị coi là tới bãi.
        spot_target = parse_goto_coords(train_spot_text)
        if spot_target:
            logging.warning(
                f"[Phó Bản] 🎯 Toạ độ bãi đích: ({spot_target['x']},{spot_target['y']}) "
                "— chỉ chốt ARRIVED khi tới đúng toạ độ")
        else:
            logging.warning(
                f"[Phó Bản] ⚠️ Không đọc được toạ độ từ '{train_spot_text}' "
                "— chỉ dùng Stuck Detection")
        logging.info(f"[Phó Bản] 🏃 Chạy tới bãi train — Stuck Detection (threshold=2, no timeout)...")
        arrival = self.wait_for_arrival_stuck_only(
            emulator_id=emu_id, poll_interval=3.0, event_pump=event_pump,
            target_location=spot_target, click_rescue_coord=(632, 700),
            stuck_threshold=2,
            max_wait=None,
            check_daily_rescue=False,
            client_mode=client_mode,
            # 4s khởi động chung (mặc định của wait_for_arrival_stuck_only);
            # chỉ cần chặn trường hợp nhân vật CHƯA hề chạy khỏi chỗ click
            # mà đã "đứng yên 2 lần".
            require_startup_move=True)
            
        if arrival.get('status') == 'ARRIVED':
            logging.warning(f"[Phó Bản] ✅ Đã đến vị trí train trong {name}!")
            if post_arrival_steps:
                self.execute_post_arrival_steps(client_mode, emu_id,
                                                event_pump)
            else:
                logging.warning("[Phó Bản] ℹ️ Bỏ bước bật auto sau khi tới "
                                "bãi (trưởng chỉ nhận đồ)")
            
        return arrival

    # ── Bảng Bỏ Lương: nhận diện view Mua/Bán bằng đếm pixel ──────────
    SHOP_ORANGE_HSV = ((5, 110, 110), (32, 255, 255))
    SHOP_GREEN_HSV = ((35, 70, 60), (90, 255, 255))

    def _shop_hsv_count(self, frame_bgr, roi, bounds):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return 0
        x1, y1, x2, y2 = roi
        patch = frame_bgr[max(0, y1):y2, max(0, x1):x2]
        if patch.size == 0:
            return 0
        hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
        return int(np.count_nonzero(
            cv2.inRange(hsv, np.array(bounds[0], np.uint8),
                        np.array(bounds[1], np.uint8))))

    def _read_shop_view(self, emu_id=None, frame_bgr=None):
        """Trạng thái bảng Bỏ Lương từ 1 frame.

        Trả None nếu không có frame; ngược lại dict số đếm pixel + cờ
        shop_open / ban_tab / equip_filter / quick_on.
        Tab đang chọn được nhận qua lượng pixel cam; ngưỡng đặt theo tỉ lệ
        giữa 2 tab (không phụ thuộc độ sáng khi game tối lúc có popup).
        """
        if frame_bgr is None and self.adb_ctrl:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception:
                frame_bgr = None
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        orange = self.SHOP_ORANGE_HSV
        st = {
            'mua': self._shop_hsv_count(frame_bgr, ROI_SHOP_TAB_MUA_720, orange),
            'ban': self._shop_hsv_count(frame_bgr, ROI_SHOP_TAB_BAN_720, orange),
            'all': self._shop_hsv_count(frame_bgr, ROI_SHOP_FILTER_ALL_720, orange),
            'equip': self._shop_hsv_count(frame_bgr, ROI_SHOP_FILTER_EQUIP_720, orange),
            'quick': self._shop_hsv_count(frame_bgr, ROI_SHOP_QUICK_SELL_720,
                                          self.SHOP_GREEN_HSV),
            'gold_icon': self._shop_hsv_count(frame_bgr, ROI_MONEY_GOLD_ICON_720,
                                              orange),
            'title': self._shop_hsv_count(frame_bgr, ROI_SHOP_TITLE_720,
                                          SHOP_TITLE_HSV_BROWN),
        }
        st['shop_open'] = st['title'] >= SHOP_TITLE_MIN_PX
        st['ban_tab'] = (st['ban'] >= SHOP_TAB_BAN_MIN_PX
                         and st['ban'] > SHOP_TAB_BAN_RATIO * st['mua'])
        st['equip_filter'] = (st['equip'] >= SHOP_FILTER_EQUIP_MIN_PX
                              and st['equip'] > SHOP_FILTER_EQUIP_RATIO * st['all'])
        st['quick_on'] = st['quick'] >= SHOP_QUICK_SELL_MIN_PX
        return st

    def _ensure_shop_ban_view(self, client_mode, emu_id, event_pump=None,
                              clicks=None, label='[P4]',
                              allow_open_retry=True):
        """Đưa bảng Bỏ Lương về view Bán: tab Bán + bán nhanh + lọc Trang bị.

        Thứ tự cứu hộ (sai thì mới đi bước sau — bấm X khi đang ở view Mua
        mà không có popup sẽ MỞ popup mua):
          1-2. bấm lại tab "Bán vật phẩm"
          3.   bấm X popup mua → bấm tab "Bán vật phẩm"
          4.   bấm lại "Người muốn mua gì nào?" (shop chưa mở) → tab Bán
        Trả state dict khi đạt, None khi hết cách.
        """
        def tap(cx, cy):
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            if clicks is not None:
                clicks.append((cx, cy))

        def wait(sec):
            self._sleep_with_event_pump(sec, event_pump)

        def complete_view(st):
            if not st['quick_on']:
                tap(*COORD_SHOP_QUICK_SELL_720)
                wait(SHOP_VERIFY_POLL)
                st = self._read_shop_view(emu_id=emu_id) or st
                if not st['quick_on']:
                    logging.warning(
                        f"{label} ⚠️ 'Bán vật phẩm nhanh' chưa bật "
                        f"(xanh={st['quick']})")
                    return None
            if not st['equip_filter']:
                tap(*COORD_SHOP_FILTER_EQUIP_720)
                wait(SHOP_VERIFY_POLL)
                st = self._read_shop_view(emu_id=emu_id) or st
                if not st['equip_filter']:
                    logging.warning(
                        f"{label} ⚠️ Lọc 'Trang bị' chưa chọn "
                        f"(cam={st['equip']} vs Toàn bộ={st['all']})")
                    return None
            return st

        st0 = self._read_shop_view(emu_id=emu_id)
        shop_open = bool(st0 and st0['shop_open'])
        if shop_open:
            strategies = ['ban', 'ban', 'x_ban']
            if allow_open_retry:
                strategies.append('npc_ban')
        else:
            # Bảng chưa mở: bấm tab là click vào đất (acc chạy lung tung) và
            # làm lệch luôn cú click NPC phía sau → mở lại thẳng từ NPC.
            # Thử 2 lần (chốt 26/11): lần 2 đóng túi đồ nếu đang che NPC.
            strategies = (['npc_ban', 'npc_ban']
                          if allow_open_retry else [])
        ever_ban = False
        npc_open_tried = False
        for strategy in strategies:
            if is_global_stop():
                return None
            st = self._read_shop_view(emu_id=emu_id)
            if st is not None and st['ban_tab']:
                ever_ban = True
            else:
                if strategy == 'ban':
                    tap(*COORD_SHOP_TAB_BAN_720)
                elif strategy == 'x_ban':
                    if not ever_ban:
                        tap(*COORD_SHOP_MODAL_CLOSE_720)
                        wait(SHOP_VERIFY_POLL)
                    tap(*COORD_SHOP_TAB_BAN_720)
                else:
                    # Shop chưa mở: mở lại từ NPC rồi mới chọn tab.
                    if npc_open_tried:
                        self._p4_close_ui_over_npc(client_mode, emu_id,
                                                   event_pump, label)
                    npc_open_tried = True
                    tap(*COORD_SHOP_NPC_720)
                    wait(2.0)
                    tap(*COORD_SHOP_NPC_OPTION_720)
                    wait(PHASE_4_OPEN_SELL_DELAY)
                    tap(*COORD_SHOP_TAB_BAN_720)
                wait(SHOP_VERIFY_POLL)
                st = self._read_shop_view(emu_id=emu_id)
                if st is None:
                    logging.warning(f"{label} ⚠️ Không chụp được frame")
                    continue
                logging.info(
                    f"{label} 🔎 tab Bán? {st['ban_tab']} "
                    f"(cam Bán={st['ban']}, Mua={st['mua']})")
                if st['ban_tab']:
                    ever_ban = True
            if st is not None and st['ban_tab']:
                done = complete_view(st)
                if done is not None:
                    logging.info(
                        f"{label} ✅ View Bán sẵn sàng (cam Bán={done['ban']} "
                        f"vs Mua={done['mua']}, Trang bị={done['equip']} "
                        f"vs Toàn bộ={done['all']}, quick={done['quick']})")
                    return done
        logging.warning(f"{label} ❌ Không đưa được shop về view Bán "
                        f"(shop_open={st['shop_open'] if st else None})")
        return None

    # ── PC: cứu hộ bán đồ (chốt 26/11) ────────────────────────────────
    def _p4_close_ui_over_npc(self, client_mode, emu_id, event_pump,
                              label='[P4]'):
        """Túi đồ đang mở có thể che NPC → bấm ô HUD (1240,352) tối đa 2 lần."""
        for _ in range(2):
            frame = None
            if self.adb_ctrl and emu_id:
                try:
                    frame = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    frame = None
            ui = self.detect_ui_state_details(frame)
            if ui.get('state') != 'IN_INVENTORY':
                return True
            logging.warning(f"{label} 🎒 Túi đồ đang mở — đóng trước khi "
                            "bấm lại NPC")
            self._tap_at_720p(*COORD_INVENTORY_ACTION_720,
                              client_mode, emu_id)
            self._sleep_with_event_pump(1.0, event_pump)
        return False

    def _p4_send_chat_cmd(self, text, client_mode, emu_id, event_pump,
                          clicks=None):
        """Mở chat Quân Đoàn → gõ lệnh → Gửi → đóng popup (flow đã chạy live)."""
        for coord, wait in ((P4_CHAT_OPEN_720, 2.0),
                            (P4_CHAT_INPUT_720, 2.0)):
            self._tap_at_720p(*coord, client_mode, emu_id)
            self._sleep_with_event_pump(wait, event_pump)
        self._type_text(text, client_mode, emu_id)
        self._sleep_with_event_pump(2.0, event_pump)
        for coord, wait in ((P4_CHAT_SEND_720, 2.0),
                            (P4_CHAT_CLOSE_720, 2.0)):
            self._tap_at_720p(*coord, client_mode, emu_id)
            self._sleep_with_event_pump(wait, event_pump)
        if clicks is not None:
            clicks.extend([P4_CHAT_OPEN_720, P4_CHAT_INPUT_720,
                           P4_CHAT_SEND_720, P4_CHAT_CLOSE_720])

    def _p4_confirm_sell_npc(self, client_mode, emu_id, event_pump, clicks):
        """Xác nhận ĐÃ SÁT NPC bán; chưa tới → gửi lại @GOTO Đại Lý.

        Chốt khi icon "..." hiện + đứng yên 2 vòng. Tối đa
        `P4_NPC_CONFIRM_RESEND` lần gửi lại, mỗi lần poll
        `P4_NPC_CONFIRM_MAX_WAIT` giây. Trả 'ARRIVED' | 'TIMEOUT' |
        'STOPPED' | 'HIJACKED'.
        """
        for attempt in range(P4_NPC_CONFIRM_RESEND + 1):
            if attempt:
                logging.warning(
                    f"[P4] 🔁 Chưa sát NPC bán — gửi lại @GOTO Đại Lý "
                    f"(lần {attempt}/{P4_NPC_CONFIRM_RESEND})")
                self._p4_send_chat_cmd(P4_SELL_GOTO_CMD, client_mode,
                                       emu_id, event_pump, clicks)
                self._tap_at_720p(*P4_CHAT_LINK_NEWEST_720,
                                  client_mode, emu_id)
                clicks.append(P4_CHAT_LINK_NEWEST_720)
            res = self.wait_for_npc_button(
                client_mode=client_mode, emu_id=emu_id,
                click_coord=P4_CHAT_LINK_NEWEST_720,
                max_wait=P4_NPC_CONFIRM_MAX_WAIT,
                min_dots=NPC_ACTION_DOT_MIN_COUNT,
                event_pump=event_pump, label='P4 NPC bán')
            status = res.get('status', 'TIMEOUT')
            if status in ('STOPPED', 'HIJACKED'):
                return status
            if status == 'ARRIVED':
                logging.warning(
                    "[P4] ✅ Đã sát NPC bán (icon '...' + đứng yên 2 vòng)")
                return 'ARRIVED'
        return 'TIMEOUT'

    def _p4_fail_sell_recover(self, client_mode, emu_id, event_pump, clicks,
                              auto_healing, sell_only, reason,
                              arrival_poll_interval=2.0, sell_attempts=0,
                              gold_before=0, gold_before_reliable=False,
                              gold_after=None, on_chat_target_found=None,
                              on_arrival_done=None):
        """Bán thất bại → (trị liệu) → về bãi NGAY (chốt 26/11).

        - sell_only (trưởng Dồn vàng): trả SELL_OPEN_FAIL, wrapper để
          trưởng tại Đại Lý chờ phụ.
        - Acc thường: đóng bảng nếu còn mở → gửi lệnh trị liệu qua chat →
          (nếu bật Trị liệu) chờ NPC trị liệu + bấm 3 lần → đọc toạ độ bãi
          từ chat → bấm link giữa → chờ tới bãi → bật auto.
        """
        base = {'phase': 'PHASE_4', 'clicks': clicks,
                'clicked_coord': clicks[-1] if clicks else None,
                'sell_attempts': sell_attempts, 'sell_success': False,
                'extended_count': 0, 'post_arrival': None,
                'gold_before': gold_before,
                'gold_before_reliable': gold_before_reliable,
                'gold_after': gold_after, 'stop_reason': reason}
        if sell_only:
            logging.error(f"[P4] ❌ Bỏ lượt bán ({reason}) — trưởng ở "
                          "Đại Lý chờ phụ, không trị liệu")
            return {'status': 'SELL_OPEN_FAIL', **base}
        if is_global_stop():
            return {'status': 'STOPPED', **base}

        # 1) Bảng Bỏ Lương còn mở thì đóng trước (click chat trên shop sẽ
        #    mở popup mua và acc đứng im).
        for _ in range(3):
            st = self._read_shop_view(emu_id=emu_id)
            if st is not None and not st['shop_open']:
                break
            self._tap_at_720p(*COORD_SHOP_CLOSE_720, client_mode, emu_id)
            clicks.append(COORD_SHOP_CLOSE_720)
            self._sleep_with_event_pump(1.0, event_pump)
        else:
            logging.error("[P4] ❌ Không đóng được bảng Bỏ Lương — bỏ "
                          "trị liệu, không bấm link mù")
            return {'status': 'SELL_FAILED' if reason != 'SHOP_VIEW'
                    else 'SELL_OPEN_FAIL', **base}

        # 2) Gửi lệnh trị liệu (luôn gửi — giống flow chuẩn — để dòng @GOTO
        #    bãi tụt xuống dòng giữa cho bước 4).
        self._p4_send_chat_cmd(P4_HEAL_CMD, client_mode, emu_id,
                               event_pump, clicks)
        if is_global_stop():
            return {'status': 'STOPPED', **base}

        # 3) Trị liệu (nếu bật): chờ icon '...' + đứng yên 2 vòng rồi bấm
        #    NPC 1 + 3 lần.
        if auto_healing:
            self._tap_at_720p(*P4_CHAT_LINK_NEWEST_720,
                              client_mode, emu_id)
            clicks.append(P4_CHAT_LINK_NEWEST_720)
            heal = self.wait_for_npc_button(
                client_mode=client_mode, emu_id=emu_id,
                click_coord=P4_CHAT_LINK_NEWEST_720,
                event_pump=event_pump,
                min_dots=NPC_ACTION_DOT_MIN_COUNT,
                label='P4 Trị liệu (bán lỗi)')
            heal_status = heal.get('status', 'TIMEOUT')
            if heal_status in ('STOPPED', 'HIJACKED'):
                return {'status': heal_status, **base}
            if heal_status == 'ARRIVED':
                self._tap_at_720p(*COORD_SHOP_NPC_720,
                                  client_mode, emu_id)
                self._sleep_with_event_pump(2.0, event_pump)
                for _ in range(3):
                    self._tap_at_720p(*COORD_SHOP_NPC_OPTION_720,
                                      client_mode, emu_id)
                    self._sleep_with_event_pump(2.0, event_pump)
                clicks.extend([COORD_SHOP_NPC_720]
                              + [COORD_SHOP_NPC_OPTION_720] * 3)
                logging.warning("[P4 Trị liệu] ✅ Đã trị liệu xong sau "
                                "lượt bán lỗi")
            else:
                logging.warning(
                    "[P4 Trị liệu] ⚠️ Chưa tới NPC trị liệu "
                    f"({heal.get('polls', 0)} lần poll, {heal_status}) — "
                    "bỏ trị liệu, về bãi")
            if is_global_stop():
                return {'status': 'STOPPED', **base}

        # 4) Đọc toạ độ bãi từ dòng chat; chỉ bấm link khi hợp lệ + không
        #    phải map thành (bấm nhầm = cày trong thành).
        chat_info = self.read_chat_target_location(emulator_id=emu_id)
        target = None
        if chat_info and chat_info.get('x', -1) != -1:
            mid = resolve_map_id(chat_info.get('map_name')
                                 or chat_info.get('map_norm') or '')
            if is_city_map_id(mid):
                logging.warning(
                    f"[P4] ⚠️ Dòng chat trỏ về THÀNH "
                    f"'{chat_info.get('map_name')}' — không bấm link")
            else:
                target = {'x': int(chat_info['x']),
                          'y': int(chat_info['y']),
                          'map_norm': chat_info.get('map_norm', ''),
                          'map_name': chat_info.get('map_name', '')}
        if target is None:
            logging.warning(
                "[P4] ⚠️ Không xác định được bãi từ chat — đứng tại "
                "Đại Lý, chu kì sau bán lại")
            return {'status': 'SELL_FAILED' if reason != 'SHOP_VIEW'
                    else 'SELL_OPEN_FAIL', **base}

        self._current_train_target = target
        logging.warning(
            f"[P4] 🏃 Về bãi '{target.get('map_name')}' "
            f"({target['x']},{target['y']}) — chờ tới nơi...")
        self._tap_at_720p(*COORD_PHASE_4_CLICK_CHAT_LINE_720,
                          client_mode, emu_id)
        clicks.append(COORD_PHASE_4_CLICK_CHAT_LINE_720)
        # Bấm link xong mới hẹn bật P5 sau 10 s khởi động (P6 chạy ngay).
        if on_chat_target_found is not None:
            on_chat_target_found()
        arrival = self.wait_for_arrival_stuck_only(
            emulator_id=emu_id, poll_interval=arrival_poll_interval,
            event_pump=event_pump, target_location=target,
            click_rescue_coord=(642, 696), client_mode=client_mode,
            require_startup_move=True)
        if arrival.get('status') == 'STOPPED':
            return {'status': 'STOPPED', **base}
        if arrival.get('status') == 'HIJACKED':
            # P6 quét trong lúc chạy link → chết giữa đường phải để
            # _run_phase_4 xử lý hồi sinh, không rơi xuống báo SUCCESS.
            return {'status': 'HIJACKED', **base}
        if on_arrival_done is not None:
            on_arrival_done()
        status = 'SELL_FAILED' if reason != 'SHOP_VIEW' else 'SELL_OPEN_FAIL'
        if arrival.get('status') == 'ARRIVED':
            logging.warning("[P4] ✅ Đã về bãi sau lượt bán lỗi — bật auto")
            base['post_arrival'] = self.execute_post_arrival_steps(
                client_mode=client_mode, emu_id=emu_id,
                event_pump=event_pump)
            base['arrival_result'] = arrival
            base['extended_count'] = 1
        else:
            logging.warning(
                f"[P4] ⚠️ Chưa tới bãi sau lượt bán lỗi "
                f"({arrival.get('status')}) — chu kì sau sẽ thử lại")
            base['arrival_result'] = arrival
        return {'status': status, **base}

    def wait_and_click_phase_4(self, client_mode='LDPLAYER', emu_id=None,
                                event_pump=None,
                                on_chat_target_found=None,
                                on_arrival_done=None,     # ⭐ v24.2
                                on_map_changed=None,
                                on_money_read=None,
                                arrival_poll_interval=2.0,   # ⭐ v24.5
                                on_p4_release=None,       # ⭐ v27.x: release P4 lock sớm sau B10
                                auto_healing=False,       # ⭐ MỚI: Cờ Trị liệu
                                sell_only=False,          # ⭐ Dồn vàng: trưởng chỉ bán
                                confirm_npc=False,        # ⭐ PC: chưa chắc đã sát NPC
                                    **_ignored):
        # ⭐ PC: nhân vật vừa hồi sinh ở Địa Phủ, chỉ tự chạy về Đại Lý sau khi
        # P6 lên ngựa + bấm link chat. Phải đợi HUD hiện Đại Lý rồi mới bấm
        # toạ độ bán đồ, nếu không sẽ click vào khoảng không ở Địa Phủ.
        if client_mode == 'PC_OFFICIAL':
            logging.warning("[P4] 🧭 Chờ nhân vật về Đại Lý trước khi bán...")
            gate = self.wait_for_arrival_at_dai_ly(
                client_mode=client_mode, emu_id=emu_id,
                poll_interval=3.0, max_wait=120.0,
                use_ocr=True, event_pump=event_pump)
            gstat = gate.get('status')
            if gstat in ('STOPPED', 'HIJACKED'):
                return {'status': gstat, 'phase': 'PHASE_4', 'clicks': []}
            if gstat == 'ARRIVED':
                logging.warning(
                    f"[P4] ✅ Đã về Đại Lý sau {gate.get('elapsed', 0):.0f}s")
            else:
                logging.warning(
                    f"[P4] ⚠️ Chờ Đại Lý quá {gate.get('elapsed', 0):.0f}s "
                    "— vẫn thử bán (có thể OCR trượt)")

        clicks = []
        # ⭐ PC + confirm_npc (P6 hồi sinh / bán ép / bán tay): HUD chỉ chứng
        # minh đang ở map Đại Lý, chưa chứng minh đã SÁT NPC bán. Chưa sát mà
        # bấm (843,478) là click vào khoảng không → bảng không mở.
        if client_mode == 'PC_OFFICIAL' and confirm_npc:
            npc_status = self._p4_confirm_sell_npc(
                client_mode, emu_id, event_pump, clicks)
            if npc_status in ('STOPPED', 'HIJACKED'):
                return {'status': npc_status, 'phase': 'PHASE_4',
                        'clicks': clicks}
            if npc_status != 'ARRIVED':
                logging.error(
                    "[P4] ❌ Chưa sát NPC bán sau 60s × 2 lần gửi lại "
                    "@GOTO — bỏ lượt bán, trị liệu + về bãi")
                if on_map_changed is not None:
                    try:
                        on_map_changed("Đại Lý")
                    except Exception:
                        pass
                return self._p4_fail_sell_recover(
                    client_mode, emu_id, event_pump, clicks,
                    auto_healing=auto_healing, sell_only=sell_only,
                    reason='NOT_AT_NPC',
                    arrival_poll_interval=arrival_poll_interval,
                    on_chat_target_found=on_chat_target_found,
                    on_arrival_done=on_arrival_done)

        # ⭐ Báo map bắt đầu Phase 4 = Đại Lý
        if on_map_changed is not None:
            try:
                on_map_changed("Đại Lý")
            except Exception:
                pass

        # ── B1/B2: NPC Bỏ Lương → "Người muốn mua gì nào?" ──
        self._tap_at_720p(*COORD_SHOP_NPC_720, client_mode, emu_id)
        clicks.append(COORD_SHOP_NPC_720)
        self._sleep_with_event_pump(2.0, event_pump)
        self._tap_at_720p(*COORD_SHOP_NPC_OPTION_720, client_mode, emu_id)
        clicks.append(COORD_SHOP_NPC_OPTION_720)
        # ⭐ v24.28: jitter_mode='upper' → 4.0s → 4.0–5.4s (không xuống <4.0s)
        self._sleep_with_event_pump(PHASE_4_OPEN_SELL_DELAY, event_pump,
                                     jitter_mode='upper')

        # ── B3–B5: tab Bán + bán nhanh + lọc Trang bị (có kiểm chứng) ──
        shop_state = self._ensure_shop_ban_view(
            client_mode, emu_id, event_pump=event_pump, clicks=clicks)
        if shop_state is None:
            self._cleanup_debug_screenshots()
            logging.error(
                "[P4] ❌ Không mở được bảng Bỏ Lương về view Bán "
                "(bán nhanh + Trang bị) — bỏ lượt bán, trị liệu + về bãi")
            return self._p4_fail_sell_recover(
                client_mode, emu_id, event_pump, clicks,
                auto_healing=auto_healing, sell_only=sell_only,
                reason='SHOP_VIEW',
                arrival_poll_interval=arrival_poll_interval,
                on_chat_target_found=on_chat_target_found,
                on_arrival_done=on_arrival_done)

        # Mốc "before" phải đọc NGAY LÚC NÀY: ví trong panel bán chỉ hiện
        # khi panel đang mở, nên phải mở xong rồi mới đọc.
        logging.info("[Money] 🔍 Đọc ví ngay trước khi bán (3×1.5s)...")
        gold_read = self.read_gold_with_retry(emu_id, tries=3, interval=1.5)
        if gold_read is None:
            money_before_gold = 0
            money_before_reliable = False
            logging.warning(
                "[Money] ⚠️ Không đọc được ví trước khi bán — "
                "sẽ KHÔNG emit callback sau khi bán (tránh ghi sai UI)")
        else:
            money_before_gold = gold_read
            money_before_reliable = True

        # === Loop bán — dừng khi lưới rỗng 2 lần liên tiếp hoặc user Stop ===
        sx, sy = COORD_PHASE_4_SELL_LOOP_CLICK_720
        sell_attempts = 0
        sell_success = False
        stop_reason = None
        gold_after = None   # ⭐ v24.27
        # ⭐ Đọc ví trong lúc bán: panel "Bỏ Lương" chắc chắn đang mở nên
        # luôn đọc được; giữ mốc mới nhất phòng khi game đóng panel lúc
        # grid rỗng (đọc "sau bán" sẽ không thấy footer ví nữa).
        wallet_last_ok = None
        last_wallet_poll = 0.0
        WALLET_POLL_INTERVAL = 1.0

        # ⭐ v27.x: Tối ưu CPU - Chỉ Poll check túi đồ 3s/lần
        last_check_time = time.time()
        CHECK_INTERVAL = 3.0
        sell_started_at = time.time()
        # Chẩn đoán: khi panel "Bỏ Lương" không mở, vòng bán trước đây im
        # lặng hoàn toàn suốt 300s → nhìn như tool treo (acc NhânVật132
        # 20:12–20:17). Log tiến trình mỗi 10s để thấy nó còn sống và biết
        # panel có mở hay không.
        last_progress_log = sell_started_at
        frame_miss = 0
        wallet_miss_streak = 0
        PROGRESS_LOG_INTERVAL = 10.0
        # Tiến triển = vàng tăng. Không tăng 30s → bấm X popup mua phòng
        # popup phủ shop; 90s → dừng hẳn (không bấm mù 300s).
        empty_streak = 0
        progress_at = sell_started_at
        progress_wallet = None
        last_popup_kick = 0.0

        while not is_global_stop():
            # ⭐ P6 (Trọng Thương) giữa lúc bán: mọi tap bị chặn ngầm khi
            # hijack → vòng lặp quay vô hạn mà không bán được gì (triệu
            # chứng "bán đồ bị dừng"). Thoát ngay để tầng trên hồi sinh.
            if is_hijacked(emu_id):
                logging.warning(
                    "[Phase 4 - Sell] ⚡ Bị hijack (P6 Trọng Thương) giữa "
                    "lúc bán — thoát vòng bán để xử lý hồi sinh")
                return {'status': 'HIJACKED', 'phase': 'PHASE_4',
                        'clicks': clicks,
                        'clicked_coord': clicks[-1] if clicks else None,
                        'sell_attempts': sell_attempts}
            if time.time() - sell_started_at > PHASE_4_SELL_LOOP_MAX_WAIT:
                logging.warning(
                    f"[Phase 4 - Sell] ⏰ Quá {PHASE_4_SELL_LOOP_MAX_WAIT:.0f}s "
                    f"chưa bán xong ({sell_attempts} lần click) — dừng vòng bán")
                stop_reason = 'TIMEOUT'
                break
            if (wallet_last_ok is not None
                    and time.time() - progress_at > SHOP_SELL_STALL_TIMEOUT):
                logging.warning(
                    f"[Phase 4 - Sell] ⏰ {SHOP_SELL_STALL_TIMEOUT:.0f}s "
                    "vàng không tăng — dừng để tránh bấm mù")
                stop_reason = 'STALL'
                break

            sell_attempts += 1

            # 1. Click bán ngay lập tức
            self._tap_at_720p(sx, sy, client_mode, emu_id)
            clicks.append((sx, sy))

            # 2. Fix cứng 1s sau khi click bán
            self._sleep_with_event_pump(PHASE_4_SELL_LOOP_INTERVAL, event_pump,
                                         jitter_mode='none')

            # 3. Chụp ảnh: đọc ví MỖI ~1s (panel còn mở) + check túi đồ 3s/lần
            now = time.time()
            do_check = (now - last_check_time >= CHECK_INTERVAL)
            do_wallet = (now - last_wallet_poll >= WALLET_POLL_INTERVAL)
            frame_bgr = None
            if (do_check or do_wallet) and self.adb_ctrl and emu_id:
                try:
                    frame_bgr = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass

            if frame_bgr is None:
                frame_miss += 1

            if frame_bgr is not None and do_wallet:
                last_wallet_poll = now
                v = self.read_money(frame_bgr=frame_bgr, quiet=True)
                if v is not None:
                    wallet_last_ok = v
                    wallet_miss_streak = 0
                else:
                    wallet_miss_streak += 1
                if wallet_last_ok is not None and (
                        progress_wallet is None
                        or wallet_last_ok != progress_wallet):
                    progress_wallet = wallet_last_ok
                    progress_at = now

            if do_check and frame_bgr is not None:
                last_check_time = now
                st = self._read_shop_view(frame_bgr=frame_bgr)

                if st is not None and not st['shop_open']:
                    # Bảng đóng giữa chừng: chỉ nhận "bán xong" khi có
                    # bằng chứng vàng tăng, còn lại dừng (không bấm mù).
                    if wallet_last_ok is not None and (
                            (money_before_reliable
                             and wallet_last_ok > money_before_gold)
                            or (not money_before_reliable
                                and empty_streak > 0)):
                        gold_after = wallet_last_ok
                        logging.info(
                            "[Phase 4 - Sell] ✅ Bảng đã đóng sau khi bán — "
                            f"ví {format_money(wallet_last_ok)}")
                        if (money_before_reliable and on_money_read is not None
                                and wallet_last_ok > money_before_gold):
                            money_delta = wallet_last_ok - money_before_gold
                            logging.info(
                                f"[Money] 💰 Delta: "
                                f"{format_money(money_before_gold)} → "
                                f"{format_money(gold_after)} = "
                                f"+{format_money(money_delta)}")
                            try:
                                on_money_read(money_delta)
                            except Exception as e:
                                logging.warning(
                                    f"[Money] on_money_read callback lỗi: {e}")
                        sell_success = True
                        break
                    logging.warning(
                        "[Phase 4 - Sell] ⚠️ Bảng Bỏ Lương đã đóng khi chưa "
                        "xác nhận bán xong — dừng vòng bán")
                    stop_reason = 'SHOP_CLOSED'
                    break

                if st is not None and not (st['ban_tab'] and st['equip_filter']
                                           and st['quick_on']):
                    logging.warning(
                        "[Phase 4 - Sell] ⚠️ Shop lệch view Bán "
                        f"(tab={st['ban_tab']}, "
                        f"Trang bị={st['equip_filter']}, "
                        f"quick={st['quick_on']}) — đóng popup + chọn lại")
                    repaired = self._ensure_shop_ban_view(
                        client_mode, emu_id, event_pump=event_pump,
                        clicks=clicks, label='[Phase 4 - Sell]',
                        allow_open_retry=False)
                    empty_streak = 0
                    if repaired is None:
                        stop_reason = 'SHOP_VIEW'
                        break
                elif self._is_equipment_grid_empty(frame_bgr):
                    empty_streak += 1
                    logging.info(
                        f"[Phase 4 - Sell] … lưới rỗng {empty_streak}/"
                        f"{SHOP_EMPTY_CONFIRM_POLLS} sau {sell_attempts} lần click")
                    if empty_streak >= SHOP_EMPTY_CONFIRM_POLLS:
                        sell_success = True
                        logging.info(
                            f"[Phase 4 - Sell] ✅ Grid rỗng xác nhận sau "
                            f"{sell_attempts} lần click (Poll {CHECK_INTERVAL}s)")

                        # Dự phòng: đọc ví ngay trên frame lúc grid rỗng, phòng khi
                        # game đóng panel trước lần chụp kế tiếp.
                        wallet_at_empty = self.read_money(frame_bgr=frame_bgr)

                        # ⭐ v24.27: Đọc ví SAU BÁN — 3×1.5s
                        logging.info("[Money] 🔍 Đọc ví sau khi bán (3×1.5s)...")
                        gold_after = self.read_gold_with_retry(
                            emu_id, tries=3, interval=1.5)
                        if gold_after is None and wallet_at_empty is not None:
                            logging.info(
                                "[Money] ♻️ Dùng lại ví đọc trên frame grid rỗng")
                            gold_after = wallet_at_empty
                        if gold_after is None and wallet_last_ok is not None:
                            logging.info(
                                "[Money] ♻️ Panel đã đóng — dùng ví đọc trong "
                                f"lúc bán ({format_money(wallet_last_ok)})")
                            gold_after = wallet_last_ok
                        # Vàng chỉ tăng trong lúc bán → lấy mốc cao nhất đã đọc
                        # được (tránh đọc hụt do frame trễ).
                        if (gold_after is not None and wallet_last_ok is not None
                                and wallet_last_ok > gold_after):
                            gold_after = wallet_last_ok

                        if gold_after is None:
                            logging.warning(
                                "[Money] ⚠️ Không đọc được ví sau bán — "
                                "bỏ qua cycle này (không emit)")
                        elif not money_before_reliable:
                            logging.warning(
                                "[Money] ⚠️ money_before không tin cậy → "
                                "không emit callback (UI giữ nguyên)")
                        else:
                            money_delta = gold_after - money_before_gold
                            if money_delta < 0:
                                logging.warning(
                                    f"[Money] ⚠️ Delta âm ({money_delta:+d} vàng) — "
                                    f"bán đồ phải TĂNG vàng → bỏ qua (không emit)")
                            else:
                                logging.info(
                                    f"[Money] 💰 Delta: {format_money(money_before_gold)}"
                                    f" → {format_money(gold_after)}"
                                    f" = +{format_money(money_delta)}")
                                if on_money_read is not None:
                                    try:
                                        on_money_read(money_delta)
                                    except Exception as e:
                                        logging.warning(
                                            f"[Money] on_money_read callback lỗi: {e}")
                        break # Thoát vòng lặp vì đã bán xong
                else:
                    empty_streak = 0

            # Ví đứng yên 30s: có thể popup mua đang phủ shop → bấm X
            # (khi đang ở view Bán, click này chỉ chạm ô lưới, vô hại).
            if (wallet_last_ok is not None
                    and now - progress_at > SHOP_SELL_PROGRESS_TIMEOUT
                    and now - last_popup_kick > SHOP_SELL_PROGRESS_TIMEOUT):
                last_popup_kick = now
                logging.warning(
                    f"[Phase 4 - Sell] ⚠️ {SHOP_SELL_PROGRESS_TIMEOUT:.0f}s "
                    "vàng không tăng — bấm X popup mua phòng popup phủ shop")
                self._tap_at_720p(*COORD_SHOP_MODAL_CLOSE_720,
                                  client_mode, emu_id)
                clicks.append(COORD_SHOP_MODAL_CLOSE_720)

            if now - last_progress_log >= PROGRESS_LOG_INTERVAL:
                last_progress_log = now
                if wallet_miss_streak > 0:
                    panel_state = 'CHƯA mở'
                elif wallet_last_ok is not None:
                    panel_state = 'đang mở'
                else:
                    panel_state = 'chưa rõ'
                logging.info(
                    f"[Phase 4 - Sell] … {sell_attempts} lần click | "
                    f"panel {panel_state} | "
                    f"ví {format_money(wallet_last_ok) if wallet_last_ok is not None else '—'} | "
                    f"chụp lỗi {frame_miss}/{sell_attempts} | "
                    f"{now - sell_started_at:.0f}s")

        # Nếu user bấm Stop giữa loop → trả về STOPPED
        if is_global_stop() and not sell_success:
            return {'status': 'STOPPED', 'phase': 'PHASE_4',
                    'clicks': clicks,
                    'clicked_coord': clicks[-1] if clicks else None,
                    'sell_attempts': sell_attempts}

        if not sell_success:
            logging.warning(
                f"[Phase 4 - Sell] ❌ Chưa xác nhận bán xong "
                f"(lý do: {stop_reason or 'UNKNOWN'}) — trị liệu + về bãi")
            self._cleanup_debug_screenshots()
            return self._p4_fail_sell_recover(
                client_mode, emu_id, event_pump, clicks,
                auto_healing=auto_healing, sell_only=sell_only,
                reason=stop_reason or 'SELL_STALL',
                arrival_poll_interval=arrival_poll_interval,
                sell_attempts=sell_attempts,
                gold_before=money_before_gold,
                gold_before_reliable=money_before_reliable,
                on_chat_target_found=on_chat_target_found,
                on_arrival_done=on_arrival_done)

        # ⭐ Không có train_spot (vd. P2 không copy được clipboard đúng lúc
        # nhân vật chết) nhưng máy bay đã bấm Gửi → lệnh @GOTO vị trí cũ đã
        # nằm trong kênh Quân Đoàn. Vẫn chạy tiếp bằng link chat ở bước 10;
        # chỉ dừng khi dòng chat trỏ về THÀNH (chặn cày trong thành).
        no_spot = not get_train_spot(emu_id)
        if no_spot:
            logging.warning(
                "[Phase 4] ⚠️ Chưa lưu train_spot — dùng link @GOTO trong "
                "kênh Quân Đoàn để chạy về bãi")
        self._current_train_target = None

        # ── B8: đóng bảng Bỏ Lương có kiểm chứng ───────────────────────
        # Bắt buộc: bước trị liệu bấm (450,417) — nếu shop còn mở ở view
        # Mua thì click đó mở popup mua hàng và acc đứng im (lỗi 10:27).
        shop_closed = False
        for _ in range(3):
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4', 'clicks': clicks}
            st = self._read_shop_view(emu_id=emu_id)
            if st is not None and not st['shop_open']:
                shop_closed = True
                break
            self._tap_at_720p(*COORD_SHOP_CLOSE_720, client_mode, emu_id)
            clicks.append(COORD_SHOP_CLOSE_720)
            self._sleep_with_event_pump(1.0, event_pump)
        if not shop_closed:
            logging.error(
                "[P4] ❌ Không đóng được bảng Bỏ Lương — dừng, không bấm "
                "trị liệu khi shop còn mở")
            self._cleanup_debug_screenshots()
            return {'status': 'PARTIAL', 'phase': 'PHASE_4',
                    'clicks': clicks,
                    'clicked_coord': clicks[-1] if clicks else None,
                    'sell_attempts': sell_attempts, 'sell_success': True,
                    'extended_count': 0, 'post_arrival': None,
                    'gold_before': money_before_gold,
                    'gold_before_reliable': money_before_reliable,
                    'gold_after': gold_after,
                    'stop_reason': 'SHOP_CLOSE'}
        logging.info("[P4] ✅ Đã đóng bảng Bỏ Lương (đã kiểm chứng)")

        if sell_only:
            # Dồn vàng khoá: trưởng chỉ bán lượt vừa nhận rồi đứng tại
            # Đại Lý (không trị liệu, không chạy về bãi train).
            logging.info("[P4] ✅ Bán xong (sell_only) — trả về ngay")
            return {'status': 'SOLD', 'phase': 'PHASE_4', 'clicks': clicks,
                    'clicked_coord': clicks[-1] if clicks else None,
                    'sell_attempts': sell_attempts, 'sell_success': True,
                    'extended_count': 0, 'post_arrival': None,
                    'gold_before': money_before_gold,
                    'gold_before_reliable': money_before_reliable,
                    'gold_after': gold_after}

        # === Extended steps ===
        ext_count = 0
        chat_target = None
        arrival = None
        post_arrival = None
        is_teleported = False   # ⭐ Cờ đánh dấu đã Teleport thành công

        for step_index, (action, cx, cy, delay, text) in enumerate(
                PHASE_4_EXTENDED_STEPS, start=1):
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4', 'clicks': clicks}

            is_chat = (cx, cy) == COORD_PHASE_4_CLICK_CHAT_LINE_720

            # Không có train_spot đã lưu → đường về bãi phụ thuộc hoàn toàn
            # vào dòng chat. Bước 9 đã đọc map/toạ độ của dòng đó; nếu là
            # THÀNH thì không bấm (bấm = chạy về cày trong thành).
            if is_chat and no_spot:
                tgt = self._current_train_target or {}
                tgt_mid = resolve_map_id(
                    tgt.get('map_name') or tgt.get('map_norm') or '')
                if is_city_map_id(tgt_mid):
                    logging.error(
                        "[Phase 4] ⛔ Dòng chat trỏ về THÀNH "
                        f"'{tgt.get('map_name')}' "
                        f"({tgt.get('x')},{tgt.get('y')}) — không chạy về, "
                        "dừng để tránh cày trong thành")
                    self._cleanup_debug_screenshots()
                    return {'status': 'NO_TRAIN_SPOT', 'phase': 'PHASE_4',
                            'clicks': clicks,
                            'clicked_coord': clicks[-1] if clicks else None,
                            'sell_attempts': sell_attempts, 'sell_success': True,
                            'extended_count': ext_count, 'post_arrival': None,
                            'gold_before': money_before_gold,
                            'gold_before_reliable': money_before_reliable,
                            'gold_after': gold_after}

            if action == "click":
                # ⭐ 1. Nếu KHÔNG TÍCH TRỊ LIỆU: Bỏ qua hoàn toàn Bước 5, 6, 7, 8, 9
                if not auto_healing and (5 <= step_index <= 9):
                    pass 
                
                # ⭐ 2. Nếu CÓ TÍCH TRỊ LIỆU: Chạy toàn bộ logic Trị liệu tại Bước 5
                elif step_index == 5 and auto_healing:
                    logging.info("[P4 Trị Liệu] Có cờ Trị liệu -> Đi đường vòng qua NPC Trị Liệu...")
                    # 1. Click Link xanh 1 (Chạy tới NPC)
                    self._tap_at_720p(632, 700, client_mode, emu_id)
                    clicks.append((632, 700))
                    # Vừa bấm link → hẹn bật P5 sau 10 s khởi động (P6 chạy
                    # ngay) — phủ cả đoạn chạy tới NPC Trị liệu.
                    if on_chat_target_found is not None:
                        on_chat_target_found()
                    # ⭐ Chờ 4s khởi động chung (ARRIVAL_STARTUP_SECONDS)
                    # nằm trong wait_for_npc_button rồi mới poll.

                    # 2. Chờ tới NPC: icon "..." hiện 2 vòng + đứng yên 2 vòng liên
                    #    tiếp (lệch ≤1 px) = đã tới nơi.
                    logging.info(
                        "[P4 Trị Liệu] 🔎 Chờ icon '...' hiện + đứng yên "
                        "2 vòng...")
                    heal_arrival = self.wait_for_npc_button(
                        client_mode=client_mode, emu_id=emu_id,
                        click_coord=(632, 700), event_pump=event_pump,
                        min_dots=NPC_ACTION_DOT_MIN_COUNT,
                        label='P4 Trị Liệu')
                    heal_status = heal_arrival.get('status', 'TIMEOUT')
                    if heal_status in ('STOPPED', 'HIJACKED'):
                        return {'status': heal_status, 'phase': 'PHASE_4',
                                'clicks': clicks,
                                'clicked_coord': clicks[-1] if clicks else None,
                                'sell_attempts': sell_attempts,
                                'gold_before': money_before_gold,
                                'gold_before_reliable': money_before_reliable,
                                'gold_after': gold_after}

                    if heal_status == 'ARRIVED':
                        # 3. Tương tác NPC Trị liệu — giãn 2s mỗi click
                        self._tap_at_720p(844, 478, client_mode, emu_id)
                        self._sleep_with_event_pump(2.0, event_pump)
                        for _ in range(3):
                            self._tap_at_720p(450, 417, client_mode, emu_id)
                            self._sleep_with_event_pump(2.0, event_pump)
                        logging.info("[P4 Trị Liệu] ✅ Đã xong trị liệu, chuẩn bị chạy về bãi.")
                    else:
                        # Chưa tới NPC mà vẫn bấm menu trị liệu = bấm vào
                        # khoảng không → bỏ trị liệu, đi tiếp về bãi.
                        logging.warning(
                            "[P4 Trị Liệu] ⚠️ Chưa đủ mốc tới NPC (2 icon "
                            f"'...' + đứng yên 2 vòng) sau "
                            f"{heal_arrival.get('polls', 0)} lần poll "
                            f"({heal_status}) — bỏ qua trị liệu, đi tiếp")

                # ⭐ 3. Nếu CÓ TÍCH TRỊ LIỆU: Bỏ qua Bước 6, 7, 8, 9 (vì đã làm ở Bước 5)
                elif auto_healing and (6 <= step_index <= 9):
                    pass
                
                # ⭐ 4. Các bước còn lại (Bước 1-4 và Bước 10): Click bình thường
                else:
                    self._tap_at_720p(cx, cy, client_mode, emu_id)
                    clicks.append((cx, cy))
                    # Bước 10 = click link bãi → hẹn bật P5 sau 10 s khởi
                    # động (P6 chạy ngay từ cú click).
                    if is_chat and on_chat_target_found is not None:
                        on_chat_target_found()

            elif action == "paste":
                # Text khai báo sẵn trong bước luôn được gõ (vd. chỗ trị
                # liệu ở Đại Lý); chỉ chặn toạ độ thành khi fallback train_spot.
                paste_text = text
                if paste_text is None:
                    paste_text = get_train_spot(emu_id)
                    if paste_text and is_city_train_spot(paste_text):
                        paste_text = None
                if not paste_text:
                    logging.warning(
                        "[P4 Ext] ⚠️ Không có bãi train hợp lệ — bỏ bước "
                        "gửi @GOTO bãi (không gửi toạ độ thành)")
                    delay = 0
                else:
                    self._tap_at_720p(cx, cy, client_mode, emu_id)
                    clicks.append((cx, cy))
                    self._sleep_with_event_pump(2.0, event_pump)
                    self._type_text(paste_text, client_mode, emu_id)

            # ⭐ FIX: Nếu bước này bị BỎ QUA (do không tích Trị liệu) thì reset delay về 0
            # để tránh việc Tool ngồi chờ vô ích (khựng 8s)
            if action == "click" and not auto_healing and (5 <= step_index <= 9):
                delay = 0
            elif action == "click" and auto_healing and (6 <= step_index <= 9):
                delay = 0

            ext_count += 1
            if delay > 0:
                self._sleep_with_event_pump(delay, event_pump)

            # ═══════════════════════════════════════════════════════════════
            # ⭐ BƯỚC 9: KIỂM TRA VÀ TELEPORT (Sau khi click 450, 417 lần 3)
            # ⭐ v27.x: Release P4 lock NGAY SAU B9 — acc kế tiếp vào P3 song song
            # ═══════════════════════════════════════════════════════════════
            if step_index == 9:
                try:
                    # 1. Ưu tiên đọc Chat bằng ROI Phó Bản để check
                    phoban_chat_info = self.read_chat_target_location(
                        emulator_id=emu_id)
                    
                    matched_phoban_key = None
                    if phoban_chat_info:
                        cur_map_norm = phoban_chat_info.get('map_norm', '').upper()
                        for key in PHOBAN_CONFIGS.keys():
                            if map_names_match(cur_map_norm, key, threshold=0.8):
                                matched_phoban_key = key
                                break
                    
                    # NẾU LÀ PHÓ BẢN -> Chạy luồng 12 bước và KẾT THÚC P4
                    if matched_phoban_key:
                        phoban_config = PHOBAN_CONFIGS[matched_phoban_key]
                        logging.warning(f"[Phase 4] 🏯 Phát hiện MAP PHÓ BẢN: {phoban_config['name_display']}")
                        
                        saved_spot = get_train_spot(emu_id) or "@GOTO_1000_84_99"
                        
                        # Gọi hàm xử lý Phó Bản
                        phoban_res = self._execute_phoban_flow(
                            client_mode, emu_id, event_pump, saved_spot,
                            phoban_config, on_link_click=on_chat_target_found)

                        # ⭐ Mục 3: không xác nhận được NPC cổng / bị dừng /
                        # hijack → KHÔNG coi là xong, không bật lại P6 và
                        # dừng chu kỳ thay vì cày tiếp trong thành.
                        if phoban_res.get('status') in ('STOPPED', 'HIJACKED'):
                            return {'status': phoban_res['status'],
                                    'phase': 'PHASE_4', 'clicks': clicks}
                        if phoban_res.get('status') == 'GATE_NOT_REACHED':
                            logging.error(
                                "[Phase 4] ⛔ Phó Bản: chưa xác nhận đúng "
                                "NPC cổng — dừng chu kỳ, không bấm mù")
                            self._cleanup_debug_screenshots()
                            return {'status': 'GATE_NOT_REACHED',
                                    'phase': 'PHASE_4', 'clicks': clicks,
                                    'clicked_coord':
                                        clicks[-1] if clicks else None,
                                    'sell_attempts': sell_attempts,
                                    'sell_success': True,
                                    'extended_count': 10,
                                    'chat_target_location': phoban_chat_info,
                                    'arrival_result': phoban_res,
                                    'post_arrival': None,
                                    'gold_before': money_before_gold,
                                    'gold_before_reliable':
                                        money_before_reliable,
                                    'gold_after': gold_after}

                        if on_arrival_done is not None:
                            on_arrival_done()  # Tắt P5 bật P6
                            
                        # Trả về SUCCESS luôn để kết thúc P4, bỏ qua Bước 11
                        return {'status': 'SUCCESS', 'phase': 'PHASE_4',
                                'clicks': clicks, 'clicked_coord': clicks[-1] if clicks else None,
                                'sell_attempts': sell_attempts, 'sell_success': True,
                                'extended_count': 10, 'chat_target_location': phoban_chat_info,
                                'arrival_result': phoban_res, 'post_arrival': None,
                                'gold_before': money_before_gold,
                                'gold_before_reliable': money_before_reliable,
                                'gold_after': gold_after}

                    # 2. NẾU KHÔNG PHẢI PHÓ BẢN -> Đọc chat bằng ROI cũ như bình thường
                    chat_info = self.read_chat_target_location(emulator_id=emu_id)
                    if chat_info and chat_info.get('x', -1) != -1:
                        self._current_train_target = {
                            'x': int(chat_info['x']),
                            'y': int(chat_info['y']),
                            'map_norm': chat_info.get('map_norm', ''),
                            'map_name': chat_info.get('map_name', ''),
                        }
                        logging.warning(
                            f"[Arrival] 🎯 LƯU TARGET: "
                            f"{chat_info.get('map_name')} ({chat_info['x']}, {chat_info['y']}) "
                            f"→ sẽ so khớp ở Case 3")
                    else:
                        logging.warning("[Arrival] ⚠️ Không đọc được target từ chat — chỉ dùng Case 1")

                    # 3. Chạy Teleport (nếu có)
                    branch_info = self._try_phase_4_branch_teleport(
                        client_mode=client_mode, emu_id=emu_id,
                        event_pump=event_pump)
                    if branch_info is not None:
                        logging.info(
                            f"[Phase 4 - Ext] ✅ Branch '{branch_info['matched']}' xong")
                        is_teleported = True
                except Exception as e:
                    logging.error(f"[P4 Branch] Lỗi: {e}")
                finally:
                    # ⭐ v27.x: Release P4 lock NGAY sau B10
                    # - Áp dụng cả nhánh Phó Bản (return sớm)
                    # - Acc kế tiếp trong queue được cấp lock vào P3 bán song song
                    # - KHÔNG emit signal — signal vẫn emit 1 lần từ finally ngoài
                    #   (run()/_run_goto_mode()) để tránh log "🏁 Đã bán xong" 2 lần
                    if on_p4_release is not None:
                        try:
                            on_p4_release()
                        except Exception as _rel_e:
                            logging.warning(
                                f"[P4Lock] on_p4_release callback lỗi: {_rel_e}")

            # ═══════════════════════════════════════════════════════════════
            # ⭐ BƯỚC 11: CLICK LINK XANH & CHỜ ARRIVAL (Chạy cho cả 2 trường hợp)
            # ═══════════════════════════════════════════════════════════════
            if is_chat:
                if is_teleported:
                    logging.info("[Phase 4] Đã Teleport xong → Vẫn click link xanh để chạy tới bãi chính xác...")
                else:
                    logging.info("[Phase 4] Đã click link xanh → bắt đầu chờ nhân vật chạy bộ...")
                
                # P5 đã được hẹn bật ngay sau cú click link ở bước 10 (10 s
                # khởi động, P6 chạy ngay) — không bật lại ở đây.

                # ⭐ Chờ 4s khởi động chung (ARRIVAL_STARTUP_SECONDS) nằm
                # trong wait_for_arrival_stuck_only rồi mới poll — áp dụng
                # cho cả trường hợp teleport lẫn chạy bộ.

                # ⭐ Xác định Target Location (Tọa độ bãi train đích)
                # Bạn có thể lấy từ config truyền vào hoặc gán cứng tọa độ nếu muốn
                # Ví dụ: target_loc = {'x': 291, 'y': 171, 'map_norm': 'MIEUCUONG'}
                target_loc = getattr(self, '_current_train_target', None) 
                
                # ⭐ Chờ nhân vật đứng yên (Stuck)
                # 4s khởi động chung (ARRIVAL_STARTUP_SECONDS) nằm trong
                # wait_for_arrival_stuck_only; require_startup_move chặn việc
                # chốt ARRIVED khi nhân vật chưa hề chạy khỏi chỗ vừa click
                # link.
                arrival = self.wait_for_arrival_stuck_only(
                    emulator_id=emu_id, poll_interval=arrival_poll_interval,
                    event_pump=event_pump, target_location=target_loc,
                    click_rescue_coord=(642, 696),
                    client_mode=client_mode,
                    require_startup_move=not is_teleported)

                if arrival.get('status') == 'STOPPED':
                    return {'status': 'STOPPED', 'phase': 'PHASE_4', 'clicks': clicks}
                if arrival.get('status') == 'HIJACKED':
                    # P6 đang quét trong lúc chạy link → chết giữa đường phải
                    # trả HIJACKED để _run_phase_4 gọi _handle_hijack, không
                    # được rơi xuống dưới rồi báo SUCCESS.
                    return {'status': 'HIJACKED', 'phase': 'PHASE_4',
                            'clicks': clicks}

                # ⭐ Tắt P5, Bật P6
                if on_arrival_done is not None:
                    on_arrival_done()

                if arrival.get('status') == 'ARRIVED':
                    stuck_n = arrival.get('stuck_count', 0)
                    logging.info(
                        f"[Phase 4] ✅ Đã đến bãi train (Đứng yên {stuck_n + 1} lần)")
                    if no_spot:
                        # Đến được bãi nhờ link chat → dựng lại @GOTO từ
                        # map/toạ độ dòng chat để chu kỳ sau dùng lại.
                        # Chỉ dùng id ĐO LIVE (TRAIN_LOCATIONS) — id trong
                        # MAP_GOTO_DB lệch với client PC.
                        tgt = self._current_train_target or {}
                        tgt_mid = live_map_id_for_name(
                            tgt.get('map_name') or tgt.get('map_norm') or '')
                        tx_, ty_ = tgt.get('x', -1), tgt.get('y', -1)
                        if (tgt_mid is not None and tx_ >= 0 and ty_ >= 0
                                and not is_city_map_id(tgt_mid)):
                            recovered = f"@GOTO_{tgt_mid}_{tx_}_{ty_}"
                            set_train_spot(emu_id, recovered)
                            logging.info(
                                "[Phase 4] 📍 Khôi phục train_spot từ dòng "
                                f"chat: {recovered}")
                    if on_map_changed is not None:
                        try:
                            last_loc = arrival.get('last_current_location') or {}
                            on_map_changed(last_loc.get('map_name') or '—')
                        except Exception:
                            pass
                    
                    # ⭐ FIX: BẬT AUTO ĐÁNH NGAY KHI VỪA ĐẾN BÃI TRAIN
                    logging.info("[Phase 4] 🎯 Đã đến bãi, tiến hành bật auto đánh...")
                    post_arrival = self.execute_post_arrival_steps(
                        client_mode=client_mode, emu_id=emu_id,
                        event_pump=event_pump)
                else:
                    if no_spot:
                        logging.error(
                            "[Phase 4] ⛔ Không chạy được về bãi bằng link "
                            "chat — dừng để tránh cày trong thành")
                        self._cleanup_debug_screenshots()
                        return {'status': 'NO_TRAIN_SPOT', 'phase': 'PHASE_4',
                                'clicks': clicks,
                                'clicked_coord': clicks[-1] if clicks else None,
                                'sell_attempts': sell_attempts,
                                'sell_success': True,
                                'extended_count': ext_count,
                                'post_arrival': None,
                                'gold_before': money_before_gold,
                                'gold_before_reliable': money_before_reliable,
                                'gold_after': gold_after}
                    post_arrival = {'status': 'SKIPPED', 'reason': 'ARRIVAL_FAILED_OR_TIMEOUT', 'clicks': [], 'count': 0}

        self._cleanup_debug_screenshots()
        return {'status': 'SUCCESS', 'phase': 'PHASE_4',
                'clicks': clicks,
                'clicked_coord': clicks[-1] if clicks else None,
                'sell_attempts': sell_attempts, 'sell_success': True,
                'extended_count': ext_count,
                'chat_target_location': chat_target,
                'arrival_result': arrival,
                'post_arrival': post_arrival,
                'gold_before': money_before_gold,
                'gold_before_reliable': money_before_reliable,
                'gold_after':  gold_after}   # ⭐ v24.27
