"""Harness chạy thử WindowSync (đồng bộ panel in-game) trên 1 cửa sổ.

Dùng: python _probe/run_pc_sync.py [main|sub] [hwnd_hex]
  - mặc định tìm cửa sổ có 'o0' trong title.
  - main: luồng acc trưởng (Đặt cửa sổ này điều khiển).
  - sub : luồng acc phụ (bỏ tích Chạm để di chuyển + Bật Sync).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tlapp.core.controller import PCController  # noqa: E402
from tlapp.core.pc_sync import WindowSync        # noqa: E402


def find_o0():
    for w in PCController().list_windows():
        if w.get("is_game") and "o0" in (w.get("title") or "").lower():
            return w["hwnd"], w.get("title")
    return None, None


def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else "main").lower()
    if len(sys.argv) > 2:
        hwnd = int(sys.argv[2], 0)
        title = ""
    else:
        hwnd, title = find_o0()
    if not hwnd:
        print("Không tìm thấy cửa sổ o0.")
        return
    print(f"hwnd=0x{hwnd:X} title={title!r} mode={mode}")

    ws = WindowSync(hwnd, log=lambda m, level="ACTION": print(m))
    ok = ws.run_main() if mode == "main" else ws.run_sub()
    print("RESULT:", "OK" if ok else "FAIL")


if __name__ == "__main__":
    main()
