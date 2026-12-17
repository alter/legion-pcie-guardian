[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('Monitor','Trial','Remove')][string]$Mode = 'Monitor',
    [switch]$AnyLoad
)
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'guardian.py'
$file = Join-Path ([Environment]::GetFolderPath('Startup')) 'PCIe Guardian.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($file)
if ((Test-Path -LiteralPath $file) -and !$link.Arguments.Contains('"' + $script + '"')) {
    throw "A different installation owns $file. Leave it in place or remove its shortcut manually."
}
if ($Mode -eq 'Remove') {
    if ((Test-Path -LiteralPath $file) -and $PSCmdlet.ShouldProcess($file,'Remove sign-in shortcut')) {
        Remove-Item -LiteralPath $file
    }
    return
}
if ($Mode -eq 'Trial' -and !(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'Inventory.exe'))) {
    throw 'Run Build.ps1 first.'
}
$python = & python.exe -I -B -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P')==8; print(sys.executable)"
if ($LASTEXITCODE -ne 0 -or !$python) { throw 'Select 64-bit CPython 3.10+ on PATH.' }
$windowless = Join-Path (Split-Path $python) 'pythonw.exe'
if (!(Test-Path -LiteralPath $windowless)) { throw 'pythonw.exe is missing.' }
$link.TargetPath = $windowless
$link.WorkingDirectory = $PSScriptRoot
$link.Arguments = '-I -B "' + $script + '"'
if ($Mode -eq 'Trial') { $link.Arguments += ' --trial' }
if ($AnyLoad) { $link.Arguments += ' --any-load' }
$link.Description = "Legion PCIe Guardian ($Mode)"
if ($PSCmdlet.ShouldProcess($file,"Enable $Mode at sign-in")) { $link.Save() }
