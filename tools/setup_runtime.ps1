param(
  [switch]$WithCamera
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$rt   = Join-Path $root "runtime"
$py   = Join-Path $rt "python"
$exe  = Join-Path $py "python.exe"

if (-not (Test-Path $exe)) {
  Write-Host "[1/4] 下载便携版 Python 3.12 ..."
  $zip = Join-Path $rt "py.zip"
  $url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
  $ProgressPreference = 'SilentlyContinue'
  Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing -TimeoutSec 300
  Write-Host "[2/4] 解压 ..."
  Expand-Archive -LiteralPath $zip -DestinationPath $py -Force
  Remove-Item $zip -Force
  # 让嵌入式解释器支持 site-packages
  $pth = Join-Path $py "python312._pth"
  @(
    "python312.zip",
    ".",
    "Lib\site-packages",
    "import site"
  ) | Set-Content -LiteralPath $pth -Encoding utf8
  New-Item -ItemType Directory -Force -Path (Join-Path $py "Lib\site-packages") | Out-Null
  Write-Host "[3/4] 安装 pip ..."
  $gp = Join-Path $rt "get-pip.py"
  Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $gp -UseBasicParsing -TimeoutSec 300
  & $exe $gp --no-warn-script-location
  Remove-Item $gp -Force
}

Write-Host "[4/4] 安装绘图依赖 ..."
& $exe -m pip install --no-warn-script-location --disable-pip-version-check -U pip
& $exe -m pip install --no-warn-script-location --disable-pip-version-check pillow numpy

if ($WithCamera) {
  Write-Host "安装摄像头手势依赖 (opencv + mediapipe) ..."
  & $exe -m pip install --no-warn-script-location --disable-pip-version-check opencv-python mediapipe
}

Write-Host "---- 自检 ----"
& $exe -c "import sys,PIL,numpy;print('python',sys.version);print('pillow',PIL.__version__);print('numpy',numpy.__version__)"
& $exe -c "import cv2,mediapipe as m;print('cv2',cv2.__version__);print('mediapipe',m.__version__)" 2>$null
Write-Host "DONE"