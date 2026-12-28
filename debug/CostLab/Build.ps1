# PERF-04. Scratch compilation and synthetic tests only.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [Parameter(Mandatory=$true)][string]$Lab
)
$ErrorActionPreference='Stop'
$observer=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\ObserverCost'))
$shared=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\AdmiralLab'))
$dest=[IO.Path]::GetFullPath($Output)
# Reuse the pinned compiler, kernel fixture and no-deployment output checks.
& "$observer\Build.ps1" -Output $dest -Compiler $Compiler -Runtime $Runtime -Lab $Lab
. "$PSScriptRoot\..\ModeLab\InspectCounts.ps1" -Lab $Lab
Confirm-CountsFile "$net\MelonLoader.dll" '00B69A9CE7AA6A202A83A0336AAB1A82B38EFC4418762CF5EBEF734A8FEA765B'
Confirm-CountsFile "$gen\UnityEngine.CoreModule.dll" '6A5836B19A01866F5E7B5E449E45F8C6447A162A9FF8819C7CBF648450C7FAD9'
Confirm-CountsFile "$gen\UnityEngine.UI.dll" '6AC1D717178CD9691AD083856C3C064F543369769599F15755575423D982378E'
Confirm-CountsFile "$gen\UnityEngine.UIModule.dll" '78ECD0A3EE552B43F0E5D7399A6277A37B0AC80C6C5100E2652A029830E9C88E'
Confirm-CountsFile "$gen\Il2CppSystem.dll" '5F125CDDA7F60E252F2AC3DA63EF958ECBD4C48A840ABBC8AE84FA91043A19BB'
$common=@('-noconfig','-nologo','-nostdlib+','-deterministic','-optimize+','-langversion:8')
$runtimeRefs=@(Get-ChildItem -LiteralPath $Runtime -Filter '*.dll' -File | ForEach-Object {
    try {
        [void][Reflection.AssemblyName]::GetAssemblyName($_.FullName)
        '-r:'+$_.FullName
    } catch [BadImageFormatException] {}
})
$sources=@("$shared\PassagePolicy.cs","$PSScriptRoot\CostPolicy.cs","$PSScriptRoot\CostFiles.cs")
$references=@("-r:$assembly","-r:$gen\Il2Cppmscorlib.dll","-r:$gen\Il2CppSystem.dll",
              "-r:$gen\UnityEngine.CoreModule.dll","-r:$gen\UnityEngine.UI.dll","-r:$gen\UnityEngine.UIModule.dll",
              "-r:$net\Il2CppInterop.Runtime.dll","-r:ML=$net\MelonLoader.dll","-r:$net\0Harmony.dll")
$carrier=@("$shared\FrameLedger.cs","$observer\Kernel.cs","$observer\Carrier.cs","$PSScriptRoot\CostPilot.cs")
$old=$env:LIB
try {
    $env:LIB=''
    & dotnet $Compiler $common '-define:COST_CARRIER_TESTS' '-target:exe' $runtimeRefs "-out:$dest\CostTests.dll" $sources "$PSScriptRoot\Tests.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Carrier synthetic compilation failed' }
    $config='{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}'
    [IO.File]::WriteAllText("$dest\CostTests.runtimeconfig.json",$config)
    & dotnet "$dest\CostTests.dll" $dest
    if ($LASTEXITCODE -ne 0) { throw 'Carrier synthetic tests failed' }
    & dotnet $Compiler $common '-define:HULL_OBSERVER,COST_LIBRARY' '-target:library' $runtimeRefs $references "-out:$dest\AdmiralCost.dll" $sources $carrier
    if ($LASTEXITCODE -ne 0) { throw 'Cost carrier compilation failed' }
    'Compiled standalone AdmiralCost.dll in scratch only.'
} finally { $env:LIB=$old }
