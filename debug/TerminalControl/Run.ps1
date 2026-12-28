# Separate, engine-free contrast. No real dispatch library or mod entry point.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [string]$Lab
)
$ErrorActionPreference='Stop'
function Assert-TerminalDigest([string]$File,[string]$Hash) {
    if ((Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash -cne $Hash) {
        throw 'Unexpected reference or compiler'
    }
}
Assert-TerminalDigest $Compiler '1B67349FB082F692E87CB5C385CB6CF497149EBC3792CD5C64740AF9B229749C'
Assert-TerminalDigest (Join-Path $Runtime 'System.Private.CoreLib.dll') '0730B11B4614BCB2FB075D8188014EFEFF27FEA715648E6AD4AD67D250D6CD8C'
$dest=[IO.Path]::GetFullPath($Output)
$parent=[IO.Path]::GetDirectoryName($dest)
if (-not $parent -or (Test-Path -LiteralPath $dest) -or -not (Test-Path -LiteralPath $parent -PathType Container)) {
    throw 'Need a new isolated child under an existing scratch folder'
}
for ($p=$parent; $p; $p=[IO.Path]::GetDirectoryName($p)) {
    if (([IO.File]::GetAttributes($p) -band [IO.FileAttributes]::ReparsePoint) -or
        (Test-Path -LiteralPath (Join-Path $p 'GameAssembly.dll')) -or
        (Test-Path -LiteralPath (Join-Path $p 'MelonLoader')) -or
        ([IO.Path]::GetFileName($p) -in @('Mods','Plugins','Il2CppAssemblies'))) {
        throw 'Linked or game output is forbidden'
    }
}
$core=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\AdmiralLab'))
$refs=@(Get-ChildItem -File -LiteralPath $Runtime -Filter '*.dll' | ForEach-Object {
    try {
        [void][Reflection.AssemblyName]::GetAssemblyName($_.FullName)
        '-r:'+$_.FullName
    } catch [BadImageFormatException] {}
})
$common=@('-noconfig','-nologo','-nostdlib+','-deterministic','-optimize+','-langversion:8','-define:OFFLINE_TERMINAL')
$src=@('PassagePolicy','FrameLedger','StudyRun','TerminalNotice','HookPlan','ProbeHooks','NoticeHooks') |
    ForEach-Object { Join-Path $core "$_.cs" }
$src+=Join-Path $PSScriptRoot 'Bindings.cs'
$fixture=Join-Path $dest 'Assembly-CSharp.dll'
$app=Join-Path $dest 'TerminalControl.dll'
$prior=$env:LIB
try {
    $env:LIB=''
    [void](New-Item -ItemType Directory -Path $dest)
    & dotnet $Compiler $common '-target:library' $refs "-out:$fixture" "$PSScriptRoot\Fixture.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic type compilation failed' }
    & dotnet $Compiler $common '-target:exe' $refs "-r:$fixture" "-out:$app" $src "$PSScriptRoot\Contrast.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Offline contrast compilation failed' }
    if ($Lab) {
        # Compare metadata only. Real interop dependencies never enter the test executable.
        & "$core\InspectHooks.ps1" -Lab $Lab
        $inter=Join-Path $Lab 'MelonLoader\Il2CppAssemblies'
        $real=Join-Path $inter 'Assembly-CSharp.dll'
        $lib=Join-Path $Lab 'MelonLoader\net6\Il2CppInterop.Runtime.dll'
        Assert-TerminalDigest $lib '7603CB8859C78492266CC10A80B6C47D580F6FB61131F50B2D0B3A3CAA771491'
        $pins=@{
            'Assembly-CSharp.dll'='206E4C4F319A605E6C1480523B26A541467EAF44A60EE3F792DEAB226090FD8B'
            'UnityEngine.CoreModule.dll'='6A5836B19A01866F5E7B5E449E45F8C6447A162A9FF8819C7CBF648450C7FAD9'
            'Il2Cppmscorlib.dll'='F4012A703343F31B2BEFF26A524E10033C5E422C0BB8A18C8D099789BED62C83'
            'Il2CppSystem.dll'='5F125CDDA7F60E252F2AC3DA63EF958ECBD4C48A840ABBC8AE84FA91043A19BB'
            'UnityEngine.UI.dll'='6AC1D717178CD9691AD083856C3C064F543369769599F15755575423D982378E'
        }
        $extra=@("-r:$lib")
        foreach ($key in ($pins.Keys | Sort-Object)) {
            $path=Join-Path $inter $key
            Assert-TerminalDigest $path $pins[$key]
            $extra+="-r:$path"
        }
        $fakeModule=[Mono.Cecil.ModuleDefinition]::ReadModule($fixture)
        $realModule=[Mono.Cecil.ModuleDefinition]::ReadModule($real)
        try {
            $n=0
            foreach ($type in $fakeModule.GetTypes()) {
                foreach ($method in $type.Methods) {
                    if ($method.IsConstructor -or $method.Name -ceq 'IsAnyActive') { continue }
                    $target=$realModule.GetType($type.FullName)
                    if (-not $target) { throw 'Unknown generated owner' }
                    $match=@($target.Methods | Where-Object {
                        $_.FullName -ceq $method.FullName -and $_.IsStatic -eq $method.IsStatic
                    })
                    if ($match.Count -ne 1) { throw "Different signature on $($method.Name)" }
                    $n++
                }
            }
            if ($n -ne 34) { throw 'Missing contrast signature' }
            "Matched $n generated signatures"
        } finally {
            $fakeModule.Dispose()
            $realModule.Dispose()
        }
        # No driver or initialization. Compile only against generated types.
        & dotnet $Compiler $common '-target:library' '-nowarn:0649' $refs $extra "-out:$dest\SignaturesOnly.dll" $src
        if ($LASTEXITCODE -ne 0) { throw 'Generated signature check failed' }
    }
} finally {
    $env:LIB=$prior
}
$runtimeConfig='{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.20"}}}'
[IO.File]::WriteAllText((Join-Path $dest 'TerminalControl.runtimeconfig.json'),$runtimeConfig)
& dotnet $app
if ($LASTEXITCODE -ne 0) { throw 'Terminal self-test failed' }
Get-FileHash -LiteralPath $app,$fixture
