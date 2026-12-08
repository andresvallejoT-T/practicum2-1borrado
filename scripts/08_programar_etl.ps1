# Programa la ejecucion diaria del pipeline ETL (equivalente de cron en Windows).
#
# Uso, desde la raiz del proyecto:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\08_programar_etl.ps1 -Hora 02:00
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\08_programar_etl.ps1 -Quitar
#
# La tarea ejecuta: python local.py etl ejecutar --config <Config>
# Solo corre mientras tu usuario tiene la sesion iniciada; no pide permisos de administrador.
# La bitacora de texto queda en .local\logs\etl.log y las ejecuciones en la tabla ejecucion.
param(
    [string]$Hora = '02:00',
    [string]$Config = 'config\etl_loja.json',
    [string]$Nombre = 'OpenData ETL',
    [switch]$Quitar
)
. "$PSScriptRoot\comun.ps1"

if ($Quitar) {
    if (Get-ScheduledTask -TaskName $Nombre -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $Nombre -Confirm:$false
        Write-Host "Tarea '$Nombre' eliminada."
    } else {
        Write-Host "No existe la tarea '$Nombre'."
    }
    return
}

Require-PythonProyecto
$RutaConfig = Join-Path $Proyecto $Config
if (-not (Test-Path -LiteralPath $RutaConfig)) { throw "No existe la configuracion: $RutaConfig" }
$Momento = [datetime]::ParseExact($Hora, 'HH:mm', $null)

$Accion = New-ScheduledTaskAction -Execute $PythonProyecto `
    -Argument ('local.py etl ejecutar --config "' + $Config + '"') -WorkingDirectory $Proyecto
$Disparador = New-ScheduledTaskTrigger -Daily -At $Momento
$Opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName $Nombre -Action $Accion -Trigger $Disparador -Settings $Opciones `
    -Description 'Pipeline OpenData ETL (INEC + SRI). Ver .local\logs\etl.log' -Force | Out-Null

Write-Host "Tarea '$Nombre' programada todos los dias a las $Hora."
Write-Host "Probar ahora:  Start-ScheduledTask -TaskName '$Nombre'"
Write-Host "Ver resultado: .\.venv\Scripts\python.exe local.py etl estado"
