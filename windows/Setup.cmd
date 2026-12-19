@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File "%~dp0Check-Hello.ps1" -OpenSettings
if errorlevel 1 (
  echo If PowerShell is restricted, press Win+R and enter ms-settings:signinoptions
)
pause
