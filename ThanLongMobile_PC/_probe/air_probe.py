"""Probe P2 cycle-1: bấm máy bay (38,520) → chụp → bấm ô chat (77,558) → chụp.

Chỉ dùng click ngầm (PostMessage + chuột ảo), không chiếm chuột/focus.
Dùng: python _probe/air_probe.py 0x40384
"""
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tlapp.core.controller import PCController

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live")
AIR_XY = (38, 520)
INPUT_XY = (77, 558)
SEND_XY = (362, 520)
INPUT_ROI = (10, 545, 370, 575)      # ô nhập chat
CHAT_ROI = (10, 340, 380, 640)       # cả khung chat


def snap(ctrl, tag):
    frame = ctrl.capture()
    if frame is None:
        print(f"[{tag}] ❌ không chụp được")
        return None
    path = os.path.join(OUT, f"{tag}.png")
    cv2.imwrite(path, frame)
    x1, y1, x2, y2 = INPUT_ROI
    cv2.imwrite(os.path.join(OUT, f"{tag}_input.png"), frame[y1:y2, x1:x2])
    print(f"[{tag}] saved {os.path.basename(path)} shape={frame.shape}")
    return frame


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    hwnd = int(sys.argv[1], 0)
    ctrl = PCController()
    ctrl.set_hwnd(hwnd)
    ctrl.click_mode = "background"
    ctrl.allow_screen_fallback = False

    print(f"hwnd={hex(hwnd)} client={ctrl.client_size()}")
    snap(ctrl, "air_0_before")

    print(f"→ click máy bay {AIR_XY}")
    ctrl.click_720(*AIR_XY)
    for delay, tag in ((0.4, "air_1_air_0p4"), (1.0, "air_2_air_1p0"),
                       (2.0, "air_3_air_2p0")):
        time.sleep(delay if tag == "air_1_air_0p4" else 0.6)
        snap(ctrl, tag)

    print(f"→ click ô chat {INPUT_XY}")
    ctrl.click_720(*INPUT_XY)
    time.sleep(0.5)
    snap(ctrl, "air_4_input_click")
    return 0


if __name__ == "__main__":
    sys.exit(main())
