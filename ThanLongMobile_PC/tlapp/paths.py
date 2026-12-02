"""paths.py - một nguồn sự thật cho đường dẫn runtime.

- RESOURCE_ROOT: nơi chứa assets/templates/tesseract_bin (đọc).
  Khi chạy .exe onedir -> sys._MEIPASS (_internal); khi chạy source -> thư mục PC.
- APP_ROOT: nơi ghi logs/screenshots (exe: cạnh file .exe; source: thư mục PC).
"""
import os
import sys


def _source_root():
    # .../ThanLongMobile_PC/tlapp/paths.py -> .../ThanLongMobile_PC
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_root():
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        return meipass
    return _source_root()


def app_root():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return _source_root()


RESOURCE_ROOT = resource_root()
APP_ROOT = app_root()


def resource_path(relative_path):
    return os.path.join(RESOURCE_ROOT, relative_path)


def writable_path(relative_path):
    return os.path.join(APP_ROOT, relative_path)
