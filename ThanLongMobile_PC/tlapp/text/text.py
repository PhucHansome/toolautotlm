"""text.py — chuẩn hoá tiếng Việt/OCR + đọc toạ độ + ghi ảnh Unicode."""
import logging
import os
import re
import unicodedata
from difflib import SequenceMatcher

import cv2
import numpy as np


def format_money(vang):
    """173 → '173 vàng'."""
    return f"{max(0, int(vang)):,} vàng"


def money_in_vang(vang):
    """Giữ tương thích: giá trị đã là vàng nên trả nguyên."""
    return int(vang)


# ====================================================================
# HÀM TIỆN ÍCH
# ====================================================================
def strip_diacritics(text: str) -> str:
    if not text:
        return ""
    text = text.replace('đ', 'd').replace('Đ', 'D')
    normalized = unicodedata.normalize('NFD', text)
    return ''.join(c for c in normalized if unicodedata.category(c) != 'Mn')


def normalize_map_name(map_name: str) -> str:
    if not map_name:
        return ""
    # ⭐ Gộp HẾT khoảng trắng: "Ngân Ngai Tuyết Nguyên" → "NGANNGAITUYETNGUYEN"
    return re.sub(r'\s+', '', strip_diacritics(map_name).upper())


def normalize_ocr_text(raw_text: str) -> str:
    if not raw_text:
        return ""
    cleaned = raw_text.replace('|', ' ').replace(';', ' ').replace('•', ' ')
    return re.sub(r'\s+', ' ', cleaned).strip()


def map_names_match(n1: str, n2: str, threshold: float = 0.75) -> bool:
    if not n1 or not n2:
        return False
    if n1 == n2:
        return True
    c1 = n1.replace(' ', '')
    c2 = n2.replace(' ', '')
    if c1 == c2:
        return True

    # ⭐ Substring match: nếu 1 chuỗi CHỨA chuỗi kia → OK
    # VD: 'MIEUCUONG' nằm trong 'QUANDOANWARIORDMIEUCUONG' → True
    if c1 in c2 or c2 in c1:
        # Chỉ chấp nhận nếu chuỗi ngắn ≥ 5 ký tự (tránh "A" trong "AN")
        if min(len(c1), len(c2)) >= 5:
            return True

    r1 = SequenceMatcher(None, n1, n2).ratio()
    r2 = SequenceMatcher(None, c1, c2).ratio()
    return max(r1, r2) >= threshold


def fix_common_ocr_errors(text: str) -> str:
    if not text:
        return text
    fixes = {'H': '5', 'O': '0', 'o': '0', 'l': '1', 'I': '1',
             '|': '1', '!': '1', 'S': '5', 'B': '8', 'Z': '2',
             'z': '2', 'G': '6', 'q': '9'}
    result = list(text)
    for i, ch in enumerate(result):
        if ch not in fixes:
            continue
        has_digit = False
        for j in (i - 1, i + 1):
            if 0 <= j < len(result) and result[j].isdigit():
                has_digit = True
                break
        if has_digit:
            result[i] = fixes[ch]
    return ''.join(result)


def split_concatenated_coords(num_str: str):
    if not num_str or not num_str.isdigit():
        return None
    n = len(num_str)
    if n < 3 or n > 8:
        return None
    candidates = []
    for split_pos in range(1, n):
        x_str = num_str[:split_pos]
        y_str = num_str[split_pos:]
        if not x_str or not y_str:
            continue
        if len(x_str) > 1 and x_str[0] == '0':
            continue
        if len(y_str) > 1 and y_str[0] == '0':
            continue
        x_val = int(x_str)
        y_val = int(y_str)
        # ⭐ Mở rộng giới hạn tọa độ lên 999
        if 0 <= x_val <= 999 and 0 <= y_val <= 999:
            balance = abs(len(x_str) - len(y_str))
            candidates.append((balance, -x_val, x_val, y_val))
    if not candidates:
        return None
    candidates.sort()
    _, _, x_val, y_val = candidates[0]
    return (x_val, y_val)


def clean_name_text(raw: str) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r'[^A-Za-zÀ-ỹĐđ\s]', ' ', raw, flags=re.UNICODE)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    tokens = [t for t in cleaned.split() if len(t) >= 2]
    return ' '.join(tokens)


def extract_coords_from_text(raw: str):
    if not raw:
        return None
    fixed = fix_common_ocr_errors(raw)
    
    # ⭐ BƯỚC MỚI: Ưu tiên tìm số dài trong ngoặc (VD: (12480) -> (124, 80))
    m_concat = re.search(r'[\(\{\[]\s*(\d{4,8})\s*[\)\}\]\]]', fixed)
    if m_concat:
        coords = split_concatenated_coords(m_concat.group(1))
        if coords:
            return coords

    # ⭐ BƯỚC MỚI: Tìm số dài không có ngoặc (VD: 12480)
    nums_concat = re.findall(r'\b\d{4,8}\b', fixed)
    for num_str in nums_concat:
        coords = split_concatenated_coords(num_str)
        if coords:
            return coords

    # Các pattern cũ giữ nguyên
    patterns = [
        r'[\(\{\[]\s*(\d{1,4})\s*[,;\.]\s*(\d{1,4})\s*[\)\}\]\]]',
        r'[\(\{\[]\s*(\d{1,4})\s+(\d{1,4})\s*[\)\}\]\]]',
        r'\b(\d{1,4})\s*[,;\.]\s*(\d{1,4})\b',
        r'\b(\d{1,4})\s+(\d{1,4})\b',
    ]
    for pat in patterns:
        m = re.search(pat, fixed)
        if m:
            x_val = int(m.group(1))
            y_val = int(m.group(2))
            # ⭐ Mở rộng giới hạn tọa độ lên 999
            if 0 <= x_val <= 999 and 0 <= y_val <= 999:
                return (x_val, y_val)
    nums = re.findall(r'\d{1,4}', fixed)
    if len(nums) >= 2:
        x1, y1 = int(nums[0]), int(nums[1])
        if 0 <= x1 <= 999 and 0 <= y1 <= 999:
            return (x1, y1)
    return None


def try_digit_substitutions(coords, target_x, target_y):
    if not coords:
        return coords
    x_val, y_val = coords
    if x_val == target_x and y_val == target_y:
        return coords
    confusions = [(5, 6), (6, 5), (3, 8), (8, 3),
                  (0, 6), (6, 0), (0, 8), (8, 0),
                  (1, 7), (7, 1), (9, 4), (4, 9)]

    def substitute_digit(num, old_d, new_d):
        s = str(num)
        results = []
        for i, ch in enumerate(s):
            if ch == str(old_d):
                new_s = s[:i] + str(new_d) + s[i+1:]
                results.append(int(new_s))
        return results

    best_x = x_val
    best_x_diff = abs(x_val - target_x)
    for old_d, new_d in confusions:
        for cand in substitute_digit(x_val, old_d, new_d):
            diff = abs(cand - target_x)
            if diff < best_x_diff:
                best_x_diff = diff
                best_x = cand
    best_y = y_val
    best_y_diff = abs(y_val - target_y)
    for old_d, new_d in confusions:
        for cand in substitute_digit(y_val, old_d, new_d):
            diff = abs(cand - target_y)
            if diff < best_y_diff:
                best_y_diff = diff
                best_y = cand
    if best_x != x_val or best_y != y_val:
        logging.debug(f"[OCR Fix] ({x_val}, {y_val}) → ({best_x}, {best_y})")
        return (best_x, best_y)
    return coords


def imwrite_unicode(full_path, image):
    try:
        ext = os.path.splitext(full_path)[1] or ".png"
        ok, buf = cv2.imencode(ext, image)
        if not ok:
            return False, "cv2.imencode trả về False"
        with open(full_path, "wb") as f:
            f.write(buf.tobytes())
        return True, None
    except Exception as e:
        return False, str(e)



__all__ = [n for n in dir() if not n.startswith('__')]
