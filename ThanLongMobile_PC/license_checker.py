"""
license_checker.py — Kiểm tra license định kỳ qua Supabase RPC.

Tái sử dụng `fn_login_v2` từ api_client.py — không cần RPC mới.
- Mỗi 30 phút gọi lại login → nếu code != 1 → license không hợp lệ
- Admin bypass (không cần check)
- Mất mạng → grace period 24h trước khi dừng
"""

import time
import logging
import threading
from datetime import datetime

import requests

from api_client import (
    SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_RPC_NAME,
    API_TIMEOUT, _headers,
)

# ⭐ v24.30: RPC riêng cho license check — KHÔNG ghi đè session token
SUPABASE_LICENSE_RPC = "fn_check_license"

# ═══════════════════════════════════════════════════════════════════
# CẤU HÌNH
# ═══════════════════════════════════════════════════════════════════
LICENSE_CHECK_INTERVAL_SEC = 30 * 60    # 30 phút
GRACE_PERIOD_HOURS = 24                 # Mất mạng 24h mới dừng
# ═══════════════════════════════════════════════════════════════════


def _call_login_rpc(username: str, password: str) -> dict:
    """
    ⭐ v24.30: Gọi RPC `fn_check_license` để check license.
    KHÔNG ghi đè tool_session_token → không kick session đang chạy.

    Trả về:
        {
            'code': 1/0/2/3/4  hoặc -1 (network error),
            'message': str,
            'network_error': bool,
        }
    """
    # ⭐ fn_check_license chỉ nhận 2 param
    payload = {
        "p_username": username,
        "p_password": password,
    }
    url = f"{SUPABASE_URL}/rest/v1/rpc/{SUPABASE_LICENSE_RPC}"

    try:
        r = requests.post(url, json=payload, headers=_headers(),
                          timeout=API_TIMEOUT)
    except requests.Timeout:
        return {'code': -1, 'message': 'Timeout', 'network_error': True}
    except requests.ConnectionError:
        return {'code': -1, 'message': 'Connection error', 'network_error': True}
    except Exception as e:
        return {'code': -1, 'message': str(e), 'network_error': True}

    if r.status_code != 200:
        return {
            'code': -1,
            'message': f'HTTP {r.status_code}',
            'network_error': True,
        }

    try:
        data = r.json()
    except Exception:
        return {'code': -1, 'message': 'Invalid JSON', 'network_error': True}

    if isinstance(data, list):
        data = data[0] if data else {}
    if not isinstance(data, dict):
        return {'code': -1, 'message': 'Invalid format', 'network_error': True}

    return {
        'code': data.get('code'),
        'message': data.get('message', ''),
        'user_id': data.get('user_id'),
        # Hạn license (server trả kèm khi code=1) — GUI hiển thị còn bao nhiêu ngày
        'end_date': data.get('end_date'),
        'days_left': data.get('days_left'),
        'network_error': False,
    }


# ═══════════════════════════════════════════════════════════════════
# LICENSE CHECKER THREAD
# ═══════════════════════════════════════════════════════════════════
class LicenseCheckerThread(threading.Thread):
    """
    Thread nền check license mỗi 30 phút.
    Callback `on_invalid(message)` gọi khi license KHÔNG hợp lệ.
    """

    def __init__(self, username, password,
                 on_invalid_callback=None,
                 on_tick_callback=None):
        super().__init__(daemon=True)
        self.username = username
        self.password = password
        self.on_invalid = on_invalid_callback
        self.on_tick = on_tick_callback
        self._running = True
        self._last_valid_time = time.time()
        self._invalid_notified = False

    def stop(self):
        self._running = False

    def _log(self, msg, level="INFO"):
        getattr(logging, level.lower(), logging.info)(f"[License] {msg}")

    def _do_check(self):
        now_str = datetime.now().strftime('%H:%M:%S')
        self._log(f"🔄 Check license... ({now_str})")

        result = _call_login_rpc(self.username, self.password)
        code = result.get('code')

        # ── Network error → grace period ──
        if result.get('network_error'):
            elapsed_h = (time.time() - self._last_valid_time) / 3600.0
            remaining_h = GRACE_PERIOD_HOURS - elapsed_h
            self._log(
                f"⚠️ Không check được: {result.get('message')} "
                f"(grace còn {remaining_h:.1f}h)",
                "WARNING")
            if remaining_h <= 0:
                self._notify_invalid(
                    f"Không kết nối được server trong {GRACE_PERIOD_HOURS}h.\n"
                    f"Vui lòng kiểm tra mạng hoặc liên hệ admin.")
            return

        # ── Code 1 = OK ──
        if code == 1:
            self._last_valid_time = time.time()
            self._log(f"✅ License hợp lệ — user='{self.username}'")
            if self.on_tick:
                try:
                    self.on_tick(True, result)
                except Exception:
                    pass
            return

        # ── Code 3 = hết hạn ──
        if code == 3:
            msg = (result.get('message')
                   or "Tài khoản đã hết hạn. Liên hệ admin để gia hạn.")
            self._log(f"⏰ LICENSE HẾT HẠN: {msg}", "ERROR")
            self._notify_invalid(
                f"⏰ Tài khoản đã hết hạn.\n\n{msg}")
            if self.on_tick:
                try:
                    self.on_tick(False, result)
                except Exception:
                    pass
            return

        # ── Code 2 = bị khoá ──
        if code == 2:
            msg = (result.get('message')
                   or "Tài khoản đã bị khoá. Liên hệ admin.")
            self._log(f"🚫 TÀI KHOẢN BỊ KHOÁ: {msg}", "ERROR")
            self._notify_invalid(f"🚫 Tài khoản đã bị khoá.\n\n{msg}")
            if self.on_tick:
                try:
                    self.on_tick(False, result)
                except Exception:
                    pass
            return

        # ── Code 0 / 4 = sai credentials / IP sai ──
        if code in (0, 4):
            msg = (result.get('message')
                   or "Thông tin đăng nhập không còn hợp lệ.")
            self._log(f"❌ LOGIN KHÔNG HỢP LỆ: {msg}", "ERROR")
            self._notify_invalid(
                f"❌ Thông tin đăng nhập không còn hợp lệ.\n\n{msg}")
            if self.on_tick:
                try:
                    self.on_tick(False, result)
                except Exception:
                    pass
            return

        # ── Code lạ ──
        self._log(f"⚠️ Mã lạ: code={code} msg={result.get('message')}",
                  "WARNING")

    def _notify_invalid(self, message):
        if self._invalid_notified:
            return
        self._invalid_notified = True
        if self.on_invalid:
            try:
                self.on_invalid(message)
            except Exception as e:
                logging.error(f"[License] Lỗi callback: {e}")

    def run(self):
        self._log(
            f"👁️ Bắt đầu check license mỗi "
            f"{LICENSE_CHECK_INTERVAL_SEC // 60} phút")

        # Check ngay lập tức
        self._do_check()

        # Loop
        while self._running:
            for _ in range(int(LICENSE_CHECK_INTERVAL_SEC)):
                if not self._running:
                    self._log("⏹ Dừng license checker")
                    return
                time.sleep(1.0)
            if not self._running:
                break
            self._do_check()

        self._log("⏹ Dừng license checker")