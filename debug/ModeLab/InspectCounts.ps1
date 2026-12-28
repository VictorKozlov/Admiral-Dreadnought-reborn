# PERF-03. Metadata inspection only. Never load the generated types or install hooks.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
$net=Join-Path $Lab 'MelonLoader\net6'
$gen=Join-Path $Lab 'MelonLoader\Il2CppAssemblies'
$reader=Join-Path $net 'Mono.Cecil.dll'
$assembly=Join-Path $gen 'Assembly-CSharp.dll'
$core=Join-Path $gen 'Il2Cppmscorlib.dll'
function Confirm-CountsFile($Path,$Hash) {
    $item=Get-Item -LiteralPath $Path -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -cne $Hash) {
        throw 'Different metadata or reader'
    }
}
Confirm-CountsFile $reader '831DCA77470D85CB6FFBEA3072DAA7A3DF5B7C9FCFD9C3F43674A9BE99D4BFCF'
Confirm-CountsFile $assembly '206E4C4F319A605E6C1480523B26A541467EAF44A60EE3F792DEAB226090FD8B'
Confirm-CountsFile $core 'F4012A703343F31B2BEFF26A524E10033C5E422C0BB8A18C8D099789BED62C83'
Confirm-CountsFile (Join-Path $net 'Il2CppInterop.Runtime.dll') '7603CB8859C78492266CC10A80B6C47D580F6FB61131F50B2D0B3A3CAA771491'
Confirm-CountsFile (Join-Path $net '0Harmony.dll') '6C898933B52149E8BCF6722305C7E4D94ADD47C9E53B364096F91721624C0877'
[void][System.Reflection.Assembly]::LoadFrom($reader)
Confirm-CountsFile ([Mono.Cecil.ModuleDefinition].Assembly.Location) '831DCA77470D85CB6FFBEA3072DAA7A3DF5B7C9FCFD9C3F43674A9BE99D4BFCF'

function Confirm-CountsPointer($Class,$Source,$Field,$Lookup,$Arg) {
    $ptr=@($Class.Fields | Where-Object Name -CEQ $Field)
    $load=@($Source.Body.Instructions | Where-Object {$_.OpCode.Name -ceq 'ldsfld'})
    if ($ptr.Count -ne 1 -or -not $ptr[0].IsStatic -or -not $ptr[0].IsInitOnly -or
        $ptr[0].FieldType.FullName -cne 'System.IntPtr' -or $load.Count -ne 1 -or
        $load[0].Operand.Name -cne $Field) { throw "Unexpected pointer $Field" }
    $ctor=@($Class.Methods | Where-Object Name -CEQ '.cctor')
    $store=@($ctor[0].Body.Instructions | Where-Object {
        $_.OpCode.Name -ceq 'stsfld' -and $_.Operand.Name -ceq $Field
    })
    $owner=$Class.FullName
    if ($Class.HasGenericParameters) { $owner+='<T>' }
    if ($ctor.Count -ne 1 -or $store.Count -ne 1 -or
        $store[0].Previous.OpCode.Name -cne 'call' -or $store[0].Previous.Operand.Name -cne $Lookup -or
        $store[0].Previous.Operand.DeclaringType.FullName -cne 'Il2CppInterop.Runtime.IL2CPP' -or
        $store[0].Previous.Previous.Operand -cne $Arg -or
        $store[0].Previous.Previous.Previous.Operand.Name -cne 'NativeClassPtr' -or
        $store[0].Previous.Previous.Previous.Operand.DeclaringType.FullName -cne
            ('Il2CppInterop.Runtime.Il2CppClassPointerStore`1<'+$owner+'>')) {
        throw "Changed initialization $Field"
    }
}

function Confirm-CountsRead($Class,$Name,$Expected,$Native=$Name) {
    $prop=@($Class.Properties | Where-Object Name -CEQ $Name)
    $get=$prop[0].GetMethod
    if ($prop.Count -ne 1 -or $prop[0].PropertyType.FullName -cne $Expected -or
        $get.IsStatic -or -not $get.IsPublic -or $get.Parameters.Count -ne 0) {
        throw "Unknown direct field $Name"
    }
    $calls=@($get.Body.Instructions | Where-Object {$_.OpCode.Name -in @('call','callvirt')} |
        ForEach-Object { $_.Operand.Name })
    $required='Il2CppObjectBaseToPtrNotNull|il2cpp_field_get_offset'
    if (-not $prop[0].PropertyType.IsValueType) { $required+='|Get' }
    if (($calls -join '|') -cne $required) { throw "Unexpected gameplay getter $Name" }
    Confirm-CountsPointer $Class $get "NativeFieldInfoPtr_$Name" 'GetIl2CppField' $Native
}

function Confirm-CountsMethod($Class,$Token,$Book=$false) {
    $name='MoveNext'
    $pointer='NativeMethodInfoPtr_MoveNext_Private_Virtual_Final_New_Boolean_0'
    $signature='System.Boolean'
    if ($Book) {
        $name='RefitShipsStart'
        $pointer='NativeMethodInfoPtr_RefitShipsStart_Public_Void_List_1_Ship_Ship_Boolean_0'
        $signature='System.Void Il2CppSystem.Collections.Generic.List`1<Il2Cpp.Ship> Il2Cpp.Ship System.Boolean'
    }
    $found=@($Class.Methods | Where-Object Name -CEQ $name)
    $m=$found[0]
    $actual=@($m.ReturnType.FullName)+@($m.Parameters | ForEach-Object {$_.ParameterType.FullName})
    if ($found.Count -ne 1 -or $Class.HasGenericParameters -or $m.HasGenericParameters -or
        $m.IsStatic -or -not $m.IsPublic -or ($actual -join ' ') -cne $signature) {
        throw "Changed observer binding $name"
    }
    Confirm-CountsPointer $Class $m $pointer 'GetIl2CppMethodByToken' $Token
    if (-not $Book) {
        if ($Class.BaseType.FullName -cne 'Il2CppSystem.Object') { throw 'Changed cursor type' }
        Confirm-CountsRead $Class '__1__state' 'System.Int32' '<>1__state'
    }
}

$module=[Mono.Cecil.ModuleDefinition]::ReadModule($assembly)
$lib=$null
try {
    $lib=[Mono.Cecil.ModuleDefinition]::ReadModule($core)
    $batch=$module.GetType('Il2Cpp.CampaignController/_GenerateRandomDesigns_d__202')
    $make=$module.GetType('Il2Cpp.Ship/_CreateRandom_d__571')
    $ship=$module.GetType('Il2Cpp.Ship/_GenerateRandomShip_d__573')
    $refit=$module.GetType('Il2Cpp.CampaignController/_AiRefitShips_d__190')
    Confirm-CountsMethod $batch 100672750
    Confirm-CountsMethod $make 100675024
    Confirm-CountsMethod $ship 100675032
    Confirm-CountsMethod $refit 100672699
    Confirm-CountsMethod ($module.GetType('Il2Cpp.PlayerController')) 100665230 $true
    foreach ($type in @($batch,$make,$refit)) {
        Confirm-CountsRead $type 'player' 'Il2Cpp.Player'
    }
    Confirm-CountsRead $batch 'prewarming' 'System.Boolean'
    Confirm-CountsRead $batch '_tries_5__4' 'System.Int32' '<tries>5__4'
    Confirm-CountsRead $make '_i_5__5' 'System.Int32' '<i>5__5'
    Confirm-CountsRead $ship '_tryN_5__5' 'System.Int32' '<tryN>5__5'
    Confirm-CountsRead $ship '_triesTotal_5__4' 'System.Int32' '<triesTotal>5__4'
    Confirm-CountsRead $ship '__4__this' 'Il2Cpp.Ship' '<>4__this'
    Confirm-CountsRead $ship 'needWait' 'System.Boolean'
    Confirm-CountsRead $ship 'isSimpleRefit' 'System.Boolean'
    Confirm-CountsRead ($module.GetType('Il2Cpp.Player')) 'isMain' 'System.Boolean'
    Confirm-CountsRead ($module.GetType('Il2Cpp.Player')) 'isAi' 'System.Boolean'
    Confirm-CountsRead ($module.GetType('Il2Cpp.VesselEntity')) '_player_k__BackingField' 'Il2Cpp.Player' '<player>k__BackingField'
    Confirm-CountsRead ($lib.GetType('Il2CppSystem.Collections.Generic.List`1')) '_size' 'System.Int32'
    'Verified 5 typed method bindings and 19 direct reads. No runtime attachment or observation.'
} finally {
    if ($null -ne $lib) { $lib.Dispose() }
    $module.Dispose()
}
