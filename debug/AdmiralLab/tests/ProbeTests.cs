// PERF-10. Standalone Windows checks, using only generated data beside the test assembly.
// No profile discovery, live product checks, game assemblies or plugin initialization.
using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Threading;
using AdmiralLab;
using Signal = AdmiralLab.ManualStart.Signal;
using Window = AdmiralLab.ManualStart.Window;

internal static class ProbeTests
{
    static int checks;
    static string root;
    static readonly string Digest = PassagePolicy.Label("synthetic opening");
    static readonly string[] Columns = ("id parent kind nation state attempt limit flags start stop " +
        "cpu0 cpu1 bytes0 bytes1 result next reported frame0 frame1").Split(' ');

    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern bool CreateHardLink(string link, string existing, IntPtr reserved);

    static void Check(bool ok, string rule) {
        if (!ok) throw new InvalidOperationException("Failed " + rule);
        checks++;
    }

    static void Reject<T>(Action action, string rule) where T : Exception {
        try { action(); }
        catch (T) { checks++; return; }
        throw new InvalidOperationException("Expected rejection of " + rule);
    }

    static string Fresh(string name) {
        string path = Path.Combine(root, name);
        Check(!File.Exists(path) && !Directory.Exists(path), "fresh fixture");
        return Directory.CreateDirectory(path).FullName;
    }

    static void Requests() {
        foreach (string key in new[]{"P777", "Q010", "R999"})
        foreach (string mode in new[]{"trace", "edges", "detail", "idle"}) {
            Reject<InvalidDataException>(()=>StudyRun.Parse($"{key}|{mode}|engine|1940|0|1|{Digest}\r\n"),
                                         "retired engine request");
            foreach (int length in new[]{1,9,10,19,20,29,30}) {
                var manual = StudyRun.Parse($"{key}|{mode}|manual|1940|0|{length}|{Digest}\r\n");
                Check(manual.Mode == mode && manual.Key == key && manual.Opening == Digest &&
                      manual.Year == 1940 && manual.FromTurn == 0 && manual.Length == length, "manual range");
            }
        }
        var valid = "P100|trace|manual|1940|0|1|" + Digest;
        foreach (var command in new[]{null, "", " ", valid+"|extra", valid+"\n"+valid, " "+valid,
                                      valid+"\n\n",valid+"\r\n\r\n",valid+"\r",
                                      valid+" ", valid+new string('\r',193), valid.Substring(1)})
            Reject<InvalidDataException>(() => StudyRun.Parse(command), "malformed command");
        var invalid = new[] {
            new[]{"P00","p123","S123","P1234","P12\n","../P123","P\u0661\u0662\u0663"},
            new[]{"skip-opening","Trace","unknown","trace\n",""},
            new[]{"forced","Engine","engine","engine ","manual ",""},
            new[]{"1939","01940","1940\n"},
            new[]{"-1","1","00","0\n"},
            new[]{"0","-1","+1","01","31"},
            new[]{Digest.ToLowerInvariant(),Digest.Substring(1),Digest+"A",new string('G',64),""}
        };
        for (int i=0; i<invalid.Length; ++i)
            foreach (var bad in invalid[i]) {
                var fields = valid.Split('|');
                fields[i] = bad;
                Reject<InvalidDataException>(()=>StudyRun.Parse(string.Join("|", fields)), "invalid field "+i);
            }
        foreach (string length in new[]{"0","31","001","1.0"," 2","99999999999"})
            Reject<InvalidDataException>(()=>StudyRun.Parse($"Q123|idle|manual|1940|0|{length}|{Digest}"),
                                         "unbounded manual request");
        Check(StudyRun.Slot == 2, "isolated slot");
    }

    const string timer="[NextTurn]: Date: 01/01/1940\r\nSave: 2ms\r\nTotal: 12ms\r\n";
    static StudyRun Plan(string name,int length=3) {
        var plan=StudyRun.Parse($"P901|trace|manual|1940|0|{length}|{Digest}");
        plan.Source=Path.Combine(Fresh(name+"-slot"),"save_2.bin");
        plan.Folder=Fresh(name+"-evidence");
        Write(plan,"synthetic opening");
        return plan;
    }
    static void Write(StudyRun plan,string text) =>
        File.WriteAllText(plan.Source,text,new UTF8Encoding(false));
    static StudyRun.Reading Reading(int turn=0,int pending=0) => new StudyRun.Reading {
        Controller=new IntPtr(11),Player=new IntPtr(12),Index=StudyRun.Slot,
        Year=1940,Turn=turn,Difficulty=0,Designs=1,Shared=1,Human=true,Nation="germany",
        Events=pending,Cash=turn==0 ? 5057259520f : 8124066816f,Tech=50f,Training=.25f,
        Transport=0f,Capacity=turn==0 ? 1f : .99f,Funding=turn==0 ? 100f : 90f
    };
    static string Complete(StudyRun plan,int pending=0) {
        int from=plan.Completed;
        var before=Reading(from);
        var after=Reading(from+1,pending);
        string folder=plan.BeginMonth(before);
        Check(plan.StillReady(before),"unchanged admitted position");
        var ledger=new FrameLedger(2);
        ledger.Begin();
        int turn=ledger.Enter("Turn",0);
        ledger.Leave(ledger.Enter("Save"));
        ledger.Leave(turn,0,-1,12);
        Write(plan,"autosave "+(from+1));
        string phases=timer.Replace("01/01/1940",new DateTime(1940,1,1).AddMonths(from)
                                    .ToString("MM/dd/yyyy",CultureInfo.InvariantCulture));
        Check(ledger.Finish(folder,plan.Mode,StudyRun.Slot,1940,from,from+1,true,
               ()=>plan.SaveArrival(after,phases,12)),"typed month receipt");
        plan.CommitMonth();
        Check(plan.Completed==from+1 && plan.LastExit==PassagePolicy.Digest(plan.Source),"stored next digest");
        return folder;
    }
    static JsonElement Receipt(string folder,string name) {
        using var doc=JsonDocument.Parse(File.ReadAllBytes(Path.Combine(folder,name)));
        return doc.RootElement.Clone();
    }

    static void ManualEvidence() {
        StudyRun.CheckTimer(timer,12);
        StudyRun.CheckTimer(timer.Replace("\r","").TrimEnd(),12);
        Reject<InvalidDataException>(()=>StudyRun.CheckTimer(timer,13),"inconsistent measured total");
        foreach (string bad in new[] {null,"","Total: 12ms","[NextTurn]: Date: 01/01/1940\nSave: 2ms",
                                     timer+"unfinished",timer.Replace("12ms","-12ms")})
            Reject<InvalidDataException>(()=>StudyRun.CheckTimer(bad,12),"missing or truncated timer");
        var plan=Plan("manual");
        Check(plan.ReadOpening(0)==Digest,"approved turn zero");
        Reject<InvalidDataException>(()=>plan.ReadOpening(1),"stale opening after turn zero");
        Reject<InvalidDataException>(()=>plan.ReadOpening(-1),"negative turn");
        string first=Complete(plan);
        Reject<InvalidDataException>(()=>plan.ReadOpening(0),"replaced initial save");
        Reject<InvalidDataException>(()=>plan.ReadOpening(3),"past run limit");
        string next=plan.LastExit;
        Check(next==plan.ReadOpening(1) && next==PassagePolicy.Digest(Path.Combine(first,"exit.bin")),
              "receipt matches archived exit");
        Write(plan,"unrelated save");
        Reject<InvalidDataException>(()=>plan.BeginMonth(Reading(1)),"different second opening");
        Write(plan,"synthetic opening");
        Reject<InvalidDataException>(()=>plan.ReadOpening(1),"reverted opening");
        Write(plan,"autosave 1");
        string extra=Path.Combine(Path.GetDirectoryName(plan.Source),"save_1.bin");
        File.WriteAllText(extra,"unexpected slot");
        Reject<InvalidDataException>(()=>plan.ReadOpening(1),"new slot before turn");
        File.Delete(extra);
        string second=plan.BeginMonth(Reading(1));
        string feb=timer.Replace("01/01","02/01");
        Reject<InvalidDataException>(()=>plan.SaveArrival(Reading(2),feb,12),"stale later autosave");
        Write(plan,"autosave 2");
        Reject<InvalidDataException>(()=>plan.SaveArrival(Reading(2),timer,12),"stale prior timer");
        File.WriteAllText(extra,"unexpected slot");
        Reject<InvalidDataException>(()=>plan.SaveArrival(Reading(2),feb,12),"new slot on exit");
        File.Delete(extra);
        string copy=Path.Combine(second,"exit.bin");
        Reject<IOException>(()=>StudyRun.CopyVerified(plan.Source,copy,next),"changed between checks");
        Check(!File.Exists(copy),"no rejected snapshot");
        Write(plan,"autosave 1");

        string clean=Fresh("terminal"), failed=Fresh("exit-failed");
        var ledger=new FrameLedger(2);
        ledger.Begin();
        int turn=ledger.Enter("Turn",19);
        ledger.Leave(ledger.Enter("Save"));
        ledger.Leave(turn,0);
        int saves=0;
        bool ok=ledger.Finish(clean,"trace",2,1940,0,1,true,()=>{
            Check(!ledger.Active && !File.Exists(Path.Combine(clean,"meta.json")),"commit metadata last");
            saves++;
        });
        Check(ok && saves==1,"terminal turn with nested child");
        var stale=new FrameLedger(1);
        stale.Begin();
        stale.Leave(stale.Enter("Turn"),0);
        Reject<InvalidDataException>(()=>stale.Finish(failed,"trace",2,1940,1,2,true,
            ()=>plan.SaveArrival(Reading(2),feb,12)),"exit write rejected");
        Check(!File.Exists(Path.Combine(failed,"meta.json")),"no complete receipt after failed snapshot");
        var wrongDate=new FrameLedger(1);
        wrongDate.Begin();
        wrongDate.Leave(wrongDate.Enter("Turn"),0);
        Check(!wrongDate.Finish(Fresh("skipped-turn"),"trace",2,1940,0,2,true,()=>saves++) &&
              saves==1,"skip invalid exit without calling snapshot writer");
        var partial=new FrameLedger(1);
        partial.Begin();
        partial.Leave(partial.Enter("Turn"),1);
        Finish(partial,"pending-turn",false);
        var empty=new FrameLedger(1);
        empty.Begin();
        Finish(empty,"absent-turn",false);
    }

    static void CampaignGuards() {
        var plan=Plan("changed");
        foreach (string field in new[]{"Controller","Player","Index","Year","Turn","Difficulty","Designs",
                                       "Shared","Historical","Human","Nation","Events","Cash","Tech",
                                       "Training","Transport","Capacity","Funding"}) {
            object r=Reading();
            var property=typeof(StudyRun.Reading).GetField(field);
            object invalid;
            if (property.FieldType==typeof(IntPtr)) invalid=IntPtr.Zero;
            else if (property.FieldType==typeof(bool)) invalid=!(bool)property.GetValue(r);
            else if (property.FieldType==typeof(string)) invalid="other";
            else if (property.FieldType==typeof(int)) invalid=-1;
            else invalid=float.NaN;
            property.SetValue(r,invalid);
            Reject<InvalidDataException>(()=>plan.BeginMonth((StudyRun.Reading)r),"reject initial "+field);
        }
        var cash=Reading(); cash.Cash=5057259008f;
        Reject<InvalidDataException>(()=>plan.BeginMonth(cash),"other financial position");
        var funding=Reading(); funding.Funding=90f;
        Reject<InvalidDataException>(()=>plan.BeginMonth(funding),"other initial army spending");
        var tech=Reading(); tech.Tech=51f;
        Reject<InvalidDataException>(()=>plan.BeginMonth(tech),"other initial research");
        var historical=Reading(); historical.Historical=true;
        Reject<InvalidDataException>(()=>plan.BeginMonth(historical),"historical AI opening");
        var cap=Reading(); cap.Capacity=.98f;
        Reject<InvalidDataException>(()=>plan.BeginMonth(cap),"other initial capacity");
        Check(!Directory.EnumerateFileSystemEntries(plan.Folder).Any(),"no rejected input receipt");
        string folder=plan.BeginMonth(Reading());
        Reject<InvalidDataException>(()=>plan.StillReady(cash),"changed cash while armed");
        Write(plan,"changed while waiting");
        Reject<InvalidDataException>(()=>plan.StillReady(Reading()),"new slot contents while armed");
        var wrong=Reading(1); wrong.Controller=new IntPtr(99);
        Reject<InvalidDataException>(()=>plan.SaveArrival(wrong,timer,12),"other controller");
        wrong=Reading(1); wrong.Player=new IntPtr(23);
        Reject<InvalidDataException>(()=>plan.SaveArrival(wrong,timer,12),"other player");
        wrong=Reading(1); wrong.Shared=0;
        Reject<InvalidDataException>(()=>plan.SaveArrival(wrong,timer,12),"altered design settings");
        wrong=Reading(1); wrong.Historical=true;
        Reject<InvalidDataException>(()=>plan.SaveArrival(wrong,timer,12),"historical AI at arrival");
        wrong=Reading(1); wrong.Tech=49;
        Reject<InvalidDataException>(()=>plan.SaveArrival(wrong,timer,12),"altered spending");
        Reject<InvalidDataException>(()=>plan.SaveArrival(Reading(2),timer,12),"skipped date");
        Reject<InvalidDataException>(()=>plan.SaveArrival(Reading(1),timer+timer,12),"duplicate timer");
        Check(!File.Exists(Path.Combine(folder,"exit.bin")),"no rejected arrival snapshot");
    }

    static void ManualTransitions() {
        var owner=Reading().Controller;
        var iterator=new IntPtr(100);
        var other=new IntPtr(200);
        ManualStart Request(bool idle=false) {
            var g=new ManualStart(idle,owner);
            g.Observe(Signal.Poll,-1,Window.None,true);
            g.Observe(Signal.Request,-1,Window.None,true);
            return g;
        }
        ManualStart Delayed(bool idle=false) {
            var g=Request(idle);
            g.Observe(Signal.Popup,-1,Window.Progress,true);
            g.Observe(Signal.Returned,2,Window.Progress,true);
            return g;
        }
        ManualStart Verified(bool idle=false) {
            var g=Delayed(idle);
            g.Observe(Signal.Poll,2,Window.Progress,true);
            g.Observe(Signal.Poll,1,Window.Progress,true);
            g.Observe(Signal.Poll,0,Window.Progress,true,sourceVerified:true);
            return g;
        }
        ManualStart Scheduled(bool idle=false) {
            var g=Verified(idle);
            g.Observe(Signal.Dispatch,-1,Window.Progress,true);
            return g;
        }
        void Failed(ManualStart g,string reason) {
            Check(g.Failed && !g.Started && !g.NeedsProof,reason);
            g.Observe(Signal.Poll,-1,Window.None,true);
            g.Observe(Signal.Request,-1,Window.None,true);
            Check(g.Failed && !g.Started,"latched "+reason);
        }
        Check(Delayed().NeedsProof && !Verified().NeedsProof && !Scheduled().Started,
              "needs proof before dispatch and first step after dispatch");
        foreach (bool running in new[]{false,true}) {
            var g=Scheduled();
            Check(g.AcceptStep(owner,iterator,0),"initial step has admitted owner");
            g.Observe(Signal.First,-1,Window.Progress,true,running);
            Check(g.Started && g.AcceptStep(owner,iterator,18),"first step before or after handle assigned");
            g.Observe(Signal.Poll,-1,Window.None,false,true);
            g.Observe(Signal.Popup,-1,Window.Progress,false,true);
            Check(g.Started,"game-owned changes during running do not revalidate the opening");
            Check(!g.AcceptStep(owner,other,19),"foreign continuation iterator");
            Failed(g,"iterator changed");
        }
        var idleGate=Scheduled(true);
        foreach (var signal in new[]{Signal.Poll,Signal.Popup}) {
            var during=Scheduled(true);
            Check(during.LastObservation==null,"no false rejection detail");
            during.Observe(signal,-1,Window.Other,true,true);
            Failed(during,"reject modal while running "+signal);
            Check(during.LastObservation=="Running/"+signal+"/-1/Other/1","first modal signal retained");
        }
        Check(idleGate.Started,"idle admission does not require timing hooks");
        idleGate.Observe(Signal.Dispatch,-1,Window.Progress,true);
        Failed(idleGate,"second controller dispatch in idle");
        var gate=new ManualStart(false,IntPtr.Zero);
        Failed(gate,"no admitted controller");
        foreach (var signal in new[]{Signal.Popup,Signal.Poll,Signal.Dispatch}) {
            gate=new ManualStart(false,owner);
            gate.Observe(signal,-1,Window.Other,true);
            Failed(gate,"unexpected modal or dispatch while waiting "+signal);
        }
        gate=new ManualStart(false,owner);
        gate.Observe(Signal.Request,-1,Window.None,false);
        Failed(gate,"confirmed continuation or foreign UI");
        gate=new ManualStart(false,owner);
        gate.Observe(Signal.Poll,-1,Window.None,true,true);
        Failed(gate,"running handle without manual action");
        gate=Request();
        gate.Observe(Signal.Popup,-1,Window.Other,true);
        Failed(gate,"warning shown then cancelled before next frame");
        gate=Request();
        gate.Observe(Signal.Returned,-1,Window.None,true);
        Failed(gate,"request returned without progress");
        gate=Request();
        gate.Observe(Signal.Returned,2,Window.Progress,true);
        Failed(gate,"missing progress Show callback");
        gate=Request();
        gate.Observe(Signal.Popup,-1,Window.Progress,true);
        gate.Observe(Signal.Returned,2,Window.Other,true);
        Failed(gate,"stacked popup on return");
        gate=Delayed();
        gate.Observe(Signal.Request,-1,Window.None,true);
        Failed(gate,"second click");
        gate=Delayed();
        gate.Observe(Signal.Poll,1,Window.Progress,true);
        gate.Observe(Signal.Poll,2,Window.Progress,true);
        Failed(gate,"regressed countdown");
        gate=Delayed();
        gate.Observe(Signal.Poll,-1,Window.None,true);
        Failed(gate,"cancelled countdown");
        gate=Delayed();
        gate.Observe(Signal.Poll,0,Window.Progress,true);
        Failed(gate,"no final source proof");
        gate=Delayed();
        gate.Observe(Signal.Dispatch,-1,Window.Progress,true);
        Failed(gate,"skipped zero-delay poll");
        gate=Verified();
        gate.Observe(Signal.Popup,-1,Window.Other,true);
        Failed(gate,"popup after last poll");
        gate=Verified();
        gate.Observe(Signal.Dispatch,-1,Window.Progress,gate.Owns(other));
        Failed(gate,"controller switched before dispatch");
        gate=Scheduled();
        gate.Observe(Signal.First,-1,Window.Progress,true);
        Failed(gate,"first step has no iterator");
        gate=Scheduled();
        Check(gate.AcceptStep(owner,iterator,0),"read current controller");
        gate.Observe(Signal.First,-1,Window.Progress,false,true);
        Failed(gate,"ineligible first frame even with running handle");
        gate=Scheduled();
        Check(!gate.AcceptStep(owner,iterator,1),"foreign continuation at activation");
        gate=Scheduled();
        Check(!gate.AcceptStep(other,iterator,0),"foreign controller at activation");
        gate=Scheduled();
        Check(gate.AcceptStep(owner,iterator,0),"admit first before duplicate");
        gate.Observe(Signal.First,-1,Window.Progress,true);
        Check(!gate.AcceptStep(owner,iterator,0),"duplicate first step");
    }

    static void FinalOpeningProof() {
        var plan=Plan("proof");
        string folder=plan.BeginMonth(Reading());
        Check(plan.StillReady(Reading(),true),"complete proof of unchanged position");
        var changed=Reading(); changed.Player=new IntPtr(13);
        Reject<InvalidDataException>(()=>plan.SameState(changed),"player changed in first callback");
        changed=Reading(); changed.Controller=new IntPtr(20);
        Reject<InvalidDataException>(()=>plan.SameState(changed),"controller changed in first callback");
        var stamp=File.GetLastWriteTimeUtc(plan.Source);
        Write(plan,"synthetic openinX");
        File.SetLastWriteTimeUtc(plan.Source,stamp);
        Check(plan.StillReady(Reading()),"size and timestamp alone are insufficient");
        Reject<InvalidDataException>(()=>plan.StillReady(Reading(),true),"same-size substituted save");
        Write(plan,"synthetic opening");
        File.SetLastWriteTimeUtc(plan.Source,stamp);
        File.AppendAllText(Path.Combine(folder,"input.json")," ");
        Reject<InvalidDataException>(()=>plan.StillReady(Reading(),true),"armed receipt tampered");
        File.Move(plan.Source,plan.Source+".removed");
        Check(plan.SameState(Reading()),"callback validates memory without file access");
        plan=Plan("other-slot-before-start");
        plan.BeginMonth(Reading());
        File.WriteAllText(Path.Combine(Path.GetDirectoryName(plan.Source),"save_0.bin"),"new");
        Reject<InvalidDataException>(()=>plan.StillReady(Reading(),true),"new slot after admission");
        plan=Plan("prior-after-admission");
        string prior=Complete(plan);
        plan.BeginMonth(Reading(1));
        Check(plan.StillReady(Reading(1),true),"valid prior receipt at final poll");
        File.AppendAllText(Path.Combine(prior,"phases.txt")," ");
        Reject<InvalidDataException>(()=>plan.StillReady(Reading(1),true),"tampered prior receipt before dispatch");
    }

    static void MonthChain() {
        var plan=Plan("bound",30);
        string first=Complete(plan);
        var data=Receipt(first,"input.json");
        Check(data.GetProperty("schema").GetInt32()==2 && data.GetProperty("opening").GetString()==Digest &&
              data.GetProperty("tech_percent").GetSingle()==50f && data.GetProperty("cash").GetSingle()==5057259520f &&
              data.GetProperty("training").GetSingle()==.25f && data.GetProperty("transport").GetSingle()==0f &&
              data.GetProperty("army_funding_percent").GetSingle()==100f &&
              !data.TryGetProperty("Controller",out _) && !data.TryGetProperty("digest",out _),"bounded input");
        var prior=Receipt(first,"exit.json");
        Check(prior.GetProperty("cash").GetSingle()==8124066816f &&
              prior.GetProperty("opening").GetString()==Digest && prior.GetProperty("events").GetInt32()==0,
              "arrival cash survives round trip");
        var r=Reading(1); r.Funding=100;
        Reject<InvalidDataException>(()=>plan.BeginMonth(r),"unexplained army adjustment");
        r=Reading(1); r.Historical=true;
        Reject<InvalidDataException>(()=>plan.BeginMonth(r),"historical AI after first capture");
        r=Reading(1); r.Capacity=1;
        Reject<InvalidDataException>(()=>plan.BeginMonth(r),"unexplained capacity change");
        r=Reading(1); r.Cash=0;
        Reject<InvalidDataException>(()=>plan.BeginMonth(r),"unexplained cash change");
        r=Reading(1); r.Player=new IntPtr(99);
        Reject<InvalidDataException>(()=>plan.BeginMonth(r),"reloaded player");
        r=Reading(1); r.Controller=new IntPtr(88);
        Reject<InvalidDataException>(()=>plan.BeginMonth(r),"reloaded controller");
        foreach (string file in new[]{"input.json","exit.bin","exit.json","meta.json","slices.tsv","phases.txt"}) {
            string path=Path.Combine(first,file);
            var good=File.ReadAllBytes(path);
            File.AppendAllText(path,"mutated");
            Reject<InvalidDataException>(()=>plan.BeginMonth(Reading(1)),"changed prior "+file);
            File.WriteAllBytes(path,good);
        }
        Check(!Directory.Exists(Path.Combine(plan.Folder,"m002")),"no month on chain failure");
        for (int month=2;month<=30;month++) {
            string folder=Complete(plan);
            var input=Receipt(folder,"input.json");
            Check(input.GetProperty("turn").GetInt32()==month-1 &&
                  input.GetProperty("opening").GetString()==prior.GetProperty("digest").GetString(),
                  "linked consecutive month");
            prior=Receipt(folder,"exit.json");
        }
        Reject<InvalidDataException>(()=>plan.BeginMonth(Reading(30)),"month 31 refused");
        plan.Close("limit");
        var proof=Receipt(plan.Folder,"observer.json");
        Check(proof.GetProperty("schema").GetInt32()==2 && proof.GetProperty("version").GetString()==StudyRun.Version &&
              proof.GetProperty("completed").GetInt32()==30 && proof.GetProperty("requested").GetInt32()==30 &&
              proof.GetProperty("last_exit").GetString()==plan.LastExit &&
              proof.GetProperty("opening").GetString()==Digest && !proof.GetProperty("interrupted").GetBoolean() &&
              proof.GetProperty("reason").GetString()=="limit","bound reached");
        Reject<InvalidOperationException>(()=>plan.Close("interrupted"),"stop cannot be overwritten");

        var rollback=Plan("rollback");
        Complete(rollback); Complete(rollback); rollback.BeginMonth(Reading(2));
        Write(rollback,"autosave 1");
        Reject<InvalidDataException>(()=>rollback.SaveArrival(Reading(3),timer.Replace("01/01","03/01"),12),
                                     "cannot recycle earlier month");
    }

    static void StopReceipts() {
        var pending=Plan("pending");
        Check(pending.BeginMonth(Reading(0,1))==null && pending.Pending,"initial event stops admission");
        Reject<InvalidDataException>(()=>pending.BeginMonth(Reading()),"cannot clear earlier decision");
        pending.Close("pending decisions");
        Check(!Directory.Exists(Path.Combine(pending.Folder,"m001")),"no observation on pending opening");
        var arrived=Plan("arrived",1);
        string month=Complete(arrived,2);
        Check(arrived.Pending && Receipt(month,"exit.json").GetProperty("events").GetInt32()==2,
              "preserve decision at arrival");
        Reject<InvalidDataException>(()=>arrived.Close("limit"),"decision before limit");
        arrived.Close("pending decisions");
        Check(File.ReadAllText(Path.Combine(arrived.Folder,"stop.txt"))=="pending decisions","decision stop");
        var blocked=Plan("blocked");
        Complete(blocked,1);
        Reject<InvalidDataException>(()=>blocked.BeginMonth(Reading(1)),"pending response forbids re-arm");
        var waiting=Plan("waiting");
        waiting.BeginMonth(Reading());
        Check(!waiting.StillReady(Reading(0,1)) && !waiting.StillReady(Reading()),"pending stays latched");
        Reject<InvalidOperationException>(()=>waiting.SaveArrival(Reading(1),timer,12),"no disputed arrival");
        var partial=Plan("interrupted");
        Complete(partial);
        string folder=partial.BeginMonth(Reading(1));
        Reject<InvalidDataException>(()=>partial.Close("limit"),"false limit");
        partial.Close("interrupted");
        var proof=Receipt(partial.Folder,"observer.json");
        Check(proof.GetProperty("interrupted").GetBoolean() && proof.GetProperty("completed").GetInt32()==1 &&
              proof.GetProperty("last_exit").GetString()==partial.LastExit &&
              File.Exists(Path.Combine(folder,"input.json")) && !File.Exists(Path.Combine(folder,"meta.json")),
              "partial evidence retained");
        Reject<InvalidOperationException>(()=>partial.SaveArrival(Reading(2),timer,12),"closed session");
        var early=Plan("early");
        early.Close("interrupted");
        Check(Receipt(early.Folder,"observer.json").GetProperty("last_exit").ValueKind==JsonValueKind.Null,
              "no invented terminal digest");
        foreach (var target in new[]{"stop.txt","observer.json"}) {
            var collision=Plan("stop-"+target);
            File.WriteAllText(Path.Combine(collision.Folder,target),"original");
            Reject<IOException>(()=>collision.Close("interrupted"),"cannot reuse "+target);
            Check(Directory.GetFiles(collision.Folder).Length==1 &&
                  File.ReadAllText(Path.Combine(collision.Folder,target))=="original","exclusive stop evidence");
        }
    }

    static void Paths() {
        string input = Fresh("input"), evidence = Fresh("evidence");
        Check(!PassagePolicy.PrivateLocation(input, evidence, root), "unrecognized locations");
        Check(!PassagePolicy.SamePath("save_2.bin", Path.Combine(input, "save_2.bin")), "relative alias");
        var plan = StudyRun.Parse($"R011|trace|manual|1940|0|3|{Digest}");
        plan.Folder = evidence;
        plan.Source = Path.Combine(input, "save_2.bin");
        Reject<FileNotFoundException>(()=>plan.SourceMatches(), "missing source");
        File.WriteAllText(plan.Source, "synthetic opening", new UTF8Encoding(false));
        Check(plan.SourceMatches(), "single detached source");
        File.WriteAllText(plan.Source, "altered");
        Check(!plan.SourceMatches(), "altered source");
        File.WriteAllText(plan.Source, "synthetic opening", new UTF8Encoding(false));
        string extra = Path.Combine(input, "save_3.bin");
        File.WriteAllText(extra,"second slot");
        Check(!plan.SourceMatches(), "extra slot");
        File.Delete(extra);
        Reject<InvalidOperationException>(()=>plan.Output(0), "pre-run month");
        Reject<InvalidOperationException>(()=>plan.Output(4), "post-run month");
        string first = plan.Output(1);
        Check(first == Path.Combine(evidence,"m001") && Directory.Exists(first), "first output");
        Reject<IOException>(()=>plan.Output(1), "reused month");
        File.WriteAllText(Path.Combine(evidence,"m002"),"untouched");
        Reject<IOException>(()=>plan.Output(2), "file occupying month directory");
        string last = plan.Output(3);
        Check(Directory.Exists(last) && last != first, "last legal month");
        string copied = Path.Combine(first, "exit.bin");
        StudyRun.CopyVerified(plan.Source, copied);
        Check(PassagePolicy.Digest(copied)==Digest, "verified copy");
        File.WriteAllText(copied, "preserve");
        Reject<IOException>(()=>StudyRun.CopyVerified(plan.Source,copied), "reused destination");
        Check(File.ReadAllText(copied)=="preserve" && plan.SourceMatches(), "originals intact");
        plan.Folder=Path.Combine(root,"missing-parent");
        Reject<IOException>(()=>plan.Output(1), "missing evidence parent");
        Check(!Directory.Exists(plan.Folder), "no implicit evidence root");
        plan.Folder=evidence;

        // The aliases and their targets point exclusively at generated data.
        string alias = Path.Combine(last, "alias.bin");
        if (CreateHardLink(alias, plan.Source, IntPtr.Zero)) {
            Reject<IOException>(()=>StudyRun.Independent(alias), "hard link");
            Reject<IOException>(()=>plan.SourceMatches(), "hard-linked original");
            Reject<IOException>(()=>StudyRun.CopyVerified(alias,Path.Combine(last,"copy.bin")), "linked input");
            Check(!File.Exists(Path.Combine(last,"copy.bin")), "no copy from hard link");
            File.Delete(alias);
            Check(plan.SourceMatches(), "last remaining name is independent");
        } else {
            int error = Marshal.GetLastWin32Error();
            if (error!=1 && error!=5 && error!=50 && error!=1314)
                throw new IOException("Unexpected hard-link test error "+error);
            Console.WriteLine("Hard link unavailable on this filesystem ("+error+")");
        }
        string link = Path.Combine(last,"linked-directory");
        try {
            Directory.CreateSymbolicLink(link, input);
        } catch (UnauthorizedAccessException) {
            Console.WriteLine("Directory link unavailable under current permissions");
            return;
        } catch (IOException ex) when ((ex.HResult & 0xffff)==1314 || (ex.HResult & 0xffff)==50) {
            Console.WriteLine("Directory link unavailable ("+(ex.HResult & 0xffff)+")");
            return;
        }
        try {
            Reject<IOException>(()=>PassagePolicy.CheckPath(link), "redirected directory");
            Reject<IOException>(()=>StudyRun.Independent(Path.Combine(link,"save_2.bin")), "redirected parent");
            plan.Folder=link;
            Reject<IOException>(()=>plan.Output(1), "redirected evidence parent");
            Reject<IOException>(()=>StudyRun.CopyVerified(plan.Source,Path.Combine(link,"copy.bin")),
                                 "redirected destination parent");
            var ledger = new FrameLedger(1);
            ledger.Begin();
            Reject<IOException>(()=>ledger.Finish(link,"trace",2,1940,0,1,true), "redirected trace folder");
            Check(!Directory.Exists(Path.Combine(input,"m001")) && !File.Exists(Path.Combine(input,"copy.bin"))
                  && !File.Exists(Path.Combine(input,"slices.tsv")) && !File.Exists(Path.Combine(input,"meta.json")),
                  "no write through rejected parent");
        } finally { Directory.Delete(link); }
        Check(plan.SourceMatches(), "link removal preserved target");
    }

    static JsonElement Finish(FrameLedger ledger, string name, bool expected, bool complete=true, string mode="trace") {
        string folder = Fresh(name);
        ledger.Finish(folder,mode,StudyRun.Slot,1940,0,1,complete);
        Check(!ledger.Active && ledger.Ended, "one-use ledger finalized");
        using var doc = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(folder,"meta.json")));
        var m = doc.RootElement;
        Check(m.GetProperty("complete").GetBoolean()==expected, "completion flag "+name);
        Check(m.GetProperty("schema").GetInt32()==1 && m.GetProperty("build").GetInt32()==20510515
              && m.GetProperty("split").GetString()=="instrumented-timing-only"
              && m.GetProperty("mode").GetString()==mode && m.GetProperty("index").GetInt32()==2,
              "instrumented evidence identity");
        Check(m.GetProperty("year").GetInt32()==1940 && m.GetProperty("from_turn").GetInt32()==0
              && m.GetProperty("to_turn").GetInt32()==1, "turn bounds");
        Check(m.GetProperty("frequency").GetInt64()==Stopwatch.Frequency
              && m.GetProperty("capture_ticks").GetInt64()>=0
              && m.GetProperty("read_bytes").TryGetUInt64(out _) && m.GetProperty("write_bytes").TryGetUInt64(out _),
              "clock and process counters");
        Check(m.GetProperty("count").GetInt32()==ledger.Count && m.GetProperty("depth").GetInt32()==ledger.Depth
              && m.GetProperty("errors").GetInt32()==ledger.Errors && m.GetProperty("dropped").GetInt32()==ledger.Dropped
              && m.GetProperty("off_thread").GetInt32()==ledger.OffThread, "ledger integrity counters");
        var lines = File.ReadAllLines(Path.Combine(folder,"slices.tsv"));
        Check(lines.Length == 1+ledger.Count && lines[0].Split('\t').SequenceEqual(Columns), "trace header and length");
        return m.Clone();
    }

    static void Nested() {
        int frame = 500;
        var ledger = new FrameLedger(4, ()=>frame);
        Check(ledger.Enter("Turn")==0 && ledger.Count==0, "inactive capture");
        ledger.Begin();
        Reject<InvalidOperationException>(ledger.Begin, "double begin");
        int outer = ledger.Enter("Turn",17);
        int inner = ledger.Enter("Refit",0,"france",3,4,7);
        Check(outer==1 && inner==2 && ledger.Depth==2 && ledger.Top==inner, "nested capture");
        var data = new byte[1024];
        ledger.Leave(inner,0,-1);
        GC.KeepAlive(data);
        Check(ledger.Depth==1 && ledger.Top==outer, "pop child");
        frame++;
        ledger.Leave(outer,1,18,250);
        int terminal = ledger.Enter("Turn",18);
        ledger.Leave(terminal,0,-1,251);
        Check(terminal==3 && ledger.Depth==0 && ledger.Top==0,"empty stack");
        var m = Finish(ledger,"nested",true);
        var rows = File.ReadAllLines(Path.Combine(root,"nested","slices.tsv")).Skip(1)
                       .Select(s=>s.Split('\t')).ToArray();
        Check(rows.All(r=>r.Length==Columns.Length), "rectangular trace");
        long Value(int row, string key) => long.Parse(rows[row][Array.IndexOf(Columns,key)],CultureInfo.InvariantCulture);
        Check(Value(0,"id")==1 && Value(0,"parent")==0 && Value(1,"id")==2 && Value(1,"parent")==1
              && Value(2,"parent")==0, "serialized parentage");
        Check(rows[1][2]=="Refit" && rows[1][3]=="france" && Value(1,"state")==0 && Value(1,"attempt")==3
              && Value(1,"limit")==4 && Value(1,"flags")==7 && Value(1,"result")==0 && Value(1,"next")==-1,
              "serialized dimensions");
        Check(Value(0,"state")==17 && Value(0,"result")==1 && Value(0,"next")==18 && Value(0,"reported")==250
              && Value(2,"reported")==251, "continuation markers");
        foreach (var pair in new[]{("start","stop"),("cpu0","cpu1"),("bytes0","bytes1"),("frame0","frame1")}) {
            string before=pair.Item1, after=pair.Item2;
            Check(0<=Value(0,before) && Value(0,before)<=Value(1,before) && Value(1,before)<=Value(1,after)
                  && Value(1,after)<=Value(0,after) && Value(0,after)<=Value(2,before)
                  && Value(2,before)<=Value(2,after), "counter nesting "+before);
        }
        Check(Value(0,"frame0")==500 && Value(0,"frame1")==501 && Value(1,"frame1")==500,
              "frame endpoints");
        Check(Value(1,"bytes1")-Value(1,"bytes0")>=1024 && Value(2,"stop")<=m.GetProperty("capture_ticks").GetInt64(),
              "allocation and stopwatch accounting");
        Check(ledger.Enter("late")==0, "no post-capture calls");
        Reject<InvalidOperationException>(ledger.Begin,"ledger reuse");
        Reject<InvalidOperationException>(()=>ledger.Finish(root,"trace",2,1940,0,1,true), "second finish");
    }

    static void OffThread() {
        var ledger = new FrameLedger(2);
        ledger.Begin();
        int outer=ledger.Enter("Turn");
        string folder=Fresh("wrong-owner");
        Exception workerFailure=null;
        var worker = new Thread(()=>{
            try {
                if (ledger.Enter("Refit")!=0) throw new Exception("accepted foreign thread");
                ledger.Leave(outer);
                ledger.Finish(folder,"trace",2,1940,0,1,true);
                workerFailure=new Exception("accepted foreign finish");
            } catch (InvalidOperationException) {}
              catch (Exception e) { workerFailure=e; }
        }) { IsBackground=true };
        worker.Start();
        Check(worker.Join(5000) && workerFailure==null, "bounded foreign thread");
        Check(ledger.OffThread==3 && ledger.Active && ledger.Count==1 && ledger.Top==outer
              && ledger.Depth==1 && Directory.GetFileSystemEntries(folder).Length==0, "owner isolation");
        ledger.Leave(outer);
        Finish(ledger,"foreign",false);
    }

    static void Faults() {
        Reject<ArgumentOutOfRangeException>(()=>new FrameLedger(0), "zero capacity");
        Reject<ArgumentOutOfRangeException>(()=>new FrameLedger(200001), "oversized ledger");
        var inactive=new FrameLedger(1);
        string empty=Fresh("inactive");
        Reject<InvalidOperationException>(()=>inactive.Finish(empty,"trace",2,1940,0,1,true),"never begun");
        inactive.Begin();
        inactive.Active=false;
        Reject<InvalidOperationException>(()=>inactive.Finish(empty,"trace",2,1940,0,1,true),"disarmed");
        Check(Directory.GetFileSystemEntries(empty).Length==0,"no receipt for an inactive capture");
        var small = new FrameLedger(1);
        small.Begin();
        int id=small.Enter("Turn");
        int dropped=small.Enter("Weight");
        small.Leave(dropped);
        Check(dropped==0 && small.Dropped==1 && small.Top==id && small.Depth==1, "drop without stack mutation");
        small.Leave(id);
        Finish(small,"overflow",false);
        Check(File.ReadAllLines(Path.Combine(root,"overflow","slices.tsv"))[1].EndsWith("\t-1\t-1"),
              "missing frame clock stays unavailable");

        var order = new FrameLedger(2);
        order.Begin();
        int first=order.Enter("Turn"), second=order.Enter("Refit");
        order.Leave(first);
        Check(order.Errors==1 && order.Top==second && order.Depth==2, "reject out-of-order leave");
        order.Leave(second);
        order.Leave(first);
        order.Leave(first);
        Check(order.Errors==2 && order.Depth==0, "duplicate leave");
        Finish(order,"order",false);

        int frame=10;
        var badClock=new FrameLedger(1,()=>frame);
        badClock.Begin();
        id=badClock.Enter("Turn");
        frame=9;
        badClock.Leave(id);
        Check(badClock.Errors==1, "regressing frame clock");
        Finish(badClock,"clock",false);

        var incomplete=new FrameLedger(1);
        incomplete.Begin();
        incomplete.Enter("Turn");
        Finish(incomplete,"unclosed",false);
        var failedFrame=new FrameLedger(1,()=>throw new InvalidOperationException("synthetic frame error"));
        failedFrame.Begin();
        Reject<InvalidOperationException>(()=>failedFrame.Enter("Turn"),"unavailable frame callback");
        Finish(failedFrame,"failed-frame",false,false);
        var cancelled=new FrameLedger(1);
        cancelled.Begin();
        Finish(cancelled,"cancelled",false,false);
        var idle=new FrameLedger(1);
        idle.Begin();
        Finish(idle,"idle",true,true,"idle");

        var reused=new FrameLedger(1);
        reused.Begin();
        string folder=Fresh("collision"), sentinel=Path.Combine(folder,"slices.tsv");
        File.WriteAllText(sentinel,"preserve");
        Reject<IOException>(()=>reused.Finish(folder,"trace",2,1940,0,1,true),"reused trace output");
        Check(File.ReadAllText(sentinel)=="preserve" && !File.Exists(Path.Combine(folder,"meta.json")),
              "write failure cannot issue completion");

        var absent=new FrameLedger(1);
        absent.Begin();
        string missing=Path.Combine(root,"missing-evidence-directory");
        Reject<IOException>(()=>absent.Finish(missing,"trace",2,1940,0,1,true), "missing output folder");
        Check(!Directory.Exists(missing),"no implicit output creation");

        var stale=new FrameLedger(1);
        stale.Begin();
        folder=Fresh("stale");
        string meta=Path.Combine(folder,"meta.json");
        File.WriteAllText(meta,"preserve");
        Reject<IOException>(()=>stale.Finish(folder,"trace",2,1940,0,1,true),"stale metadata");
        Check(File.ReadAllText(meta)=="preserve", "metadata is never overwritten");
        Check(!File.Exists(Path.Combine(folder,"slices.tsv")), "no fresh trace paired to stale metadata");
        foreach (string name in new[]{"meta.json","slices.tsv"}) {
            folder=Fresh("reserved-"+name);
            Directory.CreateDirectory(Path.Combine(folder,name));
            var blocked=new FrameLedger(1);
            blocked.Begin();
            Reject<IOException>(()=>blocked.Finish(folder,"trace",2,1940,0,1,true), "directory in evidence path");
            Check(Directory.GetFiles(folder).Length==0, "no writes on path collision");
        }
    }

    static class FakeTargets {
        public static bool Step() => true;
        public static void Enter(Il2Cpp.Ui ui,bool visible,float time,string label,
                                 Il2CppSystem.Action<Il2Cpp.MessageBoxUI,float> callback) {}
        public static void AdjustHullStats() {}
        public static void Wrapped(Il2CppSystem.Nullable<float> amount) {}
        public static void WrappedInsideAction(Il2CppSystem.Action<Il2CppSystem.Nullable<float>> callback) {}
        public static void Maybe(float? amount) {}
        public static void Value(DateTime amount) {}
        public static void ByRef(ref int number) {}
        public static IntPtr Address() => IntPtr.Zero;
        public static void Array(int[] numbers) {}
        public static void Open<T>(T value) {}
    }
    static void Admission() {
        int installed=0;
        var step=typeof(FakeTargets).GetMethod("Step");
        Action add=()=>installed++;
        foreach(string name in new[]{"AdjustHullStats","Wrapped","WrappedInsideAction","Maybe",
                                     "Value","ByRef","Address","Array","Open","Step","Unknown"}) {
            var rejected=new HookPlan();
            rejected.Add(step,add);
            Reject<MissingMethodException>(()=>rejected.Add(typeof(FakeTargets).GetMethod(name),add),name);
            Reject<InvalidOperationException>(()=>rejected.Install(),"refuse a partial hook list");
        }
        var plan=new HookPlan();
        plan.Add(step,add);
        plan.Add(typeof(FakeTargets).GetMethod("Enter"),add);
        Check(installed==0,"no installation before signature checks");
        plan.Install();
        Check(installed==2,"install valid targets once");
        Reject<InvalidOperationException>(()=>plan.Install(),"do not repeat installation");
        Reject<InvalidOperationException>(()=>plan.Add(step,add),"sealed registration");
        Reject<InvalidOperationException>(()=>new HookPlan().Install(),"empty list");
    }

    static void TerminalNotices() {
        var request="Q500|notice|manual|1940|0|1|"+Digest;
        Check(StudyRun.Parse(request).Mode=="notice","dedicated notice request");
        Reject<InvalidDataException>(()=>StudyRun.Parse(request.Replace("|0|1|","|0|2|")),
            "only one month for terminal notice");
        var controller=new IntPtr(33);
        var popup=new IntPtr(987);
        var marks=(TerminalNotice.Mark[])Enum.GetValues(typeof(TerminalNotice.Mark));
        IntPtr Box(TerminalNotice.Mark k) => k==TerminalNotice.Mark.Set || k==TerminalNotice.Mark.Popup ||
            k==TerminalNotice.Mark.Shown ? popup : IntPtr.Zero;
        bool Emit(TerminalNotice s,int i) => s.Observe(marks[i],100,24,controller,5,110+i,true,Box(marks[i]));
        TerminalNotice Through(int count) {
            var s=new TerminalNotice(controller);
            for (int i=0;i<count;i++) if (!Emit(s,i)) throw new InvalidOperationException("bad prefix");
            return s;
        }
        var full=Through(marks.Length);
        Check(full.Finished && !full.Failed && full.Reached==19 && full.Popup==popup && full.Root==100,
            "one synchronous notice");
        var record=JsonSerializer.Serialize(full.Receipt(850));
        Check(record.Contains("\"Timer\":128") && record.Contains("\"callbacks\":0") &&
              record.Contains("\"schema\":2") &&
              !record.Contains("987"),"ordered anonymous proof");
        Check(!Emit(full,0) && full.Failed,"second report");
        for (int i=0;i<marks.Length;i++) {
            Reject<InvalidOperationException>(()=>Through(i).Receipt(1),"truncated notice");
            for (int j=0;j<marks.Length;j++) {
                if (i==j) continue;
                var wrong=Through(i);
                Check(!Emit(wrong,j) && wrong.Failed && !Emit(wrong,i),"wrong or duplicate order");
            }
            foreach (var bad in new[]{"callback","controller","frame","tick","root","state","window","thread"}) {
                var s=Through(i);
                bool Run() => s.Observe(marks[i],bad=="root"?0:100,bad=="state"?18:24,
                    bad=="controller"?new IntPtr(44):controller,bad=="frame"?-1:5,
                    bad=="tick"?0:110+i,bad!="callback",
                    bad=="window"?(marks[i]==TerminalNotice.Mark.Set ? IntPtr.Zero : new IntPtr(22)):Box(marks[i]));
                if (bad=="thread") { var t=new Thread(()=>Run()); t.Start(); t.Join(); }
                else Run();
                Check(s.Failed && !s.Finished,"reject "+bad+" at "+i);
            }
            if (i>0) {
                var mixed=Through(i);
                Check(!mixed.Observe(marks[i],101,24,controller,5,110+i,true,Box(marks[i])),
                    "different step even in same frame");
                mixed=Through(i);
                Check(!mixed.Observe(marks[i],100,24,controller,6,110+i,true,Box(marks[i])),
                    "different frame");
                mixed=Through(i);
                Check(!mixed.Observe(marks[i],100,24,controller,5,109+i,true,Box(marks[i])),
                    "equal clock readings");
                mixed=Through(i);
                Check(mixed.Open,"unpublished until return");
                mixed.Reject();
                Check(!Emit(mixed,i),"yield or input invalidates observation");
            }
        }
    }

    static void Main() {
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        var output = Path.GetFullPath(AppContext.BaseDirectory);
        PassagePolicy.CheckPath(output);
        root = Path.Combine(output,"probe-fixtures-"+Guid.NewGuid().ToString("N"));
        Check(!Directory.Exists(root) && !File.Exists(root), "exclusive test workspace");
        Directory.CreateDirectory(root);
        Requests();
        Admission();
        TerminalNotices();
        Check(ProbeHooks.Replay("clean"),"synthetic same-frame trace");
        foreach (string fault in new[]{"preexisting","waiting","early","owner","cancel","decision",
                 "slider","onShow","onCancel","unclear","locked","bound","substitute","twice","frame",
                 "hidden","other","answer","stacked","notForced","ignore","delayed","doubleSave",
                 "close","timer","date","yield","continuation","later","report","replaced",
                 "zeroProgress","alias","changedBeforeOil","earlyHide","noUi","wrongUi","gone",
                 "noHide","wrongHide","recursive","deferred","substituted","noHideReturn","wrongReturn",
                 "secondResponse","uiFrame","uiQueue","noUiDone","changedUi","beforeSave","reappear",
                 "noRepeat","extraRepeat","lost","noRepeatReturn","changedAgain","third",
                 "lateProgress","lateQueue"})
            Check(!ProbeHooks.Replay(fault),"mocked callback "+fault);
        ManualEvidence();
        CampaignGuards();
        ManualTransitions();
        FinalOpeningProof();
        MonthChain();
        StopReceipts();
        Paths();
        Nested();
        OffThread();
        Faults();
        // The build folder owns these generated receipts, kept for inspection.
        Console.WriteLine(checks+" isolated probe checks passed");
    }
}
