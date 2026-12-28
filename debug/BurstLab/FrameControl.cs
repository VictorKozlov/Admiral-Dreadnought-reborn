#if !FRAME_CONTROL
#error Dedicated paired turn build only
#endif
using System;
using System.Collections.Generic;
using static AdmiralLab.BurstPolicy;

namespace AdmiralLab
{
    // PERF-04. Sample only immediately before replacing the stream in both arms.
    internal sealed class FrameControl
    {
        readonly List<int> samples=new List<int>(4096);
        int start=-1;
        bool closed;
        internal int Begin(int frame) {
            Require(start==-1 && frame>=0);
            start=frame;
            return 0;
        }
        internal int Advance(int frame,Func<int> draw) {
            Require(start>=0 && !closed && samples.Count<32000 && frame-start==samples.Count/2+1);
            int a=draw(),b=draw();
            Require(a>=0 && b>=0 && a<int.MaxValue && b<int.MaxValue);
            samples.Add(a);
            samples.Add(b);
            return frame-start;
        }
        internal object Finish(int frame) {
            Require(start>=0 && !closed && samples.Count>0 && frame-start==samples.Count/2);
            closed=true;
            return new {schema=1,start,end=frame,samples};
        }
    }
}
