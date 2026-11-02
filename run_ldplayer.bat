@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title Than Long Mobile Auto Pro - LDPlayer Launcher
color 0A

echo ================================================================
echo    THAN LONG MOBILE AUTO PRO - KHOI CHAY GIA LAP LDPLAYER
echo    (Tu dong kiem tra Python, cai thu vien va chong chop tat)
echo ================================================================
echo.

rem 0. Tao cac thu muc can thiet
if not exist "%~dp0logs"         mkdir "%~dp0logs"
if not exist "%~dp0screenshots"  mkdir "%~dp0screenshots"
if not exist "%~dp0templates"    mkdir "%~dp0templates"

rem 1. Tim trinh thuc thi Python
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
    if exist "%LOCALAPPDATA%\\Programs\\Python\\Python311\\python.exe" set PYTHON_EXE="%LOCALAPPDATA%\\Programs\\Python\\Python311\\python.exe"
    if exist "%LOCALAPPDATA%\\Programs\\Python\\Python310\\python.exe" set PYTHON_EXE="%LOCALAPPDATA%\\Programs\\Python\\Python310\\python.exe"
    if exist "%LOCALAPPDATA%\\Programs\\Python\\Python312\\python.exe" set PYTHON_EXE="%LOCALAPPDATA%\\Programs\\Python\\Python312\\python.exe"
    if exist "C:\\Python311\\python.exe" set PYTHON_EXE="C:\\Python311\\python.exe"
    if exist "C:\\Python310\\python.exe" set PYTHON_EXE="C:\\Python310\\python.exe"
)

if "%PYTHON_EXE%"=="" (
    color 0C
    echo ================================================================
    echo [LOI] May tinh cua ban CHUA CAI DAT PYTHON hoac chua them vao PATH!
    echo ================================================================
    echo.
    echo Huong dan khac phuc nhanh:
    echo 1. Truy cap https://www.python.org/downloads/ de tai Python 3.10 hoac 3.11.
    echo 2. Khi cai dat, LUU Y BAT BUOC TICH VAO O: "Add python.exe to PATH"
    echo.
    echo Cua so nay duoc giu lai de ban doc huong dan.
    pause
    exit /b 1
)

echo [*] Tim thay trinh thuc thi Python: %PYTHON_EXE%
%PYTHON_EXE% --version
echo.

rem 2. Kiem tra file ADB LDPlayer
if exist "D:\\LDPlayer\\LDPlayer14\\adb.exe" (
    echo [OK] Tim thay ADB LDPlayer tai: D:\\LDPlayer\\LDPlayer14\\adb.exe
) else (
    echo [THONG BAO] Khong tim thay tai D:\\LDPlayer\\LDPlayer14\\adb.exe
    echo Tren giao dien Auto ban co the bam [Duyet File...] de chon dung thu muc.
)
echo.

rem 2.5. Kiem tra cac file tool can thiet
set MISSING=
for %%F in (main.py gui.py config.py login_dialog.py team_manager.py bot_logic.py adb_controller.py) do (
    if not exist "%~dp0%%F" (
        echo    [THIEU] %%F
        set MISSING=1
    )
)
if defined MISSING (
    color 0C
    echo.
    echo [LOI] Thieu file - vui long kiem tra lai thu muc tool.
    pause
    exit /b 1
)
echo [OK] Du file tool.
echo.

rem 3. Kiem tra va cai dat thu vien neu con thieu
echo [*] Dang kiem tra thu vien PyQt5, OpenCV, Pillow, ADB...
rem ⭐ Dùng pip show thay vì import — nhanh hơn 10 lần
%PYTHON_EXE% -m pip show PyQt5 >nul 2>&1
if !errorlevel! neq 0 (
    echo [*] Phat hien thieu thu vien, he thong dang tu dong cai dat qua pip...
    %PYTHON_EXE% -m pip install --upgrade pip
    %PYTHON_EXE% -m pip install PyQt5 opencv-python numpy Pillow adbutils pywin32 requests
    echo [*] Cai dat thu vien thanh cong!
    echo.
)

rem 4. Khoi chay giao dien chinh Auto bang pythonw (AN CONSOLE)
echo [*] Dang khoi dong Giao dien Auto (main.py)...
echo ----------------------------------------------------------------

rem Tim pythonw.exe tuong ung voi python.exe
set PYTHONW_EXE=%PYTHON_EXE:python.exe=pythonw.exe%

rem Fallback: neu khong co pythonw.exe (hiem gap) thi dung python.exe
if not exist %PYTHONW_EXE% (
    where pythonw >nul 2>&1
    if !errorlevel! equ 0 (
        set PYTHONW_EXE=pythonw
    ) else (
        echo [CANH BAO] Khong tim thay pythonw.exe - CMD se hien.
        echo [CANH BAO] Bam Ctrl+C de thoat neu can.
        echo.
        start "" %PYTHON_EXE% main.py
        timeout /t 3 /nobreak >nul
        exit /b 0
    )
)

rem Chay detached — CMD tu dong dong sau 3s
start "" %PYTHONW_EXE% main.py

rem ⭐ v24.6: Chỉ chờ 1s thay vì 3s
timeout /t 1 /nobreak >nul

rem THOAT NGAY - khong cho user nhan phim, CMD tu dong
exit /b 0
