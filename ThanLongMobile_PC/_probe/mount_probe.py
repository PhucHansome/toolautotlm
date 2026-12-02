"""Probe nút Ngựa: click (860,676) rồi chụp liên tiếp để bắt thanh
"Đang triệu hồi". Click ngầm (PostMessage + chuột ảo), không chiếm chuột.

Dùng:  python _probe/mount_probe.py 0x103E4          # chụp + click + quan sát
       python _probe/mount_probe.py 0x103E4 --dry    # chỉ chụp
"""
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tlapp.core.controller import PCController
from tlapp.team.kernel import (COORD_PHASE_4_AFTER_ARRIVAL_STEP1_720,
                               P4_MOUNT_LOADING_SCALES,
                               P4_MOUNT_LOADING_THRESHOLD,
                               P4_MOUNT_LOADING_WAIT,
                               ROI_P4_MOUNT_LOADING_720,
                               TEMPLATE_P4_MOUNT_LOADING_PATH)
from tlapp.team.manager import TeamManager

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live")
HORSE_TPL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "horse.png")


class _T(TeamManager):
    def __init__(self):
        self.enable_debug_screenshots = False


tm = _T()


def full_frame_match(frame, tpl_path, scales=(0.9, 0.95, 1.0, 1.05, 1.1)):
    tg, mask = tm._load_template(tpl_path)
    if tg is None:
        return 0.0, None
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    best = (0.0, None)
    for s in scales:
        tw = int(round(tg.shape[1] * s))
        th = int(round(tg.shape[0] * s))
        rt = cv2.resize(tg, (tw, th), interpolation=cv2.INTER_AREA)
        r = cv2.matchTemplate(gray, rt, cv2.TM_CCOEFF_NORMED)
        _, mx, _, ml = cv2.minMaxLoc(r)
        if mx > best[0]:
            best = (mx, (ml[0], ml[1], tw, th))
    return best


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    hwnd = int(sys.argv[1], 0)
    dry = "--dry" in sys.argv
    ctrl = PCController()
    ctrl.set_hwnd(hwnd)

    f0 = ctrl.capture()
    if f0 is None:
        print("không chụp được frame")
        return 1
    cv2.imwrite(os.path.join(OUT, "mount_00_before.png"), f0)
    hs, hl = full_frame_match(f0, HORSE_TPL)
    print(f"[before] nút ngựa score={hs:.3f} loc={hl} | "
          f"thanh loading score={tm.detect_mount_loading(f0):.3f}")
    if dry:
        return 0

    print(f"→ click nút ngựa {COORD_PHASE_4_AFTER_ARRIVAL_STEP1_720}")
    ctrl.click_720(*COORD_PHASE_4_AFTER_ARRIVAL_STEP1_720)

    t0 = time.time()
    hits = []
    for i in range(1, 17):
        time.sleep(0.25)
        f = ctrl.capture()
        if f is None:
            continue
        t = time.time() - t0
        path = os.path.join(OUT, f"mount_{i:02d}.png")
        cv2.imwrite(path, f)
        score = tm.detect_mount_loading(f)
        fs, fl = full_frame_match(f, TEMPLATE_P4_MOUNT_LOADING_PATH,
                                  P4_MOUNT_LOADING_SCALES)
        mark = "  <-- TRONG ROI" if score >= P4_MOUNT_LOADING_THRESHOLD else ""
        print(f"  t={t:4.2f}s  ROI={score:.3f}  full={fs:.3f} @ {fl}{mark}")
        hits.append((t, score, fs, fl))
        if t > P4_MOUNT_LOADING_WAIT + 1.5:
            break

    best = max(hits, key=lambda h: h[2]) if hits else None
    print("\n--- KẾT LUẬN ---")
    if best:
        t, score, fs, fl = best
        print(f"max full-frame score={fs:.3f} tại t={t:.2f}s, box={fl}")
        print(f"ROI hiện tại {ROI_P4_MOUNT_LOADING_720} → score trong ROI "
              f"lúc đó = {score:.3f} (ngưỡng {P4_MOUNT_LOADING_THRESHOLD})")
        if fl:
            x, y, w, h = fl
            print(f"box thật: x {x}..{x + w}, y {y}..{y + h}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
