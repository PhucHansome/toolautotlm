"""Hop thoai thong bao / xac nhan / tong ket vang.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UIPopup:
    def _place_popup(self, msg):
        """Đặt popup ngay trên panel tool, KHÔNG đè lên cửa sổ game.

        Popup là cửa sổ topmost; cửa sổ game cũng topmost và được arranger
        đưa lên mỗi 100ms, nên nếu để popup nằm trong vùng 1280x720 game
        sẽ bị game che/nháy. Neo popup vào panel tool để luôn hiển thị
        cùng client.
        """
        try:
            msg.adjustSize()
            anchor = self.panel_window if (
                self.compact_mode and self.panel_window is not None
            ) else self.tool_root
            # Không cho popup rộng hơn panel tool → không tràn sang vùng game
            max_w = max(320, anchor.width() - 16)
            if msg.width() > max_w:
                msg.setMaximumWidth(max_w)
                msg.adjustSize()
            top_left = anchor.mapToGlobal(QPoint(0, 0))
            x = top_left.x() + max(0, (anchor.width() - msg.width()) // 2)
            y = top_left.y() + max(0, (anchor.height() - msg.height()) // 3)
            scr = QApplication.primaryScreen()
            if scr is not None:
                avail = scr.availableGeometry()
                x = min(max(avail.left() + 8, x),
                        avail.right() - msg.width() - 8)
                y = min(max(avail.top() + 8, y),
                        avail.bottom() - msg.height() - 8)
            msg.move(x, y)
        except Exception:
            pass

    def _exec_popup(self, msg):
        """Hiện QMessageBox NỔI TRÊN cửa sổ game + neo vào panel tool.

        Cửa sổ game là topmost nên popup thường (không topmost) bị che;
        ngoài ra arranger đẩy game lên mỗi 100ms → bật _modal_popup để
        arranger tạm ngừng đụng z-order trong lúc popup mở.
        """
        msg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self._place_popup(msg)
        self._modal_popup = True
        try:
            return msg.exec_()
        finally:
            self._modal_popup = False
            msg.deleteLater()

    def _info_popup(self, title, text, icon=QMessageBox.Information,
                    informative=""):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        if informative:
            msg.setInformativeText(informative)
        msg.setStandardButtons(QMessageBox.Ok)
        return self._exec_popup(msg)

    def _ask_yes_no(self, title, text, informative="",
                    icon=QMessageBox.Question, default=QMessageBox.No):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        if informative:
            msg.setInformativeText(informative)
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.setDefaultButton(default)
        return self._exec_popup(msg) == QMessageBox.Yes

    def _show_all_money_summary(self, header="ĐÃ DỪNG AUTO TẤT CẢ",
                                only=None):
        """Popup tổng kết vàng.

        only=None  → dừng tất cả: gộp toàn bộ money_summary.
        only={hwnd} → dừng nhóm (tab trưởng): chỉ gộp thành viên nhóm và
        chỉ xoá các dòng đã hiện, phần còn lại giữ cho lần tổng kết sau.
        """
        keys = ([h for h in self.money_summary if h in only]
                if only is not None else list(self.money_summary))
        if not keys:
            self._info_popup(
                "⏹ Đã dừng tất cả" if only is None
                else "⏹ Đã dừng cả nhóm",
                f"{header.lower()}.\n\n"
                "(Chưa có dữ liệu vàng để tổng kết)")
            return

        keys.sort(key=self._short_id)
        lines = []
        grand_total = 0
        for hwnd in keys:
            info = self.money_summary[hwnd]
            total = info['total']
            cycles = info['cycles']
            grand_total += total
            color = "#22C55E" if total > 0 else (
                "#EF4444" if total < 0 else "#94A3B8")
            lines.append(
                f"• <b>{self._acc_label(hwnd)}</b> — {cycles} chu kỳ: "
                f"<span style='color:{color}; font-weight:bold;'>"
                f"+{format_money(total)}</span>")

        gt_color = "#FBBF24" if grand_total > 0 else "#94A3B8"
        body = (
            f"<b style='color:#22C55E;'>{header}</b><br>"
            f"<span style='color:#94A3B8;'>Tổng {len(keys)} "
            f"tài khoản</span><br><br>"
            + "<br>".join(lines)
            + f"<br><br><b style='color:{gt_color}; font-size:15px;'>"
              f"GRAND TOTAL: +{format_money(grand_total)}</b>")

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle("💰 Tổng Kết Đãi Vàng")
        msg.setTextFormat(Qt.RichText)
        msg.setText(body)
        msg.setStandardButtons(QMessageBox.Ok)
        self._exec_popup(msg)
        for hwnd in keys:
            self.money_summary.pop(hwnd, None)

    def _show_money_summary_popup(self, hwnd):
        info = self.money_summary.pop(hwnd, None)
        if info is None:
            return
        total = info['total']
        cycles = info['cycles']
        color = "#22C55E" if total > 0 else (
            "#EF4444" if total < 0 else "#94A3B8")

        if cycles == 0:
            body = (f"Acc <b>{self._acc_label(hwnd)}</b><br><br>"
                    f"<span style='color:#94A3B8;'>Chưa trải qua chu kỳ bán "
                    f"nào.</span>")
        else:
            body = (f"<b>Acc:</b> {self._acc_label(hwnd)}<br>"
                    f"<b>Số chu kỳ:</b> {cycles}<br><br>"
                    f"<b style='color:{color}; font-size:16px;'>"
                    f"TỔNG: +{format_money(total)}</b>")

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle("💰 Tổng Kết Vàng")
        msg.setTextFormat(Qt.RichText)
        msg.setText(body)
        msg.setStandardButtons(QMessageBox.Ok)
        self._exec_popup(msg)
