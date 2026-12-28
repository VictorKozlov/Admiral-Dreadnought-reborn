// PERF-04. A library for an independently guarded lab carrier. No loader entry point.
#if !COST_LIBRARY || COST_FIXTURE
#error Compile the detached library only
#endif
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using AdmiralLab;
using HarmonyLib;
using Il2Cpp;
using Il2CppInterop.Runtime;
using UnityEngine;

namespace ObserverStudy
{
    public static class ObserverCost
    {
        const string Owner="admiral.lab.cost.1";
        static int used;
        static Counter observer;

        // The caller owns identity, process admission, the save boundary and closure.
        // Pass a pre-registered roster member, never select one by its measured speed.
        public static string Run(Ship ship,int ownerThread,Func<bool> carrierGuard,bool attach) {
            Kernel.Check(Interlocked.Exchange(ref used,1)==0 &&
                ownerThread==Environment.CurrentManagedThreadId && !ReferenceEquals(ship,null) &&
                carrierGuard!=null && carrierGuard() && Application.productName==PassagePolicy.Product);
            string root=Path.GetDirectoryName(Application.dataPath);
            Kernel.Check(PassagePolicy.KnownBuild(root) &&
                !AppDomain.CurrentDomain.GetAssemblies().Any(a=>
                    a.GetName().Name=="AdmiralMode" || a.GetName().Name=="AdmiralProbe"));
            var target=new Native(ship,carrierGuard);
            try {
                string result=new Kernel(target,ownerThread,attach).Run();
                Kernel.Check(carrierGuard());
                return result;
            } finally {
                // The process is single-use. No live unpatching and no stale ship references.
                Volatile.Write(ref observer,null);
            }
        }

        static void Entry(Ship __instance,out int __state) {
            __state=0;
            var h=Volatile.Read(ref observer);
            if (h==null || !h.OwnerWindow()) return;
            try { __state=h.Enter(__instance.Pointer); } catch { h.Reject(); }
        }
        static void Exit(Ship __instance,int __state,float __result) {
            if (__state==0) return;
            var h=Volatile.Read(ref observer);
            if (h==null || !h.OwnerWindow()) return;
            try { h.Leave(__state,__instance.Pointer,__result); } catch { h.Reject(); }
        }

        sealed class Native : ISubject
        {
            readonly Ship ship;
            readonly Func<bool> carrier;
            readonly IntPtr controller,manager,ui;
            readonly int turn,slot;
            readonly MethodInfo leaf,parent;
            int plain,hooked;
            const BindingFlags Hooks=BindingFlags.NonPublic|BindingFlags.Static;
            static readonly MethodInfo enter=typeof(ObserverCost).GetMethod(nameof(Entry),Hooks);
            static readonly MethodInfo leave=typeof(ObserverCost).GetMethod(nameof(Exit),Hooks);
            static MethodInfo Target(string name,bool virtualMethod) {
                var m=typeof(Ship).GetMethods(BindingFlags.Public|BindingFlags.Instance|BindingFlags.DeclaredOnly)
                    .Single(x=>x.Name==name);
                Kernel.Check(m.DeclaringType==typeof(Ship) && m.DeclaringType.Assembly.GetName().Name=="Assembly-CSharp"
                    && m.ReturnType==typeof(float) && m.GetParameters().Length==0 &&
                    m.IsVirtual==virtualMethod && !m.IsAbstract && !m.IsGenericMethod);
                return m;
            }
            internal Native(Ship vessel,Func<bool> guard) {
                ship=vessel;
                carrier=guard;
                leaf=Target("Tonnage",true);
                parent=Target("EnginePower",false);
                manager=GameManager.Instance.Pointer;
                controller=CampaignController.Instance.Pointer;
                ui=G.ui.Pointer;
                slot=GameManager.Instance.currentCampaignSlotIndex;
                turn=CampaignController.Instance.CurrentDate.turn;
                Kernel.Check(manager!=IntPtr.Zero && controller!=IntPtr.Zero && ui!=IntPtr.Zero &&
                    slot>=0 && turn>=0 && !Harmony.HasAnyPatches(Owner));
            }
            void Audit(bool attached) {
                Kernel.Check(!Harmony.GetAllPatchedMethods().Any(m=>
                    m.DeclaringType?.Assembly==typeof(Ship).Assembly && !m.Equals(leaf)));
                Kernel.Check((Harmony.GetPatchInfo(parent)?.Owners.Count??0)==0);
                var info=Harmony.GetPatchInfo(leaf);
                if (attached) {
                    Kernel.Check(info!=null && info.Owners.Count==1 && info.Owners.Contains(Owner) &&
                        info.Prefixes.Count==1 && info.Postfixes.Count==1 &&
                        info.Prefixes[0].PatchMethod==enter && info.Postfixes[0].PatchMethod==leave &&
                        info.Transpilers.Count==0 && info.Finalizers.Count==0);
                } else Kernel.Check((info?.Owners.Count??0)==0);
            }
            public int Frame() => Time.frameCount;
            public Inputs Read(bool attached) {
                Kernel.Check(carrier() && GameManager.IsCampaign && GameManager.IsWorld &&
                    !GameManager.IsLoadingAny && !GameManager.IsBattle && !GameManager.Instance.savePending &&
                    GameManager.Instance.Pointer==manager && GameManager.Instance.currentCampaignSlotIndex==slot &&
                    CampaignController.Instance.Pointer==controller && CampaignController.Instance.CurrentDate.turn==turn &&
                    G.ui.Pointer==ui && G.ui.nextTurnCoroutine==null && G.ui.nextTurnDelayed<=0 &&
                    !MessageBoxUI.IsAnyActive() && !BasePopupWindow.IsAnyPopupActive);
                Audit(attached);
                Kernel.Check(ship.Pointer!=IntPtr.Zero && IL2CPP.il2cpp_object_get_class(ship.Pointer)==
                             Il2CppClassPointerStore<Ship>.NativeClassPtr);
                var type=ship._shipType_k__BackingField;
                Kernel.Check(!ReferenceEquals(type,null) && type.Pointer!=IntPtr.Zero);
                if (attached) hooked++;
                else plain++;
                return new Inputs(ship.Pointer,type.Pointer,ship.tonnage,ship.beamDraughtBonus,
                    ship._speedMax_k__BackingField,type.shapeExpTonnage,type.shapeExpSpeed,type.shapeMult);
            }
            public void Install(Counter hooks) {
                Audit(false);
                Kernel.Check(hooks!=null && Volatile.Read(ref observer)==null && !Harmony.HasAnyPatches(Owner));
                var h=new Harmony(Owner);
                h.Patch(leaf,prefix:new HarmonyMethod(enter),postfix:new HarmonyMethod(leave));
                Audit(true);
                Volatile.Write(ref observer,hooks);
            }
            public float EnginePower() => ship.EnginePower();
            public object RouteChecks() => new {parent=parent.Name,child=leaf.Name,plain,hooked};
        }
    }
}
