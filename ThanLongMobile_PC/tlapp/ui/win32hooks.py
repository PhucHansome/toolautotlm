"""Hook chuot/phia truoc cua Windows.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.context import *  # noqa: F401,F403

if wintypes is not None:
    class _MSLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("pt", wintypes.POINT),
            ("mouseData", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
        ]


class GameClickBlocker(QThread):
    """WH_MOUSE_LL — nuốt click rơi vào cửa sổ game đang auto.

    Tương đương MouseBlockHookThread của bản LDPlayer:
    - Hook chạy TRƯỚC khi Windows route click → chặn tuyệt đối.
    - Chỉ chặn 6 sự kiện nhấn chuột (trái/phải/giữa + double-click).
    - Click vào cửa sổ thuộc process tool (tool, overlay, nút) → cho qua.
    - KHÔNG di chuyển con trỏ, KHÔNG cướp focus → bot vẫn PostMessage bình
      thường, người dùng vẫn dùng chuột ở app khác.

    Callback phải trả về RẤT NHANH: chỉ check WindowFromPoint + set.
    """

    blocked_click = pyqtSignal(int)

    BLOCKED_EVENTS = (
        0x0201,   # WM_LBUTTONDOWN
        0x0203,   # WM_LBUTTONDBLCLK
        0x0204,   # WM_RBUTTONDOWN
        0x0206,   # WM_RBUTTONDBLCLK
        0x0207,   # WM_MBUTTONDOWN
        0x0209,   # WM_MBUTTONDBLCLK
    )

    def __init__(self, hwnds, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None
        self._hook_proc = None
        self._tid = 0
        self._hwnds = hwnds      # set[int] — dùng chung với MainWindow
        self._my_pid = os.getpid()

    def _call_next(self, nCode, wParam, lParam):
        try:
            return ctypes.windll.user32.CallNextHookEx(
                self._hook, nCode, wParam, lParam)
        except Exception:
            return 0

    def _belongs_to_tool(self, hwnd):
        try:
            h = int(hwnd)
            for _ in range(6):
                if not h:
                    return False
                _, pid = win32process.GetWindowThreadProcessId(h)
                if pid == self._my_pid:
                    return True
                h = win32gui.GetParent(h)
        except Exception:
            pass
        return False

    def _callback(self, nCode, wParam, lParam):
        if nCode < 0 or wParam not in self.BLOCKED_EVENTS:
            return self._call_next(nCode, wParam, lParam)
        if not self._hwnds:
            return self._call_next(nCode, wParam, lParam)
        try:
            info = ctypes.cast(
                lParam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
            top = win32gui.WindowFromPoint((info.pt.x, info.pt.y))
            if not top:
                return self._call_next(nCode, wParam, lParam)
            if self._belongs_to_tool(top):
                return self._call_next(nCode, wParam, lParam)
            root = int(win32gui.GetAncestor(top, 2) or top)
            if root in self._hwnds:
                try:
                    self.blocked_click.emit(root)
                except Exception:
                    pass
                return 1          # Windows không bao giờ thấy click này
        except Exception:
            pass
        return self._call_next(nCode, wParam, lParam)

    def run(self):
        if win32gui is None or wintypes is None:
            logging.warning("[MouseHook] Thiếu pywin32 — không chặn được click")
            return
        if not self._running:      # đã bị stop() trước khi thread kịp chạy
            return
        try:
            user32 = ctypes.windll.user32
            # Lưu thread id THẬT của hook để stop() post WM_QUIT đúng chỗ
            # (QThread.currentThreadId() trả về thread của người GỌI).
            self._tid = int(ctypes.windll.kernel32.GetCurrentThreadId())
            HOOKPROC = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
            self._hook_proc = HOOKPROC(self._callback)
            WH_MOUSE_LL = 14
            self._hook = user32.SetWindowsHookExW(
                WH_MOUSE_LL, self._hook_proc, None, 0)
            if not self._hook:
                logging.error(
                    f"[MouseHook] SetWindowsHookEx fail, err="
                    f"{ctypes.get_last_error()}")
                return
            logging.info("[MouseHook] ✅ Đã cài hook chặn click vùng game auto")
        except Exception as e:
            logging.error(f"[MouseHook] Lỗi cài hook: {e}")
            return

        try:
            msg = wintypes.MSG()
            while self._running:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret == 0 or ret == -1:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            logging.warning(f"[MouseHook] Message loop lỗi: {e}")

        try:
            if self._hook:
                user32.UnhookWindowsHookEx(self._hook)
                self._hook = None
        except Exception:
            pass
        logging.info("[MouseHook] ⏹ Đã gỡ hook chặn click")

    def stop(self):
        self._running = False
        if not self._tid:
            return
        try:
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(
                    self._tid, 0x0012, 0, 0)   # WM_QUIT
        except Exception:
            pass


class ForegroundWatcher(QThread):
    """SetWinEventHook(EVENT_SYSTEM_FOREGROUND) — báo NGAY khi đổi cửa sổ.

    Dùng để ẩn overlay tức thời khi người dùng alt-tab sang app khác, thay vì
    chờ timer 150ms + debounce 0.8s (overlay TOPMOST sẽ nổi lơ lửng trên app).
    """

    foreground_changed = pyqtSignal(int)

    EVENT_SYSTEM_FOREGROUND = 0x0003
    WINEVENT_OUTOFCONTEXT = 0x0000
    WINEVENT_SKIPOWNPROCESS = 0x0002

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._hook = None
        self._proc = None
        self._tid = 0

    def _callback(self, hook, event, hwnd, id_object, id_child,
                  id_thread, ms_time):
        try:
            if event == self.EVENT_SYSTEM_FOREGROUND and hwnd:
                self.foreground_changed.emit(int(hwnd))
        except Exception:
            pass

    def run(self):
        if win32gui is None or wintypes is None:
            return
        if not self._running:
            return
        try:
            self._tid = int(ctypes.windll.kernel32.GetCurrentThreadId())
            WINPROC = ctypes.WINFUNCTYPE(
                None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
            self._proc = WINPROC(self._callback)
            # Handle 64-bit: khai báo restype/argtypes, nếu không ctypes cắt
            # HWINEVENTHOOK về int 32-bit và UnhookWinEvent sẽ thất bại.
            u32 = ctypes.windll.user32
            u32.SetWinEventHook.restype = ctypes.c_void_p
            u32.SetWinEventHook.argtypes = [
                wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE,
                WINPROC, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
            self._hook = u32.SetWinEventHook(
                self.EVENT_SYSTEM_FOREGROUND, self.EVENT_SYSTEM_FOREGROUND,
                0, self._proc, 0, 0,
                self.WINEVENT_OUTOFCONTEXT | self.WINEVENT_SKIPOWNPROCESS)
            if not self._hook:
                logging.warning("[Foreground] SetWinEventHook fail")
                return
            logging.info("[Foreground] ✅ Theo dõi đổi cửa sổ (ẩn overlay ngay)")
        except Exception as e:
            logging.warning(f"[Foreground] Lỗi cài hook: {e}")
            return
        try:
            user32 = ctypes.windll.user32
            msg = wintypes.MSG()
            while self._running:
                r = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            logging.warning(f"[Foreground] Message loop lỗi: {e}")
        try:
            if self._hook:
                u32 = ctypes.windll.user32
                u32.UnhookWinEvent.argtypes = [ctypes.c_void_p]
                u32.UnhookWinEvent(self._hook)
                self._hook = None
        except Exception:
            pass

    def stop(self):
        self._running = False
        if not self._tid:
            return
        try:
            for _ in range(3):
                ctypes.windll.user32.PostThreadMessageW(
                    self._tid, 0x0012, 0, 0)   # WM_QUIT
        except Exception:
            pass


__all__ = [n for n in dir() if not n.startswith('__')]
