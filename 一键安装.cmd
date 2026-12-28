@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
call "%~dp0launch.cmd" install
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto done
echo 如需首次填写或联网检查，请在弹出的管理窗口内操作。
choice /C YN /N /T 15 /D N /M "现在打开授权管理吗？ Y / N（默认 N）"
if errorlevel 2 goto done
call "%~dp0launch.cmd" auth
:done
pause
exit /b %RC%
