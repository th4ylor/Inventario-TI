$ErrorActionPreference = 'Stop'
$taskProject = $PSScriptRoot
$taskPython = Join-Path $taskProject '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
        $taskRuntimePackage = Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime*' -ErrorAction SilentlyContinue |
            Sort-Object Version -Descending | Select-Object -First 1
        if ($taskRuntimePackage) {
            $taskInstalledPython = Join-Path $taskRuntimePackage.InstallLocation 'dependencies\python\python.exe'
            if (Test-Path -LiteralPath $taskInstalledPython) { $taskPython = $taskInstalledPython }
        }
    }
}
if (-not (Test-Path -LiteralPath $taskPython)) {
    $taskNode = Get-Command node -ErrorAction SilentlyContinue
    if ($taskNode) {
        $taskBundled = Join-Path (Split-Path (Split-Path (Split-Path $taskNode.Source))) 'python\python.exe'
        if (Test-Path -LiteralPath $taskBundled) { $taskPython = $taskBundled }
    }
}
if (-not (Test-Path -LiteralPath $taskPython)) {
    $taskAvailable = Get-Command python -ErrorAction SilentlyContinue
    if (-not $taskAvailable -or $taskAvailable.Source -like '*WindowsApps\python.exe') {
        throw 'Instale Python 3.12 ou mais recente e execute CONFIGURAR.cmd antes de iniciar.'
    }
    $taskPython = $taskAvailable.Source
}
$taskVersion = & $taskPython -c 'import sys; print("%d.%d.%d" % sys.version_info[:3]); raise SystemExit(0 if sys.version_info >= (3, 11, 2) else 1)'
if ($LASTEXITCODE -ne 0) { throw "Python $taskVersion encontrado. Este projeto requer Python 3.11.2 ou mais recente." }
$env:PYTHONPATH = Join-Path $taskProject '.dependencies'
Push-Location -LiteralPath $taskProject
try { & $taskPython -u (Join-Path $taskProject 'server.py') }
finally { Pop-Location }
