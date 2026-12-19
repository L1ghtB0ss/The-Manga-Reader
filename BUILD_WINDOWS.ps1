param(
    [switch]$OnlyInstaller
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$DistRoot = Join-Path $ProjectRoot "dist"
$BuildRoot = Join-Path $ProjectRoot "build"
$AppDist = Join-Path $DistRoot "TheMangaReader"
$ZipPath = Join-Path $ProjectRoot "TheMangaReader_Windows_Portable.zip"
$InstallerDir = Join-Path $ProjectRoot "installer_output"
$VersionSource = Join-Path $ProjectRoot "the_manga_reader\version.py"
$VersionMatch = [regex]::Match(
    (Get-Content -LiteralPath $VersionSource -Raw),
    '^\s*APP_VERSION\s*=\s*"([^"]+)"',
    [System.Text.RegularExpressions.RegexOptions]::Multiline
)
if (-not $VersionMatch.Success) {
    throw "No se pudo leer APP_VERSION desde the_manga_reader\version.py."
}
$AppVersion = $VersionMatch.Groups[1].Value
$InstallerPath = Join-Path $InstallerDir "TheMangaReader_Setup_v$AppVersion.exe"
$BrandingDir = Join-Path $ProjectRoot "assets\branding"
$BrandIcon = Join-Path $BrandingDir "TheMangaReader.ico"
$BrandLogo = Join-Path $BrandingDir "TheMangaReader_Logo_1024.png"
$BrandIconDark = Join-Path $BrandingDir "TheMangaReader_Dark.ico"
$BrandLogoDark = Join-Path $BrandingDir "TheMangaReader_Logo_White_1024.png"

function Find-NsisCompiler {
    if ($env:NSIS_COMPILER -and (Test-Path -LiteralPath $env:NSIS_COMPILER)) {
        return (Resolve-Path -LiteralPath $env:NSIS_COMPILER).Path
    }

    $command = Get-Command "makensis.exe" -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }

    $candidates = @()
    if ($env:NSISDIR) { $candidates += (Join-Path $env:NSISDIR "makensis.exe") }
    if ($env:ProgramFiles) { $candidates += (Join-Path $env:ProgramFiles "NSIS\makensis.exe") }
    if (${env:ProgramFiles(x86)}) { $candidates += (Join-Path ${env:ProgramFiles(x86)} "NSIS\makensis.exe") }

    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }
    return $null
}

Write-Host "====================================================" -ForegroundColor Cyan
Write-Host " THE MANGA READER — DISTRIBUCIÓN WINDOWS v$AppVersion" -ForegroundColor Cyan
Write-Host " PySide6 Essentials + PDFium + PyInstaller + NSIS" -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "Proyecto: $ProjectRoot"

if (-not (Test-Path -LiteralPath $BrandIcon -PathType Leaf)) {
    throw "No se encontró el icono de Windows: $BrandIcon"
}
if (-not (Test-Path -LiteralPath $BrandLogo -PathType Leaf)) {
    throw "No se encontró el logo PNG negro: $BrandLogo"
}
if (-not (Test-Path -LiteralPath $BrandIconDark -PathType Leaf)) {
    throw "No se encontró el icono blanco para temas oscuros: $BrandIconDark"
}
if (-not (Test-Path -LiteralPath $BrandLogoDark -PathType Leaf)) {
    throw "No se encontró el logo blanco para temas oscuros: $BrandLogoDark"
}

if (-not $OnlyInstaller) {
    if (-not (Test-Path -LiteralPath $PythonExe)) {
        throw "No se encontró .venv\Scripts\python.exe. Crea el entorno e instala requirements.txt primero."
    }

    Write-Host "`n[1/7] Ejecutando pruebas del actualizador..." -ForegroundColor Yellow
    Push-Location $ProjectRoot
    try {
        & $PythonExe -m unittest discover -s tests -v
        if ($LASTEXITCODE -ne 0) { throw "Las pruebas del actualizador no se superaron." }
    } finally {
        Pop-Location
    }

    Write-Host "`n[2/7] Comprobando dependencias de ejecución..." -ForegroundColor Yellow
    & $PythonExe -m pip check
    if ($LASTEXITCODE -ne 0) { throw "pip check encontró dependencias incompatibles." }

    & $PythonExe -c "import PySide6.QtCore, PySide6.QtGui, PySide6.QtWidgets, pypdfium2, PIL, rarfile; print('Dependencias de ejecución: OK')"
    if ($LASTEXITCODE -ne 0) { throw "Falta una dependencia de ejecución. Ejecuta pip install -r requirements.txt." }

    Write-Host "`n[3/7] Instalando PyInstaller..." -ForegroundColor Yellow
    & $PythonExe -m pip install --upgrade -r (Join-Path $ProjectRoot "requirements-build.txt")
    if ($LASTEXITCODE -ne 0) { throw "No se pudo instalar PyInstaller." }

    Write-Host "`n[4/7] Recopilando licencias del entorno exacto..." -ForegroundColor Yellow
    Push-Location $ProjectRoot
    try {
        & $PythonExe (Join-Path $ProjectRoot "collect_third_party_licenses.py") --output licenses
        if ($LASTEXITCODE -ne 0) { throw "No se pudo generar el inventario de licencias." }
    } finally {
        Pop-Location
    }

    $PdfiumLicenseRoot = Join-Path $ProjectRoot "licenses\third_party\pypdfium2"
    $PdfiumBuildLicenses = @()
    if (Test-Path $PdfiumLicenseRoot) {
        $PdfiumBuildLicenses = @(Get-ChildItem -LiteralPath $PdfiumLicenseRoot -Directory -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.Name -eq "BUILD_LICENSES" })
    }
    if ($PdfiumBuildLicenses.Count -eq 0) {
        throw "No se encontró BUILD_LICENSES de PDFium en la rueda instalada. No se genera una distribución pública con avisos incompletos. Revisa licenses\third_party\pypdfium2."
    }

    Write-Host "`n[5/7] Buscando extractor RAR externo..." -ForegroundColor Yellow
    Write-Host "No se incluirá UnRAR en el producto por defecto. CBR usará un extractor compatible instalado por el usuario." -ForegroundColor DarkYellow

    if (Test-Path $DistRoot) { Remove-Item -LiteralPath $DistRoot -Recurse -Force }
    if (Test-Path $BuildRoot) { Remove-Item -LiteralPath $BuildRoot -Recurse -Force }
    $SpecFile = Join-Path $ProjectRoot "TheMangaReader.spec"
    if (Test-Path $SpecFile) { Remove-Item -LiteralPath $SpecFile -Force }

    $PyInstallerArgs = @(
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir",
        "--name", "TheMangaReader",
        "--icon", $BrandIcon,
        "--add-data", "$BrandIcon;assets/branding",
        "--add-data", "$BrandLogo;assets/branding",
        "--add-data", "$BrandIconDark;assets/branding",
        "--add-data", "$BrandLogoDark;assets/branding",
        "--hidden-import", "PySide6.QtCore",
        "--hidden-import", "PySide6.QtGui",
        "--hidden-import", "PySide6.QtWidgets",
        "--collect-all", "shiboken6",
        "--collect-all", "pypdfium2",
        "--collect-all", "pypdfium2_raw",
        "--collect-all", "PIL",
        "--hidden-import", "rarfile",
        "--hidden-import", "pypdfium2.raw",
        "--hidden-import", "pypdfium2_raw",
        "--hidden-import", "pypdfium2_raw.bindings",
        "--add-data", "$ProjectRoot\licenses;licenses",
        "main.py"
    )

    Write-Host "`n[6/7] Ejecutando PyInstaller..." -ForegroundColor Yellow
    Push-Location $ProjectRoot
    try {
        & $PythonExe -m PyInstaller @PyInstallerArgs
        if ($LASTEXITCODE -ne 0) { throw "PyInstaller terminó con un error." }
    } finally {
        Pop-Location
    }

    $ExePath = Join-Path $AppDist "TheMangaReader.exe"
    if (-not (Test-Path -LiteralPath $ExePath)) {
        throw "No se encontró el ejecutable esperado: $ExePath"
    }

    # Garantiza que los avisos se copien íntegros junto a la aplicación.
    $DistLicenses = Join-Path $AppDist "licenses"
    if (Test-Path $DistLicenses) { Remove-Item -LiteralPath $DistLicenses -Recurse -Force }
    New-Item -ItemType Directory -Path $DistLicenses -Force | Out-Null
    Copy-Item -Path (Join-Path $ProjectRoot "licenses\*") -Destination $DistLicenses -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $ProjectRoot "LEEME.txt") -Destination $AppDist -Force
    Copy-Item -LiteralPath (Join-Path $ProjectRoot "AVISO_LICENCIAS.txt") -Destination $AppDist -Force

    Write-Host "Creando ZIP portable..." -ForegroundColor Yellow
    if (Test-Path $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }
    Compress-Archive -Path (Join-Path $AppDist "*") -DestinationPath $ZipPath -CompressionLevel Optimal

    Write-Host "`nPortable creado: $ZipPath" -ForegroundColor Green
} else {
    if (-not (Test-Path (Join-Path $AppDist "TheMangaReader.exe"))) {
        throw "No existe dist\TheMangaReader\TheMangaReader.exe. Ejecuta primero BUILD_WINDOWS.ps1 sin -OnlyInstaller."
    }
}

Write-Host "`n[7/7] Buscando NSIS (makensis.exe)..." -ForegroundColor Yellow
$NsisCompiler = Find-NsisCompiler
if (-not $NsisCompiler) {
    Write-Host "NSIS no está instalado. El portable está listo, pero aún no se creó el instalador." -ForegroundColor Yellow
    Write-Host "Instala NSIS desde https://nsis.sourceforge.io/Download y vuelve a ejecutar: .\BUILD_WINDOWS.ps1 -OnlyInstaller" -ForegroundColor Cyan
} else {
    New-Item -ItemType Directory -Path $InstallerDir -Force | Out-Null
    if (Test-Path $InstallerPath) { Remove-Item -LiteralPath $InstallerPath -Force }

    Write-Host "NSIS: $NsisCompiler" -ForegroundColor Green
    Push-Location $ProjectRoot
    try {
        & $NsisCompiler /V2 /NOCD "/DAPP_VERSION=$AppVersion" (Join-Path $ProjectRoot "TheMangaReader.nsi")
        if ($LASTEXITCODE -ne 0) { throw "NSIS no pudo generar el instalador." }
    } finally {
        Pop-Location
    }

    if (-not (Test-Path -LiteralPath $InstallerPath)) {
        throw "NSIS terminó sin crear el instalador esperado: $InstallerPath"
    }
    Write-Host "Instalador creado: $InstallerPath" -ForegroundColor Green
}

Write-Host "`nPROCESO FINALIZADO" -ForegroundColor Green
Write-Host "La desinstalación no elimina %LOCALAPPDATA%\TheMangaReader." -ForegroundColor Cyan
Read-Host "Presiona ENTER para cerrar"
