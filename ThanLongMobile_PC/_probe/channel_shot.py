"""Thu click tab kenh o popup chat va chup lai de tim kenh Quan Doan."""
import io
import os
import sys
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8',
                              errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402

from pc_controller import controller_for_hwnd  # noqa: E402

HWND = 0x40384
OUT = os.path.join(os.path.dirname(__file__), 'live')
c = controller_for_hwnd(HWND)

f = c.capture()
if f is not None:
    cv2.imwrite(os.path.join(OUT, 'chan_0_before.png'), f[100:400, 0:440])
    print('before saved')

# Tab kenh goc tren-trai cua popup
c.click_720(62, 147)
time.sleep(1.0)
f = c.capture()
if f is not None:
    cv2.imwrite(os.path.join(OUT, 'chan_1_after.png'), f[100:400, 0:440])
    print('after saved')
