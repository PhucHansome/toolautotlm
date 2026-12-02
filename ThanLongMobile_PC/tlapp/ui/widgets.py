"""Widget tu ve: marquee, slot game, overlay, panel, chart.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.context import *  # noqa: F401,F403


class MarqueeLabel(QWidget):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setMinimumHeight(22)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.label = QLabel(text, self)
        self.label.setStyleSheet(
            "color:#22C55E; font-weight:bold; font-size:13px;"
            "background:transparent;")
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._text = text
        self.label.adjustSize()
        self.offset_x = self.width()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.timer.start(30)

    def setText(self, text):
        if text == self._text:
            return
        self._text = text
        self.label.setText(text)
        self.label.adjustSize()

    def text(self):
        return self._text

    def _step(self):
        w, tw = self.width(), self.label.width()
        if w <= 0 or tw <= 0:
            return
        self.offset_x -= 2
        if self.offset_x < -tw:
            self.offset_x = w
        self.label.move(self.offset_x, (self.height() - self.label.height()) // 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.offset_x = self.width()
        self._step()


class GameSlot(QFrame):
    """Khung nền cho 1 ô game.

    Ô SUB chỉ HIỂN THỊ nội dung acc phụ (mirror PrintWindow). Chuyển acc
    thực hiện bằng radio ở cột [Tab] của bảng nhân vật — bấm vào ô game
    không còn đổi cửa sổ nữa.

    Game PC không co nhỏ được (Unity luôn ép 1280x720) nên không thể nhét
    cửa sổ thật vào ô SUB. Thay vào đó mirror nội dung cửa sổ (PrintWindow)
    vào ô để vẫn nhìn thấy giao diện game của acc phụ.
    """

    _LBL_EMPTY = "color:#565b66; font-size:11px; background:transparent;"
    _LBL_BADGE = ("color:#E5E7EB; font-size:11px; background:rgba(0,0,0,170);"
                  " padding:2px 6px; border-radius:3px;")

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("gameslot")
        self.setStyleSheet(
            "QFrame#gameslot { background-color:#06060a;"
            " border:1px dashed #2c2e33; }")
        self.slot_hwnd = None
        self.preview_hwnd = None
        self._pix = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = QLabel(self)
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setStyleSheet("background:#05050a;")
        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.view.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.view)
        self.lbl = QLabel(title, self)
        self.lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl.setStyleSheet(self._LBL_EMPTY)

    def set_preview(self, hwnd, pixmap):
        self.preview_hwnd = hwnd
        self._pix = pixmap
        self._relayout()
        self._apply_pixmap()

    def clear_preview(self, hwnd=None):
        if hwnd is not None and self.preview_hwnd not in (None, hwnd):
            return
        self.preview_hwnd = None
        self._pix = None
        self.view.clear()
        self._relayout()

    def _relayout(self):
        if self._pix is None:
            self.lbl.setStyleSheet(self._LBL_EMPTY)
            self.lbl.setAlignment(Qt.AlignCenter)
            self.lbl.setGeometry(0, 0, self.width(), self.height())
            return
        self.lbl.setStyleSheet(self._LBL_BADGE)
        self.lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl.adjustSize()
        self.lbl.move(4, 4)

    def _apply_pixmap(self):
        if self._pix is None or self.width() <= 2 or self.height() <= 2:
            return
        self.view.setPixmap(self._pix.scaled(
            self.width(), self.height(), Qt.KeepAspectRatio,
            Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()
        self._apply_pixmap()


class GameOverlay(QWidget):
    """Lớp phủ chỉ để HIỂN THỊ: viền xanh + badge + dòng chữ chạy.

    Topmost + click-through ở mức OS (WS_EX_TRANSPARENT) → không chặn chuột,
    không giành focus, bot vẫn điều khiển nhân vật bình thường.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint
                            | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self._bg_frame = QFrame(self)
        self._bg_frame.setStyleSheet(
            "QFrame { background-color: rgba(0,0,0,0);"
            " border: 2px solid rgba(76,175,80,210); }")
        self._bg_frame.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.lbl_status = QLabel("🔄 ĐANG AUTO", self)
        self.lbl_status.setStyleSheet(
            "QLabel { background-color: rgba(34,197,94,230); color:white;"
            " font-weight:bold; font-size:13px; padding:3px 10px;"
            " border-radius:4px; }")
        self.lbl_status.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_status.move(8, 8)

        self.lbl_marquee = MarqueeLabel("🔥 Tool đang hoạt động... 🔥", self)
        self.lbl_marquee.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_marquee.setStyleSheet(
            "QWidget { background-color: rgba(15,23,42,225);"
            " border-bottom: 2px solid #22C55E; }")

    def apply_click_through(self):
        """Cho chuột THẬT xuyên qua overlay ở mức Windows."""
        if win32gui is None:
            return
        try:
            hwnd = int(self.winId())
            ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            ex |= win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
            ex |= win32con.WS_EX_NOACTIVATE
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex)
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self.apply_click_through()

    def resizeEvent(self, event):
        self._bg_frame.setGeometry(0, 0, self.width(), self.height())
        self.lbl_status.adjustSize()
        self.lbl_status.move(8, 8)
        x_start = 200
        marquee_w = max(120, self.width() - x_start - 40)
        self.lbl_marquee.setGeometry(x_start, 6, marquee_w, 22)
        super().resizeEvent(event)


class FloatingToolPanel(QWidget):
    COLLAPSED_W = 34

    def __init__(self, inner, parent=None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint
                         | Qt.WindowStaysOnTopHint)
        self._inner = inner
        self._normal_w = PANEL_MIN_W
        self._collapsed = False
        self._drag_off = None
        self.setStyleSheet(DARK_QSS)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.bar = QFrame()
        self.bar.setStyleSheet("background:#15161a; border-bottom:1px solid #2f6f4f;")
        bl = QHBoxLayout(self.bar)
        bl.setContentsMargins(2, 2, 2, 2)
        bl.setSpacing(4)
        self.btn_collapse = QPushButton("◀")
        self.btn_collapse.setFixedWidth(26)
        self.btn_collapse.setToolTip("Thu gọn / mở panel tool")
        self.btn_collapse.clicked.connect(self.toggle_collapsed)
        bl.addWidget(self.btn_collapse)
        self.lbl_title = QLabel("GoldTLM — Panel")
        self.lbl_title.setStyleSheet("color:#7fd8a8; font-weight:bold;")
        bl.addWidget(self.lbl_title)
        bl.addStretch()
        lay.addWidget(self.bar)
        lay.addWidget(inner, stretch=1)

    def toggle_collapsed(self):
        self._collapsed = not self._collapsed
        if self._collapsed:
            self._inner.setVisible(False)
            self.lbl_title.setVisible(False)
            self.btn_collapse.setText("▶")
            self.setFixedWidth(self.COLLAPSED_W)
        else:
            self.lbl_title.setVisible(True)
            self._inner.setVisible(True)
            self.btn_collapse.setText("◀")
            self.setMinimumWidth(30)
            self.setMaximumWidth(16777215)
            self.resize(self._normal_w, self.height())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.pos().y() <= 30:
            self._drag_off = event.globalPos() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_off is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_off)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_off = None
        super().mouseReleaseEvent(event)


class LineChartWidget(QWidget):
    """Widget tự vẽ biểu đồ đường (giờ, vàng) — port từ bản LD.

    Trục Y theo nấc 100 vàng (0→100→200→300…, luôn chừa 1 nấc trên dữ
    liệu). Rê chuột lên điểm nào hiện tooltip thời điểm + số vàng của
    lượt đó (chốt 29/11, user).
    """

    HOVER_RADIUS_PX = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = []
        self._hover_idx = None
        self.setMinimumHeight(260)
        self.setMouseTracking(True)
        self.setStyleSheet("background-color:#18181B; border-radius:8px;")

    def setData(self, data):
        self.data = list(data or [])
        self._hover_idx = None
        self.update()

    @staticmethod
    def _y_axis(max_y_data):
        """Nấc 100 vàng; vượt ~12 nhãn thì nới bước (200/500/1000…)."""
        for step in (100, 200, 500, 1000, 2000, 5000, 10000, 20000,
                     50000, 100000):
            levels = int(max_y_data // step) + 1
            if levels <= 12:
                return step * levels, step
        return 100000 * (int(max_y_data // 100000) + 1), 100000

    def _geometry(self):
        w, h = self.width(), self.height()
        ml, mb, mt, mr = 80, 40, 20, 30
        max_data_x = max([d[0] for d in self.data]) if self.data else 0.0
        if max_data_x <= 1.0:
            max_x, step_x = 1.0, 0.2
        else:
            raw_step = max_data_x / 5.0
            if raw_step <= 1:
                step_x = 1
            elif raw_step <= 6:
                step_x = 6
            elif raw_step <= 12:
                step_x = 12
            elif raw_step <= 24:
                step_x = 24
            else:
                step_x = math.ceil(raw_step / 24.0) * 24
            max_x = math.ceil(max_data_x / step_x) * step_x
            if max_x == max_data_x:
                max_x += step_x
        max_y_data = max([d[1] for d in self.data] + [0])
        max_y, step_y = self._y_axis(max_y_data)
        return {'w': w, 'h': h, 'ml': ml, 'mb': mb, 'mt': mt, 'mr': mr,
                'max_x': max_x, 'step_x': step_x,
                'max_y': max_y, 'step_y': step_y}

    @staticmethod
    def _px(geo, x_val, y_val):
        w, h = geo['w'], geo['h']
        px = geo['ml'] + ((x_val - 0.0) / geo['max_x']) * (
            w - geo['ml'] - geo['mr'])
        py = h - geo['mb'] - (y_val / geo['max_y']) * (
            h - geo['mt'] - geo['mb'])
        return px, py

    def _nearest_idx(self, pos):
        if not self.data:
            return None
        geo = self._geometry()
        best, best_d = None, self.HOVER_RADIUS_PX
        for i, (x_val, y_val) in enumerate(self.data):
            if x_val < 0 or x_val > geo['max_x']:
                continue
            px, py = self._px(geo, x_val, y_val)
            d = math.hypot(pos.x() - px, pos.y() - py)
            if d <= best_d:
                best, best_d = i, d
        return best

    def mouseMoveEvent(self, event):
        idx = self._nearest_idx(event.pos())
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover_idx is not None:
            self._hover_idx = None
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        geo = self._geometry()
        w, h = geo['w'], geo['h']
        ml, mb, mt, mr = geo['ml'], geo['mb'], geo['mt'], geo['mr']
        max_x, step_x = geo['max_x'], geo['step_x']
        max_y, step_y = geo['max_y'], geo['step_y']

        painter.fillRect(0, 0, w, h, QColor("#18181B"))

        if not self.data:
            painter.setPen(QColor("#71717A"))
            painter.drawText(0, 30, w, 30, Qt.AlignCenter,
                             "Chưa có dữ liệu giao dịch (đang chờ chu kỳ bán đầu tiên...)")

        # Lưới ngang theo TỪNG nấc vàng (100/200/300…) thay vì chia 5
        # phần của trần bucket cũ.
        painter.setPen(QPen(QColor("#27272A"), 1))
        for i in range(int(round(max_y / step_y)) + 1):
            y_val = int(i * step_y)
            y_pos = int(h - mb - ((h - mt - mb) * (y_val / max_y)))
            painter.drawLine(ml, y_pos, w - mr, y_pos)
            painter.setPen(QColor("#A1A1AA"))
            y_str = f"{y_val // 1000}k" if y_val >= 1000 else str(y_val)
            painter.drawText(5, y_pos + 5, y_str)
            painter.setPen(QPen(QColor("#27272A"), 1))

        num_ticks = int(max_x / step_x) + 1
        for i in range(num_ticks):
            x_val = i * step_x
            x_pos = int(ml + ((w - ml - mr) * (x_val / max_x)))
            painter.drawLine(x_pos, mt, x_pos, h - mb)
            painter.setPen(QColor("#A1A1AA"))
            total_minutes = int(x_val * 60)
            painter.drawText(x_pos - 15, h - 10,
                             f"{total_minutes // 60:02d}:{total_minutes % 60:02d}")
            painter.setPen(QPen(QColor("#27272A"), 1))

        painter.setPen(QPen(QColor("#F59E0B"), 2))
        points = []
        for x_val, y_val in self.data:
            if x_val < 0 or x_val > max_x:
                continue
            px, py = self._px(geo, x_val, y_val)
            points.append(QPointF(px, py))

        if len(points) > 1:
            painter.drawPolyline(*points)
        if points:
            painter.setBrush(QColor("#F59E0B"))
            painter.setPen(QPen(QColor("#F59E0B"), 2))
            painter.drawEllipse(points[-1], 4, 4)

        if self._hover_idx is not None and 0 <= self._hover_idx < len(self.data):
            self._paint_hover(painter, geo)

    def _paint_hover(self, painter, geo):
        x_val, y_val = self.data[self._hover_idx]
        w, h = geo['w'], geo['h']
        px, py = self._px(geo, x_val, y_val)

        # Đường dóng dọc + điểm nhấn.
        painter.setPen(QPen(QColor("#52525B"), 1, Qt.DashLine))
        painter.drawLine(int(px), geo['mt'], int(px), h - geo['mb'])
        painter.setPen(QPen(QColor("#FBBF24"), 2))
        painter.setBrush(QColor("#18181B"))
        painter.drawEllipse(QPointF(px, py), 5, 5)

        total_minutes = int(x_val * 60)
        lines = [f"{total_minutes // 60:02d}:{total_minutes % 60:02d}",
                 f"Tổng: {int(y_val):,} vàng"]
        if self._hover_idx > 0:
            delta = int(y_val - self.data[self._hover_idx - 1][1])
            if delta:
                lines.append(f"Lượt này: {'+' if delta > 0 else ''}"
                             f"{delta:,} vàng")

        font = QFont(painter.font())
        font.setPointSize(8)
        painter.setFont(font)
        fm = painter.fontMetrics()
        box_w = max(fm.boundingRect(s).width() for s in lines) + 16
        box_h = fm.height() * len(lines) + 10
        bx = px + 12
        if bx + box_w > w - 4:
            bx = px - 12 - box_w
        by = py - box_h - 8
        if by < 4:
            by = py + 12

        painter.setPen(QPen(QColor("#3F3F46"), 1))
        painter.setBrush(QColor("#27272A"))
        painter.drawRoundedRect(int(bx), int(by), int(box_w),
                                int(box_h), 6, 6)
        painter.setPen(QColor("#F4F4F5"))
        ty = by + 5 + fm.ascent()
        for s in lines:
            painter.drawText(int(bx) + 8, int(ty), s)
            ty += fm.height()


__all__ = [n for n in dir() if not n.startswith('__')]
