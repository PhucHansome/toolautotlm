"""Probe: chạy đầy đủ luồng PHỤ cho cửa sổ VAI TRÒ THEO SAU qua HUD.
Mở panel bằng HUD [Thiết lập] (710,90) → đọc state → toggle BẬT → xác nhận → X.
In giá trị template match để kiểm ROI/mẫu chữ BẬT/TẮT."""
import sys, time, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.getcwd())
import cv2
from tlapp.core.pc_sync import (WindowSync, PANEL_ROI, _TPL_BAT, _TPL_TAT,
                                SYNC_TEXT_ROI)

HWND = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x3024A
OUT = "_probe/shots"; os.makedirs(OUT, exist_ok=True)


def beige(frame, roi=PANEL_ROI):
    x0, y0, x1, y1 = roi
    s = frame[y0:y1, x0:x1]
    b = s[:, :, 0].astype(int); g = s[:, :, 1].astype(int); r = s[:, :, 2].astype(int)
    m = ((b > 175) & (b < 225) & (g > 195) & (g < 240) & (r > 205) & (r < 250) & (r > b) & (g >= b))
    return float(m.mean())


def match_vals(frame):
    x0, y0, x1, y1 = SYNC_TEXT_ROI
    roi = frame[y0:y1, x0:x1]
    sb = float(cv2.matchTemplate(roi, _TPL_BAT, cv2.TM_CCOEFF_NORMED).max())
    st = float(cv2.matchTemplate(roi, _TPL_TAT, cv2.TM_CCOEFF_NORMED).max())
    return sb, st


ws = WindowSync(HWND, log=lambda m, l="ACTION": print("   ", l, m))

f = ws._capture()
print(f"[{HWND:X}] beige_pre={beige(f):.3f}")
# mở bằng HUD
ws._click((710, 90), "HUD Thiết lập")
time.sleep(0.8)
f = ws._capture()
cv2.imwrite(f"{OUT}/ver_panel_open_{HWND:X}.png", f)
sb, st = match_vals(f)
print(f"panel beige={beige(f):.3f}  match BAT={sb:.2f} TAT={st:.2f}  state={ws.read_sync_state(f)}")

if ws.read_sync_state(f) == "TAT":
    print("toggle ->")
    ws._click((666, 214), "Bật/Tắt Sync")
    time.sleep(0.8)
    f2 = ws._capture()
    cv2.imwrite(f"{OUT}/ver_panel_toggled_{HWND:X}.png", f2)
    sb, st = match_vals(f2)
    print(f"after toggle beige={beige(f2):.3f} match BAT={sb:.2f} TAT={st:.2f} state={ws.read_sync_state(f2)}")
else:
    print("state không phải TAT -> bỏ qua toggle")

# đóng
ws._click((1099, 102), "X đóng")
time.sleep(0.5)
fc = ws._capture()
cv2.imwrite(f"{OUT}/ver_panel_closed_{HWND:X}.png", fc)
print("closed beige=", round(beige(fc), 3))
print("DONE")
