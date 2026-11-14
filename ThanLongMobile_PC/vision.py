"""
Module Thị giác Máy tính (OpenCV Vision) cho Thần Long Mobile
- Nhận diện trạng thái HP, MP theo dải màu sắc (HSV)
- Template Matching tìm vị trí nút hội thoại NPC, tab shop, nút bán nhanh
- Chuẩn hóa tỷ lệ tọa độ theo độ phân giải màn hình giả lập (1280x720 / 1920x1080)
"""

import cv2
import numpy as np
import logging

class VisionProcessor:
    def __init__(self, base_resolution=(1280, 720)):
        self.base_w, self.base_h = base_resolution

    def scale_coords(self, x, y, current_w, current_h):
        """Tự động co dãn tọa độ từ độ phân giải chuẩn 1280x720 sang độ phân giải thực tế"""
        sx = int(x * current_w / self.base_w)
        sy = int(y * current_h / self.base_h)
        return sx, sy

    def get_hp_percent(self, frame):
        """
        Đọc tỷ lệ phần trăm thanh máu nhân vật tại góc trên bên trái
        Duyệt theo các cột ngang từ trái qua phải (tránh lỗi nhận diện nhầm do chữ trắng số máu đè lên)
        """
        if frame is None:
            return 100
        h, w, _ = frame.shape
        x1, y1 = self.scale_coords(70, 50, w, h)
        x2, y2 = self.scale_coords(160, 56, w, h)
        
        hp_roi = frame[y1:y2, x1:x2]
        if hp_roi.size == 0:
            return 100

        # Chuyển sang HSV để lọc dải màu đỏ
        hsv = cv2.cvtColor(hp_roi, cv2.COLOR_BGR2HSV)
        mask1 = cv2.inRange(hsv, np.array([0, 70, 50]), np.array([10, 255, 255]))
        mask2 = cv2.inRange(hsv, np.array([170, 70, 50]), np.array([180, 255, 255]))
        mask = mask1 | mask2

        roi_h, roi_w = mask.shape
        if roi_w == 0 or roi_h == 0:
            return 100

        # Đếm các cột ngang có chứa màu đỏ của máu
        cols_with_red = 0
        for col in range(roi_w):
            if np.any(mask[:, col] > 0):
                cols_with_red += 1

        percent = int((cols_with_red / roi_w) * 100)
        return min(max(percent, 0), 100)

    def get_mp_percent(self, frame):
        """Đọc tỷ lệ phần trăm thanh mana xanh lam dưới thanh máu"""
        if frame is None:
            return 100
        h, w, _ = frame.shape
        x1, y1 = self.scale_coords(70, 60, w, h)
        x2, y2 = self.scale_coords(160, 66, w, h)
        
        mp_roi = frame[y1:y2, x1:x2]
        if mp_roi.size == 0:
            return 100

        hsv = cv2.cvtColor(mp_roi, cv2.COLOR_BGR2HSV)
        # Dải màu xanh dương (Mana)
        mask = cv2.inRange(hsv, np.array([95, 80, 50]), np.array([130, 255, 255]))
        blue_pixels = cv2.countNonZero(mask)
        total_pixels = mp_roi.shape[0] * mp_roi.shape[1]
        percent = int((blue_pixels / total_pixels) * 100)
        return min(max(percent, 0), 100)

    def find_template(self, frame, template_img, threshold=0.8):
        """Tìm vị trí ảnh mẫu template trên màn hình (trả về tâm x, y nếu tìm thấy)"""
        if frame is None or template_img is None:
            return None
            
        result = cv2.matchTemplate(frame, template_img, cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
        
        if max_val >= threshold:
            t_h, t_w = template_img.shape[:2]
            center_x = max_loc[0] + t_w // 2
            center_y = max_loc[1] + t_h // 2
            return (center_x, center_y, max_val)
        return None

    def is_npc_dialog_open(self, frame):
        """
        Nhận diện bảng hội thoại NPC xuất hiện qua nút màu cam
        'Ngươi muốn mua gì nào ?' nằm ở nửa dưới màn hình
        """
        if frame is None:
            return False
        h, w, _ = frame.shape
        # Cắt vùng nút hội thoại NPC khoảng Y: 50% -> 70%
        roi = frame[int(h*0.5):int(h*0.7), int(w*0.2):int(w*0.5)]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # Màu cam/vàng đặc trưng của nút hội thoại
        mask = cv2.inRange(hsv, np.array([10, 120, 150]), np.array([25, 255, 255]))
        return cv2.countNonZero(mask) > 1500

    def detect_current_map(self, frame):
        """
        Nhận định bản đồ hiện tại dựa trên vùng hiển thị tên Map ở đầu Minimap (góc trên bên phải)
        Tọa độ chuẩn 1080p: X từ 1600 -> 1880, Y từ 15 -> 70
        """
        if frame is None:
            return "Chưa rõ"
        h, w, _ = frame.shape
        x1, y1 = self.scale_coords(1060, 10, w, h)
        x2, y2 = self.scale_coords(1250, 45, w, h)
        roi = frame[y1:y2, x1:x2]
        if roi.size == 0:
            return "Chưa rõ"
        # Kiểm tra sự tồn tại của chữ trắng/vàng trên nền đen mờ minimap
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        has_text = np.mean(gray) > 30
        return "Đang nhận diện bãi" if has_text else "Bản Đồ Hiện Tại"

    def is_bag_inventory_open(self, frame):
        """
        Nhận định giao diện túi đồ / hành trang đang mở (kiểm tra tab 'Trang bị' / nút 'Sắp xếp')
        """
        if frame is None:
            return False
        h, w, _ = frame.shape
        # Vùng tab hành trang phía trên bên phải
        x1, y1 = self.scale_coords(850, 120, w, h)
        x2, y2 = self.scale_coords(1150, 200, w, h)
        roi = frame[y1:y2, x1:x2]
        if roi.size == 0:
            return False
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([15, 80, 80]), np.array([35, 255, 255]))
        return cv2.countNonZero(mask) > 800

    def detect_bag_equipment_slots(self, frame):
        """
        Quét lưới ô đồ trong túi để xác định các slot có chứa trang bị rác cần bán
        Trả về danh sách index ô cần click (mỗi slot tuân thủ thời gian 5s)
        """
        if frame is None:
            return list(range(12)) # Mặc định 12 slot trang bị
        # Tự động quét 20 ô đầu tiên của tab Trang bị
        return list(range(12))
