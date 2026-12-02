"""Sinh tlapp/bot/* + tlapp/threads/{scanner,idle_guard}.py từ pc_bot.py."""
import ast
import io
import os

SRC = os.path.join("_backup", "refactor_baseline", "pc_bot.py")
src = io.open(SRC, encoding="utf-8").read()
lines = src.splitlines(keepends=True)
tree = ast.parse(src)


def seg(a, b):
    return "".join(lines[a - 1:b])


def write(path, text):
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)
    print("  ->", path, len(text.splitlines()), "lines")


def node_src(node):
    start = min([node.lineno] +
                [d.lineno for d in getattr(node, "decorator_list", [])])
    return "".join(lines[start - 1:node.end_lineno])


def deindent(chunk):
    out = []
    for line in chunk.split("\n"):
        out.append(line[4:] if line.startswith("    ") else line)
    return "\n".join(out)


cls_map = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
scanner, idle, auto = (cls_map["PCScannerThread"], cls_map["IdleGuardThread"],
                       cls_map["PCAutoThread"])

# ── context ──
first_cls_line = min(n.lineno for n in (scanner, idle, auto))
ctx_body = "".join(lines[:first_cls_line - 1])
# cắt từ đầu tới trước dòng class đầu tiên, bỏ các banner trống cuối
ctx_body = ctx_body.rstrip() + "\n"
write("tlapp/bot/context.py", ctx_body + '''
__all__ = [n for n in dir() if not n.startswith('__')]
''')

# ── scanner / idle guard ──
for node, path, doc in (
    (scanner, "tlapp/threads/scanner.py",
     "Quét P5/P6/mất kết nối định kỳ cho 1 cửa sổ game."),
    (idle, "tlapp/threads/idle_guard.py",
     "Canh P5/P6/mất kết nối cho acc chưa bấm Play."),
):
    write(path,
          '"""%s\n\nTách từ pc_bot.py — logic giữ nguyên.\n"""\n'
          "from tlapp.bot.context import *  # noqa: F401,F403\n\n\n" % doc
          + node_src(node) + "\n")

# ── PCAutoThread mixins ──
B = {
    "BotCore": set("""
__init__ _log _user_info _user_step _fmt _capture _should_stop _pump_pause
_sleep _sleep_or_hijack stop pause resume sell_now _start_scanner _stop_scanner
run _read_char_info _emit_money_summary _run_classic_mode _acquire_turn
_release_turn _force_sell_cycle _check_team _turn_on_auto _handle_hijack
""".split()),
    "BotP1": {"_run_phase_1"},
    "BotP2": {"_pc_open_chat_for_spot", "_pc_read_hud_spot", "_run_phase_2"},
    "BotP3": {"_run_phase_3"},
    "BotP4": {"_run_phase_3_and_4", "_run_phase_4"},
    "BotCountdown": {"_countdown"},
}
DOCS = {
    "BotCore": "Vòng đời PCAutoThread: tín hiệu, sleep/pause/hijack, điều khiển.",
    "BotP1": "P1 — tạo quân đoàn.",
    "BotP2": "P2 — chat @GOTO, đọc HUD và lưu bãi train.",
    "BotP3": "P3 — về Đại Lý.",
    "BotP4": "P4 — bán đồ và quay lại bãi.",
    "BotCountdown": "Đếm ngược chu kì train.",
}
FILES = {
    "BotCore": "tlapp/bot/session.py", "BotP1": "tlapp/bot/p1_quan_doan.py",
    "BotP2": "tlapp/bot/p2_chat_goto.py", "BotP3": "tlapp/bot/p3_ve_dai_ly.py",
    "BotP4": "tlapp/bot/p4_ban_do.py", "BotCountdown": "tlapp/bot/countdown.py",
}
owner = {}
for cls, nm_set in B.items():
    for nm in nm_set:
        assert nm not in owner, nm
        owner[nm] = cls

method_names = [n.name for n in auto.body if isinstance(n, ast.FunctionDef)]
assert set(method_names) == set(owner), (set(method_names) ^ set(owner))

for cls, names in B.items():
    chunks = []
    for st in auto.body:
        if isinstance(st, ast.FunctionDef) and st.name in names:
            chunks.append(deindent(node_src(st)).rstrip("\n"))
    body = "\n\n".join(chunks)
    body = "\n".join(("    " + ln) if ln else ln for ln in body.split("\n"))
    write(FILES[cls],
          '"""%s\n\nTách từ pc_bot.py — logic giữ nguyên.\n"""\n'
          "from tlapp.bot.context import *  # noqa: F401,F403\n\n\n"
          "class %s:\n%s\n" % (DOCS[cls], cls, body))

# ── composed class ──
attrs = [node_src(st).rstrip("\n") for st in auto.body
         if not isinstance(st, ast.FunctionDef)]
attrs_txt = "\n\n".join(attrs)
bases = "BotCore, BotP1, BotP2, BotP3, BotP4, BotCountdown, QThread"
flow = '''"""flow.py — PCAutoThread ghép từ các mixin phase + QThread."""
from tlapp.bot.context import *  # noqa: F401,F403

from tlapp.bot.session import BotCore
from tlapp.bot.p1_quan_doan import BotP1
from tlapp.bot.p2_chat_goto import BotP2
from tlapp.bot.p3_ve_dai_ly import BotP3
from tlapp.bot.p4_ban_do import BotP4
from tlapp.bot.countdown import BotCountdown


class PCAutoThread(%s):
    """API giữ nguyên như bản một-file trước đây."""

%s
''' % (bases, attrs_txt)
write("tlapp/bot/flow.py", flow)

# ── facade ──
facade = '''"""pc_bot.py — facade giữ API cũ.

Code ở tlapp/bot/ (phase + vòng đời) và tlapp/threads/ (scanner, idle guard).
"""
from tlapp.bot.context import *  # noqa: F401,F403
from tlapp.threads.scanner import PCScannerThread  # noqa: F401
from tlapp.threads.idle_guard import IdleGuardThread  # noqa: F401
from tlapp.bot.flow import PCAutoThread  # noqa: F401

# Tương thích tên cũ
PCBotThread = PCAutoThread

__all__ = ["PCScannerThread", "IdleGuardThread", "PCAutoThread",
           "PCBotThread"] + [n for n in globals()
                             if not n.startswith("_") and n not in
                             ("PCScannerThread", "IdleGuardThread",
                              "PCAutoThread", "PCBotThread")]
'''
write("pc_bot.py", facade)
print("xong")
