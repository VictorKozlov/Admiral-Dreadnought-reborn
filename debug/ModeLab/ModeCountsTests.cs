#if MODE_COUNTS_TESTS
// Pure state-machine replay. No generated assemblies, patches or game process.
using System;
using System.Text.Json;
using System.Threading;
using K = AdmiralLab.ModeCounts.Kind;
using P = AdmiralLab.ModeCounts.Party;

namespace AdmiralLab {
    static class ModeCountsTests {
        static int checks, negative;
        static readonly IntPtr A=new IntPtr(101), B=new IntPtr(102), C=new IntPtr(103);
        static void Test(bool condition,string what) {
            if (!condition) throw new InvalidOperationException(what);
            checks++;
        }
        static ModeCounts Start() {
            var m=new ModeCounts();
            Test(m.Attach() && m.Begin(0),"start");
            return m;
        }
        static JsonElement At(JsonElement root,string path) {
            foreach (string part in path.Split('.')) root=root.GetProperty(part);
            return root;
        }
        static long N(JsonElement r,string path) => At(r,path).GetInt64();
        static JsonElement Finish(ModeCounts m,int month=0) {
            var result=m.Finish(month);
            Test(!m.Failed && result!=null,"receipt");
            using var json=JsonDocument.Parse(JsonSerializer.Serialize(result));
            var root=json.RootElement;
            Test(root.GetProperty("complete").GetBoolean() && N(root,"month")==month &&
                 N(root,"schema")==1 && N(root,"build")==20510515 &&
                 At(root,"split").GetString()=="instrumented-mode-counts","envelope");
            long calls=0;
            foreach (string group in new[]{"ai","non_ai","unknown"}) {
                var g=At(root,group);
                foreach (string key in new[]{"design.visits","create.visits","generator.visits","refit"}) {
                    var c=At(g,key);
                    Test(N(c,"starts")==N(c,"terminals") &&
                         N(c,"steps")==N(c,"yields")+N(c,"terminals"),"balanced");
                    calls+=N(c,"steps");
                }
                var generator=At(g,"generator");
                Test(N(generator,"within_limit")+N(generator,"at_limit")+N(generator,"unknown_limit")
                     ==N(generator,"visits.terminals"),"partition");
                Test(At(generator,"callback_successes").ValueKind==JsonValueKind.Null &&
                     At(generator,"callback_failures").ValueKind==JsonValueKind.Null &&
                     At(g,"booking.confirmed_starts").ValueKind==JsonValueKind.Null,"evidence limits");
                Test(N(g,"booking.calls")==N(g,"booking.returned"),"booking");
                calls+=N(g,"booking.calls");
            }
            Test(calls==N(root,"calls"),"total");
            return root.Clone();
        }
        static void Bad(Action<ModeCounts> action) {
            var m=Start();
            action(m);
            Test(m.Failed && m.Finish(0)==null && !m.Begin(1),"permanent rejection "+negative);
            negative++;
        }
        static void Move(ModeCounts m,IntPtr id,int from,int before,int cap,
                         int to,int after,int limit,int flags=1,P party=P.Ai) {
            int t=m.Enter(K.Generator,id,from,party,before,cap,flags);
            m.Leave(K.Generator,id,t,to!=-1,to,after,limit);
        }
        static void Waited(ModeCounts m,IntPtr id,int tries,int limit,bool success) {
            const int flags=3;
            Move(m,id,0,0,0,1,0,limit,flags);
            for (int a=0;a<tries;a++) {
                for (int s=1;s<20;s++) Move(m,id,s,a,limit,s+1,a,limit,flags);
                bool last=a+1==tries;
                Move(m,id,20,a,limit,last ? -1 : 1,
                     last && success ? a : a+1,limit,flags);
            }
        }
        static void Outcomes() {
            // Identical MoveNext terminal return, different final counters.
            for (int limit=1;limit<=12;limit++) {
                for (int tries=1;tries<=limit;tries++) {
                    foreach (bool success in new[]{false,true}) {
                        if (!success && tries!=limit) continue;
                        var m=Start();
                        Waited(m,A,tries,limit,success);
                        var g=At(Finish(m),"ai.generator");
                        Test(N(g,"terminal_from_20")==1 && N(g,"one_try_from_20")== (limit==1?1:0)
                             && N(g,"simple_refit_flag")==1 && N(g,"need_wait_flag")==1,"route");
                        Test(N(g,"state1_entries")==tries && N(g,"retries_lower_bound")==tries-1,
                             "visible retries");
                        Test(N(g,"inferred.attempts")==tries && N(g,"inferred.retries")==tries-1 &&
                             N(g,"inferred.rejected_attempts")==tries-(success?1:0),"inferred attempts");
                        Test(N(g,"inferred.successes")== (success?1:0) &&
                             N(g,"inferred.failures")== (success?0:1),"inferred result");
                    }
                }
            }
            var x=Start();
            Move(x,A,0,0,0,-1,2,5,0);
            Move(x,A,0,0,0,9,0,4,0);
            Move(x,A,9,0,4,9,2,4,0);
            Move(x,A,9,2,4,-1,4,4,0);
            var noWait=At(Finish(x),"ai.generator");
            Test(N(noWait,"visits.steps")==4 && N(noWait,"visits.starts")==2 &&
                 N(noWait,"retries_lower_bound")==0 && N(noWait,"inferred.retries")==5 &&
                 N(noWait,"inferred.attempts")==7 && N(noWait,"inferred.failures")==1,
                 "no-wait hidden work and released pointer");
            x=Start();
            Move(x,A,0,0,0,-1,0,0,0);
            Waited(x,B,1,1,true);
            var missing=At(Finish(x),"ai.generator");
            Test(N(missing,"unknown_limit")==1 && N(missing,"within_limit")==1 &&
                 At(missing,"inferred.attempts").ValueKind==JsonValueKind.Null &&
                 At(missing,"inferred.retries").ValueKind==JsonValueKind.Null &&
                 At(missing,"inferred.failures").ValueKind==JsonValueKind.Null,"unknown retained");
        }
        static void Branches() {
            var m=Start();
            Move(m,A,0,0,0,1,0,2);
            for(int s=1;s<=8;s++) Move(m,A,s,0,2,s==8?10:s+1,0,2);
            Move(m,A,10,0,2,11,0,2);
            Move(m,A,11,0,2,1,1,2);
            foreach (int s in new[]{1,2,3,4,5,6,7,8,10,11,12,13,14,15,18})
                Move(m,A,s,1,2,s==8?10:s==15?18:s==18?20:s+1,1,2);
            Move(m,A,20,1,2,-1,1,2);
            var g=At(Finish(m),"ai.generator");
            Test(N(g,"inferred.retries")==1 && N(g,"retries_lower_bound")==1,"early retry");
        }
        static void Interleaved() {
            Test(ModeCounts.Classify(false,true)==P.Ai && ModeCounts.Classify(true,false)==P.NonAi &&
                 ModeCounts.Classify(true,true)==P.Unknown && ModeCounts.Classify(false,false)==P.NonAi,
                 "entry field categories");
            var m=Start();
            int d=m.Enter(K.Design,A,0,P.Ai,0,0,4);
            int c=m.Enter(K.Create,B,0,P.NonAi);
            Move(m,C,0,0,0,9,0,3,0,P.Unknown);
            m.Leave(K.Create,B,c,true,2,5);
            m.Leave(K.Design,A,d,true,1,4);
            c=m.Enter(K.Create,B,2,P.Unknown,5);
            m.Leave(K.Create,B,c,false,-1,3);
            Move(m,C,9,0,3,-1,1,3,0,P.Unknown);
            d=m.Enter(K.Design,A,1,P.Unknown,4,0,4);
            m.Leave(K.Design,A,d,false,-1,2);
            int refit=m.Enter(K.Refit,B,0,P.Ai);
            m.Leave(K.Refit,B,refit,true,2);
            Waited(m,C,1,1,false);
            refit=m.Enter(K.Refit,B,2,P.Unknown);
            int order=m.Enter(K.Booking,A,0,P.Ai,7);
            m.Leave(K.Booking,A,order,false,-1);
            m.Leave(K.Refit,B,refit,false,-1);
            order=m.Enter(K.Booking,A,0,P.Unknown,3);
            m.Leave(K.Booking,A,order,false,-1);
            var root=Finish(m);
            Test(N(root,"ai.design.increases")==4 && N(root,"ai.design.resets")==1 &&
                 N(root,"ai.prewarming_starts")==1 && N(root,"non_ai.create.increases")==5 &&
                 N(root,"non_ai.create.resets")==1,"search movements");
            Test(N(root,"unknown.generator.within_limit")==1 && N(root,"ai.generator.at_limit")==1 &&
                 N(root,"ai.refit.starts")==1 && N(root,"ai.booking.requested_hulls")==7 &&
                 N(root,"ai.booking.direct_refit_calls")==1 && N(root,"unknown.booking.requested_hulls")==3 &&
                 N(root,"unknown.booking.direct_refit_calls")==0,"independent booking signals");
            m=Start();
            Move(m,A,0,0,0,9,0,1,0,P.Ai);
            Move(m,B,0,0,0,9,0,5,0,P.NonAi);
            Move(m,A,9,0,1,-1,1,1,0,P.Unknown);
            Move(m,A,0,0,0,-1,0,1,0,P.Unknown);
            Move(m,B,9,0,5,-1,3,5,0,P.Unknown);
            root=Finish(m);
            Test(N(root,"ai.generator.at_limit")==1 && N(root,"non_ai.generator.inferred.retries")==3 &&
                 N(root,"unknown.generator.within_limit")==1 && N(root,"calls")==5,
                 "interleaved same-kind cursors retain opening actors despite address reuse");
        }
        static void Lifecycle() {
            var m=new ModeCounts();
            Test(!m.Begin(0) && m.Failed,"inert before attach");
            m=Start();
            Move(m,A,0,0,0,-1,1,1,0);
            var previous=m.Finish(0);
            Test(m.Enter(K.Generator,A,0,P.Ai)==0 && !m.Failed,"inactive between intervals");
            for (int i=1;i<=30;i++) {
                Test(m.Begin(i),"sequence");
                var empty=Finish(m,i);
                Test(N(empty,"calls")==0,"clear monthly");
                Test(At(empty,"ai.generator.inferred.failures").ValueKind==JsonValueKind.Null,
                     "silent target is unverified");
            }
            using var receipt=JsonDocument.Parse(JsonSerializer.Serialize(previous));
            Test(N(receipt.RootElement,"ai.generator.at_limit")==1,"detached snapshot");
            Test(!m.Begin(31) && m.Failed,"horizon");
            m=Start();
            for(int i=1;i<=8192;i++) Move(m,new IntPtr(i),0,0,0,-1,0,1,0);
            Test(N(Finish(m),"ai.generator.visits.terminals")==8192,"bounded active set");
        }
        static void Rejects() {
            Bad(m=>m.Attach());
            Bad(m=>m.Begin(0));
            Bad(m=>m.Finish(1));
            Bad(m=>{ m.Finish(0); m.Begin(2); });
            Bad(m=>{ m.Finish(0); m.Finish(0); });
            Bad(m=>m.Abort());
            Bad(m=>m.Enter(K.Create,IntPtr.Zero,0,P.Ai));
            Bad(m=>m.Enter(K.Refit,A,3,P.Ai));
            Bad(m=>m.Enter(K.Design,A,-1,P.Ai));
            Bad(m=>m.Enter(K.Design,A,0,(P)3));
            Bad(m=>m.Enter((K)5,A,0,P.Ai));
            Bad(m=>m.Enter(K.Booking,A,0,P.Ai,-1));
            Bad(m=>m.Enter(K.Booking,A,0,P.Ai,1000001));
            Bad(m=>{m.Enter(K.Booking,A,0,P.Ai); m.Finish(0);});
            Bad(m=>{m.Enter(K.Design,A,0,P.Ai);m.Enter(K.Design,A,0,P.Ai);});
            Bad(m=>{int t=m.Enter(K.Create,A,0,P.Ai);m.Leave(K.Create,B,t,false,-1);});
            Bad(m=>{int t=m.Enter(K.Create,A,0,P.Ai);m.Leave(K.Create,A,t+1,false,-1);});
            Bad(m=>{int t=m.Enter(K.Create,A,0,P.Ai);m.Leave(K.Design,A,t,false,-1);});
            Bad(m=>{int t=m.Enter(K.Design,A,0,P.Ai);m.Enter(K.Refit,B,0,P.Ai);
                    m.Leave(K.Design,A,t,false,-1);});
            Bad(m=>{int t=m.Enter(K.Create,A,0,P.Ai);m.Leave(K.Create,A,t,false,1);});
            Bad(m=>{int t=m.Enter(K.Create,A,0,P.Ai);m.Leave(K.Create,A,t,true,-1);});
            Bad(m=>{int t=m.Enter(K.Create,A,0,P.Ai);m.Leave(K.Create,A,t,false,-1);
                    m.Leave(K.Create,A,t,false,-1);});
            Bad(m=>{Move(m,A,0,0,0,1,0,2);m.Finish(0);});
            Bad(m=>{Move(m,A,0,0,0,1,0,2);m.Enter(K.Design,A,0,P.Ai);});
            Bad(m=>{Move(m,A,0,0,0,1,0,2);m.Enter(K.Generator,A,2,P.Ai,0,2,1);});
            Bad(m=>{Move(m,A,0,0,0,1,0,2);m.Enter(K.Generator,A,1,P.Ai,1,2,1);});
            Bad(m=>{Move(m,A,0,0,0,1,0,2);m.Enter(K.Generator,A,1,P.Ai,0,3,1);});
            Bad(m=>{Move(m,A,0,0,0,1,0,2);m.Enter(K.Generator,A,1,P.Ai,0,2,3);});
            Bad(m=>{Move(m,A,0,0,0,1,0,2);Move(m,A,1,0,2,2,0,1);});
            Bad(m=>{Move(m,A,0,0,0,9,1,2,0);Move(m,A,9,1,2,-1,0,2,0);});
            Bad(m=>Move(m,A,0,0,0,-1,3,2));
            Bad(m=>Move(m,A,0,0,0,1,1,1));
            Bad(m=>Move(m,A,0,0,0,9,0,1));
            Bad(m=>Move(m,A,0,0,0,1,0,1,0));
            Bad(m=>Move(m,A,0,1,1,-1,1,1));
            Bad(m=>Move(m,A,0,0,0,21,0,1));
            Bad(m=>{for(int i=1;i<=257;i++) Move(m,new IntPtr(i),0,0,0,1,0,2);});
            Bad(m=>{for(int i=1;i<=33;i++) m.Enter(K.Refit,new IntPtr(i),0,P.Ai);});
            Bad(m=>{var t=new Thread(()=>m.Enter(K.Design,A,0,P.Ai)); t.Start(); t.Join();});
            Bad(m=>{var t=new Thread(()=>m.Finish(0)); t.Start(); t.Join();});
        }
        public static void Main() {
            Outcomes(); Branches(); Interleaved(); Lifecycle(); Rejects();
            Console.WriteLine("ModeCounts offline checks passed "+checks+", negative cases "+negative);
        }
    }
}
#endif
