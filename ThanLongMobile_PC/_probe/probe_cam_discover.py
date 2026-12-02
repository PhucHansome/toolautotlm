"""PROBE (read-only): liệt kê cửa sổ game + chụp khung o0 hiện tại.

Không kéo, không click — chỉ lấy thông tin và 1 ảnh để kiểm tra camera.
Chạy: python _probe/probe_cam_discover.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import win32gui
import win32process
import cv2

from tlapp.core.controller import PCController, controller_for_hwnd


def find_o0(wins):
    for w in wins:
        if not w.get("is_game"):
            continue
        t = (w.get("title") or "").lower()
        if "o0" in t:
            return w
    return None


def main():
    base = PCController()
    wins = base.list_windows()
    print("=== WINDOWS ===")
    for w in wins:
        _, pid = win32process.GetWindowThreadProcessId(w["hwnd"])
        print(f"0x{w['hwnd']:X} vis={win32gui.IsWindowVisible(w['hwnd'])} "
              f"ico={win32gui.IsIconic(w['hwnd'])} pid={pid} "
              f"{w['w']}x{w['h']} game={w['is_game']} exe={w['exe']} "
              f"| {w['title']!r}")

    o0 = find_o0(wins)
    print("\n=== O0 ===")
    if not o0:
        print("Không tìm thấy cửa sổ có 'o0' trong title.")
        return
    hwnd = o0["hwnd"]
    print(f"o0 hwnd=0x{hwnd:X} title={o0['title']!r}")

    ctrl = controller_for_hwnd(hwnd)
    ctrl.click_mode = "background"
    ctrl.allow_screen_fallback = False
    print("client_size:", ctrl.client_size())
    print("render_res :", ctrl.detect_render_resolution())
    print("client_rect_screen:", ctrl.client_rect_screen())
    print("child_hwnd:", hex(ctrl.child_hwnd) if ctrl.child_hwnd else None)

    frame = ctrl.capture()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "o0_cam_before.png")
    if frame is None:
        print("capture -> None (bị ẩn/che/đen).")
        return
    cv2.imwrite(out, frame)
    print("saved:", out, "shape=", frame.shape,
          "mean=", float(frame.mean()))


if __name__ == "__main__":
    main()
