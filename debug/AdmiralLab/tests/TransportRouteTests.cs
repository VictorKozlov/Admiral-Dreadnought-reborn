using System;
using Step = AdmiralLab.TransportRoute.Step;

namespace AdmiralLab
{
    internal static class TransportRouteTests
    {
        static int count;
        static void Check(bool value) {
            count++;
            if (!value) throw new InvalidOperationException("Transport route check "+count);
        }

        static void OutOfOrder(TransportRoute route,Step step) {
            try { route.Advance(step,new IntPtr(1)); }
            catch (InvalidOperationException) { Check(true); return; }
            Check(false);
        }

        static void Main() {
            var route=new TransportRoute();
            var first=new IntPtr(1);
            var second=new IntPtr(2);
            Check(!route.Dispatch(true));
            OutOfOrder(route,Step.MapLoading);
            for (int i=0;i<6;i++) Check(!route.Advance(Step.MenuLoading,first));
            Check(!route.Advance(Step.MenuLoading,second));
            route.Wait();
            foreach (var step in new[]{Step.MenuLoading,Step.Menu,Step.Selector,Step.MapLoading}) {
                for (int i=0;i<6;i++) Check(!route.Advance(step,first));
                Check(route.Advance(step,first));
                OutOfOrder(route,step);
            }
            Check(route.Current==Step.Opening);
            Check(!route.Dispatch(false));
            Check(route.Current==Step.Opening);
            Check(route.Dispatch(true));
            Check(route.Current==Step.Dispatched);
            Check(!route.Dispatch(true));
            Console.WriteLine(count+" transport route checks passed");
        }
    }
}
