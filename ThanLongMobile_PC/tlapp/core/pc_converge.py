"""pc_converge.py — Chat hội tụ acc phụ về acc điều khiển TRƯỚC khi bật
"Điều khiển đồng bộ PC" (nút 🎥 "Đồng bộ góc nhìn in-game").

Luồng user chốt (01/12):
  0. MỖI acc chạy P1 (Tạo Quân Đoàn) trước các bước chat — giống luồng
     LD: "acc phụ copy cái đó về rồi chạy P1 và P2 toàn bộ cùng lúc".
  1. Acc TRƯỞNG: P1 → mở chat → kênh Đoàn → bấm máy bay (tự điền @GOTO
     vị trí ĐANG ĐỨNG) → đọc ô nhập bằng clipboard ngầm → GỬI lên Đoàn.
  2. Mỗi acc PHỤ: P1 → mở chat → kênh Đoàn → dán đúng lệnh @GOTO đó →
     GỬI → bấm tab "Đoàn" của HUD → click dòng chat mới nhất (dòng đáy)
     để game tự chạy tới sát trưởng.
  3. Xác nhận tới nơi: chờ 5 s khởi động sau cú click link, rồi cần HUD
     đứng yên 2 lần đọc liên tiếp (lệch ≤1 px) + toạ độ cách đích
     ≤ COORD_TOLERANCE (sát trưởng). Đứng yên sai chỗ → bấm lại link tối
     đa 3 lần; hết giờ thì bỏ qua (vẫn bật sync, chỉ cảnh báo).

Mọi click/đọc chạy ngầm (PostMessage + Frida virtual cursor), KHÔNG chiếm
chuột. Chỉ dùng cho acc KHÔNG Play (setup trước khi vào Phó Bản) — giống
luồng bật sync.
"""
import re
import time

from tlapp.team.manager import TeamManager
from tlapp.team.kernel import (
    CHAT_INPUT_WAIT,
    CHAT_PASTE_SETTLE,
    COORD_PHASE_4_CLICK_CHAT_LINE_720,
    COORD_TOLERANCE,
    ROI_CHAT_LINE_STACK_720,
    map_names_match,
)
from tlapp.core.capture import PCCaptureAdapter, emu_id_for_hwnd
from tlapp.text.text import normalize_map_name
from config import MAP_GOTO_DB

CLIENT_MODE = 'PC_OFFICIAL'

ARRIVE_WARMUP_S = 5.0       # nhân vật cần 5 s "khởi động" sau cú click link
ARRIVE_STUCK = 2            # HUD đứng yên 2 lần đọc liên tiếp = đã tới
ARRIVE_MAX_RECLICK = 3      # đứng yên sai chỗ → bấm lại link tối đa 3 lần
TRAVEL_TIMEOUT_S = 180.0    # chờ tối đa 1 chặng chat @GOTO (giống Pool)
STEP_DELAY_S = 0.7

_GOTO_RE = re.compile(r'@[Gg][Oo][Tt][Oo]_(\d+)_(\d+)_(\d+)')


class ChatConverge:
    """Gửi vị trí trưởng / hội tụ phụ về vị trí đó bằng chat @GOTO."""

    def __init__(self, hwnd, log=None, stop_check=None):
        self.hwnd = int(hwnd)
        self.emu_id = emu_id_for_hwnd(self.hwnd)
        self._log = log or (lambda msg, level="ACTION": None)
        self._stop = stop_check or (lambda: False)
        self.adapter = PCCaptureAdapter(self.hwnd)
        self.tm = TeamManager(adb_ctrl=self.adapter, hwnd=self.hwnd)

    # ── tiện ích ─────────────────────────────────────────────────────
    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self._stop():
                return False
            time.sleep(0.05)
        return True

    def _capture(self):
        try:
            return self.adapter.screencap(self.emu_id)
        except Exception:
            return None

    # ── P1: tạo quân đoàn (chạy trước bước chat của mỗi acc) ────────
    def run_p1(self):
        """Đội Ngũ → Quân Đoàn → [Xác nhận nếu chưa có] → [X].

        Mirror tlapp/bot/p1_quan_doan.py: đo UI chỉ để log; chỉ bấm Xác
        nhận khi 'đỏ' xuất hiện ≥2 lần liên tiếp. True nếu chạy xong
        (lỗi mềm cũng True, chỉ False khi bị Stop).
        """
        tm = self.tm
        self._log("   🚀 P1 — Tạo Quân Đoàn", "ACTION")
        frame = self._capture()
        if frame is None:
            self._log("   ⚠️ Không chụp được màn hình — bỏ qua P1",
                      "WARNING")
            return True
        step = STEP_DELAY_S
        try:
            if tm.is_quan_doan_panel_open(frame) is False:
                self._log("   📂 Panel trái thu gọn — bấm mở rộng", "ACTION")
                tm.click_panel_expand(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
                new_frame = self._capture()
                if new_frame is not None:
                    frame = new_frame
                if tm.is_quan_doan_panel_open(frame) is False:
                    self._log("   ⚠️ Bấm mở rộng nhưng panel vẫn thu gọn",
                              "WARNING")
            if tm.detect_active_tab(frame) != 'DOI_NGU':
                tm.click_tab_doi_ngu(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
            else:
                self._log("   ✅ Đã ở tab Đội Ngũ")
            if not self._sleep(step):
                return False
            tm.click_diamond_quan_doan(CLIENT_MODE, self.emu_id, frame)
            if not self._sleep(step):
                return False
            army_state = 'UNKNOWN'
            red_streak = 0
            for _ in range(5):
                new_frame = self._capture()
                if new_frame is not None:
                    m = tm.measure_army_screen(new_frame)
                    army_state = tm.detect_army_screen_state(new_frame)
                    self._log(f"   🔎 Quân Đoàn: đỏ={m.get('red', 0):.2f} "
                              f"be={m.get('beige', 0):.2f} → {army_state}")
                if army_state == 'CASE_2_DIRECT':
                    break
                if army_state == 'CASE_1_POPUP':
                    red_streak += 1
                    if red_streak >= 2:
                        break
                else:
                    red_streak = 0
                if not self._sleep(0.5):
                    return False
            window_seen = army_state == 'CASE_2_DIRECT'
            if army_state == 'CASE_1_POPUP' and red_streak >= 2:
                self._log("   📜 Chưa có quân đoàn — bấm Xác nhận tạo mới",
                          "ACTION")
                tm.click_xac_nhan_chu_nhan(CLIENT_MODE, self.emu_id)
                if not self._sleep(0.6):
                    return False
            elif army_state == 'CASE_2_DIRECT':
                self._log("   🏰 Đã có quân đoàn — cửa sổ mở thẳng")
            else:
                self._log("   ⚠️ Không chắc trạng thái quân đoàn — không "
                          "bấm Xác nhận", "WARNING")
            if not window_seen:
                for _ in range(4):
                    new_frame = self._capture()
                    if new_frame is not None:
                        m = tm.measure_army_screen(new_frame)
                        if m.get('beige', 0.0) >= 0.60:
                            window_seen = True
                            break
                    if not self._sleep(0.4):
                        return False
            if window_seen:
                tm.click_close_x_quan_doan(CLIENT_MODE, self.emu_id)
                self._log("   ✔ P1 hoàn tất", "ACTION")
            else:
                self._log("   ⚠️ Chưa thấy cửa sổ Quân Đoàn — không bấm X",
                          "WARNING")
            return True
        except Exception as e:
            self._log(f"   ❌ P1 lỗi: {e}", "ERROR")
            return True

    def _open_chat_doan(self):
        """Đóng popup cũ → 3 chấm → dropdown → kênh Đoàn. True nếu xong."""
        tm = self.tm
        tm.ensure_chat_popup_closed(CLIENT_MODE, self.emu_id)
        for fn in (tm.click_chat_3_dots,
                   tm.click_chat_dropdown,
                   tm.click_chat_dropdown_detail_quandoan):
            fn(CLIENT_MODE, self.emu_id)
            if not self._sleep(STEP_DELAY_S):
                return False
        return True

    def _send_and_close(self):
        """Bấm Gửi → đóng popup → bật tab 'Đoàn' của HUD."""
        tm = self.tm
        tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
        if not self._sleep(STEP_DELAY_S):
            return False
        tm.click_chat_click_close_popup_chat(CLIENT_MODE, self.emu_id)
        if not self._sleep(STEP_DELAY_S):
            return False
        if not tm.select_chat_doan_tab(CLIENT_MODE, self.emu_id):
            self._log("   ⚠️ Không bật được tab chat 'Đoàn' — link có thể "
                      "không chạy", "WARNING")
        return True

    # ── trưởng: gửi vị trí hiện tại ─────────────────────────────────
    def send_position(self):
        """Máy bay tự điền @GOTO vị trí đang đứng → copy → Gửi lên Đoàn.

        Trả '@GOTO_map_x_y' đã gửi, hoặc None nếu không đọc/gửi được.
        """
        tm = self.tm
        if not self._open_chat_doan():
            return None
        tm.click_chat_click_airplane(CLIENT_MODE, self.emu_id)
        if not self._sleep(1.2):
            return None
        value = tm.select_all_and_copy(self.emu_id, retries=2)
        found = _GOTO_RE.findall((value or '').strip())
        # Ô nhập cũ có thể dính lệnh trước → lấy lệnh CUỐI (mới nhất).
        cmd = None
        if found:
            cmd = "@GOTO_%s_%s_%s" % found[-1]
        # Luôn Gửi để ô nhập trống (giống P2), kể cả khi copy lỗi.
        if not self._send_and_close():
            return None
        if cmd:
            self._log(f"   📣 Đã gửi vị trí lên Đoàn: {cmd}", "ACTION")
        else:
            self._log("   ⚠️ Không đọc được @GOTO từ ô chat của trưởng",
                      "WARNING")
        return cmd

    # ── phụ: dán lệnh + click link chạy về sát trưởng ───────────────
    def goto(self, cmd):
        """Dán `cmd` → Gửi → tab Đoàn → click dòng mới nhất → chờ tới."""
        m = _GOTO_RE.search(cmd or '')
        if not m:
            self._log(f"   ⚠️ Lệnh @GOTO không hợp lệ: {cmd}", "WARNING")
            return False
        mid, tx, ty = int(m.group(1)), int(m.group(2)), int(m.group(3))
        tm = self.tm
        if not self._open_chat_doan():
            return False
        tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
        if not self._sleep(CHAT_INPUT_WAIT):
            return False
        tm.paste_chat_text(cmd, CLIENT_MODE, self.emu_id)
        if not self._sleep(CHAT_PASTE_SETTLE):
            return False
        if not self._send_and_close():
            return False
        tap = self._click_goto_line()
        self._log(f"   🖱 Click link chat mới nhất {tap}", "ACTION")
        return self._wait_arrived(mid, tx, ty, tap)

    def _click_goto_line(self):
        """Click dòng chat MỚI NHẤT (đáy khung 3 dòng) — link của chính mình."""
        self.tm.select_chat_doan_tab(CLIENT_MODE, self.emu_id)
        bottom = ROI_CHAT_LINE_STACK_720[-1]
        tap = (COORD_PHASE_4_CLICK_CHAT_LINE_720[0],
               (bottom[1] + bottom[3]) // 2)
        self.tm._tap_at_720p(*tap, CLIENT_MODE, self.emu_id)
        return tap

    def _read_hud(self):
        frame = None
        try:
            frame = self.adapter.screencap(self.emu_id)
        except Exception:
            frame = None
        if frame is None:
            return None
        try:
            return self.tm.read_current_location(frame)
        except Exception:
            return None

    def _wait_arrived(self, map_id, tx, ty, tap,
                      tol=COORD_TOLERANCE):
        """5 s khởi động → HUD đứng yên 2 lần tại toạ độ sát đích."""
        if not self._sleep(ARRIVE_WARMUP_S):
            return False
        map_name = (MAP_GOTO_DB.get(int(map_id)) or {}).get('name') or ''
        need_map = normalize_map_name(map_name) if map_name else ''
        deadline = time.time() + TRAVEL_TIMEOUT_S
        last = None
        stuck = 0
        reclick = 0
        while time.time() < deadline:
            if self._stop():
                return False
            info = self._read_hud()
            x = (info or {}).get('x', -1)
            y = (info or {}).get('y', -1)
            if x < 0 or y < 0:
                last, stuck = None, 0
            else:
                if (last is not None and abs(last[0] - x) <= 1
                        and abs(last[1] - y) <= 1):
                    stuck += 1
                else:
                    last, stuck = (x, y), 0
                if stuck >= ARRIVE_STUCK:
                    ok_map = True
                    if need_map:
                        ok_map = map_names_match(
                            (info or {}).get('map_norm', ''), need_map)
                    if (ok_map and abs(x - tx) <= tol
                            and abs(y - ty) <= tol):
                        self._log(f"   ✅ Đã tới sát trưởng ({x},{y})",
                                  "ACTION")
                        return True
                    reclick += 1
                    if reclick > ARRIVE_MAX_RECLICK:
                        self._log(
                            f"   ⚠️ Đứng yên ({x},{y}) lệch đích "
                            f"({tx},{ty}) — bấm lại {ARRIVE_MAX_RECLICK} "
                            f"lần không tới, thôi chờ", "WARNING")
                        return False
                    self._log(
                        f"   🔁 Đứng yên ({x},{y}) lệch đích ({tx},{ty}) — "
                        f"bấm lại link ({reclick}/{ARRIVE_MAX_RECLICK})",
                        "WARNING")
                    self.tm.select_chat_doan_tab(CLIENT_MODE, self.emu_id)
                    self.tm._tap_at_720p(*tap, CLIENT_MODE, self.emu_id)
                    last, stuck = None, 0
                    if not self._sleep(ARRIVE_WARMUP_S):
                        return False
                    continue
            if not self._sleep(2.0):
                return False
        self._log("   ⚠️ Hết giờ chờ hội tụ — vẫn bật sync", "WARNING")
        return False


__all__ = ["ChatConverge"]
