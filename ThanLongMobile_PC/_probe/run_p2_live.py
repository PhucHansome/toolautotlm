"""Chay dung BotP2._run_phase_2 (code production) tren cua so dang mo.

Bo qua buoc paste lenh Dai Ly (monkeypatch paste_chat_text) de khong
dich chuyen nhan vat; moi buoc con lai giu nguyen 100%.
"""
import io
import os
import sys
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8',
                              errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402

from tlapp.bot.p2_chat_goto import BotP2  # noqa: E402
from tlapp.core.capture import PCCaptureAdapter  # noqa: E402
from tlapp.state.runtime import get_train_spot  # noqa: E402
from tlapp.team.manager import TeamManager  # noqa: E402

HWND = 0x40384
OUT = os.path.join(os.path.dirname(__file__), 'live')


class _Sig:
    def emit(self, *a):
        pass


class ProbeBot(BotP2):
    def __init__(self, tm, emu_id):
        self.tm = tm
        self.emu_id = emu_id
        self.phase_changed = _Sig()
        self.config = {'goto_command': '@GOTO_2_218_199'}

    def _log(self, msg, level='INFO'):
        print(f'[{level}] {msg}')

    def _user_step(self, msg):
        print(f'[STEP] {msg}')

    def _user_info(self, msg):
        print(f'[INFO] {msg}')

    def _sleep(self, seconds):
        time.sleep(seconds)
        return True

    def _should_stop(self):
        return False


adapter = PCCaptureAdapter(HWND)
tm = TeamManager(adb_ctrl=adapter, hwnd=HWND)

tm.paste_chat_text = lambda *a, **k: print('[TEST] paste Dai Ly skipped')

bot = ProbeBot(tm, adapter.emu_id)
t0 = time.time()
ok = bot._run_phase_2()
print(f'--- _run_phase_2 -> {ok} ({time.time() - t0:.1f}s)')
print('train_spot stored =', get_train_spot(adapter.emu_id))

frame = adapter._ctrl.capture()
if frame is not None:
    cv2.imwrite(os.path.join(OUT, 'p2live_chat.png'), frame[330:650, 0:430])
    print('chat crop saved')
