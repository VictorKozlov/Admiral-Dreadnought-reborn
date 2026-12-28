// These minimal doubles exist only in the standalone test executable.
// They exercise production callback code, not Unity, IL2CPP or patch attachment.
using System;
using System.Collections.Generic;
using Il2Cpp;
using UnityEngine;
using Signal=AdmiralLab.ManualStart.Signal;
using Window=AdmiralLab.ManualStart.Window;

namespace UnityEngine { internal static class Time { public static int frameCount; } }
namespace HarmonyLib {
    internal class HarmonyMethod {
        public HarmonyMethod(System.Reflection.MethodInfo method) { throw new NotSupportedException(); }
    }
    internal class Harmony {
        public void Patch(object method,object prefix,object postfix) { throw new NotSupportedException(); }
    }
}
namespace Il2CppSystem {
    internal class Action { }
    internal class Action<T> { }
    internal class Action<T,U> { }
    internal class Nullable<T> { }
}
namespace Il2Cpp {
    internal class Obj { public IntPtr Pointer; }
    internal class BasePopupWindow : Obj {
        public static List<BasePopupWindow> AllActivePopup=new List<BasePopupWindow>();
    }
    internal class MessageBoxUI : BasePopupWindow {
        public class MessageBoxQueue {
            public bool Backround=true,canBeClosed=true,SkipUiRefresh=false,showShipToolTip=false;
            public string Ok="Close",Cancel=null;
            public object OnConfirm=null,OnCancel=null,OnShow=null,OnSliderValueChanged=null,ship=null;
        }
        public static Queue<MessageBoxQueue> Messages=new Queue<MessageBoxQueue>();
        public static bool IsAnyActive() => AllActivePopup.Exists(w=>w is MessageBoxUI);
    }
    internal class Ui : Obj { public BasePopupWindow NextTurnWindow; }
    internal static class G { public static Ui ui; }
    internal class GameManager : Obj {
        public static GameManager Instance=new GameManager { Pointer=new IntPtr(6) };
        public bool savePending;
    }
    internal class CampaignController : Obj {
        public static CampaignController Instance;
        public class Date { public int turn=1; }
        public Date CurrentDate=new Date();
        public string turnInfo="[NextTurn]: Date: 01/01/1940\nTotal: 120ms";
        public float totalTurnTime=120;
    }
}
namespace AdmiralLab {
    internal static partial class ProbeHooks {
        internal static FrameLedger Data;
        internal static ManualStart Gate;
        internal static bool TurnEnded;
        static bool Live() => Data.Active && !TurnEnded && Gate.Started && Data.OnOwner();
        public static bool Replay(string fault) {
            Time.frameCount=42;
            var cc=CampaignController.Instance=new CampaignController { Pointer=new IntPtr(1) };
            var progress=new BasePopupWindow { Pointer=new IntPtr(2) };
            var box=new MessageBoxUI { Pointer=new IntPtr(3) };
            var another=new MessageBoxUI { Pointer=new IntPtr(4) };
            var iter=new IntPtr(5);
            G.ui=new Ui { Pointer=new IntPtr(7),NextTurnWindow=progress };
            var gm=GameManager.Instance;
            gm.savePending=false;
            var active=BasePopupWindow.AllActivePopup;
            active.Clear();
            active.Add(progress);
            var queue=MessageBoxUI.Messages;
            queue.Clear();
            var payload=new MessageBoxUI.MessageBoxQueue();
            TurnEnded=false;
            Gate=new ManualStart(false,cc.Pointer);
            Gate.Observe(Signal.Request,-1,Window.None,true);
            Gate.Observe(Signal.Popup,-1,Window.Progress,true);
            Gate.Observe(Signal.Returned,2,Window.Progress,true);
            Gate.Observe(Signal.Poll,0,Window.Progress,true,sourceVerified:true);
            Gate.Observe(Signal.Dispatch,-1,Window.Progress,true);
            Gate.AcceptStep(cc.Pointer,iter,0);
            Gate.Observe(Signal.First,-1,Window.Progress,true);
            if (fault=="zeroProgress") progress.Pointer=IntPtr.Zero;
            ArmNotice(cc,G.ui.Pointer);
            if (fault=="alias") box.Pointer=progress.Pointer;
            if (fault=="changedBeforeOil") {
                progress=new BasePopupWindow { Pointer=new IntPtr(9) };
                active[0]=G.ui.NextTurnWindow=progress;
            }
            Data=new FrameLedger(32,()=>Time.frameCount);
            Data.Begin();
            int id=Data.Enter("Turn",0);
            EnterRoot(id,0);
            EndRoot(id,cc,true,24);
            Data.Leave(id,1,24);
            Time.frameCount++;
            Gate.AcceptStep(cc.Pointer,iter,24);
            id=Data.Enter("Turn",24);
            EnterRoot(id,24);
            if (fault=="preexisting") active.Add(another);
            if (fault=="waiting") queue.Enqueue(payload);
            if (fault=="early") NoticePopup(another);
            BeforeOil(cc);
            if (fault=="owner") CampaignController.Instance=new CampaignController { Pointer=new IntPtr(8) };
            PostMessage();
            if (fault=="cancel") payload.Cancel="Back";
            if (fault=="decision") payload.OnConfirm=new object();
            if (fault=="slider") payload.OnSliderValueChanged=new object();
            if (fault=="onShow") payload.OnShow=new object();
            if (fault=="onCancel") payload.OnCancel=new object();
            if (fault=="unclear") payload.Ok=null;
            if (fault=="locked") payload.canBeClosed=false;
            BeginMessage(payload);
            SetMessage(box,fault=="bound"?new Il2CppSystem.Action():null,null,null,null);
            NoticePopup(fault=="substitute" ? another:box);
            active.Add(box);
            if (fault=="twice") NoticePopup(another);
            if (fault=="frame") Time.frameCount++;
            if (fault=="hidden") active.Remove(box);
            MessageShown(fault=="other"?another:box);
            PostedMessage();
            if (fault=="answer") UnexpectedResponse();
            if (fault=="stacked") queue.Enqueue(payload);
            AfterOil(cc);
            BeforeNewTurn(cc);
            var alternateUi=new Ui { Pointer=new IntPtr(10),NextTurnWindow=progress };
            if (fault=="earlyHide") NoticeHide(progress);
            if (fault!="noUi") BeforeUi(fault=="wrongUi" ? alternateUi : G.ui);
            if (fault=="gone") active.Remove(progress);
            if (fault!="noHide") NoticeHide(fault=="wrongHide" ? box : progress);
            if (fault=="recursive") NoticeHide(progress);
            if (fault!="deferred") active.Remove(progress);
            if (fault=="substituted") G.ui.NextTurnWindow=new BasePopupWindow { Pointer=new IntPtr(11) };
            if (fault!="noHideReturn") NoticeHidden(fault=="wrongReturn" ? box : progress);
            if (fault=="deferred") active.Remove(progress);
            if (fault=="secondResponse") UnexpectedResponse();
            if (fault=="uiFrame") Time.frameCount++;
            if (fault=="uiQueue") queue.Enqueue(payload);
            if (fault!="noUiDone") AfterUi(fault=="changedUi" ? alternateUi : G.ui);
            if (fault=="uiQueue") queue.Clear();
            AfterNewTurn(cc);
            if (fault=="beforeSave") active.Add(progress);
            BeforeNoticeSave(gm,fault!="notForced",fault=="ignore",out int save);
            if (fault=="beforeSave") active.Remove(progress);
            if (fault=="delayed") gm.savePending=true;
            AfterNoticeSave(gm,save);
            if (fault=="doubleSave") BeforeNoticeSave(gm,true,false,out _);
            if (fault=="reappear") active.Add(progress);
            if (fault!="noRepeat") NoticeHide(fault=="close"?box:progress);
            if (fault=="reappear") active.Remove(progress);
            if (fault=="extraRepeat") NoticeHide(progress);
            if (fault=="lost") active.Remove(box);
            if (fault!="noRepeatReturn") NoticeHidden(fault=="changedAgain"?box:progress);
            if (fault=="lost") active.Add(box);
            if (fault=="third") NoticeHide(progress);
            if (fault=="timer") cc.totalTurnTime++;
            if (fault=="date") cc.CurrentDate.turn=2;
            EndRoot(id,cc,fault=="yield",fault=="continuation"?25:-1);
            Data.Leave(id,0,-1,120);
            TurnEnded=true;
            if (fault=="later") UnexpectedResponse();
            if (fault=="report") cc.turnInfo+="\n";
            if (fault=="replaced") { active.Clear(); active.Add(another); }
            if (fault=="lateProgress") G.ui.NextTurnWindow=new BasePopupWindow { Pointer=new IntPtr(12) };
            if (fault=="lateQueue") queue.Enqueue(payload);
            return CheckNotice(cc);
        }
    }
}
