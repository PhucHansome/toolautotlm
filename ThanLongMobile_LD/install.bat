@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title Cai Dat Thu Vien - Than Long Mobile Auto Pro
color 0B

echo ================================================================
echo    CAI DAT THU VIEN PHU THUOC CHO THAN LONG MOBILE AUTO PRO
echo ================================================================
echo.
echo    Danh sach thu vien se cai:
echo      1. PyQt5           - Giao dien GUI
echo      2. pywin32         - Mouse hook + overlay Win32
echo      3. opencv-python   - Xu ly anh + template matching
echo      4. numpy           - Mang so hoc
echo      5. Pillow          - Xu ly anh PIL
echo      6. adbutils        - Dieu khien ADB
echo      7. requests        - HTTP (login dialog)
echo      8. pytesseract     - OCR wrapper
echo.
echo   LUU Y: Sau khi cai xong, can cai THEM Tesseract-OCR binary
echo          (xem huong dan o cuoi file nay).
echo.
pause

rem ══════════════════════════════════════════════════════════════
rem BƯỚC 1: Tìm Python
rem ══════════════════════════════════════════════════════════════
echo.
echo [1/4] Dang tim Python...
echo ----------------------------------------------------------------

set PYTHON_EXE=python
python --version >nul 2>&1
if !errorlevel! neq 0 (
    py --version >nul 2>&1
    if !errorlevel! equ 0 (
        set PYTHON_EXE=py
    ) else (
        set PYTHON_EXE=
    )
)

if "%PYTHON_EXE%"=="" (
    if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set PYTHON_EXE="%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set PYTHON_EXE="%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PYTHON_EXE="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    if exist "C:\Python311\python.exe" set PYTHON_EXE="C:\Python311\python.exe"
    if exist "C:\Python310\python.exe" set PYTHON_EXE="C:\Python310\python.exe"
)

if "%PYTHON_EXE%"=="" (
    color 0C
    echo.
    echo [LOI] Khong tim thay Python!
    echo.
    echo Vui long:
    echo   1. Tai Python 3.10 hoac 3.11 tai: https://www.python.org/downloads/
    echo   2. Khi cai dat, TICH VAO o: "Add python.exe to PATH"
    echo   3. Chay lai file nay.
    echo.
    pause
    exit /b 1
)

echo [OK] Tim thay Python: %PYTHON_EXE%
%PYTHON_EXE% --version
echo.

rem ══════════════════════════════════════════════════════════════
rem BƯỚC 2: Nâng cấp pip
rem ══════════════════════════════════════════════════════════════
echo [2/4] Nang cap pip len phien ban moi nhat...
echo ----------------------------------------------------------------
%PYTHON_EXE% -m pip install --upgrade pip setuptools wheel
if !errorlevel! neq 0 (
    echo [CANH BAO] Nang cap pip that bai - tiep tuc cai thu vien...
)
echo.

rem ══════════════════════════════════════════════════════════════
rem BƯỚC 3: Cài thư viện
rem ══════════════════════════════════════════════════════════════
echo [3/4] Dang cai dat cac thu vien...
echo ----------------------------------------------------------------

echo.
echo [*] Cai PyQt5...
%PYTHON_EXE% -m pip install PyQt5

echo.
echo [*] Cai pywin32...
%PYTHON_EXE% -m pip install pywin32

echo.
echo [*] Cai opencv-python...
%PYTHON_EXE% -m pip install opencv-python

echo.
echo [*] Cai numpy...
%PYTHON_EXE% -m pip install numpy

echo.
echo [*] Cai Pillow...
%PYTHON_EXE% -m pip install Pillow

echo.
echo [*] Cai adbutils...
%PYTHON_EXE% -m pip install adbutils

echo.
echo [*] Cai requests...
%PYTHON_EXE% -m pip install requests

echo.
echo [*] Cai pytesseract...
%PYTHON_EXE% -m pip install pytesseract

echo.

rem ══════════════════════════════════════════════════════════════
rem BƯỚC 4: Kiểm tra cài đặt
rem ══════════════════════════════════════════════════════════════
echo [4/4] Kiem tra lai cac thu vien da cai...
echo ----------------------------------------------------------------

set MISSING=
for %%M in (PyQt5 win32api cv2 numpy PIL adbutils requests pytesseract) do (
    %PYTHON_EXE% -c "import %%M" >nul 2>&1
    if !errorlevel! neq 0 (
        echo    [THIEU] %%M
        set MISSING=1
    ) else (
        echo    [OK] %%M
    )
)

echo.
if defined MISSING (
    color 0E
    echo ================================================================
    echo [CANH BAO] Mot so thu vien chua cai duoc!
    echo ================================================================
    echo.
    echo Thu chay lai file nay, hoac cai thu cong bang lenh:
    echo    %PYTHON_EXE% -m pip install PyQt5 pywin32 opencv-python numpy Pillow adbutils requests pytesseract
    echo.
) else (
    color 0A
    echo ================================================================
    echo [THANH CONG] Da cai dat day du tat ca thu vien Python!
    echo ================================================================
)

rem ══════════════════════════════════════════════════════════════
rem HƯỚNG DẪN CÀI TESSERACT-OCR (bắt buộc cho OCR)
rem ══════════════════════════════════════════════════════════════
echo.
echo ================================================================
echo    QUAN TRONG: CAI THEM TESSERACT-OCR (phan mem OCR)
echo ================================================================
echo.
echo   Tool su dung pytesseract de OCR (doc ten/cap/so tien).
echo   pytesseract chi la WRAPPER - can cai THEM chuong trinh Tesseract.
echo.
echo   Huong dan:
echo     1. Tai Tesseract-OCR tai: https://github.com/UB-Mannheim/tesseract/wiki
echo        (chon file: tesseract-ocr-w64-setup-*.exe)
echo     2. Cai dat voi duong dan MAC DINH:
echo        C:\Program Files\Tesseract-OCR
echo     3. Khi cai, CHON THEM Ngon ngu: English + Vietnamese
echo     4. Sau khi cai, kiem tra file ton tai:
echo        C:\Program Files\Tesseract-OCR\tesseract.exe
echo.
echo   Neu cai dung duong dan tren - tool se tu dong tim thay.
echo   Neu cai cho khac - sua duong dan trong team_manager.py:
echo        _TESSERACT_EXE_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
echo.
echo ================================================================
echo.

rem Kiểm tra Tesseract-OCR đã cài chưa
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
    color 0A
    echo [OK] Da tim thay Tesseract-OCR tai: C:\Program Files\Tesseract-OCR\tesseract.exe
    echo.
    echo Ban co the chay tool ngay bang: run_ldplayer.bat
) else (
    color 0E
    echo [THONG BAO] Chua tim thay Tesseract-OCR tai duong dan mac dinh.
    echo             Vui long cai theo huong dan tren truoc khi chay tool.
)

echo.
echo ================================================================
echo    HOAN TAT!
echo ================================================================
echo.
pause
exit /b 0