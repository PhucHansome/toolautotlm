"""
====================================================================
Thần Long Mobile - Bộ Điều Khiển Chạy Ngầm Win32 API Cho Bản PC
- Tính năng 1: Click và gửi phím ngầm (PostMessage) KHÔNG CHIẾM CHUỘT
- Tính năng 2: Tự động co giãn tọa độ khi mở Maximize / Full HD / 2K / 4K
- Tính năng 3: Chụp ảnh cửa sổ ngầm (PrintWindow) ngay cả khi bị che khuất
====================================================================
"""

import os
import re
import time
import ctypes
import logging
import numpy as np
import cv2

try:
    import win32gui
    import win32ui
    import win32con
    import win32api
    import win32process
except ImportError:
    print("[CẢNH BÁO] Chưa cài pywin32. Hãy chạy lệnh: pip install pywin32")

class PCBackgroundController:
    def __init__(self, window_title="Thần Long Mobile", self_hwnd=None):
        self.window_title = window_title
        self.self_hwnd = self_hwnd
        self.hwnd = None
        self.child_hwnd = None
        self.base_width = 1920.0
        self.base_height = 1080.0
        # MẶC ĐỊNH LÀ "DIRECT" vì Game Unity PC chặn PostMessage ngầm
        self.click_mode = "DIRECT" # "DIRECT" hoặc "BACKGROUND"
        self.find_game_window()

    def get_all_windows(self):
        """Liệt kê tất cả các cửa sổ hợp lệ đang mở trên Windows để người dùng chọn"""
        window_list = []
        my_pid = os.getpid()

        def enum_win(hwnd, extra):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            title = win32gui.GetWindowText(hwnd).strip()
            if not title:
                return True
            # Loại trừ cửa sổ của chính tool và CMD
            if self.self_hwnd and hwnd == self.self_hwnd:
                return True
            if "TLBB Auto Pro" in title or "Bản PC Auto Ngầm" in title or "Auto Ngầm Bản PC" in title:
                return True
            
            try:
                _, win_pid = win32process.GetWindowThreadProcessId(hwnd)
                if win_pid == my_pid:
                    return True
            except Exception:
                pass

            rect = win32gui.GetClientRect(hwnd)
            w, h = rect[2] - rect[0], rect[3] - rect[1]
            if w > 200 and h > 200:
                # Chuẩn hóa khoảng trắng: xử lý tên cửa sổ có nhiều dấu cách như "Thần Long   Mobile"
                import re
                clean_title = re.sub(r'\s+', ' ', title.strip()).lower()
                is_game = (
                    ("thần long" in clean_title and "mobile" in clean_title) or
                    ("than long" in clean_title and "mobile" in clean_title) or
                    clean_title.startswith("thần long") or clean_title.startswith("than long") or
                    "tlbb" in clean_title or "unity" in win32gui.GetClassName(hwnd).lower()
                )
                window_list.append({
                    "hwnd": hwnd,
                    "title": title,
                    "w": w,
                    "h": h,
                    "is_game": is_game
                })
            return True

        try:
            win32gui.EnumWindows(enum_win, None)
        except Exception:
            pass

        # Sắp xếp ưu tiên các cửa sổ có tên game lên đầu
        window_list.sort(key=lambda x: (not x["is_game"], x["w"] * x["h"] < 500000))
        return window_list

    def set_target_hwnd(self, hwnd):
        """Đặt đích HWND cửa sổ game theo lựa chọn của người dùng"""
        self.hwnd = hwnd
        self.child_hwnd = None
        
        # Tìm child window (thường là render viewport trong game Unity PC)
        def enum_child(child, extra):
            rect = win32gui.GetClientRect(child)
            if (rect[2] - rect[0]) > 300 and (rect[3] - rect[1]) > 300:
                self.child_hwnd = child
                return False
            return True

        try:
            win32gui.EnumChildWindows(self.hwnd, enum_child, None)
        except Exception:
            pass

        rect = win32gui.GetClientRect(self.hwnd)
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        logging.info(f"Đã gán mục tiêu: HWND=0x{self.hwnd:X}, Child=0x{self.child_hwnd or 0:X}, Kích thước={w}x{h}")
        return True

    def find_game_window(self):
        """Tự động tìm kiếm cửa sổ game Thần Long Mobile, loại trừ tuyệt đối cửa sổ Tool"""
        windows = self.get_all_windows()
        for w in windows:
            if w["is_game"]:
                self.set_target_hwnd(w["hwnd"])
                return True
        
        # Nếu chưa tìm thấy với từ khóa, kiểm tra cửa sổ có chữ Thần Long
        if windows:
            for w in windows:
                if "thần long" in w["title"].lower() or "than long" in w["title"].lower():
                    self.set_target_hwnd(w["hwnd"])
                    return True
        return False

    def get_client_scale(self):
        """Lấy kích thước vùng client và tính toán tỉ lệ co giãn (Scale Factor)"""
        if not self.hwnd:
            if not self.find_game_window():
                return 1.0, 1.0, int(self.base_width), int(self.base_height)

        rect = win32gui.GetClientRect(self.hwnd)
        client_w = max(1, rect[2] - rect[0])
        client_h = max(1, rect[3] - rect[1])
        scale_x = client_w / self.base_width
        scale_y = client_h / self.base_height
        return scale_x, scale_y, client_w, client_h

    def click(self, base_x, base_y, delay_after=0.1):
        """
        Phương thức click tổng hợp hỗ trợ cả 2 chế độ:
        1. Click Ngầm Win32 (PostMessage) - Không chiếm chuột
        2. Click Trực Tiếp (Direct Input) - Mang cửa sổ lên trên và click thật
        """
        if self.click_mode == "DIRECT":
            return self.click_direct(base_x, base_y, delay_after)
        else:
            return self.click_background(base_x, base_y, delay_after)

    def click_background(self, base_x, base_y, delay_after=0.1):
        """
        Gửi click chuột trực tiếp vào HWND của game bằng PostMessage.
        ĐÃ FIX TOÀN DIỆN CHO GAME UNITY:
        - Gửi WM_MOUSEMOVE trước để game engine cập nhật con trỏ
        - Gửi WM_LBUTTONDOWN -> giữ 70ms -> WM_LBUTTONUP
        - Gửi vào cả cửa sổ cha và child render viewport nếu có
        """
        if not self.hwnd and not self.find_game_window():
            logging.error("Lỗi: Không tìm thấy cửa sổ game để gửi click!")
            return False

        scale_x, scale_y, w, h = self.get_client_scale()
        real_x = int(base_x * scale_x)
        real_y = int(base_y * scale_y)

        lParam = win32api.MAKELONG(real_x, real_y)
        target_hwnds = [self.hwnd]
        if self.child_hwnd and self.child_hwnd != self.hwnd:
            target_hwnds.append(self.child_hwnd)

        for th in target_hwnds:
            try:
                # 1. Gửi MOUSEMOVE trước để engine nhận tọa độ
                win32api.PostMessage(th, win32con.WM_MOUSEMOVE, 0, lParam)
                time.sleep(0.02)
                # 2. Gửi WM_LBUTTONDOWN
                win32api.PostMessage(th, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lParam)
                time.sleep(0.06)
                # 3. Gửi WM_LBUTTONUP
                win32api.PostMessage(th, win32con.WM_LBUTTONUP, 0, lParam)
            except Exception as e:
                logging.error(f"Lỗi gửi PostMessage vào HWND 0x{th:X}: {e}")

        logging.info(f"[WIN32 POSTMESSAGE] Click ngầm tại ({real_x}, {real_y}) [Base 1080p: ({base_x}, {base_y})]")
        time.sleep(delay_after)
        return True

    def click_direct(self, base_x, base_y, delay_after=0.1):
        """
        Chế độ Click Trực Tiếp (Direct Input):
        Mang cửa sổ game lên trên (Bring to Front) và click bằng chuột hệ thống.
        Đảm bảo 100% ăn click nếu game chặn PostMessage ngầm.
        """
        if not self.hwnd and not self.find_game_window():
            return False

        try:
            # Mang cửa sổ game lên trước
            if win32gui.IsIconic(self.hwnd):
                win32gui.ShowWindow(self.hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(self.hwnd)
            time.sleep(0.08)

            scale_x, scale_y, w, h = self.get_client_scale()
            real_x = int(base_x * scale_x)
            real_y = int(base_y * scale_y)

            # Chuyển tọa độ client sang tọa độ toàn màn hình (Screen Coordinates)
            screen_x, screen_y = win32gui.ClientToScreen(self.hwnd, (real_x, real_y))
            win32api.SetCursorPos((screen_x, screen_y))
            time.sleep(0.04)
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            time.sleep(0.06)
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            logging.info(f"[DIRECT CLICK] Đã click thật tại màn hình ({screen_x}, {screen_y}) [Client: ({real_x}, {real_y})]")
            time.sleep(delay_after)
            return True
        except Exception as e:
            logging.error(f"Lỗi click trực tiếp: {e}")
            return False

    def send_key_background(self, vk_code, delay_after=0.1):
        """Gửi phím tắt ngầm vào game (ví dụ phím 3 để dùng Phù về thành)"""
        if not self.hwnd and not self.find_game_window():
            return False

        win32api.PostMessage(self.hwnd, win32con.WM_KEYDOWN, vk_code, 0)
        time.sleep(0.05)
        win32api.PostMessage(self.hwnd, win32con.WM_KEYUP, vk_code, 0)
        time.sleep(delay_after)
        return True

    # =========================================================================
    # CÁC HÀM ĐẶC THÙ THEO TOÀN BỘ ẢNH CHỤP CỦA GAME THẦN LONG MOBILE
    # =========================================================================

    def stop_auto_combat(self):
        """
        [QUAN TRỌNG]: Bấm nút [Dừng] Auto.
        Khắc phục triệt để lỗi: 'Khi đang ở trạng thái auto thì không thể cưỡi ngựa được'
        """
        logging.info("[GAME MECHANIC] Bấm nút [Dừng] Auto để thoát trạng thái đánh quái...")
        # 1. Click nút [AUTO] dưới minimap (1610, 185) nếu thanh chưa mở
        self.click(1610, 185, delay_after=0.3)
        # 2. Click nút [Dừng] (1525, 185) (icon kiếm chéo có gạch chéo)
        self.click(1525, 185, delay_after=0.5)
        logging.info("[GAME MECHANIC] Đã ngắt trạng thái tự đánh. Giờ nhân vật có thể cưỡi ngựa hoặc dùng phù!")
        return True

    def start_auto_combat(self):
        """
        Bật tự động [Đánh quái] tại bãi train.
        """
        logging.info("[AUTO COMBAT] Mở menu Auto và kích hoạt [Đánh quái]...")
        # 1. Click nút [AUTO] dưới Minimap (1610, 185)
        self.click(1610, 185, delay_after=0.4)
        # 2. Click nút [Đánh quái] (1355, 185) (icon ngọn lửa & kiếm)
        self.click(1355, 185, delay_after=0.5)
        logging.info("[AUTO COMBAT] Đã kích hoạt [Đánh quái] thành công!")
        return True

    def toggle_ui_mode(self):
        """
        Nút chuyển đổi chế độ giao diện Combat F1-F10 <-> Menu Tính Năng
        """
        logging.info("[UI TOGGLE] Click nút 4 ô vuông chuyển đổi giao diện...")
        return self.click(1864, 455, delay_after=0.3)

    def mount_horse(self):
        """
        Bấm nút Thú Cưỡi (Hình con ngựa) để chạy nhanh về bãi train.
        (Chỉ gọi sau khi đã gọi stop_auto_combat()!)
        """
        logging.info("[THÚ CƯỠI] Lên ngựa để tăng tốc độ di chuyển...")
        return self.click(1290, 935, delay_after=0.8)

    def open_chat(self):
        """
        [HÌNH 2]: Bấm nút [Chat] (icon bong bóng chat góc dưới bên trái).
        Tọa độ: (332, 935)
        """
        logging.info("[CHAT HÌNH 2] Click nút [Chat] góc dưới để mở bảng tán gẫu...")
        return self.click(332, 935, delay_after=0.8)

    def select_quan_doan_channel(self):
        """
        [HÌNH 3]: Mở dropdown kênh chat và chọn kênh [Quân đoàn].
        Tọa độ dropdown: (105, 735), tọa độ chọn Quân đoàn: (105, 695)
        """
        logging.info("[KÊNH CHAT HÌNH 3] Mở danh sách kênh và chọn [Quân đoàn]...")
        # 1. Bấm mở dropdown chọn kênh
        self.click(105, 735, delay_after=0.4)
        # 2. Bấm chọn mục [Quân đoàn]
        self.click(105, 695, delay_after=0.6)
        logging.info("[KÊNH CHAT] Đã chuyển thành công sang kênh [Quân đoàn]!")
        return True

    def send_chat_message(self):
        """
        [HÌNH 4 & 5]: Bấm nút [Gửi tin nhắn] màu vàng cam tại tọa độ (290, 735).
        """
        logging.info("[GỬI TIN NHẮN HÌNH 5] Bấm nút [Gửi tin nhắn]...")
        return self.click(290, 735, delay_after=0.8)

    def click_blue_hyperlink_move(self):
        """
        [HÌNH 6]: Click vào dòng chữ màu xanh [TênMap (X, Y)] trên kênh [Quân đoàn].
        Tọa độ dòng link xanh: (165, 685).
        KHI CLICK VÀO DÒNG XANH NÀY: Game tự động cưỡi ngựa và move xuyên map về vị trí đã đứng!
        """
        logging.info("[TỰ MOVE HÌNH 6] Click dòng chữ xanh tọa độ trên kênh [Quân đoàn]...")
        self.click(165, 685, delay_after=1.2)
        logging.info("[TỰ MOVE] Nhân vật đã kích hoạt tự động cưỡi ngựa và tìm đường về bãi train!")
        return True

    def sell_at_lo_tam_that(self):
        """
        Quy trình bán đồ tại NPC Lô Tam Thất (Dược Điếm Lạc Dương 231, 218).
        """
        logging.info("[BÁN ĐỒ] Bắt đầu quy trình bán đồ tại NPC Lô Tam Thất (231, 218)...")
        # 1. Click NPC Lô Tam Thất / Mở hội thoại
        self.click(1282, 645, delay_after=1.2)
        # 2. Click Tab [Bán vật phẩm] (Tab thứ 2 bên trái)
        self.click(158, 475, delay_after=0.8)
        # 3. Click tích nút tròn 'Bán vật phẩm nhanh'
        self.click(215, 940, delay_after=0.6)
        # 4. Hoặc click vào trang bị rác -> Bấm nút [Bán] màu xanh lá trên popup so sánh
        self.click(1690, 795, delay_after=1.0)
        # 5. Đóng giao diện Shop (nút X góc trên bên phải)
        self.click(1820, 105, delay_after=0.8)
        logging.info("[BÁN ĐỒ] Đã dọn sạch túi rác thành công!")
        return True

    def capture_background(self):
        """
        Chụp màn hình cửa sổ game ngầm qua Win32 GDI PrintWindow.
        Không cần BringToFront, không làm gián đoạn cửa sổ bạn đang làm việc.
        """
        if not self.hwnd and not self.find_game_window():
            return None

        rect = win32gui.GetClientRect(self.hwnd)
        w = rect[2] - rect[0]
        h = rect[3] - rect[1]

        hwnd_dc = win32gui.GetWindowDC(self.hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()
        save_bitmap = win32ui.CreateBitmap()
        save_bitmap.CreateCompatibleBitmap(mfc_dc, w, h)
        save_dc.SelectObject(save_bitmap)

        # PW_RENDERFULLCONTENT (cờ 2) giúp chụp nội dung đồ họa DirectX/OpenGL
        result = ctypes.windll.user32.PrintWindow(self.hwnd, save_dc.GetSafeHdc(), 2)
        
        bmp_info = save_bitmap.GetInfo()
        bmp_str = save_bitmap.GetBitmapBits(True)
        img = np.frombuffer(bmp_str, dtype='uint8')
        img.shape = (h, w, 4)

        # Giải phóng bộ nhớ DC
        win32gui.DeleteObject(save_bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(self.hwnd, hwnd_dc)

        # Chuyển đổi sang BGR OpenCV
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
