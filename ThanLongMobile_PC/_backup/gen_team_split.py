"""Sinh các module tlapp/team/* từ team_manager.py (chỉ DI CHUYỂN code)."""
import ast
import io
import os
import textwrap

SRC = os.path.join("_backup", "refactor_baseline", "team_manager.py")
src = io.open(SRC, encoding="utf-8").read()
lines = src.splitlines(keepends=True)


def seg(a, b):
    return "".join(lines[a - 1:b])


def write(path, text):
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)
    print("  ->", path, len(text.splitlines()), "lines")


# ────────────────────────── 1. state/runtime.py ──────────────────────────
runtime_head = '''"""runtime.py — cờ trạng thái runtime dùng chung cho mọi luồng bot.

Tách nguyên khối từ team_manager.py (v23.16+): stop/hijack/disconnect,
khoá lượt P4, train spot theo acc và resolve_map_id.
"""
import logging
import re
import time
import threading as _threading
from difflib import SequenceMatcher

from tlapp.text.text import normalize_map_name


'''
write("tlapp/state/runtime.py", runtime_head + seg(19, 381)
      + "\n__all__ = [n for n in dir() if not n.startswith('__')]\n")

# ────────────────────────── 2. ocr/tesseract.py ──────────────────────────
tes = seg(382, 517)
tes = tes.replace(
    "from resource_helper import resource_path, writable_path",
    "from tlapp.paths import RESOURCE_ROOT, resource_path, writable_path")
tes = tes.replace(
    "_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))",
    "_MODULE_DIR = RESOURCE_ROOT")
tes = tes.replace(
    "_candidates_dirs.append(os.path.dirname(os.path.abspath(__file__)))",
    "_candidates_dirs.append(RESOURCE_ROOT)")
assert "__file__" not in tes, "còn __file__ trong tesseract"
tes_head = '''"""tesseract.py — cấu hình pytesseract + kiểm tra engine (tách từ team_manager)."""
import logging
import os

from tlapp.paths import RESOURCE_ROOT, resource_path, writable_path


'''
write("tlapp/ocr/tesseract.py", tes_head + tes
      + "\n__all__ = [n for n in dir() if not n.startswith('__')]\n")

# ────────────────────────── 3. text/text.py ──────────────────────────
text_head = '''"""text.py — chuẩn hoá tiếng Việt/OCR + đọc toạ độ + ghi ảnh Unicode."""
import logging
import re
import unicodedata
from difflib import SequenceMatcher

import cv2
import numpy as np


'''
write("tlapp/text/text.py", text_head + seg(645, 652) + "\n\n"
      + seg(974, 1174)
      + "\n__all__ = [n for n in dir() if not n.startswith('__')]\n")

# ────────────────────────── 4. team/kernel.py ──────────────────────────
kernel = '''"""kernel.py — namespace dùng chung của TeamManager.

Gồm toàn bộ import + hằng số toạ độ/ROI/ngưỡng của team_manager.py cũ, và
re-export state/runtime, ocr/tesseract, text/text. Các mixin `from ... import *`
để method giữ nguyên cách tra cứu global như trước khi tách file.
"""
''' + seg(8, 17) + '''
from tlapp.paths import RESOURCE_ROOT, resource_path, writable_path

from tlapp.state.runtime import *          # noqa: F401,F403
from tlapp.ocr.tesseract import *          # noqa: F401,F403
from tlapp.text.text import *              # noqa: F401,F403


''' + seg(518, 644) + "\n\n" + seg(653, 973) + "\n\n" + seg(1175, 1268) + '''
__all__ = [n for n in dir() if not n.startswith('__')]
'''
write("tlapp/team/kernel.py", kernel)

# ────────────────────────── 5. mixin modules ──────────────────────────
tree = ast.parse(src)
cls = [n for n in tree.body
       if isinstance(n, ast.ClassDef) and n.name == "TeamManager"][0]

BUCKETS = {
    "core": """Kernel dùng chung của TeamManager: khởi tạo, sleep có bơm event,
click/chat primitive, tiền xử lý ảnh OCR.""",
    "reads": "Đọc tên nhân vật và ví vàng từ ảnh chụp.",
    "army": "Tab Quân Đoàn / Đội Ngũ: nhận diện trạng thái và click điều hướng.",
    "templates": "Tìm/nạp template ảnh (assets/templates) có cache.",
    "p1": "P1 — tạo quân đoàn, đổi đội, mời nhân vật vào đội.",
    "p2": "P2 — chat @GOTO để chạy tới bãi train và lưu toạ độ.",
    "p3": "P3 — về Đại Lý (nhận diện UI bằng template).",
    "navigation": "Đọc vị trí hiện tại + chờ tới đích (dùng chung P2/P3/P4).",
    "p4": "P4 — bán đồ tại Đại Lý, xử lý Phó Bản, quay lại bãi.",
    "p5": "P5 — popup cảnh báo + mất kết nối.",
    "p6": "P6 — popup Trọng Thương (hồi sinh) và luồng đi Đại Lý.",
}

B = {k: set() for k in BUCKETS}
B["core"].update("""
__init__ _target_devices _tap_at_720p _wait _sleep_with_event_pump
_sleep_p6_only _normalize_to_720p _ensure_debug_dir _save_debug_image
_cleanup_debug_screenshots _resolve_coord _click_element _type_text
chat_popup_open ensure_chat_popup_closed _adb_send_ctrl_combo
select_all_and_copy _preprocess_name_v21 _preprocess_coord_green_channel
_preprocess_coord_hsv_green _preprocess_coord_simple
_preprocess_coord_gray_raw _preprocess_yellow_clean _preprocess_yellow_loose
_run_ocr _crop_roi_720p _has_skill_bar_expanded
""".split())
B["p5"].update("""
_patch_analysis detect_phase_5_popup detect_disconnect_popup
_check_disconnect_by_hsv _detect_phase_5_patch_fallback handle_phase_5_once
""".split())
B["p6"].update("""
_phase6_title_red_ratio _phase6_btn_yellow_ratio detect_phase_6_popup
_detect_phase_6_patch_fallback handle_phase_6_once
_pc_p6_mount_and_goto_daily _pc_p6_screencap _pc_p6_mount_visible
_pc_p6_find_daily_chat_link
""".split())
B["reads"].update("""
_fix_name_ocr_errors _fix_name_il_confusion read_char_name
_quick_read_chat_location _read_name_from_chat _detect_bar_width
_money_templates _glyph_distance _match_money_digit _read_wallet_vang
read_money read_gold_with_retry CHAR_HP_FULL_RATIO CHAR_MP_FULL_RATIO
_MONEY_TPL_CACHE
""".split())
B["army"].update("""
detect_active_tab is_quan_doan_panel_open click_panel_expand
detect_army_screen_state verify_and_calibrate_diamond_coord
verify_and_calibrate_xac_nhan_coord verify_and_calibrate_close_x_coord
click_tab_doi_ngu click_diamond_quan_doan click_close_x_quan_doan
click_xac_nhan_chu_nhan
""".split())
B["p1"].update("""
execute_combined_dong_doi_and_quan_doan execute_phase_1
""".split())
B["p2"].update("""
verify_and_calibrate_chat_3_dots_coord verify_and_calibrate_chat_dropdown_coord
verify_and_calibrate_chat_dropdown_detail_quandoan_coord
verify_and_calibrate_chat_airplane_coord verify_and_calibrate_chat_send_coord
verify_and_calibrate_chat_input_box_coord verify_and_calibrate_close_popup_chat_coord
verify_and_calibrate_turnon_tab_quandoan_chat_coord
click_chat_3_dots click_chat_dropdown click_chat_dropdown_detail_quandoan
click_chat_dropdown_detail_thegi detect_tao_doi count_team_flags
execute_invite_team_14_steps click_chat_click_airplane click_chat_click_send
click_chat_input_box paste_chat_text click_chat_click_close_popup_chat
click_chat_click_turnon_tab_quandoan execute_combined_chat_3_dots_and_dropdown
execute_phase_2
""".split())
B["templates"].update("""
_resolve_asset_path _load_template _match_icon
P3_MATCH_THRESHOLD P3_MATCH_MARGIN P3_SCALES P3_ROI_PAD _template_cache
""".split())
B["p3"].update("""
detect_ui_state_details detect_ui_state_by_template execute_phase_3
""".split())
B["navigation"].update("""
_normalize_vietnamese_text find_best_map_match _is_dai_ly_text _is_other_map
detect_dai_ly_location wait_for_arrival_at_dai_ly _is_equipment_grid_empty
_preprocess_roi_for_ocr _ocr_multi_lang _clean_map_name_loose
_parse_location_from_text _read_location_from_roi _read_current_location_2line
read_chat_target_location read_current_location wait_for_arrival_at_target_location
""".split())
B["p4"].update("""
execute_phase_4_after_arrival _try_phase_4_branch_teleport
execute_post_arrival_steps wait_for_arrival_stuck_only _execute_phoban_flow
wait_and_click_phase_4
""".split())

ALIASES = {"execute_step_doi_ngu_then_quan_doan", "run_phase_1", "run_phase_2"}
ALIAS_BUCKET = {
    "execute_step_doi_ngu_then_quan_doan": "p1",
    "run_phase_1": "p1",
    "run_phase_2": "p2",
}

# kiểm tra phủ 100%
all_names, owner = set(), {}
for st in cls.body:
    if isinstance(st, ast.FunctionDef):
        nm = st.name
    elif isinstance(st, ast.Assign):
        nm = st.targets[0].id
    else:
        raise SystemExit(f"statement lạ: {ast.dump(st)[:80]}")
    all_names.add(nm)
    if nm in ALIASES:
        continue
    found = [b for b, names in B.items() if nm in names]
    assert len(found) == 1, f"{nm} thuộc {found}"
    owner[nm] = found[0]

unmapped = all_names - set(owner) - ALIASES
assert not unmapped, f"chưa phân loại: {unmapped}"

# gom node theo bucket, giữ thứ tự gốc
grouped = {b: [] for b in BUCKETS}
for st in cls.body:
    nm = st.name if isinstance(st, ast.FunctionDef) else st.targets[0].id
    if nm in ALIASES:
        continue
    b = owner[nm]
    grouped[b].append(st)

CLASS_NAMES = {
    "core": "TMCore", "reads": "TMReads", "army": "TMArmy",
    "templates": "TMTemplates", "p1": "TMP1", "p2": "TMP2", "p3": "TMP3",
    "navigation": "TMNavigation", "p4": "TMP4", "p5": "TMP5", "p6": "TMP6",
}
MODULE_NAMES = {
    "core": "core", "reads": "reads", "army": "army",
    "templates": "templates", "p1": "p1_quan_doan", "p2": "p2_chat_goto",
    "p3": "p3_ve_dai_ly", "navigation": "navigation", "p4": "p4_ban_do",
    "p5": "p5_canh_bao", "p6": "p6_trong_thuong",
}

def deindent_class_body(chunk):
    """Bỏ đúng 4 space đầu dòng, KHÔNG chuẩn hoá dòng toàn khoảng trắng
    (textwrap.dedent sẽ làm hỏng docstring có dòng trắng)."""
    out = []
    for line in chunk.split("\n"):
        out.append(line[4:] if line.startswith("    ") else line)
    return "\n".join(out)


for b, nodes in grouped.items():
    chunks = []
    for st in nodes:
        start = min([st.lineno] + [d.lineno for d in
                                   getattr(st, "decorator_list", [])])
        chunk = "".join(lines[start - 1:st.end_lineno])
        chunks.append(deindent_class_body(chunk).rstrip("\n"))
    body = "\n\n".join(chunks)
    # textwrap.indent bo qua dong toan khoang trang -> lam lech docstring;
    # tu them 4 space cho MOI dong khac rong.
    body = "\n".join(("    " + ln) if ln else ln for ln in body.split("\n"))
    content = ('"""%s\n\nTách từ TeamManager (team_manager.py) — logic giữ nguyên.\n"""\n'
               "from tlapp.team.kernel import *  # noqa: F401,F403\n\n\n"
               "class %s:\n%s\n") % (BUCKETS[b], CLASS_NAMES[b], body)
    write("tlapp/team/%s.py" % MODULE_NAMES[b], content)

# 2 method cũ gọi tên class trực tiếp -> trỏ về mixin sở hữu (cùng hàm).
def _sub(path, a, b):
    txt = io.open(path, encoding="utf-8").read()
    assert a in txt, (path, a)
    io.open(path, "w", encoding="utf-8", newline="\n").write(txt.replace(a, b))


_sub("tlapp/team/core.py",
     "TeamManager._sleep_with_event_pump", "TMCore._sleep_with_event_pump")
_sub("tlapp/team/navigation.py",
     "TeamManager._clean_map_name_loose", "TMNavigation._clean_map_name_loose")

# ────────────────────────── 6. manager.py ──────────────────────────
bases = ", ".join(CLASS_NAMES[b] for b in
                  ("core", "reads", "army", "templates", "p1", "p2", "p3",
                   "navigation", "p4", "p5", "p6"))
imps = "\n".join("from tlapp.team.%s import %s" % (MODULE_NAMES[b], CLASS_NAMES[b])
                 for b in ("core", "reads", "army", "templates", "p1", "p2",
                           "p3", "navigation", "p4", "p5", "p6"))
manager = '''"""manager.py — lớp TeamManager ghép từ các mixin theo giai đoạn."""
from tlapp.team.kernel import *  # noqa: F401,F403

%s


class TeamManager(%s):
    """API giữ nguyên như bản một-file trước đây."""

    execute_step_doi_ngu_then_quan_doan = TMP1.execute_phase_1
    run_phase_1 = TMP1.execute_phase_1
    run_phase_2 = TMP2.execute_phase_2
''' % (imps, bases)
write("tlapp/team/manager.py", manager)

# ────────────────────────── 7. facade ──────────────────────────
facade = '''"""team_manager.py — facade giữ API cũ.

Code đã được chia nhỏ trong tlapp/team/ + tlapp/state/ + tlapp/ocr/ +
tlapp/text/. File này chỉ re-export để mọi import cũ chạy y như trước.
"""
from tlapp.team.kernel import *  # noqa: F401,F403
from tlapp.team.manager import TeamManager  # noqa: F401

__all__ = ["TeamManager"] + [n for n in globals()
                             if not n.startswith("_") and n != "TeamManager"]
'''
write("team_manager.py", facade)
print("xong")
