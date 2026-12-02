"""Tìm/nạp template ảnh (assets/templates) có cache.

Tách từ TeamManager (team_manager.py) — logic giữ nguyên.
"""
from tlapp.team.kernel import *  # noqa: F401,F403


class TMTemplates:
    P3_MATCH_THRESHOLD = 0.75

    P3_MATCH_MARGIN = 0.08

    P3_SCALES = tuple(np.linspace(0.85, 1.20, 8))

    P3_ROI_PAD = 12

    _template_cache = {}

    @staticmethod
    def _resolve_asset_path(asset_path):
        import sys
        
        # Lấy tên file (VD: phase5_btn_confirm.png)
        filename = os.path.basename(asset_path)
        
        # Danh sách các thư mục sẽ quét để tìm file
        possible_dirs = []
        
        if getattr(sys, 'frozen', False):
            # Đang chạy file EXE (PyInstaller)
            base_path = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
            # Thử tìm trong thư mục assets hoặc templates (cả trong _internal và cạnh file exe)
            possible_dirs.extend([
                os.path.join(base_path, "assets"),
                os.path.join(base_path, "templates"),
                os.path.join(os.path.dirname(sys.executable), "assets"),
                os.path.join(os.path.dirname(sys.executable), "templates")
            ])
        else:
            # Đang chạy file .py
            current_dir = os.path.dirname(os.path.abspath(__file__))
            possible_dirs.extend([
                os.path.join(current_dir, "assets"),
                os.path.join(current_dir, "templates"),
                os.path.join(os.getcwd(), "assets"),
                os.path.join(os.getcwd(), "templates"),
                "assets",
                "templates"
            ])

        # Quét tìm file trong các thư mục khả thi
        for d in possible_dirs:
            full_path = os.path.join(d, filename)
            if os.path.exists(full_path):
                return full_path

        # Nếu không tìm thấy, trả về đường dẫn mặc định để log báo lỗi
        return asset_path

    @classmethod
    def _load_template(cls, template_path):
        template_path = cls._resolve_asset_path(template_path)
        if template_path in cls._template_cache:
            return cls._template_cache[template_path]
            
        if not os.path.exists(template_path):
            logging.warning(f"[Template] ❌ Không tìm thấy file: {template_path}")
            return None, None
            
        img = cv2.imread(template_path, cv2.IMREAD_UNCHANGED)
        if img is None or img.size == 0:
            logging.warning(f"[Template] ❌ File lỗi hoặc không đọc được: {template_path}")
            # Không cache (None, None) để lần sau còn thử lại
            return None, None
        mask = None
        if img.ndim == 3 and img.shape[2] == 4:
            alpha = img[:, :, 3]
            if alpha.min() < 255:
                mask = (alpha > 127).astype(np.uint8) * 255
            img = img[:, :, :3]
        gray = (img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        cls._template_cache[template_path] = (gray, mask)
        return gray, mask

    @classmethod
    def _match_icon(cls, gray_roi, template_path, scales):
        tg, tm = cls._load_template(template_path)
        if tg is None:
            return 0.0, None
        rh, rw = gray_roi.shape[:2]
        best_score = 0.0
        best_center = None

        # ⭐ TỰ ĐỘNG TÍNH SCALE TỐI ĐA để template vừa ROI
        max_scale_w = rw / tg.shape[1]
        max_scale_h = rh / tg.shape[0]
        max_valid_scale = min(max_scale_w, max_scale_h)

        # Bổ sung scale nhỏ nếu template quá to so với ROI
        all_scales = list(scales)
        if max_valid_scale < max(scales):
            for extra in (0.70, 0.75, 0.80, 0.85):
                if extra < max_valid_scale and extra not in all_scales:
                    all_scales.append(extra)
            all_scales.sort()

        for scale in all_scales:
            tw = int(round(tg.shape[1] * scale))
            th = int(round(tg.shape[0] * scale))
            if tw < 8 or th < 8 or tw > rw or th > rh:
                continue  # Skip im lặng, không log warning
            interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
            rt = cv2.resize(tg, (tw, th), interpolation=interp)
            if tm is not None:
                rm = cv2.resize(tm, (tw, th), interpolation=cv2.INTER_NEAREST)
                mr = cv2.matchTemplate(gray_roi, rt, cv2.TM_CCORR_NORMED, mask=rm)
            else:
                mr = cv2.matchTemplate(gray_roi, rt, cv2.TM_CCOEFF_NORMED)
            mr = np.nan_to_num(mr, nan=0.0, posinf=0.0, neginf=0.0)
            _, mv, _, ml = cv2.minMaxLoc(mr)
            if mv > best_score:
                best_score = float(mv)
                best_center = (ml[0] + tw // 2, ml[1] + th // 2)
        return best_score, best_center
