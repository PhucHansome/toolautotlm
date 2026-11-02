"""
resource_helper.py — Helper để lấy đường dẫn file resources
hoạt động cả khi chạy .py và khi chạy .exe (PyInstaller).
"""
import os
import sys


def resource_path(relative_path: str) -> str:
    """
    Lấy đường dẫn tuyệt đối đến resource.
    - Khi chạy .py bình thường: trả về <project_dir>/<relative_path>
    - Khi chạy .exe (PyInstaller): trả về <temp_extract_dir>/<relative_path>

    Args:
        relative_path: Ví dụ "assets/icon.png" hoặc "tesseract_bin/tesseract.exe"

    Returns:
        Đường dẫn tuyệt đối.
    """
    try:
        # PyInstaller tạo thư mục tạm và lưu vào sys._MEIPASS khi chạy .exe
        base_path = sys._MEIPASS  # type: ignore
    except AttributeError:
        # Chạy .py bình thường
        base_path = os.path.dirname(os.path.abspath(__file__))

    return os.path.join(base_path, relative_path)


def writable_path(relative_path: str) -> str:
    """
    Lấy đường dẫn cho file CẦN GHI (logs/, screenshots/...).
    Khi chạy .exe: ghi cạnh .exe (không ghi vào temp vì sẽ bị xóa).
    Khi chạy .py: ghi vào project dir.
    """
    if getattr(sys, 'frozen', False):
        # Đang chạy .exe → dùng thư mục chứa .exe
        base_path = os.path.dirname(sys.executable)
    else:
        # Chạy .py → dùng thư mục project
        base_path = os.path.dirname(os.path.abspath(__file__))

    return os.path.join(base_path, relative_path)