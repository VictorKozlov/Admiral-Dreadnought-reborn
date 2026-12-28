// PERF-11 / PERF-04. Standalone FrameLedger component experiment.
// No arguments runs deterministic checks. --measure shapes.tsv explicitly
// requests paired timing of anonymous, contiguous, balanced call shapes.
using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace AdmiralLab
{
    internal static class ClockReplay
    {
        static readonly string[] Arms={"control-light","control-trace","nine-light","nine-trace"};
        static readonly int[] Counts={80,183,237,404};
        const int Warmup=6, Measured=40, Target=131072, MaxBytes=65536;

        static void Require(bool valid)
        {
            if (!valid) throw new InvalidDataException("Invalid replay");
        }

        sealed class Shape
        {
            internal readonly string Label;
            internal readonly int[] Events;
            internal readonly int Roots,Depth,Calls,Turns;
            internal Shape(string label,int[] events)
            {
                Require(events.Length>0 && events.Length%2==0);
                Label=label;
                Events=events;
                Calls=events.Length/2;
                int[] stack=new int[Calls];
                int top=0,id=0;
                foreach (int ev in events) {
                    if (ev>0) {
                        Require(ev==++id && id<=Calls);
                        if (top==0) Roots++;
                        stack[top++]=ev;
                        Depth=Math.Max(Depth,top);
                    } else {
                        Require(ev<0 && top>0 && -stack[--top]==ev);
                    }
                }
                Require(top==0 && id==Calls);
                Turns=(Target+Calls-1)/Calls;
            }
        }

        static Shape[] Parse(byte[] source)
        {
            Require(source.Length>0 && source.Length<=MaxBytes && source.All(b=>b<128));
            string text=Encoding.ASCII.GetString(source).Replace("\r\n","\n");
            Require(!text.Contains('\r'));
            if (text.EndsWith("\n",StringComparison.Ordinal)) text=text.Substring(0,text.Length-1);
            string[] lines=text.Split('\n');
            Require(lines.Length==1+Counts.Sum()*2 && lines[0]=="shape\tevent");
            var shapes=new Shape[Arms.Length];
            int i=1;
            for (int group=0;group<Arms.Length;group++) {
                int[] events=new int[Counts[group]*2];
                string prefix=Arms[group]+"\t";
                for (int j=0;j<events.Length;j++) {
                    string line=lines[i++];
                    Require(line.StartsWith(prefix,StringComparison.Ordinal));
                    string token=line.Substring(prefix.Length);
                    Require(int.TryParse(token,NumberStyles.AllowLeadingSign,CultureInfo.InvariantCulture,out int ev)
                            && ev.ToString(CultureInfo.InvariantCulture)==token);
                    events[j]=ev;
                }
                shapes[group]=new Shape(Arms[group],events);
            }
            return shapes;
        }

        sealed class Recorder
        {
            internal readonly Shape Shape;
            internal readonly FrameLedger Ledger;
            internal readonly Pair[] Pairs=new Pair[Measured];
            internal int Reads;
            // A counted delegate with a stable frame value, no engine access.
            int Frame() { Reads++; return 1; }
            internal Recorder(Shape shape)
            {
                Shape=shape;
                Ledger=new FrameLedger(shape.Calls,Frame);
                Ledger.Begin();
            }
        }

        // Both arms traverse identical nested events, compute the same
        // checksum and reuse the same entry slots. The recorded arm also
        // invokes the real FrameLedger operations. No timers or synthetic
        // game work are inserted inside the control's event loop.
        [MethodImpl(MethodImplOptions.NoInlining)]
        static uint Run(Recorder run,bool record,int turns)
        {
            var ledger=run.Ledger;
            int[] events=run.Shape.Events;
            uint checksum=2166136261u;
            int mismatch=0;
            for (int j=0;j<turns;j++) {
                Require(ledger.Top==0 && ledger.Depth==0);
                // Only this engine-free fixture reuses a completed shape.
                // No Begin/Finish, heap allocation or file work is timed.
                ledger.Count=0;
                for (int k=0;k<events.Length;k++) {
                    int ev=events[k],token=ev;
                    if (ev>0) {
                        if (record) token=ledger.Enter("Turn");
                        mismatch |= token^ev;
                    } else if (record) {
                        ledger.Leave(-ev);
                    }
                    checksum=unchecked((checksum^(uint)token)*16777619u);
                }
            }
            Require(mismatch==0);
            return checksum;
        }

        static void Validate(Recorder run,bool record,int turns)
        {
            var ledger=run.Ledger;
            Require(ledger.Active && !ledger.Ended && ledger.OnOwner() && ledger.Top==0 &&
                    ledger.Depth==0 && ledger.Dropped==0 && ledger.Errors==0 && ledger.OffThread==0 &&
                    ledger.Count==(record ? run.Shape.Calls : 0) &&
                    run.Reads==(record ? run.Shape.Events.Length*turns : 0));
        }

        readonly struct Batch
        {
            public long wall_ticks { get; }
            public long cpu_100ns { get; }
            public long allocated_bytes { get; }
            public int gc0 { get; }
            public int gc1 { get; }
            public int gc2 { get; }
            internal bool Collected => gc0!=0 || gc1!=0 || gc2!=0;
            internal Batch(long elapsed,long cpu,long bytes,int g0,int g1,int g2)
            {
                Require(elapsed>0 && cpu>=0 && bytes>=0 && g0>=0 && g1>=0 && g2>=0);
                wall_ticks=elapsed; cpu_100ns=cpu; allocated_bytes=bytes;
                gc0=g0; gc1=g1; gc2=g2;
            }
        }

        readonly struct Pair
        {
            public int index { get; }
            public bool recorded_first { get; }
            public Batch control { get; }
            public Batch recorded { get; }
            internal Pair(int ordinal,bool first,Batch plain,Batch active)
            {
                index=ordinal; recorded_first=first; control=plain; recorded=active;
            }
        }

        static Batch Measure(Recorder run,bool record,out uint checksum)
        {
            int n=run.Shape.Turns;
            run.Reads=0;
            int g0=GC.CollectionCount(0),g1=GC.CollectionCount(1),g2=GC.CollectionCount(2);
            long bytes=GC.GetAllocatedBytesForCurrentThread();
            long cpu=WindowsClock.Cpu();
            long start=Stopwatch.GetTimestamp();
            checksum=Run(run,record,n);
            long elapsed=Stopwatch.GetTimestamp()-start;
            long cpuEnd=WindowsClock.Cpu();
            long allocated=GC.GetAllocatedBytesForCurrentThread()-bytes;
            var batch=new Batch(elapsed,cpuEnd-cpu,allocated,GC.CollectionCount(0)-g0,
                                GC.CollectionCount(1)-g1,GC.CollectionCount(2)-g2);
            Require(cpu>=0 && cpuEnd>=cpu);
            Validate(run,record,n);
            return batch;
        }

        static void Round(Recorder[] shapes,int round,bool warm)
        {
            // Two successive rounds share a rotation and exchange arm
            // order. Each shape occupies each position ten times in 40.
            for (int j=0;j<shapes.Length;j++) {
                int k=(j+round/2)%shapes.Length;
                bool first=((round+k)&1)==0;
                var run=shapes[k];
                Batch a=Measure(run,first,out uint left);
                Batch b=Measure(run,!first,out uint right);
                Require(left==right);
                if (!warm)
                    run.Pairs[round]=new Pair(round+1,first,first?b:a,first?a:b);
            }
        }

        static double Quantile(double[] sorted,double fraction)
        {
            Require(sorted.Length>0 && fraction>=0 && fraction<=1);
            double rank=(sorted.Length-1)*fraction;
            int lo=(int)rank,hi=(int)Math.Ceiling(rank);
            return sorted[lo]+(sorted[hi]-sorted[lo])*(rank-lo);
        }

        static object Distribution(double[] values)
        {
            Require(values.All(v=>double.IsFinite(v)));
            Array.Sort(values);
            return new {p05=Quantile(values,.05),median=Quantile(values,.50),p95=Quantile(values,.95)};
        }

        static object Summary(Shape shape,Pair[] pairs)
        {
            int n=shape.Turns,calls=n*shape.Calls;
            double seconds=1d/Stopwatch.Frequency;
            double Net(Pair p) => (p.recorded.wall_ticks-p.control.wall_ticks)*seconds*1e9/calls;
            double Middle(Func<Pair,bool> condition) =>
                Quantile(pairs.Where(condition).Select(Net).OrderBy(x=>x).ToArray(),.5);
            bool NoGc(Pair p) => !p.control.Collected && !p.recorded.Collected;
            object Stats(Func<Pair,Batch> choose)
            {
                Batch[] a=pairs.Select(choose).ToArray();
                return new {
                    ms_per_turn=Distribution(a.Select(x=>x.wall_ticks*seconds*1000/n).ToArray()),
                    ns_per_call=Distribution(a.Select(x=>x.wall_ticks*seconds*1e9/calls).ToArray()),
                    cpu_ms_per_turn=Distribution(a.Select(x=>x.cpu_100ns/10000d/n).ToArray()),
                    allocated_bytes_per_turn=Distribution(a.Select(x=>(double)x.allocated_bytes/n).ToArray()),
                    gc_batches=a.Count(x=>x.Collected),allocating_batches=a.Count(x=>x.allocated_bytes>0),
                    zero_cpu_batches=a.Count(x=>x.cpu_100ns==0)
                };
            }
            Require(pairs.Length==Measured && pairs.Count(p=>p.recorded_first)==Measured/2 &&
                    pairs.Select((p,i)=>p.index==i+1 && p.control.wall_ticks>0 && p.recorded.wall_ticks>0 &&
                                      (i==0 || p.recorded_first!=pairs[i-1].recorded_first)).All(x=>x));
            double activeFirst=Middle(p=>p.recorded_first),plainFirst=Middle(p=>!p.recorded_first);
            double early=Middle(p=>p.index<=Measured/2),late=Middle(p=>p.index>Measured/2);
            int clean=pairs.Count(NoGc);
            return new {
                shape=shape.Label,calls=shape.Calls,roots=shape.Roots,max_depth=shape.Depth,
                turns_per_batch=n,calls_per_batch=calls,frame_reads_per_recorded_batch=2*calls,
                control=Stats(p=>p.control),recorded=Stats(p=>p.recorded),
                paired=new {
                    ms_per_turn=Distribution(pairs.Select(p=>
                        (p.recorded.wall_ticks-p.control.wall_ticks)*seconds*1000/n).ToArray()),
                    ns_per_call=Distribution(pairs.Select(Net).ToArray()),
                    cpu_ms_per_turn=Distribution(pairs.Select(p=>
                        (p.recorded.cpu_100ns-p.control.cpu_100ns)/10000d/n).ToArray()),
                    allocated_bytes_per_turn=Distribution(pairs.Select(p=>
                        (p.recorded.allocated_bytes-p.control.allocated_bytes)/(double)n).ToArray())
                },
                sensitivity=new {
                    recorded_first_pairs=Measured/2,control_first_pairs=Measured/2,
                    recorded_first_ns_per_call=activeFirst,control_first_ns_per_call=plainFirst,
                    order_difference_ns_per_call=activeFirst-plainFirst,
                    first_half_ns_per_call=early,second_half_ns_per_call=late,
                    drift_ns_per_call=late-early,nonpositive_pairs=pairs.Count(p=>Net(p)<=0),
                    gc_free_pairs=clean,gc_free_median_ns_per_call=clean==0 ? (double?)null : Middle(NoGc)
                },
                pairs
            };
        }

        static object Benchmark(byte[] source)
        {
            var runs=Parse(source).Select(s=>new Recorder(s)).ToArray();
            Require(Stopwatch.Frequency>0);
            for (int i=0;i<Warmup;i++) Round(runs,i,true);
            for (int i=0;i<Measured;i++) Round(runs,i,false);
            return new {
                schema=1,split="engine-free-clock-replay",
                source_sha256=Convert.ToHexString(SHA256.HashData(source)).ToLowerInvariant(),
                frequency=Stopwatch.Frequency,warmup_pairs=Warmup,measured_pairs=Measured,
                target_calls_per_batch=Target,eligible_for_timing=false,
                estimator="Recorded minus control within each pair. Linear quantiles on rank (n-1)p.",
                checks=new {balanced_scopes=true,entry_ids=true,checksums_match=true,
                            frame_counts=true,errors=0,dropped=0,off_thread=0},
                limitations=new[] {
                    "Synthetic frame delegate and warm reused rows. Only FrameLedger Enter and Leave are replayed.",
                    "No Harmony, Unity, game methods, dispatch, string creation, setup, file output or proof handling.",
                    "Thread CPU is quantized. GC counts cover the process. Allocation bytes cover the replay thread.",
                    "Repeated batches on one host. Neither stock speed nor a bound on total observer cost is established."
                },
                shapes=runs.Select(r=>Summary(r.Shape,r.Pairs)).ToArray()
            };
        }

        static byte[] ReadInput(string file)
        {
            using var stream=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read);
            long length=stream.Length;
            Require(length>0 && length<=MaxBytes);
            byte[] bytes=new byte[(int)length];
            int pos=0;
            while (pos<bytes.Length) {
                int read=stream.Read(bytes,pos,bytes.Length-pos);
                Require(read>0);
                pos+=read;
            }
            Require(stream.ReadByte()==-1);
            return bytes;
        }

        static object SelfCheck()
        {
            int checks=0;
            void Ok(bool valid) { Require(valid); checks++; }
            void Refuse(Action attempt)
            {
                try { attempt(); }
                catch (InvalidDataException) { checks++; return; }
                throw new InvalidDataException("Expected invalid fixture");
            }
            var source=new StringBuilder("shape\tevent\n");
            for (int k=0;k<Arms.Length;k++)
                for (int j=1;j<=Counts[k];j++)
                    source.Append(Arms[k]).Append('\t').Append(j).Append('\n')
                          .Append(Arms[k]).Append("\t-").Append(j).Append('\n');
            string valid=source.ToString();
            Shape[] Input(string text) => Parse(Encoding.ASCII.GetBytes(text));
            Ok(Input(valid).Select(s=>s.Calls).SequenceEqual(Counts));
            Ok(Input(valid.TrimEnd('\n')).All(s=>s.Roots==s.Calls && s.Depth==1));
            Ok(Input(valid.Replace("\n","\r\n")).Length==4);
            foreach (string bad in new[]{"",valid+"\n",valid.Replace("event","id"),valid.Replace("light","trace"),
                valid.Replace("\t1\n","\t01\n"),valid.Replace("\t1\n","\t+1\n"),
                valid.Replace("\t1\n","\t0\n"),valid.Replace("\t-2\n","\t-1\n"),
                valid.Replace("\t-1\n","\t-2147483648\n"),valid.Replace("\t2\n","\t1\n"),
                valid.Replace("\t2\n","\t2\tother\n")})
                Refuse(()=>Input(bad));
            Refuse(()=>Parse(new byte[]{255}));
            Refuse(()=>Parse(new byte[MaxBytes+1]));
            Refuse(()=>new Shape("test",new[]{1,2,-1,-2}));
            Refuse(()=>new Shape("test",new[]{-1,1}));
            Refuse(()=>new Shape("test",new[]{1,2,-2}));
            var shape=new Shape("test",new[]{1,2,3,-3,-2,4,-4,-1,5,-5});
            Ok(shape.Calls==5 && shape.Depth==3 && shape.Roots==2);
            var run=new Recorder(shape);
            uint plain=Run(run,false,3);
            Validate(run,false,3);
            Ok(Run(run,true,3)==plain);
            Validate(run,true,3);
            Ok(run.Reads==30 && run.Ledger.Count==5);
            run.Reads=0;
            Ok(Run(run,false,3)==plain);
            Validate(run,false,3);
            run.Ledger.Errors++;
            Refuse(()=>Validate(run,false,3));
            double[] seq={-10,0,20};
            Ok(Quantile(seq,.05)==-9 && Quantile(seq,.5)==0 && Quantile(seq,.95)==18);
            Ok(Quantile(new[]{2d,4d,6d,8d},.5)==5);
            var pairs=new Pair[Measured];
            for (int i=0;i<Measured;i++) {
                var a=new Batch(1000,0,0,0,0,0);
                var b=new Batch(i==0?900:1200,10,1,1,0,0);
                pairs[i]=new Pair(i+1,i%2==0,a,b);
            }
            using var json=JsonDocument.Parse(JsonSerializer.Serialize(Summary(shape,pairs)));
            var output=json.RootElement;
            var sensitivity=output.GetProperty("sensitivity");
            Ok(sensitivity.GetProperty("nonpositive_pairs").GetInt32()==1);
            Ok(sensitivity.GetProperty("gc_free_median_ns_per_call").ValueKind==JsonValueKind.Null);
            double expected=200*1e9/Stopwatch.Frequency/(shape.Turns*shape.Calls);
            Ok(Math.Abs(output.GetProperty("paired").GetProperty("ns_per_call").GetProperty("median")
                        .GetDouble()-expected)<1e-9);
            pairs[1]=pairs[0];
            Refuse(()=>Summary(shape,pairs));
            return new {schema=1,split="clock-replay-self-test",checks,ok=true};
        }

        static int Main(string[] args)
        {
            try {
                CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
                if (args.Length==0) Console.WriteLine(JsonSerializer.Serialize(SelfCheck()));
                else if (args.Length==2 && args[0]=="--measure")
                    Console.WriteLine(JsonSerializer.Serialize(Benchmark(ReadInput(args[1]))));
                else return 2;
                return 0;
            } catch (Exception) {
                Console.Error.WriteLine("Clock replay validation failed. No result accepted.");
                return 1;
            }
        }
    }
}
