"""Kernel dùng chung của TeamManager: khởi tạo, sleep có bơm event,
click/chat primitive, tiền xử lý ảnh OCR.

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMCore:
    def __init__(self, adb_ctrl=None, hwnd=None):
        self.adb_ctrl = adb_ctrl
        self.hwnd = hwnd
        self._cached_map_name = None
        self._cached_map_norm = None
        self._debug_folder_checked = False

    def _target_devices(self, emulator_id=None):
        """⭐ v27.x: BẮT BUỘC phải có emulator_id — KHÔNG fallback tap all.
        Tránh bug "tap all 12 acc" nếu ai quên pass emu_id.
        Cũng bỏ get_devices() để giảm adb.exe spawn.
        """
        if not self.adb_ctrl:
            return []
        if not emulator_id:
            logging.warning(
                "[_target_devices] emulator_id=None — không tap (safety)")
            return []
        return [emulator_id]

    def _tap_at_720p(self, cx, cy, client_mode='LDPLAYER',
                     emulator_id=None, hold_duration=0.06,
                     ignore_hijack=False):
        # ⭐ v23.35: Chặn tap khi bị hijack (Phase 6 hồi sinh → bypass)
        if not ignore_hijack and is_hijacked():
            logging.debug(f"[Hijack] Bỏ qua tap ({cx},{cy}) — đang HIJACKED")
            return False
        if client_mode == 'LDPLAYER' and self.adb_ctrl:
            for device_id in self._target_devices(emulator_id):
                self.adb_ctrl.tap_720p(device_id, cx, cy)
            return True
        if client_mode == 'PC_OFFICIAL':
            try:
                from pc_controller import controller_for_hwnd
                ctrl = controller_for_hwnd(self.hwnd)
                return ctrl.click_720(cx, cy, hold=hold_duration)
            except Exception as e:
                logging.error(f"[TeamManager] Lỗi PC click: {e}")
        return False

    def _drag_at_720p(self, x1, y1, x2, y2, client_mode='LDPLAYER',
                      emulator_id=None, duration=0.25, ignore_hijack=False):
        """Kéo ngầm 720p (danh sách cuộn kiểu touch — Unity bỏ con lăn)."""
        if not ignore_hijack and is_hijacked():
            logging.debug(
                f"[Hijack] Bỏ qua drag ({x1},{y1})->({x2},{y2})")
            return False
        if client_mode == 'LDPLAYER' and self.adb_ctrl:
            for device_id in self._target_devices(emulator_id):
                self.adb_ctrl.swipe_720p(device_id, x1, y1, x2, y2,
                                         duration=duration)
            return True
        if client_mode == 'PC_OFFICIAL':
            try:
                from pc_controller import controller_for_hwnd
                ctrl = controller_for_hwnd(self.hwnd)
                return ctrl.drag_720(x1, y1, x2, y2)
            except Exception as e:
                logging.error(f"[TeamManager] Lỗi PC drag: {e}")
        return False

    @staticmethod
    def _wait(seconds, label=""):
        # ⭐ Hạ INFO → DEBUG: chỉ hiện khi cần debug chi tiết
        logging.debug(f"⏳ [Chờ] {seconds}s {label}".rstrip())
        # ✅ Dùng sleep có check global stop
        TMCore._sleep_with_event_pump(seconds, None)

    @staticmethod
    def _sleep_with_event_pump(seconds, event_pump=None, step=0.05,
                                jitter_mode='symmetric'):
        """
        Sleep — check global stop + hijack + jitter.

        ⭐ v24.28: Hỗ trợ 4 chế độ jitter:
            'symmetric' (mặc định) → ±35%     (VD: 4.0s → 2.6–5.4s)
            'upper'                → 0%/+35%  (VD: 4.0s → 4.0–5.4s)
            'lower'                → -35%/0%  (VD: 4.0s → 2.6–4.0s)
            'none'                 → 0%       (chính xác)
        """
        if seconds <= 0:
            return

        # ⭐ v24.23 → v24.28: Human jitter với mode bất đối xứng
        try:
            from config import HUMAN_JITTER_ENABLED, HUMAN_JITTER_PCT
            if HUMAN_JITTER_ENABLED and jitter_mode != 'none':
                import random as _rand
                jitter = seconds * HUMAN_JITTER_PCT
                if jitter_mode == 'upper':
                    # Chỉ tăng: [seconds, seconds + jitter]
                    seconds = _rand.uniform(seconds, seconds + jitter)
                elif jitter_mode == 'lower':
                    # Chỉ giảm: [seconds - jitter, seconds]
                    seconds = _rand.uniform(seconds - jitter, seconds)
                else:
                    # symmetric (mặc định): ± jitter
                    seconds = _rand.uniform(seconds - jitter,
                                            seconds + jitter)
                if seconds < 0:
                    seconds = 0
        except Exception:
            pass

        end_time = time.time() + seconds
        while time.time() < end_time:
            if is_global_stop():
                return
            if is_hijacked():
                return
                
            # ⭐ FIX: Xử lý tạm dừng (bù thời gian)
            if event_pump is not None:
                try:
                    is_paused = event_pump()
                    if is_paused is True:
                        time.sleep(0.5)
                        end_time += 0.5
                        continue
                except Exception:
                    pass
                    
            rem = end_time - time.time()
            if rem <= 0:
                break
            time.sleep(min(step, rem))

    @staticmethod
    def _sleep_p6_only(seconds, step=0.05):
        """Sleep CHỈ check stop — dùng cho 13 bước hồi sinh P6."""
        if seconds <= 0:
            return
        end_time = time.time() + seconds
        while time.time() < end_time:
            if is_global_stop():
                return
            rem = end_time - time.time()
            if rem <= 0:
                break
            time.sleep(min(step, rem))

    @staticmethod
    def _normalize_to_720p(frame_bgr):
        if (frame_bgr is None or not isinstance(frame_bgr, np.ndarray)
                or frame_bgr.size == 0):
            return None
        if frame_bgr.ndim == 2:
            frame_bgr = cv2.cvtColor(frame_bgr, cv2.COLOR_GRAY2BGR)
        elif frame_bgr.shape[2] == 4:
            frame_bgr = cv2.cvtColor(frame_bgr, cv2.COLOR_BGRA2BGR)
        if frame_bgr.shape[1] != 1280 or frame_bgr.shape[0] != 720:
            frame_bgr = cv2.resize(frame_bgr, (1280, 720),
                                   interpolation=cv2.INTER_LINEAR)
        return frame_bgr

    def _ensure_debug_dir(self):
        if not LOCATION_SAVE_DEBUG:
            return None
        try:
            os.makedirs(LOCATION_DEBUG_DIR, exist_ok=True)
            return LOCATION_DEBUG_DIR
        except Exception as e:
            logging.error(f"[Debug] Lỗi makedirs: {e}")
            return None

    def _save_debug_image(self, filename, image):
        if not LOCATION_SAVE_DEBUG or image is None:
            return
        try:
            debug_dir = self._ensure_debug_dir()
            if debug_dir is None:
                return
            full_path = os.path.join(debug_dir, filename)
            ok, err = imwrite_unicode(full_path, image)
            if not ok:
                logging.warning(f"[Debug] ❌ Lỗi '{filename}': {err}")
        except Exception as e:
            logging.error(f"[Debug] Lỗi khi lưu '{filename}': {e}")

    @staticmethod
    def _cleanup_debug_screenshots():
        if not LOCATION_SAVE_DEBUG:
            return 0
        try:
            if not os.path.isdir(LOCATION_DEBUG_DIR):
                return 0
            files = glob.glob(os.path.join(LOCATION_DEBUG_DIR, "debug_*.png"))
            deleted = 0
            for f in files:
                if os.path.basename(f) == "debug_money_wallet.png":
                    continue   # giữ lại ảnh ROI ví để hậu kiểm
                try:
                    os.remove(f)
                    deleted += 1
                except Exception:
                    pass
            return deleted
        except Exception:
            return 0

    def _resolve_coord(self, element_key, resolution_mode='720P',
                       candidate_coord=None):
        element = UI_ELEMENTS[element_key]
        use_1080 = (str(resolution_mode).upper() != '720P'
                    and element["coord_1080"] is not None)
        base_coord = (element["coord_1080"] if use_1080
                      else element["coord_720"])
        radius = element.get("radius")
        bounds = ((base_coord[0] - radius, base_coord[1] - radius,
                   base_coord[0] + radius, base_coord[1] + radius)
                  if radius else element["bounds"])
        if candidate_coord is not None and bounds is not None:
            cx, cy = candidate_coord
            x1, y1, x2, y2 = bounds
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                base_coord = (cx, cy)
        return base_coord

    def _click_element(self, element_key, client_mode='LDPLAYER',
                       emulator_id=None):
        cx, cy = self._resolve_coord(element_key)
        # ⭐ Hạ INFO → DEBUG: không spam log khi click trong cùng 1 Phase
        logging.debug(f"[TeamManager] 👉 Click "
                      f"{UI_ELEMENTS[element_key]['label']} tại ({cx}, {cy})")
        self._tap_at_720p(cx, cy, client_mode, emulator_id)
        return cx, cy

    def _type_text(self, text, client_mode='LDPLAYER', emulator_id=None):
        if client_mode == 'LDPLAYER' and self.adb_ctrl:
            payload = text.replace(" ", "%s")
            for device_id in self._target_devices(emulator_id):
                self.adb_ctrl.run_cmd(
                    ["-s", device_id, "shell", "input", "text", payload])
            return True
        if client_mode == 'PC_OFFICIAL':
            try:
                from pc_controller import controller_for_hwnd
                ctrl = controller_for_hwnd(self.hwnd)
                return ctrl.type_text(text)
            except Exception as e:
                logging.error(f"[TeamManager] Lỗi PC gõ chữ: {e}")
        return False

    def chat_popup_open(self):
        """True/False = popup chat đang mở/đóng; None = không rõ (LD/no frame)."""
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

        def _mean(y0, y1, x0, x1):
            roi = frame[int(y0 * sy):int(y1 * sy), int(x0 * sx):int(x1 * sx)]
            if roi.size == 0:
                return (0.0, 0.0, 0.0)
            return tuple(float(v) for v in roi.reshape(-1, 3).mean(axis=0))

        # Thanh tab đỏ "Toàn bộ" của popup: BGR ~ (44,50,182)
        b, g, r = _mean(134, 160, 25, 200)
        if r > 130 and (r - g) > 80 and (r - b) > 80:
            return True
        # Nút "Gửi tin nhắn" màu cam: BGR ~ (90,144,177). Nền hồng Hoàng
        # Long Phủ ~ (225,118,235) có g < b nên phải chặn thêm điều kiện
        # g-b và b để không báo nhầm "popup đang mở" khi popup đã đóng.
        b, g, r = _mean(505, 535, 335, 415)
        if r > 150 and (r - g) > 30 and (g - b) > 25 and b < 130:
            return True
        return False

    def ensure_chat_popup_closed(self, client_mode='LDPLAYER', emu_id=None,
                                 tries=2):
        """Đóng popup chat nếu đang mở để chuỗi click 3 chấm chạy đúng."""
        if client_mode != 'PC_OFFICIAL':
            return True
        for _ in range(max(1, tries)):
            state = self.chat_popup_open()
            if state is not True:
                return True
            logging.info("[PC] Popup chat đang mở — đóng lại trước khi thao tác")
            self._tap_at_720p(*COORD_BTN_CHAT_CLOSE_POPUP_CHAT_720,
                              client_mode, emu_id)
            time.sleep(0.8)
        return self.chat_popup_open() is not True

    def _adb_send_ctrl_combo(self, emu_id, keycode):
        """Gửi Ctrl+<keycode> qua ADB input keycombination (Android 7+)."""
        if not self.adb_ctrl:
            return False
        try:
            self.adb_ctrl.run_cmd([
                "-s", emu_id, "shell", "input", "keycombination",
                "113", str(keycode)   # 113 = KEYCODE_CTRL_LEFT
            ])
            return True
        except Exception as e:
            logging.debug(f"[ADB] Ctrl+{keycode} lỗi: {e}")
            return False

    def select_all_and_copy(self, emu_id, wait_after=1.0, retries=3):
        """
        Ctrl+A → Ctrl+C → đọc host clipboard.
        LDPlayer phải bật "Shared Clipboard" trong Settings.
        Trả về text đọc được hoặc None nếu fail.

        ⭐ FIX v28.x: Dùng acquire(timeout=30) thay vì with lock
        → 1 acc lag không làm treo 11 acc còn lại.
        """
        if not _clipboard_lock.acquire(timeout=30.0):
            logging.error(
                f"[Clipboard] ⏱️ {emu_id} chờ lock > 30s "
                f"(acc khác đang treo?) — bỏ qua")
            return None
        try:
            KEYCODE_A = 29
            KEYCODE_C = 31

            # ── PC_OFFICIAL: click ô chat (game tự bôi đen) → Ctrl+C ngầm ──
            # Lưu ý: bản PC luôn có adapter (self.hwnd khác None), nên điều
            # kiện `adb_ctrl is None` cũ không bao giờ đúng → rơi vào nhánh
            # ADB và gửi 'A','C' trần (game nhận thành 2 phím bấm).
            pc_ctrl = None
            is_pc = bool(self.hwnd)
            if is_pc:
                try:
                    from pc_controller import controller_for_hwnd
                    pc_ctrl = controller_for_hwnd(self.hwnd)
                except Exception as e:
                    logging.warning(f"[PC] Không lấy được controller: {e}")
                    pc_ctrl = None
                    is_pc = False

            def _send_ctrl(key):
                """key: 'a' | 'c'."""
                if is_pc and pc_ctrl is not None:
                    vk = ord(key.upper())
                    # Ctrl giả bằng hook Frida + PostMessage: không cần
                    # foreground, không đụng chuột (đã đo live: copy đúng
                    # '@GOTO_86_243_143' khi cửa sổ game không focus).
                    return bool(pc_ctrl.ctrl_combo(vk))
                return self._adb_send_ctrl_combo(
                    emu_id, KEYCODE_A if key == 'a' else KEYCODE_C)

            # 1. Chỉ clear HOST clipboard (không đụng Android)
            # → Nếu Ctrl+C fail, host vẫn rỗng → verify fail chính xác
            try:
                import pyperclip
                pyperclip.copy("")
            except Exception:
                pass

            if is_pc and pc_ctrl is not None:
                if self.chat_popup_open() is False:
                    logging.warning(
                        "[PC] Popup chat chưa mở — không có gì để Ctrl+C")
                    return None
                # Click vào ô chat = game tự bôi đen toàn bộ text trong ô
                # → không cần Ctrl+A, chỉ Ctrl+C.
                # Click và Ctrl đều chạy ngầm → KHÔNG đưa cửa sổ lên trước
                # (tuyệt đối không cướp focus khi người dùng alt-tab).
                pc_ctrl.click_720(*COORD_BTN_CHAT_INPUT_720)
                time.sleep(0.35)
                if not _send_ctrl('c'):
                    return None
            else:
                # 2. Ctrl+A chọn text ô chat (đã có @GOTO từ auto-fill)
                if not _send_ctrl('a'):
                    return None
                time.sleep(0.15)
                # 3. Ctrl+C copy ô chat
                if not _send_ctrl('c'):
                    return None

            if is_pc:
                # PC: clipboard là clipboard Windows thật — đọc ngay + retry
                for attempt in range(max(1, int(retries))):
                    time.sleep(0.25 if attempt == 0 else 0.35)
                    try:
                        import pyperclip
                        text = pyperclip.paste()
                    except ImportError:
                        logging.warning(
                            "[Clipboard] pyperclip chưa cài — pip install pyperclip")
                        return None
                    except Exception as e:
                        logging.debug(f"[Clipboard] Lỗi đọc: {e}")
                        text = ""
                    if text:
                        return str(text).strip()
                    logging.debug("[Clipboard] PC: rỗng — thử lại")
                    if pc_ctrl is not None:
                        # Click lại ô chat để bôi đen lại → Ctrl+C
                        pc_ctrl.click_720(*COORD_BTN_CHAT_INPUT_720)
                        time.sleep(0.20)
                        _send_ctrl('c')
                return None

            # 4. Chờ LDPlayer sync Android → Host
            # ⭐ Giãn delay khi nhiều acc (≥8) — tránh false fail do sync chậm
            try:
                _n_acc = 1
                from team_manager import get_current_emu
                # Đọc n_acc từ config nếu có
                _n_acc = getattr(self, '_running_acc_count', 1) or 1
            except Exception:
                _n_acc = 1
            _sync_extra = 0.2 if _n_acc <= 5 else (0.4 if _n_acc <= 7 else 0.6)
            time.sleep(wait_after + _sync_extra)

            # 5. Đọc host clipboard (retry 1 lần nếu rỗng)
            for _attempt in (1, 2):
                try:
                    text = pyperclip.paste()
                    if text:
                        return str(text).strip()
                    if _attempt == 1:
                        # Retry: Ctrl+A/C lại
                        logging.debug(
                            "[Clipboard] Lần 1 rỗng — retry Ctrl+A/C")
                        self._adb_send_ctrl_combo(emu_id, KEYCODE_A)
                        time.sleep(0.15)
                        self._adb_send_ctrl_combo(emu_id, KEYCODE_C)
                        time.sleep(wait_after + 0.3)
                except ImportError:
                    logging.warning(
                        "[Clipboard] pyperclip chưa cài — pip install pyperclip")
                    return None
                except Exception as e:
                    logging.debug(f"[Clipboard] Lỗi đọc: {e}")
            return None
        finally:
            _clipboard_lock.release()

    @staticmethod
    def _preprocess_name_v21(roi_bgr, upscale=6.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
            gray = clahe.apply(gray)
            gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            _, binary = cv2.threshold(
                gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
            binary = cv2.copyMakeBorder(binary, 20, 20, 20, 20,
                                        cv2.BORDER_CONSTANT, value=255)
            return binary
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_green_channel(roi_bgr, upscale=5.0, extra_threshold=None):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            green = roi_bgr[:, :, 1]
            green = cv2.resize(green, None, fx=upscale, fy=upscale,
                               interpolation=cv2.INTER_CUBIC)
            if extra_threshold is None:
                _, binary = cv2.threshold(green, 0, 255, cv2.THRESH_BINARY)
            else:
                _, binary = cv2.threshold(green, extra_threshold, 255,
                                           cv2.THRESH_BINARY)
            binary = cv2.bitwise_not(binary)
            binary = cv2.copyMakeBorder(binary, 20, 20, 20, 20,
                                        cv2.BORDER_CONSTANT, value=255)
            return binary
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_hsv_green(roi_bgr, upscale=5.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
            hue, sat, val = cv2.split(hsv)
            mask_green = cv2.inRange(hue, 35, 95)
            mask_green = cv2.bitwise_and(mask_green,
                                          (sat > 80).astype(np.uint8) * 255)
            mask_green = cv2.bitwise_and(mask_green,
                                          (val > 100).astype(np.uint8) * 255)
            out = cv2.bitwise_not(mask_green)
            out = cv2.resize(out, None, fx=upscale, fy=upscale,
                             interpolation=cv2.INTER_CUBIC)
            out = cv2.copyMakeBorder(out, 20, 20, 20, 20,
                                     cv2.BORDER_CONSTANT, value=255)
            return out
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_simple(roi_bgr, upscale=5.0, thresh=140):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_LANCZOS4)
            _, binary = cv2.threshold(gray, thresh, 255, cv2.THRESH_BINARY_INV)
            binary = cv2.copyMakeBorder(binary, 20, 20, 20, 20,
                                        cv2.BORDER_CONSTANT, value=255)
            return binary
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_gray_raw(roi_bgr, upscale=5.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            gray = cv2.bitwise_not(gray)
            gray = cv2.copyMakeBorder(gray, 20, 20, 20, 20,
                                      cv2.BORDER_CONSTANT, value=255)
            return gray
        except Exception:
            return None

    @staticmethod
    def _preprocess_yellow_clean(roi_bgr, upscale=5.0):
        """Variant 0: Mask vàng sạch + Morphology CLOSE."""
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array([12, 90, 120]),
                                np.array([40, 255, 255]))
            k = np.ones((2, 2), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k, iterations=1)
            inv = cv2.bitwise_not(mask)
            big = cv2.resize(inv, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                       cv2.BORDER_CONSTANT, value=255)
            return big
        except Exception:
            return None

    @staticmethod
    def _preprocess_yellow_loose(roi_bgr, upscale=5.0):
        """Variant 1: Mask vàng mở rộng — bắt chữ mờ."""
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array([10, 70, 100]),
                                np.array([45, 255, 255]))
            inv = cv2.bitwise_not(mask)
            big = cv2.resize(inv, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                       cv2.BORDER_CONSTANT, value=255)
            return big
        except Exception:
            return None

    @staticmethod
    def _run_ocr(image_gray, langs, psm_list, oem_list, whitelist=None):
        """⭐ v26.x: Bọc Semaphore(2) chống đốt CPU khi 12 acc OCR đồng thời."""
        results = []
        if not OCR_AVAILABLE or not _TESSERACT_INFO['ok'] or image_gray is None:
            return results
        with _OCR_SEMAPHORE:
            for oem in oem_list:
                for lang in langs:
                    for psm in psm_list:
                        try:
                            base_cfg = f'--psm {psm} --oem {oem}'
                            if whitelist:
                                base_cfg += f' -c tessedit_char_whitelist={whitelist}'
                            t = pytesseract.image_to_string(
                                image_gray, lang=lang, config=base_cfg).strip()
                            if t:
                                results.append((lang, psm, oem, t))
                        except Exception:
                            pass
        return results

    @staticmethod
    def _crop_roi_720p(frame_bgr, roi_box):
        x1, y1, x2, y2 = roi_box
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return None
        return frame_bgr[y1:y2, x1:x2]

    def _has_skill_bar_expanded(self, frame_bgr):
        """
        ⭐ v23.43: Check skill bar mở bằng TEMPLATE MATCHING.
        - Icon skill tàng hình có trong ROI → skill bar MỞ
        - Không có → skill bar CHƯA MỞ (cần click expand)
        """
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return False

        # ── Resolve template ──
        tmpl_path = self._resolve_asset_path(TEMPLATE_PHASE3_SKILL_OPEN_PATH)
        if not os.path.exists(tmpl_path):
            logging.warning(
                f"[P3 Skill] ⚠️ Không có template: "
                f"{TEMPLATE_PHASE3_SKILL_OPEN_PATH} → "
                f"coi như skill bar CHƯA mở")
            return False

        # ── Cắt ROI ──
        x1, y1, x2, y2 = ROI_SKILL_BAR_CHECK_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return False
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return False

        # ── Match template trên ROI ──
        try:
            gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            score, center = self._match_icon(
                gray_roi, tmpl_path, PHASE_3_SKILL_MATCH_SCALES)
        except Exception as e:
            logging.warning(f"[P3 Skill] Lỗi match: {e}")
            return False

        is_open = score >= PHASE_3_SKILL_MATCH_THRESHOLD
        # ⭐ v24.12: Hạ xuống DEBUG — tránh spam khi P3 retry vô hạn
        logging.debug(
            f"[P3 Skill] score={score:.3f} "
            f"(cần>{PHASE_3_SKILL_MATCH_THRESHOLD}) "
            f"@center={center} → {'MỞ' if is_open else 'ĐÓNG'}")

        return is_open
