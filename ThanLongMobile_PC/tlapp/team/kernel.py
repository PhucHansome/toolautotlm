"""kernel.py — namespace dùng chung của TeamManager.

Gồm toàn bộ import + hằng số toạ độ/ROI/ngưỡng của team_manager.py cũ, và
re-export state/runtime, ocr/tesseract, text/text. Các mixin `from ... import *`
để method giữ nguyên cách tra cứu global như trước khi tách file.
"""
import os
import re
import glob
import logging
import time
import threading as _threading
import unicodedata
from difflib import SequenceMatcher
import cv2
import numpy as np

from tlapp.paths import RESOURCE_ROOT, resource_path, writable_path

from tlapp.state.runtime import *          # noqa: F401,F403
from tlapp.ocr.tesseract import *          # noqa: F401,F403
from tlapp.text.text import *              # noqa: F401,F403


# ====================================================================
# TỌA ĐỘ & ROI
# ====================================================================
COORD_TAB_NHIEM_VU_720 = (48, 220)
COORD_TAB_DOI_NGU_720 = (128, 220)
COORD_TAB_NHIEM_VU_1080 = (72, 330)
COORD_TAB_DOI_NGU_1080 = (192, 330)
COORD_DIAMOND_QUAN_DOAN_720 = (270, 233)
COORD_DIAMOND_QUAN_DOAN_1080 = (405, 350)
COORD_BTN_XAC_NHAN_CHU_NHAN_720 = (545, 448)
COORD_BTN_XAC_NHAN_CHU_NHAN_1080 = (818, 672)
COORD_BTN_HUY_BO_720 = (735, 448)
COORD_BTN_HUY_BO_1080 = (1102, 672)
COORD_BTN_CLOSE_X_QUAN_DOAN_720 = (1108, 114)
COORD_BTN_CLOSE_X_QUAN_DOAN_1080 = (1662, 171)

COORD_BTN_CHAT_3_DOTS_720 = (425, 675)
COORD_BTN_CHAT_3_DOTS_1080 = (498, 969)
COORD_BTN_CHAT_DROPDOWN_720 = (127, 521)
COORD_BTN_CHAT_DROPDOWN_DETAIL_QUANDOAN_720 = (128, 490)
COORD_BTN_CHAT_DROPDOWN_AIRPLANE_720 = (38, 520)
COORD_BTN_CHAT_SEND_720 = (362, 520)
COORD_BTN_CHAT_CLOSE_POPUP_CHAT_720 = (408, 120)
COORD_BTN_CHAT_TURNON_TAB_QUANDOAN_720 = (762, 615)
COORD_BTN_CHAT_DROPDOWN_DETAIL_THEGI_720 = (115, 351)

ROI_TAO_DOI_720 = (98, 348, 138, 361)
ROI_TEAM_FLAGS_720 = (195, 231, 234, 442)
TEMPLATE_TAO_DOI_PATH = os.path.join("assets", "tao_doi_icon.png")

ROI_AUTO_BUTTON_720 = (1180, 140, 1260, 210)
COORD_INVENTORY_ACTION_720 = (1240, 352)   # ô HUD: đóng menu phải ("↩")
COORD_SKILL_AREA_STEP1_720 = (483, 581)    # skill "Ẩn Độn"
COORD_SKILL_AREA_STEP2_720 = (481, 533)    # item "Phù về Đại Lý"

COORD_PHASE_3_PRE_A_720 = (1073, 117)
COORD_PHASE_3_PRE_B_720 = (1017, 115)
PHASE_3_PRE_A_DELAY = 0.5
PHASE_3_PRE_B_DELAY = 0.5
PHASE_3_RETRY_MID_WAIT = 1.0     # ⭐ THÊM DÒNG NÀY

# ⭐ v23.45: Check skill bar mở bằng TEMPLATE MATCHING (icon skill tàng hình)
ROI_SKILL_BAR_CHECK_720 = (471, 568, 494, 592)   # 23×24 px
TEMPLATE_PHASE3_SKILL_OPEN_PATH = os.path.join(
    "assets", "phase3_skill_bar_open.png")
PHASE_3_SKILL_MATCH_THRESHOLD = 0.70
PHASE_3_SKILL_MATCH_SCALES = (0.90, 0.95, 1.00, 1.05, 1.10)
COORD_EXPAND_BUTTON_720 = (920, 674)
EXPAND_BUTTON_WAIT = 4.0
PHASE_3_STEP2_POST_WAIT = 20.0
PHASE_3_RETRY_STEP1_720 = (823, 361)
PHASE_3_RETRY_STEP1_WAIT = 0.5
PHASE_3_RETRY_STEP2_720 = (1080, 119)
PHASE_3_RETRY_STEP2_WAIT = 1.0
PHASE_3_RETRY_STEP3_720 = (903, 115)
PHASE_3_RETRY_STEP3_WAIT = 30.0
# ⭐ v23.43: Không dùng nữa — đã chuyển sang template matching
# SKILL_BAR_BRIGHT_THRESHOLD = 0.20

TEMPLATE_INVENTORY_PATH = os.path.join("assets", "icon_inventory.png")
TEMPLATE_SKILL_PATH = os.path.join("assets", "icon_skill.png")
TEMPLATE_DAILY_TEXT_PATH = os.path.join("assets", "daily_text.png")
DAILY_MATCH_THRESHOLD = 0.65

TAB_NHIEM_VU_BOX_720 = {"x1": 3, "y1": 203, "x2": 93, "y2": 236,
                       "width": 90, "height": 33, "center": (48, 220)}
TAB_DOI_NGU_BOX_720 = {"x1": 94, "y1": 203, "x2": 188, "y2": 236,
                      "width": 94, "height": 33, "target_letter_o": (128, 220)}
ROI_TAB_NHIEM_VU = (15, 207, 85, 232)
ROI_TAB_DOI_NGU = (105, 207, 175, 232)
# Panel trái (Nhiệm vụ/Đội ngũ) bị thu gọn → chỉ còn nút ">>" ở mép trái,
# bấm nút này để mở rộng panel trước khi thao tác tab/Quân Đoàn.
COORD_PANEL_EXPAND_720 = (28, 453)
ROI_PANEL_EXPAND_720 = (10, 437, 46, 472)
# ⭐ v23.58: ROI chứa slot icon UI (skill/túi thay phiên nhau)
ROI_HUD_ICON_SLOT = (1220, 334, 1256, 370)   # 36×36 px
STEP_DELAY = 1.0
COORD_BTN_CHAT_INPUT_720 = (77, 558)
CHAT_GOTO_TEXT = "@GOTO_2_218_199"
CHAT_INPUT_WAIT = 1.0
CHAT_PASTE_SETTLE = 0.5
ROI_DAILY_TELEPORT_720 = (1135, 30, 1279, 55)   # Giữ nguyên để tương thích cũ

# ⭐ v24.32: Tách ROI riêng cho TÊN và TỌA ĐỘ
ROI_DAILY_NAME_720  = (1140, 30, 1272, 43)   # ⭐ v24.33: 46 → 43 (cắt sát chữ ĐẠI LÝ)
ROI_DAILY_COORD_720 = (1136, 43, 1276, 60)   # Tọa độ dưới chữ vàng
# ============================================================
# MONEY COUNTER (v27.6) — CHỈ ĐỌC VÀNG
# ============================================================
# Client PC chỉ hiện ví tiền THẬT trong footer panel "Bỏ Lương" (panel này
# mở suốt P4 nên đọc được cả mốc before lẫn after):
#   [icon vàng] 173   [icon bạc] 20   [icon đồng] 35
# Số canh phải sát icon bên phải nó. Chỉ đọc ô VÀNG, bỏ qua bạc/đồng.
ROI_MONEY_WALLET_720 = (878, 570, 1066, 596)
MONEY_FIELD_RIGHT = (952, 987, 1022)   # biên phải (720p) của từng ô
MONEY_GLYPH_MAX_GAP = 4                # khe tối đa giữa 2 chữ số cùng ô
MONEY_MAX_VANG = 999_999
# Icon vàng nằm ngay phải số vàng — dùng để xác nhận footer ví đang hiện.
ROI_MONEY_GOLD_ICON_720 = (950, 574, 986, 596)
MONEY_GOLD_ICON_MIN = 40               # số pixel vàng tối thiểu

# Font bitmap của client (11 px) — dựng từ chính frame bán đồ; OCR thường
# nhầm 2↔9 ở cỡ chữ này nên so khớp bitmap đáng tin hơn.
MONEY_DIGIT_PATTERNS = {
    '0': ('01110', '11111', '11001', '10001', '10001', '10001',
          '10001', '10001', '11001', '11011', '01110'),
    '1': ('111', '111', '001', '001', '001', '001',
          '001', '001', '001', '001'),
    '2': ('01110', '11111', '10011', '10011', '00011', '00011',
          '00110', '01100', '11100', '11000', '11111'),
    '3': ('01110', '11111', '10011', '00001', '00011', '01110',
          '00011', '00001', '10001', '11011', '11110'),
    '4': ('000111', '000111', '001111', '001111', '011011', '011011',
          '110011', '111111', '111111', '000011', '000011'),
    '5': ('11111', '11111', '11000', '11000', '11111', '11011',
          '00001', '00001', '10001', '11111', '01111'),
    '6': ('00110', '01110', '11000', '10000', '11111', '11011',
          '10001', '10001', '10001', '11011', '01110'),
    '7': ('11111', '11111', '00011', '00011', '00011', '00110',
          '00110', '01110', '01100', '01100', '11100'),
    '8': ('01110', '11111', '11001', '11001', '11011', '01110',
          '11011', '10001', '10001', '11011', '01111'),
    '9': ('01110', '11111', '10011', '10001', '10001', '11011',
          '11111', '00111', '00011', '01110', '01100'),
}




PHASE_4_GATE_INTERVAL = 5.0
PHASE_4_GATE_MAX_WAIT = 300

# ⭐ v24.31: NÂNG CẤP OCR DETECT "ĐẠI LÝ"
DAILY_KEYWORDS = ('DAILY', 'DAILI', 'DAIIY', 'DAI1Y', 'DAI LY')

OTHER_MAP_KEYWORDS = (
    'mieucuong', 'mieucuang', 'mieu',
    'hoanglong', 'hoang',
    'truongbach', 'truong',
    'namchieu', 'namhai', 'nam',
    'quynhchau', 'quynh',
    'caoxuong', 'cao',
    'thaplymoc', 'thap',
    'daiuyen', 'hanhuyet', 'conlon',
)

DAILY_VARIANT_WEIGHTS = {
    0: 3,   # yellow_clean
    1: 2,   # yellow_loose
    2: 2,   # hsv_green
    3: 1,   # simple
    4: 1,   # gray_raw
}

# ── Bảng Bỏ Lương (PC): toạ độ + nhận diện view ────────────────────────
# Shop luôn mở ở view "Mua vật phẩm"; chỉ bán đúng khi đang ở tab "Bán vật
# phẩm" + lọc "Trang bị" + bật "Bán vật phẩm nhanh". Bấm mù vào view Mua sẽ
# mở popup mua hàng và acc đứng im giữa shop (lỗi 20:12 + 10:27).
COORD_SHOP_NPC_720 = (843, 478)
COORD_SHOP_NPC_OPTION_720 = (450, 421)   # "Người muốn mua gì nào?"
COORD_SHOP_TAB_BAN_720 = (134, 336)
COORD_SHOP_FILTER_EQUIP_720 = (800, 154)
COORD_SHOP_QUICK_SELL_720 = (211, 622)
COORD_SHOP_MODAL_CLOSE_720 = (781, 272)  # X của popup mua
COORD_SHOP_CLOSE_720 = (1098, 120)       # X của bảng Bỏ Lương
ROI_SHOP_TAB_MUA_720 = (78, 205, 190, 288)
ROI_SHOP_TAB_BAN_720 = (78, 292, 190, 378)
ROI_SHOP_FILTER_ALL_720 = (672, 132, 757, 178)
ROI_SHOP_FILTER_EQUIP_720 = (758, 132, 844, 178)
ROI_SHOP_QUICK_SELL_720 = (194, 605, 230, 640)
# Ngưỡng pixel (đo client 1280×720): tab Bán chọn 3047 vs Mua 742; lọc
# Trang bị chọn 2060 vs Toàn bộ 89; quick-sell bật 160 xanh vs 0.
SHOP_TAB_BAN_MIN_PX = 600
SHOP_TAB_BAN_RATIO = 2.0
SHOP_FILTER_EQUIP_MIN_PX = 400
SHOP_FILTER_EQUIP_RATIO = 4.0
SHOP_QUICK_SELL_MIN_PX = 25
# Thanh tiêu đề "Bỏ Lương" (gỗ nâu) — cờ "shop đang mở" dùng chung cho cả
# view Mua lẫn Bán (footer ví nằm khác chỗ ở 2 view nên không dùng được).
ROI_SHOP_TITLE_720 = (575, 88, 720, 118)
SHOP_TITLE_HSV_BROWN = ((5, 60, 30), (30, 255, 170))
SHOP_TITLE_MIN_PX = 1500
SHOP_VERIFY_POLL = 0.8
SHOP_REPAIR_MAX = 3
SHOP_EMPTY_CONFIRM_POLLS = 2          # lưới rỗng phải đúng 2 lần liên tiếp
SHOP_SELL_PROGRESS_TIMEOUT = 30.0     # ví không tăng → bấm X popup rồi bán tiếp
SHOP_SELL_STALL_TIMEOUT = 90.0        # không tiến triển → PARTIAL
PHASE_4_OPEN_SELL_DELAY = 4.0    # ⭐ v24.22: 2.0 → 4.0 (panel tiền cần thời gian render)
COORD_PHASE_4_SELL_LOOP_CLICK_720 = (700, 199)
PHASE_4_SELL_LOOP_INTERVAL = 1.0
PHASE_4_SELL_LOOP_MAX_WAIT = 300
ROI_EQUIPMENT_GRID_720 = (680, 195, 1090, 550)
EMPTY_GRID_STD_THRESHOLD = 25.0

# Shop đã được đóng + kiểm chứng trong wait_and_click_phase_4 trước khi chạy
# các bước dưới đây (click trị liệu trên shop mở = mở popup mua, acc đứng im).
PHASE_4_EXTENDED_STEPS = (
    ("click", 425, 673, 2.0, None),
    ("paste", 76, 555, 2.0, "@GOTO_2_291_171"),  # chỗ trị liệu (map Đại Lý)
    ("click", 365, 518, 2.0, None),
    ("click", 409, 107, 2.0, None),
    ("click", 632, 700, 0.0, None),    # ⭐ Chuyển sang dùng Stuck Detection
    ("click", 844, 478, 2.0, None),
    ("click", 450, 417, 2.0, None),
    ("click", 450, 417, 2.0, None),
    ("click", 450, 417, 2.0, None),
    ("click", 632, 649, 2.0, None),
)
# ── PC — bán đồ sau hồi sinh/PK (chốt 26/11) ──────────────────────────
# Phải xác nhận ĐÃ SÁT NPC Bỏ Lương (icon "..." + đứng yên 2 vòng) trước khi
# bấm; chưa tới thì gửi lại @GOTO Đại Lý qua chat, tối đa 2 lần, mỗi lần
# poll 60 s. Toạ độ dưới đây lấy từ flow trị liệu/Phó Bản đã chạy live.
P4_NPC_CONFIRM_MAX_WAIT = 60.0
P4_NPC_CONFIRM_RESEND = 2
P4_SELL_GOTO_CMD = '@GOTO_2_218_199'
P4_HEAL_CMD = '@GOTO_2_291_171'
P4_CHAT_OPEN_720 = (425, 673)
P4_CHAT_INPUT_720 = (76, 555)
P4_CHAT_SEND_720 = (365, 518)
P4_CHAT_CLOSE_720 = (409, 107)
P4_CHAT_LINK_NEWEST_720 = (632, 700)
# ⭐ v25.5: CẤU HÌNH CÁC MAP PHÓ BẢN
# Key là tên map đã được chuẩn hóa (bỏ dấu, viết hoa, xoá khoảng trắng)
PHOBAN_CONFIGS = {
    "PHOBANTHIENLONGTU": {
        "name_display": "Phó Bản Thiên Long Tự",
        "goto_npc_cmd": "@GOTO_10_99_48", # Lệnh gọi chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 25.0,          # Chờ chạy bộ tới cổng
        "wait_after_npc": 2.0,            # Chờ menu NPC mở
        "wait_after_enter": 6.0,          # Chờ load map phó bản
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN QUỶ CỐC
    # ══════════════════════════════════════════════════════════════
    "PHOBANQUYCOC": {
        "name_display": "Phó Bản Quỷ Cốc",
        "goto_npc_cmd": "@GOTO_16_77_60",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 25.0,            # Chờ chạy bộ tới cổng (có thể tăng nếu xa)
        "wait_after_npc": 2.0,              # Chờ menu NPC mở
        "wait_after_enter": 6.0,            # Chờ load map phó bản
    },
    
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN MỘ DUNG
    # ══════════════════════════════════════════════════════════════
    "PHOBANMODUNG": {
        "name_display": "Phó Bản Mộ Dung",
        "goto_npc_cmd": "@GOTO_15_160_26",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 2.0,
        "wait_after_enter": 6.0,
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN VÕ ĐANG
    # ══════════════════════════════════════════════════════════════
    "PHOBANVODANG": {
        "name_display": "Phó Bản Võ Đang",
        "goto_npc_cmd": "@GOTO_14_100_41",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 2.0,
        "wait_after_enter": 6.0,
    },     
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN ĐƯỜNG MÔN
    # ══════════════════════════════════════════════════════════════
    "PHOBANDUONGMON": {
        "name_display": "Phó Bản Đường Môn",
        "goto_npc_cmd": "@GOTO_17_151_37",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 2.0,
        "wait_after_enter": 6.0,
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN LĂNG BA ĐỘNG
    # ══════════════════════════════════════════════════════════════
    "PHOBANLANGBADONG": {
        "name_display": "Phó Bản Lăng Ba Động",
        "goto_npc_cmd": "@GOTO_11_44_66",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 2.0,
        "wait_after_enter": 6.0,
    },
    # ══════════════════════════════════════════════════════════════
    # ⭐ MỚI: PHÓ BẢN ĐÀO HOA
    # ══════════════════════════════════════════════════════════════
    "PHOBANDAOHOA": {
        "name_display": "Phó Bản Đào Hoa",
        "goto_npc_cmd": "@GOTO_18_234_184",   # ⚠️ ĐIỀN — lệnh chạy đến NPC cổng
        "npc_coord": (844, 478),          # Tọa độ click NPC mở menu
        "enter_coord": (450, 417),        # Tọa độ click vào cửa phó bản
        "wait_after_goto": 60.0,
        "wait_after_npc": 2.0,
        "wait_after_enter": 6.0,
    },
}

# ⭐ v22.7: COMMON_PRE = 5 bước setup chung trước khi vào FINAL_STEPS
PHASE_4_BRANCH_COMMON_PRE = (
    (1199, 114, 2.0),    # 1. Mở mini map
    (969, 251, 2.0),     # 2. Mở nội dung NPC
    (970, 381, 0.0),     # 3. Click trạm trên map (Sẽ dùng Stuck Detection)
    (1096, 118, 2.0),    # 4. Tắt popup thông báo
    (843, 479, 2.0),     # 5. Mở hội thoại
)
# ⭐ v22.6: mỗi map có 3 bước — mini map → trạm trung gian → trạm đích
# Bước 1: mở mini map (toạ độ riêng mỗi map)
# Bước 2: click (969, 251) — trạm trung gian (1s)
# Bước 3: click (970, 381) — trạm đích (5s)
#
# ⭐ 27/11: chốt theo mô tuýp "tên map đọc chat → nút bấm trong bảng Xa
# Truyền Chí" của user. Toạ độ = TÂM nút đo live trên cửa sổ 1280×720:
#   hàng 1 y=419: Lạc Dương (450) | Tổ Châu (829)
#   hàng 2 y=474: Nam Hải   (450) | Thảo Nguyên (829)
#   hàng 3 y=529: Hoàng Long Phủ (450) | Miêu Cương (829)
#   hàng 4 y=584: Thạch Lâm (450) | Vô Đi (829)
# Nút Xác nhận của bảng 50 xu: (450, 419).
PHASE_4_BRANCH_FINAL_STEPS = {
    # ── Nút trùng tên map đọc chat ──
    "MIEUCUONG":     ((829, 529, 2.0), (450, 419, 5.0)),   # Miêu Cương
    "NAMHAI":        ((450, 474, 2.0), (450, 419, 5.0)),   # Nam Hải
    "QUYNHCHAU":     ((450, 474, 2.0), (450, 419, 5.0)),   # → Nam Hải
    "HOANGLONGPHU":  ((450, 529, 2.0), (450, 419, 5.0)),   # Hoàng Long Phủ
    # ── Nút cùng khu, đi bộ tiếp tới bãi ──
    "LIEUTAY":           ((829, 474, 2.0), (450, 419, 5.0)),  # → Thảo Nguyên
    "THUYKINHHO":        ((829, 474, 2.0), (450, 419, 5.0)),  # → Thảo Nguyên
    "TIENVUONGPHAN":     ((829, 474, 2.0), (450, 419, 5.0)),  # → Thảo Nguyên
    "TRUONGBACHSON":     ((450, 529, 2.0), (450, 419, 5.0)),  # → Hoàng Long Phủ
    "HOANGLONGDONG":     ((829, 584, 2.0), (450, 419, 5.0)),  # → Vô Đi
    "MAILINH":           ((829, 584, 2.0), (450, 419, 5.0)),  # → Vô Đi
    "DIEMHO":            ((450, 584, 2.0), (450, 419, 5.0)),  # → Thạch Lâm
    "NAMCHIEU":          ((450, 584, 2.0), (450, 419, 5.0)),  # → Thạch Lâm
    "DAOHOANGUYEN":      ((450, 584, 2.0), (450, 419, 5.0)),  # → Thạch Lâm
    "THIENKHANHTHUDONG": ((450, 584, 2.0), (450, 419, 5.0)),  # → Thạch Lâm
    "BACHSADIEMKHANH":   ((450, 584, 2.0), (450, 419, 5.0)),  # → Thạch Lâm
    # ── Phải kéo danh sách lên 1 hàng mới thấy nút ──
    "CONLONSON":         ((450, 585, 2.0), (450, 419, 5.0)),  # Côn Lôn Sơn
    "CONLONPHUCDIA":     ((450, 585, 2.0), (450, 419, 5.0)),  # Côn Lôn Phúc Địa
}
# Map cần kéo danh sách (Unity bỏ qua con lăn) trước khi bấm nút đích.
PHASE_4_BRANCH_SCROLL_MAPS = {"CONLONSON","CONLONPHUCDIA"}
# Kéo tại rãnh giữa 2 cột (635) để không bấm nhầm nút; kéo dư sẽ kẹp ở
# cuối danh sách nên không thể trượt quá Côn Lôn Sơn.
PHASE_4_BRANCH_SCROLL_DRAG = (635, 560, 635, 440)
POST_ARRIVAL_STEPS = ((1078, 119, 2.0), (901, 115, 2.0))
COORD_PHASE_4_AFTER_ARRIVAL_STEP1_720 = (858, 677)   # nút Ngựa (triệu hồi)
PHASE_4_AFTER_ARRIVAL_DELAY1 = 5.0
COORD_PHASE_4_AFTER_ARRIVAL_STEP2_720 = (638, 695)
PHASE_4_AFTER_ARRIVAL_DELAY2 = 15.0

# ⭐ Bấm nút Ngựa xong PHẢI thấy thanh loading "Đang triệu hồi" (dải đen,
# chữ trắng, nằm trên hàng tab giữa khung chat) mới coi là lệnh lên ngựa
# đã ăn.
# ⚠️ Đo live 17/11: bấm lần 2 khi ĐANG cưỡi KHÔNG hiện thanh loading mà còn
# làm xuống ngựa → không bao giờ bấm lại, chỉ bấm đúng 1 lần rồi quan sát.
# Thanh chỉ sống ~2.1s (score 1.00 lúc vừa hiện, 0.90 khi fill cam đầy).
TEMPLATE_P4_MOUNT_LOADING_PATH = os.path.join(
    "assets", "phase4_mount_loading.png")
ROI_P4_MOUNT_LOADING_720 = (520, 580, 760, 650)
P4_MOUNT_LOADING_THRESHOLD = 0.85   # khớp đúng ~1.00, khớp rác ~0.55
P4_MOUNT_LOADING_SCALES = (0.95, 1.0, 1.05)
P4_MOUNT_LOADING_WAIT = 3.0         # chờ tối đa sau lần bấm duy nhất
P4_MOUNT_LOADING_POLL = 0.5

# ⭐ Nút tương tác NPC "..." (vòng tròn + 3 chấm): hiện khi đứng sát NPC
# (NPC bán hiện nhãn "Bỏ Lương", NPC Trị liệu hiện nhãn tương ứng). Từ
# 29/11 mode dồn vàng khoá (stuck_arrive=True) KHÔNG đòi icon — chốt bằng
# đứng yên 2 vòng; luồng THƯỜNG vẫn giữ mốc icon này.
TEMPLATE_NPC_ACTION_DOT_PATH = os.path.join("assets", "npc_action_dot.png")
ROI_NPC_ACTION_DOT_SEARCH_720 = (700, 380, 1050, 600)
# Đo thực tế 3s trên cửa sổ main: icon KHÔNG ẩn mà nhấp nháy SÁNG/MỜ
# (~1.4s/chu kỳ). Pha sáng score 0.76–0.93, pha mờ 0.35–0.55 → đặt ngưỡng
# 0.45 để lần poll nào cũng thấy icon; chống chốt nhầm khi còn đang chạy
# dựa vào "toạ độ HUD không đổi" bên dưới, không dựa vào score.
NPC_ACTION_DOT_MATCH_THRESHOLD = 0.45
NPC_ACTION_DOT_SCALES = tuple(np.linspace(0.85, 1.20, 8))
NPC_ACTION_DOT_POLL_INTERVAL = 1.0
NPC_ACTION_DOT_MAX_WAIT = 300.0
NPC_ACTION_DOT_STUCK_REQUIRED = 2
NPC_ACTION_DOT_UNREADABLE_RECLICK = 5
# Chốt 29/11 (user): mode dồn vàng khoá "đã tới nơi" = đứng yên 2 vòng
# liên tiếp (toạ độ HUD lệch ≤1 px) — KHÔNG đòi icon "..." (điểm chờ Đại
# Lý không có NPC nên icon không bao giờ hiện, đòi icon sẽ bấm lại link
# mãi). Luồng thường vẫn cần icon "..." hiện đủ số vòng dưới đây.
NPC_ACTION_DOT_MIN_COUNT = 1
NPC_ACTION_DOT_CONFIRM_POLLS = 2    # icon phải hiện 2 vòng liên tiếp
# Mốc "đứng yên" = toạ độ HUD KHÔNG đổi; chỉ cho phép lệch tối đa 1 px
# mỗi trục (nhiễu OCR). Lệch >=2 px nghĩa là nhân vật còn xê dịch → chưa
# chốt "đã tới NPC" dù icon "..." đã hiện.
NPC_ACTION_DOT_COORD_TOLERANCE = 1
# Cứu hộ đích NPC trong mode dồn vàng khoá (chốt 29/11): auto-walk dừng
# non (live: đứng (224,204) còn Bỏ Lương ở (218,199)) và icon "..." không
# hiện → đứng yên mà lệch đích > ARRIVE_TOL px thì bấm lại dòng chat, tối
# đa MAX_RECLICKS lần, rồi mới bỏ lượt.
NPC_ACTION_DOT_ARRIVE_TOL = 2
NPC_ACTION_DOT_MAX_RECLICKS = 2
# Hai tâm gần hơn 28px coi là cùng 1 icon (gộp trùng giữa các scale).
NPC_ACTION_DOT_DISTINCT_MIN_PX = 28
# Toast hệ thống "Vị trí này không thể đến được!" (chữ cyan giữa-trên màn
# hình): game chỉ báo khi bấm link tới ĐÚNG chỗ nhân vật đang đứng → đó là
# bằng chứng ĐÃ TỚI ĐÍCH, chat/bấm link tiếp là vô nghĩa (user chốt 29/11,
# live 15:03 phụ kẹt (240,217) + toast mà vẫn bấm lại link 37 lần).
# Dò bằng mẫu nhị phân theo màu chữ cyan nên không phụ thuộc nền phía sau.
TEMPLATE_UNREACHABLE_TOAST_PATH = os.path.join(
    "assets", "pool_toast_unreachable.png")
ROI_UNREACHABLE_TOAST_720 = (440, 60, 840, 140)
UNREACHABLE_TOAST_THRESHOLD = 0.70
P4_YELLOW_MIN_RATIO = 0.025
P4_GREEN_MIN_RATIO = 0.012
COORD_PHASE_4_CLICK_CHAT_LINE_720 = (632, 649)
ROI_FIRST_CHAT_LINE_720 = (470, 638, 819, 660)
# ⭐ v25.5: ROI riêng cho Phó Bản (dòng chat hiển thị thấp hơn)
ROI_PHOBAN_CHAT_LINE_720 = (462, 682, 819, 708)
# 3 dòng chat đang hiện, mỗi dòng cao 22 px; dòng MỚI NHẤT nằm dưới cùng
# (đo live 2026-11-24: các dòng ở y≈648 / 670 / 692).
ROI_CHAT_LINE_STACK_720 = ((470, 638, 819, 660),
                           (470, 660, 819, 682),
                           (470, 682, 819, 706))
# Tab "Đoàn" của khung chat HUD (đo live 28/11 trên khung 1280x720): nút
# đang bật là khối đỏ tại (747..782, 606..626); tab tắt thì hết đỏ. Hàng
# tab nền xám tối luma ~58-72, map sáng luma ~150-220.
ROI_CHAT_DOAN_TAB_720 = (742, 602, 790, 630)
ROI_CHAT_TAB_BAR_720 = (480, 606, 740, 626)
CHAT_DOAN_TAB_RED_MIN = 0.25
CHAT_TAB_BAR_LUMA_MAX = 105
ROI_CURRENT_LOCATION_720 = (1132, 29, 1280, 55)
# ⭐ Cắt sát chữ: bỏ viền vàng bên trái + số cấp/khung vàng phía trên
# Cao 12px (29..41) để lấy đủ dấu tiếng Việt: roi 8px cũ cắt mất dòng
# 'MIÊU CƯƠNG' → OCR rỗng → P2 tưởng không đọc được tên map.
ROI_CURRENT_NAME_720 = (1150, 29, 1272, 41)
ROI_CURRENT_COORD_720 = (1135, 41, 1270, 55)  # Chỉ dùng cho Phase 4 Arrival
PHASE_4_ARRIVAL_POLL_INTERVAL = 2.0   # ⭐ 10s → 2s (default)
PHASE_4_ARRIVAL_MAX_WAIT = 1000.0  # ⭐ Tối đa 10 phút (600s) — tránh treo vô hạn
PHASE_4_ARRIVAL_POST_MATCH_WAIT = 2.0
COORD_TOLERANCE = 10

# ⭐ 20/11: mọi bước arrival dùng CHUNG 4s khởi động sau khi click link
# (nhân vật lấy đà / phi ngựa) rồi mới bắt đầu poll toạ độ & icon "...".
ARRIVAL_STARTUP_SECONDS = 4.0

# PHASE 5
ROI_PHASE_5_POPUP_720     = (468, 238, 812, 482)

# ⭐ v23.14: Template matching cho Phase 5 (3 template)
TEMPLATE_PHASE5_CONFIRM_PATH = os.path.join("assets", "phase5_btn_confirm.png")
TEMPLATE_PHASE5_CANCEL_PATH  = os.path.join("assets", "phase5_btn_cancel.png")
TEMPLATE_PHASE5_TITLE_PATH   = os.path.join("assets", "phase5_title_chu_y.png")  # ⭐ MỚI

PHASE_5_MATCH_THRESHOLD      = 0.60    # Hạ xuống 0.60 để dễ nhận diện nút
PHASE_5_TITLE_THRESHOLD      = 0.60    # ⭐ Hạ xuống 0.60 để nhận diện được Title (log đang báo 0.662)
PHASE_5_SAVE_DEBUG_MATCH     = True    # ⭐ Lưu ảnh debug match để kiểm tra
PHASE_5_MATCH_SCALES         = tuple(np.linspace(0.85, 1.15, 6))
COORD_PHASE_5_CONFIRM_720 = (582, 445)
COORD_PHASE_5_CANCEL_720  = (697, 444)
PHASE_5_PATCH_RADIUS      = 12
PHASE_5_MIN_COLOR_RATIO   = 0.25
PHASE_5_SAVE_PATCH_DEBUG  = True
PHASE_5_GREEN_HSV_LOW  = np.array([25,  20,  50])
PHASE_5_GREEN_HSV_HIGH = np.array([110, 255, 255])
PHASE_5_RED_HSV_LOW_1  = np.array([0,   60,  70])
PHASE_5_RED_HSV_HIGH_1 = np.array([18,  255, 255])
PHASE_5_RED_HSV_LOW_2  = np.array([155, 60,  70])
PHASE_5_RED_HSV_HIGH_2 = np.array([180, 255, 255])
PHASE_5_GREEN_DOM_G_MIN = 90
PHASE_5_GREEN_DOM_DIFF  = 8
PHASE_5_RED_DOM_R_MIN   = 100
PHASE_5_RED_DOM_DIFF    = 20
PHASE_5_AVG_GREEN_MIN   = 0.10
PHASE_5_AVG_RED_MIN     = 0.10

# PHASE 6
ROI_PHASE_6_POPUP_720      = (469, 236, 811, 490)
COORD_PHASE_6_TITLE_720    = (640, 248)
COORD_PHASE_6_BTN_OPEN_CHAT_720 = (640, 465)
PHASE_6_PATCH_RADIUS       = 16
PHASE_6_MIN_TITLE_RED      = 0.18
PHASE_6_MIN_BTN_YELLOW     = 0.20
PHASE_6_SAVE_PATCH_DEBUG   = True

# ⭐ v23.40: Template matching cho Phase 6 (giống Phase 5)
TEMPLATE_PHASE6_TITLE_PATH = os.path.join("assets", "phase6_title_trong_thuong.png")
TEMPLATE_PHASE6_POPUP_PATH = os.path.join("assets", "phase6_popup_full.png")

PHASE_6_MATCH_THRESHOLD = 0.62   # ⭐ v23.41: Hạ từ 0.70 → 0.62 (popup match thực tế ~0.648)
PHASE_6_TITLE_THRESHOLD = 0.70   # Title vẫn giữ 0.70 (đang pass 0.74)
PHASE_6_MATCH_SCALES    = tuple(np.linspace(0.85, 1.15, 6))
PHASE_6_SAVE_DEBUG_MATCH = True
PHASE_6_TITLE_RED_LOW_1  = np.array([0,   100, 100])
PHASE_6_TITLE_RED_HIGH_1 = np.array([15,  255, 255])
PHASE_6_TITLE_RED_LOW_2  = np.array([165, 100, 100])
PHASE_6_TITLE_RED_HIGH_2 = np.array([180, 255, 255])
PHASE_6_BTN_YELLOW_LOW  = np.array([12, 100, 120])
PHASE_6_BTN_YELLOW_HIGH = np.array([40, 255, 255])

# ⭐ PC (client 1280x720): hồi sinh xong nhân vật vẫn đứng ở Địa Phủ →
# phải lên ngựa rồi bấm link toạ độ trong chat mới tự chạy về Đại Lý.
COORD_PC_P6_MOUNT_720 = (860, 676)          # nút Ngựa (cột nút hành động phải)
PC_P6_MOUNT_ROI_720 = (838, 652, 882, 700)  # khoanh nút Ngựa để dò trước khi bấm
PC_P6_MOUNT_GOLD_MIN = 0.05                 # tỉ lệ điểm vàng tối thiểu
# Dòng chat (mới nhất ở dưới cùng) — link "Đại Lý (218, 199)" chữ xanh
PC_P6_CHAT_LINE_ROIS = (
    (470, 682, 819, 704),   # dòng dưới (mới nhất — link P6 vừa gửi)
    (470, 656, 819, 678),   # dòng giữa
    (470, 630, 819, 652),   # dòng trên
)
PC_P6_CHAT_LINK_FALLBACK_720 = (651, 692)   # nếu OCR/mask không tìm được
# Tab kênh chat — đo trên frame live 1280x720 của client PC (dải tab
# Đội/TG/Bang/Phái/LSV/Đoàn/Riêng nằm ở y≈615; (761,615) = "Đoàn").
# Link @GOTO Đại Lý do chính acc gửi nằm ở kênh Quân đoàn → phải bấm tab
# này trước khi dò link, nếu không sẽ đọc/click nhầm dòng của kênh khác.
COORD_PC_P6_CHAT_TAB_DOAN_720 = (761, 615)

# Chốt 28/11 (đợt 4): P6 KHÔNG chạy về Đại Lý bán đồ nữa. Lệnh @GOTO gõ
# trong chat lúc hồi sinh là VỊ TRÍ TRỊ LIỆU (Y Quán trong Đại Lý) → sống
# lại là chạy thẳng tới NPC trị liệu (chờ icon "...") → trị liệu → chat
# lại bãi train. Trùng giá trị với POOL_HEAL_CMD bên bot (không import
# chéo tầng team ← bot).
PHASE_6_GOTO_CMD = '@GOTO_2_291_171'
PC_P6_HEAL_COORD = (291, 171)

PHASE_6_STEPS = (
    ("click", 635, 458, 2.0, None),
    ("click", 127, 521, 2.0, None),
    ("click", 128, 490, 2.0, None),
    ("click", 38,  520, 2.0, None),
    ("click", 362, 520, 2.0, None),
    ("click", 77,  558, 2.0, None),
    ("paste", 77,  558, 2.0, PHASE_6_GOTO_CMD),
    ("click", 362, 520, 2.0, None),
    ("click", 410, 108, 2.0, None),
    ("click", 737, 433, 5.0, None),
    ("click", 761, 615, 2.0, None),
    ("click", 855, 678, 8.0, None),
    ("click", 628, 696, 0.0, None),     # ⭐ Chuyển sang Stuck Detection
)

# ⭐ v25.3: PHASE 6 flow 14 BƯỚC — dùng khi ĐÃ có train_spot_text (chết trong lúc cày)
# Khác flow 13 bước:
#   - BỎ bước "Máy bay (38, 520)" và "Gửi trống (362, 520)"
#   - Dùng action "type" (chỉ type, KHÔNG click — bước trước đã click input)
#   - Placeholder "{TRAIN_SPOT}" sẽ được thay bằng giá trị thực từ get_train_spot()
PHASE_6_STEPS_WITH_TRAIN = (
    ("click", 635, 458, 2.0, None),              # 1. Mở chat
    ("click", 127, 521, 2.0, None),              # 2. Dropdown
    ("click", 128, 490, 2.0, None),              # 3. Chi tiết QĐ
    ("click", 77,  558, 2.0, None),              # 4. Input box
    ("type",  77,  558, 2.0, "{TRAIN_SPOT}"),    # 5. Paste train_spot
    ("click", 362, 520, 2.0, None),              # 6. Gửi
    ("click", 77,  558, 2.0, None),              # 7. Input box lần 2
    ("type",  77,  558, 2.0, PHASE_6_GOTO_CMD),  # 8. Paste @GOTO vị trí trị liệu
    ("click", 362, 520, 2.0, None),              # 9. Gửi
    ("click", 410, 108, 2.0, None),              # 10. Đóng popup
    ("click", 737, 433, 5.0, None),              # 11. NPC hồi sinh
    ("click", 761, 615, 2.0, None),              # 12.
    ("click", 855, 678, 8.0, None),              # 13.
    ("click", 628, 696, 0.0, None),              # 14. Chạy bộ (Stuck Detection)
)

ROI_CHAR_LEVEL_720 = (20,  70,  43, 83)
ROI_CHAR_HP_720   = (82,  47, 225, 55)
ROI_CHAR_MP_720   = (82,  55, 225, 63)
CHAR_HP_RED_LOW_1  = np.array([0,   150, 100])
CHAR_HP_RED_HIGH_1 = np.array([12,  255, 255])
CHAR_HP_RED_LOW_2  = np.array([168, 150, 100])
CHAR_HP_RED_HIGH_2 = np.array([180, 255, 255])
CHAR_MP_BLUE_LOW  = np.array([95,  80,  100])
CHAR_MP_BLUE_HIGH = np.array([130, 255, 255])
LOCATION_SAVE_DEBUG = True
LOCATION_DEBUG_DIR = _DEFAULT_DEBUG_DIR


# ⭐ Danh sách toàn bộ Map của game Thần Long Mobile
ALL_MAP_NAMES = [
    "HOADIEMCOC", "HOADIEMSON", "LAULAN", "DAIUYEN", "HANHUYETLINH", 
    "CONLONPHUCDIA", "CONLONSON", "THAPLYMOC", "THAPKHACLAPMACAN", "CAOXUONG", 
    "CAOXUONGMECUNG", "DONHOANG", "BAOTANGDONG", "TANHOANGDIACUNG", "KIEMCAC", 
    "NGANNGAITUYETNGUYEN", "TIENVUONGPHAN", "LIEUTAY", "HOANGLONGPHU", "THUYKINHHO", 
    "THAONGUYEN", "TRUONGBACHSON", "YENVUONGCOMO", "NHANBAC", "THAOLIEUTRUONG", 
    "MANHAIDONG", "NHANNAM", "LACDUONG", "THAIHO", "TUNGSON", "TOCHAU", 
    "ONTUYENDONG", "PHUNGMINHTRAN", "DAILY", "VOLUONGSON", "MIEUCUONG", 
    "KINHHO", "HOANGLONGDONG", "VODI", "MAILINH", "TAYHO", "LONGTUYEN", 
    "KIEMGIA", "THANHNGUYEN", "HUYENVUDAO", "NAMHAI", "QUYNHCHAU", 
    "DANHANCOC", "THUONGSON", "NHIHAI", "THACHLAM", "THIENKHANHTHUDONG", 
    "NGOCKHE", "DIEMHO", "NAMCHIEU", "BACHSADIEMKHANH"
]



# ====================================================================
# ⭐ DỌN ẢNH CHẨN ĐOÁN LÚC KHỞI ĐỘNG TOOL
# ====================================================================
def cleanup_startup_screenshots():
    """Xoá ảnh chẩn đoán còn sót từ phiên trước, CHỈ 2 loại:

    - debug_*.png (trừ debug_money_wallet.png — ảnh ROI ví để hậu kiểm)
    - pool_trade_*_fail.png

    Giữ nguyên trade_test/ và mọi file khác trong screenshots/.
    Gọi 1 lần mỗi lần bật tool (main.py, sau khi đăng nhập).
    """
    try:
        if not os.path.isdir(LOCATION_DEBUG_DIR):
            return 0
        keep = {"debug_money_wallet.png"}
        targets = set(glob.glob(
            os.path.join(LOCATION_DEBUG_DIR, "debug_*.png")))
        targets |= set(glob.glob(
            os.path.join(LOCATION_DEBUG_DIR, "pool_trade_*_fail.png")))
        deleted = 0
        total_size = 0
        for f in targets:
            if os.path.basename(f) in keep:
                continue
            try:
                total_size += os.path.getsize(f)
                os.remove(f)
                deleted += 1
            except Exception:
                pass
        if deleted > 0:
            size_mb = total_size / (1024 * 1024)
            logging.info(
                f"[Cleanup] 🗑️ Đã xoá {deleted} ảnh chẩn đoán cũ trong "
                f"screenshots ({size_mb:.2f} MB)")
        return deleted
    except Exception as e:
        logging.warning(f"[Cleanup] Lỗi xoá ảnh chẩn đoán: {e}")
        return 0
# ============================================================


# ====================================================================
# UI ELEMENTS + CHAT STEPS
# ====================================================================
UI_ELEMENTS = {
    "tab_doi_ngu": {"label": "Tab Đội Ngũ",
                    "coord_720": COORD_TAB_DOI_NGU_720,
                    "coord_1080": COORD_TAB_DOI_NGU_1080, "bounds": None},
    "diamond": {"label": "Nút hình thoi Quân Đoàn",
                "coord_720": COORD_DIAMOND_QUAN_DOAN_720,
                "coord_1080": COORD_DIAMOND_QUAN_DOAN_1080,
                "bounds": (260, 222, 280, 244)},
    "xac_nhan": {"label": "Nút Xác nhận",
                 "coord_720": COORD_BTN_XAC_NHAN_CHU_NHAN_720,
                 "coord_1080": COORD_BTN_XAC_NHAN_CHU_NHAN_1080,
                 "bounds": (510, 425, 595, 470)},
    "close_x": {"label": "Nút [X] đóng Quân Đoàn",
                "coord_720": COORD_BTN_CLOSE_X_QUAN_DOAN_720,
                "coord_1080": COORD_BTN_CLOSE_X_QUAN_DOAN_1080,
                "bounds": None, "radius": 15},
    "chat_3_dots": {"label": "Dấu 3 chấm Chat",
                    "coord_720": COORD_BTN_CHAT_3_DOTS_720,
                    "coord_1080": None, "bounds": None},
    "chat_dropdown": {"label": "Dropdown Chat",
                      "coord_720": COORD_BTN_CHAT_DROPDOWN_720,
                      "coord_1080": None, "bounds": None},
    "chat_detail_quandoan": {"label": "Chi tiết Chat QĐ",
                             "coord_720": COORD_BTN_CHAT_DROPDOWN_DETAIL_QUANDOAN_720,
                             "coord_1080": None, "bounds": None},
    "chat_detail_thegi": {"label": "Chi tiết Chat Thế Giới",
                          "coord_720": COORD_BTN_CHAT_DROPDOWN_DETAIL_THEGI_720,
                          "coord_1080": None, "bounds": None},
    "chat_airplane": {"label": "Biểu tượng Máy bay",
                      "coord_720": COORD_BTN_CHAT_DROPDOWN_AIRPLANE_720,
                      "coord_1080": None, "bounds": None},
    "chat_send": {"label": "Nút Gửi Chat",
                  "coord_720": COORD_BTN_CHAT_SEND_720,
                  "coord_1080": None, "bounds": None},
    "chat_input_box": {"label": "Ô nhập Chat",
                       "coord_720": COORD_BTN_CHAT_INPUT_720,
                       "coord_1080": None, "bounds": None},
    "chat_close_popup": {"label": "Đóng Popup Chat",
                         "coord_720": COORD_BTN_CHAT_CLOSE_POPUP_CHAT_720,
                         "coord_1080": None, "bounds": None},
    "chat_turnon_tab_quandoan": {"label": "Bật Tab Chat QĐ",
                                 "coord_720": COORD_BTN_CHAT_TURNON_TAB_QUANDOAN_720,
                                 "coord_1080": None, "bounds": None},
}

CHAT_STEPS = (
    ("click", "chat_3_dots", "step1_3_dots_coord", None),
    ("click", "chat_dropdown", "step2_dropdown_coord", None),
    ("click", "chat_detail_quandoan", "step3_dropdown_coord", None),
    ("click", "chat_airplane", "step4_dropdown_coord", None),
    ("click", "chat_send", "step5_chat_send_coord", None),
    ("click", "chat_input_box", "step6_input_box_coord", CHAT_INPUT_WAIT),
    ("paste", CHAT_GOTO_TEXT, "step7_pasted_text", CHAT_PASTE_SETTLE),
    ("click", "chat_send", "step8_send_again_coord", None),
    ("click", "chat_close_popup", "step9_close_popup_chat_coord", None),
    ("click", "chat_turnon_tab_quandoan", "step10_turnon_tab_quandoan_coord", None),
)



__all__ = [n for n in dir() if not n.startswith('__')]
