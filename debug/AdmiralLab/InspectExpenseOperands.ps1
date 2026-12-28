# ECO-21. Verify the four new targets and eight direct field reads offline.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\InspectFinance.ps1" -Lab $Lab
$module=[Mono.Cecil.ModuleDefinition]::ReadModule($interop)
try {
    $player=$module.GetType('Il2Cpp.Player')
    foreach ($name in 'NationYearIncome','GetMaxCrewTrainingBudget','StateBudget') {
        Confirm-FinanceTarget $player $name
    }
    $found=@($player.Methods|Where-Object Name -CEQ 'NavalBudgetPercent')
    if ($found.Count -ne 1) { throw 'Missing NavalBudgetPercent' }
    $target=$found[0]
    if (-not $target.IsPublic -or -not $target.HasThis -or $target.IsStatic -or $target.IsVirtual -or
        $target.HasGenericParameters -or -not $target.HasBody -or $target.ReturnType.FullName -cne 'System.Single' -or
        $target.Parameters.Count -ne 1) { throw 'Unsupported NavalBudgetPercent signature' }
    $arg=$target.Parameters[0]
    if ($arg.Name -cne 'countOnlyEffectFromEvents' -or $arg.ParameterType.FullName -cne 'System.Boolean' -or
        -not $arg.HasConstant -or -not $arg.IsOptional -or ($arg.Constant -isnot [bool]) -or $arg.Constant) {
        throw 'Unexpected NavalBudgetPercent argument'
    }
    $il=$target.Body.Instructions
    $pointers=@($il|Where-Object {$_.OpCode.Name -ceq 'ldsfld'})
    $calls=@($il|Where-Object {$_.OpCode.Name -cin @('call','callvirt','calli')}|ForEach-Object {$_.Operand.Name})
    if ($pointers.Count -ne 1 -or
        $pointers[0].Operand.FullName -cne 'System.IntPtr Il2Cpp.Player::NativeMethodInfoPtr_NavalBudgetPercent_Public_Single_Boolean_0' -or
        ($calls -join ' ') -cne ('Il2CppObjectBaseToPtrNotNull Il2CppObjectBaseToPtrNotNull '+
            'il2cpp_runtime_invoke RaiseExceptionIfNecessary il2cpp_object_unbox') -or
        $il[$il.Count-2].OpCode.Name -cne 'ldobj' -or $il[$il.Count-2].Operand.FullName -cne 'System.Single' -or
        $il[$il.Count-1].OpCode.Name -cne 'ret') { throw 'Unsupported NavalBudgetPercent wrapper' }
    foreach ($field in 'transportCapacity','LossTrIncome','techBudget','trainingBudget','shipyard',
                       'shipyardTotalBuildAmount','transportCapacityBudget') {
        Confirm-FinanceRead $player $field 'System.Single'
    }
    Confirm-FinanceRead $player shipyardBuildMonthTotal 'System.Int32'
    'Verified four expense operand return wrappers and eight direct field reads.'
} finally { $module.Dispose() }
