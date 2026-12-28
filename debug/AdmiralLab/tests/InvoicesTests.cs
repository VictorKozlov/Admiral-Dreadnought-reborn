// ECO-19. Offline cases using fabricated values and process-local ordinal handles.
using System;
using System.Text.Json;
using System.Threading;
using AdmiralLab;

static class InvoicesTests
{
    static int checks;
    static IntPtr player=new IntPtr(4219986), first=new IntPtr(7112616), second=new IntPtr(8112305);
    static void Require(bool value) { checks++; if(!value) throw new Exception("Invoice test "+checks); }
    static InvoiceLedger Ready(int capacity=256) {
        var x=new InvoiceLedger(capacity);
        for(int i=0;i<InvoiceLedger.Methods;i++) x.Attached();
        return x;
    }
    static void Begin(InvoiceLedger x,int id=1) {
        x.Enter("Income",id,player);
        x.Enter("Expenses",id+1,player);
    }
    static void Frame(InvoiceLedger x,int id,bool paused,float charge) {
        Begin(x,id);
        for (int g=0;g<7;g++) {
            if (g==0) x.Enter("Maintenance",id+3,player);
            else x.Open(g,player);
            bool selected=g==(paused?0:1);
            float subtotal=0;
            if (g<5) {
                x.Predicate(g,first,0,2,paused?1:0,.25f,selected);
                if (selected) { x.Price(g,first,charge); subtotal=charge; }
                if (g<4) {
                    x.Predicate(g,second,1,4,2,.75f,g==2);
                    if (g==2) x.Price(g,second,0);
                }
            }
            if (g==0) x.Exit("Maintenance",id+3,player,subtotal);
            else x.Close(g,player,subtotal);
        }
        x.Exit("Expenses",id+1,player,charge+256);
        x.Exit("Income",id,player,4096-charge-256);
    }
    static string ValidRun() {
        var x=Ready();
        // A quotation outside Income under this step must be counted and ignored.
        x.Enter("Expenses",5,player);
        x.Enter("Maintenance",6,player); x.Exit("Maintenance",6,player,999);
        x.Open(1,player); x.Price(1,first,999); x.Close(1,player,999);
        x.Exit("Expenses",5,player,999);
        x.Predicate(4,first,0,10,0,null,true);
        var t=new Thread(()=>x.Price(1,first,111)); t.Start(); t.Join();
        Require(x.Valid && !x.Capturing);
        Frame(x,9,false,16777216);
        Frame(x,20,true,512);
        Frame(x,31,false,1024);
        Require(x.Finish());
        string s=JsonSerializer.Serialize(x.Report());
        Require(!s.Contains(first.ToString()) && !s.Contains(second.ToString()) && !s.Contains(player.ToString()));
        using(var doc=JsonDocument.Parse(s)) {
            var a=doc.RootElement;
            var m=a.GetProperty("meta");
            foreach (var entry in new[]{("count",81),("attached",16),("calls",3),("completed",3),
                ("predicates",27),("prices",6),("groups",21),("quotes",1),("dropped",0),
                ("wrongThread",0),("failures",0)}) Require(m.GetProperty(entry.Item1).GetInt32()==entry.Item2);
            var rows=a.GetProperty("rows");
            int n=0;
            foreach (var row in rows.EnumerateArray()) Require(row.GetProperty("seq").GetInt32()==++n);
            Require(n==81 && rows[0].GetProperty("bill").GetInt32()==10 &&
                    rows[27].GetProperty("link").GetInt32()==20);
        }
        Require(!x.Finish());
        return s;
    }
    static void Reject(Action<InvoiceLedger> action) {
        var x=Ready();
        action(x);
        Require(!x.Valid);
        try { x.Report(); throw new Exception("Invalid receipt"); }
        catch (InvalidOperationException) { checks++; }
    }
    public static void Main(string[] args) {
        var release=ValidRun();
        Reject(x=>x.Attached());
        Reject(x=>x.Enter("Income",1,IntPtr.Zero));
        Reject(x=>{ Begin(x); Begin(x,10); });
        Reject(x=>{ Begin(x); x.Open(1,player); });
        Reject(x=>{ Begin(x); x.Open(0,player); });
        Reject(x=>{ Begin(x); x.Open(0,first,5); });
        Reject(x=>{ Begin(x); x.Open(0,player,4); x.Close(1,player,0); });
        Reject(x=>{ Begin(x); x.Finish(); });
        Reject(x=>{ Begin(x); x.Exit("Expenses",2,player,0); });
        Reject(x=>{ Begin(x); x.Open(0,player,3); x.Price(0,second,0); });
        Reject(x=>{ Begin(x); x.Open(0,player,3); x.Predicate(0,first,2,1,0,null,false); });
        Reject(x=>{ Begin(x); x.Open(0,player,3); x.Predicate(0,first,0,12,0,null,false); });
        Reject(x=>{ Begin(x); x.Open(0,player,3); x.Predicate(0,first,0,2,0,float.NaN,false); });
        Reject(x=>{ Begin(x); x.Open(0,player,3); x.Predicate(0,first,0,2,0,0,false);
                      x.Price(0,first,float.PositiveInfinity); });
        Reject(x=>{ Begin(x); x.Open(0,player,3); x.Predicate(1,first,0,2,0,0,false); });
        Reject(x=>{ Begin(x); var thread=new Thread(()=>x.Open(0,player,3)); thread.Start(); thread.Join(); });
        var full=Ready(2); Frame(full,1,true,80); Require(!full.Valid && !full.Finish());
        var missing=new InvoiceLedger(); Begin(missing); Require(!missing.Valid);
        if (args.Length==1 && args[0]=="--json") { Console.WriteLine(release); return; }
        Console.WriteLine(checks+" invoice checks passed");
    }
}
