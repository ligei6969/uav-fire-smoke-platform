param([string]$NodeExecutable)
$ErrorActionPreference='Stop'
$frontend=Join-Path $PSScriptRoot 'web\frontend'
if(-not $NodeExecutable){
    $bundledNode='C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\node\bin\node.exe'
    if(Test-Path -LiteralPath $bundledNode){$NodeExecutable=$bundledNode}
    else{$NodeExecutable=(Get-Command node -ErrorAction Stop).Source}
}
$vite=Join-Path $frontend 'node_modules\vite\bin\vite.js'
if(-not (Test-Path -LiteralPath $vite)){throw '请先在 web/frontend 运行 npm ci 安装锁定依赖。'}
Push-Location -LiteralPath $frontend
try{& $NodeExecutable $vite --host 127.0.0.1; exit $LASTEXITCODE}finally{Pop-Location}
