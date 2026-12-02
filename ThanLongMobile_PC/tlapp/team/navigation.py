"""Đọc vị trí hiện tại + chờ tới đích (dùng chung P2/P3/P4).

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMNavigation:
    @staticmethod
    def _normalize_vietnamese_text(text: str) -> str:
        if not text:
            return ""
        text = text.lower().replace('đ', 'd')
        text = unicodedata.normalize('NFD', text)
        return ''.join(c for c in text if unicodedata.category(c) != 'Mn')

    @staticmethod
    def find_best_map_match(ocr_text, map_list, threshold=0.6):
        """Dùng thuật toán so khớp mờ để tìm Map gần đúng nhất từ danh sách"""
        if not ocr_text:
            return None
            
        # 1. Bỏ dấu, viết hoa, và CHỈ GIỮ LẠI CHỮ CÁI + SỐ (bỏ ký tự rác như `, ”, space...)
        clean_text = strip_diacritics(ocr_text).upper()
        clean_text = re.sub(r'[^A-Z0-9]', '', clean_text)
        
        # 2. Sửa các lỗi OCR kinh điển (Số bị nhầm thành Chữ)
        ocr_fixes = {'0': 'O', '1': 'I', '5': 'S', '8': 'B', '9': 'S', '2': 'Z', '4': 'A'}
        for k, v in ocr_fixes.items():
            clean_text = clean_text.replace(k, v)
            
        if not clean_text or len(clean_text) < 3:
            return None
            
        best_match = None
        best_ratio = 0.0
        
        for valid_map in map_list:
            norm_valid = normalize_map_name(valid_map)
            
            # Tính điểm tương đồng cơ bản
            ratio = SequenceMatcher(None, clean_text, norm_valid).ratio()
            
            # ⭐ Nâng cao 1: Nếu chuỗi Map chuẩn nằm TRONG chuỗi OCR (dù có rác xung quanh)
            # VD: "JHOADIEMSOWF" có chứa "HOADIEM" -> cho điểm cao
            if norm_valid in clean_text and len(norm_valid) >= 4:
                ratio = max(ratio, 0.85)
            # ⭐ Nâng cao 2: Hoặc ngược lại, chuỗi OCR nằm trong Map chuẩn
            elif clean_text in norm_valid and len(clean_text) >= 5:
                ratio = max(ratio, 0.8)
                
            if ratio > best_ratio:
                best_ratio = ratio
                best_match = valid_map
                
        if best_ratio >= threshold:
            logging.info(f"[Fuzzy Match] '{ocr_text}' ➜ '{best_match}' (Độ giống: {best_ratio:.2f})")
            return best_match
            
        logging.warning(f"[Fuzzy Match] Không tìm thấy Map nào khớp với '{ocr_text}' (Best: {best_match} - {best_ratio:.2f})")
        return None

    @staticmethod
    def _is_dai_ly_text(norm_text):
        """⭐ v24.31: Check text có phải 'Đại Lý' không (fuzzy match)."""
        if not norm_text:
            return False
            
        # ⭐ Chuyển toàn bộ về chữ HOA để đồng bộ hệ thống
        text_upper = norm_text.upper()
        
        # 1. Exact contains
        for kw in DAILY_KEYWORDS:
            if kw in text_upper:
                return True
                
        # 2. Fuzzy — chấp nhận lỗi OCR (l↔i, 1↔l, thiếu ký tự)
        try:
            from difflib import SequenceMatcher
            cleaned = text_upper.replace(' ', '')
            for i in range(max(1, len(cleaned) - 6)):
                for length in (4, 5, 6):
                    chunk = cleaned[i:i+length]
                    if len(chunk) < 4:
                        continue
                    for target in ('DAILY', 'DAILI'):
                        ratio = SequenceMatcher(None, chunk, target).ratio()
                        if ratio >= 0.75:
                            return True
        except Exception:
            pass
        return False

    @staticmethod
    def _is_other_map(norm_text):
        """⭐ v24.31: Check text có match map khác không."""
        if not norm_text:
            return False
        for kw in OTHER_MAP_KEYWORDS:
            if kw in norm_text:
                return True
        return False

    def detect_dai_ly_location(self, frame_bgr, use_ocr=True, save_debug=False):
        """
        ⭐ v24.31: Nâng cấp OCR đa phương pháp + weighted vote + fuzzy match.

        Layer 1: Template matching (nhanh, chính xác khi UI ổn định)
        Layer 2: OCR 5 variants + weighted vote (fallback mạnh)
        Layer 3: So sánh với map khác (chống false positive)
        """
        result = {
            'detected': False,
            'method': None,
            'tmpl_score': 0.0,
            'ocr_text': '',
            'ocr_norm': '',
            'vote_winner': '',
            'vote_score': 0,
            'yellow_ratio': 0.0,
            'is_other_map': False,
        }
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ⭐ v24.32: Dùng ROI TÊN MAP riêng (chỉ chữ vàng)
        x1, y1, x2, y2 = ROI_DAILY_NAME_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return result
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result

        # ── BƯỚC 1: Đếm pixel vàng (metadata) ──
        hsv_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        ym = cv2.inRange(hsv_roi, np.array([12, 90, 120]),
                          np.array([38, 255, 255]))
        total = roi.shape[0] * roi.shape[1]
        result['yellow_ratio'] = float(np.count_nonzero(ym)) / total

        # ── BƯỚC 2: Template matching ──
        template_path = self._resolve_asset_path(TEMPLATE_DAILY_TEXT_PATH)
        if os.path.exists(template_path):
            timg = cv2.imread(template_path, cv2.IMREAD_COLOR)
            if (timg is not None and timg.size > 0
                    and timg.shape[0] <= roi.shape[0]
                    and timg.shape[1] <= roi.shape[1]):
                try:
                    mr = cv2.matchTemplate(roi, timg, cv2.TM_CCOEFF_NORMED)
                    _, mv, _, _ = cv2.minMaxLoc(mr)
                    result['tmpl_score'] = float(mv)
                    if mv >= DAILY_MATCH_THRESHOLD:
                        result['detected'] = True
                        result['method'] = 'template'
                        return result
                except Exception:
                    pass

        # ── BƯỚC 3: OCR đa variant + weighted vote ──
        if not use_ocr or not _TESSERACT_INFO['ok']:
            return result

        try:
            variants = [
                ("yellow_clean", self._preprocess_yellow_clean(roi)),
                ("yellow_loose", self._preprocess_yellow_loose(roi)),
                ("hsv_green",    self._preprocess_coord_hsv_green(roi)),
                ("simple",       self._preprocess_coord_simple(roi, thresh=140)),
                ("gray_raw",     self._preprocess_coord_gray_raw(roi)),
            ]

            votes = {}          # {normalized_text: total_weight}
            all_texts = []

            for idx, (vname, vimg) in enumerate(variants):
                if vimg is None:
                    continue
                weight = DAILY_VARIANT_WEIGHTS.get(idx, 1)

                for lang in ('vie', 'eng'):
                    for psm in ('7', '6'):
                        try:
                            t = pytesseract.image_to_string(
                                vimg, lang=lang,
                                config=f'--psm {psm}').strip()
                            if t:
                                all_texts.append(t)
                                norm = self._normalize_vietnamese_text(t)
                                norm = ''.join(c for c in norm if c.isalnum())
                                if norm:
                                    votes[norm] = votes.get(norm, 0) + weight
                        except Exception:
                            continue

            result['ocr_text'] = ' | '.join(all_texts[:5])

            if not votes:
                return result

            # Chọn text có tổng weight cao nhất
            winner, winner_score = max(votes.items(),
                                        key=lambda kv: kv[1])
            result['vote_winner'] = winner
            result['vote_score'] = winner_score
            result['ocr_norm'] = winner

            # ── BƯỚC 4a: Chống false positive — check map khác ──
            if self._is_other_map(winner):
                result['is_other_map'] = True
                result['detected'] = False
                return result

            # ── BƯỚC 4b: Check "Đại Lý" (fuzzy) ──
            if self._is_dai_ly_text(winner):
                result['detected'] = True
                result['method'] = 'ocr_vote'
                return result

            # ── BƯỚC 4c: Check secondary — quét toàn bộ votes ──
            for text in votes:
                if self._is_dai_ly_text(text):
                    result['detected'] = True
                    result['method'] = 'ocr_vote_secondary'
                    result['vote_winner'] = text
                    return result

        except Exception as e:
            logging.debug(f"[P3 Detect] OCR lỗi: {e}")

        return result

    def wait_for_arrival_at_dai_ly(self, client_mode='LDPLAYER', emu_id=None,
                                    poll_interval=PHASE_4_GATE_INTERVAL,
                                    max_wait=PHASE_4_GATE_MAX_WAIT,
                                    on_tick=None, use_ocr=True, event_pump=None,
                                    ignore_hijack=False):
        start_time = time.time()
        attempt_count = 0
        last_info = None
        none_streak = 0
        while time.time() - start_time < max_wait:
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4_GATE'}
            if not ignore_hijack and is_hijacked(emu_id):
                return {'status': 'HIJACKED', 'phase': 'PHASE_4_GATE',
                        'elapsed': time.time() - start_time,
                        'attempts': attempt_count}
            attempt_count += 1
            frame_bgr = None
            if self.adb_ctrl and emu_id:
                try:
                    frame_bgr = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass
            if client_mode == 'PC_OFFICIAL':
                # ⭐ PC: tên map nằm sát minimap nên phải dùng bộ đọc HUD của
                # P4 Arrival (ROI_DAILY_NAME_720 của bản LD đọc không ra).
                loc = self._read_current_location_2line(frame_bgr) or {}
                norm = loc.get('map_norm') or ''
                if not norm:
                    none_streak += 1
                    # OCR hỏng liên tục (không đọc nổi cả tên map) → đừng treo
                    # P4 thêm 2 phút, trả TIMEOUT rồi để P4 chạy như cũ.
                    if none_streak >= 12:
                        logging.warning(
                            "[P4] ⚠️ OCR tên map không đọc được liên tục → "
                            "bỏ qua cổng chờ Đại Lý")
                        return {'status': 'TIMEOUT', 'phase': 'PHASE_4_GATE',
                                'elapsed': time.time() - start_time,
                                'attempts': attempt_count,
                                'last_info': last_info}
                else:
                    none_streak = 0
                info = {'detected': norm.startswith('DAIL'),
                        'method': 'pc_hud',
                        'map_name': loc.get('map_name') or '',
                        'map_norm': norm,
                        'x': loc.get('x'), 'y': loc.get('y')}
            else:
                info = self.detect_dai_ly_location(frame_bgr, use_ocr=use_ocr)
            last_info = info
            elapsed = time.time() - start_time
            if on_tick:
                try:
                    on_tick(attempt_count, elapsed, info)
                except Exception:
                    pass
            if info['detected']:
                return {'status': 'ARRIVED', 'phase': 'PHASE_4_GATE',
                        'elapsed': elapsed, 'attempts': attempt_count, **info}
            # P6 tự set cờ hijack → dùng sleep riêng để không thoát sớm
            if ignore_hijack:
                self._sleep_p6_only(poll_interval)
            else:
                self._sleep_with_event_pump(poll_interval, event_pump)
        return {'status': 'TIMEOUT', 'phase': 'PHASE_4_GATE',
                'elapsed': time.time() - start_time,
                'attempts': attempt_count, 'last_info': last_info}

    def _is_equipment_grid_empty(self, frame_bgr, debug=False):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return False
        x1, y1, x2, y2 = ROI_EQUIPMENT_GRID_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return False
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return False
        hsv_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        _, s, v = cv2.split(hsv_roi)
        mask = ((s > 80) | (v < 130)).astype(np.uint8) * 255
        k = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k, iterations=1)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                        cv2.CHAIN_APPROX_SIMPLE)
        big = [c for c in contours if cv2.contourArea(c) >= 400]
        logging.debug(f"[Phase 4 - Sell] contours lớn={len(big)}")
        return len(big) == 0

    @staticmethod
    def _preprocess_roi_for_ocr(roi_bgr, method="simple_scale", upscale=5.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            if method == "simple_scale":
                gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                _, gray = cv2.threshold(gray, 0, 255,
                                         cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
                gray = cv2.copyMakeBorder(gray, 20, 20, 20, 20,
                                           cv2.BORDER_CONSTANT, value=255)
                return gray
            elif method == "yellow_green_clean":
                hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
                hue, sat, val = cv2.split(hsv)
                my = cv2.inRange(hue, 10, 45)
                my = cv2.bitwise_and(my, cv2.inRange(sat, 80, 255))
                my = cv2.bitwise_and(my, cv2.inRange(val, 100, 255))
                mg = cv2.inRange(hue, 40, 95)
                mg = cv2.bitwise_and(mg, cv2.inRange(sat, 80, 255))
                mg = cv2.bitwise_and(mg, cv2.inRange(val, 100, 255))
                mask = cv2.bitwise_or(my, mg)
                kc = np.ones((3, 3), np.uint8)
                mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kc, iterations=1)
                ko = np.ones((2, 2), np.uint8)
                mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, ko, iterations=1)
                h, w = mask.shape
                for y in range(h):
                    if np.count_nonzero(mask[y]) > w * 0.75:
                        mask[y] = 0
                for x in range(w):
                    if np.count_nonzero(mask[:, x]) > h * 0.75:
                        mask[:, x] = 0
                out = cv2.bitwise_not(mask)
                out = cv2.resize(out, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                out = cv2.copyMakeBorder(out, 15, 15, 15, 15,
                                          cv2.BORDER_CONSTANT, value=255)
                return out
            elif method == "yellow_green_v2":
                hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
                hue, sat, val = cv2.split(hsv)
                my = cv2.inRange(hue, 15, 40)
                mg = cv2.inRange(hue, 40, 85)
                mask = cv2.bitwise_or(my, mg)
                mask = cv2.bitwise_and(mask, (sat > 100).astype(np.uint8) * 255)
                mask = cv2.bitwise_and(mask, (val > 120).astype(np.uint8) * 255)
                out = cv2.bitwise_not(mask)
                out = cv2.resize(out, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                out = cv2.copyMakeBorder(out, 15, 15, 15, 15,
                                          cv2.BORDER_CONSTANT, value=255)
                return out
            elif method == "gray_inv":
                gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                _, out = cv2.threshold(gray, 0, 255,
                                        cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
                out = cv2.copyMakeBorder(out, 15, 15, 15, 15,
                                          cv2.BORDER_CONSTANT, value=255)
                return out
            else:
                gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                return gray
        except Exception:
            return None

    @staticmethod
    def _ocr_multi_lang(roi_gray, langs=('vie', 'eng'),
                        psm_list=('6', '4', '7')):
        results = []
        if not OCR_AVAILABLE or not _TESSERACT_INFO['ok'] or roi_gray is None:
            return results
        for oem in (1, 3):
            for lang in langs:
                for psm in psm_list:
                    try:
                        t = pytesseract.image_to_string(
                            roi_gray, lang=lang,
                            config=f'--psm {psm} --oem {oem}').strip()
                        if t:
                            results.append(t)
                    except Exception:
                        pass
        return results

    @staticmethod
    def _clean_map_name_loose(map_name: str) -> str:
        if not map_name:
            return ""
        map_name = map_name.strip()
        map_name = re.sub(r'^[\W_]+', '', map_name, flags=re.UNICODE)
        map_name = re.sub(r'[\W_]+$', '', map_name, flags=re.UNICODE)
        map_name = re.sub(r'[0-9]', ' ', map_name)
        map_name = re.sub(r'[^A-Za-zÀ-ỹĐđ\s]', ' ', map_name, flags=re.UNICODE)
        tokens = [t for t in map_name.split() if len(t) >= 2]
        return ' '.join(tokens)

    @staticmethod
    def _parse_location_from_text(raw_text):
        if not raw_text:
            return None
        cleaned = normalize_ocr_text(raw_text)
        cleaned = fix_common_ocr_errors(cleaned)
        if ':' in cleaned:
            tail = cleaned.rsplit(':', 1)[-1].strip()
        else:
            tail = cleaned
        coord_patterns = [
            (r"[\(\{\[]\s*(\d{1,4})\s*[,;\.]\s*(\d{1,4})\s*[\)\}\]\]]", "BRACKET_SEP"),
            (r"[\(\{\[]\s*(\d{5,8})\s*[\)\}\]\]]", "BRACKET_CONCAT"),
            (r"\b(\d{1,4})\s*[,;\.]\s*(\d{1,4})\b", "BARE_SEP"),
            (r"\b(\d{1,4})\s+(\d{1,4})\b", "BARE_SPACE"),
        ]
        for src_name, src_text in (("TAIL", tail), ("FULL", cleaned)):
            for pat, label in coord_patterns:
                try:
                    matches = list(re.finditer(pat, src_text, re.UNICODE))
                    if not matches:
                        continue
                    last_match = matches[-1]
                    g1 = last_match.group(1)
                    g2 = (last_match.group(2)
                          if last_match.re.groups >= 2 else None)
                    if label == "BRACKET_CONCAT":
                        coords = split_concatenated_coords(g1)
                        if not coords:
                            continue
                        x_val, y_val = coords
                    else:
                        x_val = int(g1)
                        y_val = int(g2)
                    prefix = src_text[:last_match.start()].strip()
                    prefix = re.sub(r"[\[\{\(]\s*$", "", prefix).strip()

                    # ⭐ BƯỚC MỚI: Bỏ prefix chat [Quân đoàn] TênNV:
                    # VD: "[Quân đoàn] Warlord: Miêu Cương" → "Miêu Cương"
                    if ':' in prefix:
                        # Lấy phần SAU dấu ':' cuối cùng
                        prefix = prefix.rsplit(':', 1)[-1].strip()
                    # Bỏ prefix "[Quân đoàn]" nếu không có dấu ':'
                    prefix = re.sub(r'^\[[^\]]+\]\s*', '', prefix).strip()
                    # Bỏ các từ chat rác phổ biến
                    for junk in ('Quan doan', 'QUAN DOAN',
                                 'The gioi', 'THE GIOI',
                                 'Mat', 'MAT', 'To doi', 'TO DOI'):
                        if prefix.startswith(junk):
                            prefix = prefix[len(junk):].strip()

                    map_name = TMNavigation._clean_map_name_loose(prefix)
                    return {'map_name': map_name,
                            'map_norm': (normalize_map_name(map_name)
                                         if map_name else ''),
                            'x': x_val, 'y': y_val}
                except Exception:
                    pass
        extra_patterns = [
            (r"[\(\[]\s*(\d{1,4})\s*[,;\.]\s*(\d{1,4})", "OPEN_BRACKET"),
            (r"(\d{1,4})\s*[,;\.]\s*(\d{1,4})", "ANY_SEP"),
        ]
        for pat, label in extra_patterns:
            try:
                matches = list(re.finditer(pat, tail, re.UNICODE))
                if matches:
                    last = matches[-1]
                    x_val = int(last.group(1))
                    y_val = int(last.group(2))
                    prefix = tail[:last.start()].strip()
                    prefix = re.sub(r"[\[\{\(]\s*$", "", prefix).strip()
                    map_name = TMNavigation._clean_map_name_loose(prefix)
                    return {'map_name': map_name,
                            'map_norm': (normalize_map_name(map_name)
                                         if map_name else ''),
                            'x': x_val, 'y': y_val}
            except Exception:
                pass
        return None

    def _read_location_from_roi(self, frame_bgr, roi_box, label=""):
        if not OCR_AVAILABLE or not _TESSERACT_INFO['ok']:
            return None
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        roi = self._crop_roi_720p(frame_bgr, roi_box)
        if roi is None or roi.size == 0:
            return None
        methods = ["simple_scale", "yellow_green_clean",
                   "yellow_green_v2", "gray_inv"]
        for method in methods:
            gray = self._preprocess_roi_for_ocr(roi, method=method)
            if gray is None:
                continue
            ocr_results = self._ocr_multi_lang(gray)
            for ocr_text in ocr_results:
                parsed = self._parse_location_from_text(ocr_text)
                if parsed:
                    return parsed
        return None

    def _read_current_location_2line(self, frame_bgr):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None

        # ══════════════════════════════════════════════════════
        # 1. ĐỌC TÊN MAP (Chỉ dùng 1 bộ lọc Vàng mạnh nhất)
        # ══════════════════════════════════════════════════════
        name_text = ""
        name_roi = self._crop_roi_720p(frame_bgr, ROI_CURRENT_NAME_720)
        if name_roi is not None and name_roi.size > 0:
            try:
                # Lọc Vàng — nới nhẹ dải màu vì chữ trong khung đỏ tối
                hsv = cv2.cvtColor(name_roi, cv2.COLOR_BGR2HSV)
                mask_y = cv2.inRange(hsv, np.array([12, 80, 90]), np.array([45, 255, 255]))

                # Đảo ngược (chữ đen nền trắng) và phóng to.
                # KHÔNG blur/threshold: chữ cao ~10px, làm mịn sẽ dính nét
                # (vd. 'MIÊU CƯƠNG' → 'MIHONRB') khiến OCR trả rỗng.
                v_img = cv2.bitwise_not(mask_y)
                v_img = cv2.resize(v_img, None, fx=8.0, fy=8.0, interpolation=cv2.INTER_CUBIC)
                v_img = cv2.copyMakeBorder(v_img, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255)

                # ⭐ Đã đổi lại dùng tiếng Việt để bắt đúng dấu
                results = self._run_ocr(v_img, langs=('vie', 'eng'), psm_list=(7,), oem_list=(1,))
                if results:
                    raw_text = results[0][3]
                    logging.info(f"[OCR MapName] Đọc thô: '{raw_text}'")
                    
                    # ⭐ Dùng Fuzzy match để tìm Map chuẩn từ danh sách
                    matched_map = self.find_best_map_match(raw_text, ALL_MAP_NAMES, threshold=0.65)
                    
                    if matched_map:
                        name_text = normalize_map_name(matched_map)
                    else:
                        # Fallback nếu không tìm thấy trong danh sách
                        no_accent = strip_diacritics(raw_text)
                        cleaned = re.sub(r'[^A-Za-z]', '', no_accent).upper()
                        if len(cleaned) >= 3:
                            name_text = cleaned
            except Exception as e:
                logging.error(f"Lỗi OCR MapName: {e}")

        # ══════════════════════════════════════════════════════
        # 2. ĐỌC TỌA ĐỘ (Chỉ dùng 1 bộ lọc Xanh mạnh nhất)
        # ══════════════════════════════════════════════════════
        coords = None
        coord_roi = self._crop_roi_720p(frame_bgr, ROI_CURRENT_COORD_720)
        if coord_roi is not None and coord_roi.size > 0:
            try:
                hsv = cv2.cvtColor(coord_roi, cv2.COLOR_BGR2HSV)
                # Chỉ lấy màu xanh lá sáng
                mask_g = cv2.inRange(hsv, np.array([35, 100, 130]), np.array([95, 255, 255]))
                
                # ⭐ BỎ DILATE, TĂNG SCALE LÊN 10 LẦN ĐỂ NÉT CHỮ MẢNH HƠN
                v_img = cv2.resize(mask_g, None, fx=10.0, fy=10.0, interpolation=cv2.INTER_CUBIC)
                
                # Đảo ngược thành chữ đen nền trắng
                v_img = cv2.bitwise_not(v_img)
                v_img = cv2.copyMakeBorder(v_img, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)

                # ⭐ BỎ PSM 6, CHỈ DÙNG PSM 7 VÀ 8
                results = self._run_ocr(v_img, langs=('eng',), psm_list=(7, 8), oem_list=(3,), whitelist='0123456789,.()')
                if results:
                    raw_text = results[0][3]
                    logging.info(f"[OCR Coord] Đọc thô: '{raw_text}'")
                    c = extract_coords_from_text(raw_text)
                    # ⭐ Mở rộng giới hạn tọa độ lên 999
                    if c and 0 <= c[0] <= 999 and 0 <= c[1] <= 999:
                        coords = c
            except Exception as e:
                logging.error(f"Lỗi OCR Coord: {e}")

        # ══════════════════════════════════════════════════════
        # 3. FALLBACK: đọc từ dòng Chat (chữ nét nhất trên màn hình)
        # Chỉ dùng khi HUD ở góc phải đọc không ra.
        # ⚠️ Tên map lấy từ chat là toạ độ ĐÍCH đã gửi trước đó, không phải
        # vị trí hiện tại → phải ghi lại nguồn để chỗ khác không dùng nhầm
        # (bug: P2 lưu bãi train = toạ độ HUD + tên map trong chat).
        # ══════════════════════════════════════════════════════
        name_source = 'hud' if name_text else 'none'
        if not name_text or not coords:
            try:
                # Bước rẻ: 1 lần OCR xám trên dòng chat (chữ rất nét).
                chat_loc = self._quick_read_chat_location(frame_bgr)
                if not chat_loc:
                    # Bước đắt: nhiều bộ lọc × nhiều lang (chỉ khi cần).
                    chat_loc = self._read_location_from_roi(
                        frame_bgr, ROI_FIRST_CHAT_LINE_720, label="Chat")
            except Exception as e:
                chat_loc = None
                logging.debug(f"[OCR Chat fallback] Lỗi: {e}")
            if chat_loc:
                logging.info(
                    f"[OCR Chat fallback] Map='{chat_loc.get('map_name')}' "
                    f"| Toạ độ=({chat_loc.get('x')}, {chat_loc.get('y')})")
                if not name_text and chat_loc.get('map_name'):
                    name_text = chat_loc['map_name']
                    name_source = 'chat'
                if not coords and chat_loc.get('x', -1) >= 0:
                    coords = (chat_loc['x'], chat_loc['y'])

        # ══════════════════════════════════════════════════════
        # 4. TRẢ KẾT QUẢ
        # ══════════════════════════════════════════════════════
        if not name_text and not coords:
            return None

        final_name = name_text
        final_norm = normalize_map_name(name_text) if name_text else ""
        
        if not final_name and self._cached_map_name:
            final_name = self._cached_map_name
            final_norm = self._cached_map_norm or ""
            name_source = 'cache'
        if name_text:
            self._cached_map_name = name_text
            self._cached_map_norm = final_norm
            
        fx, fy = coords if coords else (-1, -1)
        
        return {'map_name': final_name, 'map_norm': final_norm,
                'x': fx, 'y': fy, 'name_source': name_source}

    def read_chat_target_location(self, emulator_id=None, frame_bgr=None):
        if frame_bgr is None and self.adb_ctrl and emulator_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emulator_id)
            except Exception:
                pass
        if frame_bgr is None:
            return None
        return self._read_location_from_roi(
            frame_bgr, ROI_FIRST_CHAT_LINE_720, label="Chat")

    def read_chat_lines_location(self, emulator_id=None, frame_bgr=None):
        """Đọc toạ độ trên các dòng chat đang hiện — dòng MỚI NHẤT trước.

        Chat xếp dòng cũ ở trên, mới ở dưới; dòng trên cùng thường là tin
        cũ (vào nhóm, chat khác) nên đọc riêng ROI dòng đầu dễ lấy nhầm.
        Dò lần lượt từ dòng dưới lên, trả list dict đọc được.
        """
        if frame_bgr is None and self.adb_ctrl and emulator_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emulator_id)
            except Exception:
                pass
        if frame_bgr is None:
            return []
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return []
        out = []
        for roi in reversed(ROI_CHAT_LINE_STACK_720):
            info = self._read_location_from_roi(frame_bgr, roi, label="Chat")
            if info and info.get('x', -1) >= 0 and info.get('y', -1) >= 0:
                out.append(info)
        return out

    def read_current_location(self, frame_bgr):
        return self._read_current_location_2line(frame_bgr)

    def wait_for_arrival_at_target_location(
            self, target_location, emulator_id=None,
            poll_interval=PHASE_4_ARRIVAL_POLL_INTERVAL,
            max_wait=PHASE_4_ARRIVAL_MAX_WAIT,
            post_match_wait=PHASE_4_ARRIVAL_POST_MATCH_WAIT,
            event_pump=None, on_tick=None):
        if not target_location:
            return {'status': 'SKIPPED', 'reason': 'NO_TARGET',
                    'matched': False, 'target_location': None,
                    'last_current_location': None,
                    'elapsed': 0.0, 'attempts': 0}
        tmn = target_location.get('map_norm', '')
        tx = target_location['x']
        ty = target_location['y']
        self._cached_map_name = None
        self._cached_map_norm = None
        start_time = time.time()
        attempt_count = 0
        last_current = None
        is_matched = False
        # ⭐ Theo dõi "đứng yên" — 2 poll liên tiếp cùng tọa độ → ARRIVED
        last_stuck_coord = None       # Tọa độ poll trước
        stuck_count = 0               # Đếm số poll liên tiếp cùng tọa độ
        STUCK_COUNT_THRESHOLD = 2     # = 2 → poll 3 cùng tọa độ → ARRIVED
        STUCK_TIMEOUT = 30.0          # Fallback: 30s không đổi → thoát (dự phòng)
        stuck_start_time = time.time()
        while time.time() - start_time < max_wait:
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4_ARRIVAL'}
            # ⭐ v23.42: Thoát ngay khi bị P6 HIJACK (Trọng Thương)
            if is_hijacked():
                logging.info(
                    "[Arrival] ⚡ Bị HIJACK — thoát chờ arrival")
                return {'status': 'HIJACKED', 'phase': 'PHASE_4_ARRIVAL'}
            attempt_count += 1
            frame_bgr = None
            if self.adb_ctrl and emulator_id:
                try:
                    frame_bgr = self.adb_ctrl.screencap(emulator_id)
                except Exception:
                    pass
            cur = self.read_current_location(frame_bgr)
            last_current = cur

            # ⭐ CHECK ĐỨNG YÊN — chỉ đếm khi MAP đã khớp target
            # (an toàn: nhân vật đứng yên ở map khác không bị coi là đến đích)
            if cur:
                cur_coord = (cur.get('x'), cur.get('y'))
                cur_map_ok = (map_names_match(cur.get('map_norm', ''), tmn) if tmn else True)

                if last_stuck_coord is not None:
                    dx_stuck = abs(cur_coord[0] - last_stuck_coord[0])
                    dy_stuck = abs(cur_coord[1] - last_stuck_coord[1])
                    # ⭐ Cho phép sai số 2px (tránh OCR nhảy số lắt nhắt)
                    if dx_stuck <= 2 and dy_stuck <= 2:
                        stuck_count += 1
                        stuck_duration = time.time() - stuck_start_time
                        
                        # ⭐ Đứng yên nhưng phải đúng Map mới tính là đến nơi
                        if stuck_count >= STUCK_COUNT_THRESHOLD and cur_map_ok:
                            logging.warning(
                                f"[Arrival] ⚠️ Đứng yên {stuck_count + 1} poll liên tiếp "
                                f"tại {cur_coord} → coi như đã đến đích")
                            return {'status': 'STUCK', 'elapsed': time.time() - start_time,
                                    'attempts': attempt_count, 'target_location': target_location,
                                    'last_current_location': last_current, 'stuck_coord': cur_coord,
                                    'stuck_duration': stuck_duration, 'stuck_count': stuck_count, 'matched': False}
                                    
                        if stuck_duration >= STUCK_TIMEOUT:
                            logging.warning(
                                f"[Arrival] ⚠️ Đứng yên > {STUCK_TIMEOUT}s tại {cur_coord} → thoát sớm")
                            return {'status': 'STUCK', 'elapsed': time.time() - start_time,
                                    'attempts': attempt_count, 'target_location': target_location,
                                    'last_current_location': last_current, 'stuck_coord': cur_coord,
                                    'stuck_duration': stuck_duration, 'stuck_count': stuck_count, 'matched': False}
                    else:
                        last_stuck_coord = cur_coord
                        stuck_count = 0
                        stuck_start_time = time.time()
                else:
                    last_stuck_coord = cur_coord
                    stuck_count = 0
                    stuck_start_time = time.time()
            else:
                # cur=None (OCR fail) → reset để tránh false-positive
                last_stuck_coord = None
                stuck_count = 0
                stuck_start_time = time.time()

            if cur:
                map_ok = (map_names_match(cur.get('map_norm', ''), tmn)
                          if tmn else True)
                cur_x, cur_y = cur['x'], cur['y']
                if map_ok and (cur_x != tx or cur_y != ty):
                    sub_x, sub_y = try_digit_substitutions(
                        (cur_x, cur_y), tx, ty)
                    if (sub_x, sub_y) != (cur_x, cur_y):
                        cur_x, cur_y = sub_x, sub_y
                        cur['x'] = cur_x
                        cur['y'] = cur_y
                dx = cur_x - tx
                dy = cur_y - ty
                coord_ok = (abs(dx) <= COORD_TOLERANCE
                            and abs(dy) <= COORD_TOLERANCE)
                # ⭐ STRICT MATCH — chỉ match khi lệch ≤ COORD_TOLERANCE
                # Bỏ loose fallback 40px để đảm bảo nhân vật ở ĐÚNG vị trí
                is_matched = map_ok and coord_ok
                # ⚠️ Fallback rất hẹp: chỉ nhân nhượng khi map khớp + lệch ≤ 2px
                # (để bù sai số làm tròn khi OCR đọc số)
                if not is_matched and map_ok:
                    loose_ok = (abs(dx) <= 2 and abs(dy) <= 2)
                    if loose_ok:
                        logging.info(
                            f"[Arrival] ⚠️ Map khớp, coord lệch ({dx:+d},{dy:+d}) "
                            f"nhưng ≤2px → coi như ARRIVED (sai số làm tròn)")
                        is_matched = True
                # ⭐ v24.5: Hạ xuống DEBUG — chống spam log khi nhiều acc
                # ⭐ Đổi từ DEBUG sang INFO để bạn thấy nó đang đọc tọa độ
                logging.info(
                    f"[Arrival] Poll #{attempt_count}: "
                    f"cur='{cur.get('map_name')}' ({cur_x},{cur_y}) | "
                    f"target='{tmn}' ({tx},{ty}) | "
                    f"dx={dx:+d} dy={dy:+d} | "
                    f"map_ok={map_ok} coord_ok={coord_ok} → matched={is_matched}")
            else:
                is_matched = False
                logging.debug(
                    f"[Arrival] Poll #{attempt_count}: "
                    f"cur=None (OCR fail) → matched=False")
            elapsed = time.time() - start_time
            if on_tick:
                try:
                    on_tick(attempt_count, elapsed, cur, is_matched)
                except Exception:
                    pass
            if is_matched:
                break
            self._sleep_with_event_pump(poll_interval, event_pump)
        if not is_matched:
            return {'status': 'TIMEOUT',
                    'elapsed': time.time() - start_time,
                    'attempts': attempt_count,
                    'target_location': target_location,
                    'last_current_location': last_current,
                    'matched': False}
        if post_match_wait > 0:
            self._sleep_with_event_pump(post_match_wait, event_pump)
        return {'status': 'ARRIVED',
                'elapsed': time.time() - start_time,
                'attempts': attempt_count,
                'target_location': target_location,
                'last_current_location': last_current,
                'matched': True}
