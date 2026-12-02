"""
main.py — Điểm khởi chạy tool bản PC (Thần Long Mobile Client).

Luồng giống bản LDPlayer:
  1. Check version bắt buộc update
  2. Login gate (Supabase)
  3. Mở MainWindow
  4. License checker (user thường) + Session checker
Chạy: python main.py
"""

import os
import sys
import ctypes
import logging

from PyQt5.QtCore import QCoreApplication, Qt
from PyQt5.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOGS_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOGS_DIR, exist_ok=True)

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        'thanlong.mobile.autopro.pc')
except Exception:
    pass

from config import APP_TITLE, APP_VERSION  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(levelname)s] [%(threadName)s] %(message)s',
    datefmt='%H:%M:%S',
    filename=os.path.join(LOGS_DIR, 'app_pc.log'),
    filemode='a',
    encoding='utf-8',
)

_has_console = (
    sys.stdout is not None and hasattr(sys.stdout, 'isatty')
    and sys.stdout.isatty()
)
if _has_console:
    try:
        _h = logging.StreamHandler(sys.stdout)
        _h.setLevel(logging.INFO)
        _h.setFormatter(logging.Formatter(
            '[%(asctime)s] [%(levelname)s] %(message)s', datefmt='%H:%M:%S'))
        logging.getLogger().addHandler(_h)
    except Exception:
        pass


def _hide_console():
    """Ẩn cửa sổ CMD — log vẫn ghi ra logs/app_pc.log."""
    try:
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)   # SW_HIDE
    except Exception:
        pass


def main():
    # Ẩn CMD ngay từ đầu (kể cả lúc login/check version), không đợi login xong.
    _hide_console()
    QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(f"{APP_TITLE} v{APP_VERSION} (PC)")

    # ── 0. Kiểm tra toàn vẹn gói build (chỉ chạy khi đã đóng gói) ──
    from integrity_check import verify_integrity, format_error
    integ = verify_integrity()
    if integ.get('skipped'):
        logging.info("[Main] chạy từ source — bỏ qua integrity check")
    elif not integ.get('ok'):
        logging.error(f"[Main] INTEGRITY FAIL — {integ.get('reason')} | "
                      f"bad={integ.get('bad_files')}")
        from PyQt5.QtWidgets import QMessageBox
        box = QMessageBox()
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("⛔ Tool bị chỉnh sửa")
        box.setText("KHÔNG THỂ KHỞI CHẠY TOOL")
        box.setInformativeText(
            "Bộ file cài đặt đã bị thay đổi hoặc hỏng.\n"
            "Vui lòng tải lại bản phát hành mới nhất.\n\n"
            + format_error(integ))
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        box.addButton("Thoát Tool", QMessageBox.RejectRole)
        box.exec_()
        sys.exit(1)
    else:
        logging.info(f"[Main] integrity OK — build_id={integ.get('build_id')} "
                     f"v{integ.get('version')}")

    # ── 1. Check version bắt buộc update ──
    import webbrowser
    from PyQt5.QtWidgets import QMessageBox, QDialog
    from api_client import check_app_version

    ver_info = check_app_version(APP_VERSION)
    if ver_info.get('status') == 'UPDATE_REQUIRED':
        box = QMessageBox()
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("⚠️ Yêu cầu cập nhật Tool")
        box.setText("PHIÊN BẢN TOOL ĐÃ CŨ")
        box.setInformativeText(ver_info['msg'])
        # Client game đang topmost từ lần chạy trước → popup phải nổi lên trên
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        btn_download = box.addButton("Mở link tải bản mới",
                                     QMessageBox.ActionRole)
        box.addButton("Thoát Tool", QMessageBox.RejectRole)
        box.exec_()
        if box.clickedButton() == btn_download:
            webbrowser.open(ver_info['url'])
        sys.exit(0)

    # ── 2. Login gate ──
    from login_dialog import LoginDialog

    login_dlg = LoginDialog()
    if login_dlg.exec_() != QDialog.Accepted or not login_dlg.authenticated:
        logging.info("[Main] login thất bại / hủy → thoát")
        sys.exit(0)

    username = getattr(login_dlg, 'username', '') or ''
    password = getattr(login_dlg, 'password', '') or ''
    role = getattr(login_dlg, 'role', 'user') or 'user'
    is_admin = (str(role).lower() == 'admin')
    tool_session_token = getattr(login_dlg, 'tool_session_token', '') or ''
    end_date = getattr(login_dlg, 'end_date', None)
    days_left = getattr(login_dlg, 'days_left', 0) or 0

    logging.info(f"[Main] login OK — user='{username}' role='{role}' "
                 f"is_admin={is_admin} end_date={end_date} "
                 f"days_left={days_left}")

    # ── 2b. Báo build_id (Pha A: chỉ ghi log server, không chặn) ──
    if integ.get('build_id'):
        import threading
        from api_client import report_build
        threading.Thread(
            target=report_build,
            args=(username, integ.get('build_id'), APP_VERSION),
            daemon=True,
        ).start()

    # ── 2c. Dọn ảnh chẩn đoán còn sót từ phiên trước ──
    # Chỉ xoá debug_*.png + pool_trade_*_fail.png; giữ trade_test/ và
    # debug_money_wallet.png (hậu kiểm ví).
    from tlapp.team.kernel import cleanup_startup_screenshots
    cleanup_startup_screenshots()

    # ── 3. Mở tool ──
    from gui import MainWindow

    window = MainWindow(
        is_admin=is_admin,
        username=username,
        password=password,
        tool_session_token=tool_session_token,
        end_date=end_date,
        days_left=days_left,
    )
    window.show()

    # ── 4. License + session ──
    if not is_admin and username:
        window.start_license_checker(password=password)
        if tool_session_token:
            window.start_session_checker(username, tool_session_token)
        else:
            logging.warning("[Main] không có tool_session_token")
    elif is_admin:
        logging.info("[Main] Admin — bỏ qua license checker")

    logging.info("[Main] Tool PC khởi động thành công.")
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
