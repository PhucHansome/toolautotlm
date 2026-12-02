"""
pc_bot.py — Luồng chạy bot bản PC, đầy đủ chức năng như bản LDPlayer.

Mỗi PCAutoThread gắn với 1 cửa sổ game (hwnd) và chạy các phase dùng chung
với bản LD qua TeamManager (client_mode='PC_OFFICIAL'), với adapter chụp/
tap riêng (pc_capture.PCCaptureAdapter).

Chuỗi đầy đủ (mode 'full' — mode duy nhất của tool PC):
  P1 (Tạo quân đoàn) → P2 (chat @GOTO + lưu bãi train) → bật auto
  → countdown N phút → P3 (về Đại Lý) → P4 (bán đồ + về bãi) → lặp vô hạn.
P6 (Trọng Thương) bật suốt chuỗi; P5 (Chú ý) chỉ bật lúc di chuyển về bãi
trong P4.
"""

import os
import time
import logging
import threading

from PyQt5.QtCore import QThread, pyqtSignal

import team_manager as TM
from team_manager import (
    TeamManager, set_current_emu, reset_global_stop, is_global_stop,
    is_hijacked, set_hijack, clear_hijack, set_p6_detected, is_p6_detected,
    clear_p6_detected, acquire_p4_turn, release_p4_turn,
    has_train_spot, set_train_spot, get_train_spot,
    resolve_map_id,
    CHAT_INPUT_WAIT, CHAT_PASTE_SETTLE, STEP_DELAY,
)
from config import (
    DEFAULT_CYCLE_MINUTES, MIN_CYCLE_MINUTES, MAX_CYCLE_MINUTES,
    make_goto_cmd,
)
from pc_capture import PCCaptureAdapter, emu_id_for_hwnd
from pc_controller import controller_for_hwnd

CLIENT_MODE = "PC_OFFICIAL"


class _HijackNow(BaseException):
    """Báo hiệu P6 (Trọng Thương) chen ngang — bỏ phase hiện tại an toàn.

    `_sleep()` raise khi cờ hijack bật lên; vòng lặp chính bắt lấy để chạy
    hồi sinh rồi đi tiếp chu kỳ, thay vì kết thúc luồng auto (lỗi cũ khiến
    nhân vật chết mà tool không hồi sinh được).

    Kế thừa BaseException (không phải Exception) để các khối
    `except Exception` rải rác trong phase không nuốt mất tín hiệu này.
    """

# Toạ độ 720p dùng chung (giống bản LD)
AUTO_MENU_COORD = (1078, 119)
AUTO_FIGHT_COORD = (901, 115)
TEAM_TAB_COORD = (128, 220)
CREATE_TEAM_COORD = (116, 333)

# Thiết lập auto → tab Nhặt đồ (đo live client 1280x720, 24/11/2026)
AUTO_SETTINGS_COORD = (961, 120)      # nút "Thiết lập" trong thanh menu auto
AUTO_PICKUP_TAB_COORD = (130, 256)    # tab "Nhặt đồ"
AUTO_PICKUP_CHECK_COORD = (212, 175)  # ô "Nhặt vật phẩm"
AUTO_PICKUP_SAVE_COORD = (1044, 626)  # nút "Lưu thiết lập"


# ============================================================
# SCANNER P5 / P6 (giống Phase56ScannerThread bản LD)
# ============================================================

__all__ = [n for n in dir() if not n.startswith('__')]
