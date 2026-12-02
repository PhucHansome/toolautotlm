"""Vẽ thử vài vùng ảnh mẫu (crop) trên khung o0 để chọn vùng so khớp."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
img = cv2.imread(os.path.join(HERE, "cam_00_before.png"))
if img is None:
    raise SystemExit("thiếu cam_00_before.png")

cands = {
    "A (470,150)-(880,245)": (470, 150, 880, 245),
    "B (470,150)-(1180,300)": (470, 150, 1180, 300),
    "C (900,150)-(1180,330)": (900, 150, 1180, 330),
}
colors = [(0, 255, 0), (0, 180, 255), (255, 0, 255)]
ann = img.copy()
for (label, (x1, y1, x2, y2)), c in zip(cands.items(), colors):
    cv2.rectangle(ann, (x1, y1), (x2, y2), c, 2)
    cv2.putText(ann, label, (x1 + 4, max(20, y1 - 6)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, c, 2)
out = os.path.join(HERE, "cam_crop_candidates.png")
cv2.imwrite(out, ann)
print("saved", out)
