import ctypes, ctypes.wintypes as wt, os, sys
import win32gui, win32ui, win32con
import numpy as np
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'live')
os.makedirs(OUT, exist_ok=True)


def list_windows():
    res = []
    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        cls = win32gui.GetClassName(hwnd)
        title = win32gui.GetWindowText(hwnd)
        if cls == 'UnityWndClass':
            res.append((hwnd, title))
    win32gui.EnumWindows(cb, None)
    return res


def grab(hwnd):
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
    arr = np.frombuffer(buf, dtype=np.uint8).reshape(info['bmHeight'], info['bmWidth'], 4)[:, :, :3][:, :, ::-1]
    win32gui.DeleteObject(bmp.GetHandle())
    save.DeleteDC()
    mfc.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwnd_dc)
    return ok, arr


def main():
    for hwnd, title in list_windows():
        try:
            ok, arr = grab(hwnd)
            p = os.path.join(OUT, f'now_{hwnd:X}.png')
            Image.fromarray(arr).save(p)
            print(f'{hwnd:#x} {title!r} printwindow={ok} -> {p} mean={arr.mean():.1f}')
        except Exception as e:
            print(f'{hwnd:#x} {title!r} ERR {e}')


if __name__ == '__main__':
    main()
