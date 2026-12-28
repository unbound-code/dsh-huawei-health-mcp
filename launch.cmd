@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "TASK=%~1"
if not defined TASK set "TASK=install"
for %%V in (3.12 3.13 3.14) do (
  py -%%V -I -c "import sys,platform;sys.exit(0 if platform.machine().upper() in ('AMD64','X86_64') and sys.maxsize > 4294967296 else 1)" >nul 2>&1
  if not errorlevel 1 (
    py -%%V -I -B -X utf8 tools\installer.py "%TASK%"
    goto finish
  )
)
where python.exe >nul 2>&1
if errorlevel 1 goto missing
python.exe -I -c "import sys;sys.exit(0 if (3,12) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
if errorlevel 1 goto missing
python.exe -I -B -X utf8 tools\installer.py "%TASK%"
:finish
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo 请查看上方提示及安装说明。已有配置请先保留。
popd
exit /b %RC%
:missing
echo 没有找到可用的 Python。请安装标准 Windows x64 Python 3.12 至 3.14，包含 pip、Tcl/Tk，并启用启动器或 PATH。
echo https://www.python.org/downloads/windows/
popd
exit /b 2
