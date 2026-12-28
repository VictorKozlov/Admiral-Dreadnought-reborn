#if !EXPENSE_OPERANDS || !INVOICE_OBSERVER || !FINANCE_OBSERVER || REFIT_PRESSURE
#error Expense observation requires the dedicated invoice observer
#endif
using System;
using System.Reflection;
using HarmonyLib;
using Il2Cpp;

namespace AdmiralLab
{
    internal static partial class ProbeHooks
    {
        internal static ExpenseOperandLedger.Fields ReadExpenseFields(Player p) =>
            new ExpenseOperandLedger.Fields(p.transportCapacity,p.LossTrIncome,p.techBudget,p.trainingBudget,
                p.shipyard,p.shipyardBuildMonthTotal,p.shipyardTotalBuildAmount,p.transportCapacityBudget);

        static int EnterOperand(string method,Player p,bool? argument=null) {
            try {
                int stage=Finance.Invoices.OperandStage;
                return Finance.Operands.WantsRead(stage,p.Pointer)
                    ? Finance.Operands.Open(method,stage,p.Pointer,argument,ReadExpenseFields(p)) : 0;
            } catch { Finance.Operands.Fault();return 0; }
        }

        static void LeaveOperand(string method,Player p,int token,float value) {
            if (token==0) return;
            try {
                int stage=Finance.Invoices.OperandStage;
                if (stage<0) {Finance.Operands.Fault();return;}
                Finance.Operands.Close(token,method,stage,p.Pointer,value,ReadExpenseFields(p));
            } catch { Finance.Operands.Fault(); }
        }

        static void OpenAnnual(Player __instance,out int __state) => __state=EnterOperand("annual",__instance);
        static void CloseAnnual(Player __instance,int __state,float __result) =>
            LeaveOperand("annual",__instance,__state,__result);
        static void OpenNavalPercent(Player __instance,bool __0,out int __state) =>
            __state=EnterOperand("naval_percent",__instance,__0);
        static void CloseNavalPercent(Player __instance,int __state,float __result) =>
            LeaveOperand("naval_percent",__instance,__state,__result);
        static void OpenTrainingMax(Player __instance,out int __state) =>
            __state=EnterOperand("training_max",__instance);
        static void CloseTrainingMax(Player __instance,int __state,float __result) =>
            LeaveOperand("training_max",__instance,__state,__result);
        static void OpenState(Player __instance,out int __state) => __state=EnterOperand("state",__instance);
        static void CloseState(Player __instance,int __state,float __result) =>
            LeaveOperand("state",__instance,__state,__result);

        static void AttachExpenseOperands(HarmonyLib.Harmony harmony,HookPlan plan) {
            const BindingFlags publicMethods=BindingFlags.Public|BindingFlags.Instance|BindingFlags.DeclaredOnly;
            const BindingFlags callbacks=BindingFlags.Static|BindingFlags.NonPublic;
            void Add(string name,string open,string close,params Type[] args) {
                var method=typeof(Player).GetMethod(name,publicMethods,null,args,null);
                if (method==null || method.IsGenericMethod || method.IsVirtual || method.ReturnType!=typeof(float) ||
                    method.DeclaringType!=typeof(Player) || method.Module.Assembly.GetName().Name!="Assembly-CSharp")
                    throw new MissingMethodException("Expense operand");
                var prefix=new HarmonyMethod(typeof(ProbeHooks).GetMethod(open,callbacks));
                var postfix=new HarmonyMethod(typeof(ProbeHooks).GetMethod(close,callbacks));
                plan.Add(method,()=> { harmony.Patch(method,prefix:prefix,postfix:postfix); Finance.Operands.AddHook(); });
            }
            Add("NationYearIncome",nameof(OpenAnnual),nameof(CloseAnnual));
            Add("NavalBudgetPercent",nameof(OpenNavalPercent),nameof(CloseNavalPercent),typeof(bool));
            Add("GetMaxCrewTrainingBudget",nameof(OpenTrainingMax),nameof(CloseTrainingMax));
            Add("StateBudget",nameof(OpenState),nameof(CloseState));
        }
    }
}
