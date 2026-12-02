"""Probe read-mostly: mo thanh auto -> bam Thiet lap, chup anh tung moc.

Chi tac dong cua so o0NVT0o (0x10440) bang PostMessage (khong cuop chuot,
khong doi focus). Khong bat/tat auto, khong bam vao ban do.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402

from tlapp.bot.context import (AUTO_MENU_COORD, AUTO_SETTINGS_COORD,
                               CLIENT_MODE)  # noqa: E402
from tlapp.core.capture import PCCaptureAdapter  # noqa: E402
from pc_capture import emu_id_for_hwnd  # noqa: E402
from team_manager import TeamManager  # noqa: E402

HWND = 0x10440
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'set_probe')
os.makedirs(OUT, exist_ok=True)


class P:
    def __init__(self):
        self.hwnd = HWND
        self.emu_id = emu_id_for_hwnd(HWND)
        self.adapter = PCCaptureAdapter(HWND)
        self.tm = TeamManager(adb_ctrl=self.adapter, hwnd=HWND)

    def cap(self):
        return self.adapter.screencap(self.emu_id)

    def tap(self, x, y):
        self.tm._tap_at_720p(x, y, CLIENT_MODE, self.emu_id)


def beige(frame, bx, by):
    if frame is None:
        return False
    h, w = frame.shape[:2]
    x = min(w - 1, int(bx * w / 1280.0))
    y = min(h - 1, int(by * h / 720.0))
    b, g, r = (int(v) for v in frame[y, x][:3])
    return (b, g, r), (b > 200 and g > 200 and r > 200)


def bar_red(frame):
    if frame is None:
        return -1
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = (1000, 100, 1035, 135)
    sub = frame[int(y1 * h / 720):int(y2 * h / 720),
                int(x1 * w / 1280):int(x2 * w / 1280)]
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
    hh = hsv[:, :, 0]
    mask = (((hh < 10) | (hh > 170))
            & (hsv[:, :, 1] > 150) & (hsv[:, :, 2] > 120))
    return int(mask.sum())


def dump(p, tag):
    f = p.cap()
    path = os.path.join(OUT, tag + '.png')
    if f is not None:
        cv2.imwrite(path, f)
    print(tag, 'red=', bar_red(f), 'beige=', beige(f, 640, 300))


def main():
    p = P()
    dump(p, '0_initial')
    print('tap menu', AUTO_MENU_COORD)
    p.tap(*AUTO_MENU_COORD)
    for ms in (200, 400, 800, 1500, 2500):
        time.sleep(ms / 1000.0)
        dump(p, '1_bar_%04dms' % ms)
    print('tap settings', AUTO_SETTINGS_COORD)
    p.tap(*AUTO_SETTINGS_COORD)
    for ms in (500, 500, 500, 1000, 1500):
        time.sleep(ms / 1000.0)
        dump(p, '2_set_%04dms' % ms)
    f = p.cap()
    if f is not None:
        cv2.imwrite(os.path.join(OUT, '3_final.png'), f)
    print('done')


if __name__ == '__main__':
    main()