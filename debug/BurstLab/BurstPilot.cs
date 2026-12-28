#if !BURST_LIBRARY || BURST_CARRIER_TESTS || BURST_FIXTURE
#error Compile only the standalone private carrier
#endif
extern alias ML;
using System;
using System.IO;
using Il2Cpp;
using ML::MelonLoader;
using System.Collections.Generic;
using Signal=AdmiralLab.ManualStart.Signal;
using Window=AdmiralLab.ManualStart.Window;
using UnityEngine;
using UnityEngine.UI;
using CC=Il2Cpp.CampaignController;
using Clock=System.Diagnostics.Stopwatch;
using static AdmiralLab.BurstPolicy;

[assembly: MelonInfo(typeof(AdmiralLab.BurstPilot),"Admiral German turn profile","1.0.0","Admiral lab")]
[assembly: MelonGame("Game Labs",AdmiralLab.PassagePolicy.Product)]

namespace AdmiralLab
{
    public sealed class BurstPilot : MelonMod
    {
        enum Phase { Menu, Selector, Map, Turn, Arrival, Stopped }
        readonly Clock clock=Clock.StartNew();
        Phase phase;
        BurstFiles files;
        string check="admission",waiting;
        int thread,frame,stable;
        long since;
        bool menuReleased,worldReleased,quit;
        IntPtr ui,manager,controller,owner,stablePointer;
        readonly ModeEvents events=new ModeEvents();
        readonly ModeNotices notices=new ModeNotices();
        readonly List<object> actions=new List<object>(), intervals=new List<object>();
        int month=From;
        long opening,started,terminal;
        IntPtr chosen;
        string choiceName,consumed,diagnostic,token;
        ModeTime timing;
        bool captured;
#if MATCHED_OBSERVER
        // Artificial workload. Process-local Unity random stream only. A
        // numbered restart per outer call bounds drift from intervening frames.
        const int Trial=1890027;
        static void Reseed(int ordinal) =>
            UnityEngine.Random.InitState(unchecked(Trial+ordinal*104729));
#if FRAME_CONTROL
#if PACED_FRAME
        readonly Pacing pacing=new Pacing(()=>Application.targetFrameRate,x=>Application.targetFrameRate=x,
            ()=>QualitySettings.vSyncCount,x=>QualitySettings.vSyncCount=x);
#endif
        readonly FrameControl control=new FrameControl();
        static int Draw() => UnityEngine.Random.Range(0,int.MaxValue);
        bool ObserveCalls => files.Plan.Attach;
#else
        bool ObserveCalls => true;
#endif
#else
        bool ObserveCalls => files.Plan.Attach;
#endif
        static bool ButtonReady(Button b)=>Ready(b);
        void Hold(string why) { diagnostic=why; waiting=null; stable=0; }
        bool Stable(string id,int n)=>Stable(id,IntPtr.Zero,n);
        void Snapshot() { if(month==From)files.Boundary(); }

        static bool Idle => !GameManager.IsLoadingAny && !GameManager.IsLoadingScreenActive;
        static bool Clear => BasePopupWindow.AllActivePopup!=null &&
            BasePopupWindow.AllActivePopup.Count==0 && !BasePopupWindow.IsAnyPopupActive &&
            !MessageBoxUI.IsAnyActive();
        static bool Ready(Button b) => b!=null && b.gameObject.activeInHierarchy &&
            b.isActiveAndEnabled && b.interactable && b.IsInteractable() && b.onClick!=null;

        public override void OnInitializeMelon() {
            try {
                thread=Environment.CurrentManagedThreadId;
                files=BurstFiles.Admit(Path.GetDirectoryName(Environment.ProcessPath),
                    Application.persistentDataPath,Application.productName);
                if(files==null)return;
                Log("admit");
                check="source";
                files.LockSource();
                Log("locked");
            } catch {
                if(files!=null) Stop(check);
                else LoggerInstance.Warning("Burst study admission refused");
            }
        }
        void Log(string name) => files.Log(name,phase.ToString(),frame,clock.ElapsedMilliseconds);
        void Reset() { stable=0; waiting=null; stablePointer=IntPtr.Zero; }
        bool Stable(string state,IntPtr pointer,int frames) {
            if(state!=waiting || stablePointer!=pointer) { Reset(); waiting=state; stablePointer=pointer; }
            return ++stable>=frames;
        }
        void Move(Phase next) {
            Reset();
            phase=next;
            since=clock.ElapsedMilliseconds;
        }
        void Stop(string reason) {
            if(phase==Phase.Stopped)return;
#if PACED_FRAME
            try {pacing.Restore();} catch {reason="pacing restoration";}
#endif
#if MATCHED_WORLD
            WorldControl.Stop();
#endif
            Move(Phase.Stopped);
            try {
                if(ProbeHooks.Data!=null && ProbeHooks.Data.Active && !ProbeHooks.Data.Ended)
                    ProbeHooks.Data.Finish(files.Folder,"burst",Slot,Year,From,-1,false);
                files.Json("boundary.json",new {check,month,diagnostic,frame,captured,gate=ProbeHooks.Gate?.LastObservation});
            } catch { LoggerInstance.Warning("No boundary receipt"); }
            try { files.Stop(reason,since); }
            catch { LoggerInstance.Warning("Incomplete cost receipt"); }
            LoggerInstance.Msg("Burst study stopped "+reason);
        }
        public override void OnApplicationQuit() {
            if(files!=null) Stop("external exit");
        }
        void QuitIfSafe() {
            // A stock quit from a campaign can save. Never request one from
            // an unverified world or during a transition.
            if(quit || clock.ElapsedMilliseconds-since<900 || !Idle || GameManager.Instance==null ||
               GameManager.Instance.savePending || GameManager.Instance.startWaitCampaignSaves ||
               GameManager.IsBattle || G.ui==null || G.ui.nextTurnCoroutine!=null ||
               G.ui.nextTurnDelayed>0)return;
            if(GameManager.IsCampaign || GameManager.IsWorld) {
                if(!files.Verified || GameManager.Instance.currentCampaignSlotIndex!=Slot ||
                   CC.Instance==null || CC.Instance.Pointer!=controller)return;
            } else if(!GameManager.IsMainMenu)return;
            quit=true;
            Application.Quit();
        }
        public override void OnUpdate() {
            if(files==null)return;
            frame++;
            try {
                if(phase==Phase.Stopped) { QuitIfSafe(); return; }
                if(clock.ElapsedMilliseconds-since>240000 || clock.ElapsedMilliseconds>480000) {
                    Stop("timeout"); return;
                }
                check="context";
                Require(thread==Environment.CurrentManagedThreadId);
#if FRAME_CONTROL
                if(phase==Phase.Turn) {
#if PACED_FRAME
                    pacing.Observe(Clock.GetTimestamp(),Application.isFocused);
#endif
                    Reseed(control.Advance(Time.frameCount,Draw));
                }
#endif
                if(GameManager.Instance==null || G.ui==null) { Reset(); return; }
                Require(!GameManager.IsBattle && (ui==IntPtr.Zero || (ui==G.ui.Pointer &&
                        manager==GameManager.Instance.Pointer)));
                if((phase==Phase.Map || phase==Phase.Menu) && Release())return;
                if(phase==Phase.Menu) Menu();
                else if(phase==Phase.Selector) Select();
                else if(phase==Phase.Map || phase==Phase.Arrival) Observe();
                else if(phase==Phase.Turn) Watch();
            } catch(Exception e) { diagnostic=e.GetType().Name+" "+e.Message; Stop(check); }
        }
        bool Release() {
            if(!GameManager.IsLoadingScreenActive)return false;
            check="loading";
            var gm=GameManager.Instance;
            var button=G.ui.loadingUiButton;
            bool map=phase==Phase.Map;
            if(!MayRelease(GameManager.IsMainMenu,GameManager.IsCampaign && GameManager.IsWorld,
                map,gm.currentCampaignSlotIndex,GameManager.IsLoadingAny,
                G.ui.loadingUi!=null && G.ui.loadingUi.activeInHierarchy,Ready(button),
                gm.savePending,!Clear,map?worldReleased:menuReleased)) { Reset(); return true; }
            if(!Stable("loading",button.Pointer,5))return true;
            if(map) Require(CC.Instance!=null && CC.Instance.StartYear==Year && CC.Instance.CurrentDate.turn==From);
            files.Boundary();
#if PACED_FRAME
            if(map)pacing.Apply();
#endif
            if(map) worldReleased=true;
            else menuReleased=true;
            Log(map?"release map":"release menu");
            Reset();
            button.onClick.Invoke();
            return true;
        }
        void Menu() {
            check="menu";
            var gm=GameManager.Instance;
            if(!Idle || !GameManager.IsMainMenu || GameManager.IsWorld || GameManager.IsCampaign ||
                gm.savePending || gm.startWaitCampaignSaves || !Clear || G.ui.mainMenuUi==null ||
                !G.ui.mainMenuUi.activeInHierarchy) { Reset(); return; }
            Button button=null;
            foreach(var candidate in G.ui.mainMenuUi.GetComponentsInChildren<Button>(true)) {
                if(candidate==null || candidate.gameObject.name!="Continue")continue;
                Require(button==null);
                button=candidate;
            }
            if(!Ready(button)) { Reset(); return; }
            if(!Stable("continue",button.Pointer,10))return;
            files.Boundary();
            ui=G.ui.Pointer;
            manager=gm.Pointer;
            Log("continue");
            Move(Phase.Selector);
            button.onClick.Invoke();
        }
        void Select() {
            check="selector";
            var gm=GameManager.Instance;
            var w=G.ui.SaveLoad;
            if(!Idle || gm.startWaitCampaignSaves || gm.savePending || w==null ||
                !w.gameObject.activeInHierarchy || !Clear || w.SaveSlots==null ||
                w.SaveSlots.Count<=Slot) { Reset(); return; }
            Require(!GameManager.IsWorld && !GameManager.IsCampaign);
            if(!Stable("selector",w.Pointer,7))return;
            int matches=0,occupied=0;
            UISaveBattleSlot entry=null;
            for(int i=0;i<w.SaveSlots.Count;i++) {
                var item=w.SaveSlots[i];
                if(item!=null && item.SlotIndex==Slot) { matches++; entry=item; }
            }
            Require(entry!=null && entry.gameObject.activeInHierarchy && entry.isActiveAndEnabled);
            var saves=gm.campaignSaves;
            Require(saves!=null && saves.Length==10 && saves[Slot]!=null && gm.loaded!=null && gm.loaded.Length==10);
            for(int i=0;i<saves.Length;i++) if(saves[i]!=null)occupied++;
            var action=w.customSlotSelectedAciton;
            bool binding=action!=null && action.Target!=null && action.Target.Pointer==ui &&
                action.Method!=null && action.Method.Name=="<MainMenuUI>b__442_16" &&
                w.customSlotDeleteAction==null;
            Require(Selector(entry.SlotIndex,matches,(int)w.currentType,w.isSaveMode,w.allowLoadOnEmpty,
                entry.IsEmpty(),entry.isEmpty,gm.loaded[Slot],occupied,entry.IsCustomBattle,binding));
            check="store";
            VerifyStore(saves[Slot]);
            notices.Attach(HarmonyInstance);
            events.Attach(HarmonyInstance);
            if(ObserveCalls) {
                ProbeHooks.Construction=new ConstructionLedger();
                ProbeHooks.Attach(HarmonyInstance,"burst");
#if PLACEMENT
#if GEOMETRY
                PlacementHooks.Attach(HarmonyInstance);
                if(files.Plan.Key=="C018")PlacementHooks.Watch.Inputs=new PlacementInputs();
#else
                if(files.Plan.Key=="C016") PlacementHooks.Attach(HarmonyInstance);
#endif
#endif
            }
            started=Clock.GetTimestamp();
            timing=new ModeTime(started,Clock.Frequency);
            files.Boundary();
            Log("select");
            Move(Phase.Map);
#if MATCHED_OBSERVER
            Require(string.CompareOrdinal(files.Plan.Key,"C006")>=0);
#if MATCHED_WORLD
            WorldControl.Attach(HarmonyInstance,files.Plan.Key);
#endif
            Reseed(-1);
#endif
            w.DoAction(entry);
        }
        static void VerifyStore(CC.Store snapshot) {
            Require(snapshot.CampaignVersion==BurstPolicy.Version && !snapshot.CreateOwnFleet &&
                    snapshot.Players!=null && snapshot.Players.Count==224 &&
                    snapshot.Ships!=null && snapshot.Ships.Count==RegisteredShips);
            int main=0;
            foreach(var p in snapshot.Players) {
                Require(p!=null);
                if(!p.isMain && p.name!=BurstPolicy.Nation)continue;
                main++;
                Require(OpeningControls(snapshot.StartYear,snapshot.CurrentDate.turn,(int)snapshot.Difficulty,
                    (int)snapshot.DesignsUsage,(int)snapshot.CampaignDesignsUsage,snapshot.CampaignCompleted,
                    p.isMain && p.isMajor && !p.isAi && !p.isDisabled,p.name,p.cash,p.techBudget,
                    p.trainingBudget,p.TransportCapacityBudget,p.conscriptionPencentArmyBudget));
            }
            Require(main==1);
        }
        Player Identity(CC c,int expected) {
            var p=G.ui.GetPlayer();
            Require(c!=null && c.CurrentDate.turn==expected && c.StartYear==Year && !c.IsFinished &&
                !c.CampaignCompleted && (int)c.Difficulty==0 && (int)c.SharedDesignsUsage==1 &&
                (int)c.designsUsage==1 && GameManager.Instance.currentCampaignSlotIndex==Slot &&
                p!=null && p.data!=null && p.events!=null && p.isMain && p.isMajor && !p.isAi &&
                !p.isDisabled && p.data.name==BurstPolicy.Nation && float.IsFinite(p.cash));
            if(controller==IntPtr.Zero) {controller=c.Pointer;owner=p.Pointer;}
            Require(controller==c.Pointer && owner==p.Pointer);
            return p;
        }
        static bool Free() => Idle && GameManager.IsCampaign && GameManager.IsWorld && GameManager.IsWorldMap &&
            !GameManager.IsBattle && !GameManager.Instance.savePending && Clear &&
            G.ui.nextTurnCoroutine==null && G.ui.nextTurnDelayed==-1 && G.ui.CanProcessNextTurn() &&
            Ready(G.ui.NextTurnButton);

        void Observe() {
            check="questions";
            if(!Idle || !GameManager.IsWorld || !GameManager.IsCampaign || CC.Instance==null) {
                Hold("generating or loading");return;
            }
            var c=CC.Instance;
            var boxes=BasePopupWindow.AllActivePopup;
            if(boxes==null || GameManager.Instance.savePending) {Hold("saving");return;}
            int current=c.CurrentDate.turn;
            if(current!=month) {
                Require(current==month-1 && month>0,"date skipped");
                Hold("turn in progress");return;
            }
            if(boxes.Count>0 || MessageBoxUI.IsAnyActive() || G.ui.CampaignEventWindow.IsActive) {
                if(boxes.Count==0){Hold("pending window");return;}
                var progress=G.ui.NextTurnWindow;
                BasePopupWindow box=null;
                int other=0;
                for(int i=0;i<boxes.Count;i++) {
                    var item=boxes[i];
                    if(item==null){Hold("null window");return;}
                    if(progress!=null && item.Pointer==progress.Pointer)continue;
                    box=item;other++;
                }
                if(other==0){Hold("progress");return;}
                if(other!=1 || !box.IsCurrentPopupActive() || !box.gameObject.activeInHierarchy) {
                    Hold("ambiguous window");return;
                }
                var user=Identity(c,month);
                var question=G.ui.CampaignEventWindow;
                if(question.IsActive && box.Pointer==question.Pointer) {
                    Event(question,user);return;
                }
                var msg=box.TryCast<MessageBoxUI>();
                if(msg!=null && MessageBoxUI.IsAnyActive()){Message(msg);return;}
                if(Stable("unsupported "+box.gameObject.name,8)) {
                    Snapshot();
                    files.Json("unsupported.json",new {month,kind=box.gameObject.name});
                    Stop("unsupported window");
                }
                return;
            }
            if(!Free()) {
                Hold("settling delayed="+G.ui.nextTurnDelayed+" map="+GameManager.IsWorldMap+
                     " busy="+(G.ui.nextTurnCoroutine!=null)+" button="+ButtonReady(G.ui.NextTurnButton));
                return;
            }
            var p=Identity(c,month);
            if(events.Pending(p)){Hold("waiting for active event");return;}
            long tick=Clock.GetTimestamp();
            timing.Finish(tick);
            Require(actions.Count==timing.Answers && intervals.Count==actions.Count);
            files.Json("decisions"+month+".json",new {month,actions,intervals,start=started,stop=tick,
                frequency=Clock.Frequency,elapsed_ms=timing.Elapsed,prompt_ms=timing.Excluded,
                historical=c.UseHistoricalAi,cash=p.cash});
            if(month==To) { Stop("complete");return; }
            Require(month==From && phase==Phase.Map && Free() && !events.Pending(p) && p.cash==975928832f);
            check="dispatch";
            files.ConfirmWorld();
            files.CheckMeasuredSource();
#if FRAME_CONTROL
            files.Json("world.json",WorldControl.Opening(p));
            WorldControl.Start();
#if PACED_FRAME
            pacing.Observe(Clock.GetTimestamp(),Application.isFocused);
#endif
            Reseed(control.Begin(Time.frameCount));
#endif
            if(ObserveCalls) {
                ProbeHooks.TurnEnded=false;
                ProbeHooks.Data=new FrameLedger(48000,()=>Time.frameCount);
#if MATCHED_OBSERVER
                ProbeHooks.Data.Thin=!files.Plan.Attach;
#if FRAME_CONTROL
                ProbeHooks.Data.ReplayRoot=_=>{};
#else
                ProbeHooks.Data.ReplayRoot=Reseed;
#if MATCHED_WORLD
                files.Json("world.json",WorldControl.Opening(p));
                WorldControl.Start();
#endif
                Reseed(0);
#endif
#endif
                ProbeHooks.ObserveStart=ObserveStart;
                ProbeHooks.Gate=new ManualStart(false,c.Pointer);
            }
            actions.Clear(); intervals.Clear(); consumed=token=null;
            Move(Phase.Turn);
            Log("dispatch");
            started=Clock.GetTimestamp();
            timing=new ModeTime(started,Clock.Frequency);
            G.ui.NextTurn(false);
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
        bool CanStart() => G.ui!=null && G.ui.Pointer==ui &&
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

                    source is BasePopupWindow popup && popup.Pointer==progress.Pointer;
                window=recognized?Window.Progress:Window.Other;
            } else if (signal==Signal.Request || signal==Signal.Returned) {
                recognized=source is Ui candidate && candidate.Pointer==ui;
            } else {
                recognized=source is CC owner && gate.Owns(owner.Pointer);
            }
            gate.Observe(signal,G.ui.nextTurnDelayed,window,
                recognized && Opening(c),G.ui.nextTurnCoroutine!=null);
        }
        bool Opening(CC c) => Identity(c,From).cash==975928832f && !events.Pending(G.ui.GetPlayer());
        void Watch() {
            check="turn";
            var c=CC.Instance;
            Require(c!=null && c.Pointer==controller && GameManager.Instance.currentCampaignSlotIndex==Slot);
            bool running=G.ui.nextTurnCoroutine!=null;
            var gate=ProbeHooks.Gate;
            if(ObserveCalls) {
                Require(gate!=null && !gate.Failed && !ProbeHooks.Construction.Failed &&
                    ProbeHooks.Data.Errors==0 && ProbeHooks.Data.Dropped==0 && ProbeHooks.Data.OffThread==0);
                if(!gate.Started) {
                    int delay=G.ui.nextTurnDelayed;
                    bool verify=gate.NeedsProof && delay==0;
                    if(verify)files.CheckMeasuredSource();
                    bool eligible=CanStart() && Opening(c);
                    gate.Observe(Signal.Poll,delay,CurrentWindow(),eligible,running,verify && eligible);
                    Require(!gate.Failed);
                    if(verify)ProbeHooks.Data.Begin();
                    return;
                }
                if(!ProbeHooks.TurnEnded)return;
            } else if(running || c.CurrentDate.turn==From || G.ui.nextTurnDelayed>=0)return;
            if(GameManager.Instance.savePending)return;
            check="capture";
            terminal=Clock.GetTimestamp();
#if MATCHED_WORLD
            WorldControl.Stop();
#endif
#if PACED_FRAME
            var pacingRecord=pacing.Complete();
#endif
            Require(c.CurrentDate.turn==To && !captured);
            if(ObserveCalls) {
                var data=ProbeHooks.Data;
                var side=ProbeHooks.Construction;
                side.Finish(Time.frameCount,data.Ticks,Free());
                Require(data.Finish(files.Folder,"burst",Slot,Year,From,To,true));
                files.Json("cursor.json",side.Receipt());
#if PLACEMENT
                if(PlacementHooks.Watch!=null)files.Json("placement.json",PlacementHooks.Watch.Receipt());
#if GEOMETRY
                if(PlacementHooks.Watch.Inputs!=null)files.Json("geometry.json",PlacementHooks.Watch.Inputs.Receipt());
#endif
#endif
                ProbeHooks.Gate=null;
            }
            files.Arrival();
            captured=true;
            files.Json("terminal.json",new {from=From,to=To,started,terminal,frequency=Clock.Frequency,
#if MATCHED_OBSERVER
#if MATCHED_WORLD
#if PAIRED_CLOCKS
                        call_timing=files.Plan.Attach,
#endif
#if PLACEMENT
                        placement=PlacementHooks.Watch!=null,
#if GEOMETRY
                        geometry=PlacementHooks.Watch.Inputs!=null,
#endif
#endif
                        world=WorldControl.Report(),
#endif
#if FRAME_CONTROL
#if PACED_FRAME
                        pace=pacingRecord,
#endif
                        trial=Trial,control=control.Finish(Time.frameCount),
#else
                        trial=Trial,roots=ProbeHooks.Data.Roots,thin=ProbeHooks.Data.Thin,
#endif
#endif
                        timer_ms=(int)c.totalTurnTime,attached=files.Plan.Attach});
            month=To;
            Move(Phase.Arrival);
            Log("captured");
        }
        void Message(MessageBoxUI box) {
            string title=box.Header?.text, label=box.OkButtonText?.text;
            string body=box.ScrollData!=null && box.ScrollData.gameObject.activeInHierarchy &&
                !string.IsNullOrEmpty(box.ScrollData.text) ? box.ScrollData.text : box.Data?.text;
            bool alternative=box.Cancel!=null && box.Cancel.gameObject.activeInHierarchy;
            bool slider=box.CurrentSlider!=null && box.CurrentSlider.gameObject.activeInHierarchy;
            int serial=notices.Serial;
            if(consumed=="notice:"+serial || consumed=="offer:"+serial){Hold("notice closing");return;}
            string no=alternative ? box.CancelButtonText?.text : null;
            string id=(alternative?"offer:":"notice:")+serial;
            if(!Stable(id+" "+PassagePolicy.Label(title+"|"+body+"|"+label+"|"+no),3))return;
            string rule=alternative ? notices.Decline(month,box.Pointer,title,body,label,no,alternative,slider) :
                notices.Recognized(month,box.Pointer,title,body,label,alternative,slider);
            var selected=alternative?box.Cancel:box.Ok;
            if(rule==null || !ButtonReady(box.Ok) || !ButtonReady(selected) ||
               (alternative && selected.Pointer==box.Ok.Pointer)) {
                Snapshot();
                files.Json("unsupported.json",new {month,kind="message",title,body,label,alternative,slider,
                    ready=ButtonReady(box.Ok),matched=box.Pointer==notices.Pointer,issuer=notices.Describe(no)});
                Stop("unsupported message");return;
            }
            if(token==null) {
                token=id; opening=Clock.GetTimestamp(); timing.Open(opening,id,alternative);
                choiceName=rule;chosen=selected.Pointer;
                Snapshot();return;
            }
            Require(token==id && choiceName==rule && selected.Pointer==chosen &&
                !notices.Consumed && G.ui.Pointer==ui,"changed notice");
            long end=Clock.GetTimestamp();
            timing.Act(end,id);
            string confirm=notices.Callback,cancel=notices.CancelName;
            notices.Consumed=true;consumed=id;token=null;
            selected.onClick.Invoke();
            intervals.Add(new {id,opening,end,decision=alternative});
            if(alternative)actions.Add(new {id,kind="offer",decision=true,confirmed=true,rule,
                detail=new {serial,bound=true,alternatives=2,selected=1,confirm,cancel}});
            else actions.Add(new {id,kind="notice",decision=false,confirmed=true,rule,
                detail=new {serial,bound=true,alternatives=0}});
            Hold("acknowledged");
        }
        void Event(CampaignEventUI question,Player user) {
            int serial=events.Serial;
            string id="event:"+serial;
            if(id==consumed){Hold("event closing");return;}
            if(!Stable(id+" "+PassagePolicy.Label(question.EventText?.text),3))return;
            var options=new List<object>();
            var visible=new List<CampaignEvent_Answer>();
            for(int i=0;i<question.answers.Count && i<12;i++) {
                var node=question.answers[i];
                if(node==null || !node.activeInHierarchy) continue;
                var answer=node.GetComponent<CampaignEvent_Answer>();
                if(answer!=null) {
                    visible.Add(answer);
                    options.Add(new {i,label=answer.AnswerText?.text,ready=ButtonReady(answer.Btn)});
                }
            }
            ModeEvents.Response choice;
            try {
                Require(visible.Count==question.answers.Count && visible.TrueForAll(a=>ButtonReady(a.Btn)),
                    "inactive answer");
                choice=events.Evaluate(user,question,visible);
            } catch(InvalidDataException ex) {
                diagnostic=ex.Message;
                Snapshot();
                var queue=new List<string>();
                for(int i=0;i<user.events.Count && i<12;i++)queue.Add(user.events[i]?.data?.name);
                files.Json("unsupported.json",new {month,kind="question",text=question.EventText?.text,options,queue,
                    issuer=events.Describe(user,question)});
                Stop("unsupported event");return;
            }
            int selected=choice.Index;
            var button=visible[selected];
            if(token==null) {
                token=id;opening=Clock.GetTimestamp();timing.Open(opening,id,choice.Decision);
                choiceName=choice.Identity;chosen=button.Btn.Pointer;Snapshot();return;
            }
            Require(token==id && choiceName==choice.Identity && button.Btn.Pointer==chosen && G.ui.Pointer==ui,
                "changed event");
            string actor=choice.Actor.data.name;
            int before=ModeEvents.Response.Money(choice.Actor),userBefore=ModeEvents.Response.Money(user);
            long end=Clock.GetTimestamp();
            timing.Act(end,id);consumed=id;token=null;
            events.Deliver(choice,button);
            intervals.Add(new {id,opening,end,decision=choice.Decision});
            if(choice.Decision)actions.Add(new {id,kind="event",decision=true,confirmed=true,rule="prudent",
                detail=new {serial,bound=true,alternatives=visible.Count,selected,score=choice.Policy.Receipt()}});
            else {
                int after=ModeEvents.Response.Money(choice.Actor),userAfter=ModeEvents.Response.Money(user);
                Require(userBefore==userAfter && choice.Actor.data.name==actor,"user changed during foreign notice");
                actions.Add(new {id,kind="mandatory",decision=false,confirmed=true,rule=choice.Rule,
                    detail=new {serial,bound=true,alternatives=1,selected,actor,code=choice.Code,reply=choice.Name,
                        before,after,userBefore,userAfter}});
            }
            Hold("event confirmed");
        }
    }
}
