@echo off
cd /d "%~dp0"
if not exist "%~dp0runtime\python\python.exe" (
    echo [X] √ª’“µΩ runtime\python\python.exe
    pause
    exit /b 1
)
"%~dp0runtime\python\python.exe" "%~dp0tools\restore.py"
exit /b 0
