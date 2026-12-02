"""P1 — tạo quân đoàn.

Tách từ pc_bot.py — logic giữ nguyên.
"""
from tlapp.bot.context import *  # noqa: F401,F403


class BotP1:
    def _run_phase_1(self):
        self.phase_changed.emit("PHASE_1")
        self._log("🚀 P1 — Đội Ngũ → Quân Đoàn → [Xác nhận nếu chưa có] → [X]")
        self._user_step("Tạo Quân Đoàn")
        frame = self._capture()
        if frame is None:
            self._log("⚠️ Không chụp được màn hình — bỏ qua P1", "WARNING")
            return True
        step = 0.7
        try:
            panel_open = self.tm.is_quan_doan_panel_open(frame)
            if panel_open is False:
                self._user_step("Mở rộng panel trái")
                self._log("📂 Panel trái đang thu gọn — bấm nút mở rộng",
                          "ACTION")
                self.tm.click_panel_expand(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
                new_frame = self._capture()
                if new_frame is not None:
                    frame = new_frame
                if self.tm.is_quan_doan_panel_open(frame) is False:
                    self._log("⚠️ Bấm mở rộng nhưng panel vẫn thu gọn",
                              "WARNING")
            elif panel_open is None:
                self._log("⚠️ Không nhận diện được panel trái đang mở hay "
                          "thu gọn — giữ nguyên", "WARNING")
            cur = self.tm.detect_active_tab(frame)
            if cur != 'DOI_NGU':
                self.tm.click_tab_doi_ngu(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
            else:
                self._log("✅ Đã ở tab Đội Ngũ")
            if not self._sleep(step):
                return False
            ui_frame = self._capture()
            ui, diamond_ok = {}, None
            ui_tab, ui_panel = 'UNKNOWN', None
            if ui_frame is not None:
                ui = self.tm.measure_diamond_button(ui_frame)
                ui_tab = self.tm.detect_active_tab(ui_frame)
                ui_panel = self.tm.is_quan_doan_panel_open(ui_frame)
                diamond_ok = self.tm.is_diamond_visible(ui_frame)
            would_click = (ui_panel is not False and ui_tab == 'DOI_NGU'
                           and diamond_ok is True)
            self._log(
                f"🔎 UI trước kim cương (log-only): panel={ui_panel} "
                f"tab={ui_tab} vàng={ui.get('gold', 0):.2f} "
                f"đen={ui.get('dark', 0):.2f} kim_cương={diamond_ok} "
                f"→ sẽ {'BẤM' if would_click else 'CHẶN'}")
            self.tm.click_diamond_quan_doan(CLIENT_MODE, self.emu_id, frame)
            if not self._sleep(step):
                return False
            army_state = 'UNKNOWN'
            red_streak = 0
            for _ in range(5):
                new_frame = self._capture()
                if new_frame is not None:
                    m = self.tm.measure_army_screen(new_frame)
                    army_state = self.tm.detect_army_screen_state(new_frame)
                    self._log(
                        f"🔎 Quân Đoàn: đỏ={m.get('red', 0):.2f} "
                        f"be={m.get('beige', 0):.2f} → {army_state}")
                if army_state == 'CASE_2_DIRECT':
                    break
                if army_state == 'CASE_1_POPUP':
                    red_streak += 1
                    if red_streak >= 2:
                        break
                else:
                    red_streak = 0
                if not self._sleep(0.5):
                    return False
            window_seen = army_state == 'CASE_2_DIRECT'
            if army_state == 'CASE_1_POPUP' and red_streak >= 2:
                self._log("📜 Chưa có quân đoàn — bấm Xác nhận tạo mới",
                          "ACTION")
                self.tm.click_xac_nhan_chu_nhan(CLIENT_MODE, self.emu_id)
                if not self._sleep(0.6):
                    return False
            elif army_state == 'CASE_2_DIRECT':
                self._log("🏰 Đã có quân đoàn — cửa sổ mở thẳng")
            elif army_state == 'CASE_1_POPUP':
                self._log("⚠️ Đỏ chỉ xuất hiện 1 lần — không đủ chắc chắn, "
                          "không bấm Xác nhận", "WARNING")
            else:
                self._log("⚠️ Không nhận diện được trạng thái quân đoàn — "
                          "không bấm Xác nhận", "WARNING")
            if not window_seen:
                for _ in range(4):
                    new_frame = self._capture()
                    if new_frame is not None:
                        m = self.tm.measure_army_screen(new_frame)
                        self._log(
                            f"🔎 Chờ cửa sổ mở: be={m.get('beige', 0):.2f}")
                        if m.get('beige', 0.0) >= 0.60:
                            window_seen = True
                            break
                    if not self._sleep(0.4):
                        return False
            if window_seen:
                self.tm.click_close_x_quan_doan(CLIENT_MODE, self.emu_id)
                self._log("✔ P1 hoàn tất")
            else:
                self._log("⚠️ Chưa thấy cửa sổ Quân Đoàn mở — bỏ qua bấm X "
                          "để tránh click xuống đất", "WARNING")
            return True
        except Exception as e:
            self._log(f"❌ P1 lỗi: {e}", "ERROR")
            return True
