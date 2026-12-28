#if MODE_EVENT_TESTS
// Standalone fixture. Synthetic UI strings, no Unity, hook library, saves or runner.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Il2Cpp;
namespace Il2Cpp {
    internal class Fake {
        static int serial;
        internal IntPtr Pointer=new IntPtr(++serial);
        internal string text,name;
    }
    internal sealed class Surface : Fake {
        internal Action onClick;
    }
    internal sealed class CampaignEventUI : Fake {
        internal bool IsActive=true;
        internal Fake EventText=new Fake();
    }
    internal sealed class CampaignEvent_Answer : Fake {
        internal Surface Btn=new Surface();
        internal Fake AnswerText=new Fake();
    }
    internal sealed class EventData : Fake {
        internal string type,param="peace";
        internal bool enabled=true;
        internal Dictionary<string,List<string>> paramx=new Dictionary<string,List<string>> {["peace"]=new List<string>()};
        internal float chance=1,money,budget,wealth,relation,reputation,respect;
        internal bool affectAllEnemies=false,affectAllFriends=false,transferMoney,transferWealth=false,
                      transferBudget,transferToFriend;
        internal List<EventData> answers=new List<EventData>();
    }
    internal sealed class Player : Fake {
        internal Fake data=new Fake {name="germany"};
        internal bool isMajor=true;
        internal float cash=15;
        internal bool isAi=false,isDisabled=false,isMain=true,war;
        internal bool IsAtWar()=>war;
        internal List<EventX> events=new List<EventX>();
    }
    internal sealed class EventX : Fake {
        internal bool active=true,isTest=false,showEventToMainPlayer=true;
        internal EventData data,gotAnswer;
        internal Player player;
    }
    internal sealed class CampaignController : Fake {
        internal static CampaignController Instance=new CampaignController();
    }
    internal static class G {
        internal static class GameData {
            internal static Dictionary<string,EventData> events=new Dictionary<string,EventData>();
        }
    }
}
namespace AdmiralLab {
    internal sealed partial class ModeEvents {
        static int checks;
        static void Test(bool good) {
            if(!good)throw new Exception("event fixture "+checks);
            checks++;
        }
        static void Reject(Action f) {
            try { f(); } catch(InvalidDataException) {checks++;return;}
            throw new Exception("unguarded event "+checks);
        }
        static EventData Term(string name,float money=0,float budget=0,float wealth=0,
                              float relation=0,float reputation=0,float respect=0) {
            var row=new EventData {name=name,type=name.Contains("_")?"answer":"event",text="$event_text_"+name,
                money=money,budget=budget,wealth=wealth,relation=relation,reputation=reputation,respect=respect};
            G.GameData.events.Add(name,row);
            current.language.Fixture(name,row.text,"English template "+name);
            return row;
        }
        static void Shape(ModeEvents c,Player p,CampaignEventUI screen) {
            var data=JsonSerializer.SerializeToUtf8Bytes(new {issuer=c.Describe(p,screen)});
            using var j=JsonDocument.Parse(data);
            var o=j.RootElement.GetProperty("issuer");
            Test(o.GetProperty("Answered").GetBoolean()==c.Answered);
            Test(o.GetProperty("hasAnswer").GetBoolean()==(c.Episode?.gotAnswer!=null));
            var keys=o.EnumerateObject().Select(v=>v.Name).ToArray();
            Test(keys.Length==keys.Distinct(StringComparer.OrdinalIgnoreCase).Count());
        }
        static void Trial(int mutation,bool swapped,bool materialized) {
            current=new ModeEvents();
            current.language=new ModeLanguage();
            var c=current;
            G.GameData.events.Clear();
            var p=new Player();
            var screen=new CampaignEventUI();
            Shape(c,p,screen);
            var a=Term("97");
            var b=Term("45");
            a.answers.AddRange(new[]{Term("97_a",-75,-1,1,3),Term("97_b",relation:-15,reputation:3)});
            b.answers.AddRange(new[]{Term("45_a",-50,0,0,5,-8,3),Term("45_b",relation:-10,reputation:5,respect:-2),
                                     Term("45_c",-25,0,0,0,-4,2)});
            if(materialized) {
                a.answers[0].transferToFriend=a.answers[0].transferBudget=a.answers[0].transferMoney=true;
                b.answers[0].transferMoney=b.answers[2].transferMoney=true;
            }
            if(swapped) {a.answers.Reverse();b.answers.Reverse();}
            if(swapped)foreach(var row in G.GameData.events.Values)row.text="English template "+row.name;
            foreach(var d in new[]{a,b})p.events.Add(new EventX{player=p,data=d});
            var pending=p.events.ToArray();
            Test(c.Pending(p));
            foreach(var e in pending) {
                var buttons=new List<CampaignEvent_Answer>();
                screen.EventText.text="question "+e.data.name;
                Entering(screen,e);
                Rendered(e,null,screen.EventText.text);
                foreach(var t in e.data.answers) {
                    var node=new CampaignEvent_Answer();
                    node.AnswerText.text="alternative "+t.name;
                    node.Btn.onClick=()=> {
                        e.active=mutation==23;
                        e.gotAnswer=mutation==24?null:mutation==25?e.data:t;
                        if(mutation!=20)Settled(CampaignController.Instance,e,mutation==21?e.data:t);
                        if(mutation==22)Settled(CampaignController.Instance,e,t);
                    };
                    buttons.Add(node);
                    Rendered(e,t,node.AnswerText.text);
                }
                Entered(screen,e);
                switch(mutation) {
                    case 1: e.active=false;break;
                    case 2: e.player=new Player();break;
                    case 3: e.gotAnswer=e.data;break;
                    case 4: p.war=true;break;
                    case 5: p.events.Clear();break;
                    case 6: buttons[0].AnswerText.text="mismatch";break;
                    case 7: buttons[0].Btn=buttons[1].Btn;break;
                    case 8: e.data.paramx.Clear();break;
                    case 9: e.data.answers[0].enabled=false;break;
                    case 10: G.GameData.events[e.data.name]=new EventData();break;
                    case 11: e.data.answers[0].chance=0;break;
                    case 12: e.data.answers.Reverse();break;
                    case 13: screen.EventText.text="other";break;
                    case 14: e.isTest=true;break;
                    case 15: p.isAi=true;break;
                    case 16: p.isDisabled=true;break;
                    case 17: p.events.Add(e);break;
                    case 18: p.data.name="different";break;
                    case 19: c.Options.RemoveAt(0);break;
                }
                Shape(c,p,screen);
                if(mutation>0 && mutation<=19) {Reject(()=>c.Evaluate(p,screen,buttons));return;}
                var policy=c.Evaluate(p,screen,buttons);
                Test(policy.Name==(e.data==a?"97_a":"45_c"));
                var btn=buttons[policy.Index];
                if(mutation>=20) {Reject(()=>c.Deliver(policy,btn));return;}
                c.Deliver(policy,btn);
                Test(c.Answered && !c.Failed);
                Reject(()=>c.Deliver(policy,btn));
                Shape(c,p,screen);
                Test(c.Pending(p)==(e==pending[0]));
                if(swapped)p.events.Remove(e);
            }
            Test(c.Serial==2 && p.events.Count==(swapped?0:2) && !c.Pending(p));
            p.events.Add(new EventX {active=false});
            Test(!c.Pending(p));
            p.events.Add(null);
            Reject(()=>c.Pending(p));
        }
        static void Foreign(bool grant,int fault) {
            var c=current=new ModeEvents();
            c.language=new ModeLanguage();
            G.GameData.events.Clear();
            var user=new Player();
            var country=new Player {isMain=false,isAi=true,cash=grant?-100:5};
            country.data.name="austria";
            var name=grant?"83":"84";
            var q=Term(name);
            var a=grant?Term("83_a",1000,1.25f,-2.5f,0,-25,1):Term("84_a");
            a.param=grant?"low_money_ai":"low_reputation_ai";
            q.param=grant?"low_money_ai, message_for_player":"low_reputation_ai, replace_ai, message_for_player";
            foreach(var row in new[]{q,a}) {
                row.paramx.Clear();
                foreach(var key in row.param.Split(','))row.paramx.Add(key.Trim(),new List<string>());
            }
            q.answers.Add(a);
            if(fault==0) {q.text="English template "+q.name;a.text="English template "+a.name;}
            var e=new EventX {data=q,player=country};
            user.events.Add(e);
            var screen=new CampaignEventUI();
            var node=new CampaignEvent_Answer();
            screen.EventText.text="Foreign news";
            node.AnswerText.text="Acknowledge";
            node.Btn.onClick=()=>{e.active=false;e.gotAnswer=a;Settled(CampaignController.Instance,e,a);};
            Entering(screen,e);
            Rendered(e,null,screen.EventText.text);
            Rendered(e,a,node.AnswerText.text);
            Entered(screen,e);
            var buttons=new List<CampaignEvent_Answer> {node};
            switch(fault) {
                case 1: e.player=user;break;
                case 2: country.isAi=false;break;
                case 3: country.isMajor=false;break;
                case 4: country.isMain=true;break;
                case 5: country.isDisabled=true;break;
                case 6: country.data.name="germany";break;
                case 7: country.data.name="unregistered";break;
                case 8: e.showEventToMainPlayer=false;break;
                case 9: q.paramx.Remove("message_for_player");break;
                case 10: a.money+=1;break;
                case 11: a.transferToFriend=true;break;
                case 12: q.reputation=1;break;
                case 13: q.answers.Add(a);break;
                case 14: a.param="wrong";break;
                case 15: q.text="$another";break;
                case 16: country.cash=float.NaN;break;
                case 17: a.text="$different";break;
                case 18: country.cash=0;break;
                case 19: country.cash=68528848;break;
            }
            if(fault>0 && fault<18){Reject(()=>c.Evaluate(user,screen,buttons));return;}
            var msg=c.Evaluate(user,screen,buttons);
            Test(!msg.Decision && msg.Name==a.name && msg.Identity==a.name+"|austria" &&
                msg.Actor.Pointer==country.Pointer && msg.Index==0);
            Test(msg.Rule==(!grant?"ai-replacement":fault>=18?"ai-relief-nonnegative":"ai-relief"));
            Test(Response.Money(msg.Actor)==BitConverter.SingleToInt32Bits(country.cash));
            Test(c.Pending(user));
            c.Deliver(msg,node); Test(c.Answered && !c.Failed && !c.Pending(user));
            Shape(c,user,screen);
        }
        // Four recipients share the same EventData, answer and window. The
        // next Init runs before the previous button returns to the observer.
        static void Burst(int fault) {
            var c=current=new ModeEvents();
            c.language=new ModeLanguage();
            G.GameData.events.Clear();
            var p=new Player();
            var q=Term("83");
            var a=Term("83_a",1000,1.25f,-2.5f,0,-25,1);
            q.param="low_money_ai, message_for_player";
            a.param="low_money_ai";
            foreach(var d in new[]{q,a}) {
                d.paramx.Clear();
                foreach(var k in d.param.Split(','))d.paramx.Add(k.Trim(),new List<string>());
            }
            q.answers.Add(a);
            var screen=new CampaignEventUI();
            foreach(var name in new[]{"italy","japan","spain","china"}) {
                var owner=new Player {isMain=false,isAi=true,cash=-1};
                owner.data.name=name;
                p.events.Add(new EventX {data=q,player=owner});
            }
            var rows=p.events.ToArray();
            var visible=new List<CampaignEvent_Answer>();
            int calls=0;
            void Render(int i) {
                var e=rows[i];
                Entering(screen,e);
                screen.EventText.text="help "+e.player.data.name;
                Rendered(e,null,screen.EventText.text);
                var control=new CampaignEvent_Answer();
                control.AnswerText.text="Acknowledge";
                Rendered(e,a,control.AnswerText.text);
                if(fault!=4 || i==0)Entered(screen,e);
                visible.Clear();
                visible.Add(control);
                control.Btn.onClick=()=> {
                    calls++;
                    if(i==0 && fault==1)Render(1);
                    e.gotAnswer=a;e.active=false;
                    Settled(CampaignController.Instance,e,a);
                    p.events.Remove(e);
                    if(i+1<rows.Length && fault!=1)Render(i+1);
                    if(fault==2)Settled(CampaignController.Instance,e,a);
                    if(fault==3)Render(0);
                    if(fault==5)rows[1].active=false;
                };
            }
            Render(0);
            for(int i=0;i<rows.Length;i++) {
                Test(c.Serial==i+1 && c.Pending(p));
                var choice=c.Evaluate(p,screen,visible);
                var button=visible[0];
                Test(choice.Actor==rows[i].player && choice.Presentation==i+1);
                Reject(()=>c.Deliver(choice,new CampaignEvent_Answer()));
                if(fault!=0){Reject(()=>c.Deliver(choice,button));return;}
                c.Deliver(choice,button);
                Test(calls==i+1 && rows[i].gotAnswer==a && !rows[i].active);
                Reject(()=>c.Deliver(choice,button));
                Test(c.Pending(p)==(i<3));
            }
            Test(!c.Failed && c.Answered && p.events.Count==0 && c.Serial==4);
        }
        static void Catalog(string install) {
            var game=G.GameData.events;
            game.Clear();
            var masks=new Dictionary<string,int>();
            var lines=new List<string>();
            for(string line;(line=Console.ReadLine())!=null;) {
                Test(lines.Count<363 && line.Length<256);
                lines.Add(line);
            }
            using var hash=System.Security.Cryptography.SHA256.Create();
            var all=System.Text.Encoding.ASCII.GetBytes(string.Join("\n",lines)+"\n");
            Test(Convert.ToHexString(hash.ComputeHash(all))==
                "9D8729FB410471BDA367A67A35F6551EAD6510AF20E3A6E20C9F4D54C333DFD0");
            foreach(var line in lines) {
                var r=line.Split('\t');
                if(r[1]!="1")continue;
                float F(int i)=>float.Parse(r[i],System.Globalization.CultureInfo.InvariantCulture);
                var row=new EventData {name=r[0],type=r[2],param=r[3],text=r[4],chance=F(5),money=F(6),
                    budget=F(7),wealth=F(8),relation=F(9),reputation=F(10),respect=F(11)};
                row.paramx.Clear();
                if(row.param!="")foreach(var p in row.param.Split(','))row.paramx.Add(p.Trim(),new List<string>());
                game.Add(row.name,row);
                masks.Add(row.name,int.Parse(r[12]));
            }
            Test(game.Count==285);
            foreach(var item in game.Values)
                if(item.type=="answer")game[item.name.Split('_')[0]].answers.Add(item);
            var c=current=new ModeEvents();
            c.CheckCatalog(install);
            int sets=0,answers=0;
            foreach(var k in ModeChoice.Codes.Concat(new[]{"83","84"})) {
                var q=game[k];
                var rows=q.answers.Prepend(q).ToArray();
                foreach(var row in rows)row.text=c.language.Template(row.text);
                foreach(var row in rows) {
                    int v=masks[row.name];
                    row.affectAllEnemies=(v&1)!=0; row.affectAllFriends=(v&2)!=0;
                    row.transferMoney=(v&4)!=0; row.transferWealth=(v&8)!=0;
                    row.transferBudget=(v&16)!=0; row.transferToFriend=(v&32)!=0;
                }
                if(k=="83" || k=="84")Terms(q,From(q.answers.Single()),k=="83");
                else {
                    var ranked=ModeChoice.Decide(true,true,true,From(q),q.answers.Select(x=>From(x)).ToArray());
                    Test(q.answers[ranked.Index].name==ranked.Name);
                }
                sets++;answers+=q.answers.Count;
                foreach(var row in rows) {
                    var text=row.text;
                    row.text=text+" ";
                    Reject(()=>From(row));
                    row.text=text;
                }
            }
            Test(sets==62 && answers==178);
            Console.WriteLine("Qualified localized menus: "+sets+" sets, "+answers+" answers");
        }
        static void Main(string[] args) {
            if(args.Length==2 && args[1]=="--catalog") Catalog(args[0]);
            var language=new ModeLanguage();
            language.Fixture("a","$event_a","First");
            language.Fixture("b","$event_b","Second");
            language.Fixture("c","$event_a","First");
            Test(language.Resolve("c","First")=="$event_a");
            Test(language.Resolve("a","$event_a")=="$event_a");
            Reject(()=>language.Resolve("a","Second"));
            Reject(()=>language.Resolve("a","First "));
            Reject(()=>language.Resolve("a","$event_b"));
            Reject(()=>language.Resolve("c",null));
            Reject(()=>language.Resolve("unknown","First"));
            Reject(()=>language.Bind("a","$event_b"));
            if(args.Length==1) {
                var local=ModeLanguage.Read(args[0]);Test(local.Count==357);
                local.Bind("83","$event_text_83");
                Test(local.Resolve("83","$event_text_83")=="$event_text_83");
                Reject(()=>local.Resolve("83","$event_text_83_a"));
            }
            for(int i=0;i<=25;i++)foreach(bool swapped in new[]{false,true})
                foreach(bool materialized in new[]{false,true})Trial(i,swapped,materialized);
            for(int i=0;i<=19;i++) {Foreign(true,i);if(i<18)Foreign(false,i);}
            for(int i=0;i<=5;i++)Burst(i);
            Console.WriteLine("Event binding, dispatch and diagnostic checks passed: "+checks);
        }
    }
}
#endif
