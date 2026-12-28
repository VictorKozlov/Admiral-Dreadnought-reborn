// ECO-19. Fixed, owner-thread observation of the selectors actually used by one
// operating payment. Object references never enter the serialized receipt.
using System;
using System.Collections.Generic;
using System.Threading;

namespace AdmiralLab
{
    internal sealed class InvoiceLedger
    {
        public const int Capacity=65536, Methods=16;
        const int HullLimit=8192;
        readonly int thread=Environment.CurrentManagedThreadId;
        readonly Dictionary<IntPtr,int> ids=new Dictionary<IntPtr,int>(HullLimit);
        readonly Sample[] rows;
        int used, failures, dropped, wrongThread, active, done, parent, invoice, group, expected;
        int calls, expenses, windows, completed, quotes, groups, predicates, prices, attached;
        IntPtr player;

        readonly struct Sample
        {
            public int seq { get; }
            public int bill { get; }
            public string op { get; }
            public int category { get; }
            public int link { get; }
            public int item { get; }
            public int type { get; }
            public int status { get; }
            public int flags { get; }
            public int? work { get; }
            public int? result { get; }
            public Sample(int n,int id,string kind,int code,int token,int slot,int vessel,
                          int state,int paused,int? progress,int? value) {
                seq=n; bill=id; op=kind; category=code; link=token; item=slot;
                type=vessel; status=state; flags=paused; work=progress; result=value;
            }
        }

        public InvoiceLedger(int capacity=Capacity) {
            if (capacity<1 || capacity>Capacity) throw new ArgumentOutOfRangeException(nameof(capacity));
            rows=new Sample[capacity];
            group=-1;
        }
#if EXPENSE_OPERANDS
        internal int OperandStage => Capturing && group==-1 ? expected : -1;
#endif
        public bool Valid => Volatile.Read(ref failures)==0;
        public bool Capturing {
            get {
                if (Volatile.Read(ref active)==0 || !Valid) return false;
                return Owner();
            }
        }
        public void Fault() { Interlocked.Increment(ref failures); }
        bool Owner() {
            if (Environment.CurrentManagedThreadId!=thread) {
                Interlocked.Increment(ref wrongThread); Fault(); return false;
            }
            if (Volatile.Read(ref done)!=0) Fault();
            return Valid;
        }
        public void Attached() {
            if (!Owner() || parent!=0 || calls!=0 || ++attached>Methods) Fault();
        }
        static bool Finite(int? bits) => !bits.HasValue || (bits.Value & 0x7f800000)!=0x7f800000;
        static int Bits(float value) => BitConverter.SingleToInt32Bits(value);
        void Append(string kind,int token=0,int? result=null,int slot=0,int vessel=-1,
                    int status=-1,int flags=-1,int? work=null) {
            if (!Finite(result) || !Finite(work)) { Fault(); return; }
            if (used>=rows.Length) { dropped++; Fault(); return; }
            rows[used]=new Sample(used+1,invoice,kind,group,token,slot,vessel,status,flags,work,result);
            used++;
        }
        // Events are forwarded only when the enclosing finance ledger accepted
        // the call. Bind the same parent and native player across all groups.
        public void Enter(string kind,int token,IntPtr who) {
            if (!Owner() || token<=0 || who==IntPtr.Zero || attached!=Methods) { Fault(); return; }
            if (kind=="Income") {
                if (parent!=0 || invoice!=0 || group!=-1) { Fault(); return; }
                player=who; parent=token; calls++; expenses=0;
            } else if (kind=="Expenses") {
                if (parent==0) { quotes++; return; }
                if (player!=who || invoice!=0 || token<=parent || ++expenses!=1) { Fault(); return; }
                ids.Clear(); invoice=token; expected=0; windows++;
                Append("begin",parent);
                Volatile.Write(ref active,1);
            } else if (kind=="Maintenance") {
                if (Capturing) Open(0,who,token);
            }
        }
        public void Exit(string kind,int token,IntPtr who,float value) {
            if (!Owner() || token<=0 || who==IntPtr.Zero) { Fault(); return; }
            if (kind=="Income") {
                if (player!=who || parent!=token || invoice!=0 || expenses!=1) { Fault(); return; }
                parent=0; player=IntPtr.Zero;
            } else if (kind=="Expenses") {
                if (parent==0) return;
                if (player!=who || invoice!=token || !Capturing || group!=-1 || expected!=7) {
                    Fault(); return;
                }
                Volatile.Write(ref active,0); Append("end",parent,Bits(value));
                invoice=0; completed++;
            } else if (kind=="Maintenance") {
                if (Capturing) Close(0,who,value,token);
            }
        }
        public void Open(int code,IntPtr who,int token=0) {
            if (!Capturing) return;
            if (who!=player || group!=-1 || code!=expected || code<0 || code>6 ||
                (code==0 ? token<=invoice : token!=0)) { Fault(); return; }
            group=code;
            Append("open",token);
        }
        public void Close(int code,IntPtr who,float value,int token=0) {
            if (!Capturing) return;
            if (who!=player || code!=group || code!=expected || (code==0 ? token<=invoice : token!=0)) {
                Fault(); return;
            }
            Append("total",token,Bits(value)); group=-1; expected++; groups++;
        }
        public bool MaySample(int code) {
            if (!Capturing) return false;
            if (code<0 || code>4 || code!=group) { Fault(); return false; }
            return true;
        }
        // Flags 1 and 2 describe build and repair pauses. Bit 4 is read
        // through Ship only for the fifth (surface refit) selector.
        public void Predicate(int code,IntPtr obj,int vessel,int status,int flags,float? progress,bool take) {
            if (!MaySample(code)) return;
            if (obj==IntPtr.Zero || vessel<0 || vessel>1 || status<0 || status>11 ||
                flags<0 || flags>(code==4?7:3) || (code==4 && vessel!=0)) { Fault(); return; }
            if (!ids.TryGetValue(obj,out int slot)) {
                if (ids.Count>=HullLimit) { dropped++; Fault(); return; }
                slot=ids.Count+1; ids.Add(obj,slot);
            }
            Append("test",0,take?1:0,slot,vessel,status,flags,
                   progress.HasValue ? Bits(progress.Value) : (int?)null);
            predicates++;
        }
        public void Price(int code,IntPtr obj,float amount) {
            if (!MaySample(code)) return;
            if (!ids.TryGetValue(obj,out int slot)) { Fault(); return; }
            Append("price",0,Bits(amount),slot);
            prices++;
        }
        public bool Finish() {
            if (!Owner() || active!=0 || group!=-1 || parent!=0 || invoice!=0 || attached!=Methods ||
                player!=IntPtr.Zero || completed==0 || completed!=calls || completed!=windows ||
                groups!=7*completed || predicates==0) { Fault(); return false; }
            ids.Clear(); Volatile.Write(ref done,1);
            return Valid;
        }
        public object Report() {
            if (!Valid || Volatile.Read(ref done)!=1 || Environment.CurrentManagedThreadId!=thread)
                throw new InvalidOperationException("Incomplete invoice observation");
            var copy=new Sample[used];
            Array.Copy(rows,copy,used);
            var meta=new {schema=1,build=20510515,split="instrumented-invoices-only",
                          attached,calls,completed,quotes,groups,predicates,prices,
                          count=used,failures,dropped,wrongThread};
            return new {meta,rows=copy};
        }
        public string Failure() => "Invoice observation errors="+failures+", drops="+dropped+
                                   ", wrong thread="+wrongThread+", entries="+used;
    }
}
