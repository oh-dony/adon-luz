$ErrorActionPreference = "Stop"
$raiz = "C:\Users\adona\adon-luz"
Set-Location $raiz
$py = "C:\Users\adona\AppData\Local\Programs\Python\Python314\python.exe"
& $py -m pip install --disable-pip-version-check -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "pip falhou" }
& $py -m PyInstaller --noconfirm --clean --onefile --noconsole --name AdonLuz --paths $raiz --collect-all comtypes --hidden-import dxcam --hidden-import dxcam.processor._numpy_kernels --hidden-import adon_luz.cor --hidden-import adon_luz.oklab --hidden-import adon_luz.quadro --hidden-import adon_luz.janela --hidden-import adon_luz.bandeja --hidden-import adon_luz.ajustes --hidden-import adon_luz.ritmo --hidden-import adon_luz.servidor --hidden-import pystray._win32 --hidden-import adon_luz.tuya --hidden-import adon_luz.chaves --hidden-import adon_luz.local --hidden-import adon_luz.captura --collect-all tinytuya --collect-all cryptography "$raiz\adon_luz\__main__.py"
if ($LASTEXITCODE -ne 0) { throw "pyinstaller falhou" }
$desktop = [Environment]::GetFolderPath("Desktop")
$pronto = Join-Path $desktop "Adon Luz"
New-Item -ItemType Directory -Force -Path $pronto | Out-Null
Copy-Item "$raiz\dist\AdonLuz.exe" "$pronto\AdonLuz.exe" -Force
# O programa renova a chave no .env.local da Área de Trabalho: o daqui pode estar velho.
if ((Test-Path "$raiz\.env.local") -and -not (Test-Path "$pronto\.env.local")) {
    Copy-Item "$raiz\.env.local" "$pronto\.env.local" -Force
}
Write-Output ("PRONTO " + (Join-Path $pronto "AdonLuz.exe"))
Write-Output ("TAMANHO " + (Get-Item "$pronto\AdonLuz.exe").Length)
