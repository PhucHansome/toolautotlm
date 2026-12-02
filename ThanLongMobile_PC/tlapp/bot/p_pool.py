"""Dồn vàng khoá — mô hình ĐIỂM CHỜ (quay lại 2026-11-28 đợt 17).

Mô hình (theo chốt 2026-11-22/25, khôi phục sau khi bỏ "trưởng đi nhận
đồ tại bãi phụ"):

  * Trưởng KHÔNG rời Đại Lý để nhận đồ: đứng ĐIỂM GIAO DỊCH
    (`@GOTO_2_240_217` mặc định, hoặc `@GOTO_2_207_230`) khi rảnh, bật
    cờ `pool_leader_ready` để phụ biết mà rời bãi.
  * Phụ hết chu kì / bấm 💰: chờ cờ đó → tắt auto → P3 về Đại Lý →
    chat @GOTO điểm chờ → lên ngựa 1 lần → click dòng chat → đứng yên →
    mở Đội ngũ → giao dịch → trị liệu → chat @GOTO bãi → về cày.
  * Trưởng nhận xong 1 phụ → hạ cờ → đi Bỏ Lương bán → quay lại điểm
    chờ → bật cờ → chờ phụ kế. Mỗi lúc đúng 1 phụ (gate FIFO).
  * Mode 1 (không tích "cùng train"): trưởng P1 rồi ra điểm chờ, lặp
    nhận → bán → về điểm chờ vô hạn.
  * Mode 2 (tích "cùng train"): trưởng có chu kì riêng như acc thường
    (P1 → P2 → train → P3/P4 bán) rồi ra điểm chờ nhận các phụ đã xếp
    lượt; nhận đủ N phụ (hoặc im 300 s) → về bãi mình → T0 mới. Phụ
    đếm theo T0 của trưởng (+3 s × thứ tự tab) qua `pool_round`.

Vòng giao dịch dùng chuỗi 12 bước đã kiểm chứng live (p_pool_trade.py).
"""
import re
import time

import cv2

from tlapp.bot.context import *  # noqa: F401,F403
from tlapp.state.runtime import (
    acquire_pool_trip,
    clear_pool_trade_flags,
    get_pool_leader_ready,
    get_pool_trade_flag,
    get_train_spot,
    is_city_map_id,
    live_map_id_for_name,
    pool_trip_owner,
    release_pool_trip,
    resolve_map_id,
    set_pool_leader_ready,
    set_pool_trade_flag,
)
from tlapp.team.kernel import (
    ARRIVAL_STARTUP_SECONDS,
    COORD_PHASE_4_CLICK_CHAT_LINE_720,
    COORD_SHOP_CLOSE_720,
    COORD_TOLERANCE,
    KNOWN_MAP_IDS,
    PHOBAN_CONFIGS,
    ROI_CHAT_LINE_STACK_720,
    map_names_match,
)
from tlapp.text.text import normalize_map_name

# Chỗ bán của trưởng (chốt 2026-11-24).
POOL_SELL_CMD = '@GOTO_2_218_199'
# Chỗ Trị liệu ở Đại Lý (giống bước 2 của P4).
POOL_HEAL_CMD = '@GOTO_2_291_171'
# NPC Trị liệu + nút hội thoại "Ta biết rồi" (giống nhánh trị liệu P4).
POOL_HEAL_NPC = (844, 478)
POOL_HEAL_DIALOG = (450, 417)
# ── Điểm giao dịch trong Đại Lý (chốt 2026-11-22/25, khôi phục 28/11) ──
# Trưởng đứng đây chờ nhận đồ; phụ chat @GOTO về đây giao dịch. Gần chỗ
# bán, không có NPC nên không lỡ tay bấm vào ai.
# User được tự nhập toạ độ (UI), nhưng BẮT BUỘC trong Đại Lý: map id 2
# theo MAP_GOTO_DB (2 = Đại Lý, 3 = Lạc Dương, 4 = Tô Châu).
POOL_WAIT_MAP_ID = 2
POOL_WAIT_CMDS = ('@GOTO_2_240_217', '@GOTO_2_207_230')
POOL_WAIT_CMD_DEFAULT = POOL_WAIT_CMDS[0]


def normalize_wait_cmd(text):
    """Chuẩn hoá điểm chờ user nhập → '@GOTO_2_x_y'; None nếu sai/không
    phải Đại Lý (map id khác 2 hoặc thiếu toạ độ)."""
    m = re.match(r'@[Gg][Oo][Tt][Oo]_(\d+)_(\d+)_(\d+)$',
                 (text or '').strip())
    if not m or int(m.group(1)) != POOL_WAIT_MAP_ID:
        return None
    return f"@GOTO_{m.group(1)}_{m.group(2)}_{m.group(3)}"
# Chờ tối đa 1 chặng chat @GOTO tới điểm chờ / Bỏ Lương.
POOL_TRAVEL_WAIT_S = 180.0
# Đích là NPC (Bỏ Lương/Trị liệu): đứng yên mà lệch đích > 2 px + không
# icon "..." thì wait_for_npc_button tự bấm lại link tối đa 2 lần; vẫn
# không tới thì bỏ lượt sau 90 s (trước đây chờ 300 s — live 29/11 trưởng
# kẹt 5 phút ở (224,204) nên mất lượt bán). Điểm chờ không đổi.
POOL_NPC_ARRIVE_WAIT_S = 90.0
POOL_NPC_ARRIVE_RECLICKS = 2
# Mode 2 ("trưởng cùng train"): phụ neo chu kì vào mốc T0 của trưởng,
# +3 s theo thứ tự tab; chờ tối đa 30 s cho trưởng ghi mốc (P1/P2 chu kì
# 1 lệch nhau giữa các tab).
POOL_SUB_STAGGER_S = 3.0
POOL_ROUND_WAIT_S = 30.0
# Trưởng mode 2 nhận phụ tới khi: đủ `pool_subs_total` phụ, hoặc im lặng
# 300 s (không còn phụ nào xin lượt) thì về bãi mở chu kì mới.
POOL_ROUND_IDLE_S = 300.0
# Chốt tới nơi 28/11: HUD phải đứng yên POOL_ARRIVE_STUCK lần ĐÚNG toạ độ
# đích (±POOL_ARRIVE_TOL = 0 px) mới tính là đã tới. Đứng yên sai chỗ thì
# bấm lại dòng chat tối đa POOL_ARRIVE_MAX_RECLICKS lần rồi bỏ lượt.
# Chốt 28/11 đợt 14: đích là map NGOÀI thành → đứng yên 2 lần trên đúng map
# đích là đủ (toạ độ do HUD phụ đọc + auto-walk dừng lệch nên không thể
# khớp tuyệt đối); đích trong thành vẫn giữ luật toạ độ.
# Chốt 28/11 đợt 15: luật trên yêu cầu "đã chạy tới" (moved) — phụ đứng sẵn
# ở bãi rồi chat lại link thì không di chuyển → kẹt bấm lại 5 lần. Nay đứng
# đúng map + sát đích ≤ COORD_TOLERANCE cũng đủ (không đòi moved).
POOL_ARRIVE_STUCK = 2
POOL_ARRIVE_TOL = 0
POOL_ARRIVE_MAX_RECLICKS = 5
# ID map do game tự sinh cho Phó Bản, không nằm trong config: 1000 = Thiên
# Long Tự, 1500 = Mộ Dung (đọc từ lệnh máy bay trong log live 24/11). Bãi
# train thường dùng id 2..86 nên id từ 1000 trở lên là Phó Bản.
POOL_INSTANCE_MAP_ID_MIN = 1000
# ── Đọc trạng thái auto từ icon HUD phải (chốt 28/11 đợt 11) ────────
# Auto BẬT = icon "Đánh quái" có vành cam tròn; TẮT = icon nâu "AUTO"
# không vành. Đo trên ảnh live 28/11 (hệ 720): BẬT 142–588 px cam trải
# đủ 4 góc; TẮT 27–29 px và 0 góc ≥15 px. Ngưỡng 90 px + ≥3 góc.
POOL_AUTO_ICON_ROI = (1040, 90, 1120, 142)
POOL_AUTO_ON_PX = 90
POOL_AUTO_ON_QUADS = 3
POOL_AUTO_QUAD_MIN_PX = 15
POOL_AUTO_SET_TRIES = 3
POOL_AUTO_TAP_WAIT_S = 2.0
# Chốt 28/11 (live 17:04): đọc icon "nâu" MỘT lần mà tin ngay là đã tắt thì
# tool bỏ luôn nút "Dừng" trong khi auto thật vẫn chạy (ảnh 17:05:24 còn
# vành cam + "TỰ ĐỘNG ĐÁNH...") → thẻ mục tiêu không hiện, giao dịch lỗi 3
# lượt. Chiều TẮT phải đọc lại sau 0.6 s, cả 2 lần "nâu" mới bỏ qua nút.
POOL_AUTO_OFF_CONFIRM_S = 0.6
# Thanh auto đang mở có 2 nút riêng: "Đánh quái" (901,115) = BẬT, "Dừng"
# (1016,117 — dấu X đỏ) = TẮT. Đo từ ảnh live 28/11 13:55; trước đây tắt
# cũng bấm (901,115) nên auto không tắt.
POOL_AUTO_STOP_720 = (1016, 117)
# Thanh auto đang MỞ thì vùng icon HUD hiện nút menu (nâu) → đọc trạng
# thái sai. Nhận biết thanh mở bằng dấu X đỏ của nút "Dừng" tại
# (1000..1035, 100..135): mở 140 px đỏ, đóng 0–24 px → ngưỡng 60.
# Chốt 29/11 (live o0NVT0o 15:44): BỎ tín hiệu "dải vàng" của bản cũ —
# đứng ở Đại Lý thanh ĐÓNG vẫn đo được 353 px vàng (đường chỉ dẫn vàng
# trên nền đá cắt qua ROI) > ngưỡng 150 → tưởng thanh mở → tắt auto /
# mở Thiết lập đều bấm mù xuống bản đồ. X đỏ: mở 140 / đóng 0–4 px.
POOL_AUTO_STOP_ROI = (1000, 100, 1035, 135)
POOL_AUTO_STOP_RED_MIN = 60
# Chốt 28/11 đợt 12: mọi cú bấm vào thanh auto chỉ được thực hiện SAU khi
# đã xác nhận thanh mở (poll 0.25 s, tối đa 3 s). Bấm mù khi thanh chưa
# mở = cú bấm rơi xuống bản đồ → nhân vật chạy đi chỗ khác.
POOL_AUTO_BAR_WAIT_S = 3.0
POOL_AUTO_BAR_POLL_S = 0.25

# Toast hệ thống "Vị trí này không thể đến được!" (chữ cyan giữa-trên màn
# hình): game chỉ báo khi bấm link tới ĐÚNG chỗ nhân vật đang đứng → đó là
# bằng chứng ĐÃ TỚI ĐÍCH, chat/bấm link tiếp là vô nghĩa (user chốt 29/11).
# Bộ dò nằm ở TMP4.detect_unreachable_toast (dùng chung với bước chờ NPC);
# ở đây chỉ cần cửa sổ quan sát ngay sau cú bấm link.
POOL_TOAST_WAIT_S = 2.0


class BotPool:
    # ── Cờ chế độ ────────────────────────────────────────────────────
    def _pool_enabled(self):
        return bool(self.config.get('pool_enabled'))

    def _pool_role(self):
        return self.config.get('pool_role') or ''

    def _pool_leader_wait(self):
        """Trưởng trong nhóm → nhận đồ tại ĐIỂM GIAO DỊCH trong Đại Lý.

        Mode 1 (mặc định): không train, đứng điểm chờ nhận phụ vô hạn.
        Mode 2 ("cùng train"): vẫn cày chu kì riêng, cuối chu kì ra điểm
        chờ nhận các phụ đã xếp lượt rồi về bãi mở chu kì mới (T0).
        """
        return self._pool_enabled() and self._pool_role() == 'leader'

    def _pool_leader_train_mode(self):
        """Mode 2: trưởng vẫn cày như acc thường + nhận phụ cuối chu kì."""
        return bool(self.config.get('pool_train_with_leader'))

    def _pool_wait_cmd(self):
        """Điểm chờ = preset hoặc toạ độ user tự nhập, BẮT BUỘC Đại Lý."""
        cmd = (self.config.get('pool_wait_cmd')
               or POOL_WAIT_CMD_DEFAULT)
        norm = normalize_wait_cmd(cmd)
        if norm is None:
            self._log(f"⚠️ Điểm chờ '{cmd}' không hợp lệ — phải là "
                      f"@GOTO_{POOL_WAIT_MAP_ID}_x_y (trong Đại Lý); dùng "
                      f"{POOL_WAIT_CMD_DEFAULT}", "WARNING")
            return POOL_WAIT_CMD_DEFAULT
        return norm

    def _pool_sub_mode(self):
        """Phụ trong nhóm → hết chu kì về điểm chờ giao dịch."""
        return self._pool_enabled() and self._pool_role() == 'sub'

    @staticmethod
    def _parse_goto_cmd(cmd):
        m = re.match(
            r'@[Gg][Oo][Tt][Oo]_(\d+)_(\d+)_(\d+)', (cmd or '').strip())
        if not m:
            return None
        return int(m.group(1)), int(m.group(2)), int(m.group(3))

    # ── Chat: mở popup Quân Đoàn → dán → Gửi → đóng popup ──────────
    def _pool_chat_send(self, text):
        tm = self.tm
        step = 0.7
        tm.ensure_chat_popup_closed(CLIENT_MODE, self.emu_id)
        for fn, wait in (
                (tm.click_chat_3_dots, step),
                (tm.click_chat_dropdown, step),
                (tm.click_chat_dropdown_detail_quandoan, step),
                (tm.click_chat_input_box, CHAT_INPUT_WAIT)):
            fn(CLIENT_MODE, self.emu_id)
            if not self._sleep(wait):
                return False
        tm.paste_chat_text(text, CLIENT_MODE, self.emu_id)
        if not self._sleep(CHAT_PASTE_SETTLE):
            return False
        tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
        if not self._sleep(step):
            return False
        tm.click_chat_click_close_popup_chat(CLIENT_MODE, self.emu_id)
        if not self._sleep(step):
            return False
        # Chốt 28/11 (đợt 9): chat xong phải bấm qua tab "Đoàn" (có kiểm
        # tra nút đỏ) — 3 dòng hiển thị mới là kênh Quân Đoàn, dòng đáy
        # mới là @GOTO của mình để click link chạy.
        return self._pool_select_doan_tab()

    # ── Chờ tới đích: đứng yên 2 lần ĐÚNG toạ độ đích ──────────────
    def _pool_confirm_arrival(self, parsed, who, rescue_coord=(632, 700),
                              tol=POOL_ARRIVE_TOL, require_map_norm=None,
                              max_wait=None):
        """'ARRIVED' | 'RETRY' | 'STOP'. Raise _HijackNow khi P6 chen.

        `parsed` có toạ độ đích → chốt 28/11: chỉ tính đã tới khi HUD đứng
        yên POOL_ARRIVE_STUCK lần tại ĐÚNG toạ độ đó (±`tol`, mặc định 0).
        Đích là map NGOÀI thành: đứng yên 2 lần trên đúng map đích (đã chạy
        khỏi chỗ bấm link, hoặc đang ở sát đích ≤ COORD_TOLERANCE) là đủ —
        không đòi khớp toạ độ tuyệt đối, tránh OCR toạ độ lệch 1 chữ số làm
        bấm lại link/trễ lượt.
        `parsed=None` = chỉ chờ đứng yên (không so toạ độ); kèm
        `require_map_norm` (vd 'DAILY') thì HUD phải đúng map đó mới chốt.
        """
        if parsed:
            return self._pool_wait_exact_arrival(
                parsed, who, rescue_coord, tol=tol,
                require_map_norm=require_map_norm, max_wait=max_wait)
        res = self.tm.wait_for_arrival_stuck_only(
            emulator_id=self.emu_id, poll_interval=2.0,
            event_pump=self._pump_pause, target_location=None,
            click_rescue_coord=rescue_coord, stuck_threshold=2,
            max_wait=max_wait, check_daily_rescue=True,
            client_mode=CLIENT_MODE, require_map_norm=require_map_norm)
        status = (res or {}).get('status', 'UNKNOWN')
        loc = (res or {}).get('last_current_location') or {}
        if status == 'STOPPED':
            return 'STOP'
        if status == 'HIJACKED':
            raise _HijackNow()
        if status != 'ARRIVED':
            self._log(f"⚠️ Chưa xác nhận tới đích ({status})", "WARNING")
            return 'RETRY'
        lx, ly = loc.get('x', -1), loc.get('y', -1)
        self._log(f"{who} tại đích ({lx},{ly})", "ACTION")
        self._user_info(f"{who} tại đích ({lx},{ly})")
        self._p5_arrived()
        return 'ARRIVED'

    def _pool_arrival_same_map(self, parsed, info):
        """Đích là map NGOÀI thành → đứng đúng map đó là đủ tới nơi.

        Toạ độ đích lấy từ dòng chat phụ (HUD của phụ tự đọc), còn
        auto-walk của game dừng lệch vài đơn vị và OCR toạ độ cũng hay
        lệch 1 chữ số. Log live 28/11 16:22: trưởng đứng yên ở
        TRUONGBACHSON (108,115) vs đích (103,115) → đòi khớp tuyệt đối
        nên bấm lại link 5 lần + đăng lại @GOTO, mất ~2 phút rồi bỏ lượt
        (phụ chờ quá 300 s). Chốt: map khớp + đứng yên 2 lần là tới nơi.
        Đích trong THÀNH (Đại Lý...) vẫn đòi đúng toạ độ như cũ.
        """
        try:
            if is_city_map_id(parsed[0]):
                return False
        except Exception:
            return False
        info = info or {}
        # Tên map lấy từ chat là toạ độ ĐÍCH, không phải vị trí hiện tại.
        if info.get('name_source') != 'hud':
            return False
        norm = info.get('map_norm') or ''
        if not norm:
            return False
        try:
            mid = live_map_id_for_name(norm)
        except Exception:
            mid = None
        if mid is None:
            try:
                mid = resolve_map_id(norm)
            except Exception:
                mid = None
        return mid is not None and mid == parsed[0]

    def _pool_wait_exact_arrival(self, parsed, who, rescue_coord,
                                 tol=POOL_ARRIVE_TOL, require_map_norm=None,
                                 max_wait=None):
        """Poll HUD 2 s/lần: đứng yên 2 lần ĐÚNG toạ độ đích mới 'ARRIVED'.

        Đứng yên sai chỗ → bấm lại dòng chat (link) để nhân vật chạy lại;
        quá POOL_ARRIVE_MAX_RECLICKS lần thì trả 'RETRY' để luồng ngoài
        đăng lại @GOTO. 'STOP' khi user bấm ■; raise _HijackNow khi P6.
        """
        deadline = time.time() + (
            max_wait if max_wait else POOL_TRAVEL_WAIT_S)
        if not self._sleep(ARRIVAL_STARTUP_SECONDS):
            return 'STOP'
        need_map = normalize_map_name(require_map_norm) if require_map_norm else ''
        last = None
        stuck = 0
        reclick = 0
        once = None       # mẫu toạ độ đầu tiên sau khi bấm link
        moved = False     # nhân vật đã chạy khỏi chỗ bấm link chưa
        while True:
            if self._should_stop():
                return 'STOP'
            if is_hijacked():
                raise _HijackNow()
            if time.time() >= deadline:
                self._log(f"⚠️ {who}: hết giờ chờ tới đích", "WARNING")
                return 'RETRY'
            frame = self._capture()
            info = None
            if frame is not None:
                try:
                    info = self.tm.read_current_location(frame)
                except Exception:
                    info = None
            x = (info or {}).get('x', -1)
            y = (info or {}).get('y', -1)
            if x < 0 or y < 0:
                last, stuck = None, 0
            else:
                if once is None:
                    once = (x, y)
                elif (not moved and (abs(x - once[0]) > 2
                                     or abs(y - once[1]) > 2)):
                    moved = True
                # OCR toạ độ nhảy ±1 px giữa 2 lần đọc (vẫn cùng một chỗ
                # đứng) — so tuyệt đối sẽ không bao giờ đếm đủ "đứng yên"
                # và chờ hết giờ oan (live 29/11 15:03).
                if (last is not None and abs(last[0] - x) <= 1
                        and abs(last[1] - y) <= 1):
                    stuck += 1
                else:
                    last, stuck = (x, y), 0
            if x >= 0 and y >= 0 and stuck >= POOL_ARRIVE_STUCK:
                exact = (abs(x - parsed[1]) <= tol
                         and abs(y - parsed[2]) <= tol)
                if need_map:
                    exact = exact and map_names_match(
                        (info or {}).get('map_norm', ''), need_map)
                if not exact and self._pool_arrival_same_map(parsed, info):
                    # Chốt 28/11 đợt 15: phụ đã đứng sẵn ở bãi rồi mới chat
                    # lại link → cú click không làm nó di chuyển nên `moved`
                    # mãi False, luật nới đợt 14 không bao giờ chạy. Đứng
                    # đúng map + sát đích (≤ COORD_TOLERANCE, sai số HUD/OCR
                    # kiểu 103→108) cũng tính là tới nơi.
                    near = (parsed[0] < POOL_INSTANCE_MAP_ID_MIN
                            and abs(x - parsed[1]) <= COORD_TOLERANCE
                            and abs(y - parsed[2]) <= COORD_TOLERANCE)
                    if moved or near:
                        exact = True
                        self._log(
                            f"{who} đứng yên trên ĐÚNG map đích "
                            f"'{info.get('map_name') or ''}' tại ({x},{y}) — "
                            f"lệch toạ độ ({parsed[1]},{parsed[2]}), "
                            f"{'đã chạy tới' if moved else 'đã ở sát đích'}"
                            f" nên tính là tới nơi", "ACTION")
                if exact:
                    self._log(f"{who} đứng yên tại đích ({x},{y}) — "
                              f"{stuck + 1} lần đọc liên tiếp", "ACTION")
                    self._user_info(f"{who} tại đích ({x},{y})")
                    self._p5_arrived()
                    return 'ARRIVED'
                reclick += 1
                if reclick > POOL_ARRIVE_MAX_RECLICKS:
                    self._log(f"⚠️ {who}: đứng yên ({x},{y}) mãi không đúng "
                              f"đích ({parsed[1]},{parsed[2]})", "WARNING")
                    return 'RETRY'
                self._log(f"⚠️ Đứng yên ({x},{y}) lệch đích "
                          f"({parsed[1]},{parsed[2]}) — bấm lại dòng chat "
                          f"({reclick}/{POOL_ARRIVE_MAX_RECLICKS})",
                          "WARNING")
                self.tm._tap_at_720p(*rescue_coord, CLIENT_MODE, self.emu_id)
                self._arm_p5_after_link()
                if self._pool_wait_unreachable_toast():
                    self._log(f"{who}: game báo 'Vị trí này không thể đến "
                              f"được!' — đã ở đích, không bấm lại nữa",
                              "ACTION")
                    self._p5_arrived()
                    return 'ARRIVED'
                last, stuck = None, 0
                if not self._sleep(ARRIVAL_STARTUP_SECONDS):
                    return 'STOP'
                continue
            if not self._sleep(2.0):
                return 'STOP'

    # ── Tab chat "Đoàn": phải bật trước khi click dòng link ──────────
    def _pool_select_doan_tab(self):
        """Nhờ TeamManager bật tab "Đoàn" (bấm + kiểm tra nút đỏ).

        Chốt 28/11 (đợt 9): chat xong phải bấm qua tab Đoàn thì 3 dòng
        chat mới là kênh Quân Đoàn, dòng đáy mới là @GOTO của mình; bấm
        nhầm kênh thì link không chạy. Bấm hụt chỉ cảnh báo, không chặn
        lượt — `_pool_confirm_arrival` vẫn tự bấm lại/đăng lại @GOTO.
        """
        if not self.tm.select_chat_doan_tab(
                CLIENT_MODE, self.emu_id, event_pump=self._pump_pause):
            self._log("⚠️ Không bật được tab chat 'Đoàn' — link có thể "
                      "không chạy", "WARNING")
        return True

    # ── Click ĐÚNG dòng chat vừa đăng (không click mù toạ độ cố định) ──
    def _pool_click_goto_line(self, parsed):
        """Click dòng chat vừa đăng; trả toạ độ đã click.

        Chốt 28/11: KHÔNG OCR chat để đoán dòng — ta vừa tự đăng lệnh lên
        kênh Quân Đoàn nên dòng mới nhất (ĐÁY khung 3 dòng) chính là dòng
        của mình. OCR 3 dòng chat tốn ~4-10 s mà hay đọc sai số. Click
        thẳng dòng đáy, giống bước 5/12 của luồng Phó Bản (bấm thẳng
        632,700). Trước khi click phải chắc tab "Đoàn" đang bật (đợt 9).
        """
        self._pool_select_doan_tab()
        bottom_roi = ROI_CHAT_LINE_STACK_720[-1]
        tap = (COORD_PHASE_4_CLICK_CHAT_LINE_720[0],
               (bottom_roi[1] + bottom_roi[3]) // 2)
        self.tm._tap_at_720p(*tap, CLIENT_MODE, self.emu_id)
        self._log(f"🖱 Click dòng chat mới nhất {tap} "
                  f"(bãi {parsed[1]},{parsed[2]})", "ACTION")
        self._arm_p5_after_link()
        return tap

    # ── Bãi train nằm trong PHÓ BẢN: dò tên từ dòng chat + vào cổng ──
    def _pool_detect_phoban_by_chat(self, parsed=None):
        """Đọc 3 dòng chat (mới nhất trước); trả key PHOBAN_CONFIGS nếu khớp.

        Dòng link @GOTO bãi train trong Phó Bản hiển thị tên map dạng
        "[Phó Bản-Mộ Dung (68, 59)]" chứ không phải toạ độ trơn. Kênh Quân
        Đoàn dùng chung nên nếu đọc được toạ độ thì phải khớp bãi của mình
        (±COORD_TOLERANCE) mới nhận. Đọc tối đa 2 lượt vì OCR chữ nhỏ có
        thể hụt ký tự.
        """
        for attempt in range(2):
            frame = self._capture()
            if frame is not None:
                for roi in reversed(ROI_CHAT_LINE_STACK_720):
                    try:
                        info = self.tm._read_location_from_roi(
                            frame, roi, label='Pool')
                    except Exception:
                        info = None
                    norm = ((info or {}).get('map_norm') or '').upper()
                    if not norm:
                        continue
                    ix = info.get('x', -1)
                    iy = info.get('y', -1)
                    if (parsed and ix >= 0 and iy >= 0
                            and (abs(ix - parsed[1]) > COORD_TOLERANCE
                                 or abs(iy - parsed[2]) > COORD_TOLERANCE)):
                        continue
                    for key in PHOBAN_CONFIGS:
                        if map_names_match(norm, key, threshold=0.8):
                            self._log(f"🏯 Dòng chat là map Phó Bản: "
                                      f"{info.get('map_name') or norm}", "INFO")
                            return key
            if attempt < 1 and not self._sleep(0.6):
                break
        return None

    def _pool_phoban_key(self, parsed, chat_key):
        """Chọn config Phó Bản: ưu tiên tên đọc từ chat, sau đó theo map id."""
        if chat_key:
            return chat_key
        mid = parsed[0] if parsed else -1
        for key, known_mid in KNOWN_MAP_IDS.items():
            if known_mid == mid:
                return key
        return None

    def _pool_enter_phoban_and_farm(self, spot, key, post_arrival_steps=True):
        """Áp luật teleport Phó Bản (luồng 12 bước của P4) rồi về bãi trong đó."""
        cfg = PHOBAN_CONFIGS[key]
        name = cfg.get('name_display', key)
        self._log(f"🏯 Bãi train nằm trong {name} — link chat không tự chạy, "
                  f"vào cổng theo luật teleport ({cfg.get('goto_npc_cmd')})",
                  "ACTION")
        self._user_step(f"Vào Phó Bản: {name}")
        try:
            res = self.tm._execute_phoban_flow(
                CLIENT_MODE, self.emu_id, self._pump_pause, spot, cfg,
                on_link_click=self._arm_p5_after_link,
                post_arrival_steps=post_arrival_steps,
                pool_mode=True) or {}
        except Exception as e:
            self._log(f"❌ Luồng Phó Bản lỗi: {e}", "ERROR")
            res = {}
        if is_hijacked():
            raise _HijackNow()
        status = res.get('status', 'UNKNOWN')
        if status == 'ARRIVED':
            self._p5_arrived()
            self._log(f"✅ Đã về bãi trong {name}", "ACTION")
            self._user_info(f"✅ Đã về bãi: {name}")
            return True
        self._log(f"⛔ Chưa vào được {name} ({status}) — không bấm mù",
                  "ERROR")
        self._user_info(f"⛔ Chưa về được bãi trong {name}")
        return False

    # ── Chat @GOTO rồi click dòng chat để chạy tới ─────────────────
    def _pool_toast_unreachable(self, frame=None):
        """Có toast "Vị trí này không thể đến được!" trên màn hình?

        Game báo câu này khi bấm link tới đúng chỗ nhân vật đang đứng —
        tức là đã tới nơi, không cần chat/bấm lại (user chốt 29/11). Bộ dò
        dùng chung với bước chờ NPC (TMP4.detect_unreachable_toast).
        """
        if frame is None:
            frame = self._capture()
        if frame is None:
            return False
        return bool(self.tm.detect_unreachable_toast(frame))

    def _pool_wait_unreachable_toast(self, timeout=POOL_TOAST_WAIT_S):
        """Ngay sau cú bấm link: toast "không thể đến được" có hiện không?

        Chỉ gọi NGAY sau `_pool_click_goto_line` của chính mình — toast chỉ
        sống vài giây nên cửa sổ này không thể dính toast của bước trước.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self._sleep(0.3):
                return False
            if self._pool_toast_unreachable():
                return True
        return False

    def _pool_travel(self, who, cmd, confirm_by='coord',
                     tol=POOL_ARRIVE_TOL):
        """Gửi @GOTO + click dòng chat + xác nhận đã tới nơi.

        confirm_by='coord' (mặc định): chờ HUD đứng yên 2 lần ĐÚNG toạ độ
        trong lệnh (chốt 28/11, ±`tol` px). confirm_by='npc': đích có NPC
        thật (Bỏ Lương/Trị liệu) — đứng yên 2 vòng (toạ độ HUD lệch ≤1 px)
        VÀ thấy icon "..." 2 vòng liên tiếp mới cho bấm NPC (user chốt
        29/11: chỉ các vị trí Bỏ Lương/Trị liệu/Truyền mới check thêm
        icon; điểm chờ không NPC thì không). Đích NPC có cứu hộ: đứng yên
        mà lệch đích > 2 px + không icon → bấm lại link tối đa 2 lần, chờ
        tối đa `POOL_NPC_ARRIVE_WAIT_S` (90 s) thay vì 300 s.
        """
        parsed = self._parse_goto_cmd(cmd)
        if not parsed:
            self._log(f"⚠️ Lệnh @GOTO không hợp lệ: {cmd}", "WARNING")
            return False
        if confirm_by != 'npc':
            # Đường đi có thể qua nhiều map (vd ra khỏi Phó Bản rồi đi bộ
            # tới Đại Lý) → đăng lại @GOTO 2 lượt nếu lượt đầu hụt.
            for attempt in (1, 2):
                if attempt == 2:
                    self._log(f"⚠️ {who}: chưa tới đích — đăng lại @GOTO",
                              "WARNING")
                self._log(f"{who} chat @GOTO: {cmd}", "ACTION")
                if not self._pool_chat_send(cmd):
                    return False
                if not self._sleep(0.5):
                    return False
                tap = self._pool_click_goto_line(parsed)
                # Bấm link khi đã đứng đúng đích → game hiện toast "Vị trí
                # này không thể đến được!". Đó là bằng chứng đã tới nơi;
                # tiếp tục chờ OCR chỉ tổ trượt vì ảnh nhảy 1 px (live
                # 29/11: đứng đúng (240,217) mà vẫn chat lại 3 lần).
                if self._pool_wait_unreachable_toast():
                    self._log(f"{who}: game báo 'Vị trí này không thể đến "
                              f"được!' — đã ở đích, vào bước tiếp theo",
                              "ACTION")
                    self._p5_arrived()
                    return True
                if self._pool_confirm_arrival(
                        parsed, who=who, rescue_coord=tap,
                        tol=tol) == 'ARRIVED':
                    return True
            return False
        self._log(f"{who} chat @GOTO: {cmd}", "ACTION")
        if not self._pool_chat_send(cmd):
            return False
        if not self._sleep(0.5):
            return False
        tap = self._pool_click_goto_line(parsed)
        res = self.tm.wait_for_npc_button(
            client_mode=CLIENT_MODE, emu_id=self.emu_id,
            click_coord=tap, stuck_arrive=True, require_icon=True,
            arrive_coord=(parsed[1], parsed[2]),
            max_reclicks=POOL_NPC_ARRIVE_RECLICKS,
            max_wait=POOL_NPC_ARRIVE_WAIT_S,
            event_pump=self._pump_pause, label=who)
        status = (res or {}).get('status', 'UNKNOWN')
        if status == 'HIJACKED':
            raise _HijackNow()
        if status != 'ARRIVED':
            self._log(f"⚠️ {who}: chưa tới NPC ({status})", "WARNING")
            return False
        self._log(f"{who} đã tới NPC", "ACTION")
        self._p5_arrived()
        return True

    # ── Điểm giao dịch: chat @GOTO + click dòng chat tới nơi ────────
    def _pool_goto_wait_point(self, who):
        """Chat @GOTO điểm chờ rồi click dòng chat; True = đứng đúng điểm.

        Điểm chờ nằm TRONG thành nên giữ sai số COORD_TOLERANCE (auto-walk
        dừng lệch vài đơn vị quanh toạ độ @GOTO).
        """
        cmd = self._pool_wait_cmd()
        self._user_step(f"Ra điểm giao dịch {cmd}")
        if self._pool_travel(f'{who} → điểm chờ', cmd,
                             tol=COORD_TOLERANCE):
            return True
        self._log(f"⚠️ {who}: chưa tới được điểm giao dịch {cmd}",
                  "WARNING")
        return False

    def _pool_stand_at_wait_point(self, who, max_wait=8.0):
        """P3 vừa xong mà đã đứng sẵn điểm giao dịch chưa?

        P3 kết bằng chân P4-Short: bấm link chat trong HUD → nhân vật tự
        chạy tới sát điểm chờ và chốt khi đứng yên 2 vòng (chốt 29/11:
        không cần icon "..." — điểm chờ trong Đại Lý không có NPC).
        Live 29/11 14:22: phụ PC_1042A đứng yên (240,217) = đúng điểm chờ,
        nhưng luồng vẫn chat lại @GOTO rồi chờ thêm ~19 s mới giao dịch.
        Chốt 29/11 (user): chỉ cho lệch 1 px — auto-walk của game dừng đúng
        toạ độ @GOTO nên 2 lần đọc liên tiếp trùng nhau quanh đích (lệch
        tối đa 1 px mỗi trục) mới tính là tới nơi.
        """
        parsed = self._parse_goto_cmd(self._pool_wait_cmd())
        if not parsed:
            return False
        deadline = time.time() + max_wait
        last = None
        while True:
            if self._should_stop():
                return False
            if is_hijacked():
                raise _HijackNow()
            frame = self._capture()
            info = None
            if frame is not None:
                try:
                    info = self.tm.read_current_location(frame)
                except Exception:
                    info = None
            x = (info or {}).get('x', -1)
            y = (info or {}).get('y', -1)
            ok = (x >= 0 and y >= 0
                  and abs(x - parsed[1]) <= 1
                  and abs(y - parsed[2]) <= 1)
            # Đứng yên 2 lần đọc: OCR có thể nhảy ±1 px dù cùng chỗ đứng.
            same = (last is not None and abs(last[0] - x) <= 1
                    and abs(last[1] - y) <= 1)
            if ok and same:
                self._log(f"{who} đứng sẵn điểm chờ ({x},{y}) — không chat "
                          f"lại @GOTO, vào giao dịch luôn", "ACTION")
                self._user_info(f"{who} tại điểm chờ ({x},{y})")
                return True
            last = (x, y) if ok else None
            if time.time() >= deadline:
                return False
            if not self._sleep(0.5):
                return False

    def _pool_leader_take_post(self):
        """Trưởng (lại) đứng điểm giao dịch rồi bật cờ `pool_leader_ready`."""
        if not self._pool_goto_wait_point('👑 Trưởng'):
            return False
        self._pool_at_wait = True
        set_pool_leader_ready(True)
        self._log("📍 Trưởng đứng điểm giao dịch — báo phụ có thể về",
                  "ACTION")
        # Mode 1: trưởng đứng yên ở Đại Lý chờ phụ → không quét P5/P6
        # (tránh nhận nhầm popup trong thành). Mode 2 trưởng còn cày nên
        # giữ scanner.
        if not self._pool_leader_train_mode() and self._scanner is not None:
            self._log("🔕 Trưởng chờ phụ ở Đại Lý — tắt quét P5/P6")
            self._stop_scanner()
        return True

    def _pool_wait_leader_ready(self):
        """Phụ chờ trưởng đứng điểm giao dịch (vẫn cày trong lúc chờ).

        'READY' | 'RELEASED' (trưởng nhả lượt) | 'STOP'.
        Spec 2026-11-22: chờ KHÔNG giới hạn thời gian, không tự về bãi.
        """
        if get_pool_leader_ready():
            return 'READY'
        self._log("⏳ Chờ trưởng ra điểm giao dịch — vẫn cày trong lúc chờ",
                  "ACTION")
        self._user_info("⏳ Chờ trưởng ra điểm giao dịch")
        last_log = time.time()
        while not self._should_stop():
            if get_pool_leader_ready():
                self._log("👑 Trưởng đã đứng điểm giao dịch — dừng train "
                          "để về", "ACTION")
                self._user_info("👑 Trưởng đã sẵn sàng nhận đồ")
                return 'READY'
            if pool_trip_owner() != self.emu_id:
                self._log("⚠️ Lượt giao dịch bị nhả phía trưởng — cày tiếp",
                          "WARNING")
                return 'RELEASED'
            if time.time() - last_log >= 60.0:
                last_log = time.time()
                self._log("⏳ Vẫn chờ trưởng ra điểm giao dịch (auto vẫn "
                          "chạy)")
            if not self._sleep(2.0):
                return 'STOP'
        return 'STOP'

    # ── Hồi sinh P6 (không bán) ─────────────────────────────────────
    def _pool_revive(self):
        self._log("⚡ HIJACK P6 (nhóm) — hồi sinh ngay", "WARNING")
        self._p6_at_healer = False
        try:
            clear_p6_detected(self.emu_id)
            clear_hijack(self.emu_id)
            self._stop_scanner()
            if self._should_stop():
                return False
            frame = self._capture()
            if frame is not None:
                try:
                    info = self.tm.handle_phase_6_once(
                        client_mode=CLIENT_MODE, emu_id=self.emu_id,
                        frame_bgr=frame,
                        is_paused_callback=self._pump_pause,
                        stop_after_revive=True, skip_hijack_mgmt=True)
                    self._p6_at_healer = bool(
                        (info or {}).get('pc_at_healer'))
                except Exception as e:
                    self._log(f"❌ Lỗi P6: {e}", "ERROR")
            else:
                self._log("⚠️ Không chụp được frame — bỏ qua P6", "WARNING")
            self._p5_arrived()
            return True
        except Exception as e:
            self._log(f"❌ Lỗi hồi sinh P6: {e}", "ERROR")
            return False

    def _p6_heal_here(self, who='⚡ Hồi sinh'):
        """Đã đứng sẵn ở NPC trị liệu (P6 chạy tới bằng link chat)."""
        self._user_step("Trị liệu tại NPC (sau hồi sinh)")
        self.tm._tap_at_720p(*POOL_HEAL_NPC, CLIENT_MODE, self.emu_id)
        if not self._sleep(2.0):
            return False
        for _ in range(3):
            self.tm._tap_at_720p(*POOL_HEAL_DIALOG, CLIENT_MODE, self.emu_id)
            if not self._sleep(2.0):
                return False
        self._log("✔ Trị liệu xong (tại NPC sau hồi sinh)", "ACTION")
        return True

    def _p6_heal_and_return_farm(self, who='⚡ Hồi sinh', at_healer=False):
        """Sau hồi sinh: trị liệu → về bãi — KHÔNG bán.

        Chốt 28/11 (đợt 4): P6 gõ @GOTO vị trí trị liệu trong chat và chạy
        tới NPC trị liệu (icon "...") → `at_healer=True` thì chỉ bấm NPC +
        hộp thoại, không chat lại @GOTO nữa. P6 không xác nhận được NPC →
        fallback `_pool_sub_heal` (chat lại vị trí trị liệu như cũ).
        Tới bãi thì ghi mốc `_count_anchor_at` để chu kì mới tính từ lúc
        tới nơi (mọi mode).
        Trả 'BACK' đã về bãi | 'NO_SPOT' chưa lưu bãi | 'FAIL' không về.
        """
        if at_healer:
            self._p6_heal_here(who=who)
        else:
            if not self._pool_sub_heal(who=who):
                self._log("⚠️ Chưa trị liệu được — vẫn đi về bãi", "WARNING")
        self._user_step("Về bãi train sau hồi sinh")
        back = self._pool_return_to_farm(who=f'{who} → bãi')
        if back == 'BACK':
            self._count_anchor_at = time.time()
            self._saved_elapsed = 0
            self._cycle_total = 0
            self._log("🏃 Đã về bãi — chu kì mới tính từ lúc tới nơi",
                      "ACTION")
        return back

    def _pool_revive_heal_return(self, who='⚡ Hồi sinh'):
        """P6 trong nhóm: hồi sinh + trị liệu + về bãi (không bán)."""
        if self._pool_revive() is False:
            return 'STOP'
        return self._p6_heal_and_return_farm(
            who=who, at_healer=bool(getattr(self, '_p6_at_healer', False)))

    # ── Luồng trưởng mode 1: không train, đứng điểm chờ nhận phụ ────
    def _run_leader_wait_mode(self):
        self._log("👑 NHÓM TRƯỞNG — KHÔNG TRAIN (đứng điểm giao dịch chờ "
                  "phụ)", "ACTION")
        p1_done = False
        while not self._should_stop():
            try:
                # Chốt 2026-11-24: PHẢI tạo Quân Đoàn (P1) trước khi chat
                # @GOTO — chưa có quân đoàn thì kênh Quân Đoàn chưa tồn
                # tại, dán lệnh vào chat không gửi được. P1 idempotent
                # (đã có quân đoàn → chỉ mở/đóng cửa sổ) nên chạy lại an
                # toàn sau hồi sinh P6.
                if not p1_done:
                    self._user_step("Tạo Quân Đoàn (P1)")
                    if self._run_phase_1() is False:
                        return
                    p1_done = True
                self.phase_changed.emit("POOL_WAIT")
                if not self._pool_leader_take_post():
                    if not self._sleep(15.0):
                        return
                    continue
                self._run_pool_leader_receive()
                return
            except _HijackNow:
                if self._should_stop():
                    return
                set_pool_leader_ready(False)
                self._pool_at_wait = False
                if self._pool_revive() is False:
                    return
                # Trưởng chờ phụ đứng Đại Lý nên không có bãi để về; P6 đã
                # chạy tới NPC trị liệu thì chỉ bấm NPC, không chat lại.
                if getattr(self, '_p6_at_healer', False):
                    self._p6_heal_here(who='👑 Trưởng')
                else:
                    self._pool_sub_heal(who='👑 Trưởng')
                self._stop_scanner()
                self._log("⚡ Hồi sinh xong — về lại điểm giao dịch",
                          "WARNING")
                continue
            except Exception as e:
                self._log(f"❌ Trưởng chờ phụ lỗi: {e}", "ERROR")
                if not self._sleep(10.0):
                    return

    # ── Luồng trưởng mode 2: cày chu kì riêng + nhận phụ cuối chu kì ──
    def _run_leader_train_mode(self):
        """Trưởng 'cùng train': P1 → P2 → cày → P3 + bán → nhận phụ → về bãi.

        Mỗi vòng cày có cờ T0 do `_countdown` ghi (`set_pool_round`) để phụ
        neo nhịp. Hết chu kì: về Đại Lý bán lô của mình (KHÔNG về bãi như
        acc thường — bán xong còn phải ra điểm chờ), nhận các phụ đã xếp
        lượt (đủ `pool_subs_total` hoặc im lặng `POOL_ROUND_IDLE_S`), rồi
        về bãi mở chu kì mới.
        """
        self._log("👑 NHÓM TRƯỞNG — TRAIN CÙNG NHÓM (chu kì riêng + nhận "
                  "phụ tại điểm chờ)", "ACTION")
        first_cycle = True
        loop = 0
        while not self._should_stop():
            loop += 1
            self._step_count = 0
            self._log(f"🔁 ===== VÒNG TRƯỞNG #{loop} =====", "ACTION")
            self._user_info(f"🔁 ═══ Trưởng — chu kỳ #{loop} ═══")
            self._start_scanner(p5=False, p6=True)
            try:
                if first_cycle:
                    self._user_step("Tạo Quân Đoàn")
                    if self._run_phase_1() is False:
                        return
                    self._user_step("Gửi @GOTO + lưu bãi train")
                    if self._run_phase_2() is False:
                        return
                    if not self._force_sell_now:
                        if not self._turn_on_auto():
                            return
                    first_cycle = False
                else:
                    if not self._turn_on_auto():
                        return
                    if self.force_restart:
                        self.force_restart = False
                        self._log("🔄 Chạy lại P1 để đồng bộ trạng thái",
                                  "ACTION")
                        if self._run_phase_1() is False:
                            return
                    if self._skip_next_p2:
                        self._skip_next_p2 = False
                        self._log("⏭️ Skip P2 (vừa chạy lúc resume)")
                    else:
                        self._user_step("Gửi @GOTO về Đại Lý")
                        if self._run_phase_2() is False:
                            return
                self._force_sell_now = False

                r = self._countdown_after_arrival()
                if r is False:
                    return
                if r == "SKIP":
                    if not self._sleep_or_hijack(2.0):
                        return
                    continue
                if r == "RESUME":
                    self._log("▶ RESUME — P1 → P2 (lấy bãi train mới) rồi "
                              "cày tiếp", "ACTION")
                    if self._run_phase_1() is False:
                        return
                    if self._run_phase_2(force_first_cycle=True) is False:
                        return
                    self._skip_next_p2 = True
                    continue

                # Hết chu kì → về Đại Lý bán lô của trưởng (P4 chỉ bán,
                # KHÔNG chạy về bãi — còn phải ra điểm nhận phụ).
                if not self._acquire_turn():
                    return
                try:
                    healing = bool(self.config.get('auto_healing', False))
                    self._user_step("Về Đại Lý")
                    if self._run_phase_3() is False:
                        return
                    if not self._sleep_or_hijack(2.0):
                        return
                    status = self._pool_leader_sell_once()
                    if status == 'STOP':
                        return
                    if status != 'OK':
                        self._log("⚠️ Trưởng bán chưa xong — vẫn ra điểm "
                                  "chờ nhận phụ", "WARNING")
                    if healing:
                        self._pool_sub_heal(who='👑 Trưởng')
                    if not self._sleep_or_hijack(2.0):
                        return
                finally:
                    self._release_turn()

                res = self._run_pool_leader_cycle_serve()
                if res == 'STOP':
                    return
                if res != 'BACK':
                    self._log("⛔ Không về được bãi sau lượt nhận phụ — dừng "
                              "luồng trưởng", "ERROR")
                    self._user_info("⛔ Trưởng chưa về được bãi — kiểm tra "
                                    "rồi ▶")
                    return
            except _HijackNow:
                if self._should_stop():
                    return
                set_pool_leader_ready(False)
                self._pool_at_wait = False
                if self._handle_hijack() is False:
                    return
                self._user_info("⚡ Trọng Thương xong — chạy lại chu kỳ trưởng")
                continue
            except Exception as e:
                self._log(f"❌ Trưởng cùng-train lỗi: {e}", "ERROR")
                if not self._sleep(10.0):
                    return

    # ── Trưởng mode 2: ra điểm chờ nhận phụ rồi về bãi ──────────────
    def _run_pool_leader_cycle_serve(self):
        """'BACK' đã về bãi | 'STOP' | 'NO_SPOT' | 'FAIL'."""
        if not self._pool_leader_take_post():
            return 'FAIL'
        total_subs = int(self.config.get('pool_subs_total') or 0)
        served = 0
        idle_since = time.time()
        self._log(f"👑 Trưởng chờ nhận phụ tại điểm chờ (tối đa "
                  f"{total_subs or '∞'} phụ, im {POOL_ROUND_IDLE_S:.0f}s "
                  "thì về bãi)", "ACTION")
        self._set_pool_waiting(True)
        try:
            while not self._should_stop():
                if self._resume_after_pause:
                    self._resume_after_pause = False
                    self._log("▶ RESUME — tạo lại Quân Đoàn", "ACTION")
                    self._user_step("Resume: Tạo Quân Đoàn (P1)")
                    if self._run_phase_1() is False:
                        return 'STOP'
                    if not self._pool_leader_take_post():
                        return 'FAIL'
                    continue
                owner = pool_trip_owner()
                if owner and owner != self.emu_id:
                    self._log(f"📦 Phụ {owner} xin giao dịch — trưởng nhận "
                              "tại điểm chờ", "ACTION")
                    self._user_info(f"👑 Nhận đồ tại điểm chờ từ phụ {owner}")
                    try:
                        status = self._pool_leader_serve(owner)
                    finally:
                        release_pool_trip(owner)
                        clear_pool_trade_flags(owner)
                    if status == 'STOP':
                        return 'STOP'
                    served += 1
                    idle_since = time.time()
                    if status != 'OK':
                        self._log("⚠️ Lượt chưa trọn — vẫn tính đã phục vụ",
                                  "WARNING")
                    if total_subs and served >= total_subs:
                        self._log(f"✅ Đã nhận đủ {served}/{total_subs} phụ "
                                  "— về bãi", "ACTION")
                        break
                    continue
                if time.time() - idle_since >= POOL_ROUND_IDLE_S:
                    self._log(f"⌛ Im lặng {POOL_ROUND_IDLE_S:.0f}s — không "
                              "còn phụ xin lượt, về bãi", "WARNING")
                    break
                if not self._sleep(2.0):
                    return 'STOP'
        finally:
            self._set_pool_waiting(False)
        if self._should_stop():
            return 'STOP'
        set_pool_leader_ready(False)
        self._pool_at_wait = False
        self._user_step("Về bãi train")
        back = self._pool_return_to_farm(who='👑 Trưởng → bãi')
        if back == 'BACK':
            self._count_anchor_at = time.time()
            self._saved_elapsed = 0
            self._cycle_total = 0
            self._log("🏃 Trưởng đã về bãi — chu kì mới (T0) tính từ lúc "
                      "tới nơi", "ACTION")
        return back

    # ── Trưởng: nhận lượt phụ → về Đại Lý bán → chờ phụ kế ──────────
    def _pool_leader_sell_once(self):
        """Bán tại Bỏ Lương bằng chính vòng bán của P4 (sell_only)."""
        def _on_money(delta):
            self.money_earned.emit(self.emu_id, int(delta))
            self.money_deltas.append(int(delta))
            self._log(f"💰 Trưởng bán đồ: +{TM.format_money(delta)}",
                      "ACTION")
            self._user_info(f"💰 Bán đồ: +{TM.format_money(delta)}")

        # Điểm chờ nằm trong Đại Lý nhưng chưa chắc sát NPC Bỏ Lương →
        # chat @GOTO chỗ bán rồi click dòng chat như P3 chu kì thường.
        # Chốt 29/11 (user): Bỏ Lương có NPC thật nên phải đứng yên + thấy
        # icon "..." mới bấm (confirm_by='npc'), không bấm mù vào khoảng
        # không khi chưa tới.
        self._user_step("Đi tới Bỏ Lương")
        if not self._pool_travel('👑 Trưởng → Bỏ Lương', POOL_SELL_CMD,
                                 confirm_by='npc'):
            self._log("⚠️ Chưa tới Bỏ Lương — bỏ lượt bán", "WARNING")
            return 'FAIL'
        # Đang ở Đại Lý → tắt quét P5/P6 (giống _run_phase_4) để không quét
        # nhầm popup bán đồ.
        if self._scanner is not None:
            self._log("🔕 Tại Đại Lý — tắt quét P5/P6")
            self._stop_scanner()

        self._user_step("Bán đồ tại Bỏ Lương")
        res = self.tm.wait_and_click_phase_4(
            client_mode=CLIENT_MODE, emu_id=self.emu_id,
            event_pump=self._pump_pause, on_money_read=_on_money,
            arrival_poll_interval=2.0, sell_only=True)
        res = res or {}
        status = res.get('status', 'UNKNOWN')
        wallet = res.get('gold_after')
        if wallet is None and res.get('gold_before_reliable'):
            wallet = res.get('gold_before')
        if wallet is not None:
            self.last_known_gold = int(wallet)
            self.gold_update.emit(self.emu_id, self.last_known_gold)
        if status == 'HIJACKED':
            raise _HijackNow()
        if status == 'SOLD':
            self._log("✅ Trưởng bán xong lượt", "ACTION")
            return 'OK'
        if status == 'STOPPED':
            return 'STOP'
        self._log(f"⚠️ Trưởng bán chưa xong ({status})", "WARNING")
        return 'FAIL'

    # ── Trưởng: phục vụ 1 phụ tại ĐIỂM CHỜ (nhận → bán → về điểm chờ) ──
    def _pool_leader_serve(self, owner):
        """'OK' xong lượt | 'FAIL' bán lỗi | 'STOP' — trưởng đang ở điểm chờ.

        Trưởng KHÔNG đi tới bãi phụ: phụ tự về điểm chờ trong Đại Lý. Nhận
        xong 1 lượt → hạ `pool_leader_ready` để phụ kế không rời bãi → đi
        Bỏ Lương bán → quay lại điểm chờ → bật cờ → chờ phụ kế.
        """
        self._set_pool_waiting(False)
        try:
            self._user_step("Chờ phụ giao dịch tại điểm chờ")
            while not self._should_stop():
                if self._resume_after_pause:
                    self._resume_after_pause = False
                    self._log("▶ RESUME — tạo lại Quân Đoàn rồi nhận tiếp",
                              "ACTION")
                    self._user_step("Resume: Tạo Quân Đoàn (P1)")
                    if self._run_phase_1() is False:
                        return 'STOP'
                    if not self._pool_leader_take_post():
                        return 'FAIL'
                    continue
                if pool_trip_owner() != owner:
                    self._log("⚠️ Phụ nhả lượt trước khi giao dịch xong — "
                              "bỏ lượt", "WARNING")
                    break
                if self._pt_leader_round():
                    self._user_info("👑 Đã nhận đồ từ phụ")
                    continue
                if get_pool_trade_flag(owner, 'state') == 'AT_FARM':
                    break
                if not self._sleep(1.0):
                    return 'STOP'
            if self._should_stop():
                return 'STOP'
            # Hạ cờ NGAY khi rời điểm chờ: phụ kế không đi theo trong lúc
            # trưởng đang bán (mỗi lúc đúng 1 phụ ngoài bãi).
            set_pool_leader_ready(False)
            self._pool_at_wait = False
            self._user_step("Rời điểm chờ đi bán")
            self._log("📦 Phụ giao xong — trưởng đi bán", "ACTION")
            self._user_info("💰 Trưởng đi bán lô vừa nhận")
            # 1 seller/lúc: acc ngoài nhóm vẫn có thể đang bán (P4).
            if not self._acquire_turn():
                return 'STOP'
            try:
                status = self._pool_leader_sell_once()
            finally:
                self._release_turn()
            if status == 'STOP':
                return 'STOP'
            if status != 'OK':
                # Bán dở có thể còn bảng Bỏ Lương → đóng trước khi đi tiếp.
                st = self.tm._read_shop_view(emu_id=self.emu_id)
                if st is not None and st.get('shop_open'):
                    self.tm._tap_at_720p(*COORD_SHOP_CLOSE_720, CLIENT_MODE,
                                         self.emu_id)
                    if not self._sleep(1.0):
                        return 'STOP'
            if not self._pool_leader_take_post():
                return 'FAIL'
            return 'OK' if status == 'OK' else 'FAIL'
        finally:
            self._set_pool_waiting(True)

    def _pool_read_chat_line(self, parsed):
        """Đọc 3 dòng chat (mới nhất trước) → dòng @GOTO của CHÍNH MÌNH.

        Kênh Quân Đoàn dùng chung nhiều acc nên chỉ nhận dòng có toạ độ
        khớp bãi của mình (±COORD_TOLERANCE); không lấy dòng của acc khác
        để chọn map Truyền. OCR hụt cả 2 lượt → None (bỏ Truyền, đi bộ).
        """
        for attempt in range(2):
            frame = self._capture()
            if frame is not None:
                for roi in reversed(ROI_CHAT_LINE_STACK_720):
                    try:
                        info = self.tm._read_location_from_roi(
                            frame, roi, label='Pool')
                    except Exception:
                        info = None
                    if not info:
                        continue
                    ix, iy = info.get('x', -1), info.get('y', -1)
                    if ix < 0 or iy < 0:
                        continue
                    if (abs(ix - parsed[1]) <= COORD_TOLERANCE
                            and abs(iy - parsed[2]) <= COORD_TOLERANCE):
                        return info
            if attempt < 1 and not self._sleep(0.6):
                break
        return None

    # ── Phụ: trị liệu + về bãi + chờ trưởng nhận lượt ───────────────
    def _pool_sub_heal(self, who='📦 Phụ'):
        """Trị liệu ở Đại Lý trước khi về bãi (giống nhánh Trị liệu P4)."""
        self._user_step("Trị liệu trước khi về bãi")
        if not self._pool_travel(f'{who} → Trị liệu', POOL_HEAL_CMD,
                                 confirm_by='npc'):
            self._log("⚠️ Không tới NPC Trị liệu — bỏ qua trị liệu",
                      "WARNING")
            return False
        self.tm._tap_at_720p(*POOL_HEAL_NPC, CLIENT_MODE, self.emu_id)
        if not self._sleep(2.0):
            return False
        for _ in range(3):
            self.tm._tap_at_720p(*POOL_HEAL_DIALOG, CLIENT_MODE, self.emu_id)
            if not self._sleep(2.0):
                return False
        self._log("✔ Trị liệu xong", "ACTION")
        return True

    def _pool_return_to_farm(self, who='👑 Trưởng → bãi'):
        """'BACK' đã về bãi | 'NO_SPOT' chưa lưu bãi | 'FAIL' không xác nhận.

        Dùng sau hồi sinh P6 (mọi vai trò) để quay lại bãi; trưởng trong
        nhóm không train nên _run_leader_wait_mode không gọi hàm này. Bãi
        train có thể nằm trong PHÓ BẢN (VD
        '@GOTO_1500_68_59' = Mộ Dung): link chat của Phó Bản bấm từ Đại Lý
        KHÔNG chạy được, phải vào cổng theo luật teleport. Vì vậy sau khi
        đăng lại @GOTO, đọc dòng chat để phát hiện Phó Bản trước khi click.
        """
        spot = get_train_spot(self.emu_id)
        if not spot:
            return 'NO_SPOT'
        parsed = self._parse_goto_cmd(spot)
        if parsed is None:
            self._log(f"⚠️ train_spot sai định dạng: '{spot}'", "WARNING")
            return 'FAIL'
        self._user_step("Chat @GOTO về bãi train")
        teleported = False
        for attempt in (1, 2):
            if attempt == 2:
                self._log("⚠️ Chưa xác nhận về bãi — đăng lại @GOTO thử lần 2",
                          "WARNING")
            self._log(f"{who} chat @GOTO: {spot}", "ACTION")
            if not self._pool_chat_send(spot):
                return 'FAIL'
            if not self._sleep(0.5):
                return 'FAIL'

            if parsed[0] >= POOL_INSTANCE_MAP_ID_MIN:
                # Map id đã biết → chốt key ngay, không OCR chat.
                key = (self._pool_phoban_key(parsed, None)
                       or self._pool_phoban_key(
                           parsed, self._pool_detect_phoban_by_chat(parsed)))
                if not key:
                    self._log(
                        f"⛔ Map id {parsed[0]} là Phó Bản nhưng chưa rõ tên "
                        f"({spot}) — không bấm mù", "ERROR")
                    return 'FAIL'
                return ('BACK' if self._pool_enter_phoban_and_farm(spot, key)
                        else 'FAIL')

            # Map thường có trong bảng Truyền của P4 (7 map: Miêu Cương,
            # Hoàng Long Phủ, ...) → Truyền về gần bãi TRƯỚC rồi mới click
            # link, giống bước 9 của P4. Chỉ Truyền khi đọc được đúng dòng
            # chat mình vừa đăng; OCR hụt thì click link đi bộ như cũ.
            if not teleported:
                own_info = self._pool_read_chat_line(parsed)
                if own_info is None:
                    self._log(
                        "⚠️ Không đọc được dòng chat của mình — bỏ Truyền, "
                        "click link đi bộ", "WARNING")
                else:
                    branch = self.tm._try_phase_4_branch_teleport(
                        client_mode=CLIENT_MODE, emu_id=self.emu_id,
                        event_pump=self._pump_pause, chat_info=own_info,
                        require_icon=True)
                    if branch is not None:
                        teleported = True
                        self._log(
                            f"🌀 Đã Truyền về gần bãi "
                            f"({branch.get('matched')}) — click link tới "
                            "đúng bãi", "ACTION")
                        self._user_step("Truyền về gần bãi train")
                        if is_hijacked():
                            raise _HijackNow()
            tap = self._pool_click_goto_line(parsed)
            if (self._pool_confirm_arrival(
                    parsed, who=who,
                    rescue_coord=tap) == 'ARRIVED'):
                return 'BACK'
        return 'FAIL'

    def _pool_auto_state(self):
        """Đọc icon auto ở HUD phải → True (đang đánh) / False / None.

        CHỈ dùng cho mode Dồn vàng khoá. Auto BẬT = icon "Đánh quái" có
        vành cam tròn; TẮT = icon nâu "AUTO" không vành (đo live 28/11).
        Cửa sổ giao dịch đang mở → None (không đọc được tin cậy, đo
        28/11 trên `pool_trade_fill_fail.png`: báo BẬT dù đang tắt).
        """
        frame = self._capture()
        if frame is None:
            return None
        if self._pt_window_open(frame):
            # Cửa sổ giao dịch che HUD → ảnh đọc ra sai (đo 28/11: tưởng
            # BẬT dù đang tắt).
            return None
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = POOL_AUTO_ICON_ROI
        sub = frame[int(y1 * ky):int(y2 * ky), int(x1 * kx):int(x2 * kx)]
        if not sub.size:
            return None
        hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (8, 140, 170), (35, 255, 255)) > 0
        h, w = mask.shape
        quads = (int(mask[:h // 2, :w // 2].sum()),
                 int(mask[:h // 2, w // 2:].sum()),
                 int(mask[h // 2:, :w // 2].sum()),
                 int(mask[h // 2:, w // 2:].sum()))
        spread = sum(1 for q in quads if q >= POOL_AUTO_QUAD_MIN_PX)
        return (int(mask.sum()) >= POOL_AUTO_ON_PX
                and spread >= POOL_AUTO_ON_QUADS)

    def _pool_bar_open(self, frame=None):
        """Thanh auto đang mở? — CHỈ dựa vào dấu X đỏ của nút "Dừng".

        Cửa sổ giao dịch phải loại trước (che vùng đọc + dải vàng của cửa
        sổ), không thì `_pool_set_auto` tưởng thanh auto đang mở.
        """
        if frame is None:
            frame = self._capture()
        if frame is None or self._pt_window_open(frame):
            return False
        fh, fw = frame.shape[:2]
        kx, ky = fw / 1280.0, fh / 720.0
        x1, y1, x2, y2 = POOL_AUTO_STOP_ROI
        sub = frame[int(y1 * ky):int(y2 * ky), int(x1 * kx):int(x2 * kx)]
        if not sub.size:
            return False
        hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
        h = hsv[:, :, 0]
        mask = (((h < 10) | (h > 170))
                & (hsv[:, :, 1] > 150) & (hsv[:, :, 2] > 120))
        return int(mask.sum()) >= POOL_AUTO_STOP_RED_MIN

    def _pool_open_auto_bar(self):
        """Mở thanh auto và XÁC NHẬN đã mở; False = đừng bấm nút bên trong.

        Poll 0.25 s tối đa POOL_AUTO_BAR_WAIT_S. Cửa sổ giao dịch còn mở
        thì không mở (cú bấm sẽ rơi vào cửa sổ). Game có lúc nuốt cú bấm
        mở thanh (6 acc cùng lúc) → hết lượt chờ mà vẫn thấy thanh ĐÓNG
        thì bấm lại lượt 2. Chỉ bấm lại khi đã xác nhận đóng nên không
        có chuyện cú thứ 2 đóng mất thanh vừa mở.
        """
        frame = self._capture()
        if frame is None:
            return False
        if self._pt_window_open(frame):
            self._log("⚠️ Cửa sổ giao dịch còn mở — không mở thanh auto",
                      "WARNING")
            return False
        if self._pool_bar_open(frame):
            return True
        for _ in range(2):
            self.tm._tap_at_720p(*AUTO_MENU_COORD, CLIENT_MODE, self.emu_id)
            deadline = time.time() + POOL_AUTO_BAR_WAIT_S
            while time.time() < deadline:
                if not self._sleep(POOL_AUTO_BAR_POLL_S):
                    return False
                if self._pool_bar_open():
                    return True
        self._log("⚠️ Thanh auto không mở — không bấm nút mù", "WARNING")
        return False

    def _pool_close_auto_bar(self):
        """Đóng thanh auto trước khi đọc icon HUD (thanh mở → đọc sai).

        Game tự đóng thanh ~2–3 s sau cú bấm cuối; hết POOL_AUTO_BAR_WAIT_S
        mà còn mở thì bấm 1 lần icon HUD rồi chờ tiếp.

        Live 29/11 14:45: cú bấm cuối ĐÓNG được thanh (ảnh chẩn đoán
        `pool_trade_auto_stop_fail.png` chụp ngay lúc báo lỗi cho thấy
        thanh đã đóng) nhưng hàm trả False luôn vì không đọc lại → mọi
        phụ mất lượt giao dịch. Phải đọc lại sau cú bấm cuối.
        """
        for _ in range(2):
            deadline = time.time() + POOL_AUTO_BAR_WAIT_S
            while time.time() < deadline:
                if not self._sleep(POOL_AUTO_BAR_POLL_S):
                    return False
                if not self._pool_bar_open():
                    return True
            self.tm._tap_at_720p(*AUTO_MENU_COORD, CLIENT_MODE, self.emu_id)
        deadline = time.time() + POOL_AUTO_BAR_WAIT_S
        while time.time() < deadline:
            if not self._sleep(POOL_AUTO_BAR_POLL_S):
                return False
            if not self._pool_bar_open():
                return True
        self._log("⚠️ Thanh auto không đóng lại được", "WARNING")
        return False

    def _pool_auto_tap(self, want_on):
        """Mở thanh auto (đã xác nhận) rồi bấm đúng nút:
        BẬT = "Đánh quái" (901,115), TẮT = "Dừng" (1016,117)."""
        if not self._pool_open_auto_bar():
            return False
        btn = AUTO_FIGHT_COORD if want_on else POOL_AUTO_STOP_720
        self.tm._tap_at_720p(btn[0], btn[1], CLIENT_MODE, self.emu_id)
        return self._sleep(POOL_AUTO_TAP_WAIT_S)

    def _pool_set_auto(self, want_on):
        """Bật/tắt auto bằng ĐÚNG nút + đọc lại icon HUD (chốt 28/11 đợt 11).

        BẬT = mở thanh auto → "Đánh quái" (901,115); TẮT = mở thanh auto
        → "Dừng" (1016,117). Hai nút độc lập (không phải toggle) nên bấm
        lặp vô hại. Đợt 12: đóng thanh trước MỖI lần đọc (thanh mở che
        icon → đọc ra nâu = tưởng TẮT) và chỉ bấm nút khi thanh đã mở.

        False CHỈ khi đọc rõ ràng thấy trạng thái vẫn sai sau 3 lượt —
        ảnh không đọc được thì bấm 1 lượt rồi coi như xong (để vòng
        lặp chính không toggle mù thêm lần nữa).

        Đợt 16 (live 17:04): chiều TẮT không tin 1 lần đọc — icon có lúc
        nháy/mất vành nên phải đọc lại sau POOL_AUTO_OFF_CONFIRM_S.
        """
        name = 'bật' if want_on else 'tắt'
        for attempt in range(1, POOL_AUTO_SET_TRIES + 1):
            if not self._pool_close_auto_bar():
                return False
            cur = self._pool_auto_state()
            if cur is want_on:
                if want_on:
                    return True
                # Live 28/11 17:04:29 đọc ra "tắt" → bỏ nút "Dừng", auto thật
                # vẫn chạy, thẻ mục tiêu của trưởng không hiện (giao dịch lỗi
                # 3 lượt). Đọc lại lần 2 rồi mới dám bỏ qua nút.
                if not self._sleep(POOL_AUTO_OFF_CONFIRM_S):
                    return False
                if self._pool_auto_state() is False:
                    return True
            if not self._pool_auto_tap(want_on):
                return False
            self._log(f"🎛 Auto → {name} (lượt {attempt}/"
                      f"{POOL_AUTO_SET_TRIES})")
            if not self._pool_close_auto_bar():
                return False
            cur = self._pool_auto_state()
            if cur is want_on:
                return True
            if cur is None:
                self._log("⚠️ Không đọc được icon auto — bấm 1 lượt rồi thôi",
                          "WARNING")
                return True
        self._log(f"⚠️ Auto chưa {name} sau {POOL_AUTO_SET_TRIES} lượt",
                  "WARNING")
        return False

    def _pool_turn_on_auto(self):
        """Bật auto trong mode Dồn vàng khoá — mọi cú bấm đều có xác nhận.

        Chốt 28/11 đợt 12: chuỗi cũ bấm icon HUD rồi 0.5 s sau bấm
        "Đánh quái" — thanh chưa kịp mở thì cú bấm rơi xuống bản đồ =
        nhân vật chạy đi chỗ khác ("di chuyển kì"). Mode thường vẫn
        dùng `_turn_on_auto` cũ.
        """
        self._log("🎯 Bật auto đánh quái")
        # Nhặt vật phẩm: kiểm tra MỖI lần bật train (chốt 29/11).
        try:
            self._enable_auto_pickup()
        except Exception as e:
            self._log(f"⚠️ Lỗi bật nhặt vật phẩm: {e}", "WARNING")
        if not self._pool_set_auto(True):
            self._log("⚠️ Chưa xác nhận được auto đánh quái", "WARNING")
        return True

    def _pool_stop_train(self):
        """Tắt auto tại chỗ (không rời bãi) — có xác nhận lại bằng icon HUD.

        Trả False khi 3 lượt vẫn chưa tắt được → lượt giao dịch phải bỏ,
        vì mở cửa sổ khi còn auto sẽ làm nút Khóa bị reset giữa chừng.
        """
        self._log("⏸ Dừng auto tại chỗ để giao dịch", "ACTION")
        if self._pool_set_auto(False):
            return True
        self._pt_dump_frame("pool_trade_auto_stop_fail.png")
        self._log("⛔ Không tắt được auto sau 3 lượt — bỏ lượt giao dịch",
                  "ERROR")
        return False

    def _pool_wait_leader_at_point(self):
        """Đã ở điểm chờ: trưởng chưa sẵn sàng thì đứng chờ (không hạn).

        Chốt 2026-11-22: phụ tới lượt ra điểm chờ; trưởng chưa ra / đang bán
        → đứng chờ KHÔNG giới hạn thời gian, không tự về bãi, không tự bán.
        False = user bấm ■ / lượt bị nhả phía trưởng.
        """
        if get_pool_leader_ready():
            return True
        self._log("⏳ Trưởng chưa ở điểm giao dịch — đứng chờ tại chỗ",
                  "ACTION")
        self._user_info("⏳ Đứng chờ trưởng ra điểm giao dịch")
        last_log = time.time()
        while not self._should_stop():
            if get_pool_leader_ready():
                self._log("👑 Trưởng đã sẵn sàng nhận đồ", "ACTION")
                return True
            if pool_trip_owner() != self.emu_id:
                self._log("⚠️ Lượt bị nhả phía trưởng — về bãi train tiếp",
                          "WARNING")
                return False
            if time.time() - last_log >= 60.0:
                last_log = time.time()
                self._log("⏳ Vẫn đứng chờ trưởng ra điểm giao dịch")
            if not self._sleep(2.0):
                return False
        return False

    def _pool_back_to_farm_after_trip(self, heal=True):
        """Giao dịch xong: trị liệu (theo ô Trị liệu) → chat @GOTO bãi → về.

        Tới bãi thì ghi mốc `_count_anchor_at` để chu kì mới tính từ lúc
        tới nơi. Trả 'BACK' | 'NO_SPOT' | 'FAIL'.
        """
        if heal and bool(self.config.get('auto_healing', False)):
            self._pool_sub_heal(who='📦 Phụ')
        self._user_step("Về bãi train sau giao dịch")
        back = self._pool_return_to_farm(who='📦 Phụ → bãi')
        if back == 'BACK':
            self._count_anchor_at = time.time()
            self._saved_elapsed = 0
            self._cycle_total = 0
            self._log("🏃 Đã về bãi — chu kì mới tính từ lúc tới nơi",
                      "ACTION")
        return back

    def _run_pool_sub_trip(self):
        """Phụ: xin lượt → chờ trưởng đứng điểm chờ → tắt auto → P3 về Đại
        Lý (đứng sẵn điểm chờ, chỉ chat lại nếu lệch) → giao dịch → trị
        liệu → về bãi cày tiếp.

        Phụ KHÔNG bán. Giữ gate tới khi về bãi (state='AT_FARM') để phụ kế
        chưa ra; trưởng nhả gate sau khi bán xong và quay lại điểm chờ.
        """
        self._log("📦 PHỤ — hết chu kì, xin lượt giao dịch với trưởng",
                  "ACTION")
        if not get_train_spot(self.emu_id):
            self._log("⛔ Chưa lưu bãi train — không có chỗ về; dừng luồng",
                      "ERROR")
            self._user_info("⛔ Phụ chưa có bãi train — đưa nhân vật ra "
                            "bãi rồi ▶")
            return False
        try:
            if not acquire_pool_trip(self.emu_id,
                                     is_stop_fn=self._should_stop):
                return False
            clear_pool_trade_flags(self.emu_id)
            self.phase_changed.emit("POOL_SUB")
            res = self._pool_wait_leader_ready()
            if res == 'STOP':
                return False
            if res != 'READY':
                self._log("⚠️ Chưa tới lượt — train tiếp tại bãi", "WARNING")
                self._user_info("⚠️ Chưa tới lượt giao dịch")
                return True
            self._user_step("Dừng auto — về điểm giao dịch")
            if not self._pool_stop_train():
                self._log("⚠️ Bỏ lượt giao dịch — train tiếp tại bãi",
                          "WARNING")
                self._user_info("⚠️ Không tắt được auto — bỏ lượt giao dịch")
                return True
            self._user_step("Về Đại Lý (P3)")
            if self._run_phase_3() is False:
                return False
            # P3 đã có chân P4-Short đưa phụ tới sát điểm chờ (chốt khi
            # đứng yên 2 vòng) → đứng đúng toạ độ thì giao dịch luôn; chỉ
            # chat @GOTO khi chưa đứng đúng nơi.
            if not self._pool_stand_at_wait_point('📦 Phụ'):
                if not self._pool_goto_wait_point('📦 Phụ'):
                    self._log("⚠️ Không tới được điểm giao dịch — về bãi",
                              "WARNING")
                    return (self._pool_back_to_farm_after_trip(heal=False)
                            == 'BACK')
            if not self._pool_wait_leader_at_point():
                if self._should_stop():
                    return False
                return self._pool_back_to_farm_after_trip(heal=False) == 'BACK'
            total = self._pt_sub_trade_all()
            if self._should_stop():
                return False
            set_pool_trade_flag(self.emu_id, 'state', 'AT_FARM')
            self._log(f"📦 Giao xong {total} món — trưởng đi bán, phụ về bãi",
                      "ACTION")
            self._user_info(f"📦 Đã dồn {total} món về trưởng")
            if self._pool_back_to_farm_after_trip() != 'BACK':
                self._log("⛔ Không về được bãi sau giao dịch — dừng acc",
                          "ERROR")
                self._user_info("⛔ Chưa về được bãi — kiểm tra rồi ▶")
                return False
            return True
        except _HijackNow:
            if self._should_stop():
                return False
            # Chết → trị liệu → về bãi (không bán). Trạng thái auto sau hồi
            # sinh không chắc → vòng lặp chính bật lại auto.
            res = self._pool_revive_heal_return(who='📦 Phụ')
            if res != 'BACK':
                return False
            self._log("⚡ Hồi sinh xong — đã trị liệu + về bãi, train tiếp",
                      "WARNING")
            return True
        finally:
            release_pool_trip(self.emu_id)
            self._log("🔓 Phụ nhả lượt", "INFO")
