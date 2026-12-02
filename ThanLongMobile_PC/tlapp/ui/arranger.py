"""Xep cua so game ve mot rect 1280x720.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.context import *  # noqa: F401,F403


class PCWindowArranger(QThread):
    """Giữ MỌI cửa sổ game đúng 1280x720 tại CÙNG rect, xếp chồng nhau.

    Game PC (Unity) kẹp cửa sổ ở đúng 1280x720 — SetWindowPos nhỏ hơn bị
    game trả về 1280x720, nên không thể "thu nhỏ vào ô SUB". Vì vậy:

    - MAIN (acc đang chọn): 1280x720 tại ô game, nằm trên cùng, nhận chuột.
    - Các acc khác: cùng rect, đẩy xuống ĐÁY z-order + click-through →
      PrintWindow vẫn chụp được, PostMessage vẫn điều khiển được, nhưng
      không bao giờ nuốt click chuột và không che MAIN.
    - Bấm thẻ SUB trong tool = đổi acc active (chỉ đổi khung hiển thị,
      KHÔNG gửi thao tác vào nhân vật).
    - Tool bị minimize / người dùng sang app khác → đẩy toàn bộ game ra
      ngoài màn hình.
    """

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._running = True
        self._orig_styles = {}
        self._orig_exstyles = {}
        self._orig_rects = {}
        self._orig_zoomed = {}
        self._ensured = set()
        self._lock = threading.Lock()
        self._pending_restore = set()
        self._parked = set()
        self._active_last = None

    def _interruptible_sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if not self._running:
                return False
            time.sleep(0.05)
        return True

    def _make_borderless(self, hwnd, click_through=False):
        try:
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            exstyle = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if hwnd not in self._orig_styles:
                self._orig_styles[hwnd] = style
                self._orig_exstyles[hwnd] = exstyle
                self._orig_rects[hwnd] = win32gui.GetWindowRect(hwnd)
                try:
                    show_cmd = win32gui.GetWindowPlacement(hwnd)[1]
                    self._orig_zoomed[hwnd] = (
                        show_cmd == win32con.SW_SHOWMAXIMIZED)
                except Exception:
                    self._orig_zoomed[hwnd] = False
            new_style = style & ~(win32con.WS_CAPTION
                                  | win32con.WS_THICKFRAME
                                  | win32con.WS_SYSMENU
                                  | win32con.WS_MAXIMIZEBOX)
            # Cửa sổ game LUÔN nhận chuột thật (không click-through) để người
            # dùng vẫn thao tác nhân vật khi acc đang auto; lớp overlay phủ
            # bên trên mới là click-through. Bot bấm bằng PostMessage.
            new_exstyle = exstyle | win32con.WS_EX_LAYERED
            if click_through:
                new_exstyle |= win32con.WS_EX_TRANSPARENT
            else:
                new_exstyle &= ~win32con.WS_EX_TRANSPARENT
            changed = False
            if new_style != style:
                win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, new_style)
                changed = True
            if new_exstyle != exstyle:
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, new_exstyle)
                changed = True
            if changed:
                # SWP_NOACTIVATE: đổi style KHÔNG được kéo focus sang cửa sổ
                # game (nếu không, mỗi lần đổi acc focus nhảy khỏi tool).
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                                      win32con.SWP_NOZORDER |
                                      win32con.SWP_NOACTIVATE |
                                      win32con.SWP_FRAMECHANGED)
                try:
                    win32gui.SetLayeredWindowAttributes(
                        hwnd, 0, 255, win32con.LWA_ALPHA)
                except Exception:
                    pass
        except Exception:
            pass

    def _restore_window(self, hwnd):
        try:
            if hwnd not in self._orig_styles:
                return
            win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE,
                                   self._orig_styles[hwnd])
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE,
                                   self._orig_exstyles[hwnd])
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                                  win32con.SWP_NOACTIVATE |
                                  win32con.SWP_FRAMECHANGED)
            rect = self._orig_rects.get(hwnd)
            if rect:
                # GetWindowRect trả (left, top, right, bottom) — phải quy ra
                # kích thước, nếu không cửa sổ sẽ phình to mỗi lần khôi phục.
                l, t, r, b = rect
                win32gui.SetWindowPos(hwnd, 0, l, t, r - l, b - t,
                                      win32con.SWP_NOACTIVATE |
                                      win32con.SWP_FRAMECHANGED)
            if self._orig_zoomed.get(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            self._orig_styles.pop(hwnd, None)
            self._orig_exstyles.pop(hwnd, None)
            self._orig_rects.pop(hwnd, None)
            self._orig_zoomed.pop(hwnd, None)
            self._parked.discard(hwnd)
        except Exception:
            pass

    def restore_now(self, hwnd):
        with self._lock:
            self._pending_restore.add(hwnd)

    def promote_now(self, hwnd):
        """Đưa NGAY cửa sổ vừa chọn lên MAIN (không chờ vòng lặp 100ms).

        Chỉ đụng tới cửa sổ MỚI + cửa sổ VỪA MẤT active. Trước đây hàm này
        đặt lại z-order + style cho cả 6 cửa sổ Unity (layered 1280x720) ngay
        trong nhịp click → DWM phải dựng lại toàn bộ, thấy rõ hiện tượng
        khựng mỗi lần đổi tab. Các acc còn lại đã ở đáy + click-through từ
        trước; vòng lặp arranger tự chỉnh nếu có cửa sổ bị lệch.
        """
        if win32gui is None or not hwnd:
            return
        mw = self.main_window
        try:
            if not win32gui.IsWindow(hwnd):
                return
            rect = mw.main_rect()
            if rect is None:
                return
            x, y = rect[0], rect[1]
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
            prev = self._active_last
            if prev == hwnd and not self._needs_place(hwnd, x, y):
                # Bấm lại đúng acc đang xem → chỉ cần bảo đảm nó nằm trên.
                win32gui.SetWindowPos(
                    hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                    win32con.SWP_NOACTIVATE)
            else:
                self._place_exact(hwnd, win32con.HWND_TOP, x, y)
                self._make_borderless(hwnd, click_through=False)
                if prev and prev != hwnd and win32gui.IsWindow(prev):
                    self._place_exact(prev, win32con.HWND_BOTTOM, x, y)
                    self._make_borderless(prev, click_through=True)
            self._active_last = hwnd
            self._parked.discard(hwnd)
        except Exception as e:
            logging.debug(f"[Arranger] promote_now: {e}")

    @staticmethod
    def _needs_place(hwnd, x, y):
        """True nếu cửa sổ lệch vị trí / sai cỡ client / chưa TOPMOST.

        Gọi SetWindowPos(HWND_TOPMOST) mỗi 100ms sẽ đẩy cửa sổ game lên
        ĐẦU dải topmost → che mất overlay (viền xanh + chữ chạy) của tool.
        """
        try:
            r = win32gui.GetWindowRect(hwnd)
            if (r[0], r[1]) != (x, y):
                return True
            ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if not (ex & win32con.WS_EX_TOPMOST):
                return True
            cw, ch = controller_for_hwnd(hwnd).client_size()
            return (cw, ch) != (GAME_FIXED_W, GAME_FIXED_H)
        except Exception:
            return True

    @staticmethod
    def _needs_place_bottom(hwnd, x, y):
        """True nếu cửa sổ phụ chưa đúng rect / vẫn còn TOPMOST.

        Gọi SetWindowPos(HWND_BOTTOM) mỗi 100ms cho mọi acc phụ làm Windows
        xếp lại z-order + repaint liên tục (dễ thấy chớp khi thao tác tay).
        Chỉ đặt lại khi thật sự lệch.
        """
        try:
            r = win32gui.GetWindowRect(hwnd)
            if (r[0], r[1]) != (x, y):
                return True
            ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if ex & win32con.WS_EX_TOPMOST:
                return True
            cw, ch = controller_for_hwnd(hwnd).client_size()
            return (cw, ch) != (GAME_FIXED_W, GAME_FIXED_H)
        except Exception:
            return True

    def _place_exact(self, hwnd, insert_after, x, y):
        """Đặt cửa sổ sao cho CLIENT đúng 1280x720 (bù sai số viền).

        HWND_TOP → dùng dải TOPMOST để cửa sổ game luôn nổi trên cửa sổ tool
        (Qt vẽ đè lên vùng game khi được kích hoạt).
        HWND_BOTTOM → giữ nguyên ở đáy z-order (acc phụ, bị MAIN che).
        """
        if insert_after == win32con.HWND_TOP:
            insert_after = win32con.HWND_TOPMOST
        flags = win32con.SWP_SHOWWINDOW | win32con.SWP_NOACTIVATE
        try:
            win32gui.SetWindowPos(hwnd, insert_after, x, y,
                                  GAME_FIXED_W, GAME_FIXED_H, flags)
            for _ in range(2):
                cw, ch = controller_for_hwnd(hwnd).client_size()
                if (cw, ch) == (GAME_FIXED_W, GAME_FIXED_H):
                    break
                r = win32gui.GetWindowRect(hwnd)
                ww, wh = r[2] - r[0], r[3] - r[1]
                win32gui.SetWindowPos(
                    hwnd, insert_after, x, y,
                    ww + (GAME_FIXED_W - cw), wh + (GAME_FIXED_H - ch), flags)
        except Exception as e:
            logging.debug(f"[Arranger] place_exact: {e}")

    def _park_offscreen(self, hwnd):
        """Ẩn cửa sổ game (đẩy ra ngoài màn hình) mà vẫn render được.

        Đồng thời BỎ TOPMOST để cửa sổ game không thể nổi lên trên ứng dụng
        khác khi người dùng alt-tab (TOPMOST nằm ngoài màn hình vẫn có thể
        chớp lên trước trong lúc chuyển cửa sổ).
        """
        try:
            # Cửa sổ minimize -> PrintWindow chỉ trả ảnh 1x1 và bot không chụp
            # được màn hình. Bỏ minimize (không kích hoạt) rồi đẩy ra ngoài.
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
            elif hwnd in self._parked:
                # Game có thể tự kéo cửa sổ về desktop → kiểm tra lại thực tế,
                # nếu đã nằm trong màn hình thì đẩy ra lần nữa.
                try:
                    r = win32gui.GetWindowRect(hwnd)
                    if r[0] <= -19000 and r[1] <= -19000:
                        return
                except Exception:
                    return
            win32gui.SetWindowPos(
                hwnd, win32con.HWND_NOTOPMOST, -20000, -20000,
                GAME_FIXED_W, GAME_FIXED_H,
                win32con.SWP_NOACTIVATE)
            self._parked.add(hwnd)
        except Exception:
            pass

    def park_all_now(self):
        """Ẩn NGAY toàn bộ client (đẩy ra ngoài màn hình) khi mất focus tool."""
        if win32gui is None:
            return
        mw = self.main_window
        try:
            if getattr(mw, 'show_all_mode', False):
                return
            hwnds = mw.game_hwnds()
        except Exception:
            return
        with self._lock:
            for hwnd in hwnds:
                self._park_offscreen(hwnd)

    def run(self):
        if win32gui is None:
            logging.warning("[Arranger] Không import được win32 — dừng")
            return
        logging.info("[Arranger] started — dashboard MAIN + 3 SUB")

        while self._running:
            try:
                with self._lock:
                    pending = list(self._pending_restore)
                    self._pending_restore.clear()
                for hwnd in pending:
                    self._restore_window(hwnd)

                mw = self.main_window
                hwnds = mw.game_hwnds()
                if not mw.isVisible() or mw.isMinimized() or not hwnds:
                    for hwnd in hwnds:
                        self._park_offscreen(hwnd)
                    self._interruptible_sleep(0.1)
                    continue

                if mw.show_all_mode:
                    for hwnd in hwnds:
                        self._restore_window(hwnd)
                    self._interruptible_sleep(0.4)
                    continue

                alive = [h for h in hwnds if win32gui.IsWindow(h)]
                if not alive:
                    self._interruptible_sleep(0.1)
                    continue

                if not mw.game_area_visible():
                    for hwnd in alive:
                        self._park_offscreen(hwnd)
                    self._interruptible_sleep(0.1)
                    continue

                rect = mw.main_rect()
                if rect is None:
                    self._interruptible_sleep(0.1)
                    continue

                active = mw.active_hwnd
                if active not in alive:
                    active = alive[0]
                x, y = rect[0], rect[1]

                for hwnd in alive:
                    if win32gui.IsIconic(hwnd):
                        # KHÔNG dùng SW_RESTORE: nó kích hoạt cửa sổ game và
                        # giật focus khỏi tool khi người dùng vừa alt-tab về.
                        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)

                # MAIN đúng 1280x720, trên cùng + NHẬN chuột thật
                # Đang mở popup của tool: KHÔNG đụng z-order nữa, nếu không
                # SetWindowPos(HWND_TOPMOST) mỗi 100ms sẽ đẩy cửa sổ game
                # lên trên popup (popup bị che).
                modal = bool(getattr(mw, '_modal_popup', False))
                if not modal:
                    if self._needs_place(active, x, y):
                        self._place_exact(active, win32con.HWND_TOP, x, y)

                    # Các acc khác: giữ NGUYÊN 1280x720 tại CÙNG rect nhưng
                    # đẩy xuống ĐÁY z-order + click-through. Nhờ vậy:
                    #   - PrintWindow vẫn chụp được (cửa sổ nằm trong màn hình)
                    #   - PostMessage vẫn điều khiển được
                    #   - Không bao giờ nuốt click chuột của người dùng
                    #   - Không che MAIN (cùng rect, MAIN nằm trên)
                    for hwnd in alive:
                        if (hwnd != active
                                and self._needs_place_bottom(hwnd, x, y)):
                            self._place_exact(hwnd, win32con.HWND_BOTTOM, x, y)
                for hwnd in alive:
                    self._parked.discard(hwnd)

                # Chuẩn hoá kiểu cửa sổ SAU khi đã về đúng vị trí trên màn hình
                for hwnd in alive:
                    if hwnd not in self._ensured:
                        self._ensured.add(hwnd)
                        try:
                            controller_for_hwnd(hwnd).ensure_windowed()
                        except Exception:
                            pass
                    # Chỉ cửa sổ đang active nhận chuột; các acc khác
                    # click-through để click luôn rơi vào MAIN.
                    self._make_borderless(hwnd, click_through=(hwnd != active))
            except Exception as e:
                logging.debug(f"[Arranger] lỗi vòng lặp: {e}")

            if not self._interruptible_sleep(0.1):
                break

        for hwnd in list(self._orig_styles.keys()):
            self._restore_window(hwnd)
        logging.info("[Arranger] stopped")

    def stop(self):
        self._running = False


__all__ = [n for n in dir() if not n.startswith('__')]
