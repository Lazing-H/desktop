"""生成两个 .bat 启动器。

为什么用脚本生成：Windows 的 cmd 读取批处理时按 ANSI(936) 解码、并且要求 CRLF 换行，
直接写 UTF-8 + LF 的中文批处理会出现 “'cho' 不是内部或外部命令” 这类乱码错误。
这里统一写成 GBK + CRLF。
"""
from __future__ import annotations

import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

START = r"""@echo off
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
"""

RESTORE = r"""@echo off
cd /d "%~dp0"
if not exist "%~dp0runtime\python\python.exe" (
    echo [X] 没找到 runtime\python\python.exe
    pause
    exit /b 1
)
"%~dp0runtime\python\python.exe" "%~dp0tools\restore.py"
exit /b 0
"""


def main() -> None:
    for name, text in (("启动.bat", START), ("恢复图标.bat", RESTORE)):
        p = os.path.join(ROOT, name)
        with open(p, "wb") as f:
            f.write(text.replace("\n", "\r\n").encode("gbk"))
        print("已写入", p)


if __name__ == "__main__":
    main()