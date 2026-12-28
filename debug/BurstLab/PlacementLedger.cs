// PERF-04. Bounded counters for part placement. No game references or I/O.
using System;
using System.Diagnostics;
using System.Threading;

namespace AdmiralLab
{
    internal sealed class PlacementLedger
    {
        internal enum Op { LoadModel, Colliders, FindMount, CanPlace, Soft, Mount, Unmount, Add, Remove, Groups }
        const int MaxDepth=48, Methods=10;
        struct Scope {
            public int Token, Kind;
            public long Start, Children;
        }
        struct Cell {
            public int Calls;
            public long Total, Direct, Max;
        }
        struct Row {
            public int Id, Before, After, Wait0, Wait1, Desired0, Desired1;
            public long Begin, End, Covered;
        }
        readonly Scope[] stack=new Scope[MaxDepth];
        readonly Row[] rows=new Row[1024];
        readonly Cell[,] cells=new Cell[1024,Methods];
        readonly int main=Environment.CurrentManagedThreadId;
        readonly Func<long> now;
        int index,depth,serial;
        volatile bool live,bad;
        bool closed;
        internal bool Failed => bad;
#if GEOMETRY
        internal PlacementInputs Inputs;
        internal int Current => live && !bad && main==Environment.CurrentManagedThreadId ? rows[index].Id : 0;
        internal long LastDirect;
#endif
        internal PlacementLedger(Func<long> clock=null) { now=clock??Stopwatch.GetTimestamp; }
        internal void Begin(int id,int n,int wait,int desired) {
            if (bad || live || closed || depth!=0 || id<=0 || index>=rows.Length ||
                (index>0 && id<=rows[index-1].Id) || main!=Environment.CurrentManagedThreadId) {bad=true;return;}
            rows[index]=new Row{Id=id,Before=n,Wait0=wait,Desired0=desired,Begin=now()};
            live=true;
        }
        internal int Enter(Op op) {
            if (!live || bad)return 0;
            if (main!=Environment.CurrentManagedThreadId || depth>=MaxDepth ||
                (uint)op>=Methods || serial>=20000000) {bad=true;return 0;}
#if GEOMETRY
            if (op==Op.LoadModel || op==Op.Colliders || op==Op.Mount || op==Op.Unmount ||
                op==Op.Add || op==Op.Remove || op==Op.FindMount)Inputs?.Mutated();
#endif
            int token=++serial;
            stack[depth++]=new Scope{Token=token,Kind=(int)op,Start=now()};
            return token;
        }
        internal void Exit(int token) {
            if (token==0)return;
            long end=now();
            if (!live || main!=Environment.CurrentManagedThreadId || depth<=0 ||
                stack[depth-1].Token!=token) {bad=true;return;}
            ref Scope s=ref stack[--depth];
            long total=end-s.Start,direct=total-s.Children;
            if(direct<0) {bad=true;return;}
#if GEOMETRY
            LastDirect=direct;
#endif
            ref Cell c=ref cells[index,s.Kind];
            c.Calls++;c.Total+=total;c.Direct+=direct;c.Max=Math.Max(c.Max,direct);
            if(depth==0)rows[index].Covered+=total;
            else stack[depth-1].Children+=total;
        }
        internal void End(int id,int n,int wait,int desired) {
            if (bad || !live || depth!=0 || main!=Environment.CurrentManagedThreadId ||
                rows[index].Id!=id) {bad=true;return;}
            live=false;
            ref Row r=ref rows[index];
            r.End=now();
            r.After=n;r.Wait1=wait;r.Desired1=desired;
            long sum=0;
            for(int k=0;k<Methods;k++)sum+=cells[index,k].Direct;
            if (sum!=r.Covered || r.End-r.Begin<sum)bad=true;
            index++;
        }
        internal object Receipt() {
            if (closed || bad || live || index==0 || main!=Environment.CurrentManagedThreadId)
                throw new InvalidOperationException("Incomplete placement records");
            closed=true;
            var output=new object[index];
            for(int i=0;i<index;i++) {
                ref Row r=ref rows[i];
                var calls=new object[Methods];
                for(int k=0;k<Methods;k++) {
                    ref Cell c=ref cells[i,k];
                    calls[k]=new {name=((Op)k).ToString(),c.Calls,c.Total,c.Direct,c.Max};
                }
                output[i]=new {r.Id,r.Before,r.After,r.Wait0,r.Wait1,r.Desired0,r.Desired1,
                              duration=r.End-r.Begin,r.Covered,calls};
            }
            return new {schema=1,frequency=Stopwatch.Frequency,count=serial,rows=output};
        }
    }
}
