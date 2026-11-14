"""
main.py — Điểm khởi chạy tool bản PC.
Chạy: python main.py
"""

import sys
import os

# Đảm bảo import được các module cùng thư mục khi chạy bằng python main.py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gui import main

if __name__ == "__main__":
    main()
