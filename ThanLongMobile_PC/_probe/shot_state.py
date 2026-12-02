"""Chụp read-only (PrintWindow) cửa sổ tool + các cửa sổ game để chẩn đoán."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import ctypes                       # noqa: E402
import numpy as np                  # noqa: E402
import cv2                          # noqa: E402
import win32gui                     # noqa: E402
import win32ui                      # noqa: E402

from config import APP_TITLE        # noqa: E402
from tlapp.core.controller import PCController  # noqa: E402

OUT = os.path.join(ROOT, '_probe', 'shots')
os.makedirs(OUT, exist_ok=True)


def shot(hwnd):
    try:
        l, t, r, b = win32gui.GetWindowRect(hwnd)
        w, h = r - l, b - t
        if w <= 0 or h <= 0:
            return None
        hdc = win32gui.GetWindowDC(hwnd)
        mfc = win32ui.CreateDCFromHandle(hdc)
        dc = mfc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(mfc, w, h)
        dc.SelectObject(bmp)
        ctypes.windll.user32.PrintWindow(hwnd, dc.GetSafeHdc(), 2)
        arr = np.frombuffer(bmp.GetBitmapBits(True), dtype=np.uint8)
        arr = arr.reshape(h, w, 4)
        img = cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
        win32gui.DeleteObject(bmp.GetHandle())
        dc.DeleteDC()
        mfc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hdc)
        return img
    except Exception as e:
        print('shot error', hex(hwnd), e)
        return None


def safe(name):
    return ''.join(c if c.isalnum() or c in '-_' else '_' for c in name)[:30]


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    found = []

    def _cb(h, _):
        if win32gui.IsWindowVisible(h):
            t = win32gui.GetWindowText(h)
            if t and t.startswith(APP_TITLE):
                found.append((h, t))
    win32gui.EnumWindows(_cb, None)
    for h, t in found:
        img = shot(h)
        if img is not None:
            p = os.path.join(OUT, f'tool_{safe(t)}_{h:X}.png')
            cv2.imwrite(p, img)
            print('tool:', p, img.shape)

    for w in PCController().list_windows():
        if not w.get('is_game'):
            continue
        h = w['hwnd']
        img = shot(h)
        if img is not None:
            p = os.path.join(OUT, f'game_{safe(w.get("title") or "")}_{h:X}.png')
            cv2.imwrite(p, img)
            print('game:', p, img.shape)


if __name__ == '__main__':
    main()
