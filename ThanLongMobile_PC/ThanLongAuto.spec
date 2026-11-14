# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec cho tool PC (Thần Long Mobile Client).

Build (đứng tại thư mục ThanLongMobile_PC):
    pyinstaller ThanLongAuto.spec
"""
import os
from PyInstaller.utils.hooks import collect_all, collect_data_files

APP_NAME   = "ThanLongMobileAutoPro"
ENTRY_FILE = "main.py"
ICON_FILE  = "icon.ico"

# ═══════════════════════════════════════════════════════════════
# DATAS
# ═══════════════════════════════════════════════════════════════
datas = []
for _src, _dst in (
    ("assets", "assets"),
    ("templates", "templates"),
    ("tesseract_bin", "tesseract_bin"),
    ("icon.ico", "."),
):
    if os.path.exists(_src):
        datas.append((_src, _dst))
    else:
        print(f"[Spec] ⚠️ THIẾU: {_src} — bỏ qua (build vẫn OK, "
              f"nhưng runtime có thể lỗi nếu module cần file này)")
# ⭐ CA bundle cho HTTPS license check
try:
    datas += collect_data_files('certifi')
except Exception as e:
    print(f"[Spec] certifi lỗi: {e}")

# ═══════════════════════════════════════════════════════════════
# HIDDEN IMPORTS
# ═══════════════════════════════════════════════════════════════
hiddenimports = [
    # PyQt5
    "PyQt5.QtCore", "PyQt5.QtGui", "PyQt5.QtWidgets",
    # Core libs
    "cv2", "numpy", "requests",
    "pytesseract", "PIL",
    # Win32
    "win32gui", "win32api", "win32con", "win32event",
    "win32process",       # MouseBlockHook / GetWindowThreadProcessId
    "win32clipboard",     # backend của pyperclip
    "win32timezone",
    "pywintypes",
    # Clipboard P2
    "pyperclip",
    # ctypes.wintypes — hook callbacks
    "ctypes.wintypes",
    # SSL — requests HTTPS
    "ssl",
    # Hook phím (pc_inject) — thiếu frida thì tool vẫn chạy, chỉ mất hook
    "frida",
    # Helper
    "resource_helper",
    # ⭐ Module nội bộ bản PC
    "gui",
    "config",
    "pc_bot",
    "pc_capture",
    "pc_controller",
    "pc_inject",
    "team_manager",
    "login_dialog",
    "api_client",
    "license_checker",
    "vision",
    "math",
    # FIX BUILD EXE
    "packaging",
    "packaging.version",
    "certifi",
]

# ═══════════════════════════════════════════════════════════════
# EXCLUDES
# ═══════════════════════════════════════════════════════════════
excludes = [
    "matplotlib", "scipy", "pandas",
    "tkinter", "notebook", "IPython",
    "PyQt5.QtWebEngineWidgets", "PyQt5.QtWebEngineCore",
    "PyQt5.QtQuick", "PyQt5.QtQml", "PyQt5.QtMultimedia",
    "PyQt5.QtBluetooth", "PyQt5.QtNetworkAuth",
    "PyQt5.Qt3DCore", "PyQt5.Qt3DRender",
]

# ═══════════════════════════════════════════════════════════════
# COLLECT ALL — DLL phụ
# ═══════════════════════════════════════════════════════════════
datas_collected = list(datas)
binaries_collected = []
hiddenimports_collected = list(hiddenimports)

for pkg in ("cv2", "PyQt5", "numpy", "pytesseract", "requests",
            "win32", "win32com", "win32comext"):
    try:
        tmp_datas, tmp_binaries, tmp_hidden = collect_all(pkg)
        datas_collected += tmp_datas
        binaries_collected += tmp_binaries
        hiddenimports_collected += tmp_hidden
    except Exception as e:
        print(f"[Spec] collect_all('{pkg}') lỗi: {e}")

# ═══════════════════════════════════════════════════════════════
# BUILD ONEDIR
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
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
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
