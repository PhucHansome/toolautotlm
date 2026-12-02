"""P5 — popup cảnh báo "Chú ý".

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMP5:
    @staticmethod
    def _patch_analysis(frame_bgr, cx, cy, radius=PHASE_5_PATCH_RADIUS):
        result = {'avg_bgr': [0, 0, 0], 'avg_hsv': [0, 0, 0],
                  'green_hsv': 0.0, 'red_hsv': 0.0,
                  'green_dom': 0.0, 'red_dom': 0.0,
                  'green_avg': False, 'red_avg': False, 'patch': None}
        if frame_bgr is None or not isinstance(frame_bgr, np.ndarray):
            return result
        h, w = frame_bgr.shape[:2]
        y1 = max(0, cy - radius); y2 = min(h, cy + radius + 1)
        x1 = max(0, cx - radius); x2 = min(w, cx + radius + 1)
        if x2 <= x1 or y2 <= y1:
            return result
        patch = frame_bgr[y1:y2, x1:x2]
        if patch.size == 0:
            return result
        result['patch'] = patch.copy()
        result['avg_bgr'] = patch.mean(axis=(0, 1)).astype(int).tolist()
        hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
        hh, ss, vv = cv2.split(hsv)
        g_hsv = ((hh >= PHASE_5_GREEN_HSV_LOW[0]) & (hh <= PHASE_5_GREEN_HSV_HIGH[0])
                 & (ss >= PHASE_5_GREEN_HSV_LOW[1]) & (ss <= PHASE_5_GREEN_HSV_HIGH[1])
                 & (vv >= PHASE_5_GREEN_HSV_LOW[2]) & (vv <= PHASE_5_GREEN_HSV_HIGH[2]))
        r_hsv = (((hh >= PHASE_5_RED_HSV_LOW_1[0]) & (hh <= PHASE_5_RED_HSV_HIGH_1[0]))
                 | ((hh >= PHASE_5_RED_HSV_LOW_2[0]) & (hh <= PHASE_5_RED_HSV_HIGH_2[0])))
        r_hsv = (r_hsv & (ss >= PHASE_5_RED_HSV_LOW_1[1])
                 & (vv >= PHASE_5_RED_HSV_LOW_1[2]))
        total = patch.shape[0] * patch.shape[1]
        result['green_hsv'] = float(g_hsv.sum()) / total
        result['red_hsv'] = float(r_hsv.sum()) / total
        b = patch[:, :, 0].astype(np.int16)
        g = patch[:, :, 1].astype(np.int16)
        r = patch[:, :, 2].astype(np.int16)
        g_dom = ((g > r + PHASE_5_GREEN_DOM_DIFF) & (g > b + PHASE_5_GREEN_DOM_DIFF)
                 & (g > PHASE_5_GREEN_DOM_G_MIN))
        r_dom = ((r > g + PHASE_5_RED_DOM_DIFF) & (r > b + PHASE_5_RED_DOM_DIFF)
                 & (r > PHASE_5_RED_DOM_R_MIN))
        result['green_dom'] = float(g_dom.sum()) / total
        result['red_dom'] = float(r_dom.sum()) / total
        avg_h, avg_s, avg_v = hsv.mean(axis=(0, 1)).tolist()
        result['avg_hsv'] = [int(avg_h), int(avg_s), int(avg_v)]
        avg_b, avg_g, avg_r = result['avg_bgr']
        if 25 <= avg_h <= 110 and avg_g > avg_r + PHASE_5_GREEN_DOM_DIFF:
            result['green_avg'] = True
        if (avg_h <= 18 or avg_h >= 155) and avg_r > avg_g + PHASE_5_RED_DOM_DIFF:
            result['red_avg'] = True
        return result

    def detect_phase_5_popup(self, frame_bgr):
        """
        ⭐ v23.15: Detect popup "Chú ý" bằng TEMPLATE MATCHING (3 template).
        THỨ TỰ CHECK:
          1. Title "Chú ý" phải khớp trước (tránh nhầm "Thông báo", "Xa Truyền Chí"...)
          2. Nút Xác nhận (xanh) + Nút Hủy bỏ (đỏ) phải khớp
          3. Cả 3 khớp → detected = True

        Fallback sang patch màu nếu thiếu bất kỳ file template nào.
        """
        result = {'detected': False, 'green_ratio': 0.0, 'red_ratio': 0.0,
                  'green_ok': False, 'red_ok': False,
                  'title_ok': False, 'title_score': 0.0,
                  'green_info': None, 'red_info': None, 'title_info': None}
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ── Resolve đường dẫn 3 template ──
        confirm_tmpl = self._resolve_asset_path(TEMPLATE_PHASE5_CONFIRM_PATH)
        cancel_tmpl  = self._resolve_asset_path(TEMPLATE_PHASE5_CANCEL_PATH)
        title_tmpl   = self._resolve_asset_path(TEMPLATE_PHASE5_TITLE_PATH)

        has_confirm = os.path.exists(confirm_tmpl)
        has_cancel  = os.path.exists(cancel_tmpl)
        has_title   = os.path.exists(title_tmpl)

        # ── Fallback nếu thiếu template ──
        if not (has_confirm and has_cancel):
            logging.warning(
                "[P5 Detect] ⚠️ Thiếu template nút → fallback patch màu.\n"
                f"  confirm: {'✓' if has_confirm else '✗'} ({TEMPLATE_PHASE5_CONFIRM_PATH})\n"
                f"  cancel : {'✓' if has_cancel  else '✗'} ({TEMPLATE_PHASE5_CANCEL_PATH})")
            return self._detect_phase_5_patch_fallback(frame_bgr, result)

        # ⭐ CẮT ROI TRƯỚC KHI XỬ LÝ ĐỂ TỐI ƯU CPU
        x1, y1, x2, y2 = ROI_PHASE_5_POPUP_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return result
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result
        ox, oy = x1, y1

        gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        # ── BƯỚC 1: Match TITLE trước (nếu có file template title) ──
        if has_title:
            s_title, c_title = self._match_icon(
                gray_roi, title_tmpl, PHASE_5_MATCH_SCALES)
            result['title_score'] = float(s_title)
            result['title_ok'] = s_title >= PHASE_5_TITLE_THRESHOLD
            
            # Cộng offset để trả về tọa độ tuyệt đối trên frame gốc
            if c_title:
                c_title = (c_title[0] + ox, c_title[1] + oy)
            result['title_info'] = {'score': s_title, 'center': c_title}

            # ⭐ Nếu title KHÔNG match "Chú ý" → skip toàn bộ
            if not result['title_ok']:
                logging.warning(
                    f"[P5 Debug] ✗ Title không match "
                    f"({s_title:.3f} < {PHASE_5_TITLE_THRESHOLD}) "
                    f"@center={c_title} → skip")
                return result
        else:
            logging.error(
                "[P5 Debug] ❌ KHÔNG TÌM THẤY file template title 'Chú ý'.\n"
                f"  Đường dẫn cần tìm: {TEMPLATE_PHASE5_TITLE_PATH}")
            return result

        # ── BƯỚC 2: Match 2 nút (title đã match hoặc không có title) ──
        s_confirm, c_confirm = self._match_icon(
            gray_roi, confirm_tmpl, PHASE_5_MATCH_SCALES)
        s_cancel, c_cancel = self._match_icon(
            gray_roi, cancel_tmpl, PHASE_5_MATCH_SCALES)

        # Cộng offset cho tâm 2 nút
        if c_confirm:
            c_confirm = (c_confirm[0] + ox, c_confirm[1] + oy)
        if c_cancel:
            c_cancel = (c_cancel[0] + ox, c_cancel[1] + oy)

        result['green_ratio'] = float(s_confirm)
        result['red_ratio']   = float(s_cancel)
        result['green_ok'] = s_confirm >= PHASE_5_MATCH_THRESHOLD
        result['red_ok']   = s_cancel  >= PHASE_5_MATCH_THRESHOLD
        result['green_info'] = {'score': s_confirm, 'center': c_confirm}
        result['red_info']   = {'score': s_cancel,  'center': c_cancel}

        # ── BƯỚC 3: Kết luận ──
        result['detected'] = (result['green_ok'] and result['red_ok'])

        # ⭐ Log INFO (không phải DEBUG) để user thấy trên tool
        if result['detected']:
            logging.warning(
                f"[P5 Detect] DETECTED ✓ "
                f"title={result['title_score']:.3f} "
                f"confirm={s_confirm:.3f} cancel={s_cancel:.3f}")
        else:
            logging.debug(
                f"[P5 Detect] skip "
                f"title={result['title_score']:.3f} "
                f"confirm={s_confirm:.3f} cancel={s_cancel:.3f}")

        # ⭐ Save debug ảnh khi không detect để user kiểm tra
        if PHASE_5_SAVE_DEBUG_MATCH and not result['detected']:
            try:
                # Vẽ vị trí match lên frame để so sánh
                debug_frame = frame_bgr.copy()
                if c_confirm:
                    cv2.circle(debug_frame, c_confirm, 30, (0, 255, 0), 3)
                if c_cancel:
                    cv2.circle(debug_frame, c_cancel, 30, (0, 0, 255), 3)
                if result.get('title_info', {}).get('center'):
                    cv2.circle(debug_frame,
                               result['title_info']['center'], 30,
                               (0, 255, 255), 3)
                # ⭐ v27.x: Thêm emu_id vào tên file để không đè nhau
                _eid = get_current_emu() or "unknown"
                _sfx = _eid.replace("emulator-", "").replace(":", "_")
                self._save_debug_image(f"debug_phase5_detect_{_sfx}.png", debug_frame)
            except Exception:
                pass

        return result

    def _detect_phase_5_patch_fallback(self, frame_bgr, result):
        """Fallback: detect bằng 2 patch màu (giống bản cũ)."""
        gx, gy = COORD_PHASE_5_CONFIRM_720
        rx, ry = COORD_PHASE_5_CANCEL_720
        g_info = self._patch_analysis(frame_bgr, gx, gy)
        r_info = self._patch_analysis(frame_bgr, rx, ry)
        result['green_info'] = g_info
        result['red_info'] = r_info
        g_ratio = max(g_info['green_hsv'], g_info['green_dom'])
        r_ratio = max(r_info['red_hsv'], r_info['red_dom'])
        if g_info['green_avg'] and g_ratio < PHASE_5_MIN_COLOR_RATIO:
            g_ratio = PHASE_5_MIN_COLOR_RATIO + 0.01
        if r_info['red_avg'] and r_ratio < PHASE_5_MIN_COLOR_RATIO:
            r_ratio = PHASE_5_MIN_COLOR_RATIO + 0.01
        result['green_ratio'] = g_ratio
        result['red_ratio'] = r_ratio
        result['green_ok'] = g_ratio >= PHASE_5_MIN_COLOR_RATIO
        result['red_ok'] = r_ratio >= PHASE_5_MIN_COLOR_RATIO
        result['detected'] = result['green_ok'] and result['red_ok']
        logging.debug(f"[P5 Detect-Patch] g={g_ratio:.2f} r={r_ratio:.2f} "
                        f"detected={result['detected']}")
        return result

    def handle_phase_5_once(self, client_mode='LDPLAYER', emu_id=None,
                                frame_bgr=None):
        if frame_bgr is None and self.adb_ctrl and emu_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception as e:
                logging.warning(f"[P5] Lỗi chụp: {e}")
        info = self.detect_phase_5_popup(frame_bgr)
        if info['detected']:
            # ⭐ v23.14: Nếu template matching thành công → click tâm nút Xác nhận
            g_info = info.get('green_info') or {}
            center = g_info.get('center') if isinstance(g_info, dict) else None
            if center and isinstance(center, tuple):
                cx, cy = center
            else:
                cx, cy = COORD_PHASE_5_CONFIRM_720
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            info['clicked'] = True
            info['click_coord'] = (cx, cy)
        else:
            info['clicked'] = False
            info['click_coord'] = None
        return info
