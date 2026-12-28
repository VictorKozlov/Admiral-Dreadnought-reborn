// Descriptor collector ONLY. No Harmony assembly, engine loader or plug-in.
#if !OFFLINE_TERMINAL || REFIT_PRESSURE || CONSTRUCTION_OBSERVER || FINANCE_OBSERVER || HULL_OBSERVER
#error Cannot combine this offline test with other observer targets
#endif
using System;
using System.Collections.Generic;
using System.Reflection;

namespace HarmonyLib {
    internal sealed class HarmonyMethod {
        internal readonly MethodInfo Value;
        public HarmonyMethod(MethodInfo callback) {
            if (callback==null || !callback.IsStatic || callback.ReturnType!=typeof(void) ||
                callback.DeclaringType!=typeof(AdmiralLab.ProbeHooks)) throw new InvalidOperationException();
            Value=callback;
        }
    }

    // The original HookPlan validates and supplies the descriptors. Record
    // their pairing. This collector cannot alter a method or call its body.
    internal sealed class Harmony {
        internal readonly Dictionary<string,(MethodInfo target, MethodInfo entry, MethodInfo exit)> Routes =
            new Dictionary<string,(MethodInfo,MethodInfo,MethodInfo)>();
        static void Signature(MethodInfo target,MethodInfo callback,bool enter) {
            if (callback==null) return;
            foreach(var p in callback.GetParameters()) {
                Type expected;
                if (p.Name=="__instance" && !target.IsStatic) expected=target.DeclaringType;
                else if (p.Name=="__state") {
                    expected=enter?typeof(int).MakeByRefType():typeof(int);
                    if (p.IsOut!=enter) throw new InvalidOperationException("State direction");
                }
                else if (p.Name=="__result" && !enter) expected=target.ReturnType;
                else if (p.Name.StartsWith("__",StringComparison.Ordinal) &&
                         int.TryParse(p.Name.Substring(2),out int index))
                    expected=target.GetParameters()[index].ParameterType;
                else throw new InvalidOperationException("Unknown observer argument");
                if (expected!=p.ParameterType) throw new InvalidOperationException("Changed observer argument");
            }
        }
        public void Patch(MethodInfo method,HarmonyMethod prefix,HarmonyMethod postfix) {
            if (prefix==null) throw new InvalidOperationException("Missing entry");
            Signature(method,prefix.Value,true);
            Signature(method,postfix?.Value,false);
            Routes.Add(prefix.Value.Name,(method,prefix.Value,postfix?.Value));
        }
    }
}

namespace AdmiralLab {
    internal static partial class ProbeHooks {
        internal static HarmonyLib.Harmony Inventory(string arm) {
            var collector=new HarmonyLib.Harmony();
            var plan=new HookPlan();
            if (arm=="terminal") {
                Configure(collector,"edges",plan);
                AttachNotice(collector,plan);
            } else if (arm=="full" || arm=="noop") Configure(collector,"notice",plan);
            else throw new ArgumentException("No idle or unguarded trace arm");
            plan.Install();
            return collector;
        }
    }
}
