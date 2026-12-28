// ECO-15. Engine-free capture of passive financial boundaries.
// Capture completeness is structural. Posting identity, arithmetic and the
// independent opening/arrival proof are checked separately, offline.
using System;
using System.Runtime.CompilerServices;
using System.Threading;

namespace AdmiralLab
{
    internal sealed class FinanceLedger
    {
        const int DefaultCapacity=131072;
        const string Split="instrumented-finance-only";
        readonly int owner;
        readonly Sample[] rows;
        readonly int[] stack;
        int count, depth, calls, errors, offThread, dropped, expectedState, turn;
        bool begun, settlement, saved;
        int terminal,posting,firstFault;

        // The wire format uses signed int32 SingleToInt32Bits values. A
        // missing field stays null even when zero is itself a valid sample.
        readonly struct Sample
        {
            public int seq { get; }
            public int id { get; }
            public int parent { get; }
            public string kind { get; }
            public string edge { get; }
            public int state { get; }
            public int actor { get; }
            public int ai { get; }
            public int changed { get; }
            public int turn { get; }
            public int? cash { get; }
            public int human { get; }
            public int? value { get; }

            public Sample(int sequence,int token,int parentId,string name,string side,
                          int step,int player,int isAi,int replacement,int index,
                          int? funds,int humanFunds,int? result)
            {
                seq=sequence; id=token; parent=parentId; kind=name; edge=side;
                state=step; actor=player; ai=isAi; changed=replacement; turn=index;
                cash=funds; human=humanFunds; value=result;
            }
        }

        public FinanceLedger() : this(DefaultCapacity) {}
        internal FinanceLedger(int capacity)
        {
            if (capacity<2 || capacity>DefaultCapacity) throw new ArgumentOutOfRangeException(nameof(capacity));
            owner=Environment.CurrentManagedThreadId;
            rows=new Sample[capacity];
            stack=new int[capacity/2];
        }

        public bool Valid => Volatile.Read(ref errors)==0;
        public int Position {
            get {
                if (Environment.CurrentManagedThreadId!=owner) { Fault(true); return -1; }
                return Valid ? count : -1;
            }
        }
        public bool Complete => Volatile.Read(ref terminal)!=0 && Valid;

        // The province loop preceding the player step also calls a growth
        // helper on workers. Check the window before touching ANY live field.
        public bool WantsQuote()
        {
            if (Volatile.Read(ref posting)==0 || !Valid) return false;
            if (Environment.CurrentManagedThreadId==owner) return true;
            Fault(true);
            return false;
        }

        public bool WantsExit(int token)
        {
            if (WantsQuote()) {
                if (token>0) return true;
                Fault();
            } else if (token!=0) Fault();
            return false;
        }

        // Called on the owner only, outside the hooks. Line numbers identify
        // a fixed build's failed guard, without runtime text or balances.
        public string Failure()
        {
            if (Environment.CurrentManagedThreadId!=owner || Valid)
                throw new InvalidOperationException("No finance failure");
            return $"Finance guard {Volatile.Read(ref firstFault)} state {expectedState} rows {count} depth {depth} worker {Volatile.Read(ref offThread)} dropped {dropped}";
        }

        public void Fault(bool offThread=false,[CallerLineNumber] int line=0)
        {
            Interlocked.CompareExchange(ref firstFault,line,0);
            Interlocked.Exchange(ref errors,1);
            if (offThread) Interlocked.Exchange(ref this.offThread,1);
        }

        bool Accepting()
        {
            if (Environment.CurrentManagedThreadId!=owner) { Fault(true); return false; }
            if (terminal!=0) Fault();
            return Valid;
        }

        static bool Is(string observed,string literal) => ReferenceEquals(observed,literal);
        static bool Finite(int bits) => float.IsFinite(BitConverter.Int32BitsToSingle(bits));
        static bool Shape(string kind,bool entering,int state,int actor,int ai,int changed,
                          int? cash,int human,int? value)
        {
            // Compare only the known call-site literals. Never intern or
            // record an arbitrary runtime string supplied by a callback.
            bool outer=Is(kind,"Turn"), save=Is(kind,"Save"), desired=Is(kind,"Desired");
            if (!outer && !save && !desired && !Is(kind,"Income") && !Is(kind,"Growth") &&
                !Is(kind,"Budget") && !Is(kind,"Expenses") && !Is(kind,"Maintenance")) return false;
            if (!Finite(human) || actor<0 || actor>10 || state< -1 || state>24 || (!outer && state!=-1))
                return false;
            if (actor==0) {
                if (ai!=-1 || changed!=-1 || cash.HasValue) return false;
            } else {
                if (outer || save || !cash.HasValue || !Finite(cash.Value) || ai<0 || ai>1) return false;
                if (actor==1 && (ai!=0 || cash.Value!=human)) return false;
                if (actor>=2 && actor<=10 && ai!=1) return false;
            }
            if (outer || save) return !value.HasValue;
            if (entering) return value.HasValue==desired;
            return value.HasValue && Finite(value.Value);
        }

        public int Enter(string kind,int state,int actor,int ai,int changed,int turn,
                         int? cashBits,int humanBits,int? value)
        {
            if (!Accepting()) return 0;
            if (!Shape(kind,true,state,actor,ai,changed,cashBits,humanBits,value) ||
                turn<this.turn || turn>1) { Fault(); return 0; }
            // Always reserve an exit for every currently open call.
            if (count+depth+2>rows.Length || depth>=stack.Length) {
                dropped=1; Fault(); return 0;
            }
            if (Is(kind,"Turn")) {
                if (depth!=0 || state!=expectedState || (!begun && turn!=0) ||
                    (state==3 && (settlement || turn!=1))) { Fault(); return 0; }
                begun=true;
                if (state==3) {
                    settlement=true;
                    Volatile.Write(ref posting,1);
                }
            } else {
                // Quotes may occur between yields. Only Turn entries are
                // required to follow the previous Turn's continuation.
                if (!begun) { Fault(); return 0; }
                if (Is(kind,"Save") && (saved || depth!=1 || !settlement || turn!=1 ||
                    !Is(rows[stack[0]].kind,"Turn") || rows[stack[0]].state!=24)) {
                    Fault(); return 0;
                }
            }
            int parent=depth==0 ? 0 : rows[stack[depth-1]].id;
            int token=++calls;
            stack[depth++]=count;
            rows[count]=new Sample(count+1,token,parent,kind,"in",state,actor,ai,changed,
                                   turn,cashBits,humanBits,value);
            count++;
            this.turn=turn;
            return Valid ? token : 0;
        }

        public void Exit(int token,string kind,int state,int actor,int ai,int changed,int turn,
                         int? cashBits,int humanBits,int? value)
        {
            if (!Accepting()) return;
            if (depth<=0 || token<=0 || count>=rows.Length || turn<this.turn || turn>1 ||
                !Shape(kind,false,state,actor,ai,changed,cashBits,humanBits,value)) {
                Fault(); return;
            }
            ref readonly Sample start=ref rows[stack[depth-1]];
            if (start.id!=token || !Is(start.kind,kind) || start.actor!=actor ||
                start.ai!=ai || start.changed!=changed) { Fault(); return; }
            bool outer=Is(kind,"Turn");
            if (outer) {
                if (depth!=1 || state< -1 || state==0 || (start.state==0 && state!=1) ||
                    (start.state==3 && state!=4) || (saved && state!=-1) ||
                    (state==-1 && (!settlement || !saved || start.state!=24 || turn!=1))) {
                    Fault(); return;
                }
                if (start.state==3) Volatile.Write(ref posting,0);
                expectedState=state;
            } else {
                if (start.turn!=turn) { Fault(); return; }
                if (Is(kind,"Save")) saved=true;
            }
            depth--;
            rows[count]=new Sample(count+1,token,start.parent,kind,"out",state,actor,ai,changed,
                                   turn,cashBits,humanBits,value);
            count++;
            this.turn=turn;
            if (outer && state==-1) Volatile.Write(ref terminal,1);
        }

        // Only called outside all hooks. A failed capture cannot present a
        // partial trace as a complete observation.
        public object Report()
        {
            if (Environment.CurrentManagedThreadId!=owner) Fault(true);
            if (!Complete || depth!=0) throw new InvalidOperationException("Incomplete finance observation");
            var snapshot=new Sample[count];
            Array.Copy(rows,snapshot,count);
            var meta=new {schema=1,build=20510515,split=Split,from_turn=0,to_turn=1,
                          count,dropped,errors,off_thread=offThread,depth,complete=true,answers=false};
            if (!Complete) throw new InvalidOperationException("Finance observation invalidated");
            return new {meta,rows=snapshot};
        }
    }
}
