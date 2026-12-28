param(
    [int]$Port = 8765
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $HOME 'Documents\Codex\QuantLab\.venv\Scripts\uvicorn.exe'

Set-Location -LiteralPath $repo
Write-Host "QuantLab Text2Quant Workbench: http://127.0.0.1:$Port"
Write-Host "仅监听本机地址。按 Ctrl+C 停止。"
if (Test-Path -LiteralPath $python) {
    & $python 'quant_workbench.app:app' '--host' '127.0.0.1' '--port' "$Port"
    exit $LASTEXITCODE
}

$uvCommand = Get-Command -Name 'uv.exe' -ErrorAction SilentlyContinue
if ($null -ne $uvCommand) {
    & $uvCommand.Source 'run' '--no-project' '--with' 'fastapi' '--with' 'pydantic' '--with' 'uvicorn[standard]' 'uvicorn' 'quant_workbench.app:app' '--host' '127.0.0.1' '--port' "$Port"
    exit $LASTEXITCODE
}

$pythonCommand = Get-Command -Name 'python.exe' -ErrorAction SilentlyContinue
if ($null -eq $pythonCommand) {
    throw "找不到 QuantLab 虚拟环境中的 uvicorn，也找不到 python.exe。请先安装 Python 3.11+，再运行 pip install -r requirements.txt。"
}

& $pythonCommand.Source '-m' 'uvicorn' 'quant_workbench.app:app' '--host' '127.0.0.1' '--port' "$Port"
