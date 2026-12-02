"""flow.py — PCAutoThread ghép từ các mixin phase + QThread."""
from tlapp.bot.context import *  # noqa: F401,F403

from tlapp.bot.session import BotCore
from tlapp.bot.p1_quan_doan import BotP1
from tlapp.bot.p2_chat_goto import BotP2
from tlapp.bot.p3_ve_dai_ly import BotP3
from tlapp.bot.p4_ban_do import BotP4
from tlapp.bot.p_pool import BotPool
from tlapp.bot.p_pool_trade import BotPoolTrade
from tlapp.bot.countdown import BotCountdown


class PCAutoThread(BotCore, BotP1, BotP2, BotP3, BotP4, BotPool, BotPoolTrade,
                   BotCountdown, QThread):
    """API giữ nguyên như bản một-file trước đây."""

    log = pyqtSignal(str, str, str)          # time, level, msg

    phase_changed = pyqtSignal(str)

    user_log = pyqtSignal(str, str, bool)    # time, msg, is_step

    finished_ok = pyqtSignal(str)            # emu_id

    countdown = pyqtSignal(str, str, str)    # emu, elapsed, total

    money_earned = pyqtSignal(str, int)

    money_sum = pyqtSignal(str, int, int, list)

    train_state = pyqtSignal(str, bool)

    gold_update = pyqtSignal(str, int)

    char_info = pyqtSignal(str, dict)

    request_activate = pyqtSignal(str)       # emu — GUI đưa cửa sổ lên trên

    p4_turn = pyqtSignal(str, bool)          # emu, acquired

    MODE_FULL = "full"

    MODE_P1 = "p1"

    MODE_P2 = "p2"

    MODE_TRAIN = "train"

    MODE_SELL = "sell"
