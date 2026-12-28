// PERF-16. Additional passive scopes inside already identified refit calls.
#if !REFIT_PRESSURE || !HULL_OBSERVER
#error Hull observation requires a dedicated pressure target.
#endif
using System;
using System.Linq;
using System.Reflection;
using GameObject=UnityEngine.GameObject;
using Storage=Il2CppSystem.Collections.Generic.Dictionary<string,UnityEngine.Mesh>;

namespace AdmiralLab
{
    internal sealed class HullObserver
    {
        // One one-shot study per process. No initialization or allocation in the callbacks.
        internal static readonly HullObserver Session=new HullObserver();
        internal const int Maximum=12000, MaxDepth=64;
        internal enum Site { HullRefresh, PartLoad, Prefab, MeshReuse }
        static readonly string[] Names={"HullRefresh","PartLoad","Prefab","MeshReuse"};
        readonly int[] entries=new int[4], exits=new int[4];
        int count, attached;
        internal int Attached => attached;
        internal void Installed(Site k) {
            if (attached!=(int)k || attached>=4) throw new InvalidOperationException("Hook order");
            attached++;
        }
        internal object Receipt() => new {schema=1,attached,count,entries,exits};

        static bool Signature(MethodInfo m,Type owner,string name,bool shared,Type result,params Type[] args) {
            return m!=null && m.DeclaringType==owner && m.Name==name && m.IsStatic==shared &&
                   m.ReturnType==result && m.IsPublic && !m.IsVirtual && !m.IsAbstract &&
                   !m.IsGenericMethod && !m.ContainsGenericParameters &&
                   m.GetParameters().Select(x=>x.ParameterType).SequenceEqual(args);
        }
        // The only extensions to HookPlan's signature allowlist. Never bind
        // native handles, dictionaries or GameObject results to a callback.
        internal static bool Processor(MethodInfo m) =>
            Signature(m,typeof(Il2Cpp.Part),"ProcessPartModelPrefab",true,typeof(GameObject),typeof(GameObject)) ||
            Signature(m,typeof(Il2Cpp.MeshReuser),"ReuseAkin",true,typeof(void),
                      typeof(GameObject),typeof(Storage),typeof(bool),typeof(bool));
        internal static MethodInfo Target(Site k) {
            int i=(int)k;
            Type owner=i==0?typeof(Il2Cpp.Ship):i==3?typeof(Il2Cpp.MeshReuser):typeof(Il2Cpp.Part);
            string name=new[]{"RefreshHull","LoadModel","ProcessPartModelPrefab","ReuseAkin"}[i];
            const BindingFlags binding=BindingFlags.DeclaredOnly|BindingFlags.Public|
                BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static;
            var m=owner.GetMethods(binding).Single(x=>x.Name==name);
            if (owner.Assembly.GetName().Name!="Assembly-CSharp" ||
                !(i==0 ? Signature(m,owner,name,false,typeof(void),typeof(bool)) :
                  i==1 ? Signature(m,owner,name,false,typeof(void),typeof(Il2Cpp.Ship),typeof(bool)) :
                  Processor(m))) throw new MissingMethodException("Unexpected hull signature");
            return m;
        }

        internal int Open(FrameLedger ledger,Site k,bool value=false) {
            if (!ledger.Active || !ledger.OnOwner() || ledger.Top==0) return 0;
            if (attached!=4 || ledger.Depth<1 || ledger.Depth>=MaxDepth ||
                (uint)k>=4 || (value && (int)k>=2)) { ledger.Errors++; return 0; }
            bool model=false, loading=false, part=false, prefab=false;
            string root=null;
            int n=0;
            for (int id=ledger.Top;id!=0;) {
                if (++n>ledger.Depth || id<1 || id>ledger.Count) { ledger.Errors++; return 0; }
                ref readonly var parent=ref ledger.ActiveAncestor(id);
                if (parent.Parent<0 || parent.Parent>=id) { ledger.Errors++; return 0; }
                // Only the nearest model direction applies to the current callback.
                if (!model && parent.Kind=="Model") { model=true; loading=parent.Flags==1; }
                if (parent.Kind=="PartLoad") part=true;
                if (parent.Kind=="Prefab") prefab=true;
                if (parent.Parent==0) root=parent.Kind;
                id=parent.Parent;
            }
            if (n!=ledger.Depth) { ledger.Errors++; return 0; }
            if (root!="GenerateShip" && root!="Refit") return 0;
            if (model ? !loading : root!="GenerateShip") return 0;
            if ((k==Site.Prefab || k==Site.MeshReuse) && !part) return 0;
            if (k==Site.MeshReuse && !prefab) return 0;
            if (count>=Maximum) { ledger.Dropped++; return 0; }
            int token=ledger.Enter(Names[(int)k],flags:value?1:0);
            if (token>0) { count++; entries[(int)k]++; }
            return token;
        }
        internal void Close(FrameLedger ledger,int token) {
            if (token==0 || !ledger.OnOwner()) return;
            if (token<=0 || ledger.Top!=token || token>ledger.Count || !ledger.Active) {
                ledger.Errors++; return;
            }
            string name=ledger.ActiveAncestor(token).Kind;
            int index=name=="HullRefresh"?0:name=="PartLoad"?1:name=="Prefab"?2:name=="MeshReuse"?3:-1;
            if (index<0 || exits[index]>=entries[index]) { ledger.Errors++; return; }
            ledger.Leave(token);
            exits[index]++;
        }
    }

#if !HULL_TEST
    internal static partial class ProbeHooks
    {
        static int HullBegin(HullObserver.Site site,bool flag=false) {
            try {
                if (Pressure==null || !Pressure.InVisit || !Live()) return 0;
                return HullObserver.Session.Open(Data,site,flag);
            } catch { Fault(); return 0; }
        }
        static void HullEnd(int __state) {
            try { if (__state>0) HullObserver.Session.Close(Data,__state); }
            catch { Fault(); }
        }
#if !SECTION_OBSERVER
        static void OnHullRefresh(bool __0,out int __state) =>
            __state=HullBegin(HullObserver.Site.HullRefresh,__0);
#endif
        static void OnPartLoad(bool __1,out int __state) =>
            __state=HullBegin(HullObserver.Site.PartLoad,__1);
        static void OnPrefab(out int __state) => __state=HullBegin(HullObserver.Site.Prefab);
        static void OnMeshReuse(out int __state) => __state=HullBegin(HullObserver.Site.MeshReuse);

        static void AttachHull(HarmonyLib.Harmony h,HookPlan plan,string mode) {
            if (mode!="notice" || Pressure==null || !Pressure.Trace || HullObserver.Session.Attached!=0)
                throw new InvalidOperationException("One full trace required");
            const BindingFlags binding=BindingFlags.Static|BindingFlags.NonPublic;
            var exit=new HarmonyLib.HarmonyMethod(typeof(ProbeHooks).GetMethod(nameof(HullEnd),binding));
            var names=new[]{nameof(OnHullRefresh),nameof(OnPartLoad),nameof(OnPrefab),nameof(OnMeshReuse)};
            for (int i=0;i<names.Length;i++) {
                var site=(HullObserver.Site)i;
                var m=HullObserver.Target(site);
                var entry=new HarmonyLib.HarmonyMethod(typeof(ProbeHooks).GetMethod(names[i],binding));
#if SECTION_OBSERVER
                var finish=i==0 ? new HarmonyLib.HarmonyMethod(typeof(ProbeHooks).GetMethod(nameof(OnHullReturn),binding)) : exit;
                plan.Add(m,()=>{
                    h.Patch(m,prefix:entry,postfix:finish);
                    HullObserver.Session.Installed(site);
                });
#else
                plan.Add(m,()=>{
                    h.Patch(m,prefix:entry,postfix:exit);
                    HullObserver.Session.Installed(site);
                });
#endif
            }
#if SECTION_OBSERVER
            AttachSections(h,plan);
#endif
        }
    }
#endif
}
