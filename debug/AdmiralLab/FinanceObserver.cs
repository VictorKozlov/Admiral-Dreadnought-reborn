// ECO-15. Only linked by the dedicated finance observer. No gameplay writes.
#if !FINANCE_OBSERVER || REFIT_PRESSURE
#error Finance observation requires a separate build
#endif
using System;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using Il2Cpp;
using CC=Il2Cpp.CampaignController;

namespace AdmiralLab
{
    internal sealed class FinanceObserver
    {
        // Local ordinals. No pointers, save keys or private names leave this object.
        static readonly string[] Powers={
            "germany","britain","france","usa","russia","italy","austria","japan","spain","china"
        };
        readonly Player[] roster=new Player[10];
        readonly IntPtr[] data=new IntPtr[10];
        readonly int[] ids=new int[10];
        readonly FinanceLedger ledger=new FinanceLedger();
        readonly int thread=Environment.CurrentManagedThreadId;
        CC owner;
        IntPtr campaign;
        int step,save;
        volatile bool accepting;
        bool verified;

#if INVOICE_OBSERVER
        public readonly InvoiceLedger Invoices=new InvoiceLedger();
#endif
#if EXPENSE_OPERANDS
        public readonly ExpenseOperandLedger Operands=new ExpenseOperandLedger();
        public bool Failed => !ledger.Valid || !Invoices.Valid || !Operands.Valid;
        public string Failure() => (ledger.Valid ? "" : ledger.Failure())+
                                   (Invoices.Valid ? "" : " "+Invoices.Failure())+
                                   (Operands.Valid ? "" : " "+Operands.Failure());
#elif INVOICE_OBSERVER
        public bool Failed => !ledger.Valid || !Invoices.Valid;
        public string Failure() => (ledger.Valid ? "" : ledger.Failure())+
                                   (Invoices.Valid ? "" : " "+Invoices.Failure());
#else
        public bool Failed => !ledger.Valid;
        public string Failure() => ledger.Failure();
#endif
        public int Position => ledger.Position;
        static void Require(bool ok) {
            if (!ok) throw new InvalidOperationException("Finance identity or execution mismatch");
        }
        void Roster(CC controller,int turn,bool bind) {
            Require(Environment.CurrentManagedThreadId==thread && controller!=null &&
                    owner.Pointer==controller.Pointer && CC.Instance.Pointer==controller.Pointer &&
                    owner.Pointer!=IntPtr.Zero && owner.CurrentDate.turn==turn &&
                    owner.CampaignData.Pointer==campaign && campaign!=IntPtr.Zero && owner.StartYear==1940);
            var list=owner.CampaignData.PlayersMajor;
            Require(list!=null && list.Count==10);
            int members=0,rotations=0;
            for (int i=0;i<10;i++) {
                Player p=list[i];
                Require(p!=null && p.Pointer!=IntPtr.Zero && p.data!=null && p.data.Pointer!=IntPtr.Zero);
                int index=Array.IndexOf(Powers,p.data.name),id=p.data.Id;
                Require(index>=0 && id>=0 && id<10 && (members & (1<<index))==0 &&
                        (rotations & (1<<id))==0 && p.isMajor && !p.isDisabled &&
                        p.isMain==(index==0) && p.isAi!=(index==0));
                members|=1<<index;
                rotations|=1<<id;
                if (bind) {
                    for (int j=0;j<10;j++)
                        Require(roster[j]==null || (p.Pointer!=roster[j].Pointer && p.data.Pointer!=data[j]));
                    roster[index]=p;
                    ids[index]=id;
                    data[index]=p.data.Pointer;
                }
                Require(roster[index].Pointer==p.Pointer && ids[index]==id && data[index]==p.data.Pointer);
            }
            Require(members==1023 && rotations==1023 && G.ui.GetPlayer().Pointer==roster[0].Pointer);
        }
        public void Arm(CC c) {
            Require(owner==null && !accepting && !Failed && !verified);
            owner=c;
            campaign=c.CampaignData.Pointer;
            Roster(c,0,true);
        }
        public void Finish(CC c) {
            Require(!accepting && step==0 && save==0 && !verified && ledger.Complete);
            Roster(c,1,false);
#if INVOICE_OBSERVER
            Require(Invoices.Finish());
#if EXPENSE_OPERANDS
            Require(Operands.Finish());
#endif
#endif
            // Stable CallerLineNumber identifiers for the archived 0.7.1 finance ledger.
#line 74
            Require(ledger.Complete);
            verified=true;
        }
        public object Receipt() => verified && ledger.Complete ? ledger.Report() : null;

        // Only direct field reads on the owner thread. Reference identity
        // was resolved outside the observer callbacks during admission.
        int Sample(bool entering,int token,string kind,Player player,int state,int? value) {
            if (!accepting || !ledger.Valid) return 0;
            if (Environment.CurrentManagedThreadId!=thread) { ledger.Fault(true); return 0; }
            try {
                int who=0,ai=-1,changed=-1;
                int? cash=null;
                if (!ReferenceEquals(player,null)) {
                    IntPtr ptr=player.Pointer;
                    if (ptr==IntPtr.Zero) { ledger.Fault(); return 0; }
                    for (int i=0;i<10;i++) if (roster[i].Pointer==ptr) { who=i+1; break; }
                    if (who==0) {
                        // A minor may be quoted, but cannot stand for a major or the player.
                        if (player.isMajor || player.isMain) { ledger.Fault(); return 0; }
                    } else {
                        if (!player.isMajor || player.isDisabled || player.isMain!=(who==1) ||
                            player.data.Pointer!=data[who-1]) { ledger.Fault(); return 0; }
                        ai=player.isAi ? 1 : 0;
                        changed=player.AiChangedTurn;
                        cash=BitConverter.SingleToInt32Bits(player.cash);
                    }
                } else if (kind!="Turn" && kind!="Save") {
                    ledger.Fault(); return 0;
                }
                int now=owner.CurrentDate.turn;
                int human=BitConverter.SingleToInt32Bits(roster[0].cash);
                if (entering) return ledger.Enter(kind,state,who,ai,changed,now,cash,human,value);
                ledger.Exit(token,kind,state,who,ai,changed,now,cash,human,value);
            } catch { ledger.Fault(); }
            return 0;
        }
        public void OpenTurn(int state) {
            if (state==0) accepting=true;
            if (!accepting || step!=0 || save!=0) { ledger.Fault(); return; }
            step=Sample(true,0,"Turn",null,state,null);
        }
        public void CloseTurn(int state,bool more) {
            if (step<=0 || save!=0 || more!=(state>0)) { ledger.Fault(); return; }
            Sample(false,step,"Turn",null,state,null);
            step=0;
            if (!more) accepting=false;
        }
        public void OpenSave() {
            if (step<=0 || save!=0) { ledger.Fault(); return; }
            save=Sample(true,0,"Save",null,-1,null);
        }
        public void CloseSave() {
            if (save<=0) { ledger.Fault(); return; }
            Sample(false,save,"Save",null,-1,null);
            save=0;
        }
#if INVOICE_OBSERVER
        public int Enter(string kind,Player p,int? argument=null) {
            if (!ledger.WantsQuote()) return 0;
            int token=Sample(true,0,kind,p,-1,argument);
            if (token>0 && (kind=="Income" || kind=="Expenses" || kind=="Maintenance")) {
                try {
                    Invoices.Enter(kind,token,p.Pointer);
#if EXPENSE_OPERANDS
                    if (kind=="Expenses" && Invoices.OperandStage==0)
                        Operands.Begin(token,p.Pointer,ProbeHooks.ReadExpenseFields(p));
#endif
                }
                catch { Invoices.Fault(); }
            }
            return token;
        }
#else
        public int Enter(string kind,Player p,int? argument=null) =>
            ledger.WantsQuote() ? Sample(true,0,kind,p,-1,argument) : 0;
#endif
#line 133
        public void Leave(int token,string kind,Player p,float amount) {
            if (!ledger.WantsExit(token)) return;
            if (!accepting) { ledger.Fault(); return; }
#if INVOICE_OBSERVER
#if EXPENSE_OPERANDS
            try {
                if (kind=="Budget")Operands.Budget(Invoices.OperandStage,token,p.Pointer);
                if (kind=="Expenses" && Invoices.OperandStage>=0)
                    Operands.End(token,p.Pointer,ProbeHooks.ReadExpenseFields(p));
            } catch { Operands.Fault(); }
#endif
            if (kind=="Income" || kind=="Expenses" || kind=="Maintenance") {
                try { Invoices.Exit(kind,token,p.Pointer,amount); }
                catch { Invoices.Fault(); }
            }
#endif
            Sample(false,token,kind,p,-1,BitConverter.SingleToInt32Bits(amount));
        }
    }

    internal static partial class ProbeHooks
    {
        internal static FinanceObserver Finance;
        // Harmony passes arguments and return values by value. The sole output
        // of a prefix is the private state token paired with its postfix.
        static void OpenIncome(Player __instance,out int __state) =>
            __state=Finance.Enter("Income",__instance);
        static void CloseIncome(Player __instance,int __state,float __result) =>
            Finance.Leave(__state,"Income",__instance,__result);
        static void OpenBudget(Player __instance,out int __state) =>
            __state=Finance.Enter("Budget",__instance);
        static void CloseBudget(Player __instance,int __state,float __result) =>
            Finance.Leave(__state,"Budget",__instance,__result);
        static void OpenExpenses(Player __instance,out int __state) =>
            __state=Finance.Enter("Expenses",__instance);
        static void CloseExpenses(Player __instance,int __state,float __result) =>
            Finance.Leave(__state,"Expenses",__instance,__result);
        static void OpenGrowth(Player __instance,out int __state) =>
            __state=Finance.Enter("Growth",__instance);
        static void CloseGrowth(Player __instance,int __state,float __result) =>
            Finance.Leave(__state,"Growth",__instance,__result);
        static void OpenDesired(Player __instance,int __0,out int __state) =>
            __state=Finance.Enter("Desired",__instance,__0);
        static void CloseDesired(Player __instance,int __state,float __result) =>
            Finance.Leave(__state,"Desired",__instance,__result);
        static void OpenMaintenance(Player __instance,out int __state) =>
            __state=Finance.Enter("Maintenance",__instance);
        static void CloseMaintenance(Player __instance,int __state,float __result) =>
            Finance.Leave(__state,"Maintenance",__instance,__result);

        static void AttachFinance(HarmonyLib.Harmony h,HookPlan plan) {
            void Add(string name,string start,string end,bool year=false) {
                const BindingFlags members=BindingFlags.DeclaredOnly|BindingFlags.Public|BindingFlags.Instance;
                const BindingFlags handlers=BindingFlags.NonPublic|BindingFlags.Static;
                var method=typeof(Player).GetMethods(members).Single(m=>m.Name==name);
                var args=method.GetParameters();
                if (typeof(Player).Assembly.GetName().Name!="Assembly-CSharp" || method.IsGenericMethod ||
                    method.ReturnType!=typeof(float) || args.Length!=(year?1:0) ||
                    (year && args[0].ParameterType!=typeof(int))) throw new MissingMethodException();
                var before=new HarmonyMethod(typeof(ProbeHooks).GetMethod(start,handlers));
                var after=new HarmonyMethod(typeof(ProbeHooks).GetMethod(end,handlers));
                plan.Add(method,()=>h.Patch(method,prefix:before,postfix:after));
            }
            Add("Income",nameof(OpenIncome),nameof(CloseIncome));
            Add("Budget",nameof(OpenBudget),nameof(CloseBudget));
            Add("Expenses",nameof(OpenExpenses),nameof(CloseExpenses));
            Add("ExpensesShipMaintenance",nameof(OpenMaintenance),nameof(CloseMaintenance));
            Add("WealthGrowthEffective",nameof(OpenGrowth),nameof(CloseGrowth));
            Add("DesiredWealthGrowth",nameof(OpenDesired),nameof(CloseDesired),true);
#if INVOICE_OBSERVER
            AttachInvoices(h,plan);
#if EXPENSE_OPERANDS
            AttachExpenseOperands(h,plan);
#endif
#endif
        }
    }
}
