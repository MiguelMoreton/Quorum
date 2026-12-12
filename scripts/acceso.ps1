$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $raiz
try {
    & (Join-Path $raiz ".venv\Scripts\python.exe") -X utf8 -m quorum.ventana_windows
    $estado = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $estado
