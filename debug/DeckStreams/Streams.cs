// PERF-19. Offline stream-ownership and ordered-query experiment.
// Two synthetic Random instances are stand-ins. No actual engine state or seeds.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;

namespace Admiral.DeckSearch
{
    internal sealed class Draws
    {
        private readonly Random random;
        private readonly Draws parent;
        // One sentinel bit, then one ownership bit per request in this attempt.
        public ulong Timeline {get; private set;} = 1;
        private void Record()
        {
            Draws owner=parent ?? this;
            if ((owner.Timeline>>63)!=0) throw new InvalidOperationException("Too many requests");
            owner.Timeline=owner.Timeline*2 + (parent==null?0UL:1UL);
            Requests++;
        }
        private readonly bool consumeSingleton;
        private readonly long[] audit = new long[24];
        private int length;
        public int Requests, Integers, Singles, Doubles, ExternalCalls, SingletonCalls;
        public Draws(int seed, bool consumeSingleton, Draws parent=null)
        {
            this.parent=parent;
            this.consumeSingleton = consumeSingleton;
            random = new Random(seed);
        }
        private void Push(int kind, int bound, int value)
        {
            if (length + 2 > audit.Length) throw new InvalidOperationException("Trace capacity");
            audit[length++] = ((long)kind << 32) | (uint)bound;
            audit[length++] = value;
            Record();
        }
        public int Choice(int bound)
        {
            if (bound<1) throw new InvalidOperationException("Missing choices");
            if (bound==1) SingletonCalls++;
            int v = bound==1 && !consumeSingleton ? 0 : random.Next(0,bound);
            Push(1,bound,v); Integers++; return v;
        }
        public float Score(float total)
        {
            // Synthetic closed endpoints. The Unity state transition is unknown.
            int v = random.Next();
            Push(2,BitConverter.SingleToInt32Bits(total),v);
            Singles++;
            return (float)((double)v/(int.MaxValue-1)) * total;
        }
        public float Range(float low, float high)
        {
            double value = random.NextDouble();
            if (length + 3 > audit.Length) throw new InvalidOperationException("Trace capacity");
            audit[length++] = (3L << 32) | (uint)BitConverter.SingleToInt32Bits(low);
            audit[length++] = BitConverter.SingleToInt32Bits(high);
            audit[length++] = BitConverter.DoubleToInt64Bits(value);
            Record(); Doubles++;
            float step = (float)value * (high-low);
            return low + step;
        }
        public int External()
        {
            int v = random.Next();
            Push(4,0,v); ExternalCalls++; return v;
        }
        public bool Same(Draws other)
        {
            if (length != other.length || Requests != other.Requests) return false;
            for (int i=0; i<length; i++) if (audit[i] != other.audit[i]) return false;
            return true;
        }
        public void ResetAudit() { length=0; Timeline=1; }
    }

    internal readonly struct Box
    {
        public readonly float X,Y,Z,SizeX,SizeZ,ScaleX,ScaleZ,Weight;
        public Box(float x,float y,float z,float sizeX,float sizeZ,float scaleX,float scaleZ)
        {
            X=x; Y=y; Z=z; SizeX=sizeX; SizeZ=sizeZ; ScaleX=scaleX; ScaleZ=scaleZ;
            Weight=((sizeZ*sizeX)*scaleX)*scaleZ;
        }
        public Point Sample(Draws local,float? priorX)
        {
            float x = (SizeX*.5f)*(priorX ?? local.Range(.025f,.775f));
            float z = (SizeZ*.5f)*local.Range(-1.05f,1.05f);
            return new Point(X + ScaleX*x, Y, Z + ScaleZ*z);
        }
    }

    internal enum Fault { None, Eager, LocalChoice, LostRejection, Reversed, MissingOutside, NoScale, CrossOrder }

    internal sealed class Deck
    {
        private readonly Box[] boxes;
        private readonly int[] scratch;
        public readonly float Total;
        public Deck(float scaleX,float scaleZ, bool layered)
        {
            float end = layered ? 0f : 48f*scaleZ;
            float lift = layered ? 6f : 0f;
            boxes = new[] {
                new Box(0,3,0,16,64,scaleX,scaleZ),
                new Box(0,3+lift,end,16,32,scaleX,scaleZ),
                new Box(0,3-lift,-end,16,32,scaleX,scaleZ),
                new Box(0,3,0,0,64,scaleX,scaleZ)
            };
            scratch = new int[boxes.Length];
            double total=0;
            foreach (var b in boxes) total+=b.Weight;
            Total = (float)total;
            // Integer powers of two make exhaustion unreachable for these fixtures.
            if (!float.IsFinite(Total) || Total <= 0) throw new InvalidOperationException();
        }
        public int Reference(Draws global,int[] order,ref int visited)
        {
            // Independent copy + swap with last. Filtering before sampling or
            // eagerly draining the shuffled iterator corrupts subsequent draws.
            var entries=new List<int>{0,1,2,3};
            double sum=0;
            foreach(int k in entries) sum+=boxes[k].Weight;
            float left=global.Score((float)sum);
            while(entries.Count>0)
            {
                int slot=global.Choice(entries.Count);
                int id=entries[slot];
                order[visited++]=id;
                if (boxes[id].Weight>0)
                {
                    left=(float)((double)left-boxes[id].Weight);
                    if (left<=0) return id;
                }
                entries[slot]=entries[entries.Count-1];
                entries.RemoveAt(entries.Count-1);
            }
            throw new InvalidOperationException("Unmodeled exhausted reference");
        }
        public Point Sample(int choice, Draws local, float? priorX) => boxes[choice].Sample(local,priorX);
        public int Choose(Draws global, int[] order, ref int visited, bool eager)
        {
            float score = global.Score(Total);
            int winner=-1;
            for (int i=0;i<scratch.Length;i++) scratch[i]=i;
            for (int i=scratch.Length-1;i>=0;i--)
            {
                int position=global.Choice(i+1);
                int index=scratch[position];
                order[visited++]=index;
                float weight=boxes[index].Weight;
                // Consume the draw even for a zero-weight row.
                if (winner<0 && weight>0)
                {
                    score-=weight;
                    if (score<=0)
                    {
                        winner=index;
                        if (!eager) break;
                    }
                }
                scratch[position]=scratch[i];
            }
            // Exhaustion would enter the game's separately enumerated fallback.
            // Do not guess its draws or silently select the last candidate.
            if (winner<0) throw new InvalidOperationException("Unmodeled exhausted selector");
            return winner;
        }
        // Oracle uses a second, explicit-order algorithm for threshold tests.
        public int Ordered(float score, params int[] order)
        {
            foreach (int n in order)
            {
                if (boxes[n].Weight<=0) continue;
                score-=boxes[n].Weight;
                if (score<=0) return n;
            }
            return -1;
        }
    }

    internal sealed class Trial
    {
        public readonly Draws Shared, Local;
        public readonly Positions Source = new Positions();
        public readonly Search Query;
        public readonly Deck Shape;
        public int Attempts, Accepted, Last, First, Chosen, Child, Visited, Extra, Initializations, ScaleBits;
        public readonly int[] Visit = new int[4];
        public Point Candidate;
        private readonly Fault fault;
        private readonly bool reference;
        public int DropAt;
        public Trial(Draws shared, int seed, Mode mode, Deck shape, Fault fault=Fault.None)
        {
            Shared=shared;
            Local=new Draws(seed,true,shared);
            Query=new Search(Source,mode);
            Shape=shape;
            this.fault=fault;
            reference=mode==Mode.Original && fault==Fault.None;
        }
        public static float ChildScale(float draw)
        {
            float q=draw/.05f;
            float round = MathF.Abs(q-MathF.Truncate(q))==.5f ? MathF.Round(q)
                : q>=0 ? MathF.Floor(q+.5f) : MathF.Ceiling(q-.5f);
            return 1f + round*.05f;
        }
        public void Step(bool invalidate=false)
        {
            Shared.ResetAudit(); Local.ResetAudit();
            Visited=0; Extra=-1; Child=-1; ScaleBits=0;
            Attempts++;
            if (Attempts%257==1 && fault!=Fault.MissingOutside) Extra=Shared.External();
            if (invalidate && Attempts==1024 && Source.Count>=2)
            {
                // A changed parent or destruction need not change list length.
                Source.Move(0, new Point(31,19,-36));
                Source.Swap(0,1);
            }
            if (invalidate && Attempts==1037) Query.Rebuild();
            if (fault==Fault.LostRejection && Attempts==DropAt) return;
            float? priorX=fault==Fault.CrossOrder ? (float?)Local.Range(.025f,.775f) : null;
            Chosen=reference ? Shape.Reference(Shared,Visit,ref Visited) :
                Shape.Choose(fault==Fault.LocalChoice?Local:Shared,Visit,ref Visited,fault==Fault.Eager);
            Candidate=Shape.Sample(Chosen,Local,priorX);
            First=Query.First(Candidate);
            if (First>=0) return;
            // Model the direct calls for a nonempty set and a successful sameAs.
            // Children, scale and callback effects are synthetic witnesses only.
            Child=Local.Choice(5);
            float draw=fault==Fault.NoScale ? 0f : Local.Range(-.2f,.2f);
            ScaleBits=BitConverter.SingleToInt32Bits(ChildScale(draw));
            Point other=Candidate.Mirror();
            if (fault==Fault.Reversed) Query.AppendPair(other,Candidate);
            else Query.AppendPair(Candidate,other);
            Initializations+=2;
            Accepted++;
            Last=Attempts;
        }
        public bool Agrees(Trial other)
        {
            if (Shared.Timeline!=other.Shared.Timeline || !Shared.Same(other.Shared) || !Local.Same(other.Local) || Extra!=other.Extra ||
                Chosen!=other.Chosen || !Candidate.SameBits(other.Candidate) ||
                First!=other.First || Child!=other.Child || ScaleBits!=other.ScaleBits ||
                Visited!=other.Visited || Accepted!=other.Accepted || Attempts!=other.Attempts ||
                Source.Count!=other.Source.Count || Initializations!=other.Initializations) return false;
            for (int i=0;i<Visited;i++) if (Visit[i]!=other.Visit[i]) return false;
            if (First<0)
                for (int i=Source.Count-2;i<Source.Count;i++) if (!Source[i].SameBits(other.Source[i])) return false;
            return true;
        }
    }

    internal static class Checker
    {
        private static readonly Mode[] modes = {Mode.Original,Mode.Flat,Mode.Grid,Mode.Adaptive};
        private static void Require(bool condition, string reason)
        {
            if (!condition) throw new Exception(reason);
        }
        private static int Next(Draws[] all)
        {
            int? first=null;
            foreach(var stream in all)
            {
                stream.ResetAudit();
                int draw=stream.External();
                Require(first==null || first==draw, "Post-refresh state");
                first=draw;
            }
            return first.Value;
        }
        private static Trial[] Start(Draws[] streams, int seed, Deck shape)
        {
            return modes.Select((mode,i)=>new Trial(streams[i],seed,mode,shape)).ToArray();
        }
        private static void Check(Trial[] tests, bool invalidate=false)
        {
            foreach(var t in tests) t.Step(invalidate);
            for(int i=1;i<tests.Length;i++)
                if(!tests[0].Agrees(tests[i]))
                    throw new Exception("Divergence: "+modes[i]+" at proposal "+tests[0].Attempts);
        }
        private static void PositionsAgree(Trial[] tests)
        {
            var r=tests[0];
            Require(r.Source.Count==2*r.Accepted && r.Initializations==r.Source.Count,"Pair count");
            foreach(var t in tests)
            {
                Require(t.Source.Count==r.Source.Count,"Count changed");
                for(int i=0;i<r.Source.Count;i++)
                    Require(t.Source[i].SameBits(r.Source[i]),"Final order");
                Require(t.Local.Doubles==2*t.Attempts+t.Accepted && t.Local.Integers==t.Accepted,
                    "Vessel-stream ownership");
            }
        }
        private static object Group(string shape,Deck deck,bool singleton)
        {
            var streams=modes.Select(_=>new Draws(82951,singleton)).ToArray();
            var rows=new List<object>();
            int attempts=0, accepted=0, after=0, locals=0, outsiders=0;
            long[] checks=new long[modes.Length];
            int[] visits=new int[4], winners=new int[4];
            foreach(var c in Cases.Pressure(.12f))
            {
                var ts=Start(streams,c.Seed,deck);
                var r=ts[0];
                while(r.Attempts<c.Limit && r.Source.Count<c.Limit/2)
                {
                    Check(ts);
                    visits[r.Visited-1]++;
                    winners[r.Chosen]++;
                }
                PositionsAgree(ts);
                Require(r.Attempts==c.Limit && r.Last>0,"Unanticipated termination");
                for(int i=0;i<modes.Length;i++)
                {
                    checks[i]+=ts[i].Query.Checks;
                    Require(ts[i].Query.Fallbacks==0,"Unplanned fallback");
                }
                attempts+=r.Attempts;
                accepted+=r.Accepted;
                after+=r.Attempts-r.Last;
                locals+=r.Local.Requests;
                outsiders+=1+(r.Attempts-1)/257;
                int next=Next(ts.Select(t=>t.Local).ToArray());
                rows.Add(new {limit=c.Limit,pairs=r.Accepted,last=r.Last,next});
            }
            var s=streams[0];
            Require(s.ExternalCalls==outsiders && s.Singles==attempts && s.SingletonCalls==visits[3],
                "Unexpected shared stream counts");
            Require(s.Integers==visits[0]+2*visits[1]+3*visits[2]+4*visits[3],"Visit census");
            Require(locals==2*(attempts+accepted) && winners[3]==0,"Placement census");
            Require(checks[0]==checks[1] && checks[3]<checks[0],"Distance census");
            int requests=s.Requests;
            int outsideNext=Next(streams);
            return new {
                shape,singleton,attempts,accepted,after,visits,winners,locals,outsiders,requests,
                integers=s.Integers,scores=s.Singles,singletons=s.SingletonCalls,checks,outsideNext,rows
            };
        }
        private static object Negative(Fault fault, bool singleton)
        {
            var deck=new Deck(1,2,true);
            var a=new Trial(new Draws(919,singleton),13,Mode.Original,deck);
            var b=new Trial(new Draws(919,singleton),13,Mode.Adaptive,deck,fault);
            for(int i=1;i<=4096;i++)
            {
                a.Step();
                if (fault==Fault.LostRejection && a.First>=0 && b.DropAt==0) b.DropAt=i;
                b.Step();
                if (a.Agrees(b)) continue;
                bool sameSize=a.Source.Count==b.Source.Count;
                bool shared=!a.Shared.Same(b.Shared), local=!a.Local.Same(b.Local);
                bool reordered=a.Shared.Timeline!=b.Shared.Timeline;
                if(fault==Fault.CrossOrder)
                    Require(reordered && sameSize && !shared && !local && a.Candidate.SameBits(b.Candidate),
                        "Interleaving control failed");
                if(fault==Fault.LostRejection)
                {
                    Require(i==b.DropAt && sameSize && shared && local,"Dropped draw not detected");
                    for(int n=0;n<a.Source.Count;n++)
                        Require(a.Source[n].SameBits(b.Source[n]),"Unexpected visible change");
                    // No queries or callbacks are executed here. Simulate the
                    // next unrelated consumer after otherwise identical hulls.
                    a.Shared.ResetAudit(); b.Shared.ResetAudit();
                    a.Local.ResetAudit(); b.Local.ResetAudit();
                    Require(a.Shared.External()!=b.Shared.External() && a.Local.External()!=b.Local.External(),
                        "Dropped rejection did not perturb both next consumers");
                }
                return new {fault=fault.ToString(),singleton,first=i,sameSize,shared,local,reordered};
            }
            throw new Exception("Fault escaped: "+fault);
        }
        private static object Interrupt(bool singleton)
        {
            var streams=modes.Select(_=>new Draws(3204,singleton)).ToArray();
            var deck=new Deck(1,2,true);
            var ts=Start(streams,13,deck);
            for(int i=1;i<=1228;i++) Check(ts,true);
            PositionsAgree(ts);
            int[] misses=ts.Select(t=>t.Query.Fallbacks).ToArray();
            Require(misses.SequenceEqual(new[] {0,13,13,13}) && ts[3].Query.Builds==2,"Stale snapshot");
            int before=streams[0].Requests;
            int placed=ts[0].Accepted;
            int successor=Next(streams);
            // Interrupt before limit, consume an unrelated draw, discard the
            // snapshot, and start a new vessel with continuing global draws.
            var restarted=Start(streams,31,new Deck(2,2,false));
            foreach(var t in restarted)
                Require(t.Source.Count==0 && t.Shared.Requests==before+1 &&
                        t.Local.Requests==0 && t.Query.Checks==0,"Stale restart");
            for(int i=0;i<2048;i++) Check(restarted);
            PositionsAgree(restarted);
            int next=Next(streams), vessel=Next(restarted.Select(t=>t.Local).ToArray());
            return new {singleton,misses,placed,before,successor,next,vessel,restarted=restarted[0].Accepted};
        }
        public static void Main()
        {
            var deck=new Deck(1,1,false);
            Require(Trial.ChildScale(.025f)==1f && Trial.ChildScale(-.025f)==1f &&
                    Trial.ChildScale(.075f)==1.1f && Trial.ChildScale(-.075f)==.9f &&
                    Trial.ChildScale(0f)==1f,"Child scale");
            int[] order={3,0,1,2};
            Require(deck.Total==2048 && deck.Ordered(0,order)==0 &&
                    deck.Ordered(1024,order)==0 && deck.Ordered(MathF.BitIncrement(1024),order)==1 &&
                    deck.Ordered(2048,order)==2 && deck.Ordered(MathF.BitIncrement(2048),order)==-1,
                    "Zero, exact, next or exhausted threshold");
            var groups=new List<object>();
            var interruptions=new List<object>();
            var faults=new List<object>();
            foreach(bool singleton in new[] {false,true})
            {
                interruptions.Add(Interrupt(singleton));
                foreach(Fault f in Enum.GetValues(typeof(Fault)))
                    if (f!=Fault.None) faults.Add(Negative(f,singleton));
                groups.Add(Group("narrow",new Deck(.5f,1,false),singleton));
                groups.Add(Group("stacked",new Deck(1,2,true),singleton));
                groups.Add(Group("wide",new Deck(2,2,false),singleton));
            }
            Console.WriteLine(JsonSerializer.Serialize(new {
                schema="admiral.deck-streams.v1",scope="synthetic",
                modes=modes.Select(m=>m.ToString()).ToArray(),groups,faults,interruptions
            }));
        }
    }
}
