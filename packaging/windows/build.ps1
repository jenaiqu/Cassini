param([string]$Python = "py", [string]$InnoCompiler = "", [string]$Icon = "")
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Invoke-Checked {
    param([string]$Stage, [string]$Executable, [string[]]$Arguments)
    Write-Host "SKEVRO build: $Stage"
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "SKEVRO build failed during ${Stage}. $Executable exited with code $LASTEXITCODE."
    }
}

$Project = (Resolve-Path "$PSScriptRoot\..\..").Path
$Build = Join-Path $Project "build\skevro-windows"
if (-not $InnoCompiler) {
    $InnoCompiler = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
}
if (-not (Test-Path -LiteralPath $InnoCompiler -PathType Leaf)) {
    throw "Install Inno Setup 6 on the build host or pass -InnoCompiler with the path to ISCC.exe."
}

Push-Location $Project
try {
    if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
        throw "Python is unavailable. Install 64-bit Python 3.12 or pass -Python with the path to python.exe."
    }
    if (-not $Icon) { $Icon = "$PSScriptRoot\skevro.ico" }
    $Icon = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Icon)
    $PythonOptions = @()
    if ($Python -eq "py") { $PythonOptions = @("-3.12") }
    Invoke-Checked "create build environment" $Python ($PythonOptions + @("-m", "venv", "$Build\venv"))
    $BuildPython = "$Build\venv\Scripts\python.exe"
    $Metadata = "$Build\version-info.txt"
    $Preflight = & $BuildPython -c "import runpy; runpy.run_path(r'packaging/windows/preflight.py', run_name='__main__')" $Metadata $Icon
    if ($LASTEXITCODE -ne 0 -or @($Preflight).Count -ne 2) { throw "SKEVRO build preflight failed. See the messages above." }
    $Version, $IconState = $Preflight
    $IconOptions = @()
    $InstallerOptions = @()
    if ($IconState -eq "custom") {
        $IconOptions = @("--icon", $Icon)
        $InstallerOptions = @("/DBrandIcon=$Icon")
    } else {
        Write-Warning "SKEVRO icon unavailable or invalid. Using default executable and installer icons."
    }
    Invoke-Checked "install pinned build dependencies" $BuildPython @("-m", "pip", "install",
        "--require-hashes", "--only-binary=:all:", "--requirement", "$PSScriptRoot\requirements.txt")
    $BrandAssets = Join-Path $Project "skevro\assets"
    Invoke-Checked "bundle the desktop application" $BuildPython (@("-m", "PyInstaller", "--noconfirm", "--clean",
        "--windowed", "--onedir", "--name", "SKEVRO", "--paths", $Project, "--version-file", $Metadata,
        "--add-data", "${BrandAssets}:skevro/assets",
        "--distpath", "$Build\dist", "--workpath", "$Build\work", "--specpath", $Build,
        "$PSScriptRoot\launcher.py") + $IconOptions)
    $Executable = Join-Path $Build "dist\SKEVRO\SKEVRO.exe"
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) { throw "Desktop bundle executable was not created." }
    Invoke-Checked "compile the Windows installer" $InnoCompiler (@("/DAppVersion=$Version",
        "/DBundleDir=$Build\dist\SKEVRO", "/O$Build\installer") + $InstallerOptions + @("$PSScriptRoot\SKEVRO.iss"))
    $Installer = Join-Path $Build "installer\SKEVRO-$Version-Setup.exe"
    if (-not (Test-Path -LiteralPath $Installer -PathType Leaf)) { throw "Installer artifact was not created." }
    Get-FileHash -Algorithm SHA256 -LiteralPath $Installer
} finally {
    Pop-Location
}
