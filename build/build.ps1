# Gera dist\ResgateGratis-vX.Y.Z.zip pronto para publicar no GitHub Releases.
# Uso (na raiz do projeto):  powershell -ExecutionPolicy Bypass -File build\build.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
$versao = (& $py -c "from resgategratis import __version__; print(__version__)").Trim()
Write-Host "== Resgate Grátis v$versao ==" -ForegroundColor Cyan

Write-Host "-> Testes"
& $py -m pytest -q tests
if ($LASTEXITCODE -ne 0) { throw "Testes falharam" }

Write-Host "-> PyInstaller"
& $py -m PyInstaller build\resgategratis.spec --noconfirm --clean --distpath dist --workpath build\tmp
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

Copy-Item LEIA-ME.txt dist\ResgateGratis\ -Force

$zip = "dist\ResgateGratis-v$versao.zip"
if (Test-Path $zip) { Remove-Item $zip }
# Em Python e com novas tentativas: o antivírus costuma travar os arquivos recém-gerados por alguns segundos.
& $py -c @"
import sys, time, zipfile
from pathlib import Path
origem, destino = Path('dist/ResgateGratis'), Path(sys.argv[1])
for tentativa in range(6):
    try:
        with zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for arq in sorted(origem.rglob('*')):
                if arq.is_file():
                    z.write(arq, Path('ResgateGratis') / arq.relative_to(origem))
        break
    except PermissionError as ex:
        print('arquivo em uso, tentando de novo...', ex.filename)
        time.sleep(5)
else:
    sys.exit('nao consegui compactar')
"@ $zip
if ($LASTEXITCODE -ne 0) { throw "Falha ao compactar" }
$hash = (Get-FileHash $zip -Algorithm SHA256).Hash
"$hash  $(Split-Path $zip -Leaf)" | Out-File "$zip.sha256" -Encoding ascii

$mb = "{0:N1}" -f ((Get-Item $zip).Length / 1MB)
Write-Host "OK: $zip ($mb MB)" -ForegroundColor Green
Write-Host "SHA256: $hash"
