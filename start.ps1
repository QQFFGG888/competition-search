$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv --python 3.12 .venv
        if ($LASTEXITCODE -ne 0) { throw '无法创建 Python 3.12 环境' }
        uv pip install --python $python -r requirements.txt
    } else {
        py -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw '请安装 Python 3.12 或 uv' }
        & $python -m pip install -r requirements.txt
    }
    if ($LASTEXITCODE -ne 0) { throw '依赖安装失败' }
}
if (!(Get-Command node -ErrorAction SilentlyContinue)) { throw '联网检索需要 Node.js 18 或更新版本' }
$systemProxy = Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
if (!$env:HTTPS_PROXY -and $systemProxy.ProxyEnable -and $systemProxy.ProxyServer -match '^127\.0\.0\.1:\d+$') {
    $env:HTTPS_PROXY = "http://$($systemProxy.ProxyServer)"
}
& $python -X utf8 -m uvicorn backend.main:app --host 127.0.0.1 --port 18721 --no-access-log
