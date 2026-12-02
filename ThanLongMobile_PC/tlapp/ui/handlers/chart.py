"""Bieu do vang + thong so hieu nang.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.kernel import *  # noqa: F401,F403


class UIChart:
    def _on_chart_changed(self, idx):
        if idx < 0:
            return
        hwnd = self.cb_chart.itemData(idx)
        self._update_chart(hwnd)

    def _update_chart(self, hwnd=None):
        if not hasattr(self, 'chart_widget'):
            return
        if hwnd is None:
            self.chart_widget.setData([])
            self.lbl_stats.setText("Chưa có dữ liệu")
            return

        data = self.account_money_history.get(hwnd, [])
        self.chart_widget.setData(data)

        # history lưu theo VÀNG → mọi thống kê bên dưới cùng đơn vị.
        current_money = money_in_vang(self.account_money_earned.get(hwnd, 0))
        start_time = self.account_start_times.get(hwnd)
        self.lbl_stats.setTextFormat(Qt.RichText)

        if not start_time:
            self.lbl_stats.setText(self._stats_html(0, 0, 0, 0, 0, 0))
            return

        elapsed_sec = int(time.time() - start_time)
        elapsed_hours = elapsed_sec / 3600.0
        speed = current_money / elapsed_hours if elapsed_hours > 0 else 0.0
        num_sells = max(0, len(data) - 1)

        current_hour = data[-1][0] if data else 0.0
        money_24h_ago = 0
        sells_24h = 0
        for t, m in data:
            if t >= current_hour - 24.0:
                sells_24h += 1
            else:
                money_24h_ago = m
        if data and sells_24h > 0:
            sells_24h -= 1
        money_24h = current_money - money_24h_ago

        self.lbl_stats.setText(self._stats_html(
            current_money, speed, elapsed_sec, num_sells,
            money_24h, sells_24h))

    @staticmethod
    def _stats_html(money, speed, elapsed_sec, num_sells, money_24h, sells_24h):
        h = elapsed_sec // 3600
        m = (elapsed_sec % 3600) // 60
        return f"""
        <table width='100%' cellpadding='6' cellspacing='0' style='font-size:13px;'>
          <tr><td width='34%'><b style='color:#22C55E;'>💰 Tổng vàng cày được:</b></td>
              <td><b style='font-size:17px; color:#F59E0B;'>{money:,.0f}</b> vàng</td></tr>
          <tr><td><b>⚡ Tốc độ hiện tại:</b></td>
              <td><b>{speed:,.2f}</b> vàng/giờ</td></tr>
          <tr><td><b>⏱️ Toàn thời gian:</b></td>
              <td>Chạy được <b>{h}h {m}p</b> | Đã bán <b>{num_sells}</b> lượt</td></tr>
          <tr><td><b>📅 24 giờ qua:</b></td>
              <td>+<b>{money_24h:,.0f}</b> vàng | Đã bán <b>{sells_24h}</b> lượt</td></tr>
        </table>
        """
