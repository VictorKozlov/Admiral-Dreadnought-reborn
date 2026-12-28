#if !MATCHED_OBSERVER || BURST_LIBRARY
#error Offline fixture only
#endif
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.Json;

namespace AdmiralLab
{
    // PERF-21. Play only structural Enter/Leave events. No game assembly,
    // saved world, hook delivery, clock from Unity or simulated wait.
    internal static class CallTape
    {
        const int Cycles=16;
        public sealed class Call {
            public int id {get;set;}
            public int parent {get;set;}
            public string kind {get;set;}
            public string nation {get;set;}
            public int state {get;set;}
            public int attempt {get;set;}
            public int limit {get;set;}
            public int flags {get;set;}
            public int result {get;set;}
            public int next {get;set;}
        }
        static void Require(bool ok) {
            if(!ok) throw new InvalidDataException("Inconsistent call tape");
        }
        static int[] Sequence(Call[] path) {
            Require(path!=null && path.Length==544);
            var order=new List<int>();
            var stack=new Stack<int>();
            foreach(var c in path) {
                Require(c.id==(order.Count+stack.Count)/2+1 && c.parent>=0 && c.parent<c.id &&
                    !string.IsNullOrEmpty(c.kind) && !string.IsNullOrEmpty(c.nation));
                while(stack.Count!=0 && stack.Peek()!=c.parent) order.Add(-stack.Pop());
                Require(c.parent==(stack.Count==0?0:stack.Peek()));
                stack.Push(c.id);
                order.Add(c.id);
            }
            while(stack.Count!=0)order.Add(-stack.Pop());
            Require(order.Count==2*path.Length);
            return order.ToArray();
        }
        static long Run(Call[] path,int[] events,bool thin) {
            var data=new FrameLedger(path.Length*Cycles,()=>1){Thin=thin,ReplayRoot=_=>{}};
            data.Begin();
            int enters=0,roots=0;
            long start=Stopwatch.GetTimestamp();
            for(int j=0;j<Cycles;j++) {
                foreach(int tag in events) {
                    var c=path[Math.Abs(tag)-1];
                    if(tag>0) {
                        if(c.parent==0)roots++;
                        int id=data.Enter(c.kind,c.state,c.nation,c.attempt,c.limit,c.flags);
                        Require(id==++enters);
                    } else data.Leave(c.id+j*path.Length,c.result,c.next);
                }
            }
            long ticks=Stopwatch.GetTimestamp()-start;
            Require(data.Depth==0 && data.Top==0 && data.Count==path.Length*Cycles &&
                    data.Errors==0 && data.OffThread==0 && data.Dropped==0 && ticks>0 &&
                    roots==453*Cycles && data.Roots==roots);
            return ticks;
        }
        public static int Main(string[] args) {
            Require(args.Length==1 && (args[0]=="0" || args[0]=="1"));
            var path=JsonSerializer.Deserialize<Call[]>(Console.ReadLine());
            var events=Sequence(path);
            for(int i=0;i<8;i++)Run(path,events,i%2==0);
            var pairs=new List<object>();
            for(int i=0;i<32;i++) {
                bool thinFirst=(i%2==0)==(args[0]=="0");
                long first=Run(path,events,thinFirst),second=Run(path,events,!thinFirst);
                pairs.Add(new {thinFirst,first,second});
            }
            Console.WriteLine(JsonSerializer.Serialize(new {frequency=Stopwatch.Frequency,
                calls=path.Length,roots=453,cycles=Cycles,pairs}));
            return 0;
        }
    }
}
