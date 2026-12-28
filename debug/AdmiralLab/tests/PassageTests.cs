// Standalone doubles. These names are never compiled into the game-side library.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Collections.Generic;
using AdmiralLab;
using Il2Cpp;

namespace MelonLoader {
    public class MelonInfoAttribute : Attribute { public MelonInfoAttribute(Type t,string n,string v,string a){} }
    public class MelonGameAttribute : Attribute { public MelonGameAttribute(string d,string n){} }
    public class MelonMod {
        public virtual void OnInitializeMelon() {}
        public virtual void OnDeinitializeMelon() {}
        public virtual void OnUpdate() {}
        public Logger LoggerInstance => new Logger();
        public HarmonyLib.Harmony HarmonyInstance => new HarmonyLib.Harmony();
    }
    public class Logger { public void Msg(string x){} public void Error(string x){} }
    public static class MelonLogger { public static void Warning(string x){} }
}
namespace UnityEngine {
    public struct Vector3 {}
    public static class Application { public static string persistentDataPath="", productName=""; }
}
namespace HarmonyLib {
    public class HarmonyMethod { public HarmonyMethod(MethodInfo m){} }
    public class Harmony {
        public void Patch(MethodInfo target, HarmonyMethod prefix) { throw new Exception("Never patch in tests"); }
    }
}
namespace Il2Cpp {
    public class Ui {
        public Ui GetPlayer()=>this;
        public string data="test";
        public void ReportCanalOpened(string message, UnityEngine.Vector3 v){}
        public void ShowDecision(string message, UnityEngine.Vector3 v){}
    }
    public class GameManager {
        public static readonly GameManager Instance=new GameManager();
        public static bool IsCampaign=true;
        public int currentCampaignSlotIndex=2;
    }
    public class CampaignController {
        public static readonly CampaignController Instance=new CampaignController();
        public int StartYear=1940, turn=1;
        public CampaignController CurrentDate=>this;
        public List<string> OpenedCanals=new List<string>();
    }
    public class MapCanals {
        public static readonly MapCanals Instance=new MapCanals();
        public MapCanals[] Canals=Array.Empty<MapCanals>();
        public string Id="test";
        public int AvailableFrom=1890;
        public bool IsAvailable=true;
        public Dictionary<string,bool> PassAllowed=new Dictionary<string,bool>();
    }
}
public static class PassageTests
{
    static int assertions;
    static void Check(bool ok, string key) {
        if (!ok) throw new Exception("Failed "+key);
        assertions++;
    }
    static void Reject(Action action, string key) {
        try { action(); } catch (InvalidDataException) { assertions++; return; }
        throw new Exception("Expected rejection "+key);
    }
    static void Set(string key, object value) =>
        typeof(PassageTrial).GetField(key, BindingFlags.Static | BindingFlags.NonPublic).SetValue(null,value);

    static void Main() {
        var hash=PassagePolicy.Label("input");
        var lines=new[]{hash}.Concat(Enumerable.Range(1,9).Select(i=>PassagePolicy.Label("route"+i))).ToArray();
        var allow=PassagePolicy.AllowList(lines,hash,1940);
        const Trial skip=Trial.SkipOpening;
        Check(!PassagePolicy.Matches("wrong",null,null,null),"unsupported build");
        Check(!PassagePolicy.PrivateLocation(@"D:\live",@"C:\slot",@"C:\home"),"live paths");
        Check(PassagePolicy.Parse("skip-opening\r\n")==skip,"opt-in");
        Check(PassagePolicy.Parse("observe")==Trial.Observe,"observe");
        foreach (var value in new[]{null,"","yes"," skip-opening","skip-opening\nfoo","SKIP-OPENING"})
            Check(PassagePolicy.Parse(value)==Trial.Disabled,"unknown switch");
        Check(PassagePolicy.Notice(typeof(Ui),typeof(UnityEngine.Vector3))==null,"unexpected assembly");
        Reject(()=>PassagePolicy.AllowList(lines,PassagePolicy.Label("changed"),1940),"wrong start");
        Reject(()=>PassagePolicy.AllowList(Array.Empty<string>(),hash,1940),"empty");
        Reject(()=>PassagePolicy.AllowList(lines.Take(9).ToArray(),hash,1940),"short list");
        Reject(()=>PassagePolicy.AllowList(lines.Take(9).Append(lines[3]).ToArray(),hash,1940),"duplicate");
        Reject(()=>PassagePolicy.AllowList(lines.Take(9).Append("unknown").ToArray(),hash,1940),"unknown");
        Check(PassagePolicy.AllowList(lines.Take(8).ToArray(),hash,1890).Count==7,"other size");
        Check(PassagePolicy.MaySkip(skip,true,1,1890,1,7,true) &&
              !PassagePolicy.MaySkip(skip,true,1,1890,1,8,true),"1890 bound");
        Check(PassagePolicy.MaySkip(skip,true,2,1940,1,9,true) &&
              !PassagePolicy.MaySkip(skip,true,2,1940,1,10,true),"1940 bound");
        Check(!PassagePolicy.MaySkip(skip,false,2,1940,1,1,true),"outside campaign");
        Check(!PassagePolicy.MaySkip(skip,true,1,1940,1,1,true),"wrong slot");
        Check(!PassagePolicy.MaySkip(skip,true,2,1940,2,1,true),"next month");
        Check(!PassagePolicy.MaySkip(skip,true,2,1940,1,1,false),"empty label");
        Check(!PassagePolicy.MaySkip(Trial.Observe,true,2,1940,1,1,true),"passive");
        var ui=new Ui();
        Check(PassageTrial.BeforeNotice(ui,"route1"),"off by default");
        var journal=new StreamWriter(new MemoryStream());
        Set("journal",journal);
        Set("mode",skip);
        Set("expectedYear",1940);
        Set("eligible",allow);
        Check(PassageTrial.BeforeNotice(ui,"decision"),"unknown label");
        Check(!PassageTrial.BeforeNotice(ui,"route1"),"exact message");
        Check(PassageTrial.BeforeNotice(ui,"route1"),"only once");
        Set("expectedYear",1890);
        Check(PassageTrial.BeforeNotice(ui,"route2"),"expected year mismatch");
        Set("expectedYear",1940);
        journal.Dispose();
        Check(PassageTrial.BeforeNotice(ui,"route3"),"write failure");
        Set("journal",new StreamWriter(new MemoryStream()));
        Check(PassageTrial.BeforeNotice(ui,"route4"),"switch disabled after failure");
        Console.WriteLine(assertions+" isolated policy and prefix checks passed");
    }
}
