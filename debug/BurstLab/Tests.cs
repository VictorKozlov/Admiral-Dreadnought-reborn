#if !BURST_CARRIER_TESTS || BURST_LIBRARY
#error Synthetic carrier fixtures only
#endif
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using static AdmiralLab.BurstPolicy;

namespace AdmiralLab
{
    internal static class BurstTests
    {
        static int tests;
        static void Check(bool ok) {
            if(!ok)throw new Exception("Synthetic carrier check failed "+(tests+1));
            tests++;
        }
        static void Refused(Action action) {
            try { action(); }
            catch(Exception e) when(e is IOException || e is InvalidDataException || e is JsonException) {
                tests++;
                return;
            }
            throw new Exception("Unexpected admission "+(tests+1));
        }
        static void Policies() {
            var pin=new string('B',64);
            string raw="BURST1|C002|attached|"+pin+"|"+pin+"|"+pin;
            foreach(var id in new[]{"C002","C003","C004","C005"}) {
                bool live=id=="C002" || id=="C005";
                var request=raw.Replace("C002",id).Replace("attached",live?"attached":"plain");
                Check(Parse(Encoding.ASCII.GetBytes(request)).Attach==live);
                Refused(()=>Parse(Encoding.ASCII.GetBytes(raw.Replace("C002",id)
                    .Replace("attached",live?"plain":"attached"))));
            }
            foreach(var bad in new[]{raw+"\n"," "+raw,raw+"|extra",raw.Replace("BURST1","BURST2"),
                    raw.Replace("C002","C001"),raw.Replace("C002","C012"),raw.Replace("C002","h001"),
                    raw.Replace("C002","H01"),raw.Replace("attached","off"),raw.Replace("B","a"),
                    raw.Substring(0,raw.Length-1),"\ufeff"+raw})
                Refused(()=>Parse(Encoding.UTF8.GetBytes(bad)));
            Check(MayRelease(true,false,false,-1,false,true,true,false,false,false));
            Check(MayRelease(false,true,true,2,false,true,true,false,false,false));
            Check(!MayRelease(false,true,true,1,false,true,true,false,false,false));
            Check(!MayRelease(false,true,true,2,true,true,true,false,false,false));
            Check(!MayRelease(false,true,true,2,false,true,true,false,true,false));
            Check(!MayRelease(false,true,true,2,false,true,true,false,false,true));
            Check(!MayRelease(false,true,false,2,false,true,true,false,false,false));
            Check(!MayRelease(true,true,false,2,false,true,true,false,false,false));
            Check(!MayRelease(true,false,false,2,false,true,false,false,false,false));
            Check(!MayRelease(true,false,false,2,false,true,true,true,false,false));
            for(int i=0;i<=11;i++)
                Check(Selector(i==1?1:2,i==2?2:1,i==3?0:2,i==4,i==5,i==6,i==7,
                    i!=8,i==9?2:1,i==10,i!=11)==(i==0));
            for(int i=0;i<=13;i++)
                Check(OpeningControls(i==1?1940:1890,i==2?28:27,i==3?1:0,i==4?0:1,i==5?2:1,
                    i==6,i!=7,i==8?"other":Nation,i==9?float.NaN:975928832f,i==10?25:50,
                    i==11?0:.25f,i==12?.1f:0,i==13?75:100)==(i==0));
        }

        [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)]
        static extern bool CreateHardLinkW(string name,string existing,IntPtr reserved);

        sealed class Files {
            internal string root,profile,guard,output,opening,request,grant,issued;
            internal Files(string dir,string name) {
                string p=Path.Combine(dir,name);
                root=Path.Combine(p,"detached");
                profile=Path.Combine(p,"profile");
                guard=Path.Combine(p,"Tools","guard-C002");
                output=Path.Combine(p,"Evidence","C002");
                opening=Path.Combine(profile,"save_2.bin");
                request=Path.Combine(root,"UserData","BurstLab.run");
                grant=Path.Combine(guard,"process.txt");
                issued=Path.Combine(guard,"issued.json");
                foreach(var path in new[]{Path.Combine(p,"Evidence"),Path.Combine(profile,"Designs"),
                    Path.Combine(guard,"before"),Path.Combine(root,"UserData"),Path.Combine(root,"Plugins"),
                    Path.Combine(root,"Mods"),Path.Combine(root,"UserLibs")})Directory.CreateDirectory(path);
                string library=Path.Combine(root,"Mods","AdmiralBurst.dll"),settings=Path.Combine(profile,"settings.bin");
                string receipt=Path.Combine(guard,"before","receipt.json");
                File.WriteAllText(library,"synthetic fixture");
                File.WriteAllText(opening,"synthetic opening");
                File.WriteAllText(settings,"synthetic settings");
                File.WriteAllText(receipt,"{}");
                File.Copy(opening,Path.Combine(guard,"input.bin"));
                File.Copy(settings,Path.Combine(guard,"before","settings.bin"));
                File.WriteAllText(request,"BURST1|C002|attached|"+PassagePolicy.Digest(library)+"|"+
                    PassagePolicy.Digest(opening)+"|"+PassagePolicy.Digest(settings));
                var hash=PassagePolicy.Digest(request);
                using var process=Process.GetCurrentProcess();
                var line=FormattableString.Invariant($"C002|{process.Id}|{process.StartTime.ToUniversalTime().Ticks}|{hash}");
                File.WriteAllText(grant,line);
                File.WriteAllBytes(issued,JsonSerializer.SerializeToUtf8Bytes(new {
                    key="C002",request=hash.ToLowerInvariant(),before=PassagePolicy.Digest(receipt).ToLowerInvariant()
                }));
            }
            internal BurstFiles Open()=>BurstFiles.Synthetic(root,profile);
        }
        static void FileTests(string dir) {
            var f=new Files(dir,"success");
            var state=f.Open();
            state.Log("admit","Menu",0,0);
            state.LockSource();
            state.Boundary();
            Check(!state.Verified);
            Check(File.ReadAllText(f.opening)=="synthetic opening");
            Refused(()=>{using var attempt=File.OpenWrite(f.opening);});
            Refused(()=>state.Stop("complete",0));
            Refused(()=>state.Arrival());
            Refused(()=>state.LockSource());
            Refused(()=>f.Open());
            state.ConfirmWorld();
            Check(state.Verified);
            using(var file=File.OpenWrite(f.opening))Check(file.CanWrite);
            Refused(()=>state.ConfirmWorld());
            Refused(()=>state.Stop("complete",0));
            Refused(()=>state.Arrival());
            File.AppendAllText(f.opening,"arrival");
            state.Arrival();
            Refused(()=>state.Arrival());
            state.Log("measured","Measure",9,10);
            state.Stop("complete",11);
            Refused(()=>state.Stop("complete",12));
            Refused(()=>state.Log("late","Measure",10,12));
            Check(Directory.GetFiles(f.output).Length==4);
            Check(File.ReadAllLines(Path.Combine(f.output,"events.jsonl")).Length==2);
            using(var json=JsonDocument.Parse(File.ReadAllBytes(Path.Combine(f.output,"stop.json")))) {
                var x=json.RootElement;
                Check(x.EnumerateObject().Count()==9 && x.GetProperty("complete").GetBoolean() &&
                    x.GetProperty("loaded").GetBoolean() && x.GetProperty("measured").GetBoolean() &&
                    x.GetProperty("elapsed_ms").GetInt64()==11);
            }
            f=new Files(dir,"old");
            Directory.CreateDirectory(f.output);
            Refused(()=>f.Open());
            f=new Files(dir,"owner");
            File.WriteAllText(f.grant,"C002|1|1|"+PassagePolicy.Digest(f.request));
            Refused(()=>f.Open());
            Check(!Directory.Exists(f.output));
            f=new Files(dir,"issued");
            File.WriteAllText(f.issued,File.ReadAllText(f.issued).Replace("{","{\"key\":\"C002\","));
            Refused(()=>f.Open());
            f=new Files(dir,"before");
            File.AppendAllText(Path.Combine(f.guard,"before","receipt.json")," ");
            Refused(()=>f.Open());
            f=new Files(dir,"changed");
            File.AppendAllText(Path.Combine(f.guard,"input.bin")," ");
            Refused(()=>f.Open());
            f=new Files(dir,"linked");
            Check(CreateHardLinkW(Path.Combine(f.root,"link"),f.opening,IntPtr.Zero));
            Refused(()=>f.Open().LockSource());
            f=new Files(dir,"peer");
            File.WriteAllText(Path.Combine(f.root,"Plugins","other"),"x");
            Refused(()=>f.Open());
            f=new Files(dir,"peer_request");
            File.WriteAllText(Path.Combine(f.root,"UserData","ModeLab.run"),"x");
            Refused(()=>f.Open());
            f=new Files(dir,"extra_slot");
            File.WriteAllText(Path.Combine(f.profile,"save_1.bin"),"x");
            state=f.Open();
            Refused(()=>state.LockSource());
            state.Stop("source",1);
            Check(!File.Exists(Path.Combine(f.output,"arrival.bin")));
            using(var json=JsonDocument.Parse(File.ReadAllBytes(Path.Combine(f.output,"stop.json")))) {
                var x=json.RootElement;
                Check(!x.GetProperty("complete").GetBoolean() && !x.GetProperty("measured").GetBoolean() &&
                    !x.GetProperty("loaded").GetBoolean() && x.GetProperty("reason").GetString()=="source");
            }
            f=new Files(dir,"different");
            File.AppendAllText(f.opening,"?");
            Refused(()=>f.Open().LockSource());
            f=new Files(dir,"settings");
            File.AppendAllText(Path.Combine(f.profile,"settings.bin"),"?");
            Refused(()=>f.Open().LockSource());
            f=new Files(dir,"revoked");
            state=f.Open();
            state.LockSource();
            File.AppendAllText(f.grant,"\n");
            Refused(()=>state.ConfirmWorld());
            f=new Files(dir,"request_change");
            state=f.Open();
            state.LockSource();
            File.AppendAllText(f.request,"\n");
            Refused(()=>state.ConfirmWorld());
            f=new Files(dir,"changed_evidence");
            state=f.Open();
            state.LockSource();
            File.AppendAllText(Path.Combine(f.output,"request.txt")," ");
            Refused(()=>state.ConfirmWorld());
            f=new Files(dir,"occupied_result");
            state=f.Open();
            state.LockSource();
            state.ConfirmWorld();
            File.AppendAllText(f.opening,"arrival");
            File.WriteAllText(Path.Combine(f.output,"arrival.bin"),"retain");
            Refused(()=>state.Arrival());
            Check(File.ReadAllText(Path.Combine(f.output,"arrival.bin"))=="retain");
            f=new Files(dir,"bad_exit");
            state=f.Open();
            state.LockSource();
            state.ConfirmWorld();
            File.AppendAllText(f.grant,"?");
            Refused(()=>state.Arrival());
            Check(!File.Exists(Path.Combine(f.output,"arrival.bin")));
        }
        static void Main(string[] args) {
#if MATCHED_ROLES
            var pin=new string('A',64);
            for (int n=1;n<=28;n++) {
                string id="C"+n.ToString("000");
                foreach (string mode in new[]{"plain","attached"}) {
                    var raw=Encoding.ASCII.GetBytes(string.Join("|","BURST1",id,mode,pin,pin,pin));
#if PACED_FRAME
                    bool detailed=n==25 || n==26,plain=n==24 || n==27;
#elif FRAME_CONTROL
                    bool detailed=n==21 || n==22,plain=n==20 || n==23;
#elif GEOMETRY_GATE
                    bool detailed=n==18 || n==19,plain=false;
#elif PLACEMENT
                    bool detailed=n==16 || n==17,plain=false;
#elif PAIRED_CLOCKS
                    bool detailed=n==13 || n==14;
                    bool plain=n==12 || n==15;
#else
                    bool detailed=n==8,plain=n==9;
#endif
                    if (detailed && mode=="attached" || plain && mode=="plain") {
                        var arm=Parse(raw);
                        Check(arm.Key==id && arm.Attach==detailed);
                    } else Refused(()=>Parse(raw));
                }
            }
#if PLACEMENT
            long tick=0;
            var ledger=new PlacementLedger(()=>tick);
            Check(ledger.Enter(PlacementLedger.Op.LoadModel)==0);
            ledger.Begin(15,0,0,1);
            tick=5;
            var outer=ledger.Enter(PlacementLedger.Op.LoadModel);
            tick=10;
            var inner=ledger.Enter(PlacementLedger.Op.Colliders);
            tick=25;ledger.Exit(inner);
            tick=40;ledger.Exit(outer);
            tick=45;ledger.End(15,124,3,1);
            using var result=JsonDocument.Parse(JsonSerializer.Serialize(ledger.Receipt()));
            var row=result.RootElement.GetProperty("rows")[0];
            Check(row.GetProperty("Covered").GetInt64()==35 && row.GetProperty("duration").GetInt64()==45);
            Check(row.GetProperty("calls")[0].GetProperty("Direct").GetInt64()==20 &&
                  row.GetProperty("calls")[1].GetProperty("Direct").GetInt64()==15);
            var broken=new PlacementLedger();
            broken.Begin(1,0,0,0);
            var first=broken.Enter(PlacementLedger.Op.Soft);
            broken.Enter(PlacementLedger.Op.Remove);
            broken.Exit(first);
            Check(broken.Failed);
            broken=new PlacementLedger();
            broken.Begin(1,0,0,0);
            broken.End(2,0,0,0);
            Check(broken.Failed);
            broken=new PlacementLedger();
            broken.Begin(1,0,0,0);
            for(int m=0;m<49;m++)broken.Enter(PlacementLedger.Op.Remove);
            Check(broken.Failed);
#endif
#if FRAME_CONTROL
#if PACED_FRAME
            int rate=-1,sync=2;
            var pace=new Pacing(()=>rate,x=>rate=x,()=>sync,x=>sync=x);
            Refused(()=>pace.Observe(1,false));
            pace.Apply();
            Check(rate==60 && sync==0);
            Refused(()=>pace.Apply());
            pace.Observe(1,false);
            Refused(()=>pace.Observe(1,true));
            rate=75;
            pace.Observe(3,true);
            using var stats=JsonDocument.Parse(JsonSerializer.Serialize(pace.Complete()));
            Check(stats.RootElement.GetProperty("changes").GetInt32()==1);
            pace.Restore();
            Check(rate==-1 && sync==2);
            Refused(()=>pace.Complete());
            Refused(()=>pace.Apply());
            var refused=new Pacing(()=>rate,x=>{},()=>sync,x=>sync=x);
            Refused(()=>refused.Apply());
            Check(rate==-1 && sync==2);
#endif
            var c=new FrameControl();
            int reads=0;
            int Draw() => ++reads;
            Refused(()=>c.Advance(1,Draw));
            Check(c.Begin(120)==0);
            Refused(()=>c.Begin(120));
            Refused(()=>c.Advance(122,Draw));
            Check(c.Advance(121,Draw)==1 && reads==2);
            Refused(()=>c.Advance(121,Draw));
            Check(c.Advance(122,Draw)==2 && reads==4);
            using var info=JsonDocument.Parse(JsonSerializer.Serialize(c.Finish(122)));
            var frames=info.RootElement;
            Check(frames.GetProperty("start").GetInt32()==120 && frames.GetProperty("end").GetInt32()==122);
            Check(frames.GetProperty("samples").GetArrayLength()==4 &&
                  frames.GetProperty("samples")[3].GetInt32()==4);
            Refused(()=>c.Finish(122));
            Refused(()=>c.Advance(123,Draw));
            var invalid=new FrameControl();
            invalid.Begin(12);
            Refused(()=>invalid.Advance(13,()=>-1));
#endif
            Console.WriteLine("Role arm checks passed: "+tests);
#else
            Policies();
            string dir=Path.Combine(AppContext.BaseDirectory,"BurstSynthetic");
            Require(args.Length==1 && PassagePolicy.SamePath(AppContext.BaseDirectory,args[0]) &&
                    !Directory.Exists(dir));
            FileTests(dir);
            Console.WriteLine("Carrier synthetic checks passed: "+tests);
#endif
        }
    }
}
