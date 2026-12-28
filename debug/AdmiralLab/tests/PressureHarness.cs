// Offline doubles for the narrow IL2CPP fields used by RefitPressure.
// Neither the generated interop library nor the actual game is loaded.
using System;
namespace Il2CppSystem {
    public class Object {
        static int count=0;
        public static int FailAt,AliasAt,Clones;
        public IntPtr Pointer=new IntPtr(++count);
        public new Object MemberwiseClone() {
            int n=++Clones;
            if (n==FailAt) throw new InvalidOperationException("synthetic interruption");
            Object copy=(Object)base.MemberwiseClone();
            if (n!=AliasAt) copy.Pointer=new IntPtr(++count);
            return copy;
        }
        public T Cast<T>() where T:Object => (T)this;
    }
}
namespace Il2CppSystem.Collections.Generic {
    public sealed class List<T> : System.Collections.Generic.List<T> { }
}
namespace Il2Cpp {
    using Obj=Il2CppSystem.Object;
    public struct GameDate { public int turn; }
    public class PlayerData : Obj { public string name; public int Id; }
    public class Player : Obj {
        public bool isAi=true,isMajor=true,isMain,isDisabled;
        public PlayerData data=new PlayerData();
    }
    public class VesselEntity : Obj {
        public enum Status { Normal=1,Refit=10 }
        public Status status=Status.Normal;
        public Player player;
    }
    public class Ship : VesselEntity {
        public Guid id=Guid.NewGuid();
        public Ship design;
        public bool isRefitSimple=true,isRefitPaused;
        public float refitProgress;
        public class _GenerateRandomShip_d__573 : Obj {
            public int __1__state, _triesTotal_5__4=1, _tryN_5__5;
            public bool isSimpleRefit=true,useSmallAmountTries=true;
            public Ship __4__this;
        }
    }
    public class CampaignController : Obj {
        public static CampaignController Instance;
        public class Data : Obj {
            public Il2CppSystem.Collections.Generic.List<Player> PlayersMajor=
                new Il2CppSystem.Collections.Generic.List<Player>();
        }
        public Data CampaignData=new Data();
        public bool aiRefitShip;
        public int StartYear=1940;
        public GameDate CurrentDate;
        public class _NextTurn_d__108 : Obj {
            public int __1__state;
            public CampaignController __4__this;
            public Obj __2__current;
        }
        public class _AiRefitShips_d__190 : Obj {
            public int __1__state;
            public Obj __2__current;
            public CampaignController __4__this;
            public bool forceSimple=true,force;
            public Player player;
            public Ship _newRefitDesign_5__3;
        }
    }
}
