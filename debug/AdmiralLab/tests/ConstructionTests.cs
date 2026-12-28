// PERF-13. Standalone metadata-free tests. All IO is in a fresh synthetic
// fixture under the separate build directory. No test installs a patch.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using System.Threading;
using Il2Cpp;
using UnityEngine;
using Signal=AdmiralLab.ManualStart.Signal;
using Window=AdmiralLab.ManualStart.Window;
using Op=AdmiralLab.ConstructionLedger.Op;

namespace AdmiralLab {
    internal static partial class ProbeHooks {
        public static bool AprilReplay(bool oil,string error="") {
            // Empty test callbacks may finish in one clock tick. Keep their
            // artificial work distinct while remaining in one simulated frame.
            void Step() => Thread.SpinWait(40);
            Time.frameCount=42;
            var cc=CampaignController.Instance=new CampaignController {
                Pointer=new IntPtr(1),turnInfo="[NextTurn]: Date: 04/01/1920\nTotal: 120ms"
            };
            cc.CurrentDate.turn=error=="date"?1:4;
            var progress=new BasePopupWindow { Pointer=new IntPtr(2) };
            var box=new MessageBoxUI { Pointer=new IntPtr(3) };
            G.ui=new Ui {Pointer=new IntPtr(7),NextTurnWindow=progress};
            var active=BasePopupWindow.AllActivePopup;
            var queue=MessageBoxUI.Messages;
            active.Clear(); active.Add(progress); queue.Clear();
            var payload=new MessageBoxUI.MessageBoxQueue();
            TurnEnded=false;
            Gate=new ManualStart(false,cc.Pointer);
            Gate.Observe(Signal.Request,-1,Window.None,true);
            Gate.Observe(Signal.Popup,-1,Window.Progress,true);
            Gate.Observe(Signal.Returned,2,Window.Progress,true);
            Gate.Observe(Signal.Poll,0,Window.Progress,true,sourceVerified:true);
            Gate.Observe(Signal.Dispatch,-1,Window.Progress,true);
            Gate.AcceptStep(cc.Pointer,new IntPtr(5),0);
            Gate.Observe(Signal.First,-1,Window.Progress,true);
            ArmNotice(cc,G.ui.Pointer);
            Data=new FrameLedger(32,()=>Time.frameCount);
            Data.Begin();
            int id=Data.Enter("Turn",24);
            EnterRoot(id,24);
            if (error=="early") NoticePopup(box);
            BeforeOil(cc); Step();
            if (oil || error=="half") { PostMessage(); Step(); }
            if (oil) {
                if (error=="decision") payload.OnConfirm=new object();
                BeginMessage(payload); Step();
                SetMessage(box,null,null,null,null); Step();
                NoticePopup(box); Step();
                active.Add(box);
                MessageShown(box); Step();
                PostedMessage(); Step();
            }
            if (error=="queued") queue.Enqueue(payload);
            if (error=="active") active.Add(box);
            AfterOil(cc); Step();
            BeforeNewTurn(cc); Step();
            BeforeUi(G.ui); Step();
            NoticeHide(progress); Step();
            active.Remove(progress);
            NoticeHidden(progress); Step();
            if (error=="frame") Time.frameCount++;
            AfterUi(G.ui); Step();
            AfterNewTurn(cc); Step();
            BeforeNoticeSave(GameManager.Instance,error!="force",false,out int save); Step();
            AfterNoticeSave(GameManager.Instance,save); Step();
            NoticeHide(progress); Step();
            NoticeHidden(progress); Step();
            if (error=="response") UnexpectedResponse();
            if (error=="earlyTail") queue.Enqueue(payload);
            EndRoot(id,cc,false,-1);
            Data.Leave(id,0,-1,120);
            TurnEnded=true;
            if (error=="late") queue.Enqueue(payload);
            if (error=="responded") UnexpectedResponse();
            if (error=="resave") BeforeNoticeSave(GameManager.Instance,true,false,out _);
            return CheckNotice(cc);
        }
    }

    internal static class ConstructionTests {
        static int checks;
        static void Check(bool ok,[System.Runtime.CompilerServices.CallerLineNumber] int line=0) {
            if (!ok) throw new Exception("Failed construction check "+(checks+1)+" at "+line);
            checks++;
        }
        static void Reject(Action action) {
            try { action(); }
            catch (Exception ex) when (ex is InvalidDataException || ex is IOException ||
                                       ex is InvalidOperationException) { Check(true); return; }
            Check(false);
        }
        static StudyRun.Reading Position() => new StudyRun.Reading {
            Player=new IntPtr(3),Controller=new IntPtr(1),Human=true,Nation="italy",Index=2,
            Turn=3,Year=1920,Difficulty=1,Designs=1,Shared=1,Historical=false,Events=0,
            Cash=7787338240f,Capacity=.9959357380867004f,Transport=.2548842430114746f,
            Tech=50f,Training=.25f,Funding=100f
        };
        static string Command(string digest) => "C001|notice|manual|1920|3|1|"+digest+"|construction";
        static void Commands() {
            var command=Command(new string('A',64));
            foreach(string key in new[]{"C001","C009","C099"}) {
                var run=StudyRun.Parse(command.Replace("C001",key)+"\r\n");
                Check(run.Key==key && run.Mode=="notice" && run.FromTurn==3 && run.Length==1 && run.Year==1920);
            }
            foreach(var s in new[]{"C000","C100","P001","R003","Q007","C01"," C001"})
                Reject(()=>StudyRun.Parse(command.Replace("C001",s)));
            foreach(var s in new[]{command.Replace("notice","trace"),command.Replace("manual","engine"),
                command.Replace("1920","1940"),command.Replace("|3|","|0|"),command.Replace("|1|","|2|"),
                command.Replace("construction","finance"),command.Replace("|construction",""),
                command+"|x",command+"\n\n",Command(new string('a',64)),Command(new string('F',63))})
                Reject(()=>StudyRun.Parse(s));
        }
        static void Series() {
            var p=new IntPtr(1);
            var q=new IntPtr(2);
            var x=new ConstructionLedger(5);
            x.Enter(Op.Manage,2,p,0,null);
            x.Leave(Op.Manage,2,p,1,true);
            x.Enter(Op.GenerateShip,6,q,0,"bb");
            x.Leave(Op.GenerateShip,6,q,5,true,1,8);
            x.Enter(Op.GenerateShip,7,q,5,"bb");
            x.Leave(Op.GenerateShip,7,q,-1,false,2,8);
            x.Enter(Op.Manage,10,p,1,null);
            x.Leave(Op.Manage,10,p,-1,false);
            x.Enter(Op.Create,11,p,0,"private");
            x.Leave(Op.Create,11,p,-1,false,4);
            x.Finish(18,200,true);
            string text=JsonSerializer.Serialize(x.Receipt());
            using var body=JsonDocument.Parse(text);
            var rows=body.RootElement.GetProperty("rows");
            Check(!text.Contains("private") && rows.GetArrayLength()==5);
            Check(rows.EnumerateArray().Select(r=>r.GetProperty("series").GetInt32())
                  .SequenceEqual(new[]{1,2,2,1,3}));
            Check(rows[1].GetProperty("ship_type").GetString()=="bb" &&
                  rows[2].GetProperty("after_attempt").GetInt32()==2 &&
                  rows[2].GetProperty("after_limit").GetInt32()==8);
            Reject(()=>x.Finish(18,210,true));
            foreach (var bad in new Action<ConstructionLedger>[] {
                z=>z.Enter(Op.Create,2,q,0,null), z=>z.Enter(Op.GenerateShip,4,p,0,"bb"),
                z=>z.Enter(Op.Create,4,p,0,"bb"),z=>z.Enter(Op.Manage,5,q,1,null),
                z=>z.Enter(Op.Manage,4,p,2,null),z=>z.Leave(Op.Manage,2,p,-1,false),
                z=>z.Enter(Op.Create,5,IntPtr.Zero,0,null),
                z=>{var t=new Thread(()=>z.Enter(Op.Manage,4,p,1,null));t.Start();t.Join();}
            }) {
                var y=new ConstructionLedger(4);
                y.Enter(Op.Manage,2,p,0,null);
                y.Leave(Op.Manage,2,p,1,true);
                bad(y);
                Check(y.Failed && !y.Complete);
                Reject(()=>y.Receipt());
            }
            var over=new ConstructionLedger(1);
            over.Enter(Op.Manage,2,p,0,null);
            Reject(()=>over.Finish(2,20,true));
            over=new ConstructionLedger(1);
            over.Enter(Op.Manage,2,p,0,null);
            over.Leave(Op.Manage,2,p,-1,false);
            over.Enter(Op.Create,4,q,0,"dd");
            Check(over.Failed);
        }
        static void Signals() {
            foreach(var tick in new long[]{99,100,101}) {
                var owner=new IntPtr(1);
                var notice=new TerminalNotice(owner);
                Check(notice.Observe(TerminalNotice.Mark.Oil,1,24,owner,1,100,true));
                Check(notice.Observe(TerminalNotice.Mark.OilDone,1,24,owner,1,tick,true)==(tick>100));
                Check(notice.Failed==(tick<=100));
            }
            foreach(bool oil in new[]{false,true}) {
                Check(ProbeHooks.AprilReplay(oil));
                Check(ProbeHooks.QuietMap()==!oil);
                using var doc=JsonDocument.Parse(JsonSerializer.Serialize(ProbeHooks.Notice.Receipt(120)));
                var m=doc.RootElement;
                Check(m.GetProperty("ticks").EnumerateObject().Count()==(oil?19:13));
                Check(m.GetProperty("kind").GetString()==(oil?"oil-close-only":"construction-quiet"));
                foreach(var error in new[]{"early","queued","active","frame","response","force",
                                           "date","earlyTail","responded","resave"})
                    Check(!ProbeHooks.AprilReplay(oil,error));
                if (!ProbeHooks.AprilReplay(oil,"late"))
                    throw new Exception("Late queue invalidated after "+ProbeHooks.Notice.Reached+" stamps");
                Check(!ProbeHooks.QuietMap());
            }
            Check(!ProbeHooks.AprilReplay(true,"decision"));
            Check(!ProbeHooks.AprilReplay(false,"half"));
        }
        static void Detached() {
            string root=Directory.CreateDirectory(Path.Combine(AppContext.BaseDirectory,
                "artificial-"+Guid.NewGuid().ToString("N"))).FullName;
            string approved=Path.Combine(root,"case.bin"),save=Path.Combine(root,"save_2.bin");
            File.WriteAllBytes(approved,new byte[2204681]);
            File.Copy(approved,save);
            var run=StudyRun.Parse(Command(PassagePolicy.Digest(approved)));
            run.Source=save;
            run.Folder=Directory.CreateDirectory(Path.Combine(root,"evidence")).FullName;
            typeof(StudyRun).GetField("approved",BindingFlags.NonPublic|BindingFlags.Instance).SetValue(run,approved);
            var good=Position();
            foreach (var pair in new (string,object)[]{("Player",IntPtr.Zero),("Controller",IntPtr.Zero),
                ("Nation","germany"),("Human",false),("Difficulty",0),("Historical",true),
                ("Transport",.0039037466f),("Capacity",1f),("Cash",MathF.BitIncrement(good.Cash)),
                ("Training",.24f),("Tech",49f),("Funding",99f),("Index",1),("Year",1940),
                ("Turn",0),("Designs",2),("Shared",0)}) {
                object item=good;
                typeof(StudyRun.Reading).GetField(pair.Item1).SetValue(item,pair.Item2);
                Reject(()=>run.BeginMonth((StudyRun.Reading)item));
            }
            var output=run.BeginMonth(good);
            Check(Path.GetFileName(output)=="m004" && run.StillReady(good,true));
            var changed=good;
            changed.Controller=new IntPtr(2);
            Reject(()=>run.SameState(changed));
            File.WriteAllText(approved,"changed");
            Reject(()=>run.StillReady(good,true));
            File.Copy(save,approved,true);
            Check(ProbeHooks.AprilReplay(false));
            run.RecordNotice(ProbeHooks.Notice,120);
            run.Construction.Enter(Op.Manage,1,new IntPtr(4),0,null);
            run.Construction.Leave(Op.Manage,1,new IntPtr(4),-1,false);
            run.Construction.Finish(Time.frameCount,ProbeHooks.Data.Ticks,true);
            File.WriteAllText(save,"synthetic exit");
            var after=good;
            after.Turn=4;
            after.Cash=42;
            after.Capacity=1.01f;
            Check(ProbeHooks.Data.Finish(output,"notice",2,1920,3,4,true,
                ()=>run.SaveArrival(after,CampaignController.Instance.turnInfo,120)));
            run.CommitMonth();
            run.Close("limit");
            using var close=JsonDocument.Parse(File.ReadAllBytes(Path.Combine(run.Folder,"observer.json")));
            Check(close.RootElement.GetProperty("construction").GetProperty("map_ready").GetBoolean());
            Check(close.RootElement.GetProperty("notice_steps").GetInt32()==13);
            Reject(()=>run.BeginMonth(good));
            var partial=Directory.CreateDirectory(Path.Combine(root,"partial")).FullName;
            Check(ProbeHooks.AprilReplay(false));
            Check(!ProbeHooks.Data.Finish(partial,"notice",2,1920,3,4,true,
                ()=>throw new InvalidDataException("failed save")));
            using var meta=JsonDocument.Parse(File.ReadAllBytes(Path.Combine(partial,"meta.json")));
            Check(!meta.RootElement.GetProperty("complete").GetBoolean());
        }
        public static void Main() {
            Commands(); Series(); Signals(); Detached();
            Console.WriteLine("Passed "+checks+" construction observer checks");
        }
    }
}
