using System;

namespace AdmiralLab
{
    // Valid only for the separately registered single-month transport pilot.
    internal sealed class TransportRoute
    {
        public enum Step { MenuLoading, Menu, Selector, MapLoading, Opening, Dispatched }

        public Step Current { get; private set; }
        IntPtr candidate;
        int stable;

        public void Wait() {
            candidate=IntPtr.Zero;
            stable=0;
        }

        public bool Advance(Step step,IntPtr handle) {
            if (step!=Current || step>=Step.Opening)
                throw new InvalidOperationException("Out of order transport control");
            if (handle==IntPtr.Zero) { Wait(); return false; }
            if (candidate!=handle) { Wait(); candidate=handle; }
            if (++stable<7) return false;
            Current++;
            Wait();
            return true;
        }

        public bool Dispatch(bool admitted) {
            if (Current!=Step.Opening || !admitted) return false;
            Current=Step.Dispatched;
            return true;
        }
    }
}
