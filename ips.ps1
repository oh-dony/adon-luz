$ErrorActionPreference = "Stop"
$dest = "C:\Users\adona\adon-luz\.env.local"
$raw = @(Get-Content $dest)
foreach ($par in @(@("TUYA_IP_SALA", "192.168.0.3"), @("TUYA_IP_ABAJUR", "192.168.0.2"))) {
    $key = $par[0]
    $line = "$key=$($par[1])"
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
Write-Output "ips gravados"
