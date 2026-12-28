# Offline C# distance tests only. No game path, data, process or mod loader.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [Parameter(Mandatory=$true)][string]$Output,
    [switch]$Measure
)
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath $Output) { throw 'Choose a fresh output directory' }
$dest = [IO.Directory]::CreateDirectory($Output).FullName
$refs = @(Get-ChildItem -LiteralPath $Runtime -File -Filter '*.dll' | ForEach-Object {
    try {
        [void][Reflection.AssemblyName]::GetAssemblyName($_.FullName)
        '-r:' + $_.FullName
    } catch [System.BadImageFormatException] {}
})
$src = @('DeckIndex.cs','LocalGrid.cs','Replay.cs','Tests.cs','Program.cs') | ForEach-Object { Join-Path $PSScriptRoot $_ }
$out = Join-Path $dest 'DeckSearch.dll'
$oldLib = $env:LIB
$tiered = $env:DOTNET_TieredCompilation
try {
    $env:LIB = ''
    dotnet $Compiler -noconfig -nologo -nostdlib+ -deterministic -optimize+ -langversion:8 -target:exe $refs "-out:$out" $src
    if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
    $config = '{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}'
    [IO.File]::WriteAllText((Join-Path $dest 'DeckSearch.runtimeconfig.json'), $config)
    $env:DOTNET_TieredCompilation = '0'
    dotnet $out
    if ($LASTEXITCODE -ne 0) { throw 'Distance or replay checks failed' }
    if ($Measure) {
        $result = & dotnet $out measure
        if ($LASTEXITCODE -ne 0) { throw 'Measurements or exact replay failed' }
        $content = [string]::Join([char]10,[string[]]$result) + [char]10
        if (($content | ConvertFrom-Json).groups.Count -ne 7) { throw 'Incomplete timing report' }
        [IO.File]::WriteAllText((Join-Path $dest 'deck-search.json'),$content,[Text.UTF8Encoding]::new($false))
    }
} finally {
    $env:DOTNET_TieredCompilation = $tiered
    $env:LIB = $oldLib
}
