// PERF-04. Contract test of real callbacks with synthetic inputs. No time comparison.
#if !OFFLINE_TERMINAL
#error This test requires the dedicated offline build
#endif
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text.Json;
using System.Threading;
using Il2Cpp;
using UnityEngine;
using CC=Il2Cpp.CampaignController;
using Next=Il2Cpp.CampaignController._NextTurn_d__108;
using Mark=AdmiralLab.TerminalNotice.Mark;
using Signal=AdmiralLab.ManualStart.Signal;
using Window=AdmiralLab.ManualStart.Window;

namespace AdmiralLab {
    internal sealed class Contrast {
        enum Fault {
            None, Continuation, Pending, Repriced, NoProof, EarlyStart, DuplicateDispatch, ReplacedIterator,
            ReplacedOwner, ResumedState, MissingWork, ChangedWork, MissingOil, OtherPopup,
            WrongController, FrameJump, OffThread, EarlyResponse, MissingHide, WrongHide, WrongUi,
            MissedSave, WrongSave, SaveNotForced, SaveIgnored, SavePending, TwoSaves, Interrupted,
            TerminalYield, ChangedDate, ChangedTotal, LateTotal, LatePopup, LateProgress, ExtraStep,
            Unclosed, Overflow, NoopRecorded, DisabledFull, WrongPopup, Callback, CloseWithCancel
        }
        static readonly string[] Arms={"terminal","noop","full"};
        static readonly string[] Work={"Advance","Cache","CheckTech","Move","Tasks","Navmesh","Battle",
            "Refit","Create","GenerateShip","Parts","Model","Reduce","Tonnage","Clone","StartRefit",
            "Manage","GenerateDesigns","Predefined","Build","UpdateCost"};
        static readonly int[] DetailParents={2,3,3,2,2,2,2,10,11,12,13,13,13,13,11,11,10,20,21,20,20};
        static readonly int[] States={0,3,18,24,-1};
        const int Opening=10000,Closing=10231,Total=120;
        const string Text="[NextTurn]: Date: 01/01/1940\nTotal: 120ms";
        readonly CC c=new CC { Pointer=new IntPtr(1) };
        readonly Ui ui=new Ui { Pointer=new IntPtr(2) };
        readonly BasePopupWindow progress=new BasePopupWindow { Pointer=new IntPtr(3) };
        readonly MessageBoxUI box=new MessageBoxUI { Pointer=new IntPtr(4) };
        readonly MessageBoxUI other=new MessageBoxUI { Pointer=new IntPtr(5) };
        readonly GameManager manager=new GameManager { Pointer=new IntPtr(6) };
        readonly Next iterator=new Next { Pointer=new IntPtr(7) };
        readonly Player player=new Player();
        readonly List<string> work=new List<string>();
        readonly string arm,scenario;
        readonly Fault fault;
        readonly HarmonyLib.Harmony inventory;
        readonly FrameLedger data;
        readonly ManualStart gate;
        readonly StudyRun.Reading opening;
        int entries,exits,saves,accumulator=Opening,delay=-1;
        bool exitProof;
        List<BasePopupWindow> windows=>BasePopupWindow.AllActivePopup;

        Contrast(string scenario,string arm,Fault fault=Fault.None) {
            if (scenario!="oil" && scenario!="quiet") throw new ArgumentException();
            this.scenario=scenario;
            this.arm=arm;
            this.fault=fault;
            inventory=ProbeHooks.Inventory(arm);
            if (inventory.Routes.Count!=(arm=="terminal"?13:34)) throw new InvalidOperationException();
            Time.frameCount=40;
            CC.Instance=iterator.__4__this=c;
            opening=Read();
            GameManager.Instance=manager;
            G.ui=ui;
            ui.NextTurnWindow=progress;
            windows.Clear();
            MessageBoxUI.Messages.Clear();
            ProbeHooks.TurnEnded=false;
            ProbeHooks.Data=data=new FrameLedger(fault==Fault.Overflow?2:64,()=>{ Separate(); return Time.frameCount; });
            ProbeHooks.Gate=gate=new ManualStart(false,c.Pointer);
            ProbeHooks.ObserveStart=Start;
            ProbeHooks.ArmNotice(c,ui.Pointer);
        }

        StudyRun.Reading Read() => new StudyRun.Reading {
            Controller=CC.Instance.Pointer,Player=new IntPtr(11),Index=2,Year=1940,Turn=c.CurrentDate.turn,
            Difficulty=0,Designs=1,Shared=1,Events=0,Historical=false,Human=true,Nation="sample",
            Cash=accumulator,Tech=50,Training=.25f,Transport=0,Capacity=1,Funding=100
        };

        void Start(Signal signal,object sender,bool ambiguous) {
            bool popup=signal==Signal.Popup;
            bool bound=popup?sender==progress:
                signal==Signal.Request || signal==Signal.Returned ? sender==ui : sender==c;
            bool visible=windows.Count==1 && windows[0]==progress;
            Window window=windows.Count==0 ? Window.None : visible?Window.Progress:Window.Other;
            if (popup) window=window==Window.None && ProbeHooks.ExpectedProgress(progress)?
                Window.Progress:Window.Other;
            var now=Read();
            if (signal==Signal.Dispatch && fault==Fault.Pending) now.Events++;
            if (signal==Signal.First && fault==Fault.Repriced) now.Cash++;
            gate.Observe(signal,delay,window,bound && !ambiguous && G.ui==ui && CC.Instance==c &&
                now.Equals(opening) && !manager.savePending);
        }

        // Exercise the callbacks selected by Configure, without calling the
        // synthetic target bodies. Spacing only avoids synthetic same-tick ties.
        static void Separate() {
            long until=Stopwatch.GetTimestamp()+1;
            while (Stopwatch.GetTimestamp()<=until) Thread.SpinWait(1);
        }
        void Entry(string key,params object[] args) {
            Separate();
            inventory.Routes[key].entry.Invoke(null,args);
        }
        void Exit(string key,params object[] args) {
            Separate();
            inventory.Routes[key].exit.Invoke(null,args);
        }
        int Token(string key,params object[] args) {
            Entry(key,args);
            return (int)args[args.Length-1];
        }
        bool Alive => gate.Started && !ProbeHooks.Notice.Failed && data.Active && data.Errors==0 &&
            data.Dropped==0 && data.OffThread==0 && gate.Owns(CC.Instance.Pointer);

        bool Admit() {
            Entry("Request",ui,fault==Fault.Continuation);
            Entry("Popup",progress);
            windows.Add(progress);
            delay=2;
            Exit("Request",ui);
            if (fault==Fault.EarlyStart) Entry("Dispatch",c);
            for (delay=1;delay>=0;delay--)
                gate.Observe(Signal.Poll,delay,Window.Progress,true,
                             sourceVerified:delay==0 && fault!=Fault.NoProof);
            if (gate.Failed) return false;
            data.Begin();
            Entry("Dispatch",c);
            if (fault==Fault.DuplicateDispatch) Entry("Dispatch",c);
            return !gate.Failed && !gate.Started;
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        static void Inert() { }
        void Task(string label,object owner=null,Action nested=null) {
            if (fault==Fault.MissingWork && label=="Cache") return;
            bool step=owner is Cursor;
            string key=step?"Before"+(label=="GenerateShip"?"Ship":label=="GenerateDesigns"?"Random":
                            label=="Navmesh"?"Mesh":label):label;
            bool attached=inventory.Routes.ContainsKey(key);
            bool record=arm=="full" && fault!=Fault.DisabledFull || arm=="noop" && fault==Fault.NoopRecorded;
            int token=0;
            if (attached) {
                entries++;
                if (!record) Inert();
                else token=owner==null?Token(key,0):Token(key,owner,0);
            }
            work.Add(label);
            accumulator+=work.Count;
            if (fault==Fault.ChangedWork && label=="Cache") accumulator++;
            nested?.Invoke();
            if (step) ((Cursor)owner).__1__state=-1;
            if (attached) {
                if (!record) Inert();
                else if (step) Exit(key,owner,token,false);
                else Exit(key,token);
                exits++;
            }
        }

        void National() {
            Task("Advance",player,()=>{ Task("Cache"); Task("CheckTech",player); });
            Task("Move",new CC._MoveVessels_d__203());
            Task("Tasks",new CC._ProcessTaskForces_d__173());
            Task("Navmesh",new CC._PrepareNavmeshForPlayer_d__169());
            Task("Battle",new MissionGenerator._TryGenerateBattle_d__32());
        }
        void Fleet() {
            Task("Refit",new CC._AiRefitShips_d__190(),()=>{
                Task("Create",new Ship._CreateRandom_d__571(),()=>{
                    Task("GenerateShip",new Ship._GenerateRandomShip_d__573(),()=>{
                        Task("Parts",new Ship._AddRandomPartsNew_d__591());
                        Task("Model",true); Task("Reduce"); Task("Tonnage");
                    });
                });
                Task("Clone"); Task("StartRefit");
            });
            Task("Manage",new CC._AiManageFleet_d__201(),()=>{
                Task("GenerateDesigns",new CC._GenerateRandomDesigns_d__202(),()=>Task("Predefined",player));
                Task("Build",player); Task("UpdateCost");
            });
        }

        void Oil() {
            if (fault==Fault.OtherPopup) Entry("Popup",other);
            if (fault==Fault.OffThread) {
                var thread=new Thread(()=>Entry("BeforeOil",c));
                thread.Start();
                thread.Join();
            } else if (fault!=Fault.MissingOil) Entry("BeforeOil",c);
            if (scenario=="oil") {
                var payload=new MessageBoxUI.MessageBoxQueue();
                if (fault==Fault.Callback) payload.OnConfirm=new object();
                if (fault==Fault.CloseWithCancel) payload.Cancel="Other";
                Entry("PostMessage");
                Entry("BeginMessage",payload);
                Entry("SetMessage",box,null,null,null,null);
                Entry("Popup",fault==Fault.WrongPopup?other:box);
                windows.Add(box);
                Exit("BeginMessage",box);
                Exit("PostMessage");
            }
            if (fault==Fault.FrameJump) Time.frameCount++;
            if (fault==Fault.EarlyResponse) Entry("UnexpectedResponse");
            if (fault==Fault.WrongController) CC.Instance=new CC { Pointer=new IntPtr(8) };
            Exit("BeforeOil",c);
        }
        void Terminal() {
            c.CurrentDate.turn=1;
            Oil();
            Entry("BeforeNewTurn",c);
            Entry("BeforeUi",fault==Fault.WrongUi?new Ui():ui);
            if (fault!=Fault.MissingHide) Entry("NoticeHide",fault==Fault.WrongHide?box:progress);
            windows.Remove(progress);
            Exit("NoticeHide",progress);
            Exit("BeforeUi",ui);
            Exit("BeforeNewTurn",c);
            if (fault!=Fault.MissedSave) {
                int save=Token("BeforeNoticeSave",fault==Fault.WrongSave?new GameManager():manager,
                               fault!=Fault.SaveNotForced,fault==Fault.SaveIgnored,0);
                saves++;
                manager.savePending=fault==Fault.SavePending;
                if (fault==Fault.Interrupted) return;
                Exit("BeforeNoticeSave",manager,save);
                if (fault==Fault.TwoSaves) Token("BeforeNoticeSave",manager,true,false,0);
            }
            Entry("NoticeHide",progress);
            Exit("NoticeHide",progress);
            c.turnInfo=Text;
            c.totalTurnTime=fault==Fault.ChangedTotal?Total+1:Total;
            if (fault==Fault.ChangedDate) c.CurrentDate.turn=2;
        }

        bool Traverse() {
            if (!Admit()) return false;
            for (int i=0;i<4;i++) {
                Time.frameCount=40+i;
                if (i==1) {
                    if (fault==Fault.ReplacedIterator) iterator.Pointer=new IntPtr(9);
                    if (fault==Fault.ReplacedOwner) iterator.__4__this=new CC { Pointer=new IntPtr(10) };
                    if (fault==Fault.ResumedState) iterator.__1__state=4;
                }
                int token=Token("BeforeTurn",iterator,0);
                if (token<=0 || !Alive || iterator.__1__state!=States[i]) return false;
                if (i==1) National();
                if (i==2) Fleet();
                if (i==3) Terminal();
                if (i==3 && fault==Fault.Unclosed) data.Enter("Unclosed");
                iterator.__1__state=States[i+1];
                Exit("BeforeTurn",iterator,token,i<3 || fault==Fault.TerminalYield);
                if (!Alive || ProbeHooks.Notice.Open || ProbeHooks.TurnEnded!=(i==3) ||
                    data.Depth!=0 || data.Top!=0) return false;
            }
            if (fault==Fault.ExtraStep) Token("BeforeTurn",iterator,0);
            if (fault==Fault.LateTotal) c.totalTurnTime++;
            if (fault==Fault.LatePopup) Entry("Popup",other);
            if (fault==Fault.LateProgress) ui.NextTurnWindow=other;
            int extras=arm=="terminal"?0:Work.Length;
            return Alive && ProbeHooks.CheckNotice(c) && ProbeHooks.ExpectedProgress(ui.NextTurnWindow) &&
                ProbeHooks.Notice.Quiet==(scenario=="quiet") && c.totalTurnTime==Total &&
                c.turnInfo==Text && saves==1 && accumulator==Closing && work.SequenceEqual(Work) &&
                entries==extras && exits==extras && Ledger();
        }

        bool Ledger() {
            int n=arm=="full"?21:0;
            if (data.Count!=5+n || ProbeHooks.Notice.Root!=4+n) return false;
            var field=typeof(FrameLedger).GetField("rows",BindingFlags.Instance|BindingFlags.NonPublic);
            var rows=(FrameLedger.Span[])field.GetValue(data);
            int turns=0,children=0;
            for (int i=0;i<data.Count;i++) {
                var r=rows[i];
                if (r.Start<=0 || r.Stop<r.Start || r.Frame0!=r.Frame1 || r.Bytes0>r.Bytes1 ||
                    r.Cpu0<0 || r.Cpu1<r.Cpu0) return false;
                if (r.Parent==0) {
                    if (turns>=4 || r.Kind!="Turn" || r.State!=States[turns] || r.Next!=States[turns+1] ||
                        r.Frame0!=40+turns || r.Result!=(turns==3?0:1) || r.Reported!=(turns==3?Total:0))
                        return false;
                    turns++;
                } else {
                    if (r.Parent>i || r.Parent<1) return false;
                    var parent=rows[r.Parent-1];
                    if (r.Start<parent.Start || r.Stop>parent.Stop || r.Frame0!=parent.Frame0) return false;
                    if (i==data.Count-1) {
                        if (r.Kind!="Save" || r.Parent!=4+n || r.Frame0!=43) return false;
                    } else {
                        if (children>=n || r.Kind!=Work[children] || r.Parent!=DetailParents[children]) return false;
                        children++;
                    }
                }
            }
            if (turns!=4 || children!=n) return false;
            var times=Stamps();
            var final=rows[3+n];
            var save=rows[4+n];
            // Timer and the immediately following Leave may share one clock tick.
            return final.Start<times["Oil"] && times["Save"]<save.Start && save.Stop<times["Saved"] &&
                   times["Timer"]<=final.Stop;
        }

        Dictionary<string,long> Stamps() {
            var doc=JsonSerializer.Serialize(ProbeHooks.Notice.Receipt(Total));
            using var parsed=JsonDocument.Parse(doc);
            var ticks=new Dictionary<string,long>();
            long prior=0;
            foreach (string name in Enum.GetNames(typeof(Mark))) {
                var mark=Enum.Parse<Mark>(name);
                if (scenario=="quiet" && mark>=Mark.Post && mark<Mark.OilDone) continue;
                long stamp=parsed.RootElement.GetProperty("ticks").GetProperty(name).GetInt64();
                if (stamp<=prior) throw new InvalidDataException("Reversed observation");
                ticks.Add(name,stamp);
                prior=stamp;
            }
            if (ticks.Count!=ProbeHooks.Notice.Reached) throw new InvalidDataException("Observation count");
            return ticks;
        }

        static void Write(string folder,string file,object result) {
            using var stream=new FileStream(Path.Combine(folder,file),FileMode.CreateNew,FileAccess.Write,FileShare.None);
            JsonSerializer.Serialize(stream,result);
        }
        object Emit(string root) {
            if (!Traverse()) throw new InvalidDataException("Unverified contrast");
            string folder=Path.Combine(root,scenario+"-"+arm);
            if (File.Exists(folder) || Directory.Exists(folder)) throw new IOException("Existing output");
            Directory.CreateDirectory(folder);
            var actual=ProbeHooks.Notice.Receipt(Total);
            var ordinals=new Dictionary<string,long>();
            foreach (var name in Stamps().Keys) ordinals.Add(name,ordinals.Count+1);
            var notice=JsonSerializer.Deserialize<Dictionary<string,object>>(JsonSerializer.Serialize(actual));
            notice["ticks"]=ordinals;
            if (!data.Finish(folder,"notice",2,1940,0,c.CurrentDate.turn,true,()=>{
                    if (exitProof || manager.savePending || saves!=1 || c.CurrentDate.turn!=1 ||
                        c.turnInfo!=Text || c.totalTurnTime!=Total || !gate.Owns(c.Pointer))
                        throw new InvalidDataException("Unmatched synthetic exit");
                    exitProof=true;
                }) || !exitProof || !data.Ended || data.Active) throw new InvalidDataException("No commit");
            Write(folder,"notice.json",actual);
            return new {scenario,arm,plan=inventory.Routes.Count,extra_entries=entries,extra_exits=exits,
                save_callbacks=saves,opening=Opening,closing=accumulator,work,notice};
        }
        static string Fresh(string path) {
            string folder=Path.GetFullPath(path);
            string parent=Path.GetDirectoryName(folder);
            if (parent==null || !string.Equals(Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory),parent,
                StringComparison.OrdinalIgnoreCase) || File.Exists(folder) || Directory.Exists(folder) ||
                !System.Text.RegularExpressions.Regex.IsMatch(Path.GetFileName(folder),"\\A[a-zA-Z][a-zA-Z0-9_-]{0,47}\\z"))
                throw new IOException("Choose a new simple directory inside the test build");
            PassagePolicy.CheckPath(parent);
            Directory.CreateDirectory(folder);
            PassagePolicy.CheckPath(folder);
            return folder;
        }
        static int Check() {
            int tests=0;
            foreach (string invalid in new[]{"idle","notice","detail","trace","edges",""}) {
                try { ProbeHooks.Inventory(invalid); throw new InvalidDataException("Unknown arm"); }
                catch (ArgumentException) { tests++; }
            }
            var common=ProbeHooks.Inventory("terminal").Routes;
            foreach (var arm in Arms) {
                var plan=ProbeHooks.Inventory(arm).Routes;
                foreach(var item in common) {
                    if (!plan.TryGetValue(item.Key,out var route) || !route.Equals(item.Value))
                        throw new InvalidDataException("Different common binding");
                    tests++;
                }
                foreach (var scenario in new[]{"oil","quiet"}) {
                    foreach (Fault fault in Enum.GetValues(typeof(Fault))) {
                        if (scenario=="quiet" && fault>=Fault.WrongPopup ||
                            fault==Fault.NoopRecorded && arm!="noop" ||
                            fault==Fault.DisabledFull && arm!="full") continue;
                        var trial=new Contrast(scenario,arm,fault);
                        if (trial.Traverse()!=(fault==Fault.None)) throw new InvalidDataException(
                            "Unexpected verdict "+scenario+" "+arm+" "+fault);
                        tests++;
                    }
                }
            }
            return tests;
        }
        public static int Main(string[] args) {
            try {
                if (args.Length==0) {
                    Console.WriteLine("Passed "+Check()+" offline terminal checks");
                    return 0;
                }
                if (args.Length!=2 || args[0]!="--receipt") throw new ArgumentException();
                var folder=Fresh(args[1]);
                var runs=new List<object>();
                foreach (var scenario in new[]{"oil","quiet"})
                    foreach (var arm in Arms) runs.Add(new Contrast(scenario,arm).Emit(folder));
                Write(folder,"contrast.json",new {schema=1,build=20510515,split="offline-terminal-control",
                      synthetic=true,timing_eligible=false,ticks="mark-ordinal",runs});
                Console.WriteLine("Six synthetic terminal transcripts committed");
                return 0;
            } catch (Exception e) {
                Console.Error.WriteLine(e is InvalidDataException?e.Message:"Terminal control rejected");
                return 1;
            }
        }
    }
}
