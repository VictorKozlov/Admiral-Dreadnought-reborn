// PERF-04. Shared by the synthetic executable and a separate, entry-point-free lab library.
#if (!COST_FIXTURE && !COST_LIBRARY) || (COST_FIXTURE && COST_LIBRARY) || !HULL_OBSERVER
#error Use the isolated ObserverCost build
#endif
using System;
using System.Diagnostics;
using System.Text.Json;
using System.Threading;
using AdmiralLab;

namespace ObserverStudy
{
    internal readonly struct Inputs
    {
        readonly IntPtr ship, kind;
        readonly int tons, bonus, speed, displacementExponent, speedExponent, multiplier;
        public readonly int Tonnage;
        public IntPtr Owner => ship;
        public static int Bits(float x) {
            Kernel.Check(float.IsFinite(x) && x>0);
            return BitConverter.SingleToInt32Bits(x);
        }
        public Inputs(IntPtr vessel,IntPtr type,float t,float b,float v,float et,float ev,float m) {
            Kernel.Check(vessel!=IntPtr.Zero && type!=IntPtr.Zero && vessel!=type);
            ship=vessel; kind=type;
            tons=Bits(t); bonus=Bits(b); speed=Bits(v);
            displacementExponent=Bits(et); speedExponent=Bits(ev); multiplier=Bits(m);
            Tonnage=Bits(t*b);
        }
        public bool Same(in Inputs other) => ship==other.ship && kind==other.kind &&
            tons==other.tons && bonus==other.bonus && speed==other.speed &&
            displacementExponent==other.displacementExponent && speedExponent==other.speedExponent &&
            multiplier==other.multiplier && Tonnage==other.Tonnage;
        public int[] Numbers() => new[] {tons,bonus,speed,displacementExponent,speedExponent,multiplier};
    }

    internal interface ISubject
    {
        int Frame();
        Inputs Read(bool attached);
        void Install(Counter hooks);
        float EnginePower();
        object RouteChecks();
    }

    internal sealed class Batch
    {
        public string phase, arm;
        public int index, frame, entries, exits;
        public long start, stop, cpu0, cpu1, bytes0, bytes1;
        public int[] before, after;
        public int[] power=new int[Kernel.N], tons;
        public int first, count;
    }

    // The same prefix and postfix remain attached throughout all post-install blocks.
    // No throw, result assignment or suppression of the game method from either observer.
    internal sealed class Counter
    {
        readonly int thread;
        readonly Inputs witness;
        readonly FrameLedger ledger;
        Batch batch;
        int armed, fault, pending, row;
        internal int Expected;
        internal Counter(FrameLedger data,in Inputs sample) {
            ledger=data;
            witness=sample;
            thread=Environment.CurrentManagedThreadId;
        }
        bool Mine => Environment.CurrentManagedThreadId==thread;
        internal void Reject() => Interlocked.Exchange(ref fault,1);
        internal bool Sampling => Volatile.Read(ref armed)!=0;
        internal bool OwnerWindow() {
            if (!Sampling) return false;
            if (Mine) return true;
            Reject();
            return false;
        }
        internal void Open(Batch b) {
            Kernel.Check(Mine && !Sampling && batch==null && pending==0 && row==0);
            batch=b;
            Expected=0;
            Volatile.Write(ref armed,1);
        }
        internal void Close() {
            Volatile.Write(ref armed,0);
            batch=null;
            Kernel.Check(Mine && pending==0 && row==0 && Volatile.Read(ref fault)==0);
        }
        internal int Enter(IntPtr ship) {
            if (!Sampling) return 0;
            try {
                if (!Mine || ship!=witness.Owner || pending!=0 || Expected!=batch.entries+1 ||
                    Expected>Kernel.N || batch.entries!=batch.exits || batch.tons.Length!=Kernel.N) {
                    Reject(); return 0;
                }
                pending=++batch.entries;
                if (batch.arm=="ledger") {
                    row=ledger.Enter("ShipTonnage");
                    if (row==0) Reject();
                }
                return pending;
            } catch { Reject(); return 0; }
        }
        internal void Leave(int ticket,IntPtr ship,float result) {
            if (ticket==0) return;
            try {
                if (!Sampling || !Mine || ticket!=pending || Expected!=ticket || ship!=witness.Owner ||
                    ticket!=batch.exits+1) { Reject(); return; }
                int bits=BitConverter.SingleToInt32Bits(result);
                if (row>0) ledger.Leave(row,result:bits);
                if (bits!=witness.Tonnage) Reject();
                batch.tons[batch.exits++]=bits;
                row=0;
                pending=0;
            } catch { Reject(); }
        }
    }

    internal sealed class Kernel
    {
        internal const int N=256, Pairs=16, Prelude=6, PostWarm=4;
        // Each four-pair group balances order and linear drift. A means counter first.
        const string Order="ABBABAABBAABABBA";
        readonly ISubject target;
        readonly bool attach;
        readonly int thread;
        readonly Batch[] blocks=new Batch[Prelude+PostWarm+2*Pairs];
        bool consumed;
        internal static void Check(bool ok) {
            if (!ok) throw new InvalidOperationException("Observer cost conditions failed");
        }
        internal Kernel(ISubject subject,int mainThread,bool withObserver) {
            Check(subject!=null && mainThread==Environment.CurrentManagedThreadId);
            target=subject; thread=mainThread; attach=withObserver;
            for (int k=0;k<blocks.Length;k++) {
                int j=k-Prelude-PostWarm;
                bool second=(j&1)==1;
                bool full=(j<0 ? j==-3 || j==-2 : second==(Order[j/2]=='A'));
                bool hooked=withObserver && k>=Prelude;
                blocks[k]=new Batch { index=k,
                    phase=k<2?"warm":k<Prelude?"prelude":j<0?"rewarm":"paired",
                    arm=hooked ? (full?"ledger":"counter") : "plain",
                    tons=hooked ? new int[N] : Array.Empty<int>() };
            }
        }

        internal string Run() {
            Check(!consumed && Environment.CurrentManagedThreadId==thread);
            consumed=true;
            var inputs=target.Read(false);
            int frame=target.Frame();
            Check(frame>=0 && inputs.Owner!=IntPtr.Zero && inputs.Tonnage>0);
            var data=new FrameLedger(N*(Pairs+PostWarm/2),target.Frame);
            var hooks=new Counter(data,inputs);
            int previous=0;
            bool live=false;
            data.Begin();
            try {
                foreach (Batch b in blocks) {
                    if (attach && b.index==Prelude) {
                        Check(inputs.Same(target.Read(false)));
                        target.Install(hooks);
                        live=true;
                    }
                    var before=target.Read(live);
                    Check(inputs.Same(before) && frame==target.Frame() && data.Ticks<15L*Stopwatch.Frequency);
                    b.before=before.Numbers();
                    b.frame=frame;
                    b.first=data.Count;
                    hooks.Open(b);
                    try {
                        b.cpu0=WindowsClock.Cpu();
                        b.bytes0=GC.GetAllocatedBytesForCurrentThread();
                        b.start=data.Ticks;
                        for (int i=0;i<N;i++) {
                            hooks.Expected=i+1;
                            b.power[i]=BitConverter.SingleToInt32Bits(target.EnginePower());
                            hooks.Expected=0;
                        }
                        b.stop=data.Ticks;
                        b.bytes1=GC.GetAllocatedBytesForCurrentThread();
                        b.cpu1=WindowsClock.Cpu();
                    } finally { hooks.Close(); }
                    b.count=data.Count-b.first;
                    var after=target.Read(live);
                    b.after=after.Numbers();
                    Check(inputs.Same(after) && frame==target.Frame() && Environment.CurrentManagedThreadId==thread);
                    Check(data.Dropped==0 && data.Errors==0 && data.OffThread==0 && data.Top==0 && data.Depth==0 &&
                          b.entries==(live?N:0) && b.entries==b.exits && b.count==(b.arm=="ledger"?N:0));
                    Check(b.start>=0 && b.stop>b.start && b.cpu1>=b.cpu0 && b.cpu0>=0 &&
                          b.bytes0>=0 && b.bytes1>=b.bytes0 && b.stop<15L*Stopwatch.Frequency);
                    if (previous==0) previous=Inputs.Bits(BitConverter.Int32BitsToSingle(b.power[0]));
                    foreach (int value in b.power) Check(value==previous);
                }
                Check(inputs.Same(target.Read(live)) && target.Frame()==frame &&
                      data.Count==(attach?N*(Pairs+PostWarm/2):0));
            } finally {
                // Finish() is for campaign turns and would write a false turn file.
                data.Active=false;
                data.Ended=true;
            }
            // Serialize only once the callback window has closed. No pointers in the receipt.
            var rows=new long[data.Count][];
            foreach (var b in blocks) {
                long last=b.start;
                for (int j=b.first;j<b.first+b.count;j++) {
                    ref readonly var r=ref data.ActiveAncestor(j+1);
                    Check(r.Parent==0 && r.Kind=="ShipTonnage" && r.Result==inputs.Tonnage &&
                          r.Start>=last && r.Stop>=r.Start && r.Stop<=b.stop &&
                          r.Frame0==frame && r.Frame1==frame && r.Cpu0>=b.cpu0 && r.Cpu1<=b.cpu1 &&
                          r.Bytes0>=b.bytes0 && r.Bytes1<=b.bytes1);
                    rows[j]=new long[]{j+1,r.Parent,r.Start,r.Stop,r.Cpu0,r.Cpu1,r.Bytes0,r.Bytes1,
                                       r.Frame0,r.Frame1,r.Result};
                    last=r.Stop;
                }
            }
#if COST_FIXTURE
            const string split="synthetic-observer-cost";
#else
            const string split="detached-observer-cost";
#endif
            return JsonSerializer.Serialize(new {schema=1,build=20510515,split,attach,native=target.RouteChecks(),
                frequency=Stopwatch.Frequency,
                calls=N,order=Order,blocks,rows,kind="ShipTonnage",errors=data.Errors,dropped=data.Dropped,
                off_thread=data.OffThread,complete=true},new JsonSerializerOptions{IncludeFields=true});
        }
    }
}
