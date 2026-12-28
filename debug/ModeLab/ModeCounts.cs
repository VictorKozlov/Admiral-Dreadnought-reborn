// PERF-03. Attach only in the admitted private process. Inert until Begin.
#if MODE_COUNTS && MODE_COUNTS_TESTS
#error The observer and isolated fixture must be compiled separately.
#endif
#if MODE_COUNTS || MODE_COUNTS_TESTS
using System;
using System.Collections.Generic;
using System.Threading;
#if !MODE_COUNTS_TESTS
using System.Linq;
using System.Reflection;
using HarmonyLib;
using Batch = Il2Cpp.CampaignController._GenerateRandomDesigns_d__202;
using Create = Il2Cpp.Ship._CreateRandom_d__571;
using Generator = Il2Cpp.Ship._GenerateRandomShip_d__573;
using Refit = Il2Cpp.CampaignController._AiRefitShips_d__190;
using Booking = Il2Cpp.PlayerController;
using Hulls = Il2CppSystem.Collections.Generic.List<Il2Cpp.Ship>;
#endif

namespace AdmiralLab {
    internal sealed class ModeCounts {
        internal enum Kind { Design, Create, Generator, Refit, Booking }
        internal enum Party { Ai, NonAi, Unknown }
        const int MaxOpen=256, MaxDepth=32, MaxValue=1000000, MaxCalls=2000000;
        const int Wait=1, Simple=2, Prewarm=4;
        struct Visit {
            public Party party;
            public Kind kind;
            public int next, counter, limit, flags, lastVisible, token;
        }
        struct Frame {
            public int token;
            public IntPtr identity;
            public Kind kind;
        }
        struct CursorTotals {
            public int starts, steps, yields, terminals;
            public object Read() => new {starts,steps,yields,terminals};
        }
        struct Search {
            public CursorTotals visits;
            public long increases;
            public int resets;
            public void Movement(int from,int to) {
                if (to<from) resets++;
                else increases+=to-from;
            }
            public object Read() => new {visits=visits.Read(),increases,resets};
        }
        struct Generation {
            public CursorTotals visits;
            public int simple, waiting, state1, terminal20, oneTry20, within, exhausted, unknown;
            public long visibleRetries, attempts, rejected;
            bool CanInfer => unknown==0 && visits.terminals>0;
            public void Observe(ref Visit v,int final,int limit,bool more) {
                if (v.next==1 && v.counter<v.limit) {
                    state1++;
                    if (v.counter!=v.lastVisible) {
                        if (v.lastVisible>=0) visibleRetries++;
                        v.lastVisible=v.counter;
                    }
                }
                if (more) return;
                if (v.next==20) {
                    terminal20++;
                    if (limit==1) oneTry20++;
                }
                if (limit==0) { unknown++; return; }
                // Conditional on the pinned loop and no unobserved counter writes.
                // False MoveNext means completion on BOTH normal result paths.
                rejected+=final;
                attempts+=final;
                if (final==limit) exhausted++;
                else { within++; attempts++; }
            }
            public object Read() => new {
                visits=visits.Read(), simple_refit_flag=simple, need_wait_flag=waiting,
                state1_entries=state1, retries_lower_bound=visibleRetries,
                terminal_from_20=terminal20, one_try_from_20=oneTry20,
                within_limit=within, at_limit=exhausted, unknown_limit=unknown,
                inferred=new {
                    successes=CanInfer ? (int?)within : null,
                    failures=CanInfer ? (int?)exhausted : null,
                    attempts=CanInfer ? (long?)attempts : null,
                    rejected_attempts=CanInfer ? (long?)rejected : null,
                    retries=CanInfer ? (long?)(attempts-within-exhausted) : null
                },
                callback_successes=(int?)null, callback_failures=(int?)null
            };
        }
        struct Group {
            public Search design, create;
            public Generation generator;
            public CursorTotals refit;
            public int prewarming, calls, returned, inRefit;
            public long hulls;
            public object Read() => new {
                design=design.Read(), prewarming_starts=prewarming,
                create=create.Read(),generator=generator.Read(),refit=refit.Read(),
                booking=new {calls,returned,requested_hulls=hulls,direct_refit_calls=inRefit,
                             confirmed_starts=(int?)null}
            };
        }

        readonly int owner=Thread.CurrentThread.ManagedThreadId;
        readonly Group[] groups=new Group[3];
        readonly Frame[] stack=new Frame[MaxDepth];
        // Only live cursor pointers are retained. A terminal releases the key,
        // allowing a later state-zero iterator at the same address.
        readonly Dictionary<IntPtr,Visit> open=new Dictionary<IntPtr,Visit>(MaxOpen);
        volatile bool failed, active;
        bool attached;
        int month=-1, calls, depth;
        public bool Failed => failed;
        public void Abort() { failed=true; active=false; }
        bool Reject() { Abort(); return false; }
        bool Owner => owner==Thread.CurrentThread.ManagedThreadId;
        public bool Begin(int index) {
            if (!Owner || !attached || failed || active || index!=month+1 ||
                index<0 || index>30 || open.Count!=0 || depth!=0) return Reject();
            month=index;
            Array.Clear(groups,0,groups.Length);
            calls=0;
            active=true;
            return true;
        }
        public object Finish(int index) {
            if (!Owner || failed || !active || index!=month || depth!=0 || open.Count!=0) {
                Abort();
                return null;
            }
            active=false;
            // The returned graph contains only detached values, no live tables.
            return new {schema=1,build=20510515,split="instrumented-mode-counts",
                        month,complete=true,calls,ai=groups[0].Read(),
                        non_ai=groups[1].Read(),unknown=groups[2].Read()};
        }
        internal static Party Classify(bool main,bool ai) =>
            ai ? (main ? Party.Unknown : Party.Ai) : Party.NonAi;
        static bool GeneratorEdge(int from,int to,bool wait) {
            // tools.construction_routes and tools.construction_trace.WAIT
            if (!wait) return (from==0 || from==9) && (to==-1 || to==9);
            switch (from) {
                case 0: case 20: return to==-1 || to==1;
                case 8: return to==9 || to==10;
                case 11: return to==-1 || to==1 || to==12;
                case 15: return to>=16 && to<=18;
                case 16: return to==17 || to==18;
                case 18: return to==19 || to==20;
                default: return from>=1 && from<20 && to==from+1;
            }
        }
        static ref CursorTotals Totals(ref Group g,Kind kind) {
            switch (kind) {
                case Kind.Design: return ref g.design.visits;
                case Kind.Create: return ref g.create.visits;
                case Kind.Generator: return ref g.generator.visits;
                default: return ref g.refit;
            }
        }
        int Fault() { Abort(); return 0; }
        bool Listening() {
            if (!active || failed) return false;
            return Owner || Reject();
        }
        // A resumed cursor retains its opening owner category. No actor lookup
        // or new managed reference is needed on subsequent MoveNext entries.
        internal int Enter(Kind kind,IntPtr id,int state,Party party,
                           int counter=0,int limit=0,int flags=0) {
            if (!Listening()) return 0;
            if (calls>=MaxCalls || depth>=MaxDepth || id==IntPtr.Zero ||
                (uint)party>2 || (uint)kind>4 || (uint)state>MaxValue ||
                (uint)counter>MaxValue || (uint)limit>MaxValue) return Fault();
            if (kind==Kind.Booking) {
                if (state!=0 || limit!=0 || flags!=0) return Fault();
                ref var group=ref groups[(int)party];
                group.calls++; group.hulls+=counter;
                if (depth>0 && stack[depth-1].kind==Kind.Refit) group.inRefit++;
                // Store only this booking's category for the matching void return.
                bookingParty[depth]=party;
            } else {
                if (kind==Kind.Generator) {
                    if (state>20 || (flags&~(Wait|Simple))!=0 || counter>limit ||
                        (state==0 && (counter!=0 || limit!=0))) return Fault();
                } else if (limit!=0 || (kind==Kind.Refit && counter!=0) ||
                           (flags & ~(kind==Kind.Design ? Prewarm : 0))!=0) return Fault();
                bool exists=open.TryGetValue(id,out var v);
                if (state==0) {
                    if (exists || open.Count>=MaxOpen) return Fault();
                    v=new Visit{kind=kind,party=party,counter=counter,limit=limit,
                                flags=flags,lastVisible=-1};
                } else if (!exists || v.token!=0 || v.kind!=kind || v.next!=state ||
                           v.counter!=counter || v.limit!=limit || v.flags!=flags) return Fault();
                ref var group=ref groups[(int)v.party];
                ref var cursor=ref Totals(ref group,kind);
                if (state==0) {
                    cursor.starts++;
                    if ((flags&Wait)!=0) group.generator.waiting++;
                    if ((flags&Simple)!=0) group.generator.simple++;
                    if ((flags&Prewarm)!=0) group.prewarming++;
                }
                cursor.steps++;
                v.token=calls+1;
                open[id]=v;
            }
            stack[depth++]=new Frame{token=++calls,identity=id,kind=kind};
            return calls;
        }
        readonly Party[] bookingParty=new Party[MaxDepth];
        internal void Leave(Kind kind,IntPtr id,int token,bool more,int next,
                            int counter=0,int limit=0) {
            if (!Listening()) return;
            if (depth==0 || token<=0 || stack[depth-1].token!=token ||
                stack[depth-1].identity!=id || stack[depth-1].kind!=kind ||
                (uint)counter>MaxValue || (uint)limit>MaxValue ||
                (more ? next<1 || next>MaxValue : next!=-1)) { Abort(); return; }
            stack[--depth]=default;
            if (kind==Kind.Booking) {
                if (more || limit!=0 || counter!=0) { Abort(); return; }
                groups[(int)bookingParty[depth]].returned++;
                return;
            }
            if (!open.TryGetValue(id,out var v) || v.token!=token ||
                (kind!=Kind.Generator && limit!=0) || (kind==Kind.Refit && counter!=0)) {
                Abort(); return;
            }
            ref var g=ref groups[(int)v.party];
            if (kind==Kind.Generator) {
                bool wait=(v.flags&Wait)!=0;
                if (!GeneratorEdge(v.next,next,wait) || counter<v.counter || counter>limit ||
                    (v.limit!=0 && limit!=v.limit) || (more && counter>=limit) ||
                    (wait && next==1 && v.next!=0 && counter<=v.counter)) {
                    Abort(); return;
                }
                g.generator.Observe(ref v,counter,limit,more);
            } else if (kind==Kind.Design) g.design.Movement(v.counter,counter);
            else if (kind==Kind.Create) g.create.Movement(v.counter,counter);
            ref var cursor=ref Totals(ref g,kind);
            if (more) {
                cursor.yields++;
                v.next=next; v.counter=counter; v.limit=limit; v.token=0;
                open[id]=v;
            } else {
                cursor.terminals++;
                open.Remove(id);
            }
        }

#if MODE_COUNTS_TESTS
        // The test executable has no reference to Harmony or the game.
        public bool Attach() {
            if (!Owner || failed || attached) return Reject();
            attached=true;
            return true;
        }
#else
        static ModeCounts instance;
        static Party Actor(Il2Cpp.Player p) => ReferenceEquals(p,null) ?
            Party.Unknown : Classify(p.isMain,p.isAi);
        static Party Vessel(Il2Cpp.Ship ship) => ReferenceEquals(ship,null) ?
            Party.Unknown : Actor(ship._player_k__BackingField);

        // Explicit typed prefix/postfix pairs. Prefixes cannot skip the original.
        static void BatchIn(Batch __instance,out int __state) {
            __state=0;
            if (!instance.Listening()) return;
            try {
                int s=__instance.__1__state;
                __state=instance.Enter(Kind.Design,__instance.Pointer,s,
                    s==0 ? Actor(__instance.player) : Party.Unknown,
                    __instance._tries_5__4,0,__instance.prewarming ? Prewarm : 0);
            } catch { instance.Abort(); }
        }
        static void BatchOut(Batch __instance,int __state,bool __result) {
            if (__state==0 || !instance.Listening()) return;
            try { instance.Leave(Kind.Design,__instance.Pointer,__state,__result,
                                  __instance.__1__state,__instance._tries_5__4); }
            catch { instance.Abort(); }
        }
        static void CreateIn(Create __instance,out int __state) {
            __state=0;
            if (!instance.Listening()) return;
            try {
                int s=__instance.__1__state;
                __state=instance.Enter(Kind.Create,__instance.Pointer,s,
                    s==0 ? Actor(__instance.player) : Party.Unknown,__instance._i_5__5);
            } catch { instance.Abort(); }
        }
        static void CreateOut(Create __instance,int __state,bool __result) {
            if (__state==0 || !instance.Listening()) return;
            try { instance.Leave(Kind.Create,__instance.Pointer,__state,__result,
                                  __instance.__1__state,__instance._i_5__5); }
            catch { instance.Abort(); }
        }
        static void GeneratorIn(Generator __instance,out int __state) {
            __state=0;
            if (!instance.Listening()) return;
            try {
                int s=__instance.__1__state;
                __state=instance.Enter(Kind.Generator,__instance.Pointer,s,
                    s==0 ? Vessel(__instance.__4__this) : Party.Unknown,
                    __instance._tryN_5__5,__instance._triesTotal_5__4,
                    (__instance.needWait ? Wait : 0)|(__instance.isSimpleRefit ? Simple : 0));
            } catch { instance.Abort(); }
        }
        static void GeneratorOut(Generator __instance,int __state,bool __result) {
            if (__state==0 || !instance.Listening()) return;
            try { instance.Leave(Kind.Generator,__instance.Pointer,__state,__result,
                    __instance.__1__state,__instance._tryN_5__5,__instance._triesTotal_5__4); }
            catch { instance.Abort(); }
        }
        static void RefitIn(Refit __instance,out int __state) {
            __state=0;
            if (!instance.Listening()) return;
            try {
                int s=__instance.__1__state;
                __state=instance.Enter(Kind.Refit,__instance.Pointer,s,
                    s==0 ? Actor(__instance.player) : Party.Unknown);
            } catch { instance.Abort(); }
        }
        static void RefitOut(Refit __instance,int __state,bool __result) {
            if (__state==0 || !instance.Listening()) return;
            try { instance.Leave(Kind.Refit,__instance.Pointer,__state,__result,__instance.__1__state); }
            catch { instance.Abort(); }
        }
        static void BookingIn(Booking __instance,Hulls __0,Il2Cpp.Ship __1,out int __state) {
            __state=0;
            if (!instance.Listening()) return;
            try {
                if (ReferenceEquals(__0,null)) { instance.Abort(); return; }
                __state=instance.Enter(Kind.Booking,__instance.Pointer,0,Vessel(__1),__0._size);
            } catch { instance.Abort(); }
        }
        static void BookingOut(Booking __instance,int __state) {
            if (__state==0 || !instance.Listening()) return;
            try { instance.Leave(Kind.Booking,__instance.Pointer,__state,false,-1); }
            catch { instance.Abort(); }
        }
        public bool Attach(HarmonyLib.Harmony h) {
            if (!Owner || failed || attached || h==null ||
                Interlocked.CompareExchange(ref instance,this,null)!=null) return Reject();
            try {
                var targets=new List<(MethodInfo method,HarmonyMethod before,HarmonyMethod after)>();
                var native=new HashSet<IntPtr>();
                void Add(Type type,string before,string after,bool book=false) {
                    const BindingFlags hooks=BindingFlags.Static|BindingFlags.NonPublic;
                    string name=book ? "RefitShipsStart" : "MoveNext";
                    var m=type.GetMethods(BindingFlags.Public|BindingFlags.DeclaredOnly|
                                          BindingFlags.Instance).Single(x=>x.Name==name);
                    var args=book ? new[]{typeof(Hulls),typeof(Il2Cpp.Ship),typeof(bool)} : Type.EmptyTypes;
                    string field=book ? "NativeMethodInfoPtr_RefitShipsStart_Public_Void_List_1_Ship_Ship_Boolean_0"
                                      : "NativeMethodInfoPtr_MoveNext_Private_Virtual_Final_New_Boolean_0";
                    var pointer=type.GetField(field,hooks|BindingFlags.Public|BindingFlags.DeclaredOnly);
                    if (m.IsGenericMethod || type.IsGenericType ||
                        type.Assembly.GetName().Name!="Assembly-CSharp" ||
                        m.ReturnType!=(book ? typeof(void) : typeof(bool)) ||
                        !m.GetParameters().Select(p=>p.ParameterType).SequenceEqual(args) ||
                        pointer==null || pointer.FieldType!=typeof(IntPtr) ||
                        !(pointer.GetValue(null) is IntPtr p) || p==IntPtr.Zero || !native.Add(p) ||
                        HarmonyLib.Harmony.GetPatchInfo(m)?.Owners.Count>0) throw new InvalidOperationException();
                    targets.Add((m,new HarmonyMethod(typeof(ModeCounts).GetMethod(before,hooks)),
                                    new HarmonyMethod(typeof(ModeCounts).GetMethod(after,hooks))));
                }
                Add(typeof(Batch),nameof(BatchIn),nameof(BatchOut));
                Add(typeof(Create),nameof(CreateIn),nameof(CreateOut));
                Add(typeof(Generator),nameof(GeneratorIn),nameof(GeneratorOut));
                Add(typeof(Refit),nameof(RefitIn),nameof(RefitOut));
                Add(typeof(Booking),nameof(BookingIn),nameof(BookingOut),true);
                foreach (var t in targets) {
                    h.Patch(t.method,prefix:t.before,postfix:t.after);
                    var info=HarmonyLib.Harmony.GetPatchInfo(t.method);
                    if (info==null || info.Owners.Count!=1 || !info.Owners.Contains(h.Id)
                        || info.Prefixes.Count!=1 || info.Postfixes.Count!=1) return Reject();
                }
                attached=true;
                return true;
            } catch { return Reject(); }
        }
#endif
    }
}
#endif
