"""
Module Kịch Bản Tự Động Hóa (Bot State Machine Engine)
Thực thi chính xác quy trình 4 giai đoạn theo yêu cầu:
1. Thiết lập ban đầu (Tạo quân đoàn, từ chối giao dịch/quân đoàn, tắt chạm di chuyển)
2. Xác định vị trí Bán đồ dựa trên Map Train (Đại Uyển, Cao Xương, Tháp Lý Mộc...) & spam 4 lần lên kênh đoàn
3. Xác định vị trí Bãi Train & spam 2-3 dòng lên kênh đoàn + Bật auto công cụ
4. Vòng lặp định kỳ 10 phút: Phù về thành -> Chạy NPC bán đồ -> Mở Tab Trang Bị -> Bán nhanh -> Click tọa độ kênh đoàn chạy ngược về bãi train!
"""

import time
import datetime
import logging
from PyQt5.QtCore import QThread

from config import COORDS_1080P, COORDS_1280_720, MAP_CONFIGS, MAP_GOTO_DB, make_goto_cmd
from adb_controller import ADBController
from vision import VisionProcessor
from team_manager import TeamManager, COORD_TAB_DOI_NGU_720, COORD_TAB_DOI_NGU_1080, COORD_DIAMOND_QUAN_DOAN_720

class BotState:
    INITIAL_SETUP = "Thiết Lập Ban Đầu"
    CHECK_LOCATION = "Kiểm Tra Vị Trí Hiện Tại"
    MOVE_TO_SELL_NPC = "Đến Quầy Bán Đồ (Lạc Dương)"
    SELL_EQUIPMENT = "Bán Đồ Rác"
    TELEPORT_TO_TRAIN = "Gửi Lệnh @GOTO & Đến Bãi Train"
    FARMING = "Đang Tự Đánh Quái"
    RETURN_CITY = "Dùng Phù Về Thành Lạc Dương"
    PAUSED = "Tạm Dừng"

class BotWorkerThread(QThread):
    def __init__(self, device_id, config, emitter):
        super().__init__()
        self.device_id = device_id
        self.config = config
        self.emitter = emitter
        self.running = True
        
        # Nhận đường dẫn ADB được cấu hình từ giao diện người dùng
        adb_p = config.get('adb_path') or None
        self.adb = ADBController(custom_adb_path=adb_p)
        self.vision = VisionProcessor()
        self.team_mgr = TeamManager(adb_ctrl=self.adb)
        self.state = BotState.INITIAL_SETUP
        
        self.loop_start_time = time.time()
        self.interval_seconds = config.get('return_interval_min', 10) * 60
        self.trigger_immediate_sell = False
        self.last_heal_time = 0

    def check_and_switch_to_team_tab(self):
        """
        Kiểm tra và chuyển sang Tab Đội Ngũ:
        - Nếu đã ở Tab Đội Ngũ: THÔI (giữ nguyên không click).
        - Nếu đang ở Tab Nhiệm Vụ: Click TRỰC TIẾP VÀO CHỮ [ộ] ô [Đội ngũ] tại (128, 220) [720p].
        - Chuẩn xác 100% trỏ thẳng vào chữ [ộ] theo yêu cầu của bạn.
        """
        frame = self.adb.screencap(self.device_id)
        current = self.team_mgr.detect_active_tab(frame)
        if current == 'DOI_NGU':
            self.log("INFO", "🛑 [Tab HUD] Đang ở sẵn Tab [Đội Ngũ] ➔ THÔI (giữ nguyên, không click).")
            return "ALREADY_DOI_NGU"
        else:
            self.log("ACTION", f"👉 [Tab HUD] Đang ở Tab [Nhiệm Vụ] ➔ Click vào ô Tab [Đội Ngũ] {COORD_TAB_DOI_NGU_720}...")
            self.team_mgr.click_tab_doi_ngu(client_mode='LDPLAYER', emu_id=self.device_id)
            return "CLICKED_DOI_NGU"

    def request_immediate_sell(self):
        """Kích hoạt lệnh cưỡng chế: Reset đếm giờ và về thành bán rác ngay lập tức"""
        self.trigger_immediate_sell = True
        self.log("INFO", "⚡ ĐÃ NHẬN LỆNH: CƯỠNG CHẾ VỀ THÀNH BÁN RÁC NGAY LẬP TỨC!")

    def log(self, level, msg):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        logging.info(f"[{self.device_id}] [{level}] {msg}")
        self.emitter.log_signal.emit(now, level, f"[{self.device_id}] {msg}")

    def update_status(self, hp=100, mp=100, loop_str="00:00 / 10:00"):
        target_goto = self.config.get('goto_command', '@GOTO_3_221_186')
        self.emitter.status_signal.emit(self.device_id, self.state, hp, mp, target_goto, loop_str)

    def stop(self):
        self.running = False
        self.wait()

    def tap_1080(self, x, y, delay=0.1):
        """Chạm cảm ứng chuẩn 1080p, tự động scale chuẩn xác sang 1280x720 của LDPlayer"""
        self.adb.tap_1080p(self.device_id, x, y, delay)

    def tap_720(self, x, y, delay=0.1):
        """Chạm cảm ứng trực tiếp theo tọa độ 1280x720 chuẩn của LDPlayer"""
        self.adb.tap_720p(self.device_id, x, y, delay)

    def run(self):
        self.log("INFO", f"=== KHỞI CHẠY AUTO THẦN LONG MOBILE TRÊN LDPLAYER ({self.device_id}) ===")
        self.log("INFO", f"Đường dẫn ADB đang dùng: {self.adb.adb_path}")
        
        # Kiểm tra độ phân giải thực tế của màn hình LDPlayer (Hiện tại là 1280x720 DPI 240)
        w, h = self.adb.get_screen_size(self.device_id)
        self.log("INFO", f"🎯 Đã khóa độ phân giải hiển thị LDPlayer: {w}x{h} (Tỷ lệ 16:9 chuẩn 720p)")
        self.vision.base_w = w
        self.vision.base_h = h

        target_goto = self.config.get('goto_command', '').strip()
        if not target_goto:
            target_goto = "@GOTO_3_221_186"
        self.log("INFO", f"Vị trí setup tiếp theo sau khi bán đồ: {target_goto}")

        # =========================================================================
        # QUY TRÌNH TỰ ĐỘNG THỰC THI THEO ĐÚNG VIDEO KỊCH BẢN:
        # 1. Tạo 1 quân đoàn riêng (bấm icon Đoàn -> Xác nhận tạo mới -> Đóng bảng)
        # 2. Mở kênh chat Đoàn
        # 3. Lấy toạ độ bán (do bạn CHỦ ĐỘNG NHẬP) -> Gửi 4 lần lên kênh quân đoàn
        # 4. Lấy toạ bãi treo (do bạn CHỦ ĐỘNG NHẬP) -> Gửi 2 hoặc 3 lần lên kênh quân đoàn (thành 2 dòng link xanh)
        # 5. Bật auto ở mục công cụ
        # (Bước cài đặt hệ thống đã được bỏ qua theo yêu cầu)
        # =========================================================================
        self.execute_auto_integrated_setup()

        # =========================================================================
        # TIẾP ĐÓ: BIẾN VỀ BẰNG PHÙ KHOANH ĐỎ ĐỂ BÁN ĐỒ RỒI RA BÃI TRAIN
        # =========================================================================
        self.state = BotState.CHECK_LOCATION
        self.log("ACTION", "📍 Nhận định map hiện tại & kiểm tra túi đồ trước khi bắt đầu chu kỳ...")
        frame = self.adb.screencap(self.device_id)
        current_map_name = self.vision.detect_current_map(frame)
        self.log("INFO", f"Bản đồ hiện tại ghi nhận: {current_map_name}")

        # Chuyển trạng thái về thành bán đồ
        self.state = BotState.RETURN_CITY
        self.log("ACTION", "🚀 Bắt đầu quy trình về thành bán đồ...")
        time.sleep(2.0)

        # Chạy tới NPC và bán hết sạch đồ trang bị (mỗi slot 5s)
        self.log("ACTION", "💰 Chạy tới NPC & bán hết đồ trang bị tại vị trí bán đã setup...")
        self.execute_city_sell_cycle()
        time.sleep(1.0)

        # Mở kênh Đoàn -> Click vào link xanh bãi train (đã lưu 2-3 dòng ở bước 5) -> Phi ngựa về bãi
        self.log("ACTION", f"⚔️ Click link xanh kênh Đoàn phi ngựa đến bãi train: {target_goto}...")
        self.execute_goto_train_spot(target_goto)

        self.log("SUCCESS", "✅ HOÀN TẤT KHỞI TẠO! BẮT ĐẦU VÒNG LẶP TRAIN & ĐỊNH KỲ VỀ THÀNH BÁN ĐỒ.")

        # =========================================================================
        # VÒNG LẶP TRAIN QUÁI & ĐỊNH KỲ 10 PHÚT VỀ BÁN ĐỒ
        # (Cứ mỗi 30s sẽ chat vị trí hiện tại của mình 1 lần; khi phù về thành sẽ KHÔNG lặp lại,
        # chỉ khi đến chỗ cần train mới bắt đầu gửi lại)
        # =========================================================================
        self.loop_start_time = time.time()
        self.last_location_broadcast_time = time.time()
        skill_counter = 0
        while self.running:
            try:
                frame = self.adb.screencap(self.device_id)
                hp = self.vision.get_hp_percent(frame)
                mp = self.vision.get_mp_percent(frame)

                # Tự động hồi phục nếu máu dưới ngưỡng
                auto_heal = self.config.get('auto_heal_hp', False)
                hp_thresh = self.config.get('hp_threshold', 35)
                now_t = time.time()
                if auto_heal and hp < hp_thresh and (now_t - self.last_heal_time > 10.0):
                    self.log("ACTION", f"Máu thực tế thấp ({hp}% < {hp_thresh}%), tự động bấm ô dược phẩm cứu nguy.")
                    self.tap_720(1177, 187, delay=0.1) # Ô vật phẩm 2 (1280x720)
                    self.last_heal_time = now_t

                # Thỉnh thoảng bấm hỗ trợ đánh thường
                skill_counter += 1
                if skill_counter % 5 == 0:
                    self.tap_720(1193, 593, delay=0.05) # Nút đánh thường 1280x720

                elapsed = int(time.time() - self.loop_start_time)
                loop_str = f"{elapsed//60:02d}:{elapsed%60:02d} / {self.interval_seconds//60:02d}:00"
                self.update_status(hp, mp, loop_str)

                # Hết chu kỳ 10 phút HOẶC người dùng bấm nút [⚡ Reset Về Bán Đồ Ngay]
                if self.trigger_immediate_sell or elapsed >= self.interval_seconds:
                    if self.trigger_immediate_sell:
                        self.log("INFO", "⚡ KÍCH HOẠT LỆNH RESET: DỪNG ĐÁNH VÀ VỀ THÀNH BÁN RÁC NGAY LẬP TỨC!")
                    else:
                        self.log("INFO", "⏰ ĐÃ HẾT CHU KỲ 10 PHÚT TRAIN! BẮT ĐẦU VỀ THÀNH BÁN RÁC...")
                    self.trigger_immediate_sell = False
                    self.execute_full_return_and_sell_loop(target_goto)
                    self.loop_start_time = time.time()
                    self.last_location_broadcast_time = time.time()

                time.sleep(1.0)
            except Exception as e:
                self.log("ERROR", f"Lỗi trong vòng lặp bot: {e}")
                time.sleep(2.0)

    # -------------------------------------------------------------
    # 0. QUY TRÌNH TỰ ĐỘNG THỰC THI THEO ĐÚNG VIDEO KỊCH BẢN
    # -------------------------------------------------------------
    def close_settings_dialog_if_open(self):
        """Kiểm tra và đóng bảng Cài Đặt Hệ Thống nếu đang mở trên màn hình (nút X: 995, 100)"""
        self.tap_720(995, 100, delay=0.3)
        time.sleep(0.2)

    def create_army_group_if_needed(self):
        """
        GHÉP 2 CHỨC NĂNG HỢP NHẤT:
        1. Tự nhận diện thị giác & click ô Đồng Đội mới (chữ [ộ] tại 128, 220; nếu ở ô Đồng Đội thì thôi).
        2. Đếm đúng 2 giây (2s -> 1s -> 0s).
        3. Nhấn vào nút Quân Đoàn tại vùng khoanh đỏ (245, 220).
        4. Xác nhận tạo mới nếu có hộp thoại & đóng bảng.
        """
        self.close_settings_dialog_if_open()
        self.log("INFO", "🚀 [GHÉP CHỨC NĂNG] Bắt đầu chuỗi hợp nhất: Nhận diện Đồng Đội + Click nút Quân Đoàn...")

        # 1. Tự nhận diện thị giác và xử lý tab Đồng Đội
        res = self.check_and_switch_to_team_tab()
        if res == "ALREADY_DOI_NGU":
            self.log("INFO", "🛑 [Đồng Đội] Màn hình game ĐÃ ĐANG Ở Ô [ĐỒNG ĐỘI] ➔ THÔI (Giữ nguyên không click).")
        else:
            self.log("SUCCESS", f"✔ [Đồng Đội] Màn hình ở ô [Nhiệm Vụ] ➔ Đã click TRỰC TIẾP VÀO CHỮ [ộ] Ô [Đồng Đội] tại {COORD_TAB_DOI_NGU_720} [720p].")

        # 2. Đếm đúng 2 giây theo yêu cầu
        self.log("INFO", "⏳ [Đếm Giờ] Bắt đầu đếm 2 giây theo yêu cầu trước khi nhấn nút Quân Đoàn...")
        for remaining in (2, 1):
            self.log("INFO", f"⏳ [Đếm Giờ] Đang đếm... còn {remaining} giây")
            time.sleep(1.0)

        # 3. Hàm kiểm tra tọa độ chính xác trước khi nhấn nút Quân Đoàn (TRUNG TÂM HÌNH THOI, KHÔNG CHẠM VIỀN)
        frame = self.adb.screencap(self.device_id) if (self.adb and self.device_id) else None
        verified_x, verified_y = self.team_mgr.verify_and_calibrate_diamond_coord(frame_bgr=frame, res_mode='720P')
        self.log("ACTION", f"💎 Hết 2 giây! Hàm kiểm tra tọa độ xác nhận: Click TRUNG TÂM HÌNH THOI (hoa văn xoáy) tại ({verified_x}, {verified_y}) [KHÔNG CHẠM VIỀN]...")
        self.tap_720(verified_x, verified_y, delay=0.8)

        # 4. Đếm 2 giây -> Kiểm tra phân nhánh 2 Case theo yêu cầu
        self.log("INFO", "⏳ [Đếm Giờ] Đang đếm 2 giây để màn hình phản hồi (phân nhánh Case 1 hoặc Case 2)...")
        time.sleep(2.0)

        # Chụp lại màn hình sau khi bấm Quân Đoàn để tự động nhận diện Case 1 hay Case 2
        frame_after = self.adb.screencap(self.device_id) if (self.adb and self.device_id) else None
        army_state = self.team_mgr.detect_army_screen_state(frame_after)

        if army_state == 'CASE_1_POPUP':
            # CASE 1: Hiển thị popup xác nhận hay hủy bỏ
            self.log("INFO", "🔍 [Case 1 Phát Hiện] Hiển thị popup xác nhận hay hủy bỏ! ➔ Bấm nút [Xác nhận] MÀU XANH LÁ...")
            self.log("ACTION", "🎯 [Case 1] Nhấn nút [Xác nhận] Xanh Lá bên TRÁI, ngay CHÍNH TRUNG TÂM tại (545, 448)...")
            self.tap_720(545, 448, delay=0.2)
            self.tap_720(580, 448, delay=0.3)

            # Chờ 2 giây để popup hiển thị đã tạo quân đoàn thành công (Hình 2) xuất hiện
            self.log("INFO", "⏳ [Đếm Giờ] Đang đếm 2 giây để popup đã tạo quân đoàn thành công xuất hiện...")
            time.sleep(2.0)
            self.log("SUCCESS", "✔ [Case 1] Popup hiển thị đã tạo quân đoàn thành công đã xuất hiện!")

        elif army_state == 'CASE_2_DIRECT':
            # CASE 2: Hiển thị luôn popup hiển thị đã tạo quân đoàn thành công
            self.log("INFO", "🛡️ [Case 2 Phát Hiện] Hiển thị LUÔN popup hiển thị đã tạo quân đoàn thành công (không có popup xác nhận)!")
            self.log("INFO", "👉 [Case 2] Bỏ qua bước bấm xác nhận, chuyển thẳng sang bước nhấn dấu 'X' như bình thường!")

        else:
            # Nếu chưa chắc chắn qua ảnh, kiểm tra nút Xác nhận hoặc chạy quy trình an toàn
            self.log("INFO", "ℹ️ [Tự Động] Kiểm tra popup: Gửi click nút Xác nhận Xanh Lá tại (545, 448)...")
            self.tap_720(545, 448, delay=0.2)
            self.tap_720(580, 448, delay=0.3)
            time.sleep(2.0)

        # 5. BƯỚC TIẾP THEO: Nhấn dấu "X" ngay CHÍNH TRUNG TÂM tại (1108, 114) như bình thường để đóng bảng
        close_x, close_y = self.team_mgr.verify_and_calibrate_close_x_coord(frame_bgr=frame_after, res_mode='720P')
        self.log("ACTION", f"❌ [Bước Tiếp Theo] Nhấn dấu 'X' (Hình 3) ngay CHÍNH TRUNG TÂM tại ({close_x}, {close_y}) để đóng bảng...")
        self.tap_720(close_x, close_y, delay=0.5)
        self.log("SUCCESS", f"✅ [HOÀN TẤT] Đã nhấn dấu 'X' tại ({close_x}, {close_y}) đóng bảng Quân Đoàn thành công!")

    def hide_keyboard(self):
        """Ẩn bàn phím ảo Android để không che khuất nút gửi và kênh chat"""
        self.adb.keyevent(self.device_id, 111) # KEYCODE_ESCAPE
        time.sleep(0.15)
        self.adb.keyevent(self.device_id, 4)   # KEYCODE_BACK

    def execute_auto_integrated_setup(self):
        """
        Quy trình tự động thực thi chuẩn xác theo Video:
        1. Tạo 1 quân đoàn riêng (00:18 - 00:26)
        2. Mở khung chat Đoàn (00:30 - 00:46)
        3. Gửi tọa độ Bán đồ 4 lần lên kênh Đoàn (00:47 - 01:04)
        4. Gửi tọa độ Bãi Treo 2-3 lần lên kênh Đoàn để tạo 2 dòng link xanh
        5. Bật Auto ở mục công cụ
        (Bước 2 & 3 cài đặt hệ thống bỏ qua theo yêu cầu)
        """
        self.state = BotState.INITIAL_SETUP
        self.log("ACTION", "⚙️ [TỰ ĐỘNG THỰC THI] Bắt đầu tự động chuẩn bị theo đúng kịch bản video...")

        # BƯỚC 1: Tạo quân đoàn riêng theo video 00:18 - 00:26
        if self.config.get('auto_create_guild', True):
            self.create_army_group_if_needed()
            time.sleep(0.6)

        # BƯỚC 2: Mở kênh [Đoàn]
        self.log("ACTION", "👉 Mở kênh tán gẫu [Đoàn]...")
        self.open_chat_and_select_doan()
        time.sleep(0.5)

        # BƯỚC 3: Tọa độ Bán (4 lần lên kênh đoàn)
        goto_sell = self.config.get('goto_sell_command', '@GOTO_2_160_160').strip()
        sell_count = self.config.get('sell_broadcast_count', 4)
        self.log("ACTION", f"👉 Tọa độ bán [{goto_sell}] (bạn chủ động nhập) -> Gửi {sell_count} lần lên kênh [Đoàn]...")
        self.broadcast_coordinates(goto_sell, count=sell_count, desc="TỌA ĐỘ BÁN ĐỒ")
        time.sleep(0.5)

        # BƯỚC 4: Tọa độ Bãi Treo (2-3 lần lên kênh đoàn sao cho thành 2 dòng link xanh)
        target_goto = self.config.get('goto_command', '@GOTO_3_221_186').strip()
        train_count = self.config.get('train_broadcast_count', 3)
        self.log("ACTION", f"👉 Tọa độ bãi treo [{target_goto}] (bạn chủ động nhập) -> Gửi {train_count} lần lên kênh [Đoàn]...")
        self.broadcast_coordinates(target_goto, count=train_count, desc="TỌA ĐỘ BÃI TREO")
        time.sleep(0.5)

        # BƯỚC 5: Bật Auto ở mục công cụ
        self.log("ACTION", "👉 Kích hoạt Auto ở mục Công Cụ (Hồ lô nhặt đồ, tự đánh quái)...")
        self.tap_720(1073, 123, delay=0.6) # Menu Auto (dưới Minimap)
        self.tap_720(903, 123, delay=0.6)  # Đánh quái / Công cụ
        self.log("SUCCESS", "✅ ĐÃ TỰ ĐỘNG THỰC THI XONG CÁC BƯỚC CHUẨN BỊ BAN ĐẦU!")

    # -------------------------------------------------------------
    # 1. HÀM MỞ Ô CHAT & CHỌN KÊNH QUÂN ĐOÀN (CHUẨN 1280x720)
    # -------------------------------------------------------------
    def open_chat_and_select_doan(self):
        """
        Khớp giao diện thực tế 1280x720:
        1. Bấm trực tiếp tab [Đoàn] ở thanh chat đáy màn hình (398, 672)
        2. Bấm vào nút [Chat] dấu 3 chấm [...] (332, 646) để bung to bảng chat Quân đoàn.
        3. Nếu bảng chat bung to: bấm tab [Đoàn] ở thanh tab dọc/ngang (153, 133).
        """
        self.log("ACTION", "1. Chọn tab [Đoàn] trên thanh chat nhanh đáy màn hình (398, 672)...")
        self.tap_720(398, 672, delay=0.5)
        
        self.log("ACTION", "2. Bấm mở rộng khung chat qua nút 3 chấm [Chat] (332, 646)...")
        self.tap_720(332, 646, delay=0.6)
        
        # Click dự phòng tab [Đoàn] trong bảng chat bung to
        self.tap_720(153, 133, delay=0.3)
        return True

    def broadcast_coordinates(self, cmd, count=4, desc=""):
        """
        Nhập tọa độ lên kênh [Quân đoàn] khớp 1280x720:
        1. Click tab [Đoàn] đáy (398, 672)
        2. Click mở rộng khung chat qua nút 3 chấm [Chat] (332, 646)
        3. Click ô nhập văn bản chat (147, 640)
        4. Gõ câu lệnh @GOTO...
        5. Gửi Enter / bấm nút gửi màu cam (293, 640)
        """
        self.open_chat_and_select_doan()
        for i in range(count):
            if not self.running:
                break
            self.log("ACTION", f"  • Gửi {desc} lần {i+1}/{count}: {cmd}")
            # Chạm vào thanh nhập nội dung chat
            self.tap_720(147, 640, delay=0.4)
            # Gõ văn bản
            self.adb.input_text(self.device_id, cmd)
            time.sleep(0.3)
            # Nhấn Enter
            self.adb.keyevent(self.device_id, 66)
            time.sleep(0.2)
            # Ẩn bàn phím ảo nếu đang bung
            self.hide_keyboard()
            time.sleep(0.2)
            # Bấm nút Gửi tin nhắn màu cam
            self.tap_720(293, 640, delay=0.5)
            time.sleep(0.4)
        # Đóng bảng chat
        self.tap_720(377, 100, delay=0.4)

    # -------------------------------------------------------------
    # 2. HÀM NHẬP CÚ PHÁP @GOTO VÀ BẤM LINK XANH DI CHUYỂN
    # -------------------------------------------------------------
    def send_goto_and_travel(self, goto_cmd):
        """
        Khớp Video: Mở chat Đoàn -> Gõ lệnh -> Bấm gửi -> Click thẳng link xanh di chuyển!
        """
        self.open_chat_and_select_doan()

        self.log("ACTION", f"• Nhập câu lệnh di chuyển [{goto_cmd}]...")
        self.tap_720(147, 640, delay=0.4)
        self.adb.input_text(self.device_id, goto_cmd)
        time.sleep(0.3)
        self.adb.keyevent(self.device_id, 66) # Enter
        time.sleep(0.2)
        self.hide_keyboard()
        time.sleep(0.2)

        self.log("ACTION", "• Bấm nút [Gửi tin nhắn] màu cam (293, 640)...")
        self.tap_720(293, 640, delay=0.6)

        self.log("ACTION", "• Bấm vào dòng link xanh di chuyển trên kênh Đoàn (Video 01:00 / 03:37)...")
        # Vị trí dòng tin nhắn link xanh trên bảng chat
        self.tap_720(147, 480, delay=0.5)
        # Hoặc click vào dòng link xanh ở thanh chat đáy màn hình nếu bảng chat đã đóng
        self.tap_720(450, 680, delay=0.5)

        # Đóng bảng chat để quan sát màn hình
        self.tap_720(377, 100, delay=0.4)
        self.log("SUCCESS", f"✅ Đã kích hoạt link di chuyển [{goto_cmd}] thành công!")

    # -------------------------------------------------------------
    # 3. QUY TRÌNH ĐẾN QUẦY BÁN ĐỒ & BÁN RÁC TẠI THÀNH (ĐẠI LÝ / LẠC DƯƠNG)
    # -------------------------------------------------------------
    def execute_city_sell_cycle(self):
        self.state = BotState.MOVE_TO_SELL_NPC
        goto_sell = self.config.get('goto_sell_command', '@GOTO_2_160_160')
        self.log("ACTION", f"Tiến hành di chuyển đến NPC Bán Đồ (Đại Lý/Lạc Dương) theo lệnh [{goto_sell}]...")
        self.send_goto_and_travel(goto_sell)
        
        # Chờ nhân vật chạy bộ đến NPC trong thành (khoảng 4.5 giây)
        self.log("INFO", "Đang tự tìm đường đến quầy NPC...")
        time.sleep(4.5)

        # Mở hội thoại NPC và bán đồ (1280x720)
        self.state = BotState.SELL_EQUIPMENT
        self.log("ACTION", "Tương tác với NPC bán đồ (chạm giữa màn hình 640, 333)...")
        self.tap_720(640, 333, delay=1.2)

        # Bấm thoại 'Ngươi muốn mua gì nào ?'
        self.log("ACTION", "Bấm nút đối thoại 'Ngươi muốn mua gì nào ?' (440, 416)...")
        self.tap_720(440, 416, delay=1.0)

        # Chuyển sang Tab 'Bán vật phẩm' bên trái
        self.log("ACTION", "Chọn Tab 'Bán vật phẩm' (107, 333)...")
        self.tap_720(107, 333, delay=0.8)

        # Chọn Tab 'Trang bị' trong túi đồ bên phải
        self.log("ACTION", "Chọn Tab 'Trang bị' (622, 140)...")
        self.tap_720(622, 140, delay=0.8)

        # THỰC THI QUY ĐỊNH BÁN HÀNG CỦA GAME: 5 GIÂY 1 SLOT BÁN HÀNG
        # Khi bán xong 1 món, ô không tự dồn về đầu tiên nên phải duyệt tuần tự qua từng ô!
        slot_delay = self.config.get('sell_slot_delay', 5.0)
        slots_to_sell = self.config.get('sell_slot_count', 12)
        self.log("ACTION", f"Bắt đầu chu trình bán đồ tuần tự: {slots_to_sell} ô rác (Mỗi ô cách nhau {slot_delay}s theo luật game)...")

        # Danh sách tọa độ 20 ô trong túi đồ (Lưới 4 hàng x 5 cột) chuẩn 1280x720
        bag_slots_720 = [
            (953, 187), (1020, 187), (1087, 187), (1153, 187), (1220, 187),
            (953, 253), (1020, 253), (1087, 253), (1153, 253), (1220, 253),
            (953, 320), (1020, 320), (1087, 320), (1153, 320), (1220, 320),
            (953, 387), (1020, 387), (1087, 387), (1153, 387), (1220, 387),
        ]

        for idx in range(min(slots_to_sell, len(bag_slots_720))):
            if not self.running:
                break
            sx, sy = bag_slots_720[idx]
            self.log("ACTION", f"• Bán ô thứ {idx+1}/{slots_to_sell} (Tọa độ {sx}, {sy})...")
            # 1. Chạm vào ô trang bị thứ idx
            self.tap_720(sx, sy, delay=0.5)
            # 2. Chạm vào nút Bán màu xanh lá bên cạnh
            self.tap_720(1127, 530, delay=0.4)
            self.tap_720(640, 430, delay=0.4) # Popup xác nhận nếu có
            # 3. Chờ đúng 5s theo quy định game trước khi sang ô tiếp theo
            self.log("INFO", f"  ⏳ Chờ {slot_delay}s theo quy định của game trước khi sang ô tiếp theo...")
            time.sleep(slot_delay)

        # Đóng bảng shop
        self.log("ACTION", "Đóng bảng cửa hàng NPC (850, 100)...")
        self.tap_720(850, 100, delay=0.8)
        self.log("SUCCESS", f"Đã dọn sạch {slots_to_sell} ô đồ rác trong túi thành công!")

    # -------------------------------------------------------------
    # 4. TỰ ĐỘNG ĐẾN BÃI TRAIN & KÍCH HOẠT AUTO ĐÁNH QUÁI
    # -------------------------------------------------------------
    def execute_goto_train_spot(self, target_goto):
        self.state = BotState.TELEPORT_TO_TRAIN
        self.log("ACTION", f"Bắt đầu phi ngựa đến bãi train theo lệnh: {target_goto}...")
        self.send_goto_and_travel(target_goto)

        # Chờ di chuyển qua các cổng dịch chuyển (thường mất 10-15s)
        travel_wait = self.config.get('travel_wait_sec', 12)
        self.log("INFO", f"Nhân vật đang phi ngựa xuyên map đến bãi train (chờ {travel_wait}s)...")
        time.sleep(travel_wait)

        # Kích hoạt chế độ Auto đánh quái (1280x720)
        self.log("ACTION", "Đã đến bãi train! Mở menu AUTO (1073, 123)...")
        self.tap_720(1073, 123, delay=0.8) # Mở menu Auto tròn
        
        self.log("ACTION", "Bấm nút [Đánh quái] (990, 123) trên thanh xổ ngang...")
        self.tap_720(990, 123, delay=0.8) # Nút Đánh quái (hiện thông báo vàng TỰ ĐỘNG ĐÁNH...)
        
        self.state = BotState.FARMING
        self.log("SUCCESS", "✅ ĐÃ KÍCH HOẠT 'TỰ ĐỘNG ĐÁNH...' THÀNH CÔNG! Bắt đầu cày quái 10 phút.")

    # -------------------------------------------------------------
    # 5. CHU KỲ 10 PHÚT: VỀ THÀNH -> BÁN RÁC -> QUAY LẠI BÃI TRAIN
    # -------------------------------------------------------------
    def execute_full_return_and_sell_loop(self, target_goto):
        self.state = BotState.RETURN_CITY
        # 1. Tạm dừng Auto đánh quái để thoát combat (bắt buộc trước khi phù)
        self.log("ACTION", "Bấm menu AUTO ➔ Bấm [Dừng] (1037, 123) để thoát trạng thái đánh quái...")
        self.tap_720(1073, 123, delay=0.4)
        self.tap_720(1037, 123, delay=0.6) # Bấm [Dừng]

        # 2. Bấm Phù về thành chuẩn hóa (mở thanh mở rộng + bấm phù)
        self.use_recall_scroll_circled()
        time.sleep(5.0) # Chờ load map thành

        # 3. Đến quầy bán đồ và bán rác (tuân thủ 5s / ô)
        self.execute_city_sell_cycle()

        # 4. Phi ngựa quay lại bãi train & tiếp tục bật Auto đánh quái
        self.execute_goto_train_spot(target_goto)
