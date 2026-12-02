"""Probe 5: ca AUTO DANG TAT tren o0NVT0o -> _pool_turn_on_auto() that.

1) _pool_set_auto(False)  (dam bao auto tat)
2) _pool_turn_on_auto()   (luong that: Thiet lap/Nhat do -> bat auto)
Do thoi gian + chup anh tung moc. Chi PostMessage, khong cuop chuot.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402

from tlapp.bot.session import BotCore  # noqa: E402
from tlapp.bot.p_pool import BotPool  # noqa: E402
from tlapp.bot.p_pool_trade import BotPoolTrade  # noqa: E402
from tlapp.core.capture import PCCaptureAdapter  # noqa: E402
from pc_capture import emu_id_for_hwnd  # noqa: E402
from team_manager import TeamManager  # noqa: E402

HWND = 0x10440
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'set_probe')
os.makedirs(OUT, exist_ok=True)


class Fake(BotPool, BotPoolTrade, BotCore):
    def __init__(self):
        self.hwnd = HWND
        self.emu_id = emu_id_for_hwnd(HWND)
        self.adapter = PCCaptureAdapter(HWND)
        self.tm = TeamManager(adb_ctrl=self.adapter, hwnd=HWND)
        self.callback_queue = None
        self.is_running = True
        self.is_paused = False

    def _log(self, msg, level="INFO"):
        print('LOG', level, msg)

    def _user_info(self, msg):
        print('USER', msg)

    def _capture(self):
        return self.adapter.screencap(self.emu_id)

    def _should_stop(self):
        return False

    def _sleep(self, seconds):
        time.sleep(seconds)
        return True

    def _pump_pause(self):
        return None


def state(f):
    return 'bar=%s auto=%s' % (f._pool_bar_open(), f._pool_auto_state())


def shot(f, tag):
    fr = f._capture()
    if fr is not None:
        cv2.imwrite(os.path.join(OUT, tag + '.png'), fr)


def main():
    f = Fake()
    print('start', state(f))
    t0 = time.time()
    ok = f._pool_set_auto(False)
    print('set_auto(False) =', ok, state(f), 'in %.2fs' % (time.time() - t0))
    shot(f, 'e0_auto_off')
    time.sleep(1.0)

    print('--- _pool_turn_on_auto (AUTO OFF) ---')
    t0 = time.time()
    ok = f._pool_turn_on_auto()
    print('turn_on_auto =', ok, state(f), 'in %.2fs' % (time.time() - t0))
    shot(f, 'e1_after_turn_on')
    time.sleep(1.0)
    print('settled', state(f))
    shot(f, 'e2_settled')


if __name__ == '__main__':
    main()