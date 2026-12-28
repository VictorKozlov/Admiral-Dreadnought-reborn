// PERF-04. Only the four registered single-process observations.
using System;
using System.IO;
using System.Text;

namespace AdmiralLab
{
    internal sealed class CostPolicy
    {
        internal const int Slot=2, Year=1940, Version=53, Normal=1;
        internal const int RegisteredShips=1012, GermanNormal=73, First=5;
        internal const string Nation="germany";
        internal readonly string Key,Arm,Assembly,Opening,Settings;
        internal bool Attach => Arm=="attached";

        internal static void Require(bool condition) {
            if (!condition) throw new InvalidDataException("Unverified cost study boundary");
        }
        CostPolicy(string[] fields) {
            Key=fields[1]; Arm=fields[2]; Assembly=fields[3]; Opening=fields[4]; Settings=fields[5];
        }
        internal static CostPolicy Parse(byte[] raw) {
            Require(raw!=null && raw.Length<260);
            string[] f=Encoding.ASCII.GetString(raw).Split('|');
            Require(f.Length==6 && f[0]=="COST1" &&
                ((f[1]=="H001" || f[1]=="H004") && f[2]=="attached" ||
                 (f[1]=="H002" || f[1]=="H003") && f[2]=="plain") &&
                PassagePolicy.IsDigest(f[3]) && PassagePolicy.IsDigest(f[4]) && PassagePolicy.IsDigest(f[5]));
            return new CostPolicy(f);
        }
        internal static bool MayRelease(bool menu,bool world,bool selectingWorld,int slot,bool loading,
            bool visible,bool ready,bool pending,bool blocked,bool already) =>
            ((menu && !world && !selectingWorld) || (world && !menu && selectingWorld && slot==Slot)) &&
            !loading && visible && ready && !pending && !blocked && !already;

        internal static bool Selector(int slot,int matches,int kind,bool saving,bool allowEmpty,
            bool empty,bool displayedEmpty,bool loaded,int occupied,bool custom,bool binding) =>
            slot==Slot && matches==1 && kind==2 && !saving && !allowEmpty && !empty && !displayedEmpty &&
            loaded && occupied==1 && !custom && binding;

        internal static bool OpeningControls(int year,int turn,int difficulty,int shared,int mode,
            bool completed,bool human,string nation,float cash,float tech,float training,
            float transport,float capacity,float army) =>
            year==Year && turn==0 && difficulty==0 && shared==1 && mode==1 && !completed &&
            human && nation==Nation && cash==5057259520f && tech==50f && training==.25f &&
            transport==0f && capacity==1f && army==100f;

        // Keep a private identity in memory only. No ranking by engine cost or measured returns.
        internal sealed class Pick
        {
            Guid selected;
            int count,normal;
            readonly System.Collections.Generic.HashSet<Guid> prior=new System.Collections.Generic.HashSet<Guid>();
            internal void Read(string owner,int status,Guid id) {
                bool eligible=owner==Nation && status==Normal;
                if(eligible)normal++;
                if (selected==Guid.Empty) {
                    if (eligible) {
                        Require(count==First && id!=Guid.Empty && !prior.Contains(id));
                        selected=id;
                    } else prior.Add(id);
                }
                else Require(selected!=id);
                count++;
            }
            internal Guid Finish() {
                Require(selected!=Guid.Empty && count==RegisteredShips && normal==GermanNormal);
                return selected;
            }
        }
    }
}
