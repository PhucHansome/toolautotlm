"""
====================================================================
Thần Long Mobile Auto Pro - GAuto Style LDPlayer Automation
Tác giả: Kỹ sư Phần mềm Tự động hóa Game (TLBB Mobile / Thần Long Mobile)
Yêu cầu: Python 3.9+, PyQt5, OpenCV, adbutils, numpy
====================================================================
"""

import sys
import os
import logging
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QCoreApplication, Qt

import ctypes
try:
    myappid = 'thanlong.mobile.autopro.v24' 
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
except Exception:
    pass

from gui import MainWindow
from config import APP_TITLE, APP_VERSION

# ⭐ Helper để lấy đường dẫn khi chạy .py hoặc .exe
from resource_helper import resource_path, writable_path

# ⭐ Tạo thư mục logs/screenshots CẠNH .exe (hoặc project dir khi chạy .py)
LOGS_DIR = writable_path('logs')
SCREENSHOTS_DIR = writable_path('screenshots')
TEMPLATES_DIR = writable_path('templates')

os.makedirs(LOGS_DIR, exist_ok=True)
os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

# Cấu hình logging — ghi file
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(levelname)s] [%(threadName)s] %(message)s',
    datefmt='%H:%M:%S',
    filename=os.path.join(LOGS_DIR, 'app.log'),
    filemode='a',
    encoding='utf-8'
)

# ⭐ v24.10: Tự phát hiện console — nếu chạy từ PowerShell/CMD thì thêm handler log ra màn hình
import sys as _sys_detect
_has_console = (
    _sys_detect.stdout is not None and
    hasattr(_sys_detect.stdout, 'isatty') and
    _sys_detect.stdout.isatty()
)

if _has_console:
    # Đang chạy từ PowerShell/CMD → thêm handler in ra màn hình với DEBUG
    _console_handler = logging.StreamHandler(_sys_detect.stdout)
    _console_handler.setLevel(logging.DEBUG)
    _console_handler.setFormatter(logging.Formatter(
        '[%(asctime)s] [%(levelname)s] %(message)s',
        datefmt='%H:%M:%S'
    ))
    logging.getLogger().addHandler(_console_handler)
    logging.getLogger().setLevel(logging.DEBUG)
    print("[Main] 🖥️ Console ON — log DEBUG sẽ hiện ở đây")
else:
    # Chạy qua pythonw.exe (ẩn console) → không làm gì, chỉ ghi file
    print("[Main] 💾 Console OFF — log chỉ ghi vào logs/app.log")

def setup_environment():
    """Kiểm tra và chuẩn bị thư mục làm việc, thư viện phụ thuộc"""
    os.makedirs(LOGS_DIR, exist_ok=True)
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
    os.makedirs(TEMPLATES_DIR, exist_ok=True)

def main():
    setup_environment()

    # Bật hỗ trợ High DPI cho màn hình độ phân giải cao 2K/4K
    QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(f"{APP_TITLE} v{APP_VERSION}")

    # ══════════════════════════════════════════════════════════
    # ⭐ KHỞI ĐỘNG: Check Version bắt buộc update
    # ══════════════════════════════════════════════════════════
    from api_client import check_app_version
    import webbrowser
    from PyQt5.QtWidgets import QMessageBox
    
    ver_info = check_app_version(APP_VERSION)
    if ver_info.get('status') == 'UPDATE_REQUIRED':
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("⚠️ Yêu cầu cập nhật Tool")
        msg.setText("PHIÊN BẢN TOOL ĐÃ CŨ")
        msg.setInformativeText(ver_info['msg'])
        
        btn_download = msg.addButton("Mở link tải bản mới", QMessageBox.ActionRole)
        msg.addButton("Thoát Tool", QMessageBox.RejectRole)
        msg.exec_()
        
        if msg.clickedButton() == btn_download:
            webbrowser.open(ver_info['url'])
            
        sys.exit(0)

    # ══════════════════════════════════════════════════════════
    # ⭐ LOGIN GATE — chặn tool nếu chưa đăng nhập
    # ══════════════════════════════════════════════════════════
    from PyQt5.QtWidgets import QDialog
    from login_dialog import LoginDialog

    login_dlg = LoginDialog()
    result = login_dlg.exec_()

    # Nếu user bấm ❌ Thoát hoặc đóng X → thoát tool ngay
    if result != QDialog.Accepted or not login_dlg.authenticated:
        logging.info("[Main] ❌ Login thất bại / user hủy → thoát tool.")
        sys.exit(0)

    # ⭐ v24.14: Đọc thông tin từ login_dialog
    username = getattr(login_dlg, 'username', '') or ''
    password = getattr(login_dlg, 'password', '') or ''
    role     = getattr(login_dlg, 'role', 'user') or 'user'
    user_id  = getattr(login_dlg, 'user_id', None)

    # Phân quyền: admin không cần check license
    is_admin = (str(role).lower() == 'admin')

    logging.info(
        f"[Main] ✅ Login OK — user='{username}' role='{role}' "
        f"user_id={user_id} is_admin={is_admin}"
    )

    # ⭐ v24.23: Đọc session token
    tool_session_token = getattr(login_dlg, 'tool_session_token', '') or ''

    # ══════════════════════════════════════════════════════════
    # LOGIN OK → MỞ TOOL
    # ══════════════════════════════════════════════════════════
    window = MainWindow(
        is_admin=is_admin,
        username=username,
        password=password,
        tool_session_token=tool_session_token,   # ⭐ v24.23
    )
    window.show()

    # ⭐ v24.14: Chỉ user thường mới check license (admin bypass)
    if not is_admin and username:
        logging.info(
            f"[Main] 👁️ Khởi động license checker cho user '{username}'")
        window.start_license_checker(password=password)

        # ⭐ v24.23: Session checker (user thường)
        if tool_session_token:
            logging.info(
                f"[Main] 🔒 Khởi động session checker cho '{username}'")
            window.start_session_checker(username, tool_session_token)
        else:
            logging.warning("[Main] ⚠️ Không có tool_session_token")
    elif is_admin:
        logging.info("[Main] 👑 Admin — bỏ qua license checker")

    logging.info("Ứng dụng GAuto Thần Long Mobile đã khởi động thành công.")
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()
