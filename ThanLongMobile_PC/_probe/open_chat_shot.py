"""Mo popup chat bang dung chuoi click cua bot roi chup lai danh sach tin nhan."""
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

c.click_720(425, 675)
time.sleep(1.0)
c.click_720(127, 521)
time.sleep(1.0)
c.click_720(128, 490)
time.sleep(1.0)

f = c.capture()
if f is not None:
    cv2.imwrite(os.path.join(OUT, 'chat_after_p2.png'), f[90:660, 0:440])
    print('saved chat_after_p2.png')
