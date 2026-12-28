# PERF-04. Synthetic checks and optional compile-only detached library.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [string]$Lab
)
$ErrorActionPreference='Stop'
function Confirm-CostReference([string]$File,[string]$Expected) {
    $item=Get-Item -LiteralPath $File -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        (Get-FileHash -LiteralPath $File).Hash -cne $Expected) { throw 'Unexpected build input' }
}
Confirm-CostReference $Compiler '1B67349FB082F692E87CB5C385CB6CF497149EBC3792CD5C64740AF9B229749C'
Confirm-CostReference (Join-Path $Runtime 'System.Private.CoreLib.dll') '0730B11B4614BCB2FB075D8188014EFEFF27FEA715648E6AD4AD67D250D6CD8C'
$dest=[IO.Path]::GetFullPath($Output)
$parent=[IO.Path]::GetDirectoryName($dest)
if (-not $parent -or (Test-Path -LiteralPath $dest) -or -not (Test-Path -LiteralPath $parent -PathType Container) -or
    [IO.Path]::GetFileName($dest) -notmatch '^[a-zA-Z0-9_-]+$' -or
    [IO.Path]::GetFileName($dest) -in @('Mods','Plugins','MelonLoader','Il2CppAssemblies')) {
    throw 'Specify a new scratch output directory'
}
for ($dir=$parent; $dir; $dir=[IO.Path]::GetDirectoryName($dir)) {
    if (([IO.File]::GetAttributes($dir) -band [IO.FileAttributes]::ReparsePoint) -or
        (Test-Path -LiteralPath (Join-Path $dir 'GameAssembly.dll')) -or
        (Test-Path -LiteralPath (Join-Path $dir 'MelonLoader')) -or
        [IO.Path]::GetFileName($dir) -in @('Mods','Plugins','Il2CppAssemblies')) {
        throw 'No linked directories or game destinations'
    }
}
$runtimeRefs=@(Get-ChildItem -File -LiteralPath $Runtime -Filter '*.dll' | ForEach-Object {
    try {
        [void][Reflection.AssemblyName]::GetAssemblyName($_.FullName)
        '-r:'+$_.FullName
    } catch [BadImageFormatException] {}
})
$core=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\AdmiralLab'))
$sources=@("$core\PassagePolicy.cs","$core\FrameLedger.cs","$PSScriptRoot\Kernel.cs")
$options=@('-noconfig','-nologo','-nostdlib+','-deterministic','-optimize+','-langversion:8','-define:HULL_OBSERVER')
$app=Join-Path $dest 'ObserverFixture.dll'
$library=Join-Path $dest 'ObserverCost.dll'
$old=$env:LIB
try {
    $env:LIB=''
    [void](New-Item -ItemType Directory -Path $dest)
    & dotnet $Compiler $options '-define:COST_FIXTURE' '-target:exe' $runtimeRefs "-out:$app" $sources "$PSScriptRoot\Fixture.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic compilation failed' }
    $config='{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}'
    [IO.File]::WriteAllText((Join-Path $dest 'ObserverFixture.runtimeconfig.json'),$config)
    & dotnet $app $dest
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic checks failed' }
    if ($Lab) {
        # Use the project's pinned Cecil reader and pointer checks. No runtime type initialization.
        . "$PSScriptRoot\..\ModeLab\InspectCounts.ps1" -Lab $Lab
        $unity=Join-Path $gen 'UnityEngine.CoreModule.dll'
        Confirm-CostReference $unity '6A5836B19A01866F5E7B5E449E45F8C6447A162A9FF8819C7CBF648450C7FAD9'
        $metadata=[Mono.Cecil.ModuleDefinition]::ReadModule($assembly)
        try {
            $ship=$metadata.GetType('Il2Cpp.Ship')
            $kind=$metadata.GetType('Il2Cpp.ShipType')
            $vessel=$metadata.GetType('Il2Cpp.VesselEntity')
            foreach ($name in @('EnginePower','Tonnage')) {
                $m=@($ship.Methods | Where-Object Name -CEQ $name)
                $virtual=$name -ceq 'Tonnage'
                if ($m.Count -ne 1 -or $m[0].ReturnType.FullName -cne 'System.Single' -or
                    -not $m[0].IsPublic -or $m[0].IsVirtual -ne $virtual -or $m[0].IsStatic -or
                    $m[0].HasGenericParameters -or $m[0].Parameters.Count) {throw 'Wrong target signature'}
                $field=if ($virtual) {'NativeMethodInfoPtr_Tonnage_Public_Virtual_Single_0'} else {'NativeMethodInfoPtr_EnginePower_Public_Single_0'}
                $token=if ($virtual) {100667263} else {100667299}
                Confirm-CountsPointer $ship $m[0] $field 'GetIl2CppMethodByToken' $token
            }
            Confirm-CountsRead $ship 'tonnage' 'System.Single'
            Confirm-CountsRead $ship 'beamDraughtBonus' 'System.Single'
            Confirm-CountsRead $ship '_shipType_k__BackingField' 'Il2Cpp.ShipType' '<shipType>k__BackingField'
            Confirm-CountsRead $vessel '_speedMax_k__BackingField' 'System.Single' '<speedMax>k__BackingField'
            foreach ($key in @('shapeExpTonnage','shapeExpSpeed','shapeMult')) {
                Confirm-CountsRead $kind $key 'System.Single'
            }
        } finally { $metadata.Dispose() }
        $real=@("-r:$assembly","-r:$gen\Il2Cppmscorlib.dll","-r:$unity",
            "-r:$net\Il2CppInterop.Runtime.dll","-r:$net\0Harmony.dll")
        & dotnet $Compiler $options '-define:COST_LIBRARY' '-target:library' $runtimeRefs $real "-out:$library" $sources "$PSScriptRoot\Carrier.cs"
        if ($LASTEXITCODE -ne 0) { throw 'Detached carrier compilation failed' }
        'Verified two methods, seven direct fields and five compiler references. Library compiled only.'
    }
} finally { $env:LIB=$old }
