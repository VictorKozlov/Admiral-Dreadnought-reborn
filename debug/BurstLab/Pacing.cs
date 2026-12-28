#if !FRAME_CONTROL || !PACED_FRAME
#error Only the dedicated private pacing study
#endif
using System;
using System.Collections.Generic;
using static AdmiralLab.BurstPolicy;

namespace AdmiralLab
{
    internal sealed class Pacing
    {
        readonly List<long> ticks=new List<long>(2048);
        readonly List<bool> focus=new List<bool>(2048);
        readonly Func<int> target,sync;
        readonly Action<int> setTarget,setSync;
        int previousTarget,previousSync,changes;
        bool began,armed,finished;
        internal Pacing(Func<int> readTarget,Action<int> writeTarget,Func<int> readSync,Action<int> writeSync) {
            target=readTarget;setTarget=writeTarget;sync=readSync;setSync=writeSync;
        }
        internal void Apply() {
            Require(!began && !finished);
            previousTarget=target();
            previousSync=sync();
            began=armed=true;
            try {
                setSync(0);
                setTarget(60);
                Require(sync()==0 && target()==60);
            } catch {Restore();throw;}
        }
        internal void Observe(long time,bool active) {
            Require(armed && !finished && ticks.Count<16001 && time>0 &&
                    (ticks.Count==0 || ticks[ticks.Count-1]<time));
            if(sync()!=0 || target()!=60)changes++;
            ticks.Add(time);
            focus.Add(active);
        }
        internal void Restore() {
            if(!armed)return;
            try {setTarget(previousTarget);}
            finally {setSync(previousSync);}
            Require(target()==previousTarget && sync()==previousSync);
            armed=false;
        }
        internal object Complete() {
            Require(armed && !finished && ticks.Count>=2);
            Restore();
            finished=true;
            return new {schema=1,previousTarget,previousSync,restored=true,changes,ticks,focus};
        }
    }
}
