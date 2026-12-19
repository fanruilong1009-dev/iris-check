@echo off
cd /d "%~dp0.."
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || goto failed
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import cv2,win32crypt,scipy,cryptography,PIL" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r requirements.txt opencv-python pywin32 || goto failed
)
"%PY%" scripts\camera.py
:failed
pause
