"""Vòng đời PCAutoThread: tín hiệu, sleep/pause/hijack, điều khiển.

Tách từ pc_bot.py — logic giữ nguyên.
"""
from tlapp.bot.context import *  # noqa: F401,F403

from tlapp.state.runtime import clear_pool_round
from tlapp.threads.scanner import PCScannerThread

from pc_controller import char_name_from_hwnd


# Bấm link chat xong nhân vật cần 10 s khởi động (lấy đà / bắt đầu chạy)
# rồi mới bật P5 — P6 bật ngay từ cú click để không mù Trọng Thương khi
# di chuyển (chốt 26/11, áp dụng cho mọi acc).
P5_LINK_STARTUP_S = 10.0

# Hộp thoại Thiết lập auto vừa hiện còn trượt mở; bấm tab/Lưu ngay lập tức
# bị nuốt (live o0NVT0o 29/11 15:48: bấm Lưu sát lúc hộp thoại hiện →
# không đóng, các bước sau mất thanh auto). Chờ 1 s cho hộp thoại đứng yên
# rồi mới bấm bên trong (user chốt: popup cần 1–3 s mới thao tác được).
AUTO_DIALOG_SETTLE_S = 1.0


def _scaled_px(frame, base_x, base_y):
    h, w = frame.shape[:2]
    return (min(w - 1, int(base_x * w / 1280.0)),
            min(h - 1, int(base_y * h / 720.0)))


def _auto_dialog_open(frame):
    """Hộp thoại Thiết lập auto phủ nền beige ở giữa màn hình."""
    if frame is None:
        return False
    x, y = _scaled_px(frame, 640, 300)
    b, g, r = (int(v) for v in frame[y, x][:3])
    return b > 200 and g > 200 and r > 200


def _pickup_is_checked(frame):
    """Ô 'Nhặt vật phẩm' đang bật = có dấu tick xanh ở giữa ô."""
    if frame is None:
        return False
    x0, y0 = _scaled_px(frame, 202, 165)
    x1, y1 = _scaled_px(frame, 224, 187)
    box = frame[y0:y1 + 1, x0:x1 + 1]
    if box.size == 0:
        return False
    b = box[:, :, 0].astype(int)
    g = box[:, :, 1].astype(int)
    r = box[:, :, 2].astype(int)
    return float(((g > 110) & (g > r + 40) & (g > b + 30)).mean()) > 0.08


class BotCore:
    def __init__(self, hwnd, config, mode="full", parent=None):
        super().__init__(parent)
        self.hwnd = hwnd
        self.emu_id = emu_id_for_hwnd(hwnd)
        self.config = dict(config or {})
        self.mode = mode
        self.adapter = PCCaptureAdapter(hwnd)
        self.tm = TeamManager(adb_ctrl=self.adapter, hwnd=hwnd)
        self.is_running = True
        self.is_paused = False
        self.force_sell = False
        self.resume_pending = False
        self.force_restart = False
        self.money_deltas = []
        self.last_known_gold = None
        self._saved_elapsed = 0
        # Tổng chu kì đang cày (giữ nguyên khi pause/resume → cày nốt phần
        # còn lại thay vì random lại tổng).
        self._cycle_total = 0
        # Mốc "về tới bãi" sau P6 (Trọng Thương) → chu kì mới đếm từ lúc
        # tới nơi thay vì từ lúc trị liệu/đi đường xong.
        self._count_anchor_at = 0
        # Trưởng đang rảnh chờ phụ xin lượt (UI đọc để 💰 không tự bán).
        self.pool_waiting = False
        # Trưởng đang đứng ĐIỂM GIAO DỊCH (đã bật cờ `pool_leader_ready`).
        self._pool_at_wait = False
        # Mode 2 (trưởng cùng train): T0 đã dùng cho chu kì đồng bộ gần
        # nhất — cùng một mốc chỉ neo 1 chu kì, tránh hết chu kì liên tục.
        self._pool_round_used_t0 = None
        self._skip_next_p2 = False
        self._force_sell_now = False
        self._step_count = 0
        self._scanner = None
        self._scanner_lock = threading.Lock()
        self._p5_arm_token = 0
        self._last_frame = None
        self._resume_after_pause = False

    def _log(self, msg, level="INFO"):
        logging.log(getattr(logging, level, logging.INFO), msg)
        self.log.emit(time.strftime("%H:%M:%S"), level, msg)

    def _user_info(self, msg):
        self.user_log.emit(time.strftime("%H:%M:%S"), msg, False)

    def _user_step(self, msg, detail=""):
        self._step_count += 1
        text = f"🔄 Bước {self._step_count}: {msg}"
        if detail:
            text += f" → {detail}"
        self.user_log.emit(time.strftime("%H:%M:%S"), text, True)

    @staticmethod
    def _fmt(sec):
        sec = int(max(0, sec))
        return f"{sec // 60:02d}:{sec % 60:02d}"

    def _capture(self):
        frame = self.adapter.screencap(self.emu_id)
        if frame is not None:
            self._last_frame = frame
        return frame

    def _should_stop(self):
        return (not self.is_running) or is_global_stop(self.emu_id)

    def _pump_pause(self):
        return self.is_paused

    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self._should_stop():
                return False
            if is_hijacked(self.emu_id):
                raise _HijackNow()
            if self.is_paused:
                pause_start = time.time()
                while self.is_paused:
                    if self._should_stop():
                        return False
                    time.sleep(0.3)
                end += time.time() - pause_start
            time.sleep(0.1)
        return True

    def _sleep_or_hijack(self, seconds):
        try:
            return True if self._sleep(seconds) else False
        except _HijackNow:
            h = self._handle_hijack()
            if h is False:
                return False
            return "SKIP"

    def stop(self):
        self.is_running = False
        TM.set_global_stop(True, self.emu_id)
        self._stop_scanner()

    def pause(self):
        # Giống bản LD: tạm dừng → tắt scanner để nhường quyền thao tác tay
        self.is_paused = True
        self._stop_scanner()

    def resume(self):
        self._resume_after_pause = True
        self.is_paused = False
        # Giống bản LD: chạy lại → bật P6 để tiếp tục canh Trọng Thương.
        # Trưởng không-train đứng Đại Lý → không cần quét P5/P6.
        if not self._pool_leader_wait() or self._pool_leader_train_mode():
            self._start_scanner(p5=False, p6=True)

    def sell_now(self):
        self.force_sell = True
        self.is_paused = False

    def _start_scanner(self, p5=True, p6=True):
        # Gọi được từ cả luồng bot lẫn GUI (pause/resume) → cần khoá
        with self._scanner_lock:
            if self._scanner is not None:
                self._scanner.scan_p5 = p5
                self._scanner.scan_p6 = p6
                return
            n_acc = self.config.get('running_acc_count', 1)
            interval = 4.0 if n_acc <= 5 else (6.0 if n_acc < 8 else 8.0)
            # ⭐ Scanner mới = chưa ai nhận xử lý → xoá cờ hijack/p6 cũ,
            # tránh trường hợp cờ kẹt khiến lần phát hiện sau bị bỏ qua.
            clear_hijack(self.emu_id)
            clear_p6_detected(self.emu_id)
            self._scanner = PCScannerThread(self.adapter, self.emu_id,
                                            loop_interval=interval,
                                            scan_p5=p5, scan_p6=p6,
                                            hwnd=self.hwnd)
            self._scanner.log.connect(
                lambda t, lv, m: self.log.emit(t, lv, f"[P56] {m}"))
            self._scanner.start()

    def _stop_scanner(self):
        with self._scanner_lock:
            self._p5_arm_token += 1     # huỷ hẹn bật P5 sau 10 s
            if self._scanner is not None:
                self._scanner.stop()
                if not self._scanner.wait(1500):
                    self._scanner.terminate()
                    self._scanner.wait(500)
                self._scanner = None

    def _arm_p5_after_link(self):
        """Vừa bấm link chat: P6 bật ngay, P5 hẹn bật sau 10 s khởi động.

        P5 đang bật sẵn (đang phủ đoạn di chuyển) thì giữ nguyên, không hạ
        xuống rồi bật lại.
        """
        with self._scanner_lock:
            scanner = self._scanner
            if scanner is not None and scanner.scan_p5:
                return
            self._p5_arm_token += 1
            token = self._p5_arm_token
        self._start_scanner(p5=False, p6=True)
        timer = threading.Timer(P5_LINK_STARTUP_S, self._p5_arm_fire,
                                args=(token,))
        timer.daemon = True
        timer.start()

    def _p5_arm_fire(self, token):
        with self._scanner_lock:
            if token != self._p5_arm_token or self._scanner is None:
                return
            self._scanner.scan_p5 = True
            self._scanner.scan_p6 = True
        self._log(f"🔔 Đã khởi động {P5_LINK_STARTUP_S:.0f}s — bật quét "
                  "P5 (Chú ý)", "INFO")

    def _p5_arrived(self):
        """Tới nơi: huỷ hẹn P5 (nếu chưa bật), chỉ chạy P6."""
        with self._scanner_lock:
            self._p5_arm_token += 1
        self._start_scanner(p5=False, p6=True)

    def run(self):
        set_current_emu(self.emu_id)
        reset_global_stop(self.emu_id)
        # ⭐ Xoá cờ sót từ lần chạy trước: nếu luồng cũ chết giữa P6 thì
        # p6_detected/hijack vẫn bật → scanner thấy popup mà không re-arm,
        # _tap_at_720p cũng bỏ qua click → nhân vật chết không hồi sinh.
        clear_hijack(self.emu_id)
        clear_p6_detected(self.emu_id)
        self._count_anchor_at = 0
        if self.mode == self.MODE_FULL:
            # Play mới = bắt đầu lại từ vị trí hiện tại: xoá bãi train của
            # lần chạy trước, P2 chu kỳ 1 sẽ đọc lại HUD (tránh paste lại
            # @GOTO cũ, kể cả toạ độ thành đã lỡ lưu).
            TM.clear_train_spot(self.emu_id)
            if self._pool_leader_wait():
                # Trưởng Play mới → mốc chu kì chung cũ không còn đúng.
                clear_pool_round()
        self.is_running = True
        self.request_activate.emit(self.emu_id)
        ctrl = controller_for_hwnd(self.hwnd)
        ctrl.allow_screen_fallback = False

        self._log(f"▶ BẮT ĐẦU [{self.mode}] — {self.emu_id} "
                  f"(hwnd=0x{self.hwnd:X}, 1280x720 tuyệt đối)", "ACTION")

        try:
            # Đọc tên nhân vật + vàng ban đầu
            frame = self._capture()
            if frame is not None:
                self._read_char_info(frame)

            # ⭐ Giống bản LD: P6 bật suốt chuỗi (train + P2), P5 chỉ bật
            # lúc di chuyển (callback trong P4) — xem _run_classic_mode.
            # Trưởng không-train đứng Đại Lý → không cần quét P5/P6.
            if not self._pool_leader_wait() or self._pool_leader_train_mode():
                self._start_scanner(p5=False, p6=True)
            else:
                self._log("👑 Trưởng không train — không bật quét P5/P6",
                          "INFO")

            if self.mode == self.MODE_P1:
                self._run_phase_1()
            elif self.mode == self.MODE_P2:
                self._run_phase_2()
            elif self.mode == self.MODE_TRAIN:
                while not self._should_stop():
                    try:
                        self._turn_on_auto()
                        self._countdown_after_arrival()
                        break
                    except _HijackNow:
                        if self._should_stop():
                            break
                        if self._handle_hijack() is False:
                            break
                        self._log("⚡ Hồi sinh xong — bật lại auto train")
                        self._start_scanner(p5=False, p6=True)
            elif self.mode == self.MODE_SELL:
                self._run_phase_3_and_4()
            elif self._pool_leader_wait():
                # Dồn vàng khoá: trưởng đứng ĐIỂM GIAO DỊCH trong Đại Lý
                # nhận đồ từ phụ; mode "cùng train" thì trưởng cày chu kì
                # riêng, cuối chu kì mới ra điểm chờ nhận phụ.
                if self._pool_leader_train_mode():
                    self._run_leader_train_mode()
                else:
                    self._run_leader_wait_mode()
            else:
                self._run_classic_mode()
        except _HijackNow:
            # Hijack lọt ra tới đây (mode không tự xử lý) → vẫn phải hồi sinh
            if not self._should_stop():
                self._log("⚡ Trọng Thương chen ngang — hồi sinh", "WARNING")
                try:
                    self._handle_hijack()
                except _HijackNow:
                    pass
                except Exception as e:
                    self._log(f"❌ Lỗi xử lý P6: {e}", "ERROR")
        except Exception as e:
            logging.exception("Lỗi luồng auto PC")
            self._log(f"❌ Lỗi luồng auto: {e}", "ERROR")
        finally:
            try:
                self._stop_scanner()
            except Exception:
                pass
            reset_global_stop(self.emu_id)
            self.train_state.emit(self.emu_id, False)
            self._emit_money_summary()
            self._log("⏹ Kết thúc luồng auto", "WARNING")
            self.finished_ok.emit(self.emu_id)

    def _read_char_info(self, frame=None):
        if frame is None:
            frame = self._last_frame
        if frame is None:
            return
        info = {}
        try:
            name = char_name_from_hwnd(self.hwnd)
            if name:
                info['name'] = name
        except Exception as e:
            logging.debug(f"[CharInfo] đọc tên lỗi: {e}")
        try:
            gold = self.tm.read_money(frame_bgr=frame)
            if gold is not None:
                info['gold'] = int(gold)
                self.last_known_gold = int(gold)
                self.gold_update.emit(self.emu_id, int(gold))
        except Exception as e:
            logging.debug(f"[CharInfo] đọc vàng lỗi: {e}")
        if info:
            self.char_info.emit(self.emu_id, info)

    def _emit_money_summary(self):
        total = sum(self.money_deltas)
        self.money_sum.emit(self.emu_id, total, len(self.money_deltas),
                            list(self.money_deltas))

    def _run_classic_mode(self):
        self._log("▶ CHUỖI AUTO VÔ HẠN — MODE TẠI BÃI")
        first_cycle = True
        loop = 0
        while not self._should_stop():
            loop += 1
            self._step_count = 0
            self._log(f"🔁 ===== VÒNG LẶP #{loop} =====", "ACTION")
            self._user_info(f"🔁 ═══ Bắt đầu chu kỳ #{loop} ═══")
            # ⭐ Giống bản LD: đầu chu kỳ bật P6 (train + P2 về Đại Lý)
            self._start_scanner(p5=False, p6=True)

            try:
                if first_cycle:
                    self._user_step("Tạo Quân Đoàn")
                    if self._run_phase_1() is False:
                        break
                    self._user_step("Gửi @GOTO + lưu bãi train")
                    if self._run_phase_2() is False:
                        break
                    if not self._force_sell_now:
                        if not self._turn_on_auto():
                            break
                    first_cycle = False
                else:
                    if not self._turn_on_auto():
                        break
                    if self.force_restart:
                        self.force_restart = False
                        self._log("🔄 Chạy lại P1 để đồng bộ trạng thái",
                                  "ACTION")
                        if self._run_phase_1() is False:
                            break
                    if self._skip_next_p2:
                        self._skip_next_p2 = False
                        self._log("⏭️ Skip P2 (vừa chạy lúc resume)")
                    else:
                        self._user_step("Gửi @GOTO về Đại Lý")
                        if self._run_phase_2() is False:
                            break

                if self._pool_sub_mode() and self._force_sell_now:
                    # Phụ Dồn vàng khoá đứng ở bãi mới giao dịch được —
                    # không có bãi train thì không đi bán, không dọn đồ ở
                    # Đại Lý. Dừng luồng + báo user đưa nhân vật ra bãi.
                    self._force_sell_now = False
                    self._log("⛔ Phụ chưa có bãi train — không giao dịch "
                              "được; dừng luồng", "ERROR")
                    self._user_info("⛔ Phụ chưa có bãi train — đưa nhân vật "
                                    "ra bãi rồi ▶")
                    break

                if self._force_sell_now:
                    if self._force_sell_cycle():
                        break
                    continue

                r = self._countdown_after_arrival()
                if r is False:
                    break
                if r == "SKIP":
                    if not self._sleep_or_hijack(2.0):
                        break
                    continue
                if r == "RESUME":
                    if self._pool_sub_mode():
                        # Câu 2 (2026-11-25): nhóm Dồn vàng khoá resume khi
                        # đang cày = CÀY NỐT thời gian còn lại. Bãi train đã
                        # lưu nên không lấy bãi mới; P2 chỉ đăng lại link
                        # chat (các bước về bãi tự đăng lại trước khi click).
                        self._skip_next_p2 = True
                        self._log("▶ RESUME — cày nốt thời gian còn lại",
                                  "ACTION")
                        self._user_info(
                            "▶ Chạy lại — cày nốt thời gian còn lại")
                        continue
                    # Resume = chọn bãi train MỚI → P2 phải chạy kiểu chu kỳ 1
                    # (đọc HUD + lưu train_spot mới), và chỉ chạy đúng 1 lần.
                    self._log("▶ RESUME — P1 → P2 (lấy bãi train mới) rồi "
                              "cày tiếp", "ACTION")
                    if self._run_phase_1() is False:
                        break
                    if self._run_phase_2(force_first_cycle=True) is False:
                        break
                    self._skip_next_p2 = True
                    continue

                if self._pool_sub_mode():
                    # Hết chu kì train → xin lượt, về ĐIỂM CHỜ trong Đại Lý
                    # dồn đồ cho trưởng (phụ không bán), rồi trị liệu + về
                    # bãi cày tiếp; chu kì sau đếm mới.
                    if self._run_pool_sub_trip() is False:
                        break
                    continue

                if not self._acquire_turn():
                    break
                try:
                    healing = bool(self.config.get('auto_healing', False))
                    self._user_step("Về Đại Lý")
                    if self._run_phase_3() is False:
                        break
                    if not self._sleep_or_hijack(2.0):
                        break
                    self._user_step("Bán đồ tại Đại Lý")
                    if self._run_phase_4(healing_snapshot=healing) is False:
                        break
                    if not self._sleep_or_hijack(2.0):
                        break
                finally:
                    self._release_turn()
            except _HijackNow:
                loop -= 1
                if self._should_stop():
                    break
                if self._handle_hijack() is False:
                    break
                self._user_info("⚡ Trọng Thương xong — chạy lại chu kỳ")
                continue

    def _acquire_turn(self):
        if not acquire_p4_turn(self.emu_id, self._should_stop):
            return False
        self.p4_turn.emit(self.emu_id, True)
        self._user_info("🎫 Đã đến lượt bán đồ")
        return True

    def _release_turn(self):
        release_p4_turn(self.emu_id)
        self.p4_turn.emit(self.emu_id, False)
        self._user_info("🏁 Đã bán xong — nhường lượt cho acc khác")

    def _force_sell_cycle(self):
        """Không có bãi train (đang ở thành) → ép về bán đồ ngay.

        Bán bằng chính luồng P4 (nút mở shop bán 790,155) thay vì gửi
        @GOTO thành rồi cày trong thành. Trả về True nếu phải dừng luồng
        (bán xong vẫn không xác định được bãi train).
        """
        self._force_sell_now = False
        self._log("🛒 Ép về bán đồ — chưa có bãi train", "ACTION")
        self._user_step("Ép về bán đồ tại Đại Lý")
        if not self._acquire_turn():
            return True
        healing = bool(self.config.get('auto_healing', False))
        try:
            if not self._sleep_or_hijack(2.0):
                return True
            # Vẫn chạy P3 (về Đại Lý + P4 short tới NPC bán) như một chu kỳ
            # thường, chỉ bỏ countdown — nếu không, P4 click toạ độ cố định
            # khi nhân vật còn đang chạy sẽ bấm sai chỗ.
            self._user_step("Về Đại Lý")
            if self._run_phase_3() is False:
                return True
            if not self._sleep_or_hijack(2.0):
                return True
            ok = self._run_phase_4(healing_snapshot=healing,
                                   confirm_npc=True)
        finally:
            self._release_turn()
        # P4 tự quyết: về được bãi (kể cả bằng link chat khi chưa lưu
        # train_spot) → tiếp tục; không xác định được bãi → dừng.
        return ok is False

    def _check_team(self):
        tm = self.tm
        self._log("👁️ Kiểm tra đội hình...")
        try:
            tm._tap_at_720p(TEAM_TAB_COORD[0], TEAM_TAB_COORD[1],
                            CLIENT_MODE, self.emu_id)
            if not self._sleep(0.5):
                return
            frame = self._capture()
            if frame is None:
                return
            if tm.detect_tao_doi(frame):
                self._log("🤝 Chưa có đội → tạo đội", "ACTION")
                tm._tap_at_720p(CREATE_TEAM_COORD[0], CREATE_TEAM_COORD[1],
                                CLIENT_MODE, self.emu_id)
                if not self._sleep(2.0):
                    return
                frame = self._capture()
            if frame is None:
                return
            flags = tm.count_team_flags(frame)
            self._log(f"👁️ Đội có {flags}/6 người")
            if flags < 6:
                self._user_info(f"🤝 Đội {flags}/6 → mời thêm")
                tm.execute_invite_team_14_steps(
                    CLIENT_MODE, self.emu_id, event_pump=None,
                    chat_text=self.config.get('team_invite_text'))
        except Exception as e:
            self._log(f"⚠️ Lỗi check team: {e}", "WARNING")
        finally:
            try:
                tm._tap_at_720p(TEAM_TAB_COORD[0], TEAM_TAB_COORD[1],
                                CLIENT_MODE, self.emu_id)
                self._sleep(0.3)
            except Exception:
                pass

    def _open_auto_settings(self):
        """Mở thanh auto (xác nhận đã mở) → Thiết lập → xác nhận hộp thoại.

        Toạ độ đo live 24/11: menu auto (1078,119) → Thiết lập (961,120).
        Lỗi "Không mở được Thiết lập auto" live 29/11 có 3 nguồn:
        1. Bản cũ đọc hộp thoại 1 lần sau 1 s — 6 acc cùng lúc hộp thoại
           còn trượt mở, đọc trượt.
        2. Bấm Thiết lập khi thanh auto còn đang bung → trượt nút.
        3. Game tự đóng thanh auto sau ~2–3 s không bấm — retry cũ chỉ bấm
           lại Thiết lập khi thanh còn mở nên đúng lúc thanh đã đóng thì
           bỏ luôn, không mở lại.
        Nguồn 4 (live o0NVT0o 15:44): hàm nhận diện thanh auto báo "mở"
        oan khi thanh ĐÓNG (đường chỉ dẫn vàng cắt qua vùng dò dải vàng)
        → tool không mở thanh, bấm Thiết lập rơi xuống bản đồ. Đã bỏ tín
        hiệu dải vàng, chỉ dùng dấu X đỏ của "Dừng" (xem
        `_pool_bar_open`), và bấm mở thanh tối đa 2 lượt khi bị nuốt.
        Nay: chờ popup 0.3 s × 3.0 s (máy 6 acc popup cần 1–3 s mới hiện),
        thấy popup còn chờ thêm AUTO_DIALOG_SETTLE_S cho trượt xong mới
        bấm bên trong; trượt thì MỞ LẠI thanh rồi bấm lại (tối đa 2 lượt).
        Vẫn thất bại → chụp `debug_auto_settings_fail.png` để biết hộp
        thoại có mở mà dò nhầm, hay thanh auto không mở.
        """
        for attempt in (1, 2):
            if not self._pool_open_auto_bar():
                continue
            self.tm._tap_at_720p(*AUTO_SETTINGS_COORD, CLIENT_MODE,
                                 self.emu_id)
            deadline = time.time() + 3.0
            while time.time() < deadline:
                if not self._sleep(0.3):
                    return False
                if _auto_dialog_open(self._capture()):
                    return bool(self._sleep(AUTO_DIALOG_SETTLE_S))
            if attempt == 1:
                self._log("🔁 Chưa thấy Thiết lập auto — mở lại thanh, "
                          "bấm lại", "WARNING")
        self._pt_dump_frame("debug_auto_settings_fail.png")
        return False

    def _wait_auto_dialog_closed(self, timeout=3.0):
        """Chờ hộp thoại Thiết lập auto đóng hẳn (game trượt đóng 1–3 s).

        Bản cũ chỉ sleep 0.8 s sau "Lưu thiết lập" rồi coi như xong → bước
        sau (`_pool_set_auto`) thấy hộp thoại còn mở, tưởng thanh auto
        đang mở và tắt/bật auto thất bại (live 29/11 15:12).
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self._sleep(0.2):
                return False
            if not _auto_dialog_open(self._capture()):
                return True
        return False

    def _enable_auto_pickup(self):
        """Bật 'Nhặt vật phẩm' trong Thiết lập auto — 1 lần mỗi lần Play.

        Trình tự (toạ độ client 1280x720, đo live 24/11):
        menu auto (1078,119) → Thiết lập (961,120) → tab Nhặt đồ (130,256)
        → ô Nhặt vật phẩm (212,175) → Lưu thiết lập (1044,626).
        Ô đang bật thì KHÔNG bấm lại (bấm lại sẽ tắt mất).
        Mỗi cú bấm đều chờ UI hiện xong (0.8–1.0 s) và "Lưu" phải chờ
        hộp thoại đóng hẳn (tối đa 3 s) mới trả về.
        """
        tm, emu = self.tm, self.emu_id
        self._log("🛍️ Kiểm tra nhặt vật phẩm (Thiết lập auto)")
        dialog_open = False
        try:
            if not self._open_auto_settings():
                self._log("⚠️ Không mở được Thiết lập auto — bỏ qua "
                          "nhặt vật phẩm", "WARNING")
                # Đóng thanh auto còn mở để bước sau không tưởng nhầm
                # trạng thái (mode thường bấm icon HUD sẽ đóng oan nó).
                self._pool_close_auto_bar()
                return
            dialog_open = True
            tm._tap_at_720p(*AUTO_PICKUP_TAB_COORD, CLIENT_MODE, emu)
            if not self._sleep(1.0):
                return
            if _pickup_is_checked(self._capture()):
                self._log("🛍️ Nhặt vật phẩm đã bật sẵn")
            else:
                tm._tap_at_720p(*AUTO_PICKUP_CHECK_COORD, CLIENT_MODE, emu)
                if not self._sleep(0.8):
                    return
                if _pickup_is_checked(self._capture()):
                    self._log("✅ Đã bật nhặt vật phẩm", "ACTION")
                    self._user_info("🛍️ Đã bật nhặt vật phẩm")
                else:
                    self._log("⚠️ Chưa xác nhận được ô nhặt vật phẩm",
                              "WARNING")
            tm._tap_at_720p(*AUTO_PICKUP_SAVE_COORD, CLIENT_MODE, emu)
            if self._wait_auto_dialog_closed():
                dialog_open = False
            else:
                self._log("⚠️ Hộp thoại Thiết lập auto chưa đóng sau 3 s",
                          "WARNING")
        except _HijackNow:
            # P6 chen ngang khi hộp thoại đang mở → nhánh `finally` bên
            # dưới lưu/đóng trước khi nhường quyền xử lý hijack.
            raise
        except Exception as e:
            self._log(f"⚠️ Lỗi bật nhặt vật phẩm: {e}", "WARNING")
        finally:
            # Mọi nhánh thoát (dừng giữa chừng / hijack / lỗi) mà hộp
            # thoại còn mở thì Lưu để đóng — hộp thoại mở sẽ che nút mở
            # thanh auto và làm bước bật auto ngay sau đó thất bại.
            if dialog_open:
                try:
                    if _auto_dialog_open(self._capture()):
                        tm._tap_at_720p(*AUTO_PICKUP_SAVE_COORD,
                                        CLIENT_MODE, emu)
                        self._wait_auto_dialog_closed()
                except Exception:
                    pass

    def _turn_on_auto(self):
        if self._pool_enabled():
            # Mode Dồn vàng khoá: mọi cú bấm vào thanh auto phải có xác
            # nhận (xem `_pool_turn_on_auto`). Mode thường giữ nguyên.
            return self._pool_turn_on_auto()
        self._log("🎯 Bật auto đánh quái")
        try:
            # Nhặt vật phẩm: kiểm tra MỖI lần bật train (chốt 29/11) — ô
            # có thể bị tắt sau hồi sinh / về bãi / đổi bãi.
            self._enable_auto_pickup()
            self.tm._tap_at_720p(AUTO_MENU_COORD[0], AUTO_MENU_COORD[1],
                                 CLIENT_MODE, self.emu_id)
            ok = self._sleep_or_hijack(0.5)
            if ok is False:
                return False
            if ok == "SKIP":
                if not self._sleep_or_hijack(2.0):
                    return False
                return True
            self.tm._tap_at_720p(AUTO_FIGHT_COORD[0], AUTO_FIGHT_COORD[1],
                                 CLIENT_MODE, self.emu_id)
            return self._sleep_or_hijack(1.0) is not False
        except Exception as e:
            self._log(f"⚠️ Lỗi bật auto: {e}", "WARNING")
            return True

    def _handle_hijack(self):
        if self.resume_pending:
            self.resume_pending = False
            clear_hijack(self.emu_id)
            self._saved_elapsed = 0
            self._log("▶ RESUME — chạy P1 → P2 (lấy bãi train mới)", "ACTION")
            self._run_phase_1()
            self._run_phase_2(force_first_cycle=True)
            self._skip_next_p2 = True
            return "SKIP"

        is_from_p6 = is_p6_detected(self.emu_id)
        if not is_from_p6:
            self._log("⚡ Bị hijack (không phải P6) — chờ clear...", "WARNING")
            start = time.time()
            while is_hijacked(self.emu_id) and not self._should_stop():
                if time.time() - start > 180:
                    clear_hijack(self.emu_id)
                    break
                time.sleep(0.3)
            return "SKIP"

        # ⭐ P6 hồi sinh KHÔNG chờ lượt: popup trọng thương có đếm ngược
        # (hết hạn = bị đẩy về Địa Phủ). Chốt 28/11 (đợt 4): P6 gõ @GOTO
        # vị trí trị liệu trong chat và chạy tới NPC trị liệu (icon "...").
        # Không bán đồ nên không xin lượt P4; trị liệu + về bãi chạy ngay.
        self._log("⚡ HIJACK P6 — hồi sinh ngay (không chờ lượt)...",
                  "WARNING")
        clear_p6_detected(self.emu_id)
        clear_hijack(self.emu_id)
        self._stop_scanner()
        if self._should_stop():
            return False
        self._log("🚀 P6 hồi sinh")
        frame = self._capture()
        if frame is None:
            self._log("⚠️ Không chụp được — bỏ qua P6", "WARNING")
            return True
        p6_info = {}
        try:
            p6_info = self.tm.handle_phase_6_once(
                client_mode=CLIENT_MODE, emu_id=self.emu_id,
                frame_bgr=frame, is_paused_callback=self._pump_pause,
                stop_after_revive=True, skip_hijack_mgmt=True)
        except Exception as e:
            self._log(f"❌ Lỗi P6: {e}", "ERROR")
        if self._should_stop():
            return False
        if not self._sleep(2.0):
            return False
        # Chốt 28/11 (đợt 4): chết → hồi sinh → chạy tới NPC trị liệu
        # → trị liệu → về bãi, BỎ hẳn bước bán đồ. P6 xác nhận được
        # NPC thì bấm NPC tại chỗ; không thì chat lại vị trí trị liệu.
        self._log("💊 P6 — trị liệu rồi về bãi (bỏ bước bán)")
        res = self._p6_heal_and_return_farm(
            who='⚡ Trị liệu',
            at_healer=bool((p6_info or {}).get('pc_at_healer')))
        if res == 'BACK':
            return True
        if res == 'NO_SPOT':
            self._log("⛔ Chưa lưu bãi train — không về bãi được sau "
                      "hồi sinh; dừng để không cày tại Đại Lý", "ERROR")
            self._user_info("⛔ Chưa có bãi train — đưa nhân vật ra bãi "
                            "rồi ▶")
        else:
            self._log("⛔ Không xác nhận được đã về bãi sau hồi sinh — "
                      "dừng chu kỳ", "ERROR")
            self._user_info("⛔ Chưa về được bãi — kiểm tra rồi ▶")
        return False
