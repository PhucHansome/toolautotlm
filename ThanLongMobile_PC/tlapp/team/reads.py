"""Đọc vị trí chat và ví vàng từ ảnh chụp.

Tên nhân vật lấy thẳng từ tiêu đề cửa sổ game (xem
``pc_controller.char_name_from_hwnd``) — không OCR nữa.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMReads:
    def _quick_read_chat_location(self, frame_bgr):
        """Đọc Map + toạ độ từ dòng chat chỉ với 1 lần OCR (giá rẻ).

        Dùng làm fallback nhanh cho `_read_location_from_roi` (vốn thử
        4 bộ lọc × nhiều lang).
        """
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        roi = self._crop_roi_720p(frame_bgr, ROI_FIRST_CHAT_LINE_720)
        if roi is None or roi.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            big = cv2.resize(gray, None, fx=4.0, fy=4.0,
                             interpolation=cv2.INTER_CUBIC)
            big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                     cv2.BORDER_CONSTANT, value=0)
            txt = pytesseract.image_to_string(
                big, lang='vie', config='--psm 7 --oem 1').strip()
        except Exception:
            return None
        if not txt:
            return None
        return self._parse_location_from_text(txt)

    @staticmethod
    def _detect_bar_width(roi_bgr, hsv_ranges):
        if roi_bgr is None or roi_bgr.size == 0:
            return 0
        hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
        mask = None
        for low, high in hsv_ranges:
            m = cv2.inRange(hsv, low, high)
            mask = m if mask is None else cv2.bitwise_or(mask, m)
        if mask is None:
            return roi_bgr.shape[1]
        h, w = mask.shape[:2]
        col_sums = mask.sum(axis=0)
        threshold = h * 0.15
        cols = np.where(col_sums >= threshold)[0]
        if len(cols) == 0:
            return w
        return int(cols[-1]) + 1

    CHAR_HP_FULL_RATIO = 0.885

    CHAR_MP_FULL_RATIO = 0.74

    _MONEY_TPL_CACHE = None

    @classmethod
    def _money_templates(cls):
        if cls._MONEY_TPL_CACHE is None:
            cache = {}
            for ch, rows in MONEY_DIGIT_PATTERNS.items():
                cache[ch] = np.array(
                    [[1 if c == '1' else 0 for c in row] for row in rows],
                    dtype=np.uint8)
            cls._MONEY_TPL_CACHE = cache
        return cls._MONEY_TPL_CACHE

    @staticmethod
    def _glyph_distance(a, b):
        """XOR/union nhỏ nhất khi lệch ±1 px (đủ cho font bitmap 11 px)."""
        height = max(a.shape[0], b.shape[0]) + 4
        width = max(a.shape[1], b.shape[1]) + 4
        canvas_a = np.zeros((height, width), np.uint8)
        canvas_a[2:2 + a.shape[0], 2:2 + a.shape[1]] = a
        best = 9.9
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                y0, x0 = 2 + dy, 2 + dx
                if (y0 < 0 or x0 < 0
                        or y0 + b.shape[0] > height
                        or x0 + b.shape[1] > width):
                    continue
                canvas_b = np.zeros((height, width), np.uint8)
                canvas_b[y0:y0 + b.shape[0], x0:x0 + b.shape[1]] = b
                xor = np.logical_xor(canvas_a, canvas_b).sum()
                union = np.logical_or(canvas_a, canvas_b).sum()
                if union:
                    best = min(best, xor / union)
        return best

    @classmethod
    def _match_money_digit(cls, glyph):
        """Bitmap digit → ký tự; None nếu mơ hồ (2 ứng viên sát nhau)."""
        scores = sorted(
            ((cls._glyph_distance(glyph, tpl), ch)
             for ch, tpl in cls._money_templates().items()),
            key=lambda pair: pair[0])
        best_score, best_ch = scores[0]
        if best_score > 0.50:
            return None
        # Khớp rất sát → nhận luôn, không cần margin (frame render hơi lệch).
        if best_score <= 0.18:
            return best_ch
        if len(scores) > 1 and scores[1][0] - best_score < 0.02:
            return None
        return best_ch

    def _read_wallet_vang(self, frame_bgr):
        """
        Chỉ đọc ô VÀNG ở footer panel bán (bỏ qua bạc/đồng).
        Glyph lấy từ mask trắng (bỏ icon màu), rồi khớp font bitmap.
        """
        roi = self._crop_roi_720p(frame_bgr, ROI_MONEY_WALLET_720)
        if roi is None or roi.size == 0:
            return None
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # Xác nhận footer ví đang hiện: phải thấy icon vàng cạnh số vàng.
        # Không có icon → panel bán chưa mở (vùng này có thể chứa chữ HUD
        # khác) → bỏ qua, tránh đọc nhầm.
        y0 = ROI_MONEY_GOLD_ICON_720[1] - ROI_MONEY_WALLET_720[1]
        y1 = ROI_MONEY_GOLD_ICON_720[3] - ROI_MONEY_WALLET_720[1]
        x0 = ROI_MONEY_GOLD_ICON_720[0] - ROI_MONEY_WALLET_720[0]
        x1 = ROI_MONEY_GOLD_ICON_720[2] - ROI_MONEY_WALLET_720[0]
        icon_hsv = hsv[y0:y1, x0:x1]
        icon_mask = ((icon_hsv[:, :, 0] >= 15) & (icon_hsv[:, :, 0] <= 40)
                     & (icon_hsv[:, :, 1] >= 120)
                     & (icon_hsv[:, :, 2] >= 120))
        if int(icon_mask.sum()) < MONEY_GOLD_ICON_MIN:
            return None
        white = ((gray >= 205) & (hsv[:, :, 1] <= 45)).astype(np.uint8)
        count, _, stats, _ = cv2.connectedComponentsWithStats(white, 8)
        x_off = ROI_MONEY_WALLET_720[0]
        glyphs = []
        for i in range(1, count):
            x, y, w, h, area = stats[i]
            if area < 6 or not (8 <= h <= 15) or not (2 <= w <= 11):
                continue
            right = x_off + x + w
            _, binary = cv2.threshold(gray[y:y + h, x:x + w], 0, 255,
                                      cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            ch = self._match_money_digit((binary > 0).astype(np.uint8))
            if ch is None:
                # Thử thêm bitmap mask trắng (font trên nền sáng/tối khác).
                ch = self._match_money_digit(
                    white[y:y + h, x:x + w].copy())
            glyphs.append((x, w, right, ch))
        # Số canh phải sát icon → mỗi glyph về ô có biên gần nó nhất;
        # chỉ xử lý ô VÀNG (index 0).
        mine = [g for g in glyphs
                if min(range(len(MONEY_FIELD_RIGHT)),
                       key=lambda k: abs(MONEY_FIELD_RIGHT[k] - g[2])) == 0]
        if not mine or abs(MONEY_FIELD_RIGHT[0]
                           - max(g[2] for g in mine)) > 8:
            self._save_debug_image("debug_money_wallet.png", roi)
            return None
        mine.sort()
        # Chỉ lấy dải glyph LIÊN TIẾP sát biên (bỏ mảnh icon lọt vào).
        run = [mine[-1]]
        for item in reversed(mine[:-1]):
            if run[0][0] - (item[0] + item[1]) <= MONEY_GLYPH_MAX_GAP:
                run.insert(0, item)
            else:
                break
        text = ''
        for _, _, _, ch in run:
            if ch is None:
                self._save_debug_image("debug_money_wallet.png", roi)
                logging.warning("[Money] ⚠️ Glyph ô vàng không nhận dạng được")
                return None
            text += ch
        if len(text) > 6:
            return None
        vang = int(text)
        if vang > MONEY_MAX_VANG:
            logging.warning(f"[Money] ⚠️ Vàng đọc sai ({vang}) — bỏ qua")
            return None
        return vang

    def read_money(self, frame_bgr=None, emu_id=None, quiet=False):
        """
        Số VÀNG trong ví (chỉ đọc ô vàng, bỏ qua bạc/đồng).
        Panel "Bỏ Lương" phải đang mở (P4 mở panel này trước khi đọc mốc
        before và giữ nguyên tới khi đọc xong after).
        quiet=True: không ghi log (dùng khi đọc liên tục trong lúc bán).
        """
        if frame_bgr is None and self.adb_ctrl:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception:
                pass
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        vang = self._read_wallet_vang(frame_bgr)
        if vang is None:
            return None
        if not quiet:
            logging.info(f"[Money] 💰 Vàng: {vang:,}")
        return vang

    def read_gold_with_retry(self, emu_id, tries=3, interval=1.5):
        """
        ⭐ v24.27: Đọc vàng với {tries} lần thử × {interval}s.
        Dùng cho CẢ 'before' (cycle đầu) lẫn 'after' (mọi cycle).

        Returns:
            int >= 0 : đọc thành công (0 hợp lệ)
            None     : fail cả {tries} lần
        """
        for i in range(tries):
            if is_global_stop():
                return None
            try:
                frame = None
                if self.adb_ctrl:
                    frame = self.adb_ctrl.screencap(
                        emu_id, force_refresh=True)
                if frame is not None:
                    gold = self.read_money(frame_bgr=frame)
                    if gold is not None:
                        logging.info(
                            f"[Money] ✅ Đọc ví lần {i+1}/{tries}: "
                            f"{format_money(gold)}")
                        return gold
            except Exception as e:
                logging.warning(f"[Money] Lỗi đọc lần {i+1}: {e}")
            if i < tries - 1:
                time.sleep(interval)
        logging.warning(
            f"[Money] ❌ Không đọc được ví sau {tries} lần thử")
        return None
