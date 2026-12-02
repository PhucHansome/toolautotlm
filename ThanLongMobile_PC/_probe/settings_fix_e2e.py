"""Probe 4 (e2e code da sua) tren o0NVT0o, auto dang BAT:
1) _enable_auto_pickup khi auto ON  (loi user bao)
2) _pool_set_auto(False)            (tat auto)
3) _enable_auto_pickup khi auto OFF
4) _pool_set_auto(True)             (bat lai — tra auto ve trang thai cu)
Chi PostMessage, khong cuop chuot/focus.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tlapp.bot.session import BotCore  # noqa: E402
from tlapp.bot.p_pool import BotPool  # noqa: E402
from tlapp.bot.p_pool_trade import BotPoolTrade  # noqa: E402
from tlapp.core.capture import PCCaptureAdapter  # noqa: E402
from pc_capture import emu_id_for_hwnd  # noqa: E402
from team_manager import TeamManager  # noqa: E402

HWND = 0x10440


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


def main():
    f = Fake()
    print('start', state(f))
    t0 = time.time()
    f._enable_auto_pickup()
    print('pickup(auto ON) %s in %.2fs' % (state(f), time.time() - t0))
    t0 = time.time()
    ok = f._pool_set_auto(False)
    print('set_auto(False) =', ok, state(f), 'in %.2fs' % (time.time() - t0))
    t0 = time.time()
    f._enable_auto_pickup()
    print('pickup(auto OFF) %s in %.2fs' % (state(f), time.time() - t0))
    t0 = time.time()
    ok = f._pool_set_auto(True)
    print('set_auto(True) =', ok, state(f), 'in %.2fs' % (time.time() - t0))
    print('end', state(f))


if __name__ == '__main__':
    main()