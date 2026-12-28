# PERF-17. Resolve every additional wrapper and check read-only plain numeric getters.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
& "$PSScriptRoot\InspectHull.ps1" -Lab $Lab
$path=Join-Path $Lab 'MelonLoader\Il2CppAssemblies\Assembly-CSharp.dll'
$pin='206E4C4F319A605E6C1480523B26A541467EAF44A60EE3F792DEAB226090FD8B'
if ((Get-FileHash -LiteralPath $path).Hash -cne $pin) { throw 'Changed interop metadata' }
$module=[Mono.Cecil.ModuleDefinition]::ReadModule($path)
try {
    function Confirm-SectionMarker($Owner,$Method,$Signature,$Pointer,$Argument='') {
        $methods=@($module.GetType("Il2Cpp.$Owner").Methods | Where-Object Name -CEQ $Method)
        if ($methods.Count -ne 1) { throw "Missing or ambiguous $Method" }
        $m=$methods[0]
        $params=@($m.Parameters | ForEach-Object { $_.ParameterType.FullName })
        $names=@($m.Parameters | ForEach-Object { $_.Name })
        $fields=@($m.Body.Instructions | Where-Object { $_.OpCode.Name -ceq 'ldsfld' })
        $calls=@($m.Body.Instructions | Where-Object {
            $_.OpCode.Name -cin @('call','callvirt')
        } | ForEach-Object { $_.Operand.Name })
        if ($m.IsStatic -or -not $m.IsPublic -or $m.HasGenericParameters -or $m.IsVirtual -or
            $m.IsAbstract -or ((@($m.ReturnType.FullName)+$params) -join ' ') -cne $Signature -or
            ($names -join '/') -cne $Argument -or $fields.Count -ne 1 -or
            $fields[0].Operand.Name -cne "NativeMethodInfoPtr_${Method}_${Pointer}_0" -or
            @($calls|Where-Object {$_ -ceq 'il2cpp_runtime_invoke'}).Count -ne 1 -or
            @($calls|Where-Object {$_ -ceq 'RaiseExceptionIfNecessary'}).Count -ne 1) {
            throw "Invalid wrapper $Method"
        }
    }
    Confirm-SectionMarker Part Refresh 'System.Void System.Boolean' 'Public_Void_Boolean' 'autodesign'
    Confirm-SectionMarker Ship RefreshMounts 'System.Void' 'Public_Void'
    Confirm-SectionMarker Part RegrabDeckSizes 'System.Void System.Boolean' 'Public_Void_Boolean' 'init'
    Confirm-SectionMarker Ship CheckHullSizeMaxMin 'System.Void' 'Public_Void'
    Confirm-SectionMarker Ship SizeRatio 'System.Single' 'Public_Single'
    Confirm-SectionMarker Ship RefreshHullStats 'System.Void' 'Private_Void'
    Confirm-SectionMarker Ship RefreshMountedParts 'System.Void Il2Cpp.Part' 'Public_Void_Part' 'root'
    Confirm-SectionMarker Part OnRenderersWasChanged 'System.Void' 'Public_Void'
    Confirm-SectionMarker AutomaticLOD SetupLODGroup 'System.Void' 'Public_Void'

    $ship=$module.GetType('Il2Cpp.Ship')
    $floats=@('tonnage','beam','draught','beamDraughtBonus','weight','cost','weightCache','costCahce',
              'cachedSizeRatio','hullPartSizeZ','hullPartSizeY','hullPartMinZ','hullPartMaxZ')
    foreach ($key in ($floats+@('weightsValid','statsValid','modelState'))) {
        $type=if ($key -cin $floats) {'System.Single'} elseif ($key -ceq 'modelState') {
            'Il2Cpp.Ship/ModelState'
        } else {'System.Boolean'}
        $p=@($ship.Properties | Where-Object Name -CEQ $key)
        if ($p.Count -ne 1 -or $p[0].PropertyType.FullName -cne $type -or
            -not $p[0].GetMethod.IsPublic -or $p[0].GetMethod.IsStatic) { throw "Invalid getter $key" }
        $il=$p[0].GetMethod.Body.Instructions
        $reads=@($il | Where-Object {$_.OpCode.Name -ceq 'ldsfld'})
        $values=@($il | Where-Object {$_.OpCode.Name -ceq 'ldobj'})
        $calls=@($il | Where-Object {$_.OpCode.Name -cin @('call','callvirt')} |
            ForEach-Object {$_.Operand.Name})
        if ($reads.Count -ne 1 -or $reads[0].Operand.Name -cne "NativeFieldInfoPtr_$key" -or
            $values.Count -ne 1 -or $values[0].Operand.FullName -cne $type -or
            ($calls -join '|') -cne 'Il2CppObjectBaseToPtrNotNull|il2cpp_field_get_offset' -or
            @($il|Where-Object {$_.OpCode.Name -cin @('newobj','stfld','stobj','stsfld')}).Count) {
            throw "Expected a direct numeric read of $key"
        }
    }
    if ((Get-FileHash -LiteralPath $path).Hash -cne $pin) { throw 'Changed interop metadata' }
    'Verified nine section methods and sixteen direct numeric getters. No game started.'
} finally { $module.Dispose() }
