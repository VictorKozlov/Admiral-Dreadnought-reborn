# ECO-15. Read generated metadata only. No game assembly load, invocation or hooks.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
& "$PSScriptRoot\InspectHooks.ps1" -Lab $Lab
Set-StrictMode -Version Latest
$interop=Join-Path $Lab 'MelonLoader\Il2CppAssemblies\Assembly-CSharp.dll'
if ((Get-FileHash -LiteralPath $interop).Hash -ne '206E4C4F319A605E6C1480523B26A541467EAF44A60EE3F792DEAB226090FD8B') {
    throw 'Unexpected finance interop build'
}

function Confirm-FinanceTarget($Class,[string]$Name) {
    $found=@($Class.Methods | Where-Object Name -CEQ $Name)
    if ($found.Count -ne 1) { throw "Missing or ambiguous Player.$Name" }
    $m=$found[0]
    $year=$Name -ceq 'DesiredWealthGrowth'
    if (-not $m.IsPublic -or -not $m.HasThis -or $m.IsStatic -or $m.IsVirtual -or
        $m.HasGenericParameters -or -not $m.HasBody -or $m.ReturnType.FullName -cne 'System.Single' -or
        $m.Parameters.Count -ne [int]$year) { throw "Unexpected signature Player.$Name" }
    if ($year) {
        $arg=$m.Parameters[0]
        if ($arg.ParameterType.FullName -cne 'System.Int32' -or $arg.Name -cne 'year' -or
            -not $arg.IsOptional -or -not $arg.HasConstant -or $arg.Constant -isnot [int] -or
            $arg.Constant -ne 0) { throw 'Unexpected desired growth argument' }
    }
    $suffix=if ($year) {'Single_Int32_0'} else {'Single_0'}
    $il=$m.Body.Instructions
    $ptr=@($il | Where-Object { $_.OpCode.Name -ceq 'ldsfld' })
    $calls=@($il | Where-Object { $_.OpCode.Name -cin @('call','callvirt','calli') } |
        ForEach-Object { $_.Operand.Name })
    if ($ptr.Count -ne 1 -or
        $ptr[0].Operand.FullName -cne "System.IntPtr Il2Cpp.Player::NativeMethodInfoPtr_${Name}_Public_$suffix" -or
        ($calls -join ' ') -cne ('Il2CppObjectBaseToPtrNotNull Il2CppObjectBaseToPtrNotNull '+
            'il2cpp_runtime_invoke RaiseExceptionIfNecessary il2cpp_object_unbox') -or
        $il[$il.Count-2].OpCode.Name -cne 'ldobj' -or $il[$il.Count-2].Operand.FullName -cne 'System.Single' -or
        $il[$il.Count-1].OpCode.Name -cne 'ret') { throw "Unexpected invocation wrapper Player.$Name" }
}

function Confirm-FinanceRead($Class,[string]$Name,[string]$Type,[string]$Kind='Value') {
    $key=$Class.FullName+'.'+$Name
    $found=@($Class.Properties | Where-Object Name -CEQ $Name)
    if ($found.Count -ne 1 -or $found[0].PropertyType.FullName -cne $Type) { throw "Unexpected field $key" }
    $get=$found[0].GetMethod
    if ($null -eq $get -or -not $get.IsPublic -or $get.IsStatic -or $get.IsVirtual -or
        $get.Parameters.Count -ne 0 -or -not $get.HasBody) { throw "Unexpected getter $key" }
    # Every admitted getter uses an offset read. References additionally use the object
    # pool and names allocate a managed string. Resolve the list and names at admission.
    $il=$get.Body.Instructions
    $ops='ldarg.0 call ldsfld call add stloc.0 ldloc.0 '
    $end=$Type
    switch -CaseSensitive ($Kind) {
        'Value'     { $ops+='ldobj ret' }
        'Reference' {
            $ops+='ldind.i dup brtrue.s pop ldnull br.s call nop ret'
            $end="!!0 Il2CppInterop.Runtime.Runtime.Il2CppObjectPool::Get<$Type>(System.IntPtr)"
        }
        'String'    {
            $ops+='ldind.i call ret'
            $end='System.String Il2CppInterop.Runtime.IL2CPP::Il2CppStringToManaged(System.IntPtr)'
        }
        default     { throw "Unknown getter kind $Kind" }
    }
    $last=if ($Kind -ceq 'Reference') { $il.Count-3 } else { $il.Count-2 }
    if (($il | ForEach-Object { $_.OpCode.Name }) -join ' ' -cne $ops -or
        $il[1].Operand.FullName -cne ('System.IntPtr Il2CppInterop.Runtime.IL2CPP::'+
            'Il2CppObjectBaseToPtrNotNull(Il2CppInterop.Runtime.InteropTypes.Il2CppObjectBase)') -or
        $il[2].Operand.FullName -cne "System.IntPtr $($Class.FullName)::NativeFieldInfoPtr_$Name" -or
        $il[3].Operand.FullName -cne 'System.UInt32 Il2CppInterop.Runtime.IL2CPP::il2cpp_field_get_offset(System.IntPtr)' -or
        $il[$last].Operand.FullName -cne $end) { throw "Not a direct field read $key" }
}

$module=[Mono.Cecil.ModuleDefinition]::ReadModule($interop)
try {
    $player=$module.GetType('Il2Cpp.Player')
    foreach ($name in 'Income','Budget','Expenses','ExpensesShipMaintenance','WealthGrowthEffective','DesiredWealthGrowth') {
        Confirm-FinanceTarget $player $name
    }
    Confirm-FinanceRead $player cash 'System.Single'
    Confirm-FinanceRead $player AiChangedTurn 'System.Int32'
    foreach ($name in 'isMain','isAi','isMajor','isDisabled') { Confirm-FinanceRead $player $name 'System.Boolean' }

    $controller=$module.GetType('Il2Cpp.CampaignController')
    $cursor=$module.GetType('Il2Cpp.CampaignController/_NextTurn_d__108')
    Confirm-FinanceRead $cursor __1__state 'System.Int32'
    Confirm-FinanceRead $cursor __4__this 'Il2Cpp.CampaignController' Reference
    Confirm-FinanceRead $controller CurrentDate 'Il2Cpp.GameDate'
    $date=$module.GetType('Il2Cpp.GameDate')
    $fields=@($date.Fields | Where-Object { -not $_.IsStatic })
    if (-not $date.IsValueType -or $fields.Count -ne 1 -or -not $fields[0].IsPublic -or
        $fields[0].Name -cne 'turn' -or $fields[0].FieldType.FullName -cne 'System.Int32') {
        throw 'Unexpected date layout'
    }

    Confirm-FinanceRead $controller CampaignData 'Il2Cpp.CampaignController/Data' Reference
    $campaign=$module.GetType('Il2Cpp.CampaignController/Data')
    foreach ($name in 'Players','PlayersMajor') {
        Confirm-FinanceRead $campaign $name 'Il2CppSystem.Collections.Generic.List`1<Il2Cpp.Player>' Reference
    }
    Confirm-FinanceRead $player data 'Il2Cpp.PlayerData' Reference
    $identity=$module.GetType('Il2Cpp.PlayerData')
    if ($identity.BaseType.FullName -cne 'Il2Cpp.BaseData' -or
        @($identity.Properties | Where-Object Name -CIn @('Id','name')).Count -ne 0) {
        throw 'Unexpected player identity hierarchy'
    }
    $base=$module.GetType('Il2Cpp.BaseData')
    Confirm-FinanceRead $base Id 'System.Int32'
    Confirm-FinanceRead $base name 'System.String' String

    # Negative control. The events getter invokes native game code even on this build.
    try {
        Confirm-FinanceRead $player events 'Il2CppSystem.Collections.Generic.List`1<Il2Cpp.EventX>' Reference
        throw 'Unexpected acceptance of Player.events'
    } catch {
        if ($_.Exception.Message -cne 'Not a direct field read Il2Cpp.Player.events') { throw }
    }
    'Verified 6 Player finance signatures, 15 field wrappers and GameDate.turn. Player.events excluded.'
} finally { $module.Dispose() }
