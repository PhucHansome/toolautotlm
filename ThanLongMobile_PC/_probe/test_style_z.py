"""Thử: mô phỏng đúng trạng thái MAIN (TOP + bỏ WS_EX_TRANSPARENT) cho o0.

Nếu mở được 'Cài đặt hệ thống' => nguyên nhân là TRANSPARENT/z-order.
Sau test: đóng panel (X) + trả lại style/z-order như cũ.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import win32con     # noqa: E402
import win32gui     # noqa: E402

from tlapp.core.pc_sync import WindowSync, PANEL_ROI  # noqa: E402


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    o0 = 0x503E8
    ex0 = win32gui.GetWindowLong(o0, win32con.GWL_EXSTYLE)
    print('exstyle trước:', hex(ex0),
          'TRANSPARENT=', bool(ex0 & win32con.WS_EX_TRANSPARENT))

    ws = WindowSync(o0, log=lambda m, lv='ACTION': print(m))
    try:
        # giống MAIN: lên top + tắt click-through
        win32gui.SetWindowLong(o0, win32con.GWL_EXSTYLE,
                               ex0 & ~win32con.WS_EX_TRANSPARENT)
        win32gui.SetWindowPos(o0, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                              win32con.SWP_NOACTIVATE |
                              win32con.SWP_FRAMECHANGED)
        time.sleep(0.3)
        ex1 = win32gui.GetWindowLong(o0, win32con.GWL_EXSTYLE)
        print('exstyle khi test:', hex(ex1))

        print('--- bấm Thiết lập ---')
        f = ws._open_settings()
        if f is not None:
            print('MỞ ĐƯỢC Thiết lập | beige=',
                  round(ws._beige_frac(f, PANEL_ROI), 3))
            ws._click((1099, 102), 'X đóng panel')
        else:
            print('KHÔNG mở được Thiết lập')
    finally:
        # trả nguyên trạng
        win32gui.SetWindowLong(o0, win32con.GWL_EXSTYLE, ex0)
        win32gui.SetWindowPos(o0, win32con.HWND_BOTTOM, 0, 0, 0, 0,
                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                              win32con.SWP_NOACTIVATE |
                              win32con.SWP_FRAMECHANGED)
        win32gui.SetWindowPos(0x601E6, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                              win32con.SWP_NOACTIVATE)
        time.sleep(0.2)
        print('--- đã trả style/z-order ---')


if __name__ == '__main__':
    main()
