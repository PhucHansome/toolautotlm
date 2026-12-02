"""main_window.py — MainWindow ghep tu cac mixin chuc nang."""
from tlapp.ui.kernel import *  # noqa: F401,F403

from tlapp.ui.handlers.build import UIBuild
from tlapp.ui.handlers.layout import UILayout
from tlapp.ui.handlers.foreground import UIForeground
from tlapp.ui.handlers.click_block import UIClickBlock
from tlapp.ui.handlers.windows import UIWindows
from tlapp.ui.handlers.table import UITable
from tlapp.ui.handlers.bot_control import UIBotControl
from tlapp.ui.handlers.bot_signals import UIBotSignals
from tlapp.ui.handlers.chart import UIChart
from tlapp.ui.handlers.popup import UIPopup
from tlapp.ui.handlers.initial import UIInitial
from tlapp.ui.handlers.system import UISystem


class MainWindow(UIBuild, UILayout, UIForeground, UIClickBlock, UIWindows, UITable, UIBotControl, UIBotSignals, UIChart, UIPopup, UIInitial, UISystem, QMainWindow):
    """Giao dien chinh — API giu nguyen nhu ban mot-file."""


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())



__all__ = [n for n in dir() if not n.startswith('__')]
