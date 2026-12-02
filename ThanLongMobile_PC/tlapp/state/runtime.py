"""runtime.py — cờ trạng thái runtime dùng chung cho mọi luồng bot.

Tách nguyên khối từ team_manager.py (v23.16+): stop/hijack,
khoá lượt P4, train spot theo acc và resolve_map_id.
"""
import logging
import re
import time
import threading as _threading
from difflib import SequenceMatcher

from tlapp.text.text import normalize_map_name


# ============================================================
# PER-EMULATOR STOP FLAG (multi-instance) — v23.16
# - Mỗi emulator có cờ stop riêng
# - Thread-local lưu emu_id → is_global_stop() tự biết ngữ cảnh
# - set_global_stop(True) không emu_id → stop ALL (dùng cho nút "DỪNG TẤT CẢ")
# ============================================================
_stop_flags = {}                 # {emu_id: bool}
# ⭐ v23.35: HIJACK flag — Phase 6 báo main thread thoát phase hiện tại
_hijack_flags = {}               # {emu_id: bool}
_hijack_lock = _threading.Lock()

def set_hijack(emu_id=None):
    """Phase 6 báo hiệu main thread thoát phase hiện tại."""
    with _hijack_lock:
        if emu_id is None:
            emu_id = get_current_emu()
        if emu_id is None:
            return
        _hijack_flags[emu_id] = True

def is_hijacked(emu_id=None) -> bool:
    """Main thread check mỗi bước."""
    if emu_id is None:
        emu_id = get_current_emu()
    if emu_id is None:
        return False
    return _hijack_flags.get(emu_id, False)

def clear_hijack(emu_id=None):
    """Phase 6 clear sau khi hồi sinh + chờ 4s xong."""
    with _hijack_lock:
        if emu_id is None:
            emu_id = get_current_emu()
        if emu_id is None:
            return
        _hijack_flags[emu_id] = False

_stop_all = {'stop': False}      # Sentinel cho "stop all"
_stop_lock = _threading.Lock()
_thread_local = _threading.local()
_clipboard_lock = _threading.Lock() # ⭐ THÊM: Khóa chống tranh chấp Clipboard

# ⭐ v26.x: Semaphore chống đốt CPU khi 12 acc OCR đồng thời
# Tối đa 2 luồng OCR chạy song song — tránh nghẽn CPU
_OCR_SEMAPHORE = _threading.Semaphore(2)

# ============================================================
# ⭐ NEW: P6 DETECTED FLAG — Scanner báo hiệu popup P6 đã hiện
# Main thread sẽ đọc flag này để biết có cần chạy P6 không
# → Chuyển P6 từ Scanner thread sang main thread (tuần tự)
# ============================================================
_p6_detected_flags = {}   # {emu_id: bool}
_p6_detected_lock = _threading.Lock()

def set_p6_detected(emu_id=None):
    if emu_id is None: emu_id = get_current_emu()
    with _p6_detected_lock:
        if emu_id: _p6_detected_flags[emu_id] = True

def is_p6_detected(emu_id=None) -> bool:
    if emu_id is None: emu_id = get_current_emu()
    if emu_id is None: return False
    return _p6_detected_flags.get(emu_id, False)

def clear_p6_detected(emu_id=None):
    with _p6_detected_lock:
        if emu_id is None: emu_id = get_current_emu()
        if emu_id: _p6_detected_flags[emu_id] = False

# ============================================================
# ⭐ v27.x: P4 TURN LOCK — chỉ 1 acc vào P3→P4 tại 1 thời điểm
# Mục đích: chống bug "ăn theo" khi 2+ acc cùng bán đồ
# ============================================================
_p4_lock = _threading.Lock()
_p4_serving_emu = None       # emu_id đang giữ lock, None = trống
_p4_queue = []               # Danh sách emu_id chờ (FIFO)
_p4_last_activity = 0        # timestamp lần cuối lock được giữ
_P4_LOCK_TIMEOUT = 600.0     # 10 phút — force release nếu kẹt


def acquire_p4_turn(emu_id, is_stop_fn=None, priority=False):
    """Chờ đến lượt vào P3→P4. Trả True = được cấp, False = user stop.
    Khi timeout 10 phút → STOP acc kẹt + release lock cho acc kế tiếp.

    priority=True (P6 hồi sinh) → chen lên ĐẦU hàng đợi: acc đang chết phải
    được cứu trước khi popup trọng thương hết hạn, vì hết hạn là bị đẩy về
    Địa Phủ và mất luôn cơ hội hồi sinh tại chỗ.
    """
    global _p4_serving_emu, _p4_last_activity

    with _p4_lock:
        # Bỏ vị trí cũ (nếu đang chờ) rồi chèn lại đúng chỗ — tránh 1 acc
        # nằm 2 chỗ trong queue khi được nâng ưu tiên.
        if emu_id in _p4_queue:
            _p4_queue.remove(emu_id)
        if priority:
            _p4_queue.insert(0, emu_id)
        else:
            _p4_queue.append(emu_id)
        _p4_last_activity = time.time()

    logging.info(
        f"[P4Lock] {emu_id} xin vào lượt bán"
        + (" ⚡ ƯU TIÊN P6 — chen đầu hàng đợi" if priority else ""))
    
    while True:
        if is_stop_fn and is_stop_fn():
            with _p4_lock:
                if emu_id in _p4_queue:
                    _p4_queue.remove(emu_id)
            logging.info(f"[P4Lock] {emu_id} bị stop khi chờ — rời queue")
            return False
        
        stuck_emu = None
        with _p4_lock:
            # Timeout deadlock
            if (_p4_serving_emu is not None
                    and (time.time() - _p4_last_activity) > _P4_LOCK_TIMEOUT):
                stuck_emu = _p4_serving_emu
                logging.error(
                    f"[P4Lock] 🚨 {stuck_emu} kẹt > "
                    f"{_P4_LOCK_TIMEOUT:.0f}s → FORCE STOP + RELEASE")
                _p4_serving_emu = None
                _p4_last_activity = time.time()
            
            # Đến lượt?
            if _p4_serving_emu is None and _p4_queue and _p4_queue[0] == emu_id:
                _p4_serving_emu = emu_id
                _p4_queue.pop(0)
                _p4_last_activity = time.time()
                logging.info(
                    f"[P4Lock] ✅ {emu_id} được cấp lượt "
                    f"(queue còn {len(_p4_queue)})")
                return True
        
        if stuck_emu:
            try:
                set_global_stop(True, stuck_emu)
            except Exception:
                pass
        
        time.sleep(0.5)


def release_p4_turn(emu_id):
    """Giải phóng lock khi bán xong hoặc bị stop."""
    global _p4_serving_emu, _p4_last_activity
    with _p4_lock:
        if _p4_serving_emu == emu_id:
            _p4_serving_emu = None
            _p4_last_activity = time.time()
            logging.info(f"[P4Lock] 🔓 {emu_id} bán xong — nhả lock")
        if emu_id in _p4_queue:
            _p4_queue.remove(emu_id)


# ============================================================
# ⭐ Dồn vàng khoá: POOL TRIP GATE — chỉ 1 tab phụ giao dịch/lúc
# Khác P4 lock: KHÔNG force-stop (spec: phụ chờ tại bãi tới lượt,
# trưởng chờ vô hạn). Lock nhả khi phụ xong lượt hoặc bị dừng.
# ============================================================
_pool_trip_lock = _threading.Lock()
_pool_trip_owner = None          # emu_id phụ đang ngoài bãi giao dịch
_pool_trip_queue = []            # emu_id đang chờ, giữ đúng thứ tự xin lượt


def acquire_pool_trip(emu_id, is_stop_fn=None, poll_interval=0.5):
    """Chờ tới lượt phụ về ĐIỂM CHỜ giao dịch (trưởng ở Đại Lý chờ
    nhận). True = được cấp.

    FIFO theo thứ tự xin lượt. Trước đây ai poll trúng nhịp nhả là thắng
    nên có phụ tranh thua liên tiếp (lỗi live 24/11: 2 phụ xin từ 20:21,
    gate nhả 3 lần vẫn không tới lượt → đứng chờ >17 phút).
    """
    global _pool_trip_owner
    announced = False
    with _pool_trip_lock:
        if emu_id not in _pool_trip_queue:
            _pool_trip_queue.append(emu_id)
    try:
        while True:
            if is_stop_fn and is_stop_fn():
                return False
            with _pool_trip_lock:
                if (_pool_trip_owner is None and _pool_trip_queue
                        and _pool_trip_queue[0] == emu_id):
                    _pool_trip_queue.pop(0)
                    _pool_trip_owner = emu_id
                    logging.info(f"[PoolTrip] ✅ {emu_id} được lượt giao dịch")
                    return True
                owner = _pool_trip_owner
                pos = (_pool_trip_queue.index(emu_id) + 1
                       if emu_id in _pool_trip_queue else 0)
            if not announced:
                logging.info(
                    f"[PoolTrip] {emu_id} chờ lượt (#{pos}) — "
                    f"{owner or 'trống'} đang giao dịch")
                announced = True
            time.sleep(poll_interval)
    finally:
        # Bị dừng khi chưa tới lượt → rút khỏi hàng để không chặn acc sau
        with _pool_trip_lock:
            if emu_id in _pool_trip_queue:
                _pool_trip_queue.remove(emu_id)


def release_pool_trip(emu_id):
    """Nhả lượt phụ (giao dịch xong / bị dừng / lỗi)."""
    global _pool_trip_owner
    with _pool_trip_lock:
        if _pool_trip_owner == emu_id:
            _pool_trip_owner = None
            logging.info(f"[PoolTrip] 🔓 {emu_id} nhả lượt")


def pool_trip_owner():
    with _pool_trip_lock:
        return _pool_trip_owner


# ── Dồn vàng khoá: trưởng đã đứng ĐIỂM GIAO DỊCH chưa ─────────────
# Chốt 2026-11-25: phụ chỉ rời bãi khi trưởng đã đứng đúng điểm chờ;
# trưởng hạ cờ ngay khi rời điểm đi bán để phụ kế không đi theo.
_pool_ready_lock = _threading.Lock()
_pool_leader_ready = False


def set_pool_leader_ready(v):
    global _pool_leader_ready
    with _pool_ready_lock:
        _pool_leader_ready = bool(v)


def get_pool_leader_ready():
    with _pool_ready_lock:
        return _pool_leader_ready


# ── Dồn vàng khoá: mốc chu kì chung T0 (mode "trưởng cùng train") ──
# Trưởng về bãi + bật chu kì mới → set_pool_round(total, t0). Phụ đọc
# để đếm đúng phần còn lại: bắt đầu ở t0 + 3 s × thứ tự tab.
_pool_round_lock = _threading.Lock()
_pool_round = None               # {'total': int giây, 't0': epoch}


def set_pool_round(total, t0=None):
    global _pool_round
    with _pool_round_lock:
        _pool_round = {
            'total': int(total),
            't0': float(t0 if t0 is not None else time.time()),
        }


def get_pool_round():
    with _pool_round_lock:
        return dict(_pool_round) if _pool_round else None


def clear_pool_round():
    global _pool_round
    with _pool_round_lock:
        _pool_round = None


# ── Handshake giao dịch (2 luồng bot chạy cùng process) ────────
# Khoá theo emu_id của PHỤ. Phụ đặt state sau khi Khóa / khi hết đồ;
# trưởng đọc state để Khóa đúng lúc như thứ tự đã kiểm chứng live
# (phụ Khóa → trưởng Khóa → phụ Giao dịch → trưởng Giao dịch).
_pool_trade_lock = _threading.Lock()
_pool_trade_flags = {}           # {emu_id: {'state','leader_locked'}}


def set_pool_trade_flag(emu_id, key, value):
    with _pool_trade_lock:
        if emu_id:
            _pool_trade_flags.setdefault(emu_id, {})[key] = value


def get_pool_trade_flag(emu_id, key, default=None):
    with _pool_trade_lock:
        return (_pool_trade_flags.get(emu_id) or {}).get(key, default)


def clear_pool_trade_flags(emu_id=None):
    with _pool_trade_lock:
        if emu_id is None:
            _pool_trade_flags.clear()
        else:
            _pool_trade_flags.pop(emu_id, None)


def set_current_emu(emu_id):
    """Gọi ở đầu mỗi worker thread để set ngữ cảnh emulator."""
    _thread_local.emu_id = emu_id


def get_current_emu():
    return getattr(_thread_local, 'emu_id', None)


def set_global_stop(v: bool, emu_id=None):
    """
    - set_global_stop(True)              → stop ALL (mọi emu)
    - set_global_stop(True, 'emulator-5554') → stop riêng 1 emu
    """
    with _stop_lock:
        if emu_id is None:
            if v:
                _stop_all['stop'] = True
                for k in list(_stop_flags.keys()):
                    _stop_flags[k] = True
            else:
                _stop_all['stop'] = False
                _stop_flags.clear()
        else:
            _stop_flags[emu_id] = bool(v)


def is_global_stop(emu_id=None) -> bool:
    """
    - is_global_stop()                  → dùng thread-local emu_id
    - is_global_stop('emulator-5554')   → check riêng emu đó
    Nếu _stop_all = True → luôn trả về True
    """
    if _stop_all['stop']:
        return True
    if emu_id is None:
        emu_id = get_current_emu()
    if emu_id is None:
        return any(_stop_flags.values())
    return _stop_flags.get(emu_id, False)


def reset_global_stop(emu_id=None):
    """
    - reset_global_stop()                → clear toàn bộ
    - reset_global_stop('emulator-5554') → reset riêng 1 emu
    """
    with _stop_lock:
        if emu_id is None:
            emu_id = get_current_emu()
        if emu_id is None:
            _stop_all['stop'] = False
            _stop_flags.clear()
        else:
            _stop_flags[emu_id] = False
            # ⭐ FIX BUG: Đảm bảo không bị kẹt cờ stop toàn cục
            if not any(_stop_flags.values()):
                _stop_all['stop'] = False
                
    # ⭐ v23.35: Clear hijack luôn khi reset
    clear_hijack(emu_id)
# ============================================================

# ============================================================
# ⭐ v25.2: TRAIN SPOT STORAGE (multi-instance)
# - Mỗi emulator lưu 1 giá trị train_spot_text (VD: @GOTO_2_291_171)
# - P2 chu kỳ 1: SET giá trị (sau khi Ctrl+A/C đọc clipboard)
# - P2 chu kỳ 2+: GET giá trị để paste lại
# - P6: GET giá trị → nếu có → dùng flow 14 bước, không → 13 bước
# - P4: GET giá trị → click link trong chat để chạy về bãi train
# ============================================================
_train_spots = {}                # {emu_id: str}
_train_spots_lock = _threading.Lock()


def is_city_map_id(map_id):
    """Map_id có phải thành chính (Đại Lý / Lạc Dương / Tô Châu... không)."""
    try:
        from config import MAP_GOTO_DB
        return bool(MAP_GOTO_DB.get(int(map_id), {}).get('is_city'))
    except Exception:
        return False


def is_city_train_spot(goto_cmd):
    """'@GOTO_2_135_119' → True nếu map_id là thành (không thể làm bãi train)."""
    m = re.match(r'@[Gg][Oo][Tt][Oo]_(\d+)_', (goto_cmd or '').strip())
    return bool(m) and is_city_map_id(m.group(1))


def set_train_spot(emu_id, text):
    """Lưu train_spot_text cho emu_id. Gọi từ P2 chu kỳ 1."""
    if not emu_id or not text:
        return
    if is_city_train_spot(text):
        logging.warning(
            f"[TrainSpot] ⚠️ Từ chối lưu '{text}' — đây là toạ độ trong THÀNH, "
            "không phải bãi train")
        return
    with _train_spots_lock:
        _train_spots[emu_id] = str(text).strip()

def get_train_spot(emu_id=None):
    """Đọc train_spot_text. Nếu emu_id=None → dùng thread-local."""
    if emu_id is None:
        emu_id = get_current_emu()
    if emu_id is None:
        return None
    dropped = None
    with _train_spots_lock:
        val = _train_spots.get(emu_id)
        if val and is_city_train_spot(val):
            # Giá trị cũ lỡ lưu toạ độ thành → bỏ, coi như chưa có bãi train
            dropped = _train_spots.pop(emu_id, None)
            val = None
    if dropped:
        logging.warning(
            f"[TrainSpot] ⚠️ Bỏ giá trị thành đã lưu '{dropped}' — "
            "coi như chưa có bãi train")
    return val

def has_train_spot(emu_id=None):
    """Check đã có train_spot_text chưa."""
    val = get_train_spot(emu_id)
    return bool(val)

def clear_train_spot(emu_id=None):
    """Xoá train_spot_text của emu_id (hoặc toàn bộ nếu None)."""
    with _train_spots_lock:
        if emu_id is None:
            _train_spots.clear()
        else:
            _train_spots.pop(emu_id, None)

# Map id mà game tự sinh ra nhưng không có trong config.MAP_GOTO_DB.
# "Phó bản Thiên Long Tự" → máy bay sinh @GOTO_1000_<x>_<y>.
# "Phó bản Mộ Dung" → @GOTO_1500_<x>_<y> (log live 24/11 13:13, P4 nhận
# đúng "Phó Bản Mộ Dung" với bãi @GOTO_1500_68_59).
KNOWN_MAP_IDS = {
    'PHOBANTHIENLONGTU': 1000,
    'PHOBANMODUNG': 1500,
}

def resolve_map_id(map_name):
    """Đổi tên map (có dấu hay không) → map_id, None nếu không nhận ra.

    Tên đọc từ HUD hay bị OCR sai 1-2 ký tự ('FHOBANTHIENLONTU' thay vì
    'PHOBANTHIENLONGTU') nên phải so khớp mờ; nếu 2 map cùng giống nhau
    (VD Yến Vương Cổ Mộ 1..9) thì bỏ, không đoán bừa.
    """
    norm = re.sub(r'[^A-Z0-9]', '', normalize_map_name(map_name or ''))
    if not norm:
        return None
    if norm in KNOWN_MAP_IDS:
        return KNOWN_MAP_IDS[norm]
    candidates = dict(KNOWN_MAP_IDS)
    try:
        from config import MAP_GOTO_DB
        for mid, info in MAP_GOTO_DB.items():
            db_norm = re.sub(
                r'[^A-Z0-9]', '', normalize_map_name(info.get('name', '')))
            if not db_norm:
                continue
            if db_norm == norm:
                return mid
            candidates.setdefault(db_norm, mid)
    except Exception:
        pass

    # Các map MỚI (Miêu Cương, Hoàng Long Phủ, Nam Hải...) chỉ nằm trong
    # TRAIN_LOCATIONS, không có trong MAP_GOTO_DB. Thiếu bước này thì P2 đọc
    # đúng tên map vẫn báo "Không nhận ra map" rồi bỏ cả chu kỳ.
    try:
        from config import TRAIN_LOCATIONS
        for name, info in TRAIN_LOCATIONS.items():
            db_norm = re.sub(
                r'[^A-Z0-9]', '', normalize_map_name(name))
            mid = info.get('goto_map_id')
            if not db_norm or mid is None:
                continue
            if db_norm == norm:
                return int(mid)
            candidates.setdefault(db_norm, int(mid))
    except Exception:
        pass

    scores = sorted(
        ((SequenceMatcher(None, norm, key).ratio(), mid)
         for key, mid in candidates.items()),
        reverse=True)
    if not scores:
        return None
    best_ratio, best_mid = scores[0]
    second = scores[1][0] if len(scores) > 1 else 0.0
    if best_ratio >= 0.80 and (best_ratio - second) >= 0.04:
        logging.info(f"[MapID] '{map_name}' → map {best_mid} "
                     f"(giống {best_ratio:.2f})")
        return best_mid
    logging.warning(f"[MapID] Không khớp chắc chắn cho '{map_name}' "
                    f"(best={best_ratio:.2f}, kế={second:.2f})")
    return None

def live_map_id_for_name(map_name):
    """map name → map_id ĐO THẬT trên client PC (TRAIN_LOCATIONS + KNOWN_MAP_IDS).

    MAP_GOTO_DB giữ id bảng cũ, KHÔNG khớp client PC hiện tại (Trường Bạch
    Sơn: DB=15 nhưng @GOTO thật là 48; Cao Xương: DB=35, thật là 68) → chỉ
    dùng bảng đo live khi dựng lệnh @GOTO từ tên map.
    """
    norm = re.sub(r'[^A-Z0-9]', '', normalize_map_name(map_name or ''))
    if not norm:
        return None
    candidates = dict(KNOWN_MAP_IDS)
    try:
        from config import TRAIN_LOCATIONS
        for name, info in TRAIN_LOCATIONS.items():
            db_norm = re.sub(
                r'[^A-Z0-9]', '', normalize_map_name(name))
            mid = info.get('goto_map_id')
            if db_norm and mid is not None:
                candidates.setdefault(db_norm, int(mid))
    except Exception:
        pass
    if norm in candidates:
        return candidates[norm]
    scores = sorted(
        ((SequenceMatcher(None, norm, key).ratio(), mid)
         for key, mid in candidates.items()),
        reverse=True)
    if not scores:
        return None
    best_ratio, best_mid = scores[0]
    second = scores[1][0] if len(scores) > 1 else 0.0
    if best_ratio >= 0.80 and (best_ratio - second) >= 0.04:
        logging.info(f"[MapID] '{map_name}' → live map {best_mid} "
                     f"(giống {best_ratio:.2f})")
        return best_mid
    return None


__all__ = [n for n in dir() if not n.startswith('__')]
