$ErrorActionPreference = "Stop"
Get-Process AdonLuz -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
& powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\adona\adon-luz\build.ps1"
Copy-Item "C:\Users\adona\adon-luz\.env.local" "C:\Users\adona\adon-luz\dist\.env.local" -Force
$abrir = "C:\Users\adona\adon-luz\abrir.ps1"
"`$pasta = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Adon Luz'`r`nStart-Process (Join-Path `$pasta 'AdonLuz.exe') -WorkingDirectory `$pasta`r`n" | Set-Content -Path $abrir -Encoding ASCII
$tarefa = "AdonLuz"
schtasks /Create /TN $tarefa /TR "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File C:\Users\adona\adon-luz\abrir.ps1" /SC ONCE /ST 00:00 /IT /F | Out-Null
schtasks /Run /TN $tarefa | Out-Null
Start-Sleep -Seconds 3
schtasks /Delete /TN $tarefa /F | Out-Null
$proc = Get-Process AdonLuz -ErrorAction SilentlyContinue
if ($proc) { Write-Output ("rodando " + ($proc.Id -join " ")) } else { Write-Output "nao ficou aberto" }
