"""Nhận diện "thẻ mục tiêu nổi" (khung tên + thanh máu + chân dung tròn).

Avatar mỗi nhân vật một khác nên KHÔNG dùng mẫu mặt — chỉ nhận cấu trúc:
vành tròn vàng bán kính ~32 px (720p) + bên trái vành có thanh máu đỏ/vàng
**liền mạch**.

Đo trên 72 ảnh thật của run test 20261122_170806: thẻ khớp có vành
0.47–0.61, bán kính 32–34, dải máu liền mạch 102 px; các ứng viên khác
(ô đồ vàng trong cửa sổ giao dịch, avatar preview) chỉ đạt dải máu ≤43 px
→ dải máu là bộ lọc quyết định. Từng có thêm test "ruột vành không được
vàng" (ruột > 25% vàng thì loại) nhưng nó phụ thuộc chân dung: live
25/11 thẻ trưởng blUEsKy lộ mặt mộc (da BGR 125,157,199 nằm trong dải
vàng HSV) → ruột 0.39 > 0.25 nên bị loại oan, cả 5 phụ "Không thấy thẻ
mục tiêu" 3 lần rồi bỏ lượt. Đã bỏ test đó: trên 72 ảnh cũ kết quả
KHÔNG đổi, ứng viên dải máu ≥60 px duy nhất là thẻ thật (ruột 0.06–0.39).
HoughCircles có thể lệch tâm ~7 px trên ảnh live (đo 14:56: tâm lệch làm
độ phủ vành tụt 0.63 → 0.31), nên sau Hough phải **tinh chỉnh tâm/bán
kính** quanh ứng viên trước khi chấm.
"""
import math

import cv2
import numpy as np

CARD_ROI_720 = (300, 60, 1080, 560)   # bỏ panel trái + cột kỹ năng phải
GOLD_LO = (12, 80, 90)
GOLD_HI = (40, 255, 255)
RING_MIN_R = 29
RING_MAX_R = 38
RING_MIN_RATIO = 0.45      # độ phủ vàng trên vành
BAR_RUN_MIN_PX = 60        # dải máu liền mạch bên trái vành (ô đồ ≤43)
HOUGH_PARAM1 = 120
HOUGH_PARAM2 = 30
HOUGH_MIN_DIST = 40
MAX_CANDIDATES = 8
REFINE_MIN_RATIO = 0.15    # ứng viên thô đạt mức này mới đáng tinh chỉnh
REFINE_DX = 8              # tinh chỉnh tâm ±8 px
REFINE_DEG = 12            # bước góc khi tinh chỉnh (nhanh)
_REFINE_OFFS = np.array((-1.5, -0.5, 0.5, 1.5))


def _ring_ratio(gold, cx, cy, r):
    """Tỉ lệ hướng (bước 4°) trên vành có pixel vàng."""
    h, w = gold.shape[:2]
    hits = 0
    total = 0
    for deg in range(0, 360, 4):
        rad = math.radians(deg)
        cos_a, sin_a = math.cos(rad), math.sin(rad)
        total += 1
        for rr in (r - 1.5, r - 0.5, r + 0.5, r + 1.5):
            x = int(round(cx + rr * cos_a))
            y = int(round(cy + rr * sin_a))
            if 0 <= y < h and 0 <= x < w and gold[y, x]:
                hits += 1
                break
    return hits / total


def _bar_run(hsv, cx, cy, r):
    """Đoạn đỏ/vàng NGANG liền mạch dài nhất trong dải bên trái vành.

    Thanh máu của thẻ là dải ngang dài (~102 px, chạm cả bề rộng dải đo).
    Ô đồ trong cửa sổ giao dịch chỉ có icon đỏ/vàng rời rạc (≤36 px).
    """
    h, w = hsv.shape[:2]
    bx0, bx1 = int(max(0, cx - r - 105)), int(max(0, cx - r - 3))
    by0, by1 = int(max(0, cy - 25)), int(min(h, cy + 25))
    band = hsv[by0:by1, bx0:bx1]
    if band.size == 0:
        return 0
    bh = band[:, :, 0].astype(int)
    bs = band[:, :, 1].astype(int)
    bv = band[:, :, 2].astype(int)
    red = (((bh <= 10) | (bh >= 168)) & (bs >= 120) & (bv >= 70))
    yel = ((bh >= 18) & (bh <= 35) & (bs >= 140) & (bv >= 120))
    mask = (red | yel).astype(int)
    best = 0
    for row in mask:
        cur = 0
        for v in row:
            cur = cur + 1 if v else 0
            if cur > best:
                best = cur
    return best


def _refine_ring(gold, cx, cy, r):
    """Tinh chỉnh tâm (±REFINE_DX) và bán kính (RING_MIN_R–MAX) cho khớp vành.

    HoughCircles trên ảnh live lệch tâm tới ~7 px → chấm đúng vành tại tâm
    Hough chỉ còn 0.31. Quét lưới quanh ứng viên, lấy vị trí phủ vàng cao
    nhất (bước góc thô cho nhanh; nơi gọi chấm lại chính xác sau đó).
    """
    h, w = gold.shape[:2]
    angs = np.arange(0, 360, REFINE_DEG)
    cs = np.cos(np.radians(angs))
    sn = np.sin(np.radians(angs))
    dxs = np.arange(-REFINE_DX, REFINE_DX + 1)
    rs = np.arange(RING_MIN_R, RING_MAX_R + 1)
    gx, gy, gr = np.meshgrid(dxs, dxs, rs, indexing="ij")
    gx = gx.ravel()
    gy = gy.ravel()
    gr = gr.ravel()
    rr = gr[:, None, None] + _REFINE_OFFS[None, None, :]
    xs = np.rint(cx + gx[:, None, None] + rr * cs[None, :, None]).astype(int)
    ys = np.rint(cy + gy[:, None, None] + rr * sn[None, :, None]).astype(int)
    inside = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
    np.clip(xs, 0, w - 1, out=xs)
    np.clip(ys, 0, h - 1, out=ys)
    hit = (gold[ys, xs] > 0) & inside
    ratio = hit.any(axis=2).mean(axis=1)
    i = int(ratio.argmax())
    return int(cx + gx[i]), int(cy + gy[i]), int(gr[i])


def find_target_card(frame_bgr):
    """Tìm thẻ mục tiêu nổi → (x, y, ring_ratio) hệ 720p, None nếu không có."""
    if frame_bgr is None or frame_bgr.size == 0:
        return None
    fh, fw = frame_bgr.shape[:2]
    kx, ky = fw / 1280.0, fh / 720.0
    x1, y1, x2, y2 = CARD_ROI_720
    x1, y1 = max(0, int(x1 * kx)), max(0, int(y1 * ky))
    x2, y2 = min(fw, int(x2 * kx)), min(fh, int(y2 * ky))
    sub = frame_bgr[y1:y2, x1:x2]
    if sub.size == 0:
        return None
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
    gold = cv2.inRange(hsv, GOLD_LO, GOLD_HI)
    gray = cv2.medianBlur(cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY), 5)
    circles = cv2.HoughCircles(
        gray, cv2.HOUGH_GRADIENT, dp=1.2, minDist=HOUGH_MIN_DIST,
        param1=HOUGH_PARAM1, param2=HOUGH_PARAM2,
        minRadius=RING_MIN_R, maxRadius=RING_MAX_R)
    if circles is None:
        return None
    best = None
    for cx, cy, r in circles[0][:MAX_CANDIDATES]:
        if _ring_ratio(gold, cx, cy, r) < REFINE_MIN_RATIO:
            continue
        cx, cy, r = _refine_ring(gold, cx, cy, r)
        ratio = _ring_ratio(gold, cx, cy, r)
        if ratio < RING_MIN_RATIO:
            continue
        if _bar_run(hsv, cx, cy, r) < BAR_RUN_MIN_PX:
            continue
        if best is None or ratio > best[2]:
            best = (int((x1 + cx) / kx), int((y1 + cy) / ky), float(ratio))
    return best
