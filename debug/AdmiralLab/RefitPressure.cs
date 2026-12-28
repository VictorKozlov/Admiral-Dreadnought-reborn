// PERF-11. Built only for the detached one-turn pressure experiment.
// No original controller, country, budget, date or generator is edited.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using Il2Cpp;
using CC = Il2Cpp.CampaignController;
using Next = Il2Cpp.CampaignController._NextTurn_d__108;
using Cursor = Il2Cpp.CampaignController._AiRefitShips_d__190;
using Design = Il2Cpp.Ship._GenerateRandomShip_d__573;

namespace AdmiralLab
{
    internal sealed class RefitPressure
    {
        internal const string Split = "instrumented-refit-only";
        readonly string variant;
        internal readonly bool Trace, Force;
        internal bool Failed { get; private set; }
        internal bool InVisit => visit!=null && !Failed;
        readonly int thread = Environment.CurrentManagedThreadId;
        static readonly string[] Powers = {
            "britain","france","germany","usa","russia","italy","austria","japan","spain","china"
        };
        sealed class Visit {
            public string nation { get; set; }
            public int rotation { get; set; }
            public bool shared_before { get; set; }
            public bool shared_after { get; set; }
            public bool isolated { get; set; }
            public int calls { get; set; }
            public int first_return { get; set; }
            public int generation_calls { get; set; }
            public int? final_try { get; set; }
            public int? limit { get; set; }
            public int requested { get; set; }
            public string target { get; set; }
            public int entered { get; set; }
            public List<Link> links { get; }=new List<Link>();
            public bool closed { get; set; }
            public long handling_ticks { get; set; }
        }
        sealed class Link {
            public string hull { get; set; }
            public string before { get; set; }
            public string after { get; set; }
            public bool started { get; set; }
            public bool simple { get; set; }
        }
        string Key(Ship ship) {
            Require(ship!=null && Guid.TryParseExact(ship.id.ToString(),"D",out var id) && id!=Guid.Empty);
            var text=Guid.Parse(ship.id.ToString()).ToString("D");
            return Convert.ToHexString(SHA256.HashData(Encoding.ASCII.GetBytes(text))).ToLowerInvariant();
        }
        CC owner, proxy;
        IntPtr campaign;
        Next producer;
        Cursor original, offered;
        Player nation;
        Design child;
        Visit visit;
        readonly Dictionary<string,Player> roster=new Dictionary<string,Player>();
        readonly Dictionary<string,int> rotation=new Dictionary<string,int>();
        readonly Dictionary<string,IntPtr> identities=new Dictionary<string,IntPtr>();
        readonly HashSet<string> visited=new HashSet<string>();
        readonly List<Visit> results=new List<Visit>(9);
        readonly HashSet<IntPtr> issued=new HashSet<IntPtr>();
        readonly List<Cursor> retained=new List<Cursor>(18);
        readonly List<Ship> jobs=new List<Ship>();
        readonly HashSet<IntPtr> booked=new HashSet<IntPtr>();
        int next, inside=-1, genState;
        bool generatorInside, terminal, ready, finished;
        long handling;
        public RefitPressure(string variant) {
            if (variant!="control-light" && variant!="control-trace" &&
                variant!="nine-light" && variant!="nine-trace")
                throw new InvalidDataException("Unknown refit request");
            this.variant=variant;
            Force=variant.StartsWith("nine-",StringComparison.Ordinal);
            Trace=variant.EndsWith("-trace",StringComparison.Ordinal);
        }
        int failureSite;
        void Require(bool ok,[System.Runtime.CompilerServices.CallerLineNumber] int site=0) {
            if (ok) return;
            System.Threading.Interlocked.CompareExchange(ref failureSite,site,0);
            throw new InvalidDataException("Rejected refit visit");
        }
        static long Now => Stopwatch.GetTimestamp();
        void Charged(long start) {
            long elapsed=Now-start;
            if (visit!=null) visit.handling_ticks+=elapsed;
            handling+=elapsed;
        }
        bool SameThread => thread==Environment.CurrentManagedThreadId;
        void Active() => Require(SameThread && ready && !Failed && !finished);
        void Identity(CC c,int turn) {
            Require(c!=null && c.Pointer!=IntPtr.Zero && owner.Pointer==c.Pointer &&
                    CC.Instance.Pointer==c.Pointer && c.CurrentDate.turn==turn &&
                    c.StartYear==1940 && c.CampaignData!=null && c.CampaignData.Pointer==campaign &&
                    campaign!=IntPtr.Zero && c.CampaignData.PlayersMajor.Count==10);
        }
        void Country(Player p,string key) {
            Require(p!=null && p.Pointer==roster[key].Pointer && p.data!=null &&
                    p.data.name==key && p.data.Id==rotation[key] && p.data.Pointer==identities[key] &&
                    p.isMajor && !p.isDisabled &&
                    p.isMain==(key=="germany") && p.isAi!=(key=="germany"));
        }
        void Members() {
            int mask=0;
            var list=owner.CampaignData.PlayersMajor;
            Require(list.Count==10);
            for (int i=0;i<10;i++) {
                var p=list[i];
                Country(p,p.data.name);
                mask|=1<<p.data.Id;
            }
            Require(mask==1023);
        }
        public void Arm(CC c) {
            Require(SameThread && !ready && !Failed && !finished && owner==null);
            owner=c;
            campaign=c.CampaignData.Pointer;
            Identity(c,0);
            var ids=new HashSet<int>();
            var ptrs=new HashSet<IntPtr>();
            for (int i=0;i<10;i++) {
                var p=c.CampaignData.PlayersMajor[i];
                string key=p.data.name;
                int id=p.data.Id;
                Require(Array.IndexOf(Powers,key)>=0 && id>=0 && id<10 && ids.Add(id) &&
                        p.Pointer!=IntPtr.Zero && ptrs.Add(p.Pointer));
                roster.Add(key,p);
                rotation.Add(key,id);
                Require(p.data.Pointer!=IntPtr.Zero && !identities.ContainsValue(p.data.Pointer));
                identities.Add(key,p.data.Pointer);
                Country(p,key);
            }
            ready=true;
        }
        // Publish only a neutral copy. A foreign reader sees ordinary inputs.
        // Apply synthetic values only at the verified owner-thread call site.
        public void Offer(Next outer) {
            long at=Now;
            try {
                Active();
                Identity(outer.__4__this,1);
                Members();
                Require(visit==null && producer==null && outer.__1__state==18 && results.Count<9);
                var raw=outer.__2__current.Cast<Cursor>();
                var player=raw.player;
                string key=player.data.name;
                Country(player,key);
                Require(key!="germany" && visited.Add(key) && raw.__1__state==0 && raw.__2__current==null &&
                        raw.__4__this.Pointer==owner.Pointer && !raw.force && raw.forceSimple &&
                        raw.Pointer!=IntPtr.Zero && issued.Add(raw.Pointer));
                retained.Add(raw);
                var record=new Visit {nation=key,rotation=rotation[key],shared_before=owner.aiRefitShip};
                Cursor submit=raw;
                if (Force) {
                    var shadow=owner.MemberwiseClone().Cast<CC>();
                    var copy=raw.MemberwiseClone().Cast<Cursor>();
                    Require(shadow.Pointer!=IntPtr.Zero && shadow.Pointer!=owner.Pointer &&
                            shadow.CampaignData.Pointer==owner.CampaignData.Pointer &&
                            shadow.CurrentDate.turn==1 && shadow.aiRefitShip==record.shared_before &&
                            copy.Pointer!=IntPtr.Zero && issued.Add(copy.Pointer) && !copy.force &&
                            copy.forceSimple && copy.__4__this.Pointer==owner.Pointer &&
                            copy.player.Pointer==player.Pointer && copy.__1__state==0 && copy.__2__current==null);
                    retained.Add(copy);
                    proxy=shadow;
                    record.isolated=true;
                    submit=copy;
                }
                producer=outer;
                original=raw;
                nation=player;
                visit=record;
                offered=submit;
                results.Add(visit);
                terminal=false;
                next=0;
                if (Force) outer.__2__current=submit;
                Require(outer.__2__current.Pointer==offered.Pointer);
            } catch { Reject(); throw; }
            finally { Charged(at); }
        }
        // Unity may retain the yielded request independently. Always neutralize
        // our own copy, even when the parent has gone on to another object.
        void Neutralize() {
            if (!Force || offered==null || original==null || proxy==null ||
                offered.Pointer==original.Pointer) return;
            if (offered.__4__this!=null && offered.__4__this.Pointer==proxy.Pointer)
                offered.__4__this=owner;
            offered.force=false;
            Require(offered.__4__this!=null && offered.__4__this.Pointer==owner.Pointer && !offered.force);
        }
        // Revert the temporary output without replacing a foreign value.
        void Revert() {
            if (!Force || producer==null || original==null || offered==null) return;
            var current=producer.__2__current;
            Require(current!=null && (current.Pointer==offered.Pointer || current.Pointer==original.Pointer));
            if (current.Pointer!=original.Pointer) producer.__2__current=original;
            Require(producer.__2__current.Pointer==original.Pointer && !original.force &&
                    original.__4__this.Pointer==owner.Pointer && original.__1__state==0 &&
                    original.__2__current==null && original.forceSimple && original.player.Pointer==nation.Pointer);
        }
        public void Reject() {
            Failed=true;
            if (!SameThread) return;
            try { Neutralize(); } catch { /* rejected, original data remains untouched */ }
            try { Revert(); } catch { /* leave any foreign value alone and the run rejected */ }
        }
        public void Stop() {
            if (!finished || Failed) Reject();
        }
        public void Resume(Next outer) {
            Active();
            if (visit==null) { Require(outer.__1__state!=18); return; }
            long at=Now;
            try {
                Require(terminal && inside==-1 && child==null && jobs.Count==0 && !generatorInside &&
                        producer.Pointer==outer.Pointer && outer.__1__state==18);
                Identity(outer.__4__this,1);
                Country(nation,visit.nation);
                Require(outer.__2__current!=null && outer.__2__current.Pointer==offered.Pointer);
                Revert();
                visit.closed=true;
            } catch { Reject(); throw; }
            finally { Charged(at); }
            original=offered=null;
            producer=null;
            proxy=null;
            nation=null;
            visit=null;
        }
        public void Enter(Cursor cursor) {
            long at=Now;
            Active();
            Require(InVisit && inside==-1 && !terminal && cursor.Pointer==offered.Pointer &&
                    cursor.__1__state==next && next>=0 && next<=4 && cursor.forceSimple &&
                    !generatorInside && child==null && ++visit.calls<=5);
            Identity(owner,1);
            Country(cursor.player,visit.nation);
            Require(!cursor.force && cursor.__4__this.Pointer==owner.Pointer &&
                    producer.__2__current!=null && producer.__2__current.Pointer==offered.Pointer);
            if (Force && next==0) {
                Require(original.Pointer!=cursor.Pointer && proxy.Pointer!=owner.Pointer &&
                        owner.aiRefitShip==visit.shared_before && proxy.aiRefitShip==visit.shared_before &&
                        proxy.CurrentDate.turn==1 && proxy.CampaignData.Pointer==campaign &&
                        !original.force && original.__4__this.Pointer==owner.Pointer);
                try {
                    proxy.CurrentDate=new GameDate{turn=visit.rotation};
                    proxy.aiRefitShip=true;
                    cursor.__4__this=proxy;
                    cursor.force=true;
                    Require(cursor.force && cursor.__4__this.Pointer==proxy.Pointer && proxy.aiRefitShip &&
                            proxy.CurrentDate.turn==visit.rotation && owner.CurrentDate.turn==1 &&
                            owner.aiRefitShip==visit.shared_before && CC.Instance.Pointer==owner.Pointer &&
                            !original.force && original.__4__this.Pointer==owner.Pointer);
                } catch { Reject(); throw; }
            }
            inside=next;
            Charged(at);
        }
        public void Exit(Cursor cursor,bool more) {
            long at=Now;
            Active();
            Require(InVisit && inside>=0 && cursor.Pointer==offered.Pointer && jobs.Count==0);
            Identity(owner,1);
            Country(cursor.player,visit.nation);
            next=cursor.__1__state;
            if (inside==0) {
                visit.shared_after=owner.aiRefitShip;
                visit.first_return=next;
                if (Force) {
                    Require(cursor.__4__this.Pointer==proxy.Pointer && cursor.force &&
                            visit.shared_after==visit.shared_before && proxy.aiRefitShip &&
                            proxy.CurrentDate.turn==visit.rotation);
                    // No later move or child inherits the synthetic calendar.
                    Neutralize();
                }
            }
            Require(cursor.__4__this.Pointer==owner.Pointer && !cursor.force && cursor.forceSimple &&
                    original.__4__this.Pointer==owner.Pointer && !original.force &&
                    more==(next>0) && (more || next==-1));
            Require((inside==0 && (next==-1 || next==1 || next==2)) ||
                    (inside==1 && (next==-1 || next==2)) || (inside==2 && next==3) ||
                    (inside==3 && (next==4 || next==-1)) || (inside==4 && next==-1));
            if (next==2) {
                Require(visit.generation_calls==0 && child==null);
                child=cursor.__2__current.Cast<Design>();
                Require(child!=null && child.__1__state==0 && child.__4__this.Pointer==
                        cursor._newRefitDesign_5__3.Pointer);
                genState=0;
            }
            inside=-1;
            terminal=!more;
            Charged(at);
        }
        public void Generator(Design d) {
            long at=Now;
            Active();
            Require(InVisit && !terminal && !generatorInside && inside==-1 && next==2 &&
                    child!=null && child.Pointer==d.Pointer && d.__1__state==genState &&
                    d.isSimpleRefit && d.useSmallAmountTries && ++visit.generation_calls<=1024);
            Country(d.__4__this.player,visit.nation);
            generatorInside=true;
            Charged(at);
        }
        public void Generated(Design d,bool more) {
            long at=Now;
            Active();
            Require(InVisit && generatorInside && child.Pointer==d.Pointer);
            genState=d.__1__state;
            // The final yield stores 20 through a register. The other 19
            // stores use immediates. See check_refit_inputs for all 21 entries.
            Require(more ? genState>0 && genState<=20 : genState==-1);
            if (!more) {
                int limit=d._triesTotal_5__4, attempt=d._tryN_5__5;
                Require(limit==1 && attempt>=0 && attempt<=limit && visit.limit==null);
                visit.limit=limit;
                visit.final_try=attempt;
                child=null;
            }
            generatorInside=false;
            Charged(at);
        }
        public void Book(Il2CppSystem.Collections.Generic.List<Ship> hulls,Ship design) {
            long at=Now;
            Active();
            Require(InVisit && !terminal && inside==3 && visit.limit.HasValue && jobs.Count==0 &&
                    visit.requested==0 && hulls.Count>0 && hulls.Count<=500 &&
                    design!=null && design.Pointer==offered._newRefitDesign_5__3.Pointer);
            Country(design.player,visit.nation);
            visit.target=Key(design);
            for (int i=0;i<hulls.Count;i++) {
                var ship=hulls[i];
                Country(ship.player,visit.nation);
                Require(ship.status==VesselEntity.Status.Normal && booked.Add(ship.Pointer));
                jobs.Add(ship);
                visit.links.Add(new Link{hull=Key(ship),before=Key(ship.design)});
            }
            visit.requested=jobs.Count;
            Charged(at);
        }
        public void Booked() {
            long at=Now;
            Active();
            Require(InVisit && jobs.Count>0 && inside==3);
            for (int i=0;i<jobs.Count;i++) {
                var ship=jobs[i];
                var link=visit.links[i];
                Country(ship.player,visit.nation);
                Require(link.hull==Key(ship));
                link.after=Key(ship.design);
                link.simple=ship.isRefitSimple;
                link.started=ship.status==VesselEntity.Status.Refit && !ship.isRefitPaused &&
                             ship.refitProgress==0 && link.simple && link.before!=link.after &&
                             link.after==visit.target;
                if (link.started) visit.entered++;
            }
            jobs.Clear();
            Charged(at);
        }
        public void Finish(CC c) {
            Active();
            Identity(c,1);
            Require(visit==null && producer==null && visited.Count==9 && results.Count==9 &&
                    results.TrueForAll(v=>v.closed && v.calls>0 && v.isolated==Force &&
                        (v.generation_calls==0)==(!v.limit.HasValue)));
            Members();
            finished=true;
        }
        public object Receipt() => new {
            schema=1,split=Split,variant,complete=finished && !Failed,failed=Failed,
            failure_site=failureSite,handling_ticks=handling,visits=results
        };
    }
}
