"""PROBE: kéo PHẢI ngầm trên o0 để xem camera có xoay không.

Nguyên tắc an toàn:
- 100% PostMessage + chuột ảo Frida (giống click ngầm). KHÔNG chuột thật.
- Nếu Frida hook không sẵn sàng -> KHÔNG kéo (tránh game đọc chuột thật).
- Chỉ tác động cửa sổ o0 (pid riêng).

Chạy: python _probe/probe_cam_drag.py
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2
import numpy as np
import win32api
import win32con
import win32gui

from tlapp.core.controller import PCController, controller_for_hwnd

HWND = 0x5077C          # o0NVT0o
DRAG = (540, 250, 840, 250)   # x1,y1,x2,y2 (720p) — dải giữa né UI
STEPS = 15


def right_drag(ctrl, x1, y1, x2, y2, steps=STEPS, hold=0.03):
    rx, ry = ctrl._client_xy(x1, y1)
    tx, ty = ctrl._client_xy(x2, y2)
    targets = [ctrl.hwnd]
    if ctrl.child_hwnd and ctrl.child_hwnd != ctrl.hwnd:
        targets.append(ctrl.child_hwnd)
    hook = ctrl._get_hook()
    if hook is None:
        raise RuntimeError("Frida hook KHÔNG sẵn sàng -> bỏ kéo (an toàn).")

    def virt(cx, cy):
        try:
            sx, sy = win32gui.ClientToScreen(ctrl.hwnd, (int(cx), int(cy)))
            hook.set_virtual(sx, sy)
        except Exception:
            pass

    lp = win32api.MAKELONG(int(rx) & 0xFFFF, int(ry) & 0xFFFF)
    try:
        # Đưa chuột ảo về điểm bắt đầu + vài nhịp để game "quen" vị trí
        virt(rx, ry)
        ctrl._fake_activate()
        for _ in range(2):
            for t in targets:
                win32api.PostMessage(t, win32con.WM_MOUSEMOVE, 0, lp)
            time.sleep(0.03)
        for t in targets:
            win32api.PostMessage(t, win32con.WM_RBUTTONDOWN,
                                 win32con.MK_RBUTTON, lp)
        time.sleep(max(0.03, hold))
        mlp = lp
        n = max(2, int(steps))
        for i in range(1, n + 1):
            cx = int(rx + (tx - rx) * i / n)
            cy = int(ry + (ty - ry) * i / n)
            virt(cx, cy)
            mlp = win32api.MAKELONG(cx & 0xFFFF, cy & 0xFFFF)
            for t in targets:
                win32api.PostMessage(t, win32con.WM_MOUSEMOVE,
                                     win32con.MK_RBUTTON, mlp)
            time.sleep(max(0.02, hold))
        time.sleep(0.06)
        for t in targets:
            win32api.PostMessage(t, win32con.WM_RBUTTONUP, 0, mlp)
        time.sleep(0.10)
    finally:
        hook.disable()


def cap(ctrl, name):
    f = ctrl.capture()
    if f is None:
        print(f"  [{name}] capture None")
        return None
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    cv2.imwrite(p, f)
    print(f"  [{name}] saved {f.shape} mean={float(f.mean()):.1f}")
    return f


def diff(a, b):
    if a is None or b is None:
        return None
    d = cv2.absdiff(a, b)
    region = d[150:560, 440:900]  # vùng scene trung tâm
    return float(d.mean()), float(region.mean())


def main():
    ctrl = controller_for_hwnd(HWND)
    ctrl.click_mode = "background"
    ctrl.allow_screen_fallback = False
    print("o0 client:", ctrl.client_size(), "rect:", ctrl.client_rect_screen())

    before = cap(ctrl, "cam_00_before.png")

    print(">>> Kéo phải lần 1:", DRAG)
    right_drag(ctrl, *DRAG)
    time.sleep(0.4)
    after1 = cap(ctrl, "cam_01_after_drag1.png")

    print(">>> Kéo phải lần 2:", DRAG)
    right_drag(ctrl, *DRAG)
    time.sleep(0.4)
    after2 = cap(ctrl, "cam_02_after_drag2.png")

    print("=== DIFF (toàn khung, vùng scene) ===")
    print("before vs after1:", diff(before, after1))
    print("after1 vs after2:", diff(after1, after2))
    print("before vs after2:", diff(before, after2))

    # dọn session frida của chính process này
    try:
        if ctrl._hook is not None:
            ctrl._hook.detach()
            ctrl._hook = None
    except Exception:
        pass


if __name__ == "__main__":
    main()
