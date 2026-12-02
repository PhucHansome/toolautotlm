"""Thread nen cua UI: preview, quet ten, session, version.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.context import *  # noqa: F401,F403

from pc_controller import char_name_from_hwnd


class _LicenseSignalBridge(QObject):
    invalid = pyqtSignal(str)
    check_done = pyqtSignal(bool, dict)


class SubPreviewThread(QThread):
    """Chụp định kỳ cửa sổ các acc SUB để hiển thị trong ô SUB.

    Dùng PrintWindow (chỉ ĐỌC): không cần cửa sổ hiển thị, không đụng
    chuột, không giành focus, bot vẫn chạy bình thường.
    """

    frame_ready = pyqtSignal(int, object)   # hwnd, ảnh BGR đã thu nhỏ

    def __init__(self, window, interval=0.4, preview_w=640, parent=None):
        super().__init__(parent)
        self.window = window
        self.interval = float(interval)
        self.preview_w = int(preview_w)
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        while self._running:
            try:
                if not getattr(self.window, '_preview_on', False):
                    self.msleep(200)
                    continue
                subs = [h for h in list(self.window.sub_hwnds)
                        if win32gui is None or win32gui.IsWindow(h)]
                if not subs:
                    self.msleep(300)
                    continue
                for hwnd in subs:
                    if not self._running:
                        break
                    frame = controller_for_hwnd(hwnd)._capture_printwindow()
                    if frame is None or float(frame.mean()) <= 5.0:
                        continue
                    h, w = frame.shape[:2]
                    nh = max(1, int(h * self.preview_w / max(1, w)))
                    small = cv2.resize(frame, (self.preview_w, nh),
                                       interpolation=cv2.INTER_AREA)
                    self.frame_ready.emit(hwnd, small)
            except Exception as e:
                logging.debug(f"[SubPreview] lỗi vòng lặp: {e}")
            self.msleep(int(self.interval * 1000))


class CharNameScanThread(QThread):
    """Lấy tên nhân vật từ TIÊU ĐỀ cửa sổ game.

    Tiêu đề luôn có dạng "<Tên nhân vật> - Thần Long Mobile" nên không cần
    OCR HUD nữa: đọc GetWindowText là ra đúng tên, không chụp ảnh, không
    click, không cướp focus.
    """

    name_ready = pyqtSignal(int, str)     # hwnd, tên nhân vật

    def __init__(self, hwnds, parent=None):
        super().__init__(parent)
        self.hwnds = [int(h) for h in hwnds]
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        for hwnd in self.hwnds:
            if not self._running:
                return
            name = char_name_from_hwnd(hwnd)
            if name:
                self.name_ready.emit(hwnd, name)


class SessionCheckerThread(QThread):
    session_kicked = pyqtSignal(str, str)

    def __init__(self, username, token, parent=None):
        super().__init__(parent)
        self.username = username
        self.token = token
        self.is_running = True
        try:
            from config import SESSION_CHECK_INTERVAL
            self.CHECK_INTERVAL = float(SESSION_CHECK_INTERVAL)
        except Exception:
            self.CHECK_INTERVAL = 180.0

    def stop(self):
        self.is_running = False

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self.is_running:
                return False
            time.sleep(1.0)
        return True

    def run(self):
        logging.info(f"[Session] check mỗi {self.CHECK_INTERVAL}s "
                     f"cho user='{self.username}'")
        while self.is_running:
            if not self._interruptible_sleep(self.CHECK_INTERVAL):
                break
            if not self.is_running:
                break
            try:
                from api_client import check_tool_session
                result = check_tool_session(self.username, self.token)
                if not result.get('valid', True):
                    logging.warning(
                        f"[Session] BỊ KICK — reason={result.get('reason')}")
                    self.session_kicked.emit(
                        result.get('reason', 'KICKED'), 'KICKED')
                    return
            except Exception as e:
                logging.warning(f"[Session] check error: {e}")
        logging.info("[Session] dừng")


class VersionCheckThread(QThread):
    force_update_signal = pyqtSignal(str, str)

    def __init__(self, current_version):
        super().__init__()
        self.current_version = current_version
        self.is_running = True

    def run(self):
        for _ in range(180):
            if not self.is_running:
                return
            time.sleep(1)
        while self.is_running:
            from api_client import check_app_version
            res = check_app_version(self.current_version)
            if res.get('status') == 'UPDATE_REQUIRED':
                self.force_update_signal.emit(res['msg'], res['url'])
                return
            for _ in range(300):
                if not self.is_running:
                    return
                time.sleep(1)

    def stop(self):
        self.is_running = False


class WindowSyncThread(QThread):
    """Chat hội tụ acc phụ về trưởng rồi bật đồng bộ của CHÍNH GAME
    ("Điều khiển đồng bộ PC").

    Luồng (user chốt 01/12):
      0. Mỗi acc chạy P1 (Tạo Quân Đoàn) trước các bước chat.
      1. Acc TRƯỞNG gửi vị trí hiện tại lên kênh Đoàn (@GOTO máy bay).
      2. Từng acc PHỤ dán lệnh đó + click dòng chat mới nhất → chạy về sát
         trưởng (chờ đứng yên 2 lần sau 5 s khởi động), rồi bỏ tích
         "Chạm để di chuyển" + Bật Sync.
      3. Acc TRƯỞNG sau cùng: tích "Chạm để di chuyển" + "Đặt cửa sổ này
         điều khiển".
    Toàn bộ thao tác bằng click ngầm (không chiếm chuột). Mỗi bước giãn
    cách 1.5s.
    """

    log_line = pyqtSignal(str, str)      # msg, level
    finished_run = pyqtSignal(bool)      # tất cả OK?

    def __init__(self, subs, controller, tag_fn=None, parent=None):
        super().__init__(parent)
        self.subs = [int(h) for h in subs]
        self.controller = int(controller) if controller is not None else None
        self.tag_fn = tag_fn
        self._running = True

    def stop(self):
        self._running = False

    def _log(self, msg, level="ACTION"):
        self.log_line.emit(msg, level)
        # Nhật ký UI không ghi ra file → mirror sang app_pc.log để theo dõi.
        try:
            (logging.warning if level in ("WARNING", "ERROR", "CRITICAL")
             else logging.info)(f"[WindowSync] {msg}")
        except Exception:
            pass

    def _tag(self, hwnd):
        return (self.tag_fn(hwnd) if self.tag_fn
                else f"0x{int(hwnd):X}")

    def run(self):
        from tlapp.core.pc_converge import ChatConverge
        from tlapp.core.pc_sync import WindowSync

        ok_all = True
        stop = lambda: not self._running

        # ── 1. Trưởng: P1 rồi chat vị trí hiện tại lên kênh Đoàn ────
        pos_cmd = None
        if self.controller is not None:
            if not self._running:
                self.finished_run.emit(False)
                return
            self._log(f"👑 Trưởng {self._tag(self.controller)}: P1 + gửi vị "
                      f"trí hiện tại lên kênh Đoàn", "ACTION")
            try:
                conv = ChatConverge(self.controller, log=self._log,
                                    stop_check=stop)
                if not conv.run_p1():
                    self.finished_run.emit(False)
                    return
                pos_cmd = conv.send_position()
            except Exception as e:
                self._log(f"   ❌ Lỗi gửi vị trí trưởng: {e}", "ERROR")
                pos_cmd = None
            if not pos_cmd:
                ok_all = False
                self._log("   ⚠️ Không lấy được vị trí trưởng — acc phụ bỏ "
                          "qua hội tụ, chỉ bật sync", "WARNING")

        # ── 2. Từng phụ: P1 → hội tụ → bật sync ─────────────────────
        for hwnd in self.subs:
            if not self._running:
                ok_all = False
                break
            tag = self._tag(hwnd)
            self._log(f"🧑‍🤝‍🧑 Acc phụ {tag}: P1", "ACTION")
            try:
                conv = ChatConverge(hwnd, log=self._log, stop_check=stop)
                if not conv.run_p1():
                    ok_all = False
                    break
            except Exception as e:
                ok_all = False
                self._log(f"   ❌ Lỗi P1 {tag}: {e}", "ERROR")
            if pos_cmd:
                self._log(f"➡️ Hội tụ acc phụ {tag} về {pos_cmd}", "ACTION")
                try:
                    conv = ChatConverge(hwnd, log=self._log, stop_check=stop)
                    ok_conv = conv.goto(pos_cmd)
                except Exception as e:
                    self._log(f"   ❌ Lỗi hội tụ {tag}: {e}", "ERROR")
                    ok_conv = False
                if not ok_conv:
                    ok_all = False
                    self._log(f"   ⚠️ {tag}: chưa xác nhận tới sát trưởng — "
                              f"vẫn bật sync", "WARNING")
            self._log(f"🎥 Đồng bộ góc nhìn — acc phụ: {tag}", "ACTION")
            try:
                ws = WindowSync(hwnd, log=self._log, stop_check=stop)
                ok = ws.run_sub()
            except Exception as e:
                self._log(f"   ❌ Lỗi {tag}: {e}", "ERROR")
                ok = False
            if not ok:
                ok_all = False

        # ── 3. Trưởng sau cùng: đặt điều khiển ──────────────────────
        if self.controller is not None and self._running:
            tag = self._tag(self.controller)
            self._log(f"🎥 Đồng bộ góc nhìn — acc trưởng: {tag}", "ACTION")
            try:
                ws = WindowSync(self.controller, log=self._log, stop_check=stop)
                ok = ws.run_main()
            except Exception as e:
                self._log(f"   ❌ Lỗi {tag}: {e}", "ERROR")
                ok = False
            if not ok:
                ok_all = False
        self.finished_run.emit(ok_all)


__all__ = [n for n in dir() if not n.startswith('__')]
