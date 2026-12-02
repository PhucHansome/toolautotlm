"""Probe: trên cửa sổ VAI TRÒ THEO SAU (không có bánh răng), bấm nút [Thiết lập]
của HUD 'Đồng bộ PC' (≈710,90) xem có mở panel 'Điều khiển đồng bộ PC' không.
Chỉ mở + chụp + đóng, KHÔNG bật/tắt sync.
"""
import sys, time, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.getcwd())

import cv2, numpy as np
from tlapp.core.pc_sync import WindowSync, PANEL_ROI

HWND = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x3024A
OUT = "_probe/shots"
os.makedirs(OUT, exist_ok=True)


def beige(frame, roi=PANEL_ROI):
    x0, y0, x1, y1 = roi
    s = frame[y0:y1, x0:x1]
    b = s[:, :, 0].astype(int); g = s[:, :, 1].astype(int); r = s[:, :, 2].astype(int)
    m = ((b > 175) & (b < 225) & (g > 195) & (g < 240) & (r > 205) & (r < 250) & (r > b) & (g >= b))
    return float(m.mean())


ws = WindowSync(HWND, log=lambda m, l="ACTION": print("   ", l, m))
f0 = ws._capture()
cv2.imwrite(f"{OUT}/hud_pre_{HWND:X}.png", f0)
print(f"[{HWND:X}] beige_pre={beige(f0):.3f} shape={None if f0 is None else f0.shape}")

# Thử bấm nút [Thiết lập] của HUD ở vài toạ độ quanh tâm (710,90)
for xy in [(710, 90), (712, 92), (705, 88)]:
    print(f"click HUD Thiết lập {xy}")
    ws._click(xy, f"HUD Thiết lập {xy}")
    time.sleep(0.6)
    f = ws._capture()
    cv2.imwrite(f"{OUT}/hud_after_{xy[0]}_{xy[1]}.png", f)
    print(f"   beige_after={beige(f):.3f}")
    if beige(f) >= 0.35:
        print("   -> PANEL MỞ")
        break
    # nếu không mở, thử toạ độ kế
else:
    print("   -> KHÔNG mở panel bằng HUD [Thiết lập]")

# đóng panel nếu có
fc = ws._capture()
if beige(fc) >= 0.35:
    ws._click((1099, 102), "X đóng")
    fc = ws._capture()
    print("sau X beige=", round(beige(fc), 3))
print("DONE")
