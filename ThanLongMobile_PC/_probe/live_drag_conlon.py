"""Test live: kéo danh sách Xa Truyền Chí (ngầm, PostMessage).

Chỉ kéo + chụp ảnh; KHÔNG bấm nút đích / Xác nhận.
Dùng: python live_drag_conlon.py <title_part> drag|restore|both
"""
import ctypes
import os
import sys
import time

import numpy as np
import win32con
import win32gui
import win32ui
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from tlapp.core.controller import controller_for_hwnd  # noqa: E402
from tlapp.team.kernel import PHASE_4_BRANCH_SCROLL_DRAG  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'live')


def find_hwnd(part):
    res = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        if win32gui.GetClassName(hwnd) != 'UnityWndClass':
            return
        if part.lower() in win32gui.GetWindowText(hwnd).lower():
            res.append(hwnd)

    win32gui.EnumWindows(cb, None)
    return res


def grab(hwnd, name):
    left, top, right, bot = win32gui.GetClientRect(hwnd)
    l, t = win32gui.ClientToScreen(hwnd, (left, top))
    r, b = win32gui.ClientToScreen(hwnd, (right, bot))
    w, h = r - l, b - t
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc = win32ui.CreateDCFromHandle(hwnd_dc)
    save = mfc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc, w, h)
    save.SelectObject(bmp)
    ok = ctypes.windll.user32.PrintWindow(hwnd, save.GetSafeHdc(), 2)
    info = bmp.GetInfo()
    buf = bmp.GetBitmapBits(True)
    arr = np.frombuffer(buf, dtype=np.uint8).reshape(
        info['bmHeight'], info['bmWidth'], 4)[:, :, :3][:, :, ::-1]
    win32gui.DeleteObject(bmp.GetHandle())
    save.DeleteDC()
    mfc.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwnd_dc)
    p = os.path.join(OUT, name)
    Image.fromarray(arr).save(p)
    print(f'  capture ok={ok} -> {p}')


def main():
    title = sys.argv[1] if len(sys.argv) > 1 else 'o0NVT0o'
    action = sys.argv[2] if len(sys.argv) > 2 else 'both'
    hs = find_hwnd(title)
    if not hs:
        print(f'Không thấy cửa sổ chứa "{title}"')
        return
    hwnd = hs[0]
    print(f'hwnd={hwnd:#x} "{win32gui.GetWindowText(hwnd)}"')
    ctrl = controller_for_hwnd(hwnd)
    x1, y1, x2, y2 = PHASE_4_BRANCH_SCROLL_DRAG

    grab(hwnd, f'drag_{title}_0_before.png')
    if action in ('drag', 'both'):
        print(f'  drag_720 ({x1},{y1}) -> ({x2},{y2})')
        print('  ret =', ctrl.drag_720(x1, y1, x2, y2))
        time.sleep(1.2)
        grab(hwnd, f'drag_{title}_1_after_up.png')
    if action in ('restore', 'both'):
        print(f'  drag_720 ({x2},{y2}) -> ({x1},{y2 + 40})')
        print('  ret =', ctrl.drag_720(x2, y2, x1, y2 + 40))
        time.sleep(1.2)
        grab(hwnd, f'drag_{title}_2_restored.png')


if __name__ == '__main__':
    main()
