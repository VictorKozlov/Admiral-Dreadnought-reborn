// PERF-04. Invoke original methods unchanged. Count only the observed main-thread slices.
using System;
using System.Reflection;
using System.Linq;
using System.Threading;
using HarmonyLib;
using Il2Cpp;
using CC = Il2Cpp.CampaignController;
using Next = Il2Cpp.CampaignController._NextTurn_d__108;
using Refit = Il2Cpp.CampaignController._AiRefitShips_d__190;
using Manage = Il2Cpp.CampaignController._AiManageFleet_d__201;
using Generate = Il2Cpp.CampaignController._GenerateRandomDesigns_d__202;
using Create = Il2Cpp.Ship._CreateRandom_d__571;
using Design = Il2Cpp.Ship._GenerateRandomShip_d__573;
using Parts = Il2Cpp.Ship._AddRandomPartsNew_d__591;
using Move = Il2Cpp.CampaignController._MoveVessels_d__203;
using Tasks = Il2Cpp.CampaignController._ProcessTaskForces_d__173;
using Mesh = Il2Cpp.CampaignController._PrepareNavmeshForPlayer_d__169;
using Battle = Il2Cpp.MissionGenerator._TryGenerateBattle_d__32;
#if CONSTRUCTION_OBSERVER
using CursorKind = AdmiralLab.ConstructionLedger.Op;
#endif

namespace AdmiralLab
{
    internal static partial class ProbeHooks
    {
        internal static FrameLedger Data;
#if CONSTRUCTION_OBSERVER
        internal static ConstructionLedger Construction;
#endif
#if REFIT_PRESSURE
        internal static RefitPressure Pressure;
#endif
        internal static bool TurnEnded;
        internal static ManualStart Gate;
        internal static Action<ManualStart.Signal,object,bool> ObserveStart;
#if REFIT_PRESSURE
        static bool Live() {
            if (Data==null || !Data.Active || TurnEnded || Gate==null) return false;
            if (Gate.Failed || Pressure.Failed || !Data.OnOwner() || Data.Dropped!=0 ||
                Data.OffThread!=0 || Data.Errors!=0) { Pressure.Reject(); return false; }
            return Gate.Started;
        }
        static void Fault() {
            Pressure?.Reject();
            if (Data!=null) Interlocked.Increment(ref Data.Errors);
        }
#else
        static bool Live() => Data != null && Data.Active && !TurnEnded && Gate!=null &&
                              Gate.Started && Data.OnOwner();
        static void Fault() { if (Data != null) Interlocked.Increment(ref Data.Errors); }
#endif

        // No prefix may suppress an original method or dismiss a popup.
        // Only the separate pressure build can change a yielded refit request.
        static void Guard(ManualStart.Signal signal,object source,bool ambiguous=false) {
            if (Data==null || Gate==null || Gate.Failed) return;
            if (Gate.Started && TurnEnded && signal==ManualStart.Signal.Popup) return;
            try {
                if (!Data.OnOwner() || ObserveStart==null) { Gate.Reject(); return; }
                ObserveStart(signal,source,ambiguous);
            } catch { Gate.Reject(); Fault(); }
        }
        static void Request(Ui __instance,bool __0) => Guard(ManualStart.Signal.Request,__instance,__0);
        static void Returned(Ui __instance) => Guard(ManualStart.Signal.Returned,__instance);
        static void Popup(BasePopupWindow __instance) {
            if (Watching()) { NoticePopup(__instance); return; }
            Guard(ManualStart.Signal.Popup,__instance);
        }
        static void Dispatch(CC __instance) => Guard(ManualStart.Signal.Dispatch,__instance);

        static string Id(string name) {
            if (string.IsNullOrEmpty(name) || name.Length > 48) return "-";
            foreach (char c in name) if (!(c >= 'a' && c <= 'z') && c!='_' && c!='-') return "-";
            return name;
        }
        static string Nation(Player player) => player == null || player.data == null ? "-" : Id(player.data.name);

        static void BeforeTurn(Next __instance, out int __state) {
            __state=0;
            try {
                if (Data==null || Gate==null || Gate.Failed) return;
                if (!Data.OnOwner() || !Data.Active || TurnEnded) { Gate.Reject(); return; }
                var owner=__instance.__4__this;
                int step=__instance.__1__state;
                if (!Gate.AcceptStep(owner.Pointer,__instance.Pointer,step)) return;
                if (!Gate.Started) Guard(ManualStart.Signal.First,owner);
#if REFIT_PRESSURE
                if (Live()) Pressure.Resume(__instance);
#endif
                if (Live()) __state=Data.Enter("Turn",step);
#if FINANCE_OBSERVER
                if (__state>0) Finance.OpenTurn(step);
#endif
                if (Watching()) EnterRoot(__state,step);
            } catch { Gate?.Reject(); Fault(); }
        }
        static void AfterTurn(Next __instance, int __state, bool __result) {
            if (__state==0) return;
            try {
#if FINANCE_OBSERVER
                Finance.CloseTurn(__instance.__1__state,__result);
#endif
                if (Watching()) EndRoot(__state,__instance.__4__this,__result,__instance.__1__state);
                Data.Leave(__state,__result?1:0,__instance.__1__state,(int)__instance.__4__this.totalTurnTime);
#if REFIT_PRESSURE
                if (Live() && __result && __instance.__1__state==18) Pressure.Offer(__instance);
#endif
                if (!__result) TurnEnded=true;
            } catch { Fault(); }
        }
        static void BeforeRefit(Refit __instance, out int __state) {
            __state=0;
#if REFIT_PRESSURE
            try { if (Live()) Pressure.Enter(__instance); } catch { Pressure.Reject(); Fault(); }
#endif
            try { if (Live()) __state=Data.Enter("Refit",__instance.__1__state,Nation(__instance.player),
                flags:(__instance.forceSimple?2:0)|(__instance.force?8:0)); } catch { Fault(); }
#if REFIT_PRESSURE
            // A dropped ledger entry must not leave the first step forced.
            if (__state<=0 && Pressure.InVisit) Pressure.Reject();
#endif
        }
        static void AfterRefit(Refit __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
#if REFIT_PRESSURE
            try {
                if (__state>0 && Live()) Pressure.Exit(__instance,__result);
                else if (Pressure.InVisit) Pressure.Reject();
            } catch { Pressure.Reject(); Fault(); }
#endif
        }
        static void BeforeManage(Manage __instance, out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Manage",__instance.__1__state,Nation(__instance.player),
                flags:__instance.prewarming?16:0); } catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Enter(CursorKind.Manage,__state,__instance.Pointer,
                __instance.__1__state,null); } catch { Fault(); }
#endif
        }
        static void AfterManage(Manage __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Leave(CursorKind.Manage,__state,__instance.Pointer,
                __instance.__1__state,__result); } catch { Fault(); }
#endif
        }
        static void BeforeRandom(Generate __instance, out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("GenerateDesigns",__instance.__1__state,Nation(__instance.player),
                __instance._tries_5__4,flags:__instance.prewarming?16:0); } catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Enter(CursorKind.GenerateDesigns,__state,__instance.Pointer,
                __instance.__1__state,__instance._shipType_5__3?.name); } catch { Fault(); }
#endif
        }
        static void AfterRandom(Generate __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Leave(CursorKind.GenerateDesigns,__state,__instance.Pointer,
                __instance.__1__state,__result,__instance._tries_5__4); } catch { Fault(); }
#endif
        }
        static void BeforeCreate(Create __instance, out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Create",__instance.__1__state,Nation(__instance.player),
                __instance._i_5__5,flags:__instance.useSmallAmountTries?4:0); } catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Enter(CursorKind.Create,__state,__instance.Pointer,
                __instance.__1__state,__instance.shipType?.name); } catch { Fault(); }
#endif
        }
        static void AfterCreate(Create __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Leave(CursorKind.Create,__state,__instance.Pointer,
                __instance.__1__state,__result,__instance._i_5__5); } catch { Fault(); }
#endif
        }
        static void BeforeShip(Design __instance, out int __state) {
            __state=0;
#if REFIT_PRESSURE
            try { if (Live() && Pressure.InVisit) Pressure.Generator(__instance); }
            catch { Pressure.Reject(); Fault(); }
#endif
            try { if (Live()) __state=Data.Enter("GenerateShip",__instance.__1__state,Nation(__instance.__4__this.player),
                __instance._tryN_5__5,__instance._triesTotal_5__4,
                (__instance.needWait?1:0)|(__instance.isSimpleRefit?2:0)|(__instance.useSmallAmountTries?4:0)); }
            catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Enter(CursorKind.GenerateShip,__state,__instance.Pointer,
                __instance.__1__state,__instance.__4__this._shipType_k__BackingField?.name); } catch { Fault(); }
#endif
        }
        static void AfterShip(Design __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
#if CONSTRUCTION_OBSERVER
            try { if (__state>0) Construction.Leave(CursorKind.GenerateShip,__state,__instance.Pointer,
                __instance.__1__state,__result,__instance._tryN_5__5,__instance._triesTotal_5__4); }
            catch { Fault(); }
#endif
#if REFIT_PRESSURE
            try { if (__state>0 && Pressure.InVisit) Pressure.Generated(__instance,__result); }
            catch { Pressure.Reject(); Fault(); }
#endif
        }
        static void BeforeParts(Parts __instance, out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Parts",__instance.__1__state,Nation(__instance.__4__this.player),
                flags:(__instance.needWait?1:0)|(__instance.isSimpleRefit?2:0)); } catch { Fault(); }
#if PLACEMENT
            try { if (__state>0 && PlacementHooks.Watch!=null)
                PlacementHooks.Watch.Begin(__state,__instance._n_5__15,__instance._randPartsWaitCounter_5__8,
                    __instance._desiredAmount_5__10); } catch { Fault(); }
#endif
        }
        static void AfterParts(Parts __instance, int __state, bool __result) {
#if PLACEMENT
            try { if (__state>0 && PlacementHooks.Watch!=null) {
                PlacementHooks.Watch.End(__state,__instance._n_5__15,__instance._randPartsWaitCounter_5__8,
                    __instance._desiredAmount_5__10);
                if(PlacementHooks.Watch.Failed) Fault();
            } } catch { Fault(); }
#endif
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
        }
        static void BeforeMove(Move __instance,out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Move",__instance.__1__state,Nation(__instance.player)); } catch { Fault(); }
        }
        static void AfterMove(Move __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
        }
        static void BeforeTasks(Tasks __instance, out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Tasks",__instance.__1__state); } catch { Fault(); }
        }
        static void AfterTasks(Tasks __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
        }
        static void BeforeBattle(Battle __instance,out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Battle",__instance.__1__state); } catch { Fault(); }
        }
        static void AfterBattle(Battle __instance,int __state,bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
        }
        static void BeforeMesh(Mesh __instance, out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Navmesh",__instance.__1__state,Id(__instance.playerData?.name)); }
            catch { Fault(); }
        }
        static void AfterMesh(Mesh __instance, int __state, bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0,__instance.__1__state); } catch { Fault(); }
        }
        static int Begin(string name) {
#if FINANCE_OBSERVER
            // Only in the finance split, the three reference markers carry
            // the number of finance samples already completed at entry.
            try { return Live()?Data.Enter(name,flags:name=="Cache" ? Finance.Position : 0):0; }
            catch { Fault(); return 0; }
#else
            try { return Live()?Data.Enter(name):0; } catch { Fault(); return 0; }
#endif
        }
        static int BeginPlayer(string name,Player p) {
#if FINANCE_OBSERVER
            try {
                if (!Live()) return 0;
                int marker=name=="Advance" || name=="CheckTech" ? Finance.Position : 0;
                return Data.Enter(name,nation:Nation(p),flags:marker);
            } catch { Fault(); return 0; }
#else
            try { return Live()?Data.Enter(name,nation:Nation(p)):0; } catch { Fault(); return 0; }
#endif
        }
        static void Leave(int __state) {
            try { if (__state>0) Data.Leave(__state); } catch { Fault(); }
        }
        static void Save(out int __state) => __state=Begin("Save");
        static void Advance(Player __0,out int __state) => __state=BeginPlayer("Advance",__0);
        static void Build(Player __0,out int __state) => __state=BeginPlayer("Build",__0);
#if CONSTRUCTION_OBSERVER
        static void DeleteDesigns(Player __0,out int __state) => __state=BeginPlayer("DeleteDesigns",__0);
        static void BuildSubs(Player __0,out int __state) => __state=BeginPlayer("BuildSubs",__0);
        static void Shared(Player __0,out int __state) => __state=BeginPlayer("Shared",__0);
        static void SharedResult(int __state,bool __result) {
            try { if (__state>0) Data.Leave(__state,__result?1:0); } catch { Fault(); }
        }
#endif
        static void Predefined(Player __0,out int __state) => __state=BeginPlayer("Predefined",__0);
        static void UpdateCost(out int __state) => __state=Begin("UpdateCost");
        static void CheckTech(Player __0,out int __state) => __state=BeginPlayer("CheckTech",__0);
        static void Income(Player __instance,out int __state) => __state=BeginPlayer("Income",__instance);
        static void Expenses(Player __instance,out int __state) => __state=BeginPlayer("Expenses",__instance);
        static void Budget(Player __instance,out int __state) => __state=BeginPlayer("Budget",__instance);
        static void Cache(out int __state) => __state=Begin("Cache");
        static void Scan(out int __state) => __state=Begin("Scan");
        static void Model(bool __0,out int __state) {
            __state=0;
            try { if (Live()) __state=Data.Enter("Model",flags:__0?1:0); } catch { Fault(); }
        }
        static void Clone(out int __state) => __state=Begin("Clone");
#if REFIT_PRESSURE
        static void StartRefit(Il2CppSystem.Collections.Generic.List<Ship> __0,Ship __1,out int __state) {
            __state=0;
            try {
                if (!Live()) return;
                Pressure.Book(__0,__1);
                __state=Begin("StartRefit");
            } catch { Pressure.Reject(); Fault(); }
        }
        static void Booked(int __state) {
            Leave(__state);
            try { if (__state>0) Pressure.Booked(); } catch { Pressure.Reject(); Fault(); }
        }
#else
        static void StartRefit(out int __state) => __state=Begin("StartRefit");
#endif
        static void Reduce(out int __state) => __state=Begin("Reduce");
        static void Tonnage(out int __state) => __state=Begin("Tonnage");
        static void Hull(out int __state) => __state=Begin("Hull");
        static void Stats(out int __state) => __state=Begin("Stats");
        static void SumWeight(out int __state) => __state=Begin("SumWeight");
        static void Weight(out int __state) => __state=Begin("Weight");

        internal static void Attach(HarmonyLib.Harmony h, string mode) {
            var plan=new HookPlan();
            Configure(h,mode,plan);
            plan.Install();
        }
        static void Configure(HarmonyLib.Harmony h,string mode,HookPlan plan) {
            const BindingFlags Public=BindingFlags.DeclaredOnly|BindingFlags.Instance|BindingFlags.Public;
            const BindingFlags Private=BindingFlags.Static|BindingFlags.NonPublic;
            void Hook(Type t, string name, string before, string after="Leave") {
#if REFIT_PRESSURE
                if (before==nameof(StartRefit)) after=nameof(Booked);
                else if (!Pressure.Trace && before!=nameof(BeforeTurn) && before!=nameof(BeforeRefit) &&
                         before!=nameof(BeforeShip)) return;
#endif
                MethodInfo m=t.GetMethods(Public).Single(x=>x.Name==name);
                if (m.IsGenericMethod || t.Assembly.GetName().Name!="Assembly-CSharp" ||
                    (name=="MoveNext" && (m.ReturnType!=typeof(bool) || m.GetParameters().Length!=0)))
                    throw new MissingMethodException();
#if CONSTRUCTION_OBSERVER
                if (name=="DeleteOldDesigns" || name=="BuildNewSubmarines" || name=="TryTakeSharedDesign") {
                    var signature=name=="DeleteOldDesigns" ? new[]{typeof(Player)} :
                        name=="BuildNewSubmarines" ? new[]{typeof(Player),typeof(float)} :
                        new[]{typeof(Player),typeof(ShipType),typeof(bool)};
                    var result=name=="TryTakeSharedDesign" ? typeof(bool) : typeof(void);
                    if (t!=typeof(CC) || m.ReturnType!=result ||
                        !m.GetParameters().Select(p=>p.ParameterType).SequenceEqual(signature))
                        throw new MissingMethodException("Unexpected construction target");
                }
#endif
                var entry=new HarmonyMethod(typeof(ProbeHooks).GetMethod(before,Private));
                var exit=new HarmonyMethod(typeof(ProbeHooks).GetMethod(after,Private));
                plan.Add(m,()=>h.Patch(m,prefix:entry,postfix:exit));
            }
            void Step(Type t,string id) => Hook(t,"MoveNext","Before"+id,"After"+id);
            void Observe(Type t,string name,string before,string after=null) {
                // The native Ui.NextTurn entry is private. Some interop builds
                // expose it as public, so accept either visibility exactly once.
                var m=t.GetMethods(Public|BindingFlags.NonPublic).Single(x=>x.Name==name);
                if (m.IsGenericMethod || t.Assembly.GetName().Name!="Assembly-CSharp" ||
                    m.GetParameters().Length!=(t==typeof(BasePopupWindow)?0:1) ||
                    (t==typeof(Ui) && m.GetParameters()[0].ParameterType!=typeof(bool)))
                    throw new MissingMethodException();
                var entry=new HarmonyMethod(typeof(ProbeHooks).GetMethod(before,Private));
                var exit=after==null ? null : new HarmonyMethod(typeof(ProbeHooks).GetMethod(after,Private));
                plan.Add(m,()=>h.Patch(m,prefix:entry,postfix:exit));
            }
            // Idle still enforces the same pre-dispatch checks, with no MoveNext timing hooks.
            Observe(typeof(Ui),"NextTurn",nameof(Request),nameof(Returned));
            Observe(typeof(BasePopupWindow),"Show",nameof(Popup));
            Observe(typeof(CC),"NextTurn",nameof(Dispatch));
            if (mode=="idle") return;
            Step(typeof(Next),"Turn");
#if FINANCE_OBSERVER
            if (mode!="notice" || Finance==null) throw new InvalidOperationException("Finance mode");
            AttachFinance(h,plan);
#endif
            if (mode=="edges") return;
            Step(typeof(Refit),"Refit");
            Step(typeof(Manage),"Manage");
            Step(typeof(Generate),"Random");
            Step(typeof(Create),"Create");
            Step(typeof(Design),"Ship");
            Step(typeof(Parts),"Parts");
            Step(typeof(Move),"Move");
            Step(typeof(Tasks),"Tasks");
            Step(typeof(Battle),"Battle");
            Step(typeof(Mesh),"Mesh");
            if (mode=="notice") AttachNotice(h,plan);
            else Hook(typeof(GameManager),"SaveInternal",nameof(Save));
            Hook(typeof(CC),"AdvanceShips",nameof(Advance));
            Hook(typeof(CC),"BuildNewShips",nameof(Build));
#if CONSTRUCTION_OBSERVER
            Hook(typeof(CC),"DeleteOldDesigns",nameof(DeleteDesigns));
            Hook(typeof(CC),"BuildNewSubmarines",nameof(BuildSubs));
            Hook(typeof(CC),"TryTakeSharedDesign",nameof(Shared),nameof(SharedResult));
#endif
            Hook(typeof(CC),"GetPredefinedDesign",nameof(Predefined));
            Hook(typeof(CC),"UpdateAllShipsWeightCost",nameof(UpdateCost));
            Hook(typeof(CC),"UpdatePlayerTech",nameof(CheckTech));
            Hook(typeof(CC),"RecalcMapCache",nameof(Cache));
            Hook(typeof(PlayerController),"CloneShipRaw",nameof(Clone));
            Hook(typeof(PlayerController),"RefitShipsStart",nameof(StartRefit));
            Hook(typeof(Ship),"LoadUnloadModel",nameof(Model));
            // Hull adjustment includes an interop nullable argument. Leave
            // the original call untouched and account for it inside its parent.
            Hook(typeof(Ship),"ReduceWeightByReducingCharacteristics",nameof(Reduce));
            Hook(typeof(Ship),"AddedAdditionalTonnageUsage",nameof(Tonnage));
#if HULL_OBSERVER
            AttachHull(h,plan,mode);
#endif
            if (mode!="detail") return;
            Hook(typeof(Player),"Income",nameof(Income));
            Hook(typeof(Player),"Expenses",nameof(Expenses));
            Hook(typeof(Player),"Budget",nameof(Budget));
            Hook(typeof(CC),"VesselsInAreaOfPlayer",nameof(Scan));
            Hook(typeof(Ship),"UpdateHullStats",nameof(Hull));
            Hook(typeof(Ship),"CStats",nameof(Stats));
            Hook(typeof(Ship),"CWeight",nameof(SumWeight));
            Hook(typeof(Ship),"Weight",nameof(Weight));
        }
    }
}
