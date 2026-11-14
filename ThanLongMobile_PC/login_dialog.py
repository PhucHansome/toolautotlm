"""
login_dialog.py — Popup đăng nhập qua API
- Gọi api_client.verify_login()
- Sai → ở lại, cho nhập lại (không giới hạn)
- Đúng → accept()
- ⭐ Có tài khoản ADMIN bypass — không cần server
"""

import os
import sys
import json
import base64
import ctypes
import logging
from ctypes import wintypes
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QMessageBox, QApplication, QCheckBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QDesktopServices
from PyQt5.QtCore import QUrl

from api_client import verify_login, SUPABASE_URL

# ══════════════════════════════════════════════════════════════
# LƯU ĐĂNG NHẬP — mật khẩu mã hoá bằng DPAPI (theo user Windows)
# ══════════════════════════════════════════════════════════════
APP_DATA_DIR = os.path.join(
    os.environ.get('APPDATA') or os.path.expanduser('~'),
    'ThanLongMobileAutoPro')
LOGIN_SAVE_PATH = os.path.join(APP_DATA_DIR, 'login.json')


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD),
                ('pbData', ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect):
    """Mã hoá/giải mã DPAPI. None nếu lỗi (file chép sang máy khác...)."""
    try:
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _DATA_BLOB(
            len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = _DATA_BLOB()
        fn = (ctypes.windll.crypt32.CryptProtectData if protect
              else ctypes.windll.crypt32.CryptUnprotectData)
        # 0x01 = CRYPTPROTECT_UI_FORBIDDEN (không bật hộp thoại hệ thống)
        if not fn(ctypes.byref(blob_in), None, None, None, None, 0x01,
                  ctypes.byref(blob_out)):
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    except Exception as e:
        logging.warning(f"[Login] DPAPI lỗi: {e}")
        return None


def save_saved_login(username, password):
    try:
        os.makedirs(APP_DATA_DIR, exist_ok=True)
        enc = _dpapi(password.encode('utf-8'), True)
        if enc is None:
            return False
        with open(LOGIN_SAVE_PATH, 'w', encoding='utf-8') as f:
            json.dump({'username': username,
                       'password_enc': base64.b64encode(enc).decode('ascii')},
                      f)
        return True
    except Exception as e:
        logging.warning(f"[Login] Không lưu được tài khoản: {e}")
        return False


def load_saved_login():
    """Trả (username, password); ('','') nếu chưa lưu/không giải mã được."""
    try:
        with open(LOGIN_SAVE_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        enc = base64.b64decode(data.get('password_enc', ''))
        raw = _dpapi(enc, False)
        if raw is None:
            return '', ''
        return (data.get('username', '') or ''), raw.decode('utf-8')
    except FileNotFoundError:
        return '', ''
    except Exception as e:
        logging.warning(f"[Login] Không đọc được tài khoản đã lưu: {e}")
        return '', ''


def clear_saved_login():
    try:
        os.remove(LOGIN_SAVE_PATH)
    except FileNotFoundError:
        pass
    except Exception as e:
        logging.warning(f"[Login] Không xoá được file lưu: {e}")


# (Admin giờ được xác thực qua server — xem fn_login_v2)

# ⭐ HÀM KIỂM TRA ĐƯỜNG DẪN TIẾNG VIỆT
def _check_vietnamese_path():
    """Kiểm tra đường dẫn hiện tại (chứa file exe) có tiếng Việt không."""
    if getattr(sys, 'frozen', False):
        # Đang chạy file .exe
        current_dir = os.path.dirname(sys.executable)
    else:
        # Đang chạy file .py
        current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Tìm ký tự non-ASCII (tiếng Việt có dấu)
    has_unicode = any(ord(c) > 127 for c in current_dir)
    
    if has_unicode:
        # Khởi tạo QApplication tạm nếu chưa có (để hiện QMessageBox)
        app = QApplication.instance()
        if app is None:
            app = QApplication(sys.argv)
            
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("Lỗi Đường Dẫn")
        msg.setText("ĐƯỜNG DẪN CHỨA TIẾNG VIỆT")
        msg.setInformativeText(
            f"Thư mục hiện tại:\n{current_dir}\n\n"
            f"Đường dẫn chứa ký tự tiếng Việt (có dấu) sẽ khiến tool không thể đọc file template.\n\n"
            f"Vui lòng:\n"
            f"1. Đổi tên thư mục sang tiếng Anh không dấu (VD: ThanLongTool)\n"
            f"2. Hoặc di chuyển tool sang ổ đĩa khác (VD: D:\\ThanLongTool)\n"
            f"3. Sau đó khởi động lại tool."
        )
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec_()
        sys.exit(1)


# ══════════════════════════════════════════════════════════════
# WORKER — GỌI API
# ══════════════════════════════════════════════════════════════
class LoginWorker(QThread):
    # ⭐ Mở rộng: emit thêm status_code + user_data
    finished_signal = pyqtSignal(bool, str, int, object)

    def __init__(self, username, password):
        super().__init__()
        self.username = username
        self.password = password
    
    

    def run(self):
        ok, msg, status, user = verify_login(self.username, self.password)
        self.finished_signal.emit(ok, msg, status, user)


# ══════════════════════════════════════════════════════════════
# DIALOG
# ══════════════════════════════════════════════════════════════
class LoginDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        
        # ⭐ KIỂM TRA ĐƯỜNG DẪN CÓ CHỨA TIẾNG VIỆT KHÔNG
        _check_vietnamese_path()
        
        # ⭐ FIX ICON CHO MÀN HÌNH LOGIN
        try:
            import os
            from PyQt5.QtGui import QIcon
            from resource_helper import resource_path
            icon_path = resource_path("icon.ico")
            if os.path.exists(icon_path):
                self.setWindowIcon(QIcon(icon_path))
        except Exception as e:
            print(f"Lỗi load icon login: {e}")
        self.setWindowTitle("🔐 Đăng nhập — ThanLongMobile Auto")
        self.setFixedSize(460, 400)   # thêm checkbox lưu tài khoản
        self.setWindowFlags(
            Qt.Dialog | Qt.WindowCloseButtonHint | Qt.WindowStaysOnTopHint)
        self.setModal(True)

        self.authenticated = False
        self._worker = None

        # ⭐ v24.14: Lưu thông tin để main.py đọc + check license
        self.username = ""
        self.password = ""
        self.role = "user"       # "admin" hoặc "user" — lấy từ SERVER
        self.user_id = None
        # ⭐ MỚI: thông tin license từ server
        self.end_date  = None
        self.days_left = 0
        # ⭐ v24.23: Session token
        self.tool_session_token = ""

        self._init_ui()
        self._prefill_saved_login()
        self._apply_dark_theme()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("<b>ThanLongMobile Auto</b>")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 16px; color: #4CAF50;")
        layout.addWidget(title)

        subtitle = QLabel("Đăng nhập để sử dụng tool")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("color: #94A3B8; font-size: 12px;")
        layout.addWidget(subtitle)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color: #373a40;")
        layout.addWidget(line)

        # ⭐ v24.30: Link đăng ký tài khoản
        try:
            from config import SIGNUP_URL, HIDE_SIGNUP_LINK
        except Exception:
            SIGNUP_URL = ""
            HIDE_SIGNUP_LINK = False

        if not HIDE_SIGNUP_LINK and SIGNUP_URL:
            self.lbl_signup = QLabel(
                f"Chưa có tài khoản? "
                f"<a href='{SIGNUP_URL}' style='color:#38BDF8; "
                f"text-decoration:none; font-weight:bold;'>"
                f"👉 Đăng ký ngay</a>"
            )
            self.lbl_signup.setAlignment(Qt.AlignCenter)
            self.lbl_signup.setOpenExternalLinks(True)   # click mở browser
            self.lbl_signup.setStyleSheet(
                "font-size: 12px; color: #94A3B8; padding: 4px;")
            self.lbl_signup.setToolTip(
                f"Mở trang đăng ký: {SIGNUP_URL}")
            layout.addWidget(self.lbl_signup)

        layout.addWidget(QLabel("👤 Tên đăng nhập:"))
        self.txt_username = QLineEdit()
        self.txt_username.setPlaceholderText("Nhập username...")
        self.txt_username.setMinimumHeight(34)
        self.txt_username.returnPressed.connect(self._focus_password)
        layout.addWidget(self.txt_username)

        layout.addWidget(QLabel("🔑 Mật khẩu:"))
        pw_row = QHBoxLayout()
        pw_row.setSpacing(6)
        self.txt_password = QLineEdit()
        self.txt_password.setEchoMode(QLineEdit.Password)
        self.txt_password.setPlaceholderText("Nhập mật khẩu...")
        self.txt_password.setMinimumHeight(34)
        self.txt_password.returnPressed.connect(self._on_login)
        pw_row.addWidget(self.txt_password, 1)

        self.btn_eye = QPushButton("👁")
        self.btn_eye.setCheckable(True)
        self.btn_eye.setFixedSize(38, 34)
        self.btn_eye.setFocusPolicy(Qt.NoFocus)
        self.btn_eye.setToolTip("Hiện mật khẩu")
        self.btn_eye.toggled.connect(self._toggle_password_visibility)
        pw_row.addWidget(self.btn_eye)
        layout.addLayout(pw_row)

        self.chk_save = QCheckBox("💾 Lưu tài khoản và mật khẩu")
        self.chk_save.setCursor(Qt.PointingHandCursor)
        self.chk_save.setFocusPolicy(Qt.NoFocus)
        self.chk_save.toggled.connect(self._on_save_toggled)
        layout.addWidget(self.chk_save)

        self.lbl_status = QLabel("")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setStyleSheet(
            "color: #EF4444; font-size: 11px; font-weight: bold;")
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

        layout.addStretch()

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        self.btn_cancel = QPushButton("❌ Thoát")
        self.btn_cancel.setMinimumHeight(38)
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)

        self.btn_login = QPushButton("🔓 Đăng nhập")
        self.btn_login.setMinimumHeight(38)
        self.btn_login.setDefault(True)
        self.btn_login.clicked.connect(self._on_login)
        btn_layout.addWidget(self.btn_login)

        layout.addLayout(btn_layout)

        self.txt_username.setFocus()

    def _apply_dark_theme(self):
        self.setStyleSheet("""
            QDialog { background-color: #1a1b1e; color: #e0e0e0; }
            QLabel { color: #e0e0e0; font-size: 12px; }
            QLineEdit {
                background-color: #141517; border: 1px solid #373a40;
                border-radius: 4px; color: #fff; padding: 6px 10px;
                font-size: 13px;
            }
            QLineEdit:focus { border: 1px solid #4CAF50; }
            QPushButton {
                background-color: #25262b; border: 1px solid #373a40;
                color: #e0e0e0; border-radius: 4px;
                padding: 8px 16px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #2c2e33; }
            QPushButton#btnLogin {
                background-color: #22C55E; border: none; color: white;
            }
            QPushButton#btnLogin:hover { background-color: #16A34A; }
            QPushButton#btnCancel {
                background-color: #EF4444; border: none; color: white;
            }
            QPushButton#btnCancel:hover { background-color: #DC2626; }
            QPushButton:disabled {
                background-color: #4B5563; color: #9CA3AF;
            }
            QPushButton#btnEye { padding: 0; font-size: 15px; }
            QCheckBox { color: #e0e0e0; font-size: 12px; spacing: 8px; }
            QCheckBox::indicator {
                width: 15px; height: 15px; border: 1px solid #373a40;
                border-radius: 3px; background-color: #141517;
            }
            QCheckBox::indicator:checked {
                background-color: #22C55E; border: 1px solid #22C55E;
            }
        """)
        self.btn_login.setObjectName("btnLogin")
        self.btn_cancel.setObjectName("btnCancel")
        self.btn_eye.setObjectName("btnEye")

    def _focus_password(self):
        self.txt_password.setFocus()

    def _prefill_saved_login(self):
        """Điền sẵn tài khoản/mật khẩu đã lưu (nếu có) và tích checkbox."""
        username, password = load_saved_login()
        if username and password:
            self.txt_username.setText(username)
            self.txt_password.setText(password)
            self.chk_save.setChecked(True)
            self.txt_password.setFocus()
            self.txt_password.selectAll()

    def _toggle_password_visibility(self, show):
        self.txt_password.setEchoMode(
            QLineEdit.Normal if show else QLineEdit.Password)
        self.btn_eye.setText("🙈" if show else "👁")
        self.btn_eye.setToolTip("Ẩn mật khẩu" if show else "Hiện mật khẩu")

    def _on_save_toggled(self, checked):
        # Bỏ tích = xoá ngay thông tin đã lưu, khỏi phải chờ login thành công.
        if not checked:
            clear_saved_login()

    def _set_loading(self, loading: bool):
        self.txt_username.setEnabled(not loading)
        self.txt_password.setEnabled(not loading)
        self.btn_eye.setEnabled(not loading)
        self.chk_save.setEnabled(not loading)
        self.btn_login.setEnabled(not loading)
        self.btn_cancel.setEnabled(not loading)
        if loading:
            self.btn_login.setText("⏳ Đang kiểm tra...")
            self.lbl_status.setText("")
        else:
            self.btn_login.setText("🔓 Đăng nhập")

    def _on_login(self):
        username = self.txt_username.text().strip()
        password = self.txt_password.text()

        if not username or not password:
            self.lbl_status.setText("⚠ Vui lòng nhập đầy đủ!")
            return

        # ⭐ Chưa cấu hình Supabase → chặn
        if "xxxxxxxxxxxx" in SUPABASE_URL:
            self.lbl_status.setText(
                "⚠ Chưa cấu hình Supabase — sửa SUPABASE_URL trong api_client.py")
            return

        self._set_loading(True)
        self._worker = LoginWorker(username, password)
        self._worker.finished_signal.connect(self._on_result)
        self._worker.start()

    def _on_result(self, ok: bool, message: str, status: int, user: object):
        self._set_loading(False)

        if ok:
            self.authenticated = True
            # ⭐ Lưu thông tin user để main.py đọc + check license
            self.username = self.txt_username.text().strip()
            self.password = self.txt_password.text()

            if self.chk_save.isChecked():
                save_saved_login(self.username, self.password)
            else:
                clear_saved_login()

            # ⭐ Role + license info LẤY TỪ SERVER
            if isinstance(user, dict):
                self.user_id   = user.get("user_id")
                self.role      = user.get("role", "user")
                self.end_date  = user.get("end_date")
                self.days_left = user.get("days_left", 0)
                # ⭐ v24.23: Lưu session token
                self.tool_session_token = user.get("tool_session_token") or ""
            else:
                self.role = "user"

            logging.info(
                f"[Login] ✅ status={status} user={user} "
                f"role={self.role} days_left={self.days_left}")
            self.accept()
            return

        # Log theo mức độ
        if status == 401:
            logging.warning(f"[Login] ❌ 401 sai credentials: {message}")
        elif status == 403:
            logging.warning(f"[Login] 🚫 403 khoá/hết hạn/IP: {message}")
        elif status in (0, 408):
            logging.error(f"[Login] 🌐 Network/timeout: {message}")
        else:
            logging.error(f"[Login] ⚠ status={status}: {message}")

        self.lbl_status.setText(f"❌ {message}")
        self.txt_password.clear()
        self.txt_password.setFocus()