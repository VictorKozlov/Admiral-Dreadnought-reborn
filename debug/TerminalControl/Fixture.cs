// Synthetic signatures for the offline observer contract. None of the target
// methods is executable. Only the original observer callbacks will be invoked.
#if !OFFLINE_TERMINAL
#error Fixture belongs only to the offline terminal test
#endif
using System;
using System.Collections.Generic;

namespace UnityEngine {
    public sealed class Sprite { }
    public static class Time { public static int frameCount; }
}
namespace Il2CppSystem {
    public class Action { }
    public class Action<T> { }
    public class Action<T,U> { }
    public class Random { }
    namespace Collections {
        public interface IEnumerator { }
        namespace Generic { public class List<T> { } }
    }
}
namespace Il2Cpp {
    public class Obj { public IntPtr Pointer; }
    public class BasePopupWindow : Obj {
        public static List<BasePopupWindow> AllActivePopup=new List<BasePopupWindow>();
        public void Show() => throw new NotSupportedException();
        public void Hide() => throw new NotSupportedException();
    }
    public sealed class MessageBoxUI : BasePopupWindow {
        public sealed class MessageBoxQueue {
            public bool Backround=true, canBeClosed=true, SkipUiRefresh, showShipToolTip;
            public string Ok="Close", Cancel;
            public object OnConfirm, OnCancel, OnShow, OnSliderValueChanged, ship;
        }
        public static Queue<MessageBoxQueue> Messages=new Queue<MessageBoxQueue>();
        public static bool IsAnyActive() {
            foreach (var candidate in AllActivePopup) if (candidate is MessageBoxUI) return true;
            return false;
        }
        public static void Show(string a,string b,UnityEngine.Sprite c,bool d,string e,string f,
            Il2CppSystem.Action g,Il2CppSystem.Action h,Il2CppSystem.Action<MessageBoxUI> i,
            Il2CppSystem.Action<MessageBoxUI,float> j,string k,bool l,bool m,bool n,Ship o)
            => throw new NotSupportedException();
        public static MessageBoxUI ShowMessage(MessageBoxQueue payload) => throw new NotSupportedException();
        public void Set(string a,string b,UnityEngine.Sprite c,bool d,string e,string f,string g,
            Il2CppSystem.Action h,Il2CppSystem.Action i,Il2CppSystem.Action<MessageBoxUI> j,
            Il2CppSystem.Action<MessageBoxUI,float> k,bool l,bool m,bool n,Ship o,float p)
            => throw new NotSupportedException();
        public void OnBeforeHide() => throw new NotSupportedException();
    }
    public sealed class Ui : Obj {
        public BasePopupWindow NextTurnWindow;
        public void NextTurn(bool continuation) => throw new NotSupportedException();
        public void OnNewTurn() => throw new NotSupportedException();
    }
    public static class G { public static Ui ui; }
    public sealed class GameManager : Obj {
        public static GameManager Instance;
        public bool savePending;
        public void SaveInternal(bool force,bool ignore) => throw new NotSupportedException();
    }
    public sealed class PlayerData { public string name="sample"; }
    public sealed class Player { public PlayerData data=new PlayerData(); }
    public sealed class PlayerController {
        public Ship CloneShipRaw(Ship a,bool b,bool c,bool d,string e,Player f) => throw new NotSupportedException();
        public void RefitShipsStart(Il2CppSystem.Collections.Generic.List<Ship> a,Ship b,bool c)
            => throw new NotSupportedException();
    }
    public class Cursor : Obj {
        public int __1__state;
        public Player player=new Player();
    }
    public sealed class CampaignController : Obj {
        public static CampaignController Instance;
        public sealed class Date { public int turn; }
        public Date CurrentDate=new Date();
        public string turnInfo;
        public float totalTurnTime;
        public Il2CppSystem.Collections.IEnumerator NextTurn(Il2CppSystem.Action a) => throw new NotSupportedException();
        public void OnNewTurn() => throw new NotSupportedException();
        public void CheckProvincesOnOil() => throw new NotSupportedException();
        public void AdvanceShips(Player p,bool a,bool b) => throw new NotSupportedException();
        public void BuildNewShips(Player p,float x) => throw new NotSupportedException();
        public void GetPredefinedDesign(Player p,bool x) => throw new NotSupportedException();
        public void UpdateAllShipsWeightCost(bool b) => throw new NotSupportedException();
        public void UpdatePlayerTech(Player p,bool b) => throw new NotSupportedException();
        public void RecalcMapCache() => throw new NotSupportedException();
        public sealed class _NextTurn_d__108 : Cursor {
            public CampaignController __4__this;
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _AiRefitShips_d__190 : Cursor {
            public bool force,forceSimple;
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _AiManageFleet_d__201 : Cursor {
            public bool prewarming;
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _GenerateRandomDesigns_d__202 : Cursor {
            public bool prewarming;
            public int _tries_5__4;
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _MoveVessels_d__203 : Cursor {
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _ProcessTaskForces_d__173 : Cursor {
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _PrepareNavmeshForPlayer_d__169 : Cursor {
            public PlayerData playerData=new PlayerData();
            public bool MoveNext() => throw new NotSupportedException();
        }
    }
    public sealed class Ship {
        public Player player=new Player();
        public void LoadUnloadModel(bool b) => throw new NotSupportedException();
        public void ReduceWeightByReducingCharacteristics(Il2CppSystem.Random a,float b,float c,float d,float e)
            => throw new NotSupportedException();
        public void AddedAdditionalTonnageUsage() => throw new NotSupportedException();
        public sealed class _CreateRandom_d__571 : Cursor {
            public int _i_5__5;
            public bool useSmallAmountTries;
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _GenerateRandomShip_d__573 : Cursor {
            public Ship __4__this=new Ship();
            public int _tryN_5__5=1,_triesTotal_5__4=3;
            public bool needWait,isSimpleRefit,useSmallAmountTries;
            public bool MoveNext() => throw new NotSupportedException();
        }
        public sealed class _AddRandomPartsNew_d__591 : Cursor {
            public Ship __4__this=new Ship();
            public bool needWait,isSimpleRefit;
            public bool MoveNext() => throw new NotSupportedException();
        }
    }
    public sealed class MissionGenerator {
        public sealed class _TryGenerateBattle_d__32 : Cursor {
            public bool MoveNext() => throw new NotSupportedException();
        }
    }
}
