"""Dồn vàng khoá — vòng giao dịch tự động (bước 3).

Dùng đúng chuỗi 12 bước đã kiểm chứng live bằng 🤝 Test GD
(screenshots/trade_test/20261122_170806 — 6 vòng / 44 món):
phụ mở Đội ngũ → chọn trưởng → dò avatar thẻ mục tiêu → dò "Giao dịch"
→ trưởng Xác nhận → phụ Trang bị + nạp "Đặt lên" → phụ Khóa → trưởng
Khóa → phụ Giao dịch → trưởng Giao dịch → chờ cửa sổ đóng.

Khác harness: 2 luồng bot chạy song song nên thứ tự Khóa/Giao dịch đồng
bộ qua cờ runtime (tlapp.state.runtime) thay vì wait cứng. Mọi click là
PostMessage ngầm tại toạ độ 1280x720; dò mẫu ảnh trước khi click.
"""
import os
import time

import cv2
import numpy as np

from tlapp.bot.context import *  # noqa: F401,F403
from tlapp.bot.trade_card import find_target_card
from tlapp.paths import resource_path, writable_path
from tlapp.state.runtime import (
    clear_pool_trade_flags,
    get_pool_leader_ready,
    get_pool_trade_flag,
    pool_trip_owner,
    release_pool_trip,
    set_pool_trade_flag,
)

# Toạ độ đo live trên client 1280x720 (run 20261122_170806).
_PANEL_TAB = (146, 215)          # tab Đội ngũ ở panel trái
_PANEL_ARROW = (22, 462)         # mũi tên ">>" khi bảng trái thu gọn
_FIRST_AVATAR = (22, 252)        # avatar dòng đầu = nhóm trưởng
_EQUIP_TAB = (796, 152)          # tab Trang bị trong cửa sổ giao dịch
_FIRST_ITEM = (694, 196)         # ô đồ đầu tiên của danh sách
_LOCK_BTN = (583, 624)           # nút Khóa
_DO_BTN = (430, 624)             # nút Giao dịch
_WINDOW_CLOSE = (1096, 124)      # X đóng cửa sổ giao dịch

# Dò ảnh — mẫu + vùng + ngưỡng giống 🤝 Test GD (đã kiểm chứng live).
# Thẻ mục tiêu nhận theo VÀNH TRÒN VÀNG (tlapp/bot/trade_card.py) vì avatar
# mỗi nhân vật một khác — không dùng mẫu mặt.
_CARD_WAIT_S = 5.0

# Popup "Đồng bộ PC" (game) nằm giữa trên, che vùng thẻ mục tiêu: đo trên
# ảnh thật 22/11 popup này hiện đúng ô X (541,64), mẫu khớp 1.000 khi có /
# ≤0.55 khi không; phủ lên thẻ thì cả mẫu mặt lẫn vành vàng đều trượt.
_SYNC_CLOSE_TEMPLATE = "sync_popup_close.png"
_SYNC_CLOSE_ROI = (450, 20, 830, 160)
_SYNC_CLOSE_THRESHOLD = 0.90

# Tab "Đội ngũ" ở panel trái: tab đang mở có nền đỏ, tab kia nền vàng nhạt
# (đo live 2026-11-24: mở ~1885 px đỏ trong ROI, đóng 0).
_TEAM_TAB_ROI = (100, 200, 195, 238)
_TEAM_TAB_RED_MIN = 300
_PANEL_TAB_TRIES = 3

_MENU_TEMPLATE = "trade_giao_dich.png"
_MENU_ROI = (495, 185, 735, 465)
_MENU_THRESHOLD = 0.85
_SCROLL_DRAG = (600, 330, 600, 200)   # kéo danh sách (game bỏ qua con lăn)

_CONFIRM_TEMPLATE = "trade_confirm_btn.png"
_CONFIRM_THRESHOLD = 0.90

# Hộp "Thông báo" giữa màn hình (vd "Quá lâu nhưng đối phương không phản
# hồi" khi trưởng chưa trả lời) — nút Xác nhận xanh phẳng KHÁC mẫu
# trade_confirm_btn (nền nút tối + viền mảnh), nên dò theo màu:
# đo trên ảnh live 24/11: bbox 81×22 tại (592..672, 433..455) hệ 720
# → tâm ~(632, 444); nền hộp phía trên nút phẳng BGR ≈ (144,163,181).
_NOTICE_BTN_ROI = (460, 370, 830, 520)
_NOTICE_BTN_W = (55, 120)
_NOTICE_BTN_H = (16, 36)
_NOTICE_BODY_DY = 90          # điểm kiểm nền hộp: (cx, cy-90)
_NOTICE_BODY_MEAN_MIN = (120, 130, 140)   # B, G, R
_NOTICE_BODY_MEAN_MAX = (235, 240, 245)
_NOTICE_BODY_STD_MAX = 28.0
_NOTICE_MAX_RESEND = 3        # số lần gửi lại lời mời sau khi hết thời gian

# Băng đỏ "GIAO DỊCH TỰ ĐỘNG HỦY VÌ DỮ LIỆU GIAO DỊCH KHÔNG ĐỒNG BỘ" khi
# game từ chối giao dịch (live 29/11 14:27: túi trưởng o0NVT0o đầy —
# "Túi đồ của người chơi o0NVT0o không đủ chỗ trống"). Chữ đỏ tươi trải
# ngang ~370 px ở dải y≈96–107 hệ 720; cửa sổ còn mở 1–3 s rồi tự đóng
# nên phải dò xen trong vòng poll Giao dịch. Giai đoạn 1: CHỈ GHI LOG.
_CANCEL_BANNER_ROI = (450, 90, 835, 112)
_CANCEL_RED_MIN_PIX = 120      # pixel đỏ tối thiểu (~7% diện tích ROI)
_CANCEL_RED_SPREAD_MIN = 250   # bề ngang trải chữ tối thiểu (px hệ 720)

_DAT_LEN_TEMPLATE = "trade_dat_len.png"
# Mẫu chỉ cắt CHỮ "Đặt lên" (42×26): icon phím tắt F8/F4 trong suốt có thể
# nằm đè bên trái hoặc bên phải nút, nên mẫu cả nút trượt còn 0.75 (đo ảnh
# 15:13 hôm nay, F8 nằm trong nút). Mẫu chữ: 1.000 đúng nút, cao nhất ngoài
# nút 0.698 ("Chưa Khóa") → ngưỡng 0.85, dò đa tỉ lệ nhẹ.
_DAT_LEN_THRESHOLD = 0.85
_DAT_LEN_SCALES = (0.95, 1.00, 1.05)
_DAT_LEN_WAIT_S = 2.0

# Tab "Trang bị": tab đang mở nền nâu đậm (kênh B ~16), tab thường nền be
# (B ~150) — đo trên ảnh run 20261122_170806.
_EQUIP_TAB_ROI = (757, 140, 836, 166)
_EQUIP_TAB_BLUE_MAX = 70
_EQUIP_TAB_TRIES = 2

# Mẫu cắt từ ảnh run 20261122_170806:
# - trade_window_tabs.png (tab "Bảo thạch"): 1.000 ở mọi ảnh mở cửa sổ
#   giao dịch, ≤ 0.197 khi cửa sổ đóng/không mở → ngưỡng 0.85.
# - trade_giao_dich_ready.png (nút Giao dịch đỏ = đã Khóa): 0.999–1.000
#   khi bấm được, ≤ 0.776 khi còn xám → ngưỡng 0.95.
_WINDOW_TEMPLATE = "trade_window_tabs.png"
_WINDOW_ROI = (655, 125, 1075, 175)
_WINDOW_THRESHOLD = 0.85
_READY_TEMPLATE = "trade_giao_dich_ready.png"
_READY_ROI = (330, 590, 530, 660)
_READY_THRESHOLD = 0.95

# Sau khi bấm Khóa: nút Giao dịch giữa đỏ ⇔ bên mình đã khóa (ảnh live
# 22/11 + 28/11 — trưởng khóa xong nút đỏ dù phụ chưa khóa, và ngược lại).
# Chờ 3 s đọc lại; vẫn xám = Khóa bị reset (auto còn chạy — lỗi 28/11).
_SELF_LOCK_WAIT_S = 3.0

_PANEL_ARROW_ROI = (0, 430, 60, 490)
_PANEL_ARROW_MIN_PX = 120
_PANEL_OPEN_WAIT_S = 1.2

_FILL_MAX = 9                    # ô Bản thân 3×3
# Đo log 28/11: ~2.4 s/món do chờ cứng 1.0 s sau click ô đầu + 1.0 s sau
# "Đặt lên". Nút "Đặt lên" thực tế hiện trong 0.2–0.4 s → dò ngay mỗi
# 0.15 s, đọc lại 1–2 nhịp 0.1 s để chắc nút không còn trượt (bấm vào nút
# đang trượt = click mù), rồi bấm; nghỉ 0.35 s cho danh sách dồn ô.
_FILL_POLL_S = 0.15
_FILL_STABLE_S = 0.10
_FILL_STABLE_TRIES = 2
_FILL_STABLE_PX = 3
_FILL_STEP_S = 0.35
# Click ô đầu có thể bị game nuốt khi danh sách còn dồn ô sau khi đặt món
# trước (6 acc tải nặng) → dò "Đặt lên" trượt dù túi còn đồ. Thử lại vài
# lần trước khi kết luận hết túi (lỗi live 26/11: "Nạp 1/9" rồi bỏ cả lượt
# dù túi còn 13 món).
_FILL_MISS_RETRIES = 3
_FILL_RETRY_SETTLE_S = 0.35

# Chờ sau mỗi click ≥1 s — game có animation (menu trượt ra, thẻ mục tiêu
# hiện dần). Lỗi live 24/11 16:59: dò "Mục Giao dịch" lúc menu còn trượt
# (y=348 thay vì 360) → bấm 3 lượt đều không mở được cửa sổ, mất lượt GD.
_STEP_S = 1.0
_WINDOW_WAIT_S = 20.0            # chờ cửa sổ giao dịch mở
# Cửa sổ khớp mẫu tab NGAY khi còn trượt vào (live 28/11 23:27): bấm tab
# Trang bị lúc đó xuyên qua cửa sổ xuống map → nhân vật chạy xa, cửa sổ tự
# đóng giữa lúc nạp (được 2/9 món). Chờ cửa sổ hiện xong 1–3 s rồi mới bấm.
_WINDOW_SETTLE_S = 2.0
_CONFIRM_WAIT_S = 300.0          # trưởng chờ popup mỗi lượt
_SUB_LOCK_WAIT_S = 90.0          # trưởng chờ phụ Khóa
_LEADER_LOCK_WAIT_S = 20.0       # phụ chờ trưởng Khóa
_DO_WAIT_S = 60.0                # poll Giao dịch tới khi cửa sổ đóng
_ROUND_GAP_S = 2.5
_TOAST_WAIT_S = 2.5


class BotPoolTrade:
    # ── hạ tầng: cửa sổ / mẫu ảnh / so khớp ────────────────────────
    def _pt_ctrl(self):
        ctrl = controller_for_hwnd(self.hwnd)
        ctrl.click_mode = "background"
        ctrl.allow_screen_fallback = False
        return ctrl

    def _pt_frame(self):
        try:
            return self._pt_ctrl()._capture_printwindow()
        except Exception as e:
            self._log(f"⚠️ Không chụp được cửa sổ game: {e}", "WARNING")
            return None

    def _pt_tpl(self, name):
        cache = getattr(self, "_pt_tpl_cache", None)
        if cache is None:
            cache = {}
            self._pt_tpl_cache = cache
        tpl = cache.get(name)
        if tpl is None:
            path = resource_path(os.path.join("templates", name))
            tpl = cv2.imread(path)
            if tpl is None:
                raise RuntimeError(f"Thiếu mẫu {path}")
            cache[name] = tpl
        return tpl

    @staticmethod
    def _pt_match(frame, tpl, roi, thr):
        """Ghép mẫu trong vùng roi (hệ 720) → (x, y, score) hệ 720."""
        if frame is None:
            return None
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = roi
        x1, y1 = max(0, int(x1 * kx)), max(0, int(y1 * ky))
        x2, y2 = min(fw, int(x2 * kx)), min(fh, int(y2 * ky))
        sub = frame[y1:y2, x1:x2]
        th, tw = tpl.shape[:2]
        if sub.shape[0] < th or sub.shape[1] < tw:
            return None
        res = cv2.matchTemplate(sub, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        if score < thr:
            return None
        return (int((x1 + loc[0] + tw / 2.0) / kx),
                int((y1 + loc[1] + th / 2.0) / ky), float(score))

    def _pt_locate(self, name, roi, thr, frame=None):
        if frame is None:
            frame = self._pt_frame()
        return self._pt_match(frame, self._pt_tpl(name), roi, thr)

    def _pt_locate_scaled(self, name, roi, thr, scales, frame=None):
        """Ghép mẫu đa tỉ lệ → (x, y, score, scale) tốt nhất; None nếu trượt."""
        if frame is None:
            frame = self._pt_frame()
        if frame is None:
            return None
        tpl = self._pt_tpl(name)
        best = None
        for s in scales:
            t = tpl if s == 1.0 else cv2.resize(
                tpl, None, fx=s, fy=s,
                interpolation=cv2.INTER_AREA if s < 1.0 else cv2.INTER_LINEAR)
            pos = self._pt_match(frame, t, roi, thr)
            if pos and (best is None or pos[2] > best[2]):
                best = (pos[0], pos[1], pos[2], s)
        return best

    def _pt_equip_tab_active(self, frame=None):
        """Tab Trang bị đang mở? — nền tab nâu đậm, kênh B rất thấp."""
        if frame is None:
            frame = self._pt_frame()
        if frame is None:
            return False
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = _EQUIP_TAB_ROI
        x1, y1 = max(0, int(x1 * kx)), max(0, int(y1 * ky))
        x2, y2 = min(fw, int(x2 * kx)), min(fh, int(y2 * ky))
        sub = frame[y1:y2, x1:x2]
        return bool(sub.size) and float(sub[:, :, 0].mean()) < _EQUIP_TAB_BLUE_MAX

    def _pt_select_equip_tab(self):
        """Bấm tab Trang bị, log nếu chưa xác nhận mở (cửa sổ mở có animation
        nên lần bấm đầu có thể rơi vào lúc cửa sổ còn trượt). Không chặn
        luồng — bước nạp đồ vẫn tự quyết định hết đồ hay không."""
        for attempt in range(_EQUIP_TAB_TRIES):
            self._pt_ctrl().click_720(*_EQUIP_TAB)
            if not self._sleep(_STEP_S):
                return False
            if self._pt_equip_tab_active():
                return True
            self._log(f"⚠️ Tab Trang bị chưa mở — bấm lại "
                      f"({attempt + 1}/{_EQUIP_TAB_TRIES})", "WARNING")
        self._pt_dump_frame("pool_trade_tab_fail.png")
        self._log("⚠️ Tab Trang bị chưa xác nhận mở — vẫn chạy tiếp nạp đồ",
                  "WARNING")
        return True

    def _pt_window_open(self, frame=None):
        return bool(self._pt_locate(_WINDOW_TEMPLATE, _WINDOW_ROI,
                                    _WINDOW_THRESHOLD, frame))

    def _pt_arrow_visible(self, frame):
        """Bảng trái đang thu gọn? — dò mũi tên vàng ">>" mép trái."""
        if frame is None:
            return False
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = _PANEL_ARROW_ROI
        x1, y1 = max(0, int(x1 * kx)), max(0, int(y1 * ky))
        x2, y2 = min(fw, int(x2 * kx)), min(fh, int(y2 * ky))
        sub = frame[y1:y2, x1:x2]
        mask = cv2.inRange(sub, (0, 110, 150), (130, 235, 255))
        return cv2.countNonZero(mask) >= _PANEL_ARROW_MIN_PX

    def _pt_team_tab_active(self, frame=None):
        """Tab "Đội ngũ" đang mở? — tab mở có nền đỏ, tab kia nền vàng."""
        if frame is None:
            frame = self._pt_frame()
        if frame is None:
            return False
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = _TEAM_TAB_ROI
        x1, y1 = max(0, int(x1 * kx)), max(0, int(y1 * ky))
        x2, y2 = min(fw, int(x2 * kx)), min(fh, int(y2 * ky))
        sub = frame[y1:y2, x1:x2]
        if sub.size == 0:
            return False
        hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (0, 120, 90), (8, 255, 255))
        mask |= cv2.inRange(hsv, (172, 120, 90), (180, 255, 255))
        return cv2.countNonZero(mask) >= _TEAM_TAB_RED_MIN

    def _pt_dump_frame(self, filename):
        """Lưu PrintWindow 1 lần khi bước giao dịch lỗi — để hậu kiểm."""
        try:
            frame = self._pt_frame()
            if frame is None:
                return
            path = writable_path(os.path.join("screenshots", filename))
            if cv2.imwrite(path, frame):
                self._log(f"📸 Ảnh chẩn đoán: {path}")
            else:
                self._log(f"⚠️ Không ghi được ảnh chẩn đoán {path}",
                          "WARNING")
        except Exception as e:
            self._log(f"⚠️ Lỗi lưu ảnh chẩn đoán: {e}", "WARNING")

    # ── các bước mở giao dịch (phụ) ───────────────────────────────
    def _pt_open_panel(self):
        ctrl = self._pt_ctrl()
        if self._pt_arrow_visible(self._pt_frame()):
            self._log("↔ Bảng trái thu gọn → bấm mũi tên mở rộng")
            ctrl.click_720(*_PANEL_ARROW)
            if not self._sleep(_PANEL_OPEN_WAIT_S):
                return False
            if self._pt_arrow_visible(self._pt_frame()):
                ctrl.click_720(*_PANEL_ARROW)
                if not self._sleep(_PANEL_OPEN_WAIT_S):
                    return False
        # Bấm tab tới khi tab đổi sang nền đỏ (đang mở) — click ngầm có
        # lần không ăn, trước đây bấm 1 lần rồi coi như xong.
        for attempt in range(_PANEL_TAB_TRIES):
            ctrl.click_720(*_PANEL_TAB)
            if not self._sleep(_STEP_S):
                return False
            if self._pt_team_tab_active():
                return True
            self._log(f"⚠️ Tab Đội ngũ chưa mở (lần {attempt + 1}/"
                      f"{_PANEL_TAB_TRIES}) — bấm lại", "WARNING")
        self._pt_dump_frame("pool_trade_panel_fail.png")
        self._log("✖ Không mở được tab Đội ngũ", "WARNING")
        return False

    def _pt_select_leader(self):
        self._pt_ctrl().click_720(*_FIRST_AVATAR)
        return self._sleep(_STEP_S)

    def _pt_close_sync_popup(self, frame=None):
        """Đóng popup "Đồng bộ PC" nếu đang che vùng thẻ mục tiêu."""
        if frame is None:
            frame = self._pt_frame()
        pos = self._pt_match(frame, self._pt_tpl(_SYNC_CLOSE_TEMPLATE),
                             _SYNC_CLOSE_ROI, _SYNC_CLOSE_THRESHOLD)
        if not pos:
            return False
        self._log(f"⊘ Popup Đồng bộ PC che thẻ — đóng ({pos[0]},{pos[1]})",
                  "WARNING")
        self._pt_ctrl().click_720(pos[0], pos[1])
        return self._sleep(_STEP_S)

    def _pt_open_menu(self):
        self._pt_close_sync_popup()
        deadline = time.time() + _CARD_WAIT_S
        last_reclick = time.time()
        while time.time() < deadline and not self._should_stop():
            frame = self._pt_frame()
            pos = find_target_card(frame)
            if pos:
                self._pt_ctrl().click_720(pos[0], pos[1])
                self._log(f"🖱 Thẻ mục tiêu ({pos[0]},{pos[1]} "
                          f"vành={pos[2]:.2f})")
                return self._sleep(_STEP_S)
            # Thẻ chưa hiện: popup che thì đóng; không thì click chọn
            # trưởng có thể chưa ăn → chọn lại (hoặc mở lại bảng).
            if time.time() - last_reclick >= 1.5:
                if self._pt_close_sync_popup(frame):
                    pass
                elif self._pt_team_tab_active(frame):
                    self._pt_ctrl().click_720(*_FIRST_AVATAR)
                elif not self._pt_open_panel():
                    return False
                last_reclick = time.time()
            if not self._sleep(0.3):
                return False
        self._pt_dump_frame("pool_trade_card_fail.png")
        self._log("✖ Không thấy thẻ mục tiêu (đã chọn trưởng?)", "WARNING")
        return False

    def _pt_locate_stable(self, name, roi, thr, tol=3, tries=6, pause=0.4):
        """Dò mẫu tới khi vị trí ĐỨNG YÊN mới trả về — chống animation.

        Menu Giao dịch trượt ra khi mở nên dò 1 lần rồi click ngay dễ bấm
        trúng vị trí tạm (lỗi live 24/11 16:59: dò ra y=348 thay vì 360 →
        không mở được cửa sổ qua 3 lượt). Trả None nếu không ổn định.
        """
        pos = self._pt_locate(name, roi, thr)
        if not pos:
            return None
        for _ in range(tries):
            if not self._sleep(pause):
                return None
            nxt = self._pt_locate(name, roi, thr)
            if not nxt:
                continue
            if abs(nxt[0] - pos[0]) <= tol and abs(nxt[1] - pos[1]) <= tol:
                return nxt
            pos = nxt
        return None

    def _pt_click_trade_menu(self):
        for attempt in range(3):
            pos = self._pt_locate_stable(
                _MENU_TEMPLATE, _MENU_ROI, _MENU_THRESHOLD)
            if pos:
                self._pt_ctrl().click_720(pos[0], pos[1])
                self._log(f"🖱 Mục Giao dịch ({pos[0]},{pos[1]} "
                          f"score={pos[2]:.2f}) — vị trí đã ổn định")
                return self._sleep(_STEP_S)
            # Đã thấy mục nhưng chưa đứng yên → chờ thêm, KHÔNG kéo danh
            # sách (kéo sẽ trượt mất mục đang hiện).
            if self._pt_locate(_MENU_TEMPLATE, _MENU_ROI, _MENU_THRESHOLD):
                self._log("… Mục Giao dịch còn trượt — chờ 1 s dò lại")
                if not self._sleep(1.0):
                    return False
                continue
            if attempt < 2:
                self._log("… Chưa thấy \"Giao dịch\" — kéo danh sách")
                self._pt_ctrl().drag_720(*_SCROLL_DRAG)
                if not self._sleep(1.0):
                    return False
        self._pt_dump_frame("pool_trade_menu_fail.png")
        self._log("✖ Không thấy mục \"Giao dịch\" trong menu", "WARNING")
        return False

    def _pt_wait_window(self, max_s, reconfirm=False, on_timeout=None,
                        extend_on_timeout=False):
        """Chờ cửa sổ giao dịch mở.

        reconfirm=True (trưởng): popup xin giao dịch còn hiện → bấm Xác
        nhận lại (yêu cầu 24/11: "nhấn rồi vẫn hiển thị thì nhấn tiếp").
        on_timeout (phụ): thấy hộp "Quá lâu nhưng đối phương không phản
        hồi" → bấm Xác nhận rồi gọi on_timeout() để gửi lại lời mời;
        extend_on_timeout=True thì mỗi lần gửi lại được tính lại thời hạn.
        """
        deadline = time.time() + max_s
        while time.time() < deadline and not self._should_stop():
            frame = self._pt_frame()
            if self._pt_window_open(frame):
                return True
            if reconfirm:
                pos = self._pt_match(frame, self._pt_tpl(_CONFIRM_TEMPLATE),
                                     (0, 0, 1280, 720),
                                     _CONFIRM_THRESHOLD)
                if pos:
                    self._pt_ctrl().click_720(pos[0], pos[1])
                    self._log(f"↻ Popup giao dịch vẫn hiện — bấm Xác nhận "
                              f"lại ({pos[0]},{pos[1]})", "WARNING")
                    if not self._sleep(_STEP_S):
                        return False
                    continue
            if on_timeout is not None:
                pos = self._pt_find_notice_btn(frame)
                if pos:
                    self._pt_ctrl().click_720(pos[0], pos[1])
                    self._log(f"✖ Hết thời gian chờ trả lời — bấm Xác nhận "
                              f"({pos[0]},{pos[1]})", "WARNING")
                    if not self._sleep(_STEP_S):
                        return False
                    if on_timeout() is False:
                        return False
                    if extend_on_timeout:
                        deadline = time.time() + max_s
                    continue
            if not self._sleep(0.5):
                return False
        return False

    def _pt_notice_body(self, frame, cx, cy):
        """Nền phía trên nút có phải nền hộp thoại phẳng (be nâu) không?"""
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        px, py = int(cx * kx), int((cy - _NOTICE_BODY_DY) * ky)
        half_w, half_h = int(80 * kx), int(8 * ky)
        top, bot = max(0, py - half_h), min(fh, py + half_h)
        left, right = max(0, px - half_w), min(fw, px + half_w)
        patch = frame[top:bot, left:right]
        if patch.size == 0:
            return False
        flat = patch.reshape(-1, 3).astype(int)
        mean = flat.mean(axis=0)
        std = float(flat.std(axis=0).max())
        mins, maxs = _NOTICE_BODY_MEAN_MIN, _NOTICE_BODY_MEAN_MAX
        return (std <= _NOTICE_BODY_STD_MAX
                and all(mins[i] <= mean[i] <= maxs[i] for i in range(3)))

    def _pt_find_notice_btn(self, frame):
        """Tìm nút Xác nhận của hộp "Thông báo" → (x, y) hệ 720 hoặc None.

        Dò màu nút xanh + lọc kích thước + xác nhận nền hộp thoại phẳng
        (loại nút/thanh xanh ngoài HUD và nền map).
        """
        if frame is None:
            return None
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = _NOTICE_BTN_ROI
        x1, y1 = max(0, int(x1 * kx)), max(0, int(y1 * ky))
        x2, y2 = min(fw, int(x2 * kx)), min(fh, int(y2 * ky))
        sub = frame[y1:y2, x1:x2]
        if sub.size == 0:
            return None
        b = sub[:, :, 0].astype(int)
        g = sub[:, :, 1].astype(int)
        r = sub[:, :, 2].astype(int)
        mask = ((g >= 115) & (g > b + 40) & (g > r + 12)).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                                np.ones((3, 3), np.uint8))
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            x, y, w, h = cv2.boundingRect(c)
            if not (_NOTICE_BTN_W[0] <= w <= _NOTICE_BTN_W[1]
                    and _NOTICE_BTN_H[0] <= h <= _NOTICE_BTN_H[1]):
                continue
            if not 2.0 <= w / max(1, h) <= 4.5:
                continue
            cx = int((x1 + x + w / 2.0) / kx)
            cy = int((y1 + y + h / 2.0) / ky)
            if self._pt_notice_body(frame, cx, cy):
                return (cx, cy)
        return None

    def _pt_trade_cancel_banner(self, frame):
        """Có băng đỏ "GIAO DỊCH TỰ ĐỘNG HỦY…" (game từ chối giao dịch)?

        Trưởng đầy túi → game hủy giao dịch rồi tự đóng cửa sổ, nên nếu
        chỉ nhìn "cửa sổ đóng" sẽ đọc nhầm là thành công (live 29/11
        14:27: phụ log 9/9 món còn trưởng báo "Túi đồ … không đủ chỗ
        trống"). Dò cụm chữ đỏ tươi trải ngang trong dải băng thông báo.
        """
        if frame is None:
            return False
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = _CANCEL_BANNER_ROI
        x1, y1 = max(0, int(x1 * kx)), max(0, int(y1 * ky))
        x2, y2 = min(fw, int(x2 * kx)), min(fh, int(y2 * ky))
        sub = frame[y1:y2, x1:x2]
        if sub.size == 0:
            return False
        b = sub[:, :, 0].astype(int)
        g = sub[:, :, 1].astype(int)
        r = sub[:, :, 2].astype(int)
        mask = (r >= 150) & (g <= 95) & (b <= 95)
        if int(mask.sum()) < _CANCEL_RED_MIN_PIX:
            return False
        cols = np.where(mask.any(axis=0))[0]
        if cols.size == 0:
            return False
        return int(cols[-1] - cols[0]) >= _CANCEL_RED_SPREAD_MIN

    # ── nạp đồ / Khóa / Giao dịch ────────────────────────────────
    def _pt_fill_items(self):
        placed = 0
        t0 = time.time()
        while placed < _FILL_MAX and not self._should_stop():
            # (694,196) khi cửa sổ đóng là map → không click mù.
            if not self._pt_window_open():
                self._log("⚠️ Cửa sổ giao dịch đóng giữa lúc nạp đồ",
                          "WARNING")
                break
            pos = None
            aborted = False
            for attempt in range(1, _FILL_MISS_RETRIES + 1):
                if not self._pt_window_open():
                    aborted = True
                    break
                self._pt_ctrl().click_720(*_FIRST_ITEM)
                deadline = time.time() + _DAT_LEN_WAIT_S
                while time.time() < deadline and not self._should_stop():
                    pos = self._pt_locate_scaled(
                        _DAT_LEN_TEMPLATE, (0, 0, 1280, 720),
                        _DAT_LEN_THRESHOLD, _DAT_LEN_SCALES)
                    if pos:
                        break
                    if not self._sleep(_FILL_POLL_S):
                        break
                if pos:
                    # Nút đã hiện nhưng có thể còn trượt — đọc lại tới khi
                    # đứng yên (≤3 px) mới bấm, nếu không là bấm ra ngoài.
                    for _ in range(_FILL_STABLE_TRIES):
                        if not self._sleep(_FILL_STABLE_S):
                            break
                        pos2 = self._pt_locate_scaled(
                            _DAT_LEN_TEMPLATE, (0, 0, 1280, 720),
                            _DAT_LEN_THRESHOLD, _DAT_LEN_SCALES)
                        if pos2 is None:
                            pos = None
                            break
                        still = (abs(pos2[0] - pos[0]) <= _FILL_STABLE_PX
                                 and abs(pos2[1] - pos[1]) <= _FILL_STABLE_PX)
                        pos = pos2
                        if still:
                            break
                if pos:
                    break
                if attempt < _FILL_MISS_RETRIES:
                    # placed == 0 = chưa đặt được món nào → nhiều khả năng
                    # tab đã hết đồ (kết thúc dồn bình thường), không phải
                    # lỗi dò nút.
                    self._log(
                        f"… Chưa thấy \"Đặt lên\" (lần {attempt}/"
                        f"{_FILL_MISS_RETRIES}) — click lại ô đầu",
                        "INFO" if placed == 0 else "WARNING")
                    if not self._sleep(_FILL_RETRY_SETTLE_S):
                        aborted = True
                        break
            if aborted:
                break
            if not pos:
                if placed == 0:
                    self._log("ℹ️ Không còn vật phẩm để đặt lên — hết đồ "
                              f"trong tab Trang bị", "INFO")
                    break
                dbg = self._pt_locate_scaled(
                    _DAT_LEN_TEMPLATE, (0, 0, 1280, 720), 0.0,
                    _DAT_LEN_SCALES)
                self._pt_dump_frame("pool_trade_fill_fail.png")
                self._log("… Không dò thấy nút \"Đặt lên\" sau khi click ô "
                          f"đầu {_FILL_MISS_RETRIES} lần (score cao nhất "
                          f"{(dbg[2] if dbg else 0.0):.3f}) — lưu ảnh "
                          "chẩn đoán", "WARNING")
                break
            self._pt_ctrl().click_720(pos[0], pos[1])
            placed += 1
            self._user_info(f"➕ Đặt lên {placed}/{_FILL_MAX} "
                            f"(score={pos[2]:.2f} ×{pos[3]:.2f})")
            if not self._sleep(_FILL_STEP_S):
                break
        if placed:
            dur = time.time() - t0
            self._log(f"⏱ Nạp đồ: {placed} món / {dur:.1f} s "
                      f"({dur / placed:.2f} s/món)", "INFO")
        return placed

    def _pt_lock(self):
        # (583,624) khi cửa sổ đóng là vùng HUD → chỉ bấm khi còn cửa sổ.
        if not self._pt_window_open():
            self._log("⚠️ Cửa sổ giao dịch đã đóng — không bấm Khóa",
                      "WARNING")
            return False
        self._pt_ctrl().click_720(*_LOCK_BTN)
        self._log("🔒 Bấm Khóa")
        return self._sleep(1.0)

    def _pt_wait_self_lock(self):
        """Đọc lại nút Giao dịch giữa trong _SELF_LOCK_WAIT_S.

        True = đỏ (bên mình đã Khóa giữ); False = đọc được ảnh nhưng vẫn
        xám (Khóa không giữ); None = không đọc được ảnh → không kết luận.
        """
        deadline = time.time() + _SELF_LOCK_WAIT_S
        saw_frame = False
        while time.time() < deadline and not self._should_stop():
            frame = self._pt_frame()
            if frame is not None:
                saw_frame = True
                if self._pt_match(frame, self._pt_tpl(_READY_TEMPLATE),
                                  _READY_ROI, _READY_THRESHOLD):
                    return True
            if not self._sleep(0.5):
                break
        return False if saw_frame else None

    def _pt_lock_kept(self, placed):
        """Khóa 1 lượt + xác nhận nút Giao dịch đỏ; reset thì tắt auto +
        Khóa lại 1 lần. Trả True nếu giữ được khóa, False nếu phải bỏ lượt."""
        self._user_step(f"Khóa ({placed} món)")
        if not self._pt_lock():
            return False
        res = self._pt_wait_self_lock()
        if res is True:
            return True
        if res is None:
            self._log("⚠️ Không đọc được nút Giao dịch — vẫn chạy tiếp",
                      "WARNING")
            return True
        self._log("⚠️ Khóa chưa giữ (auto còn chạy?) — tắt auto rồi Khóa lại",
                  "WARNING")
        self._pt_dump_frame("pool_trade_lock_reset_fail.png")
        self._user_step("Tắt auto + Khóa lại")
        if not self._pool_set_auto(False):
            self._log("⛔ Không tắt được auto — bỏ lượt giao dịch", "ERROR")
            self._pt_close_window()
            return False
        if not self._pt_lock():
            return False
        res2 = self._pt_wait_self_lock()
        if res2 is False:
            self._log("⛔ Khóa vẫn bị reset sau khi tắt auto — bỏ lượt "
                      "giao dịch", "ERROR")
            self._pt_close_window()
            return False
        self._log("✔ Đã Khóa lại" + (" và xác nhận nút Giao dịch"
                                     if res2 else " (chưa đọc được nút)"),
                  "ACTION")
        return True

    def _pt_do_trade(self, max_s):
        """Bấm Giao dịch khi nút đã bật (đã Khóa) — xong khi cửa sổ đóng.

        Băng đỏ "GIAO DỊCH TỰ ĐỘNG HỦY…" = game từ chối (túi trưởng đầy /
        lệch dữ liệu). Chốt 29/11 (user): thấy băng đỏ là dừng NGAY —
        không bấm Giao dịch thêm lần nào, đóng cửa sổ, trả False; vòng gọi
        đọc `_pt_cancel_seen` để kết thúc lượt. Trước đây cửa sổ đóng được
        coi là thành công nên phụ gửi lại 9 món vô hạn.
        """
        deadline = time.time() + max_s
        self._pt_cancel_seen = False
        while time.time() < deadline and not self._should_stop():
            frame = self._pt_frame()
            if frame is None:
                if not self._sleep(0.5):
                    return False
                continue
            if self._pt_trade_cancel_banner(frame):
                self._pt_cancel_seen = True
                self._pt_dump_frame("pool_trade_cancel_fail.png")
                self._log("🧯 Game báo HỦY giao dịch tự động (nghi túi đối "
                          "phương đầy / lệch dữ liệu) — dừng lượt, "
                          "trưởng đi bán", "WARNING")
                self._pt_close_window()
                return False
            if not self._pt_window_open(frame):
                return True
            if self._pt_match(frame, self._pt_tpl(_READY_TEMPLATE),
                              _READY_ROI, _READY_THRESHOLD):
                self._pt_ctrl().click_720(*_DO_BTN)
                self._log("🤝 Bấm Giao dịch")
                if not self._sleep(1.5):
                    return False
            elif not self._sleep(0.5):
                return False
        return False

    def _pt_close_window(self):
        # X (1096,124) trùng icon auto-fight khi cửa sổ đóng → chỉ bấm khi
        # đang thấy cửa sổ giao dịch.
        ctrl = self._pt_ctrl()
        for _ in range(2):
            if not self._pt_window_open():
                return
            ctrl.click_720(*_WINDOW_CLOSE)
            if not self._sleep(_STEP_S):
                return
        if self._pt_window_open():
            self._log("⚠️ Cửa sổ giao dịch vẫn mở sau khi bấm X", "WARNING")

    def _pt_wait_leader_lock(self):
        deadline = time.time() + _LEADER_LOCK_WAIT_S
        while time.time() < deadline and not self._should_stop():
            if get_pool_trade_flag(self.emu_id, 'leader_locked'):
                return True
            if not self._sleep(0.5):
                return False
        return False

    # ── phụ: 1 vòng + cả lượt tới khi hết đồ ─────────────────────
    def _pt_resend_trade(self):
        """Sau popup hết thời gian chờ: mở lại menu thẻ trưởng → Giao dịch."""
        self._user_step("Gửi lại lời mời giao dịch")
        if not self._pt_open_menu():
            return False
        return self._pt_click_trade_menu()

    def _pt_sub_open_trade(self):
        self._user_step("Mở Đội ngũ → chọn trưởng → Giao dịch")
        self._pt_close_sync_popup()
        # Sau lần giao dịch đầu, thẻ mục tiêu của trưởng vẫn nổi sẵn trên
        # màn hình → bấm thẳng thẻ, bỏ 2 bước mở Đội ngũ + chọn avatar
        # (~4 s mỗi vòng). Thẻ mất thì _pt_open_menu tự mở panel lại.
        if find_target_card(self._pt_frame()):
            self._log("🎯 Thẻ trưởng còn trên màn hình — bỏ bước mở "
                      "Đội ngũ + chọn avatar")
        else:
            for fn in (self._pt_open_panel, self._pt_select_leader):
                if not fn():
                    return False
        for fn in (self._pt_open_menu, self._pt_click_trade_menu):
            if not fn():
                return False
        self._user_step("Chờ trưởng Xác nhận mở cửa sổ giao dịch")
        resends = [0]

        def _on_timeout():
            resends[0] += 1
            if resends[0] > _NOTICE_MAX_RESEND:
                self._log(f"⚠️ Hết thời gian chờ {resends[0] - 1} lần — "
                          f"bỏ lượt giao dịch", "WARNING")
                return False
            return self._pt_resend_trade()

        ok = self._pt_wait_window(_WINDOW_WAIT_S, on_timeout=_on_timeout,
                                  extend_on_timeout=True)
        if not ok:
            self._log("✖ Không thấy cửa sổ giao dịch mở", "WARNING")
            return False
        return True

    def _pt_sub_round(self):
        """1 vòng: mời → Trang bị → nạp → Khóa → Giao dịch.

        Trả ('OK', n) giao xong, ('EMPTY', 0) túi hết đồ, ('CANCEL', n) game
        hủy (túi trưởng đầy), ('FAIL', n).
        """
        clear_pool_trade_flags(self.emu_id)
        if self._pt_window_open():
            self._log("⚠️ Cửa sổ giao dịch còn mở từ lượt trước — đóng trước",
                      "WARNING")
            self._pt_close_window()
        # Chốt 28/11 (live 17:04): auto còn đánh thì thẻ mục tiêu của trưởng
        # không hiện và nút Khóa bị reset — đọc lại ngay trước khi mời.
        if self._pool_auto_state() is True:
            self._log("⚠️ Auto vẫn đang đánh trước khi mở giao dịch — tắt lại",
                      "WARNING")
            if not self._pool_set_auto(False):
                self._log("⛔ Không tắt được auto — bỏ vòng giao dịch", "ERROR")
                return 'FAIL', 0
        if not self._pt_sub_open_trade():
            self._pt_close_window()
            return 'FAIL', 0

        # (796,152) khi cửa sổ đóng là HUD phải → chỉ bấm khi còn cửa sổ.
        if not self._pt_window_open():
            self._log("⚠️ Cửa sổ giao dịch đã đóng trước khi chọn Trang bị",
                      "WARNING")
            return 'FAIL', 0
        # Trưởng vừa Xác nhận, cửa sổ còn trượt/popup → bấm sớm là xuyên
        # xuống map, nhân vật chạy đi rồi cửa sổ tự đóng. Chờ hiện xong.
        if not self._sleep(_WINDOW_SETTLE_S):
            return 'FAIL', 0
        if not self._pt_window_open():
            self._log("⚠️ Cửa sổ giao dịch đóng trong lúc chờ hiện xong — "
                      "bỏ vòng", "WARNING")
            self._pt_close_window()
            return 'FAIL', 0
        if not self._pt_select_equip_tab():
            return 'FAIL', 0
        placed = self._pt_fill_items()
        self._log(f"📦 Nạp {placed}/{_FILL_MAX} món vào ô Bản thân")
        if placed == 0:
            self._log("🛑 Tab Trang bị hết đồ — đóng cửa sổ, dừng giao dịch")
            set_pool_trade_flag(self.emu_id, 'state', 'ABORT')
            self._pt_close_window()
            return 'EMPTY', 0

        if not self._pt_lock_kept(placed):
            return 'FAIL', placed
        set_pool_trade_flag(self.emu_id, 'state', 'LOCKED')

        if not self._pt_wait_leader_lock():
            self._log("⚠️ Chưa thấy trưởng Khóa — vẫn bấm Giao dịch",
                      "WARNING")
        self._user_step("Giao dịch")
        ok = self._pt_do_trade(_DO_WAIT_S)
        if getattr(self, '_pt_cancel_seen', False):
            # Game đã hủy: `placed` món KHÔNG sang túi trưởng — kết thúc
            # lượt ngay để trưởng bán rồi chu kì sau phụ gửi lại.
            self._log(f"🧯 Giao dịch bị hủy — {placed} món chưa sang trưởng; "
                      "kết thúc lượt", "ERROR")
            return 'CANCEL', placed
        if not ok:
            self._log("⚠️ Cửa sổ giao dịch không đóng — đóng tay", "WARNING")
            self._pt_close_window()
            return 'FAIL', placed
        if not self._sleep(_TOAST_WAIT_S):
            return 'FAIL', placed
        self._log(f"✔ Giao dịch xong {placed} món", "ACTION")
        return 'OK', placed

    def _pt_sub_trade_all(self):
        total = 0
        rnd = 0
        fails = 0
        while not self._should_stop():
            rnd += 1
            self.phase_changed.emit("POOL_TRADE")
            st, placed = self._pt_sub_round()
            if st == 'OK':
                # Chỉ cộng món đã giao xong — vòng lỗi giữa chừng thì đồ
                # vẫn còn ở phụ (chưa sang túi trưởng).
                total += placed
                # Nạp dưới 9 ô = tab Trang bị hết đồ (chốt 28/11) → dừng
                # lượt ngay: phụ set AT_FARM về bãi, trưởng đi bán. Không
                # cần mở vòng mới để dò EMPTY.
                if placed < _FILL_MAX:
                    self._log(f"✅ Xong lượt giao dịch: {total} món / {rnd} "
                              f"vòng — vòng cuối chỉ nạp {placed}/{_FILL_MAX} "
                              "món (hết đồ)", "ACTION")
                    self._user_info(f"✅ Đã dồn hết {total} món về nhóm trưởng")
                    return total
            if st == 'EMPTY':
                self._log(f"✅ Xong lượt giao dịch: {total} món / {rnd} vòng "
                          "— không còn vật phẩm để đặt lên", "ACTION")
                self._user_info(f"✅ Đã dồn hết {total} món về nhóm trưởng")
                return total
            if st == 'CANCEL':
                # Trưởng đầy túi / lệch dữ liệu: gửi lại chỉ bị hủy tiếp
                # (livelock live 14:49). Kết thúc lượt — trưởng bán, phụ về
                # bãi, chu kì sau gửi lại.
                self._log("🧯 Game hủy giao dịch — kết thúc lượt; trưởng đi bán "
                          f"({total} món đã dồn)", "WARNING")
                self._user_info("🧯 Trưởng đầy túi — đã dừng gửi, trưởng đi bán")
                return total
            if st == 'FAIL':
                fails += 1
                if fails >= 3:
                    # Trả số món ĐÃ nhận được (không phải 0) để trưởng vẫn
                    # đi bán, tránh đọng đồ trong túi trưởng.
                    self._log(f"❌ Giao dịch lỗi 3 lần — dừng lượt "
                              f"({total} món đã dồn)", "ERROR")
                    return total
                self._log(f"⚠️ Lỗi vòng giao dịch ({fails}/3) — thử lại "
                          "sau 5 s", "WARNING")
                if not self._sleep(5.0):
                    return 0
                continue
            if not self._sleep(_ROUND_GAP_S):
                return 0
        return 0

    # ── trưởng: nhận từng lượt phụ ───────────────────────────────
    def _pt_leader_round(self):
        owner = pool_trip_owner()
        if not owner:
            return False
        self._user_step("Chờ popup xin giao dịch")
        deadline = time.time() + _CONFIRM_WAIT_S
        pos = None
        while time.time() < deadline and not self._should_stop():
            if self._resume_after_pause:
                # Resume khi ĐANG CHỜ popup (chưa bấm gì) → nhường lại để
                # vòng nhận xử lý resume (P1 rồi nhận tiếp).
                self._log("▶ Resume — bỏ chờ popup để xử lý resume",
                          "WARNING")
                return False
            if pool_trip_owner() != owner:
                return False
            # Mỗi vòng là MỘT lời mời mới. Phụ set AT_FARM sau khi đã giao
            # hết đồ → hết lời mời, không chờ popup nữa.
            if get_pool_trade_flag(owner, 'state') == 'AT_FARM':
                return False
            pos = self._pt_locate(_CONFIRM_TEMPLATE, (0, 0, 1280, 720),
                                  _CONFIRM_THRESHOLD)
            if pos:
                break
            if not self._sleep(1.0):
                return False
        if not pos:
            self._log("⚠️ Không thấy popup xin giao dịch trong 5 phút",
                      "WARNING")
            return False

        clear_pool_trade_flags(owner)
        self._pt_ctrl().click_720(pos[0], pos[1])
        self._log(f"✔ Xác nhận giao dịch (score={pos[2]:.2f})", "ACTION")
        if not self._sleep(1.0):
            return False
        # Yêu cầu 24/11: popup xin giao dịch nhấn rồi vẫn hiện → nhấn tiếp.
        if not self._pt_wait_window(_WINDOW_WAIT_S, reconfirm=True):
            self._log("⚠️ Không thấy cửa sổ giao dịch sau khi xác nhận",
                      "WARNING")
            return False

        self._user_step("Chờ phụ Khóa")
        state = None
        deadline = time.time() + _SUB_LOCK_WAIT_S
        while time.time() < deadline and not self._should_stop():
            state = get_pool_trade_flag(owner, 'state')
            if state in ('LOCKED', 'ABORT'):
                break
            if not self._sleep(1.0):
                return False
        if state == 'ABORT':
            self._log("📦 Phụ hết đồ — đóng cửa sổ, bỏ lượt", "ACTION")
            self._pt_close_window()
            # Phụ có thể đã set AT_FARM ngay sau khi đóng cửa sổ (race với
            # bước clear này) — giữ lại để vòng nhận của trưởng thoát ngay,
            # không chờ popup 5 phút.
            at_farm = get_pool_trade_flag(owner, 'state') == 'AT_FARM'
            clear_pool_trade_flags(owner)
            if at_farm:
                set_pool_trade_flag(owner, 'state', 'AT_FARM')
            return False
        if state != 'LOCKED':
            self._log("⚠️ Phụ không Khóa trong 90 s — đóng cửa sổ",
                      "WARNING")
            self._pt_close_window()
            return False

        self._user_step("Khóa")
        if not self._pt_lock():
            return False
        set_pool_trade_flag(owner, 'leader_locked', True)

        self._user_step("Giao dịch")
        ok = self._pt_do_trade(_DO_WAIT_S)
        if getattr(self, '_pt_cancel_seen', False):
            self._log("🧯 Game hủy giao dịch (nghi túi trưởng đầy) — "
                      "kết thúc lượt nhận", "WARNING")
            return False
        if ok:
            self._log("✔ Nhận xong lượt giao dịch — cửa sổ đã đóng",
                      "ACTION")
            return True
        self._log("⚠️ Cửa sổ giao dịch không đóng — đóng tay", "WARNING")
        self._pt_close_window()
        return False

    def _set_pool_waiting(self, v):
        """Trưởng đang đứng Đại Lý chờ phụ (khoá ⏸/💰 như "rảnh chờ")."""
        self.pool_waiting = bool(v)

    def _run_pool_leader_receive(self):
        """Trưởng không-train: đứng ĐIỂM GIAO DỊCH, phụ mang đồ về nộp.

        Gate FIFO do phụ giữ: trưởng nhận → đi bán → về lại điểm chờ → mới
        nhả gate của phụ đó nên mỗi lúc đúng 1 lượt. Cờ
        `pool_leader_ready` hạ trong lúc bán để phụ kế không rời bãi sớm.
        """
        self._log("👑 Trưởng — đứng điểm giao dịch chờ phụ mang đồ về",
                  "ACTION")
        self._set_pool_waiting(True)
        try:
            while not self._should_stop():
                try:
                    if self._resume_after_pause:
                        self._resume_after_pause = False
                        self._log("▶ RESUME — tạo lại Quân Đoàn", "ACTION")
                        self._set_pool_waiting(False)
                        self._user_step("Resume: Tạo Quân Đoàn (P1)")
                        if self._run_phase_1() is False:
                            return
                        self._set_pool_waiting(True)
                        continue
                    if self.force_sell:
                        self.force_sell = False
                        self._log("💰 Trưởng đang chờ phụ — lệnh bán chỉ áp "
                                  "dụng cho phụ", "INFO")
                    if not get_pool_leader_ready():
                        # Lượt trước lỗi giữa đường (vd. không tới được
                        # điểm chờ) làm cờ tắt → phải về lại điểm chờ,
                        # không thì phụ chờ cờ vô hạn.
                        self._set_pool_waiting(False)
                        if not self._pool_leader_take_post():
                            if not self._sleep(15.0):
                                return
                        self._set_pool_waiting(True)
                        continue
                    owner = pool_trip_owner()
                    if owner is None or owner == self.emu_id:
                        if not self._sleep(2.0):
                            return
                        continue
                    self._log(f"📦 Phụ {owner} xin giao dịch — trưởng nhận "
                              "tại điểm chờ", "ACTION")
                    self._user_info(f"👑 Nhận đồ tại điểm chờ từ phụ {owner}")
                    try:
                        status = self._pool_leader_serve(owner)
                    finally:
                        # Nhả gate cả khi bị dừng/hijack để phụ không kẹt
                        # chờ vô hạn ở bãi.
                        release_pool_trip(owner)
                        clear_pool_trade_flags(owner)
                    if status == 'STOP':
                        return
                    if status != 'OK':
                        self._log("⚠️ Lượt chưa trọn — trả lượt, chờ phụ kế",
                                  "WARNING")
                        continue
                    self._log("🔓 Xong lượt — chờ phụ kế tại điểm chờ", "INFO")
                    self._user_info("✅ Trưởng đã bán xong lượt")
                except _HijackNow:
                    if self._should_stop():
                        return
                    self._set_pool_waiting(False)
                    if self._pool_revive() is False:
                        return
                    # Chốt 28/11: sau khi chết vẫn phải trị liệu; trưởng
                    # đứng điểm chờ trong Đại Lý nên không có bãi để về.
                    # P6 đã chạy tới NPC trị liệu thì chỉ bấm NPC tại chỗ.
                    if getattr(self, '_p6_at_healer', False):
                        self._p6_heal_here(who='👑 Trưởng')
                    else:
                        self._pool_sub_heal(who='👑 Trưởng')
                    # Chờ phụ không quét P5/P6 ở Đại Lý → tắt lại scanner
                    # mà bước chat/Truyền vừa bật.
                    self._stop_scanner()
                    self._log("⚡ Hồi sinh xong — tiếp tục chờ phụ",
                              "WARNING")
                    self._set_pool_waiting(True)
        finally:
            self._set_pool_waiting(False)
