// PERF-10. Resolve and validate every target before the first patch.
// Runtime callback errors are still grounds to discard the entire run.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;

namespace AdmiralLab
{
    internal sealed class HookPlan
    {
        readonly Dictionary<MethodInfo,Action> jobs=new Dictionary<MethodInfo,Action>();
        bool closed;
        static bool Admitted(Type type) {
#if MATCHED_ROLES
            if (type==typeof(double)) return true;
#endif
            if (type==typeof(void) || type==typeof(int) || type==typeof(bool) ||
                type==typeof(float) || type==typeof(string)) return true;
            if (type.IsByRef || type.IsPointer || type.IsArray || type.IsValueType ||
                type.IsGenericParameter || type.ContainsGenericParameters || (!type.IsClass && !type.IsInterface))
                return false;
            if (type.IsGenericType) {
                string key=type.GetGenericTypeDefinition().FullName;
                if (key!="Il2CppSystem.Action`1" && key!="Il2CppSystem.Action`2" &&
                    key!="Il2CppSystem.Collections.Generic.List`1") return false;
                return type.GetGenericArguments().All(Admitted);
            }
            return type.Namespace=="Il2Cpp" || type.FullName=="UnityEngine.Sprite" ||
                   type.FullName=="Il2CppSystem.Action" || type.FullName=="Il2CppSystem.Random" ||
                   type.FullName=="Il2CppSystem.Collections.IEnumerator";
        }
        public void Add(MethodInfo method,Action install) {
            if (closed) throw new InvalidOperationException("Plan already sealed");
            if (method==null || install==null || method.Name=="AdjustHullStats" ||
                method.IsGenericMethod || method.ContainsGenericParameters ||
#if HULL_OBSERVER
                ((!Admitted(method.ReturnType) || !method.GetParameters().All(p=>Admitted(p.ParameterType))) &&
                 !HullObserver.Processor(method)) ||
#else
                !Admitted(method.ReturnType) || !method.GetParameters().All(p=>Admitted(p.ParameterType)) ||
#endif
                jobs.ContainsKey(method)) {
                closed=true;
                throw new MissingMethodException("Unsupported or repeated observer signature");
            }
            jobs.Add(method,install);
        }
        public void Install() {
            if (closed || jobs.Count==0) throw new InvalidOperationException("No validated hook plan");
            closed=true;
            foreach (Action job in jobs.Values) job();
        }
    }
}
