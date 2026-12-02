"""Sinh tlapp/ui/* tu _backup/refactor_baseline/gui.py (giu nguyen logic)."""
import ast
import io
import os

SRC = os.path.join("_backup", "refactor_baseline", "gui.py")
src = io.open(SRC, encoding="utf-8").read()
lines = src.splitlines(keepends=True)
tree = ast.parse(src)

TAIL = "\n\n__all__ = [n for n in dir() if not n.startswith('__')]\n"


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


def header(doc):
    return '"""%s\n\nTach tu gui.py — logic giu nguyen.\n"""\n' % doc


cls_map = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}

# ── context: toan bo phan dau file (imports + hang so + _fmt_vang) ──
first_cls = min(n.lineno for n in cls_map.values())
ctx = "".join(lines[:first_cls - 1]).rstrip()
ctx += "\n\nfrom tlapp.paths import (APP_ROOT, RESOURCE_ROOT,  # noqa: E402\n"
ctx += "                           resource_path, writable_path)\n" + TAIL
write("tlapp/ui/context.py", ctx)

# ── cac lop nguyen ven ──
GROUPS = [
    ("tlapp/ui/widgets.py", "Widget tu ve: marquee, slot game, overlay, panel, chart.",
     ["MarqueeLabel", "GameSlot", "GameOverlay", "FloatingToolPanel",
      "LineChartWidget"]),
    ("tlapp/ui/threads.py", "Thread nen cua UI: preview, quet ten, session, version.",
     ["_LicenseSignalBridge", "SubPreviewThread", "CharNameScanThread",
      "SessionCheckerThread", "VersionCheckThread"]),
    ("tlapp/ui/arranger.py", "Xep cua so game ve mot rect 1280x720.",
     ["PCWindowArranger"]),
    ("tlapp/ui/win32hooks.py", "Hook chuot/phia truoc cua Windows.",
     ["GameClickBlocker", "ForegroundWatcher"]),
    ("tlapp/ui/logging_handler.py", "Handler day log Python vao khung nhat ky.",
     ["_GuiLogHandler"]),
]
for path, doc, names in GROUPS:
    nodes = sorted((cls_map[n] for n in names), key=lambda n: n.lineno)
    body = "\n\n\n".join(node_src(n).rstrip("\n") for n in nodes)
    write(path, header(doc) + "from tlapp.ui.context import *  # noqa: F401,F403\n\n\n"
          + body + "\n" + TAIL)

# ── kernel: gom moi ten ma handler can ──
write("tlapp/ui/kernel.py",
      '"""kernel.py — khong gian ten dung chung cho tang UI (giong team/kernel)."""\n'
      "from tlapp.ui.context import *  # noqa: F401,F403\n"
      "from tlapp.ui.widgets import *  # noqa: F401,F403\n"
      "from tlapp.ui.threads import *  # noqa: F401,F403\n"
      "from tlapp.ui.arranger import *  # noqa: F401,F403\n"
      "from tlapp.ui.win32hooks import *  # noqa: F401,F403\n"
      "from tlapp.ui.logging_handler import *  # noqa: F401,F403\n" + TAIL)

# ── MainWindow -> mixin theo nhom chuc nang ──
GROUPS_MW = {
    "UIBuild": ("build", "Dung khung giao dien: thanh cong cu, bang, tab, log.",
                """__init__ apply_dark_theme _setup_logging append_log append_progress
init_ui create_top_control_bar create_character_table _scroll_table
_update_scroll_buttons create_tabs create_tab_main_activity create_tab_chart
create_tab_system _center_widget _short_id _acc_label _hwnd_for_emu"""),
    "UILayout": ("layout", "Vi tri cua so: rect 1280x720, panel, compact, active.",
                 """_setup_layout_mode _apply_panel_ratio _enter_compact_mode
_place_panel_window game_hwnds _slot_rect main_rect game_rect game_area_visible
_restore_windows_now _set_active _promote_active_now _park_clients_now"""),
    "UIForeground": ("foreground", "Theo doi cua so foreground + overlay che game.",
                     """_fg_matches_windows _ui_is_foreground _hide_overlay_now
_on_foreground_event _update_overlay _update_overlay_marquee changeEvent
_hide_overlay_if_external"""),
    "UIClickBlock": ("click_block", "Chan click vao cua so game dang chay.",
                     """_desired_block_hwnds _sync_click_block _start_click_blocker
_stop_click_blocker _on_game_click_blocked"""),
    "UIWindows": ("windows", "Quet cua so game, slot preview, guard, combo chon.",
                  """_auto_rescan _prune_dead_windows scan_windows _update_capture_mode
_sync_idle_guards _stop_idle_guard _stop_all_idle_guards _on_guard_log
_refresh_slot_labels _update_preview_flag _on_sub_frame _slot_state_text
_slot_name _rebuild_win_combo _sync_config_win _on_config_win_changed
_on_radio_clicked"""),
    "UITable": ("table", "Bang nhan vat: do du lieu, cap nhat vang/trang thai.",
                """_populate_table _rebuild_chart_combo _row_busy _update_gold_cell
_set_status _refresh_all_rows _refresh_row_buttons"""),
    "UIBotControl": ("bot_control", "Nut dieu khien bot + cau hinh + dong bo nhom.",
                     """_push_live_flags _on_healing_changed _on_cycle_changed
_on_team_invite_changed _on_team_group_changed _on_sync_changed
_refresh_sync_bar _propagate_group _mode_key _build_config _start_auto_worker
_do_start_bot _stop_auto_worker stop_all_bots _maybe_finish_stop_all
_toggle_pause_auto _trigger_force_sell _scan_char_names _on_char_name_scanned"""),
    "UIBotSignals": ("bot_signals", "Slot nhan tin hieu tu PCAutoThread.",
                     """_on_bot_log _on_user_log _on_phase _on_request_activate
_on_p4_turn _on_countdown _on_train_state _on_money_earned _on_money_sum
_on_gold_update _on_char_info _on_bot_finished"""),
    "UIChart": ("chart", "Bieu do vang + thong so hieu nang.",
                "_on_chart_changed _update_chart _stats_html"),
    "UIPopup": ("popup", "Hop thoai thong bao / xac nhan / tong ket vang.",
                """_place_popup _exec_popup _info_popup _ask_yes_no
_show_all_money_summary _show_money_summary_popup"""),
    "UISystem": ("system", "Sysinfo, test hook/chup, license, session, version, thoat.",
                 """_update_clock _refresh_sysinfo _read_resolution_info _test_hook
_test_capture _license_end_date_obj _refresh_license_label
start_license_checker _on_license_check_done _on_license_invalid
stop_license_checker start_session_checker stop_session_checker
_on_session_kicked start_version_checker _on_force_update _shutdown_bots
_restart_process _on_logout_clicked _stop_timers_and_arranger closeEvent"""),
}

main_win = cls_map["MainWindow"]
methods = {}
for st in main_win.body:
    if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
        methods[st.name] = st

owner = {}
for cls, (mod, doc, names) in GROUPS_MW.items():
    for nm in names.split():
        assert nm in methods, "khong co ham: " + nm
        assert nm not in owner, "trung: " + nm
        owner[nm] = cls
assert set(methods) == set(owner), sorted(set(methods) ^ set(owner))

PATCHES = [
    ('        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),\n'
     '                            "_capture_test.png")',
     '        path = os.path.join(APP_ROOT, "_capture_test.png")'),
    ('                cwd = os.path.dirname(os.path.abspath(__file__))',
     '                cwd = APP_ROOT'),
]

for cls, (mod, doc, names) in GROUPS_MW.items():
    chunks = []
    for nm in names.split():
        chunks.append(deindent(node_src(methods[nm])).rstrip("\n"))
    body = "\n\n".join(chunks)
    body = "\n".join(("    " + ln) if ln else ln for ln in body.split("\n"))
    for old, new in PATCHES:
        body = body.replace(old, new)
    write("tlapp/ui/handlers/%s.py" % mod,
          header(doc) + "from tlapp.ui.kernel import *  # noqa: F401,F403\n\n\n"
          "class %s:\n%s\n" % (cls, body))

# ── composed MainWindow + main() ──
bases = ", ".join(list(GROUPS_MW) + ["QMainWindow"])
imports = "\n".join("from tlapp.ui.handlers.%s import %s" % (m, c)
                    for c, (m, _d, _n) in GROUPS_MW.items())
main_fn = node_src([n for n in tree.body
                    if isinstance(n, ast.FunctionDef) and n.name == "main"][0])
write("tlapp/ui/main_window.py",
      '"""main_window.py — MainWindow ghep tu cac mixin chuc nang."""\n'
      "from tlapp.ui.kernel import *  # noqa: F401,F403\n\n"
      + imports + "\n\n\n"
      "class MainWindow(%s):\n"
      '    """Giao dien chinh — API giu nguyen nhu ban mot-file."""\n\n\n'
      % bases + main_fn + "\n" + TAIL)

# ── facade gui.py ──
write("gui.py",
      '"""gui.py — facade giu API cu (MainWindow, main).\n\n'
      "Giao dien nam o tlapp/ui/ (widgets, threads, arranger, handlers).\n"
      '"""\n'
      "from tlapp.ui.kernel import *  # noqa: F401,F403\n"
      "from tlapp.ui.main_window import MainWindow, main  # noqa: F401\n" + TAIL)

print("xong")
