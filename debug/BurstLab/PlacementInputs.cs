#if !GEOMETRY || !PLACEMENT || !BURST_LIBRARY
#error Only the private geometry observation build
#endif
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using Il2Cpp;
using UE=UnityEngine;

// PERF-22. All getters are reads. No call is replayed or suppressed.
// Pointer ordinals are local labels. The same address may be reused.
namespace AdmiralLab
{
    internal sealed class PlacementInputs
    {
        readonly int owner=Environment.CurrentManagedThreadId;
        readonly List<object> samples=new List<object>();
        readonly Dictionary<IntPtr,int> labels=new Dictionary<IntPtr,int>();
        int[] pre;
        int edit,at,step;
        bool bad,closed;
        internal bool Live=>!bad && !closed;
        internal void Reject() { bad=true; }
        internal void Mutated() { ++edit; }
        static void Check(bool ok) {
            if(!ok) throw new InvalidOperationException("Invalid placement observation");
        }
        int Label(IntPtr pointer) {
            if(pointer==IntPtr.Zero)return 0;
            if(!labels.TryGetValue(pointer,out int label)) {
                Check(labels.Count<500000);
                label=labels.Count+1;labels.Add(pointer,label);
            }
            return label;
        }
        static int Bits(float v) {
            Check(float.IsFinite(v));
            return BitConverter.SingleToInt32Bits(v);
        }
        void Pose(List<int> a,UE.Transform t,bool local) {
            Check(t!=null);
            a.Add(Label(t.Pointer));
            a.Add(Label(t.parent?.Pointer??IntPtr.Zero));
            void V(UE.Vector3 v) {a.Add(Bits(v.x));a.Add(Bits(v.y));a.Add(Bits(v.z));}
            void Q(UE.Quaternion q) {a.Add(Bits(q.x));a.Add(Bits(q.y));a.Add(Bits(q.z));a.Add(Bits(q.w));}
            V(t.position);Q(t.rotation);V(t.lossyScale);
            if(local) { V(t.localPosition);Q(t.localRotation); }
        }
        int[] Read(Part p) {
            Check(owner==Environment.CurrentManagedThreadId && p!=null);
            var ship=p._ship_k__BackingField;
            var mount=p._mount_k__BackingField;
            var bodies=p.sweepTestRigidbody;
            Check(ship!=null && p._data_k__BackingField!=null);
            var a=new List<int>(80) {
                Label(p.Pointer),Label(p._data_k__BackingField.Pointer),Label(ship.Pointer),
                Label(p._model_k__BackingField?.Pointer??IntPtr.Zero),
                Label(mount?.Pointer??IntPtr.Zero),Label(p._mountBarbette_k__BackingField?.Pointer??IntPtr.Zero),
                Label(bodies?.Pointer??IntPtr.Zero),bodies?.Count??-1,
                p._mountsInside_k__BackingField?.Count??-1
            };
            Pose(a,((UE.Component)p).transform,true);
            Pose(a,((UE.Component)ship).transform,false);
            if(mount!=null)Pose(a,((UE.Component)mount).transform,false);
            else Check(a[4]==0);
            int count=a[7];
            Check(count<=256);
            for(int i=0;i<count;i++) {
                var body=bodies[i];
                a.Add(Label(body?.Pointer??IntPtr.Zero));
                if(body!=null)Pose(a,body.transform,false);
                else Check(a[a.Count-1]==0);
            }
            return a.ToArray();
        }
        internal void Start(int parent,Part part) {
            if(!Live)return;
            try {
                Check(parent>0 && pre==null && samples.Count<60000);
                step=parent;
                at=edit;
                pre=Read(part);
            } catch { Reject(); }
        }
        internal void End(int parent,Part part,bool result,long ticks) {
            if(!Live)return;
            try {
                Check(parent==step && pre!=null && ticks>=0 && at<=edit);
                var post=Read(part);
                Check(post[0]==pre[0]);
                samples.Add(new {step,at,edit,pre,post,result,ticks});
                pre=null;
            } catch { Reject(); }
        }
        internal object Receipt() {
            Check(owner==Environment.CurrentManagedThreadId && Live && pre==null);
            closed=true;
            return new {schema=1,frequency=Stopwatch.Frequency,labels=labels.Count,edit,samples};
        }
    }
}
