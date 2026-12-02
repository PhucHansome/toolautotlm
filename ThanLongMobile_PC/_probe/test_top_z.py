"""Thử giả thuyết: chỉ cửa sổ TRÊN CÙNG nhận click UI.

Nâng o0 lên top (không activate) -> bấm 'Thiết lập' -> đo beige -> đóng X
-> trả ZzSUMERzZ (0x601E6) về top. Không đổi setting nào của game.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import win32con     # noqa: E402
import win32gui     # noqa: E402

from tlapp.core.pc_sync import WindowSync, PANEL_ROI, PANEL_BEIGE_MIN  # noqa: E402


def raise_top(hwnd):
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOP, 0, 0, 0, 0,
                          win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                          win32con.SWP_NOACTIVATE)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    o0, top = 0x503E8, 0x601E6
    print('beige o0 trước khi nâng:', end=' ')
    ws0 = WindowSync(o0, log=lambda m, lv='ACTION': print(m))
    f = ws0._capture()
    print(ws0._beige_frac(f, PANEL_ROI) if f is not None else None)

    raise_top(o0)
    time.sleep(0.4)
    print('--- o0 đã lên top, bấm Thiết lập ---')
    raised_after_open = False
    try:
        f = ws0._open_settings()
        ok = f is not None
        print('mở được Thiết lập:', ok,
              '| beige=',
              round(ws0._beige_frac(f, PANEL_ROI), 3) if ok else None)
        if ok:
            ws0._click((1099, 102), 'X đóng panel')
    finally:
        raise_top(top)
        time.sleep(0.3)
        print('--- đã trả ZzSUMERzZ về top ---')
    del raised_after_open


if __name__ == '__main__':
    main()
