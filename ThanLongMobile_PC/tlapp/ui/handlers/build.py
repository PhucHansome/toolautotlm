"""Dung khung giao dien: thanh cong cu, bang, tab, log.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403
from PyQt5.QtGui import QFont, QFontMetrics


class UIBuild:
    def __init__(self, is_admin=True, username="admin", password="",
                 tool_session_token="", end_date=None, days_left=0):
        super().__init__()
        self.is_admin = bool(is_admin)
        self.username = str(username or "")
        self.password = str(password or "")
        self.tool_session_token = str(tool_session_token or "")
        # ── license: ngày kết thúc + số ngày còn lại (server trả lúc login) ──
        self.license_end_date = end_date
        self.license_days_left = days_left or 0
        self._license_day_shown = None

        self.setWindowTitle(f"{APP_TITLE} v{APP_VERSION} — Bản PC (Client)")
        # Không dùng title bar hệ thống: không có nút Restore/Maximize,
        # không kéo di chuyển được — chỉ điều khiển bằng thanh công cụ.
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setMinimumSize(1150, 760)
        try:
            from resource_helper import resource_path
            icon_path = resource_path("icon.ico")
            if os.path.exists(icon_path):
                self.setWindowIcon(QIcon(icon_path))
        except Exception:
            pass
        self.apply_dark_theme()

        # ── cửa sổ game ──
        self.windows = []
        self.main_hwnd = None
        self.sub_hwnds = []
        self.active_hwnd = None
        self.show_all_mode = False
        self._modal_popup = False      # popup của tool đang mở (giữ client)
        self._fallback_mode = False
        self.selected_hwnd = None
        self._start_time = time.time()
        self._resolution_warned = set()

        # ── bot ──
        self.bots = {}                 # hwnd -> PCAutoThread
        self.emu_hwnd = {}             # emu_id -> hwnd
        self._start_queue_tail = 0.0
        self._stopping_all = False
        self._stop_pending = set()
        # Dừng tab trưởng (dồn vàng khoá) = dừng cả nhóm → chờ đủ thành
        # viên rồi hiện MỘT popup tổng hợp, không popup lẻ từng acc.
        self._stop_group_pending = set()
        self._stop_group_members = set()

        # ── chặn chuột vùng game đang auto (WH_MOUSE_LL, port bản LD) ──
        self._block_hwnds = set()      # hwnd đang auto (bot chạy, không pause)
        self._click_blocker = None
        self._block_toast_at = {}      # hwnd -> lần cuối báo "đã chặn click"
        self._name_scan = None         # CharNameScanThread đang chạy

        # ── widget theo hwnd ──
        self.table_radios = {}
        self.row_of_hwnd = {}
        self.table_play_buttons = {}
        self.table_stop_buttons = {}
        self.table_pause_buttons = {}
        self.table_sell_buttons = {}
        self.table_close_buttons = {}
        self.heal_checks = {}
        self.cycle_spins = {}
        self.account_healing = {}      # hwnd -> bool
        self.account_invite = {}       # hwnd -> bool (bật Tổ đội)
        self.account_invite_text = {}  # hwnd -> str (lời mời tuỳ chỉnh)
        self.account_cycles = {}       # hwnd -> int
        # ── Dồn vàng khoá: đúng 1 nhóm (1 👑 trưởng + tối đa 5 phụ) ──
        self.pool_enabled = False
        self.pool_leader = None        # hwnd nhóm trưởng
        self.pool_subs = []            # hwnd phụ, đúng thứ tự SUB 1..5
        self.pool_train_with_leader = False   # mode 2: trưởng cùng train
        self.pool_wait_cmd = '@GOTO_2_240_217'  # điểm chờ trong Đại Lý
        self._pool_cfg_dlg = None      # dialog cấu hình đang mở (ẩn khi Alt+Tab)
        # ── Setting ban đầu: nhấn ngầm số 1 + đồng bộ màn hình con ──
        self.auto_one_participants = []   # hwnd nhận lệnh nhấn số 1
        self.auto_one_controller = None   # hwnd "người điều khiển" (tham chiếu)
        # Danh sách RIÊNG cho 🎥 "Đồng bộ góc nhìn in-game" (tách khỏi auto-1).
        self.win_sync_participants = []   # hwnd tham gia đồng bộ cửa sổ game
        self.win_sync_controller = None   # hwnd "Đặt cửa sổ này điều khiển"
        self._sync_cfg_dlg = None         # dialog thiết lập đồng bộ
        self.sync_cfg_enabled = False     # tick = acc con theo setting MAIN
        self._window_sync_thread = None   # thread bật "Đồng bộ góc nhìn"
        self.account_names = {}        # hwnd -> tên nhân vật
        self.account_gold = {}         # hwnd -> vàng hiện tại
        self.account_train = {}        # hwnd -> bool đang train
        self.account_selling = {}      # hwnd -> bool đang bán
        self.account_money_earned = {} # hwnd -> tổng vàng kiếm được
        self.account_money_history = {}
        self.account_start_times = {}
        self.money_summary = {}        # hwnd -> {total, cycles, deltas}

        self.radio_group = QButtonGroup(self)
        self.radio_group.setExclusive(True)
        self.radio_group.buttonClicked.connect(self._on_radio_clicked)

        # ── license / session / version ──
        self._license_thread = None
        self._license_bridge = None
        self._session_thread = None
        self._ver_thread = None
        self._logout_in_progress = False

        self.init_ui()
        self._setup_logging()

        self.arranger = PCWindowArranger(self)
        self.arranger.start()

        # Mirror giao diện game của các acc SUB vào ô SUB (game PC không co
        # nhỏ được nên không nhét cửa sổ thật vào ô được).
        self._preview_on = False
        self._preview_thread = SubPreviewThread(self)
        self._preview_thread.frame_ready.connect(self._on_sub_frame)
        self._preview_thread.start()
        self._preview_flag_timer = QTimer(self)
        self._preview_flag_timer.timeout.connect(self._update_preview_flag)
        self._preview_flag_timer.start(500)

        # Ẩn overlay tức thời khi alt-tab sang app khác (WinEvent, ~0ms)
        self._fg_watcher = ForegroundWatcher(self)
        self._fg_watcher.foreground_changed.connect(self._on_foreground_event)
        self._fg_watcher.start()

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start(1000)

        # ⭐ Overlay bám cửa sổ game — chỉ hiện khi acc đang auto
        self.overlay = None
        self._overlay_fg_lost_at = 0.0
        self._overlay_geom = None
        self._overlay_timer = QTimer(self)
        self._overlay_timer.timeout.connect(self._update_overlay)
        self._overlay_timer.start(150)

        self._auto_scan_timer = QTimer(self)
        self._auto_scan_timer.timeout.connect(self._auto_rescan)
        self._auto_scan_timer.start(3000)

        self.start_version_checker()
        self.scan_windows()

    def apply_dark_theme(self):
        self.setStyleSheet(DARK_QSS)

    def _setup_logging(self):
        handler = _GuiLogHandler(self)
        handler.setFormatter(logging.Formatter("%H:%M:%S %(levelname)s %(message)s"))
        root = logging.getLogger()
        root.addHandler(handler)
        if root.level > logging.INFO or root.level == logging.NOTSET:
            root.setLevel(logging.INFO)

    def append_log(self, text, level="INFO"):
        color = "#22C55E"
        if level == "WARNING":
            color = "#F59E0B"
        elif level in ("ERROR", "CRITICAL"):
            color = "#EF4444"
        elif level == "ACTION":
            color = "#38BDF8"
        html = f"<span style='color:{color};'>[{level}]</span> {text}"
        if getattr(self, 'log_box', None) is None:
            return
        try:
            self.log_box.appendHtml(html)
            sb = self.log_box.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    def append_progress(self, text, is_step=False):
        color = "#FBBF24" if is_step else "#93C5FD"
        try:
            self.user_log_box.appendHtml(
                f"<span style='color:{color};'>{text}</span>")
            sb = self.user_log_box.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        self._root_layout = QVBoxLayout(central)
        root = self._root_layout
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        # ── Khối tool (top bar + bảng + tabs) — dùng chung cho 2 kiểu layout ──
        self.tool_root = QWidget()
        tl = QVBoxLayout(self.tool_root)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)
        tl.addWidget(self.create_top_control_bar())
        tl.addWidget(self.create_character_table())
        tl.addWidget(self.create_tabs(), stretch=1)

        self.compact_mode = False
        self.panel_window = None

        # ── Layout chuẩn: GAME 3/4 bên TRÁI | tool 1/4 bên PHẢI ──
        #   Bên trong khu game: MAIN chiếm 75% trên (đúng 1280x720 tuyệt đối)
        #   + dải 5 SUB chia đều 25% dưới (cửa sổ co theo ô, click vẫn scale).
        #   5 SUB = đúng sức chứa nhóm Dồn vàng khoá (1 trưởng + 5 phụ).
        self._dashboard_splitter = QSplitter(Qt.Horizontal)
        self._dashboard_splitter.setChildrenCollapsible(False)

        self.game_panel = QWidget()
        self.game_panel.setStyleSheet("background-color:#05050a;")
        self.game_panel.setMinimumWidth(GAME_FIXED_W)
        self.game_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        gp = QVBoxLayout(self.game_panel)
        gp.setContentsMargins(0, 0, 0, 0)
        gp.setSpacing(2)

        self.main_slot = GameSlot(
            "MAIN — chọn acc ở bảng bên phải để đưa lên đây")
        self.main_slot.setMinimumSize(GAME_FIXED_W, GAME_FIXED_H)
        gp.addWidget(self.main_slot, stretch=3)
        self.lbl_placeholder = self.main_slot.lbl

        self.sub_strip = QWidget()
        sh = QHBoxLayout(self.sub_strip)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(2)
        self.sub_slots = []
        for _i in range(5):
            slot = GameSlot(f"SUB {_i + 1}")
            slot.setMinimumHeight(80)
            slot.setToolTip(
                "Chỉ hiển thị acc phụ.\n"
                "Chuyển acc bằng radio ở cột [Tab] của bảng nhân vật.")
            sh.addWidget(slot, 1)
            self.sub_slots.append(slot)
        gp.addWidget(self.sub_strip, stretch=1)

        self._dashboard_splitter.addWidget(self.game_panel)
        self._dashboard_splitter.setStretchFactor(0, 3)
        self._dashboard_splitter.addWidget(self.tool_root)
        self._dashboard_splitter.setStretchFactor(1, 1)

        root.addWidget(self._dashboard_splitter, stretch=1)

        # Áp layout NGAY (trước show) để cửa sổ frameless mở thẳng maximized/
        # fullscreen, không chớp qua kích thước mặc định.
        self._setup_layout_mode()

    def create_top_control_bar(self):
        bar = QFrame()
        bar.setObjectName("topBar")
        outer = QVBoxLayout(bar)
        outer.setContentsMargins(6, 4, 6, 4)
        outer.setSpacing(4)

        # Hàng 1: tiêu đề + tài khoản
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(6)
        self.lbl_title = QLabel(
            f"<b>{APP_TITLE}</b> "
            f"<span style='color:#4CAF50;'>v{APP_VERSION}</span>")
        self.lbl_title.setObjectName("title")
        self.lbl_title.setToolTip(f"{APP_TITLE} v{APP_VERSION} — Bản PC Client")
        self.lbl_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row1.addWidget(self.lbl_title, stretch=1)

        role = "👑" if self.is_admin else "👤"
        self.lbl_user_info = QLabel(f"{role} <b>{self.username}</b>")
        self.lbl_user_info.setObjectName("badge")
        row1.addWidget(self.lbl_user_info)

        self.btn_logout = QPushButton("🚪")
        self.btn_logout.setObjectName("btnLogout")
        self.btn_logout.setToolTip("Đăng xuất")
        self.btn_logout.setMaximumWidth(34)
        self.btn_logout.clicked.connect(self._on_logout_clicked)
        row1.addWidget(self.btn_logout)

        self.btn_min = QPushButton("—")
        self.btn_min.setObjectName("btnMin")
        self.btn_min.setToolTip("Thu nhỏ tool xuống taskbar")
        self.btn_min.setMaximumWidth(30)
        self.btn_min.clicked.connect(self.showMinimized)
        row1.addWidget(self.btn_min)

        self.btn_exit = QPushButton("✕")
        self.btn_exit.setObjectName("btnExit")
        self.btn_exit.setToolTip("Thoát tool")
        self.btn_exit.setMaximumWidth(30)
        self.btn_exit.clicked.connect(self.close)
        row1.addWidget(self.btn_exit)
        outer.addLayout(row1)

        # Hàng 2: trạng thái + thao tác
        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(6)
        self.lbl_running_count = QLabel("🎮 0 acc")
        row2.addWidget(self.lbl_running_count)

        self.lbl_usage_time = QLabel("⏱️ 00:00:00")
        self.lbl_usage_time.setObjectName("timer")
        row2.addWidget(self.lbl_usage_time)
        row2.addStretch(1)

        self.btn_refresh = QPushButton("🔍 Quét")
        self.btn_refresh.setToolTip(
            "Quét cửa sổ game (mỗi cửa sổ = 1 acc) và ép mọi tab về đúng "
            "khung 1280x720")
        self.btn_refresh.clicked.connect(self.scan_windows)
        row2.addWidget(self.btn_refresh)

        self.btn_stop_all = QPushButton("⏹ Dừng")
        self.btn_stop_all.setObjectName("btnStop")
        self.btn_stop_all.setToolTip("Dừng tất cả acc đang auto")
        self.btn_stop_all.clicked.connect(self.stop_all_bots)
        row2.addWidget(self.btn_stop_all)
        outer.addLayout(row2)

        # Hàng 3: hạn license — còn bao nhiêu ngày + ngày kết thúc
        self.lbl_license = QLabel("")
        self.lbl_license.setStyleSheet("font-size:12px; padding:0 2px;")
        outer.addWidget(self.lbl_license)
        self._refresh_license_label()
        return bar

    def create_character_table(self):
        box = QGroupBox("🎮 Bảng nhân vật (mỗi cửa sổ game = 1 acc)")
        v = QVBoxLayout(box)
        v.setContentsMargins(4, 4, 4, 4)

        self.table = QTableWidget(0, len(TABLE_COLS))
        self.table.setHorizontalHeaderLabels(TABLE_COLS)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Fixed)
        hdr.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        hdr.setMinimumSectionSize(22)
        # Header chữ nhỏ + padding hẹp để "Trị liệu" hiện đủ chữ
        hdr.setStyleSheet(
            "QHeaderView::section { font-size:10px; padding:1px 2px; }")
        # Cột tick + Status vừa ĐÚNG chữ hiển thị (đo font thật của máy) →
        # nhường bề rộng còn lại cho cột Tên. Trước đây tổng bề rộng các cột
        # vượt khung làm cột Tên (Stretch) bị bóp còn ~22px nên tên nhân vật
        # gần như không hiện.
        hfont = QFont(hdr.font())
        hfont.setPixelSize(10)      # khớp font-size của header QSS bên trên
        hfm = QFontMetrics(hfont)
        sfont = QFont(self.table.font())
        sfont.setPixelSize(13)      # khớp font-size thân tool
        sfm = QFontMetrics(sfont)

        def _w(fm, text, pad, lo, hi):
            # Bề rộng = đúng chữ + padding; có chặn trên để máy dùng font
            # rộng cũng không ăn hết chỗ của cột Tên (Stretch).
            return min(hi, max(lo, fm.horizontalAdvance(text) + pad))

        for col, w in [(COL_TAB, 24), (COL_GOLD, 50),
                       (COL_HEAL, min(74, _w(hfm, "Trị liệu", 8, 40, 62)
                                      + 18)),
                       (COL_CYCLE, _w(hfm, "Chu kì", 8, 40, 50)),
                       (COL_STATUS, _w(sfm, "Chưa Bật Auto", 10, 80, 108)),
                       (COL_TRAIN, 46), (COL_ACTION, 70)]:
            self.table.setColumnWidth(col, w)
            hdr.setSectionResizeMode(col, QHeaderView.Fixed)

        # ⭐ Checkbox tổng "Trị liệu" nằm đè lên header cột Trị liệu (chữ
        # dồn phải nhường chỗ): tích = bật Trị liệu cho TẤT CẢ acc; chỉ tự
        # tích khi mọi acc đều tích (9/10 tích → để trống).
        heal_hdr = self.table.horizontalHeaderItem(COL_HEAL)
        if heal_hdr is not None:
            heal_hdr.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.chk_heal_all = QCheckBox(hdr)
        self.chk_heal_all.setFixedSize(13, 13)
        self.chk_heal_all.setStyleSheet("QCheckBox { background:transparent; }")
        self.chk_heal_all.setEnabled(False)   # bật lại khi bảng có acc
        self.chk_heal_all.setToolTip(
            "Bật/tắt Trị liệu cho TOÀN BỘ acc.\n"
            "Chỉ tự tích khi mọi acc đều tích — thiếu 1 acc là chưa tích.")
        self.chk_heal_all.toggled.connect(self._on_heal_all_toggled)
        hdr.sectionResized.connect(lambda *_: self._place_heal_header_cb())
        hdr.geometriesChanged.connect(self._place_heal_header_cb)
        self._place_heal_header_cb()
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setAlternatingRowColors(True)
        # Không cho chọn dòng: chỉ radio ở cột [Tab] mới đổi acc. Bấm vào
        # bất kỳ ô nào khác trên dòng (Tên, Vàng, Chu kì…) không đổi tab.
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        # Không cần kéo ngang: mọi nút luôn hiển thị trong 1/4 màn hình
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setWordWrap(False)
        # Đủ 6 dòng (header + 6 acc) không cần cuộn — nhóm Dồn vàng khoá
        # tối đa 1 trưởng + 5 phụ. Trước đây bảng chỉ được cấp ~5 dòng nên
        # acc thứ 6 phải bấm ▼ mới thấy.
        self.table.setMinimumHeight(212)
        self.table.setMaximumHeight(240)

        # ⭐ Nút cuộn gắn ở mép phải bảng (▲ trên, ▼ dưới): bấm là cuộn, không
        # cần lăn chuột — wheel trong vùng tool dễ lọt sang cửa sổ game MAIN.
        self.btn_scroll_up = QToolButton()
        self.btn_scroll_up.setText("▲")
        self.btn_scroll_up.setToolTip("Cuộn bảng nhân vật lên (giữ để cuộn tiếp)")
        self.btn_scroll_up.setFixedSize(22, 20)
        self.btn_scroll_up.setAutoRepeat(True)
        self.btn_scroll_up.setAutoRepeatDelay(400)
        self.btn_scroll_up.setAutoRepeatInterval(70)
        self.btn_scroll_up.clicked.connect(lambda: self._scroll_table(-1))
        self.btn_scroll_down = QToolButton()
        self.btn_scroll_down.setText("▼")
        self.btn_scroll_down.setToolTip("Cuộn bảng nhân vật xuống (giữ để cuộn tiếp)")
        self.btn_scroll_down.setFixedSize(22, 20)
        self.btn_scroll_down.setAutoRepeat(True)
        self.btn_scroll_down.setAutoRepeatDelay(400)
        self.btn_scroll_down.setAutoRepeatInterval(70)
        self.btn_scroll_down.clicked.connect(lambda: self._scroll_table(1))

        table_row = QHBoxLayout()
        table_row.setContentsMargins(0, 0, 0, 0)
        table_row.setSpacing(2)
        table_row.addWidget(self.table, 1)
        # Cột nút cao đúng bằng bảng → ▲ ở mép trên, ▼ ở mép dưới của bảng
        side_w = QWidget()
        side_w.setMaximumHeight(self.table.maximumHeight())
        side = QVBoxLayout(side_w)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(0)
        side.addWidget(self.btn_scroll_up)
        side.addStretch(1)
        side.addWidget(self.btn_scroll_down)
        table_row.addWidget(side_w)
        v.addLayout(table_row)

        # ── Dồn vàng khoá: 1 nhóm duy nhất (1 👑 trưởng + tối đa 5 phụ) ──
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 2, 0, 0)
        bar.setSpacing(6)
        self.chk_pool = QCheckBox("Dồn vàng khoá")
        self.chk_pool.setToolTip(
            "Bật = các acc trong nhóm dồn trang bị trong túi về acc "
            "nhóm trưởng; chỉ trưởng bán đồ.\n"
            "Acc ngoài nhóm (vd acc 7) vẫn chạy bình thường.")
        self.chk_pool.stateChanged.connect(self._on_pool_toggled)
        bar.addWidget(self.chk_pool)
        self.btn_pool_cfg = QPushButton("⚙ Cấu hình")
        self.btn_pool_cfg.setToolTip("Chọn nhóm trưởng + tối đa 5 acc phụ")
        self.btn_pool_cfg.clicked.connect(self._open_pool_config)
        bar.addWidget(self.btn_pool_cfg)
        self.lbl_pool = QLabel("Chưa chọn nhóm — bấm ⚙ Cấu hình")
        self.lbl_pool.setStyleSheet("color:#94A3B8; font-size:12px;")
        # Không đòi rộng theo độ dài tên acc — bảng nhân vật luôn vừa panel.
        self.lbl_pool.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_pool.setMinimumWidth(0)
        bar.addWidget(self.lbl_pool, 1)
        v.addLayout(bar)

        sb = self.table.verticalScrollBar()
        sb.valueChanged.connect(self._update_scroll_buttons)
        sb.rangeChanged.connect(self._update_scroll_buttons)
        self._update_scroll_buttons()
        return box

    def _scroll_table(self, direction):
        """Cuộn bảng nhân vật đúng 1 dòng, không đụng tới cửa sổ game."""
        if getattr(self, 'table', None) is None:
            return
        sb = self.table.verticalScrollBar()
        step = 1
        if self.table.verticalScrollMode() == QAbstractItemView.ScrollPerPixel:
            step = self.table.verticalHeader().defaultSectionSize() or 30
        sb.setValue(sb.value() + direction * step)

    def _update_scroll_buttons(self, *_):
        if getattr(self, 'btn_scroll_up', None) is None:
            return
        sb = self.table.verticalScrollBar()
        self.btn_scroll_up.setEnabled(sb.value() > sb.minimum())
        self.btn_scroll_down.setEnabled(sb.value() < sb.maximum())

    def create_tabs(self):
        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self.create_tab_main_activity(),
                               "🎯 Hoạt động chính")
        self.tab_widget.addTab(self.create_tab_chart(), "📈 Biểu đồ Vàng")
        self.tab_widget.addTab(self.create_tab_initial(),
                               "⚙ Action & sync")
        return self.tab_widget

    def create_tab_initial(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        box = QGroupBox("🔢 Nhấn ngầm nút số 1")
        g = QGridLayout(box)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(6)
        # Tick gắn THEO TỪNG màn hình: chọn màn hình ở ô bên cạnh, tick/bỏ
        # tick chỉ đổi màn hình đang chọn. Màn hình đã tick được nhớ riêng
        # và vẫn nhấn ngầm dù không phải tab đang xem.
        self.chk_auto_one = QCheckBox("Nhấn ngầm số 1")
        self.chk_auto_one.setToolTip(
            "Tích = bấm NGẦM ô kỹ năng số 1 — góc phải thanh phím tắt, "
            "dưới nút AUTO (1152,198 hệ 720) cho MÀN HÌNH đang "
            "chọn bên cạnh.\nMỗi màn hình nhớ riêng: đã tích thì giữ tích, "
            "màn hình chưa setting thì ô tick trống.\n"
            "Click nền — không chiếm chuột, không cần focus.")
        self.chk_auto_one.toggled.connect(self._on_auto_one_toggled)
        g.addWidget(self.chk_auto_one, 0, 0)
        g.addWidget(QLabel("🎮 Màn hình:"), 0, 1)
        self.cb_auto_one_win = QComboBox()
        self.cb_auto_one_win.setMinimumWidth(120)
        # Danh sách xổ xuống rộng hơn ô chọn để đọc đủ "Sub2 — blUEsK (0x…)".
        self.cb_auto_one_win.view().setMinimumWidth(300)
        self.cb_auto_one_win.currentIndexChanged.connect(
            self._on_auto_one_win_changed)
        g.addWidget(self.cb_auto_one_win, 0, 2)
        g.addWidget(QLabel("⏱ Khoảng cách:"), 1, 0)
        self.spin_auto_one = QDoubleSpinBox()
        self.spin_auto_one.setRange(0.5, 3600.0)
        self.spin_auto_one.setDecimals(1)
        self.spin_auto_one.setSingleStep(0.5)
        self.spin_auto_one.setValue(5.0)
        self.spin_auto_one.setSuffix(" giây")
        self.spin_auto_one.setButtonSymbols(QSpinBox.NoButtons)
        self.spin_auto_one.valueChanged.connect(
            self._on_auto_one_interval_changed)
        g.addWidget(self.spin_auto_one, 1, 2)
        self.lbl_auto_one = QLabel("")
        self.lbl_auto_one.setWordWrap(True)
        self.lbl_auto_one.setStyleSheet("color:#94A3B8; font-size:12px;")
        g.addWidget(self.lbl_auto_one, 2, 0, 1, 3)
        lay.addWidget(box)

        box2 = QGroupBox("🔗 Đồng bộ màn hình con")
        v2 = QVBoxLayout(box2)
        # Tick = MỌI acc con đang có trong bảng lấy Trị liệu / Chu kì /
        # Tổ đội theo màn hình chính (tab đang hiển thị); đổi setting ở
        # màn hình chính khi đang tick thì acc con đổi theo ngay.
        self.chk_sync_cfg = QCheckBox(
            "Đồng bộ setting màn hình con theo màn hình chính")
        self.chk_sync_cfg.setToolTip(
            "Tích = toàn bộ acc con đã setting trong bảng nhận Trị liệu / "
            "Chu kì / Tổ đội của MÀN HÌNH CHÍNH (tab đang hiển thị).\n"
            "Đang tích mà đổi setting ở màn hình chính → acc con đổi theo.")
        self.chk_sync_cfg.toggled.connect(self._on_sync_cfg_toggled)
        v2.addWidget(self.chk_sync_cfg)
        self.btn_sync_cfg = QPushButton("🔗 Thiết lập đồng bộ…")
        self.btn_sync_cfg.setToolTip(
            "Tick các màn hình nhận lệnh đồng bộ + chọn đúng 1 "
            "'Người điều khiển' (màn hình tham chiếu).")
        self.btn_sync_cfg.clicked.connect(self._open_sync_config)
        v2.addWidget(self.btn_sync_cfg)
        # Chat hội tụ + bật đồng bộ đa cửa sổ của CHÍNH GAME ("Điều khiển
        # đồng bộ PC") cho các acc đã tick ở dialog trên: trưởng gửi vị trí
        # lên Đoàn; phụ dán lệnh + click link chạy về sát trưởng, bỏ tích
        # 'Chạm để di chuyển' + Bật Sync; trưởng 'Đặt cửa sổ này điều khiển'.
        # Dùng khi các acc KHÔNG bấm Play (chuẩn bị đi Phó Bản). Click ngầm.
        self.btn_window_sync = QPushButton("🎥 Đồng bộ góc nhìn in-game")
        self.btn_window_sync.setToolTip(
            "Chat hội tụ + bật 'Điều khiển đồng bộ PC' của game cho các "
            "acc đã tick ở '🔗 Thiết lập đồng bộ…':\n"
            "• Acc trưởng: gửi vị trí hiện tại lên kênh Đoàn.\n"
            "• Acc phụ: dán lệnh + click dòng chat mới nhất để chạy về sát "
            "trưởng, rồi bỏ tích 'Chạm để di chuyển' + Lưu + Bật Sync.\n"
            "• Acc trưởng sau cùng: tích 'Chạm để di chuyển' + 'Đặt cửa sổ "
            "này điều khiển'.\n"
            "Sau đó thao tác ở acc trưởng (di chuyển/xoay) sẽ nhân bản "
            "sang các acc phụ.\nClick ngầm, KHÔNG chiếm chuột. "
            "Chỉ chạy cho acc đang KHÔNG Play.")
        self.btn_window_sync.clicked.connect(self._run_window_sync)
        v2.addWidget(self.btn_window_sync)
        self.lbl_sync = QLabel("")
        self.lbl_sync.setWordWrap(True)
        self.lbl_sync.setStyleSheet("color:#94A3B8; font-size:12px;")
        v2.addWidget(self.lbl_sync)
        lay.addWidget(box2)

        self._auto_one_timer = QTimer(self)
        self._auto_one_timer.setTimerType(Qt.CoarseTimer)
        self._auto_one_timer.timeout.connect(self._auto_one_tick)
        self._refresh_auto_one_combo()
        lay.addStretch(1)
        return w

    def create_tab_main_activity(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        cfg = QGroupBox("⚙️ Cấu hình chuỗi Auto")
        g = QGridLayout(cfg)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(6)

        # ⭐ Mode cố định "Tại bãi" (giống bản LD) — bỏ toàn bộ cấu hình
        # map/bãi/lệnh @GOTO thừa; Trị liệu / Chu kì chỉnh ở bảng, Tổ đội
        # ở vùng cấu hình ngay dưới (tick theo cửa sổ đang chọn).
        lbl_mode = QLabel("Tại bãi")
        lbl_mode.setStyleSheet(
            "color:#22C55E; font-weight:bold; font-size:13px;"
            "background-color:#14532D; padding:5px 12px; border-radius:4px;"
            "border:1px solid #22C55E;")
        lbl_mode.setMaximumWidth(120)
        g.addWidget(QLabel("🎯 Mode:"), 0, 0)
        g.addWidget(lbl_mode, 0, 1)

        self.cb_config_win = QComboBox()
        self.cb_config_win.currentIndexChanged.connect(self._on_config_win_changed)
        g.addWidget(QLabel("🎮 Cửa sổ:"), 0, 2)
        g.addWidget(self.cb_config_win, 0, 3)

        # Tổ đội: tick cho CỬA SỔ đang chọn → tự mời người chơi vào đội
        # trong lúc train. Lời mời tuỳ chỉnh riêng từng acc (nút ✏ mở popup).
        self.chk_team_cfg = QCheckBox("Tổ đội (mời người chơi vào đội)")
        self.chk_team_cfg.setToolTip(
            "Tích = cửa sổ đang chọn tự kiểm tra đội và mời người chơi vào "
            "tổ đội khi train (mỗi 20–60s, khi đội chưa đủ 6 người).\n"
            "Mỗi acc nhớ riêng; lời mời cũng đặt riêng bằng nút ✏.")
        self.chk_team_cfg.stateChanged.connect(self._on_team_cfg_changed)
        g.addWidget(self.chk_team_cfg, 1, 0, 1, 2)
        self.btn_team_text = QPushButton("✏ Lời mời…")
        self.btn_team_text.setToolTip(
            "Sửa lời mời Tổ đội của cửa sổ đang chọn (gửi lên kênh Thế Giới)")
        self.btn_team_text.clicked.connect(self._edit_team_text)
        g.addWidget(self.btn_team_text, 1, 2, 1, 2)

        self.lbl_hint = QLabel(
            "<span style='color:#94A3B8;'>"
            "※ Mode 'Tại bãi' — nhân vật đã ở bãi, chạy cày ngay. "
            "Trị liệu / Chu kì chỉnh trực tiếp trong bảng ở trên."
            "</span>")
        self.lbl_hint.setWordWrap(True)
        g.addWidget(self.lbl_hint, 2, 0, 1, 4)

        lay.addWidget(cfg)

        prog = QGroupBox("📋 Tiến trình hoạt động")
        pv = QVBoxLayout(prog)
        pv.setContentsMargins(4, 4, 4, 4)
        self.user_log_box = QPlainTextEdit()
        self.user_log_box.setReadOnly(True)
        self.user_log_box.setMaximumHeight(120)
        self.user_log_box.setMaximumBlockCount(600)
        self.user_log_box.setStyleSheet(
            "background-color:#0f172a; color:#93c5fd; border:1px solid #1E40AF;"
            "border-radius:5px; font-family:Consolas,monospace; font-size:12px;")
        pv.addWidget(self.user_log_box)
        lay.addWidget(prog)

        # Nhật ký kỹ thuật chỉ dành cho Admin — user thường ẩn hẳn để panel
        # gọn và không lộ chi tiết toạ độ/phase.
        self.log_box = None
        if self.is_admin:
            log = QGroupBox("📜 Nhật ký chi tiết (Admin)")
            lv = QVBoxLayout(log)
            lv.setContentsMargins(4, 4, 4, 4)
            self.log_box = QPlainTextEdit()
            self.log_box.setReadOnly(True)
            self.log_box.setMaximumBlockCount(2000)
            # Nhỏ lại một chút (yêu cầu 24/11) để nhường chỗ cho bảng nhân
            # vật đủ 6 dòng; vẫn đủ ~15 dòng log gần nhất.
            self.log_box.setMinimumHeight(140)
            self.log_box.setMaximumHeight(250)
            self.log_box.setStyleSheet(
                "background-color:#0a0f0a; color:#22C55E;"
                "border:1px solid #2f6f4f; border-radius:5px;"
                "font-family:Consolas,monospace; font-size:12px;")
            lv.addWidget(self.log_box)
            lay.addWidget(log)
            lay.addStretch(1)
        else:
            lay.addStretch(1)
        return w

    def create_tab_chart(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)

        top = QHBoxLayout()
        top.addWidget(QLabel("<b>📈 Acc:</b>"))
        self.cb_chart = QComboBox()
        self.cb_chart.setMinimumWidth(120)
        self.cb_chart.currentIndexChanged.connect(self._on_chart_changed)
        top.addWidget(self.cb_chart, stretch=1)
        lay.addLayout(top)

        self.chart_widget = LineChartWidget()
        lay.addWidget(self.chart_widget, stretch=1)

        stats = QGroupBox("📊 Thông số cày vàng")
        sv = QVBoxLayout(stats)
        self.lbl_stats = QLabel("")
        self.lbl_stats.setTextFormat(Qt.RichText)
        self.lbl_stats.setStyleSheet("font-size:13px; color:#D4D4D8; padding:8px;")
        sv.addWidget(self.lbl_stats)
        lay.addWidget(stats)
        return w

    def _center_widget(self, w):
        c = QWidget()
        l = QHBoxLayout(c)
        l.setContentsMargins(0, 0, 0, 0)
        l.setAlignment(Qt.AlignCenter)
        l.addWidget(w)
        return c

    def _short_id(self, hwnd):
        # Hiển thị ĐẦY ĐỦ handle: cắt 16 bit làm 2 cửa sổ khác nhau
        # (0x1604CC và 0x604CC) cùng hiện "04CC" → trùng tên acc.
        return f"{int(hwnd):X}"

    def _acc_label(self, hwnd):
        name = self.account_names.get(hwnd) or ""
        base = f"0x{self._short_id(hwnd)}"
        return f"{name} ({base})" if name else base

    def _hwnd_for_emu(self, emu_id):
        return self.emu_hwnd.get(emu_id)
