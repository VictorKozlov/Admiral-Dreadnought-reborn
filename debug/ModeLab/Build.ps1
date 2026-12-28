# Offline build only. Create a new output tree outside the product.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [Parameter(Mandatory=$true)][string]$Output,
    [string]$Lab,
    [ValidateSet('Tests','Pilot','Catalog','Counts','CountsTests','ChoiceTests','EventTests')][string]$Target='Tests'
)
$ErrorActionPreference='Stop'
$plan=Join-Path $PSScriptRoot '..\..\research\mode-plan.json'
$expected=(Get-FileHash -LiteralPath $plan).Hash
if(-not (Select-String -LiteralPath "$PSScriptRoot\ModePlan.cs" -SimpleMatch ('Registration="'+$expected+'"') -Quiet)){
    throw 'Wrong study registration'
}
if(Test-Path -LiteralPath $Output){throw 'Choose an empty output name'}
$dest=[IO.Path]::GetFullPath($Output)
if ($Lab -and ($dest+'\').StartsWith(([IO.Path]::GetFullPath($Lab).TrimEnd('\')+'\'),[StringComparison]::OrdinalIgnoreCase)){
    throw 'Compile outside the test product'
}
[void][IO.Directory]::CreateDirectory($dest)
$refs=@(Get-ChildItem -LiteralPath $Runtime -File -Filter '*.dll' | ForEach-Object {
    try {
        [void][Reflection.AssemblyName]::GetAssemblyName($_.FullName)
        '-r:'+$_.FullName
    } catch [System.BadImageFormatException] {}
})
$common=@('-noconfig','-nologo','-nostdlib+','-deterministic','-optimize+','-langversion:8')
$src=@("$PSScriptRoot\..\AdmiralLab\PassagePolicy.cs","$PSScriptRoot\ModePlan.cs")
$standalone=$Target -like '*Tests'
if($standalone) {
    $name='ModeTests'
    $kind='-target:exe'
    if ($Target -eq 'CountsTests') {
        $name='ModeCountsTests'
        $common+='-define:MODE_COUNTS_TESTS'
        $src=@("$PSScriptRoot\ModeCounts.cs","$PSScriptRoot\ModeCountsTests.cs")
    } elseif ($Target -eq 'EventTests') {
        $name='ModeEventTests'
        $common+='-define:MODE_EVENT_TESTS'
        $src+="$PSScriptRoot\ModeLanguage.cs"
        $src+=@("$PSScriptRoot\ModeChoice.cs","$PSScriptRoot\ModeEvents.cs","$PSScriptRoot\ModeEventTests.cs")
    } elseif ($Target -eq 'ChoiceTests') {
        $name='ModeChoiceTests'
        $common+='-define:MODE_CHOICE_TESTS'
        $src=@("$PSScriptRoot\ModeChoice.cs","$PSScriptRoot\ModeChoiceTests.cs")
    } else { $src+="$PSScriptRoot\ModeTests.cs" }
} else {
    if(-not $Lab){throw 'Specify the detached interop reference directory'}
    $kind='-target:library'
    $name='AdmiralMode'
    $net=Join-Path $Lab 'MelonLoader\net6'
    $gen=Join-Path $Lab 'MelonLoader\Il2CppAssemblies'
    $refs+=@("-r:$net\MelonLoader.dll","-r:$net\0Harmony.dll","-r:$net\Il2CppInterop.Runtime.dll")
    $refs+=@('Assembly-CSharp','UnityEngine.CoreModule','Il2Cppmscorlib','Il2CppSystem',
        'UnityEngine.UI','Unity.TextMeshPro','UnityEngine.TextCoreModule','UnityEngine.UIModule' |
        ForEach-Object {"-r:$gen\$_.dll"})
    $src+=@("$PSScriptRoot\ModeNotices.cs","$PSScriptRoot\ModeFiles.cs","$PSScriptRoot\ModePilot.cs")
    $src+="$PSScriptRoot\ModeEvents.cs"
    $src+="$PSScriptRoot\ModeLanguage.cs"
    $src+="$PSScriptRoot\ModeChoice.cs"
    if($Target -eq 'Catalog') { $common+='-define:MODE_CATALOG' }
    if($Target -eq 'Counts') {
        & "$PSScriptRoot\InspectCounts.ps1" -Lab $Lab
        $common+='-define:MODE_COUNTS'
        $src+="$PSScriptRoot\ModeCounts.cs"
        $src+="$PSScriptRoot\ModeHistory.cs"
    }
}
$dll=Join-Path $dest ($name+'.dll')
$old=$env:LIB
try {
    $env:LIB=''
    dotnet $Compiler $common $kind $refs "-out:$dll" $src
    if($LASTEXITCODE -ne 0){throw 'Compilation failed'}
} finally { $env:LIB=$old }
Get-FileHash -LiteralPath $dll
if($standalone) {
    $config='{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}'
    [IO.File]::WriteAllText((Join-Path $dest "$name.runtimeconfig.json"),$config)
    dotnet $dll
    if($LASTEXITCODE -ne 0){throw 'Offline checks failed'}
}
