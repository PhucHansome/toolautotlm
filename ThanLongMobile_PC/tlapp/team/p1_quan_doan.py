"""P1 — tạo quân đoàn, đổi đội, mời nhân vật vào đội.

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMP1:
    def execute_combined_dong_doi_and_quan_doan(
            self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
            countdown_seconds=STEP_DELAY, army_flow_mode='AUTO',
            auto_confirm_create=True, auto_close_x=True):
        logging.info("🚀 [PHASE 1]")
        if self.detect_active_tab(frame_bgr) == 'DOI_NGU':
            tab_action = "ALREADY_DOI_NGU"
        else:
            self.click_tab_doi_ngu(client_mode, emu_id)
            tab_action = "CLICKED_DOI_NGU"
        self._wait(countdown_seconds, "sau Đội Ngũ")
        self.click_diamond_quan_doan(client_mode, emu_id, frame_bgr)
        self._wait(countdown_seconds, "sau Quân Đoàn")
        detected_case = ('CASE_2_DIRECT' if army_flow_mode == 'CASE_2_DIRECT'
                         else 'CASE_1_POPUP')
        if detected_case == 'CASE_2_DIRECT':
            confirm_action = "CASE_2_SKIPPED"
        elif auto_confirm_create:
            self.click_xac_nhan_chu_nhan(client_mode, emu_id, frame_bgr)
            confirm_action = "CASE_1_CONFIRM"
            self._wait(countdown_seconds, "sau Xác nhận")
        else:
            confirm_action = "CASE_1_DISABLED"
        if auto_close_x:
            self.click_close_x_quan_doan(client_mode, emu_id, frame_bgr)
        logging.info("✔ [PHASE 1] Hoàn tất")
        return {"status": "SUCCESS", "phase": "PHASE_1",
                "step1_team_action": tab_action,
                "step2_army_coord": COORD_DIAMOND_QUAN_DOAN_720,
                "detected_case": detected_case,
                "step3_action": confirm_action,
                "close_x_coord": COORD_BTN_CLOSE_X_QUAN_DOAN_720,
                "countdown_seconds_between_steps": countdown_seconds}

    def execute_phase_1(self, client_mode='LDPLAYER', emu_id=None, frame_bgr=None,
                        countdown_seconds=STEP_DELAY, army_flow_mode='AUTO'):
        return self.execute_combined_dong_doi_and_quan_doan(
            client_mode, emu_id, frame_bgr, countdown_seconds,
            army_flow_mode, auto_confirm_create=True, auto_close_x=True)
