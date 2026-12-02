"""Chụp read-only 1 cửa sổ và đo beige frac của panel — KHÔNG click."""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2

from tlapp.core.controller import controller_for_hwnd
from tlapp.core.pc_sync import WindowSync, PANEL_ROI, HUD_ROI

hwnd = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x601E6
ctrl = controller_for_hwnd(hwnd)
ctrl.click_mode = "background"
ctrl.allow_screen_fallback = False

ws = WindowSync(hwnd)
for i in range(3):
    frame = ws._capture()
    if frame is None:
        print("capture None")
    else:
        print(f"[{i}] beige_panel={ws._beige_frac(frame, PANEL_ROI):.3f} "
              f"hud={ws._hud_visible(frame)} "
              f"sync_state={ws.read_sync_state(frame)}")
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           f"cap_{hwnd:X}_{i}.png")
        cv2.imwrite(out, frame)
        print("   saved", out)
    time.sleep(0.5)
