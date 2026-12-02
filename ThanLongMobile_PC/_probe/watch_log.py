"""Theo dõi app_pc.log, chỉ in các dòng quan trọng (không spam poll OCR)."""
import os, re, sys, time

LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'logs', 'app_pc.log')

KEEP = re.compile(
    r'(BẮT ĐẦU|VÒNG LẶP|✔ P[1-6]|❌|⏰|Kết thúc luồng auto|P4Lock|'
    r'Phase 4 - Sell|\[Money\] 💰 (Delta|Vàng)|Bán đồ:|'
    r'🚀 P[2-4]|Bật auto|Cày \d+ phút|Trị Liệu\] ✅|Teleport|'
    r'Lưu train_spot|Không đọc được|Đã tới NPC|Không ở đại lý|'
    r'Lỗi luồng auto|PrintWindow|ClientToScreen)'
)
SKIP = re.compile(r'(P5 Debug|\[OCR |\[Fuzzy |\[Arrival\] Poll)')


def main():
    with open(LOG, 'r', encoding='utf-8', errors='replace') as f:
        f.seek(0, os.SEEK_END)
        last_beat = time.time()
        while True:
            line = f.readline()
            if line:
                line = line.rstrip()
                if KEEP.search(line) and not SKIP.search(line):
                    print(line[:220], flush=True)
                continue
            now = time.time()
            if now - last_beat >= 120:
                last_beat = now
                print(f"[watch {time.strftime('%H:%M:%S')}] log vẫn sống, "
                      f"không có sự kiện mới", flush=True)
            time.sleep(0.5)


if __name__ == '__main__':
    main()
