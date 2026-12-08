@echo off
cd /d "%~dp0"
set "PYW=%~dp0runtime\python\pythonw.exe"
if not exist "%PYW%" (
    echo.
    echo [X] 没找到运行环境 runtime\python\pythonw.exe
    echo     请先运行 tools\setup_runtime.ps1 安装一次（约 3 分钟，需要联网）
    echo.
    pause
    exit /b 1
)
echo 图标风暴启动中：桌面上会出现一颗跟着鼠标跑的小球
start "" "%PYW%" "%~dp0main.py"
exit /b 0
