"""Handler day log Python vao khung nhat ky.

Tach tu gui.py — logic giu nguyen.
"""
from tlapp.ui.context import *  # noqa: F401,F403


class _GuiLogHandler(logging.Handler):
    def __init__(self, window):
        super().__init__()
        self.window = window

    def emit(self, record):
        try:
            self.window.append_log(self.format(record), record.levelname)
        except Exception:
            pass


__all__ = [n for n in dir() if not n.startswith('__')]
