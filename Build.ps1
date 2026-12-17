# Compile against the local Vantage installation. Do not copy Lenovo dependencies.
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:ProgramData 'Lenovo\Vantage\Addins\LenovoHardwareScanAddin\4.12.26080.15'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $csc)) { throw 'Missing .NET Framework x64 compiler.' }
foreach ($name in 'LdeApi.Client.dll','LdeApi.Core.dll','LdeApi.Server.exe','lsdk.dll','lde_module_video_card.dll') {
    $path = Join-Path $dir $name
    if (!(Test-Path -LiteralPath $path)) { throw "Missing compatible Lenovo component at $path" }
    $signature = Get-AuthenticodeSignature -LiteralPath $path
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notlike 'CN=Lenovo,*') {
        throw "Could not verify Lenovo signature on $name"
    }
}
$target = Join-Path $PSScriptRoot 'Inventory.exe'
& $csc /nologo /platform:x64 "/out:$target" "/r:$dir\LdeApi.Client.dll" "/r:$dir\LdeApi.Core.dll" (Join-Path $PSScriptRoot 'Inventory.cs')
if ($LASTEXITCODE -ne 0) { throw 'Inventory compilation failed.' }
Write-Host "Built $target"
