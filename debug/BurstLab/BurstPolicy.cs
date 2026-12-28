// PERF-20. One detached advance per independently granted process.
using System;
using System.IO;
using System.Text;

namespace AdmiralLab
{
    internal sealed class BurstPolicy
    {
        internal const int Slot=2, Year=1890, Version=53, Normal=1;
        internal const int RegisteredShips=997, From=27, To=28;
        internal const string Nation="germany";
        internal readonly string Key,Arm,Assembly,Opening,Settings;
        internal bool Attach => Arm=="attached";

        internal static void Require(bool condition) {
            if (!condition) throw new InvalidDataException("Unverified German replay boundary");
        }
        internal static void Require(bool valid,string why) { if(!valid) throw new InvalidDataException(why); }
        BurstPolicy(string[] fields) {
            Key=fields[1]; Arm=fields[2]; Assembly=fields[3]; Opening=fields[4]; Settings=fields[5];
        }
        internal static BurstPolicy Parse(byte[] raw) {
            Require(raw!=null && raw.Length<260);
            string[] f=Encoding.ASCII.GetString(raw).Split('|');
            Require(f.Length==6 && f[0]=="BURST1" &&
#if PACED_FRAME
                (((f[1]=="C025" || f[1]=="C026") && f[2]=="attached") ||
                 ((f[1]=="C024" || f[1]=="C027") && f[2]=="plain")) &&
#elif FRAME_CONTROL
                (((f[1]=="C021" || f[1]=="C022") && f[2]=="attached") ||
                 ((f[1]=="C020" || f[1]=="C023") && f[2]=="plain")) &&
#elif GEOMETRY || GEOMETRY_GATE
                (f[1]=="C018" || f[1]=="C019") && f[2]=="attached" &&
#elif PLACEMENT
                (f[1]=="C016" || f[1]=="C017") && f[2]=="attached" &&
#elif PAIRED_CLOCKS
                (((f[1]=="C013" || f[1]=="C014") && f[2]=="attached") ||
                 ((f[1]=="C012" || f[1]=="C015") && f[2]=="plain")) &&
#elif MATCHED_ROLES
                ((f[1]=="C008" && f[2]=="attached") || (f[1]=="C009" && f[2]=="plain")) &&
#else
                ((f[1]=="C002" || f[1]=="C005" || f[1]=="C006" || f[1]=="C007" || f[1]=="C008" || f[1]=="C009") && f[2]=="attached" ||
                 (f[1]=="C003" || f[1]=="C004" || f[1]=="C010" || f[1]=="C011") && f[2]=="plain") &&
#endif
                PassagePolicy.IsDigest(f[3]) && PassagePolicy.IsDigest(f[4]) && PassagePolicy.IsDigest(f[5]));
            return new BurstPolicy(f);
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
            bool completed,bool human,string nation,float cash,float tech,float training,float transport,float army) =>
            year==Year && turn==From && difficulty==0 && shared==1 && mode==1 && !completed &&
            human && nation==Nation && cash==975928832f && tech==50f && training==.25f &&
            transport==0f && army==100f;
    }
}
