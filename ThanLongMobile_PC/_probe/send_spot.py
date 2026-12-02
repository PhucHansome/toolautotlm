"""Gui lenh may bay trong o chat + xac nhan khong cuop focus."""
import io
import os
import sys
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8',
                              errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import win32gui  # noqa: E402

from pc_controller import controller_for_hwnd  # noqa: E402

HWND = 0x40384
OUT = os.path.join(os.path.dirname(__file__), 'live')
c = controller_for_hwnd(HWND)


def fg():
    h = win32gui.GetForegroundWindow()
    try:
        return f'0x{h:X} {win32gui.GetWindowText(h)[:40]!r}'
    except Exception:
        return f'0x{h:X}'


print('fg before =', fg())
c.click_720(362, 520)
time.sleep(1.0)
print('fg after  =', fg())

frame = c.capture()
if frame is not None:
    cv2.imwrite(os.path.join(OUT, 'send_spot_box.png'), frame[540:580, 5:380])
    cv2.imwrite(os.path.join(OUT, 'send_spot_chat.png'), frame[340:640, 5:380])
    print('crops saved')
