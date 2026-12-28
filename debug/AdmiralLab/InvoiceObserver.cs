// ECO-19. Additional observers for the dedicated invoice build only.
#if !INVOICE_OBSERVER || !FINANCE_OBSERVER || REFIT_PRESSURE || CONSTRUCTION_OBSERVER
#error Invoice observation needs its own finance target
#endif
using System;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using Il2Cpp;

namespace AdmiralLab
{
    internal static partial class ProbeHooks
    {
        static InvoiceLedger Bills => Finance.Invoices;
        static void InvoiceStart(int group,Player p) {
            if (!Bills.Capturing) return;
            try { Bills.Open(group,p.Pointer); }
            catch { Bills.Fault(); }
        }
        static void InvoiceStop(int group,Player p,float price) {
            if (!Bills.Capturing) return;
            try { Bills.Close(group,p.Pointer,price); }
            catch { Bills.Fault(); }
        }
        static void Filter(int group,VesselEntity entity,bool accepted,Ship surface=null) {
            if (!Bills.MaySample(group)) return;
            try {
                // Direct field wrappers only. Do not call a cost, owner, progression
                // or eligibility method. The refit pass is the only Ship-only pass.
                int status=(int)entity._status_k__BackingField;
                int flags=(entity._isBuildingPaused_k__BackingField?1:0) |
                          (entity._isRepairingPaused_k__BackingField?2:0);
                float? work=null;
                if (status==2) work=entity._buildingProgress_k__BackingField;
                if (status==4) work=entity._repairingProgress_k__BackingField;
                if (group==4) {
                    if (surface.Pointer!=entity.Pointer) { Bills.Fault(); return; }
                    if (surface._isRefitPaused_k__BackingField) flags|=4;
                    if (status==10) work=surface._refitProgress_k__BackingField;
                }
                Bills.Predicate(group,entity.Pointer,(int)entity._vesselType_k__BackingField,
                                status,flags,work,accepted);
            } catch { Bills.Fault(); }
        }
        static void Charged(int group,VesselEntity entity,float result) {
            if (!Bills.MaySample(group)) return;
            try { Bills.Price(group,entity.Pointer,result); }
            catch { Bills.Fault(); }
        }

        static void BeginExpensesShipBuilding(Player __instance) => InvoiceStart(1,__instance);
        static void EndExpensesShipBuilding(Player __instance,float __result) => InvoiceStop(1,__instance,__result);
        static void BeginExpensesShipRepairing(Player __instance) => InvoiceStart(2,__instance);
        static void EndExpensesShipRepairing(Player __instance,float __result) => InvoiceStop(2,__instance,__result);
        static void BeginExpensesShipCommissioning(Player __instance) => InvoiceStart(3,__instance);
        static void EndExpensesShipCommissioning(Player __instance,float __result) => InvoiceStop(3,__instance,__result);
        static void BeginExpensesShipRefit(Player __instance) => InvoiceStart(4,__instance);
        static void EndExpensesShipRefit(Player __instance,float __result) => InvoiceStop(4,__instance,__result);
        static void BeginAmmunition(Player __instance) => InvoiceStart(5,__instance);
        static void EndAmmunition(Player __instance,float __result) => InvoiceStop(5,__instance,__result);
        static void BeginFuelReplenished(Player __instance) => InvoiceStart(6,__instance);
        static void EndFuelReplenished(Player __instance,float __result) => InvoiceStop(6,__instance,__result);

        static void TestMaintenance(VesselEntity __0,bool __result) =>
            Filter(0,__0,__result);
        static void PriceMaintenance(VesselEntity __0,float __result) =>
            Charged(0,__0,__result);
        static void TestBuilding(VesselEntity __0,bool __result) =>
            Filter(1,__0,__result);
        static void PriceBuilding(VesselEntity __0,float __result) =>
            Charged(1,__0,__result);
        static void TestRepairing(VesselEntity __0,bool __result) =>
            Filter(2,__0,__result);
        static void PriceRepairing(VesselEntity __0,float __result) =>
            Charged(2,__0,__result);
        static void TestCommissioning(VesselEntity __0,bool __result) =>
            Filter(3,__0,__result);
        static void PriceCommissioning(VesselEntity __0,float __result) =>
            Charged(3,__0,__result);
        static void TestRefit(Ship __0,bool __result) =>
            Filter(4,__0,__result,__0);
        static void PriceRefit(Ship __0,float __result) =>
            Charged(4,__0,__result);

        static void AttachInvoices(HarmonyLib.Harmony harmony,HookPlan plan) {
            const BindingFlags visible=BindingFlags.DeclaredOnly|BindingFlags.Public|BindingFlags.Instance;
            const BindingFlags hidden=BindingFlags.NonPublic|BindingFlags.Static;
            HarmonyMethod Handler(string name) {
                var m=typeof(ProbeHooks).GetMethod(name,hidden);
                if (m==null || m.ReturnType!=typeof(void) ||
                    m.GetParameters().Any(p=>p.IsOut || p.ParameterType.IsByRef))
                    throw new MissingMethodException("Invoice handler");
                return new HarmonyMethod(m);
            }
            void Bind(Type type,string name,Type result,Type input,string start,string stop) {
                var m=type.GetMethods(visible).Single(method=>method.Name==name);
                var parameters=m.GetParameters();
                if (m.IsVirtual || m.IsGenericMethod || m.ReturnType!=result ||
                    type.Assembly!=typeof(Player).Assembly ||
                    parameters.Length!=(input==null?0:1) ||
                    (input!=null && (parameters[0].Name!="s" || parameters[0].ParameterType!=input)))
                    throw new MissingMethodException("Invoice target");
                var prefix=start==null?null:Handler(start);
                var postfix=Handler(stop);
                plan.Add(m,()=>{
                    harmony.Patch(m,prefix:prefix,postfix:postfix);
                    Bills.Attached();
                });
            }
            Bind(typeof(Player),"ExpensesShipBuilding",typeof(float),null,
                 nameof(BeginExpensesShipBuilding),nameof(EndExpensesShipBuilding));
            Bind(typeof(Player),"ExpensesShipRepairing",typeof(float),null,
                 nameof(BeginExpensesShipRepairing),nameof(EndExpensesShipRepairing));
            Bind(typeof(Player),"ExpensesShipCommissioning",typeof(float),null,
                 nameof(BeginExpensesShipCommissioning),nameof(EndExpensesShipCommissioning));
            Bind(typeof(Player),"ExpensesShipRefit",typeof(float),null,
                 nameof(BeginExpensesShipRefit),nameof(EndExpensesShipRefit));
            Bind(typeof(Player),"Ammunition",typeof(float),null,
                 nameof(BeginAmmunition),nameof(EndAmmunition));
            Bind(typeof(Player),"FuelReplenished",typeof(float),null,
                 nameof(BeginFuelReplenished),nameof(EndFuelReplenished));
            var selectors=typeof(Player).GetNestedType("__c",BindingFlags.Public);
            if (selectors==null || !selectors.IsSealed) throw new MissingMethodException("Invoice selectors");
            Bind(selectors,"_ExpensesShipMaintenance_b__219_0",typeof(bool),typeof(VesselEntity),
                 null,nameof(TestMaintenance));
            Bind(selectors,"_ExpensesShipMaintenance_b__219_1",typeof(float),typeof(VesselEntity),
                 null,nameof(PriceMaintenance));
            Bind(selectors,"_ExpensesShipBuilding_b__220_0",typeof(bool),typeof(VesselEntity),
                 null,nameof(TestBuilding));
            Bind(selectors,"_ExpensesShipBuilding_b__220_1",typeof(float),typeof(VesselEntity),
                 null,nameof(PriceBuilding));
            Bind(selectors,"_ExpensesShipRepairing_b__221_0",typeof(bool),typeof(VesselEntity),
                 null,nameof(TestRepairing));
            Bind(selectors,"_ExpensesShipRepairing_b__221_1",typeof(float),typeof(VesselEntity),
                 null,nameof(PriceRepairing));
            Bind(selectors,"_ExpensesShipCommissioning_b__222_0",typeof(bool),typeof(VesselEntity),
                 null,nameof(TestCommissioning));
            Bind(selectors,"_ExpensesShipCommissioning_b__222_1",typeof(float),typeof(VesselEntity),
                 null,nameof(PriceCommissioning));
            Bind(selectors,"_ExpensesShipRefit_b__223_0",typeof(bool),typeof(Ship),
                 null,nameof(TestRefit));
            Bind(selectors,"_ExpensesShipRefit_b__223_1",typeof(float),typeof(Ship),
                 null,nameof(PriceRefit));
        }
    }
}
