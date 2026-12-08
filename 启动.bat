@echo off
cd /d "%~dp0"
set "PYW=%~dp0runtime\python\pythonw.exe"
if not exist "%PYW%" (
    echo.
    echo [X] 没找到运行环境 runtime\python\pythonw.exe
    echo     首次使用请先在项目根目录执行一次：
    echo.
    echo         powershell -ExecutionPolicy Bypass -File tools\setup_runtime.ps1
    echo.
    echo     约 3~5 分钟，需要联网。装完再双击本文件。
    echo.
    pause
    exit /b 1
)
echo 图标风暴启动中：桌面上会出现一颗跟着鼠标跑的小球
start "" "%PYW%" "%~dp0main.py"
exit /b 0
