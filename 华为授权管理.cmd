@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
call "%~dp0launch.cmd" auth
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
