# Offline build. Place output in a new directory, never in the game's Mods folder.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Compiler,
    [Parameter(Mandatory=$true)][string]$Runtime,
    [Parameter(Mandatory=$true)][string]$Output,
    [string]$Lab,
    [ValidateSet('Passages','Tests','Probe','ProbeTests','Pressure','PressureTests','Hull','HullTests','Sections','SectionsTests',
                 'ClockReplay','TraceControl','Invoices','InvoicesTests','ExpenseOperands','TransportPayment','TransportPilot','TransportRouteTests','ExpenseOperandsTests','Finance','FinanceTests','Construction','ConstructionTests')][string]$Target = 'Tests'
)
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath $Output) { throw 'Choose a new build folder' }
$dest = [IO.Directory]::CreateDirectory($Output).FullName
$refs = @(Get-ChildItem -File -LiteralPath $Runtime -Filter '*.dll' | ForEach-Object {
    try {
        [void][Reflection.AssemblyName]::GetAssemblyName($_.FullName)
        '-r:' + $_.FullName
    } catch [System.BadImageFormatException] {}
})
$common = @('-noconfig','-nologo','-nostdlib+','-deterministic','-optimize+','-langversion:8')
$src = @("$PSScriptRoot\PassagePolicy.cs", "$PSScriptRoot\PassageTrial.cs")
$sections = $Target -like 'Sections*'
if ($Target -eq 'ClockReplay') {
    $src = @("$PSScriptRoot\PassagePolicy.cs","$PSScriptRoot\FrameLedger.cs")
} elseif ($Target -eq 'TraceControl') {
    $src = @("$PSScriptRoot\PassagePolicy.cs","$PSScriptRoot\FrameLedger.cs",
             "$PSScriptRoot\StudyRun.cs","$PSScriptRoot\TerminalNotice.cs",
             "$PSScriptRoot\HookPlan.cs","$PSScriptRoot\ProbeHooks.cs")
} elseif ($Target -eq 'TransportRouteTests') {
    $src = @("$PSScriptRoot\TransportRoute.cs")
} elseif ($Target -eq 'ExpenseOperandsTests') {
    $src = @("$PSScriptRoot\ExpenseOperandLedger.cs")
} elseif ($Target -eq 'InvoicesTests') {
    $src = @("$PSScriptRoot\InvoiceLedger.cs")
} elseif ($Target -eq 'FinanceTests') {
    $src = @("$PSScriptRoot\FinanceLedger.cs")
} elseif ($Target -like 'Probe*' -or $Target -like 'Pressure*' -or $Target -like 'Hull*' -or $sections -or $Target -in @('Finance','Invoices','ExpenseOperands','TransportPayment','TransportPilot') -or $Target -like 'Construction*') {
    $src = @("$PSScriptRoot\PassagePolicy.cs","$PSScriptRoot\FrameLedger.cs",
             "$PSScriptRoot\StudyRun.cs","$PSScriptRoot\TerminalNotice.cs","$PSScriptRoot\HookPlan.cs")
    if ($Target -like 'Pressure*' -or $Target -like 'Hull*' -or $sections) {
        $common += '-define:REFIT_PRESSURE'
        $src += "$PSScriptRoot\RefitPressure.cs"
    }
    if ($Target -like 'Hull*' -or $sections) {
        $common += '-define:HULL_OBSERVER'
        $src += "$PSScriptRoot\HullObserver.cs"
        if ($Target -in @('HullTests','SectionsTests')) { $common += '-define:HULL_TEST' }
        elseif (-not $sections) { & "$PSScriptRoot\InspectHull.ps1" -Lab $Lab }
    }
    if ($sections) {
        $common += '-define:SECTION_OBSERVER'
        $src += "$PSScriptRoot\SectionObserver.cs"
        if ($Target -eq 'SectionsTests') {
            # Reuse only the fake interop types. Explicitly select the new test entry point.
            $common += '-main:AdmiralLab.SectionsTests'
            $src += "$PSScriptRoot\tests\HullTests.cs"
        } else { & "$PSScriptRoot\InspectSections.ps1" -Lab $Lab }
    }
    if ($Target -in @('Invoices','ExpenseOperands','TransportPayment','TransportPilot')) {
        & "$PSScriptRoot\InspectInvoices.ps1" -Lab $Lab
        $common += '-define:INVOICE_OBSERVER'
        $src += @("$PSScriptRoot\InvoiceLedger.cs","$PSScriptRoot\InvoiceObserver.cs")
    }
    if ($Target -in @('ExpenseOperands','TransportPayment','TransportPilot')) {
        & "$PSScriptRoot\InspectExpenseOperands.ps1" -Lab $Lab
        $common += '-define:EXPENSE_OPERANDS'
        if ($Target -in @('TransportPayment','TransportPilot')) { $common += '-define:CONTROLLED_TRANSPORT' }
        if ($Target -eq 'TransportPilot') {
            $common += '-define:TRANSPORT_PILOT'
            $src += @("$PSScriptRoot\TransportRoute.cs","$PSScriptRoot\TransportPilot.cs",
                      "$PSScriptRoot\..\BurstLab\BurstPolicy.cs")
        }
        $src += @("$PSScriptRoot\ExpenseOperandLedger.cs","$PSScriptRoot\ExpenseOperandHooks.cs")
    }
    if ($Target -in @('Finance','Invoices','ExpenseOperands','TransportPayment','TransportPilot')) {
        $common += '-define:FINANCE_OBSERVER'
        $src += @("$PSScriptRoot\FinanceLedger.cs","$PSScriptRoot\FinanceObserver.cs")
    }
    if ($Target -like 'Construction*') {
        $common += '-define:CONSTRUCTION_OBSERVER'
        $src += "$PSScriptRoot\ConstructionLedger.cs"
    }
    if ($Target -in @('PressureTests','HullTests','SectionsTests')) {
        $src += "$PSScriptRoot\tests\PressureHarness.cs"
    } elseif ($Target -in @('Probe','Pressure','Finance','Invoices','ExpenseOperands','TransportPayment','TransportPilot','Construction','Hull','Sections')) {
        $src += @("$PSScriptRoot\ProbeHooks.cs","$PSScriptRoot\NoticeHooks.cs","$PSScriptRoot\TurnProbe.cs")
    } else {
        $src += @("$PSScriptRoot\NoticeHooks.cs","$PSScriptRoot\tests\NoticeHarness.cs")
    }
}
$standalone = $Target -in @('Tests','ProbeTests','PressureTests','ClockReplay','TraceControl','InvoicesTests','TransportRouteTests','ExpenseOperandsTests','FinanceTests','ConstructionTests','HullTests','SectionsTests')
if ($standalone) {
    $name = if ($Target -eq 'Tests') { 'PassageTests' } else { $Target }
    $src += "$PSScriptRoot\tests\$name.cs"
    $kind = '-target:exe'
} else {
    $name = if ($Target -in @('Probe','Pressure','Finance','Invoices','ExpenseOperands','TransportPayment','TransportPilot','Construction','Hull','Sections')) { 'AdmiralProbe' } else { 'AdmiralPassages' }
    $kind = '-target:library'
    $net = Join-Path $Lab 'MelonLoader\net6'
    $interop = Join-Path $Lab 'MelonLoader\Il2CppAssemblies'
    $refs += @("-r:$net\MelonLoader.dll","-r:$net\0Harmony.dll","-r:$net\Il2CppInterop.Runtime.dll",
        "-r:$interop\Assembly-CSharp.dll","-r:$interop\UnityEngine.CoreModule.dll",
        "-r:$interop\Il2Cppmscorlib.dll","-r:$interop\Il2CppSystem.dll","-r:$interop\UnityEngine.UI.dll")
}
$dll = Join-Path $dest ($name + '.dll')
$oldLib = $env:LIB
try {
    $env:LIB = ''
    dotnet $Compiler $common $kind $refs "-out:$dll" $src
    if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
} finally {
    $env:LIB = $oldLib
}
Get-FileHash -LiteralPath $dll
if ($standalone) {
    $config = '{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}'
    [IO.File]::WriteAllText((Join-Path $dest "$name.runtimeconfig.json"), $config)
    dotnet $dll
    if ($LASTEXITCODE -ne 0) { throw 'Checks failed' }
}
