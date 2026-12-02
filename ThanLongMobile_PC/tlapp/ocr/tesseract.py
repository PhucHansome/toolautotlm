"""tesseract.py — cấu hình pytesseract + kiểm tra engine (tách từ team_manager)."""
import logging
import os

from tlapp.paths import RESOURCE_ROOT, resource_path, writable_path


# ============================================================


try:
    import pytesseract
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False
    logging.warning("[TeamManager] Chưa cài pytesseract.")

# ⭐ Helper để lấy đường dẫn khi chạy .py hoặc .exe
from tlapp.paths import RESOURCE_ROOT, resource_path, writable_path

_MODULE_DIR = RESOURCE_ROOT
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
        _candidates_dirs.append(RESOURCE_ROOT)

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



__all__ = [n for n in dir() if not n.startswith('__')]
