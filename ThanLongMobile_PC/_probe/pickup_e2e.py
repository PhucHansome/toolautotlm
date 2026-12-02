"""Dry-run thật: gọi BotCore._enable_auto_pickup trên cửa sổ game đang chạy."""
import sys
import time

sys.path.insert(0, '.')

import cv2

from tlapp.bot.session import BotCore
from tlapp.bot.p_pool import BotPool
from tlapp.bot.p_pool_trade import BotPoolTrade
from tlapp.core.capture import PCCaptureAdapter
from team_manager import TeamManager
from pc_capture import emu_id_for_hwnd

HWND = 0x303FC


class Fake(BotPool, BotPoolTrade, BotCore):
    def __init__(self):
        self.hwnd = HWND
        self.emu_id = emu_id_for_hwnd(HWND)
        self.adapter = PCCaptureAdapter(HWND)
        self.tm = TeamManager(adb_ctrl=self.adapter, hwnd=HWND)
        self.is_running = True
        self.is_paused = False

    def _log(self, msg, level="INFO"):
        print("LOG", level, msg)

    def _user_info(self, msg):
        print("USER", msg)

    def _capture(self):
        return self.adapter.screencap(self.emu_id)

    def _should_stop(self):
        return False

    def _sleep(self, seconds):
        time.sleep(seconds)
        return True


def main():
    f = Fake()
    t0 = time.time()
    f._enable_auto_pickup()
    print("duration %.1fs" % (time.time() - t0))
    frame = f._capture()
    cv2.imwrite('_probe/pickup_live/7_e2e_after.png', frame)
    print("saved")


if __name__ == '__main__':
    main()
