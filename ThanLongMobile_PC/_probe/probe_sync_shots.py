"""PROBE tương tác ngầm trên o0 để đo toạ độ panel 'Điều khiển đồng bộ PC'.

Không chiếm chuột (PostMessage + Frida virtual cursor). Mỗi bước: chờ,
bấm (nếu có), chờ 1.5s, chụp ảnh ra _probe/sync_XX_*.png.

Dùng: python _probe/probe_sync_shots.py <plan>
  plan là chuỗi lệnh ngăn cách bởi ';'
    c:X,Y      -> click ngầm (720p client)
    w:SEC      -> chờ SEC giây
    s:NAME     -> chụp ảnh sync_NAME.png
Ví dụ: "c:1155,653;w:1.5;s:1_settings"
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2
from tlapp.core.controller import PCController, controller_for_hwnd

OUT = os.path.dirname(os.path.abspath(__file__))
HWND = 0x5077C  # o0


def find_hwnd():
    base = PCController()
    for w in base.list_windows():
        if w.get("is_game") and "o0" in (w.get("title") or "").lower():
            return w["hwnd"]
    return HWND


def shoot(ctrl, name):
    frame = ctrl.capture()
    if frame is None:
        print(f"  capture {name} -> None")
        return
    out = os.path.join(OUT, f"sync_{name}.png")
    cv2.imwrite(out, frame)
    print(f"  saved {out} mean={float(frame.mean()):.1f}")


def main():
    plan = sys.argv[1] if len(sys.argv) > 1 else "c:1155,653;w:1.5;s:1_settings"
    hwnd = find_hwnd()
    print(f"hwnd=0x{hwnd:X}")
    ctrl = controller_for_hwnd(hwnd)
    ctrl.click_mode = "background"
    ctrl.allow_screen_fallback = False
    print("client:", ctrl.client_size(), "rect:", ctrl.client_rect_screen())
    for tok in plan.split(";"):
        tok = tok.strip()
        if not tok:
            continue
        kind, _, arg = tok.partition(":")
        if kind == "c":
            x, y = [int(v) for v in arg.split(",")]
            ctrl.click_720(x, y)
            print(f"  click {x},{y}")
            time.sleep(1.5)
        elif kind == "w":
            time.sleep(float(arg))
            print(f"  wait {arg}s")
        elif kind == "s":
            shoot(ctrl, arg)
        else:
            print(f"  ? {tok}")
    print("DONE")


if __name__ == "__main__":
    main()
