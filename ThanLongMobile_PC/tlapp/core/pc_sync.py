"""pc_sync.py — Tự động bật đồng bộ đa cửa sổ của CHÍNH GAME (panel "Điều khiển
đồng bộ PC") cho các acc con theo màn hình chính.

Bối cảnh (user chốt 30/11, Message C): đây là thao tác SETUP khi các acc đang
KHÔNG bấm Play (thường để chuẩn bị đi Phó Bản). Sau khi bật, game tự nhân bản
thao tác (di chuyển + xoay camera) từ cửa sổ Điều khiển sang các cửa sổ phụ →
mọi acc cùng vị trí, cùng góc nhìn. KHÔNG đụng tới chat.

Toạ độ đo live trên o0 client 1280x720 (30/11) — KHÔNG chiếm chuột:
toàn bộ click đi qua controller.click_720(background) + Frida virtual cursor,
giống hệt "nhấn ngầm số 1".

Mở panel "Điều khiển đồng bộ PC" bằng ĐƯỜNG PHỔ QUÁT (mọi cửa sổ, mọi
layout): bấm nút đỏ "DB PC" (640,64) để hiện HUD "Đồng bộ PC" (nếu đang ẩn),
rồi bấm [Thiết lập] trên HUD (710,90). Bánh răng "Thiết lập" hệ thống
(1215,660) KHÔNG ổn định (chỉ có ở layout PC-menu, hay bị trượt) nên chỉ dùng
tuỳ chọn cho bước "Chạm để di chuyển".

"Chạm để di chuyển" theo VAI TRÒ (user chốt 01/12): acc TRƯỞNG phải TÍCH,
acc PHỤ phải BỎ TÍCH.

Luồng acc PHỤ:
  0. (tuỳ chọn) Mở "Cài đặt hệ thống" nếu được → nếu "Chạm để di chuyển"
     đang TÍCH thì bỏ tích + "Lưu lại"; không mở được thì bỏ qua bước này.
  1. DB PC (nếu HUD ẩn) → [Thiết lập] trên HUD → panel "Điều khiển đồng bộ PC".
  2. Đọc "Trạng thái sync"; nếu TẮT → bấm "Bật/Tắt Sync" (→ BẬT) và xác nhận.
  3. Bấm X đóng.
Luồng acc TRƯỞNG (chạy SAU khi mọi phụ xong):
  0. (tuỳ chọn) Mở "Cài đặt hệ thống" nếu được → nếu "Chạm để di chuyển"
     đang BỎ TÍCH thì tích lại + "Lưu lại"; không mở được thì bỏ qua bước này.
  1. Mở panel qua HUD như trên.
  2. Bật sync BẬT trước (controller cần BẬT mới giữ được vai trò điều khiển).
  3. Bấm "Đặt cửa sổ này điều khiển".
  4. Bấm X đóng.

Mỗi lần click giãn cách 1.5 giây (user yêu cầu).
"""
import base64
import time

import cv2
import numpy as np

from tlapp.core.controller import controller_for_hwnd

# ── Toạ độ 1280x720 (đo live trên o0 ngày 30/11) ────────────────────
BTN_SETTINGS = (1215, 660)        # "Thiết lập" góc phải-dưới
CHK_TAPMOVE = (220, 542)          # "Chạm để di chuyển" (mục Chức năng)
BTN_SAVE = (660, 634)             # "Lưu lại" (đóng "Cài đặt hệ thống")
BTN_PC_SYNC = (978, 634)          # "[PC] Điều khiển đồng bộ" (mở panel sync)
BTN_SYNC_TOGGLE = (666, 214)      # "Bật/Tắt Sync"
BTN_SET_CONTROLLER = (839, 214)   # "Đặt cửa sổ này điều khiển"
X_CLOSE = (1099, 102)             # nút X (dùng chung được cho cả 2 panel)

# ── HUD "Đồng bộ PC" (nổi giữa-trên): MỌI cửa sổ đều có HUD này. Nút đỏ
#    "DB PC" (640,64) bật/tắt hiện HUD; nút [Thiết lập] của HUD mở thẳng panel
#    "Điều khiển đồng bộ PC" — bất kể layout PC-menu hay bàn phím kỹ năng.
#    Đây là đường đi PHỔ QUÁT (bánh răng 1215,660 không ổn định trên mọi acc).
DB_PC_BTN = (640, 64)             # nút đỏ "DB PC" — hiện/ẩn HUD
HUD_BTN_SETTINGS = (710, 90)      # [Thiết lập] trên HUD "Đồng bộ PC"
HUD_ROI = (545, 110, 650, 128)    # ô nền kem đặc trưng của HUD (để phát hiện)
HUD_CREAM_MIN = 0.30              # cream_frac ≥ ngưỡng ⇒ HUD đang hiện

CLICK_DELAY = 1.5                 # giãn cách mỗi lượt click (user yêu cầu)
PANEL_WAIT = 1.5                  # chờ panel mở sau click

# ── ROI đọc trạng thái (toạ độ 720p cố định, layout game như nhau mọi acc) ──
# "Chạm để di chuyển" = ô tròn có dấu ✓ xanh → đếm pixel xanh dominant.
TAPMOVE_ROI = (196, 524, 234, 556)   # x0,y0,x1,y1
TAPMOVE_GREEN_MIN = 40
# Beige nền panel — panel mở thì vùng giữa beige chiếm phần lớn.
PANEL_ROI = (300, 140, 900, 620)
PANEL_BEIGE_MIN = 0.35
# "Trạng thái sync" BẬT/TẮT — chữ cùng màu xanh nên phải so mẫu chữ.
SYNC_TEXT_ROI = (706, 168, 760, 200)   # vùng tìm kiếm
SYNC_MATCH_MIN = 0.80

# Mẫu chữ "BẬT"/"TẮT" (cắt từ frame live o0, 24x19) — nhúng base64 để
# không phải bundle thêm file khi đóng gói exe.
_TPL_BAT_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAABgAAAATCAIAAAAF0lpsAAADJ0lEQVQ4Ea3BX2gbdQAH8O+PLf+atF12bc6mJEfXtYkda21W9WxXULf6ZyhBe4r4JoIgCAZkIAHhXvRBHxR8EPqgPsmJf1AszjjHEI/lt15chtJu1401v3btzabX/q63pJtsPSXQB8GuL/18CGcUu4FwRrGTq9XF9Vv1TKIH2yOcUdzTssu1P38N7fU/3jXQ3R7HNghnFPf00yUjFtkXDUVmlueP9QwGfX78H8IZBVBeuLLkrqIh4g8ebOvs3NeGLWevXLTrrjIwioZTl6Y2PQ//RTijAAxmfjVbfCLZD2DBXVmsrb4+dEIItwC4s3n3Ezp51V1WR1+KNjUD+MW8gH8RfDB9+mTfGBoIZxSAwcxCpZyTs5FAqOryd4tfv3LosYHObgCLfOUj44eu5vbRZN/h+AFssRw7r2uqrEiCCIBwRgEYzCxUyjk5GwmE1uru++e+fTE1PJjoAXBubnqeV2PhVud2/bnDI9hiOXZe11RZkQQRAOGMAjCYWaiUx1OPALi2eqOyvvxy/6PRpuZNz/usVOiPdQnhlomLP+ePKi3BMBosx87rmiorkiACIJxRAAYzJ6bPPBBNALheWz0aTx/rGQz6/JZjv1f85m35+dZQ+MPi9y+kh9P3JdFgOXZe11RZkQQRAOGMAjCYWaiUc3I26PNXXefj0uR4r3wk0Xu+cnlqyRzrzsDzLq8sBPf4n7r/QTRYjp3XNVVWJEEEQDijAAxmFirlnJyNBEIAPi+d7ohEn0wPfVE+e6O2hgbPwx3v7hvys2F/EIDl2HldU2VFEkQAhDMKwGBmoVLOydlIIORs1CZKpx6O9/aJkqp/+WbmRHJ/DIB7a+Od37S3hp452N4JwHLsvK6psiIJIgDCGQVgMHPyWmm4IwVgybWv19ZeHRyr3uTfzZ4/OTLe5A+g4VOjkGxpP57KALAcO69rqqxIggiAcEYB/D4/u1JfB0CAJl+guy3e0Sqcmb2w6XljqSPYUpybrv19+3gqA8By7D+suXQsIe0XARDOKHYyY7G1jZsjBw5he4Qzip38ODM15/z12kNP+/bsxTYIZxS7gXBGsRv+Ab+fZjVlbhDQAAAAAElFTkSuQmCC"
)
_TPL_TAT_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAABgAAAATCAIAAAAF0lpsAAACrUlEQVQ4Ea3Bz0sUYRwH4M93tBmd0pIyC/ulbFaWJRVNk1EE1aGRYg7VuUtNl4g9F3bqf6hTdKpDUIRzSKGCNV+jGXW2ltVxR19Hi3UtX8RflLrBwBw6bF58HhKcYS2zSwvjM1NN23fJZeUogQRnWEt/OLLwZ6mt8QhKI8EZSvs1P/sm03spcTyT5xXl8rnEUZRAgjP8V3/oZ6cnqhX1zL7mGrUKJZDgDEBnpg//UjcoF/a3Avi9vPw207t/a/3R+kZEOjN9+Nc2tZoEZwC6h1wAROgcG7iytxXAhrKy84ljAPiv/O2Pz6zEWbOlDZHuIRdAEUUnnztZlwCwSakkwRlibujbgZPUTVVWEPs44s0szn3KDz84e6O6QkUsFXz1psYszZCIAJDgDDE39O3ASeqmKiuIrKyuPvlst+061DU60N506mDdbsRSubRX4JZmSEQASHCGmBv6duAkdVOVFUQmxfRj9upR282+8SwRGc0aYqlc2itwSzMkIgAkOEPMDX07cJK6qcoKIr2jmezPiVsnL3/7MfZ6uO/+6WsblQpEUrm0V+CWZkhEAEhwhpgb+nbgJHVTlRVEnjtdDVt21FXVEPB0sOtO6+VEbT0iqVzaK3BLMyQiACQ4Q8wNfTtwkrqpygqA/OxMR8/LxKbaIooAllaW9Z1NFw8cRySVS3sFbmmGRASABGeIuaFvB05SN1VZAfBlfPgDT9/Tr64UVwF4k6NsMntXa5fLywGkcmmvwC3NkIgAkOAMMTf07cBJ6qYqKwBe9H+oUiqNZg2R72L6Yc/LjjPX99RsB5DKpb0CtzRDIgJAgjPE+sORqXlxrrGlUlYAvMt+qd+87fDOfYj8WVl+7w9WK5WnG5oB9ATf5n4vXjpwQiICQIIzrAcSnGE9kOAM64EEZ1gPfwE5BzB97HI+PgAAAABJRU5ErkJggg=="
)


def _decode_tpl(b64):
    raw = np.frombuffer(base64.b64decode(b64), dtype=np.uint8)
    return cv2.imdecode(raw, cv2.IMREAD_COLOR)


_TPL_BAT = _decode_tpl(_TPL_BAT_B64)
_TPL_TAT = _decode_tpl(_TPL_TAT_B64)


class WindowSync:
    """Điều khiển panel đồng bộ của game cho MỘT cửa sổ (background click)."""

    def __init__(self, hwnd, log=None, stop_check=None):
        self.hwnd = int(hwnd)
        self._log = log or (lambda msg, level="ACTION": None)
        self._stop = stop_check or (lambda: False)
        self.ctrl = controller_for_hwnd(self.hwnd)
        self.ctrl.click_mode = "background"
        self.ctrl.allow_screen_fallback = False

    # ── tiện ích ─────────────────────────────────────────────────────
    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self._stop():
                return False
            time.sleep(0.05)
        return True

    def _click(self, xy, what=""):
        if self._stop():
            return False
        self.ctrl.click_720(int(xy[0]), int(xy[1]))
        if what:
            self._log(f"   🖱 {what} {tuple(xy)}")
        return self._sleep(CLICK_DELAY)

    def _capture(self):
        frame = self.ctrl.capture()
        if frame is None:
            return None
        if frame.shape[0] != 720 or frame.shape[1] != 1280:
            frame = cv2.resize(frame, (1280, 720))
        return frame

    @staticmethod
    def _beige_frac(frame, roi):
        x0, y0, x1, y1 = roi
        sub = frame[y0:y1, x0:x1]
        b = sub[:, :, 0].astype(int)
        g = sub[:, :, 1].astype(int)
        r = sub[:, :, 2].astype(int)
        m = ((b > 175) & (b < 225) & (g > 195) & (g < 240)
             & (r > 205) & (r < 250) & (r > b) & (g >= b))
        return float(m.mean())

    def _panel_open(self, frame):
        return frame is not None and \
            self._beige_frac(frame, PANEL_ROI) >= PANEL_BEIGE_MIN

    def _tapmove_ticked(self, frame):
        x0, y0, x1, y1 = TAPMOVE_ROI
        sub = frame[y0:y1, x0:x1]
        b = sub[:, :, 0].astype(int)
        g = sub[:, :, 1].astype(int)
        r = sub[:, :, 2].astype(int)
        m = (g > 120) & (g - r > 25) & (g - b > 25)
        return int(m.sum()) >= TAPMOVE_GREEN_MIN

    @staticmethod
    def _match(frame, tpl):
        x0, y0, x1, y1 = SYNC_TEXT_ROI
        roi = frame[y0:y1, x0:x1]
        res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
        return float(res.max())

    def read_sync_state(self, frame):
        """'BAT' | 'TAT' | None (None = không đọc được / không ở panel sync)."""
        if frame is None:
            return None
        sb, st = self._match(frame, _TPL_BAT), self._match(frame, _TPL_TAT)
        best = max(sb, st)
        if best < SYNC_MATCH_MIN:
            return None
        return "BAT" if sb >= st else "TAT"

    def _ensure_closed(self):
        """Đóng mọi panel đang mở về lại game (an toàn cuối luồng)."""
        for _ in range(3):
            frame = self._capture()
            if frame is None or not self._panel_open(frame):
                return True
            if not self._click(X_CLOSE, "X đóng panel"):
                return False
        frame = self._capture()
        ok = frame is not None and not self._panel_open(frame)
        if not ok:
            self._log("   ⚠️ Vẫn thấy nền kem — panel chưa đóng được",
                      "WARNING")
        return ok

    def _hud_visible(self, frame):
        """HUD 'Đồng bộ PC' đang hiện? (nhận qua ô nền kem đặc trưng)."""
        if frame is None:
            return False
        x0, y0, x1, y1 = HUD_ROI
        sub = frame[y0:y1, x0:x1]
        b = sub[:, :, 0].astype(int)
        g = sub[:, :, 1].astype(int)
        r = sub[:, :, 2].astype(int)
        m = (r > 200) & (g > 190) & (b > 170) & (r >= g) & (g >= b - 5)
        return float(m.mean()) >= HUD_CREAM_MIN

    # ── mở panel ─────────────────────────────────────────────────────
    def _open_panel(self, btn, label):
        """Bấm `btn` để mở panel; trả frame nếu panel mở, None nếu thất bại
        (thử lại 1 lần vì cửa sổ có thể chưa kịp nhận click)."""
        if not self._click(btn, label):
            return None
        self._sleep(PANEL_WAIT)
        frame = self._capture()
        if self._panel_open(frame):
            return frame
        self._log(f"   ⚠️ Chưa thấy panel ({label}) — bấm lại", "WARNING")
        if not self._click(btn, label + " (lại)"):
            return None
        self._sleep(PANEL_WAIT)
        frame = self._capture()
        return frame if self._panel_open(frame) else None

    def _open_settings_once(self):
        """Mở 'Cài đặt hệ thống' bằng bánh răng (1 lần, không thử lại).

        Dùng cho bước tuỳ chọn 'Chạm để di chuyển' — chỉ mở được ở layout
        PC-menu. Trả frame panel hoặc None."""
        if not self._click(BTN_SETTINGS, "Thiết lập"):
            return None
        self._sleep(PANEL_WAIT)
        frame = self._capture()
        return frame if self._panel_open(frame) else None

    def _open_sync_via_hud(self):
        """Đường PHỔ QUÁT mở panel 'Điều khiển đồng bộ PC' cho MỌI cửa sổ:
        bấm nút đỏ 'DB PC' (nếu HUD chưa hiện) để hiện HUD 'Đồng bộ PC', rồi
        bấm [Thiết lập] trên HUD. Trả frame panel hoặc None."""
        frame = self._capture()
        if not self._hud_visible(frame):
            if not self._click(DB_PC_BTN, "DB PC (hiện HUD)"):
                return None
            self._sleep(0.6)
            frame = self._capture()
            if not self._hud_visible(frame):
                self._log("   ⚠️ Bấm 'DB PC' nhưng HUD chưa hiện — vẫn thử mở",
                          "WARNING")
        return self._open_panel(HUD_BTN_SETTINGS, "HUD [Thiết lập]")

    # ── luồng acc phụ ────────────────────────────────────────────────
    def _ensure_sync_on(self, frame):
        """Đảm bảo 'Trạng thái sync' = BẬT. Trả True nếu đã/được bật."""
        state = self.read_sync_state(frame)
        if state == "BAT":
            self._log("   ✅ Trạng thái sync đã BẬT — bỏ qua toggle")
            return True
        self._log("   🔁 Trạng thái sync TẮT → bấm 'Bật/Tắt Sync'")
        if not self._click(BTN_SYNC_TOGGLE, "Bật/Tắt Sync"):
            return False
        self._sleep(0.4)
        frame2 = self._capture()
        if self.read_sync_state(frame2) != "BAT":
            self._log("   ⚠️ Sau toggle chưa thấy BẬT — bấm lại 1 lần",
                      "WARNING")
            if not self._click(BTN_SYNC_TOGGLE, "Bật/Tắt Sync (lại)"):
                return False
            self._sleep(0.4)
            frame2 = self._capture()
        if self.read_sync_state(frame2) == "BAT":
            self._log("   ✅ Đã BẬT sync")
            return True
        self._log("   ⚠️ Không xác nhận được sync BẬT", "WARNING")
        return False

    def _tapmove_best_effort(self, want_ticked):
        """Tuỳ chọn: đặt 'Chạm để di chuyển' theo vai trò (trưởng TÍCH, phụ
        BỎ TÍCH). Chỉ mở được 'Cài đặt hệ thống' ở layout PC-menu; không mở
        được thì bỏ qua, KHÔNG chặn luồng."""
        frame = self._open_settings_once()
        if frame is None:
            self._log("   ℹ️ Không mở được 'Cài đặt hệ thống' (layout bàn phím "
                      "kỹ năng) — bỏ qua 'Chạm để di chuyển'")
            return
        if self._tapmove_ticked(frame) == want_ticked:
            state = "đang tích" if want_ticked else "đã bỏ tích"
            self._log(f"   ☑️ 'Chạm để di chuyển' {state} — giữ nguyên")
            self._click(X_CLOSE, "X đóng Cài đặt")
            return
        action = "tích" if want_ticked else "bỏ tích"
        self._log(f"   ☑️ 'Chạm để di chuyển' → {action} + Lưu")
        if not self._click(CHK_TAPMOVE, f"{action} Chạm để di chuyển"):
            return
        self._click(BTN_SAVE, "Lưu lại")   # Lưu lại tự đóng panel

    def run_sub(self):
        self._tapmove_best_effort(want_ticked=False)
        frame = self._open_sync_via_hud()
        if frame is None:
            self._log("   ❌ Không mở được panel 'Điều khiển đồng bộ'",
                      "ERROR")
            self._ensure_closed()
            return False
        self._ensure_sync_on(frame)
        self._click(X_CLOSE, "X đóng")
        return self._ensure_closed()

    # ── luồng acc trưởng ─────────────────────────────────────────────
    def run_main(self):
        self._tapmove_best_effort(want_ticked=True)
        frame = self._open_sync_via_hud()
        if frame is None:
            self._log("   ❌ Không mở được panel 'Điều khiển đồng bộ'",
                      "ERROR")
            self._ensure_closed()
            return False

        # Controller phải có sync BẬT trước — nếu TẮT thì 'Đặt điều khiển'
        # không giữ được vai trò điều khiển (quan sát live 01/12).
        self._ensure_sync_on(frame)
        self._log("   🎮 Bấm 'Đặt cửa sổ này điều khiển'")
        if not self._click(BTN_SET_CONTROLLER, "Đặt cửa sổ này điều khiển"):
            return False
        self._sleep(0.4)
        self._click(X_CLOSE, "X đóng")
        return self._ensure_closed()


__all__ = ["WindowSync"]
