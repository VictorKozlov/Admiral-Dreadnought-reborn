#if !COST_FIXTURE || COST_LIBRARY
#error Only for the synthetic test executable
#endif
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Threading;

namespace ObserverStudy
{
    // Managed stand-in. No interop references or engine calls.
    internal sealed class Fixture : ISubject
    {
        enum Fault { None, Busy, Omitted, Double, NoReturn, Recursion, Owner, Moved,
            LeafBits, PowerBits, OffThread, Frame, Stale, Nonfinite, Late, Contact, Unexpected }
        readonly Fault fault;
        static readonly IntPtr Ship=new IntPtr(3), Other=new IntPtr(4);
        int calls, seen;
        Counter listener;
        const int Trigger=Kernel.N*(Kernel.Prelude+Kernel.PostWarm)+17;
        Fixture(Fault fail) { fault=fail; }
        public int Frame() => calls>=Trigger && fault==Fault.Frame ? 71 : 70;
        public Inputs Read(bool attached) {
            if (listener!=null) {
                // Unrelated work outside an owned window must be inert.
                Kernel.Check(listener.Enter(Other)==0);
                listener.Leave(0,Other,0);
            }
            Kernel.Check(fault!=Fault.Busy && attached==(listener!=null));
            bool later=calls>=Trigger;
            return new Inputs(later && fault==Fault.Moved ? Other : Ship, new IntPtr(5),
                10000f,1.125f,later && fault==Fault.Stale ? 15.51f : 15.5f,
                fault==Fault.Nonfinite?float.NaN:1f,1f,0.25f);
        }
        public void Install(Counter hooks) {
            Kernel.Check(calls==Kernel.Prelude*Kernel.N && listener==null && hooks!=null);
            listener=hooks;
        }
        public object RouteChecks() => null;
        public float EnginePower() {
            calls++;
            Fault act=calls==Trigger ? fault : Fault.None;
            if (act==Fault.Contact) throw new InvalidOperationException();
            int id=0;
            if (listener!=null && act!=Fault.Omitted) {
                if (act==Fault.OffThread) {
                    var worker=new Thread(()=>listener.Enter(Ship));
                    worker.Start(); worker.Join();
                }
                id=listener.Enter(act==Fault.Owner ? Other : Ship);
                if (act==Fault.Recursion) listener.Enter(Ship);
                seen++;
            }
            float tons=10000f*1.125f;
            if (id>0 && act!=Fault.NoReturn) {
                listener.Leave(act==Fault.Late ? id+1 : id,act==Fault.Unexpected ? Other : Ship,
                    act==Fault.LeafBits?BitConverter.Int32BitsToSingle(Inputs.Bits(tons)+1):tons);
                if (act==Fault.Double) listener.Leave(id,Ship,tons);
            }
            float result=(15.5f/0.514444f)*tons*0.25f;
            return act==Fault.PowerBits?BitConverter.Int32BitsToSingle(Inputs.Bits(result)+1):result;
        }

        static int checks;
        static void MustFail(Action test) {
            try { test(); }
            catch (InvalidOperationException) { checks++; return; }
            throw new Exception("Unexpected acceptance");
        }
        static string Good(bool attach) {
            var target=new Fixture(Fault.None);
            var k=new Kernel(target,Environment.CurrentManagedThreadId,attach);
            var text=k.Run();
            Kernel.Check(target.calls==10752 && target.seen==(attach?9216:0));
            MustFail(()=>k.Run());
            using var receipt=JsonDocument.Parse(text);
            var d=receipt.RootElement;
            Kernel.Check(d.GetProperty("split").GetString()=="synthetic-observer-cost" &&
                d.GetProperty("complete").GetBoolean() && d.GetProperty("attach").GetBoolean()==attach &&
                d.GetProperty("rows").GetArrayLength()==(attach?4608:0));
            var blocks=d.GetProperty("blocks");
            Kernel.Check(blocks.GetArrayLength()==42);
            var expected=new HashSet<int>{0,3,5,6,9,10,12,15};
            for (int j=0; j<16; j++) {
                var a=blocks[10+2*j];
                var b=blocks[11+2*j];
                string first=expected.Contains(j)?"counter":"ledger";
                string last=expected.Contains(j)?"ledger":"counter";
                Kernel.Check(a.GetProperty("arm").GetString()==(attach?first:"plain") &&
                             b.GetProperty("arm").GetString()==(attach?last:"plain"));
                checks++;
            }
            return text;
        }
        static void Save(string folder,string name,string data) {
            using var f=new FileStream(Path.Combine(folder,name),FileMode.CreateNew,FileAccess.Write);
            using var w=new StreamWriter(f);
            w.Write(data);
        }
        public static int Main(string[] args) {
            Kernel.Check(args.Length==1 && Directory.Exists(args[0]));
            var full=Good(true);
            var plain=Good(false);
            MustFail(()=>new Kernel(new Fixture(Fault.None),-1,true));
            foreach (Fault f in Enum.GetValues(typeof(Fault))) {
                if (f==Fault.None) continue;
                MustFail(()=>new Kernel(new Fixture(f),Environment.CurrentManagedThreadId,true).Run());
            }
            Save(args[0],"synthetic-attached.json",full);
            Save(args[0],"synthetic-plain.json",plain);
            Console.WriteLine("Passed "+checks+" order, ownership and refusal checks. Synthetic only.");
            return 0;
        }
    }
}
