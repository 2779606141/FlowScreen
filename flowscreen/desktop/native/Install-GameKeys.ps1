#Requires -RunAsAdministrator
# Optional. Run only from a reviewed source tree. Build directly in Program Files.
$ErrorActionPreference = 'Stop'
$name = 'Flow480 Navigation'
$dest = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) $name
if ((Test-Path -LiteralPath $dest) -or (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)) {
    throw 'Existing navigation installation detected. Nothing changed.'
}
$exe = Join-Path $dest 'Flow480Navigation.exe'
$compiler = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
New-Item -ItemType Directory -Path $dest | Out-Null
& $compiler /nologo /target:winexe /platform:x64 /optimize+ /r:System.Windows.Forms.dll /r:System.Drawing.dll "/out:$exe" (Join-Path $PSScriptRoot 'Flow480Navigation.cs') (Join-Path $PSScriptRoot 'RawArrows.cs')
if ($LASTEXITCODE -ne 0) {throw 'Compilation failed'}
$check = Start-Process -FilePath $exe -ArgumentList '--check' -Wait -PassThru -WindowStyle Hidden
if ($check.ExitCode -ne 0) {throw 'Keyboard routing check failed'}
$action = New-ScheduledTaskAction -Execute $exe -WorkingDirectory $dest
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $identity
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
Start-ScheduledTask -TaskName $name
