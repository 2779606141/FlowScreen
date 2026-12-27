param([Parameter(Mandatory=$true)][string]$Pythonw)
$ErrorActionPreference = 'Stop'
$target = (Resolve-Path -LiteralPath $Pythonw).Path
if ([IO.Path]::GetFileName($target) -ne 'pythonw.exe') { throw 'Supply pythonw.exe from the installation environment' }
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'FlowScreen Desktop.lnk'
if (Test-Path -LiteralPath $link) { throw 'Startup shortcut already exists' }
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$shortcut.TargetPath = $target
$shortcut.Arguments = '-B -m flowscreen.desktop run --login'
$shortcut.WorkingDirectory = Split-Path -Parent $target
$shortcut.Save()
