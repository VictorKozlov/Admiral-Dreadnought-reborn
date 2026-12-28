# PERF-20. Scratch compilation and synthetic tests only.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [Parameter(Mandatory=$true)][string]$Lab,
    [switch]$Matched,
    [switch]$World,
    [switch]$Roles,
    [switch]$Paired,
    [switch]$Placement,
    [switch]$Geometry,
    [switch]$FrameControl,
    [switch]$Paced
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
$sharedSrc=@('PassagePolicy','FrameLedger','StudyRun','TerminalNotice','HookPlan','ProbeHooks','NoticeHooks','ConstructionLedger') |
    ForEach-Object {Join-Path $shared ($_+'.cs')}
$modeSrc=@('ModePlan','ModeChoice','ModeLanguage','ModeEvents','ModeNotices') |
    ForEach-Object {Join-Path "$PSScriptRoot\..\ModeLab" ($_+'.cs')}
$sources=@("$PSScriptRoot\BurstPolicy.cs","$PSScriptRoot\BurstFiles.cs")
$references=@("-r:$assembly","-r:$gen\Il2Cppmscorlib.dll","-r:$gen\Il2CppSystem.dll",
  "-r:$gen\UnityEngine.CoreModule.dll","-r:$gen\UnityEngine.UI.dll","-r:$gen\UnityEngine.UIModule.dll",
  "-r:$gen\Unity.TextMeshPro.dll","-r:$gen\UnityEngine.TextCoreModule.dll",
  "-r:$net\Il2CppInterop.Runtime.dll","-r:ML=$net\MelonLoader.dll","-r:$net\0Harmony.dll")
$old=$env:LIB
try {
    $env:LIB=''
    & dotnet $Compiler $common '-define:BURST_CARRIER_TESTS' '-target:exe' $runtimeRefs "-out:$dest\BurstTests.dll" $sources "$shared\PassagePolicy.cs" "$PSScriptRoot\Tests.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic compilation failed' }
    [IO.File]::WriteAllText("$dest\BurstTests.runtimeconfig.json",'{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}')
    & dotnet "$dest\BurstTests.dll" $dest
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic tests failed' }
    & dotnet $Compiler $common '-define:MATCHED_OBSERVER' '-target:exe' $runtimeRefs "-out:$dest\CallTape.dll" "$shared\FrameLedger.cs" "$shared\PassagePolicy.cs" "$PSScriptRoot\CallTape.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Call tape compilation failed' }
    Copy-Item -LiteralPath "$dest\BurstTests.runtimeconfig.json" -Destination "$dest\CallTape.runtimeconfig.json"
    $flags='-define:CONSTRUCTION_OBSERVER,BURST_LIBRARY'
    if ($Matched) { $flags+=',MATCHED_OBSERVER' }
    $roleChecks='-define:BURST_CARRIER_TESTS,MATCHED_ROLES'
    if ($Paced) {
        if (!$FrameControl) { throw 'Paced controls require frame controls' }
        $roleChecks+=',PACED_FRAME'
        $flags+=',PACED_FRAME'
        $sources+="$PSScriptRoot\Pacing.cs"
    }
    if ($FrameControl) {
        if (!$Roles -or $Paired -or $Placement -or $Geometry) { throw 'Frame controls need independent role arms' }
        $roleChecks+=',FRAME_CONTROL'
        $flags+=',FRAME_CONTROL'
        $sources+="$PSScriptRoot\FrameControl.cs"
    }
    if ($Geometry) {
        if (!$Placement) { throw 'Geometry requires placement timings' }
        Confirm-CountsFile "$gen\UnityEngine.PhysicsModule.dll" 'F298D8379BC794C4600F1DDCA60F65BE07B493DAD67EB0708DF6517549077455'
        $references+="-r:$gen\UnityEngine.PhysicsModule.dll"
        $roleChecks+=',GEOMETRY_GATE'
        $flags+=',GEOMETRY'
        $sharedSrc+="$PSScriptRoot\PlacementInputs.cs"
    }
    if ($Placement) {
        if (!$Roles -or $Paired) { throw 'Placement requires role controls and parent clocks' }
        $roleChecks+=',PLACEMENT'
        $flags+=',PLACEMENT'
        $sources+="$PSScriptRoot\PlacementLedger.cs"
        $sharedSrc+="$PSScriptRoot\PlacementHooks.cs"
    }
    if ($Paired) {
        if (!$Roles) { throw 'Paired run needs role controls' }
        $roleChecks+=',PAIRED_CLOCKS'
        $flags+=',PAIRED_CLOCKS'
    }
    if ($Roles) {
        if (!$World) { throw 'Requires world controls' }
        & dotnet $Compiler $common $roleChecks '-target:exe' $runtimeRefs "-out:$dest\RoleTests.dll" $sources "$shared\PassagePolicy.cs" "$PSScriptRoot\Tests.cs"
        if ($LASTEXITCODE -ne 0) { throw 'Role gate compilation failed' }
        Copy-Item -LiteralPath "$dest\BurstTests.runtimeconfig.json" -Destination "$dest\RoleTests.runtimeconfig.json"
        & dotnet "$dest\RoleTests.dll"
        if ($LASTEXITCODE -ne 0) { throw 'Invalid role test arms' }
        $flags+=',MATCHED_ROLES'
    }
    if ($World) {
        if (!$Matched) { throw 'Requires matched mode' }
        $flags+=',MATCHED_WORLD'
        $sources+="$PSScriptRoot\WorldControl.cs"
    }
    & dotnet $Compiler $common $flags '-target:library' $runtimeRefs $references "-out:$dest\AdmiralBurst.dll" $sources $sharedSrc $modeSrc "$PSScriptRoot\BurstPilot.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Burst compilation failed' }
    Get-FileHash -LiteralPath "$dest\AdmiralBurst.dll"
} finally { $env:LIB=$old }
