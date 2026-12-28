#if !COST_CARRIER_TESTS || COST_LIBRARY
#error Synthetic carrier fixtures only
#endif
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using static AdmiralLab.CostPolicy;

namespace AdmiralLab
{
    internal static class CostTests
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
            string raw="COST1|H001|attached|"+pin+"|"+pin+"|"+pin;
            foreach(var id in new[]{"H001","H002","H003","H004"}) {
                bool live=id=="H001" || id=="H004";
                var request=raw.Replace("H001",id).Replace("attached",live?"attached":"plain");
                Check(Parse(Encoding.ASCII.GetBytes(request)).Attach==live);
                Refused(()=>Parse(Encoding.ASCII.GetBytes(raw.Replace("H001",id)
                    .Replace("attached",live?"plain":"attached"))));
            }
            foreach(var bad in new[]{raw+"\n"," "+raw,raw+"|extra",raw.Replace("COST1","COST2"),
                    raw.Replace("H001","H000"),raw.Replace("H001","H005"),raw.Replace("H001","h001"),
                    raw.Replace("H001","H01"),raw.Replace("attached","off"),raw.Replace("B","a"),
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
            for(int i=0;i<=14;i++)
                Check(OpeningControls(i==1?1890:1940,i==2?1:0,i==3?1:0,i==4?0:1,i==5?2:1,
                    i==6,i!=7,i==8?"other":Nation,i==9?float.NaN:5057259520f,i==10?25:50,
                    i==11?0:.25f,i==12?.1f:0,i==13?.99f:1,i==14?75:100)==(i==0));
            Guid first=new Guid(1,0,0,0,0,0,0,0,0,0,0),second=new Guid(2,0,0,0,0,0,0,0,0,0,0);
            var pick=new Pick();
            for(int i=0;i<5;i++)pick.Read(i==0?"other":Nation,i==0?1:2,Guid.Empty);
            Refused(()=>pick.Finish());
            pick.Read(Nation,Normal,second);
            pick.Read(Nation,Normal,first);
            Refused(()=>pick.Finish());
            for(int i=7;i<1012;i++)pick.Read(Nation,i<78?Normal:2,new Guid(i,0,0,0,0,0,0,0,0,0,0));
            Check(pick.Finish()==second);
            Refused(()=>pick.Read("other",2,second));
            Refused(()=>new Pick().Read(Nation,Normal,first));
            var duplicate=new Pick();
            for(int i=0;i<5;i++)duplicate.Read(Nation,0,first);
            Refused(()=>duplicate.Read(Nation,1,first));
            var missing=new Pick();
            for(int i=0;i<5;i++)missing.Read(Nation,0,first);
            Refused(()=>missing.Read(Nation,1,Guid.Empty));
            foreach(var eligible in new[]{72,74}) {
                var roster=new Pick();
                for(int i=0;i<1012;i++)
                    roster.Read(Nation,i>=5 && i<5+eligible?Normal:2,new Guid(i,0,0,0,0,0,0,0,0,0,0));
                Refused(()=>roster.Finish());
            }
        }

        [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)]
        static extern bool CreateHardLinkW(string name,string existing,IntPtr reserved);

        sealed class Files {
            internal string root,profile,guard,output,opening,request,grant,issued;
            internal Files(string dir,string name) {
                string p=Path.Combine(dir,name);
                root=Path.Combine(p,"detached");
                profile=Path.Combine(p,"profile");
                guard=Path.Combine(p,"Tools","guard-H001");
                output=Path.Combine(p,"Evidence","H001");
                opening=Path.Combine(profile,"save_2.bin");
                request=Path.Combine(root,"UserData","CostLab.run");
                grant=Path.Combine(guard,"process.txt");
                issued=Path.Combine(guard,"issued.json");
                foreach(var path in new[]{Path.Combine(p,"Evidence"),Path.Combine(profile,"Designs"),
                    Path.Combine(guard,"before"),Path.Combine(root,"UserData"),Path.Combine(root,"Plugins"),
                    Path.Combine(root,"Mods"),Path.Combine(root,"UserLibs")})Directory.CreateDirectory(path);
                string library=Path.Combine(root,"Mods","AdmiralCost.dll"),settings=Path.Combine(profile,"settings.bin");
                string receipt=Path.Combine(guard,"before","receipt.json");
                File.WriteAllText(library,"synthetic fixture");
                File.WriteAllText(opening,"synthetic opening");
                File.WriteAllText(settings,"synthetic settings");
                File.WriteAllText(receipt,"{}");
                File.Copy(opening,Path.Combine(guard,"before","save_2.bin"));
                File.Copy(settings,Path.Combine(guard,"before","settings.bin"));
                File.WriteAllText(request,"COST1|H001|attached|"+PassagePolicy.Digest(library)+"|"+
                    PassagePolicy.Digest(opening)+"|"+PassagePolicy.Digest(settings));
                var hash=PassagePolicy.Digest(request);
                using var process=Process.GetCurrentProcess();
                var line=FormattableString.Invariant($"H001|{process.Id}|{process.StartTime.ToUniversalTime().Ticks}|{hash}");
                File.WriteAllText(grant,line);
                File.WriteAllBytes(issued,JsonSerializer.SerializeToUtf8Bytes(new {
                    key="H001",request=hash.ToLowerInvariant(),before=PassagePolicy.Digest(receipt).ToLowerInvariant()
                }));
            }
            internal CostFiles Open()=>CostFiles.Synthetic(root,profile);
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
            Refused(()=>state.Cost("{}"));
            Refused(()=>state.LockSource());
            Refused(()=>f.Open());
            state.ConfirmWorld();
            Check(state.Verified);
            using(var file=File.OpenWrite(f.opening))Check(file.CanWrite);
            Refused(()=>state.ConfirmWorld());
            Refused(()=>state.Stop("complete",0));
            state.Cost("{\"synthetic\":true}");
            Refused(()=>state.Cost("{}"));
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
            File.WriteAllText(f.grant,"H001|1|1|"+PassagePolicy.Digest(f.request));
            Refused(()=>f.Open());
            Check(!Directory.Exists(f.output));
            f=new Files(dir,"issued");
            File.WriteAllText(f.issued,File.ReadAllText(f.issued).Replace("{","{\"key\":\"H001\","));
            Refused(()=>f.Open());
            f=new Files(dir,"before");
            File.AppendAllText(Path.Combine(f.guard,"before","receipt.json")," ");
            Refused(()=>f.Open());
            f=new Files(dir,"changed");
            File.AppendAllText(Path.Combine(f.guard,"before","save_2.bin")," ");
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
            Check(!File.Exists(Path.Combine(f.output,"cost.json")));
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
            File.WriteAllText(Path.Combine(f.output,"cost.json"),"retain");
            Refused(()=>state.Cost("{}"));
            Check(File.ReadAllText(Path.Combine(f.output,"cost.json"))=="retain");
            f=new Files(dir,"bad_exit");
            state=f.Open();
            state.LockSource();
            state.ConfirmWorld();
            File.AppendAllText(f.opening,"?");
            Refused(()=>state.Cost("{}"));
            Check(!File.Exists(Path.Combine(f.output,"cost.json")));
        }
        static void Main(string[] args) {
            Policies();
            string dir=Path.Combine(AppContext.BaseDirectory,"CostSynthetic");
            Require(args.Length==1 && PassagePolicy.SamePath(AppContext.BaseDirectory,args[0]) &&
                    !Directory.Exists(dir));
            FileTests(dir);
            Console.WriteLine("Carrier synthetic checks passed: "+tests);
        }
    }
}
