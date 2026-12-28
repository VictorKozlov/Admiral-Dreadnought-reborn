using System;
using System.Collections.Generic;
using System.IO;
using Il2Cpp;
using MelonLoader;
using UnityEngine;
using UnityEngine.UI;
using CC=Il2Cpp.CampaignController;
using Clock=System.Diagnostics.Stopwatch;
using static AdmiralLab.ModePlan;

[assembly: MelonInfo(typeof(AdmiralLab.ModePilot),"Admiral mode study","1.0.0","Admiral lab")]
[assembly: MelonGame("Game Labs",AdmiralLab.PassagePolicy.Product)]

namespace AdmiralLab
{
    public sealed class ModePilot : MelonMod
    {
        enum Phase { Menu, Setup, Select, Running, Ready, Stopped }
        Phase phase;
        ModeFiles files;
        ModePlan plan => files.Plan;
        readonly ModeNotices notices=new ModeNotices();
        readonly ModeEvents events=new ModeEvents();
        readonly List<object> actions=new List<object>();
        readonly Clock uptime=Clock.StartNew();
        readonly List<object> intervals=new List<object>();
        readonly HashSet<string> settings=new HashSet<string>();
#if MODE_COUNTS
        const bool counters=true;
        ModeCounts counts;
#else
        const bool counters=false;
#endif
        ModeTime clock;
        int month, last=-1, stable, frame, clicks;
        long since, after, lastPulse, start, opening;
        string memo="", diagnostic="", token, capture, consumed;
        string choiceName;
        IntPtr chosen;
        IntPtr ui, controller, player;
        bool quit, armed, menuReleased, worldReleased;
        long Now => uptime.ElapsedMilliseconds;
        static bool Idle => !GameManager.IsLoadingAny && !GameManager.IsLoadingScreenActive;
        static bool ButtonReady(Button b) => b!=null && b.gameObject.activeInHierarchy &&
            b.isActiveAndEnabled && b.interactable && b.IsInteractable() && b.onClick!=null;

        public override void OnInitializeMelon() {
            try {
                files=ModeFiles.Open(Path.GetDirectoryName(Environment.ProcessPath),
                    Application.persistentDataPath,Application.productName,counters);
                if(files==null)return;
                armed=true;
                Log("admit",new {plan.Key,plan.Mode,plan.Start,plan.Horizon,counters,frequency=Clock.Frequency});
            } catch(Exception e) { Stop("admission",e); }
        }
        void Log(string name,object data=null) =>
            files.Log(new {name,month,ms=Now,frame,phase=phase.ToString(),data});
        void Move(Phase next) {
            phase=next; since=Now; stable=0; memo="";diagnostic="";
        }
        bool Stable(string state,int frames=3) {
            if (state!=memo) {memo=state; stable=0;}
            diagnostic=state;
            return ++stable>=frames;
        }
        void Hold(string why) {diagnostic=why;memo="";stable=0;}
        void Stop(string reason,Exception error=null) {
            if(phase==Phase.Stopped)return;
            string previous=phase.ToString();
            phase=Phase.Stopped;
#if MODE_COUNTS
            counts?.Abort();
#endif
            try {
                if(armed) files.Json("stop.json",new {schema=1,key=plan.Key,start=plan.Start,plan.Mode,
                    horizon=plan.Horizon,previous,month,last,reason,diagnostic,frame,ms=Now,counters,
                    error=error?.GetType().Name,detail=error?.Message,
                    prompt=token,elapsed=clock==null?(long?)null:(Clock.GetTimestamp()-start)*1000/Clock.Frequency});
            } catch { LoggerInstance.Warning("Incomplete mode receipt"); }
            LoggerInstance.Msg("Mode study stopped "+reason+" "+error?.GetType().Name);
            after=Now+900;
        }
        public override void OnApplicationQuit() { if(armed)Stop("external exit"); }
        public override void OnUpdate() {
            if(!armed)return;
            frame++;
            try {
                if(phase==Phase.Stopped) {
                    if(!quit && Now>=after && !GameManager.IsLoadingAny && GameManager.Instance!=null &&
                        !GameManager.Instance.savePending && !GameManager.IsBattle &&
                        (G.ui==null || (G.ui.nextTurnCoroutine==null && G.ui.nextTurnDelayed<=0))) {
                        quit=true;
                        Application.Quit();
                    }
                    return;
                }
#if MODE_COUNTS
                Require(counts==null || !counts.Failed,"counter stopped");
#endif
                if(Now>3600000 || Now-since>(phase==Phase.Running?360000:90000)) {Stop("timeout");return;}
                if(Now<after)return;
                if(GameManager.Instance==null || G.ui==null){Hold("waiting for Ui");return;}
                Require(!GameManager.IsBattle,"battle");
                if(ui!=IntPtr.Zero)Require(G.ui.Pointer==ui,"changed Ui");
                if(ContinueLoading())return;
                if(phase==Phase.Menu) Menu();
                else if(phase==Phase.Setup) Configure();
                else if(phase==Phase.Select) Select();
                else if(phase==Phase.Running) Observe();
                else if(phase==Phase.Ready) Dispatch();
                if(phase!=Phase.Stopped && Now-lastPulse>15000) {
                    lastPulse=Now;Log("progress",new {diagnostic,loading=!Idle,menu=GameManager.IsMainMenu,
                        setup=GameManager.IsNewGame,world=GameManager.IsWorld,map=GameManager.IsWorldMap,
                        modal=MessageBoxUI.IsAnyActive(),save=GameManager.Instance.savePending,
                        screen=GameManager.IsLoadingScreenActive,loadingState=GameManager.IsLoadingAny,
                        release=ButtonReady(G.ui.loadingUiButton),popup=BasePopupWindow.AllActivePopup?.Count});
                }
            } catch(Exception e) { Stop("guard",e); }
        }
        static bool Unblocked() => BasePopupWindow.AllActivePopup!=null &&
            BasePopupWindow.AllActivePopup.Count==0 && !MessageBoxUI.IsAnyActive();
        bool ContinueLoading() {
            bool order=phase==Phase.Running && month==0;
            if(phase!=Phase.Menu && !order)return false;
            var gm=GameManager.Instance;
            // On this pinned build Ui.CompleteLoadingScreen enables this single
            // control and binds only HideLoadingScreen. Never simulate a global click.
            if(!GameManager.IsLoadingScreenActive || G.ui.loadingUi==null ||
                !G.ui.loadingUi.activeInHierarchy)return false;
            var b=G.ui.loadingUiButton;
            if(!MayContinue(GameManager.IsMainMenu,GameManager.IsWorld && GameManager.IsCampaign,order,
                    gm.currentCampaignSlotIndex,GameManager.IsLoadingAny,true,ButtonReady(b),
                    gm.savePending,!Unblocked(),order?worldReleased:menuReleased))return false;
            if(!Stable("completed loading "+order,5))return true;
            if(order) {
                Require(clock!=null && CC.Instance!=null && CC.Instance.StartYear==Year &&
                        CC.Instance.CurrentDate.turn==0,"unexpected generated campaign");
                worldReleased=true;
                long a=Clock.GetTimestamp();
                const string id="loading";
                clock.Open(a,id,false);
                long end=Clock.GetTimestamp();
                clock.Act(end,id);
                b.onClick.Invoke();
                intervals.Add(new {id,opening=a,end,decision=false});
                actions.Add(new {id,kind="loading",decision=false,confirmed=true,rule="continue",detail=(object)null});
            } else {
                Require(files.Before(),"occupied before menu");
                menuReleased=true;
                Log("release menu");
                b.onClick.Invoke();
            }
            Hold("screen released");
            return true;
        }
        void Menu() {
            var gm=GameManager.Instance;
            if(!GameManager.IsMainMenu || !Idle || gm.savePending || !Unblocked() ||
                !gm.CanSetupNewCampaign()) {Hold("waiting for free menu");return;}
            if(!Stable("free menu",10))return;
            Require(files.Before(),"slot occupied at menu");
            notices.Attach(HarmonyInstance);
            events.Attach(HarmonyInstance);
#if MODE_CATALOG
            Require(plan.Pilot,"catalog only in a pilot");
            files.Json("sample.json",events.Sample());
#endif
#if MODE_COUNTS
            if(plan.Pilot && plan.Horizon==12)files.Json("sample.json",events.Sample());
            events.CheckCatalog(Path.GetDirectoryName(Environment.ProcessPath));
            counts=new ModeCounts();
            Require(counts.Attach(HarmonyInstance),"counter admission");
#endif
            ui=G.ui.Pointer;
            Log("new campaign");
            Move(Phase.Setup); after=Now+400;
            gm.ToNewCampaignSetup();
        }
        Step Current(CampaignNewGame screen) => plan.Setting(screen.cheatsEnabled,screen.GetMainPlayer().name,
                screen.GetStartingYear(),screen.GetDifficulty(),screen.GetUseHistoricalAi(),
                screen.GetCreateOwnFleet(),screen.GetSharedDesignsUsage(),screen.GetCampaignDesignsUsage());
        void Configure() {
            var screen=G.ui.NewGameWindow;
            if(!Idle || !GameManager.IsNewGame || screen==null || screen.Root==null ||
                !screen.Root.activeInHierarchy || !Unblocked() || screen.GetMainPlayer()==null) {
                Hold("waiting for setup");return;
            }
            var config=new {nation=screen.GetMainPlayer().name,year=screen.GetStartingYear(),difficulty=screen.GetDifficulty(),
               historical=screen.GetUseHistoricalAi(),own=screen.GetCreateOwnFleet(),shared=screen.GetSharedDesignsUsage(),
               designs=screen.GetCampaignDesignsUsage(),cheats=screen.cheatsEnabled};
            if(!Stable(config.ToString()))return;
            Step next=Current(screen);
            if(next==Step.Start && !ButtonReady(screen.StartCampaign)){Hold("start unavailable");return;}
            Require(++clicks<=36 && settings.Add(config.ToString()),"cycle in settings");
            Log("setting",new {config,next=next.ToString()}); after=Now+220;
            switch(next) {
                case Step.Nation:screen.ChangeNation(1);break;
                case Step.Year:screen.ChangeYear(-1);break;
                case Step.Difficulty:screen.ChangeDifficulty(1);break;
                case Step.Historical:screen.ChangeAiOpponent(1);break;
                case Step.Fleet:screen.ChangeFleetCreation(1);break;
                case Step.Shared:screen.ChangeSharedDesigns(1);break;
                case Step.Designs:screen.ChangeDesignUsage(1);break;
                case Step.Start:
                    Require(files.Before(),"not empty before selection");
                    Move(Phase.Select);
                    screen.StartCampaign.onClick.Invoke();break;
                default:throw new InvalidDataException("unknown setup");
            }
        }
        void Select() {
            var gm=GameManager.Instance;
            var window=G.ui.SaveLoad;
            if(!Idle || gm.startWaitCampaignSaves || gm.savePending || window==null ||
                !window.gameObject.activeInHierarchy || !Unblocked() || window.SaveSlots==null ||
                window.SaveSlots.Count<=Slot) {Hold("waiting for fully loaded selector");return;}
            UISaveBattleSlot slot=null;
            int matches=0;
            for(int i=0;i<window.SaveSlots.Count;i++) {
                var s=window.SaveSlots[i];
                if(s!=null && s.SlotIndex==Slot) {slot=s;matches++;}
            }
            if(!Stable("selector "+matches,7))return;
            Require(slot!=null && slot.gameObject.activeInHierarchy && slot.isActiveAndEnabled,"hidden slot");
            bool empty=slot.IsEmpty(), display=slot.isEmpty;
            var saves=gm.campaignSaves;
            bool vacant=saves!=null && saves.Length>Slot && saves[Slot]==null;
            Log("selection",new {index=slot.SlotIndex,matches,window=(int)window.currentType,
                saving=window.isSaveMode,allow=window.allowLoadOnEmpty,empty,display,vacant});
            Require(Vacant(slot.SlotIndex,matches,(int)window.currentType,window.isSaveMode,window.allowLoadOnEmpty,
                empty,display,!gm.startWaitCampaignSaves,vacant,files.Before()),"expected empty slot");
            Require(Current(G.ui.NewGameWindow)==Step.Start,"changed setup");
            Begin(0);
            window.DoAction(slot);
        }
        void Begin(int target) {
            Require(last==target-1 && target<=plan.Horizon && clock==null,"dispatch order");
            month=target; intervals.Clear(); actions.Clear(); token=capture=consumed=null;
            Log("dispatch");
            Move(Phase.Running);
#if MODE_COUNTS
            Require(counts.Begin(month),"invalid counter window");
#endif
            start=Clock.GetTimestamp();
            clock=new ModeTime(start,Clock.Frequency);
        }
        Player Identity(CC c,int expected) {
            Require(c!=null && c.CurrentDate.turn==expected && !c.IsFinished && !c.CampaignCompleted,
                    "invalid campaign or date");
            var p=G.ui.GetPlayer();
            Require(p!=null && p.data!=null && p.events!=null &&
                plan.Controls(GameManager.Instance.currentCampaignSlotIndex,c.StartYear,(int)c.Difficulty,
                    c.UseHistoricalAi,(int)c.SharedDesignsUsage,(int)c.designsUsage,
                    p.isMain && p.isMajor && !p.isAi && !p.isDisabled,p.data.name,p.cash),"foreign campaign");
            if(controller==IntPtr.Zero) {controller=c.Pointer;player=p.Pointer;}
            Require(controller==c.Pointer && player==p.Pointer,"changed owner");
            return p;
        }
        static bool Free() => Idle && GameManager.IsCampaign && GameManager.IsWorld && GameManager.IsWorldMap &&
            !GameManager.IsBattle && !GameManager.Instance.savePending && Unblocked() &&
            G.ui.nextTurnCoroutine==null && G.ui.nextTurnDelayed==-1 &&
            G.ui.CanProcessNextTurn() && ButtonReady(G.ui.NextTurnButton);
        void Dispatch() {
            if(!Free()) {Hold("awaiting next turn");return;}
            var p=Identity(CC.Instance,last);
            if(!Stable("idle map",4))return;
            Require(!events.Pending(p) && !G.ui.CampaignEventWindow.IsActive,"unconsumed event");
            files.Validate();
            Require(Free() && G.ui.Pointer==ui,"not free");
            Begin(last+1);
            G.ui.NextTurn(false);
        }
        void Snapshot() {
            if(capture!=null)return;
            capture=files.Capture(month);
#if MODE_COUNTS
            if(plan.Pilot && plan.Horizon<=2 && month>0)
                files.Json("r"+month.ToString("00")+".log",ModeHistory.Read(month));
#endif
        }
        void Observe() {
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
            clock.Finish(tick);
#if MODE_COUNTS
            var receipt=counts.Finish(month);
            Require(receipt!=null && !counts.Failed,"incomplete counters");
            files.Json("c"+month.ToString("00")+".json",receipt);
#endif
            Snapshot();
            int? timer=month==0 ? (int?)null : (int)c.totalTurnTime;
            string suffix=month.ToString("00")+".json";
            Require(intervals.Count==actions.Count && actions.Count==clock.Answers,"missing action evidence");
            files.Json("a"+suffix,new {schema=1,month,actions});
            files.Json("d"+suffix,new {month,start,stop=tick,frequency=Clock.Frequency,capture,intervals,
                controls=new {c.StartYear,difficulty=(int)c.Difficulty,c.UseHistoricalAi,shared=(int)c.SharedDesignsUsage,
                designs=(int)c.designsUsage,nation=p.data.name,turn=c.CurrentDate.turn,slot=GameManager.Instance.currentCampaignSlotIndex,
                p.techBudget,p.transportCapacityBudget,p.trainingBudget,p.conscriptionPencentArmyBudget}});
            if(month>0)Require(timer>0,"missing timer");
            files.Json("m"+suffix,new {schema=1,build=20510515,split=Split,start=plan.Start,mode=plan.Mode,month,
                elapsed_ms=clock.Elapsed,prompt_min_ms=clock.Excluded,first_decision_or_map_by_ms=clock.First,
                prompts=clock.Prompts,answers=clock.Answers,ui_cash=p.cash,timer_ms=timer});
            Log("complete",new {month,timer,capture,clock.Elapsed,clock.Prompts});
            last=month;clock=null;
            if(last==plan.Horizon) {Stop(plan.Pilot?"pilot limit":"complete");return;}
            Move(Phase.Ready);
            after=Now+500;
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
                token=id; opening=Clock.GetTimestamp(); clock.Open(opening,id,alternative);
                choiceName=rule;chosen=selected.Pointer;
                Snapshot();return;
            }
            Require(token==id && choiceName==rule && selected.Pointer==chosen &&
                !notices.Consumed && G.ui.Pointer==ui,"changed notice");
            long end=Clock.GetTimestamp();
            clock.Act(end,id);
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
                token=id;opening=Clock.GetTimestamp();clock.Open(opening,id,choice.Decision);
                choiceName=choice.Identity;chosen=button.Btn.Pointer;Snapshot();return;
            }
            Require(token==id && choiceName==choice.Identity && button.Btn.Pointer==chosen && G.ui.Pointer==ui,
                "changed event");
            string actor=choice.Actor.data.name;
            int before=ModeEvents.Response.Money(choice.Actor),userBefore=ModeEvents.Response.Money(user);
            long end=Clock.GetTimestamp();
            clock.Act(end,id);consumed=id;token=null;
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
