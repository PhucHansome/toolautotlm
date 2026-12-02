"""P2 — chat @GOTO, đọc vị trí hiện tại và lưu bãi train.

Tách từ pc_bot.py — logic giữ nguyên.
"""
import re

from tlapp.bot.context import *  # noqa: F401,F403


class BotP2:
    def _pc_open_chat_for_spot(self):
        """PC: đóng popup cũ → mở popup chat → bấm máy bay.

        Máy bay tự điền @GOTO vị trí ĐANG ĐỨNG vào ô nhập; bước sau chỉ
        cần click vào ô nhập (game tự bôi đen toàn bộ text) rồi Ctrl+C
        ngầm để đọc ra clipboard.

        Popup chat phải bắt đầu ở trạng thái ĐÓNG, nếu không nút 3 chấm sẽ
        làm đổi bố cục và cả chuỗi click sau đó lệch hết.
        """
        tm = self.tm
        tm.ensure_chat_popup_closed(CLIENT_MODE, self.emu_id)
        steps = [(tm.click_chat_3_dots, 1.0),
                 (tm.click_chat_dropdown, 1.0),
                 (tm.click_chat_dropdown_detail_quandoan, 1.0),
                 (tm.click_chat_click_airplane, 1.2)]
        for fn, wait in steps:
            fn(CLIENT_MODE, self.emu_id)
            if not self._sleep(wait):
                return False
        return True

    def _run_phase_2(self, force_first_cycle=False):
        self.phase_changed.emit("PHASE_2")
        step = 0.7
        goto_text = self.config.get('goto_command') or '@GOTO_2_218_199'
        tm = self.tm
        try:
            if force_first_cycle or not has_train_spot(self.emu_id):
                if force_first_cycle:
                    self._log("🚀 P2 (resume) — máy bay → copy vị trí "
                              "hiện tại")
                else:
                    self._log("🚀 P2 chu kỳ 1 — máy bay → copy vị trí "
                              "hiện tại")
                self._user_step("Lưu bãi train + gửi @GOTO về Đại Lý")

                train_cmd = None
                plane_filled = False   # máy bay đã điền @GOTO vào ô nhập
                self._spot_in_city = False
                if CLIENT_MODE == 'PC_OFFICIAL':
                    # Chu kỳ 1: mở popup → bấm máy bay (tự điền @GOTO vị
                    # trí ĐANG ĐỨNG) → click ô nhập (game tự bôi đen) →
                    # Ctrl+C ngầm (hook Frida, KHÔNG cướp focus) → đọc
                    # clipboard → GỬI. Từ chu kỳ 2 trở đi dùng train_spot
                    # đã lưu, không bấm máy bay nữa.
                    if not self._pc_open_chat_for_spot():
                        return False
                    plane_filled = True
                    self._log("📋 Máy bay đã điền vị trí hiện tại — "
                              "copy từ ô chat", "ACTION")
                    # select_all_and_copy tự click ô chat ĐÚNG 1 lần (game
                    # bôi đen cả text). Click thêm lần 2 sẽ đặt con trỏ vào
                    # giữa chữ → mất vùng chọn → Ctrl+C copy rỗng.
                    value = tm.select_all_and_copy(self.emu_id, retries=2)
                    found = re.findall(
                        r'@[Gg][Oo][Tt][Oo]_\d+_\d+_\d+',
                        (value or '').strip())
                    if found:
                        # Máy bay có thể nối thêm vào ô nhập cũ →
                        # lấy lệnh CUỐI (mới nhất).
                        candidate = found[-1]
                        if TM.is_city_train_spot(candidate):
                            self._spot_in_city = True
                            self._log(
                                f"⚠️ Vị trí hiện tại là THÀNH "
                                f"'{candidate}' — không lưu bãi train",
                                "WARNING")
                        else:
                            train_cmd = candidate
                    else:
                        self._log(
                            "⚠️ Không đọc được @GOTO từ ô chat — bỏ qua, "
                            "chỉ gửi lệnh máy bay", "WARNING")
                else:
                    tm.click_chat_3_dots(CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False
                    tm.click_chat_dropdown(CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False
                    tm.click_chat_dropdown_detail_quandoan(
                        CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False
                    tm.click_chat_click_airplane(CLIENT_MODE, self.emu_id)
                    if not self._sleep(1.0):
                        return False
                    tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
                    if not self._sleep(2.0):
                        return False

                    self._log("📋 Đọc clipboard train_spot...")
                    value = tm.select_all_and_copy(self.emu_id)
                    if value:
                        found = re.findall(
                            r'@[Gg][Oo][Tt][Oo]_\d+_\d+_\d+', value.strip())
                        if found:
                            # Máy bay có thể nối thêm lệnh vào ô nhập cũ
                            # → lấy lệnh cuối cùng (mới nhất).
                            value = found[-1]
                            if TM.is_city_train_spot(value):
                                self._log(
                                    f"⚠️ Bỏ qua '{value}' — toạ độ trong "
                                    f"THÀNH, không lưu làm bãi train",
                                    "WARNING")
                            else:
                                train_cmd = value
                        else:
                            self._log(
                                f"⚠️ Sai cú pháp @GOTO ('{value[:60]}') — "
                                f"không lưu", "WARNING")

                if train_cmd:
                    set_train_spot(self.emu_id, train_cmd)
                    self._log(f"✅ Lưu train_spot='{train_cmd}'", "ACTION")
                    self._user_info(f"📍 Bãi train: {train_cmd}")
                else:
                    if self._spot_in_city:
                        self._force_sell_now = True
                    if plane_filled:
                        self._log(
                            "⚠️ Không lưu được bãi train — gửi lệnh máy "
                            "bay rồi về Đại Lý bán", "WARNING")
                    else:
                        self._log(
                            "⚠️ Không có bãi train hợp lệ (đang ở thành?) — "
                            "KHÔNG gửi lệnh bãi, chỉ về Đại Lý bán", "WARNING")

                # Máy bay: luôn bấm Gửi (copy lỗi vẫn gửi) để ô nhập trống,
                # tránh dính lệnh máy bay vào toạ độ Đại Lý ở bước sau.
                if plane_filled or train_cmd:
                    tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
                    if not self._sleep(step):
                        return False

                tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_INPUT_WAIT):
                    return False
                tm.paste_chat_text(goto_text, CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_PASTE_SETTLE):
                    return False
                tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
                tm.click_chat_click_close_popup_chat(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
                tm.click_chat_click_turnon_tab_quandoan(CLIENT_MODE, self.emu_id)
                self._log("✔ P2 chu kỳ 1 hoàn tất")
                return True

            saved = get_train_spot(self.emu_id)
            if saved:
                self._log(f"🚀 P2 — dùng train_spot='{saved}'")
            else:
                self._force_sell_now = True
                self._log("⚠️ Chưa có train_spot — bỏ lệnh bãi, chỉ về Đại Lý",
                          "WARNING")
            self._user_step("Đi đến bãi train + gửi @GOTO về Đại Lý")

            tm.click_chat_3_dots(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_dropdown(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_dropdown_detail_quandoan(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            if saved:
                tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_INPUT_WAIT):
                    return False
                tm.paste_chat_text(saved, CLIENT_MODE, self.emu_id)
                if not self._sleep(CHAT_PASTE_SETTLE):
                    return False
                tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
                if not self._sleep(step):
                    return False
            tm.click_chat_input_box(CLIENT_MODE, self.emu_id)
            if not self._sleep(CHAT_INPUT_WAIT):
                return False
            tm.paste_chat_text(goto_text, CLIENT_MODE, self.emu_id)
            if not self._sleep(CHAT_PASTE_SETTLE):
                return False
            tm.click_chat_click_send(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_click_close_popup_chat(CLIENT_MODE, self.emu_id)
            if not self._sleep(step):
                return False
            tm.click_chat_click_turnon_tab_quandoan(CLIENT_MODE, self.emu_id)
            self._log("✔ P2 hoàn tất")
            return True
        except Exception as e:
            self._log(f"❌ P2 lỗi: {e}", "ERROR")
            return True
