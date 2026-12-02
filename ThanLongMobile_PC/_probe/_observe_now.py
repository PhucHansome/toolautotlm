"""Chup tat ca cua so game dang mo (chi doc, khong click/khong focus)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402
from pc_controller import PCController, controller_for_hwnd, char_name_from_hwnd  # noqa: E402

c = PCController()
wins = [w for w in c.list_windows() if w['is_game']]
print(f'{len(wins)} game windows')
for i, w in enumerate(wins):
    ctrl = controller_for_hwnd(w['hwnd'])
    frame = ctrl.capture()
    name = char_name_from_hwnd(w['hwnd'])
    if frame is None:
        print(i, hex(w['hwnd']), name, w['w'], w['h'], 'capture=None')
        continue
    h, wd = frame.shape[:2]
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       f'_now_{i}_{name or "noname"}.png')
    cv2.imwrite(out, frame)
    print(i, hex(w['hwnd']), name, f'{wd}x{h}', f'mean={frame.mean():.1f}', out)
