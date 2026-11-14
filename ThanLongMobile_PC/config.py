"""
Module Cấu Hình & Tọa Độ Game Thần Long Mobile
Tọa độ được đo đạc chính xác trên giả lập LDPlayer tỷ lệ 1280x720 (chuẩn) và 1920x1080
"""

APP_TITLE = "ThanlongMobile Auto"
APP_VERSION = "2.5.0"

# Cấu hình danh mục Map và quy tắc phân loại vị trí bán đồ Lạc Dương
MAP_CONFIGS = {
    'dai_uyen': {
        'name': 'Đại Uyển',
        'level_range': 'Lv 65 - 75',
        'default_train_coord': (185, 210),
        'sell_rule_desc': 'Tiệm thuốc Lạc Dương (Dược Điếm)',
        'sell_npc_location': 'Lạc Dương (230, 160)',
    },
    'han_huyet_linh': {
        'name': 'Hãn Huyết Lĩnh',
        'level_range': 'Lv 75 - 85',
        'default_train_coord': (215, 195),
        'sell_rule_desc': 'Tiệm thuốc Lạc Dương (Dược Điếm)',
        'sell_npc_location': 'Lạc Dương (230, 160)',
    },
    'cao_xuong': {
        'name': 'Cao Xương',
        'level_range': 'Lv 85 - 95',
        'default_train_coord': (142, 228),
        'sell_rule_desc': 'NPC Bán Đồ cạnh khu Dịch Chuyển Lạc Dương',
        'sell_npc_location': 'Lạc Dương (185, 245)',
    },
    'cao_xuong_me_cung': {
        'name': 'Cao Xương Mê Cung',
        'level_range': 'Lv 90 - 100',
        'default_train_coord': (260, 175),
        'sell_rule_desc': 'NPC Bán Đồ cạnh khu Dịch Chuyển Lạc Dương',
        'sell_npc_location': 'Lạc Dương (185, 245)',
    },
    'thap_ly_moc': {
        'name': 'Tháp Lý Mộc',
        'level_range': 'Lv 95 - 105',
        'default_train_coord': (190, 130),
        'sell_rule_desc': 'Khu vực Phòng trọ / Khách sạn Lạc Dương',
        'sell_npc_location': 'Lạc Dương (268, 192)',
    },
    'thap_khac': {
        'name': 'Tháp Khắc',
        'level_range': 'Lv 100 - 115',
        'default_train_coord': (230, 88),
        'sell_rule_desc': 'Khu vực Phòng trọ / Khách sạn Lạc Dương',
        'sell_npc_location': 'Lạc Dương (268, 192)',
    },
}

# ====================================================================
# HỆ THỐNG MÃ MAP & CÚ PHÁP DI CHUYỂN THẦN THÁNH @GOTO CỦA THẦN LONG MOBILE
# Cú pháp: @GOTO_<map_id>_<x>_<y>
# Khi chat vào game, nó sẽ biến thành LINK XANH tự động phi ngựa đến đúng tọa độ!
# ====================================================================
MAP_GOTO_DB = {
    # Các Thành Chính (Bán rác & Giao thương)
    2: {"name": "Đại Lý", "sell_goto": "@GOTO_2_230_160", "is_city": True},
    3: {"name": "Lạc Dương", "sell_goto": "@GOTO_3_231_218", "is_city": True}, # Dược Điếm Lô Tam Thất / Tạp Hóa (221, 186)
    4: {"name": "Tô Châu", "sell_goto": "@GOTO_4_230_180", "is_city": True},
    
    # Map Dã Ngoại & Cổ Mộ & Địa Cung
    5: {"name": "Vô Lượng Sơn", "default_x": 180, "default_y": 190, "is_city": False},
    6: {"name": "Kiếm Các", "default_x": 170, "default_y": 160, "is_city": False},
    7: {"name": "Đôn Hoàng", "default_x": 220, "default_y": 140, "is_city": False},
    8: {"name": "Kính Hồ", "default_x": 190, "default_y": 185, "is_city": False},
    9: {"name": "Thái Hồ", "default_x": 160, "default_y": 170, "is_city": False},
    10: {"name": "Mai Lĩnh", "default_x": 200, "default_y": 150, "is_city": False},
    11: {"name": "Nhạn Nam", "default_x": 60, "default_y": 75, "is_city": False},
    12: {"name": "Nhạn Bắc", "default_x": 180, "default_y": 210, "is_city": False},
    13: {"name": "Thảo Nguyên", "default_x": 150, "default_y": 200, "is_city": False},
    14: {"name": "Liêu Tây", "default_x": 195, "default_y": 170, "is_city": False},
    15: {"name": "Trường Bạch Sơn", "default_x": 210, "default_y": 190, "is_city": False},
    16: {"name": "Hoàng Long Động", "default_x": 175, "default_y": 165, "is_city": False},
    17: {"name": "Miêu Nhân Động", "default_x": 180, "default_y": 140, "is_city": False},
    18: {"name": "Đào Hoa Nguyên", "default_x": 160, "default_y": 180, "is_city": False},
    19: {"name": "Hải Tặc Động", "default_x": 190, "default_y": 150, "is_city": False},
    20: {"name": "Ma Nhai Động", "default_x": 140, "default_y": 80, "is_city": False},
    21: {"name": "Yến Vương Cổ Mộ 1", "default_x": 180, "default_y": 95, "is_city": False},
    22: {"name": "Yến Vương Cổ Mộ 2", "default_x": 170, "default_y": 110, "is_city": False},
    23: {"name": "Yến Vương Cổ Mộ 3", "default_x": 165, "default_y": 130, "is_city": False},
    24: {"name": "Yến Vương Cổ Mộ 4", "default_x": 190, "default_y": 140, "is_city": False},
    25: {"name": "Yến Vương Cổ Mộ 5", "default_x": 180, "default_y": 150, "is_city": False},
    26: {"name": "Yến Vương Cổ Mộ 6", "default_x": 175, "default_y": 160, "is_city": False},
    27: {"name": "Yến Vương Cổ Mộ 7", "default_x": 195, "default_y": 170, "is_city": False},
    28: {"name": "Yến Vương Cổ Mộ 8", "default_x": 185, "default_y": 180, "is_city": False},
    29: {"name": "Yến Vương Cổ Mộ 9", "default_x": 190, "default_y": 190, "is_city": False},
    30: {"name": "Tần Hoàng Địa Cung 1", "default_x": 150, "default_y": 175, "is_city": False},
    31: {"name": "Tần Hoàng Địa Cung 2", "default_x": 160, "default_y": 180, "is_city": False},
    32: {"name": "Tần Hoàng Địa Cung 3", "default_x": 170, "default_y": 185, "is_city": False},
    33: {"name": "Tần Hoàng Địa Cung 4", "default_x": 180, "default_y": 190, "is_city": False},
    34: {"name": "Hãn Huyết Lĩnh", "default_x": 215, "default_y": 195, "is_city": False},
    35: {"name": "Cao Xương", "default_x": 142, "default_y": 228, "is_city": False},
    36: {"name": "Cao Xương Mê Cung", "default_x": 260, "default_y": 175, "is_city": False},
    37: {"name": "Tháp Lý Mộc", "default_x": 190, "default_y": 130, "is_city": False},
    38: {"name": "Tháp Khắc Lạp Mã Can", "default_x": 180, "default_y": 205, "is_city": False},
    39: {"name": "Côn Lôn Sơn", "default_x": 195, "default_y": 140, "is_city": False},
    40: {"name": "Côn Lôn Phúc Địa", "default_x": 150, "default_y": 165, "is_city": False},
}

def make_goto_cmd(map_id, x, y):
    """Tạo cú pháp lệnh di chuyển thần thánh @GOTO_<map_id>_<x>_<y>"""
    return f"@GOTO_{map_id}_{x}_{y}"

# Tọa độ đo đạc chuẩn xác từ screenshots & video 1920x1080 thực tế của người dùng Thần Long Mobile
COORDS_1080P = {
    # 0. Tab HUD: [Nhiệm Vụ] & [Đội Ngũ] (Dưới Avatar - Trỏ thẳng vào chữ [ộ])
    # 1080p (Scale 1.5x): Đội Ngũ chữ [ộ] (192, 330), Nhiệm Vụ (72, 330)
    'TAB_NHIEM_VU': (72, 330),            # Tab Nhiệm vụ (tâm chính giữa X=72, Y=330)
    'TAB_DOI_NGU': (192, 330),            # Tab Đội ngũ (trỏ trực tiếp vào chữ [ộ] X=192, Y=330)
    
    # 1. Kênh Chat & Quân Đoàn (Ảnh thực tế của bạn 1, 2, 3)
    'DIAMOND_QUAN_DOAN_CENTER': (405, 350), # CHÍNH TÂM hình thoi Quân Đoàn (hoa văn xoáy ở trung tâm, không chạm viền) [1080p]
    'BTN_ARMY_ICON': (405, 350),          # Icon Quân đoàn cạnh thanh tab [1080p]
    'POPUP_CREATE_ARMY_CONFIRM': (818, 672), # CHÍNH TÂM nút [Xác nhận] (Màu XANH LÁ bên TRÁI - Khớp 100% ảnh thực tế) [1080p] / (545, 448) [720p]
    'POPUP_BTN_XAC_NHAN_CHU_NHAN': (818, 672), # Khóa CHÍNH TÂM nút [Xác nhận] xanh lá bên TRÁI tại (545, 448) [720p] / (818, 672) [1080p]
    'POPUP_BTN_HUY_BO': (1102, 672),     # Nút [Hủy bỏ] (màu ĐỎ bên PHẢI) [1080p] / (735, 448) [720p]
    'ARMY_WINDOW_CLOSE': (1662, 171),     # CHÍNH TRUNG TÂM nút tròn [X] góc trên bên phải bảng Quân đoàn (Hình 2 & 3) [1080p] - 720p là (1108, 114)
    'ARMY_WINDOW_CLOSE_720': (1108, 114), # CHÍNH TRUNG TÂM nút tròn [X] (1280x720) [720p]
    'BTN_CHAT_ICON': (498, 969),          # Nút Chat ở góc dưới bên trái cạnh thanh mini chat [1080p]
    'BTN_CHAT_3_DOTS': (498, 969),        # CHÍNH TRUNG TÂM DẤU 3 CHẤM [...] TRONG BONG BÓNG THOẠI NÚT CHAT (Khớp 100% ảnh thực tế 2 & 3) [1080p]
    'CHAT_CHANNEL_SELECT_BTN': (85, 960), # Nút chọn kênh ở góc dưới bên trái khi bảng chat bung to
    'CHAT_DROPDOWN_QUAN_DOAN': (110, 865),# Mục 'Quân đoàn' trong danh sách kênh xổ dọc
    'CHAT_TAB_DOAN_BOTTOM': (520, 935),   # Phím kênh nhanh [Đoàn] ở thanh đáy màn hình
    'CHAT_TAB_DOAN': (230, 200),          # Tab [Đoàn] (Quân đoàn) bên trái bảng chat
    'CHAT_INPUT_BAR': (220, 960),         # Thanh nhập nội dung chat
    'CHAT_AIRPLANE_ICON': (355, 960),     # Icon Máy Bay Giấy [➤] tự lấy tọa độ hiện tại
    'CHAT_SEND_BTN': (440, 960),          # Nút [Gửi tin nhắn] màu cam
    'CHAT_LINK_COORDS': (220, 720),       # Vị trí click dòng link xanh di chuyển @GOTO trên kênh chat
    'CHAT_CLOSE_BTN': (565, 150),         # Nút X đóng bảng chat
    
    # 2. Minimap & Nút Auto (Video giây 00:04 - 00:08)
    'MINIMAP_AREA': (1700, 15, 1910, 95), # Vùng hiển thị Tên Map & Tọa độ trên Minimap
    'BTN_AUTO_MENU': (1610, 185),         # Nút tròn [Đánh Quái] / [AUTO] dưới Minimap
    'BTN_AUTO_FIGHT': (1485, 185),        # Nút [Đánh quái] trên thanh xổ ngang (Video 05:21)
    'BTN_AUTO_STOP': (1555, 185),         # Nút [Dừng] tự đánh (ngắt combat trước khi lên ngựa/phù)
    'BTN_AUTO_TOOL': (1355, 185),         # Nút [Công cụ] / Auto phụ trợ
    
    # 3. Phím tắt Vật Phẩm & Phù về thành
    'QUICK_ITEM_1': (1690, 280),          # Ô Vật Phẩm 1 dưới minimap (chứa Phù về thành)
    'QUICK_ITEM_2': (1765, 280),          # Ô Vật Phẩm 2 (Dược phẩm hồi phục)
    'QUICK_ITEM_3': (1830, 280),          # Ô Vật Phẩm 3
    'SKILL_SLOT_1': (375, 722),           # Ô phím tắt 1 trên thanh kỹ năng (khoanh đỏ hình 1)
    
    # 4. Nút [Mở Rộng] & Bảng Túi Đồ (Video giây 00:49 - 01:04)
    'BTN_EXPAND_MENU': (1485, 940),       # Nút tròn vàng [Mở Rộng] cạnh cụm phím kỹ năng
    'BTN_BAG_ICON': (1835, 645),          # Icon [Túi đồ] ở menu mở rộng (hàng trên cùng góc phải)
    'BAG_TAB_ALL': (1040, 165),           # Tab [Toàn bộ] trong túi đồ
    'BAG_TAB_EQUIP': (1160, 165),         # Tab [Trang bị] trong túi đồ
    'BAG_TAB_ITEMS': (1280, 165),         # Tab [Vật phẩm] trong túi đồ
    'BAG_CLOSE_BTN': (1765, 125),         # Nút X đóng bảng túi đồ
    'BAG_SLOT_1_1': (1050, 260),          # Ô trang bị đầu tiên trong lưới 20 ô
    'BAG_BTN_SELL_POPUP': (1690, 720),    # Nút [Bán] trong popup chi tiết trang bị
    
    # 5. NPC & Quầy Bán Hàng Tại Thành
    'NPC_CENTER_TAP': (960, 500),         # Chạm vào NPC giữa màn hình khi chạy tới
    'NPC_DIALOG_BUY': (660, 624),         # Nút thoại 'Ngươi muốn mua gì nào ?'
    'SHOP_TAB_BAN': (160, 500),           # Tab [Bán vật phẩm] cột bên trái shop
    'SHOP_TAB_TRANG_BI': (933, 210),      # Tab [Trang bị] trong túi đồ bên phải
    'SHOP_BTN_BAN_NHANH': (315, 955),     # Nút 'Bán vật phẩm nhanh'
    'SHOP_BTN_XAC_NHAN': (960, 645),      # Nút xác nhận bán nếu có popup
    'SHOP_BTN_CLOSE': (1275, 150),        # Nút X đóng bảng Shop
}

# Tọa độ chuẩn hóa trực tiếp cho độ phân giải 1280x720 (DPI 240) - cài đặt LDPlayer của bạn
COORDS_1280_720 = {
    # 0. Tab HUD: [Nhiệm Vụ] & [Đội Ngũ] (Dưới Avatar - Trỏ thẳng vào chữ [ộ])
    # 720p LDPlayer: Đội Ngũ chữ [ộ] (128, 220), Nhiệm Vụ (48, 220)
    'TAB_NHIEM_VU': (48, 220),            # Tab Nhiệm vụ (tâm chính giữa X=48, Y=220)
    'TAB_DOI_NGU': (128, 220),            # Tab Đội ngũ (trỏ trực tiếp vào chữ [ộ] X=128, Y=220)
    
    # 1. Kênh Chat & Quân Đoàn trên màn hình 1280x720 (Ảnh thực tế của bạn 1, 2, 3)
    'DIAMOND_QUAN_DOAN_CENTER': (270, 233), # CHÍNH TÂM hình thoi Quân Đoàn (hoa văn xoáy ở trung tâm, không chạm viền) [720p]
    'BTN_ARMY_ICON': (270, 233),          # Icon Quân đoàn cạnh thanh tab [720p]
    'POPUP_CREATE_ARMY_CONFIRM': (545, 448), # CHÍNH TRUNG TÂM nút [Xác nhận] (màu XANH LÁ bên TRÁI - Khớp 100% ảnh thực tế) [720p]
    'POPUP_BTN_XAC_NHAN_CHU_NHAN': (545, 448), # CHÍNH TRUNG TÂM nút [Xác nhận] xanh lá bên TRÁI tại (545, 448) [720p]
    'POPUP_BTN_HUY_BO': (735, 448),       # Nút [Hủy bỏ] (màu ĐỎ bên PHẢI) [720p]
    'ARMY_WINDOW_CLOSE': (1108, 114),     # CHÍNH TRUNG TÂM nút tròn [X] góc trên bên phải bảng Quân đoàn (Hình 2 & 3) [720p]
    'BTN_CHAT_ICON': (332, 646),          # Nút Chat ở góc dưới lệch về phía khung chat [720p]
    'BTN_CHAT_3_DOTS': (332, 646),        # CHÍNH TRUNG TÂM BIỂU TƯỢNG DẤU 3 CHẤM [...] NÚT CHAT (Khớp 100% Hình 2 thực tế, lệch sát vách khung chat) [720p]
    'CHAT_CHANNEL_SELECT_BTN': (57, 640), # Nút chọn kênh ở góc dưới bên trái
    'CHAT_DROPDOWN_QUAN_DOAN': (73, 577), # Mục 'Quân đoàn' trong danh sách kênh xổ dọc
    'CHAT_TAB_DOAN_BOTTOM': (347, 623),   # Phím kênh nhanh [Đoàn] ở thanh đáy
    'CHAT_TAB_DOAN': (153, 133),          # Tab [Đoàn] trong bảng chat bung to
    'CHAT_INPUT_BAR': (147, 640),         # Thanh nhập nội dung chat
    'CHAT_KEYBOARD_OK': (1200, 653),      # Nút OK trên bàn phím ảo Android
    'CHAT_AIRPLANE_ICON': (237, 640),     # Icon Máy Bay Giấy [➤]
    'CHAT_SEND_BTN': (293, 640),          # Nút [Gửi tin nhắn] màu cam
    'CHAT_LINK_COORDS': (147, 480),       # Vị trí click dòng link xanh di chuyển
    'CHAT_CLOSE_BTN': (377, 100),         # Nút X đóng bảng chat
    
    # 2. Minimap & Nút Auto (1280x720)
    'BTN_AUTO_MENU': (1073, 123),         # Nút tròn [AUTO] dưới Minimap
    'BTN_AUTO_FIGHT': (990, 123),         # Nút [Đánh quái] trên thanh xổ ngang
    'BTN_AUTO_STOP': (1037, 123),         # Nút [Dừng] tự đánh
    'BTN_AUTO_TOOL': (903, 123),          # Nút [Công cụ]
    
    # 3. Phím tắt Vật Phẩm & Phù về thành (1280x720)
    'QUICK_ITEM_1': (1127, 187),          # Ô Vật Phẩm 1 dưới minimap
    'QUICK_ITEM_2': (1177, 187),          # Ô Vật Phẩm 2 (Dược phẩm hồi phục)
    'SKILL_SLOT_1': (250, 481),           # Ô phím tắt 1 trên thanh kỹ năng (khoanh đỏ)
    
    # 4. Nút [Mở Rộng] (1280x720)
    'BTN_EXPAND_MENU': (990, 627),        # Nút tròn vàng [Mở Rộng] góc dưới bên phải
    'BTN_BAG_ICON': (1223, 430),          # Icon [Túi đồ] ở menu mở rộng
    'BAG_CLOSE_BTN': (1177, 83),          # Nút X đóng bảng túi đồ
    
    # 5. NPC & Quầy Bán Hàng Tại Thành (1280x720)
    'NPC_CENTER_TAP': (640, 333),         # Chạm vào NPC giữa màn hình
    'NPC_DIALOG_BUY': (440, 416),         # Nút thoại 'Ngươi muốn mua gì nào ?'
    'SHOP_TAB_BAN': (107, 333),           # Tab [Bán vật phẩm] cột bên trái shop
    'SHOP_TAB_TRANG_BI': (622, 140),      # Tab [Trang bị] trong túi đồ bên phải
    'SHOP_BTN_BAN_NHANH': (210, 637),     # Nút 'Bán vật phẩm nhanh'
    'SHOP_BTN_XAC_NHAN': (640, 430),      # Nút xác nhận bán nếu có popup
    'SHOP_BTN_CLOSE': (850, 100),         # Nút X đóng bảng Shop
}

DEFAULT_SETTINGS = {
    'target_resolution': (1280, 720),
    'return_interval_min': 10,
    'full_bag_slots': 38,
    'auto_create_guild': True,
    'auto_reject_trade': True,
    'auto_reject_invite': True,
    'disable_tap_move': True,
    'disable_double_tap': True,
    'auto_tool': True,
}

DEFAULT_TRAIN_MAP = "Miêu Cương"     # map mặc định khi mở tool
DEFAULT_CYCLE_MINUTES = 10            # chu kỳ về bán mặc định (phút)
MIN_CYCLE_MINUTES = 10                # min cứng — không cho nhỏ hơn
MAX_CYCLE_MINUTES = 999               # max cứng

# ====================================================================
# CẤU HÌNH ĐỊA ĐIỂM TRAIN — dùng cho combo Map + Bãi ở Tab Hoạt Động Chính
# Format: TÊN_MAP → { goto_map_id, spots: { TÊN_BÃI: (x, y) } }
# ====================================================================
TRAIN_LOCATIONS = {
    "Miêu Cương": {
        "goto_map_id": 64,
        "spots": {
            "Chiêu trạch ngạc ngư (1) — Bãi đôi": (85, 252),
            "Vạn kiếp tula (1) — Bãi đôi": (141, 117),
            "Vạn kiếp tula (2) — Bãi đôi": (141, 117),
            "Vạn kiếp tula (1) — Bãi đơn": (39, 112),
            "Vạn kiếp tula (2) — Bãi đơn": (38, 86),
            "Ach tula (1) — Bãi đơn": (234, 160),
            "Vinh da tula (1) — Bãi đơn": (174, 201),
        },
    },
    "Hoàng Long Phủ": {
        "goto_map_id": 49,
        "spots": {
            "Tuyết nhân (1) — Bãi đơn": (224, 239),
            "Tuyết nhân (2) — Bãi đơn": (265, 43),
            "Tuyết nhân (2) — Bãi đôi": (262, 198),
            "Đại Hắc Hùng (1) — Bãi đơn": (124, 39),
            "Đại Hắc Hùng (2) — Bãi đơn": (66, 76),
        },
    },
    "Trường Bạch Sơn": {
        "goto_map_id": 48,
        "spots": {
            "Mộc Vân Tuyết nhân (1) — Bãi đơn": (250, 207),
            "Mộc Vân Tuyết nhân (2) — Bãi đơn": (136, 242),
            "Băng phong khôi lôi (1) — Bãi đơn": (126, 172),
            "Hắc Hùng (1) — Bãi đôi": (60, 130),
            "Hắc Hùng (1) — Bãi đơn": (107, 112),
            "Mộc Vân Tuyết Nhân (1) — Bãi đôi": (232, 57),
        },
    },
    "Nam Chiêu": {
        "goto_map_id": 63,
        "spots": {
            "Hắc Chiêu Bảo (1) — Bãi đôi": (255, 185),
            "Tùng lâm phong (1) — Bãi đôi": (74, 241),
            "Đặng giáp dũng sĩ (1) — Bãi đôi": (140, 120),
            "Hắc miêu chiến sĩ (1) — Bãi đôi": (82, 63),
        },
    },
    "Nam Hải": {
        "goto_map_id": 85,
        "spots": {
            "Thạch lão nhân (1) — Bãi đơn": (215, 171),
            "Ngạc ngư bang tặc đồ (1) — Bãi đơn": (102, 145),
            "Nam hải ngạc ngư (1) — Bãi đơn": (159, 240),
        },
        
    },
    "Quỳnh Châu": {
        "goto_map_id": 86,
        "spots": {
            "Thị huyết ngạc ngư (1) — Bãi đơn": (252, 130),
            "Ngạc ngư bang sát thủ (1) — Bãi đơn": (225, 194),
            "Ngạc ngư bang sát thủ (2) — Bãi đơn": (178, 136),
        }, 
    },
    "Cao Xương": {
        "goto_map_id": 68,
        "spots": {
            "Tây Vực kiếp phỉ (1) — Bãi đơn": (62, 183),
        }, 
    },
    # ⭐ Bạn điền thêm map khác theo format trên
}

DEFAULT_TRAIN_MAP = "Miêu Cương"
DEFAULT_CYCLE_MINUTES = 10
MIN_CYCLE_MINUTES = 10
MAX_CYCLE_MINUTES = 999

# ══════════════════════════════════════════════════════════════
# ⭐ v24.23: ANTI-DETECTION — Random delay + Random cycle
# ══════════════════════════════════════════════════════════════

# Random delay mỗi bước (± %)
# VD: 0.35 = ±35% → 0.7s sẽ thành 0.455s - 0.945s
HUMAN_JITTER_ENABLED = True
HUMAN_JITTER_PCT     = 0.35

# Random cycle (± %)
# VD: 0.10 = ±10% → chu kỳ 10 phút thành 9-11 phút
CYCLE_JITTER_ENABLED = True
CYCLE_JITTER_PCT     = 0.10

# Session check interval (giây)
SESSION_CHECK_INTERVAL = 180   # 3 phút

# ⭐ v24.30: URL đăng ký tài khoản — hiển thị trên popup login
# Đổi URL này thành trang đăng ký thực tế của bạn
SIGNUP_URL = "https://than-long-manager.vercel.app/"
# ⭐ Đổi thành True nếu muốn ẩn link tạo tài khoản
HIDE_SIGNUP_LINK = False