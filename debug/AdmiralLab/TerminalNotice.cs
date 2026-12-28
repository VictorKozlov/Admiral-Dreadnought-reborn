// PERF-10. Optional evidence for a close-only oil report posted synchronously
// inside the final Turn. Never answers, delays or hides a game window.
using System;
using System.Collections.Generic;

namespace AdmiralLab
{
    internal sealed class TerminalNotice
    {
        internal enum Mark {
            Oil, Post, Message, Set, Popup, Shown, Posted, OilDone,
            NewTurn, UiNewTurn, HideInUi, HiddenInUi, UiDone, NewTurnDone,
            Save, Saved, HideProgress, HiddenAgain, Timer
        }

        readonly long[] ticks=new long[(int)Mark.Timer+1];
        readonly IntPtr owner;
        readonly int thread=Environment.CurrentManagedThreadId;
        int n, slice, frame=-1;
        IntPtr popup;
        volatile bool failed;
        public bool Open => !failed && n>0 && n<ticks.Length;
        public bool Finished => !failed && n==ticks.Length;
        public bool Failed => failed;
        public string Next => failed ? "invalid" : Finished ? "complete" : ((Mark)n).ToString();
#if CONSTRUCTION_OBSERVER || OFFLINE_TERMINAL
        bool quiet;
        const int Omitted=(int)Mark.OilDone-(int)Mark.Post;
        public int Reached => quiet ? n-Omitted : n;
        public bool Quiet => quiet && Finished;
#else
        public int Reached => n;
#endif
        public int Root => slice;
        public IntPtr Popup => popup;
        public void Reject() { failed=true; }
        public TerminalNotice(IntPtr owner) {
            if (owner==IntPtr.Zero) throw new ArgumentException("Missing controller");
            this.owner=owner;
        }
        // A dedicated, one-turn mode. Each event must be owned by one outer
        // step from state 24, including the actual return of SaveInternal.
        // Only order and times leave the process. No text, pointers or callbacks.
        public bool Observe(Mark mark,int root,int state,IntPtr controller,int currentFrame,
                            long tick,bool eligible,IntPtr window=default) {
#if CONSTRUCTION_OBSERVER || OFFLINE_TERMINAL
            // In the absence of an oil discovery there is no popup sequence
            // between entering and returning from the same successful check.
            // Compare with the last emitted mark before stepping across six
            // unused entries. Their default timestamps do not prove ordering.
            if (!failed && mark==Mark.OilDone && n==(int)Mark.Post && eligible && popup==IntPtr.Zero &&
                tick>ticks[(int)Mark.Oil]) {
                n=(int)Mark.OilDone;
                quiet=true;
            }
#endif
            if (failed || !eligible || thread!=Environment.CurrentManagedThreadId ||
                n!=(int)mark || n>=ticks.Length || tick<=0 || (n>0 && tick<=ticks[n-1]) ||
                controller!=owner || root<=0 || state!=24 || currentFrame<0 ||
                (n>0 && (frame!=currentFrame || slice!=root))) {
                failed=true;
                return false;
            }
            if (mark==Mark.Oil) { frame=currentFrame; slice=root; }
            if (mark==Mark.Set) {
                if (window==IntPtr.Zero) { failed=true; return false; }
                popup=window;
            } else if (mark==Mark.Popup || mark==Mark.Shown) {
                if (window==IntPtr.Zero || window!=popup) { failed=true; return false; }
            } else if (window!=IntPtr.Zero) { failed=true; return false; }
            ticks[n++]=tick;
            return true;
        }

        public object Receipt(int total) {
            if (!Finished || total<=0) throw new InvalidOperationException("Incomplete notice");
            var stamps=new Dictionary<string,long>();
#if CONSTRUCTION_OBSERVER || OFFLINE_TERMINAL
            for (int i=0;i<n;i++)
                if (!quiet || i<(int)Mark.Post || i>=(int)Mark.OilDone)
                    stamps.Add(((Mark)i).ToString(),ticks[i]);
#if OFFLINE_TERMINAL
            return new { schema=2,root=slice,frame,total,kind=quiet?"terminal-quiet":"oil-close-only",
#else
            return new { schema=2,root=slice,frame,total,kind=quiet?"construction-quiet":"oil-close-only",
#endif
                         callbacks=0,shows=quiet?0:1,yields=0,ticks=stamps };
#else
            for (int i=0;i<n;i++) stamps.Add(((Mark)i).ToString(),ticks[i]);
            return new { schema=2,root=slice,frame,total,kind="oil-close-only",
                         callbacks=0,shows=1,yields=0,ticks=stamps };
#endif
        }
    }
}
