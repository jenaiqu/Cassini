param([string]$Python = "py", [string]$InnoCompiler = "")
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable exited with code $LASTEXITCODE"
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
    $PythonOptions = @()
    if ($Python -eq "py") { $PythonOptions = @("-3.12") }
    Invoke-Checked $Python ($PythonOptions + @("-m", "venv", "$Build\venv"))
    $BuildPython = "$Build\venv\Scripts\python.exe"
    Invoke-Checked $BuildPython @("-m", "pip", "install", "--requirement", "$PSScriptRoot\requirements.txt")
    Invoke-Checked $BuildPython @("-c", "import platform, sqlite3, tkinter; assert platform.system() == 'Windows'; assert platform.machine().lower() in ('amd64', 'x86_64'); sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE f USING fts5(content)')")
    $Version = & $BuildPython -c "from cassini import __version__; print(__version__)"
    if ($LASTEXITCODE -ne 0 -or $Version -notmatch '^\d+\.\d+\.\d+$') { throw "Invalid package version" }
    Invoke-Checked $BuildPython @("-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
        "--onedir", "--name", "SKEVRO", "--paths", $Project, "--icon", "$PSScriptRoot\skevro.ico",
        "--distpath", "$Build\dist", "--workpath", "$Build\work", "--specpath", $Build,
        "$PSScriptRoot\launcher.py")
    Invoke-Checked $InnoCompiler @("/DAppVersion=$Version", "/DBundleDir=$Build\dist\SKEVRO",
        "/O$Build\installer", "$PSScriptRoot\SKEVRO.iss")
    $Installer = Join-Path $Build "installer\SKEVRO-$Version-Setup.exe"
    if (-not (Test-Path -LiteralPath $Installer -PathType Leaf)) { throw "Installer artifact was not created." }
    Get-FileHash -Algorithm SHA256 -LiteralPath $Installer
} finally {
    Pop-Location
}
