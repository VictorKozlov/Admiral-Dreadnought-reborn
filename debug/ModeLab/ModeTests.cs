using System;
using System.IO;

namespace AdmiralLab
{
    internal static class ModeTests
    {
        static int tests;
        static void Check(bool ok) {
            if (!ok) throw new Exception("failed check "+(tests+1)); tests++;
        }
        static void Reject(Action a) {
            try { a(); } catch (InvalidDataException) {tests++;return;}
            throw new Exception("missing refusal "+(tests+1));
        }
        static string Run(string key="K001",int id=1,string mode="mixed",int n=1) =>
            string.Join("|","modes-v1",key,id,mode,n,new string('A',64),new string('B',64),
                        new string('C',64),ModePlan.Registration);
        static void Main() {
            var p=ModePlan.Parse(Run(),false);
            Check(p.Pilot && p.Design==1 && p.Horizon==1);
            Reject(()=>ModePlan.Parse(Run(),true));
            Reject(()=>ModePlan.Parse(Run(n:2),false));
            Reject(()=>ModePlan.Parse(Run(id:2,mode:"fast"),false));
            Check(ModePlan.Parse(Run("K002",2,"fast",2),true).Pilot);
            for(int j=6;j<=17;j++) {
                string key="K"+j.ToString("000");
                for(int n=3;n<=30;n++) {
                    if(j>6 && j<17 && n==12)Check(ModePlan.Parse(Run(key,2,"fast",n),true).Pilot);
                    else Reject(()=>ModePlan.Parse(Run(key,2,"fast",n),true));
                    Reject(()=>ModePlan.Parse(Run(key,2,"fast",n),false));
                    Reject(()=>ModePlan.Parse(Run(key,3,"fast",n),true));
                }
            }
            foreach (string bad in new[]{"K000","K100","V000","V007","R007","K01","K0a1","K001/","K001\n","K0１1","k001","..",""}) {
                Reject(()=>ModePlan.Parse(Run(bad),true));
            }
            foreach (var bad in new[]{null,"",Run()+"\n",Run().ToLowerInvariant(),Run()+" ",Run(n:-1),
                Run(n:0),Run(n:3),Run(n:30),Run(n:31),Run(id:0),Run(id:7),Run(mode:"fast"),Run().Replace("AAAA","aaaa"),
                Run().Replace(ModePlan.Registration,new string('F',64))}) Reject(()=>ModePlan.Parse(bad,false));
            for(int id=1;id<=6;id++) {
                string key="V00"+id, design="MFFMMF"[id-1]=='F'?"fast":"mixed";
                var data=Run(key,id,design,30);
                var r=ModePlan.Parse(data,true);
                Check(!r.Pilot && r.Start==id && r.Horizon==30 && r.Mode==design);
                Reject(()=>ModePlan.Parse(data,false));
                Reject(()=>ModePlan.Parse(Run(key,id,design,29),true));
                Reject(()=>ModePlan.Parse(Run("V00"+(id%6+1),id,design,30),true));
                Reject(()=>ModePlan.Parse(Run(key,id,design=="fast"?"mixed":"fast",30),true));
                Check(r.Controls(1,1890,0,true,1,r.Design,true,"germany",0));
                Check(!r.Controls(1,1890,0,true,1,3-r.Design,true,"germany",0));
            }
            for(int i=0;i<1024;i++) {
                bool flag(int k) => (i & (1<<k))!=0;
                Check(ModePlan.Vacant(flag(0)?2:1,flag(1)?2:1,flag(2)?1:2,flag(3),!flag(4),
                    !flag(5),!flag(6),!flag(7),!flag(8),!flag(9))==(i==0));
            }
            for(int i=0;i<512;i++) {
                bool flag(int k) => (i & (1<<k))!=0;
                Check(p.Controls(flag(0)?0:1,flag(1)?1940:1890,flag(2)?1:0,!flag(3),flag(4)?2:1,
                    flag(5)?2:1,!flag(6),flag(7)?"italy":"germany",flag(8)?float.NaN:321)==(i==0));
            }
            Check(p.Setting(false,"germany",1890,0,true,false,1,1)==ModePlan.Step.Start);
            for(int i=0;i<7;i++)
                Check(p.Setting(false,i==0?"italy":"germany",i==1?1910:1890,i==2?1:0,i!=3,i==4,
                    i==5?2:1,i==6?2:1)==(ModePlan.Step)i);
            Reject(()=>p.Setting(true,"germany",1890,0,true,false,1,1));
            Reject(()=>p.Setting(false,"germany",1880,0,true,false,1,1));
            for(int i=0;i<64;i++) {
                bool flag(int k)=>(i&(1<<k))!=0;
                Check((ModePlan.Passive(flag(0)?2:1,flag(1)?"Confirm?":"New sea passage!",
                    flag(2)?" ":"Body",flag(3)?"Yes":"Ok",flag(4),flag(5),null,false,true)!=null)==(i==0));
            }
            for(int i=0;i<256;i++) {
                bool f(int k)=>(i&(1<<k))!=0;
                var kind=ModePlan.Passive(f(0)?0:1,f(1)?"Confirm":"Tension",
                    f(2)?"Other":"Fleets affect bilateral relations.",f(3)?"OK":"Close",
                    f(4),f(5),f(6)?null:"<RefreshTensionMessages>b__726_0",!f(7),false);
                Check((kind=="tension")==(i==0));
            }
            Check(ModePlan.Passive(1,"New sea passage!","Body","Close",false,false,null,true,false)==null);
            Check(ModePlan.Passive(1,"New sea passage!","Body","Close",false,false,"Other",true,true)==null);
            Check(ModePlan.Passive(1,"Oil Discovery","Value","Close",false,false,"Other",true,true)==null);
            Check(ModePlan.Passive(30,"Oil Discovery","Value","Close",false,false,null,true,false)=="oil");
            for(int i=0;i<64;i++)for(int j=0;j<8;j++) {
                bool ok=(i>=5 && i<=9 || i==12) && j==0;
                var rule=ModePlan.Passive(8,"Notice","Body","Close",(j&1)!=0,(j&2)!=0,
                    "<PopupUI>b__429_"+i,(j&4)==0,false);
                Check((rule=="display-update")==ok);
            }
            for(int i=0;i<32;i++)for(int j=0;j<8;j++) {
                bool ok=(i==17 || i==19) && j==0;
                var rule=ModePlan.Passive(8,"Notice","Body","Ok",(j&1)!=0,(j&2)!=0,
                    "<PopupUI>b__"+i,false,false,-1,(j&4)==0);
                Check((rule=="display-update")==ok);
            }
            for(int i=0;i<6;i++)for(int j=-1;j<=6;j++)for(int cancel=0;cancel<2;cancel++) {
                string label=i==0?"New Technology in Example":"Report";
                string callback="<RefreshReports>b__"+(i==0?11:i+5);
                string rule=ModePlan.Passive(12,label,"Data","Ok",cancel==1,false,callback,false,false,j);
                Check((rule!=null)==(j==i && cancel==0));
            }
            Reject(()=>p.Setting(false,"germany",1890,4,true,false,1,1));
            for(int o=0;o<=1;o++)for(int i=0;i<2048;i++) {
                bool fail(int k)=>(i&(1<<k))!=0;
                string title=o==0?"Warship Trade":"Colonial conquest";
                string decline=o==0?"trade-declined":"conquest-declined";
                string rule=ModePlan.Offer(fail(0)?0:4,fail(1)?"Special":title,
                    fail(2)?" ":"Details",fail(3)?"No":"Yes",fail(4)?"Yes":"No",
                    "<PopupUI>b__"+((o==0)!=fail(5)?14:21),"<PopupUI>b__429_"+((o==0)!=fail(6)?15:22),
                    !fail(7),!fail(8),!fail(9),fail(10));
                Check(rule==(i==0?decline:null));
            }
            for(int i=0;i<1024;i++) {
                bool flag(int k) => (i & (1<<k))!=0;
                bool allow=ModePlan.MayContinue(flag(0),flag(1),flag(2),flag(3)?1:2,
                    flag(4),!flag(5),!flag(6),flag(7),flag(8),flag(9));
                Check(allow==(i==1 || i==9 || i==14));
            }
            var notify=new ModeTime(100,1000);
            notify.Open(105,"notice",false);notify.Act(115,"notice");notify.Finish(140);
            Check(notify.Prompts==1 && notify.Excluded==10 && notify.First==40);
            var choice=new ModeTime(100,1000);
            choice.Open(105,"notice",false);choice.Act(115,"notice");
            choice.Open(121,"event");choice.Act(122,"event");choice.Finish(140);
            Check(choice.First==21 && choice.Excluded==11);
            Reject(()=>new ModeTime(-1,1000));
            Reject(()=>new ModeTime(1,0));
            var t=new ModeTime(5,10000);
            t.Open(16,"A"); Reject(()=>t.Open(17,"B")); Reject(()=>t.Act(19,"B"));
            Reject(()=>t.Finish(20)); t.Act(53,"A"); Reject(()=>t.Act(54,"A"));
            Reject(()=>t.Observe(53)); t.Open(55,"B"); t.Act(56,"B"); t.Finish(66);
            Check(t.Prompts==2 && t.Answers==2 && t.Excluded==2 && t.First==2 && t.Elapsed==7);
            Reject(()=>t.Finish(68)); Reject(()=>t.Open(69,"C"));
            var u=new ModeTime(20,1000);u.Finish(120);Check(u.First==100 && u.Elapsed==100 && u.Excluded==0);
            var v=new ModeTime(0,1000);
            for (int i=0;i<64;i++) {v.Open(i*3,"A");v.Act(i*3+2,"A");}
            Reject(()=>v.Open(193,"A"));v.Finish(199); Check(v.Excluded==128 && v.Prompts==64);
            Console.WriteLine("Mode policy and clock checks passed: "+tests);
        }
    }
}
