"""
Module Quản lý Kết nối ADB cho LDPlayer
- Tự động nhận diện đường dẫn cài đặt LDPlayer
- Chụp ảnh màn hình trực tiếp vào bộ nhớ RAM (OpenCV format) không tạo file rác trên ổ cứng
- Tương tác chạm (Tap), vuốt (Swipe), nhập văn bản và phím tắt
"""

import subprocess
import os
import time
import cv2
import numpy as np
import logging
import threading as _threading

class ADBController:
    # ⭐ Flag ẩn console khi gọi subprocess trên Windows
    # CREATE_NO_WINDOW = 0x08000000 — chỉ định nghĩa trên Windows
    _NO_WINDOW_FLAG = 0x08000000 if os.name == 'nt' else 0

    # ⭐ Cache frame — 3 thread (P4/P5/P6) dùng chung, không chụp lại
    FRAME_CACHE_TTL = 0.4   # 400ms

    # ⭐ v26.x: Semaphore chống nghẽn ADB khi 12 acc chạy đồng thời.
    # Tối đa 3 lệnh ADB (run_cmd, screencap raw/png) chạy song song.
    _ADB_SEMAPHORE = _threading.Semaphore(3)

    def __init__(self, custom_adb_path=None):
        self.adb_path = custom_adb_path or self.find_ldplayer_adb()
        logging.info(f"Khởi tạo ADB Controller với đường dẫn: {self.adb_path}")

        # ⭐ Frame cache: {device_id: (frame_bgr, timestamp)}
        self._frame_cache = {}
        self._cache_lock = _threading.Lock()

        # ⭐ Lock riêng cho từng device — tránh 3 thread cùng chụp 1 acc
        self._device_locks = {}
        self._locks_guard = _threading.Lock()

        # ⭐ Cache screen size — không cần gọi adb mỗi lần tap
        self._screen_size_cache = {}   # {device_id: (w, h)}

    def _get_device_lock(self, device_id):
        """Lấy lock riêng cho từng device."""
        with self._locks_guard:
            if device_id not in self._device_locks:
                self._device_locks[device_id] = _threading.Lock()
            return self._device_locks[device_id]

    def find_ldplayer_adb(self):
        """Tự động quét các thư mục cài đặt mặc định của LDPlayer 14 / 9 / 4 trên các ổ đĩa"""
        import shutil
        possible_paths = [
            "D:/LDPlayer/LDPlayer14/adb.exe",
            "D:\\LDPlayer\\LDPlayer14\\adb.exe",
            "C:/LDPlayer/LDPlayer14/adb.exe",
            "C:/LDPlayer/LDPlayer9/adb.exe",
            "D:/LDPlayer/LDPlayer9/adb.exe",
            "E:/LDPlayer/LDPlayer9/adb.exe",
            "C:/leidian/LDPlayer9/adb.exe",
            "D:/leidian/LDPlayer9/adb.exe",
            "E:/leidian/LDPlayer9/adb.exe",
            "C:/Program Files/LDPlayer9/adb.exe",
            "C:/Program Files/leidian/LDPlayer9/adb.exe",
            "C:/LDPlayer/LDPlayer4.0/adb.exe",
            "D:/LDPlayer/LDPlayer4.0/adb.exe",
            "C:/XuanZhi/LDPlayer/adb.exe",
            "D:/XuanZhi/LDPlayer/adb.exe",
            "C:/ChangZhi/LDPlayer/adb.exe",
            "D:/ChangZhi/LDPlayer/adb.exe",
            "adb.exe"
        ]
        for p in possible_paths:
            if os.path.exists(p):
                return p
        which_adb = shutil.which("adb")
        if which_adb:
            return which_adb
        return "D:/LDPlayer/LDPlayer14/adb.exe"

    def run_cmd(self, args):
        """Thực thi lệnh adb an toàn — ẩn CMD trên Windows.
        ⭐ v26.x: Bọc Semaphore(3) chống nghẽn khi 12 acc chạy song song.
        ⭐ v27.x: Tăng timeout 10s→20s để tránh kill nhầm khi CPU lag.
        """
        cmd = [self.adb_path] + args
        try:
            with ADBController._ADB_SEMAPHORE:
                # ⭐ CREATE_NO_WINDOW: không tạo console cho adb.exe
                # → Fix triệt để CMD nhấp nháy khi chạy pythonw.exe
                res = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=20,
                    creationflags=self._NO_WINDOW_FLAG,
                )
                return res.stdout.decode('utf-8', errors='ignore')
        except subprocess.TimeoutExpired:
            logging.warning(
                f"[ADB] ⏱️ Timeout 20s cho "
                f"{cmd[1] if len(cmd) > 1 else '?'} — CPU lag, bỏ qua")
            return ""
        except Exception as e:
            logging.error(f"Lỗi chạy lệnh ADB {cmd}: {e}")
            return ""

    def _run_cmd_fast(self, args):
        """⭐ v27.x: Chạy lệnh KHÔNG chờ output — Popen fire & forget.
        Áp dụng cho tap/swipe/input_text/keyevent (không cần đọc output).
        Process Popen bị GC → handle đóng, child process tự chạy tiếp.
        """
        cmd = [self.adb_path] + args
        try:
            with ADBController._ADB_SEMAPHORE:
                subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=self._NO_WINDOW_FLAG,
                )
        except Exception as e:
            logging.error(f"Lỗi chạy lệnh fast ADB {cmd}: {e}")

    def connect_ldplayer(self):
        """Tự động gọi lệnh adb connect tới các cổng localhost của giả lập LDPlayer"""
        ports = [5555, 5554, 5556, 5558, 5560, 5562, 5564, 5566, 5568, 5570]
        results = []
        for port in ports:
            out = self.run_cmd(["connect", f"127.0.0.1:{port}"])
            if "connected to" in out or "already connected" in out:
                results.append(f"127.0.0.1:{port}")
        return results

    def get_devices(self):
        """Liệt kê danh sách các giả lập LDPlayer đang mở"""
        out = self.run_cmd(["devices"])
        lines = out.strip().splitlines()
        devices = []
        for line in lines[1:]:
            if "\tdevice" in line or "device" in line.split():
                dev_id = line.split()[0]
                devices.append(dev_id)
        
        # Nếu chưa thấy thiết bị, tự động gọi adb connect 127.0.0.1:5555 để bắt tín hiệu LDPlayer
        if not devices:
            self.connect_ldplayer()
            out = self.run_cmd(["devices"])
            for line in out.strip().splitlines()[1:]:
                if "\tdevice" in line or "device" in line.split():
                    dev_id = line.split()[0]
                    devices.append(dev_id)
        return devices

    def screencap(self, device_id, force_refresh=False):
        """
        ⭐ v24.0: Chụp ảnh CÓ CACHE + LOCK.

        Tối ưu:
        - Cache 400ms → 3 thread cùng gọi chỉ chụp 1 lần
        - Lock per-device → không race
        - Ưu tiên RAW screencap (nhanh 3-5x so với PNG)
        - Fallback PNG nếu raw fail

        Args:
            device_id: ID giả lập
            force_refresh: True → bỏ qua cache, chụp mới bắt buộc

        Returns:
            numpy array BGR hoặc None
        """
        # ── BƯỚC 1: Check cache (nếu không force) ──
        if not force_refresh:
            with self._cache_lock:
                cached = self._frame_cache.get(device_id)
                if cached is not None:
                    frame_cached, ts_cached = cached
                    if (time.time() - ts_cached) < self.FRAME_CACHE_TTL:
                        return frame_cached

        # ── BƯỚC 2: Lock device — 1 thread chụp tại 1 thời điểm ──
        lock = self._get_device_lock(device_id)
        with lock:
            # Double-check cache (thread khác có thể đã chụp xong)
            if not force_refresh:
                with self._cache_lock:
                    cached = self._frame_cache.get(device_id)
                    if cached is not None:
                        frame_cached, ts_cached = cached
                        if (time.time() - ts_cached) < self.FRAME_CACHE_TTL:
                            return frame_cached

            # ── BƯỚC 3: Chụp frame MỚI ──
            frame = self._screencap_raw(device_id)
            if frame is None:
                frame = self._screencap_png(device_id)

            # ── BƯỚC 4: Lưu cache ──
            if frame is not None:
                with self._cache_lock:
                    self._frame_cache[device_id] = (frame, time.time())
            return frame

    def _screencap_raw(self, device_id):
        """
        ⭐ Chụp raw RGBA (không encode PNG) → nhanh hơn 3-5x.
        ⭐ v26.x: Bọc Semaphore(3) chống nghẽn khi 12 acc cùng chụp.

        Format raw: 12 bytes header (w, h, format) + pixel data RGBA8888
        Tổng = 12 + w*h*4 bytes
        """
        cmd = [self.adb_path, "-s", device_id, "exec-out", "screencap"]
        try:
            with ADBController._ADB_SEMAPHORE:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=self._NO_WINDOW_FLAG,
                )
                raw_bytes, _ = proc.communicate(timeout=5)
            if not raw_bytes or len(raw_bytes) < 16:
                return None

            # Parse header: w (uint32 LE), h (uint32 LE), format (uint32 LE)
            w = int.from_bytes(raw_bytes[0:4], 'little')
            h = int.from_bytes(raw_bytes[4:8], 'little')
            fmt = int.from_bytes(raw_bytes[8:12], 'little')

            # Validate
            if w <= 0 or h <= 0 or w > 4096 or h > 4096:
                return None
            if fmt not in (1, 2, 3):   # RGBA_8888 / RGBX_8888 / RGB_888
                return None

            # Pixel data từ byte 12
            pixels_raw = raw_bytes[12:12 + w * h * 4]
            if len(pixels_raw) < w * h * 4:
                return None

            # Decode RGBA → BGR (OpenCV)
            arr = np.frombuffer(pixels_raw, dtype=np.uint8).reshape((h, w, 4))
            bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
            return bgr
        except Exception:
            return None

    def _screencap_png(self, device_id):
        """⭐ Fallback: PNG (chậm hơn nhưng tương thích cao).
        ⭐ v26.x: Bọc Semaphore(3) chống nghẽn khi 12 acc cùng chụp."""
        cmd = [self.adb_path, "-s", device_id, "exec-out", "screencap", "-p"]
        try:
            with ADBController._ADB_SEMAPHORE:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=self._NO_WINDOW_FLAG,
                )
                raw_bytes, _ = proc.communicate(timeout=5)
            if not raw_bytes or len(raw_bytes) < 100:
                return None

            # Decode trực tiếp
            image_array = np.frombuffer(raw_bytes, dtype=np.uint8)
            img = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
            if img is not None:
                return img

            # Fix CRLF (Windows ADB pipe)
            fixed = raw_bytes.replace(b'\r\r\n', b'\n').replace(b'\r\n', b'\n')
            image_array = np.frombuffer(fixed, dtype=np.uint8)
            return cv2.imdecode(image_array, cv2.IMREAD_COLOR)
        except Exception as e:
            logging.error(f"Lỗi screencap PNG {device_id}: {e}")
            return None

    def tap(self, device_id, x, y, delay=0.1):
        """
        Chạm cảm ứng tại tọa độ (x, y).
        ⭐ v27.x: BỎ check get_devices() → giảm 66% adb.exe spawn.
        ⭐ v27.x: Dùng _run_cmd_fast (Popen fire&forget) → không block thread.
        Lệnh adb tự fail ~50ms nếu device chết, không cần pre-check.
        """
        self._run_cmd_fast(["-s", device_id, "shell", "input", "tap",
                      str(int(x)), str(int(y))])
        if delay > 0:
            time.sleep(delay)

    def swipe(self, device_id, x1, y1, x2, y2, duration_ms=300):
        """Vuốt từ (x1, y1) đến (x2, y2)
        ⭐ v27.x: Dùng _run_cmd_fast — không block thread."""
        self._run_cmd_fast([
            "-s", device_id, "shell", "input", "swipe",
            str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(duration_ms)
        ])
        time.sleep(duration_ms / 1000.0 + 0.1)

    def input_text(self, device_id, text):
        """Nhập nội dung văn bản chuẩn xác không bị nuốt ký tự
        ⭐ v27.x: Dùng _run_cmd_fast — không block thread."""
        escaped_text = text.replace(" ", "%s")
        self._run_cmd_fast(["-s", device_id, "shell", "input", "text", escaped_text])
        time.sleep(0.3)

    def keyevent(self, device_id, key_code):
        """Gửi mã phím Android (ví dụ: 66 là Enter, 4 là Back)
        ⭐ v27.x: Dùng _run_cmd_fast — không block thread."""
        self._run_cmd_fast(["-s", device_id, "shell", "input", "keyevent", str(key_code)])
        time.sleep(0.2)

    def get_screen_size(self, device_id):
        """
        ⭐ v24.0: Lấy độ phân giải (CÓ CACHE).
        Chỉ gọi adb 1 lần, sau đó cache vĩnh viễn.
        """
        if device_id in self._screen_size_cache:
            return self._screen_size_cache[device_id]

        out = self.run_cmd(["-s", device_id, "shell", "wm", "size"])
        import re
        m = re.search(r'(\d+)\s*x\s*(\d+)', out)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            result = (max(w, h), min(w, h))
        else:
            result = (1280, 720)

        self._screen_size_cache[device_id] = result
        return result

    def tap_1080p(self, device_id, base_x, base_y, delay=0.1):
        """Tự động scale tọa độ gốc 1080p sang độ phân giải thực tế của LDPlayer (1280x720)"""
        w, h = self.get_screen_size(device_id)
        rx = int(round(base_x * (w / 1920.0)))
        ry = int(round(base_y * (h / 1080.0)))
        self.tap(device_id, rx, ry, delay)

    def tap_720p(self, device_id, base_x, base_y, delay=0.1):
        """Chạm trực tiếp theo tọa độ chuẩn 1280x720 của LDPlayer"""
        w, h = self.get_screen_size(device_id)
        rx = int(round(base_x * (w / 1280.0)))
        ry = int(round(base_y * (h / 720.0)))
        self.tap(device_id, rx, ry, delay)

    # ═══════════════════════════════════════════════════════════════
    # ⭐ v24.20: PRE-CHECK trước khi start Auto
    # ═══════════════════════════════════════════════════════════════
    def check_ldplayer_running(self, device_id, retry_connect=True):
        """
        Layer 1: Check LDPlayer (ADB device) có đang chạy không.

        Args:
            device_id: ID thiết bị cần check
            retry_connect: Nếu True → thử connect lại 1 lần trước khi kết luận

        Returns:
            dict {
                'ok': bool,
                'reason': str,  -- 'OK' | 'DEVICE_NOT_FOUND' | 'ADB_ERROR'
                'devices': list[str],  -- danh sách devices hiện có
            }
        """
        import logging as _log
        try:
            devices = self.get_devices()
            if device_id in devices:
                return {'ok': True, 'reason': 'OK', 'devices': devices}

            # ⭐ Chưa thấy → thử connect lại 1 lần
            if retry_connect:
                _log.info(f"[PreCheck] {device_id} chưa có — thử connect lại...")
                self.connect_ldplayer()
                devices = self.get_devices()
                if device_id in devices:
                    return {'ok': True, 'reason': 'OK', 'devices': devices}

            return {
                'ok': False,
                'reason': 'DEVICE_NOT_FOUND',
                'devices': devices,
            }
        except Exception as e:
            _log.error(f"[PreCheck] Lỗi check LDPlayer: {e}")
            return {
                'ok': False,
                'reason': f'ADB_ERROR: {e}',
                'devices': [],
            }

    def check_game_ready(self, device_id, white_ratio_threshold=0.03):
        """
        Layer 2: Check game đã vào màn hình chơi chưa.

        Cách check: Đọc vùng ROI char name plate (75,26,155,44).
        - Khi ở màn hình chơi: tên nhân vật hiện (chữ trắng) → nhiều pixel trắng.
        - Khi ở login/loading: vùng đó tối/không chữ → ít pixel trắng.

        Args:
            device_id: ID thiết bị
            white_ratio_threshold: Tỷ lệ pixel trắng tối thiểu (default 0.03 = 3%)

        Returns:
            dict {
                'ok': bool,
                'reason': str,  -- 'OK' | 'GAME_NOT_LOADED' | 'SCREENCAP_FAILED'
                'white_ratio': float,
            }
        """
        import logging as _log
        try:
            frame = self.screencap(device_id, force_refresh=True)
            if frame is None or frame.size == 0:
                return {
                    'ok': False,
                    'reason': 'SCREENCAP_FAILED',
                    'white_ratio': 0.0,
                }

            # Normalize về 720p để dùng ROI cố định
            if frame.shape[1] != 1280 or frame.shape[0] != 720:
                frame = cv2.resize(frame, (1280, 720),
                                   interpolation=cv2.INTER_LINEAR)

            # ROI char name plate (75, 26, 155, 44)
            x1, y1, x2, y2 = 75, 26, 155, 44
            roi = frame[y1:y2, x1:x2]
            if roi.size == 0:
                return {
                    'ok': False,
                    'reason': 'SCREENCAP_FAILED',
                    'white_ratio': 0.0,
                }

            # Đếm pixel trắng tinh (V>180, S<60) — giống logic đọc tên NV
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            _, s, v = cv2.split(hsv)
            white_mask = ((v > 180) & (s < 60))
            white_ratio = float(white_mask.sum()) / float(white_mask.size)

            if white_ratio < white_ratio_threshold:
                _log.info(
                    f"[PreCheck] Game chưa load — white_ratio={white_ratio:.4f} "
                    f"(< {white_ratio_threshold})")
                return {
                    'ok': False,
                    'reason': 'GAME_NOT_LOADED',
                    'white_ratio': white_ratio,
                }

            return {
                'ok': True,
                'reason': 'OK',
                'white_ratio': white_ratio,
            }
        except Exception as e:
            _log.error(f"[PreCheck] Lỗi check game ready: {e}")
            return {
                'ok': False,
                'reason': f'CHECK_ERROR: {e}',
                'white_ratio': 0.0,
            }
