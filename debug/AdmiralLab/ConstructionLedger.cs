// PERF-13. Auxiliary identity and counter observations only. The original
// FrameLedger remains authoritative for nested entry and exit clocks.
#if CONSTRUCTION_OBSERVER
using System;
using System.IO;
using System.Linq;

namespace AdmiralLab {
    internal sealed class ConstructionLedger {
        internal enum Op { Manage, GenerateDesigns, Create, GenerateShip }
        struct Cursor {
            public IntPtr Pointer;
            public int Serial, Next, Open;
        }
        struct Entry {
            public int Id, Serial, Attempt, Limit;
            public string Class;
        }
        readonly int thread=Environment.CurrentManagedThreadId;
        readonly Cursor[] active=new Cursor[4];
        readonly Entry[] rows;
        int count,serial,frame;
        long ticks;
        bool ready,closed;
        volatile bool failed;
        public bool Failed => failed;
        public bool Complete => closed && !failed;
        internal ConstructionLedger(int capacity=48000) {
            if (capacity<1 || capacity>48000) throw new ArgumentOutOfRangeException();
            rows=new Entry[capacity];
        }
        static string Label(string name) {
            // No opaque strings or memory addresses cross the wire.
            switch(name) {
                case "bb": return "bb";
                case "bc": return "bc";
                case "ca": return "ca";
                case "cl": return "cl";
                case "dd": return "dd";
                case "tb": return "tb";
                default: return "-";
            }
        }
        public void Reject() { failed=true; }
        bool Active(Op kind) => !failed && !closed && thread==Environment.CurrentManagedThreadId &&
            (uint)kind<(uint)active.Length;

        public void Enter(Op kind,int id,IntPtr iterator,int state,string shipType) {
            if (!Active(kind) || id<=0 || count==rows.Length || iterator==IntPtr.Zero || state<0 ||
                (count>0 && rows[count-1].Id>=id)) { Reject(); return; }
            ref var c=ref active[(int)kind];
            if (state==0) {
                if (c.Pointer!=IntPtr.Zero) { Reject(); return; }
                foreach (var other in active) if (other.Pointer==iterator) { Reject(); return; }
                c.Pointer=iterator;
                c.Serial=++serial;
            }
            if (iterator!=c.Pointer || c.Open!=0 || c.Next!=state) { Reject(); return; }
            rows[count]=new Entry {Id=id,Serial=c.Serial,Class=Label(shipType),Attempt=-1,Limit=-1};
            c.Open=++count;
        }
        public void Leave(Op kind,int id,IntPtr iterator,int next,bool more,int attempt=-1,int limit=-1) {
            if (!Active(kind) || iterator==IntPtr.Zero || (more ? next<=0 : next!=-1) ||
                attempt< -1 || limit< -1 || (kind==Op.Manage && attempt!=-1) ||
                (kind!=Op.GenerateShip && limit!=-1)) { Reject(); return; }
            ref var c=ref active[(int)kind];
            if (c.Open==0 || c.Pointer!=iterator || rows[c.Open-1].Id!=id) { Reject(); return; }
            ref var entry=ref rows[c.Open-1];
            entry.Attempt=attempt;
            entry.Limit=limit;
            c.Open=0;
            c.Next=next;
            if (!more) c=default;
        }
        public void Finish(int captureFrame,long captureTicks,bool mapReady) {
            if (!Active(Op.Manage) || count==0 || captureFrame<0 || captureTicks<=0 ||
                active.Any(c=>c.Pointer!=IntPtr.Zero)) {
                Reject();
                throw new InvalidDataException("Open or ambiguous construction cursor");
            }
            frame=captureFrame;
            ticks=captureTicks;
            ready=mapReady;
            closed=true;
        }
        public object Receipt() {
            if (!Complete || thread!=Environment.CurrentManagedThreadId)
                throw new InvalidOperationException("Unfinished construction audit");
            return new {schema=1,capture_frame=frame,capture_ticks=ticks,map_ready=ready,
                rows=rows.Take(count).Select(e=>new {id=e.Id,series=e.Serial,ship_type=e.Class,
                    after_attempt=e.Attempt,after_limit=e.Limit}).ToArray()};
        }
    }
}
#endif
