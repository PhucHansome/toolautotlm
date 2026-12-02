"""P4 — bán đồ và quay lại bãi.

Tách từ pc_bot.py — logic giữ nguyên.
"""
from tlapp.bot.context import *  # noqa: F401,F403


class BotP4:
    def _run_phase_3_and_4(self):
        if not self._acquire_turn():
            return
        try:
            if self._run_phase_3() is False:
                return
            if not self._sleep_or_hijack(2.0):
                return
            self._run_phase_4(
                healing_snapshot=bool(self.config.get('auto_healing', False)),
                confirm_npc=True)
        finally:
            self._release_turn()

    def _run_phase_4(self, healing_snapshot=False, sell_only=False,
                     confirm_npc=False):
        # ⭐ Đang ở Đại Lý (bán đồ + trị liệu) → tắt hẳn P5 lẫn P6.
        # P4 chỉ bật lại P5 khi rời Đại Lý (on_chat_target_found) và P6
        # khi đã tới bãi train (on_arrival_done).
        if self._scanner is not None:
            self._log("🔕 Tại Đại Lý — tắt quét P5/P6 (bật lại khi rời Đại Lý)")
            self._stop_scanner()
        self.phase_changed.emit("PHASE_4")
        self._log("🚀 P4 — bán đồ" + ("" if sell_only
                                      else " + về bãi train"))
        self.user_log.emit(time.strftime("%H:%M:%S"),
                           "💰 Bán đồ tại Đại Lý", True)

        def _on_money(delta):
            self.money_earned.emit(self.emu_id, int(delta))
            self.money_deltas.append(int(delta))
            self._log(
                f"💰 Bán đồ: +{TM.format_money(delta)}", "ACTION")
            self._user_info(
                f"💰 Bán đồ hoàn tất: +{TM.format_money(delta)}")

        def _start_p5():
            # Bấm link xong: P6 chạy ngay, P5 bật sau 10 s khởi động.
            self._arm_p5_after_link()

        def _stop_p5():
            self._p5_arrived()

        n_acc = self.config.get('running_acc_count', 1)
        poll = 2.0 if n_acc <= 4 else (3.0 if n_acc <= 7 else 4.0)
        result = None
        try:
            result = self.tm.wait_and_click_phase_4(
                client_mode=CLIENT_MODE, emu_id=self.emu_id,
                event_pump=self._pump_pause,
                on_chat_target_found=_start_p5,
                on_arrival_done=_stop_p5,
                on_money_read=_on_money,
                arrival_poll_interval=poll,
                # KHÔNG truyền on_p4_release: lượt bán chỉ được nhả khi acc
                # này đã chạy về tới bãi train (arrival xong), acc sau mới
                # được vào bán — tránh 2 acc cùng bán/xếp chồng.
                auto_healing=healing_snapshot,
                # Trưởng Dồn vàng khoá: bán xong đứng tại Đại Lý (không chạy
                # về bãi ở bước này) rồi đi nhận phụ; trị liệu do
                # `_pool_sub_heal`.
                sell_only=sell_only,
                # PC: luồng không đi qua P4-short (P6 hồi sinh / bán ép /
                # bán tay) phải xác nhận sát NPC trước khi bấm bán.
                confirm_npc=confirm_npc)
        except Exception as e:
            self._log(f"❌ P4 lỗi: {e}", "ERROR")
        finally:
            if self._scanner is not None:
                self._stop_scanner()

        if result is None:
            return True
        wallet_now = result.get('gold_after')
        if wallet_now is None and result.get('gold_before_reliable'):
            wallet_now = result.get('gold_before')
        if wallet_now is not None:
            self.last_known_gold = int(wallet_now)
            self.gold_update.emit(self.emu_id, self.last_known_gold)
        status = result.get('status', 'UNKNOWN')
        if status == 'STOPPED':
            return False
        if status == 'HIJACKED':
            # P6 (Trọng Thương) cắt ngang lúc bán: nhả lượt để _handle_hijack
            # xin lại lock, hồi sinh xong sẽ tự chạy lại P4 sell + heal.
            self._log("⚡ P4 bị hijack — hồi sinh rồi bán lại", "WARNING")
            release_p4_turn(self.emu_id)
            h = self._handle_hijack()
            return h is not False
        if status == 'NO_TRAIN_SPOT':
            self._log("⛔ Không xác định được bãi train (link chat trỏ về "
                      "thành hoặc không chạy về được) — dừng để không cày "
                      "trong thành", "ERROR")
            self._user_info("⛔ Dừng: hãy đưa nhân vật ra bãi train rồi bấm ▶")
            return False
        if status == 'GATE_NOT_REACHED':
            self._log("⛔ Phó Bản: chưa xác nhận đúng NPC cổng (toạ độ + "
                      "icon '...') — không bấm mù, dừng chu kỳ", "ERROR")
            self._user_info("⛔ Dừng: nhân vật chưa tới cổng Phó Bản — "
                            "kiểm tra rồi bấm ▶")
            return False
        if status in ('SELL_OPEN_FAIL', 'SELL_FAILED'):
            # Không bán được (bảng không mở / không sát NPC / vòng bán kẹt):
            # P4 đã (trị liệu rồi) về bãi — chu kì sau bán lại.
            self._log(
                f"⚠️ Bỏ lượt bán ({result.get('stop_reason') or status})"
                + (" — trưởng đứng Đại Lý chờ phụ" if sell_only
                   else " — đã về bãi, chu kì sau bán lại"), "WARNING")
            self._user_info("⚠️ Không bán được lượt này — sẽ bán lại chu kì sau")
            return True
        if status == 'FAILED':
            self._log(f"❌ P4 thất bại: {result.get('reason')}", "ERROR")
        else:
            self._log(f"✔ P4 hoàn tất ({status})")
        return True
