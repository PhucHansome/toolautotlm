"""Probe: từ layout PC-menu, xác minh đường đi TRỰC TIẾP
   bánh răng 'Thiết lập' (1215,660) -> 'Cài đặt hệ thống'
   -> nút '[PC] Điều khiển đồng bộ' (978,634) -> panel sync.
Chỉ mở/đọc/đóng, KHÔNG bật-tắt sync.
"""
import sys, time, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.getcwd())

import cv2
from tlapp.core.pc_sync import (WindowSync, PANEL_ROI, BTN_SETTINGS,
                                BTN_PC_SYNC, X_CLOSE)

HWND = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x3024A
OUT = "_probe/shots"
os.makedirs(OUT, exist_ok=True)
ws = WindowSync(HWND, log=lambda m, l="ACTION": print("   ", l, m))


def beige(f):
    if f is None:
        return -1.0
    x0, y0, x1, y1 = PANEL_ROI
    s = f[y0:y1, x0:x1]
    b = s[:, :, 0].astype(int); g = s[:, :, 1].astype(int); r = s[:, :, 2].astype(int)
    m = ((b > 175) & (b < 225) & (g > 195) & (g < 240) & (r > 205) & (r < 250) & (r > b) & (g >= b))
    return float(m.mean())


f0 = ws._capture()
cv2.imwrite(f"{OUT}/pm_0_start_{HWND:X}.png", f0)
print(f"start beige={beige(f0):.3f}")

# 1) bánh răng Thiết lập -> Cài đặt hệ thống
ws._click(BTN_SETTINGS, "bánh răng Thiết lập")
time.sleep(1.2)
f1 = ws._capture()
cv2.imwrite(f"{OUT}/pm_1_settings_{HWND:X}.png", f1)
print(f"sau bánh răng beige={beige(f1):.3f}  (>=0.35 => panel mở)")

if beige(f1) >= 0.35:
    # 2) [PC] Điều khiển đồng bộ
    ws._click(BTN_PC_SYNC, "[PC] Điều khiển đồng bộ")
    time.sleep(1.2)
    f2 = ws._capture()
    cv2.imwrite(f"{OUT}/pm_2_syncpanel_{HWND:X}.png", f2)
    print(f"sau [PC] sync beige={beige(f2):.3f}  state={ws.read_sync_state(f2)}")
    # đóng
    ws._click(X_CLOSE, "X đóng sync")
    time.sleep(0.8)
    f3 = ws._capture()
    print(f"sau X beige={beige(f3):.3f}")
else:
    print("-> bánh răng KHÔNG mở panel")
print("DONE")
