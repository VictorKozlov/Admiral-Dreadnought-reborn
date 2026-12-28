# PERF-16. Read generated metadata only. No game, launcher or native hooks.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
& "$PSScriptRoot\InspectPressure.ps1" -Lab $Lab
$path=Join-Path $Lab 'MelonLoader\Il2CppAssemblies\Assembly-CSharp.dll'
$pin='206E4C4F319A605E6C1480523B26A541467EAF44A60EE3F792DEAB226090FD8B'
if ((Get-FileHash -LiteralPath $path).Hash -cne $pin) { throw 'Different interop file' }
$module=[Mono.Cecil.ModuleDefinition]::ReadModule($path)
try {
    function Confirm-HullMarker($Owner,$Method,$Shared,$Signature,$Names,$Pointer) {
        $c=$module.GetType("Il2Cpp.$Owner")
        $candidates=@($c.Methods | Where-Object Name -CEQ $Method)
        if ($candidates.Count -ne 1) { throw "Missing or ambiguous $Method" }
        $item=$candidates[0]
        $parts=@($item.ReturnType.FullName) + @($item.Parameters | ForEach-Object {$_.ParameterType.FullName})
        $loads=@($item.Body.Instructions | Where-Object {$_.OpCode.Name -ceq 'ldsfld'})
        $calls=@($item.Body.Instructions | Where-Object {
            $_.OpCode.Name -cin @('call','callvirt')
        } | ForEach-Object {$_.Operand.Name})
        if ($item.IsStatic -ne $Shared -or -not $item.IsPublic -or $item.HasGenericParameters -or
            $item.IsVirtual -or $item.IsAbstract -or ($parts -join ' ') -cne $Signature -or
            ($item.Parameters.Name -join '/') -cne $Names -or $loads.Count -ne 1 -or
            $loads[0].Operand.Name -cne "NativeMethodInfoPtr_${Method}_${Pointer}_0" -or
            @($calls | Where-Object {$_ -ceq 'il2cpp_runtime_invoke'}).Count -ne 1 -or
            @($calls | Where-Object {$_ -ceq 'RaiseExceptionIfNecessary'}).Count -ne 1) {
            throw "Unexpected wrapper or parameter order for $Method"
        }
    }
    Confirm-HullMarker Ship LoadUnloadModel $false 'System.Void System.Boolean' 'model' 'Private_Void_Boolean'
    Confirm-HullMarker Ship RefreshHull $false 'System.Void System.Boolean' 'updateSections' 'Public_Void_Boolean'
    Confirm-HullMarker Part LoadModel $false 'System.Void Il2Cpp.Ship System.Boolean' 'shipHint/autodesign' 'Public_Void_Ship_Boolean'
    Confirm-HullMarker Part ProcessPartModelPrefab $true 'UnityEngine.GameObject UnityEngine.GameObject' 'prefab' 'Private_Static_GameObject_GameObject'
    $sig='System.Void UnityEngine.GameObject Il2CppSystem.Collections.Generic.Dictionary`2<System.String,UnityEngine.Mesh> System.Boolean System.Boolean'
    Confirm-HullMarker MeshReuser ReuseAkin $true $sig 'target/storage/includeInactive/log' 'Public_Static_Void_GameObject_Dictionary_2_String_Mesh_Boolean_Boolean'
    if ((Get-FileHash -LiteralPath $path).Hash -cne $pin) { throw 'Changed interop metadata' }
    'Verified model direction and the four scoped hull targets. Native invocation remains untested.'
} finally { $module.Dispose() }
