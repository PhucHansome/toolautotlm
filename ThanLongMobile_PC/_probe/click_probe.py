"""Probe P3: đóng menu phải (1240,352) → mở rộng thanh skill (920,674).

Chụp trước/sau mỗi bước, chấm điểm template để biết UI đã về đúng trạng
thái đích chưa. Click ngầm (PostMessage + chuột ảo), không chiếm chuột.

Dùng:  python _probe/click_probe.py 0x3031E          # chụp + click
       python _probe/click_probe.py 0x3031E --dry    # chỉ chụp
"""
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tlapp.core.controller import PCController
from tlapp.team.kernel import (PHASE_3_SKILL_MATCH_SCALES,
                               PHASE_3_SKILL_MATCH_THRESHOLD,
                               ROI_SKILL_BAR_CHECK_720,
                               TEMPLATE_PHASE3_SKILL_OPEN_PATH)
from tlapp.team.p3_ve_dai_ly import TMP3
from tlapp.team.templates import TMTemplates

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live")
CLOSE_MENU_XY = (1240, 352)
EXPAND_BAR_XY = (920, 674)


class _Probe(TMTemplates, TMP3):
    def _normalize_to_720p(self, frame):
        return frame


probe = _Probe()


def snapshot(ctrl, tag):
    frame = ctrl.capture()
    if frame is None:
        print(f"[{tag}] ❌ không chụp được frame")
        return None, 0.0
    path = os.path.join(OUT, f"{tag}.png")
    cv2.imwrite(path, frame)
    info = probe.detect_ui_state_details(frame)
    x1, y1, x2, y2 = ROI_SKILL_BAR_CHECK_720
    roi = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    score, _ = probe._match_icon(roi, TEMPLATE_PHASE3_SKILL_OPEN_PATH,
                                 PHASE_3_SKILL_MATCH_SCALES)
    bar_open = score >= PHASE_3_SKILL_MATCH_THRESHOLD
    print(f"[{tag}] {os.path.basename(path)} | slot={info['state']} "
          f"(inv={info['score_inv']:.2f} skill={info['score_skill']:.2f}) "
          f"| thanh skill={score:.2f} "
          f"→ {'MỞ' if bar_open else 'THU GỌN'}")
    return info, score


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    hwnd = int(sys.argv[1], 0)
    dry = "--dry" in sys.argv
    ctrl = PCController()
    ctrl.set_hwnd(hwnd)

    info, bar_score = snapshot(ctrl, "0_before")
    if info is None:
        return 1
    if dry:
        print("[dry] không click.")
        return 0

    if info["state"] == "IN_INVENTORY":
        print(f"→ click {CLOSE_MENU_XY} để đóng menu phải")
        ctrl.click_720(*CLOSE_MENU_XY)
        time.sleep(1.0)
        info, bar_score = snapshot(ctrl, "1_after_close_menu")
        if info is None:
            return 1

    if bar_score < PHASE_3_SKILL_MATCH_THRESHOLD:
        print(f"→ click {EXPAND_BAR_XY} để mở rộng thanh skill")
        ctrl.click_720(*EXPAND_BAR_XY)
        time.sleep(4.0)
        snapshot(ctrl, "2_after_expand_bar")

    print("Xong.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
