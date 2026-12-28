@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
call "%~dp0launch.cmd" verify
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
