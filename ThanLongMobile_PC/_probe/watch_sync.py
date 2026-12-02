"""Theo dõi app_pc.log — lọc các dòng liên quan Đồng bộ góc nhìn / Nhấn ngầm số 1."""
import os
import re
import sys
import time

LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'logs', 'app_pc.log')

KEEP = re.compile(
    r'(🎥|🔗|🔢|Đồng bộ|Nhấn ngầm|WindowSync|window_sync|trưởng|acc phụ|'
    r'❌|Lỗi|Traceback|Exception|Bật/Tắt Sync|Đặt cửa sổ|Thiết lập)'
)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if not os.path.exists(LOG):
        print(f'[watch] không thấy log: {LOG}', flush=True)
        return
    with open(LOG, 'r', encoding='utf-8', errors='replace') as f:
        f.seek(0, os.SEEK_END)
        print(f'[watch] theo dõi từ cuối file: {LOG}', flush=True)
        while True:
            line = f.readline()
            if line:
                line = line.rstrip()
                if KEEP.search(line):
                    print(line[:400], flush=True)
                continue
            time.sleep(0.4)


if __name__ == '__main__':
    main()
