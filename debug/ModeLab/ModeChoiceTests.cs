#if MODE_CHOICE_TESTS
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Term = AdmiralLab.ModeChoice.Term;

namespace AdmiralLab {
    // Standalone tests. Optional --catalog consumes the pinned numeric fixture
    // from stdin. Neither path loads the engine or includes a UI adapter.
    static class ModeChoiceTests {
        const string Catalog="9D8729FB410471BDA367A67A35F6551EAD6510AF20E3A6E20C9F4D54C333DFD0";
        static int checks, refused;
        static void Test(bool ok,string what) {
            if (!ok) throw new InvalidDataException(what);
            checks++;
        }
        static void Stop(Action test) {
            try { test(); }
            catch (InvalidDataException) { refused++; return; }
            throw new InvalidDataException("Expected refusal");
        }
        static Term Offer(string name="1_a",float money=0,float budget=0,float wealth=0,
                          float relation=0,float reputation=0,float respect=0) =>
            new Term(name,"answer","peace","$sample",1,money,budget,wealth,relation,reputation,respect,
                     false,false,false,false,false,false);
        static Term Make(string name,string type,string param,string key,float chance,float money,
                         float budget,float wealth,float relation,float reputation,float respect,int flags) =>
            new Term(name,type,param,key,chance,money,budget,wealth,relation,reputation,respect,
                     (flags&1)!=0,(flags&2)!=0,(flags&4)!=0,(flags&8)!=0,(flags&16)!=0,(flags&32)!=0);
        static Term Alter(Term t,string key=null,string param=null,float? chance=null,
                          float? relation=null,int? flags=null) =>
            Make(t.Name,t.Type,param??t.Param,key??t.Text,chance??t.Chance,t.Money,t.Budget,t.Wealth,
                 relation??t.Relation,t.Reputation,t.Respect,flags??t.Flags);
        static void Prefer(Term a,Term b) {
            Test(ModeChoice.TestRanking(new[]{a,b})==0,"correct priority");
            Test(ModeChoice.TestRanking(new[]{b,a})==1,"independent of order");
        }
        static void Synthetic() {
            Prefer(Offer(money:-75,budget:-1),Offer(relation:-1,money:100));
            Prefer(Offer(money:-25),Offer(budget:-1,money:20));
            Prefer(Offer(wealth:-2),Offer(money:-1));
            Prefer(Offer(reputation:-10),Offer(wealth:-1));
            Prefer(Offer(respect:-10),Offer(reputation:-1));
            Prefer(Offer(),Offer(respect:-1));
            Prefer(Offer(),Offer("6_a"));
            Prefer(Offer("6_b"),Offer("25_a"));
            Prefer(Offer(),Offer("5_a"));
            Prefer(Offer(),Offer(relation:5));
            Prefer(Offer(budget:1),Offer(wealth:2));
            Prefer(Offer(wealth:1),Offer(money:200));
            Prefer(Offer(money:1),Offer(reputation:5));
            Prefer(Offer(reputation:1),Offer(respect:5));
            Prefer(Offer(respect:.5f),Offer());
            Prefer(Offer(money:-5),Offer(money:-10));
            Stop(()=>ModeChoice.TestRanking(new[]{Offer(),Offer("1_b")}));
            Stop(()=>ModeChoice.TestRanking(new[]{Offer(budget:2),Offer(),Offer("1_c")}));
            var q=Make("1","event","peace","$sample",1,0,0,0,0,0,0,0);
            var a=new[]{Offer(),Offer("1_b",money:10)};
            Stop(()=>ModeChoice.Decide(true,true,true,q,a)); // fabricated terms
            Stop(()=>ModeChoice.Decide(true,true,true,null,a));
            Stop(()=>ModeChoice.Decide(true,true,true,q,null));
            Stop(()=>ModeChoice.Decide(true,true,true,q,new[]{a[0],null}));
            Stop(()=>ModeChoice.Decide(true,true,true,q,new[]{Offer("2_a"),a[1]}));
            Stop(()=>ModeChoice.Decide(true,true,true,q,new[]{Offer(relation:float.NaN),a[1]}));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,key:"arbitrary text"),a));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,key:"$key\n"),a));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,key:"$k\u00e9y"),a));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,chance:float.PositiveInfinity),a));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,flags:1),a));
        }

        sealed class Row {
            public readonly Term Data;
            public readonly int Mask;
            public readonly bool Active;
            public Row(string line) {
                var r=line.Split('\t');
                Test(r.Length==13 && (r[1]=="0" || r[1]=="1"),"table shape");
                Active=r[1]=="1";
                float F(int i) => float.Parse(r[i],CultureInfo.InvariantCulture);
                Data=Make(r[0],r[2],r[3],r[4],F(5),F(6),F(7),F(8),F(9),F(10),F(11),0);
                Mask=int.Parse(r[12],CultureInfo.InvariantCulture);
            }
        }
        static Row[] ReadCatalog() {
            var rows=new List<string>();
            for(string line;(line=Console.ReadLine())!=null;) {
                Test(line.Length<256 && line.All(c=>c<128) && rows.Count<363,"unexpected fixture size");
                rows.Add(line);
            }
            var bytes=Encoding.ASCII.GetBytes(string.Join("\n",rows)+"\n");
            using var sha=SHA256.Create();
            Test(rows.Count==363 && Convert.ToHexString(sha.ComputeHash(bytes))==Catalog,"wrong table");
            return rows.Select(x=>new Row(x)).ToArray();
        }
        static IEnumerable<Term[]> Orders(Term[] a) {
            for(int i=0;i<a.Length;i++)
                for(int j=0;j<a.Length;j++) {
                    if (i==j) continue;
                    yield return a.Length==2 ? new[]{a[i],a[j]} : new[]{a[i],a[j],a[3-i-j]};
                }
        }
        // Independent sorting from the admissible attributes. No IDs participate.
        static Term[] Expected(Term[] a) => a
            .OrderByDescending(x=>Math.Min(x.Relation,0))
            .ThenByDescending(x=>Math.Min(x.Budget,0))
            .ThenByDescending(x=>Math.Min(x.Money,0))
            .ThenByDescending(x=>Math.Min(x.Wealth,0))
            .ThenByDescending(x=>Math.Min(x.Reputation,0))
            .ThenByDescending(x=>Math.Min(x.Respect,0))
            .ThenBy(x=>(x.Mask%2)+(x.Mask/2)%2)
            .ThenBy(x=>(x.Mask/4)%8>0)
            .ThenBy(x=>Math.Abs(x.Relation))
            .ThenByDescending(x=>x.Budget).ThenByDescending(x=>x.Wealth)
            .ThenByDescending(x=>x.Money).ThenByDescending(x=>x.Reputation)
            .ThenByDescending(x=>x.Respect).ToArray();
        static string Inspect(Term q,Term[] supplied,Term[] expected) {
            var a=(Term[])supplied.Clone();
            var pick=ModeChoice.Decide(true,true,true,q,a);
            Test(a.SequenceEqual(supplied),"input order changed");
            Test(a[pick.Index].Name==pick.Name && pick.Name==expected[0].Name,"rank mismatch");
            string json=JsonSerializer.Serialize(pick.Receipt());
            Array.Clear(a,0,a.Length);
            Test(json==JsonSerializer.Serialize(pick.Receipt()),"detached result");
            Test(!json.Contains(q.Text) && !supplied.Any(x=>json.Contains(x.Text)),"unexpected key");
            using var doc=JsonDocument.Parse(json);
            var root=doc.RootElement;
            var rows=root.GetProperty("answers");
            Test(rows.GetArrayLength()==supplied.Length && root.GetProperty("index").GetInt32()==pick.Index &&
                 root.GetProperty("name").GetString()==pick.Name &&
                 root.GetProperty("question").GetProperty("name").GetString()==q.Name,"receipt");
            for(int i=0;i<supplied.Length;i++) {
                var term=supplied[i];
                var r=rows[i];
                Test(r.GetProperty("index").GetInt32()==i &&
                     r.GetProperty("rank").GetInt32()==Array.FindIndex(expected,x=>x.Name==term.Name)+1 &&
                     r.GetProperty("name").GetString()==term.Name &&
                     r.GetProperty("key_pin").GetString()==term.KeyPin &&
                     r.GetProperty("type").GetString()==term.Type &&
                     r.GetProperty("param").GetString()==term.Param &&
                     r.GetProperty("chance").GetSingle()==term.Chance &&
                     r.GetProperty("money").GetSingle()==term.Money &&
                     r.GetProperty("budget").GetSingle()==term.Budget &&
                     r.GetProperty("wealth").GetSingle()==term.Wealth &&
                     r.GetProperty("relation").GetSingle()==term.Relation &&
                     r.GetProperty("reputation").GetSingle()==term.Reputation &&
                     r.GetProperty("respect").GetSingle()==term.Respect &&
                     r.GetProperty("flags").GetInt32()==term.Flags &&
                     r.GetProperty("markers").GetInt32()==term.Mask,"receipt term");
            }
            return root.GetProperty("first_difference").GetString();
        }
        static void RejectChanges(Term q,Term[] a) {
            Stop(()=>ModeChoice.Decide(false,true,true,q,a));
            Stop(()=>ModeChoice.Decide(true,false,true,q,a));
            Stop(()=>ModeChoice.Decide(true,true,false,q,a));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,chance:q.Chance+.125f),a));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,key:"$changed"),a));
            Stop(()=>ModeChoice.Decide(true,true,true,Alter(q,param:"war"),a));
            Stop(()=>ModeChoice.Decide(true,true,true,q,a.Skip(1).ToArray()));
            Stop(()=>ModeChoice.Decide(true,true,true,q,a.Concat(new[]{a[0]}).ToArray()));
            for(int i=0;i<a.Length;i++) {
                void Change(Term replacement) {
                    var swapped=(Term[])a.Clone();
                    swapped[i]=replacement;
                    Stop(()=>ModeChoice.Decide(true,true,true,q,swapped));
                }
                Change(a[(i+1)%a.Length]);
                Change(Alter(a[i],relation:a[i].Relation+.125f));
                Change(Alter(a[i],key:"$changed"));
                Change(Alter(a[i],chance:0));
                Change(Alter(a[i],flags:32));
                Change(Alter(a[i],param:"unexpected"));
            }
        }
        static void Table() {
            var table=ReadCatalog();
            var q=table.Where(x=>x.Data.Type=="event").ToArray();
            var a=table.Where(x=>x.Data.Type=="answer").ToArray();
            Test(q.Length==98 && a.Length==265 && table.Count(x=>x.Active)==285,"raw dimensions");
            var winners=new List<Term>();
            var reasons=new Dictionary<string,int>();
            int offers=0,orders=0,unsupported=0,two=0;
            foreach (var question in q) {
                var parent=question.Data;
                var all=a.Where(x=>x.Data.Name.Split('_')[0]==parent.Name).ToArray();
                var active=all.Where(x=>x.Active).ToArray();
                var answers=active.Select(x=>x.Data).ToArray();
                if (!question.Active || !new[]{"peace","depression","recession","growth","boom"}
                                          .Contains(parent.Param)) {
                    Stop(()=>ModeChoice.Decide(true,true,true,parent,all.Select(x=>x.Data).ToArray()));
                    unsupported++;
                    continue;
                }
                if (answers.Length==2) two++;
                offers+=answers.Length;
                Test(parent.Mask==question.Mask && active.All(x=>x.Mask==x.Data.Mask),"marker mapping");
                var expected=Expected(answers);
                winners.Add(expected[0]);
                string reason=null;
                foreach (var permutation in Orders(answers)) {
                    var current=Inspect(parent,permutation,expected);
                    var materialized=permutation.Select(x=>Alter(x,flags:x.Mask)).ToArray();
                    if (reason==null) reason=current;
                    Test(reason==current && current==Inspect(parent,materialized,expected),
                         "flag or permutation dependence");
                    orders++;
                }
                reasons[reason]=reasons.TryGetValue(reason,out int count) ? count+1 : 1;
                RejectChanges(parent,answers);
                if (active.Length!=all.Length)
                    Stop(()=>ModeChoice.Decide(true,true,true,parent,all.Select(x=>x.Data).ToArray()));
            }
            Test(winners.Count==60 && offers==176 && orders==344 && unsupported==38 && two==4,
                 "eligible population");
            Test(winners.Count(x=>x.Relation<0)==0 && winners.Count(x=>x.Relation>0)==12 &&
                 winners.Count(x=>x.Money<0)==10 && winners.Min(x=>x.Money)==-75 &&
                 winners.Count(x=>x.Budget<0)==4 && winners.Count(x=>x.Wealth<0)==2 &&
                 winners.Count(x=>x.Reputation<0)==25 && winners.Count(x=>x.Respect<0)==16 &&
                 winners.Count(x=>(x.Mask&28)!=0)==6,"trade-offs");
            Test(reasons["relation_loss"]==25 && reasons["broad_scope"]==1 &&
                 reasons["neutrality"]==1 && reasons["reputation_gain"]==1,"reason coverage");
            Console.WriteLine("Questions 98, answers 265, eligible 60/176, unsupported 38, orders 344 x 2.");
            Console.WriteLine(string.Join(", ",reasons.OrderBy(x=>x.Key,StringComparer.Ordinal)
                                            .Select(x=>x.Key+" "+x.Value)));
        }
        public static void Main(string[] args) {
            Test(args.Length==0 || args.Length==1 && args[0]=="--catalog","arguments");
            Synthetic();
            if (args.Length==1) Table();
            Console.WriteLine("ModeChoice checks "+checks+", refusals "+refused);
        }
    }
}
#endif
