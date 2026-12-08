@echo off
cd /d "%~dp0"
rem 优先用内置运行时；没有（例如刚 clone 还没装依赖）就退回系统 Python
rem 应急还原只用标准库，任何 Python 3 都能跑
set "PYCMD="
if exist "%~dp0runtime\python\python.exe" set "PYCMD="%~dp0runtime\python\python.exe""

if not defined PYCMD (
    where py >nul 2>nul
    if not errorlevel 1 set "PYCMD=py -3"
)
if not defined PYCMD (
    where python >nul 2>nul
    if not errorlevel 1 set "PYCMD=python"
)

if not defined PYCMD (
    echo [X] 没找到可用的 Python
    echo     先运行 tools\setup_runtime.ps1 安装一次，或自行安装 Python 3
    pause
    exit /b 1
)

%PYCMD% "%~dp0tools\restore.py"
exit /b 0
