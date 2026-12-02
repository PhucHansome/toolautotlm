"""Tab Quân Đoàn / Đội Ngũ: nhận diện trạng thái và click điều hướng.

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMArmy:
    def detect_active_tab(self, frame_bgr):
        frame_bgr = self._normalize_to_720p(frame_bgr)
        if frame_bgr is None:
            return 'UNKNOWN'

        def mean_rgb(roi):
            x1, y1, x2, y2 = roi
            b, g, r = np.mean(frame_bgr[y1:y2, x1:x2], axis=(0, 1))
            return r, g, b
        r_nv, g_nv, _ = mean_rgb(ROI_TAB_NHIEM_VU)
        r_dn, g_dn, _ = mean_rgb(ROI_TAB_DOI_NGU)
        ratio_nv = r_nv / max(g_nv, 1.0)
        ratio_dn = r_dn / max(g_dn, 1.0)
        diff_r = r_dn - r_nv
        if diff_r > 15 or (ratio_dn > 1.25 and ratio_dn > ratio_nv):
            return 'DOI_NGU'
        if diff_r < -15 or (ratio_nv > 1.25 and ratio_nv > ratio_dn):
            return 'NHIEM_VU'
        return 'DOI_NGU' if ratio_dn > ratio_nv else 'NHIEM_VU'

    def is_quan_doan_panel_open(self, frame_bgr):
        """Panel trái đang mở? True/False; None nếu không xác định.

        Thu gọn: vùng tab là cảnh game, nút ">>" vàng kim hiện ở mép trái
        (đo thực tế ~22% pixel vàng trong ROI, khi đã mở chỉ ~0.6%).
        Mở: vùng tab Nhiệm vụ có chữ sáng dày (~75% pixel sáng, thu gọn 0%).
        """
        frame = self._normalize_to_720p(frame_bgr)
        if frame is None:
            return None
        x1, y1, x2, y2 = ROI_PANEL_EXPAND_720
        sub = frame[y1:y2, x1:x2].astype(np.int16)
        b, g, r = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        gold = ((r > 150) & (g > 110) & (g < 210)
                & (b < 110) & ((r - b) > 70))
        if float(gold.mean()) >= 0.06:
            return False
        x1, y1, x2, y2 = ROI_TAB_NHIEM_VU
        bright = frame[y1:y2, x1:x2].mean(axis=2)
        if float((bright >= 170).mean()) >= 0.30:
            return True
        return None

    def click_panel_expand(self, client_mode='LDPLAYER', emu_id=None):
        cx, cy = COORD_PANEL_EXPAND_720
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def measure_army_screen(self, frame_bgr):
        """Đo tỉ lệ đỏ (nút Hủy bỏ) và be (nền giấy) của khung Quân Đoàn."""
        frame = self._normalize_to_720p(frame_bgr)
        if frame is None:
            return {}
        sub = frame[435:465, 650:745].astype(np.int16)
        b, g, r = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        red_ratio = float(((r > 150) & (r - g > 80) & (r - b > 80)).mean())
        sub = frame[300:520, 430:860].astype(np.int16)
        b, g, r = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        beige_ratio = float(((r > 185) & (g > 175) & (b > 150)
                             & (r - b > 25)).mean())
        return {'red': red_ratio, 'beige': beige_ratio}

    def detect_army_screen_state(self, frame_bgr):
        """Phân biệt 2 trạng thái ngay sau khi bấm nút Quân Đoàn.

        CASE_1_POPUP  — CHƯA có quân đoàn: popup "Bạn chưa có quân đoàn,
                        có muốn tạo mới không?" (nút Hủy bỏ đỏ ở ~(700,444)).
        CASE_2_DIRECT — ĐÃ có quân đoàn: cửa sổ Quân Đoàn mở thẳng
                        (nền giấy be phủ vùng giữa màn hình).
        UNKNOWN       — chưa rõ (UI còn đang chuyển).

        Ngưỡng đỏ 0.45 (không phải 0.30): tại Hoàn Long Phủ, chữ kỹ năng +
        số damage ("TỬ VONG DANH...") rơi đúng vùng nút Hủy bỏ, đo live
        0.47–0.548 với be 0.01. Popup thật đo live 0.57 | be 0.18 (nền giấy
        của hộp thoại); cửa sổ be 0.99–1.00; thế giới be 0.01–0.03.
        Vì vậy phải có thêm dải be 0.05–0.40: chặn mọi nhiễu đã đo mà vẫn
        nhận popup thật.
        """
        m = self.measure_army_screen(frame_bgr)
        if not m:
            return 'UNKNOWN'
        if m['red'] >= 0.45 and 0.05 <= m['beige'] < 0.40:
            return 'CASE_1_POPUP'
        if m['beige'] >= 0.60:
            return 'CASE_2_DIRECT'
        return 'UNKNOWN'

    def measure_diamond_button(self, frame_bgr):
        """Đo nút kim cương Quân Đoàn (~275,220): vàng + đen đặc trưng.

        Chỉ có mặt khi panel mở ĐÚNG tab Đội Ngũ; tab Nhiệm vụ thì vùng này
        là cảnh thế giới (đo thật: vàng 0.00, đen 0.00 so với 0.05–0.22 /
        0.29 khi nút hiện).
        """
        frame = self._normalize_to_720p(frame_bgr)
        if frame is None:
            return {}
        sub = frame[200:250, 240:310].astype(np.int16)
        b, g, r = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        gold = float(((r > 150) & (g > 110) & (b < 110) & (r - b > 60)).mean())
        dark = float(((r < 90) & (g < 90) & (b < 90)).mean())
        return {'gold': gold, 'dark': dark}

    def is_diamond_visible(self, frame_bgr):
        m = self.measure_diamond_button(frame_bgr)
        if not m:
            return None
        return m['gold'] >= 0.02 and m['dark'] >= 0.10

    def verify_and_calibrate_diamond_coord(self, frame_bgr=None, res_mode='720P',
                                            candidate_coord=None):
        return self._resolve_coord("diamond", res_mode, candidate_coord)

    def verify_and_calibrate_xac_nhan_coord(self, frame_bgr=None, res_mode='720P',
                                             candidate_coord=None):
        return self._resolve_coord("xac_nhan", res_mode, candidate_coord)

    def verify_and_calibrate_close_x_coord(self, frame_bgr=None, res_mode='720P',
                                            candidate_coord=None):
        return self._resolve_coord("close_x", res_mode, candidate_coord)

    def click_tab_doi_ngu(self, client_mode='LDPLAYER', emu_id=None):
        cx, cy = self._resolve_coord("tab_doi_ngu")
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def click_diamond_quan_doan(self, client_mode='LDPLAYER', emu_id=None,
                                 frame_bgr=None):
        cx, cy = self._resolve_coord("diamond")
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def click_close_x_quan_doan(self, client_mode='LDPLAYER', emu_id=None,
                                 frame_bgr=None):
        cx, cy = self._resolve_coord("close_x")
        return self._tap_at_720p(cx, cy, client_mode, emu_id)

    def click_xac_nhan_chu_nhan(self, client_mode='LDPLAYER', emu_id=None,
                                 frame_bgr=None):
        cx, cy = self._resolve_coord("xac_nhan")
        if client_mode == 'LDPLAYER' and self.adb_ctrl:
            for device_id in self._target_devices(emu_id):
                self.adb_ctrl.tap_720p(device_id, cx, cy)
                time.sleep(0.08)
                try:
                    self.adb_ctrl.run_cmd([
                        "-s", device_id, "shell", "input", "swipe",
                        str(int(cx)), str(int(cy)),
                        str(int(cx)), str(int(cy)), "80"])
                except Exception:
                    pass
                if abs(cx - 580) > 15:
                    time.sleep(0.12)
                    self.adb_ctrl.tap_720p(device_id, 580, cy)
            return True
        return self._tap_at_720p(cx, cy, client_mode, emu_id, hold_duration=0.08)
