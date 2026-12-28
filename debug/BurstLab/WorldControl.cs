#if !MATCHED_WORLD || !MATCHED_OBSERVER || !BURST_LIBRARY
#error World controls are for the separate diagnostic build only
#endif
using System;
using System.Reflection;
using System.Threading;
using HarmonyLib;
using Il2Cpp;
using static AdmiralLab.BurstPolicy;

namespace AdmiralLab
{
    // PERF-21. Only the separate, disposable replay process admits this
    // experiment. Do not change the user's installed files or identifiers.
    internal static class WorldControl
    {
        static volatile bool loading, advancing;
        static int main, prepared, changed, bad;

        internal static void Attach(Harmony harmony,string key) {
#if PACED_FRAME
            Require(key=="C024" || key=="C025" || key=="C026" || key=="C027");
#elif FRAME_CONTROL
            Require(key=="C020" || key=="C021" || key=="C022" || key=="C023");
#elif GEOMETRY
            Require(key=="C018" || key=="C019");
#elif PLACEMENT
            Require(key=="C016" || key=="C017");
#elif PAIRED_CLOCKS
            Require(key=="C012" || key=="C013" || key=="C014" || key=="C015");
#else
            Require(key=="C007" || key=="C011" || key=="C008" || key=="C009");
#endif
            main=Environment.CurrentManagedThreadId;
            const BindingFlags any=BindingFlags.DeclaredOnly|BindingFlags.Public|BindingFlags.NonPublic;
            var province=typeof(CampaignController).GetMethod("PrepareProvinces",
                any|BindingFlags.Instance,null,new[]{typeof(int)},null);
            var range=typeof(ThreadSafeRandom).GetMethod("Range",
                any|BindingFlags.Static,null,new[]{typeof(float),typeof(float)},null);
            Require(province?.ReturnType==typeof(void) && range?.ReturnType==typeof(float));
            var plan=new HookPlan();
            var prepare=new HarmonyMethod(typeof(WorldControl).GetMethod(nameof(Preparing),any|BindingFlags.Static));
            var reduce=new HarmonyMethod(typeof(WorldControl).GetMethod(nameof(Center),any|BindingFlags.Static));
            plan.Add(province,()=>harmony.Patch(province,prefix:prepare));
            plan.Add(range,()=>harmony.Patch(range,postfix:reduce));
#if MATCHED_ROLES
            var unit=typeof(ThreadSafeRandom).GetMethod("NextDouble",
                any|BindingFlags.Static,null,Type.EmptyTypes,null);
            Require(unit?.ReturnType==typeof(double));
#if !PAIRED_CLOCKS && !PLACEMENT && !FRAME_CONTROL
            Require(key=="C008" || key=="C009");
#endif
            var half=new HarmonyMethod(typeof(WorldControl).GetMethod(nameof(Half),any|BindingFlags.Static));
            plan.Add(unit,()=>harmony.Patch(unit,postfix:half));
#endif
            plan.Install();
            loading=true;
        }
#if MATCHED_ROLES
        static int unitDraws;
        static void Half(ref double __result) {
            if (!advancing)return;
            if (!double.IsFinite(__result) || __result<0 || __result>=1) {
                Interlocked.Increment(ref bad);return;
            }
            __result=.5;
            Interlocked.Increment(ref unitDraws);
        }
#endif
        static void Preparing() {
            if (!loading)return;
            if (main!=Environment.CurrentManagedThreadId) { Interlocked.Increment(ref bad);return; }
            try {
                UnityEngine.Random.InitState(1890011);
                prepared++;
            } catch { Interlocked.Increment(ref bad); }
        }
        // The original worker still executes. Only its game-specific range
        // result is changed. Worker code never accesses Unity or does I/O.
        static void Center(float __0,float __1,ref float __result) {
            if (!advancing)return;
            float v=(float)(((double)__0+__1)*.5);
            if (!float.IsFinite(v) || !float.IsFinite(__result)) {
                Interlocked.Increment(ref bad);return;
            }
            __result=v;
            Interlocked.Increment(ref changed);
        }
        internal static object Opening(Player player) {
            loading=false;
            var provinces=CampaignMap.ProvincesDb.Provinces;
            var values=new System.Collections.Generic.SortedDictionary<string,int>(StringComparer.Ordinal);
            for(int i=0;i<provinces.Count;i++) {
                var item=provinces[i];
                float raw=item.Development;
                Require(float.IsFinite(raw));
                values.Add(item.Id,BitConverter.SingleToInt32Bits(raw));
            }
            Require(values.Count>0 && float.IsFinite(player.wealth));
            return new {prepared,values,wealth_bits=BitConverter.SingleToInt32Bits(player.wealth)};
        }
        internal static void Start() {
            Require(!loading && !advancing && changed==0 && bad==0);
            advancing=true;
        }
        internal static void Stop() { loading=advancing=false; }
#if MATCHED_ROLES
        internal static object Report() => new {prepared,changed,bad,unitDraws};
#else
        internal static object Report() => new {prepared,changed,bad};
#endif
    }
}
