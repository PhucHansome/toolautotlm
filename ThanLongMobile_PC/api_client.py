"""
api_client.py — Xác thực login qua Supabase RPC
- Gọi /rest/v1/rpc/fn_login_v2
- Server trả JSON: { code, message, user_id, username }
- code: 1=OK, 0=sai pass, 2=khoá, 3=hết hạn, 4=IP sai
- Log mọi lần login tự động ở server (không cần client làm gì)
"""

import socket
import uuid
import platform
import logging
import time
import requests
from packaging import version  # Cần cài: pip install packaging

from config import APP_VERSION


# ══════════════════════════════════════════════════════════════
# ⭐ CẤU HÌNH — sửa 2 dòng này thành project Supabase của bạn
# ══════════════════════════════════════════════════════════════
SUPABASE_URL      = "https://ujcmnkhjqeohtyorvusy.supabase.co"
SUPABASE_ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVqY21ua2hqcWVvaHR5b3J2dXN5Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTE3MjY3MDMsImV4cCI6MjEwNzMwMjcwM30.TdWVUXoyknN5SjEWrWPZCinIzL19j3RbHn2vfJklMcg"
SUPABASE_RPC_NAME = "fn_login_v2"
SUPABASE_SESSION_RPC = "fn_check_tool_session"   # ⭐ v24.23
SUPABASE_BUILD_RPC   = "fn_report_build"         # Pha A: ghi nhận build_id
API_TIMEOUT       = 10


# ══════════════════════════════════════════════════════════════
# MÃ LỖI TỪ SERVER → (HTTP status, message hiển thị)
# ══════════════════════════════════════════════════════════════
CODE_MAP = {
    1: (200, "✅ Đăng nhập thành công"),
    0: (401, "❌ Sai tài khoản hoặc mật khẩu. Liên hệ ADMIN: 0349108527"),
    2: (403, "🚫 Tài khoản đã bị khóa. Liên hệ ADMIN: 0349108527"),
    3: (403, "⏰ Tài khoản đã hết hạn. Liên hệ ADMIN: 0349108527"),
    4: (403, "💻 Máy này chưa được đăng ký hoặc đã vượt số máy cho phép.\n"
             "Liên hệ ADMIN để được hỗ trợ: 0349108527"),
}


# ══════════════════════════════════════════════════════════════
# HELPERS — lấy IP + Machine ID
# ══════════════════════════════════════════════════════════════
def get_local_ip() -> str:
    """Lấy IP LAN của máy (UDP trick — không gửi packet thật)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(1)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "0.0.0.0"


# ⭐ CACHE IP PUBLIC — tránh gọi API bên ngoài liên tục
_PUBLIC_IP_CACHE = {"ip": None, "ts": 0}
_PUBLIC_IP_TTL   = 300.0   # 5 phút


def get_public_ip() -> str:
    """
    Lấy IP PUBLIC của máy (cùng IP mà browser thấy khi truy cập web).
    Fallback về IP LAN nếu mọi API đều fail.

    Sử dụng cache 5 phút để tránh gọi API nhiều lần.
    """
    # ── Cache hit ──
    now = time.time()
    if _PUBLIC_IP_CACHE["ip"] and (now - _PUBLIC_IP_CACHE["ts"]) < _PUBLIC_IP_TTL:
        return _PUBLIC_IP_CACHE["ip"]

    # ── Danh sách API dự phòng ──
    services = [
        "https://api.ipify.org",              # trả IPv4 text thuần
        "https://ipv4.icanhazip.com",         # IPv4 của Cloudflare
        "https://ifconfig.me/ip",             # fallback
        "https://checkip.amazonaws.com",      # AWS fallback
    ]

    for url in services:
        try:
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                ip = r.text.strip()
                # Validate IPv4 cơ bản
                if ip and 6 <= len(ip) <= 45 and ip.count(".") >= 3:
                    _PUBLIC_IP_CACHE["ip"] = ip
                    _PUBLIC_IP_CACHE["ts"] = now
                    logging.info(f"[IP] 🌐 Public IP = {ip} (via {url})")
                    return ip
        except Exception as e:
            logging.debug(f"[IP] API {url} lỗi: {e}")
            continue

    # ── Fallback: dùng IP LAN ──
    fallback = get_local_ip()
    logging.warning(
        f"[IP] ⚠️ Không lấy được IP public — fallback LAN = {fallback}")
    _PUBLIC_IP_CACHE["ip"] = fallback
    _PUBLIC_IP_CACHE["ts"] = now
    return fallback


def get_machine_id() -> str:
    """Machine ID = MAC address + hostname (ổn định giữa các lần chạy)."""
    try:
        mac = uuid.getnode()
        mac_str = ":".join(
            f"{(mac >> ele) & 0xff:02X}" for ele in range(40, -1, -8))
        hostname = platform.node() or "unknown"
        return f"{hostname}-{mac_str}"
    except Exception:
        return "unknown-machine"


def _headers() -> dict:
    return {
        "apikey":        SUPABASE_ANON_KEY,
        "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
        "Content-Type":  "application/json",
        "User-Agent":    f"GoldTLM/{APP_VERSION}",
        "Accept":        "application/json",
    }


# ══════════════════════════════════════════════════════════════
# PUBLIC API — giữ signature (ok, message) cũ + mở rộng
# ══════════════════════════════════════════════════════════════
def verify_login(username: str, password: str):
    """
    Xác thực login qua Supabase RPC.

    Returns:
        (ok: bool, message: str, status_code: int, user_data: dict|None)

        status_code: 200 OK | 401 sai | 403 khoá/hết hạn/IP | 0 network | 500 server
    """
    # ── Chưa cấu hình ──
    if "xxxxxxxxxxxx" in SUPABASE_URL or "XXXXXX" in SUPABASE_ANON_KEY:
        return (False,
                "⚠ Chưa cấu hình Supabase — sửa SUPABASE_URL & ANON_KEY trong api_client.py",
                0, None)

    client_ip  = get_public_ip()     # ⭐ Dùng IP PUBLIC (giống browser)
    machine_id = get_machine_id()

    payload = {
        "p_username":   username,
        "p_password":   password,
        "p_ip":         client_ip,
        "p_machine_id": machine_id,
        "p_user_agent": f"GoldTLM/{APP_VERSION} ({platform.system()})",
    }

    url = f"{SUPABASE_URL}/rest/v1/rpc/{SUPABASE_RPC_NAME}"

    # ── Gọi RPC ──
    try:
        r = requests.post(url, json=payload, headers=_headers(),
                          timeout=API_TIMEOUT)
    except requests.Timeout:
        logging.error(f"[API] Timeout gọi {url}")
        return False, "⏱ Server không phản hồi (timeout)", 408, None
    except requests.ConnectionError as e:
        logging.error(f"[API] Connection error: {e}")
        return False, "🌐 Không kết nối được Supabase (kiểm tra mạng)", 0, None
    except Exception as e:
        logging.error(f"[API] Lỗi request: {e}")
        return False, f"⚠ Lỗi kết nối: {e}", 0, None

    # ── HTTP error (401/403/404...) ──
    if r.status_code != 200:
        # PostgREST trả JSON lỗi
        try:
            err = r.json()
            detail = err.get("message") or err.get("hint") or str(err)
        except Exception:
            detail = r.text[:200]
        logging.error(f"[API] RPC HTTP {r.status_code}: {detail}")
        return (False,
                f"🔧 Server lỗi HTTP {r.status_code}: {detail}",
                r.status_code, None)

    # ── Parse JSON ──
    try:
        data = r.json()
    except Exception:
        return False, f"⚠ Response không phải JSON: {r.text[:120]}", 500, None

    # RPC có thể trả về list [{}] hoặc object {}
    if isinstance(data, list):
        data = data[0] if data else {}
    if not isinstance(data, dict):
        return False, f"⚠ Response format lạ: {data}", 500, None

    code    = data.get("code")
    message = data.get("message", "UNKNOWN")
    user_id = data.get("user_id")

    # ── Map code → HTTP status + message ──
    if code in CODE_MAP:
        http_status, display_msg = CODE_MAP[code]
        ok = (code == 1)

        # Ghi log client (chỉ để debug, server đã log rồi)
        logging.info(
            f"[API] login user='{username}' ip='{client_ip}' "
            f"code={code} msg='{message}' → {'OK' if ok else 'FAIL'} "
            f"(role={data.get('role')}, days_left={data.get('days_left')})")

        user_data = None
        if ok:
            # ⭐ Role + license info lấy từ server (fn_login_v2)
            user_data = {
                "user_id":            user_id,
                "username":           username,
                "role":               data.get("role", "user"),
                "end_date":           data.get("end_date"),
                "days_left":          data.get("days_left", 0),
                "ip":                 client_ip,
                "machine_id":         machine_id,
                # ⭐ v24.23: Session token
                "tool_session_token": data.get("tool_session_token"),
            }
        return ok, display_msg, http_status, user_data

    # ── Code lạ ──
    return False, f"⚠ Mã phản hồi lạ: code={code} ({message})", 500, None



# ══════════════════════════════════════════════════════════════
# ⭐ v24.23: SESSION CHECKER — verify tool_session_token còn hợp lệ
# ══════════════════════════════════════════════════════════════
def check_tool_session(username: str, token: str) -> dict:
    """
    Verify session token còn hợp lệ không.

    Returns:
        { 'valid': bool, 'reason': str }

    ⚠️ Network error / server error → trả valid=True (KHÔNG kick user).
    Chỉ kick khi server trả valid=False rõ ràng.
    """
    if not username or not token:
        return {'valid': True, 'reason': 'MISSING_PARAMS'}

    payload = {
        'p_username': username,
        'p_token':    str(token),
    }
    url = f"{SUPABASE_URL}/rest/v1/rpc/{SUPABASE_SESSION_RPC}"

    try:
        r = requests.post(url, json=payload, headers=_headers(),
                          timeout=API_TIMEOUT)
    except Exception as e:
        logging.warning(f"[Session] Network error: {e}")
        return {'valid': True, 'reason': 'NETWORK_ERROR'}

    if r.status_code != 200:
        logging.warning(f"[Session] HTTP {r.status_code}")
        return {'valid': True, 'reason': f'HTTP_{r.status_code}'}

    try:
        data = r.json()
    except Exception:
        return {'valid': True, 'reason': 'INVALID_JSON'}

    if isinstance(data, list):
        data = data[0] if data else {}
    if not isinstance(data, dict):
        return {'valid': True, 'reason': 'INVALID_FORMAT'}

    return {
        'valid':  bool(data.get('valid', True)),
        'reason': data.get('reason', 'UNKNOWN'),
    }

# ══════════════════════════════════════════════════════════════
# PHA A: báo build_id lên server — CHỈ GHI LOG, KHÔNG CHẶN
# ══════════════════════════════════════════════════════════════
def report_build(username: str, build_id: str, app_version: str = "") -> bool:
    """Gửi build_id của bản đang chạy để đối chiếu sau này.

    Không ảnh hưởng luồng login: lỗi mạng / server đều im lặng trả False.
    Bản chạy từ source không có build_id → bỏ qua.
    """
    build_id = str(build_id or "").strip()
    if not username or not build_id:
        return False

    payload = {
        "p_username":    username,
        "p_build_id":    build_id,
        "p_app_version": app_version or "",
        "p_machine_id":  get_machine_id(),
        "p_ip":          get_public_ip(),
        "p_user_agent":  f"GoldTLM/{APP_VERSION} ({platform.system()})",
    }
    url = f"{SUPABASE_URL}/rest/v1/rpc/{SUPABASE_BUILD_RPC}"

    try:
        r = requests.post(url, json=payload, headers=_headers(), timeout=5)
    except Exception as e:
        logging.warning(f"[Build] không báo được build_id: {e}")
        return False

    if r.status_code != 200:
        logging.warning(f"[Build] HTTP {r.status_code}: {r.text[:120]}")
        return False

    logging.info(f"[Build] đã ghi nhận build_id={build_id} "
                 f"v{app_version} user='{username}'")
    return True


def check_app_version(current_version: str):
    """
    Trả về dict:
    {'status': 'OK'} 
    {'status': 'UPDATE_REQUIRED', 'url': '...', 'msg': '...'}
    """
    try:
        url = f"{SUPABASE_URL}/rest/v1/app_versions?id=eq.1&select=*"
        headers = {
            "apikey": SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {SUPABASE_ANON_KEY}"
        }
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code == 200 and len(resp.json()) > 0:
            data = resp.json()[0]
            min_ver = data.get('min_required_version', '1.0.0')
            latest_ver = data.get('latest_version', '1.0.0')
            update_url = data.get('update_url', '')
            force = data.get('force_update', False)
            
            # So sánh version (VD: 1.0.10 > 1.0.9)
            if version.parse(current_version) < version.parse(min_ver):
                return {
                    'status': 'UPDATE_REQUIRED', 
                    'url': update_url, 
                    'msg': f"Phiên bản {current_version} đã quá cũ (Yêu cầu tối thiểu: {min_ver}).\nVui lòng tải bản mới để tiếp tục."
                }
            elif force and version.parse(current_version) < version.parse(latest_ver):
                return {
                    'status': 'UPDATE_REQUIRED', 
                    'url': update_url, 
                    'msg': f"Đã có phiên bản mới {latest_ver}.\nVui lòng cập nhật để tránh lỗi."
                }
        return {'status': 'OK'}
    except Exception as e:
        # Mất mạng thì bỏ qua, không chặn user
        return {'status': 'OK', 'error': str(e)}