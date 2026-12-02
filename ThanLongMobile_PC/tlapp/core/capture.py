"""
pc_capture.py — Cầu nối "giả lập ADB" cho TeamManager khi chạy trên client PC.

TeamManager (dùng chung với bản LDPlayer) gọi adb_ctrl.screencap()/tap_720p()/
run_cmd(). Lớp PCCaptureAdapter bọc PCController để các lời gọi đó chạy trên
cửa sổ game Windows thật.

Nguyên tắc tuyệt đối:
- Cửa sổ game LUÔN ở đúng 1280x720 (PCWindowArranger ép kích thước), nên
  tọa độ 720p -> client là 1:1, không scale sai số.
- Ảnh chụp được resize về 1280x720 nếu cửa sổ lệch (chỉ để an toàn).
"""

import re
import time
import logging
import threading

import cv2
import numpy as np

try:
    import win32gui
    import win32api
    import win32con
    import win32clipboard
except ImportError:
    win32gui = win32api = win32con = win32clipboard = None

from tlapp.core.controller import controller_for_hwnd


BASE_W, BASE_H = 1280, 720


def emu_id_for_hwnd(hwnd):
    """ID ổn định cho TeamManager (stop flags, train spot...) theo cửa sổ."""
    return f"PC_{int(hwnd):X}" if hwnd else "PC_NONE"


class PCCaptureAdapter:
    """Bọc 1 cửa sổ game, cung cấp API giống adb_controller tối thiểu."""

    def __init__(self, hwnd, controller=None):
        self.hwnd = hwnd
        self.emu_id = emu_id_for_hwnd(hwnd)
        self._ctrl = controller or controller_for_hwnd(hwnd)
        # Serialize thao tác trên cùng 1 cửa sổ (bot thread + scanner P5/P6)
        self._lock = threading.RLock()

    # ------------------------------------------------------------
    # CHỤP
    # ------------------------------------------------------------
    def screencap(self, emu_id=None, force_refresh=False):
        """Chụp vùng client -> BGR 1280x720. Trả None nếu không chụp được."""
        with self._lock:
            frame = None
            try:
                frame = self._ctrl.capture()
            except Exception as e:
                logging.warning(f"[PC-Capture] capture lỗi: {e}")
                return None
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            return None
        if frame.ndim == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        elif frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        if frame.shape[1] != BASE_W or frame.shape[0] != BASE_H:
            frame = cv2.resize(frame, (BASE_W, BASE_H),
                               interpolation=cv2.INTER_LINEAR)
        return frame

    # ------------------------------------------------------------
    # THAO TÁC (tọa độ 720p tuyệt đối)
    # ------------------------------------------------------------
    def tap_720p(self, device_id=None, x=0, y=0, hold=0.06):
        with self._lock:
            return self._ctrl.click_720(int(x), int(y), hold=hold)

    def swipe_720p(self, device_id, x1, y1, x2, y2, duration=0.2):
        """Swipe = click giữ và kéo bằng PostMessage (dùng rất ít)."""
        with self._lock:
            ctrl = self._ctrl
            if not ctrl.hwnd:
                return False
            lp1 = win32api.MAKELONG(int(x1), int(y1))
            win32api.PostMessage(ctrl.hwnd, win32con.WM_MOUSEMOVE, 0, lp1)
            win32api.PostMessage(ctrl.hwnd, win32con.WM_LBUTTONDOWN,
                                 win32con.MK_LBUTTON, lp1)
            steps = max(2, int(duration / 0.02))
            for i in range(1, steps + 1):
                x = int(x1 + (x2 - x1) * i / steps)
                y = int(y1 + (y2 - y1) * i / steps)
                win32api.PostMessage(ctrl.hwnd, win32con.WM_MOUSEMOVE,
                                     win32con.MK_LBUTTON,
                                     win32api.MAKELONG(x, y))
                time.sleep(0.02)
            lp2 = win32api.MAKELONG(int(x2), int(y2))
            win32api.PostMessage(ctrl.hwnd, win32con.WM_LBUTTONUP, 0, lp2)
            return True

    def get_devices(self):
        return [self.emu_id]

    # ------------------------------------------------------------
    # run_cmd — dịch lệnh ADB "input ..." sang thao tác Windows
    # ------------------------------------------------------------
    def run_cmd(self, args):
        if not args:
            return ""
        parts = [str(a) for a in args]
        try:
            i = parts.index("input")
            cmd = parts[i + 1] if i + 1 < len(parts) else ""
            rest = parts[i + 2:]
        except ValueError:
            return ""
        try:
            if cmd == "text":
                text = " ".join(rest).replace("%s", " ")
                self._ctrl.type_text(text)
                return ""
            if cmd == "tap" and len(rest) >= 2:
                self.tap_720p(None, int(rest[0]), int(rest[1]))
                return ""
            if cmd == "swipe" and len(rest) >= 4:
                dur = int(rest[4]) / 1000.0 if len(rest) >= 5 else 0.2
                self.swipe_720p(None, int(rest[0]), int(rest[1]),
                                int(rest[2]), int(rest[3]), dur)
                return ""
            if cmd == "keyevent" and rest:
                self._keyevent(int(rest[0]))
                return ""
            if cmd == "keycombination":
                self._key_combo([int(v) for v in rest])
                return ""
        except Exception as e:
            logging.warning(f"[PC-Capture] run_cmd lỗi {args}: {e}")
        return ""

    _KEYMAP = {4: win32con.VK_ESCAPE if win32con else 0x1B,
               66: win32con.VK_RETURN if win32con else 0x0D,
               3: win32con.VK_HOME if win32con else 0x24,
               67: win32con.VK_BACK if win32con else 0x08}

    def _keyevent(self, code):
        vk = self._KEYMAP.get(code)
        if vk:
            self._ctrl.press_key(vk)

    # Bàn phím cho ô chat: gửi chuỗi key event có trạng thái Ctrl qua
    # PostMessage (không cần cướp focus, không gõ ký tự vào ô chat).
    def _key_combo(self, codes):
        if not codes or not self._ctrl.hwnd:
            return
        hwnd = self._ctrl.hwnd
        post = win32api.PostMessage
        vk_of = {29: ord("A"), 31: ord("C")}
        down = 1 << 24
        up = (1 << 30) | (1 << 31) | (1 << 24)
        post(hwnd, win32con.WM_KEYDOWN, win32con.VK_CONTROL, 0)
        for code in codes:
            vk = vk_of.get(code)
            if vk is None:
                continue
            post(hwnd, win32con.WM_KEYDOWN, vk, down)
            post(hwnd, win32con.WM_KEYUP, vk, up)
        post(hwnd, win32con.WM_KEYUP, win32con.VK_CONTROL,
             (1 << 30) | (1 << 31))

    # ------------------------------------------------------------
    def type_text(self, text):
        with self._lock:
            return self._ctrl.type_text(text)
