# PERF-11. Pin the only mutable fields in the detached one-shot refit request.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
& "$PSScriptRoot\InspectHooks.ps1" -Lab $Lab
$interop=Join-Path $Lab 'MelonLoader\Il2CppAssemblies\Assembly-CSharp.dll'
if ((Get-FileHash -LiteralPath $interop).Hash -ne '206E4C4F319A605E6C1480523B26A541467EAF44A60EE3F792DEAB226090FD8B') {
    throw 'Different metadata'
}
$module=[Mono.Cecil.ModuleDefinition]::ReadModule($interop)
try {
    $owner=$module.GetType('Il2Cpp.CampaignController')
    $cursor=$module.GetType('Il2Cpp.CampaignController/_AiRefitShips_d__190')
    $date=$module.GetType('Il2Cpp.GameDate')
    $values=@($date.Fields|Where-Object { -not $_.IsStatic })
    $outer=$module.GetType('Il2Cpp.CampaignController/_NextTurn_d__108')
    $book=@($module.GetType('Il2Cpp.PlayerController').Methods | Where-Object Name -CEQ 'RefitShipsStart')
    if ($book.Count -ne 1 -or $book[0].IsStatic -or $book[0].ReturnType.FullName -cne 'System.Void' -or
        $book[0].Parameters.Count -ne 3 -or
        $book[0].Parameters[0].ParameterType.FullName -cne 'Il2CppSystem.Collections.Generic.List`1<Il2Cpp.Ship>' -or
        $book[0].Parameters[1].ParameterType.FullName -cne 'Il2Cpp.Ship' -or
        $book[0].Parameters[2].ParameterType.FullName -cne 'System.Boolean') {
        throw 'Unexpected booking parameter order or type'
    }
    if ($owner.BaseType.FullName -cne 'Il2CppSystem.Object' -or $cursor.BaseType.FullName -cne 'Il2CppSystem.Object' -or
        -not $date.IsValueType -or $values.Count -ne 1 -or $values[0].Name -cne 'turn' -or
        $values[0].FieldType.FullName -cne 'System.Int32') { throw 'Unexpected controller, cursor or calendar type' }
    function Confirm-DirectFieldWrite($Class,$Name,$Expected,$Reference) {
        $p=@($Class.Properties|Where-Object Name -CEQ $Name)
        if ($p.Count -ne 1 -or $p[0].PropertyType.FullName -cne $Expected -or -not $p[0].SetMethod.IsPublic) {
            throw "Missing field $Name"
        }
        $il=$p[0].SetMethod.Body.Instructions
        $fields=@($il|Where-Object {$_.OpCode.Name -ceq 'ldsfld'})
        if ($fields.Count -ne 1 -or $fields[0].Operand.Name -cne "NativeFieldInfoPtr_$Name") {throw "Unexpected setter $Name"}
        $calls=@($il|Where-Object {$_.OpCode.Name -in @('call','callvirt')}|ForEach-Object { $_.Operand.Name })
        $required=@('Il2CppObjectBaseToPtrNotNull','il2cpp_field_get_offset')
        if ($Reference) {$required+=@('Il2CppObjectBaseToPtr','il2cpp_gc_wbarrier_set_field')}
        elseif (@($il |Where-Object { $_.OpCode.Name -eq 'stobj' -and $_.Operand.FullName -ceq $Expected }).Count -ne 1) {
            throw "Not a direct value write $Name"
        }
        if (($calls -join '|') -cne ($required -join '|')) { throw "Unexpected setter calls $Name" }
    }
    Confirm-DirectFieldWrite $owner CurrentDate 'Il2Cpp.GameDate' $false
    Confirm-DirectFieldWrite $owner aiRefitShip 'System.Boolean' $false
    Confirm-DirectFieldWrite $cursor force 'System.Boolean' $false
    Confirm-DirectFieldWrite $cursor __4__this 'Il2Cpp.CampaignController' $true
    Confirm-DirectFieldWrite $outer __2__current 'Il2CppSystem.Object' $true
    'Verified controller fields, plain iterators, reference setters and exact booking argument order.'
} finally { $module.Dispose() }
