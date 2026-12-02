"""gui.py — facade giu API cu (MainWindow, main).

Giao dien nam o tlapp/ui/ (widgets, threads, arranger, handlers).
"""
from tlapp.ui.kernel import *  # noqa: F401,F403
from tlapp.ui.main_window import MainWindow, main  # noqa: F401


__all__ = [n for n in dir() if not n.startswith('__')]
