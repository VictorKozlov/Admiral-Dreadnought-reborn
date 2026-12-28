#if !PLACEMENT || !MATCHED_ROLES || !BURST_LIBRARY
#error Only the dedicated private placement measurement may attach
#endif
using System;
using System.Reflection;
using HarmonyLib;
using Il2Cpp;
using Op=AdmiralLab.PlacementLedger.Op;

namespace AdmiralLab
{
    internal static class PlacementHooks
    {
        internal static PlacementLedger Watch;
        static void LoadModel(out int __state) => __state=Watch.Enter(Op.LoadModel);
        static void Colliders(out int __state) => __state=Watch.Enter(Op.Colliders);
        static void FindMount(out int __state) => __state=Watch.Enter(Op.FindMount);
        static void CanPlace(out int __state) => __state=Watch.Enter(Op.CanPlace);
#if GEOMETRY
        static void Soft(Part __instance,out int __state) {
            int parent=Watch.Current;
            if(parent!=0)Watch.Inputs?.Start(parent,__instance);
            __state=Watch.Enter(Op.Soft);
        }
        static void SoftReturn(Part __instance,bool __result,int __state) {
            Watch.Exit(__state);
            if(__state>0)Watch.Inputs?.End(Watch.Current,__instance,__result,Watch.LastDirect);
        }
#else
        static void Soft(out int __state) => __state=Watch.Enter(Op.Soft);
#endif
        static void Mounting(out int __state) => __state=Watch.Enter(Op.Mount);
        static void Unmount(out int __state) => __state=Watch.Enter(Op.Unmount);
        static void Add(out int __state) => __state=Watch.Enter(Op.Add);
        static void Remove(out int __state) => __state=Watch.Enter(Op.Remove);
        static void Groups(out int __state) => __state=Watch.Enter(Op.Groups);
        static void Leave(int __state) => Watch.Exit(__state);

        internal static void Attach(Harmony h) {
            var plan=new HookPlan();
            const BindingFlags hidden=BindingFlags.Static|BindingFlags.NonPublic;
            void AddHook(Type owner,string name,string prefix,Type result,params Type[] args) {
                var m=owner.GetMethod(name,BindingFlags.Instance|BindingFlags.DeclaredOnly|BindingFlags.Public,
                                      null,args,null);
                if(m==null || m.ReturnType!=result || m.IsGenericMethod ||
                   m.DeclaringType!=owner || owner.Assembly.GetName().Name!="Assembly-CSharp")
                    throw new MissingMethodException(name);
                var pre=new HarmonyMethod(typeof(PlacementHooks).GetMethod(prefix,hidden));
                string exit=nameof(Leave);
#if GEOMETRY
                if(prefix==nameof(Soft)) exit=nameof(SoftReturn);
#endif
                var post=new HarmonyMethod(typeof(PlacementHooks).GetMethod(exit,hidden));
                plan.Add(m,()=>h.Patch(m,prefix:pre,postfix:post));
            }
            var part=typeof(Part);
            var ship=typeof(Ship);
            var flag=typeof(bool);
            var none=typeof(void);
            AddHook(part,"LoadModel",nameof(LoadModel),none,ship,flag);
            AddHook(part,"UpdateCollidersSize",nameof(Colliders),none,ship);
            AddHook(part,"TryFindMount",nameof(FindMount),none,flag);
            AddHook(part,"CanPlace",nameof(CanPlace),flag);
            AddHook(part,"CanPlaceSoftLight",nameof(Soft),flag);
            AddHook(part,"Mount",nameof(Mounting),none,typeof(Il2Cpp.Mount),flag);
            AddHook(part,"Unmount",nameof(Unmount),none,flag);
            AddHook(ship,"AddPart",nameof(Add),none,part);
            AddHook(ship,"RemovePart",nameof(Remove),none,part,flag,flag);
            AddHook(ship,"GetAllowedMountsInGroups",nameof(Groups),
                    typeof(Il2CppSystem.Collections.Generic.List<Il2CppSystem.Collections.Generic.List<Il2Cpp.Mount>>),
                    typeof(RandPart),part);
            Watch=new PlacementLedger();
            plan.Install();
        }
    }
}
