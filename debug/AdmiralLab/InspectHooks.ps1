# PERF-10. Check the entire inventory of observer targets on the pinned
# generated metadata. Do not load Assembly-CSharp or attach any hooks.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference = 'Stop'
$reader = Join-Path $Lab 'MelonLoader\net6\Mono.Cecil.dll'
$inputFile = Join-Path $Lab 'MelonLoader\Il2CppAssemblies\Assembly-CSharp.dll'
if ((Get-FileHash -LiteralPath $reader).Hash -ne '831DCA77470D85CB6FFBEA3072DAA7A3DF5B7C9FCFD9C3F43674A9BE99D4BFCF' -or
    (Get-FileHash -LiteralPath $inputFile).Hash -ne '206E4C4F319A605E6C1480523B26A541467EAF44A60EE3F792DEAB226090FD8B') {
    throw 'Unexpected local metadata reader or interop build'
}
[void][System.Reflection.Assembly]::LoadFrom($reader)
$module = [Mono.Cecil.ModuleDefinition]::ReadModule($inputFile)
function Test-ParameterShape($TypeRef) {
    if ($TypeRef.IsByReference -or $TypeRef.IsPointer -or $TypeRef.IsArray -or $TypeRef.IsGenericParameter) {
        return $false
    }
    if ($TypeRef.IsGenericInstance) {
        if ($TypeRef.ElementType.FullName -cnotin @('Il2CppSystem.Action`1','Il2CppSystem.Action`2',
                'Il2CppSystem.Collections.Generic.List`1')) { return $false }
        foreach ($element in $TypeRef.GenericArguments) {
            if (-not (Test-ParameterShape $element)) { return $false }
        }
        return $true
    }
    if ($TypeRef.FullName -cin @('System.Void','System.Int32','System.Boolean','System.Single',
            'System.String','UnityEngine.Sprite','Il2CppSystem.Action','Il2CppSystem.Random',
            'Il2CppSystem.Collections.IEnumerator')) { return $true }
    return -not $TypeRef.IsValueType -and $TypeRef.FullName -cmatch '^Il2Cpp\.[a-zA-Z0-9_/]+$'
}
try {
    $aliases = @{}
    $targets = @{}
    $lines = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'ProbeHooks.cs'),(Join-Path $PSScriptRoot 'NoticeHooks.cs')
    foreach ($line in $lines) {
        if ($line -cmatch '^using (\w+)\s*=\s*Il2Cpp\.([\w.]+);') {
            $aliases[$Matches[1]] = 'Il2Cpp.'+$Matches[2].Replace('.','/')
            continue
        }
        if ($line -cnotmatch '^\s+(?:else )?(Step|Hook|Observe|Target)\(') { continue }
        if ($line -cnotmatch '^\s+(?:else )?(Step|Hook|Observe|Target)\(typeof\((\w+)\),"(\w+)"') {
            throw 'Unknown hook declaration'
        }
        $kind,$typeKey,$method = $Matches[1],$Matches[2],$Matches[3]
        if ($kind -ceq 'Step') { $method = 'MoveNext' }
        $className = if ($aliases.ContainsKey($typeKey)) { $aliases[$typeKey] } else { 'Il2Cpp.'+$typeKey }
        $key = $className+'.'+$method
        if ($method -ceq 'AdjustHullStats') { throw 'Retired adjustment method' }
        $found = @($module.GetType($className).Methods | Where-Object { $_.Name -ceq $method })
        if ($found.Count -ne 1 -or $found[0].HasGenericParameters) { throw "Unresolved target $key" }
        $m = $found[0]
        if ($className -ceq 'Il2Cpp.CampaignController' -and
            $method -cin @('DeleteOldDesigns','BuildNewSubmarines','TryTakeSharedDesign')) {
            $expected = @{
                DeleteOldDesigns = 'System.Void Il2Cpp.Player'
                BuildNewSubmarines = 'System.Void Il2Cpp.Player System.Single'
                TryTakeSharedDesign = 'System.Boolean Il2Cpp.Player Il2Cpp.ShipType System.Boolean'
            }
            $binding = @($m.ReturnType.FullName) + @($m.Parameters | ForEach-Object { $_.ParameterType.FullName })
            if (($binding -join ' ') -cne $expected[$method]) { throw "Unexpected construction binding $key" }
        }
        if ($kind -ceq 'Target') {
            if ($line -cnotmatch '",(\d+),(true|false),' -or $m.Parameters.Count -ne [int]$Matches[1] -or
                    $m.IsStatic -ne ($Matches[2] -ceq 'true')) { throw "Unexpected parameters $key" }
        } elseif ($m.IsStatic -or ($kind -cne 'Observe' -and -not $m.IsPublic)) { throw "Wrong dispatch $key" }
        if ($kind -ceq 'Step' -and ($m.Parameters.Count -or $m.ReturnType.FullName -cne 'System.Boolean')) {
            throw "Unexpected iterator $key"
        }
        $types = @($m.ReturnType)+@($m.Parameters | ForEach-Object { $_.ParameterType })
        foreach ($item in $types) {
            if (-not (Test-ParameterShape $item)) { throw "Unsupported type for $key" }
        }
        # SaveInternal has mutually exclusive notice and ordinary handlers.
        if ($targets.ContainsKey($key) -and ($key -cne 'Il2Cpp.GameManager.SaveInternal' -or
                $targets[$key] -cne 'Hook' -or $kind -cne 'Target')) { throw "Duplicate $key" }
        $targets[$key]=$kind
    }
    # The construction observer has three additional, compile-time-only hooks.
    $extra = @('DeleteOldDesigns','BuildNewSubmarines','TryTakeSharedDesign')
    foreach ($name in $extra) {
        if ($targets["Il2Cpp.CampaignController.$name"] -cne 'Hook') { throw "Incomplete construction hook $name" }
    }
    if ($targets.Count - $extra.Count -ne 42 -or $targets['Il2Cpp.GameManager.SaveInternal'] -cne 'Target') {
        throw 'Incomplete inventory'
    }
    $retired = @($module.GetType('Il2Cpp.Ship').Methods | Where-Object { $_.Name -ceq 'AdjustHullStats' })
    if ($retired.Count -ne 1 -or $retired[0].Parameters.Count -ne 9 -or
        $retired[0].Parameters[7].ParameterType.FullName -cne 'Il2CppSystem.Nullable`1<System.Single>' -or
        (Test-ParameterShape $retired[0].Parameters[7].ParameterType)) { throw 'Negative control failed' }
    "Verified $($targets.Count) distinct observer targets across all modes. Retired hull method excluded."
} finally { $module.Dispose() }
