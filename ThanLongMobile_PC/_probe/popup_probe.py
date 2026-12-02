"""Do ROI nhan dien popup chat tren cua so dang chay (bg click, khong focus)."""
import io
import os
import sys
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8',
                              errors='replace')

HWND = 0x40384
OUT = os.path.join(os.path.dirname(__file__), 'live')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pc_controller import controller_for_hwnd  # noqa: E402

c = controller_for_hwnd(HWND)


def means(frame):
    h, w = frame.shape[:2]
    sx, sy = w / 1280.0, h / 720.0

    def _m(y0, y1, x0, x1):
        roi = frame[int(y0 * sy):int(y1 * sy), int(x0 * sx):int(x1 * sx)]
        return tuple(round(float(v), 1)
                     for v in roi.reshape(-1, 3).mean(axis=0))
    return {'tab_red': _m(134, 160, 25, 200),
            'send_orange': _m(505, 535, 335, 415)}


def verdict(m):
    b, g, r = m['tab_red']
    if r > 130 and (r - g) > 80 and (r - b) > 80:
        return 'OPEN(red_tab)'
    b, g, r = m['send_orange']
    if r > 150 and (r - g) > 30:
        return 'OPEN(send_btn)'
    return 'CLOSED'


def shot(tag):
    f = c.capture()
    if f is None:
        print(tag, 'capture FAILED')
        return None
    m = means(f)
    print(f"{tag}: tab_red={m['tab_red']} send={m['send_orange']} "
          f"=> {verdict(m)}")
    import cv2
    cv2.imwrite(os.path.join(OUT, f'popup_{tag}.png'), f)
    return verdict(m)


print('--- state now ---')
v1 = shot('1_now')

print('--- click close popup (408,120) ---')
c.click_720(408, 120)
time.sleep(1.0)
v2 = shot('2_after_close')

print('--- click 3 dots -> dropdown -> tab QD ---')
c.click_720(425, 675)
time.sleep(1.0)
c.click_720(127, 521)
time.sleep(1.0)
c.click_720(128, 490)
time.sleep(1.0)
v3 = shot('3_after_open')

print(f'RESULT now={v1} closed={v2} reopened={v3}')
