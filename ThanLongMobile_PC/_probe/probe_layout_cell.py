"""Probe: bấm ô kim cương (layout toggle) ở ~ (1239,350) trên một cửa sổ game,
chụp trước/sau để xem nó đổi layout PC-menu <-> bàn phím kỹ năng.

Dùng controller background (PostMessage) — KHÔNG chiếm chuột.
"""
import sys, time, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.getcwd())

import cv2
from tlapp.core.pc_sync import WindowSync

HWND = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x3024A
CELL = (1239, 350)          # tâm ô kim cương giữa-phải
OUT = "_probe/shots"
os.makedirs(OUT, exist_ok=True)

ws = WindowSync(HWND, log=lambda m, l="ACTION": print("   ", l, m))

f0 = ws._capture()
cv2.imwrite(f"{OUT}/lay_0_before_{HWND:X}.png", f0)
print(f"[{HWND:X}] before shape={None if f0 is None else f0.shape}")

print(f"click cell {CELL}")
ws._click(CELL, f"ô layout {CELL}")
time.sleep(1.0)
f1 = ws._capture()
cv2.imwrite(f"{OUT}/lay_1_after_{HWND:X}.png", f1)
print("after 1 shot saved")

# in hoa vùng dưới-phải để thấy khác biệt (mobile wheel vs PC menu)
def diff(a, b):
    if a is None or b is None:
        return -1.0
    a = cv2.resize(a, (1280, 720)); b = cv2.resize(b, (1280, 720))
    d = cv2.absdiff(a, b).sum(axis=2)
    return float((d > 40).mean())

print(f"diff frac (before vs after) = {diff(f0, f1):.4f}")
print("DONE")
