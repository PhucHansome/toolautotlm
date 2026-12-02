"""So sanh 3 cach copy o chat tren cua so dang chay.

A) click o chat 2 lan + Ctrl+C PostMessage  (mo phong dung flow dang bi loi)
B) click o chat 1 lan + Ctrl+C PostMessage
C) click o chat 1 lan + Ctrl+C SendMessageTimeout (khong sinh WM_CHAR)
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
import pyperclip  # noqa: E402
import win32api  # noqa: E402
import win32con  # noqa: E402
import win32gui  # noqa: E402

from pc_controller import controller_for_hwnd  # noqa: E402

HWND = 0x40384
OUT = os.path.join(os.path.dirname(__file__), 'live')
c = controller_for_hwnd(HWND)


def shot(tag):
    f = c.capture()
    if f is None:
        print(tag, 'capture FAILED')
        return
    cv2.imwrite(os.path.join(OUT, f'copy_{tag}.png'), f[540:580, 5:380])


def send_btn():
    c.click_720(362, 520)
    time.sleep(0.9)


def airplane():
    c.click_720(38, 520)
    time.sleep(1.2)


def copy_post():
    pyperclip.copy('')
    ok = c.ctrl_combo(0x43)
    time.sleep(0.5)
    return ok, pyperclip.paste()


def _send_key(hwnd, vk, up):
    sc = win32api.MapVirtualKey(vk, 0) & 0xFF
    lparam = 1 | (sc << 16) | (0xC0000000 if up else 0)
    msg = win32con.WM_KEYUP if up else win32con.WM_KEYDOWN
    win32gui.SendMessageTimeout(hwnd, msg, vk, lparam, 0x0002, 2000)


def copy_send():
    pyperclip.copy('')
    hook = c._get_hook()
    if hook is None or not hook.set_ctrl(True):
        return 'NO_HOOK', pyperclip.paste()
    targets = [c.hwnd]
    if c.child_hwnd and c.child_hwnd != c.hwnd:
        targets.append(c.child_hwnd)
    try:
        c._fake_activate()
        for t in targets:
            _send_key(t, win32con.VK_CONTROL, False)
        time.sleep(0.04)
        for t in targets:
            _send_key(t, 0x43, False)
        time.sleep(0.06)
        for t in targets:
            _send_key(t, 0x43, True)
        time.sleep(0.04)
        for t in targets:
            _send_key(t, win32con.VK_CONTROL, True)
        time.sleep(0.06)
    finally:
        hook.set_ctrl(False)
    time.sleep(0.5)
    return True, pyperclip.paste()


def popup_open():
    f = c.capture()
    if f is None:
        return False
    roi = f[134:160, 25:200].reshape(-1, 3).mean(axis=0)
    b, g, r = (float(v) for v in roi)
    return r > 130 and (r - g) > 80 and (r - b) > 80


if not popup_open():
    print('popup closed -> opening')
    c.click_720(425, 675)
    time.sleep(1.0)
    c.click_720(127, 521)
    time.sleep(1.0)
    c.click_720(128, 490)
    time.sleep(1.0)
print('popup_open =', popup_open())

print('--- A: 2 click + post ---')
airplane()
c.click_720(77, 558)
time.sleep(1.0)
c.click_720(77, 558)
time.sleep(0.35)
print('A clipboard =', repr(copy_post()[1]))
shot('A')

print('--- B: 1 click + post ---')
send_btn()
airplane()  # noqa: E305
c.click_720(77, 558)
time.sleep(0.6)
print('B clipboard =', repr(copy_post()[1]))
shot('B')

print('--- C: 1 click + sendmsg ---')
send_btn()
airplane()  # noqa: E305
c.click_720(77, 558)
time.sleep(0.6)
print('C clipboard =', repr(copy_send()[1]))
shot('C')
