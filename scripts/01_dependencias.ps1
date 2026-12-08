. "$PSScriptRoot\comun.ps1"
Push-Location $Proyecto
try {
    if (-not (Test-Path -LiteralPath $PythonProyecto)) {
        # Versiones probadas, de la preferida a la mas nueva (3.15 no se ha probado).
        $Version = $null
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $Anterior = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            foreach ($v in '3.11','3.12','3.13','3.14') {
                cmd /c "py -$v -c ""import sys"" >nul 2>&1"
                if ($LASTEXITCODE -eq 0) { $Version = $v; break }
            }
            $ErrorActionPreference = $Anterior
        }
        if ($Version) {
            Write-Host "Creando .venv con Python $Version"
            Invoke-Paso 'py' @("-$Version",'-m','venv','.venv')
        } elseif (Get-Command python -ErrorAction SilentlyContinue) {
            Invoke-Paso 'python' @('-m','venv','.venv')
        } else { throw 'Instala Python 3.11 a 3.14 de 64 bits y vuelve a abrir PowerShell.' }
    }
    Invoke-Paso $PythonProyecto @('-c','import sys,struct; assert sys.version_info >= (3,11) and struct.calcsize(''P'')==8, ''Se requiere Python >=3.11 de 64 bits''')
    Invoke-Paso $PythonProyecto @('-m','pip','install','-r','requirements.txt')
    Invoke-Paso $PythonProyecto @('-m','pip','check')
} finally { Pop-Location }
