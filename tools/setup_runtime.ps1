#Requires -Version 5.1
<#
  图标风暴 ICONSTORM · 一次性安装运行环境

  用法（在项目根目录）：
    powershell -ExecutionPolicy Bypass -File tools\setup_runtime.ps1
    powershell -ExecutionPolicy Bypass -File tools\setup_runtime.ps1 -NoMirror   # 走官方源
    powershell -ExecutionPolicy Bypass -File tools\setup_runtime.ps1 -Force      # 重建运行时

  做四件事：下载便携 Python 3.12 → 解压并开启 site-packages → 装 pip →
  按 requirements.txt 装依赖（版本以 requirements.txt 为准，脚本不再单独指定）。
#>
param(
    [switch]$NoMirror,   # 不用国内镜像，走 python.org / PyPI 官方源
    [switch]$Force       # 删掉已有 runtime\python 重新安装
)

$ErrorActionPreference = "Stop"
$ProgressPreference    = "SilentlyContinue"

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$rt   = Join-Path $root "runtime"
$py   = Join-Path $rt "python"
$exe  = Join-Path $py "python.exe"
$req  = Join-Path $root "requirements.txt"

if (-not (Test-Path $req)) { throw "找不到 requirements.txt：$req" }

# ---------- 下载源 ----------
$pyUrl = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
$pyUrls = if ($NoMirror) { @($pyUrl) } else { @(
    "https://registry.npmmirror.com/-/binary/python/3.12.10/python-3.12.10-embed-amd64.zip",
    $pyUrl
) }

$pipArgs = @("--no-warn-script-location", "--disable-pip-version-check")
if (-not $NoMirror) {
    $pipArgs += @("-i", "https://pypi.tuna.tsinghua.edu.cn/simple")
    Write-Host "pip 源：清华镜像（想用官方源加 -NoMirror）"
}

# ---------- 1~3. 便携 Python ----------
if ($Force -and (Test-Path $py)) {
    Write-Host "[-] -Force：删除已有 $py"
    Remove-Item -LiteralPath $py -Recurse -Force
}

if (-not (Test-Path $exe)) {
    Write-Host "[1/4] 下载便携版 Python 3.12.10 ..."
    New-Item -ItemType Directory -Force -Path $rt | Out-Null
    $zip = Join-Path $rt "py.zip"
    $downloaded = $false
    foreach ($u in $pyUrls) {
        try {
            Write-Host "      <- $u"
            Invoke-WebRequest -Uri $u -OutFile $zip -UseBasicParsing -TimeoutSec 600
            if ((Test-Path $zip) -and (Get-Item $zip).Length -gt 5MB) { $downloaded = $true; break }
            Write-Host "      文件不完整，换下一个源"
        } catch {
            Write-Host "      失败：$($_.Exception.Message)"
        }
    }
    if (-not $downloaded) {
        throw "Python 运行时下载失败。请检查网络，或加 -NoMirror 走官方源重试。"
    }

    Write-Host "[2/4] 解压到 runtime\python ..."
    Expand-Archive -LiteralPath $zip -DestinationPath $py -Force
    Remove-Item -LiteralPath $zip -Force

    # 嵌入式解释器默认不认 site-packages，这里手动打开（纯 ASCII，无 BOM）
    $pth = Join-Path $py "python312._pth"
    [IO.File]::WriteAllLines($pth, @(
        "python312.zip",
        ".",
        "Lib\site-packages",
        "import site"
    ), (New-Object System.Text.UTF8Encoding($false)))
    New-Item -ItemType Directory -Force -Path (Join-Path $py "Lib\site-packages") | Out-Null

    Write-Host "[3/4] 安装 pip ..."
    $gp = Join-Path $rt "get-pip.py"
    Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $gp -UseBasicParsing -TimeoutSec 600
    & $exe $gp @pipArgs
    if ($LASTEXITCODE -ne 0) { throw "pip 安装失败（退出码 $LASTEXITCODE）" }
    Remove-Item -LiteralPath $gp -Force
} else {
    Write-Host "[1/4] 已有运行时，跳过下载（要重装加 -Force）"
}

# ---------- 4. 依赖 ----------
Write-Host "[4/4] 安装依赖：requirements.txt ..."
& $exe -m pip install @pipArgs -U pip
& $exe -m pip install @pipArgs -r $req
if ($LASTEXITCODE -ne 0) { throw "依赖安装失败（pip 退出码 $LASTEXITCODE）" }

# ---------- 自检 ----------
Write-Host ""
Write-Host "---- 自检 ----"
& $exe -c "import sys,PIL,numpy;print('python  ', sys.version.split()[0]);print('pillow  ', PIL.__version__);print('numpy   ', numpy.__version__)"
if ($LASTEXITCODE -ne 0) { throw "自检失败：Pillow / numpy 导入异常" }
& $exe -c "import cv2,mediapipe as m;print('opencv  ', cv2.__version__);print('mediapipe', m.__version__)"
if ($LASTEXITCODE -ne 0) { throw "自检失败：opencv / mediapipe 导入异常" }

# 顺带验证项目自身模块能 import（不启动 GUI）
# 注意：嵌入式 Python 带 ._pth 时处于隔离模式，python -c 不会自动把 cwd 放进 sys.path，
# 所以这里显式插入项目根目录
& $exe -c "import sys; sys.path.insert(0, r'$root'); from app import scene, overlay, desktop_icons, icon_assets; print('项目模块  正常')"
if ($LASTEXITCODE -ne 0) { throw "自检失败：app 包导入异常" }

Write-Host ""
Write-Host "DONE — 现在双击 启动.bat 即可运行" -ForegroundColor Green
