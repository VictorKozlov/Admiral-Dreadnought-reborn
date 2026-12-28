using System;
using System.Text.Json;
using System.Threading.Tasks;
using static AdmiralLab.ExpenseOperandLedger;

namespace AdmiralLab
{
    internal static class ExpenseOperandsTests
    {
        static int checkedCount;
        static readonly IntPtr Owner=new IntPtr(1),Other=new IntPtr(2);
        static readonly Fields Normal=new Fields(1f,0f,10f,.5f,350000f,5,100f,0f);
        static readonly Fields Short=new Fields(.5f,.125f,10f,.5f,350000f,5,100f,0f);
        static void Check(bool pass) {
            checkedCount++;
            if (!pass) throw new InvalidOperationException("Expense capture check "+checkedCount);
        }

        static ExpenseOperandLedger Open(Fields input) {
            var result=new ExpenseOperandLedger();
            for (int i=0;i<Methods;i++)result.AddHook();
            Check(!result.WantsRead(0,Owner));
            result.Begin(3,Owner,input);
            Check(!result.WantsRead(0,Owner));
            result.Budget(0,4,Owner);
            Check(result.WantsRead(0,Owner));
            Check(!result.WantsRead(-1,Owner));
            return result;
        }

        static void Capture(Fields input) {
            var ledger=Open(input);
            string[] order=input.Shortage ?
                new[]{"annual","annual","naval_percent","training_max","state","annual","annual","state"} :
                new[]{"annual","training_max","state","annual","annual","state"};
            for (int i=0;i<order.Length;i++) {
                int stage=i>=order.Length-3 ? 5 : 0;
                string name=order[i];
                int token=ledger.Open(name,stage,Owner,name=="naval_percent"?false:(bool?)null,input);
                Check(token==i+1 && ledger.Valid);
                Check(!ledger.WantsRead(stage,Owner));
                ledger.Close(0,"annual",stage,Other,0f,input);
                ledger.Close(token,name,stage,Owner,1000f+i,input);
            }
            ledger.End(3,Owner,input);
            Check(ledger.Finish());
            using var copy=JsonDocument.Parse(JsonSerializer.Serialize(ledger.Report()));
            var row=copy.RootElement.GetProperty("bills")[0];
            Check(row.GetProperty("expense").GetInt32()==3);
            Check(row.GetProperty("before").GetProperty("yard_months_total").GetInt32()==5);
            Check(row.GetProperty("calls").GetArrayLength()==order.Length);
            Check(row.GetProperty("calls")[0].GetProperty("result").GetInt32()==BitConverter.SingleToInt32Bits(1000f));
        }

        static int Main() {
            Capture(Normal);Capture(Short);
            var ledger=Open(Normal);
            ledger.Open("annual",5,Owner,null,Normal);
            Check(!ledger.Valid);
            ledger=Open(Normal);
            ledger.Open("annual",0,Other,null,Normal);
            Check(!ledger.Valid);
            ledger=Open(Normal);
            ledger.Budget(0,5,Owner);
            Check(!ledger.Valid);
            ledger=Open(Normal);
            ledger.End(3,Owner,Normal);
            Check(!ledger.Valid);
            ledger=Open(Normal);
            int token=ledger.Open("annual",0,Owner,null,Normal);
            ledger.Close(token,"annual",0,Owner,1f,Short);
            Check(!ledger.Valid);
            ledger=Open(Normal);
            token=ledger.Open("annual",0,Owner,null,Normal);
            ledger.Close(token,"annual",0,Owner,float.NaN,Normal);
            Check(!ledger.Valid);
            ledger=Open(Normal);
            Check(!Task.Run(()=>ledger.WantsRead(0,Owner)).GetAwaiter().GetResult() && !ledger.Valid);
            Console.WriteLine("Expense operand synthetic checks passed: "+checkedCount);
            return 0;
        }
    }
}
