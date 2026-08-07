@echo off
title HỆ THỐNG PHÁT HIỆN VỊ TRÍ
color 0A

echo ========================================
echo   HỆ THỐNG PHÁT HIỆN VỊ TRÍ
echo   Làng chính / Làng đêm
echo ========================================
echo.

:: Kiểm tra Python đã cài chưa
python --version >nul 2>&1
if errorlevel 1 (
    echo [LOI] Python chua duoc cai dat!
    echo Vui long cai Python tu: https://www.python.org/downloads/
    pause
    exit /b
)

:: Hiển thị phiên bản Python
echo [INFO] Python version:
python --version
echo.

:: Kiểm tra và cài đặt thư viện
echo [INFO] Kiem tra thu vien can thiet...
echo.

:: Kiểm tra OpenCV
python -c "import cv2" >nul 2>&1
if errorlevel 1 (
    echo [WARNING] OpenCV chua duoc cai!
    echo Dang cai OpenCV...
    pip install opencv-python
    echo.
)

:: Kiểm tra Pillow
python -c "import PIL" >nul 2>&1
if errorlevel 1 (
    echo [WARNING] Pillow chua duoc cai!
    echo Dang cai Pillow...
    pip install Pillow
    echo.
)

:: Kiểm tra NumPy
python -c "import numpy" >nul 2>&1
if errorlevel 1 (
    echo [WARNING] NumPy chua duoc cai!
    echo Dang cai NumPy...
    pip install numpy
    echo.
)

echo [INFO] Tat ca thu vien da san sang!
echo.

:: Chạy chương trình
echo [INFO] Khoi dong chuong trinh...
echo ========================================
echo.

python gui.py

:: Nếu lỗi thì dừng lại
if errorlevel 1 (
    echo.
    echo [LOI] Chuong trinh gap loi!
    echo Vui long kiem tra lai.
    pause
)

echo.
echo ========================================
echo   CAM ON BAN DA SU DUNG CHUONG TRINH!
echo ========================================
pause