"""
pc_inject.py — Hook GetCursorPos trong game Unity (bằng Frida) để tạo "chuột ảo".

Vì sao cần: Game Unity đọc VỊ TRÍ CHUỘT VẬT LÝ (GetCursorPos/GetMessagePos/
GetCursorInfo) để xác định điểm chạm — không dùng lParam của PostMessage.
Hook này cho phép bot đặt 1 vị trí ảo: khi bật, mọi lời gọi các hàm trên
trong game đều trả về vị trí ảo → click ngầm (PostMessage) trúng đúng tọa độ
mà KHÔNG di chuyển chuột thật.

Cách dùng:
    hook = CursorHook(hwnd)          # resolve PID từ hwnd
    hook.set_virtual(sx, sy)         # đặt vị trí ảo (screen coords)
    ... PostMessage click ...
    hook.disable()                   # tắt chế độ ảo
    hook.detach()                    # gỡ khi không cần nữa
"""

import logging
import threading

try:
    import frida
except ImportError:
    frida = None

try:
    import win32gui
    import win32process
except ImportError:
    win32gui = win32process = None


_HOOK_JS = r"""
'use strict';
var virtual = { enabled: false, x: 0, y: 0, hwnd: 0, ctrl: false };

function attachCursor(fn) {
  var m = Process.getModuleByName('user32.dll');
  var addr = m.getExportByName(fn);
  if (!addr) {
    send('[inject] khong tim thay ' + fn);
    return;
  }
  if (fn === 'GetCursorPos') {
    Interceptor.attach(addr, {
      onEnter: function (args) { this.pPoint = args[0]; },
      onLeave: function (retval) {
        if (!virtual.enabled || !this.pPoint) return;
        try {
          this.pPoint.writeS32(virtual.x);
          this.pPoint.add(4).writeS32(virtual.y);
          retval.replace(1);
        } catch (e) {}
      }
    });
  } else if (fn === 'GetMessagePos') {
    Interceptor.attach(addr, {
      onLeave: function (retval) {
        if (!virtual.enabled) return;
        var lp = ((virtual.y & 0xFFFF) << 16) | (virtual.x & 0xFFFF);
        retval.replace(lp);
      }
    });
  } else if (fn === 'GetCursorInfo') {
    Interceptor.attach(addr, {
      onEnter: function (args) { this.pci = args[0]; },
      onLeave: function (retval) {
        if (!virtual.enabled || !this.pci) return;
        try {
          // CURSORINFO: cbSize(0) flags(4) hCursor(8) ptScreenPos(16)
          this.pci.add(16).writeS32(virtual.x);
          this.pci.add(20).writeS32(virtual.y);
        } catch (e) {}
      }
    });
  }
}

// Game Unity chỉ nhận click khi cửa sổ đang "active". Khi bot bấm ngầm,
// giả lập cửa sổ game là foreground/active để EventSystem xử lý sự kiện.
function attachActive(fn) {
  var m = Process.getModuleByName('user32.dll');
  var addr = m.getExportByName(fn);
  if (!addr) return;
  Interceptor.attach(addr, {
    onLeave: function (retval) {
      if (!virtual.enabled || !virtual.hwnd) return;
      try { retval.replace(ptr(virtual.hwnd)); } catch (e) {}
    }
  });
}

attachCursor('GetCursorPos');
attachCursor('GetMessagePos');
attachCursor('GetCursorInfo');
attachActive('GetForegroundWindow');
attachActive('GetActiveWindow');

// Ctrl "ảo": Unity đọc trạng thái phím bổ trợ bằng GetKeyState/GetAsyncKeyState
// chứ không lấy modifier từ message → post WM_KEYDOWN 'A' sẽ bị hiểu là gõ
// chữ thường. Giả trạng thái Ctrl đang nhấn để InputField hiểu Ctrl+A/Ctrl+C.
function attachKeyState(fn, modName) {
  var m;
  try { m = Process.getModuleByName(modName); } catch (e) { return; }
  var addr = null;
  try { addr = m.getExportByName(fn); } catch (e) { return; }
  if (!addr) return;
  Interceptor.attach(addr, {
    onEnter: function (args) { this.vk = args[0].toInt32() & 0xFFFF; },
    onLeave: function (retval) {
      if (!virtual.ctrl) return;
      if (this.vk === 0x11 || this.vk === 0xA2 || this.vk === 0xA3) {
        retval.replace(0x8000);
      }
    }
  });
}

attachKeyState('GetKeyState', 'user32.dll');
attachKeyState('GetAsyncKeyState', 'user32.dll');
attachKeyState('GetKeyState', 'win32u.dll');
attachKeyState('GetAsyncKeyState', 'win32u.dll');

// Unity dựng modifier của Event.current từ bảng phím 256 byte mà
// GetKeyboardState trả về → phải set bit Ctrl trong bảng đó.
function attachKeyboardState(modName) {
  var m;
  try { m = Process.getModuleByName(modName); } catch (e) { return; }
  var addr = null;
  try { addr = m.getExportByName('GetKeyboardState'); } catch (e) { return; }
  if (!addr) return;
  Interceptor.attach(addr, {
    onEnter: function (args) { this.p = args[0]; },
    onLeave: function (retval) {
      if (!virtual.ctrl || !this.p) return;
      try {
        this.p.add(0x11).writeU8(0x80);   // VK_CONTROL
        this.p.add(0xA2).writeU8(0x80);   // VK_LCONTROL
        this.p.add(0xA3).writeU8(0x80);   // VK_RCONTROL
      } catch (e) {}
    }
  });
}

attachKeyboardState('user32.dll');
attachKeyboardState('win32u.dll');

// TranslateMessage biến WM_KEYDOWN thành WM_CHAR dựa trên bàn phím THẬT
// (Ctrl không thật nhấn) → bot post 'A' sẽ bị chèn chữ 'a' đè mất vùng chọn.
// Chặn sinh WM_CHAR khi cờ Ctrl ảo đang bật.
function attachTranslate(modName) {
  var m;
  try { m = Process.getModuleByName(modName); } catch (e) { return; }
  var addr = null;
  try { addr = m.getExportByName('TranslateMessage'); } catch (e) { return; }
  if (!addr) return;
  Interceptor.attach(addr, {
    onEnter: function (args) { this.msg = args[0]; },
    onLeave: function (retval) {
      if (!virtual.ctrl || !this.msg) return;
      try {
        var w = this.msg.readU16();   // msg.message (UINT)
        if (w === 0x100 || w === 0x104) {   // WM_KEYDOWN / WM_SYSKEYDOWN
          retval.replace(0);
        }
      } catch (e) {}
    }
  });
}

attachTranslate('user32.dll');
attachTranslate('win32u.dll');

rpc.exports = {
  setVirtual: function (x, y, hwnd) {
    virtual.x = x | 0;
    virtual.y = y | 0;
    virtual.hwnd = hwnd | 0;
    virtual.enabled = true;
  },
  disable: function () { virtual.enabled = false; },
  isEnabled: function () { return virtual.enabled; },
  setCtrl: function (on) { virtual.ctrl = !!on; }
};
"""


class CursorHook:
    """Quản lý 1 phiên Frida hook con trỏ cho 1 cửa sổ game (1 PID)."""

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.pid = None
        self.session = None
        self.script = None
        self._lock = threading.Lock()
        self._resolve_pid()

    def _resolve_pid(self):
        if win32process is None or not self.hwnd:
            return
        try:
            _, self.pid = win32process.GetWindowThreadProcessId(self.hwnd)
        except Exception:
            self.pid = None

    def attach(self):
        """Inject agent Frida vào game và cài hook GetCursorPos."""
        if frida is None:
            logging.warning("[Inject] Chưa cài frida — pip install frida")
            return False
        if not self.pid:
            return False
        try:
            self.session = frida.attach(self.pid)
            self.script = self.session.create_script(_HOOK_JS)
            self.script.load()
            logging.info(f"[Inject] Đã hook GetCursorPos vào game PID={self.pid}")
            return True
        except Exception as e:
            logging.warning(f"[Inject] Lỗi attach frida (PID={self.pid}): {e}")
            self.session = None
            self.script = None
            return False

    def ensure_attached(self):
        with self._lock:
            if self.script is not None:
                return True
            return self.attach()

    def set_virtual(self, x, y):
        """Bật chuột ảo tại tọa độ màn hình (x, y) + giả lập cửa sổ active."""
        if not self.ensure_attached():
            return False
        try:
            self.script.exports.set_virtual(int(x), int(y), int(self.hwnd))
            return True
        except Exception as e:
            logging.warning(f"[Inject] set_virtual lỗi: {e}")
            self.script = None
            return False

    def set_ctrl(self, on):
        """Giả trạng thái phím Ctrl đang nhấn (cho Ctrl+A / Ctrl+C ngầm)."""
        if not self.ensure_attached():
            return False
        try:
            self.script.exports.set_ctrl(bool(on))
            return True
        except Exception as e:
            logging.warning(f"[Inject] set_ctrl lỗi: {e}")
            self.script = None
            return False

    def disable(self):
        if self.script is None:
            return
        try:
            self.script.exports.disable()
        except Exception:
            pass

    def detach(self):
        try:
            if self.script is not None:
                self.script.unload()
        except Exception:
            pass
        try:
            if self.session is not None:
                self.session.detach()
        except Exception:
            pass
        self.script = None
        self.session = None
