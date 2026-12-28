using System;
using System.IO;
using System.Reflection;
using System.Collections.Generic;
using System.Linq;
#if !MODE_EVENT_TESTS
using HarmonyLib;
#endif
using Il2Cpp;
using static AdmiralLab.ModePlan;

namespace AdmiralLab
{
    // Record the event instance and the strings the game actually used, without
    // calling EventX.Text again. Substituting names a second time can alter state.
    internal sealed partial class ModeEvents
    {
        static ModeEvents current;
        ModeLanguage language;
        internal int Serial;
        internal bool Failed, Presented, Answered;
        internal EventX Episode;
        internal readonly List<(EventData data,string text)> Options=new List<(EventData,string)>();
        internal string Question;
        internal IntPtr Window;
        bool collecting;
        IntPtr expected, source;
        int deliveries;
#if !MODE_EVENT_TESTS
        internal void Attach(HarmonyLib.Harmony h) {
            Require(current==null,"event owner");current=this;
            var init=typeof(CampaignEventUI).GetMethod("Init",new[]{typeof(EventX),typeof(Il2CppSystem.Action)});
            var text=typeof(EventX).GetMethod("Text",new[]{typeof(EventData)});
            Require(init!=null && text!=null && text.ReturnType==typeof(string) &&
                (HarmonyLib.Harmony.GetPatchInfo(init)?.Owners.Count??0)==0 &&
                (HarmonyLib.Harmony.GetPatchInfo(text)?.Owners.Count??0)==0,"event bindings");
            h.Patch(init,prefix:new HarmonyMethod(typeof(ModeEvents),nameof(Entering)),
                postfix:new HarmonyMethod(typeof(ModeEvents),nameof(Entered)));
            h.Patch(text,postfix:new HarmonyMethod(typeof(ModeEvents),nameof(Rendered)));
            var respond=typeof(CampaignController).GetMethod("AnswerEvent",new[]{typeof(EventX),typeof(EventData)});
            Require(respond!=null && (HarmonyLib.Harmony.GetPatchInfo(respond)?.Owners.Count??0)==0,"answer binding");
            h.Patch(respond,postfix:new HarmonyMethod(typeof(ModeEvents),nameof(Settled)));
            Require(HarmonyLib.Harmony.GetPatchInfo(respond).Postfixes.Count(q=>q.owner==h.Id)==1,"answer coverage");
            Require(HarmonyLib.Harmony.GetPatchInfo(init).Prefixes.Count(q=>q.owner==h.Id)==1 &&
                HarmonyLib.Harmony.GetPatchInfo(init).Postfixes.Count(q=>q.owner==h.Id)==1 &&
                HarmonyLib.Harmony.GetPatchInfo(text).Postfixes.Count(q=>q.owner==h.Id)==1,"event coverage");
        }
#endif
        static void Entering(CampaignEventUI __instance,EventX e) {
            var c=current;
            if(c==null || c.Failed)return;
            try {
                if(c.collecting || (c.Presented && !c.Answered) || e==null || __instance==null || c.Serial>=256) {
                    c.Failed=true;return;
                }
                c.Serial++; c.Window=__instance.Pointer; c.Episode=e;
                c.Options.Clear(); c.Question=null; c.Answered=c.Presented=false; c.collecting=true;
            } catch {c.Failed=true;}
        }
        static void Rendered(EventX __instance,EventData answer,string __result) {
            var c=current;
            if(c==null || c.Failed || !c.collecting)return;
            try {
                if(__instance.Pointer!=c.Episode.Pointer || c.Options.Count>=12) {c.Failed=true;return;}
                if(answer==null) {
                    if(c.Question!=null)c.Failed=true;
                    c.Question=__result;
                } else c.Options.Add((answer,__result));
            } catch {c.Failed=true;}
        }
        static void Entered(CampaignEventUI __instance,EventX e) {
            var c=current;
            if(c==null || c.Failed)return;
            try {
                if(!c.collecting || c.Window!=__instance.Pointer || e.Pointer!=c.Episode.Pointer)c.Failed=true;
                c.collecting=false;c.Presented=true;
            } catch {c.Failed=true;}
        }
        static void Settled(CampaignController __instance,EventX ev,EventData answer) {
            var c=current;
            if(c==null || c.Failed || c.expected==IntPtr.Zero)return;
            try {
                if(ev?.Pointer!=c.source || answer?.Pointer!=c.expected || ev.active ||
                    ev.gotAnswer?.Pointer!=c.expected ||
                    __instance.Pointer!=CampaignController.Instance.Pointer || ++c.deliveries!=1)c.Failed=true;
                else c.Answered=true;
            } catch { c.Failed=true; }
        }
        // Ui.RefreshEvents skips inactive entries. In particular a notice for
        // another government can remain in the German list after it was shown.
        internal bool Pending(Player user) {
            Require(!Failed && !collecting && user?.events!=null,"unknown event state");
            if(Presented && !Answered)return true;
            for(int i=0;i<user.events.Count;i++) {
                var e=user.events[i];
                Require(e!=null,"missing queued event");
                if(e.active)return true;
            }
            return false;
        }
        static ModeChoice.Term From(EventData d,string[] expectedParameters=null) {
            Require(d!=null && d.enabled && d.name!=null && d.text!=null,"disabled event record");
            Require(G.GameData.events.ContainsKey(d.name),"unknown event name");
            Require(G.GameData.events[d.name].Pointer==d.Pointer,"different event instance");
            if(expectedParameters!=null) {
                Require(d.param!=null && d.param.Split(',').Select(s=>s.Trim()).SequenceEqual(expectedParameters)
                    && d.paramx!=null && d.paramx.Count==expectedParameters.Length &&
                    expectedParameters.All(key=>d.paramx.ContainsKey(key)),"unexpected mandatory parameters");
            } else if(string.IsNullOrEmpty(d.param))Require(d.paramx==null || d.paramx.Count==0,"parameter drift");
            else Require(d.paramx!=null && d.paramx.Count==1 && d.paramx.ContainsKey(d.param),
                         "unknown parameters");
            Require(current!=null && current.language!=null,"missing locale");
            string key=current.language.Resolve(d.name,d.text);
            return new ModeChoice.Term(d.name,d.type,d.param,key,d.chance,d.money,d.budget,d.wealth,
                       d.relation,d.reputation,d.respect,d.affectAllEnemies,d.affectAllFriends,d.transferMoney,
                       d.transferWealth,d.transferBudget,d.transferToFriend);
        }
        internal sealed class Response {
            internal ModeChoice Policy;
            internal Player Actor;
            internal int Presentation;
            internal IntPtr Event, Button;
            internal string Rule, Code;
            internal bool Decision=>Policy!=null;
            internal string Name=>Decision?Policy.Name:Code+"_a";
            internal int Index=>Decision?Policy.Index:0;
            internal string Identity=>Name+"|"+Actor.data.name;
            internal static int Money(Player person) {
                Require(float.IsFinite(person.cash),"nonfinite prompt balance");
                return BitConverter.SingleToInt32Bits(person.cash);
            }
        }
        static Response Required(EventX e,ModeChoice.Term a) {
            var actor=e.player;
            var code=e.data.name;
            bool grant=code=="83";
            Require((grant || code=="84") && e.showEventToMainPlayer && actor!=null && actor.isMajor &&
                actor.isAi && !actor.isDisabled && !actor.isMain && float.IsFinite(actor.cash) &&
                new[]{"austria","britain","china","france","italy","japan","russia","spain","usa"}
                    .Contains(actor.data?.name),"unrecognized mandatory notification");
            Terms(e.data,a,grant);
            // An already issued notice may outlive the shortfall that triggered it.
            string rule=!grant?"ai-replacement":actor.cash<0?"ai-relief":"ai-relief-nonnegative";
            return new Response {Actor=actor,Code=code,Rule=rule};
        }
        static void Terms(EventData data,ModeChoice.Term a,bool grant) {
            string code=grant?"83":"84";
            var q=From(data,grant ? new[]{"low_money_ai","message_for_player"} :
                new[]{"low_reputation_ai","replace_ai","message_for_player"});
            Require(q.Name==code && q.Type=="event","mandatory question name");
            Require(q.Text=="$event_text_"+code,"mandatory question key");
            Require(q.Chance==1,"mandatory chance");
            Require(q.Flags==0,"mandatory question flags");
            Require(q.Money==0 && q.Budget==0 && q.Wealth==0 && q.Relation==0 && q.Reputation==0 && q.Respect==0,
                "mandatory numeric terms");
            Require(a.Name==code+"_a" && a.Type=="answer" && a.Text=="$event_text_"+a.Name && a.Chance==1 &&
                a.Flags==0 && a.Relation==0 && (grant ?
                a.Param=="low_money_ai" && a.Money==1000 && a.Budget==1.25f && a.Wealth==-2.5f &&
                a.Reputation==-25 && a.Respect==1 :
                a.Param=="low_reputation_ai" && a.Money==0 && a.Budget==0 && a.Wealth==0 &&
                a.Reputation==0 && a.Respect==0),"mandatory answer terms");
        }
        internal void CheckCatalog(string install) {
            Require(language==null && current==this,"existing locale");
            language=ModeLanguage.Read(install);
            var data=G.GameData.events;
            foreach(var key in ModeChoice.Codes.Concat(new[]{"83","84"})) {
                Require(data.ContainsKey(key),"missing menu event");
                var q=data[key];
                var a=q.answers;
                Require(a!=null && a.Count>0 && a.Count<=3,"menu events");
                language.Bind(q.name,q.text);
                for(int i=0;i<a.Count;i++)language.Bind(a[i].name,a[i].text);
                if(key=="83" || key=="84") {
                    Require(a.Count==1,"mandatory menu list");
                    Terms(q,From(a[0]),key=="83");
                } else {
                    var rows=new ModeChoice.Term[a.Count];
                    for(int i=0;i<a.Count;i++)rows[i]=From(a[i]);
                    ModeChoice.Decide(true,true,true,From(q),rows);
                }
            }
        }
        internal Response Evaluate(Player user,CampaignEventUI window,List<CampaignEvent_Answer> visible) {
            var e=Episode;
            Require(!Failed && Presented && !Answered && !collecting && Serial>0,"event presentation");
            Require(window.IsActive && window.Pointer==Window && e!=null && e.active &&
                !e.isTest && e.gotAnswer==null,"inactive event");
            Require(user.isMain && !user.isAi && !user.isDisabled && user.data?.name=="germany" &&
                !user.IsAtWar() && e.player!=null,"event owner");
            bool isForeign=e.player.Pointer!=user.Pointer;
            Require(!string.IsNullOrWhiteSpace(Question) && window.EventText.text.Contains(Question),
                    "question mismatch");
            int owned=0;
            for(int i=0;i<user.events.Count;i++)if(user.events[i]?.Pointer==e.Pointer)owned++;
            var inputs=e.data.answers;
            Require(owned==1,"event queue");
            Require(inputs!=null && inputs.Count==Options.Count && inputs.Count==visible.Count &&
                (isForeign ? inputs.Count==1 : inputs.Count==2 || inputs.Count==3),"unexpected candidate list");
            var terms=new ModeChoice.Term[inputs.Count];
            var buttons=new HashSet<IntPtr>();
            for(int i=0;i<inputs.Count;i++) {
                var item=Options[i];
                var line=visible[i].AnswerText.text;
                Require(item.data.Pointer==inputs[i].Pointer,"rendered answer order");
                Require(!string.IsNullOrWhiteSpace(item.text) && line!=null && line.Contains(item.text),"answer label");
                Require(buttons.Add(visible[i].Btn.Pointer),"reused answer button");
                for(int j=0;j<inputs.Count;j++)
                    if(i!=j)Require(Options[j].text!=item.text,"ambiguous answer");
                terms[i]=From(inputs[i]);
            }
            var response=isForeign?Required(e,terms[0]):new Response {Actor=user,Rule="prudent",
                Policy=ModeChoice.Decide(true,user.data.name=="germany",!user.IsAtWar(),From(e.data),terms)};
            response.Presentation=Serial;
            response.Event=e.Pointer;
            response.Button=visible[response.Index].Btn.Pointer;
            return response;
        }
        internal void Deliver(Response choice,CampaignEvent_Answer button) {
            Require(!Failed && !Answered && !collecting && Presented && expected==IntPtr.Zero &&
                choice.Presentation==Serial && choice.Event==Episode.Pointer &&
                choice.Button==button.Btn.Pointer && Episode.active && Episode.gotAnswer==null &&
                choice.Actor.Pointer==Episode.player.Pointer &&
                Options[choice.Index].data.name==choice.Name,"stale response");
            expected=Options[choice.Index].data.Pointer;
            source=Episode.Pointer;deliveries=0;
            try {
                button.Btn.onClick.Invoke();
                // The normal callback can synchronously enter the next question
                // through Ui.RefreshCampaignUI. Answered then belongs to that
                // presentation, while deliveries remains bound to this click.
                Require(!Failed && deliveries==1,"unconfirmed response");
                Require(!collecting && Presented && (Serial==choice.Presentation ?
                    Answered && Episode.Pointer==source :
                    Serial==choice.Presentation+1 && !Answered && Episode.Pointer!=source &&
                    Episode.active && Episode.gotAnswer==null),"ambiguous next presentation");
            } finally { expected=source=IntPtr.Zero; }
        }
        internal object Describe(Player user,CampaignEventUI window) {
            var e=Episode;
            var data=e?.data;
            return new {Serial,Failed,Presented,Answered,matched=window.Pointer==Window,
                name=data?.name, questionText=Question?.Length,questionMatch=Question!=null &&
                    window.EventText.text.Contains(Question),owner=e?.player?.Pointer==user.Pointer,
                active=e?.active,test=e?.isTest,human=e?.showEventToMainPlayer,
                hasAnswer=e?.gotAnswer!=null,answers=data?.answers?.Count,
                observed=Options.Select(o=>new {name=o.data.name,length=o.text?.Length}).ToArray(),
                terms=data==null?null:Shape(data),candidates=Options.Select(o=>Shape(o.data)).ToArray()};
        }
        // Pilot only. Inspect representation, never publish event text or results.
        static object Shape(EventData data) {
            var entry=data.paramx;
            return new {data.name,data.enabled,data.type,data.param,data.chance,data.money,data.budget,
                data.wealth,data.relation,data.reputation,data.respect,data.affectAllEnemies,data.affectAllFriends,
                data.transferMoney,data.transferWealth,data.transferBudget,data.transferToFriend,
                key=data.text=="$event_text_"+data.name,localized=data.text?.StartsWith("$"),
                textLength=data.text?.Length,parameters=entry?.Count};
        }
        internal object Sample() {
            var data=G.GameData.events;
            var rows=new List<object>();
            foreach(var key in new[]{"1","3","9","19","28","45","46","68","73","81","83","84","96","97","100"}) {
                if(!data.ContainsKey(key))continue;
                var e=data[key];
                var answers=new List<object>();
                if(e.answers!=null)
                    for(int i=0;i<e.answers.Count && i<12;i++)answers.Add(Shape(e.answers[i]));
                rows.Add(new {question=Shape(e),answers});
            }
            return new {schema=1,total=data.Count,rows};
        }
    }
}
