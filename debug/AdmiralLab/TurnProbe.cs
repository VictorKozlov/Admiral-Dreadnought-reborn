using System;
using System.IO;
using MelonLoader;
using Il2Cpp;
using UnityEngine;
using CC = Il2Cpp.CampaignController;
using DebugClock = System.Diagnostics.Stopwatch;
using Signal = AdmiralLab.ManualStart.Signal;
using Window = AdmiralLab.ManualStart.Window;

[assembly: MelonInfo(typeof(AdmiralLab.TurnProbe), "Admiral turn probe", AdmiralLab.StudyRun.Version, "Admiral lab")]
[assembly: MelonGame("Game Labs", AdmiralLab.PassagePolicy.Product)]

namespace AdmiralLab
{
    public sealed class TurnProbe : MelonMod
    {
        StudyRun plan;
        readonly DebugClock watch=DebugClock.StartNew();
        int month;
        string output;
        bool active, stopped, seenRunning;
        long armedAt;
        IntPtr uiHandle;
#if TRANSPORT_PILOT
        readonly TransportPilot pilot=new TransportPilot();
#endif
        public override void OnInitializeMelon() {
            try {
                plan=StudyRun.Prepare(Path.GetDirectoryName(Environment.ProcessPath),
                                      Application.persistentDataPath,Application.productName);
                if (plan==null) return;
                month=plan.FromTurn;
#if REFIT_PRESSURE
                ProbeHooks.Pressure=plan.Pressure;
#elif FINANCE_OBSERVER
                ProbeHooks.Finance=plan.Finance;
#elif CONSTRUCTION_OBSERVER
                ProbeHooks.Construction=plan.Construction;
#endif
                ProbeHooks.Attach(HarmonyInstance,plan.Mode);
#if TRANSPORT_PILOT
                LoggerInstance.Msg("Bounded observer ready "+plan.Key+" "+plan.Mode+" pilot");
#else
                LoggerInstance.Msg("Bounded observer ready "+plan.Key+" "+plan.Mode+" manual");
#endif
            } catch (Exception e) { Stop("initialization",e); }
        }
        void Stop(string reason,Exception error=null) {
            if (stopped) return;
            stopped=true;
#if FINANCE_OBSERVER
            if (plan?.Finance?.Failed==true) {
                try { LoggerInstance.Msg(plan.Finance.Failure()); }
                catch { LoggerInstance.Warning("Unavailable finance guard"); }
            }
#endif
#if REFIT_PRESSURE
            plan?.Pressure.Stop();
#endif
#if REFIT_PRESSURE || CONSTRUCTION_OBSERVER
            // Preserve the partial ledger outside the hook. The unknown end
            // boundary (-1) and complete=false cannot pass month admission.
            var partial=ProbeHooks.Data;
            if (plan!=null && active && output!=null && partial!=null && partial.Active &&
                !partial.Ended && partial.OnOwner()) {
                try { partial.Finish(output,plan.Mode,StudyRun.Slot,plan.Year,month,-1,false); }
                catch { LoggerInstance.Warning("Incomplete diagnostic rows"); }
            }
#endif
            if (ProbeHooks.Data!=null) ProbeHooks.Data.Active=false;
            var rejection=ProbeHooks.Gate?.LastObservation;
            if (plan!=null && ProbeHooks.Notice!=null) plan.NoticeSteps=ProbeHooks.Notice.Reached;
            ProbeHooks.Gate=null;
            ProbeHooks.ObserveStart=null;
            ProbeHooks.Notice=null;
            var note=reason+(error==null?"":" "+error.GetType().Name);
            LoggerInstance.Msg("Observer stop "+note);
            if (plan==null) return;
            try { plan.Close(note,rejection); }
            catch { LoggerInstance.Warning("Incomplete stop receipt"); }
        }
        static StudyRun.Reading Read(CC controller) {
            if (!GameManager.IsCampaign || !GameManager.IsWorld || GameManager.IsBattle ||
                controller==null || controller.IsFinished || controller.CampaignCompleted || G.ui==null)
                throw new InvalidDataException("Unexpected campaign");
            var p=G.ui.GetPlayer();
            if (p==null || p.data==null || p.events==null)
                throw new InvalidDataException("Missing player or event queue");
            return new StudyRun.Reading {
                Controller=controller.Pointer,Player=p.Pointer,Index=GameManager.Instance.currentCampaignSlotIndex,
                Year=controller.StartYear,Turn=controller.CurrentDate.turn,Difficulty=(int)controller.Difficulty,
                Designs=(int)controller.designsUsage,Shared=(int)controller.SharedDesignsUsage,
                Historical=controller.UseHistoricalAi,Human=p.isMain && p.isMajor && !p.isAi && !p.isDisabled,
                Nation=p.data.name,Events=p.events.Count,Cash=p.cash,Tech=p.techBudget,
                Training=p.trainingBudget,Transport=p.transportCapacityBudget,Capacity=p.transportCapacity,
                Funding=p.conscriptionPencentArmyBudget
            };
        }
        static Window CurrentWindow() {
            if (MessageBoxUI.IsAnyActive()) return Window.Other;
            var windows=BasePopupWindow.AllActivePopup;
            if (windows==null) return Window.Other;
            if (windows.Count==0) return Window.None;
            var progress=G.ui.NextTurnWindow;
            return windows.Count==1 && windows[0]!=null && progress!=null &&
                windows[0].Pointer==progress.Pointer ? Window.Progress : Window.Other;
        }
        bool CanStart() => G.ui!=null && G.ui.Pointer==uiHandle &&
            !GameManager.IsLoadingAny && !GameManager.IsLoadingScreenActive &&
            !GameManager.Instance.savePending && G.ui.CanProcessNextTurn();

        // No file operations, logging or game writes inside the admission hooks.
        // The position is sampled after the manual load. This cannot attest to
        // hidden in-memory state or changes between samples that bypass all hooks.
        void ObserveStart(Signal signal,object source,bool ambiguous) {
            var gate=ProbeHooks.Gate;
            if (gate.Started && signal==Signal.Popup) {
                var progress=G.ui.NextTurnWindow;
                bool own=progress!=null && source is BasePopupWindow popup && popup.Pointer==progress.Pointer;
                gate.Observe(signal,G.ui.nextTurnDelayed,own?Window.Progress:Window.Other,own);
                return;
            }
            if (ambiguous || !CanStart()) {
                gate.Observe(signal,G.ui==null?-1:G.ui.nextTurnDelayed,CurrentWindow(),false);
                gate.Reject();
                return;
            }
            var c=CC.Instance;
            var window=CurrentWindow();
            bool recognized;
            if (signal==Signal.Popup) {
                var progress=G.ui.NextTurnWindow;
                recognized=window==Window.None && progress!=null &&
                    (plan.Mode!="notice" || ProbeHooks.ExpectedProgress(progress)) &&
                    source is BasePopupWindow popup && popup.Pointer==progress.Pointer;
                window=recognized?Window.Progress:Window.Other;
            } else if (signal==Signal.Request || signal==Signal.Returned) {
                recognized=source is Ui ui && ui.Pointer==uiHandle;
            } else {
                recognized=source is CC owner && gate.Owns(owner.Pointer);
            }
            gate.Observe(signal,G.ui.nextTurnDelayed,window,
                recognized && plan.SameState(Read(c)),G.ui.nextTurnCoroutine!=null);
        }
        // The game owns loading, its work-complete callback, prompts and turn dispatch.
        void Arm(CC controller) {
            output=plan.BeginMonth(Read(controller));
            if (output==null) { Stop("pending decisions"); return; }
#if REFIT_PRESSURE
            plan.Pressure.Arm(controller);
#elif FINANCE_OBSERVER
            plan.Finance.Arm(controller);
#endif
            ProbeHooks.TurnEnded=false;
            ProbeHooks.Data=new FrameLedger(plan.Mode=="detail"?200000:48000,()=>Time.frameCount);
            uiHandle=G.ui.Pointer;
            ProbeHooks.ObserveStart=ObserveStart;
            ProbeHooks.Gate=new ManualStart(plan.Mode=="idle",controller.Pointer);
            if (plan.Mode=="notice") ProbeHooks.ArmNotice(controller,uiHandle);
            active=true;
            seenRunning=false;
            LoggerInstance.Msg("Monitoring private turn "+month);
            armedAt=watch.ElapsedMilliseconds;
        }
        void Capture(CC c) {
            int to=c.CurrentDate.turn;
#if REFIT_PRESSURE
            plan.Pressure.Finish(c);
#elif FINANCE_OBSERVER
            plan.Finance.Finish(c);
#endif
            if (plan.Mode=="notice") {
                if (!ProbeHooks.CheckNotice(c)) { Stop("unresolved popup"); return; }
#if CONSTRUCTION_OBSERVER
                // An oil notice or a later prompt censors this optional endpoint.
                // Never poll for a player response or count time beyond this update.
                bool ready=ProbeHooks.QuietMap() && G.ui.nextTurnCoroutine==null &&
                    G.ui.nextTurnDelayed==-1 && Read(c).Events==0 && CanStart();
                plan.Construction.Finish(Time.frameCount,ProbeHooks.Data.Ticks,ready);
#endif
                plan.RecordNotice(ProbeHooks.Notice,(int)c.totalTurnTime);
            }
            bool complete=ProbeHooks.Data.Finish(output,plan.Mode,StudyRun.Slot,plan.Year,month,to,
                !GameManager.Instance.savePending,()=>plan.SaveArrival(Read(c),
                    c.turnInfo==null?"":c.turnInfo.ToString(),(int)c.totalTurnTime));
            active=false;
            ProbeHooks.Gate=null;
            ProbeHooks.ObserveStart=null;
            if (!complete) { Stop("incomplete month"); return; }
            plan.CommitMonth();
            month=to;
            LoggerInstance.Msg("Captured turn "+month+" slices "+ProbeHooks.Data.Count);
            if (plan.Pending) Stop("pending decisions");
            else if (plan.Completed>=plan.Length) Stop("limit");
        }
        public override void OnUpdate() {
            if (stopped || plan==null) return;
            try {
                if (!active) {
#if TRANSPORT_PILOT
                    if (watch.ElapsedMilliseconds>240000) { Stop("pilot opening timeout"); return; }
                    if (!pilot.AtOpening(plan)) return;
#else
                    if (watch.ElapsedMilliseconds>3600000) { Stop("session timeout"); return; }
#endif
                    if (!GameManager.IsWorld || GameManager.IsLoadingAny || !GameManager.IsCampaign ||
                        GameManager.IsBattle || G.ui==null) {
                        if (plan.Completed!=0) Stop("world left");
                        return;
                    }
                    if (GameManager.IsLoadingScreenActive || GameManager.Instance.savePending) return;
                    if (G.ui.nextTurnCoroutine!=null || G.ui.nextTurnDelayed!=-1) {
                        Stop("ambiguous start"); return;
                    }
                    if (Read(CC.Instance).Events!=0) { Stop("pending decisions"); return; }
                    if (CurrentWindow()!=Window.None || !G.ui.CanProcessNextTurn()) {
                        Stop("unresolved popup"); return;
                    }
                    Arm(CC.Instance);
                    return;
                }
                if (watch.ElapsedMilliseconds-armedAt>1200000) { Stop("observation timeout"); return; }
                if (!GameManager.IsWorld || !GameManager.IsCampaign || GameManager.IsLoadingAny ||
                    GameManager.IsBattle || G.ui==null ||
                    GameManager.Instance.currentCampaignSlotIndex!=StudyRun.Slot) { Stop("world left"); return; }
                var c=CC.Instance;
                var gate=ProbeHooks.Gate;
#if FINANCE_OBSERVER
                if (plan.Finance.Failed) { Stop("incomplete month"); return; }
#endif
#if REFIT_PRESSURE
                if (plan.Pressure.Failed || (ProbeHooks.Data!=null &&
                    (ProbeHooks.Data.Errors!=0 || ProbeHooks.Data.Dropped!=0 || ProbeHooks.Data.OffThread!=0))) {
                    Stop("incomplete month"); return;
                }
#endif
#if CONSTRUCTION_OBSERVER
                if (plan.Construction.Failed || ProbeHooks.Data==null || ProbeHooks.Data.Errors!=0 ||
                    ProbeHooks.Data.Dropped!=0 || ProbeHooks.Data.OffThread!=0) {
                    Stop("incomplete month"); return;
                }
#endif
                if (ProbeHooks.Notice!=null && (ProbeHooks.Notice.Failed || ProbeHooks.Notice.Open)) {
                    Stop("unresolved popup"); return;
                }
                if (gate==null || c==null || !gate.Owns(c.Pointer) || G.ui.Pointer!=uiHandle) {
                    Stop(plan.Pending?"pending decisions":"ambiguous start"); return;
                }
                bool running=G.ui.nextTurnCoroutine!=null;
                if (!gate.Started) {
#if TRANSPORT_PILOT
                    if (pilot.WaitingToDispatch) {
                        pilot.Dispatch(!running && G.ui.nextTurnDelayed==-1 &&
                            CurrentWindow()==Window.None && CanStart() && plan.StillReady(Read(c),true));
                        LoggerInstance.Msg("Dispatched registered transport pilot");
                        return;
                    }
#endif
                    try {
                        int delay=G.ui.nextTurnDelayed;
                        bool verify=gate.NeedsProof && delay==0;
                        bool eligible=CanStart() && plan.StillReady(Read(c),verify);
                        gate.Observe(Signal.Poll,delay,CurrentWindow(),eligible,running,verify && eligible);
                        // Exclude the human wait and source re-hash from the I/O counters.
                        if (verify && !gate.Failed) ProbeHooks.Data.Begin();
                    } catch { gate.Reject(); }
                    if (gate.Failed) Stop(plan.Pending?"pending decisions":"ambiguous start");
                    return;
                }
                seenRunning|=running;
                bool end=plan.Mode=="idle" ? seenRunning && !running && c.CurrentDate.turn==month+1 :
                    ProbeHooks.TurnEnded;
                if (!end) {
                    gate.Observe(Signal.Poll,G.ui.nextTurnDelayed,CurrentWindow(),true,running);
                    if (gate.Failed) { Stop("unresolved popup"); return; }
                }
                if (end && !GameManager.Instance.savePending) Capture(c);
            } catch (Exception e) { Stop("capture",e); }
        }
        public override void OnDeinitializeMelon() {
            if (plan!=null && !stopped) Stop("interrupted");
        }
    }
}
