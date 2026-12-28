# ECO-19. Validate the pinned managed wrappers off line. No game code runs.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\InspectFinance.ps1" -Lab $Lab
$module=[Mono.Cecil.ModuleDefinition]::ReadModule($interop)
try {
    $player=$module.GetType('Il2Cpp.Player')
    foreach ($part in 'Building','Repairing','Commissioning','Refit') {
        Confirm-FinanceTarget $player ('ExpensesShip'+$part)
    }
    Confirm-FinanceTarget $player Ammunition
    Confirm-FinanceTarget $player FuelReplenished
    $vessel=$module.GetType('Il2Cpp.VesselEntity')
    $ship=$module.GetType('Il2Cpp.Ship')
    Confirm-FinanceRead $vessel _status_k__BackingField 'Il2Cpp.VesselEntity/Status'
    Confirm-FinanceRead $vessel _vesselType_k__BackingField 'Il2Cpp.VesselEntity/VesselType'
    foreach ($part in 'Building','Repairing','Refit') {
        $type=if ($part -ceq 'Refit') {$ship} else {$vessel}
        Confirm-FinanceRead $type ('_is'+$part+'Paused_k__BackingField') 'System.Boolean'
        Confirm-FinanceRead $type ('_'+$part.ToLowerInvariant()+'Progress_k__BackingField') 'System.Single'
    }
    foreach ($spec in @(
        @{code='Status'; expected='None Normal Building InSea Repairing Sunk Scrapped Erased Mothballed LowCrew Refit Commissioning'},
        @{code='VesselType'; expected='Ship Submarine'})) {
        $enum=$module.GetType('Il2Cpp.VesselEntity/'+$spec.code)
        $constants=@($enum.Fields|Where-Object HasConstant|Sort-Object Constant)
        if (($constants.Name -join ' ') -cne $spec.expected -or
            ($constants.Constant -join ',') -cne (0..($constants.Count-1) -join ',')) { throw 'Wrong vessel enumeration' }
    }
    $selector=$module.GetType('Il2Cpp.Player/__c')
    if (-not $selector.IsNestedPublic -or -not $selector.IsSealed) { throw 'Unexpected selector owner' }
    $groups='Maintenance','Building','Repairing','Commissioning','Refit'
    for ($i=0;$i -lt 5;$i++) {
        $kind=if($i -eq 4){'Ship'}else{'VesselEntity'}
        for ($j=0;$j -lt 2;$j++) {
            $method='_ExpensesShip'+$groups[$i]+'_b__'+(219+$i)+'_'+$j
            $out=if($j -eq 0){'Boolean'}else{'Single'}
            $matched=@($selector.Methods |Where-Object Name -CEQ $method)
            if ($matched.Count -ne 1) { throw "Missing or duplicate $method" }
            $f=$matched[0]
            if (-not $f.IsPublic -or $f.IsStatic -or $f.IsVirtual -or -not $f.HasThis -or
                $f.HasGenericParameters -or -not $f.HasBody -or $f.Parameters.Count -ne 1 -or
                $f.ReturnType.FullName -cne "System.$out" -or $f.Parameters[0].Name -cne 's' -or
                $f.Parameters[0].ParameterType.FullName -cne "Il2Cpp.$kind") { throw "Unsupported $method" }
            $il=$f.Body.Instructions
            $ptr=@($il | Where-Object { $_.OpCode.Name -ceq 'ldsfld' })
            $calls=@($il | Where-Object {$_.OpCode.Name -cin @('call','callvirt','calli')} |
                ForEach-Object {$_.Operand.Name})
            $expected='NativeMethodInfoPtr_'+$method+'_Internal_'+$out+'_'+$kind+'_0'
            if ($ptr.Count -ne 1 -or $ptr[0].Operand.FullName -cne "System.IntPtr Il2Cpp.Player/__c::$expected" -or
                ($calls -join ' ') -cne ('Il2CppObjectBaseToPtrNotNull Il2CppObjectBaseToPtr Il2CppObjectBaseToPtrNotNull '+
                    'il2cpp_runtime_invoke RaiseExceptionIfNecessary il2cpp_object_unbox') -or
                $il[$il.Count-2].OpCode.Name -cne 'ldobj' -or $il[$il.Count-2].Operand.FullName -cne "System.$out" -or
                $il[$il.Count-1].OpCode.Name -cne 'ret') { throw "Wrong selector wrapper $method" }
        }
    }
    'Verified six expense totals, ten selectors, eight direct reads and two enumerations.'
} finally { $module.Dispose() }
