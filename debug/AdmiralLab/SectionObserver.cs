// PERF-17. Record original callbacks and passive numeric witnesses in an admitted hull scope.
#if !REFIT_PRESSURE || !HULL_OBSERVER || !SECTION_OBSERVER
#error The sections observer requires its own pressure and hull build.
#endif
using System;
using System.Linq;
using System.Reflection;
using Site=AdmiralLab.SectionObserver.Site;
using Sample=AdmiralLab.SectionObserver.Sample;
using Ship=Il2Cpp.Ship;

namespace AdmiralLab
{
    internal sealed class SectionObserver
    {
        internal static readonly SectionObserver Session=new SectionObserver();
        internal const int Maximum=12000, MaxEvents=8192, MaxStates=1024;
        internal enum Site { PartRefresh, Mounts, DeckSizes, SizeLimits, SizeRatio, HullStats,
                             Mounted, RendererChange, SetupLod }
        static readonly string[] Names={"PartRefresh","Mounts","DeckSizes","SizeLimits","SizeRatio",
                                       "HullStats","Mounted","RendererChange","SetupLod"};

        // No object references, ToString(), Unity equality or field writes.
        // Keep Single bit patterns, including signed zero, until offline reduction.
        internal readonly struct Sample
        {
            readonly int a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p;
            internal static int Bits(float v) {
                if (!float.IsFinite(v)) throw new InvalidOperationException("Nonfinite section state");
                return BitConverter.SingleToInt32Bits(v);
            }
            internal Sample(float tons,float beam,float draught,float bonus,float weight,float cost,
                            float weightCache,float costCache,float ratio,float z,float y,float min,float max,
                            bool weightsValid,bool statsValid,int model) {
                if ((uint)model>2) throw new InvalidOperationException("Unknown model");
                a=Bits(tons);b=Bits(beam);c=Bits(draught);d=Bits(bonus);
                e=Bits(weight);f=Bits(cost);g=Bits(weightCache);h=Bits(costCache);i=Bits(ratio);
                j=Bits(z);k=Bits(y);l=Bits(min);m=Bits(max);
                n=weightsValid?1:0;o=statsValid?1:0;p=model;
            }
            internal bool Same(in Sample s) =>
                a==s.a && b==s.b && c==s.c && d==s.d && e==s.e && f==s.f && g==s.g && h==s.h &&
                i==s.i && j==s.j && k==s.k && l==s.l && m==s.m && n==s.n && o==s.o && p==s.p;
            internal bool Returned(int bits) => bits==i;
            internal int[] Words() => new[]{a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p};
        }
        struct Witness {
            public int Id,Before,After,Value;
        }
        readonly int[] entries=new int[9],exits=new int[9];
        readonly Sample[] samples=new Sample[MaxStates];
        readonly Witness[] events=new Witness[MaxEvents];
        int attached,count,sampleCount,eventCount,hull,hullWitness,ratio,ratioWitness,indirectRatios;
        IntPtr owner,previous;
        internal bool Active => hull!=0;
        internal int Attached => attached;
        internal void Installed(Site site) {
            if (attached!=(int)site || attached>=Names.Length) throw new InvalidOperationException("Hook order");
            attached++;
        }
        // Append-only table with adjacent duplicate compression and one-based indices.
        int Add(FrameLedger data,in Sample sample) {
            if (sampleCount>0 && samples[sampleCount-1].Same(in sample)) return sampleCount;
            if (sampleCount>=MaxStates) { data.Dropped++; return 0; }
            samples[sampleCount]=sample;
            return ++sampleCount;
        }
        internal void StartHull(FrameLedger data,int token,IntPtr ship,in Sample sample) {
            if (!data.OnOwner()) return;
            if (attached!=9 || !data.Active || token<=0 || token!=data.Top ||
                data.ActiveAncestor(token).Kind!="HullRefresh" || ship==IntPtr.Zero ||
                Active || ratio!=0) { data.Errors++; return; }
            if (eventCount>=MaxEvents) { data.Dropped++; return; }
            int before=Add(data,in sample);
            if (before==0) return;
            hull=token;
            owner=ship;
            hullWitness=eventCount++;
            events[hullWitness]=new Witness{Id=token,Before=before,Value=previous==ship?1:0};
        }
        internal void EndHull(FrameLedger data,int token,IntPtr ship,in Sample sample) {
            if (!data.OnOwner()) return;
            if (!Active || hull!=token || !data.Active || data.Top!=token ||
                owner!=ship || ratio!=0) { data.Errors++; return; }
            events[hullWitness].After=Add(data,in sample);
            previous=ship;
            hull=0;
            owner=IntPtr.Zero;
        }
        bool Allowed(FrameLedger data,Site site,IntPtr ship) {
            if (!Active || !data.OnOwner()) return false;
            if (!data.Active || data.Depth<1 || data.Depth>=HullObserver.MaxDepth ||
                data.Top<hull || data.Top>data.Count || (uint)site>=9) { data.Errors++; return false; }
            if (site==Site.SizeRatio && data.Top!=hull) {
                if (indirectRatios>=Maximum) data.Dropped++;
                else indirectRatios++;
                return false;
            }
            if (site==Site.SetupLod && data.ActiveAncestor(data.Top).Kind!="RendererChange") return false;
            bool shipMethod=site==Site.Mounts || site==Site.SizeLimits || site==Site.SizeRatio ||
                            site==Site.HullStats || site==Site.Mounted;
            if (shipMethod ? ship!=owner : ship!=IntPtr.Zero) { data.Errors++; return false; }
            if (count>=Maximum) { data.Dropped++; return false; }
            return true;
        }
        int Start(FrameLedger data,Site site,bool flag) {
            int token=data.Enter(Names[(int)site],flags:flag?1:0);
            if (token>0) { entries[(int)site]++; count++; }
            return token;
        }
        internal int Open(FrameLedger data,Site site,IntPtr ship,bool flag=false) {
            if (!Allowed(data,site,ship)) return 0;
            if (site==Site.SizeRatio || (flag && site!=Site.PartRefresh && site!=Site.DeckSizes)) {
                data.Errors++; return 0;
            }
            return Start(data,site,flag);
        }
        internal void Close(FrameLedger data,int token) {
            if (token==0 || !data.OnOwner()) return;
            if (!Active || !data.Active || data.Top!=token || token<=hull) { data.Errors++; return; }
            var name=data.ActiveAncestor(token).Kind;
            int i=0;
            while (i<Names.Length && Names[i]!=name) i++;
            if (i>=Names.Length || i==(int)Site.SizeRatio || exits[i]>=entries[i]) { data.Errors++; return; }
            data.Leave(token);
            exits[i]++;
        }
        internal bool Direct(FrameLedger data,IntPtr ship) => Allowed(data,Site.SizeRatio,ship);
        internal int OpenRatio(FrameLedger data,IntPtr ship,in Sample sample) {
            if (!Direct(data,ship)) return 0;
            if (ratio!=0) { data.Errors++; return 0; }
            if (eventCount>=MaxEvents) { data.Dropped++; return 0; }
            int before=Add(data,in sample);
            if (before==0) return 0;
            ratio=Start(data,Site.SizeRatio,false);
            if (ratio>0) {
                ratioWitness=eventCount++;
                events[ratioWitness]=new Witness{Id=ratio,Before=before};
            }
            return ratio;
        }
        internal bool CloseRatio(FrameLedger data,int token,IntPtr ship,float value) {
            if (token==0 || !data.OnOwner()) return false;
            if (!Active || !data.Active || data.Top!=token || token!=ratio || ship!=owner) {
                data.Errors++; return false;
            }
            data.Leave(token);
            events[ratioWitness].Value=Sample.Bits(value);
            return true;
        }
        internal void Returned(FrameLedger data,int token,in Sample sample) {
            if (!data.OnOwner()) return;
            ref Witness slot=ref events[ratioWitness];
            if (!Active || data.Top!=hull || token<=0 || token!=ratio || slot.Id!=token ||
                !sample.Returned(slot.Value)) { data.Errors++; return; }
            slot.After=Add(data,in sample);
            ratio=0;
            exits[(int)Site.SizeRatio]++;
        }
        // The pressure driver serializes this only after collection stops.
        internal object Receipt() {
            var states=new int[sampleCount][];
            var records=new int[eventCount][];
            for (int i=0;i<sampleCount;i++) states[i]=samples[i].Words();
            for (int i=0;i<eventCount;i++) {
                var e=events[i];
                records[i]=new[]{e.Id,e.Before,e.After,e.Value};
            }
            return new {schema=1,attached,count,entries,exits,states,records,
                        open=Active || ratio!=0,indirect_ratios=indirectRatios};
        }
    }

#if !HULL_TEST
    internal static partial class ProbeHooks
    {
        static SectionObserver Sections => SectionObserver.Session;
        static Sample StateOf(Ship s) =>
            new Sample(s.tonnage,s.beam,s.draught,s.beamDraughtBonus,s.weight,s.cost,
                       s.weightCache,s.costCahce,s.cachedSizeRatio,s.hullPartSizeZ,s.hullPartSizeY,
                       s.hullPartMinZ,s.hullPartMaxZ,s.weightsValid,s.statsValid,(int)s.modelState);
        static void OnHullRefresh(Ship __instance,bool __0,out int __state) {
            __state=HullBegin(HullObserver.Site.HullRefresh,__0);
            try {
                if (__state>0) Sections.StartHull(Data,__state,__instance.Pointer,StateOf(__instance));
            } catch { Fault(); }
        }
        static void OnHullReturn(Ship __instance,int __state) {
            try {
                if (__state>0) Sections.EndHull(Data,__state,__instance.Pointer,StateOf(__instance));
            } catch { Fault(); }
            HullEnd(__state);
        }
        static bool SectionLive() => Sections.Active && Pressure.InVisit && Live();
        static int EnterSection(Site k,Ship ship=null,bool flag=false) {
            try {
                if (SectionLive()) return Sections.Open(Data,k,ReferenceEquals(ship,null)?IntPtr.Zero:ship.Pointer,flag);
            } catch { Fault(); }
            return 0;
        }
        static void ExitSection(int __state) {
            try { if (__state>0) Sections.Close(Data,__state); } catch { Fault(); }
        }
        static void OnRatio(Ship __instance,out int __state) {
            __state=0;
            try {
                if (!SectionLive()) return;
                var ship=__instance.Pointer;
                if (Sections.Direct(Data,ship)) __state=Sections.OpenRatio(Data,ship,StateOf(__instance));
            } catch { Fault(); }
        }
        static void RatioEnd(Ship __instance,int __state,float __result) {
            try {
                if (__state>0 && Sections.CloseRatio(Data,__state,__instance.Pointer,__result))
                    Sections.Returned(Data,__state,StateOf(__instance));
            } catch { Fault(); }
        }
        static void OnPartRefresh(bool __0,out int __state) => __state=EnterSection(Site.PartRefresh,flag:__0);
        static void OnMounts(Ship __instance,out int __state) => __state=EnterSection(Site.Mounts,__instance);
        static void OnDeckSizes(bool __0,out int __state) => __state=EnterSection(Site.DeckSizes,flag:__0);
        static void OnLimits(Ship __instance,out int __state) => __state=EnterSection(Site.SizeLimits,__instance);
        static void OnHullStats(Ship __instance,out int __state) => __state=EnterSection(Site.HullStats,__instance);
        static void OnMounted(Ship __instance,out int __state) => __state=EnterSection(Site.Mounted,__instance);
        static void OnRendererChange(out int __state) => __state=EnterSection(Site.RendererChange);
        static void OnSetupLod(out int __state) => __state=EnterSection(Site.SetupLod);

        static void AttachSections(HarmonyLib.Harmony h,HookPlan plan) {
            if (Sections.Attached!=0) throw new InvalidOperationException("One section run");
            const BindingFlags binding=BindingFlags.Static|BindingFlags.NonPublic;
            void Marker(Site site,Type owner,string name,string handler,params Type[] parameters) {
                var target=owner.GetMethods(BindingFlags.DeclaredOnly|BindingFlags.Public|BindingFlags.NonPublic|
                                            BindingFlags.Static|BindingFlags.Instance).Single(x=>x.Name==name);
                bool ratio=site==Site.SizeRatio;
                if (owner.Assembly.GetName().Name!="Assembly-CSharp" || target.IsStatic || !target.IsPublic ||
                    target.IsGenericMethod || target.IsVirtual || target.IsAbstract ||
                    target.ReturnType!=(ratio?typeof(float):typeof(void)) ||
                    !target.GetParameters().Select(x=>x.ParameterType).SequenceEqual(parameters))
                    throw new MissingMethodException("Unrecognized section marker");
                var before=new HarmonyLib.HarmonyMethod(typeof(ProbeHooks).GetMethod(handler,binding));
                var after=new HarmonyLib.HarmonyMethod(typeof(ProbeHooks).GetMethod(
                    ratio?nameof(RatioEnd):nameof(ExitSection),binding));
                plan.Add(target,()=>{
                    h.Patch(target,prefix:before,postfix:after);
                    Sections.Installed(site);
                });
            }
            Marker(Site.PartRefresh,typeof(Il2Cpp.Part),"Refresh",nameof(OnPartRefresh),typeof(bool));
            Marker(Site.Mounts,typeof(Ship),"RefreshMounts",nameof(OnMounts));
            Marker(Site.DeckSizes,typeof(Il2Cpp.Part),"RegrabDeckSizes",nameof(OnDeckSizes),typeof(bool));
            Marker(Site.SizeLimits,typeof(Ship),"CheckHullSizeMaxMin",nameof(OnLimits));
            Marker(Site.SizeRatio,typeof(Ship),"SizeRatio",nameof(OnRatio));
            Marker(Site.HullStats,typeof(Ship),"RefreshHullStats",nameof(OnHullStats));
            Marker(Site.Mounted,typeof(Ship),"RefreshMountedParts",nameof(OnMounted),typeof(Il2Cpp.Part));
            Marker(Site.RendererChange,typeof(Il2Cpp.Part),"OnRenderersWasChanged",nameof(OnRendererChange));
            Marker(Site.SetupLod,typeof(Il2Cpp.AutomaticLOD),"SetupLODGroup",nameof(OnSetupLod));
        }
    }
#endif
}
