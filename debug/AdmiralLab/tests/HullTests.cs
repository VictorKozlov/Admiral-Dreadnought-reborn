// Synthetic pressure stubs plus the real StudyRun, HookPlan, FrameLedger and observer.
using System;
using System.IO;
using System.Text.Json;
using System.Threading;
using S=AdmiralLab.HullObserver.Site;
using GO=UnityEngine.GameObject;
using Store=Il2CppSystem.Collections.Generic.Dictionary<string,UnityEngine.Mesh>;

namespace Il2CppSystem.Collections.Generic { public class Dictionary<T,K> { } }
namespace UnityEngine { public sealed class GameObject { } public sealed class Mesh { } }
namespace Il2Cpp
{
    public sealed class Part {
        public static GO ProcessPartModelPrefab(GO obj) => obj;
        public static GO Similar(GO obj) => obj;
    }
    public static class MeshReuser {
        public static void ReuseAkin(GO o,Store d,bool hidden,bool log) { }
        public static void Similar(GO o,Store d,bool hidden,bool log) { }
    }
}

namespace AdmiralLab
{
    internal static class HullTests
    {
        static int checks;
        static readonly string Digest=new string('A',64);
        static void Assert(bool ok) {
            if (!ok) throw new InvalidOperationException("Hull check "+checks);
            checks++;
        }
        static void Reject(Action action) {
            try { action(); }
            catch (Exception e) when (e is InvalidDataException || e is InvalidOperationException ||
                                      e is MissingMethodException) { checks++; return; }
            throw new InvalidOperationException("Unexpectedly admitted case "+checks);
        }
        static HullObserver Setup() {
            var s=new HullObserver();
            for (var k=S.HullRefresh;k<=S.MeshReuse;k++) s.Installed(k);
            return s;
        }
        static FrameLedger Ledger(int count=128) {
            var data=new FrameLedger(count,()=>16);
            data.Begin();
            return data;
        }
        static void Requests() {
            string spec="R006|notice|manual|1940|0|1|"+Digest+"|nine-trace|hull";
            var plan=StudyRun.Parse(spec);
            Assert(plan.Key=="R006" && plan.Mode=="notice" && plan.Length==1 &&
                plan.Pressure.Trace && plan.Pressure.Force && StudyRun.Version=="0.9.0" &&
                StudyRun.Slot==2 && plan.Opening==Digest);
            var quiet=StudyRun.Parse(spec.Replace("nine-trace","control-trace")+"\r\n");
            Assert(quiet.Pressure.Trace && !quiet.Pressure.Force);
            // Admission must reject incompatible live settings before touching any save.
            var r=new StudyRun.Reading {Controller=(IntPtr)1,Player=(IntPtr)2,Human=true,Nation="germany",
                Year=1940,Turn=0,Index=2,Difficulty=0,Designs=1,Shared=1,Historical=true,Events=0,
                Tech=50,Training=.25f,Transport=0,Capacity=1,Cash=5057259520f,Funding=100};
            Reject(()=>plan.BeginMonth(r));
            r.Historical=false;r.Index=1;
            Reject(()=>plan.BeginMonth(r));
            r.Index=2;r.Nation="italy";
            Reject(()=>plan.BeginMonth(r));
            foreach (var invalid in new[]{spec.Replace("|hull",""),spec+"|hull",spec.Replace("hull","Hull"),
                spec.Replace("R006","R000"),spec.Replace("R006","R100"),spec.Replace("R006","C001"),
                spec.Replace("notice","trace"),spec.Replace("manual","engine"),spec.Replace("1940","1920"),
                spec.Replace("|0|1|","|1|1|"),spec.Replace("|0|1|","|0|2|"),spec.Replace(Digest,Digest.ToLowerInvariant()),
                spec.Replace("nine-trace","nine-light"),spec.Replace("nine-trace","control-light"),
                spec.Replace("nine-trace","nine"),spec+" ",spec+"\n\n",""}) Reject(()=>StudyRun.Parse(invalid));
        }
        static void Targets() {
            int installed=0;
            var plan=new HookPlan();
            var a=typeof(Il2Cpp.Part).GetMethod("ProcessPartModelPrefab");
            var b=typeof(Il2Cpp.MeshReuser).GetMethod("ReuseAkin");
            plan.Add(a,()=>installed++);
            plan.Add(b,()=>installed++);
            Assert(installed==0);
            plan.Install();
            Assert(installed==2);
            foreach (var t in new[]{typeof(Il2Cpp.Part),typeof(Il2Cpp.MeshReuser)}) {
                var blocked=new HookPlan();
                blocked.Add(a,()=>installed++);
                Reject(()=>blocked.Add(t.GetMethod("Similar"),()=>installed++));
                Reject(blocked.Install);
            }
            // A matching signature in a fake assembly can never become an actual marker.
            Reject(()=>HullObserver.Target(S.MeshReuse));
            Reject(()=>HullObserver.Target(S.Prefab));
            var session=Setup();
            Reject(()=>session.Installed(S.HullRefresh));
            Reject(()=>new HullObserver().Installed(S.PartLoad));
            Assert(installed==2);
        }
        static void Nested() {
            var session=Setup();
            var data=Ledger();
            Assert(session.Open(data,S.HullRefresh)==0);
            int refit=data.Enter("Refit",1,"britain");
            Assert(session.Open(data,S.HullRefresh)==0);
            int model=data.Enter("Model",flags:1);
            Assert(session.Open(data,S.Prefab)==0);
            int part=session.Open(data,S.PartLoad,true);
            Assert(session.Open(data,S.MeshReuse)==0);
            int prefab=session.Open(data,S.Prefab);
            int mesh=session.Open(data,S.MeshReuse);
            Assert(mesh==5 && data.ActiveAncestor(mesh).Parent==prefab);
            session.Close(data,mesh);
            session.Close(data,prefab);
            int child=session.Open(data,S.HullRefresh,true);
            int recursive=session.Open(data,S.HullRefresh,false);
            Assert(data.ActiveAncestor(recursive).Parent==child && data.ActiveAncestor(child).Parent==part);
            Assert(data.ActiveAncestor(child).Flags==1 && data.ActiveAncestor(recursive).Flags==0);
            session.Close(data,recursive);
            session.Close(data,child);
            session.Close(data,part);
            int last=session.Open(data,S.HullRefresh,true);
            Assert(data.ActiveAncestor(last).Parent==model && data.ActiveAncestor(last).Frame0==16);
            session.Close(data,last);
            Assert(data.ActiveAncestor(last).Frame1==16 && data.ActiveAncestor(last).Cpu1>=data.ActiveAncestor(last).Cpu0);
            data.Leave(model);
            data.Leave(refit);
            Assert(data.Depth==0 && data.Errors==0 && data.Top==0 && data.Count==8);
            var record=JsonSerializer.SerializeToElement(session.Receipt());
            Assert(record.GetProperty("count").GetInt32()==6 && record.GetProperty("attached").GetInt32()==4);
            Assert(record.GetProperty("entries").GetRawText()=="[3,1,1,1]");
            Assert(record.GetProperty("exits").GetRawText()=="[3,1,1,1]");
            var ship=data.Enter("GenerateShip",4,"france");
            int gain=data.Enter("Reduce");
            int tick=session.Open(data,S.HullRefresh);
            Assert(tick>0 && data.ActiveAncestor(tick).Parent==gain);
            session.Close(data,tick);
            data.Leave(gain);
            data.Leave(ship);
            Assert(data.Depth==0 && data.Errors==0);
        }
        static void Guarded() {
            foreach (var root in new[]{"Turn","Manage","Parts","GenerateShip","Refit"})
            foreach (int direction in new[]{0,1}) {
                var s=Setup();
                var data=Ledger();
                int parent=data.Enter(root);
                int call=data.Enter("Model",flags:direction);
                int entry=s.Open(data,S.PartLoad,true);
                Assert((entry>0)==((root=="Refit" || root=="GenerateShip") && direction==1));
                s.Close(data,entry);
                data.Leave(call);
                data.Leave(parent);
                Assert(data.Errors==0 && data.Depth==0);
            }
            var a=Setup();
            var f=Ledger();
            f.Enter("GenerateShip");
            f.Enter("Model",flags:1);
            f.Enter("Model",flags:0);
            Assert(a.Open(f,S.HullRefresh)==0);
            int m=f.Enter("Model",flags:1);
            Assert(a.Open(f,S.HullRefresh)>m);
            a.Close(f,m);
            Assert(f.Errors==1);
            var other=Ledger();
            other.Enter("GenerateShip");
            var s0=new HullObserver();
            Assert(s0.Open(other,S.HullRefresh)==0 && other.Errors==1);
            Assert(a.Open(other,S.Prefab,true)==0 && other.Errors==2);
            var blocked=Ledger();
            blocked.Enter("GenerateShip");
            var t=new Thread(()=>a.Open(blocked,S.HullRefresh));
            t.Start();t.Join();
            Assert(blocked.Count==1 && blocked.OffThread==1);
            var capped=Ledger(1);
            capped.Enter("GenerateShip");
            Assert(a.Open(capped,S.HullRefresh)==0 && capped.Dropped==1);
            var recursive=Ledger();
            recursive.Enter("GenerateShip");
            var sr=Setup();
            for (int i=1;i<HullObserver.MaxDepth;i++) Assert(sr.Open(recursive,S.HullRefresh)>0);
            Assert(sr.Open(recursive,S.HullRefresh)==0 && recursive.Errors==1);
            var many=Ledger(HullObserver.Maximum+2);
            var all=Setup();
            many.Enter("GenerateShip");
            for (int i=0;i<HullObserver.Maximum;i++) all.Close(many,all.Open(many,S.HullRefresh));
            Assert(many.Count==HullObserver.Maximum+1 && many.Depth==1 && many.Errors==0);
            Assert(all.Open(many,S.HullRefresh)==0 && many.Dropped==1);
        }
        static void Main() {
            Requests();Targets();Nested();Guarded();
            Console.WriteLine("Passed "+checks+" isolated hull checks");
        }
    }
}
