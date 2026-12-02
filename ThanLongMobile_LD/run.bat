@echo off
title Thần Long Mobile Auto Pro - Universal Launcher
color 0A

echo ================================================================
echo    THAN LONG MOBILE AUTO PRO - UNIVERSAL DUAL ENGINE
echo    (Tu dong nhan dien ca Ban Cai Dat PC va Gia Lap LDPlayer)
echo ================================================================
echo.

:: 1. Kiem tra quyen Administrator
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [LUU Y] Nen nhap chuot phai chon "Run as administrator"
    echo de auto co du quyen can thiep va click vao game Ban PC!
    echo.
)

:: 2. Kiem tra trinh thuc thi Python
set PYTHON_CMD=
python --version >nul 2>&1
if %errorlevel% equ 0 (
    set PYTHON_CMD=python
) else (
    py --version >nul 2>&1
    if %errorlevel% equ 0 (
        set PYTHON_CMD=py
    )
)

if "%PYTHON_CMD%"=="" (
    color 0C
    echo [LOI] May tinh cua ban chua cai dat Python hoac chua tich 'Add Python to PATH'!
    echo Vui long tai Python 3.10 hoac 3.11 tai https://www.python.org
    echo.
    pause
    exit /b 1
)

echo [*] Phat hien Python: %PYTHON_CMD%
%PYTHON_CMD% --version
echo.

:: 3. Kiem tra thu vien phu thuoc
echo [*] Kiem tra thu vien can thiet...
%PYTHON_CMD% -c "import PyQt5, cv2, numpy" >nul 2>&1
if %errorlevel% neq 0 (
    echo [*] Dang cai dat thu vien...
    %PYTHON_CMD% -m pip install --upgrade pip
    %PYTHON_CMD% -m pip install pywin32 PyQt5 opencv-python numpy Pillow adbutils
)

echo.
echo [*] Dang khoi dong Giao dien Auto Bot (main.py)...
%PYTHON_CMD% main.py

if %errorlevel% neq 0 (
    color 0C
    echo.
    echo [CANH BAO] Chuong trinh bi dung voi ma loi: %errorlevel%
    echo.
)

pause
