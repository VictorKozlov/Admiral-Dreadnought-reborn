// ECO-15. Standalone generated observations. No game, interop or profile.
// Use --json to emit only the valid fixture for campaign.posting_observation.
using System;
using System.Text.Json;
using System.Threading;

namespace AdmiralLab
{
    internal static class FinanceTests
    {
        static int checks;
        static int Bits(float x) => BitConverter.SingleToInt32Bits(x);

        static void Check(bool ok,string name)
        {
            if (!ok) throw new InvalidOperationException("Failed "+name);
            checks++;
        }

        static void NoReport(FinanceLedger ledger)
        {
            try { ledger.Report(); }
            catch (InvalidOperationException) { checks++; return; }
            throw new InvalidOperationException("Partial report accepted");
        }

        static int Open(FinanceLedger ledger,int state=0,int turn=0) =>
            ledger.Enter("Turn",state,0,-1,-1,turn,null,Bits(100),null);
        static void Close(FinanceLedger ledger,int token,int next=1,int turn=0) =>
            ledger.Exit(token,"Turn",next,0,-1,-1,turn,null,Bits(100),null);

        static void Rejected(FinanceLedger ledger)
        {
            Check(!ledger.Valid && !ledger.Complete,"sticky rejection");
            Check(Open(ledger)==0,"retry refused");
            NoReport(ledger);
        }

        sealed class Actors
        {
            internal readonly FinanceLedger Ledger=new FinanceLedger(512);
            readonly float[] money=new float[11];
            int turn;

            internal Actors()
            {
                money[1]=8000000;
                for (int i=2;i<=10;i++) money[i]=1000000;
            }

            static int Ai(int actor) => actor==0 ? -1 : actor==1 ? 0 : 1;
            static int Changed(int actor) => actor==0 ? -1 : actor==2 || actor==3 ? 1 : 0;
            int? Cash(int actor) => actor==0 ? (int?)null : Bits(money[actor]);

            int Start(string kind,int actor=0,int state=-1,int? argument=null)
            {
                int token=Ledger.Enter(kind,state,actor,Ai(actor),Changed(actor),turn,
                                       Cash(actor),Bits(money[1]),argument);
                Check(token>0 && Ledger.Valid && !Ledger.Complete,"valid entry");
                return token;
            }

            void End(int token,string kind,int actor=0,int state=-1,float? result=null)
            {
                Ledger.Exit(token,kind,state,actor,Ai(actor),Changed(actor),turn,Cash(actor),Bits(money[1]),
                            result.HasValue ? Bits(result.Value) : (int?)null);
                Check(Ledger.Valid,"valid exit");
            }

            void Read(string kind,int actor,float result,int? argument=null)
            {
                int token=Start(kind,actor,argument:argument);
                End(token,kind,actor,result:result);
            }

            void Quote(int actor,float amount)
            {
                int income=Start("Income",actor);
                int budget=Start("Budget",actor);
                Read("Growth",actor,.007f);
                End(budget,"Budget",actor,result:2000000+amount);
                int expenses=Start("Expenses",actor);
                Read("Budget",actor,2000016+amount);
                Read("Maintenance",actor,240000);
                End(expenses,"Expenses",actor,result:2000000);
                End(income,"Income",actor,result:amount);
            }

            void Pay(int actor)
            {
                float amount=actor==1 ? 700000 : actor==5 ? -1200000 : 50000;
                Quote(actor,amount);
                money[actor]+=amount;
                if (Changed(actor)==1) {
                    float second=actor==2 ? 4000 : -4000;
                    Quote(actor,second);
                    money[actor]+=Math.Max(0,4*second);
                }
                Read("Growth",actor,.008f);
                Read("Desired",actor,.006f,0);
                Read("Growth",actor,.0081f);
                Read("Budget",actor,5000000);
            }

            internal FinanceLedger Run()
            {
                for (int state=0;state<=24;state++) {
                    int root=Start("Turn",state:state);
                    if (state==1) turn=1;
                    if (state==2) money[1]+=5000;
                    if (state==3) foreach (int actor in new[]{4,1,2,3,5,6,7,8,9,10}) Pay(actor);
                    if (state==21) money[1]-=2000;
                    if (state==24) {
                        int save=Start("Save");
                        Check(!Ledger.WantsQuote(),"no quotes during save");
                        End(save,"Save");
                    }
                    End(root,"Turn",state:state==24 ? -1 : state+1);
                    if (state==10) {
                        Check(!Ledger.WantsQuote(),"no quotes between turn steps");
                    }
                }
                Check(Ledger.Valid && Ledger.Complete,"complete generated fixture");
                return Ledger;
            }
        }

        static void Wire()
        {
            var ledger=new Actors().Run();
            Check(ledger.Position==276,"closed sample position");
            string output=JsonSerializer.Serialize(ledger.Report());
            Check(output==JsonSerializer.Serialize(ledger.Report()),"repeatable snapshot");
            using var data=JsonDocument.Parse(output);
            var meta=data.RootElement.GetProperty("meta");
            var rows=data.RootElement.GetProperty("rows");
            Check(meta.GetProperty("schema").GetInt32()==1 && meta.GetProperty("build").GetInt32()==20510515 &&
                  meta.GetProperty("split").GetString()=="instrumented-finance-only" &&
                  meta.GetProperty("complete").GetBoolean() && !meta.GetProperty("answers").GetBoolean(),
                  "metadata");
            Check(rows.GetArrayLength()==meta.GetProperty("count").GetInt32() && rows.GetArrayLength()==276,
                  "row count");
            foreach (string key in new[]{"errors","dropped","off_thread","depth"})
                Check(meta.GetProperty(key).GetInt32()==0,"clean counters");
            int seq=0, ids=0, depth=0;
            int[] stack=new int[32];
            bool negative=false;
            foreach (var r in rows.EnumerateArray()) {
                Check(r.GetProperty("seq").GetInt32()==++seq,"sequence");
                bool entry=r.GetProperty("edge").GetString()=="in";
                int id=r.GetProperty("id").GetInt32();
                if (!entry) Check(id==stack[--depth],"paired exit");
                Check(r.GetProperty("parent").GetInt32()==(depth==0 ? 0 : stack[depth-1]),"parent scope");
                if (entry) {
                    Check(id==++ids,"contiguous id");
                    stack[depth++]=id;
                }
                if (r.GetProperty("kind").GetString()=="Income" && !entry &&
                    r.GetProperty("value").GetInt32()==Bits(-1200000)) negative=true;
            }
            Check(negative && depth==0,"signed bits and balanced scopes");
            Check(rows[0].GetProperty("cash").ValueKind==JsonValueKind.Null &&
                  rows[0].GetProperty("value").ValueKind==JsonValueKind.Null &&
                  rows[0].GetProperty("human").GetInt32()==Bits(8000000) &&
                  rows[seq-1].GetProperty("human").GetInt32()==Bits(8703000),"cash endpoints");
            Check(Open(ledger)==0,"late entry");
            Rejected(ledger);
        }

        static void Structure()
        {
            var ledger=new FinanceLedger(8);
            Check(ledger.Valid && !ledger.Complete,"empty");
            var impossible=new FinanceLedger(8);
            Close(impossible,Open(impossible),1);
            Close(impossible,Open(impossible,1),999);
            Rejected(impossible);
            NoReport(ledger);
            int token=Open(ledger);
            Check(token==1 && ledger.Valid && !ledger.Complete,"open root");
            NoReport(ledger);
            Close(ledger,token);
            Check(ledger.Valid && !ledger.Complete,"suspended");
            Check(Open(ledger,2)==0,"wrong continuation");
            Rejected(ledger);

            ledger=new FinanceLedger(8);
            Open(ledger);
            Check(Open(ledger)==0,"two roots");
            Rejected(ledger);
            ledger=new FinanceLedger(8);
            Close(ledger,Open(ledger),-1);
            Rejected(ledger);
            ledger=new FinanceLedger(8);
            Close(ledger,Open(ledger),1,1);
            Check(Open(ledger,1,0)==0,"date regression");
            Rejected(ledger);
            ledger=new FinanceLedger(8);
            token=Open(ledger);
            int child=ledger.Enter("Income",-1,1,0,0,0,Bits(100),Bits(100),null);
            Check(child==2,"nested token");
            Close(ledger,token);
            Rejected(ledger);
            ledger=new FinanceLedger(8);
            Close(ledger,Open(ledger));
            Close(ledger,1);
            Rejected(ledger);

            ledger=new FinanceLedger(8);
            Open(ledger);
            Check(ledger.Enter("Save",-1,0,-1,-1,0,null,Bits(100),null)==0,"early save");
            Rejected(ledger);
            ledger=new FinanceLedger(16);
            Close(ledger,Open(ledger));
            Close(ledger,Open(ledger,1),3,1);
            Close(ledger,Open(ledger,3,1),4,1);
            Close(ledger,Open(ledger,4,1),24,1);
            Close(ledger,Open(ledger,24,1),-1,1);
            Rejected(ledger);
            ledger=new FinanceLedger(3);
            Open(ledger);
            Check(ledger.Enter("Budget",-1,1,0,0,0,Bits(100),Bits(100),null)==0,"exit slots reserved");
            Rejected(ledger);
        }

        static void Shape()
        {
            foreach (string kind in new[]{null,"","Answer","Unrest","Arbitrary",new string("Growth".ToCharArray())}) {
                var ledger=new FinanceLedger(8);
                Open(ledger);
                Check(ledger.Enter(kind,-1,1,0,0,0,Bits(100),Bits(100),null)==0,"unsupported kind");
                Rejected(ledger);
            }
            void Bad(string kind="Income",int actor=1,int ai=0,int? cash=null,int? value=null,int state=-1)
            {
                var ledger=new FinanceLedger(8);
                Open(ledger);
                Check(ledger.Enter(kind,state,actor,ai,0,0,cash??Bits(100),Bits(100),value)==0,"bad input");
                Rejected(ledger);
            }
            Bad(actor:0);
            Bad(actor:2);
            Bad(actor:11,ai:1);
            Bad(actor:100,ai:0);
            Bad(ai:1);
            Bad(cash:Bits(101));
            Bad(state:0);
            Bad(value:0);
            Bad("Desired");
            Bad(cash:Bits(float.NaN),actor:2,ai:1);
            foreach (int? bad in new int?[]{null,Bits(float.PositiveInfinity),Bits(float.NaN)}) {
                var ledger=new FinanceLedger(8);
                Open(ledger);
                int token=ledger.Enter("Income",-1,1,0,0,0,Bits(100),Bits(100),null);
                ledger.Exit(token,"Income",-1,1,0,0,0,Bits(100),Bits(100),bad);
                Rejected(ledger);
            }
            foreach (int fault in new[]{1,2,3,4}) {
                var ledger=new FinanceLedger(8);
                Open(ledger);
                int token=ledger.Enter("Income",-1,2,1,0,0,Bits(50),Bits(100),null);
                ledger.Exit(token,fault==1?"Budget":"Income",-1,fault==2?3:2,1,
                            fault==3?1:0,fault==4?1:0,Bits(50),Bits(100),Bits(1));
                Rejected(ledger);
            }
        }

        static void Window()
        {
            bool Worker(FinanceLedger ledger) {
                bool sample=true;
                var t=new Thread(()=>sample=ledger.WantsQuote());
                t.Start(); t.Join();
                return sample;
            }
            foreach (int overlap in new[]{0,1,2,3,4}) {
                var ledger=new FinanceLedger(16);
                Check(!ledger.WantsQuote() && !Worker(ledger) && ledger.Valid,"inert at opening");
                Close(ledger,Open(ledger));
                int early=Open(ledger,1);
                Check(!ledger.WantsQuote() && !ledger.WantsExit(0) && !Worker(ledger) && ledger.Valid,"parallel province phase");
                Close(ledger,early,3,1);
                Check(!ledger.WantsQuote() && !Worker(ledger) && ledger.Valid,"pre-payment gap");
                int step=Open(ledger,3,1);
                Check(ledger.WantsQuote(),"payment window");
                if (overlap==1 || overlap==2) {
                    if (overlap==2) {
                        var t=new Thread(()=>ledger.WantsExit(0));
                        t.Start(); t.Join();
                        Check(!ledger.Valid,"worker straddled window");
                    }
                    Check(!Worker(ledger) && !ledger.Valid && !ledger.WantsQuote(),"worker invalidation");
                    string reason=ledger.Failure();
                    Check(reason.Contains("state 3 rows 5 depth 1 worker 1"),"failure summary");
                    ledger.Fault();
                    Check(reason==ledger.Failure(),"stable failure site");
                    Rejected(ledger);
                } else if (overlap==3) {
                    Check(!ledger.WantsExit(0),"unobserved entry");
                    Rejected(ledger);
                } else {
                    Check(ledger.WantsExit(1),"exit requested");
                    Close(ledger,step,4,1);
                    Check(!ledger.WantsQuote() && !Worker(ledger) && ledger.Valid,"closed window");
                    if (overlap==4) {
                        Check(!ledger.WantsExit(1),"late quote exit");
                        Rejected(ledger);
                    }
                }
            }
        }

        // Same row count as the rejected ECO-19 observation. These are
        // generated calls, not recovered charges or a claim about its cause.
        static void MissingTerminalSave()
        {
            foreach (bool saved in new[]{false,true}) {
                var ledger=new FinanceLedger(560);
                Close(ledger,Open(ledger));
                Close(ledger,Open(ledger,1),3,1);
                int step=Open(ledger,3,1);
                for (int n=0;n<274;n++) {
                    int q=ledger.Enter("Budget",-1,1,0,0,1,Bits(100),Bits(100),null);
                    ledger.Exit(q,"Budget",-1,1,0,0,1,Bits(100),Bits(100),Bits(10));
                }
                Close(ledger,step,4,1);
                Close(ledger,Open(ledger,4,1),24,1);
                int last=Open(ledger,24,1);
                Check(ledger.Valid && ledger.Position==557,"generated pre-save prefix");
                if (saved) {
                    int save=ledger.Enter("Save",-1,0,-1,-1,1,null,Bits(100),null);
                    ledger.Exit(save,"Save",-1,0,-1,-1,1,null,Bits(100),null);
                }
                Close(ledger,last,-1,1);
                if (saved) {
                    Check(ledger.Complete && ledger.Position==560,"save observed in final root");
                } else {
                    Check(ledger.Failure().Contains("state 24 rows 557 depth 1 worker 0 dropped 0"),
                          "unobserved terminal save");
                    Rejected(ledger);
                }
            }
        }

        static void Ownership()
        {
            var ledger=new FinanceLedger(8);
            int result=-1;
            var t=new Thread(()=>result=Open(ledger));
            t.Start(); t.Join();
            Check(result==0,"off-thread entry");
            Rejected(ledger);
            ledger=new FinanceLedger(8);
            int token=Open(ledger);
            t=new Thread(()=>Close(ledger,token));
            t.Start(); t.Join();
            Rejected(ledger);
            ledger=new FinanceLedger(8);
            ledger.Fault(); ledger.Fault(true);
            Rejected(ledger);
            ledger=new Actors().Run();
            ledger.Fault();
            Rejected(ledger);
        }

        static int Main(string[] args)
        {
            if (args.Length==1 && args[0]=="--json") {
                Console.WriteLine(JsonSerializer.Serialize(new Actors().Run().Report()));
                return 0;
            }
            if (args.Length!=0) return 2;
            Wire();
            Structure();
            Shape();
            Window();
            MissingTerminalSave();
            Ownership();
            Console.WriteLine("Passed "+checks+" finance checks");
            return 0;
        }
    }
}
