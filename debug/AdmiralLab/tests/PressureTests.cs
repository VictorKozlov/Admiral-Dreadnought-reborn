using System;
using System.IO;
using System.Text.Json;
using System.Threading;
using Il2Cpp;
using Obj=Il2CppSystem.Object;
using CC=Il2Cpp.CampaignController;
using Next=Il2Cpp.CampaignController._NextTurn_d__108;
using Cursor=Il2Cpp.CampaignController._AiRefitShips_d__190;
using Design=Il2Cpp.Ship._GenerateRandomShip_d__573;
using Hulls=Il2CppSystem.Collections.Generic.List<Il2Cpp.Ship>;
namespace AdmiralLab
{
    internal static class PressureTests
    {
        static int checks;
        static void Assert(bool yes) {
            if (!yes) throw new Exception("Pressure assertion "+checks);
            checks++;
        }
        static void Fails(Action f) {
            try { f(); }
            catch (Exception e) when(e is InvalidDataException || e is InvalidOperationException ||
                                     e is System.Collections.Generic.KeyNotFoundException ||
                                     e is ArgumentException || e is InvalidCastException) { checks++; return; }
            throw new Exception("Accepted invalid control "+checks);
        }
        sealed class World
        {
            public CC c=new CC();
            public Next outer;
            public RefitPressure run;
            public Player p;
            public Cursor raw,cursor;
            public Design d;
            public World(string mode="nine-trace",bool arm=true) {
                Obj.FailAt=Obj.AliasAt=Obj.Clones=0;
                CC.Instance=c;
                foreach (string name in "britain france germany usa russia italy austria japan spain china".Split(' ')) {
                    var item=new Player {isMain=name=="germany",isAi=name!="germany"};
                    item.data.name=name;
                    item.data.Id=c.CampaignData.PlayersMajor.Count;
                    c.CampaignData.PlayersMajor.Add(item);
                }
                outer=new Next {__4__this=c};
                run=new RefitPressure(mode);
                if (arm) Arm();
            }
            public void Arm() {
                run.Arm(c);
                run.Resume(outer);
                c.CurrentDate=new GameDate{turn=1};
            }
            public void Prepare(int index=0) {
                p=c.CampaignData.PlayersMajor[index];
                raw=new Cursor{player=p,__4__this=c};
                outer.__1__state=18;
                outer.__2__current=raw;
            }
            public void Offer() {
                run.Offer(outer);
                cursor=(Cursor)outer.__2__current;
                Assert((cursor!=raw)==run.Force && !cursor.force && cursor.forceSimple);
                Assert(cursor.__4__this==c && cursor.__4__this.CampaignData==c.CampaignData);
                Assert(cursor.__4__this.CurrentDate.turn==1);
                Assert(c.CurrentDate.turn==1 && CC.Instance==c && raw.__4__this==c && !raw.force);
            }
            public void Open(int index=0) { Prepare(index); Offer(); }
            public void Step(int next) {
                bool forced=run.Force && cursor.__1__state==0;
                run.Enter(cursor);
                Assert((cursor.__4__this!=c)==forced && cursor.force==forced);
                Assert(!forced || (cursor.__4__this.aiRefitShip && cursor.__4__this.CurrentDate.turn==p.data.Id));
                Assert(!raw.force && raw.__4__this==c && c.CurrentDate.turn==1 && !c.aiRefitShip);
                cursor.__1__state=next;
                if (next==2) {
                    var hull=new Ship {player=p};
                    cursor._newRefitDesign_5__3=hull;
                    d=new Design{__4__this=hull};
                    cursor.__2__current=d;
                }
                run.Exit(cursor,next!=-1);
                Assert(cursor.__4__this==c && !cursor.force && !raw.force && c.CurrentDate.turn==1);
            }
            public void Generate(bool exhaust=false) {
                run.Generator(d);
                d.__1__state=9;
                run.Generated(d,true);
                run.Generator(d);
                d.__1__state=-1;
                d._tryN_5__5=exhaust ? 1 : 0;
                run.Generated(d,false);
            }
            public void Book(int amount,int taken) {
                run.Enter(cursor);
                var hulls=new Hulls();
                for(int i=0;i<amount;i++) hulls.Add(new Ship{player=p,design=new Ship{player=p}});
                run.Book(hulls,d.__4__this);
                for(int i=0;i<taken;i++) {
                    hulls[i].status=VesselEntity.Status.Refit;
                    hulls[i].design=d.__4__this;
                }
                run.Booked();
                cursor.__1__state=4;
                run.Exit(cursor,true);
            }
            public void Resume() {
                run.Resume(outer);
                Assert(outer.__2__current==raw && !raw.force && raw.__4__this==c);
            }
            public void CloseFailure() {
                run.Reject();
                run.Stop();
                Assert(run.Failed && CC.Instance==c && c.CurrentDate.turn==1);
                Assert(outer.__2__current==raw && !raw.force && raw.__4__this==c);
            }
        }
        static readonly string[] modes={"nine-trace","nine-light","control-trace","control-light"};
        static void Requests() {
            string valid="R001|notice|manual|1940|0|1|"+new string('A',64);
            foreach(string mode in modes) {
                string text=valid+"|"+mode;
                var plan=StudyRun.Parse(text);
                Assert(plan.Key=="R001" && plan.Pressure!=null && plan.Length==1 && plan.Mode=="notice");
                Assert(plan.Pressure.Trace==mode.EndsWith("trace") && plan.Pressure.Force==mode.StartsWith("nine"));
                foreach(string change in new[]{"P006","Q001","R000","R100","R01","R0010"})
                    Fails(()=>StudyRun.Parse(text.Replace("R001",change)));
                foreach(string bad in new[]{valid, text+"|", text.Replace("notice","trace"),
                        text.Replace("manual","engine"),text.Replace("|1|","|2|"),
                        text.Replace("|0|","|1|"),text.Replace("1940","1930"),
                        text.Replace(mode,mode.ToUpperInvariant())}) Fails(()=>StudyRun.Parse(bad));
            }
        }
        static void Cases() {
            foreach(string mode in modes) for(int scenario=0;scenario<5;scenario++) {
                var w=new World(mode);
                for (int i=0;i<10;i++) if(i!=2) {
                    w.Open(i);
                    int which=(i+scenario)%5;
                    if(!w.run.Force && i!=1) which=0;
                    if(which==0) w.Step(-1);
                    else {
                        w.Step(1);
                        if(which!=1) {
                            w.Step(2);
                            w.Generate(which==2);
                            w.Step(3);
                            if(which>=3) w.Book(3,which==3?0:2);
                        }
                        w.Step(-1);
                    }
                    w.Resume();
                }
                w.run.Finish(w.c);
                w.run.Stop();
                var receipt=JsonSerializer.SerializeToElement(w.run.Receipt());
                Assert(receipt.GetProperty("complete").GetBoolean() && !w.run.Failed);
                Assert(receipt.GetProperty("failure_site").GetInt32()==0);
                Assert(receipt.GetProperty("visits").GetArrayLength()==9);
                long ticks=0;
                foreach(var v in receipt.GetProperty("visits").EnumerateArray()) {
                    Assert(v.GetProperty("isolated").GetBoolean()==w.run.Force);
                    int kind=(v.GetProperty("rotation").GetInt32()+scenario)%5;
                    if(!w.run.Force && v.GetProperty("rotation").GetInt32()!=1) kind=0;
                    Assert(v.GetProperty("entered").GetInt32()==(kind==4?2:0));
                    Assert(v.GetProperty("requested").GetInt32()==(kind>=3?3:0));
                    Assert(v.GetProperty("generation_calls").GetInt32()==(kind>=2?2:0));
                    if (kind>=2) Assert(v.GetProperty("final_try").GetInt32()==(kind==2?1:0));
                    ticks+=v.GetProperty("handling_ticks").GetInt64();
                }
                Assert(ticks==receipt.GetProperty("handling_ticks").GetInt64());
                Fails(()=>w.run.Finish(w.c));
            }
        }
        static void Denials() {
            for (int i=-2;i<=21;i++) {
                var w=new World();
                w.Open();w.Step(2);w.run.Generator(w.d);
                w.d.__1__state=i;
                if(i<1 || i>20) Fails(()=>w.run.Generated(w.d,true));
                else {
                    w.run.Generated(w.d,true);
                    w.run.Generator(w.d);
                    w.d.__1__state=-1;
                    w.run.Generated(w.d,false);
                    w.Step(3);w.Step(-1);w.Resume();
                }
                w.CloseFailure();
            }
            foreach(string mode in modes) {
                foreach(Action<World> alter in new Action<World>[]{
                    w=>w.c.StartYear=1930,w=>w.c.CurrentDate=new GameDate{turn=1},
                    w=>w.c.CampaignData.PlayersMajor.RemoveAt(0),w=>w.c.CampaignData.PlayersMajor[1].data.Id=0,
                    w=>w.c.CampaignData.PlayersMajor[0].data.Id=10,w=>w.c.CampaignData.PlayersMajor[0].data.name="other",
                    w=>w.c.CampaignData.PlayersMajor[0].isMain=true,w=>w.c.CampaignData.PlayersMajor[0].isMajor=false,
                    w=>w.c.CampaignData.PlayersMajor[0].isDisabled=true,w=>w.c.CampaignData.PlayersMajor[2].isAi=true,
                    w=>CC.Instance=new CC()}) {
                    var w=new World(mode,false);
                    alter(w);
                    Fails(()=>w.Arm());
                }
                foreach(Action<World> alter in new Action<World>[]{
                    w=>w.raw.force=true,w=>w.raw.forceSimple=false,w=>w.outer.__1__state=17,
                    w=>w.raw.__1__state=1,w=>w.raw.__4__this=new CC(),w=>w.raw.__2__current=new Obj(),
                    w=>w.raw.player=w.c.CampaignData.PlayersMajor[2],w=>w.p.isDisabled=true,
                    w=>w.p.data.Id=8,w=>w.p.isAi=false,w=>w.outer.__2__current=new Obj(),
                    w=>w.outer.__4__this=new CC(), w=>w.c.CurrentDate=new GameDate{turn=2},
                    w=>w.c.CampaignData.PlayersMajor[9]=w.c.CampaignData.PlayersMajor[8],
                    w=>w.c.CampaignData=new CC.Data{PlayersMajor=w.c.CampaignData.PlayersMajor},
                    w=>w.p.data=new PlayerData{name=w.p.data.name,Id=w.p.data.Id}}) {
                    var w=new World(mode);
                    w.Prepare();
                    alter(w);
                    var before=w.outer.__2__current;
                    Fails(()=>w.run.Offer(w.outer));
                    Assert(w.run.Failed && w.outer.__2__current==before);
                }
                {
                    var w=new World(mode);
                    w.Open();w.Step(-1);w.Resume();w.Prepare();
                    Fails(()=>w.Offer());
                    Assert(w.run.Failed && w.outer.__2__current==w.raw);
                }
                {
                    var w=new World(mode);
                    w.Open();w.Step(-1);w.Resume();
                    Fails(()=>w.run.Finish(w.c));
                }
            }
            foreach(int n in new[]{1,2}) for (int reason=0;reason<=1;reason++) {
                var w=new World();w.Prepare();
                if(reason==0) Obj.AliasAt=n; else Obj.FailAt=n;
                Fails(()=>w.Offer());
                w.CloseFailure();
            }
            for(int stop=0;stop<10;stop++) {
                var w=new World();
                w.Open();
                var held=w.cursor;
                if(stop==1) w.run.Enter(w.cursor);
                if(stop==2) { w.p.isDisabled=true; Fails(()=>w.run.Enter(w.cursor)); }
                if(stop==3) { w.run.Enter(w.cursor); w.cursor.__1__state=4; Fails(()=>w.run.Exit(w.cursor,true)); }
                if(stop==4) { w.Step(1); w.Step(2); w.run.Generator(w.d); }
                if(stop==5) { w.Step(1); w.Step(2); w.Generate(); w.Step(3); w.Book(1,1); }
                if(stop==6) { w.Step(-1); Fails(()=>w.run.Enter(w.cursor)); }
                if(stop==7) {
                    bool rejected=false,neutral=false;
                    var t=new Thread(()=>{try { w.run.Enter(w.cursor); } catch (InvalidDataException) {
                        w.run.Reject();rejected=true;
                        neutral=!held.force && held.__4__this==w.c && !w.c.aiRefitShip;
                    }});
                    t.Start();t.Join();Assert(rejected && w.run.Failed && neutral);
                    Assert(JsonSerializer.SerializeToElement(w.run.Receipt()).GetProperty("failure_site").GetInt32()>0);
                }
                if(stop==8) Fails(()=>w.run.Resume(w.outer));
                if(stop==9) {w.Step(1);w.Step(2);w.run.Generator(w.d);w.d.__1__state=-1;
                    w.d._triesTotal_5__4=4;Fails(()=>w.run.Generated(w.d,false));}
                w.run.Stop();
                w.CloseFailure();
                Assert(!held.force && held.__4__this==w.c && !w.c.aiRefitShip);
                Fails(()=>w.run.Offer(w.outer));
            }
            {
                var w=new World();w.Open();var other=new Obj();w.outer.__2__current=other;
                w.run.Stop();
                Assert(w.run.Failed && w.outer.__2__current==other && !w.cursor.force && w.cursor.__4__this==w.c);
            }
            for (int probe=0;probe<5;probe++) {
                var w=new World();w.Open();w.Step(1);w.Step(2);w.Generate();w.Step(3);
                w.run.Enter(w.cursor);
                var ship=new Ship{player=w.p,design=new Ship()};
                w.run.Book(new Hulls{ship},w.d.__4__this);
                ship.design=probe==0?new Ship():w.d.__4__this;
                ship.status=VesselEntity.Status.Refit;
                ship.isRefitSimple=probe!=1;
                ship.refitProgress=probe==2?1:0;
                ship.isRefitPaused=probe==3;
                w.run.Booked();
                var doc=JsonSerializer.SerializeToElement(w.run.Receipt());
                Assert(doc.GetProperty("visits")[0].GetProperty("entered").GetInt32()==(probe==4?1:0));
                w.CloseFailure();
            }
            foreach(int fault in new[]{0,1,2,3,4,5}) {
                var w=new World();w.Open();w.Step(1);w.Step(2);w.Generate();w.Step(3);
                w.run.Enter(w.cursor);
                var ship=new Ship{player=w.p,design=new Ship()};
                var list=new Hulls{ship};
                if(fault==0) list.Add(ship);
                if(fault==1) ship.status=VesselEntity.Status.Refit;
                if(fault==2) ship.player=w.c.CampaignData.PlayersMajor[2];
                if(fault==3) list.Clear();
                if(fault==4) for(int i=0;i<500;i++) list.Add(new Ship{player=w.p});
                Fails(()=>w.run.Book(list,fault==5?new Ship():w.d.__4__this));
                w.CloseFailure();
            }
        }
        public static void Main() {
            Requests();
            Cases();
            Denials();
            Console.WriteLine("Offline pressure checks: "+checks);
        }
    }
}
