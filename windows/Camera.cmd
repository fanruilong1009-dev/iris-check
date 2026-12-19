@echo off
setlocal
cd /d "%~dp0.." || goto failed
set "PY=.venv-camera\Scripts\python.exe"
if not exist "%PY%" (
  py -3.12 -m venv .venv-camera || goto failed
)
"%PY%" -c "import cv2,win32crypt,scipy,cryptography,PIL,PySide6.QtWidgets,onnxruntime" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r requirements-camera.txt || goto failed
)
if /i "%~1"=="--demo" (
  "%PY%" scripts\camera.py --demo
) else (
  "%PY%" scripts\camera.py
)
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python 3.12, the py launcher, network access, and the error above.
pause
exit /b 1
