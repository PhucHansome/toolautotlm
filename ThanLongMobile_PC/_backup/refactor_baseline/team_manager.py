"""
Thần Long Mobile - TeamManager v22.5
- v22.4: Phase 6 (popup Trọng Thương) + đổi @GOTO Phase 4
- v22.5: GLOBAL_STOP_FLAG (Option B) + fix Phase 3 retry fresh frame
         + ẩn log HP/MP (logging.debug) + sell loop check stop
"""

import os
import re
import glob
import logging
import time
import threading as _threading
import unicodedata
from difflib import SequenceMatcher
import cv2
import numpy as np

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

# ⭐ MỚI: Cờ báo mất kết nối
_disconnect_flags = {}
_disconnect_lock = _threading.Lock()

def set_disconnect(emu_id=None):
    with _disconnect_lock:
        if emu_id is None: emu_id = get_current_emu()
        if emu_id: _disconnect_flags[emu_id] = True

def is_disconnected(emu_id=None) -> bool:
    if emu_id is None: emu_id = get_current_emu()
    if emu_id is None: return False
    return _disconnect_flags.get(emu_id, False)

def clear_disconnect(emu_id=None):
    with _disconnect_lock:
        if emu_id is None: emu_id = get_current_emu()
        if emu_id: _disconnect_flags[emu_id] = False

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


def acquire_p4_turn(emu_id, is_stop_fn=None):
    """Chờ đến lượt vào P3→P4. Trả True = được cấp, False = user stop.
    Khi timeout 10 phút → STOP acc kẹt + release lock cho acc kế tiếp.
    """
    global _p4_serving_emu, _p4_last_activity
    
    with _p4_lock:
        if emu_id not in _p4_queue:
            _p4_queue.append(emu_id)
        _p4_last_activity = time.time()
    
    logging.info(f"[P4Lock] {emu_id} xin vào lượt bán")
    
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
    # ⭐ FIX: Clear cờ mất kết nối khi reset để bắt đầu chu kỳ mới
    clear_disconnect(emu_id)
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
KNOWN_MAP_IDS = {
    'PHOBANTHIENLONGTU': 1000,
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
# ============================================================


try:
    import pytesseract
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False
    logging.warning("[TeamManager] Chưa cài pytesseract.")

# ⭐ Helper để lấy đường dẫn khi chạy .py hoặc .exe
from resource_helper import resource_path, writable_path

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_DEBUG_DIR = writable_path("screenshots")

def _to_short_path(path):
    """
    ⭐ v24.63: Chuyển path Unicode → Windows Short Path (8.3, ASCII only).
    D:\Thần_Long\... → D:\THANLO~1\...
    Tesseract đọc được short path vì toàn ASCII.
    """
    try:
        import ctypes
        from ctypes import wintypes
        GetShortPathNameW = ctypes.windll.kernel32.GetShortPathNameW
        GetShortPathNameW.argtypes = [wintypes.LPCWSTR,
                                       wintypes.LPWSTR,
                                       wintypes.DWORD]
        GetShortPathNameW.restype = wintypes.DWORD
        buf = ctypes.create_unicode_buffer(2048)
        res = GetShortPathNameW(path, buf, 2048)
        if res > 0 and buf.value:
            return buf.value
        return path
    except Exception as e:
        logging.warning(f"[TeamManager] ShortPath lỗi: {e}")
        return path


if OCR_AVAILABLE:
    import sys
    # ⭐ FIX: Tìm kiếm cả trong thư mục gốc và thư mục _internal (PyInstaller mới)
    _candidates_dirs = []
    
    if getattr(sys, 'frozen', False):
        # Thư mục chứa file .exe
        _exe_dir = os.path.dirname(sys.executable)
        _candidates_dirs.append(_exe_dir)
        
        # Thư mục _internal (dành cho PyInstaller >= 6.0)
        _meipass_dir = getattr(sys, '_MEIPASS', None)
        if _meipass_dir and _meipass_dir != _exe_dir:
            _candidates_dirs.append(_meipass_dir)
    else:
        # Chạy file .py
        _candidates_dirs.append(os.path.dirname(os.path.abspath(__file__)))

    _TESSERACT_CANDIDATES = []
    # Tìm trong các thư mục của Tool trước
    for d in _candidates_dirs:
        _TESSERACT_CANDIDATES.append(os.path.join(d, "tesseract_bin", "tesseract.exe"))
        
    # Dự phòng: Cài đặt mặc định trên Windows
    _TESSERACT_CANDIDATES.extend([
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ])

    _TESSERACT_EXE_PATH = None
    for _cand in _TESSERACT_CANDIDATES:
        if _cand and os.path.exists(_cand):
            _TESSERACT_EXE_PATH = _cand
            break

    if _TESSERACT_EXE_PATH:
        _short_exe = _to_short_path(_TESSERACT_EXE_PATH)
        _short_dir = os.path.dirname(_short_exe)
        _short_tessdata = os.path.join(_short_dir, "tessdata")

        # Verify short path tồn tại
        if not os.path.exists(_short_exe):
            logging.warning(
                f"[TeamManager] ⚠️ Short path không tồn tại: {_short_exe}\n"
                f"   → Dùng path gốc (có thể fail với Unicode)")
            _short_exe = _TESSERACT_EXE_PATH
            _short_dir = os.path.dirname(_TESSERACT_EXE_PATH)
            _short_tessdata = os.path.join(_short_dir, "tessdata")

        pytesseract.pytesseract.tesseract_cmd = _short_exe
        os.environ['TESSDATA_PREFIX'] = _short_tessdata

        logging.info(f"[TeamManager] ✅ tesseract_cmd = {_short_exe}")
        logging.info(f"[TeamManager] ✅ TESSDATA_PREFIX = {_short_tessdata}")

        # Verify eng.traineddata
        _eng_file = os.path.join(_short_tessdata, "eng.traineddata")
        if os.path.exists(_eng_file):
            _size_kb = os.path.getsize(_eng_file) // 1024
            logging.info(
                f"[TeamManager] ✅ eng.traineddata OK ({_size_kb} KB)")
        else:
            logging.error(
                f"[TeamManager] ❌ THIẾU eng.traineddata: {_eng_file}")
    else:
        logging.error(f"[TeamManager] ❌ Không tìm thấy tesseract.exe. "
                      f"Đã thử: {_TESSERACT_CANDIDATES}")


def _verify_tesseract():
    info = {'ok': False, 'cmd': None, 'version': None,
            'languages': [], 'error': None}
    if not OCR_AVAILABLE:
        info['error'] = 'pytesseract chưa được import'
        return info
    info['cmd'] = getattr(pytesseract.pytesseract, 'tesseract_cmd', None)
    try:
        info['version'] = str(pytesseract.get_tesseract_version())
    except Exception as e:
        info['error'] = f"Gọi tesseract thất bại: {e}"
        return info
    try:
        info['languages'] = list(pytesseract.get_languages(config=''))
    except Exception:
        info['languages'] = []
    info['ok'] = True
    return info

# ⭐ ĐÃ XOÁ BỎ HOÀN TOÀN CACHE JSON ĐỂ TRÁNH LỖI ĐƯỜNG DẪN TRÊN MÁY KHÁC
_TESSERACT_INFO = _verify_tesseract()
if _TESSERACT_INFO['ok']:
    logging.info(f"[TeamManager] ✅ Tesseract OK v={_TESSERACT_INFO['version']}")
else:
    logging.error(f"[TeamManager] ❌ Tesseract LỖI: {_TESSERACT_INFO['error']}")


# ====================================================================
# TỌA ĐỘ & ROI
# ====================================================================
COORD_TAB_NHIEM_VU_720 = (48, 220)
COORD_TAB_DOI_NGU_720 = (128, 220)
COORD_TAB_NHIEM_VU_1080 = (72, 330)
COORD_TAB_DOI_NGU_1080 = (192, 330)
COORD_DIAMOND_QUAN_DOAN_720 = (270, 233)
COORD_DIAMOND_QUAN_DOAN_1080 = (405, 350)
COORD_BTN_XAC_NHAN_CHU_NHAN_720 = (545, 448)
COORD_BTN_XAC_NHAN_CHU_NHAN_1080 = (818, 672)
COORD_BTN_HUY_BO_720 = (735, 448)
COORD_BTN_HUY_BO_1080 = (1102, 672)
COORD_BTN_CLOSE_X_QUAN_DOAN_720 = (1108, 114)
COORD_BTN_CLOSE_X_QUAN_DOAN_1080 = (1662, 171)

COORD_BTN_CHAT_3_DOTS_720 = (425, 675)
COORD_BTN_CHAT_3_DOTS_1080 = (498, 969)
COORD_BTN_CHAT_DROPDOWN_720 = (127, 521)
COORD_BTN_CHAT_DROPDOWN_DETAIL_QUANDOAN_720 = (128, 490)
COORD_BTN_CHAT_DROPDOWN_AIRPLANE_720 = (38, 520)
COORD_BTN_CHAT_SEND_720 = (362, 520)
COORD_BTN_CHAT_CLOSE_POPUP_CHAT_720 = (408, 120)
COORD_BTN_CHAT_TURNON_TAB_QUANDOAN_720 = (762, 615)
COORD_BTN_CHAT_DROPDOWN_DETAIL_THEGI_720 = (115, 351)

ROI_TAO_DOI_720 = (98, 348, 138, 361)
ROI_TEAM_FLAGS_720 = (195, 231, 234, 442)
TEMPLATE_TAO_DOI_PATH = os.path.join("assets", "tao_doi_icon.png")

ROI_AUTO_BUTTON_720 = (1180, 140, 1260, 210)
COORD_INVENTORY_ACTION_720 = (1240, 352)
COORD_SKILL_AREA_STEP1_720 = (483, 581)
COORD_SKILL_AREA_STEP2_720 = (481, 533)

COORD_PHASE_3_PRE_A_720 = (1073, 117)
COORD_PHASE_3_PRE_B_720 = (1017, 115)
PHASE_3_PRE_A_DELAY = 0.5
PHASE_3_PRE_B_DELAY = 0.5
PHASE_3_RETRY_MID_WAIT = 1.0     # ⭐ THÊM DÒNG NÀY

# ⭐ v23.45: Check skill bar mở bằng TEMPLATE MATCHING (icon skill tàng hình)
ROI_SKILL_BAR_CHECK_720 = (471, 568, 494, 592)   # 23×24 px
TEMPLATE_PHASE3_SKILL_OPEN_PATH = os.path.join(
    "assets", "phase3_skill_bar_open.png")
PHASE_3_SKILL_MATCH_THRESHOLD = 0.70
PHASE_3_SKILL_MATCH_SCALES = (0.90, 0.95, 1.00, 1.05, 1.10)
COORD_EXPAND_BUTTON_720 = (920, 674)
EXPAND_BUTTON_WAIT = 4.0
PHASE_3_STEP2_POST_WAIT = 20.0
PHASE_3_RETRY_STEP1_720 = (823, 361)
PHASE_3_RETRY_STEP1_WAIT = 0.5
PHASE_3_RETRY_STEP2_720 = (1080, 119)
PHASE_3_RETRY_STEP2_WAIT = 1.0
PHASE_3_RETRY_STEP3_720 = (903, 115)
PHASE_3_RETRY_STEP3_WAIT = 30.0
# ⭐ v23.43: Không dùng nữa — đã chuyển sang template matching
# SKILL_BAR_BRIGHT_THRESHOLD = 0.20

TEMPLATE_INVENTORY_PATH = os.path.join("assets", "icon_inventory.png")
TEMPLATE_SKILL_PATH = os.path.join("assets", "icon_skill.png")
TEMPLATE_DAILY_TEXT_PATH = os.path.join("assets", "daily_text.png")
DAILY_MATCH_THRESHOLD = 0.65

TAB_NHIEM_VU_BOX_720 = {"x1": 3, "y1": 203, "x2": 93, "y2": 236,
                       "width": 90, "height": 33, "center": (48, 220)}
TAB_DOI_NGU_BOX_720 = {"x1": 94, "y1": 203, "x2": 188, "y2": 236,
                      "width": 94, "height": 33, "target_letter_o": (128, 220)}
ROI_TAB_NHIEM_VU = (15, 207, 85, 232)
ROI_TAB_DOI_NGU = (105, 207, 175, 232)
# Panel trái (Nhiệm vụ/Đội ngũ) bị thu gọn → chỉ còn nút ">>" ở mép trái,
# bấm nút này để mở rộng panel trước khi thao tác tab/Quân Đoàn.
COORD_PANEL_EXPAND_720 = (28, 453)
ROI_PANEL_EXPAND_720 = (10, 437, 46, 472)
# ⭐ v23.58: ROI chứa slot icon UI (skill/túi thay phiên nhau)
ROI_HUD_ICON_SLOT = (1220, 334, 1256, 370)   # 36×36 px
STEP_DELAY = 1.0
COORD_BTN_CHAT_INPUT_720 = (77, 558)
CHAT_GOTO_TEXT = "@GOTO_2_218_199"
CHAT_INPUT_WAIT = 1.0
CHAT_PASTE_SETTLE = 0.5
ROI_DAILY_TELEPORT_720 = (1135, 30, 1279, 55)   # Giữ nguyên để tương thích cũ

# ⭐ v24.32: Tách ROI riêng cho TÊN và TỌA ĐỘ
ROI_DAILY_NAME_720  = (1140, 30, 1272, 43)   # ⭐ v24.33: 46 → 43 (cắt sát chữ ĐẠI LÝ)
ROI_DAILY_COORD_720 = (1136, 43, 1276, 60)   # Tọa độ dưới chữ vàng
# ============================================================
# MONEY COUNTER (v27.6) — CHỈ ĐỌC VÀNG
# ============================================================
# Client PC chỉ hiện ví tiền THẬT trong footer panel "Bỏ Lương" (panel này
# mở suốt P4 nên đọc được cả mốc before lẫn after):
#   [icon vàng] 173   [icon bạc] 20   [icon đồng] 35
# Số canh phải sát icon bên phải nó. Chỉ đọc ô VÀNG, bỏ qua bạc/đồng.
ROI_MONEY_WALLET_720 = (878, 570, 1066, 596)
MONEY_FIELD_RIGHT = (952, 987, 1022)   # biên phải (720p) của từng ô
MONEY_GLYPH_MAX_GAP = 4                # khe tối đa giữa 2 chữ số cùng ô
MONEY_MAX_VANG = 999_999
# Icon vàng nằm ngay phải số vàng — dùng để xác nhận footer ví đang hiện.
ROI_MONEY_GOLD_ICON_720 = (950, 574, 986, 596)
MONEY_GOLD_ICON_MIN = 40               # số pixel vàng tối thiểu

# Font bitmap của client (11 px) — dựng từ chính frame bán đồ; OCR thường
# nhầm 2↔9 ở cỡ chữ này nên so khớp bitmap đáng tin hơn.
MONEY_DIGIT_PATTERNS = {
    '0': ('01110', '11111', '11001', '10001', '10001', '10001',
          '10001', '10001', '11001', '11011', '01110'),
    '1': ('111', '111', '001', '001', '001', '001',
          '001', '001', '001', '001'),
    '2': ('01110', '11111', '10011', '10011', '00011', '00011',
          '00110', '01100', '11100', '11000', '11111'),
    '3': ('01110', '11111', '10011', '00001', '00011', '01110',
          '00011', '00001', '10001', '11011', '11110'),
    '4': ('000111', '000111', '001111', '001111', '011011', '011011',
          '110011', '111111', '111111', '000011', '000011'),
    '5': ('11111', '11111', '11000', '11000', '11111', '11011',
          '00001', '00001', '10001', '11111', '01111'),
    '6': ('00110', '01110', '11000', '10000', '11111', '11011',
          '10001', '10001', '10001', '11011', '01110'),
    '7': ('11111', '11111', '00011', '00011', '00011', '00110',
          '00110', '01110', '01100', '01100', '11100'),
    '8': ('01110', '11111', '11001', '11001', '11011', '01110',
          '11011', '10001', '10001', '11011', '01111'),
    '9': ('01110', '11111', '10011', '10001', '10001', '11011',
          '11111', '00111', '00011', '01110', '01100'),
}


def format_money(vang):
    """173 → '173 vàng'."""
    return f"{max(0, int(vang)):,} vàng"


def money_in_vang(vang):
    """Giữ tương thích: giá trị đã là vàng nên trả nguyên."""
    return int(vang)
PHASE_4_GATE_INTERVAL = 5.0
PHASE_4_GATE_MAX_WAIT = 300

# ⭐ v24.31: NÂNG CẤP OCR DETECT "ĐẠI LÝ"
DAILY_KEYWORDS = ('DAILY', 'DAILI', 'DAIIY', 'DAI1Y', 'DAI LY')

OTHER_MAP_KEYWORDS = (
    'mieucuong', 'mieucuang', 'mieu',
    'hoanglong', 'hoang',
    'truongbach', 'truong',
    'namchieu', 'namhai', 'nam',
    'quynhchau', 'quynh',
    'caoxuong', 'cao',
    'thaplymoc', 'thap',
    'daiuyen', 'hanhuyet', 'conlon',
)

DAILY_VARIANT_WEIGHTS = {
    0: 3,   # yellow_clean
    1: 2,   # yellow_loose
    2: 2,   # hsv_green
    3: 1,   # simple
    4: 1,   # gray_raw
}

PHASE_4_SHORT_STEPS = (
    (843, 478, 1.0), (436, 419, 1.0), (132, 334, 1.0),
    (211, 623, 1.0), (711, 115, 0.0),
)
COORD_PHASE_4_OPEN_SELL_BTN_720 = (790, 155)
PHASE_4_OPEN_SELL_DELAY = 4.0    # ⭐ v24.22: 2.0 → 4.0 (panel tiền cần thời gian render)
COORD_PHASE_4_SELL_LOOP_CLICK_720 = (700, 199)
PHASE_4_SELL_LOOP_INTERVAL = 1.0
PHASE_4_SELL_LOOP_MAX_WAIT = 300
ROI_EQUIPMENT_GRID_720 = (680, 195, 1090, 550)
EMPTY_GRID_STD_THRESHOLD = 25.0

PHASE_4_EXTENDED_STEPS = (
    ("click", 1097, 121, 2.0, None),
    ("click", 425, 673, 1.0, None),
    ("paste", 76, 555, 1.0, "@GOTO_2_291_171"),  # chỗ trị liệu (map Đại Lý)
    ("click", 365, 518, 0.5, None),
    ("click", 409, 107, 0.5, None),
    ("click", 632, 700, 0.0, None),    # ⭐ Chuyển sang dùng Stuck Detection
    ("click", 844, 478, 2.0, None),
    ("click", 450, 417, 2.0, None),
    ("click", 450, 417, 2.0, None),
    ("click", 450, 417, 2.0, None),
    ("click", 632, 649, 2.0, None),
)
# ⭐ v25.5: CẤU HÌNH CÁC MAP PHÓ BẢN
# Key là tên map đã được chuẩn hóa (bỏ dấu, viết hoa, xoá khoảng trắng)
PHOBAN_CONFIGS = {
    "PHOBANTHIENLONGTU": {
        "name_display": "Phó Bản Thiên Long Tự",
        "goto_npc_cmd": "@GOTO_10_99_48", # Lệnh gọi chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 25.0,          # Chờ chạy bộ tới cổng
        "wait_after_npc": 1.0,            # Chờ menu NPC mở
        "wait_after_enter": 6.0,          # Chờ load map phó bản
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN QUỶ CỐC
    # ══════════════════════════════════════════════════════════════
    "PHOBANQUYCOC": {
        "name_display": "Phó Bản Quỷ Cốc",
        "goto_npc_cmd": "@GOTO_16_77_60",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 25.0,            # Chờ chạy bộ tới cổng (có thể tăng nếu xa)
        "wait_after_npc": 1.0,              # Chờ menu NPC mở
        "wait_after_enter": 6.0,            # Chờ load map phó bản
    },
    
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN MỘ DUNG
    # ══════════════════════════════════════════════════════════════
    "PHOBANMODUNG": {
        "name_display": "Phó Bản Mộ Dung",
        "goto_npc_cmd": "@GOTO_15_160_26",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 1.0,
        "wait_after_enter": 6.0,
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN VÕ ĐANG
    # ══════════════════════════════════════════════════════════════
    "PHOBANVODANG": {
        "name_display": "Phó Bản Võ Đang",
        "goto_npc_cmd": "@GOTO_14_100_41",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 1.0,
        "wait_after_enter": 6.0,
    },     
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN ĐƯỜNG MÔN
    # ══════════════════════════════════════════════════════════════
    "PHOBANDUONGMON": {
        "name_display": "Phó Bản Đường Môn",
        "goto_npc_cmd": "@GOTO_17_151_37",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 1.0,
        "wait_after_enter": 6.0,
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN LĂNG BA ĐỘNG
    # ══════════════════════════════════════════════════════════════
    "PHOBANLANGBADONG": {
        "name_display": "Phó Bản Lăng Ba Động",
        "goto_npc_cmd": "@GOTO_11_44_66",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 1.0,
        "wait_after_enter": 6.0,
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN ĐÀO HOA
    # ══════════════════════════════════════════════════════════════
    "PHOBANDAOHOA": {
        "name_display": "Phó Bản Đào Hoa",
        "goto_npc_cmd": "@GOTO_18_234_184",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 1.0,
        "wait_after_enter": 6.0,
    },
}

# ⭐ v22.7: COMMON_PRE = 5 bước setup chung trước khi vào FINAL_STEPS
PHASE_4_BRANCH_COMMON_PRE = (
    (1199, 114, 1.0),    # 1. Mở mini map
    (969, 251, 1.0),     # 2. Mở nội dung NPC
    (970, 381, 0.0),     # 3. Click trạm trên map (Sẽ dùng Stuck Detection)
    (1096, 118, 1.0),    # 4. Tắt popup thông báo
    (843, 479, 1.0),     # 5. Mở hội thoại
)
# ⭐ v22.6: mỗi map có 3 bước — mini map → trạm trung gian → trạm đích
# Bước 1: mở mini map (toạ độ riêng mỗi map)
# Bước 2: click (969, 251) — trạm trung gian (1s)
# Bước 3: click (970, 381) — trạm đích (5s)
PHASE_4_BRANCH_FINAL_STEPS = {
    "MIEUCUONG":     ((826, 529, 1.0), (435, 416, 5.0)),
    "QUYNHCHAU":     ((825, 583, 1.0), (435, 416, 5.0)),
    "HOANGLONGPHU": ((446, 526, 1.0), (435, 416, 5.0)),
    "DIEMHO":        ((450, 584, 1.0), (435, 416, 5.0)),
    "NAMHAI":        ((445, 473, 1.0), (435, 416, 5.0)),
    "TRUONGBACHSON":        ((446, 526, 1.0), (435, 416, 5.0)),
    "NAMCHIEU":        ((450, 584, 1.0), (435, 416, 5.0)),
}
POST_ARRIVAL_STEPS = ((1078, 119, 0.5), (901, 115, 0.0))
COORD_PHASE_4_AFTER_ARRIVAL_STEP1_720 = (858, 677)
PHASE_4_AFTER_ARRIVAL_DELAY1 = 5.0
COORD_PHASE_4_AFTER_ARRIVAL_STEP2_720 = (638, 695)
PHASE_4_AFTER_ARRIVAL_DELAY2 = 15.0
P4_YELLOW_MIN_RATIO = 0.025
P4_GREEN_MIN_RATIO = 0.012
COORD_PHASE_4_CLICK_CHAT_LINE_720 = (632, 649)
ROI_FIRST_CHAT_LINE_720 = (470, 638, 819, 660)
# ⭐ v25.5: ROI riêng cho Phó Bản (dòng chat hiển thị thấp hơn)
ROI_PHOBAN_CHAT_LINE_720 = (462, 682, 819, 708)
ROI_CURRENT_LOCATION_720 = (1132, 29, 1280, 55)
# ⭐ Cắt sát chữ: bỏ viền vàng bên trái + số cấp/khung vàng phía trên
# Cao 12px (29..41) để lấy đủ dấu tiếng Việt: roi 8px cũ cắt mất dòng
# 'MIÊU CƯƠNG' → OCR rỗng → P2 tưởng không đọc được tên map.
ROI_CURRENT_NAME_720 = (1150, 29, 1272, 41)
ROI_CURRENT_COORD_720 = (1135, 41, 1270, 55)  # Chỉ dùng cho Phase 4 Arrival
PHASE_4_ARRIVAL_POLL_INTERVAL = 2.0   # ⭐ 10s → 2s (default)
PHASE_4_ARRIVAL_MAX_WAIT = 1000.0  # ⭐ Tối đa 10 phút (600s) — tránh treo vô hạn
PHASE_4_ARRIVAL_POST_MATCH_WAIT = 2.0
COORD_TOLERANCE = 10

# PHASE 5
ROI_PHASE_5_POPUP_720     = (468, 238, 812, 482)

# ⭐ MỚI: POPUP MẤT KẾT NỐI
ROI_DISCONNECT_POPUP_720 = (468, 237, 811, 482)
COORD_DISCONNECT_CONFIRM_720 = (569, 447)
TEMPLATE_DISCONNECT_PATH = os.path.join("assets", "disconnect_popup.png")
DISCONNECT_MATCH_THRESHOLD = 0.90 # ⭐ Tăng lên 0.90 để chống nhận diện nhầm (False Positive)

# ⭐ v23.14: Template matching cho Phase 5 (3 template)
TEMPLATE_PHASE5_CONFIRM_PATH = os.path.join("assets", "phase5_btn_confirm.png")
TEMPLATE_PHASE5_CANCEL_PATH  = os.path.join("assets", "phase5_btn_cancel.png")
TEMPLATE_PHASE5_TITLE_PATH   = os.path.join("assets", "phase5_title_chu_y.png")  # ⭐ MỚI

PHASE_5_MATCH_THRESHOLD      = 0.60    # Hạ xuống 0.60 để dễ nhận diện nút
PHASE_5_TITLE_THRESHOLD      = 0.60    # ⭐ Hạ xuống 0.60 để nhận diện được Title (log đang báo 0.662)
PHASE_5_SAVE_DEBUG_MATCH     = True    # ⭐ Lưu ảnh debug match để kiểm tra
PHASE_5_MATCH_SCALES         = tuple(np.linspace(0.85, 1.15, 6))
COORD_PHASE_5_CONFIRM_720 = (582, 445)
COORD_PHASE_5_CANCEL_720  = (697, 444)
PHASE_5_PATCH_RADIUS      = 12
PHASE_5_MIN_COLOR_RATIO   = 0.25
PHASE_5_SAVE_PATCH_DEBUG  = True
PHASE_5_GREEN_HSV_LOW  = np.array([25,  20,  50])
PHASE_5_GREEN_HSV_HIGH = np.array([110, 255, 255])
PHASE_5_RED_HSV_LOW_1  = np.array([0,   60,  70])
PHASE_5_RED_HSV_HIGH_1 = np.array([18,  255, 255])
PHASE_5_RED_HSV_LOW_2  = np.array([155, 60,  70])
PHASE_5_RED_HSV_HIGH_2 = np.array([180, 255, 255])
PHASE_5_GREEN_DOM_G_MIN = 90
PHASE_5_GREEN_DOM_DIFF  = 8
PHASE_5_RED_DOM_R_MIN   = 100
PHASE_5_RED_DOM_DIFF    = 20
PHASE_5_AVG_GREEN_MIN   = 0.10
PHASE_5_AVG_RED_MIN     = 0.10

# PHASE 6
ROI_PHASE_6_POPUP_720      = (469, 236, 811, 490)
COORD_PHASE_6_TITLE_720    = (640, 248)
COORD_PHASE_6_BTN_OPEN_CHAT_720 = (640, 465)
PHASE_6_PATCH_RADIUS       = 16
PHASE_6_MIN_TITLE_RED      = 0.18
PHASE_6_MIN_BTN_YELLOW     = 0.20
PHASE_6_SAVE_PATCH_DEBUG   = True

# ⭐ v23.40: Template matching cho Phase 6 (giống Phase 5)
TEMPLATE_PHASE6_TITLE_PATH = os.path.join("assets", "phase6_title_trong_thuong.png")
TEMPLATE_PHASE6_POPUP_PATH = os.path.join("assets", "phase6_popup_full.png")

PHASE_6_MATCH_THRESHOLD = 0.62   # ⭐ v23.41: Hạ từ 0.70 → 0.62 (popup match thực tế ~0.648)
PHASE_6_TITLE_THRESHOLD = 0.70   # Title vẫn giữ 0.70 (đang pass 0.74)
PHASE_6_MATCH_SCALES    = tuple(np.linspace(0.85, 1.15, 6))
PHASE_6_SAVE_DEBUG_MATCH = True
PHASE_6_TITLE_RED_LOW_1  = np.array([0,   100, 100])
PHASE_6_TITLE_RED_HIGH_1 = np.array([15,  255, 255])
PHASE_6_TITLE_RED_LOW_2  = np.array([165, 100, 100])
PHASE_6_TITLE_RED_HIGH_2 = np.array([180, 255, 255])
PHASE_6_BTN_YELLOW_LOW  = np.array([12, 100, 120])
PHASE_6_BTN_YELLOW_HIGH = np.array([40, 255, 255])

# ⭐ PC (client 1280x720): hồi sinh xong nhân vật vẫn đứng ở Địa Phủ →
# phải lên ngựa rồi bấm link toạ độ trong chat mới tự chạy về Đại Lý.
COORD_PC_P6_MOUNT_720 = (860, 676)          # nút Ngựa (cột nút hành động phải)
PC_P6_MOUNT_ROI_720 = (838, 652, 882, 700)  # khoanh nút Ngựa để dò trước khi bấm
PC_P6_MOUNT_GOLD_MIN = 0.05                 # tỉ lệ điểm vàng tối thiểu
# Dòng chat (mới nhất ở dưới cùng) — link "Đại Lý (218, 199)" chữ xanh
PC_P6_CHAT_LINE_ROIS = (
    (470, 682, 819, 704),   # dòng dưới (mới nhất — link P6 vừa gửi)
    (470, 656, 819, 678),   # dòng giữa
    (470, 630, 819, 652),   # dòng trên
)
PC_P6_CHAT_LINK_FALLBACK_720 = (651, 692)   # nếu OCR/mask không tìm được

PHASE_6_STEPS = (
    ("click", 635, 458, 1.0, None),
    ("click", 127, 521, 1.0, None),
    ("click", 128, 490, 1.0, None),
    ("click", 38,  520, 1.0, None),
    ("click", 362, 520, 1.0, None),
    ("click", 77,  558, 1.0, None),
    ("paste", 77,  558, 0.5, "@GOTO_2_218_199"),
    ("click", 362, 520, 1.0, None),
    ("click", 410, 108, 1.0, None),
    ("click", 737, 433, 5.0, None),
    ("click", 761, 615, 2.0, None),
    ("click", 855, 678, 8.0, None),
    ("click", 628, 696, 0.0, None),     # ⭐ Chuyển sang Stuck Detection
)

# ⭐ v25.3: PHASE 6 flow 14 BƯỚC — dùng khi ĐÃ có train_spot_text (chết trong lúc cày)
# Khác flow 13 bước:
#   - BỎ bước "Máy bay (38, 520)" và "Gửi trống (362, 520)"
#   - Dùng action "type" (chỉ type, KHÔNG click — bước trước đã click input)
#   - Placeholder "{TRAIN_SPOT}" sẽ được thay bằng giá trị thực từ get_train_spot()
PHASE_6_STEPS_WITH_TRAIN = (
    ("click", 635, 458, 1.0, None),              # 1. Mở chat
    ("click", 127, 521, 1.0, None),              # 2. Dropdown
    ("click", 128, 490, 1.0, None),              # 3. Chi tiết QĐ
    ("click", 77,  558, 1.0, None),              # 4. Input box
    ("type",  77,  558, 0.5, "{TRAIN_SPOT}"),    # 5. Paste train_spot
    ("click", 362, 520, 1.0, None),              # 6. Gửi
    ("click", 77,  558, 1.0, None),              # 7. Input box lần 2
    ("type",  77,  558, 0.5, "@GOTO_2_218_199"), # 8. Paste @GOTO Đại Lý
    ("click", 362, 520, 1.0, None),              # 9. Gửi
    ("click", 410, 108, 1.0, None),              # 10. Đóng popup
    ("click", 737, 433, 5.0, None),              # 11. NPC hồi sinh
    ("click", 761, 615, 2.0, None),              # 12.
    ("click", 855, 678, 8.0, None),              # 13.
    ("click", 628, 696, 0.0, None),              # 14. Chạy bộ (Stuck Detection)
)

# ⭐ Cắt sát chữ: bỏ nền cây xanh (y1: 22→28) và chữ "L" bên phải (x2: 180→144)
ROI_CHAR_NAME_720 = (78, 28, 144, 44)    # 66 × 16
ROI_CHAR_LEVEL_720 = (20,  70,  43, 83)
ROI_CHAR_HP_720   = (82,  47, 225, 55)
ROI_CHAR_MP_720   = (82,  55, 225, 63)
CHAR_HP_RED_LOW_1  = np.array([0,   150, 100])
CHAR_HP_RED_HIGH_1 = np.array([12,  255, 255])
CHAR_HP_RED_LOW_2  = np.array([168, 150, 100])
CHAR_HP_RED_HIGH_2 = np.array([180, 255, 255])
CHAR_MP_BLUE_LOW  = np.array([95,  80,  100])
CHAR_MP_BLUE_HIGH = np.array([130, 255, 255])
LOCATION_SAVE_DEBUG = True
LOCATION_DEBUG_DIR = _DEFAULT_DEBUG_DIR


# ⭐ Danh sách toàn bộ Map của game Thần Long Mobile
ALL_MAP_NAMES = [
    "HOADIEMCOC", "HOADIEMSON", "LAULAN", "DAIUYEN", "HANHUYETLINH", 
    "CONLONPHUCDIA", "CONLONSON", "THAPLYMOC", "THAPKHACLAPMACAN", "CAOXUONG", 
    "CAOXUONGMECUNG", "DONHOANG", "BAOTANGDONG", "TANHOANGDIACUNG", "KIEMCAC", 
    "NGANNGAITUYETNGUYEN", "TIENVUONGPHAN", "LIEUTAY", "HOANGLONGPHU", "THUYKINHHO", 
    "THAONGUYEN", "TRUONGBACHSON", "YENVUONGCOMO", "NHANBAC", "THAOLIEUTRUONG", 
    "MANHAIDONG", "NHANNAM", "LACDUONG", "THAIHO", "TUNGSON", "TOCHAU", 
    "ONTUYENDONG", "PHUNGMINHTRAN", "DAILY", "VOLUONGSON", "MIEUCUONG", 
    "KINHHO", "HOANGLONGDONG", "VODI", "MAILINH", "TAYHO", "LONGTUYEN", 
    "KIEMGIA", "THANHNGUYEN", "HUYENVUDAO", "NAMHAI", "QUYNHCHAU", 
    "DANHANCOC", "THUONGSON", "NHIHAI", "THACHLAM", "THIENKHANHTHUDONG", 
    "NGOCKHE", "DIEMHO", "NAMCHIEU", "BACHSADIEMKHANH"
]

# ====================================================================
# HÀM TIỆN ÍCH
# ====================================================================
def strip_diacritics(text: str) -> str:
    if not text:
        return ""
    text = text.replace('đ', 'd').replace('Đ', 'D')
    normalized = unicodedata.normalize('NFD', text)
    return ''.join(c for c in normalized if unicodedata.category(c) != 'Mn')


def normalize_map_name(map_name: str) -> str:
    if not map_name:
        return ""
    # ⭐ Gộp HẾT khoảng trắng: "Ngân Ngai Tuyết Nguyên" → "NGANNGAITUYETNGUYEN"
    return re.sub(r'\s+', '', strip_diacritics(map_name).upper())


def normalize_ocr_text(raw_text: str) -> str:
    if not raw_text:
        return ""
    cleaned = raw_text.replace('|', ' ').replace(';', ' ').replace('•', ' ')
    return re.sub(r'\s+', ' ', cleaned).strip()


def map_names_match(n1: str, n2: str, threshold: float = 0.75) -> bool:
    if not n1 or not n2:
        return False
    if n1 == n2:
        return True
    c1 = n1.replace(' ', '')
    c2 = n2.replace(' ', '')
    if c1 == c2:
        return True

    # ⭐ Substring match: nếu 1 chuỗi CHỨA chuỗi kia → OK
    # VD: 'MIEUCUONG' nằm trong 'QUANDOANWARIORDMIEUCUONG' → True
    if c1 in c2 or c2 in c1:
        # Chỉ chấp nhận nếu chuỗi ngắn ≥ 5 ký tự (tránh "A" trong "AN")
        if min(len(c1), len(c2)) >= 5:
            return True

    r1 = SequenceMatcher(None, n1, n2).ratio()
    r2 = SequenceMatcher(None, c1, c2).ratio()
    return max(r1, r2) >= threshold


def fix_common_ocr_errors(text: str) -> str:
    if not text:
        return text
    fixes = {'H': '5', 'O': '0', 'o': '0', 'l': '1', 'I': '1',
             '|': '1', '!': '1', 'S': '5', 'B': '8', 'Z': '2',
             'z': '2', 'G': '6', 'q': '9'}
    result = list(text)
    for i, ch in enumerate(result):
        if ch not in fixes:
            continue
        has_digit = False
        for j in (i - 1, i + 1):
            if 0 <= j < len(result) and result[j].isdigit():
                has_digit = True
                break
        if has_digit:
            result[i] = fixes[ch]
    return ''.join(result)


def split_concatenated_coords(num_str: str):
    if not num_str or not num_str.isdigit():
        return None
    n = len(num_str)
    if n < 3 or n > 8:
        return None
    candidates = []
    for split_pos in range(1, n):
        x_str = num_str[:split_pos]
        y_str = num_str[split_pos:]
        if not x_str or not y_str:
            continue
        if len(x_str) > 1 and x_str[0] == '0':
            continue
        if len(y_str) > 1 and y_str[0] == '0':
            continue
        x_val = int(x_str)
        y_val = int(y_str)
        # ⭐ Mở rộng giới hạn tọa độ lên 999
        if 0 <= x_val <= 999 and 0 <= y_val <= 999:
            balance = abs(len(x_str) - len(y_str))
            candidates.append((balance, -x_val, x_val, y_val))
    if not candidates:
        return None
    candidates.sort()
    _, _, x_val, y_val = candidates[0]
    return (x_val, y_val)


def clean_name_text(raw: str) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r'[^A-Za-zÀ-ỹĐđ\s]', ' ', raw, flags=re.UNICODE)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    tokens = [t for t in cleaned.split() if len(t) >= 2]
    return ' '.join(tokens)


def extract_coords_from_text(raw: str):
    if not raw:
        return None
    fixed = fix_common_ocr_errors(raw)
    
    # ⭐ BƯỚC MỚI: Ưu tiên tìm số dài trong ngoặc (VD: (12480) -> (124, 80))
    m_concat = re.search(r'[\(\{\[]\s*(\d{4,8})\s*[\)\}\]\]]', fixed)
    if m_concat:
        coords = split_concatenated_coords(m_concat.group(1))
        if coords:
            return coords

    # ⭐ BƯỚC MỚI: Tìm số dài không có ngoặc (VD: 12480)
    nums_concat = re.findall(r'\b\d{4,8}\b', fixed)
    for num_str in nums_concat:
        coords = split_concatenated_coords(num_str)
        if coords:
            return coords

    # Các pattern cũ giữ nguyên
    patterns = [
        r'[\(\{\[]\s*(\d{1,4})\s*[,;\.]\s*(\d{1,4})\s*[\)\}\]\]]',
        r'[\(\{\[]\s*(\d{1,4})\s+(\d{1,4})\s*[\)\}\]\]]',
        r'\b(\d{1,4})\s*[,;\.]\s*(\d{1,4})\b',
        r'\b(\d{1,4})\s+(\d{1,4})\b',
    ]
    for pat in patterns:
        m = re.search(pat, fixed)
        if m:
            x_val = int(m.group(1))
            y_val = int(m.group(2))
            # ⭐ Mở rộng giới hạn tọa độ lên 999
            if 0 <= x_val <= 999 and 0 <= y_val <= 999:
                return (x_val, y_val)
    nums = re.findall(r'\d{1,4}', fixed)
    if len(nums) >= 2:
        x1, y1 = int(nums[0]), int(nums[1])
        if 0 <= x1 <= 999 and 0 <= y1 <= 999:
            return (x1, y1)
    return None


def try_digit_substitutions(coords, target_x, target_y):
    if not coords:
        return coords
    x_val, y_val = coords
    if x_val == target_x and y_val == target_y:
        return coords
    confusions = [(5, 6), (6, 5), (3, 8), (8, 3),
                  (0, 6), (6, 0), (0, 8), (8, 0),
                  (1, 7), (7, 1), (9, 4), (4, 9)]

    def substitute_digit(num, old_d, new_d):
        s = str(num)
        results = []
        for i, ch in enumerate(s):
            if ch == str(old_d):
                new_s = s[:i] + str(new_d) + s[i+1:]
                results.append(int(new_s))
        return results

    best_x = x_val
    best_x_diff = abs(x_val - target_x)
    for old_d, new_d in confusions:
        for cand in substitute_digit(x_val, old_d, new_d):
            diff = abs(cand - target_x)
            if diff < best_x_diff:
                best_x_diff = diff
                best_x = cand
    best_y = y_val
    best_y_diff = abs(y_val - target_y)
    for old_d, new_d in confusions:
        for cand in substitute_digit(y_val, old_d, new_d):
            diff = abs(cand - target_y)
            if diff < best_y_diff:
                best_y_diff = diff
                best_y = cand
    if best_x != x_val or best_y != y_val:
        logging.debug(f"[OCR Fix] ({x_val}, {y_val}) → ({best_x}, {best_y})")
        return (best_x, best_y)
    return coords


def imwrite_unicode(full_path, image):
    try:
        ext = os.path.splitext(full_path)[1] or ".png"
        ok, buf = cv2.imencode(ext, image)
        if not ok:
            return False, "cv2.imencode trả về False"
        with open(full_path, "wb") as f:
            f.write(buf.tobytes())
        return True, None
    except Exception as e:
        return False, str(e)


# ====================================================================
# ⭐ v25.7: CLEAR SCREENSHOTS FOLDER — gọi khi đăng nhập thành công
# ====================================================================
def clear_all_screenshots():
    """
    Xóa TOÀN BỘ file trong thư mục screenshots/ (giữ thư mục).
    Mục đích: Giảm dung lượng tool sau nhiều phiên chạy.
    Gọi từ gui.py ngay sau khi MainWindow khởi tạo thành công.
    """
    try:
        if not os.path.isdir(LOCATION_DEBUG_DIR):
            return
        deleted_count = 0
        total_size = 0
        for f in glob.glob(os.path.join(LOCATION_DEBUG_DIR, "*")):
            if os.path.isfile(f):
                try:
                    total_size += os.path.getsize(f)
                    os.remove(f)
                    deleted_count += 1
                except Exception:
                    pass
        if deleted_count > 0:
            size_mb = total_size / (1024 * 1024)
            logging.info(
                f"[Cleanup] 🗑️ Đã xóa {deleted_count} file trong "
                f"screenshots ({size_mb:.2f} MB)")
    except Exception as e:
        logging.warning(f"[Cleanup] Lỗi xóa screenshots: {e}")
# ============================================================


# ====================================================================
# UI ELEMENTS + CHAT STEPS
# ====================================================================
UI_ELEMENTS = {
    "tab_doi_ngu": {"label": "Tab Đội Ngũ",
                    "coord_720": COORD_TAB_DOI_NGU_720,
                    "coord_1080": COORD_TAB_DOI_NGU_1080, "bounds": None},
    "diamond": {"label": "Nút hình thoi Quân Đoàn",
                "coord_720": COORD_DIAMOND_QUAN_DOAN_720,
                "coord_1080": COORD_DIAMOND_QUAN_DOAN_1080,
                "bounds": (260, 222, 280, 244)},
    "xac_nhan": {"label": "Nút Xác nhận",
                 "coord_720": COORD_BTN_XAC_NHAN_CHU_NHAN_720,
                 "coord_1080": COORD_BTN_XAC_NHAN_CHU_NHAN_1080,
                 "bounds": (510, 425, 595, 470)},
    "close_x": {"label": "Nút [X] đóng Quân Đoàn",
                "coord_720": COORD_BTN_CLOSE_X_QUAN_DOAN_720,
                "coord_1080": COORD_BTN_CLOSE_X_QUAN_DOAN_1080,
                "bounds": None, "radius": 15},
    "chat_3_dots": {"label": "Dấu 3 chấm Chat",
                    "coord_720": COORD_BTN_CHAT_3_DOTS_720,
                    "coord_1080": None, "bounds": None},
    "chat_dropdown": {"label": "Dropdown Chat",
                      "coord_720": COORD_BTN_CHAT_DROPDOWN_720,
                      "coord_1080": None, "bounds": None},
    "chat_detail_quandoan": {"label": "Chi tiết Chat QĐ",
                             "coord_720": COORD_BTN_CHAT_DROPDOWN_DETAIL_QUANDOAN_720,
                             "coord_1080": None, "bounds": None},
    "chat_detail_thegi": {"label": "Chi tiết Chat Thế Giới",
                          "coord_720": COORD_BTN_CHAT_DROPDOWN_DETAIL_THEGI_720,
                          "coord_1080": None, "bounds": None},
    "chat_airplane": {"label": "Biểu tượng Máy bay",
                      "coord_720": COORD_BTN_CHAT_DROPDOWN_AIRPLANE_720,
                      "coord_1080": None, "bounds": None},
    "chat_send": {"label": "Nút Gửi Chat",
                  "coord_720": COORD_BTN_CHAT_SEND_720,
                  "coord_1080": None, "bounds": None},
    "chat_input_box": {"label": "Ô nhập Chat",
                       "coord_720": COORD_BTN_CHAT_INPUT_720,
                       "coord_1080": None, "bounds": None},
    "chat_close_popup": {"label": "Đóng Popup Chat",
                         "coord_720": COORD_BTN_CHAT_CLOSE_POPUP_CHAT_720,
                         "coord_1080": None, "bounds": None},
    "chat_turnon_tab_quandoan": {"label": "Bật Tab Chat QĐ",
                                 "coord_720": COORD_BTN_CHAT_TURNON_TAB_QUANDOAN_720,
                                 "coord_1080": None, "bounds": None},
}

CHAT_STEPS = (
    ("click", "chat_3_dots", "step1_3_dots_coord", None),
    ("click", "chat_dropdown", "step2_dropdown_coord", None),
    ("click", "chat_detail_quandoan", "step3_dropdown_coord", None),
    ("click", "chat_airplane", "step4_dropdown_coord", None),
    ("click", "chat_send", "step5_chat_send_coord", None),
    ("click", "chat_input_box", "step6_input_box_coord", CHAT_INPUT_WAIT),
    ("paste", CHAT_GOTO_TEXT, "step7_pasted_text", CHAT_PASTE_SETTLE),
    ("click", "chat_send", "step8_send_again_coord", None),
    ("click", "chat_close_popup", "step9_close_popup_chat_coord", None),
    ("click", "chat_turnon_tab_quandoan", "step10_turnon_tab_quandoan_coord", None),
)


class TeamManager:
    def __init__(self, adb_ctrl=None, hwnd=None):
        self.adb_ctrl = adb_ctrl
        self.hwnd = hwnd
        self._cached_map_name = None
        self._cached_map_norm = None
        self._debug_folder_checked = False

    # ================================================================
    # CORE
    # ================================================================
    def _target_devices(self, emulator_id=None):
        """⭐ v27.x: BẮT BUỘC phải có emulator_id — KHÔNG fallback tap all.
        Tránh bug "tap all 12 acc" nếu ai quên pass emu_id.
        Cũng bỏ get_devices() để giảm adb.exe spawn.
        """
        if not self.adb_ctrl:
            return []
        if not emulator_id:
            logging.warning(
                "[_target_devices] emulator_id=None — không tap (safety)")
            return []
        return [emulator_id]

    def _tap_at_720p(self, cx, cy, client_mode='LDPLAYER',
                     emulator_id=None, hold_duration=0.06,
                     ignore_hijack=False):
        # ⭐ v23.35: Chặn tap khi bị hijack (Phase 6 hồi sinh → bypass)
        if not ignore_hijack and is_hijacked():
            logging.debug(f"[Hijack] Bỏ qua tap ({cx},{cy}) — đang HIJACKED")
            return False
        if client_mode == 'LDPLAYER' and self.adb_ctrl:
            for device_id in self._target_devices(emulator_id):
                self.adb_ctrl.tap_720p(device_id, cx, cy)
            return True
        if client_mode == 'PC_OFFICIAL':
            try:
                from pc_controller import controller_for_hwnd
                ctrl = controller_for_hwnd(self.hwnd)
                return ctrl.click_720(cx, cy, hold=hold_duration)
            except Exception as e:
                logging.error(f"[TeamManager] Lỗi PC click: {e}")
        return False

    @staticmethod
    def _wait(seconds, label=""):
        # ⭐ Hạ INFO → DEBUG: chỉ hiện khi cần debug chi tiết
        logging.debug(f"⏳ [Chờ] {seconds}s {label}".rstrip())
        # ✅ Dùng sleep có check global stop
        TeamManager._sleep_with_event_pump(seconds, None)

    @staticmethod
    def _sleep_with_event_pump(seconds, event_pump=None, step=0.05,
                                jitter_mode='symmetric'):
        """
        Sleep — check global stop + hijack + jitter.

        ⭐ v24.28: Hỗ trợ 4 chế độ jitter:
            'symmetric' (mặc định) → ±35%     (VD: 4.0s → 2.6–5.4s)
            'upper'                → 0%/+35%  (VD: 4.0s → 4.0–5.4s)
            'lower'                → -35%/0%  (VD: 4.0s → 2.6–4.0s)
            'none'                 → 0%       (chính xác)
        """
        if seconds <= 0:
            return

        # ⭐ v24.23 → v24.28: Human jitter với mode bất đối xứng
        try:
            from config import HUMAN_JITTER_ENABLED, HUMAN_JITTER_PCT
            if HUMAN_JITTER_ENABLED and jitter_mode != 'none':
                import random as _rand
                jitter = seconds * HUMAN_JITTER_PCT
                if jitter_mode == 'upper':
                    # Chỉ tăng: [seconds, seconds + jitter]
                    seconds = _rand.uniform(seconds, seconds + jitter)
                elif jitter_mode == 'lower':
                    # Chỉ giảm: [seconds - jitter, seconds]
                    seconds = _rand.uniform(seconds - jitter, seconds)
                else:
                    # symmetric (mặc định): ± jitter
                    seconds = _rand.uniform(seconds - jitter,
                                            seconds + jitter)
                if seconds < 0:
                    seconds = 0
        except Exception:
            pass

        end_time = time.time() + seconds
        while time.time() < end_time:
            if is_global_stop():
                return
            if is_hijacked():
                return
                
            # ⭐ FIX: Xử lý tạm dừng (bù thời gian)
            if event_pump is not None:
                try:
                    is_paused = event_pump()
                    if is_paused is True:
                        time.sleep(0.5)
                        end_time += 0.5
                        continue
                except Exception:
                    pass
                    
            rem = end_time - time.time()
            if rem <= 0:
                break
            time.sleep(min(step, rem))

    # ⭐ v23.39: Sleep RIÊNG cho Phase 6 — CHỈ check stop, KHÔNG check hijack
    # (vì P6 đã set_hijack → nếu check hijack thì delay bị bỏ qua)
    @staticmethod
    def _sleep_p6_only(seconds, step=0.05):
        """Sleep CHỈ check stop — dùng cho 13 bước hồi sinh P6."""
        if seconds <= 0:
            return
        end_time = time.time() + seconds
        while time.time() < end_time:
            if is_global_stop():
                return
            rem = end_time - time.time()
            if rem <= 0:
                break
            time.sleep(min(step, rem))

    @staticmethod
    def _normalize_to_720p(frame_bgr):
        if (frame_bgr is None or not isinstance(frame_bgr, np.ndarray)
                or frame_bgr.size == 0):
            return None
        if frame_bgr.ndim == 2:
            frame_bgr = cv2.cvtColor(frame_bgr, cv2.COLOR_GRAY2BGR)
        elif frame_bgr.shape[2] == 4:
            frame_bgr = cv2.cvtColor(frame_bgr, cv2.COLOR_BGRA2BGR)
        if frame_bgr.shape[1] != 1280 or frame_bgr.shape[0] != 720:
            frame_bgr = cv2.resize(frame_bgr, (1280, 720),
                                   interpolation=cv2.INTER_LINEAR)
        return frame_bgr

    # ================================================================
    # DEBUG SAVE
    # ================================================================
    def _ensure_debug_dir(self):
        if not LOCATION_SAVE_DEBUG:
            return None
        try:
            os.makedirs(LOCATION_DEBUG_DIR, exist_ok=True)
            return LOCATION_DEBUG_DIR
        except Exception as e:
            logging.error(f"[Debug] Lỗi makedirs: {e}")
            return None

    def _save_debug_image(self, filename, image):
        if not LOCATION_SAVE_DEBUG or image is None:
            return
        try:
            debug_dir = self._ensure_debug_dir()
            if debug_dir is None:
                return
            full_path = os.path.join(debug_dir, filename)
            ok, err = imwrite_unicode(full_path, image)
            if not ok:
                logging.warning(f"[Debug] ❌ Lỗi '{filename}': {err}")
        except Exception as e:
            logging.error(f"[Debug] Lỗi khi lưu '{filename}': {e}")

    @staticmethod
    def _cleanup_debug_screenshots():
        if not LOCATION_SAVE_DEBUG:
            return 0
        try:
            if not os.path.isdir(LOCATION_DEBUG_DIR):
                return 0
            files = glob.glob(os.path.join(LOCATION_DEBUG_DIR, "debug_*.png"))
            deleted = 0
            for f in files:
                if os.path.basename(f) == "debug_money_wallet.png":
                    continue   # giữ lại ảnh ROI ví để hậu kiểm
                try:
                    os.remove(f)
                    deleted += 1
                except Exception:
                    pass
            return deleted
        except Exception:
            return 0

    def _resolve_coord(self, element_key, resolution_mode='720P',
                       candidate_coord=None):
        element = UI_ELEMENTS[element_key]
        use_1080 = (str(resolution_mode).upper() != '720P'
                    and element["coord_1080"] is not None)
        base_coord = (element["coord_1080"] if use_1080
                      else element["coord_720"])
        radius = element.get("radius")
        bounds = ((base_coord[0] - radius, base_coord[1] - radius,
                   base_coord[0] + radius, base_coord[1] + radius)
                  if radius else element["bounds"])
        if candidate_coord is not None and bounds is not None:
            cx, cy = candidate_coord
            x1, y1, x2, y2 = bounds
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                base_coord = (cx, cy)
        return base_coord

    def _click_element(self, element_key, client_mode='LDPLAYER',
                       emulator_id=None):
        cx, cy = self._resolve_coord(element_key)
        # ⭐ Hạ INFO → DEBUG: không spam log khi click trong cùng 1 Phase
        logging.debug(f"[TeamManager] 👉 Click "
                      f"{UI_ELEMENTS[element_key]['label']} tại ({cx}, {cy})")
        self._tap_at_720p(cx, cy, client_mode, emulator_id)
        return cx, cy

    def _type_text(self, text, client_mode='LDPLAYER', emulator_id=None):
        if client_mode == 'LDPLAYER' and self.adb_ctrl:
            payload = text.replace(" ", "%s")
            for device_id in self._target_devices(emulator_id):
                self.adb_ctrl.run_cmd(
                    ["-s", device_id, "shell", "input", "text", payload])
            return True
        if client_mode == 'PC_OFFICIAL':
            try:
                from pc_controller import controller_for_hwnd
                ctrl = controller_for_hwnd(self.hwnd)
                return ctrl.type_text(text)
            except Exception as e:
                logging.error(f"[TeamManager] Lỗi PC gõ chữ: {e}")
        return False

    # ⭐ PC: nhận diện popup chat đang mở/đóng
    # (PC client bấm nút 3 chấm khi popup đang mở sẽ đổi bố cục → cả chuỗi
    #  click sau đó lệch hết. Phải biết trạng thái trước khi thao tác.)
    def chat_popup_open(self):
        """True/False = popup chat đang mở/đóng; None = không rõ (LD/no frame)."""
        if not (self.adb_ctrl is None and self.hwnd):
            return None
        try:
            from pc_controller import controller_for_hwnd
            frame = controller_for_hwnd(self.hwnd).capture()
        except Exception:
            return None
        if frame is None:
            return None
        h, w = frame.shape[:2]
        sx, sy = w / 1280.0, h / 720.0

        def _mean(y0, y1, x0, x1):
            roi = frame[int(y0 * sy):int(y1 * sy), int(x0 * sx):int(x1 * sx)]
            if roi.size == 0:
                return (0.0, 0.0, 0.0)
            return tuple(float(v) for v in roi.reshape(-1, 3).mean(axis=0))

        # Thanh tab đỏ "Toàn bộ" của popup: BGR ~ (44,50,182)
        b, g, r = _mean(134, 160, 25, 200)
        if r > 130 and (r - g) > 80 and (r - b) > 80:
            return True
        # Nút "Gửi tin nhắn" màu cam: BGR ~ (98,155,199)
        b, g, r = _mean(505, 535, 335, 415)
        if r > 150 and (r - g) > 30:
            return True
        return False

    def ensure_chat_popup_closed(self, client_mode='LDPLAYER', emu_id=None,
                                 tries=2):
        """Đóng popup chat nếu đang mở để chuỗi click 3 chấm chạy đúng."""
        if client_mode != 'PC_OFFICIAL':
            return True
        for _ in range(max(1, tries)):
            state = self.chat_popup_open()
            if state is not True:
                return True
            logging.info("[PC] Popup chat đang mở — đóng lại trước khi thao tác")
            self._tap_at_720p(*COORD_BTN_CHAT_CLOSE_POPUP_CHAT_720,
                              client_mode, emu_id)
            time.sleep(0.8)
        return self.chat_popup_open() is not True

    # ⭐ v25.3: Ctrl+A/C helpers — dùng cho P2 chu kỳ 1
    def _adb_send_ctrl_combo(self, emu_id, keycode):
        """Gửi Ctrl+<keycode> qua ADB input keycombination (Android 7+)."""
        if not self.adb_ctrl:
            return False
        try:
            self.adb_ctrl.run_cmd([
                "-s", emu_id, "shell", "input", "keycombination",
                "113", str(keycode)   # 113 = KEYCODE_CTRL_LEFT
            ])
            return True
        except Exception as e:
            logging.debug(f"[ADB] Ctrl+{keycode} lỗi: {e}")
            return False

    def select_all_and_copy(self, emu_id, wait_after=1.0, retries=3):
        """
        Ctrl+A → Ctrl+C → đọc host clipboard.
        LDPlayer phải bật "Shared Clipboard" trong Settings.
        Trả về text đọc được hoặc None nếu fail.

        ⭐ FIX v28.x: Dùng acquire(timeout=30) thay vì with lock
        → 1 acc lag không làm treo 11 acc còn lại.
        """
        if not _clipboard_lock.acquire(timeout=30.0):
            logging.error(
                f"[Clipboard] ⏱️ {emu_id} chờ lock > 30s "
                f"(acc khác đang treo?) — bỏ qua")
            return None
        try:
            KEYCODE_A = 29
            KEYCODE_C = 31

            # ── PC_OFFICIAL: Ctrl+A/C bằng bàn phím thật (game đọc raw input,
            # message giả không mang được trạng thái Ctrl) ──
            pc_ctrl = None
            is_pc = (self.adb_ctrl is None) and bool(self.hwnd)
            if is_pc:
                try:
                    from pc_controller import controller_for_hwnd
                    pc_ctrl = controller_for_hwnd(self.hwnd)
                except Exception as e:
                    logging.warning(f"[PC] Không lấy được controller: {e}")
                    pc_ctrl = None
                    is_pc = False

            def _send_ctrl(key, real=False):
                """key: 'a' | 'c'."""
                if is_pc and pc_ctrl is not None:
                    vk = ord(key.upper())
                    # Unity theo dõi phím qua Raw Input → buộc phải dùng
                    # bàn phím thật (foreground ~0.3s, KHÔNG đụng chuột).
                    return bool(pc_ctrl.ctrl_combo_real(vk))
                return self._adb_send_ctrl_combo(
                    emu_id, KEYCODE_A if key == 'a' else KEYCODE_C)

            # 1. Chỉ clear HOST clipboard (không đụng Android)
            # → Nếu Ctrl+C fail, host vẫn rỗng → verify fail chính xác
            try:
                import pyperclip
                pyperclip.copy("")
            except Exception:
                pass

            if is_pc and pc_ctrl is not None:
                if self.chat_popup_open() is False:
                    logging.warning(
                        "[PC] Popup chat chưa mở — không có gì để Ctrl+C")
                    return None
                # Ctrl+C cần bàn phím THẬT (game đọc raw input) → phải đưa game
                # lên trước. Nhưng nếu người dùng đang ở app khác (alt-tab sang
                # Zalo/Qoder...) thì TUYỆT ĐỐI không cướp focus — bỏ qua copy,
                # để P2 đọc toạ độ HUD thay thế.
                try:
                    import win32gui, win32process
                    fg = win32gui.GetForegroundWindow()
                    fg_pid = win32process.GetWindowThreadProcessId(fg)[1]
                    ours = (fg == self.hwnd) or (fg_pid == os.getpid())
                except Exception:
                    ours = True
                if not ours:
                    logging.info(
                        "[PC] Tool đang ở sau app khác — bỏ qua Ctrl+C "
                        "(không cướp focus), chuyển sang đọc toạ độ HUD")
                    return None
                # Click vào ô chat = game tự bôi đen toàn bộ text trong ô
                # → không cần Ctrl+A, chỉ Ctrl+C.
                # Thứ tự QUAN TRỌNG: đưa game lên trước RỒI mới click, vì lúc
                # cửa sổ được kích hoạt lại ô nhập có thể bị bỏ chọn.
                pc_ctrl.ensure_foreground()
                time.sleep(0.20)
                pc_ctrl.click_720(*COORD_BTN_CHAT_INPUT_720)
                time.sleep(0.35)
                if not _send_ctrl('c'):
                    return None
            else:
                # 2. Ctrl+A chọn text ô chat (đã có @GOTO từ auto-fill)
                if not _send_ctrl('a'):
                    return None
                time.sleep(0.15)
                # 3. Ctrl+C copy ô chat
                if not _send_ctrl('c'):
                    return None

            if is_pc:
                # PC: clipboard là clipboard Windows thật — đọc ngay + retry
                for attempt in range(max(1, int(retries))):
                    time.sleep(0.25 if attempt == 0 else 0.35)
                    try:
                        import pyperclip
                        text = pyperclip.paste()
                    except ImportError:
                        logging.warning(
                            "[Clipboard] pyperclip chưa cài — pip install pyperclip")
                        return None
                    except Exception as e:
                        logging.debug(f"[Clipboard] Lỗi đọc: {e}")
                        text = ""
                    if text:
                        return str(text).strip()
                    logging.debug("[Clipboard] PC: rỗng — thử lại")
                    if pc_ctrl is not None:
                        # Click lại ô chat để bôi đen lại → Ctrl+C
                        pc_ctrl.click_720(*COORD_BTN_CHAT_INPUT_720)
                        time.sleep(0.20)
                        _send_ctrl('c')
                return None

            # 4. Chờ LDPlayer sync Android → Host
            # ⭐ Giãn delay khi nhiều acc (≥8) — tránh false fail do sync chậm
            try:
                _n_acc = 1
                from team_manager import get_current_emu
                # Đọc n_acc từ config nếu có
                _n_acc = getattr(self, '_running_acc_count', 1) or 1
            except Exception:
                _n_acc = 1
            _sync_extra = 0.2 if _n_acc <= 5 else (0.4 if _n_acc <= 7 else 0.6)
            time.sleep(wait_after + _sync_extra)

            # 5. Đọc host clipboard (retry 1 lần nếu rỗng)
            for _attempt in (1, 2):
                try:
                    text = pyperclip.paste()
                    if text:
                        return str(text).strip()
                    if _attempt == 1:
                        # Retry: Ctrl+A/C lại
                        logging.debug(
                            "[Clipboard] Lần 1 rỗng — retry Ctrl+A/C")
                        self._adb_send_ctrl_combo(emu_id, KEYCODE_A)
                        time.sleep(0.15)
                        self._adb_send_ctrl_combo(emu_id, KEYCODE_C)
                        time.sleep(wait_after + 0.3)
                except ImportError:
                    logging.warning(
                        "[Clipboard] pyperclip chưa cài — pip install pyperclip")
                    return None
                except Exception as e:
                    logging.debug(f"[Clipboard] Lỗi đọc: {e}")
            return None
        finally:
            _clipboard_lock.release()

    # ================================================================
    # PREPROCESS
    # ================================================================
    @staticmethod
    def _preprocess_name_v21(roi_bgr, upscale=6.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
            gray = clahe.apply(gray)
            gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            _, binary = cv2.threshold(
                gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
            binary = cv2.copyMakeBorder(binary, 20, 20, 20, 20,
                                        cv2.BORDER_CONSTANT, value=255)
            return binary
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_green_channel(roi_bgr, upscale=5.0, extra_threshold=None):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            green = roi_bgr[:, :, 1]
            green = cv2.resize(green, None, fx=upscale, fy=upscale,
                               interpolation=cv2.INTER_CUBIC)
            if extra_threshold is None:
                _, binary = cv2.threshold(green, 0, 255, cv2.THRESH_BINARY)
            else:
                _, binary = cv2.threshold(green, extra_threshold, 255,
                                           cv2.THRESH_BINARY)
            binary = cv2.bitwise_not(binary)
            binary = cv2.copyMakeBorder(binary, 20, 20, 20, 20,
                                        cv2.BORDER_CONSTANT, value=255)
            return binary
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_hsv_green(roi_bgr, upscale=5.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
            hue, sat, val = cv2.split(hsv)
            mask_green = cv2.inRange(hue, 35, 95)
            mask_green = cv2.bitwise_and(mask_green,
                                          (sat > 80).astype(np.uint8) * 255)
            mask_green = cv2.bitwise_and(mask_green,
                                          (val > 100).astype(np.uint8) * 255)
            out = cv2.bitwise_not(mask_green)
            out = cv2.resize(out, None, fx=upscale, fy=upscale,
                             interpolation=cv2.INTER_CUBIC)
            out = cv2.copyMakeBorder(out, 20, 20, 20, 20,
                                     cv2.BORDER_CONSTANT, value=255)
            return out
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_simple(roi_bgr, upscale=5.0, thresh=140):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_LANCZOS4)
            _, binary = cv2.threshold(gray, thresh, 255, cv2.THRESH_BINARY_INV)
            binary = cv2.copyMakeBorder(binary, 20, 20, 20, 20,
                                        cv2.BORDER_CONSTANT, value=255)
            return binary
        except Exception:
            return None

    @staticmethod
    def _preprocess_coord_gray_raw(roi_bgr, upscale=5.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            gray = cv2.bitwise_not(gray)
            gray = cv2.copyMakeBorder(gray, 20, 20, 20, 20,
                                      cv2.BORDER_CONSTANT, value=255)
            return gray
        except Exception:
            return None

    @staticmethod
    def _preprocess_yellow_clean(roi_bgr, upscale=5.0):
        """Variant 0: Mask vàng sạch + Morphology CLOSE."""
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array([12, 90, 120]),
                                np.array([40, 255, 255]))
            k = np.ones((2, 2), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k, iterations=1)
            inv = cv2.bitwise_not(mask)
            big = cv2.resize(inv, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                       cv2.BORDER_CONSTANT, value=255)
            return big
        except Exception:
            return None

    @staticmethod
    def _preprocess_yellow_loose(roi_bgr, upscale=5.0):
        """Variant 1: Mask vàng mở rộng — bắt chữ mờ."""
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array([10, 70, 100]),
                                np.array([45, 255, 255]))
            inv = cv2.bitwise_not(mask)
            big = cv2.resize(inv, None, fx=upscale, fy=upscale,
                              interpolation=cv2.INTER_CUBIC)
            big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                       cv2.BORDER_CONSTANT, value=255)
            return big
        except Exception:
            return None
    @staticmethod
    def _run_ocr(image_gray, langs, psm_list, oem_list, whitelist=None):
        """⭐ v26.x: Bọc Semaphore(2) chống đốt CPU khi 12 acc OCR đồng thời."""
        results = []
        if not OCR_AVAILABLE or not _TESSERACT_INFO['ok'] or image_gray is None:
            return results
        with _OCR_SEMAPHORE:
            for oem in oem_list:
                for lang in langs:
                    for psm in psm_list:
                        try:
                            base_cfg = f'--psm {psm} --oem {oem}'
                            if whitelist:
                                base_cfg += f' -c tessedit_char_whitelist={whitelist}'
                            t = pytesseract.image_to_string(
                                image_gray, lang=lang, config=base_cfg).strip()
                            if t:
                                results.append((lang, psm, oem, t))
                        except Exception:
                            pass
        return results

    @staticmethod
    def _crop_roi_720p(frame_bgr, roi_box):
        x1, y1, x2, y2 = roi_box
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return None
        return frame_bgr[y1:y2, x1:x2]

    # ================================================================
    # CHECK SKILL BAR
    # ================================================================
    def _has_skill_bar_expanded(self, frame_bgr):
        """
        ⭐ v23.43: Check skill bar mở bằng TEMPLATE MATCHING.
        - Icon skill tàng hình có trong ROI → skill bar MỞ
        - Không có → skill bar CHƯA MỞ (cần click expand)
        """
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return False

        # ── Resolve template ──
        tmpl_path = self._resolve_asset_path(TEMPLATE_PHASE3_SKILL_OPEN_PATH)
        if not os.path.exists(tmpl_path):
            logging.warning(
                f"[P3 Skill] ⚠️ Không có template: "
                f"{TEMPLATE_PHASE3_SKILL_OPEN_PATH} → "
                f"coi như skill bar CHƯA mở")
            return False

        # ── Cắt ROI ──
        x1, y1, x2, y2 = ROI_SKILL_BAR_CHECK_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return False
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return False

        # ── Match template trên ROI ──
        try:
            gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            score, center = self._match_icon(
                gray_roi, tmpl_path, PHASE_3_SKILL_MATCH_SCALES)
        except Exception as e:
            logging.warning(f"[P3 Skill] Lỗi match: {e}")
            return False

        is_open = score >= PHASE_3_SKILL_MATCH_THRESHOLD
        # ⭐ v24.12: Hạ xuống DEBUG — tránh spam khi P3 retry vô hạn
        logging.debug(
            f"[P3 Skill] score={score:.3f} "
            f"(cần>{PHASE_3_SKILL_MATCH_THRESHOLD}) "
            f"@center={center} → {'MỞ' if is_open else 'ĐÓNG'}")

        return is_open

    # ================================================================
    # PHASE 5
    # ================================================================
    @staticmethod
    def _patch_analysis(frame_bgr, cx, cy, radius=PHASE_5_PATCH_RADIUS):
        result = {'avg_bgr': [0, 0, 0], 'avg_hsv': [0, 0, 0],
                  'green_hsv': 0.0, 'red_hsv': 0.0,
                  'green_dom': 0.0, 'red_dom': 0.0,
                  'green_avg': False, 'red_avg': False, 'patch': None}
        if frame_bgr is None or not isinstance(frame_bgr, np.ndarray):
            return result
        h, w = frame_bgr.shape[:2]
        y1 = max(0, cy - radius); y2 = min(h, cy + radius + 1)
        x1 = max(0, cx - radius); x2 = min(w, cx + radius + 1)
        if x2 <= x1 or y2 <= y1:
            return result
        patch = frame_bgr[y1:y2, x1:x2]
        if patch.size == 0:
            return result
        result['patch'] = patch.copy()
        result['avg_bgr'] = patch.mean(axis=(0, 1)).astype(int).tolist()
        hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
        hh, ss, vv = cv2.split(hsv)
        g_hsv = ((hh >= PHASE_5_GREEN_HSV_LOW[0]) & (hh <= PHASE_5_GREEN_HSV_HIGH[0])
                 & (ss >= PHASE_5_GREEN_HSV_LOW[1]) & (ss <= PHASE_5_GREEN_HSV_HIGH[1])
                 & (vv >= PHASE_5_GREEN_HSV_LOW[2]) & (vv <= PHASE_5_GREEN_HSV_HIGH[2]))
        r_hsv = (((hh >= PHASE_5_RED_HSV_LOW_1[0]) & (hh <= PHASE_5_RED_HSV_HIGH_1[0]))
                 | ((hh >= PHASE_5_RED_HSV_LOW_2[0]) & (hh <= PHASE_5_RED_HSV_HIGH_2[0])))
        r_hsv = (r_hsv & (ss >= PHASE_5_RED_HSV_LOW_1[1])
                 & (vv >= PHASE_5_RED_HSV_LOW_1[2]))
        total = patch.shape[0] * patch.shape[1]
        result['green_hsv'] = float(g_hsv.sum()) / total
        result['red_hsv'] = float(r_hsv.sum()) / total
        b = patch[:, :, 0].astype(np.int16)
        g = patch[:, :, 1].astype(np.int16)
        r = patch[:, :, 2].astype(np.int16)
        g_dom = ((g > r + PHASE_5_GREEN_DOM_DIFF) & (g > b + PHASE_5_GREEN_DOM_DIFF)
                 & (g > PHASE_5_GREEN_DOM_G_MIN))
        r_dom = ((r > g + PHASE_5_RED_DOM_DIFF) & (r > b + PHASE_5_RED_DOM_DIFF)
                 & (r > PHASE_5_RED_DOM_R_MIN))
        result['green_dom'] = float(g_dom.sum()) / total
        result['red_dom'] = float(r_dom.sum()) / total
        avg_h, avg_s, avg_v = hsv.mean(axis=(0, 1)).tolist()
        result['avg_hsv'] = [int(avg_h), int(avg_s), int(avg_v)]
        avg_b, avg_g, avg_r = result['avg_bgr']
        if 25 <= avg_h <= 110 and avg_g > avg_r + PHASE_5_GREEN_DOM_DIFF:
            result['green_avg'] = True
        if (avg_h <= 18 or avg_h >= 155) and avg_r > avg_g + PHASE_5_RED_DOM_DIFF:
            result['red_avg'] = True
        return result

    def detect_phase_5_popup(self, frame_bgr):
        """
        ⭐ v23.15: Detect popup "Chú ý" bằng TEMPLATE MATCHING (3 template).
        THỨ TỰ CHECK:
          1. Title "Chú ý" phải khớp trước (tránh nhầm "Thông báo", "Xa Truyền Chí"...)
          2. Nút Xác nhận (xanh) + Nút Hủy bỏ (đỏ) phải khớp
          3. Cả 3 khớp → detected = True

        Fallback sang patch màu nếu thiếu bất kỳ file template nào.
        """
        result = {'detected': False, 'green_ratio': 0.0, 'red_ratio': 0.0,
                  'green_ok': False, 'red_ok': False,
                  'title_ok': False, 'title_score': 0.0,
                  'green_info': None, 'red_info': None, 'title_info': None}
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ── Resolve đường dẫn 3 template ──
        confirm_tmpl = self._resolve_asset_path(TEMPLATE_PHASE5_CONFIRM_PATH)
        cancel_tmpl  = self._resolve_asset_path(TEMPLATE_PHASE5_CANCEL_PATH)
        title_tmpl   = self._resolve_asset_path(TEMPLATE_PHASE5_TITLE_PATH)

        has_confirm = os.path.exists(confirm_tmpl)
        has_cancel  = os.path.exists(cancel_tmpl)
        has_title   = os.path.exists(title_tmpl)

        # ── Fallback nếu thiếu template ──
        if not (has_confirm and has_cancel):
            logging.warning(
                "[P5 Detect] ⚠️ Thiếu template nút → fallback patch màu.\n"
                f"  confirm: {'✓' if has_confirm else '✗'} ({TEMPLATE_PHASE5_CONFIRM_PATH})\n"
                f"  cancel : {'✓' if has_cancel  else '✗'} ({TEMPLATE_PHASE5_CANCEL_PATH})")
            return self._detect_phase_5_patch_fallback(frame_bgr, result)

        # ⭐ CẮT ROI TRƯỚC KHI XỬ LÝ ĐỂ TỐI ƯU CPU
        x1, y1, x2, y2 = ROI_PHASE_5_POPUP_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return result
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result
        ox, oy = x1, y1

        gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        # ── BƯỚC 1: Match TITLE trước (nếu có file template title) ──
        if has_title:
            s_title, c_title = self._match_icon(
                gray_roi, title_tmpl, PHASE_5_MATCH_SCALES)
            result['title_score'] = float(s_title)
            result['title_ok'] = s_title >= PHASE_5_TITLE_THRESHOLD
            
            # Cộng offset để trả về tọa độ tuyệt đối trên frame gốc
            if c_title:
                c_title = (c_title[0] + ox, c_title[1] + oy)
            result['title_info'] = {'score': s_title, 'center': c_title}

            # ⭐ Nếu title KHÔNG match "Chú ý" → skip toàn bộ
            if not result['title_ok']:
                logging.warning(
                    f"[P5 Debug] ✗ Title không match "
                    f"({s_title:.3f} < {PHASE_5_TITLE_THRESHOLD}) "
                    f"@center={c_title} → skip")
                return result
        else:
            logging.error(
                "[P5 Debug] ❌ KHÔNG TÌM THẤY file template title 'Chú ý'.\n"
                f"  Đường dẫn cần tìm: {TEMPLATE_PHASE5_TITLE_PATH}")
            return result

        # ── BƯỚC 2: Match 2 nút (title đã match hoặc không có title) ──
        s_confirm, c_confirm = self._match_icon(
            gray_roi, confirm_tmpl, PHASE_5_MATCH_SCALES)
        s_cancel, c_cancel = self._match_icon(
            gray_roi, cancel_tmpl, PHASE_5_MATCH_SCALES)

        # Cộng offset cho tâm 2 nút
        if c_confirm:
            c_confirm = (c_confirm[0] + ox, c_confirm[1] + oy)
        if c_cancel:
            c_cancel = (c_cancel[0] + ox, c_cancel[1] + oy)

        result['green_ratio'] = float(s_confirm)
        result['red_ratio']   = float(s_cancel)
        result['green_ok'] = s_confirm >= PHASE_5_MATCH_THRESHOLD
        result['red_ok']   = s_cancel  >= PHASE_5_MATCH_THRESHOLD
        result['green_info'] = {'score': s_confirm, 'center': c_confirm}
        result['red_info']   = {'score': s_cancel,  'center': c_cancel}

        # ── BƯỚC 3: Kết luận ──
        result['detected'] = (result['green_ok'] and result['red_ok'])

        # ⭐ Log INFO (không phải DEBUG) để user thấy trên tool
        if result['detected']:
            logging.warning(
                f"[P5 Detect] DETECTED ✓ "
                f"title={result['title_score']:.3f} "
                f"confirm={s_confirm:.3f} cancel={s_cancel:.3f}")
        else:
            logging.debug(
                f"[P5 Detect] skip "
                f"title={result['title_score']:.3f} "
                f"confirm={s_confirm:.3f} cancel={s_cancel:.3f}")

        # ⭐ Save debug ảnh khi không detect để user kiểm tra
        if PHASE_5_SAVE_DEBUG_MATCH and not result['detected']:
            try:
                # Vẽ vị trí match lên frame để so sánh
                debug_frame = frame_bgr.copy()
                if c_confirm:
                    cv2.circle(debug_frame, c_confirm, 30, (0, 255, 0), 3)
                if c_cancel:
                    cv2.circle(debug_frame, c_cancel, 30, (0, 0, 255), 3)
                if result.get('title_info', {}).get('center'):
                    cv2.circle(debug_frame,
                               result['title_info']['center'], 30,
                               (0, 255, 255), 3)
                # ⭐ v27.x: Thêm emu_id vào tên file để không đè nhau
                _eid = get_current_emu() or "unknown"
                _sfx = _eid.replace("emulator-", "").replace(":", "_")
                self._save_debug_image(f"debug_phase5_detect_{_sfx}.png", debug_frame)
            except Exception:
                pass

        return result

    def detect_disconnect_popup(self, frame_bgr):
        """
        Detect popup "Mất kết nối máy chủ".
        - Template matching đa scale (12 mức 0.75 → 1.30)
        - Log 3 mức: DEBUG (bình thường) / WARNING (gần đạt) / WARNING (detected)
        - Fallback HSV khi template gần đạt nhưng chưa qua ngưỡng
        """
        result = {
            'detected': False,
            'score': 0.0,
            'method': None,
            'near_threshold': False,
        }
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        tmpl_path = self._resolve_asset_path(TEMPLATE_DISCONNECT_PATH)
        if not os.path.exists(tmpl_path):
            logging.debug("[Disconnect] ⚠️ Không có template popup mất kết nối.")
            return result

        x1, y1, x2, y2 = ROI_DISCONNECT_POPUP_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result

        score = 0.0
        try:
            # ⭐ Đã crop ROI ở trên, chỉ cần chuyển xám ROI
            gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            # ⭐ v27.x: Thêm emu_id vào tên file để không đè nhau
            _eid = get_current_emu() or "unknown"
            _sfx = _eid.replace("emulator-", "").replace(":", "_")
            self._save_debug_image(f"debug_disconnect_roi_{_sfx}.png", roi)

            # ⭐ MỞ RỘNG SCALE: 0.75 → 1.30 (12 bước)
            scales = tuple(np.linspace(0.75, 1.30, 12))
            score, center = self._match_icon(gray_roi, tmpl_path, scales)
            result['score'] = score
            # Lưu ý: Hàm này hiện tại không dùng center để click (đã có tọa độ fix cứng), 
            # nhưng nếu cần thì đã sẵn sàng để cộng offset: 
            # if center: center = (center[0] + ox, center[1] + oy)

            if score >= DISCONNECT_MATCH_THRESHOLD:
                result['detected'] = True
                result['method'] = 'template'
                self._save_debug_image(
                    "debug_disconnect_detect_success.png", frame_bgr)
                logging.warning(
                    f"[Disconnect] 🎯 DETECTED (Score: {score:.3f} "
                    f">= {DISCONNECT_MATCH_THRESHOLD})")
            elif score >= 0.55:
                result['near_threshold'] = True
                self._save_debug_image(
                    "debug_disconnect_near_threshold.png", frame_bgr)
                logging.warning(
                    f"[Disconnect] ⚠️ GẦN ĐẠT: {score:.3f} "
                    f"< {DISCONNECT_MATCH_THRESHOLD} — kiểm tra template!")
            else:
                logging.debug(
                    f"[Disconnect] Đang quét... Score: {score:.3f}")

        except Exception as e:
            logging.error(f"[Disconnect] ❌ LỖI so khớp: {e}")

        # ⭐ FIX LỖI NHẦM LẪN: Bỏ hoàn toàn Fallback HSV vì nó nhận nhầm "Chú ý" thành "Mất kết nối".
        # Chỉ tin tưởng vào Template Matching (Ảnh mẫu).
        # (Nếu bạn muốn chắc chắn hơn, hãy chụp lại ảnh popup mất kết nối thật nét và lưu vào assets/disconnect_popup.png)
        pass 

        return result

    def _check_disconnect_by_hsv(self, frame_bgr):
        """
        Fallback — xác nhận popup bằng 2 dấu hiệu HSV:
        1. Nút Xác nhận tại (569, 447) phải có màu xanh/đỏ/xanh dương
        2. Có box trắng lớn (nội dung popup) trong ROI — tỷ lệ > 20%
        """
        if frame_bgr is None:
            return False

        cx, cy = COORD_DISCONNECT_CONFIRM_720
        info = self._patch_analysis(frame_bgr, cx, cy, radius=22)
        avg_b, avg_g, avg_r = info['avg_bgr']

        is_btn_green = (avg_g > avg_r + 20
                        and avg_g > avg_b + 20
                        and avg_g > 80)
        is_btn_blue = (avg_b > avg_r + 20
                       and avg_b > 80
                       and avg_g > 60)
        is_btn_red = (avg_r > avg_g + 20
                      and avg_r > avg_b + 20
                      and avg_r > 100)

        if not (is_btn_green or is_btn_blue or is_btn_red):
            logging.debug(
                f"[Disconnect-HSV] ✗ Nút Xác nhận không khớp "
                f"(BGR={info['avg_bgr']})")
            return False

        x1, y1, x2, y2 = ROI_DISCONNECT_POPUP_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return False

        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        _, s, v = cv2.split(hsv)
        white_mask = ((v > 200) & (s < 40)).astype(np.uint8) * 255
        total = roi.shape[0] * roi.shape[1]
        white_ratio = (np.count_nonzero(white_mask) / total
                       if total > 0 else 0.0)

        if white_ratio < 0.20:
            logging.debug(
                f"[Disconnect-HSV] ✗ Box trắng quá nhỏ "
                f"({white_ratio:.2f} < 0.20)")
            return False

        logging.debug(
            f"[Disconnect-HSV] ✓ PASS — "
            f"btn_color OK, white_ratio={white_ratio:.2f}")
        return True

    def _detect_phase_5_patch_fallback(self, frame_bgr, result):
        """Fallback: detect bằng 2 patch màu (giống bản cũ)."""
        gx, gy = COORD_PHASE_5_CONFIRM_720
        rx, ry = COORD_PHASE_5_CANCEL_720
        g_info = self._patch_analysis(frame_bgr, gx, gy)
        r_info = self._patch_analysis(frame_bgr, rx, ry)
        result['green_info'] = g_info
        result['red_info'] = r_info
        g_ratio = max(g_info['green_hsv'], g_info['green_dom'])
        r_ratio = max(r_info['red_hsv'], r_info['red_dom'])
        if g_info['green_avg'] and g_ratio < PHASE_5_MIN_COLOR_RATIO:
            g_ratio = PHASE_5_MIN_COLOR_RATIO + 0.01
        if r_info['red_avg'] and r_ratio < PHASE_5_MIN_COLOR_RATIO:
            r_ratio = PHASE_5_MIN_COLOR_RATIO + 0.01
        result['green_ratio'] = g_ratio
        result['red_ratio'] = r_ratio
        result['green_ok'] = g_ratio >= PHASE_5_MIN_COLOR_RATIO
        result['red_ok'] = r_ratio >= PHASE_5_MIN_COLOR_RATIO
        result['detected'] = result['green_ok'] and result['red_ok']
        logging.debug(f"[P5 Detect-Patch] g={g_ratio:.2f} r={r_ratio:.2f} "
                        f"detected={result['detected']}")
        return result

    def handle_phase_5_once(self, client_mode='LDPLAYER', emu_id=None,
                                frame_bgr=None):
        if frame_bgr is None and self.adb_ctrl and emu_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception as e:
                logging.warning(f"[P5] Lỗi chụp: {e}")
        info = self.detect_phase_5_popup(frame_bgr)
        if info['detected']:
            # ⭐ v23.14: Nếu template matching thành công → click tâm nút Xác nhận
            g_info = info.get('green_info') or {}
            center = g_info.get('center') if isinstance(g_info, dict) else None
            if center and isinstance(center, tuple):
                cx, cy = center
            else:
                cx, cy = COORD_PHASE_5_CONFIRM_720
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            info['clicked'] = True
            info['click_coord'] = (cx, cy)
        else:
            info['clicked'] = False
            info['click_coord'] = None
        return info

    # ================================================================
    # PHASE 6
    # ================================================================
    @staticmethod
    def _phase6_title_red_ratio(patch_bgr):
        if patch_bgr is None or patch_bgr.size == 0:
            return 0.0
        hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
        m1 = cv2.inRange(hsv, PHASE_6_TITLE_RED_LOW_1, PHASE_6_TITLE_RED_HIGH_1)
        m2 = cv2.inRange(hsv, PHASE_6_TITLE_RED_LOW_2, PHASE_6_TITLE_RED_HIGH_2)
        mask = cv2.bitwise_or(m1, m2)
        total = patch_bgr.shape[0] * patch_bgr.shape[1]
        return float(np.count_nonzero(mask)) / total if total > 0 else 0.0

    @staticmethod
    def _phase6_btn_yellow_ratio(patch_bgr):
        if patch_bgr is None or patch_bgr.size == 0:
            return 0.0
        hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, PHASE_6_BTN_YELLOW_LOW, PHASE_6_BTN_YELLOW_HIGH)
        total = patch_bgr.shape[0] * patch_bgr.shape[1]
        return float(np.count_nonzero(mask)) / total if total > 0 else 0.0

    def detect_phase_6_popup(self, frame_bgr):
        """
        ⭐ v23.40: Detect popup "Trọng thương" bằng TEMPLATE MATCHING (2 template).
        - Title "Trọng thương" phải khớp
        - Popup full phải khớp
        - Cả 2 khớp → detected = True

        Fallback patch màu (đỏ + vàng) nếu thiếu file template.
        """
        result = {'detected': False,
                  'title_ok': False, 'title_score': 0.0,
                  'popup_ok': False, 'popup_score': 0.0,
                  'title_info': None, 'popup_info': None,
                  # Fallback fields (giữ để không phá code cũ)
                  'title_red_ratio': 0.0, 'button_yellow_ratio': 0.0,
                  'button_ok': False, 'title_patch': None, 'button_patch': None}
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ── Resolve đường dẫn 2 template ──
        title_tmpl = self._resolve_asset_path(TEMPLATE_PHASE6_TITLE_PATH)
        popup_tmpl = self._resolve_asset_path(TEMPLATE_PHASE6_POPUP_PATH)
        has_title = os.path.exists(title_tmpl)
        has_popup = os.path.exists(popup_tmpl)

        # ── Fallback nếu thiếu template ──
        if not (has_title and has_popup):
            logging.warning(
                "[P6 Detect] ⚠️ Thiếu template → fallback patch màu.\n"
                f"  title: {'✓' if has_title else '✗'} ({TEMPLATE_PHASE6_TITLE_PATH})\n"
                f"  popup: {'✓' if has_popup else '✗'} ({TEMPLATE_PHASE6_POPUP_PATH})")
            return self._detect_phase_6_patch_fallback(frame_bgr, result)

        # ⭐ CẮT ROI TRƯỚC KHI XỬ LÝ ĐỂ TỐI ƯU CPU
        x1, y1, x2, y2 = ROI_PHASE_6_POPUP_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return result
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result
        ox, oy = x1, y1

        gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        # ── BƯỚC 1: Match TITLE ──
        s_title, c_title = self._match_icon(
            gray_roi, title_tmpl, PHASE_6_MATCH_SCALES)
        result['title_score'] = float(s_title)
        result['title_ok'] = s_title >= PHASE_6_TITLE_THRESHOLD
        
        if c_title:
            c_title = (c_title[0] + ox, c_title[1] + oy)
        result['title_info'] = {'score': s_title, 'center': c_title}

        # ── BƯỚC 2: Match POPUP FULL ──
        s_popup, c_popup = self._match_icon(
            gray_roi, popup_tmpl, PHASE_6_MATCH_SCALES)
        result['popup_score'] = float(s_popup)
        result['popup_ok'] = s_popup >= PHASE_6_MATCH_THRESHOLD
        
        if c_popup:
            c_popup = (c_popup[0] + ox, c_popup[1] + oy)
        result['popup_info'] = {'score': s_popup, 'center': c_popup}

        # ── BƯỚC 3: Kết luận ──
        result['detected'] = (result['title_ok'] and result['popup_ok'])

        if result['detected']:
            logging.warning(
                f"[P6 Detect] DETECTED ✓ "
                f"title={s_title:.3f} popup={s_popup:.3f}")
        else:
            logging.debug(
                f"[P6 Detect] skip "
                f"title={s_title:.3f} popup={s_popup:.3f}")

        # ⭐ Save debug ảnh khi không detect
        if PHASE_6_SAVE_DEBUG_MATCH and not result['detected']:
            try:
                debug_frame = frame_bgr.copy()
                if c_title:
                    cv2.circle(debug_frame, c_title, 30, (0, 255, 255), 3)
                if c_popup:
                    cv2.circle(debug_frame, c_popup, 30, (0, 255, 0), 3)
                # ⭐ v27.x: Thêm emu_id vào tên file để không đè nhau
                _eid = get_current_emu() or "unknown"
                _sfx = _eid.replace("emulator-", "").replace(":", "_")
                self._save_debug_image(f"debug_phase6_detect_{_sfx}.png", debug_frame)
            except Exception:
                pass

        return result

    def _detect_phase_6_patch_fallback(self, frame_bgr, result):
        """Fallback: patch màu đỏ + vàng (giống bản cũ)."""
        tx, ty = COORD_PHASE_6_TITLE_720
        bx, by = COORD_PHASE_6_BTN_OPEN_CHAT_720
        t_info = self._patch_analysis(frame_bgr, tx, ty,
                                       radius=PHASE_6_PATCH_RADIUS)
        if t_info.get('patch') is not None:
            result['title_patch'] = t_info['patch']
            tr = self._phase6_title_red_ratio(t_info['patch'])
            result['title_red_ratio'] = tr
            result['title_ok'] = tr >= PHASE_6_MIN_TITLE_RED
        b_info = self._patch_analysis(frame_bgr, bx, by,
                                       radius=PHASE_6_PATCH_RADIUS)
        if b_info.get('patch') is not None:
            result['button_patch'] = b_info['patch']
            by_r = self._phase6_btn_yellow_ratio(b_info['patch'])
            result['button_yellow_ratio'] = by_r
            result['button_ok'] = by_r >= PHASE_6_MIN_BTN_YELLOW
        result['detected'] = result['title_ok'] and result['button_ok']
        logging.debug(f"[P6 Detect-Patch-Fallback] detected={result['detected']}")
        return result

    def handle_phase_6_once(self, client_mode='LDPLAYER', emu_id=None,
                             frame_bgr=None, is_paused_callback=None,
                             stop_after_revive=False,
                             skip_hijack_mgmt=False):
        if frame_bgr is None and self.adb_ctrl and emu_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception as e:
                logging.warning(f"[P6] Lỗi chụp: {e}")
        info = self.detect_phase_6_popup(frame_bgr)
        if PHASE_6_SAVE_PATCH_DEBUG:
            try:
                # ⭐ v27.x: Thêm emu_id vào tên file để không đè nhau
                _eid = get_current_emu() or "unknown"
                _sfx = _eid.replace("emulator-", "").replace(":", "_")
                if info.get('title_patch') is not None:
                    self._save_debug_image(f"debug_phase6_title_patch_{_sfx}.png",
                                            info['title_patch'])
                if info.get('button_patch') is not None:
                    self._save_debug_image(f"debug_phase6_button_patch_{_sfx}.png",
                                            info['button_patch'])
            except Exception:
                pass
        if not info['detected']:
            info['executed'] = False
            info['click_coord'] = None
            return info

        # ⭐ v25.3: Chọn flow dựa trên train_spot_text
        train_spot = get_train_spot(emu_id) or ""
        has_spot = bool(train_spot)
        if has_spot:
            logging.warning(
                f"[P6] 🚨 TRỌNG THƯƠNG (CÓ train_spot='{train_spot}') "
                f"→ flow 14 bước")
            steps = PHASE_6_STEPS_WITH_TRAIN
            check_after_step = 11   # NPC hồi sinh ở bước 11 (flow 14)
        else:
            logging.warning(
                "[P6] 🚨 TRỌNG THƯƠNG (CHƯA có train_spot) "
                "→ flow 13 bước")
            steps = PHASE_6_STEPS
            check_after_step = 10   # NPC hồi sinh ở bước 10 (flow 13)

        # ⭐ v23.35: Set hijack → main thread thoát phase hiện tại
        # ⭐ NEW: skip_hijack_mgmt=True → main thread đã xử lý hijack, không set lại
        if not skip_hijack_mgmt:
            set_hijack(emu_id)
        try:
            logging.warning(f"[P6] Chạy {len(steps)} bước hồi sinh...")
            for idx, step_tuple in enumerate(steps, start=1):
                if is_global_stop():
                    break
                    
                # ⭐ FIX: Ngắt P6 ngay lập tức nếu bị Pause
                if is_paused_callback and is_paused_callback():
                    logging.warning(f"[P6] ⏸️ Bị TẠM DỪNG tại bước {idx}. Ngắt P6!")
                    return info # Trả về kết quả sớm, clear_hijack sẽ được gọi ở finally

                action = step_tuple[0]
                cx = step_tuple[1]
                cy = step_tuple[2]
                delay = step_tuple[3]
                text = step_tuple[4] if len(step_tuple) > 4 else None

                if action == "click":
                    self._tap_at_720p(cx, cy, client_mode, emu_id,
                                       ignore_hijack=True)
                elif action == "paste":
                    # Click + type (dùng cho flow 13 bước)
                    self._tap_at_720p(cx, cy, client_mode, emu_id,
                                       ignore_hijack=True)
                    if delay > 0:
                        self._sleep_p6_only(0.3)
                    if text:
                        if text == "{TRAIN_SPOT}":
                            text = train_spot
                        if text:
                            self._type_text(text, client_mode, emu_id)
                elif action == "type":
                    # CHỈ type (không click) — dùng cho flow 14 bước
                    if text:
                        if text == "{TRAIN_SPOT}":
                            text = train_spot
                        if text:
                            self._type_text(text, client_mode, emu_id)

                if delay > 0:
                    self._sleep_p6_only(delay)
                elif idx == len(steps):
                    # ⭐ BƯỚC CUỐI: Chạy bộ về bãi -> Dùng Stuck Detection
                    logging.info(f"[P6] 🏃 Bước {idx} (Chạy bộ) — Chờ 5s cho nhân vật bắt đầu chạy...")
                    self._sleep_p6_only(5.0) # ⭐ FIX: Phải chờ 5s trước khi quét tọa độ
                    
                    logging.info(f"[P6] 🏃 Bắt đầu quét Stuck Detection (threshold=3, interval=4s)...")
                    self.wait_for_arrival_stuck_only(
                        emulator_id=emu_id, poll_interval=4.0, event_pump=None,
                        target_location=None, click_rescue_coord=(632, 700),
                        stuck_threshold=2, max_wait=None, check_daily_rescue=False,
                        ignore_hijack=True, client_mode=client_mode) # ⭐ FIX: Bỏ qua cờ hijack do chính P6 set, để chạy quét thật

                # ⭐ v23.56 + v25.3: Detect UI state sau bước NPC hồi sinh
                if idx == check_after_step:
                    try:
                        logging.info(f"[P6] [B{idx}.5] Detect UI state...")
                        frame_check = None
                        if self.adb_ctrl and emu_id:
                            try:
                                frame_check = self.adb_ctrl.screencap(emu_id)
                            except Exception:
                                pass

                        ui_info = self.detect_ui_state_details(frame_check) \
                            if frame_check is not None else {"state": "UNKNOWN"}
                        ui_state = ui_info.get("state", "UNKNOWN")
                        logging.info(f"[P6] [B{idx}.5] UI state = {ui_state}")

                        if ui_state == "IN_INVENTORY":
                            ix, iy = COORD_INVENTORY_ACTION_720
                            logging.info(
                                f"[P6] [B{idx}.5] IN_INVENTORY → "
                                f"click ({ix}, {iy}) đóng túi đồ")
                            self._tap_at_720p(ix, iy, client_mode, emu_id,
                                               ignore_hijack=True)
                        elif ui_state == "IN_SKILL_AREA":
                            logging.info(
                                f"[P6] [B{idx}.5] IN_SKILL_AREA → không làm gì")
                        else:
                            logging.info(
                                f"[P6] [B{idx}.5] {ui_state} → không làm gì")

                        logging.info(f"[P6] [B{idx}.5] Chờ 3s...")
                        self._sleep_p6_only(3.0)
                    except Exception as e:
                        logging.warning(f"[P6] [B{idx}.5] Lỗi: {e}")

                    # ⭐ Stop sau revive: nhân vật VẪN đứng ở Địa Phủ →
                    # PC phải lên ngựa + bấm link toạ độ trong chat để tự
                    # chạy về Đại Lý, rồi mới giao lại cho P4 bán đồ.
                    if stop_after_revive:
                        arr_status = None
                        if client_mode == 'PC_OFFICIAL':
                            arr_status = self._pc_p6_mount_and_goto_daily(
                                client_mode, emu_id)
                        logging.warning(
                            f"[P6] 🛑 Stop after revive (bước {idx}/{len(steps)}) — "
                            f"đã hồi sinh"
                            + (f", poll stuck={arr_status}" if arr_status else "")
                            + ", chờ P4 sell + heal + return")
                        if arr_status == 'STOPPED':
                            return info
                        break

            logging.info("[P6] Chờ 4s sau hồi sinh...")
            self._sleep_p6_only(4.0)

            info['executed'] = True
            info['click_coord'] = COORD_PHASE_6_BTN_OPEN_CHAT_720
            info['flow_used'] = 'WITH_TRAIN' if has_spot else 'NO_TRAIN'
            logging.warning(
                f"[P6] ✅ Xong Phase 6 ({len(steps)} bước) + 4s — clear hijack.")
        finally:
            if not skip_hijack_mgmt:
                clear_hijack(emu_id)
        return info

    # ⭐ PC: hồi sinh xong vẫn ở Địa Phủ → lên ngựa + bấm link toạ độ
    # trong chat để tự chạy về Đại Lý trước khi P4 bán đồ.
    def _pc_p6_mount_and_goto_daily(self, client_mode, emu_id):
        frame = self._pc_p6_screencap(emu_id)
        if frame is not None and self._pc_p6_mount_visible(frame):
            mx, my = COORD_PC_P6_MOUNT_720
            logging.warning(f"[P6] 🐎 Lên ngựa tại ({mx}, {my})")
            self._tap_at_720p(mx, my, client_mode, emu_id, ignore_hijack=True)
            self._sleep_p6_only(1.5)
        else:
            logging.warning(
                "[P6] 🐎 Không thấy nút Ngựa (UI đang ở chế độ khác) — "
                "bỏ qua, link chat tự cho nhân vật lên ngựa")

        cx, cy = PC_P6_CHAT_LINK_FALLBACK_720
        frame = self._pc_p6_screencap(emu_id)
        found = self._pc_p6_find_daily_chat_link(frame) if frame is not None else None
        if found is not None:
            cx, cy = found
        else:
            logging.warning("[P6] ⚠️ OCR không thấy link Đại Lý — bấm dòng mới nhất")

        logging.warning(f"[P6] 🖱️ Bấm link Đại Lý trong chat ({cx}, {cy})")
        self._tap_at_720p(cx, cy, client_mode, emu_id, ignore_hijack=True)

        # ⭐ Stuck Detection: chờ tới khi toạ độ đứng yên 2 lần liên tiếp
        # (stuck=2) = đã tới nơi, rồi mới cho P4 bắt đầu bán hàng.
        self._sleep_p6_only(5.0)
        logging.warning("[P6] 🏃 Poll Stuck Detection (threshold=2) chờ tới nơi...")
        arr = self.wait_for_arrival_stuck_only(
            emulator_id=emu_id, poll_interval=3.0, event_pump=None,
            target_location=None, click_rescue_coord=(cx, cy),
            stuck_threshold=2, max_wait=150.0,
            check_daily_rescue=False, ignore_hijack=True,
            client_mode=client_mode, require_map_norm='DAILY')
        status = arr.get('status')
        stuck = arr.get('stuck_count', 0)
        cur = arr.get('last_current_location') or {}
        if status == 'ARRIVED':
            logging.warning(
                f"[P6] ✅ Đứng yên {stuck} lần tại "
                f"'{cur.get('map_name') or '?'}' "
                f"({cur.get('x')},{cur.get('y')}) → sang P4 bán")
        elif status == 'STOPPED':
            logging.warning("[P6] ⏹️ Dừng theo yêu cầu khi đang chờ tới nơi")
        else:
            logging.warning(
                f"[P6] ⚠️ Poll Stuck {status} (stuck={stuck}) — "
                "P4 sẽ chờ thêm trước khi bán")
        return status

    def _pc_p6_screencap(self, emu_id):
        if not (self.adb_ctrl and emu_id):
            return None
        try:
            return self.adb_ctrl.screencap(emu_id, force_refresh=True)
        except Exception:
            return None

    def _pc_p6_mount_visible(self, frame_bgr):
        """Nút Ngựa chỉ tồn tại ở chế độ skill bar mở rộng — dò quầng vàng."""
        roi = self._crop_roi_720p(self._normalize_to_720p(frame_bgr),
                                  PC_P6_MOUNT_ROI_720)
        if roi is None or roi.size == 0:
            return False
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([15, 80, 140]),
                           np.array([40, 255, 255]))
        return (mask.mean() / 255.0) >= PC_P6_MOUNT_GOLD_MIN

    def _pc_p6_find_daily_chat_link(self, frame_bgr):
        """Dò 3 dòng chat (dưới → trên) tìm link "Đại Lý (x, y)" → trả toạ độ bấm."""
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        for roi_box in PC_P6_CHAT_LINE_ROIS:
            x1, y1, x2, y2 = roi_box
            roi = self._crop_roi_720p(frame_bgr, roi_box)
            if roi is None or roi.size == 0:
                continue
            try:
                gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
                big = cv2.resize(gray, None, fx=4.0, fy=4.0,
                                 interpolation=cv2.INTER_CUBIC)
                big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                         cv2.BORDER_CONSTANT, value=0)
                txt = pytesseract.image_to_string(
                    big, lang='vie', config='--psm 7 --oem 1').strip()
            except Exception:
                continue
            if not txt:
                continue
            loc = self._parse_location_from_text(txt)
            if not loc:
                continue
            if not (loc.get('map_norm') or '').startswith('DAIL'):
                continue

            # Bấm giữa dải chữ xanh của link: vị trí link lệch theo tên người gửi
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array([70, 60, 120]),
                               np.array([100, 255, 255]))
            ys, xs = np.nonzero(mask)
            if len(xs) >= 30:
                cx = x1 + (int(xs.min()) + int(xs.max())) // 2
                cy = y1 + (int(ys.min()) + int(ys.max())) // 2
            else:
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            logging.warning(
                f"[P6] 📍 Link chat '{loc.get('map_name')}' "
                f"({loc.get('x')}, {loc.get('y')}) → bấm ({cx}, {cy})")
            return cx, cy
        return None

    @staticmethod
    def _fix_name_ocr_errors(name: str) -> str:
        if not name:
            return name
        lower = name.lower()
        if lower.startswith('war') or lower.startswith('wor'):
            name = name.replace('rt', 'rl').replace('Rt', 'Rl').replace('RT', 'RL')
            if name.lower().endswith('rid'):
                name = name[:-3] + 'rld'
        return name
    
    @staticmethod
    def _fix_name_il_confusion(name: str) -> str:
        """
        ⭐ v24.68: Fix confusion I ↔ l trong tên nhân vật.
        - I đứng giữa chữ cái khác → đổi thành L
        - I ở đầu (IRON) hoặc cuối (ANI) → giữ nguyên
        
        VD: WARIORD → WARLORD, WARLORID → WARLORD
        """
        if not name or len(name) < 3:
            return name

        chars = list(name)
        # Chỉ xét ký tự ở giữa (bỏ đầu và cuối)
        for i in range(1, len(chars) - 1):
            if chars[i] == 'I':
                prev_ch = chars[i-1]
                next_ch = chars[i+1]
                # Chỉ đổi nếu trước/sau đều là chữ cái
                if prev_ch.isalpha() and next_ch.isalpha():
                    chars[i] = 'L'

        return ''.join(chars)

    def read_char_name(self, frame_bgr=None, emu_id=None):
        """
        ⭐ v24.71: Chạy 4 PSM × 2 lang + vote → tăng độ chính xác.
        Strip dấu sau OCR. VD: TôHiênY → TOHIENY
        ⭐ v26.x: Force refresh — tránh đọc nhầm tên acc khác từ cache frame
        (khi 12 acc chạy song song, cache 400ms có thể lẫn frame acc khác).
        """
        if frame_bgr is None and self.adb_ctrl and emu_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id, force_refresh=True)
            except Exception:
                pass
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return ""

        roi = self._crop_roi_720p(frame_bgr, ROI_CHAR_NAME_720)
        if roi is None or roi.size == 0:
            return ""

        # ══════════════════════════════════════════════════════
        # ⭐ FIX OCR: Tách chữ TRẮNG bằng HSV — ổn định hơn Otsu rất
        # nhiều trên nền cây/rương đồng phía sau tên nhân vật.
        # ══════════════════════════════════════════════════════
        hsv_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # Trắng = Saturation rất thấp, Value rất cao
        mask = cv2.inRange(hsv_roi, np.array([0, 0, 150]),
                           np.array([180, 110, 255]))
        inv = cv2.bitwise_not(mask)   # chữ đen, nền trắng cho Tesseract

        # Phóng to 8x rồi làm sạch + tăng tương phản
        big = cv2.resize(inv, None, fx=8.0, fy=8.0,
                         interpolation=cv2.INTER_CUBIC)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        big = cv2.morphologyEx(big, cv2.MORPH_OPEN, kernel)   # Xóa nhiễu
        big = cv2.GaussianBlur(big, (3, 3), 0)
        _, big = cv2.threshold(big, 150, 255, cv2.THRESH_BINARY)
        big = cv2.copyMakeBorder(big, 40, 40, 40, 40,
                                 cv2.BORDER_CONSTANT, value=255)
        self._save_debug_image("debug_char_name_ocr_input.png", big)

        # ══════════════════════════════════════════════════════
        # ⭐ v24.71: Chạy 4 PSM × 2 lang → thu thập votes
        # ══════════════════════════════════════════════════════
        from collections import Counter
        votes = []

        # ⭐ Chỉ dùng PSM 7 và 8 (Đọc 1 dòng). Bỏ PSM 6 và 13 vì gây rác
        for psm in (7, 8):
            for lang in ('vie', 'eng'):
                try:
                    # ⭐ eng: giới hạn bảng chữ → giảm mạnh ký tự rác
                    wt = ('' if lang == 'vie' else
                          ' -c tessedit_char_whitelist='
                          'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
                          '0123456789')
                    t = pytesseract.image_to_string(
                        big, lang=lang,
                        config=f'--psm {psm} --oem 1{wt}'
                    ).strip()
                    if not t:
                        continue

                    logging.debug(
                        f"[CharName] lang={lang} psm={psm} → '{t}'")

                    # Strip dấu + uppercase + clean
                    no_accent = strip_diacritics(t)
                    cleaned = re.sub(r'[^A-Za-z0-9 ]', '', no_accent)
                    normalized = re.sub(
                        r'\s+', ' ', cleaned).strip().upper()
                    fixed = self._fix_name_il_confusion(normalized)

                    # ⭐ Lọc rác: Tên không quá 20 ký tự, không quá 2 khoảng trắng
                    if 3 <= len(fixed) <= 20 and fixed.count(' ') <= 2:
                        votes.append(fixed)
                except Exception as e:
                    logging.debug(f"[CharName] {lang}/{psm} lỗi: {e}")

        if not votes:
            logging.debug("[CharName] ❌ Không đọc được từ HUD")
            chat_name = self._read_name_from_chat(frame_bgr)
            if chat_name:
                logging.info(f"[CharName] ✅ Lấy từ Chat = '{chat_name}'")
            return chat_name or ""

        # ══════════════════════════════════════════════════════
        # Vote — chọn kết quả xuất hiện nhiều nhất
        # ══════════════════════════════════════════════════════
        counter = Counter(votes)
        most_common = counter.most_common()
        logging.info(
            f"[CharName] 📊 Votes: {dict(counter)} | tổng {len(votes)}")

        # Nếu có kết quả vote >= 2 → chọn
        if most_common[0][1] >= 2:
            best = most_common[0][0]
            logging.info(
                f"[CharName] ✅ Tên = '{best}' "
                f"(vote {most_common[0][1]}/{len(votes)})")
            return best

        # ⭐ Không có majority → ưu tiên tên đọc từ dòng Chat (nét hơn HUD)
        chat_name = self._read_name_from_chat(frame_bgr)
        if chat_name:
            logging.info(
                f"[CharName] ✅ Vote yếu → lấy từ Chat = '{chat_name}'")
            return chat_name

        # Cuối cùng: chọn kết quả DÀI NHẤT (giữ đủ ký tự)
        longest = max(set(votes), key=lambda x: (len(x), votes.count(x)))
        logging.warning(
            f"[CharName] ⚠️ Không vote được → chọn dài nhất: '{longest}'")
        return longest

    def _quick_read_chat_location(self, frame_bgr):
        """Đọc Map + toạ độ từ dòng chat chỉ với 1 lần OCR (giá rẻ).

        Dùng làm fallback nhanh cho `_read_location_from_roi` (vốn thử
        4 bộ lọc × nhiều lang).
        """
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        roi = self._crop_roi_720p(frame_bgr, ROI_FIRST_CHAT_LINE_720)
        if roi is None or roi.size == 0:
            return None
        try:
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            big = cv2.resize(gray, None, fx=4.0, fy=4.0,
                             interpolation=cv2.INTER_CUBIC)
            big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                     cv2.BORDER_CONSTANT, value=0)
            txt = pytesseract.image_to_string(
                big, lang='vie', config='--psm 7 --oem 1').strip()
        except Exception:
            return None
        if not txt:
            return None
        return self._parse_location_from_text(txt)

    def _read_name_from_chat(self, frame_bgr=None, emu_id=None):
        """Đọc tên nhân vật từ dòng chat hệ thống.

        Dòng chat là '[Tên] : ...' hoặc 'Warlord: [Đại Lý (218, 199)]'.
        Chữ ở đây sắc nét hơn HUD nên dùng làm nguồn dự phòng.
        """
        if frame_bgr is None and self.adb_ctrl and emu_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception:
                pass
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return ""

        roi = self._crop_roi_720p(frame_bgr, ROI_FIRST_CHAT_LINE_720)
        if roi is None or roi.size == 0:
            return ""

        try:
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            big = cv2.resize(gray, None, fx=4.0, fy=4.0,
                             interpolation=cv2.INTER_CUBIC)
            big = cv2.copyMakeBorder(big, 20, 20, 20, 20,
                                     cv2.BORDER_CONSTANT, value=0)
            txt = pytesseract.image_to_string(
                big, lang='vie', config='--psm 7 --oem 1').strip()
        except Exception as e:
            logging.debug(f"[CharName/Chat] OCR lỗi: {e}")
            return ""
        if not txt:
            return ""

        # Chỉ tin dòng chat có kèm toạ độ "(x, y)" — đó là bản tin vị trí do
        # chính nhân vật này gửi. Chat của người khác trong Quân đoàn có thể
        # trùng mẫu "Tên:" nên nếu không lọc sẽ lấy nhầm tên acc khác.
        if not re.search(r'\d+\s*,\s*\d+', txt):
            return ""

        # Ưu tiên mẫu '] Tên :' (chat Quân đoàn lồng tiếng)
        m = re.search(r'\]\s*([^\s:\[\]]{2,20})\s*:', txt)
        if not m:
            m = re.search(r'^([^\s:\[\]]{2,20})\s*:', txt)
        if not m:
            return ""
        name = re.sub(r'[^A-Za-z0-9 ]', '', strip_diacritics(m.group(1)))
        name = re.sub(r'\s+', ' ', name).strip().upper()
        return name if 3 <= len(name) <= 20 else ""

    # Đã xóa read_char_level để giảm tải
    @staticmethod
    def _detect_bar_width(roi_bgr, hsv_ranges):
        if roi_bgr is None or roi_bgr.size == 0:
            return 0
        hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
        mask = None
        for low, high in hsv_ranges:
            m = cv2.inRange(hsv, low, high)
            mask = m if mask is None else cv2.bitwise_or(mask, m)
        if mask is None:
            return roi_bgr.shape[1]
        h, w = mask.shape[:2]
        col_sums = mask.sum(axis=0)
        threshold = h * 0.15
        cols = np.where(col_sums >= threshold)[0]
        if len(cols) == 0:
            return w
        return int(cols[-1]) + 1

    CHAR_HP_FULL_RATIO = 0.885
    CHAR_MP_FULL_RATIO = 0.74

    # ================================================================
    # MONEY COUNTER — ví VÀNG / BẠC / ĐỒNG ở footer panel "Bỏ Lương"
    # ================================================================
    _MONEY_TPL_CACHE = None

    @classmethod
    def _money_templates(cls):
        if cls._MONEY_TPL_CACHE is None:
            cache = {}
            for ch, rows in MONEY_DIGIT_PATTERNS.items():
                cache[ch] = np.array(
                    [[1 if c == '1' else 0 for c in row] for row in rows],
                    dtype=np.uint8)
            cls._MONEY_TPL_CACHE = cache
        return cls._MONEY_TPL_CACHE

    @staticmethod
    def _glyph_distance(a, b):
        """XOR/union nhỏ nhất khi lệch ±1 px (đủ cho font bitmap 11 px)."""
        height = max(a.shape[0], b.shape[0]) + 4
        width = max(a.shape[1], b.shape[1]) + 4
        canvas_a = np.zeros((height, width), np.uint8)
        canvas_a[2:2 + a.shape[0], 2:2 + a.shape[1]] = a
        best = 9.9
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                y0, x0 = 2 + dy, 2 + dx
                if (y0 < 0 or x0 < 0
                        or y0 + b.shape[0] > height
                        or x0 + b.shape[1] > width):
                    continue
                canvas_b = np.zeros((height, width), np.uint8)
                canvas_b[y0:y0 + b.shape[0], x0:x0 + b.shape[1]] = b
                xor = np.logical_xor(canvas_a, canvas_b).sum()
                union = np.logical_or(canvas_a, canvas_b).sum()
                if union:
                    best = min(best, xor / union)
        return best

    @classmethod
    def _match_money_digit(cls, glyph):
        """Bitmap digit → ký tự; None nếu mơ hồ (2 ứng viên sát nhau)."""
        scores = sorted(
            ((cls._glyph_distance(glyph, tpl), ch)
             for ch, tpl in cls._money_templates().items()),
            key=lambda pair: pair[0])
        best_score, best_ch = scores[0]
        if best_score > 0.50:
            return None
        # Khớp rất sát → nhận luôn, không cần margin (frame render hơi lệch).
        if best_score <= 0.18:
            return best_ch
        if len(scores) > 1 and scores[1][0] - best_score < 0.02:
            return None
        return best_ch

    def _read_wallet_vang(self, frame_bgr):
        """
        Chỉ đọc ô VÀNG ở footer panel bán (bỏ qua bạc/đồng).
        Glyph lấy từ mask trắng (bỏ icon màu), rồi khớp font bitmap.
        """
        roi = self._crop_roi_720p(frame_bgr, ROI_MONEY_WALLET_720)
        if roi is None or roi.size == 0:
            return None
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # Xác nhận footer ví đang hiện: phải thấy icon vàng cạnh số vàng.
        # Không có icon → panel bán chưa mở (vùng này có thể chứa chữ HUD
        # khác) → bỏ qua, tránh đọc nhầm.
        y0 = ROI_MONEY_GOLD_ICON_720[1] - ROI_MONEY_WALLET_720[1]
        y1 = ROI_MONEY_GOLD_ICON_720[3] - ROI_MONEY_WALLET_720[1]
        x0 = ROI_MONEY_GOLD_ICON_720[0] - ROI_MONEY_WALLET_720[0]
        x1 = ROI_MONEY_GOLD_ICON_720[2] - ROI_MONEY_WALLET_720[0]
        icon_hsv = hsv[y0:y1, x0:x1]
        icon_mask = ((icon_hsv[:, :, 0] >= 15) & (icon_hsv[:, :, 0] <= 40)
                     & (icon_hsv[:, :, 1] >= 120)
                     & (icon_hsv[:, :, 2] >= 120))
        if int(icon_mask.sum()) < MONEY_GOLD_ICON_MIN:
            return None
        white = ((gray >= 205) & (hsv[:, :, 1] <= 45)).astype(np.uint8)
        count, _, stats, _ = cv2.connectedComponentsWithStats(white, 8)
        x_off = ROI_MONEY_WALLET_720[0]
        glyphs = []
        for i in range(1, count):
            x, y, w, h, area = stats[i]
            if area < 6 or not (8 <= h <= 15) or not (2 <= w <= 11):
                continue
            right = x_off + x + w
            _, binary = cv2.threshold(gray[y:y + h, x:x + w], 0, 255,
                                      cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            ch = self._match_money_digit((binary > 0).astype(np.uint8))
            if ch is None:
                # Thử thêm bitmap mask trắng (font trên nền sáng/tối khác).
                ch = self._match_money_digit(
                    white[y:y + h, x:x + w].copy())
            glyphs.append((x, w, right, ch))
        # Số canh phải sát icon → mỗi glyph về ô có biên gần nó nhất;
        # chỉ xử lý ô VÀNG (index 0).
        mine = [g for g in glyphs
                if min(range(len(MONEY_FIELD_RIGHT)),
                       key=lambda k: abs(MONEY_FIELD_RIGHT[k] - g[2])) == 0]
        if not mine or abs(MONEY_FIELD_RIGHT[0]
                           - max(g[2] for g in mine)) > 8:
            self._save_debug_image("debug_money_wallet.png", roi)
            return None
        mine.sort()
        # Chỉ lấy dải glyph LIÊN TIẾP sát biên (bỏ mảnh icon lọt vào).
        run = [mine[-1]]
        for item in reversed(mine[:-1]):
            if run[0][0] - (item[0] + item[1]) <= MONEY_GLYPH_MAX_GAP:
                run.insert(0, item)
            else:
                break
        text = ''
        for _, _, _, ch in run:
            if ch is None:
                self._save_debug_image("debug_money_wallet.png", roi)
                logging.warning("[Money] ⚠️ Glyph ô vàng không nhận dạng được")
                return None
            text += ch
        if len(text) > 6:
            return None
        vang = int(text)
        if vang > MONEY_MAX_VANG:
            logging.warning(f"[Money] ⚠️ Vàng đọc sai ({vang}) — bỏ qua")
            return None
        return vang

    def read_money(self, frame_bgr=None, emu_id=None, quiet=False):
        """
        Số VÀNG trong ví (chỉ đọc ô vàng, bỏ qua bạc/đồng).
        Panel "Bỏ Lương" phải đang mở (P4 mở panel này trước khi đọc mốc
        before và giữ nguyên tới khi đọc xong after).
        quiet=True: không ghi log (dùng khi đọc liên tục trong lúc bán).
        """
        if frame_bgr is None and self.adb_ctrl:
            try:
                frame_bgr = self.adb_ctrl.screencap(emu_id)
            except Exception:
                pass
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        vang = self._read_wallet_vang(frame_bgr)
        if vang is None:
            return None
        if not quiet:
            logging.info(f"[Money] 💰 Vàng: {vang:,}")
        return vang

    def read_gold_with_retry(self, emu_id, tries=3, interval=1.5):
        """
        ⭐ v24.27: Đọc vàng với {tries} lần thử × {interval}s.
        Dùng cho CẢ 'before' (cycle đầu) lẫn 'after' (mọi cycle).

        Returns:
            int >= 0 : đọc thành công (0 hợp lệ)
            None     : fail cả {tries} lần
        """
        for i in range(tries):
            if is_global_stop():
                return None
            try:
                frame = None
                if self.adb_ctrl:
                    frame = self.adb_ctrl.screencap(
                        emu_id, force_refresh=True)
                if frame is not None:
                    gold = self.read_money(frame_bgr=frame)
                    if gold is not None:
                        logging.info(
                            f"[Money] ✅ Đọc ví lần {i+1}/{tries}: "
                            f"{format_money(gold)}")
                        return gold
            except Exception as e:
                logging.warning(f"[Money] Lỗi đọc lần {i+1}: {e}")
            if i < tries - 1:
                time.sleep(interval)
        logging.warning(
            f"[Money] ❌ Không đọc được ví sau {tries} lần thử")
        return None


    # Đã xóa read_char_hp_mp để giảm tải

    # ================================================================
    # PHASE 1
    # ================================================================
    def detect_active_tab(self, frame_bgr):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return 'UNKNOWN'

        def mean_rgb(roi):
            x1, y1, x2, y2 = roi
            b, g, r = np.mean(frame_bgr[y1:y2, x1:x2], axis=(0, 1))
            return r, g, b
        r_nv, g_nv, _ = mean_rgb(ROI_TAB_NHIEM_VU)
        r_dn, g_dn, _ = mean_rgb(ROI_TAB_DOI_NGU)
        ratio_nv = r_nv / max(g_nv, 1.0)
        ratio_dn = r_dn / max(g_dn, 1.0)
        diff_r = r_dn - r_nv
        if diff_r > 15 or (ratio_dn > 1.25 and ratio_dn > ratio_nv):
            return 'DOI_NGU'
        if diff_r < -15 or (ratio_nv > 1.25 and ratio_nv > ratio_dn):
            return 'NHIEM_VU'
        return 'DOI_NGU' if ratio_dn > ratio_nv else 'NHIEM_VU'

    def is_quan_doan_panel_open(self, frame_bgr):
        """Panel trái đang mở? True/False; None nếu không xác định.

        Thu gọn: vùng tab là cảnh game, nút ">>" vàng kim hiện ở mép trái
        (đo thực tế ~22% pixel vàng trong ROI, khi đã mở chỉ ~0.6%).
        Mở: vùng tab Nhiệm vụ có chữ sáng dày (~75% pixel sáng, thu gọn 0%).
        """
        frame = self._normalize_to_720p(frame_bgr)
        if frame is None:
            return None
        x1, y1, x2, y2 = ROI_PANEL_EXPAND_720
        sub = frame[y1:y2, x1:x2].astype(np.int16)
        b, g, r = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        gold = ((r > 150) & (g > 110) & (g < 210)
                & (b < 110) & ((r - b) > 70))
        if float(gold.mean()) >= 0.06:
            return False
        x1, y1, x2, y2 = ROI_TAB_NHIEM_VU
        bright = frame[y1:y2, x1:x2].mean(axis=2)
        if float((bright >= 170).mean()) >= 0.30:
            return True
        return None

    def click_panel_expand(self, client_mode='LDPLAYER', emu_id=None):
        cx, cy = COORD_PANEL_EXPAND_720
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def detect_army_screen_state(self, frame_bgr):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return 'UNKNOWN'
        b, g, r = (int(v) for v in frame_bgr[448, 582])
        if ((g > r + 20 and g > b + 20 and g > 75) or (g > 100 and g > r)):
            return 'CASE_1_POPUP'
        b, g, r = (int(v) for v in frame_bgr[145, 1000])
        if r > g + 30 and r > b + 30 and r > 100:
            return 'CASE_2_DIRECT'
        b, g, r = (int(v) for v in frame_bgr[114, 1108])
        if r > b + 20 and g > b:
            return 'CASE_2_DIRECT'
        return 'UNKNOWN'

    def verify_and_calibrate_diamond_coord(self, frame_bgr=None, res_mode='720P',
                                            candidate_coord=None):
        return self._resolve_coord("diamond", res_mode, candidate_coord)

    def verify_and_calibrate_xac_nhan_coord(self, frame_bgr=None, res_mode='720P',
                                             candidate_coord=None):
        return self._resolve_coord("xac_nhan", res_mode, candidate_coord)

    def verify_and_calibrate_close_x_coord(self, frame_bgr=None, res_mode='720P',
                                            candidate_coord=None):
        return self._resolve_coord("close_x", res_mode, candidate_coord)

    def click_tab_doi_ngu(self, client_mode='LDPLAYER', emu_id=None):
        cx, cy = self._resolve_coord("tab_doi_ngu")
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def click_diamond_quan_doan(self, client_mode='LDPLAYER', emu_id=None,
                                 frame_bgr=None):
        cx, cy = self._resolve_coord("diamond")
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def click_close_x_quan_doan(self, client_mode='LDPLAYER', emu_id=None,
                                 frame_bgr=None):
        cx, cy = self._resolve_coord("close_x")
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def click_xac_nhan_chu_nhan(self, client_mode='LDPLAYER', emu_id=None,
                                 frame_bgr=None):
        cx, cy = self._resolve_coord("xac_nhan")
        if client_mode == 'LDPLAYER' and self.adb_ctrl:
            for device_id in self._target_devices(emu_id):
                self.adb_ctrl.tap_720p(device_id, cx, cy)
                time.sleep(0.08)
                try:
                    self.adb_ctrl.run_cmd([
                        "-s", device_id, "shell", "input", "swipe",
                        str(int(cx)), str(int(cy)),
                        str(int(cx)), str(int(cy)), "80"])
                except Exception:
                    pass
                if abs(cx - 580) > 15:
                    time.sleep(0.12)
                    self.adb_ctrl.tap_720p(device_id, 580, cy)
            return True
        return self._tap_at_720p(cx, cy, client_mode, emu_id, hold_duration=0.08)

    def execute_combined_dong_doi_and_quan_doan(
            self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
            countdown_seconds=STEP_DELAY, army_flow_mode='AUTO',
            auto_confirm_create=True, auto_close_x=True):
        logging.info("🚀 [PHASE 1]")
        if self.detect_active_tab(frame_bgr) == 'DOI_NGU':
            tab_action = "ALREADY_DOI_NGU"
        else:
            self.click_tab_doi_ngu(client_mode, emu_id)
            tab_action = "CLICKED_DOI_NGU"
        self._wait(countdown_seconds, "sau Đội Ngũ")
        self.click_diamond_quan_doan(client_mode, emu_id, frame_bgr)
        self._wait(countdown_seconds, "sau Quân Đoàn")
        detected_case = ('CASE_2_DIRECT' if army_flow_mode == 'CASE_2_DIRECT'
                         else 'CASE_1_POPUP')
        if detected_case == 'CASE_2_DIRECT':
            confirm_action = "CASE_2_SKIPPED"
        elif auto_confirm_create:
            self.click_xac_nhan_chu_nhan(client_mode, emu_id, frame_bgr)
            confirm_action = "CASE_1_CONFIRM"
            self._wait(countdown_seconds, "sau Xác nhận")
        else:
            confirm_action = "CASE_1_DISABLED"
        if auto_close_x:
            self.click_close_x_quan_doan(client_mode, emu_id, frame_bgr)
        logging.info("✔ [PHASE 1] Hoàn tất")
        return {"status": "SUCCESS", "phase": "PHASE_1",
                "step1_team_action": tab_action,
                "step2_army_coord": COORD_DIAMOND_QUAN_DOAN_720,
                "detected_case": detected_case,
                "step3_action": confirm_action,
                "close_x_coord": COORD_BTN_CLOSE_X_QUAN_DOAN_720,
                "countdown_seconds_between_steps": countdown_seconds}

    def execute_phase_1(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
                        countdown_seconds=STEP_DELAY, army_flow_mode='AUTO'):
        return self.execute_combined_dong_doi_and_quan_doan(
            client_mode, emu_id, frame_bgr, countdown_seconds,
            army_flow_mode, auto_confirm_create=True, auto_close_x=True)

    execute_step_doi_ngu_then_quan_doan = execute_phase_1
    run_phase_1 = execute_phase_1

    # ================================================================
    # PHASE 2
    # ================================================================
    def verify_and_calibrate_chat_3_dots_coord(self, **kw):
        return self._resolve_coord("chat_3_dots", '720P')
    def verify_and_calibrate_chat_dropdown_coord(self, **kw):
        return self._resolve_coord("chat_dropdown", '720P')
    def verify_and_calibrate_chat_dropdown_detail_quandoan_coord(self, **kw):
        return self._resolve_coord("chat_detail_quandoan", '720P')
    def verify_and_calibrate_chat_airplane_coord(self, **kw):
        return self._resolve_coord("chat_airplane", '720P')
    def verify_and_calibrate_chat_send_coord(self, **kw):
        return self._resolve_coord("chat_send", '720P')
    def verify_and_calibrate_chat_input_box_coord(self, **kw):
        return self._resolve_coord("chat_input_box", '720P')
    def verify_and_calibrate_close_popup_chat_coord(self, **kw):
        return self._resolve_coord("chat_close_popup", '720P')
    def verify_and_calibrate_turnon_tab_quandoan_chat_coord(self, **kw):
        return self._resolve_coord("chat_turnon_tab_quandoan", '720P')

    def click_chat_3_dots(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None):
        return self._click_element("chat_3_dots", client_mode, emu_id)
    def click_chat_dropdown(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None):
        return self._click_element("chat_dropdown", client_mode, emu_id)
    def click_chat_dropdown_detail_quandoan(self, client_mode='LDPLAYER',
                                             emu_id=None, frame_bgr=None):
        return self._click_element("chat_detail_quandoan", client_mode, emu_id)

    def click_chat_dropdown_detail_thegi(self, client_mode='LDPLAYER',
                                          emu_id=None, frame_bgr=None):
        return self._click_element("chat_detail_thegi", client_mode, emu_id)

    def detect_tao_doi(self, frame_bgr):
        """Dùng Template Matching kiểm tra xem có chữ 'Tạo đội' không"""
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return False
        x1, y1, x2, y2 = ROI_TAO_DOI_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return False
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        tmpl_path = self._resolve_asset_path(TEMPLATE_TAO_DOI_PATH)
        if not os.path.exists(tmpl_path):
            logging.warning(f"[Team] ⚠️ Không có template: {TEMPLATE_TAO_DOI_PATH} → bỏ qua check Tạo Đội")
            return False
        score, _ = self._match_icon(gray, tmpl_path, (0.9, 0.95, 1.0, 1.05, 1.1))
        return score >= 0.7

    def count_team_flags(self, frame_bgr):
        """Đếm số ô hình thoi (cờ) trong đội dựa vào viền màu vàng"""
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return 0
        x1, y1, x2, y2 = ROI_TEAM_FLAGS_720
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return 0
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        lower_yellow = np.array([15, 100, 100])
        upper_yellow = np.array([40, 255, 255])
        mask = cv2.inRange(hsv, lower_yellow, upper_yellow)
        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.dilate(mask, kernel, iterations=1)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        count = 0
        for c in contours:
            area = cv2.contourArea(c)
            if 100 < area < 2000:
                count += 1
        return count

    def execute_invite_team_14_steps(self, client_mode='LDPLAYER', emu_id=None, event_pump=None):
        """Chạy đúng 14 bước kêu gọi lên kênh Thế Giới"""
        logging.info("🤝 [Mời Team] Bắt đầu 14 bước kêu gọi Kênh Thế Giới...")
        steps = [
            ("click", 425, 675, 0.7),
            ("click", 127, 521, 0.7),
            ("click", 115, 351, 0.7),
            ("click", 77,  558, 1.0),
            ("type",  77,  558, 1.0, "Dai Vang AE oi MTD"),
            ("click", 38,  520, 0.7),
            ("click", 38,  520, 0.7),
            ("click", 38,  520, 0.7),
            ("click", 38,  520, 0.7),
            ("click", 362, 520, 0.7),
            ("click", 127, 521, 0.7),
            ("click", 128, 490, 0.7),
            ("click", 410, 108, 0.7),
            ("click", 762, 615, 0.0),
        ]
        for step_data in steps:
            if is_global_stop(): return
            # ⭐ FIX: Nếu mất mạng, dừng ngay (không cố click vô ích)
            if is_disconnected(emu_id): 
                logging.warning("[Mời Team] 🚨 Mất kết nối → Dừng 14 bước ngay!")
                return
            action = step_data[0]
            cx = step_data[1]
            cy = step_data[2]
            delay = step_data[3]
            text = step_data[4] if len(step_data) > 4 else None

            if action == "click":
                self._tap_at_720p(cx, cy, client_mode, emu_id)
            elif action == "type":
                self._tap_at_720p(cx, cy, client_mode, emu_id) # Click ô chat
                if delay > 0:
                    self._sleep_with_event_pump(0.3, event_pump)
                if text:
                    self._type_text(text, client_mode, emu_id) # Gõ chữ

            if delay > 0:
                self._sleep_with_event_pump(delay, event_pump)
        logging.info("✅ [Mời Team] Hoàn tất 14 bước.")
    def click_chat_click_airplane(self, client_mode='LDPLAYER', emu_id=None,
                                   frame_bgr=None):
        return self._click_element("chat_airplane", client_mode, emu_id)
    def click_chat_click_send(self, client_mode='LDPLAYER', emu_id=None,
                               frame_bgr=None):
        return self._click_element("chat_send", client_mode, emu_id)
    def click_chat_input_box(self, client_mode='LDPLAYER', emu_id=None,
                              frame_bgr=None):
        return self._click_element("chat_input_box", client_mode, emu_id)
    def paste_chat_text(self, text=CHAT_GOTO_TEXT, client_mode='LDPLAYER',
                        emu_id=None):
        return self._type_text(text, client_mode, emu_id)
    def click_chat_click_close_popup_chat(self, client_mode='LDPLAYER',
                                           emu_id=None, frame_bgr=None):
        return self._click_element("chat_close_popup", client_mode, emu_id)
    def click_chat_click_turnon_tab_quandoan(self, client_mode='LDPLAYER',
                                              emu_id=None, frame_bgr=None):
        return self._click_element("chat_turnon_tab_quandoan",
                                    client_mode, emu_id)

    def execute_combined_chat_3_dots_and_dropdown(
            self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
            countdown_seconds=STEP_DELAY, goto_text=None):
        # ⭐ Log BẮT ĐẦU Phase 2 với thông tin quan trọng
        goto_display = goto_text if goto_text else CHAT_GOTO_TEXT
        logging.info(f"🚀 [PHASE 2] Bắt đầu gửi chat — "
                     f"goto={goto_display} | {len(CHAT_STEPS)} bước")
        result = {"status": "SUCCESS", "phase": "PHASE_2"}
        last = len(CHAT_STEPS)
        for step_index, (action, target, result_key, wait_after) in enumerate(
                CHAT_STEPS, start=1):
            if is_global_stop():
                logging.warning("[PHASE 2] ⏹ Bị dừng giữa chừng")
                return {"status": "STOPPED", "phase": "PHASE_2"}
            if action == 'click':
                result[result_key] = self._click_element(target, client_mode, emu_id)
            else:
                text = goto_text if goto_text is not None else target
                self.paste_chat_text(text, client_mode, emu_id)
                result[result_key] = text
            if step_index < last:
                w = countdown_seconds if wait_after is None else wait_after
                self._wait(w, f"sau bước {step_index}")
        result["countdown_seconds_between_steps"] = countdown_seconds
        # ⭐ Log KẾT THÚC Phase 2
        logging.info(f"✔ [PHASE 2] Hoàn tất — đã gửi {goto_display} lên kênh Đoàn")
        return result

    def execute_phase_2(self, client_mode='LDPLAYER', emu_id=None,
                        frame_bgr=None, countdown_seconds=STEP_DELAY,
                        goto_text=None):
        return self.execute_combined_chat_3_dots_and_dropdown(
            client_mode, emu_id, frame_bgr, countdown_seconds, goto_text)

    run_phase_2 = execute_phase_2

    # ================================================================
    # PHASE 3
    # ================================================================
    P3_MATCH_THRESHOLD = 0.75
    P3_MATCH_MARGIN = 0.08
    P3_SCALES = tuple(np.linspace(0.85, 1.20, 8))
    P3_ROI_PAD = 12
    _template_cache = {}

    @staticmethod
    def _resolve_asset_path(asset_path):
        import sys
        
        # Lấy tên file (VD: phase5_btn_confirm.png)
        filename = os.path.basename(asset_path)
        
        # Danh sách các thư mục sẽ quét để tìm file
        possible_dirs = []
        
        if getattr(sys, 'frozen', False):
            # Đang chạy file EXE (PyInstaller)
            base_path = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
            # Thử tìm trong thư mục assets hoặc templates (cả trong _internal và cạnh file exe)
            possible_dirs.extend([
                os.path.join(base_path, "assets"),
                os.path.join(base_path, "templates"),
                os.path.join(os.path.dirname(sys.executable), "assets"),
                os.path.join(os.path.dirname(sys.executable), "templates")
            ])
        else:
            # Đang chạy file .py
            current_dir = os.path.dirname(os.path.abspath(__file__))
            possible_dirs.extend([
                os.path.join(current_dir, "assets"),
                os.path.join(current_dir, "templates"),
                os.path.join(os.getcwd(), "assets"),
                os.path.join(os.getcwd(), "templates"),
                "assets",
                "templates"
            ])

        # Quét tìm file trong các thư mục khả thi
        for d in possible_dirs:
            full_path = os.path.join(d, filename)
            if os.path.exists(full_path):
                return full_path

        # Nếu không tìm thấy, trả về đường dẫn mặc định để log báo lỗi
        return asset_path

    @classmethod
    def _load_template(cls, template_path):
        template_path = cls._resolve_asset_path(template_path)
        if template_path in cls._template_cache:
            return cls._template_cache[template_path]
            
        if not os.path.exists(template_path):
            logging.warning(f"[Template] ❌ Không tìm thấy file: {template_path}")
            return None, None
            
        img = cv2.imread(template_path, cv2.IMREAD_UNCHANGED)
        if img is None or img.size == 0:
            logging.warning(f"[Template] ❌ File lỗi hoặc không đọc được: {template_path}")
            # Không cache (None, None) để lần sau còn thử lại
            return None, None
        mask = None
        if img.ndim == 3 and img.shape[2] == 4:
            alpha = img[:, :, 3]
            if alpha.min() < 255:
                mask = (alpha > 127).astype(np.uint8) * 255
            img = img[:, :, :3]
        gray = (img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        cls._template_cache[template_path] = (gray, mask)
        return gray, mask

    @classmethod
    def _match_icon(cls, gray_roi, template_path, scales):
        tg, tm = cls._load_template(template_path)
        if tg is None:
            return 0.0, None
        rh, rw = gray_roi.shape[:2]
        best_score = 0.0
        best_center = None

        # ⭐ TỰ ĐỘNG TÍNH SCALE TỐI ĐA để template vừa ROI
        max_scale_w = rw / tg.shape[1]
        max_scale_h = rh / tg.shape[0]
        max_valid_scale = min(max_scale_w, max_scale_h)

        # Bổ sung scale nhỏ nếu template quá to so với ROI
        all_scales = list(scales)
        if max_valid_scale < max(scales):
            for extra in (0.70, 0.75, 0.80, 0.85):
                if extra < max_valid_scale and extra not in all_scales:
                    all_scales.append(extra)
            all_scales.sort()

        for scale in all_scales:
            tw = int(round(tg.shape[1] * scale))
            th = int(round(tg.shape[0] * scale))
            if tw < 8 or th < 8 or tw > rw or th > rh:
                continue  # Skip im lặng, không log warning
            interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
            rt = cv2.resize(tg, (tw, th), interpolation=interp)
            if tm is not None:
                rm = cv2.resize(tm, (tw, th), interpolation=cv2.INTER_NEAREST)
                mr = cv2.matchTemplate(gray_roi, rt, cv2.TM_CCORR_NORMED, mask=rm)
            else:
                mr = cv2.matchTemplate(gray_roi, rt, cv2.TM_CCOEFF_NORMED)
            mr = np.nan_to_num(mr, nan=0.0, posinf=0.0, neginf=0.0)
            _, mv, _, ml = cv2.minMaxLoc(mr)
            if mv > best_score:
                best_score = float(mv)
                best_center = (ml[0] + tw // 2, ml[1] + th // 2)
        return best_score, best_center

    def detect_ui_state_details(self, frame_bgr,
                                 inventory_tmpl_path=TEMPLATE_INVENTORY_PATH,
                                 skill_tmpl_path=TEMPLATE_SKILL_PATH,
                                 threshold=None, roi_box=ROI_HUD_ICON_SLOT,
                                 save_debug=False):
        """
        ⭐ v23.58: CÙNG 1 ROI — 2 icon thay phiên nhau.
        - Khi mở TÚI ĐỒ → slot hiển thị icon_inventory
        - Khi mở SKILL  → slot hiển thị icon_skill
        → Match cả 2 template trên cùng ROI, chọn score CAO HƠN.
        """
        threshold = self.P3_MATCH_THRESHOLD if threshold is None else threshold
        result = {"state": "UNKNOWN", "score_inv": 0.0,
                  "score_skill": 0.0, "center": None}
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ── Cắt ROI (mới 36×36) với padding ──
        ox = oy = 0
        roi = frame_bgr
        if roi_box is not None:
            x1, y1, x2, y2 = roi_box
            p = self.P3_ROI_PAD
            x1 = max(0, x1 - p); y1 = max(0, y1 - p)
            x2 = min(1280, x2 + p); y2 = min(720, y2 + p)
            roi = frame_bgr[y1:y2, x1:x2]
            ox, oy = x1, y1

        if roi.size == 0:
            return result

        # ── Match CẢ 2 template trên cùng ROI ──
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        s_inv, c_inv = self._match_icon(
            gray, inventory_tmpl_path, self.P3_SCALES)
        s_skl, c_skl = self._match_icon(
            gray, skill_tmpl_path, self.P3_SCALES)

        result["score_inv"] = s_inv
        result["score_skill"] = s_skl

        # ── Chọn template có score CAO HƠN (không cần margin) ──
        if s_inv >= threshold and s_inv > s_skl:
            result["state"] = "IN_INVENTORY"
            result["center"] = (c_inv[0] + ox, c_inv[1] + oy)
        elif s_skl >= threshold and s_skl > s_inv:
            result["state"] = "IN_SKILL_AREA"
            result["center"] = (c_skl[0] + ox, c_skl[1] + oy)
        else:
            result["state"] = "UNKNOWN"

        return result

    def detect_ui_state_by_template(self, frame_bgr, **kwargs):
        return self.detect_ui_state_details(frame_bgr, **kwargs)["state"]

    def execute_phase_3(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
                        countdown_seconds=2.0, event_pump=None,
                        run_phase_4_after=True, phase_4_use_ocr=True,
                        phase_4_gate_interval=PHASE_4_GATE_INTERVAL,
                        phase_4_gate_max_wait=PHASE_4_GATE_MAX_WAIT,
                        phase_4_gate_on_tick=None, **_ignored):
        """
        PHASE 3 — RETRY VÔ HẠN cho đến khi:
          - User bấm ⏹ (overlay hoặc tool) → is_global_stop() == True → thoát
          - Hoặc detect được đại lý → chạy Phase 4 short rồi thoát

        Mỗi vòng retry:
          - LUÔN capture frame MỚI (không dùng frame cũ)
          - Check đại lý NGAY ĐẦU vòng
          - Check is_global_stop() mọi bước
        """
        retry_attempt = 0
        while not is_global_stop():
            # ⭐ FIX: Thoát ngay lập tức nếu bị P6 gọi (Hijack)
            if is_hijacked():
                logging.info("[PHASE 3] ⚡ Bị HIJACK (Trọng thương) — dừng P3 ngay!")
                return {"status": "HIJACKED", "phase": "PHASE_3", "retry_attempt": retry_attempt}

            retry_attempt += 1
            logging.info(f"⚡ [PHASE 3] ==== Attempt {retry_attempt} (loop vô hạn) ====")

            # ✅ Capture frame MỚI đầu mỗi vòng
            fresh_frame = None
            if self.adb_ctrl and emu_id:
                try:
                    fresh_frame = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass
            if fresh_frame is None:
                fresh_frame = frame_bgr
            frame_bgr = fresh_frame

            # ✅ Check đại lý TRƯỚC
            if frame_bgr is not None:
                pre_daily = self.detect_dai_ly_location(
                    frame_bgr, use_ocr=phase_4_use_ocr)
                if pre_daily.get('detected', False):
                    logging.info("[PHASE 3] ✅ Đã ở đại lý → Phase 4 short")
                    if run_phase_4_after:
                        return self.execute_phase_4_after_arrival(
                            client_mode=client_mode, emu_id=emu_id,
                            event_pump=event_pump)
                    return {"status": "SUCCESS", "phase": "PHASE_3",
                            "state": "ALREADY_AT_DAILY",
                            "retry_attempt": retry_attempt}

            ui_info = self.detect_ui_state_details(frame_bgr)
            ui_state = ui_info["state"]
            result = {"status": "SUCCESS", "phase": "PHASE_3",
                      "state": ui_state, "retry_attempt": retry_attempt,
                      "score_inv": ui_info["score_inv"],
                      "score_skill": ui_info["score_skill"]}

            if ui_state == 'IN_INVENTORY':
                ix, iy = COORD_INVENTORY_ACTION_720
                self._tap_at_720p(ix, iy, client_mode, emu_id)
                result["inventory_click"] = (ix, iy)
                self._sleep_with_event_pump(1.0, event_pump)
            elif ui_state == 'IN_SKILL_AREA':
                pass
            elif ui_state == 'UNKNOWN':
                logging.warning("[PHASE 3] UI state UNKNOWN — vẫn tiếp tục")

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            pa_x, pa_y = COORD_PHASE_3_PRE_A_720
            self._tap_at_720p(pa_x, pa_y, client_mode, emu_id)
            self._sleep_with_event_pump(PHASE_3_PRE_A_DELAY, event_pump)

            pb_x, pb_y = COORD_PHASE_3_PRE_B_720
            self._tap_at_720p(pb_x, pb_y, client_mode, emu_id)
            self._sleep_with_event_pump(PHASE_3_PRE_B_DELAY, event_pump)

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            frame_check = None
            if self.adb_ctrl and emu_id:
                try:
                    frame_check = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass
            has_bar = (self._has_skill_bar_expanded(frame_check)
                       if frame_check is not None else False)
            if not has_bar:
                self._tap_at_720p(COORD_EXPAND_BUTTON_720[0],
                                  COORD_EXPAND_BUTTON_720[1],
                                  client_mode, emu_id)
                self._sleep_with_event_pump(EXPAND_BUTTON_WAIT, event_pump)

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            s1x, s1y = COORD_SKILL_AREA_STEP1_720
            self._tap_at_720p(s1x, s1y, client_mode, emu_id)
            self._sleep_with_event_pump(1.5, event_pump)  # ⭐ Giảm từ 2.0s → 1.5s

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            s2x, s2y = COORD_SKILL_AREA_STEP2_720
            self._tap_at_720p(s2x, s2y, client_mode, emu_id)
            self._sleep_with_event_pump(PHASE_3_STEP2_POST_WAIT, event_pump)

            if is_global_stop():
                return {"status": "STOPPED", "phase": "PHASE_3"}

            # ⭐ FIX v27.x: Retry check DAILY 3 lần × 2s delay
            # - Chống screenshot lag + animation "phù về thành" chưa render xong
            # - Dùng force_refresh=True để bypass cache 400ms
            at_daily = False
            for _check_retry in range(3):
                frame_check2 = None
                if self.adb_ctrl and emu_id:
                    try:
                        frame_check2 = self.adb_ctrl.screencap(
                            emu_id, force_refresh=True)
                    except Exception:
                        pass
                if frame_check2 is not None:
                    daily_info = self.detect_dai_ly_location(
                        frame_check2, use_ocr=phase_4_use_ocr)
                    at_daily = bool(daily_info.get('detected', False))
                    if at_daily:
                        if _check_retry > 0:
                            logging.info(
                                f"[PHASE 3] ✅ Check lần {_check_retry+1} → DAILY "
                                f"(method={daily_info.get('method')})")
                        break
                if not at_daily and _check_retry < 2:
                    logging.info(
                        f"[PHASE 3] ⏳ Check lần {_check_retry+1} chưa thấy DAILY — chờ 2s...")
                    self._sleep_with_event_pump(2.0, event_pump)
                    if is_global_stop():
                        return {"status": "STOPPED", "phase": "PHASE_3"}

            if not at_daily:
                logging.warning(f"[Phase 3] ❌ Không ở đại lý — RETRY lần {retry_attempt}")
                
                # R1: Click (823, 361) — chờ 0.5s
                rx1, ry1 = PHASE_3_RETRY_STEP1_720
                logging.info(f"[PHASE 3]   [R1] Click ({rx1}, {ry1}) — chờ {PHASE_3_RETRY_STEP1_WAIT}s")
                self._tap_at_720p(rx1, ry1, client_mode, emu_id)
                self._sleep_with_event_pump(PHASE_3_RETRY_STEP1_WAIT, event_pump)
                if is_global_stop():
                    return {"status": "STOPPED", "phase": "PHASE_3"}

                # Chờ thêm 1s (không click)
                logging.info(f"[PHASE 3]   [R1b] Chờ {PHASE_3_RETRY_MID_WAIT}s")
                self._sleep_with_event_pump(PHASE_3_RETRY_MID_WAIT, event_pump)
                if is_global_stop():
                    return {"status": "STOPPED", "phase": "PHASE_3"}

                # R2: Click (1080, 199) — chờ 1s
                rx2, ry2 = PHASE_3_RETRY_STEP2_720
                logging.info(f"[PHASE 3]   [R2] Click ({rx2}, {ry2}) — chờ {PHASE_3_RETRY_STEP2_WAIT}s")
                self._tap_at_720p(rx2, ry2, client_mode, emu_id)
                self._sleep_with_event_pump(PHASE_3_RETRY_STEP2_WAIT, event_pump)
                if is_global_stop():
                    return {"status": "STOPPED", "phase": "PHASE_3"}

                # R3: Click (903, 115) — Dùng Stuck Detection
                rx3, ry3 = PHASE_3_RETRY_STEP3_720
                logging.info(f"[PHASE 3]   [R3] Click ({rx3}, {ry3}) — Stuck Detection (threshold=2) cho nhân vật chạy về đại lý")
                self._tap_at_720p(rx3, ry3, client_mode, emu_id)
                stuck_res = self.wait_for_arrival_stuck_only(
                    emulator_id=emu_id, poll_interval=2.0, event_pump=event_pump,
                    target_location=None, click_rescue_coord=(632, 700),
                    stuck_threshold=2, max_wait=150.0, check_daily_rescue=False,
                    client_mode=client_mode)

                # ⭐ FIX v27.x: Nếu Stuck Detection xác nhận character ở DAILY
                # → NHẢY THẲNG Phase 4 SHORT (không cần loop Attempt mới)
                if stuck_res.get('status') == 'ARRIVED':
                    last_loc = stuck_res.get('last_current_location') or {}
                    last_map_norm = (last_loc.get('map_norm') or '').upper()
                    if ('DAILY' in last_map_norm
                            or 'DAILI' in last_map_norm
                            or 'DAI1Y' in last_map_norm):
                        logging.info(
                            f"[PHASE 3] ✅ Stuck xác nhận DAILY "
                            f"(Map='{last_loc.get('map_name')}' "
                            f"coord=({last_loc.get('x')},{last_loc.get('y')})) "
                            f"→ NHẢY THẲNG PHASE 4 SHORT")
                        if run_phase_4_after:
                            p4_result = self.execute_phase_4_after_arrival(
                                client_mode=client_mode, emu_id=emu_id,
                                event_pump=event_pump)
                            result["phase_4"] = p4_result
                        return result

                # ⭐ Stuck có thể ARRIVED khi đang đứng ở map train (frame chụp
                # trước khi phù kịp về Đại Lý) → re-check Đại Lý trước khi
                # chạy lại toàn bộ chuỗi click R1/R2/R3.
                for _recheck in range(3):
                    _fb = None
                    if self.adb_ctrl and emu_id:
                        try:
                            _fb = self.adb_ctrl.screencap(emu_id)
                        except Exception:
                            pass
                    if _fb is not None and self.detect_dai_ly_location(
                            _fb, use_ocr=phase_4_use_ocr).get('detected', False):
                        logging.info(
                            "[PHASE 3] ✅ Re-check sau Stuck: đã ở Đại Lý "
                            "→ Phase 4 short")
                        if run_phase_4_after:
                            p4_result = self.execute_phase_4_after_arrival(
                                client_mode=client_mode, emu_id=emu_id,
                                event_pump=event_pump)
                            result["phase_4"] = p4_result
                        return result
                    if is_global_stop():
                        return {"status": "STOPPED", "phase": "PHASE_3"}
                    self._sleep_with_event_pump(2.0, event_pump)
                continue   #🔁 quay lại đầu vòng while → KHÔNG giới hạn số lần

            # ✅ Đã ở đại lý
            if run_phase_4_after:
                p4_result = self.execute_phase_4_after_arrival(
                    client_mode=client_mode, emu_id=emu_id,
                    event_pump=event_pump)
                result["phase_4"] = p4_result
            return result

        # Thoát khi is_global_stop() == True
        self._cleanup_debug_screenshots()
        return {"status": "STOPPED", "phase": "PHASE_3",
                "reason": "USER_STOPPED", "retry_attempt": retry_attempt}

    def execute_phase_4_after_arrival(self, client_mode='LDPLAYER',
                                       emu_id=None, event_pump=None):
        logging.info("🚀 [PHASE 4 - SHORT]")
        clicks = []
        s1x, s1y = COORD_PHASE_4_AFTER_ARRIVAL_STEP1_720
        self._tap_at_720p(s1x, s1y, client_mode, emu_id)
        clicks.append((s1x, s1y))
        
        # ⭐ P4 SHORT: Chờ cứng để lên ngựa xong (Sửa log cho khớp với thực tế)
        logging.info(f"[P4 Short] 🐎 Chờ {PHASE_4_AFTER_ARRIVAL_DELAY1:.0f}s để lên ngựa...")
        self._sleep_with_event_pump(PHASE_4_AFTER_ARRIVAL_DELAY1, event_pump,
                                     jitter_mode='none')
                                     
        s2x, s2y = COORD_PHASE_4_AFTER_ARRIVAL_STEP2_720
        self._tap_at_720p(s2x, s2y, client_mode, emu_id)
        clicks.append((s2x, s2y))
        
        # ⭐ P4 SHORT: Dùng Stuck Detection để chắc chắn chạy tới NPC
        logging.info("[P4 Short] 🏃 Chạy tới NPC bán đồ — Stuck Detection (threshold=2)...")
        self.wait_for_arrival_stuck_only(
            emulator_id=emu_id, poll_interval=1.0, event_pump=event_pump,
            target_location=None, click_rescue_coord=(632, 700),
            stuck_threshold=2, max_wait=150.0, check_daily_rescue=False,
            client_mode=client_mode, require_map_norm='DAILY')
            
        return {'status': 'SUCCESS', 'phase': 'PHASE_4_SHORT',
                'clicks': clicks,
                'clicked_coord': clicks[-1] if clicks else None}

    # ================================================================
    # PHASE 4 FULL
    # ================================================================
    @staticmethod
    def _normalize_vietnamese_text(text: str) -> str:
        if not text:
            return ""
        text = text.lower().replace('đ', 'd')
        text = unicodedata.normalize('NFD', text)
        return ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    
    @staticmethod
    def find_best_map_match(ocr_text, map_list, threshold=0.6):
        """Dùng thuật toán so khớp mờ để tìm Map gần đúng nhất từ danh sách"""
        if not ocr_text:
            return None
            
        # 1. Bỏ dấu, viết hoa, và CHỈ GIỮ LẠI CHỮ CÁI + SỐ (bỏ ký tự rác như `, ”, space...)
        clean_text = strip_diacritics(ocr_text).upper()
        clean_text = re.sub(r'[^A-Z0-9]', '', clean_text)
        
        # 2. Sửa các lỗi OCR kinh điển (Số bị nhầm thành Chữ)
        ocr_fixes = {'0': 'O', '1': 'I', '5': 'S', '8': 'B', '9': 'S', '2': 'Z', '4': 'A'}
        for k, v in ocr_fixes.items():
            clean_text = clean_text.replace(k, v)
            
        if not clean_text or len(clean_text) < 3:
            return None
            
        best_match = None
        best_ratio = 0.0
        
        for valid_map in map_list:
            norm_valid = normalize_map_name(valid_map)
            
            # Tính điểm tương đồng cơ bản
            ratio = SequenceMatcher(None, clean_text, norm_valid).ratio()
            
            # ⭐ Nâng cao 1: Nếu chuỗi Map chuẩn nằm TRONG chuỗi OCR (dù có rác xung quanh)
            # VD: "JHOADIEMSOWF" có chứa "HOADIEM" -> cho điểm cao
            if norm_valid in clean_text and len(norm_valid) >= 4:
                ratio = max(ratio, 0.85)
            # ⭐ Nâng cao 2: Hoặc ngược lại, chuỗi OCR nằm trong Map chuẩn
            elif clean_text in norm_valid and len(clean_text) >= 5:
                ratio = max(ratio, 0.8)
                
            if ratio > best_ratio:
                best_ratio = ratio
                best_match = valid_map
                
        if best_ratio >= threshold:
            logging.info(f"[Fuzzy Match] '{ocr_text}' ➜ '{best_match}' (Độ giống: {best_ratio:.2f})")
            return best_match
            
        logging.warning(f"[Fuzzy Match] Không tìm thấy Map nào khớp với '{ocr_text}' (Best: {best_match} - {best_ratio:.2f})")
        return None

    @staticmethod
    def _is_dai_ly_text(norm_text):
        """⭐ v24.31: Check text có phải 'Đại Lý' không (fuzzy match)."""
        if not norm_text:
            return False
            
        # ⭐ Chuyển toàn bộ về chữ HOA để đồng bộ hệ thống
        text_upper = norm_text.upper()
        
        # 1. Exact contains
        for kw in DAILY_KEYWORDS:
            if kw in text_upper:
                return True
                
        # 2. Fuzzy — chấp nhận lỗi OCR (l↔i, 1↔l, thiếu ký tự)
        try:
            from difflib import SequenceMatcher
            cleaned = text_upper.replace(' ', '')
            for i in range(max(1, len(cleaned) - 6)):
                for length in (4, 5, 6):
                    chunk = cleaned[i:i+length]
                    if len(chunk) < 4:
                        continue
                    for target in ('DAILY', 'DAILI'):
                        ratio = SequenceMatcher(None, chunk, target).ratio()
                        if ratio >= 0.75:
                            return True
        except Exception:
            pass
        return False

    @staticmethod
    def _is_other_map(norm_text):
        """⭐ v24.31: Check text có match map khác không."""
        if not norm_text:
            return False
        for kw in OTHER_MAP_KEYWORDS:
            if kw in norm_text:
                return True
        return False

    def detect_dai_ly_location(self, frame_bgr, use_ocr=True, save_debug=False):
        """
        ⭐ v24.31: Nâng cấp OCR đa phương pháp + weighted vote + fuzzy match.

        Layer 1: Template matching (nhanh, chính xác khi UI ổn định)
        Layer 2: OCR 5 variants + weighted vote (fallback mạnh)
        Layer 3: So sánh với map khác (chống false positive)
        """
        result = {
            'detected': False,
            'method': None,
            'tmpl_score': 0.0,
            'ocr_text': '',
            'ocr_norm': '',
            'vote_winner': '',
            'vote_score': 0,
            'yellow_ratio': 0.0,
            'is_other_map': False,
        }
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return result

        # ⭐ v24.32: Dùng ROI TÊN MAP riêng (chỉ chữ vàng)
        x1, y1, x2, y2 = ROI_DAILY_NAME_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return result
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return result

        # ── BƯỚC 1: Đếm pixel vàng (metadata) ──
        hsv_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        ym = cv2.inRange(hsv_roi, np.array([12, 90, 120]),
                          np.array([38, 255, 255]))
        total = roi.shape[0] * roi.shape[1]
        result['yellow_ratio'] = float(np.count_nonzero(ym)) / total

        # ── BƯỚC 2: Template matching ──
        template_path = self._resolve_asset_path(TEMPLATE_DAILY_TEXT_PATH)
        if os.path.exists(template_path):
            timg = cv2.imread(template_path, cv2.IMREAD_COLOR)
            if (timg is not None and timg.size > 0
                    and timg.shape[0] <= roi.shape[0]
                    and timg.shape[1] <= roi.shape[1]):
                try:
                    mr = cv2.matchTemplate(roi, timg, cv2.TM_CCOEFF_NORMED)
                    _, mv, _, _ = cv2.minMaxLoc(mr)
                    result['tmpl_score'] = float(mv)
                    if mv >= DAILY_MATCH_THRESHOLD:
                        result['detected'] = True
                        result['method'] = 'template'
                        return result
                except Exception:
                    pass

        # ── BƯỚC 3: OCR đa variant + weighted vote ──
        if not use_ocr or not _TESSERACT_INFO['ok']:
            return result

        try:
            variants = [
                ("yellow_clean", self._preprocess_yellow_clean(roi)),
                ("yellow_loose", self._preprocess_yellow_loose(roi)),
                ("hsv_green",    self._preprocess_coord_hsv_green(roi)),
                ("simple",       self._preprocess_coord_simple(roi, thresh=140)),
                ("gray_raw",     self._preprocess_coord_gray_raw(roi)),
            ]

            votes = {}          # {normalized_text: total_weight}
            all_texts = []

            for idx, (vname, vimg) in enumerate(variants):
                if vimg is None:
                    continue
                weight = DAILY_VARIANT_WEIGHTS.get(idx, 1)

                for lang in ('vie', 'eng'):
                    for psm in ('7', '6'):
                        try:
                            t = pytesseract.image_to_string(
                                vimg, lang=lang,
                                config=f'--psm {psm}').strip()
                            if t:
                                all_texts.append(t)
                                norm = self._normalize_vietnamese_text(t)
                                norm = ''.join(c for c in norm if c.isalnum())
                                if norm:
                                    votes[norm] = votes.get(norm, 0) + weight
                        except Exception:
                            continue

            result['ocr_text'] = ' | '.join(all_texts[:5])

            if not votes:
                return result

            # Chọn text có tổng weight cao nhất
            winner, winner_score = max(votes.items(),
                                        key=lambda kv: kv[1])
            result['vote_winner'] = winner
            result['vote_score'] = winner_score
            result['ocr_norm'] = winner

            # ── BƯỚC 4a: Chống false positive — check map khác ──
            if self._is_other_map(winner):
                result['is_other_map'] = True
                result['detected'] = False
                return result

            # ── BƯỚC 4b: Check "Đại Lý" (fuzzy) ──
            if self._is_dai_ly_text(winner):
                result['detected'] = True
                result['method'] = 'ocr_vote'
                return result

            # ── BƯỚC 4c: Check secondary — quét toàn bộ votes ──
            for text in votes:
                if self._is_dai_ly_text(text):
                    result['detected'] = True
                    result['method'] = 'ocr_vote_secondary'
                    result['vote_winner'] = text
                    return result

        except Exception as e:
            logging.debug(f"[P3 Detect] OCR lỗi: {e}")

        return result

    def wait_for_arrival_at_dai_ly(self, client_mode='LDPLAYER', emu_id=None,
                                    poll_interval=PHASE_4_GATE_INTERVAL,
                                    max_wait=PHASE_4_GATE_MAX_WAIT,
                                    on_tick=None, use_ocr=True, event_pump=None,
                                    ignore_hijack=False):
        start_time = time.time()
        attempt_count = 0
        last_info = None
        none_streak = 0
        while time.time() - start_time < max_wait:
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4_GATE'}
            if not ignore_hijack and is_hijacked(emu_id):
                return {'status': 'HIJACKED', 'phase': 'PHASE_4_GATE',
                        'elapsed': time.time() - start_time,
                        'attempts': attempt_count}
            attempt_count += 1
            frame_bgr = None
            if self.adb_ctrl and emu_id:
                try:
                    frame_bgr = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass
            if client_mode == 'PC_OFFICIAL':
                # ⭐ PC: tên map nằm sát minimap nên phải dùng bộ đọc HUD của
                # P4 Arrival (ROI_DAILY_NAME_720 của bản LD đọc không ra).
                loc = self._read_current_location_2line(frame_bgr) or {}
                norm = loc.get('map_norm') or ''
                if not norm:
                    none_streak += 1
                    # OCR hỏng liên tục (không đọc nổi cả tên map) → đừng treo
                    # P4 thêm 2 phút, trả TIMEOUT rồi để P4 chạy như cũ.
                    if none_streak >= 12:
                        logging.warning(
                            "[P4] ⚠️ OCR tên map không đọc được liên tục → "
                            "bỏ qua cổng chờ Đại Lý")
                        return {'status': 'TIMEOUT', 'phase': 'PHASE_4_GATE',
                                'elapsed': time.time() - start_time,
                                'attempts': attempt_count,
                                'last_info': last_info}
                else:
                    none_streak = 0
                info = {'detected': norm.startswith('DAIL'),
                        'method': 'pc_hud',
                        'map_name': loc.get('map_name') or '',
                        'map_norm': norm,
                        'x': loc.get('x'), 'y': loc.get('y')}
            else:
                info = self.detect_dai_ly_location(frame_bgr, use_ocr=use_ocr)
            last_info = info
            elapsed = time.time() - start_time
            if on_tick:
                try:
                    on_tick(attempt_count, elapsed, info)
                except Exception:
                    pass
            if info['detected']:
                return {'status': 'ARRIVED', 'phase': 'PHASE_4_GATE',
                        'elapsed': elapsed, 'attempts': attempt_count, **info}
            # P6 tự set cờ hijack → dùng sleep riêng để không thoát sớm
            if ignore_hijack:
                self._sleep_p6_only(poll_interval)
            else:
                self._sleep_with_event_pump(poll_interval, event_pump)
        return {'status': 'TIMEOUT', 'phase': 'PHASE_4_GATE',
                'elapsed': time.time() - start_time,
                'attempts': attempt_count, 'last_info': last_info}

    def _is_equipment_grid_empty(self, frame_bgr, debug=False):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return False
        x1, y1, x2, y2 = ROI_EQUIPMENT_GRID_720
        x1 = max(0, x1); y1 = max(0, y1)
        x2 = min(1280, x2); y2 = min(720, y2)
        if x2 <= x1 or y2 <= y1:
            return False
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return False
        hsv_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        _, s, v = cv2.split(hsv_roi)
        mask = ((s > 80) | (v < 130)).astype(np.uint8) * 255
        k = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k, iterations=1)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                        cv2.CHAIN_APPROX_SIMPLE)
        big = [c for c in contours if cv2.contourArea(c) >= 400]
        logging.debug(f"[Phase 4 - Sell] contours lớn={len(big)}")
        return len(big) == 0

    # ================================================================
    # LOCATION VERIFIER
    # ================================================================
    @staticmethod
    def _preprocess_roi_for_ocr(roi_bgr, method="simple_scale", upscale=5.0):
        if roi_bgr is None or roi_bgr.size == 0:
            return None
        try:
            if method == "simple_scale":
                gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                _, gray = cv2.threshold(gray, 0, 255,
                                         cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
                gray = cv2.copyMakeBorder(gray, 20, 20, 20, 20,
                                           cv2.BORDER_CONSTANT, value=255)
                return gray
            elif method == "yellow_green_clean":
                hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
                hue, sat, val = cv2.split(hsv)
                my = cv2.inRange(hue, 10, 45)
                my = cv2.bitwise_and(my, cv2.inRange(sat, 80, 255))
                my = cv2.bitwise_and(my, cv2.inRange(val, 100, 255))
                mg = cv2.inRange(hue, 40, 95)
                mg = cv2.bitwise_and(mg, cv2.inRange(sat, 80, 255))
                mg = cv2.bitwise_and(mg, cv2.inRange(val, 100, 255))
                mask = cv2.bitwise_or(my, mg)
                kc = np.ones((3, 3), np.uint8)
                mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kc, iterations=1)
                ko = np.ones((2, 2), np.uint8)
                mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, ko, iterations=1)
                h, w = mask.shape
                for y in range(h):
                    if np.count_nonzero(mask[y]) > w * 0.75:
                        mask[y] = 0
                for x in range(w):
                    if np.count_nonzero(mask[:, x]) > h * 0.75:
                        mask[:, x] = 0
                out = cv2.bitwise_not(mask)
                out = cv2.resize(out, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                out = cv2.copyMakeBorder(out, 15, 15, 15, 15,
                                          cv2.BORDER_CONSTANT, value=255)
                return out
            elif method == "yellow_green_v2":
                hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
                hue, sat, val = cv2.split(hsv)
                my = cv2.inRange(hue, 15, 40)
                mg = cv2.inRange(hue, 40, 85)
                mask = cv2.bitwise_or(my, mg)
                mask = cv2.bitwise_and(mask, (sat > 100).astype(np.uint8) * 255)
                mask = cv2.bitwise_and(mask, (val > 120).astype(np.uint8) * 255)
                out = cv2.bitwise_not(mask)
                out = cv2.resize(out, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                out = cv2.copyMakeBorder(out, 15, 15, 15, 15,
                                          cv2.BORDER_CONSTANT, value=255)
                return out
            elif method == "gray_inv":
                gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                _, out = cv2.threshold(gray, 0, 255,
                                        cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
                out = cv2.copyMakeBorder(out, 15, 15, 15, 15,
                                          cv2.BORDER_CONSTANT, value=255)
                return out
            else:
                gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, None, fx=upscale, fy=upscale,
                                  interpolation=cv2.INTER_CUBIC)
                return gray
        except Exception:
            return None

    @staticmethod
    def _ocr_multi_lang(roi_gray, langs=('vie', 'eng'),
                        psm_list=('6', '4', '7')):
        results = []
        if not OCR_AVAILABLE or not _TESSERACT_INFO['ok'] or roi_gray is None:
            return results
        for oem in (1, 3):
            for lang in langs:
                for psm in psm_list:
                    try:
                        t = pytesseract.image_to_string(
                            roi_gray, lang=lang,
                            config=f'--psm {psm} --oem {oem}').strip()
                        if t:
                            results.append(t)
                    except Exception:
                        pass
        return results

    @staticmethod
    def _clean_map_name_loose(map_name: str) -> str:
        if not map_name:
            return ""
        map_name = map_name.strip()
        map_name = re.sub(r'^[\W_]+', '', map_name, flags=re.UNICODE)
        map_name = re.sub(r'[\W_]+$', '', map_name, flags=re.UNICODE)
        map_name = re.sub(r'[0-9]', ' ', map_name)
        map_name = re.sub(r'[^A-Za-zÀ-ỹĐđ\s]', ' ', map_name, flags=re.UNICODE)
        tokens = [t for t in map_name.split() if len(t) >= 2]
        return ' '.join(tokens)

    @staticmethod
    def _parse_location_from_text(raw_text):
        if not raw_text:
            return None
        cleaned = normalize_ocr_text(raw_text)
        cleaned = fix_common_ocr_errors(cleaned)
        if ':' in cleaned:
            tail = cleaned.rsplit(':', 1)[-1].strip()
        else:
            tail = cleaned
        coord_patterns = [
            (r"[\(\{\[]\s*(\d{1,4})\s*[,;\.]\s*(\d{1,4})\s*[\)\}\]\]]", "BRACKET_SEP"),
            (r"[\(\{\[]\s*(\d{5,8})\s*[\)\}\]\]]", "BRACKET_CONCAT"),
            (r"\b(\d{1,4})\s*[,;\.]\s*(\d{1,4})\b", "BARE_SEP"),
            (r"\b(\d{1,4})\s+(\d{1,4})\b", "BARE_SPACE"),
        ]
        for src_name, src_text in (("TAIL", tail), ("FULL", cleaned)):
            for pat, label in coord_patterns:
                try:
                    matches = list(re.finditer(pat, src_text, re.UNICODE))
                    if not matches:
                        continue
                    last_match = matches[-1]
                    g1 = last_match.group(1)
                    g2 = (last_match.group(2)
                          if last_match.re.groups >= 2 else None)
                    if label == "BRACKET_CONCAT":
                        coords = split_concatenated_coords(g1)
                        if not coords:
                            continue
                        x_val, y_val = coords
                    else:
                        x_val = int(g1)
                        y_val = int(g2)
                    prefix = src_text[:last_match.start()].strip()
                    prefix = re.sub(r"[\[\{\(]\s*$", "", prefix).strip()

                    # ⭐ BƯỚC MỚI: Bỏ prefix chat [Quân đoàn] TênNV:
                    # VD: "[Quân đoàn] Warlord: Miêu Cương" → "Miêu Cương"
                    if ':' in prefix:
                        # Lấy phần SAU dấu ':' cuối cùng
                        prefix = prefix.rsplit(':', 1)[-1].strip()
                    # Bỏ prefix "[Quân đoàn]" nếu không có dấu ':'
                    prefix = re.sub(r'^\[[^\]]+\]\s*', '', prefix).strip()
                    # Bỏ các từ chat rác phổ biến
                    for junk in ('Quan doan', 'QUAN DOAN',
                                 'The gioi', 'THE GIOI',
                                 'Mat', 'MAT', 'To doi', 'TO DOI'):
                        if prefix.startswith(junk):
                            prefix = prefix[len(junk):].strip()

                    map_name = TeamManager._clean_map_name_loose(prefix)
                    return {'map_name': map_name,
                            'map_norm': (normalize_map_name(map_name)
                                         if map_name else ''),
                            'x': x_val, 'y': y_val}
                except Exception:
                    pass
        extra_patterns = [
            (r"[\(\[]\s*(\d{1,4})\s*[,;\.]\s*(\d{1,4})", "OPEN_BRACKET"),
            (r"(\d{1,4})\s*[,;\.]\s*(\d{1,4})", "ANY_SEP"),
        ]
        for pat, label in extra_patterns:
            try:
                matches = list(re.finditer(pat, tail, re.UNICODE))
                if matches:
                    last = matches[-1]
                    x_val = int(last.group(1))
                    y_val = int(last.group(2))
                    prefix = tail[:last.start()].strip()
                    prefix = re.sub(r"[\[\{\(]\s*$", "", prefix).strip()
                    map_name = TeamManager._clean_map_name_loose(prefix)
                    return {'map_name': map_name,
                            'map_norm': (normalize_map_name(map_name)
                                         if map_name else ''),
                            'x': x_val, 'y': y_val}
            except Exception:
                pass
        return None

    def _read_location_from_roi(self, frame_bgr, roi_box, label=""):
        if not OCR_AVAILABLE or not _TESSERACT_INFO['ok']:
            return None
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None
        roi = self._crop_roi_720p(frame_bgr, roi_box)
        if roi is None or roi.size == 0:
            return None
        methods = ["simple_scale", "yellow_green_clean",
                   "yellow_green_v2", "gray_inv"]
        for method in methods:
            gray = self._preprocess_roi_for_ocr(roi, method=method)
            if gray is None:
                continue
            ocr_results = self._ocr_multi_lang(gray)
            for ocr_text in ocr_results:
                parsed = self._parse_location_from_text(ocr_text)
                if parsed:
                    return parsed
        return None

    def _read_current_location_2line(self, frame_bgr):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return None

        # ══════════════════════════════════════════════════════
        # 1. ĐỌC TÊN MAP (Chỉ dùng 1 bộ lọc Vàng mạnh nhất)
        # ══════════════════════════════════════════════════════
        name_text = ""
        name_roi = self._crop_roi_720p(frame_bgr, ROI_CURRENT_NAME_720)
        if name_roi is not None and name_roi.size > 0:
            try:
                # Lọc Vàng — nới nhẹ dải màu vì chữ trong khung đỏ tối
                hsv = cv2.cvtColor(name_roi, cv2.COLOR_BGR2HSV)
                mask_y = cv2.inRange(hsv, np.array([12, 80, 90]), np.array([45, 255, 255]))

                # Đảo ngược (chữ đen nền trắng) và phóng to.
                # KHÔNG blur/threshold: chữ cao ~10px, làm mịn sẽ dính nét
                # (vd. 'MIÊU CƯƠNG' → 'MIHONRB') khiến OCR trả rỗng.
                v_img = cv2.bitwise_not(mask_y)
                v_img = cv2.resize(v_img, None, fx=8.0, fy=8.0, interpolation=cv2.INTER_CUBIC)
                v_img = cv2.copyMakeBorder(v_img, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255)

                # ⭐ Đã đổi lại dùng tiếng Việt để bắt đúng dấu
                results = self._run_ocr(v_img, langs=('vie', 'eng'), psm_list=(7,), oem_list=(1,))
                if results:
                    raw_text = results[0][3]
                    logging.info(f"[OCR MapName] Đọc thô: '{raw_text}'")
                    
                    # ⭐ Dùng Fuzzy match để tìm Map chuẩn từ danh sách
                    matched_map = self.find_best_map_match(raw_text, ALL_MAP_NAMES, threshold=0.65)
                    
                    if matched_map:
                        name_text = normalize_map_name(matched_map)
                    else:
                        # Fallback nếu không tìm thấy trong danh sách
                        no_accent = strip_diacritics(raw_text)
                        cleaned = re.sub(r'[^A-Za-z]', '', no_accent).upper()
                        if len(cleaned) >= 3:
                            name_text = cleaned
            except Exception as e:
                logging.error(f"Lỗi OCR MapName: {e}")

        # ══════════════════════════════════════════════════════
        # 2. ĐỌC TỌA ĐỘ (Chỉ dùng 1 bộ lọc Xanh mạnh nhất)
        # ══════════════════════════════════════════════════════
        coords = None
        coord_roi = self._crop_roi_720p(frame_bgr, ROI_CURRENT_COORD_720)
        if coord_roi is not None and coord_roi.size > 0:
            try:
                hsv = cv2.cvtColor(coord_roi, cv2.COLOR_BGR2HSV)
                # Chỉ lấy màu xanh lá sáng
                mask_g = cv2.inRange(hsv, np.array([35, 100, 130]), np.array([95, 255, 255]))
                
                # ⭐ BỎ DILATE, TĂNG SCALE LÊN 10 LẦN ĐỂ NÉT CHỮ MẢNH HƠN
                v_img = cv2.resize(mask_g, None, fx=10.0, fy=10.0, interpolation=cv2.INTER_CUBIC)
                
                # Đảo ngược thành chữ đen nền trắng
                v_img = cv2.bitwise_not(v_img)
                v_img = cv2.copyMakeBorder(v_img, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)

                # ⭐ BỎ PSM 6, CHỈ DÙNG PSM 7 VÀ 8
                results = self._run_ocr(v_img, langs=('eng',), psm_list=(7, 8), oem_list=(3,), whitelist='0123456789,.()')
                if results:
                    raw_text = results[0][3]
                    logging.info(f"[OCR Coord] Đọc thô: '{raw_text}'")
                    c = extract_coords_from_text(raw_text)
                    # ⭐ Mở rộng giới hạn tọa độ lên 999
                    if c and 0 <= c[0] <= 999 and 0 <= c[1] <= 999:
                        coords = c
            except Exception as e:
                logging.error(f"Lỗi OCR Coord: {e}")

        # ══════════════════════════════════════════════════════
        # 3. FALLBACK: đọc từ dòng Chat (chữ nét nhất trên màn hình)
        # Chỉ dùng khi HUD ở góc phải đọc không ra.
        # ⚠️ Tên map lấy từ chat là toạ độ ĐÍCH đã gửi trước đó, không phải
        # vị trí hiện tại → phải ghi lại nguồn để chỗ khác không dùng nhầm
        # (bug: P2 lưu bãi train = toạ độ HUD + tên map trong chat).
        # ══════════════════════════════════════════════════════
        name_source = 'hud' if name_text else 'none'
        if not name_text or not coords:
            try:
                # Bước rẻ: 1 lần OCR xám trên dòng chat (chữ rất nét).
                chat_loc = self._quick_read_chat_location(frame_bgr)
                if not chat_loc:
                    # Bước đắt: nhiều bộ lọc × nhiều lang (chỉ khi cần).
                    chat_loc = self._read_location_from_roi(
                        frame_bgr, ROI_FIRST_CHAT_LINE_720, label="Chat")
            except Exception as e:
                chat_loc = None
                logging.debug(f"[OCR Chat fallback] Lỗi: {e}")
            if chat_loc:
                logging.info(
                    f"[OCR Chat fallback] Map='{chat_loc.get('map_name')}' "
                    f"| Toạ độ=({chat_loc.get('x')}, {chat_loc.get('y')})")
                if not name_text and chat_loc.get('map_name'):
                    name_text = chat_loc['map_name']
                    name_source = 'chat'
                if not coords and chat_loc.get('x', -1) >= 0:
                    coords = (chat_loc['x'], chat_loc['y'])

        # ══════════════════════════════════════════════════════
        # 4. TRẢ KẾT QUẢ
        # ══════════════════════════════════════════════════════
        if not name_text and not coords:
            return None

        final_name = name_text
        final_norm = normalize_map_name(name_text) if name_text else ""
        
        if not final_name and self._cached_map_name:
            final_name = self._cached_map_name
            final_norm = self._cached_map_norm or ""
            name_source = 'cache'
        if name_text:
            self._cached_map_name = name_text
            self._cached_map_norm = final_norm
            
        fx, fy = coords if coords else (-1, -1)
        
        return {'map_name': final_name, 'map_norm': final_norm,
                'x': fx, 'y': fy, 'name_source': name_source}

    def read_chat_target_location(self, emulator_id=None, frame_bgr=None):
        if frame_bgr is None and self.adb_ctrl and emulator_id:
            try:
                frame_bgr = self.adb_ctrl.screencap(emulator_id)
            except Exception:
                pass
        if frame_bgr is None:
            return None
        return self._read_location_from_roi(
            frame_bgr, ROI_FIRST_CHAT_LINE_720, label="Chat")

    def read_current_location(self, frame_bgr):
        return self._read_current_location_2line(frame_bgr)

    def wait_for_arrival_at_target_location(
            self, target_location, emulator_id=None,
            poll_interval=PHASE_4_ARRIVAL_POLL_INTERVAL,
            max_wait=PHASE_4_ARRIVAL_MAX_WAIT,
            post_match_wait=PHASE_4_ARRIVAL_POST_MATCH_WAIT,
            event_pump=None, on_tick=None):
        if not target_location:
            return {'status': 'SKIPPED', 'reason': 'NO_TARGET',
                    'matched': False, 'target_location': None,
                    'last_current_location': None,
                    'elapsed': 0.0, 'attempts': 0}
        tmn = target_location.get('map_norm', '')
        tx = target_location['x']
        ty = target_location['y']
        self._cached_map_name = None
        self._cached_map_norm = None
        start_time = time.time()
        attempt_count = 0
        last_current = None
        is_matched = False
        # ⭐ Theo dõi "đứng yên" — 2 poll liên tiếp cùng tọa độ → ARRIVED
        last_stuck_coord = None       # Tọa độ poll trước
        stuck_count = 0               # Đếm số poll liên tiếp cùng tọa độ
        STUCK_COUNT_THRESHOLD = 2     # = 2 → poll 3 cùng tọa độ → ARRIVED
        STUCK_TIMEOUT = 30.0          # Fallback: 30s không đổi → thoát (dự phòng)
        stuck_start_time = time.time()
        while time.time() - start_time < max_wait:
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4_ARRIVAL'}
            # ⭐ v23.42: Thoát ngay khi bị P6 HIJACK (Trọng Thương)
            if is_hijacked():
                logging.info(
                    "[Arrival] ⚡ Bị HIJACK — thoát chờ arrival")
                return {'status': 'HIJACKED', 'phase': 'PHASE_4_ARRIVAL'}
            attempt_count += 1
            frame_bgr = None
            if self.adb_ctrl and emulator_id:
                try:
                    frame_bgr = self.adb_ctrl.screencap(emulator_id)
                except Exception:
                    pass
            cur = self.read_current_location(frame_bgr)
            last_current = cur

            # ⭐ CHECK ĐỨNG YÊN — chỉ đếm khi MAP đã khớp target
            # (an toàn: nhân vật đứng yên ở map khác không bị coi là đến đích)
            if cur:
                cur_coord = (cur.get('x'), cur.get('y'))
                cur_map_ok = (map_names_match(cur.get('map_norm', ''), tmn) if tmn else True)

                if last_stuck_coord is not None:
                    dx_stuck = abs(cur_coord[0] - last_stuck_coord[0])
                    dy_stuck = abs(cur_coord[1] - last_stuck_coord[1])
                    # ⭐ Cho phép sai số 2px (tránh OCR nhảy số lắt nhắt)
                    if dx_stuck <= 2 and dy_stuck <= 2:
                        stuck_count += 1
                        stuck_duration = time.time() - stuck_start_time
                        
                        # ⭐ Đứng yên nhưng phải đúng Map mới tính là đến nơi
                        if stuck_count >= STUCK_COUNT_THRESHOLD and cur_map_ok:
                            logging.warning(
                                f"[Arrival] ⚠️ Đứng yên {stuck_count + 1} poll liên tiếp "
                                f"tại {cur_coord} → coi như đã đến đích")
                            return {'status': 'STUCK', 'elapsed': time.time() - start_time,
                                    'attempts': attempt_count, 'target_location': target_location,
                                    'last_current_location': last_current, 'stuck_coord': cur_coord,
                                    'stuck_duration': stuck_duration, 'stuck_count': stuck_count, 'matched': False}
                                    
                        if stuck_duration >= STUCK_TIMEOUT:
                            logging.warning(
                                f"[Arrival] ⚠️ Đứng yên > {STUCK_TIMEOUT}s tại {cur_coord} → thoát sớm")
                            return {'status': 'STUCK', 'elapsed': time.time() - start_time,
                                    'attempts': attempt_count, 'target_location': target_location,
                                    'last_current_location': last_current, 'stuck_coord': cur_coord,
                                    'stuck_duration': stuck_duration, 'stuck_count': stuck_count, 'matched': False}
                    else:
                        last_stuck_coord = cur_coord
                        stuck_count = 0
                        stuck_start_time = time.time()
                else:
                    last_stuck_coord = cur_coord
                    stuck_count = 0
                    stuck_start_time = time.time()
            else:
                # cur=None (OCR fail) → reset để tránh false-positive
                last_stuck_coord = None
                stuck_count = 0
                stuck_start_time = time.time()

            if cur:
                map_ok = (map_names_match(cur.get('map_norm', ''), tmn)
                          if tmn else True)
                cur_x, cur_y = cur['x'], cur['y']
                if map_ok and (cur_x != tx or cur_y != ty):
                    sub_x, sub_y = try_digit_substitutions(
                        (cur_x, cur_y), tx, ty)
                    if (sub_x, sub_y) != (cur_x, cur_y):
                        cur_x, cur_y = sub_x, sub_y
                        cur['x'] = cur_x
                        cur['y'] = cur_y
                dx = cur_x - tx
                dy = cur_y - ty
                coord_ok = (abs(dx) <= COORD_TOLERANCE
                            and abs(dy) <= COORD_TOLERANCE)
                # ⭐ STRICT MATCH — chỉ match khi lệch ≤ COORD_TOLERANCE
                # Bỏ loose fallback 40px để đảm bảo nhân vật ở ĐÚNG vị trí
                is_matched = map_ok and coord_ok
                # ⚠️ Fallback rất hẹp: chỉ nhân nhượng khi map khớp + lệch ≤ 2px
                # (để bù sai số làm tròn khi OCR đọc số)
                if not is_matched and map_ok:
                    loose_ok = (abs(dx) <= 2 and abs(dy) <= 2)
                    if loose_ok:
                        logging.info(
                            f"[Arrival] ⚠️ Map khớp, coord lệch ({dx:+d},{dy:+d}) "
                            f"nhưng ≤2px → coi như ARRIVED (sai số làm tròn)")
                        is_matched = True
                # ⭐ v24.5: Hạ xuống DEBUG — chống spam log khi nhiều acc
                # ⭐ Đổi từ DEBUG sang INFO để bạn thấy nó đang đọc tọa độ
                logging.info(
                    f"[Arrival] Poll #{attempt_count}: "
                    f"cur='{cur.get('map_name')}' ({cur_x},{cur_y}) | "
                    f"target='{tmn}' ({tx},{ty}) | "
                    f"dx={dx:+d} dy={dy:+d} | "
                    f"map_ok={map_ok} coord_ok={coord_ok} → matched={is_matched}")
            else:
                is_matched = False
                logging.debug(
                    f"[Arrival] Poll #{attempt_count}: "
                    f"cur=None (OCR fail) → matched=False")
            elapsed = time.time() - start_time
            if on_tick:
                try:
                    on_tick(attempt_count, elapsed, cur, is_matched)
                except Exception:
                    pass
            if is_matched:
                break
            self._sleep_with_event_pump(poll_interval, event_pump)
        if not is_matched:
            return {'status': 'TIMEOUT',
                    'elapsed': time.time() - start_time,
                    'attempts': attempt_count,
                    'target_location': target_location,
                    'last_current_location': last_current,
                    'matched': False}
        if post_match_wait > 0:
            self._sleep_with_event_pump(post_match_wait, event_pump)
        return {'status': 'ARRIVED',
                'elapsed': time.time() - start_time,
                'attempts': attempt_count,
                'target_location': target_location,
                'last_current_location': last_current,
                'matched': True}

    # ================================================================
    # PHASE 4 BRANCH + POST ARRIVAL
    # ================================================================
    def _try_phase_4_branch_teleport(self, client_mode='LDPLAYER',
                                      emu_id=None, event_pump=None):
        logging.info("[P4 Branch] 🔍 Bắt đầu đọc Chat để check Map Teleport...")
        
        chat_info = self.read_chat_target_location(emulator_id=emu_id)
        if not chat_info:
            logging.warning("[P4 Branch] ⏭ Bỏ qua Teleport: Không đọc được toạ độ từ Chat (có thể chat đã đóng hoặc OCR fail).")
            return None
            
        map_norm = (chat_info.get('map_norm') or '').strip().upper()
        logging.info(f"[P4 Branch] 📖 Đọc được từ Chat: Map='{chat_info.get('map_name')}' (Norm: '{map_norm}') | Toạ độ: ({chat_info.get('x')}, {chat_info.get('y')})")
        
        matched_key = None
        for key in PHASE_4_BRANCH_FINAL_STEPS.keys():
            if key in map_norm:
                matched_key = key
                break
                
        if matched_key is None:
            logging.info(f"[P4 Branch] ⏭ Bỏ qua Teleport: Map '{map_norm}' không có trong danh sách hỗ trợ.")
            return None
            
        final_steps = PHASE_4_BRANCH_FINAL_STEPS[matched_key]
        logging.info(f"[P4 Branch] ⭐ MATCH Map '{matched_key}' → BẮT ĐẦU TELEPORT!")
        
        for cx, cy, delay in PHASE_4_BRANCH_COMMON_PRE:
            if is_global_stop():
                return {'matched': matched_key, 'final_steps': final_steps,
                        'final_count': len(final_steps), 'stopped': True}
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            if delay > 0:
                self._sleep_with_event_pump(delay, event_pump)
            elif cx == 970 and cy == 381:
                # ⭐ Stuck Detection cho bước chọn trạm đích trên Mini Map
                logging.info("[P4 Teleport] 🏃 Chạy tới trạm đích — Stuck Detection (threshold=2)...")
                
                # Lấy target_location từ chat (nếu có) để hàm biết map đích
                _target_loc = getattr(self, '_current_train_target', None)
                
                self.wait_for_arrival_stuck_only(
                    emulator_id=emu_id, poll_interval=2.0, event_pump=event_pump,
                    target_location=_target_loc, click_rescue_coord=(632, 700),
                    stuck_threshold=2, max_wait=None, check_daily_rescue=True,
                    client_mode=client_mode)
                
        for idx, (fcx, fcy, fdelay) in enumerate(final_steps, start=1):
            if is_global_stop():
                break
            self._tap_at_720p(fcx, fcy, client_mode, emu_id)
            if fdelay > 0:
                self._sleep_with_event_pump(fdelay, event_pump)
                
        logging.info(f"[P4 Branch] ✅ Đã click xong các trạm Teleport cho Map '{matched_key}'")
        return {'matched': matched_key, 'final_steps': final_steps,
                'final_count': len(final_steps)}

    def execute_post_arrival_steps(self, client_mode='LDPLAYER',
                                    emu_id=None, event_pump=None):
        clicks_done = []
        for idx, (cx, cy, delay_after) in enumerate(POST_ARRIVAL_STEPS, start=1):
            if is_global_stop():
                break
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            clicks_done.append((cx, cy))
            if delay_after > 0:
                self._sleep_with_event_pump(delay_after, event_pump)
        return {'status': 'SUCCESS', 'clicks': clicks_done,
                'count': len(clicks_done)}

    def wait_for_arrival_stuck_only(self, emulator_id=None, poll_interval=3.0, event_pump=None, target_location=None, click_rescue_coord=(632, 649), stuck_threshold=3, max_wait=1000.0, check_daily_rescue=True, ignore_hijack=False, client_mode='LDPLAYER', require_map_norm=None):
        attempt_count = 0
        last_stuck_coord = None
        stuck_count = 0
        ocr_fail_clicked = False
        none_streak = 0

        start_wait_time = time.time()
        STUCK_COUNT_THRESHOLD_OCR_FAIL = 4
        STUCK_COUNT_THRESHOLD_AFTER_CLICK = 2
        STUCK_COUNT_THRESHOLD_NORMAL = stuck_threshold
        NONE_STREAK_MAX = max(12, int(60.0 / max(poll_interval, 0.5)))   # poll liên tiếp không đọc được vị trí → thoát (tối thiểu ~60s cho màn hình loading)

        target_x = target_location.get('x', -1) if target_location else -1
        target_y = target_location.get('y', -1) if target_location else -1
        target_map_norm = target_location.get('map_norm', '') if target_location else ''

        def _require_ok(cur):
            """Chỉ nhận ARRIVED khi map hiện tại khớp map yêu cầu (nếu có).

            Map đọc từ chat/cache là toạ độ ĐÍCH chứ không phải vị trí hiện
            tại → không được dùng để xác nhận đã tới nơi.
            """
            if not require_map_norm:
                return True
            if (cur.get('name_source', 'hud') != 'hud'):
                return False
            return map_names_match(cur.get('map_norm', ''),
                                   normalize_map_name(require_map_norm))

        while True:
            if is_global_stop(): return {'status': 'STOPPED', 'stuck_count': stuck_count}
            if not ignore_hijack and is_hijacked(): return {'status': 'HIJACKED', 'stuck_count': stuck_count}
            if is_disconnected(emulator_id): return {'status': 'DISCONNECTED', 'stuck_count': stuck_count}
            
            if max_wait is not None and time.time() - start_wait_time > max_wait:
                logging.warning(f"[Arrival] ⏱️ Timeout {max_wait}s — trả về TIMEOUT")
                return {'status': 'TIMEOUT', 'stuck_count': stuck_count, 'last_current_location': None}
            
            attempt_count += 1
            frame_bgr = self.adb_ctrl.screencap(emulator_id) if self.adb_ctrl else None
            cur = self.read_current_location(frame_bgr)

            if cur:
                none_streak = 0
                cur_map_name = cur.get('map_name', '')
                cur_map_norm = cur.get('map_norm', '')
                cur_coord = (cur.get('x'), cur.get('y'))
                is_ocr_fail = (cur_coord[0] == -1 or cur_coord[1] == -1)

                # CASE 3: SO SÁNH CẢ TÊN MAP + TỌA ĐỘ ĐÍCH (Chốt tuyệt đối 100%)
                if not is_ocr_fail and target_x != -1 and target_y != -1:
                    dx = abs(cur_coord[0] - target_x)
                    dy = abs(cur_coord[1] - target_y)
                    is_map_match = map_names_match(cur_map_norm, normalize_map_name(target_map_norm)) if target_map_norm else True
                    
                    if dx == 0 and dy == 0 and is_map_match:
                        logging.warning(f"[Arrival] 🎯 CASE 3: TRÙNG KHỚP 100% TỌA ĐỘ ĐÍCH ({cur_coord[0]},{cur_coord[1]}) tại Map '{cur_map_name}' → ĐÃ ĐẾN BÃI TRAIN!")
                        return {'status': 'ARRIVED', 'last_current_location': cur, 'stuck_count': stuck_count}
                
                # CASE 1 & 2: XỬ LÝ ĐỨNG YÊN
                if is_ocr_fail:
                    # CASE 2: OCR LỖI TỌA ĐỘ
                    cur_state = (cur_map_name, -1, -1)
                    if last_stuck_coord == cur_state:
                        stuck_count += 1
                        if not ocr_fail_clicked and stuck_count >= STUCK_COUNT_THRESHOLD_OCR_FAIL:
                            logging.warning(f"[Arrival] ⚠️ OCR lỗi {stuck_count} lần → Click {click_rescue_coord} cứu hộ...")
                            self._tap_at_720p(click_rescue_coord[0], click_rescue_coord[1], client_mode, emulator_id)
                            ocr_fail_clicked = True
                            stuck_count = 0
                            last_stuck_coord = None
                            self._sleep_with_event_pump(1.5, event_pump)
                            continue 
                            
                        if ocr_fail_clicked and stuck_count >= STUCK_COUNT_THRESHOLD_AFTER_CLICK:
                            if _require_ok(cur):
                                logging.warning(f"[Arrival] ⚠️ Sau cứu hộ vẫn lỗi thêm {stuck_count} lần → Đã đến bãi!")
                                return {'status': 'ARRIVED', 'last_current_location': cur, 'stuck_count': stuck_count}
                            logging.warning(
                                f"[Arrival] ⚠️ Đứng yên {stuck_count} lần nhưng map hiện tại "
                                f"'{cur_map_name}' ≠ map đích '{require_map_norm}' → chưa tới nơi, chờ tiếp")
                            last_stuck_coord = None
                            stuck_count = 0
                    else:
                        last_stuck_coord = cur_state
                        stuck_count = 0
                else:
                    # CASE 1: ĐỌC TỌA ĐỘ BÌNH THƯỜNG
                    ocr_fail_clicked = False  
                    
                    if last_stuck_coord is not None and isinstance(last_stuck_coord, tuple) and len(last_stuck_coord) == 2:
                        if abs(cur_coord[0] - last_stuck_coord[0]) <= 2 and abs(cur_coord[1] - last_stuck_coord[1]) <= 2:
                            stuck_count += 1
                            if stuck_count >= STUCK_COUNT_THRESHOLD_NORMAL:
                                if _require_ok(cur):
                                    logging.warning(f"[Arrival] ⚠️ Đứng yên tại {cur_coord} → Đã đến bãi!")
                                    return {'status': 'ARRIVED', 'last_current_location': cur, 'stuck_count': stuck_count}
                                logging.warning(
                                    f"[Arrival] ⚠️ Đứng yên {stuck_count} lần tại '{cur_map_name}' "
                                    f"nhưng chưa phải map đích '{require_map_norm}' → chờ tiếp")
                                stuck_count = 0
                        else:
                            last_stuck_coord = cur_coord
                            stuck_count = 0
                    else:
                        last_stuck_coord = cur_coord
                        stuck_count = 0
                        
                # Log hiển thị
                if is_ocr_fail:
                    thresh = STUCK_COUNT_THRESHOLD_AFTER_CLICK if ocr_fail_clicked else STUCK_COUNT_THRESHOLD_OCR_FAIL
                    status_str = f"OCR_LỖI({stuck_count}/{thresh})"
                else:
                    status_str = f"BÌNH_THƯỜNG({stuck_count}/{STUCK_COUNT_THRESHOLD_NORMAL})"
                    
                logging.info(f"[Arrival] Poll #{attempt_count}: Map='{cur_map_name}' ({cur_coord[0]},{cur_coord[1]}) | {status_str}")
            else:
                last_stuck_coord = None; stuck_count = 0
                none_streak += 1
                logging.warning(
                    f"[Arrival] Poll #{attempt_count}: cur=None "
                    f"({none_streak}/{NONE_STREAK_MAX})")
                if none_streak >= NONE_STREAK_MAX:
                    logging.warning(
                        f"[Arrival] ⚠️ Không đọc được vị trí {none_streak} lần liên tiếp "
                        "→ trả về TIMEOUT")
                    return {'status': 'TIMEOUT', 'stuck_count': stuck_count,
                            'last_current_location': None}
                
            self._sleep_with_event_pump(poll_interval, event_pump)

    def _execute_phoban_flow(self, client_mode, emu_id, event_pump, train_spot_text, phoban_config):
        """
        ⭐ v25.5: Luồng 12 bước riêng cho Phó Bản (Dùng config linh hoạt)
        """
        name = phoban_config.get("name_display", "Phó Bản")
        logging.warning(f"[Phó Bản] 🏯 Bắt đầu luồng 12 bước cho [{name}]. Train spot: {train_spot_text}")
        
        # Bước 1: Mở chat
        self._tap_at_720p(425, 673, client_mode, emu_id)
        self._sleep_with_event_pump(1.0, event_pump)
        
        # Bước 2: Gõ lệnh đến Cổng Phó Bản (Đọc từ config)
        self._tap_at_720p(76, 555, client_mode, emu_id)
        self._sleep_with_event_pump(0.3, event_pump)
        self._type_text(phoban_config["goto_npc_cmd"], client_mode, emu_id)
        self._sleep_with_event_pump(1.0, event_pump)
        
        # Bước 3: Gửi
        self._tap_at_720p(365, 518, client_mode, emu_id)
        self._sleep_with_event_pump(0.5, event_pump)
        
        # Bước 4: Đóng chat
        self._tap_at_720p(409, 107, client_mode, emu_id)
        self._sleep_with_event_pump(0.5, event_pump)
        
        # Bước 5: Click link di chuyển đến Cổng
        self._tap_at_720p(632, 700, client_mode, emu_id)
        # ⭐ v25.6: Chờ 5s lấy đà, rồi Stuck Detection thay vì Sleep cố định
        self._sleep_with_event_pump(5.0, event_pump)
        logging.info(f"[Phó Bản] 🏃 Chạy tới NPC cổng — Stuck Detection (threshold=2)...")
        arrival_npc = self.wait_for_arrival_stuck_only(
            emulator_id=emu_id, poll_interval=2.0, event_pump=event_pump,
            target_location=None, click_rescue_coord=(632, 700),
            stuck_threshold=2,
            max_wait=None,
            check_daily_rescue=False,
            client_mode=client_mode)
        if arrival_npc.get('status') in ('STOPPED', 'HIJACKED', 'DISCONNECTED'):
            return arrival_npc
        logging.info(f"[Phó Bản] ✅ Đã tới NPC cổng (status={arrival_npc.get('status')})")
        
        # Bước 6: Mở NPC Cổng Phó Bản (Đọc từ config)
        self._tap_at_720p(phoban_config["npc_coord"][0], phoban_config["npc_coord"][1], client_mode, emu_id)
        self._sleep_with_event_pump(phoban_config["wait_after_npc"], event_pump)
        
        # Bước 7: Click vào map Phó bản (Đọc từ config)
        self._tap_at_720p(phoban_config["enter_coord"][0], phoban_config["enter_coord"][1], client_mode, emu_id)
        self._sleep_with_event_pump(phoban_config["wait_after_enter"], event_pump)
        
        # Bước 8: Mở chat (trong Phó bản)
        self._tap_at_720p(425, 673, client_mode, emu_id)
        self._sleep_with_event_pump(1.0, event_pump)
        
        # Bước 9: Gõ lệnh Train spot đã lưu
        self._tap_at_720p(76, 555, client_mode, emu_id)
        self._sleep_with_event_pump(0.3, event_pump)
        self._type_text(train_spot_text, client_mode, emu_id)
        self._sleep_with_event_pump(1.0, event_pump)
        
        # Bước 10: Gửi
        self._tap_at_720p(365, 518, client_mode, emu_id)
        self._sleep_with_event_pump(0.5, event_pump)
        
        # Bước 11: Đóng chat
        self._tap_at_720p(409, 107, client_mode, emu_id)
        self._sleep_with_event_pump(0.5, event_pump)
        
        # Bước 12: Click link di chuyển đến vị trí đánh quái
        self._tap_at_720p(632, 700, client_mode, emu_id)
        # ⭐ v25.6: Chờ 5s lấy đà, rồi Stuck Detection (threshold=2, KHÔNG timeout)
        self._sleep_with_event_pump(5.0, event_pump)
        logging.info(f"[Phó Bản] 🏃 Chạy tới bãi train — Stuck Detection (threshold=2, no timeout)...")
        arrival = self.wait_for_arrival_stuck_only(
            emulator_id=emu_id, poll_interval=3.0, event_pump=event_pump,
            target_location=None, click_rescue_coord=(632, 700),
            stuck_threshold=2,
            max_wait=None,
            check_daily_rescue=False,
            client_mode=client_mode)
            
        if arrival.get('status') == 'ARRIVED':
            logging.warning(f"[Phó Bản] ✅ Đã đến vị trí train trong {name}!")
            self.execute_post_arrival_steps(client_mode, emu_id, event_pump)
            
        return arrival

    def wait_and_click_phase_4(self, client_mode='LDPLAYER', emu_id=None,
                                event_pump=None,
                                on_chat_target_found=None,
                                on_arrival_done=None,     # ⭐ v24.2
                                on_map_changed=None,
                                on_money_read=None,
                                arrival_poll_interval=2.0,   # ⭐ v24.5
                                on_p4_release=None,       # ⭐ v27.x: release P4 lock sớm sau B10
                                auto_healing=False,       # ⭐ MỚI: Cờ Trị liệu
                                    **_ignored):
        # ⭐ PC: nhân vật vừa hồi sinh ở Địa Phủ, chỉ tự chạy về Đại Lý sau khi
        # P6 lên ngựa + bấm link chat. Phải đợi HUD hiện Đại Lý rồi mới bấm
        # toạ độ bán đồ, nếu không sẽ click vào khoảng không ở Địa Phủ.
        if client_mode == 'PC_OFFICIAL':
            logging.warning("[P4] 🧭 Chờ nhân vật về Đại Lý trước khi bán...")
            gate = self.wait_for_arrival_at_dai_ly(
                client_mode=client_mode, emu_id=emu_id,
                poll_interval=3.0, max_wait=120.0,
                use_ocr=True, event_pump=event_pump)
            gstat = gate.get('status')
            if gstat in ('STOPPED', 'HIJACKED', 'DISCONNECTED'):
                return {'status': gstat, 'phase': 'PHASE_4', 'clicks': []}
            if gstat == 'ARRIVED':
                logging.warning(
                    f"[P4] ✅ Đã về Đại Lý sau {gate.get('elapsed', 0):.0f}s")
            else:
                logging.warning(
                    f"[P4] ⚠️ Chờ Đại Lý quá {gate.get('elapsed', 0):.0f}s "
                    "— vẫn thử bán (có thể OCR trượt)")

        # ⭐ Báo map bắt đầu Phase 4 = Đại Lý
        if on_map_changed is not None:
            try:
                on_map_changed("Đại Lý")
            except Exception:
                pass

        clicks = []
        for step_index, (cx, cy, delay) in enumerate(PHASE_4_SHORT_STEPS, start=1):
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4', 'clicks': clicks}
            self._tap_at_720p(cx, cy, client_mode, emu_id)
            clicks.append((cx, cy))
            if delay > 0:
                self._sleep_with_event_pump(delay, event_pump)

        # === Mở shop bán ===
        osx, osy = COORD_PHASE_4_OPEN_SELL_BTN_720
        self._tap_at_720p(osx, osy, client_mode, emu_id)
        clicks.append((osx, osy))
        # ⭐ v24.28: jitter_mode='upper' → 4.0s → 4.0–5.4s (không xuống <4.0s)
        self._sleep_with_event_pump(PHASE_4_OPEN_SELL_DELAY, event_pump,
                                     jitter_mode='upper')

        # Mốc "before" phải đọc NGAY LÚC NÀY: ví trong panel bán chỉ hiện
        # khi panel đang mở, nên phải mở xong rồi mới đọc.
        logging.info("[Money] 🔍 Đọc ví ngay trước khi bán (3×1.5s)...")
        gold_read = self.read_gold_with_retry(emu_id, tries=3, interval=1.5)
        if gold_read is None:
            money_before_gold = 0
            money_before_reliable = False
            logging.warning(
                "[Money] ⚠️ Không đọc được ví trước khi bán — "
                "sẽ KHÔNG emit callback sau khi bán (tránh ghi sai UI)")
        else:
            money_before_gold = gold_read
            money_before_reliable = True

        # === Loop bán — VÔ HẠN cho đến khi grid rỗng hoặc user bấm Stop ===
        sx, sy = COORD_PHASE_4_SELL_LOOP_CLICK_720
        sell_attempts = 0
        sell_success = False
        gold_after = None   # ⭐ v24.27
        # ⭐ Đọc ví trong lúc bán: panel "Bỏ Lương" chắc chắn đang mở nên
        # luôn đọc được; giữ mốc mới nhất phòng khi game đóng panel lúc
        # grid rỗng (đọc "sau bán" sẽ không thấy footer ví nữa).
        wallet_last_ok = None
        last_wallet_poll = 0.0
        WALLET_POLL_INTERVAL = 1.0

        # ⭐ v27.x: Tối ưu CPU - Chỉ Poll check túi đồ 3s/lần
        last_check_time = time.time()
        CHECK_INTERVAL = 3.0
        sell_started_at = time.time()

        while not is_global_stop():
            # ⭐ P6 (Trọng Thương) / mất kết nối giữa lúc bán:
            # mọi tap bị chặn ngầm khi hijack → vòng lặp quay vô hạn mà
            # không bán được gì (triệu chứng "bán đồ bị dừng").
            # Thoát ngay để tầng trên hồi sinh rồi bán lại.
            if is_hijacked(emu_id):
                logging.warning(
                    "[Phase 4 - Sell] ⚡ Bị hijack (P6 Trọng Thương) giữa "
                    "lúc bán — thoát vòng bán để xử lý hồi sinh")
                return {'status': 'HIJACKED', 'phase': 'PHASE_4',
                        'clicks': clicks,
                        'clicked_coord': clicks[-1] if clicks else None,
                        'sell_attempts': sell_attempts}
            if is_disconnected(emu_id):
                logging.warning(
                    "[Phase 4 - Sell] 🚨 Mất kết nối giữa lúc bán — thoát")
                return {'status': 'DISCONNECTED', 'phase': 'PHASE_4',
                        'clicks': clicks,
                        'clicked_coord': clicks[-1] if clicks else None,
                        'sell_attempts': sell_attempts}
            if time.time() - sell_started_at > PHASE_4_SELL_LOOP_MAX_WAIT:
                logging.warning(
                    f"[Phase 4 - Sell] ⏰ Quá {PHASE_4_SELL_LOOP_MAX_WAIT:.0f}s "
                    f"chưa bán xong ({sell_attempts} lần click) — dừng vòng bán")
                break

            sell_attempts += 1

            # 1. Click bán ngay lập tức
            self._tap_at_720p(sx, sy, client_mode, emu_id)
            clicks.append((sx, sy))

            # 2. Fix cứng 1s sau khi click bán
            self._sleep_with_event_pump(PHASE_4_SELL_LOOP_INTERVAL, event_pump,
                                         jitter_mode='none')

            # 3. Chụp ảnh: đọc ví MỖI ~1s (panel còn mở) + check túi đồ 3s/lần
            now = time.time()
            do_grid = (now - last_check_time >= CHECK_INTERVAL)
            do_wallet = (now - last_wallet_poll >= WALLET_POLL_INTERVAL)
            frame_bgr = None
            if (do_grid or do_wallet) and self.adb_ctrl and emu_id:
                try:
                    frame_bgr = self.adb_ctrl.screencap(emu_id)
                except Exception:
                    pass

            if frame_bgr is not None and do_wallet:
                last_wallet_poll = now
                v = self.read_money(frame_bgr=frame_bgr, quiet=True)
                if v is not None:
                    wallet_last_ok = v

            if do_grid:
                last_check_time = now
                # ⭐ BƯỚC NÀY PHẢI NẰM TRONG KHỐI IF NÀY
                if frame_bgr is not None and self._is_equipment_grid_empty(frame_bgr):
                    sell_success = True
                    logging.info(
                        f"[Phase 4 - Sell] ✅ Grid rỗng sau {sell_attempts} lần click (Poll {CHECK_INTERVAL}s)")

                    # Dự phòng: đọc ví ngay trên frame lúc grid rỗng, phòng khi
                    # game đóng panel trước lần chụp kế tiếp.
                    wallet_at_empty = self.read_money(frame_bgr=frame_bgr)

                    # ⭐ v24.27: Đọc ví SAU BÁN — 3×1.5s
                    logging.info("[Money] 🔍 Đọc ví sau khi bán (3×1.5s)...")
                    gold_after = self.read_gold_with_retry(
                        emu_id, tries=3, interval=1.5)
                    if gold_after is None and wallet_at_empty is not None:
                        logging.info(
                            "[Money] ♻️ Dùng lại ví đọc trên frame grid rỗng")
                        gold_after = wallet_at_empty
                    if gold_after is None and wallet_last_ok is not None:
                        logging.info(
                            "[Money] ♻️ Panel đã đóng — dùng ví đọc trong "
                            f"lúc bán ({format_money(wallet_last_ok)})")
                        gold_after = wallet_last_ok
                    # Vàng chỉ tăng trong lúc bán → lấy mốc cao nhất đã đọc
                    # được (tránh đọc hụt do frame trễ).
                    if (gold_after is not None and wallet_last_ok is not None
                            and wallet_last_ok > gold_after):
                        gold_after = wallet_last_ok

                    if gold_after is None:
                        logging.warning(
                            "[Money] ⚠️ Không đọc được ví sau bán — "
                            "bỏ qua cycle này (không emit)")
                    elif not money_before_reliable:
                        logging.warning(
                            "[Money] ⚠️ money_before không tin cậy → "
                            "không emit callback (UI giữ nguyên)")
                    else:
                        money_delta = gold_after - money_before_gold
                        if money_delta < 0:
                            logging.warning(
                                f"[Money] ⚠️ Delta âm ({money_delta:+d} vàng) — "
                                f"bán đồ phải TĂNG vàng → bỏ qua (không emit)")
                        else:
                            logging.info(
                                f"[Money] 💰 Delta: {format_money(money_before_gold)}"
                                f" → {format_money(gold_after)}"
                                f" = +{format_money(money_delta)}")
                            if on_money_read is not None:
                                try:
                                    on_money_read(money_delta)
                                except Exception as e:
                                    logging.warning(
                                        f"[Money] on_money_read callback lỗi: {e}")
                    break # Thoát vòng lặp vì đã bán xong

        # Nếu user bấm Stop giữa loop → trả về STOPPED
        if is_global_stop() and not sell_success:
            return {'status': 'STOPPED', 'phase': 'PHASE_4',
                    'clicks': clicks,
                    'clicked_coord': clicks[-1] if clicks else None,
                    'sell_attempts': sell_attempts}

        if not sell_success:
            self._cleanup_debug_screenshots()
            return {'status': 'PARTIAL', 'phase': 'PHASE_4',
                    'clicks': clicks,
                    'clicked_coord': clicks[-1] if clicks else None,
                    'sell_attempts': sell_attempts,
                    'sell_success': False, 'extended_count': 0,
                    'post_arrival': None,
                    'gold_before': money_before_gold,
                    'gold_before_reliable': money_before_reliable,
                    'gold_after': None}

        # ⭐ Không có bãi train (vd. Play mới khi đang đứng ở thành) → bán
        # xong DỪNG, không gửi lệnh bãi và không bật auto trong thành.
        if not get_train_spot(emu_id):
            logging.error(
                "[Phase 4] ⛔ Đã bán xong nhưng chưa có bãi train — dừng để "
                "tránh cày trong thành")
            self._cleanup_debug_screenshots()
            return {'status': 'NO_TRAIN_SPOT', 'phase': 'PHASE_4',
                    'clicks': clicks,
                    'clicked_coord': clicks[-1] if clicks else None,
                    'sell_attempts': sell_attempts, 'sell_success': True,
                    'extended_count': 0, 'post_arrival': None,
                    'gold_before': money_before_gold,
                    'gold_before_reliable': money_before_reliable,
                    'gold_after': gold_after}

        # === Extended steps ===
        ext_count = 0
        chat_target = None
        arrival = None
        post_arrival = None
        is_teleported = False   # ⭐ Cờ đánh dấu đã Teleport thành công

        for step_index, (action, cx, cy, delay, text) in enumerate(
                PHASE_4_EXTENDED_STEPS, start=1):
            if is_global_stop():
                return {'status': 'STOPPED', 'phase': 'PHASE_4', 'clicks': clicks}

            is_chat = (cx, cy) == COORD_PHASE_4_CLICK_CHAT_LINE_720

            if action == "click":
                # ⭐ 1. Nếu KHÔNG TÍCH TRỊ LIỆU: Bỏ qua hoàn toàn Bước 6, 7, 8, 9, 10
                if not auto_healing and (6 <= step_index <= 10):
                    pass 
                
                # ⭐ 2. Nếu CÓ TÍCH TRỊ LIỆU: Chạy toàn bộ logic Trị liệu tại Bước 6
                elif step_index == 6 and auto_healing:
                    logging.info("[P4 Trị Liệu] Có cờ Trị liệu -> Đi đường vòng qua NPC Trị Liệu...")
                    # 1. Click Link xanh 1 (Chạy tới NPC)
                    self._tap_at_720p(632, 700, client_mode, emu_id)
                    clicks.append((632, 700))
                    self._sleep_with_event_pump(2.0, event_pump) # Chờ lấy đà phi ngựa

                    # 2. Chờ đến NPC (Stuck Detection)
                    logging.info("[P4 Ext] B6: Chạy tới NPC — Stuck Detection (threshold=2)...")
                    self.wait_for_arrival_stuck_only(
                        emulator_id=emu_id, poll_interval=2.0, event_pump=event_pump,
                        target_location=None, click_rescue_coord=(632, 700),
                        stuck_threshold=2, max_wait=None, check_daily_rescue=False,
                        client_mode=client_mode)
                    
                    # 3. Tương tác NPC Trị liệu
                    self._tap_at_720p(844, 478, client_mode, emu_id)
                    self._sleep_with_event_pump(1.5, event_pump)
                    for _ in range(3):
                        self._tap_at_720p(450, 417, client_mode, emu_id)
                        self._sleep_with_event_pump(1.0, event_pump)
                    logging.info("[P4 Trị Liệu] ✅ Đã xong trị liệu, chuẩn bị chạy về bãi.")
                
                # ⭐ 3. Nếu CÓ TÍCH TRỊ LIỆU: Bỏ qua Bước 7, 8, 9, 10 (vì đã làm ở Bước 6)
                elif auto_healing and (7 <= step_index <= 10):
                    pass
                
                # ⭐ 4. Các bước còn lại (Bước 1-5 và Bước 11): Click bình thường
                else:
                    self._tap_at_720p(cx, cy, client_mode, emu_id)
                    clicks.append((cx, cy))

            elif action == "paste":
                # Text khai báo sẵn trong bước luôn được gõ (vd. chỗ trị
                # liệu ở Đại Lý); chỉ chặn toạ độ thành khi fallback train_spot.
                paste_text = text
                if paste_text is None:
                    paste_text = get_train_spot(emu_id)
                    if paste_text and is_city_train_spot(paste_text):
                        paste_text = None
                if not paste_text:
                    logging.warning(
                        "[P4 Ext] ⚠️ Không có bãi train hợp lệ — bỏ bước "
                        "gửi @GOTO bãi (không gửi toạ độ thành)")
                    delay = 0
                else:
                    self._tap_at_720p(cx, cy, client_mode, emu_id)
                    clicks.append((cx, cy))
                    self._sleep_with_event_pump(0.3, event_pump)
                    self._type_text(paste_text, client_mode, emu_id)

            # ⭐ FIX: Nếu bước này bị BỎ QUA (do không tích Trị liệu) thì reset delay về 0
            # để tránh việc Tool ngồi chờ vô ích (khựng 8s)
            if action == "click" and not auto_healing and (6 <= step_index <= 10):
                delay = 0
            elif action == "click" and auto_healing and (7 <= step_index <= 10):
                delay = 0

            ext_count += 1
            if delay > 0:
                self._sleep_with_event_pump(delay, event_pump)

            # ═══════════════════════════════════════════════════════════════
            # ⭐ BƯỚC 10: KIỂM TRA VÀ TELEPORT (Sau khi click 450, 417 lần 3)
            # ⭐ v27.x: Release P4 lock NGAY SAU B10 — acc kế tiếp vào P3 song song
            # ═══════════════════════════════════════════════════════════════
            if step_index == 10:
                try:
                    # 1. Ưu tiên đọc Chat bằng ROI Phó Bản để check
                    phoban_chat_info = self.read_chat_target_location(
                        emulator_id=emu_id)
                    
                    matched_phoban_key = None
                    if phoban_chat_info:
                        cur_map_norm = phoban_chat_info.get('map_norm', '').upper()
                        for key in PHOBAN_CONFIGS.keys():
                            if map_names_match(cur_map_norm, key, threshold=0.8):
                                matched_phoban_key = key
                                break
                    
                    # NẾU LÀ PHÓ BẢN -> Chạy luồng 12 bước và KẾT THÚC P4
                    if matched_phoban_key:
                        phoban_config = PHOBAN_CONFIGS[matched_phoban_key]
                        logging.warning(f"[Phase 4] 🏯 Phát hiện MAP PHÓ BẢN: {phoban_config['name_display']}")
                        
                        saved_spot = get_train_spot(emu_id) or "@GOTO_1000_84_99"
                        
                        # Gọi hàm xử lý Phó Bản
                        phoban_res = self._execute_phoban_flow(client_mode, emu_id, event_pump, saved_spot, phoban_config)
                        
                        if on_arrival_done is not None:
                            on_arrival_done()  # Tắt P5 bật P6
                            
                        # Trả về SUCCESS luôn để kết thúc P4, bỏ qua Bước 11
                        return {'status': 'SUCCESS', 'phase': 'PHASE_4',
                                'clicks': clicks, 'clicked_coord': clicks[-1] if clicks else None,
                                'sell_attempts': sell_attempts, 'sell_success': True,
                                'extended_count': 10, 'chat_target_location': phoban_chat_info,
                                'arrival_result': phoban_res, 'post_arrival': None,
                                'gold_before': money_before_gold,
                                'gold_before_reliable': money_before_reliable,
                                'gold_after': gold_after}

                    # 2. NẾU KHÔNG PHẢI PHÓ BẢN -> Đọc chat bằng ROI cũ như bình thường
                    chat_info = self.read_chat_target_location(emulator_id=emu_id)
                    if chat_info and chat_info.get('x', -1) != -1:
                        self._current_train_target = {
                            'x': int(chat_info['x']),
                            'y': int(chat_info['y']),
                            'map_norm': chat_info.get('map_norm', ''),
                            'map_name': chat_info.get('map_name', ''),
                        }
                        logging.warning(
                            f"[Arrival] 🎯 LƯU TARGET: "
                            f"{chat_info.get('map_name')} ({chat_info['x']}, {chat_info['y']}) "
                            f"→ sẽ so khớp ở Case 3")
                    else:
                        logging.warning("[Arrival] ⚠️ Không đọc được target từ chat — chỉ dùng Case 1")

                    # 3. Chạy Teleport (nếu có)
                    branch_info = self._try_phase_4_branch_teleport(
                        client_mode=client_mode, emu_id=emu_id,
                        event_pump=event_pump)
                    if branch_info is not None:
                        logging.info(
                            f"[Phase 4 - Ext] ✅ Branch '{branch_info['matched']}' xong")
                        is_teleported = True
                except Exception as e:
                    logging.error(f"[P4 Branch] Lỗi: {e}")
                finally:
                    # ⭐ v27.x: Release P4 lock NGAY sau B10
                    # - Áp dụng cả nhánh Phó Bản (return sớm)
                    # - Acc kế tiếp trong queue được cấp lock vào P3 bán song song
                    # - KHÔNG emit signal — signal vẫn emit 1 lần từ finally ngoài
                    #   (run()/_run_goto_mode()) để tránh log "🏁 Đã bán xong" 2 lần
                    if on_p4_release is not None:
                        try:
                            on_p4_release()
                        except Exception as _rel_e:
                            logging.warning(
                                f"[P4Lock] on_p4_release callback lỗi: {_rel_e}")

            # ═══════════════════════════════════════════════════════════════
            # ⭐ BƯỚC 11: CLICK LINK XANH & CHỜ ARRIVAL (Chạy cho cả 2 trường hợp)
            # ═══════════════════════════════════════════════════════════════
            if is_chat:
                if is_teleported:
                    logging.info("[Phase 4] Đã Teleport xong → Vẫn click link xanh để chạy tới bãi chính xác...")
                else:
                    logging.info("[Phase 4] Đã click link xanh → bắt đầu chờ nhân vật chạy bộ...")
                
                # ⭐ Bật P5 (Chú ý) để dọn popup dọc đường
                if on_chat_target_found is not None:
                    on_chat_target_found()

                # Nếu đã Teleport thì không cần chờ 5s (vì nhân vật đã ở map đích), chỉ chờ 2s
                wait_time = 2.0 if is_teleported else 5.0
                self._sleep_with_event_pump(wait_time, event_pump)

                # ⭐ Xác định Target Location (Tọa độ bãi train đích)
                # Bạn có thể lấy từ config truyền vào hoặc gán cứng tọa độ nếu muốn
                # Ví dụ: target_loc = {'x': 291, 'y': 171, 'map_norm': 'MIEUCUONG'}
                target_loc = getattr(self, '_current_train_target', None) 
                
                # ⭐ Chờ nhân vật đứng yên (Stuck)
                arrival = self.wait_for_arrival_stuck_only(
                    emulator_id=emu_id, poll_interval=arrival_poll_interval,
                    event_pump=event_pump, target_location=target_loc,
                    click_rescue_coord=(642, 696),
                    client_mode=client_mode)

                if arrival.get('status') == 'STOPPED':
                    return {'status': 'STOPPED', 'phase': 'PHASE_4', 'clicks': clicks}

                # ⭐ Tắt P5, Bật P6
                if on_arrival_done is not None:
                    on_arrival_done()

                if arrival.get('status') == 'ARRIVED':
                    stuck_n = arrival.get('stuck_count', 0)
                    logging.info(
                        f"[Phase 4] ✅ Đã đến bãi train (Đứng yên {stuck_n + 1} lần)")
                    if on_map_changed is not None:
                        try:
                            last_loc = arrival.get('last_current_location') or {}
                            on_map_changed(last_loc.get('map_name') or '—')
                        except Exception:
                            pass
                    
                    # ⭐ FIX: BẬT AUTO ĐÁNH NGAY KHI VỪA ĐẾN BÃI TRAIN
                    logging.info("[Phase 4] 🎯 Đã đến bãi, tiến hành bật auto đánh...")
                    post_arrival = self.execute_post_arrival_steps(
                        client_mode=client_mode, emu_id=emu_id,
                        event_pump=event_pump)
                else:
                    post_arrival = {'status': 'SKIPPED', 'reason': 'ARRIVAL_FAILED_OR_TIMEOUT', 'clicks': [], 'count': 0}

        self._cleanup_debug_screenshots()
        return {'status': 'SUCCESS', 'phase': 'PHASE_4',
                'clicks': clicks,
                'clicked_coord': clicks[-1] if clicks else None,
                'sell_attempts': sell_attempts, 'sell_success': True,
                'extended_count': ext_count,
                'chat_target_location': chat_target,
                'arrival_result': arrival,
                'post_arrival': post_arrival,
                'gold_before': money_before_gold,
                'gold_before_reliable': money_before_reliable,
                'gold_after':  gold_after}   # ⭐ v24.27