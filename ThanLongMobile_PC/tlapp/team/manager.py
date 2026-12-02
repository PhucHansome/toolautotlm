"""manager.py — lớp TeamManager ghép từ các mixin theo giai đoạn."""
from tlapp.team.kernel import *  # noqa: F401,F403

from tlapp.team.core import TMCore
from tlapp.team.reads import TMReads
from tlapp.team.army import TMArmy
from tlapp.team.templates import TMTemplates
from tlapp.team.p1_quan_doan import TMP1
from tlapp.team.p2_chat_goto import TMP2
from tlapp.team.p3_ve_dai_ly import TMP3
from tlapp.team.navigation import TMNavigation
from tlapp.team.p4_ban_do import TMP4
from tlapp.team.p5_canh_bao import TMP5
from tlapp.team.p6_trong_thuong import TMP6


class TeamManager(TMCore, TMReads, TMArmy, TMTemplates, TMP1, TMP2, TMP3, TMNavigation, TMP4, TMP5, TMP6):
    """API giữ nguyên như bản một-file trước đây."""

    execute_step_doi_ngu_then_quan_doan = TMP1.execute_phase_1
    run_phase_1 = TMP1.execute_phase_1
    run_phase_2 = TMP2.execute_phase_2
