"""pc_bot.py — facade giữ API cũ.

Code ở tlapp/bot/ (phase + vòng đời) và tlapp/threads/ (scanner).
"""
from tlapp.bot.context import *  # noqa: F401,F403
from tlapp.threads.scanner import PCScannerThread  # noqa: F401
from tlapp.bot.flow import PCAutoThread  # noqa: F401

# Tương thích tên cũ
PCBotThread = PCAutoThread

__all__ = ["PCScannerThread", "PCAutoThread",
           "PCBotThread"] + [n for n in globals()
                             if not n.startswith("_") and n not in
                             ("PCScannerThread", "PCAutoThread",
                              "PCBotThread")]
