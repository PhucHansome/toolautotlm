"""
pc_controller.py — Bộ điều khiển cửa sổ game PC (Thần Long Mobile bản Windows).

Hai chế độ click:
- "background" (mặc định): gửi click ngầm qua PostMessage -> KHÔNG chiếm chuột.
  Ăn được với các game có lớp "chuột -> touch" xử lý qua message Windows.
- "real": input thật (mouse_event) -> cần cửa sổ foreground, chiếm chuột khi click.
  Dùng khi game chặn PostMessage (game đọc raw input).

Chụp màn hình: mss (nhanh) hoặc PIL.ImageGrab (fallback) lấy vùng client.
Hỗ trợ đa cửa sổ: mỗi hwnd có 1 controller riêng qua controller_for_hwnd().
"""

import os
import re
import time
import ctypes
import logging
import threading

try:
    import winreg
except ImportError:
    winreg = None

import cv2
import numpy as np

try:
    import win32gui
    import win32api
    import win32con
    import win32clipboard
    import win32process
except ImportError:
    win32gui = win32api = win32con = win32clipboard = win32process = None

try:
    import mss
except ImportError:
    mss = None


# Tiêu đề cửa sổ client luôn có dạng "<Tên nhân vật> - Thần Long Mobile".
GAME_TITLE_SUFFIX_RE = re.compile(r"\s*-\s*th[ầa]n long mobile\s*$",
                                  re.IGNORECASE)


def char_name_from_title(title):
    """'NhânVật132 - Thần Long Mobile' → 'NhânVật132' ('' nếu không khớp)."""
    t = re.sub(r"\s+", " ", (title or "").strip())
    m = GAME_TITLE_SUFFIX_RE.search(t)
    if not m:
        return ""
    return t[:m.start()].strip()


def char_name_from_hwnd(hwnd):
    if not hwnd or win32gui is None:
        return ""
    try:
        return char_name_from_title(win32gui.GetWindowText(hwnd))
    except Exception:
        return ""


def _enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


_enable_dpi_awareness()


class PCController:
    """Điều khiển 1 cửa sổ game PC: tìm window, chụp ảnh, click, gõ phím."""

    BASE_W = 1280.0
    BASE_H = 720.0

    def __init__(self, window_title="Thần Long Mobile"):
        self.window_title = window_title
        self.hwnd = None
        self.child_hwnd = None
        self.click_mode = "background"   # "background" | "real"
        self.type_mode = "background"    # "background" (WM_CHAR) | "real" (clipboard)
        self.virtual_cursor = True       # hook GetCursorPos để click ngầm trúng tọa độ
        self.allow_screen_fallback = True  # PrintWindow đen -> chụp màn hình?
        self._hook = None                # CursorHook (lazy attach)

    # --------------------------------------------------------
    # TÌM CỬA SỔ
    # --------------------------------------------------------
    @staticmethod
    def _normalize(title):
        return re.sub(r"\s+", " ", title.strip()).lower()

    # Tiêu đề không bao giờ là cửa sổ game (launcher / cài đặt / chính tool)
    SKIP_TITLE_KEYS = (
        "trình khởi chạy", "launcher", "cài đặt",
        "thanlongmobile auto", "universal auto bot",
        "thanh long mobile auto", "thanlongmobile_pc",
    )

    @staticmethod
    def _is_launcher_title(title):
        t = PCController._normalize(title)
        return any(k in t for k in PCController.SKIP_TITLE_KEYS)

    @classmethod
    def is_non_game_window(cls, title, exe_name):
        """Cửa sổ chắc chắn KHÔNG phải client game (app desktop / launcher)."""
        return (cls.is_non_game_exe(exe_name)
                or cls._is_launcher_title(title))

    @staticmethod
    def _looks_like_game(title, class_name, exe_name=""):
        t = PCController._normalize(title)
        c = (class_name or "").lower()
        if not t:
            return False
        # Loại cửa sổ launcher / cài đặt / chính tool này / thư mục — không phải game
        if PCController._is_launcher_title(t):
            return False
        # Trình duyệt / app desktop có tiêu đề chứa "thần long" (tab web) không
        # phải game → loại theo process trước khi xét tiêu đề.
        if PCController.is_non_game_exe(exe_name):
            return False
        if any(k in c for k in PCController.NON_GAME_CLASS_KEYS):
            return False
        # Cửa sổ render của Unity — dấu hiệu chắc chắn nhất của client game
        if "unity" in c or "tlbb" in c:
            return True
        # Tên game (Việt/Trung/viết tắt). Lưu ý: KHÔNG dùng "thanlong"/"mobile"
        # trơn vì dễ khớp nhầm tên thư mục "ThanLongMobile_PC".
        keys = (
            "thần long", "than long", "tlbb",
            "bát bộ", "bat bo", "thiên long", "thien long", "天龙",
        )
        if any(k in t for k in keys):
            return True
        return False

    @staticmethod
    def _window_extent(hwnd):
        """(w, h) của cửa sổ, kể cả khi đang minimize.

        GetClientRect trả 0x0 khi cửa sổ minimize → nếu dùng nó, client đang
        thu nhỏ sẽ bị loại khỏi danh sách và bảng nhân vật "mất" 1 tab.
        """
        try:
            if win32gui.IsIconic(hwnd):
                rc = win32gui.GetWindowPlacement(hwnd)[4]
                return max(0, rc[2] - rc[0]), max(0, rc[3] - rc[1])
            rect = win32gui.GetClientRect(hwnd)
            return max(0, rect[2] - rect[0]), max(0, rect[3] - rect[1])
        except Exception:
            return 0, 0

    # App desktop không bao giờ là client game → dùng để loại khỏi chế độ
    # fallback (khi không nhận diện được cửa sổ game).
    NON_GAME_EXES = (
        "explorer.exe", "msedge.exe", "chrome.exe", "firefox.exe",
        "opera.exe", "brave.exe", "code.exe", "code - insiders.exe",
        "qoder.exe", "cursor.exe", "devenv.exe", "notepad.exe",
        "cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe",
        "conhost.exe", "openconsole.exe", "taskmgr.exe", "regedit.exe",
        "sharex.exe", "textinputhost.exe", "applicationframehost.exe",
        "searchapp.exe", "startmenuexperiencehost.exe",
        "shellexperiencehost.exe", "python.exe", "pythonw.exe", "py.exe",
    )

    # Class của trình duyệt / WebView — cửa sổ web không bao giờ là client
    # game, kể cả khi tiêu đề tab chứa tên game.
    NON_GAME_CLASS_KEYS = (
        "chrome_widgetwin", "mozillawindowclass", "geckowindowclass",
        "webbrowser", "applicationframehost", "windows.ui.core.corewindow",
        "qwindowicon",
    )

    @staticmethod
    def _process_exe(pid):
        """Tên file exe (chữ thường) của process sở hữu cửa sổ."""
        if not pid:
            return ""
        h = None
        try:
            h = win32api.OpenProcess(0x1000, False, pid)
            return os.path.basename(
                win32process.GetModuleFileNameEx(h, 0)).lower()
        except Exception:
            return ""
        finally:
            if h:
                try:
                    win32api.CloseHandle(h)
                except Exception:
                    pass

    @classmethod
    def is_non_game_exe(cls, exe_name):
        return (exe_name or "").lower() in cls.NON_GAME_EXES

    def list_windows(self):
        """Liệt kê các cửa sổ khả dụng (để người dùng chọn)."""
        windows = []
        my_pid = os.getpid()

        def enum_win(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            title = win32gui.GetWindowText(hwnd).strip()
            if not title:
                return True
            pid = 0
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid == my_pid:
                    return True
            except Exception:
                pass
            try:
                cls = win32gui.GetClassName(hwnd)
            except Exception:
                cls = ""
            is_unity = "unity" in cls.lower()
            exe = self._process_exe(pid)
            w, h = self._window_extent(hwnd)
            # Ngưỡng thấp: cửa sổ game đang minimize / đang co nhỏ vẫn phải
            # quét lại được, nếu không lần Quét sau sẽ mất các acc đang ở SUB.
            # Cửa sổ render Unity luôn được nhận diện bất kể kích thước.
            if not is_unity and not (w > 320 and h > 180):
                return True
            windows.append({
                "hwnd": hwnd,
                "title": title,
                "w": w,
                "h": h,
                "exe": exe,
                "is_game": self._looks_like_game(title, cls, exe),
            })
            return True

        win32gui.EnumWindows(enum_win, None)

        # Mỗi client game chạy trong 1 process: Unity đôi khi để lại cửa sổ
        # cũ (đổi độ phân giải / mở lại client) → nếu không lọc, bảng nhân vật
        # sẽ có nhiều dòng trỏ cùng 1 acc. Giữ cửa sổ LỚN NHẤT của mỗi process.
        best_game = {}
        others = []
        for w in windows:
            if not w["is_game"]:
                others.append(w)
                continue
            try:
                _, pid = win32process.GetWindowThreadProcessId(w["hwnd"])
            except Exception:
                others.append(w)
                continue
            cur = best_game.get(pid)
            if cur is None or (w["w"] * w["h"], -w["hwnd"]) > (
                    cur["w"] * cur["h"], -cur["hwnd"]):
                best_game[pid] = w
        windows = list(best_game.values()) + others
        # Sắp xếp TẤT ĐỊNH: cùng kích thước thì theo hwnd, không phụ thuộc
        # z-order (arranger đổi z-order liên tục → thứ tự bảng sẽ nhảy).
        windows.sort(key=lambda x: (not x["is_game"],
                                    -(x["w"] * x["h"]), x["hwnd"]))
        return windows

    def find_window(self, title_hint=None):
        """Tự tìm cửa sổ game; ưu tiên tên khớp 'Thần Long Mobile'."""
        hint = self._normalize(title_hint or self.window_title)
        best = None
        for w in self.list_windows():
            if w["is_game"]:
                if hint and hint in self._normalize(w["title"]):
                    self.set_hwnd(w["hwnd"])
                    return True
                if best is None:
                    best = w
        if best is not None:
            self.set_hwnd(best["hwnd"])
            return True
        return False

    def _find_child(self, hwnd):
        """Tìm child window lớn nhất (thường là bề mặt render của Unity)."""
        child = None

        def enum_child(c, _):
            nonlocal child
            rect = win32gui.GetClientRect(c)
            if (rect[2] - rect[0]) > 300 and (rect[3] - rect[1]) > 300:
                child = c
                return False
            return True

        try:
            win32gui.EnumChildWindows(hwnd, enum_child, None)
        except Exception:
            pass
        return child

    def set_hwnd(self, hwnd):
        if self._hook is not None and self.hwnd != hwnd:
            self._hook.detach()
            self._hook = None
        self.hwnd = hwnd
        self.child_hwnd = self._find_child(hwnd) if hwnd else None
        if hwnd:
            title = win32gui.GetWindowText(hwnd)
            cw, ch = self.client_size()
            reg = self._read_registry_resolution()
            logging.info(
                f"[PC] Gắn cửa sổ: '{title}' (0x{hwnd:X}) {cw}x{ch} "
                f"| registry={reg} | child=0x{(self.child_hwnd or 0):X} "
                f"| click={self.click_mode}")

    def client_size(self):
        if not self.hwnd:
            return 0, 0
        rect = win32gui.GetClientRect(self.hwnd)
        return max(1, rect[2] - rect[0]), max(1, rect[3] - rect[1])

    def force_client_size(self, w=1280, h=720, tries=4):
        """Ép cửa sổ về đúng kích thước CLIENT w×h, giữ nguyên vị trí.

        Dùng cho nút Quét: game có thể tự đổi cỡ (fullscreen / đổi độ phân
        giải) trong lúc arranger đang tạm nhường (chế độ Hiện All, tool ẩn).
        Chỉ SetWindowPos + SWP_NOACTIVATE → không kích hoạt cửa sổ, không
        chiếm chuột/focus. Trả (ok, (cw, ch) trước, (cw, ch) sau).
        """
        before = self.client_size()
        if not self.hwnd or win32gui is None:
            return False, before, before
        if before == (w, h):
            return True, before, before
        try:
            if win32gui.IsIconic(self.hwnd):
                # SW_SHOWNOACTIVATE: hiện lại mà KHÔNG kéo focus khỏi tool.
                win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE)
                time.sleep(0.15)
            flags = (win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
                     | win32con.SWP_NOMOVE)
            for _ in range(tries):
                cw, ch = self.client_size()
                if (cw, ch) == (w, h):
                    break
                r = win32gui.GetWindowRect(self.hwnd)
                ww, wh = r[2] - r[0], r[3] - r[1]
                win32gui.SetWindowPos(self.hwnd, 0, 0, 0,
                                      ww + (w - cw), wh + (h - ch), flags)
                time.sleep(0.1)
        except Exception as e:
            logging.warning(f"[PC] force_client_size: {e}")
        after = self.client_size()
        return after == (w, h), before, after

    # --------------------------------------------------------
    # NHẬN DIỆN ĐỘ PHÂN GIẢI GAME (game Unity không cố định 1280x720)
    # --------------------------------------------------------
    def _read_registry_resolution(self):
        """Đọc độ phân giải render Unity đang dùng từ registry.

        Unity lưu Screenmanager Resolution Width/Height dưới
        HKCU\\Software\\<Company>\\<Product>. Quét để không phụ thuộc tên cố định.
        Trả về (w, h) hoặc None.
        """
        if winreg is None:
            return None

        def _read_key(path):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
                    w = h = None
                    i = 0
                    while True:
                        try:
                            name, value, _ = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        i += 1
                        n = name.lower()
                        if ('resolution width' in n and 'window' not in n
                                and 'default' not in n):
                            w = int(value)
                        elif ('resolution height' in n and 'window' not in n
                                and 'default' not in n):
                            h = int(value)
                    if w and h and w > 100 and h > 100:
                        return w, h
            except OSError:
                pass
            return None

        # Thử các path phổ biến của game này trước
        for p in (r"Software\FGStudio\Thần Long  Mobile", r"Software\FGStudio"):
            r = _read_key(p)
            if r:
                return r
        # Quét 1 cấp HKCU\Software để tìm subkey chứa resolution
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software") as soft:
                i = 0
                while i < 200:
                    try:
                        sub = winreg.EnumKey(soft, i)
                    except OSError:
                        break
                    i += 1
                    r = _read_key(r"Software" + "\\" + sub)
                    if r:
                        return r
        except OSError:
            pass
        return None

    def write_resolution(self, w=1280, h=720):
        """Ghi resolution 1280x720 + tắt fullscreen vào registry Unity.

        Unity đọc 'Screenmanager Resolution Width/Height' và
        'Screenmanager Is Fullscreen mode' khi KHỞI ĐỘNG game -> đảm bảo
        game render đúng 1280x720 (tọa độ 720p map 1:1). Cần restart game
        để áp dụng. Trả về True nếu ghi được ít nhất 1 key.
        """
        if winreg is None:
            return False
        # needle -> (tên mặc định nếu chưa tồn tại, giá trị)
        specs = [
            ("resolution width", "Screenmanager Resolution Width", int(w)),
            ("resolution height", "Screenmanager Resolution Height", int(h)),
            ("is fullscreen mode", "Screenmanager Is Fullscreen mode", 0),
        ]
        wrote_any = False
        for p in (r"Software\FGStudio\Thần Long  Mobile", r"Software\FGStudio"):
            try:
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, p, 0,
                                        winreg.KEY_READ | winreg.KEY_WRITE) as k:
                    found = set()
                    i = 0
                    while True:
                        try:
                            name, _, vtype = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        i += 1
                        ln = name.lower()
                        for needle, _, val in specs:
                            if needle in ln:
                                if vtype == winreg.REG_SZ:
                                    winreg.SetValueEx(k, name, 0,
                                                      winreg.REG_SZ, str(val))
                                else:
                                    winreg.SetValueEx(k, name, 0,
                                                      winreg.REG_DWORD, int(val))
                                found.add(needle)
                    for needle, default_name, val in specs:
                        if needle not in found:
                            winreg.SetValueEx(k, default_name, 0,
                                              winreg.REG_DWORD, val)
                wrote_any = True
                logging.info(
                    f"[PC] Đã ghi registry {w}x{h} windowed ({p})")
                break
            except OSError:
                continue
        return wrote_any

    def ensure_windowed(self):
        """Đưa game về chế độ cửa sổ (thoát fullscreen) — an toàn, không chiếm chuột.

        Chỉ gửi message Alt+Enter vào CHÍNH cửa sổ game (PostMessage) khi phát
        hiện game đang fullscreen, nên không ảnh hưởng app khác của người dùng.
        """
        if not self.hwnd:
            return
        try:
            if win32gui.IsIconic(self.hwnd):
                win32gui.ShowWindow(self.hwnd, win32con.SW_RESTORE)
                time.sleep(0.2)
            try:
                show_cmd = win32gui.GetWindowPlacement(self.hwnd)[1]
            except Exception:
                show_cmd = None
            if show_cmd == win32con.SW_SHOWMAXIMIZED:
                win32gui.ShowWindow(self.hwnd, win32con.SW_RESTORE)
                time.sleep(0.2)

            rect = win32gui.GetWindowRect(self.hwnd)
            w, h = rect[2] - rect[0], rect[3] - rect[1]
            style = win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE)
            has_caption = bool(style & win32con.WS_CAPTION)
            if has_caption:
                return  # đã là cửa sổ thường

            mon = win32api.MonitorFromWindow(self.hwnd)
            mr = win32api.GetMonitorInfo(mon)["Monitor"]
            mw, mh = mr[2] - mr[0], mr[3] - mr[1]
            if abs(w - mw) <= 4 and abs(h - mh) <= 4:
                # Fullscreen (borderless/exclusive) -> Alt+Enter qua PostMessage
                logging.info("[PC] Phát hiện fullscreen, gửi Alt+Enter về cửa sổ...")
                down = (0x1C << 16) | (1 << 29)          # scancode Enter + Alt context
                up = down | (1 << 30) | (1 << 31)        # + prev + transition
                win32api.PostMessage(self.hwnd, win32con.WM_SYSKEYDOWN,
                                     win32con.VK_RETURN, down)
                win32api.PostMessage(self.hwnd, win32con.WM_SYSKEYUP,
                                     win32con.VK_RETURN, up)
                time.sleep(0.5)
        except Exception as e:
            logging.warning(f"[PC] ensure_windowed: {e}")

    def detect_render_resolution(self):
        """Độ phân giải hiển thị THẬT của game (w, h) — tự nhận diện.

        Lấy kích thước client thực tế (Unity resize render theo cửa sổ),
        đối chiếu registry để ghi log. Game không cố định 1280x720.
        """
        cw, ch = self.client_size()
        reg = self._read_registry_resolution()
        if reg:
            rw, rh = reg
            if abs(rw - cw) > 4 or abs(rh - ch) > 4:
                logging.info(
                    f"[PC] Resolution: client={cw}x{ch} registry={rw}x{rh} "
                    f"(chênh lệch, ưu tiên client)")
        return cw, ch

    def client_rect_screen(self):
        if not self.hwnd:
            return 0, 0, 0, 0
        left, top = win32gui.ClientToScreen(self.hwnd, (0, 0))
        w, h = self.client_size()
        return left, top, w, h

    def ensure_foreground(self):
        if not self.hwnd:
            return False
        try:
            if win32gui.IsIconic(self.hwnd):
                win32gui.ShowWindow(self.hwnd, win32con.SW_RESTORE)
            if win32gui.GetForegroundWindow() == self.hwnd:
                return True
            for _ in range(3):
                fg = win32gui.GetForegroundWindow()
                if fg == self.hwnd:
                    return True
                try:
                    win32gui.SetForegroundWindow(self.hwnd)
                except Exception:
                    pass
                if win32gui.GetForegroundWindow() == self.hwnd:
                    return True
                # Windows chặn steal focus: gắn input queue 2 thread rồi thử lại
                t_fg = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
                t_me = win32process.GetWindowThreadProcessId(self.hwnd)[0]
                t_self = win32api.GetCurrentThreadId()
                attached = []
                for a, b in ((t_fg, t_me), (t_self, t_me)):
                    if a and b:
                        try:
                            win32process.AttachThreadInput(a, b, True)
                            attached.append((a, b))
                        except Exception:
                            pass
                try:
                    win32gui.BringWindowToTop(self.hwnd)
                    win32gui.SetForegroundWindow(self.hwnd)
                finally:
                    for a, b in attached:
                        try:
                            win32process.AttachThreadInput(a, b, False)
                        except Exception:
                            pass
                time.sleep(0.06)
                if win32gui.GetForegroundWindow() == self.hwnd:
                    return True
            logging.warning(
                "[PC] Không đưa được cửa sổ game lên trước — Windows vẫn "
                "giữ focus ở cửa sổ khác.")
            return False
        except Exception as e:
            logging.error(f"[PC] Lỗi đưa cửa sổ lên trước: {e}")
            return False

    # --------------------------------------------------------
    # CHỤP MÀN HÌNH
    # --------------------------------------------------------
    def _capture_printwindow(self):
        """Chụp trực tiếp từ cửa sổ (PrintWindow + PW_RENDERFULLCONTENT).

        Lấy được nội dung game kể cả khi cửa sổ bị che khuất (chạy ngầm).
        Trả về ảnh BGR vùng CLIENT (không gồm thanh tiêu đề/viền).
        """
        try:
            import win32ui
        except ImportError:
            return None
        if not self.hwnd:
            return None
        user32 = ctypes.windll.user32
        try:
            win_left, win_top, win_right, win_bottom = \
                win32gui.GetWindowRect(self.hwnd)
            win_w = win_right - win_left
            win_h = win_bottom - win_top
            cw, ch = self.client_size()
            if win_w <= 0 or win_h <= 0 or cw <= 0 or ch <= 0:
                return None
            cl_left, cl_top = win32gui.ClientToScreen(self.hwnd, (0, 0))
            ox = cl_left - win_left
            oy = cl_top - win_top

            hdc = user32.GetWindowDC(self.hwnd)
            if not hdc:
                return None
            mfc_dc = win32ui.CreateDCFromHandle(hdc)
            save_dc = mfc_dc.CreateCompatibleDC()
            bmp = win32ui.CreateBitmap()
            bmp.CreateCompatibleBitmap(mfc_dc, win_w, win_h)
            save_dc.SelectObject(bmp)
            ok = user32.PrintWindow(self.hwnd, save_dc.GetSafeHdc(), 2)
            if not ok:
                win32gui.DeleteObject(bmp.GetHandle())
                save_dc.DeleteDC()
                mfc_dc.DeleteDC()
                user32.ReleaseDC(self.hwnd, hdc)
                return None
            arr = bmp.GetBitmapBits(True)
            win32gui.DeleteObject(bmp.GetHandle())
            save_dc.DeleteDC()
            mfc_dc.DeleteDC()
            user32.ReleaseDC(self.hwnd, hdc)

            img = np.frombuffer(arr, dtype=np.uint8).reshape(win_h, win_w, 4)
            bgr = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
            # Cắt vùng client
            x0 = max(0, int(ox))
            y0 = max(0, int(oy))
            x1 = min(win_w, x0 + cw)
            y1 = min(win_h, y0 + ch)
            if x1 <= x0 or y1 <= y0:
                return None
            return bgr[y0:y1, x0:x1]
        except Exception as e:
            logging.warning(f"[PC] PrintWindow lỗi ({e}), chuyển sang mss/PIL...")
            return None

    def _capture_screen(self):
        """Chụp vùng client qua mss/PIL (chỉ đúng khi cửa sổ hiển thị)."""
        left, top, w, h = self.client_rect_screen()
        if w <= 0 or h <= 0:
            return None
        if mss is not None:
            try:
                with mss.mss() as sct:
                    shot = sct.grab({
                        "left": int(left), "top": int(top),
                        "width": int(w), "height": int(h),
                    })
                return cv2.cvtColor(np.asarray(shot), cv2.COLOR_BGRA2BGR)
            except Exception as e:
                logging.warning(f"[PC] mss lỗi ({e}), chuyển sang PIL...")
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(bbox=(int(left), int(top),
                                       int(left + w), int(top + h)))
            return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        except Exception as e:
            logging.error(f"[PC] Lỗi chụp màn hình: {e}")
            return None

    def capture(self):
        """Chụp vùng client -> ảnh BGR (numpy).

        Ưu tiên PrintWindow (chạy được cả khi cửa sổ bị che).
        Nếu PrintWindow trả về ảnh rỗng/đen hoàn toàn thì dùng mss/PIL.
        """
        if not self.hwnd:
            return None
        frame = self._capture_printwindow()
        if frame is not None:
            mean = float(frame.mean())
            if mean > 5.0:
                return frame
            # Nhiều cửa sổ xếp chồng: chụp màn hình sẽ lấy nhầm cửa sổ đang
            # nổi lên trên -> nguy hiểm. Thà trả None để bot bỏ qua vòng này.
            if not self.allow_screen_fallback:
                logging.warning(
                    "[PC] PrintWindow đen và chế độ nhiều cửa sổ — bỏ qua "
                    "frame này (không chụp nhầm cửa sổ khác).")
                return None
            logging.warning("[PC] PrintWindow ra ảnh đen, chuyển sang mss/PIL...")
        return self._capture_screen()

    # --------------------------------------------------------
    # CLICK
    # --------------------------------------------------------
    def _client_xy(self, base_x, base_y):
        """Tọa độ chuẩn 720p -> tọa độ client của cửa sổ (tự scale theo độ phân giải)."""
        cw, ch = self.detect_render_resolution()
        return int(base_x * cw / self.BASE_W), int(base_y * ch / self.BASE_H)

    def click_720(self, base_x, base_y, hold=0.06):
        """Click tại tọa độ chuẩn 720p (dispatch theo click_mode)."""
        if not self.hwnd:
            return False
        rx, ry = self._client_xy(base_x, base_y)
        if self.click_mode == "real":
            return self._click_real(rx, ry, hold)
        return self._click_background(rx, ry, hold)

    def click_screen(self, sx, sy, hold=0.06):
        """Click tại tọa độ màn hình tuyệt đối (luôn dùng input thật)."""
        if self.hwnd:
            self.ensure_foreground()
        return self._click_real_at(sx, sy, hold)

    def drag_720(self, base_x, base_y, to_x, to_y, steps=10, hold=0.03):
        """Kéo ngầm 720p: nhấn A → di chuyển từng nhịp → nhả tại B.

        Dùng cho danh sách cuộn kiểu touch (Unity bỏ qua WM_MOUSEWHEEL).
        Chuột ảo Frida được cập nhật theo từng nhịp để game thấy con trỏ đi
        cùng nút trái đang giữ.
        """
        if not self.hwnd:
            return False
        rx, ry = self._client_xy(base_x, base_y)
        tx, ty = self._client_xy(to_x, to_y)
        targets = [self.hwnd]
        if self.child_hwnd and self.child_hwnd != self.hwnd:
            targets.append(self.child_hwnd)
        hook = self._get_hook()

        def _virt(cx, cy):
            if hook is None:
                return
            try:
                sx, sy = win32gui.ClientToScreen(self.hwnd,
                                                 (int(cx), int(cy)))
                hook.set_virtual(sx, sy)
            except Exception:
                pass

        lp = win32api.MAKELONG(int(rx) & 0xFFFF, int(ry) & 0xFFFF)
        try:
            _virt(rx, ry)
            self._fake_activate()
            for t in targets:
                win32api.PostMessage(t, win32con.WM_MOUSEMOVE, 0, lp)
            time.sleep(0.03)
            for t in targets:
                win32api.PostMessage(t, win32con.WM_LBUTTONDOWN,
                                     win32con.MK_LBUTTON, lp)
            time.sleep(max(0.02, hold))
            n = max(2, int(steps))
            mlp = lp
            for i in range(1, n + 1):
                cx = int(rx + (tx - rx) * i / n)
                cy = int(ry + (ty - ry) * i / n)
                _virt(cx, cy)
                mlp = win32api.MAKELONG(cx & 0xFFFF, cy & 0xFFFF)
                for t in targets:
                    win32api.PostMessage(t, win32con.WM_MOUSEMOVE,
                                         win32con.MK_LBUTTON, mlp)
                time.sleep(max(0.015, hold))
            time.sleep(0.05)
            for t in targets:
                win32api.PostMessage(t, win32con.WM_LBUTTONUP, 0, mlp)
            if hook is not None:
                time.sleep(0.06)
            return True
        except Exception as e:
            logging.error(
                f"[PC] Lỗi kéo ngầm ({rx},{ry})->({tx},{ty}): {e}")
            return False
        finally:
            if hook is not None:
                hook.disable()

    def _get_hook(self):
        """Lazy tạo + attach CursorHook cho cửa sổ hiện tại."""
        if not self.virtual_cursor or not self.hwnd:
            return None
        if self._hook is None:
            try:
                from pc_inject import CursorHook
            except Exception as e:
                logging.warning(f"[PC] Không import được pc_inject: {e}")
                self.virtual_cursor = False
                return None
            self._hook = CursorHook(self.hwnd)
            if not self._hook.attach():
                self._hook = None
                self.virtual_cursor = False   # thất bại -> không thử lại
                return None
        return self._hook

    def _fake_activate(self):
        """Đánh thức cửa sổ game ở mức message (không cướp focus thật).

        Unity bỏ qua click khi cửa sổ không active. Post WM_ACTIVATE + WM_SETFOCUS
        để WndProc của game tưởng nó đang active → EventSystem xử lý sự kiện.
        Foreground window thật của người dùng KHÔNG đổi.
        """
        if not self.hwnd:
            return
        try:
            win32api.PostMessage(self.hwnd, win32con.WM_ACTIVATE, 1, 0)
            win32api.PostMessage(self.hwnd, win32con.WM_SETFOCUS, 0, 0)
        except Exception:
            pass

    def _click_background(self, rx, ry, hold=0.06):
        """Click ngầm qua PostMessage — không chiếm chuột.

        PostMessage chỉ gửi được SỰ KIỆN bấm; game Unity tự đọc vị trí chuột
        vật lý (GetCursorPos) để xác định điểm chạm nên phải hook "chuột ảo"
        trỏ về tọa độ đích (client -> screen) trước khi bấm.
        """
        targets = [self.hwnd]
        if self.child_hwnd and self.child_hwnd != self.hwnd:
            targets.append(self.child_hwnd)
        lp = win32api.MAKELONG(int(rx), int(ry))

        hook = self._get_hook()
        if hook is not None:
            try:
                sx, sy = win32gui.ClientToScreen(self.hwnd, (int(rx), int(ry)))
                if not hook.set_virtual(sx, sy):
                    hook = None
            except Exception:
                hook = None

        try:
            for t in targets:
                self._fake_activate()
                win32api.PostMessage(t, win32con.WM_MOUSEMOVE, 0, lp)
                time.sleep(0.02)
                win32api.PostMessage(t, win32con.WM_LBUTTONDOWN,
                                     win32con.MK_LBUTTON, lp)
                time.sleep(max(0.02, hold))
                win32api.PostMessage(t, win32con.WM_LBUTTONUP, 0, lp)
            if hook is not None:
                # Giữ chuột ảo thêm 1 nhịp để game kịp xử lý message
                time.sleep(0.06)
            return True
        except Exception as e:
            logging.error(f"[PC] Lỗi click ngầm ({rx},{ry}): {e}")
            return False
        finally:
            if hook is not None:
                hook.disable()

    def _click_real(self, rx, ry, hold=0.06):
        """Click thật tại tọa độ client (đưa cửa sổ lên trước)."""
        left, top, _, _ = self.client_rect_screen()
        return self._click_real_at(left + rx, top + ry, hold)

    def _click_real_at(self, sx, sy, hold=0.06):
        try:
            win32api.SetCursorPos((int(sx), int(sy)))
            time.sleep(0.03)
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            time.sleep(max(0.02, hold))
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            return True
        except Exception as e:
            logging.error(f"[PC] Lỗi click thật ({sx},{sy}): {e}")
            return False

    # --------------------------------------------------------
    # BÀN PHÍM & GÕ CHỮ
    # --------------------------------------------------------
    def _post_key(self, target, vk_code, up=False, send=False):
        """Gửi WM_KEYDOWN/UP kèm scan code chuẩn (Unity cần lParam đúng).

        send=True dùng SendMessageTimeout (vào thẳng WndProc, KHÔNG qua
        TranslateMessage) → không sinh WM_CHAR nên phím tắt như Ctrl+C
        không chèn ký tự 'c' đè mất vùng chọn trong ô chat.
        """
        try:
            sc = win32api.MapVirtualKey(vk_code, 0) & 0xFF
        except Exception:
            sc = 0
        lparam = 1 | (sc << 16) | (0xC0000000 if up else 0)
        msg = win32con.WM_KEYUP if up else win32con.WM_KEYDOWN
        if send:
            try:
                win32gui.SendMessageTimeout(
                    target, msg, vk_code, lparam, 0x0002, 2000)
                return
            except Exception:
                pass
        win32api.PostMessage(target, msg, vk_code, lparam)

    def press_key(self, vk_code):
        """Nhấn 1 phím (mã VK). Enter=0x0D, Escape=0x1B."""
        if not self.hwnd:
            return False
        if self.click_mode == "real":
            self.ensure_foreground()
            try:
                win32api.keybd_event(vk_code, 0, 0, 0)
                time.sleep(0.05)
                win32api.keybd_event(vk_code, 0, win32con.KEYEVENTF_KEYUP, 0)
                return True
            except Exception as e:
                logging.error(f"[PC] Lỗi nhấn phím {vk_code}: {e}")
                return False
        targets = [self.hwnd]
        if self.child_hwnd and self.child_hwnd != self.hwnd:
            targets.append(self.child_hwnd)
        try:
            self._fake_activate()
            for t in targets:
                self._post_key(t, vk_code, up=False)
                time.sleep(0.03)
                self._post_key(t, vk_code, up=True)
            return True
        except Exception as e:
            logging.error(f"[PC] Lỗi nhấn phím ngầm {vk_code}: {e}")
            return False

    def ctrl_combo(self, vk_code):
        """Ctrl+<vk> ngầm (Ctrl+A chọn hết, Ctrl+C copy...).

        Unity kiểm tra modifier bằng GetKeyState → nhờ hook Frida giả trạng
        thái Ctrl, còn phím đích gửi bằng WM_KEYDOWN/UP có scan code.
        Không có Frida thì fallback sang bàn phím thật (không đụng chuột).
        """
        if not self.hwnd:
            return False
        if self.click_mode == "real":
            return self.ctrl_combo_real(vk_code)
        hook = self._get_hook()
        if hook is None or not hook.set_ctrl(True):
            return self.ctrl_combo_real(vk_code)
        targets = [self.hwnd]
        if self.child_hwnd and self.child_hwnd != self.hwnd:
            targets.append(self.child_hwnd)
        try:
            self._fake_activate()
            for t in targets:
                self._post_key(t, win32con.VK_CONTROL, up=False, send=True)
            time.sleep(0.04)
            for t in targets:
                self._post_key(t, vk_code, up=False, send=True)
            time.sleep(0.06)
            for t in targets:
                self._post_key(t, vk_code, up=True, send=True)
            time.sleep(0.04)
            for t in targets:
                self._post_key(t, win32con.VK_CONTROL, up=True, send=True)
            time.sleep(0.06)
            return True
        except Exception as e:
            logging.error(f"[PC] Lỗi Ctrl+{vk_code} ngầm: {e}")
            return False
        finally:
            hook.set_ctrl(False)

    def ctrl_combo_real(self, vk_code):
        """Ctrl+<vk> bằng bàn phím thật (dùng khi message ngầm bị game bỏ qua).

        Chỉ chiếm bàn phím trong ~0.2s: đưa game lên trước, gửi phím, rồi trả
        foreground về cửa sổ trước đó. Chuột KHÔNG bị đụng tới.
        """
        if not self.hwnd:
            return False
        prev = win32gui.GetForegroundWindow()
        try:
            self.ensure_foreground()
            time.sleep(0.08)
            win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
            time.sleep(0.03)
            win32api.keybd_event(vk_code, 0, 0, 0)
            time.sleep(0.05)
            win32api.keybd_event(vk_code, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.03)
            win32api.keybd_event(win32con.VK_CONTROL, 0,
                                 win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.06)
            return True
        except Exception as e:
            logging.error(f"[PC] Lỗi Ctrl+{vk_code} thật: {e}")
            return False
        finally:
            if prev and prev != self.hwnd:
                try:
                    win32gui.SetForegroundWindow(prev)
                except Exception:
                    pass

    def press_enter(self):
        return self.press_key(win32con.VK_RETURN)

    def press_escape(self):
        return self.press_key(win32con.VK_ESCAPE)

    def _set_clipboard(self, text):
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()

    def type_text(self, text):
        """Gõ text (ngầm = WM_CHAR; thật = clipboard + Ctrl+V)."""
        if not self.hwnd:
            return False
        if self.type_mode == "real":
            self.ensure_foreground()
            try:
                self._set_clipboard(text)
                time.sleep(0.05)
                win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
                win32api.keybd_event(ord("V"), 0, 0, 0)
                time.sleep(0.04)
                win32api.keybd_event(ord("V"), 0, win32con.KEYEVENTF_KEYUP, 0)
                win32api.keybd_event(win32con.VK_CONTROL, 0,
                                     win32con.KEYEVENTF_KEYUP, 0)
                return True
            except Exception as e:
                logging.error(f"[PC] Lỗi gõ chữ thật: {e}")
                return False
        # background: WM_CHAR từng ký tự
        targets = [self.hwnd]
        if self.child_hwnd and self.child_hwnd != self.hwnd:
            targets.append(self.child_hwnd)
        try:
            self._fake_activate()
            for ch in text:
                for t in targets:
                    win32api.PostMessage(t, win32con.WM_CHAR, ord(ch), 0)
                time.sleep(0.015)
            return True
        except Exception as e:
            logging.error(f"[PC] Lỗi gõ chữ ngầm: {e}")
            return False


# ============================================================
# REGISTRY CONTROLLER THEO HWND — hỗ trợ đa cửa sổ game
# ============================================================
_CONTROLLERS = {}
_LOCK = threading.Lock()


def controller_for_hwnd(hwnd):
    """Trả về controller riêng cho 1 hwnd (tạo mới nếu chưa có)."""
    if hwnd is None:
        return get_controller()
    with _LOCK:
        c = _CONTROLLERS.get(hwnd)
        if c is None:
            c = PCController()
            c.set_hwnd(hwnd)
            _CONTROLLERS[hwnd] = c
        return c


_DEFAULT = None


def get_controller():
    """Controller mặc định (dùng khi chưa gắn hwnd)."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = PCController()
    return _DEFAULT


def set_controller(ctrl):
    global _DEFAULT
    _DEFAULT = ctrl
