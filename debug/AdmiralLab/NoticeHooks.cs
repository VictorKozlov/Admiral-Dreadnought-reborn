// PERF-10. Dedicated timer-only run. Prove the call order using the original
// code paths. A rejected callback must never change the result of a game call.
using System;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using Il2Cpp;
using UnityEngine;
using CC=Il2Cpp.CampaignController;
using Mark=AdmiralLab.TerminalNotice.Mark;

namespace AdmiralLab
{
    internal static partial class ProbeHooks
    {
        internal static TerminalNotice Notice;
        internal static string TerminalReport;
        static int currentRoot,rootState;
        static IntPtr expectedUi,expectedProgress;
        internal static bool ExpectedProgress(BasePopupWindow box) =>
            expectedProgress!=IntPtr.Zero && box!=null && box.Pointer==expectedProgress;
        internal static void ArmNotice(CC owner,IntPtr ui) {
            Notice=new TerminalNotice(owner.Pointer);
            expectedUi=ui;
            var progress=G.ui.NextTurnWindow;
            expectedProgress=progress==null ? IntPtr.Zero : progress.Pointer;
            if (expectedUi==IntPtr.Zero || G.ui.Pointer!=expectedUi || expectedProgress==IntPtr.Zero)
                RefuseNotice();
            TerminalReport=null;
            currentRoot=0;
            rootState=-1;
        }

        // The construction clock closes before the first safe update. A new
        // window in that gap censors the map observation on that update.
#if CONSTRUCTION_OBSERVER
        static bool Watching() => Notice!=null && Data!=null && Data.Active && Gate!=null &&
            Gate.Started && !TurnEnded;
        static bool AfterTimer() => Notice!=null && Data!=null && Data.Active && Gate!=null &&
            Gate.Started && TurnEnded;
#else
        // Include the short tail until the first update that copies the save.
        static bool Watching() => Notice!=null && Data!=null && Data.Active && Gate!=null && Gate.Started;
#endif
        static void RefuseNotice() {
            Notice?.Reject();
            Gate?.Reject();
        }
        static void EnterRoot(int id,int state) {
            if (id<=0 || currentRoot!=0 || Notice.Open || Notice.Finished) RefuseNotice();
            currentRoot=id;
            rootState=state;
        }
        static void Stamp(Mark mark,bool valid,IntPtr window=default) {
            if (!Data.OnOwner() || !valid || G.ui==null || G.ui.Pointer!=expectedUi ||
                !ExpectedProgress(G.ui.NextTurnWindow) ||
                CC.Instance==null || Data.Top!=currentRoot || Data.Depth!=1 ||
                !Notice.Observe(mark,currentRoot,rootState,CC.Instance.Pointer,Time.frameCount,
                                Data.Ticks,true,window)) RefuseNotice();
        }
        static bool ProgressOnly() {
            var active=BasePopupWindow.AllActivePopup;
            var messages=MessageBoxUI.Messages;
            return active!=null && active.Count==1 && ExpectedProgress(active[0]) &&
                messages!=null && messages.Count==0 && !MessageBoxUI.IsAnyActive();
        }
        static bool VisibleNotice(bool progress) {
            var active=BasePopupWindow.AllActivePopup;
#if CONSTRUCTION_OBSERVER || OFFLINE_TERMINAL
            if (Notice.Popup==IntPtr.Zero)
                return progress ? ProgressOnly() : active!=null && active.Count==0 &&
                    MessageBoxUI.Messages!=null && MessageBoxUI.Messages.Count==0 && !MessageBoxUI.IsAnyActive();
#endif
            if (!ExpectedProgress(G.ui.NextTurnWindow) || Notice.Popup==IntPtr.Zero ||
                Notice.Popup==expectedProgress || active==null || active.Count!=(progress?2:1) ||
                !MessageBoxUI.IsAnyActive() ||
                MessageBoxUI.Messages==null || MessageBoxUI.Messages.Count!=0) return false;
            int found=0,other=0;
            for (int i=0;i<active.Count;i++) {
                if (active[i]==null) return false;
                if (active[i].Pointer==Notice.Popup) found++;
                else if (ExpectedProgress(active[i])) other++;
                else return false;
            }
            return found==1 && other==(progress?1:0);
        }
        static void EndRoot(int id,CC c,bool yielded,int next) {
            try {
                if (id!=currentRoot || !Gate.Owns(c.Pointer)) { RefuseNotice(); return; }
                if (yielded) {
                    if (Notice.Open || Notice.Finished) RefuseNotice();
                    return;
                }
                var report=c.turnInfo?.ToString();
                StudyRun.CheckTimer(report,(int)c.totalTurnTime);
#if CONSTRUCTION_OBSERVER
                Stamp(Mark.Timer,next==-1 && c.CurrentDate.turn==4 && !GameManager.Instance.savePending &&
#else
                Stamp(Mark.Timer,next==-1 && c.CurrentDate.turn==1 && !GameManager.Instance.savePending &&
#endif
                    VisibleNotice(false));
                if (Notice.Finished) TerminalReport=report;
            } catch { RefuseNotice(); }
            finally { currentRoot=0; rootState=-1; }
        }
#if CONSTRUCTION_OBSERVER
        internal static bool CheckNotice(CC c) =>
            AfterTimer() && Notice.Finished && Gate.Owns(c.Pointer) && G.ui.Pointer==expectedUi &&
            currentRoot==0 && Data.Top==0 && Data.Depth==0 && c.CurrentDate.turn==4 &&
            !GameManager.Instance.savePending && TerminalReport==c.turnInfo?.ToString();
        internal static bool QuietMap() => Notice.Quiet && VisibleNotice(false);
#else
        internal static bool CheckNotice(CC c) =>
            Watching() && Notice.Finished && Gate.Owns(c.Pointer) && G.ui.Pointer==expectedUi &&
            currentRoot==0 && TurnEnded && Data.Top==0 && Data.Depth==0 && c.CurrentDate.turn==1 &&
            !GameManager.Instance.savePending && TerminalReport==c.turnInfo?.ToString() && VisibleNotice(false);
#endif

        static void BeforeOil(CC __instance) {
            if (!Watching()) return;
            try { Stamp(Mark.Oil,Gate.Owns(__instance.Pointer) && ProgressOnly()); }
            catch { RefuseNotice(); }
        }
        static void AfterOil(CC __instance) {
            if (!Watching()) return;
            try { Stamp(Mark.OilDone,Gate.Owns(__instance.Pointer) && VisibleNotice(true)); }
            catch { RefuseNotice(); }
        }
        static void PostMessage() {
            if (!Watching()) return;
            try { Stamp(Mark.Post,ProgressOnly()); }
            catch { RefuseNotice(); }
        }
        static void PostedMessage() {
            if (!Watching()) return;
            try { Stamp(Mark.Posted,VisibleNotice(true)); }
            catch { RefuseNotice(); }
        }
        static void BeginMessage(MessageBoxUI.MessageBoxQueue __0) {
            if (!Watching()) return;
            try {
                // Check the actual queued object. No localized text or opaque addresses are recorded.
                Stamp(Mark.Message,__0!=null && __0.Backround && !string.IsNullOrEmpty(__0.Ok) &&
                    string.IsNullOrEmpty(__0.Cancel) && __0.OnConfirm==null && __0.OnCancel==null &&
                    __0.OnShow==null && __0.OnSliderValueChanged==null && __0.canBeClosed &&
                    !__0.SkipUiRefresh && !__0.showShipToolTip && __0.ship==null);
            } catch { RefuseNotice(); }
        }
        static void SetMessage(MessageBoxUI __instance,Il2CppSystem.Action __7,Il2CppSystem.Action __8,
                               Il2CppSystem.Action<MessageBoxUI> __9,Il2CppSystem.Action<MessageBoxUI,float> __10) {
            if (!Watching()) return;
            try { Stamp(Mark.Set,__7==null && __8==null && __9==null && __10==null &&
                    !ExpectedProgress(__instance),__instance.Pointer); }
            catch { RefuseNotice(); }
        }
        static void NoticePopup(BasePopupWindow box) {
            try { Stamp(Mark.Popup,box!=null,box.Pointer); }
            catch { RefuseNotice(); }
        }
        static void MessageShown(MessageBoxUI __result) {
            if (!Watching()) return;
            try { Stamp(Mark.Shown,VisibleNotice(true),__result.Pointer); }
            catch { RefuseNotice(); }
        }
        // Ui.OnNewTurn hides the progress window. The iterator repeats the
        // call after SaveInternal returns. Neither call may dismiss the report.
        static void BeforeUi(Ui __instance) {
            if (!Watching()) return;
            try { Stamp(Mark.UiNewTurn,__instance.Pointer==expectedUi && VisibleNotice(true)); }
            catch { RefuseNotice(); }
        }
        static void AfterUi(Ui __instance) {
            if (!Watching()) return;
            try { Stamp(Mark.UiDone,__instance.Pointer==expectedUi && VisibleNotice(false)); }
            catch { RefuseNotice(); }
        }
        static void NoticeHide(BasePopupWindow __instance) {
            if (!Watching()) return;
            try {
                bool first=Notice.Next==nameof(Mark.HideInUi);
                Stamp(first ? Mark.HideInUi : Mark.HideProgress,
                      ExpectedProgress(__instance) && VisibleNotice(first));
            } catch { RefuseNotice(); }
        }
        static void NoticeHidden(BasePopupWindow __instance) {
            if (!Watching()) return;
            try { Stamp(Notice.Next==nameof(Mark.HiddenInUi) ? Mark.HiddenInUi : Mark.HiddenAgain,
                      ExpectedProgress(__instance) && VisibleNotice(false)); }
            catch { RefuseNotice(); }
        }
        static void BeforeNewTurn(CC __instance) {
            if (!Watching()) return;
            try { Stamp(Mark.NewTurn,Gate.Owns(__instance.Pointer) && VisibleNotice(true)); }
            catch { RefuseNotice(); }
        }
        static void AfterNewTurn(CC __instance) {
            if (!Watching()) return;
            try { Stamp(Mark.NewTurnDone,Gate.Owns(__instance.Pointer) && VisibleNotice(false)); }
            catch { RefuseNotice(); }
        }
        static void BeforeNoticeSave(GameManager __instance,bool __0,bool __1,out int __state) {
            __state=0;
#if CONSTRUCTION_OBSERVER
            if (AfterTimer()) { RefuseNotice(); return; }
#endif
            if (!Watching()) return;
            try {
                Stamp(Mark.Save,__instance.Pointer==GameManager.Instance.Pointer && __0 && !__1 &&
                    VisibleNotice(false));
                if (Live()) __state=Data.Enter("Save");
#if FINANCE_OBSERVER
                if (__state>0) Finance.OpenSave();
#endif
            } catch { RefuseNotice(); }
        }
        static void AfterNoticeSave(GameManager __instance,int __state) {
            if (__state<=0) return;
            try {
#if FINANCE_OBSERVER
                Finance.CloseSave();
#endif
                Data.Leave(__state);
                if (Watching()) Stamp(Mark.Saved,__instance.Pointer==GameManager.Instance.Pointer &&
                    !__instance.savePending && VisibleNotice(false));
            } catch { RefuseNotice(); }
        }
#if CONSTRUCTION_OBSERVER
        static void UnexpectedResponse() { if (Watching() || AfterTimer()) RefuseNotice(); }
#else
        static void UnexpectedResponse() { if (Watching()) RefuseNotice(); }
#endif
        static void AttachNotice(HarmonyLib.Harmony h,HookPlan plan) {
            void Target(Type type,string name,int args,bool isStatic,string start,string end=null) {
                var flags=BindingFlags.DeclaredOnly|BindingFlags.Public|BindingFlags.NonPublic|
                    (isStatic ? BindingFlags.Static : BindingFlags.Instance);
                var method=type.GetMethods(flags).Single(m=>m.Name==name);
                if (method.IsGenericMethod || type.Assembly.GetName().Name!="Assembly-CSharp" ||
                    method.GetParameters().Length!=args) throw new MissingMethodException();
                HarmonyMethod Handler(string tag) => tag==null ? null : new HarmonyMethod(
                    typeof(ProbeHooks).GetMethod(tag,BindingFlags.Static|BindingFlags.NonPublic));
                var entry=Handler(start);
                var exit=Handler(end);
                plan.Add(method,()=>h.Patch(method,prefix:entry,postfix:exit));
            }
            Target(typeof(CC),"CheckProvincesOnOil",0,false,nameof(BeforeOil),nameof(AfterOil));
            Target(typeof(MessageBoxUI),"Show",15,true,nameof(PostMessage),nameof(PostedMessage));
            Target(typeof(MessageBoxUI),"ShowMessage",1,true,nameof(BeginMessage),nameof(MessageShown));
            Target(typeof(MessageBoxUI),"Set",16,false,nameof(SetMessage));
            Target(typeof(MessageBoxUI),"OnBeforeHide",0,false,nameof(UnexpectedResponse));
            Target(typeof(BasePopupWindow),"Hide",0,false,nameof(NoticeHide),nameof(NoticeHidden));
            Target(typeof(Ui),"OnNewTurn",0,false,nameof(BeforeUi),nameof(AfterUi));
            Target(typeof(CC),"OnNewTurn",0,false,nameof(BeforeNewTurn),nameof(AfterNewTurn));
            Target(typeof(GameManager),"SaveInternal",2,false,nameof(BeforeNoticeSave),nameof(AfterNoticeSave));
        }
    }
}
