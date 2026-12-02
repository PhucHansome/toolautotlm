"""Test end-to-end select_all_and_copy PC (khong focus, khong dung chuot that)."""
import io
import os
import sys
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8',
                              errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pyperclip  # noqa: E402

from tlapp.core.capture import PCCaptureAdapter  # noqa: E402
from tlapp.team.manager import TeamManager  # noqa: E402

HWND = 0x40384
adapter = PCCaptureAdapter(HWND)
tm = TeamManager(adb_ctrl=adapter, hwnd=HWND)

print('popup_open =', tm.chat_popup_open())

print('clear box by Send')
tm._tap_at_720p(362, 520, 'PC_OFFICIAL', adapter.emu_id)
time.sleep(1.0)

print('click airplane (38,520)')
tm._tap_at_720p(38, 520, 'PC_OFFICIAL', adapter.emu_id)
time.sleep(1.2)

pyperclip.copy('')
t0 = time.time()
value = tm.select_all_and_copy(adapter.emu_id, retries=2)
print(f'select_all_and_copy -> {value!r} ({time.time() - t0:.2f}s)')
print('clipboard =', repr(pyperclip.paste()))

import cv2  # noqa: E402
frame = adapter._ctrl.capture()
if frame is not None:
    cv2.imwrite(os.path.join(os.path.dirname(__file__), 'live',
                             'copy_e2e_box.png'), frame[540:580, 5:380])
    print('box crop saved')
