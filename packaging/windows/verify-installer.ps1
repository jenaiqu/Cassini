param(
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version,
    [Parameter(Mandatory)][string]$Logs,
    [string]$PreviousInstaller = "",
    [string]$PreviousVersion = "0.0.6"
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Require-File([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing file: $Path" }
}

function Assert-Version([string]$Path) {
    Require-File $Path
    $Info = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($Path)
    $Actual = "$($Info.FileMajorPart).$($Info.FileMinorPart).$($Info.FileBuildPart).$($Info.FilePrivatePart)"
    if ($Actual -cne "$Version.0") { throw "Version mismatch on $Path, found $Actual." }
}

function Invoke-Step([string]$Label, [string]$Path, [string[]]$Options = @()) {
    $Process = Start-Process -FilePath $Path -ArgumentList $Options -Wait -PassThru
    if ($Process.ExitCode -ne 0) { throw "$Label failed with exit code $($Process.ExitCode)." }
}

if ($env:GITHUB_ACTIONS -ne "true" -or -not $env:RUNNER_TEMP) {
    throw "Run this verifier only in a disposable GitHub Actions Windows job."
}
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Build = Join-Path $Root 'build\skevro-windows'
$Installer = Join-Path $Build "installer\SKEVRO-$Version-Setup.exe"
$Bundled = Join-Path $Build 'dist\SKEVRO\SKEVRO.exe'
Assert-Version $Installer
Assert-Version $Bundled

$Target = Join-Path $env:RUNNER_TEMP "skevro-install-$([guid]::NewGuid().ToString('N'))"
$ProfilePath = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.quasar'
$Shortcuts = @(
    (Join-Path ([Environment]::GetFolderPath('DesktopDirectory', 'DoNotVerify')) 'SKEVRO.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Programs', 'DoNotVerify')) 'SKEVRO.lnk')
)
if ((Test-Path -LiteralPath $ProfilePath) -or @($Shortcuts | Where-Object { Test-Path -LiteralPath $_ }).Count) {
    throw "The installer acceptance job requires a clean, disposable runner user."
}
New-Item -ItemType Directory -Path $Logs, $ProfilePath | Out-Null
$Sentinel = Join-Path $ProfilePath 'installer-acceptance.txt'
'Disposable profile must survive uninstall.' | Set-Content -LiteralPath $Sentinel
$ExpectedProfile = (Get-FileHash -LiteralPath $Sentinel).Hash

$InstallLog = Join-Path $Logs 'install.log'
$UninstallLog = Join-Path $Logs 'uninstall.log'
$Uninstaller = Join-Path $Target 'unins000.exe'
$Installed = Join-Path $Target 'SKEVRO.exe'
try {
    if ($PreviousInstaller) {
        Require-File $PreviousInstaller
        $PreviousLog = Join-Path $Logs 'previous-install.log'
        Invoke-Step 'Install previous SKEVRO' $PreviousInstaller @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
            '/NOCLOSEAPPLICATIONS', '/TASKS=desktopicon', "/DIR=`"$Target`"", "/LOG=`"$PreviousLog`"")
        Require-File $Installed
        $PreviousInfo = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($Installed)
        if ($PreviousInfo.FileVersion -ne $PreviousVersion) { throw "The previous installer did not install $PreviousVersion." }
    }
    Invoke-Step 'Silent installation or in-place upgrade' $Installer @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
        '/NOCLOSEAPPLICATIONS', '/TASKS=desktopicon', "/DIR=`"$Target`"", "/LOG=`"$InstallLog`"")
    Assert-Version $Installed
    if ($PreviousInstaller -and (Get-FileHash -LiteralPath $Sentinel).Hash -ne $ExpectedProfile) {
        throw "The update changed the disposable Quasar profile."
    }
    Require-File $Uninstaller
    if ((Get-FileHash -LiteralPath $Installed).Hash -ne (Get-FileHash -LiteralPath $Bundled).Hash) {
        throw "The installed executable does not match the tested bundle."
    }
    foreach ($File in 'python312.dll', '_tkinter.pyd', 'tcl86t.dll', 'tk86t.dll', 'sqlite3.dll') {
        Require-File (Join-Path $Target "_internal\$File")
    }
    $Shell = New-Object -ComObject WScript.Shell
    foreach ($Shortcut in $Shortcuts) {
        Require-File $Shortcut
        if ($Shell.CreateShortcut($Shortcut).TargetPath -ine $Installed) {
            throw "Shortcut does not target the installed application: $Shortcut"
        }
    }

    $SavedPath = $env:PATH
    try {
        $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
        Invoke-Step 'Bundled Tcl, SQLite and Core smoke' $Installed @('--packaged-smoke')
    } finally {
        $env:PATH = $SavedPath
    }
} finally {
    if (Test-Path -LiteralPath $Uninstaller -PathType Leaf) {
        Invoke-Step 'Silent uninstall' $Uninstaller @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
            "/LOG=`"$UninstallLog`"")
    }
}

foreach ($File in @($Installed) + $Shortcuts) {
    if (Test-Path -LiteralPath $File) { throw "Uninstall left an installed file or shortcut: $File" }
}
Require-File $Sentinel
if ((Get-FileHash -LiteralPath $Sentinel).Hash -ne $ExpectedProfile) {
    throw "Uninstall changed the disposable Quasar profile."
}
Write-Host "Installed dependencies, shortcuts, packaged Core smoke, uninstall and profile preservation passed."
