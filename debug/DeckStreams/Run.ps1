# Offline C# two-stream replay only. No game path, data, process or mod loader.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [Parameter(Mandatory=$true)][string]$Output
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
$src = @('DeckIndex.cs','LocalGrid.cs','Replay.cs') | ForEach-Object { Join-Path (Join-Path $PSScriptRoot '..\DeckSearch') $_ }
$src += Join-Path $PSScriptRoot 'Streams.cs'
$out = Join-Path $dest 'DeckStreams.dll'
$oldLib = $env:LIB
$tiered = $env:DOTNET_TieredCompilation
try {
    $env:LIB = ''
    dotnet $Compiler -noconfig -nologo -nostdlib+ -deterministic -optimize+ -langversion:8 -target:exe $refs "-out:$out" $src
    if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
    $config = '{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}'
    [IO.File]::WriteAllText((Join-Path $dest 'DeckStreams.runtimeconfig.json'), $config)
    $env:DOTNET_TieredCompilation = '0'
    $result = & dotnet $out
    if ($LASTEXITCODE -ne 0) { throw 'Replay or controls failed' }
    $content = [string]::Join([char]10,[string[]]$result) + [char]10
    $report = $content | ConvertFrom-Json
    if ($report.groups.Count -ne 6 -or $report.faults.Count -ne 14) { throw 'Incomplete replay' }
    [IO.File]::WriteAllText((Join-Path $dest 'deck-streams.json'),$content,[Text.UTF8Encoding]::new($false))
    $report.groups | Select-Object shape,singleton,attempts,accepted,after,locals,requests
} finally {
    $env:DOTNET_TieredCompilation = $tiered
    $env:LIB = $oldLib
}
