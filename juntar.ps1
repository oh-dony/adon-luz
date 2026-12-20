$ErrorActionPreference = "Stop"
$extra = "C:\Users\adona\adon-luz\local-extra.env"
$dest = "C:\Users\adona\adon-luz\.env.local"
$raw = @(Get-Content $dest)
foreach ($line in @(Get-Content $extra)) {
    if ($line -notmatch '^([^=]+)=') { continue }
    $key = $Matches[1]
    $found = $false
    for ($i = 0; $i -lt $raw.Count; $i++) {
        if ($raw[$i] -like "$key=*") {
            $raw[$i] = $line
            $found = $true
        }
    }
    if (-not $found) { $raw += $line }
}
Set-Content -Path $dest -Value $raw -Encoding ascii
Remove-Item $extra -Force
$temSala = $false
$temAbajur = $false
foreach ($line in $raw) {
    if ($line -like "TUYA_LOCAL_SALA=*" -and $line.Length -gt 20) { $temSala = $true }
    if ($line -like "TUYA_LOCAL_ABAJUR=*" -and $line.Length -gt 20) { $temAbajur = $true }
}
Write-Output ("chaves sala=" + $temSala + " abajur=" + $temAbajur)
