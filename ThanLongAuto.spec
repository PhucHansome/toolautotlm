# -*- mode: python ; coding: utf-8 -*-
"""
ThanLongAuto.spec — PyInstaller spec để build .exe
Build: pyinstaller ThanLongAuto.spec --clean --noconfirm
"""
import os
from PyInstaller.utils.hooks import collect_all

# ═══════════════════════════════════════════════════════════════
# CẤU HÌNH
# ═══════════════════════════════════════════════════════════════
APP_NAME   = "ThanLongMobileAutoPro"
ENTRY_FILE = "main.py"
ICON_FILE  = "icon.ico"   # Nếu không có icon → để nguyên, code tự bỏ qua

# ⭐ NHÚNG TOÀN BỘ assets/ + tesseract_bin/ vào thư mục build
datas = [
    ("assets", "assets"),
    ("tesseract_bin", "tesseract_bin"),
]

# ⭐ Hidden imports — Khai báo ĐẦY ĐỦ các module nội bộ của bạn
hiddenimports = [
    "PyQt5.QtCore", "PyQt5.QtGui", "PyQt5.QtWidgets",
    "cv2", "numpy", "requests",
    "pytesseract", "PIL",
    "win32gui", "win32api", "win32con", "win32event", "pywintypes",
    "resource_helper",
    # ⭐ CÁC MODULE NỘI BỘ CỦA BẠN:
    "gui",
    "config",
    "bot_logic",
    "adb_controller",
    "team_manager",
    "login_dialog",
    "api_client",
    "license_checker",
    "vision",       # ⭐ Đã bổ sung (trước đó bị thiếu)
    "math",         # ⭐ Đã bổ sung (cho vẽ biểu đồ vàng)
]

# ⭐ Loại bỏ module không dùng → giảm size .exe
excludes = [
    "matplotlib", "scipy", "pandas",
    "tkinter", "notebook", "IPython",
    "PyQt5.QtWebEngineWidgets", "PyQt5.QtWebEngineCore",
    "PyQt5.QtQuick", "PyQt5.QtQml", "PyQt5.QtMultimedia",
    "PyQt5.QtBluetooth", "PyQt5.QtNetworkAuth",
    "PyQt5.Qt3DCore", "PyQt5.Qt3DRender",
]

# ⭐ Auto-collect cv2 + PyQt5 (bắt buộc vì chúng có DLL phụ đi kèm)
datas_collected = list(datas)
binaries_collected = []
hiddenimports_collected = list(hiddenimports)

for pkg in ("cv2", "PyQt5"):
    try:
        tmp_datas, tmp_binaries, tmp_hidden = collect_all(pkg)
        datas_collected += tmp_datas
        binaries_collected += tmp_binaries
        hiddenimports_collected += tmp_hidden
    except Exception as e:
        print(f"[Spec] Cảnh báo: collect_all('{pkg}') lỗi: {e}")

# ═══════════════════════════════════════════════════════════════
# BUILD (Dạng OneDir - Thư mục)
# ═══════════════════════════════════════════════════════════════
a = Analysis(
    [ENTRY_FILE],
    pathex=[os.path.abspath('.')],
    binaries=binaries_collected,
    datas=datas_collected,
    hiddenimports=hiddenimports_collected,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True, # ⭐ BẮT BUỘC CHO OneDir
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,              # ⭐ Bật nén để giảm dung lượng
    console=False,         # ⭐ Ẩn CMD
    icon=ICON_FILE if os.path.exists(ICON_FILE) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)