// ECO-21. Only local call identifiers and field values enter this receipt.
using System;
using System.Collections.Generic;
using System.Threading;

namespace AdmiralLab
{
    internal sealed class ExpenseOperandLedger
    {
        internal const int Methods=4;
        static readonly string[] Full={"annual","annual","naval_percent","training_max","state","annual","annual","state"};
        static readonly string[] Normal={"annual","training_max","state","annual","annual","state"};
        readonly int thread=Environment.CurrentManagedThreadId;
        readonly List<object> bills=new List<object>(64);
        readonly List<object> calls=new List<object>(8);
        int expense,attached,failures,dropped,wrongThread,nextToken,pending;
        int pendingStage;
        IntPtr player;
        string pendingMethod;
        bool? pendingArgument;
        Fields opening,first;
        bool budget,finished;
        internal bool Valid=>Volatile.Read(ref failures)==0;
        internal string Failure()=>$"Expense operand guard: bills {bills.Count}, attachment {attached}, errors {failures}, drops {dropped}, wrong thread {wrongThread}";

        internal readonly struct Fields : IEquatable<Fields>
        {
            public int capacity {get;}
            public int loss {get;}
            public int technology {get;}
            public int training {get;}
            public int yard_size {get;}
            public int yard_months_total {get;}
            public int yard_addition {get;}
            public int order {get;}

            internal Fields(float service,float lossIncome,float tech,float crew,float yard,int months,float addition,float transport) {
                capacity=Bits(service);loss=Bits(lossIncome);technology=Bits(tech);training=Bits(crew);
                yard_size=Bits(yard);yard_months_total=months;yard_addition=Bits(addition);order=Bits(transport);
            }

            internal bool Shortage=>BitConverter.Int32BitsToSingle(capacity)<1f;
            public bool Equals(Fields other) => capacity==other.capacity && loss==other.loss &&
                technology==other.technology && training==other.training && yard_size==other.yard_size &&
                yard_months_total==other.yard_months_total && yard_addition==other.yard_addition && order==other.order;
        }

        static int Bits(float value) {
            if (!float.IsFinite(value)) throw new ArgumentOutOfRangeException(nameof(value));
            return BitConverter.SingleToInt32Bits(value);
        }
        internal void Fault() => Interlocked.Increment(ref failures);
        bool Owner() {
            if (Environment.CurrentManagedThreadId!=thread) {
                Interlocked.Increment(ref wrongThread);Fault();return false;
            }
            return Valid;
        }

        internal void AddHook() {
            if (!Owner() || expense!=0 || finished || ++attached>Methods) Fault();
        }

        internal void Begin(int bill,IntPtr who,Fields fields) {
            if (!Owner() || finished || attached!=Methods || expense!=0 || bill<=0 ||
                who==IntPtr.Zero || bills.Count>=64) {Fault();return;}
            calls.Clear();opening=fields;player=who;budget=false;
            Volatile.Write(ref expense,bill);
        }

        internal void Budget(int stage,int token,IntPtr who) {
            if (Volatile.Read(ref expense)==0 || stage<0) return;
            if (!Owner() || stage!=0 || who!=player || budget || token<=expense || pending!=0) {Fault();return;}
            budget=true;
        }

        internal bool WantsRead(int stage,IntPtr who) {
            if (Volatile.Read(ref expense)==0 || stage<0 || !Owner() || !budget || pending!=0) return false;
            if (player!=who || (stage!=0 && stage!=5)) {Fault();return false;}
            return true;
        }

        internal int Open(string method,int stage,IntPtr who,bool? argument,Fields fields) {
            if (!WantsRead(stage,who)) return 0;
            string[] expected=opening.Shortage ? Full : Normal;
            int position=calls.Count;
            if (position>=expected.Length || expected[position]!=method ||
                stage!=(position>=expected.Length-3?5:0) || argument!=(method=="naval_percent" ? false : (bool?)null) ||
                !opening.Equals(fields)) {Fault();return 0;}
            if (nextToken>=512) {dropped++;Fault();return 0;}
            pending=++nextToken;pendingMethod=method;pendingArgument=argument;
            pendingStage=stage;first=fields;
            return pending;
        }

        internal void Close(int token,string method,int stage,IntPtr who,float value,Fields fields) {
            if (token==0) return;
            if (!Owner() || token!=pending || method!=pendingMethod || stage!=pendingStage ||
                who!=player || !opening.Equals(fields) || !float.IsFinite(value)) {Fault();return;}
            calls.Add(new {method,groups=stage,argument=pendingArgument,before=first,after=fields,result=Bits(value)});
            pending=0;
        }

        internal void End(int bill,IntPtr who,Fields fields) {
            if (!Owner() || bill!=expense || who!=player || pending!=0 || !budget || !opening.Equals(fields) ||
                calls.Count!=(opening.Shortage ? Full.Length : Normal.Length)) {Fault();return;}
            bills.Add(new {expense=bill,before=opening,after=fields,calls=calls.ToArray()});
            player=IntPtr.Zero;
            Volatile.Write(ref expense,0);
        }

        internal bool Finish() {
            if (!Owner() || finished || expense!=0 || pending!=0 || bills.Count==0 || attached!=Methods) {Fault();return false;}
            finished=true;return true;
        }

        internal object Report() {
            if (!Owner() || !finished) throw new InvalidOperationException("Incomplete expense operands");
            var meta=new {schema=1,build=20510515,split="instrumented-expense-operands",
                          attached,failures,dropped,wrong_thread=wrongThread};
            return new {meta,bills};
        }
    }
}
