"""Đếm ngược chu kì train.

Tách từ pc_bot.py — logic giữ nguyên.
"""
from tlapp.bot.context import *  # noqa: F401,F403
from tlapp.bot.p_pool import POOL_ROUND_WAIT_S, POOL_SUB_STAGGER_S
from tlapp.state.runtime import get_pool_round, set_pool_round


class BotCountdown:
    def _pool_round_plan(self):
        """Mode "trưởng cùng train": phụ neo chu kì vào mốc T0 của trưởng.

        Trả `(total, start_elapsed)` khi đếm theo mốc chung; None khi phải
        đếm chu kì riêng (không phải phụ / chưa bật mode 2 / trưởng chưa
        ghi mốc sau 30 s / mốc đã cũ / đã dùng mốc này 1 lần).

        Mỗi mốc T0 chỉ dùng đúng 1 chu kì cho mỗi phụ: giao dịch xong về
        bãi thì `_count_anchor_at` lo phần còn lại, không đọc lại T0 cũ
        (tránh đếm 0 s rồi xin lượt liên tục).
        """
        if not self._pool_sub_mode():
            return None
        if not bool(self.config.get('pool_train_with_leader')):
            return None
        try:
            index = int(self.config.get('pool_index') or 0)
        except Exception:
            index = 0
        rnd = get_pool_round()
        if rnd is None:
            deadline = time.time() + POOL_ROUND_WAIT_S
            self._log(f"⏳ Chờ mốc chu kì chung từ trưởng "
                      f"(tối đa {POOL_ROUND_WAIT_S:.0f} s)")
            self._user_info("⏳ Chờ mốc chu kì chung của nhóm trưởng")
            while rnd is None and time.time() < deadline:
                if not self._sleep(0.5):
                    return None
                rnd = get_pool_round()
        if rnd is None:
            self._log("⚠️ Trưởng chưa ghi mốc chu kì — đếm chu kì riêng",
                      "WARNING")
            return None
        try:
            total = int(rnd.get('total') or 0)
            t0 = float(rnd.get('t0') or 0.0)
        except Exception:
            return None
        if total <= 0 or t0 <= 0:
            return None
        if self._pool_round_used_t0 == t0:
            return None
        start_at = t0 + POOL_SUB_STAGGER_S * (index + 1)
        now = time.time()
        if now < start_at:
            wait = start_at - now
            self._log(f"⏳ Chờ mốc chu kì chung ({wait:.0f} s, "
                      f"phụ #{index + 1})", "ACTION")
            while time.time() < start_at:
                if not self._sleep(min(2.0, start_at - time.time())):
                    return None
        elapsed = int(max(0.0, time.time() - start_at))
        if elapsed >= total:
            self._log("⚠️ Mốc chu kì chung đã quá hạn — đếm chu kì riêng",
                      "WARNING")
            return None
        self._pool_round_used_t0 = t0
        self._log(f"🔗 Chu kì chung: còn {total - elapsed}s "
                  f"(tổng {total}s, phụ #{index + 1})", "ACTION")
        return total, elapsed

    def _countdown_after_arrival(self):
        """Chu kì mới tính từ lúc VỀ BÃI nếu có mốc chờ (chốt 28/11).

        P6 (Trọng Thương) đặt `_count_anchor_at` ngay khi xác nhận đã về
        bãi train → chu kì kế tiếp chỉ đếm phần cày thực tế, không cộng
        thời gian trị liệu/đi đường trước đó. Mốc quá cũ (>10 phút, vd.
        luồng chen ngang) thì bỏ để không kết thúc chu kì ngay.
        """
        anchor = self._count_anchor_at
        self._count_anchor_at = 0
        if anchor:
            elapsed = int(max(0.0, time.time() - anchor))
            if elapsed <= 600:
                self._log(f"⏱️ Chu kì mới tính từ lúc về bãi "
                          f"({elapsed}s trước)", "ACTION")
                return self._countdown(start_elapsed=elapsed)
            self._log(f"⚠️ Mốc về bãi đã cũ ({elapsed}s) — bỏ, đếm chu kì "
                      "mới như thường", "WARNING")
        plan = self._pool_round_plan()
        if plan is not None:
            return self._countdown(start_elapsed=plan[1],
                                   total_override=plan[0])
        return self._countdown()

    def _countdown(self, start_elapsed=0, total_override=None):
        resuming = False
        if start_elapsed == 0 and self._saved_elapsed > 0:
            start_elapsed = self._saved_elapsed
            resuming = True
            self._log(f"⏱️ Tiếp tục countdown từ {start_elapsed}s")
        self._saved_elapsed = 0

        try:
            cycle_min = int(self.config.get('cycle_minutes',
                                            DEFAULT_CYCLE_MINUTES))
        except Exception:
            cycle_min = DEFAULT_CYCLE_MINUTES
        cycle_min = max(MIN_CYCLE_MINUTES, min(MAX_CYCLE_MINUTES, cycle_min))

        if total_override:
            # Phụ mode "cùng train": tổng do trưởng ghi ở T0, chỉ cày nốt
            # phần còn lại (không random, không ghi đè mốc chung).
            total = int(total_override)
            self._cycle_total = total
            left = max(0, total - start_elapsed)
            self._log(f"🔗 Cày nốt {left}s theo chu kì chung của nhóm "
                      f"(tổng {total}s)", "ACTION")
            self.user_log.emit(time.strftime("%H:%M:%S"),
                               f"🔗 Cày nốt {self._fmt(left)}", True)
        elif resuming and self._cycle_total > 0:
            # Resume: giữ đúng tổng của chu kì đang dở → chỉ cày nốt phần
            # còn lại. KHÔNG random lại tổng.
            total = self._cycle_total
            left = max(0, total - start_elapsed)
            self._log(f"▶ Cày nốt {left}s (giữ tổng chu kì {total}s)",
                      "ACTION")
            self.user_log.emit(time.strftime("%H:%M:%S"),
                               f"▶ Cày nốt {self._fmt(left)}", True)
        else:
            try:
                from config import CYCLE_JITTER_ENABLED, CYCLE_JITTER_PCT
                if CYCLE_JITTER_ENABLED:
                    import random
                    jitter = cycle_min * CYCLE_JITTER_PCT
                    actual = random.uniform(cycle_min - jitter,
                                            cycle_min + jitter)
                    total = int(actual * 60)
                    self._log(f"🎲 Random cycle: {cycle_min}p → {actual:.1f}p")
                else:
                    total = cycle_min * 60
            except Exception:
                total = cycle_min * 60

            self._cycle_total = total
            self._log(f"⏱️ Cày {cycle_min} phút rồi về bán đồ")
            self.user_log.emit(time.strftime("%H:%M:%S"),
                               f"⏳ Bắt đầu cày {cycle_min} phút", True)
        start = time.time() - start_elapsed
        if (total_override is None and not resuming
                and self._pool_leader_wait()
                and self._pool_leader_train_mode()):
            # Mode 2: trưởng mở chu kì mới → phụ đếm theo mốc này.
            set_pool_round(total, t0=start)
            self._log(f"🔗 Ghi mốc chu kì chung cho phụ (tổng {total}s)",
                      "ACTION")
        self.train_state.emit(self.emu_id, True)
        self.countdown.emit(self.emu_id, self._fmt(total - start_elapsed),
                            self._fmt(total))

        last_team_check = time.time()
        first_team_check = True

        while time.time() - start < total:
            if self._should_stop():
                self.train_state.emit(self.emu_id, False)
                return False
            if is_hijacked(self.emu_id):
                self.train_state.emit(self.emu_id, False)
                raise _HijackNow()

            if self.is_paused:
                self._saved_elapsed = int(time.time() - start)
                time.sleep(0.5)
                start += 0.5
                continue

            if self.force_sell:
                self.force_sell = False
                self._log("🛒 Yêu cầu về bán đồ (3-2-1)", "WARNING")
                for i in (3, 2, 1):
                    if self._should_stop():
                        self.train_state.emit(self.emu_id, False)
                        return False
                    self.countdown.emit(self.emu_id, str(i), self._fmt(total))
                    time.sleep(1.0)
                self.train_state.emit(self.emu_id, False)
                return "SELL"

            # Đọc lại mỗi vòng → tick/bỏ tick Tổ đội có hiệu lực ngay
            if bool(self.config.get('auto_invite_team', False)):
                interval = 20.0 if first_team_check else 60.0
                if time.time() - last_team_check >= interval:
                    last_team_check = time.time()
                    first_team_check = False
                    remaining = total - (time.time() - start)
                    if remaining > 75.0:
                        self._check_team()
                        start += 2.0

            if self._resume_after_pause:
                self._resume_after_pause = False
                self._saved_elapsed = int(time.time() - start)
                self.train_state.emit(self.emu_id, False)
                return "RESUME"

            elapsed = time.time() - start
            self.countdown.emit(self.emu_id,
                                self._fmt(total - elapsed), self._fmt(total))
            time.sleep(1.0)

        self._cycle_total = 0
        self._saved_elapsed = 0
        self.countdown.emit(self.emu_id, "00:00", self._fmt(total))
        self.train_state.emit(self.emu_id, False)
        return True
