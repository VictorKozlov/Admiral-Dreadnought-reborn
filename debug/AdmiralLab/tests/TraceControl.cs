// PERF-04. Build only as a standalone executable with ordinary ProbeHooks.cs.
// The field doubles have no interop or engine. Patch attachment always throws.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Il2Cpp;
using CC = Il2Cpp.CampaignController;
using Signal = AdmiralLab.ManualStart.Signal;
using Window = AdmiralLab.ManualStart.Window;

namespace HarmonyLib {
    internal sealed class HarmonyMethod {
        public HarmonyMethod(MethodInfo method) => throw new NotSupportedException();
    }
    internal sealed class Harmony {
        public void Patch(object method,object prefix,object postfix) => throw new NotSupportedException();
    }
}
namespace Il2Cpp {
    internal sealed class BasePopupWindow {}
    internal sealed class Ui {}
    internal sealed class PlayerController {}
    internal sealed class GameManager {}
    internal sealed class PlayerData { public string name="sample"; }
    internal sealed class Player { public PlayerData data=new PlayerData(); }
    internal class Cursor {
        public int __1__state;
        public Player player=new Player();
    }
    internal sealed class CampaignController {
        public IntPtr Pointer=new IntPtr(1);
        public int totalTurnTime=0;
        public sealed class _NextTurn_d__108: Cursor {
            public IntPtr Pointer=new IntPtr(2);
            public CC __4__this=new CC();
        }
        public sealed class _AiRefitShips_d__190: Cursor { public bool force,forceSimple; }
        public sealed class _AiManageFleet_d__201: Cursor { public bool prewarming; }
        public sealed class _GenerateRandomDesigns_d__202: Cursor {
            public bool prewarming;
            public int _tries_5__4;
        }
        public sealed class _MoveVessels_d__203: Cursor {}
        public sealed class _ProcessTaskForces_d__173: Cursor {}
        public sealed class _PrepareNavmeshForPlayer_d__169: Cursor { public PlayerData playerData=new PlayerData(); }
    }
    internal sealed class Ship {
        public Player player=new Player();
        public sealed class _GenerateRandomShip_d__573: Cursor {
            public Ship __4__this=new Ship();
            public int _tryN_5__5,_triesTotal_5__4;
            public bool needWait,isSimpleRefit,useSmallAmountTries;
        }
        public sealed class _AddRandomPartsNew_d__591: Cursor {
            public Ship __4__this=new Ship();
            public bool needWait=false,isSimpleRefit=false;
        }
        public sealed class _CreateRandom_d__571: Cursor {
            public int _i_5__5=0;
            public bool useSmallAmountTries=false;
        }
    }
    internal sealed class MissionGenerator { public sealed class _TryGenerateBattle_d__32: Cursor {} }
}

namespace AdmiralLab {
    internal static partial class ProbeHooks {
        // Omit notice processing in every arm. The recorded Save is an ordinary scope.
        static bool Watching() => false;
        static void EnterRoot(int id,int state) => throw new NotSupportedException();
        static void EndRoot(int id,CC owner,bool more,int state) => throw new NotSupportedException();
        static void NoticePopup(BasePopupWindow source) => throw new NotSupportedException();
        static void AttachNotice(HarmonyLib.Harmony h,HookPlan p) => throw new NotSupportedException();

        const string Pin="31567c4fb47c0f682f9c59eb7e0730bd2b51072c29708aad3f05b86dd178f415";
        const int Warm=12, Runs=60, Target=262144;
        enum Arm { Off, Ledger, Callbacks }
        enum Op { Turn, Refit, Manage, GenerateDesigns, GenerateShip, Move, Tasks, Navmesh, Battle,
                  Advance, Build, CheckTech, Save, UpdateCost, Cache, Clone, Model, Reduce, Tonnage, StartRefit }
        static readonly int[][] Orders={new[]{0,1,2},new[]{0,2,1},new[]{1,0,2},
                                        new[]{1,2,0},new[]{2,0,1},new[]{2,1,0}};
        static readonly CC._NextTurn_d__108 turn=new CC._NextTurn_d__108();
        static readonly CC._AiRefitShips_d__190 refit=new CC._AiRefitShips_d__190();
        static readonly CC._AiManageFleet_d__201 manage=new CC._AiManageFleet_d__201();
        static readonly CC._GenerateRandomDesigns_d__202 designs=new CC._GenerateRandomDesigns_d__202();
        static readonly Ship._GenerateRandomShip_d__573 ship=new Ship._GenerateRandomShip_d__573();
        static readonly CC._MoveVessels_d__203 move=new CC._MoveVessels_d__203();
        static readonly CC._ProcessTaskForces_d__173 tasks=new CC._ProcessTaskForces_d__173();
        static readonly CC._PrepareNavmeshForPlayer_d__169 mesh=new CC._PrepareNavmeshForPlayer_d__169();
        static readonly MissionGenerator._TryGenerateBattle_d__32 battle=new MissionGenerator._TryGenerateBattle_d__32();
        static readonly Player actor=new Player();
        static int frameReads;
        static int Frame() { frameReads++; return 1; }
        static void Require(bool ok) { if (!ok) throw new InvalidDataException("Replay mismatch"); }
        // Field doubles use a synthetic opening independent of any saved game.
        static readonly StudyRun.Reading Fixture=new StudyRun.Reading {
            Controller=turn.__4__this.Pointer, Player=new IntPtr(3), Nation="sample", Human=true,
            Index=-1,Year=0,Turn=0,Difficulty=0,Designs=0,Shared=0,Events=0,Historical=false,
            Cash=0,Tech=0,Training=0,Transport=0,Capacity=0,Funding=0
        };
        static ManualStart Prepared() {
            var gate=new ManualStart(false,Fixture.Controller);
            gate.Observe(Signal.Request,-1,Window.None,true);
            gate.Observe(Signal.Popup,-1,Window.Progress,true);
            gate.Observe(Signal.Returned,2,Window.Progress,true);
            gate.Observe(Signal.Poll,0,Window.Progress,true,sourceVerified:true);
            gate.Observe(Signal.Dispatch,-1,Window.Progress,true);
            Require(!gate.Failed && !gate.Started);
            return gate;
        }
        static void First(Signal signal,object owner,bool ambiguous) =>
            Gate.Observe(signal,-1,Window.Progress,signal==Signal.First && owner==turn.__4__this && !ambiguous);

        sealed class Call {
            internal readonly string Kind,Country;
            internal readonly Op Code;
            internal readonly int Id,Parent,State,Next,Flags,Attempt,Limit,Result,Reported;
            internal Call(string[] cells,int id,int parent) {
                Id=id; Parent=parent; Kind=cells[1]; Code=Enum.Parse<Op>(Kind);
                int Read(int i) => int.Parse(cells[i],CultureInfo.InvariantCulture);
                State=Read(3); Next=Read(4); Flags=Read(5); Attempt=Read(6); Limit=Read(7);
                Country=Code==Op.Refit || Code==Op.Manage || Code==Op.GenerateDesigns ||
                    Code==Op.GenerateShip || Code==Op.Move || Code==Op.Navmesh || Code==Op.Advance ||
                    Code==Op.Build || Code==Op.CheckTech ? "sample":"-";
                Result=State<0 ? -1 : Next>0 ? 1:0;
                Reported=Code==Op.Turn ? 0:-1;
            }
        }
        readonly struct Edge {
            public readonly Call C;
            public readonly bool Open;
            public Edge(Call c,bool open) { C=c; Open=open; }
        }
        sealed class Shape {
            public readonly string Label;
            public readonly Call[] Calls;
            public readonly Edge[] Edges;
            public readonly int Turns;
            public readonly ManualStart[] Gates;
            public readonly FrameLedger Ledger;
            public readonly FrameLedger.Span[] Slots;
            public readonly long[][][] Samples=new long[Runs][][];
            public Shape(string label,string[] lines,int target=Target) {
                Label=label;
                Calls=new Call[lines.Length];
                var edges=new List<Edge>();
                var stack=new Stack<Call>();
                int next=0;
                for(int i=0;i<lines.Length;i++) {
                    string[] cells=lines[i].Split('\t');
                    Require(cells.Length==8 && cells[0]==label);
                    int level=int.Parse(cells[2],CultureInfo.InvariantCulture);
                    Require(level>=0 && level<=stack.Count);
                    while (level<stack.Count) edges.Add(new Edge(stack.Pop(),false));
                    var c=Calls[i]=new Call(cells,i+1,level==0?0:stack.Peek().Id);
                    if(c.Code==Op.Turn) {
                        Require(level==0 && next>=0 && c.State==next);
                        next=c.Next;
                    }
                    stack.Push(c);
                    edges.Add(new Edge(c,true));
                }
                while (stack.Count>0) edges.Add(new Edge(stack.Pop(),false));
                Edges=edges.ToArray();
                Require(next==-1 && Edges.Length==2*Calls.Length && Edges.Last().C.Code==Op.Turn);
                Turns=(target+Calls.Length-1)/Calls.Length;
                Gates=Enumerable.Range(0,Turns*(Warm+Runs)).Select(i=>Prepared()).ToArray();
                Ledger=new FrameLedger(Calls.Length,Frame);
                Ledger.Begin();
                Slots=(FrameLedger.Span[])typeof(FrameLedger).GetField("rows",
                    BindingFlags.NonPublic|BindingFlags.Instance).GetValue(Ledger);
            }
        }
        static Shape[] Parse(byte[] bytes,int target=Target) {
            Require(bytes.Length<=65536 && bytes.All(b=>b<128));
            string normalized=Encoding.ASCII.GetString(bytes).Replace("\r\n","\n");
            string hash=Convert.ToHexString(SHA256.HashData(Encoding.ASCII.GetBytes(normalized))).ToLowerInvariant();
            Require(hash==Pin);
            var rows=normalized.Split('\n');
            Require(rows.Length==604 && rows[603]=="");
            return new[]{new Shape("quiet",rows.Skip(1).Take(198).ToArray(),target),
                         new Shape("pressure",rows.Skip(199).Take(404).ToArray(),target)};
        }

        // The same branch table and synthetic field assignments run in all arms.
        // Invoke the original private methods directly from the same partial type.
        [MethodImpl(MethodImplOptions.NoInlining)]
        static int DispatchEdge(Edge edge,Arm mode) {
            var c=edge.C;
            bool open=edge.Open, hooks=mode==Arm.Callbacks, more=c.Result==1;
            int state=open?c.State:c.Next, token=c.Id;
            switch(c.Code) {
                case Op.Turn:
                    turn.__1__state=state;
                    if(hooks) { if(open) BeforeTurn(turn,out token); else AfterTurn(turn,token,more); }
                    break;
                case Op.Refit:
                    refit.__1__state=state;
                    refit.forceSimple=(c.Flags&2)!=0; refit.force=(c.Flags&8)!=0;
                    if(hooks) { if(open) BeforeRefit(refit,out token); else AfterRefit(refit,token,more); }
                    break;
                case Op.Manage:
                    manage.__1__state=state; manage.prewarming=(c.Flags&16)!=0;
                    if(hooks) { if(open) BeforeManage(manage,out token); else AfterManage(manage,token,more); }
                    break;
                case Op.GenerateDesigns:
                    designs.__1__state=state; designs._tries_5__4=c.Attempt; designs.prewarming=(c.Flags&16)!=0;
                    if(hooks) { if(open) BeforeRandom(designs,out token); else AfterRandom(designs,token,more); }
                    break;
                case Op.GenerateShip:
                    ship.__1__state=state; ship._tryN_5__5=c.Attempt; ship._triesTotal_5__4=c.Limit;
                    ship.needWait=(c.Flags&1)!=0; ship.isSimpleRefit=(c.Flags&2)!=0; ship.useSmallAmountTries=(c.Flags&4)!=0;
                    if(hooks) { if(open) BeforeShip(ship,out token); else AfterShip(ship,token,more); }
                    break;
                case Op.Move:
                    move.__1__state=state;
                    if(hooks) { if(open) BeforeMove(move,out token); else AfterMove(move,token,more); }
                    break;
                case Op.Tasks:
                    tasks.__1__state=state;
                    if(hooks) { if(open) BeforeTasks(tasks,out token); else AfterTasks(tasks,token,more); }
                    break;
                case Op.Navmesh:
                    mesh.__1__state=state;
                    if(hooks) { if(open) BeforeMesh(mesh,out token); else AfterMesh(mesh,token,more); }
                    break;
                case Op.Battle:
                    battle.__1__state=state;
                    if(hooks) { if(open) BeforeBattle(battle,out token); else AfterBattle(battle,token,more); }
                    break;
                default:
                    if(!hooks) break;
                    if(!open) { Leave(token); break; }
                    switch(c.Code) {
                        case Op.Advance: Advance(actor,out token); break;
                        case Op.Build: Build(actor,out token); break;
                        case Op.CheckTech: CheckTech(actor,out token); break;
                        case Op.Save: Save(out token); break;
                        case Op.UpdateCost: UpdateCost(out token); break;
                        case Op.Cache: Cache(out token); break;
                        case Op.Clone: Clone(out token); break;
                        case Op.Model: Model(c.Flags!=0,out token); break;
                        case Op.Reduce: Reduce(out token); break;
                        case Op.Tonnage: Tonnage(out token); break;
                        case Op.StartRefit: StartRefit(out token); break;
                        default: throw new InvalidOperationException();
                    }
                    break;
            }
            if(mode==Arm.Ledger) {
                if(open) token=Data.Enter(c.Kind,c.State,c.Country,c.Attempt,c.Limit,c.Flags);
                else Data.Leave(token,c.Result,c.Next,c.Reported);
            }
            return token;
        }
        [MethodImpl(MethodImplOptions.NoInlining)]
        static uint Loop(Shape shape,int round,Arm mode) {
            uint checksum=2166136261;
            for(int j=0;j<shape.Turns;j++) {
                Gate=shape.Gates[round*shape.Turns+j];
                TurnEnded=false;
                Data.Count=0;
                foreach(var edge in shape.Edges) {
                    int actual=DispatchEdge(edge,mode);
                    Require(actual==edge.C.Id);
                    checksum=unchecked((checksum^(uint)(edge.Open?actual:-actual))*16777619u);
                }
                Require(!Gate.Failed && TurnEnded==(mode==Arm.Callbacks) && Data.Top==0 && Data.Depth==0 &&
                        Data.Count==(mode==Arm.Off?0:shape.Calls.Length));
            }
            return checksum;
        }
        static void Validate(Shape shape,Arm mode) {
            Require(Data.Active && !Data.Ended && Data.Dropped==0 && Data.Errors==0 && Data.OffThread==0);
            Require(frameReads==(mode==Arm.Off?0:shape.Edges.Length*shape.Turns));
            if(mode==Arm.Off) return;
            foreach(var c in shape.Calls) {
                ref var r=ref shape.Slots[c.Id-1];
                Require(r.Kind==c.Kind && r.Nation==c.Country && r.Parent==c.Parent && r.State==c.State &&
                    r.Next==c.Next && r.Result==c.Result && r.Flags==c.Flags && r.Attempt==c.Attempt &&
                    r.Limit==c.Limit && r.Reported==c.Reported && r.Frame0==1 && r.Frame1==1);
            }
        }
        static void Triple(Shape shape,int round,int order,bool warm) {
            Data=shape.Ledger;
            long[][] clocks=new long[3][];
            uint? expected=null;
            foreach(int arm in Orders[order]) {
                frameReads=0;
                int g0=GC.CollectionCount(0),g1=GC.CollectionCount(1),g2=GC.CollectionCount(2);
                long bytes=GC.GetAllocatedBytesForCurrentThread(),cpu=WindowsClock.Cpu();
                long start=Stopwatch.GetTimestamp();
                uint current=Loop(shape,round,(Arm)arm);
                long elapsed=Stopwatch.GetTimestamp()-start;
                long used=WindowsClock.Cpu()-cpu,allocated=GC.GetAllocatedBytesForCurrentThread()-bytes;
                clocks[arm]=new long[]{elapsed,used,allocated,GC.CollectionCount(0)-g0,
                                       GC.CollectionCount(1)-g1,GC.CollectionCount(2)-g2};
                Require(elapsed>0 && cpu>=0 && used>=0 && allocated>=0 && (!expected.HasValue || expected.Value==current));
                Validate(shape,(Arm)arm);
                expected=current;
            }
            if(!warm) shape.Samples[round-Warm]=clocks;
        }
        static object Benchmark(Shape[] shapes) {
            // Complete six-order blocks. Reverse the shape order in the next
            // block, so each ordering appears equally in either position.
            for(int i=0;i<Warm+Runs;i++) {
                for(int j=0;j<2;j++) {
                    int k=(i/6+j)%2;
                    Triple(shapes[k],i,(i+3*k)%6,i<Warm);
                }
            }
            return new {schema=1,split="managed-trace-control",source=Pin,frequency=Stopwatch.Frequency,
                warmups=Warm,triples=Runs,target=Target,eligible_for_timing=false,
                shapes=shapes.Select((s,k)=>new {shape=s.Label,calls=s.Calls.Length,turns=s.Turns,
                    samples=s.Samples.Select((v,i)=>new {order=(i+3*k)%6,off=v[0],ledger=v[1],callbacks=v[2]})})};
        }
        static void CheckArms(Shape shape,int order) {
            Data=shape.Ledger;
            var checks=new HashSet<uint>();
            foreach(int arm in Orders[order]) {
                frameReads=0;
                checks.Add(Loop(shape,order,(Arm)arm));
                Validate(shape,(Arm)arm);
            }
            Require(checks.Count==1);
        }
        static object SelfCheck(Shape[] shapes=null) {
            Require(Fixture.Nation==actor.data.name && Fixture.Controller==turn.__4__this.Pointer &&
                    Fixture.Events==0 && Fixture.Human && Fixture.Index<0);
            var demo=new[]{"test\tTurn\t0\t0\t18\t0\t-1\t-1",
                "test\tRefit\t0\t0\t2\t2\t-1\t-1",
                "test\tGenerateShip\t0\t0\t20\t7\t0\t1",
                "test\tModel\t1\t-1\t-1\t1\t-1\t-1",
                "test\tGenerateShip\t0\t20\t-1\t7\t0\t1",
                "test\tTurn\t0\t18\t-1\t0\t-1\t-1",
                "test\tSave\t1\t-1\t-1\t0\t-1\t-1"};
            var test=new Shape("test",demo,14);
            for(int order=0;order<6;order++) CheckArms(test,order);
            void Reject(Action action) {
                try { action(); } catch(InvalidDataException) { return; }
                throw new InvalidDataException("Bad control accepted");
            }
            Reject(()=>Parse(new byte[]{0}));
            Reject(()=>new Shape("test",demo.Skip(1).ToArray(),1));
            Reject(()=>new Shape("test",demo.Take(3).ToArray(),1));
            Reject(()=>new Shape("test",new[]{demo[0],demo[6].Replace("\t1\t","\t4\t")},1));
            if(shapes!=null) foreach(var s in shapes) CheckArms(s,0);
            return new {schema=1,split="managed-trace-control-checks",orders=6,negative_controls=4,
                        checked_shapes=shapes?.Length??0,ok=true};
        }
        static int Main(string[] args) {
            try {
                ObserveStart=First;
                object report;
                if(args.Length==0) report=SelfCheck();
                else if(args.Length==2 && args[0]=="--check") {
                    Require(new FileInfo(args[1]).Length<=65536);
                    report=SelfCheck(Parse(File.ReadAllBytes(args[1]),1));
                }
                else {
                    Require(args.Length==2 && args[0]=="--measure" && Environment.Is64BitProcess &&
                            Environment.Version.Major==6 && Stopwatch.IsHighResolution &&
                            Environment.GetEnvironmentVariable("DOTNET_TieredCompilation")=="0" &&
                            (Environment.GetEnvironmentVariable("COMPlus_TieredCompilation")??"0")=="0" &&
                            new FileInfo(args[1]).Length<=65536);
                    report=Benchmark(Parse(File.ReadAllBytes(args[1])));
                }
                Console.WriteLine(JsonSerializer.Serialize(report));
                return 0;
            } catch {
                Console.Error.WriteLine("Invalid replay inputs, clock or runtime. No measurement.");
                return 1;
            }
        }
    }
}
