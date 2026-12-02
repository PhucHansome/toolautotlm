"""team_manager.py — facade giữ API cũ.

Code đã được chia nhỏ trong tlapp/team/ + tlapp/state/ + tlapp/ocr/ +
tlapp/text/. File này chỉ re-export để mọi import cũ chạy y như trước.
"""
from tlapp.team.kernel import *  # noqa: F401,F403
from tlapp.team.manager import TeamManager  # noqa: F401

__all__ = ["TeamManager"] + [n for n in globals()
                             if not n.startswith("_") and n != "TeamManager"]
