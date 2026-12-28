// PERF-17. The test assembly uses the pressure harness and the real bounded recorder.
using System;
using System.IO;
using System.Text.Json;
using System.Threading;
using Site=AdmiralLab.SectionObserver.Site;
using Sample=AdmiralLab.SectionObserver.Sample;

namespace AdmiralLab
{
    internal static class SectionsTests
    {
        static int checks;
        static readonly IntPtr Owner=(IntPtr)5;
        static void Assert(bool ok) {
            if (!ok) throw new InvalidOperationException("Section check "+checks);
            checks++;
        }
        static void Reject(Action f) {
            try { f(); }
            catch(Exception e) when(e is InvalidOperationException || e is InvalidDataException) {
                checks++;return;
            }
            throw new InvalidOperationException("Unexpectedly accepted "+checks);
        }
        static Sample Read(float weight=20000,float value=1,float beam=0,int model=1,bool valid=true) =>
            new Sample(20000,beam,0,0,weight,1,20000,1,value,1,1,0,1,valid,true,model);
        static SectionObserver Setup() {
            var s=new SectionObserver();
            for (var site=Site.PartRefresh;site<=Site.SetupLod;site++) s.Installed(site);
            return s;
        }
        static FrameLedger Begin(SectionObserver s,int capacity=120) {
            var d=new FrameLedger(capacity,()=>42);
            d.Begin();
            d.Enter("GenerateShip",4,"britain");
            s.StartHull(d,d.Enter("HullRefresh",flags:1),Owner,Read());
            return d;
        }
        static void Requests() {
            string digest=new string('A',64);
            string cmd="R007|notice|manual|1940|0|1|"+digest+"|nine-trace|sections";
            var p=StudyRun.Parse(cmd);
            Assert(p.Key=="R007" && p.Mode=="notice" && p.Length==1 && p.Opening==digest &&
                   p.Pressure.Trace && p.Pressure.Force && StudyRun.Version=="0.9.1" && StudyRun.Slot==2);
            var control=StudyRun.Parse(cmd.Replace("nine-trace","control-trace"));
            Assert(control.Pressure.Trace && !control.Pressure.Force);
            foreach(var bad in new[]{cmd.Replace("|sections",""),cmd.Replace("sections","hull"),
                cmd.Replace("sections","Sections"),cmd.Replace("trace","light"),cmd.Replace("R007","R000"),
                cmd.Replace("notice","detail"),cmd.Replace("manual","engine"),cmd.Replace("1940","1920"),
                cmd.Replace("|0|1|","|0|2|"),cmd.Replace(digest,digest.ToLowerInvariant()),cmd+"|sections"})
                Reject(()=>StudyRun.Parse(bad));
            Reject(()=>Setup().Installed(Site.PartRefresh));
            Reject(()=>new SectionObserver().Installed(Site.Mounted));
        }
        static void Example() {
            Assert(Read().Same(Read()));
            Assert(!Read().Same(Read(beam:-0f)));
            Assert(!Read().Same(Read(valid:false)) && !Read().Same(Read(model:0)));
            Reject(()=>Read(value:float.NaN));
            Reject(()=>Read(weight:float.PositiveInfinity));
            Reject(()=>Read(model:3));
            var s=Setup();var d=Begin(s);
            Assert(s.Active && d.Top==2 && s.Attached==9);
            Assert(s.Open(d,Site.SetupLod,IntPtr.Zero)==0);
            int first=s.Open(d,Site.PartRefresh,IntPtr.Zero,true);
            Assert(d.ActiveAncestor(first).Flags==1 && d.ActiveAncestor(first).Frame0==42);
            Assert(!s.Direct(d,Owner));
            s.Close(d,first);
            s.Close(d,s.Open(d,Site.Mounts,Owner));
            s.Close(d,s.Open(d,Site.DeckSizes,IntPtr.Zero));
            s.Close(d,s.Open(d,Site.SizeLimits,Owner));
            foreach(float value in new[]{1f,1f,2f}) {
                Assert(s.Direct(d,Owner));
                int id=s.OpenRatio(d,Owner,Read());
                Assert(id>0 && d.ActiveAncestor(id).Parent==2 && s.CloseRatio(d,id,Owner,value));
                s.Returned(d,id,Read(value:value));
            }
            s.Close(d,s.Open(d,Site.HullStats,Owner));
            s.Close(d,s.Open(d,Site.Mounted,Owner));
            int render=s.Open(d,Site.RendererChange,IntPtr.Zero);
            int child=s.Open(d,Site.SetupLod,IntPtr.Zero);
            Assert(d.ActiveAncestor(child).Parent==render);
            s.Close(d,child);s.Close(d,render);
            s.EndHull(d,2,Owner,Read(value:2));d.Leave(2);
            Assert(!s.Active && s.Open(d,Site.Mounts,Owner)==0);
            int second=d.Enter("HullRefresh");
            s.StartHull(d,second,Owner,Read(value:2));
            s.EndHull(d,second,Owner,Read());d.Leave(second);
            int third=d.Enter("HullRefresh");
            s.StartHull(d,third,(IntPtr)6,Read());s.EndHull(d,third,(IntPtr)6,Read());d.Leave(third);
            d.Leave(1);
            Assert(!s.Active && d.Depth==0 && d.Errors==0 && d.Dropped==0 && d.OffThread==0);
            var json=JsonSerializer.SerializeToElement(s.Receipt());
            Assert(json.GetProperty("schema").GetInt32()==1 && json.GetProperty("attached").GetInt32()==9 &&
                   json.GetProperty("count").GetInt32()==11 && !json.GetProperty("open").GetBoolean());
            Assert(json.GetProperty("indirect_ratios").GetInt32()==1);
            Assert(json.GetProperty("entries").GetRawText()=="[1,1,1,1,3,1,1,1,1]" &&
                   json.GetProperty("exits").GetRawText()==json.GetProperty("entries").GetRawText());
            var states=json.GetProperty("states");
            var records=json.GetProperty("records");
            Assert(states.GetArrayLength()==3 && states[0].GetArrayLength()==16 &&
                   states[1][8].GetInt32()==Sample.Bits(2) && states[0].GetRawText()==states[2].GetRawText());
            Assert(records.GetArrayLength()==6 && records[0].GetRawText()=="[2,1,2,0]" &&
                   records[1].GetRawText()=="[7,1,1,1065353216]" && records[3].GetRawText()=="[9,1,2,1073741824]");
            Assert(records[4].GetRawText()=="[14,2,3,1]" && records[5].GetRawText()=="[15,3,3,0]");
        }
        static void Guarded() {
            var unbound=new SectionObserver();
            var d=Begin(unbound);Assert(!unbound.Active && d.Errors==1);
            var s=Setup();d=Begin(s);
            var t=new Thread(()=>s.Open(d,Site.Mounted,Owner));t.Start();t.Join();
            Assert(d.OffThread==1 && d.Top==2);
            foreach(var bad in new Action[]{
                ()=>s.Open(d,Site.Mounted,(IntPtr)6),()=>s.Open(d,(Site)10,Owner),
                ()=>s.Open(d,Site.RendererChange,Owner),()=>s.Open(d,Site.SizeLimits,Owner,true),
                ()=>s.Open(d,Site.SizeRatio,Owner),()=>s.OpenRatio(d,(IntPtr)6,Read()),
                ()=>s.StartHull(d,2,Owner,Read()),()=>s.EndHull(d,2,(IntPtr)6,Read()),()=>s.Close(d,2)}) {
                int before=d.Errors;bad();Assert(d.Errors==before+1 && d.Top==2 && s.Active);
            }
            int id=s.OpenRatio(d,Owner,Read());
            Assert(!s.CloseRatio(d,id,(IntPtr)6,1) && s.CloseRatio(d,id,Owner,1));
            int errors=d.Errors;s.Returned(d,id,Read(value:0));
            Assert(d.Errors==errors+1 && JsonSerializer.SerializeToElement(s.Receipt()).GetProperty("open").GetBoolean());
            s.EndHull(d,2,Owner,Read());Assert(s.Active && d.Errors==errors+2);
            s=Setup();d=Begin(s);
            int a=s.Open(d,Site.Mounts,Owner);
            s.Close(d,a+1);Assert(d.Errors==1 && d.Top==a);
            d.Active=false;s.Close(d,a);Assert(d.Errors==2);
            s=Setup();d=Begin(s,2);
            Assert(s.OpenRatio(d,Owner,Read())==0 && d.Dropped==1);
            s=Setup();d=Begin(s,SectionObserver.Maximum+5);
            for(int i=0;i<SectionObserver.Maximum;i++) s.Close(d,s.Open(d,Site.Mounts,Owner));
            Assert(d.Top==2 && d.Errors==0 && d.Dropped==0);
            Assert(s.Open(d,Site.Mounts,Owner)==0 && d.Dropped==1);
            s=Setup();d=Begin(s,SectionObserver.MaxStates+4);
            for(int i=1;i<SectionObserver.MaxStates;i++) {
                id=s.OpenRatio(d,Owner,Read(weight:i));
                s.CloseRatio(d,id,Owner,1);s.Returned(d,id,Read(weight:i));
            }
            Assert(d.Top==2 && d.Errors==0 && d.Dropped==0);
            Assert(s.OpenRatio(d,Owner,Read())==0 && d.Dropped==1);
            s=Setup();d=Begin(s,SectionObserver.MaxEvents+4);
            for(int i=1;i<SectionObserver.MaxEvents;i++) {
                id=s.OpenRatio(d,Owner,Read());
                s.CloseRatio(d,id,Owner,1);s.Returned(d,id,Read());
            }
            Assert(d.Top==2 && d.Errors==0 && d.Dropped==0);
            Assert(s.OpenRatio(d,Owner,Read())==0 && d.Dropped==1);
            s=Setup();d=Begin(s);s.Open(d,Site.Mounted,Owner);
            for(int i=0;i<=SectionObserver.Maximum;i++) s.Direct(d,Owner);
            Assert(d.Errors==0 && d.Dropped==1);
        }
        static void Main() {
            Requests();Example();Guarded();
            Console.WriteLine("Passed "+checks+" isolated section checks");
        }
    }
}
