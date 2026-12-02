"""Probe 2 tren o0NVT0o: dong hop thoai dang mo -> bat auto -> mo Thiet lap
khi auto DANG CHAY, do thoi gian tung cu bam (khong cuop chuot/focus).

In ASCII de khong loi console. Khong bam vao ban do, khong doi ban.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402

from tlapp.bot.context import (AUTO_FIGHT_COORD, AUTO_MENU_COORD,
                               AUTO_PICKUP_SAVE_COORD, AUTO_SETTINGS_COORD,
                               CLIENT_MODE)  # noqa: E402
from tlapp.bot.p_pool import BotPool  # noqa: E402
from tlapp.core.capture import PCCaptureAdapter  # noqa: E402
from pc_capture import emu_id_for_hwnd  # noqa: E402
from team_manager import TeamManager  # noqa: E402

HWND = 0x10440
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'set_probe')
os.makedirs(OUT, exist_ok=True)


class P(BotPool):
    def __init__(self):
        self.hwnd = HWND
        self.emu_id = emu_id_for_hwnd(HWND)
        self.adapter = PCCaptureAdapter(HWND)
        self.tm = TeamManager(adb_ctrl=self.adapter, hwnd=HWND)
        self.config = {'pool_enabled': True}

    def _log(self, msg, level="INFO"):
        print('LOG', level, msg)

    def _capture(self):
        return self.adapter.screencap(self.emu_id)

    def _sleep(self, s):
        time.sleep(s)
        return True

    def tap(self, x, y):
        self.tm._tap_at_720p(x, y, CLIENT_MODE, self.emu_id)

    def _pt_window_open(self, frame=None):
        return False


def beige(frame):
    if frame is None:
        return False
    h, w = frame.shape[:2]
    b, g, r = (int(v) for v in frame[int(300 * h / 720), int(640 * w / 1280)][:3])
    return b > 200 and g > 200 and r > 200


def red(frame):
    if frame is None:
        return -1
    h, w = frame.shape[:2]
    sub = frame[int(100 * h / 720):int(135 * h / 720),
                int(1000 * w / 1280):int(1035 * w / 1280)]
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
    hh = hsv[:, :, 0]
    mask = (((hh < 10) | (hh > 170))
            & (hsv[:, :, 1] > 150) & (hsv[:, :, 2] > 120))
    return int(mask.sum())


def shot(p, tag):
    f = p._capture()
    if f is not None:
        cv2.imwrite(os.path.join(OUT, tag + '.png'), f)
    print(tag, 'red=%s beige=%s bar=%s auto=%s' % (
        red(f), beige(f), p._pool_bar_open(f), p._pool_auto_state()))


def wait_for(p, fn, timeout, poll=0.1):
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(poll)
        if fn():
            return round(time.time() - t0, 2)
    return None


def main():
    p = P()
    shot(p, 'a0_current')
    if beige(p._capture()):
        print('close dialog by save', AUTO_PICKUP_SAVE_COORD)
        p.tap(*AUTO_PICKUP_SAVE_COORD)
        time.sleep(1.2)
        shot(p, 'a1_after_save')
    print('ensure auto OFF first? current auto=', p._pool_auto_state())
    # open bar, measure
    p.tap(*AUTO_MENU_COORD)
    dt = wait_for(p, lambda: p._pool_bar_open(), 4.0)
    print('bar open after', dt)
    shot(p, 'a2_bar_open')
    # tap fight (on)
    p.tap(*AUTO_FIGHT_COORD)
    time.sleep(2.0)
    shot(p, 'a3_after_fight')
    # close bar
    p.tap(*AUTO_MENU_COORD)
    dt = wait_for(p, lambda: not p._pool_bar_open(), 4.0)
    print('bar closed after', dt)
    time.sleep(0.5)
    shot(p, 'a4_auto_on')
    # now auto ON: open bar again and settings, measure each step
    p.tap(*AUTO_MENU_COORD)
    dt = wait_for(p, lambda: p._pool_bar_open(), 4.0)
    print('runner bar open after', dt)
    shot(p, 'b0_bar_open_auto_on')
    p.tap(*AUTO_SETTINGS_COORD)
    dt = wait_for(p, lambda: beige(p._capture()), 5.0)
    print('settings dialog after', dt)
    shot(p, 'b1_settings_auto_on')
    if beige(p._capture()):
        p.tap(*AUTO_PICKUP_SAVE_COORD)
        time.sleep(1.0)
    shot(p, 'b2_final')
    print('done')


if __name__ == '__main__':
    main()