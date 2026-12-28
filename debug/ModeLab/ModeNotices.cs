using System;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using Il2Cpp;
using static AdmiralLab.ModePlan;

namespace AdmiralLab
{
    // Only identify the presentation being displayed. The observer never cancels,
    // replaces, edits or invokes a callback. A user-facing button does the work.
    internal sealed class ModeNotices
    {
        internal static ModeNotices Current;
        internal int Serial;
        internal IntPtr Pointer;
        internal string Title, Body, Ok;
        internal string Callback, CancelName;
        string no;
        Il2CppSystem.Object issuer, cancelOwner;
        internal bool Owner;
        internal int Report=-1;
        internal bool Simple;
        readonly System.Collections.Generic.HashSet<string> passages=new System.Collections.Generic.HashSet<string>();
        internal bool Alternative, Action, CancelAction, Show, Slider, Ship, Failed, Consumed;
        internal void Attach(HarmonyLib.Harmony h) {
            Require(Current==null && h!=null,"notice owner");
            var method=typeof(MessageBoxUI).GetMethod("Set",
                BindingFlags.Instance|BindingFlags.Public|BindingFlags.DeclaredOnly);
            Require(method!=null && method.ReturnType==typeof(void) && method.GetParameters().Length==16 &&
                string.Join(",",method.GetParameters().Select(p=>p.Name))==
                "header,text,image,backround,scrollData,ok,cancel,onConfirm,onCancel,onShow,onSliderValueChanged,canBeClosed,skipUiRefresh,showShipToolTip,ship,widthOffset" &&
                (HarmonyLib.Harmony.GetPatchInfo(method)?.Owners.Count??0)==0,"wrong notice setter");
            Current=this;
            h.Patch(method,postfix:new HarmonyMethod(typeof(ModeNotices),nameof(Seen)));
            Require(HarmonyLib.Harmony.GetPatchInfo(method).Postfixes.Count(p=>p.owner==h.Id)==1,"notice observer");
            var canal=PassagePolicy.Notice(typeof(Ui),typeof(UnityEngine.Vector3));
            Require(canal!=null && (HarmonyLib.Harmony.GetPatchInfo(canal)?.Owners.Count??0)==0,"canal target");
            h.Patch(canal,postfix:new HarmonyMethod(typeof(ModeNotices),nameof(Passage)));
            Require(HarmonyLib.Harmony.GetPatchInfo(canal).Postfixes.Count(p=>p.owner==h.Id)==1,"canal observer");
        }
        static void Passage(Ui __instance,string message) {
            var c=Current;
            if(c==null || c.Failed)return;
            try {
                if(__instance.Pointer!=G.ui.Pointer || c.passages.Count>=32 || string.IsNullOrWhiteSpace(message))
                    c.Failed=true;
                else c.passages.Add(message);
            } catch {c.Failed=true;}
        }
        static int ReportType(Il2CppSystem.Object target,string callback) {
            if(target==null || callback==null)return -1;
            Ui owner=null;
            Ui.Message message=null;
            switch(callback) {
                case "<RefreshReports>b__6": {
                    var o=target.TryCast<Ui.__c__DisplayClass719_0>();
                    if(o!=null){owner=o.__4__this;message=o.message;}break;
                }
                case "<RefreshReports>b__7": {
                    var o=target.TryCast<Ui.__c__DisplayClass719_1>();
                    if(o!=null){owner=o.__4__this;message=o.message;}break;
                }
                case "<RefreshReports>b__8": {
                    var o=target.TryCast<Ui.__c__DisplayClass719_2>();
                    if(o!=null){owner=o.__4__this;message=o.message;}break;
                }
                case "<RefreshReports>b__9": {
                    var o=target.TryCast<Ui.__c__DisplayClass719_3>();
                    if(o!=null){owner=o.__4__this;message=o.message;}break;
                }
                case "<RefreshReports>b__10": {
                    var o=target.TryCast<Ui.__c__DisplayClass719_4>();
                    if(o!=null){owner=o.__4__this;message=o.message;}break;
                }
                case "<RefreshReports>b__11": {
                    var o=target.TryCast<Ui.__c__DisplayClass719_5>();
                    if(o!=null){owner=o.__4__this;message=o.message;}break;
                }
                default:return -1;
            }
            if(owner==null || owner.Pointer!=G.ui.Pointer || message==null || owner.reportMessages==null)return -1;
            for(int i=0;i<owner.reportMessages.Count;i++) {
                if(owner.reportMessages[i]?.Pointer==message.Pointer)return (int)message.type;
            }
            return -1;
        }
        static void Seen(MessageBoxUI __instance,string header,string text,string scrollData,string ok,string cancel,
            Il2CppSystem.Action onConfirm,Il2CppSystem.Action onCancel,
            Il2CppSystem.Action<MessageBoxUI> onShow,Il2CppSystem.Action<MessageBoxUI,float> onSliderValueChanged,
            bool showShipToolTip,Ship ship) {
            var c=Current;
            if(c==null || c.Failed)return;
            try {
                c.Pointer=__instance.Pointer; c.Serial=checked(c.Serial+1); c.Consumed=false;
                c.Title=header; c.Body=string.IsNullOrEmpty(scrollData)?text:scrollData; c.Ok=ok;
                c.Alternative=!string.IsNullOrEmpty(cancel);c.Action=onConfirm!=null;
                c.Owner=onConfirm?.Target!=null && onConfirm.Target.Pointer==G.ui.Pointer;
                c.Callback=c.Action ? (onConfirm.Method?.Name??"unknown") : null;
                c.CancelName=onCancel?.Method?.Name;
                c.no=cancel;
                c.issuer=onConfirm?.Target;
                c.cancelOwner=onCancel?.Target;
                c.Report=ReportType(onConfirm?.Target,c.Callback);
                c.Simple=false;
                if(c.Callback=="<PopupUI>b__17" || c.Callback=="<PopupUI>b__19") {
                    var group=onConfirm.Target?.TryCast<Ui.__c__DisplayClass429_1>();
                    string paired=c.Callback=="<PopupUI>b__17" ? "<PopupUI>b__18" : "<PopupUI>b__20";
                    if(group!=null && group.__4__this?.Pointer==G.ui.Pointer &&
                        onCancel?.Method?.Name==paired && onCancel.Target?.Pointer==group.Pointer) {
                        var msg=group.msg;
                        c.Simple=msg.OnConfirm==null && msg.OnCancel==null && msg.Header==header &&
                            msg.Data==c.Body && string.IsNullOrEmpty(msg.Cancel);
                    }
                }
                c.CancelAction=onCancel!=null;c.Show=onShow!=null;c.Slider=onSliderValueChanged!=null;
                c.Ship=ship!=null || showShipToolTip;
            } catch { c.Failed=true; }
        }
        bool Bound() {
            var p=G.ui.GetPlayer();
            if(p==null || !p.isMain || p.isAi || !p.isMajor || p.isDisabled || p.data?.name!="germany" ||
               issuer==null || Owner || p.IsAtWar())return false;
            if(Callback=="<PopupUI>b__14") {
                var o=issuer.TryCast<Ui.__c__DisplayClass429_0>();
                var t=o?.trade;
                return t!=null && t.MajorPlayer==p.data.name && !string.IsNullOrWhiteSpace(t.MinorPlayer) &&
                    t.MinorPlayer!=t.MajorPlayer && t.OnConfirm!=null && t.Amount>0 && t.Amount<=100 &&
                    o.design!=null && o.design.id.ToString()==t.DesignId.ToString() && float.IsFinite(o.profit);
            }
            if(Callback=="<PopupUI>b__21") {
                var target=issuer.TryCast<Ui.__c__DisplayClass429_2>()?.conquest;
                return target!=null && target.MajorPlayer?.Pointer==p.Pointer &&
                    target.MinorPlayer!=null && target.MinorPlayer.Pointer!=p.Pointer &&
                    target.ConquestProvince!=null && target.OnConfirm!=null;
            }
            return false;
        }
        internal string Decline(int month,IntPtr pointer,string title,string body,string yes,string negative,
                                bool alternative,bool slider) {
            if(Failed || Consumed || Serial<=0 || pointer!=Pointer || pointer==IntPtr.Zero ||
               Title!=title || Body!=body || Ok!=yes || no!=negative || !Action || !CancelAction ||
               !Alternative || Report!=-1 || Simple)return null;
            return Offer(month,title,body,yes,negative,Callback,CancelName,Bound(),
                cancelOwner!=null && cancelOwner.Pointer==G.ui.Pointer,alternative,slider || Slider || Ship || Show);
        }
        internal object Describe(string negative) => new {Serial,Title,Ok,Alternative,Action,CancelAction,Show,Slider,Ship,
            Failed,Consumed,Callback,Owner,Report,passage=Body!=null && passages.Contains(Body),cancelLabel=no,
            visibleLabel=negative,CancelName,currentCancel=cancelOwner!=null && cancelOwner.Pointer==G.ui.Pointer,
            boundOffer=(Callback=="<PopupUI>b__14" || Callback=="<PopupUI>b__21") && Bound(),Simple};
        internal string Recognized(int month,IntPtr pointer,string title,string body,string label,
                                   bool alternative,bool slider) {
            if(Failed || Consumed || Serial<=0 || pointer!=Pointer || pointer==IntPtr.Zero ||
                Title!=title || Body!=body || (!string.IsNullOrEmpty(Ok) && Ok!=label) ||
                Alternative || (CancelAction && !Simple) || Show || Slider || Ship)return null;
            return Passive(month,title,body,label,alternative,slider,Callback,Owner,passages.Contains(body),Report,Simple);
        }
    }
}
