using System;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;

namespace AdmiralLab
{
    // Pure policy. No game or loader dependencies. Every action is a single step.
    internal sealed class ModePlan
    {
        internal const string Registration="E0F93DFBB201A00C536B8F762F30C55482925197CF8499AEE51C1B022DCD2605";
        internal const int Slot=1, Shared=1, Year=1890;
        internal const string Split="instrumented-timing-only";
        internal string Key, Mode, Assembly, Other, Settings;
        internal int Start, Horizon;
        internal bool Pilot => Key[0]=='K';
        internal int Design => Mode=="mixed" ? 1 : 2;

        internal static void Require(bool valid,string description) {
            if (!valid) throw new InvalidDataException(description);
        }
        internal static ModePlan Parse(string text,bool counts) {
            Require(text!=null && text.Length<320,"request size");
            var f=text.Split('|');
            Require(f.Length==9 && f[0]=="modes-v1" &&
                Regex.IsMatch(f[1],@"\A(?:K0(?!00)[0-9]{2}|V00[1-6])\z") &&
                Regex.IsMatch(f[2],@"\A[1-6]\z") && Regex.IsMatch(f[4],@"\A(?:[0-9]|[12][0-9]|30)\z") &&
                PassagePolicy.IsDigest(f[5]) && PassagePolicy.IsDigest(f[6]) &&
                PassagePolicy.IsDigest(f[7]) && f[8]==Registration,"request fields");
            var p=new ModePlan { Key=f[1], Start=int.Parse(f[2],CultureInfo.InvariantCulture), Mode=f[3],
                Horizon=int.Parse(f[4],CultureInfo.InvariantCulture),Assembly=f[5],Other=f[6],Settings=f[7] };
            var expected=p.Start==1 || p.Start==4 || p.Start==5 ? "mixed" : "fast";
            Require(p.Key!="K001" || (p.Start==1 && p.Horizon==1 && !counts),"first pilot only");
            bool rehearsal=counts && (p.Key=="K007" || p.Key=="K008" || p.Key=="K009" ||
                p.Key=="K010" || p.Key=="K011" || p.Key=="K012" || p.Key=="K013" ||
                p.Key=="K014" || p.Key=="K015" || p.Key=="K016") && p.Start<=2;
            Require(p.Mode==expected && (p.Pilot ? (p.Horizon==1 || p.Horizon==2 || rehearsal && p.Horizon==12) :
                (counts && p.Key=="V00"+f[2] && p.Horizon==30)),"request order");
            return p;
        }
        internal enum Step { Nation, Year, Difficulty, Historical, Fleet, Shared, Designs, Start }
        internal Step Setting(bool cheats,string nation,int year,int difficulty,bool historical,
                              bool own,int shared,int designs) {
            Require(!cheats && !string.IsNullOrWhiteSpace(nation) && year>=Year && year<=1940 &&
                year%10==0 && difficulty>=0 && difficulty<4 && shared>=0 && shared<=2 &&
                designs>=0 && designs<=2,"setup fields");
            if (nation!="germany") return Step.Nation;
            if (year!=Year) return Step.Year;
            if (difficulty!=0) return Step.Difficulty;
            if (!historical) return Step.Historical;
            if (own) return Step.Fleet;
            if (shared!=Shared) return Step.Shared;
            return designs==Design ? Step.Start : Step.Designs;
        }
        internal static bool Vacant(int index,int matches,int window,bool saving,bool emptyAllowed,
            bool empty,bool displayEmpty,bool loaded,bool noEntry,bool diskEmpty) =>
            index==Slot && matches==1 && window==2 && !saving && emptyAllowed && empty && displayEmpty &&
            loaded && noEntry && diskEmpty;
        internal bool Controls(int index,int year,int difficulty,bool historical,int shared,int designs,
                               bool human,string nation,float cash) =>
            index==Slot && year==Year && difficulty==0 && historical && shared==Shared && designs==Design &&
            human && nation=="germany" && float.IsFinite(cash);
        internal static string Passive(int month,string title,string body,string ok,bool choice,bool slider,
            string callback,bool owner,bool passage,int report=-1,bool simple=false) {
            if(month<1 || month>30 || string.IsNullOrWhiteSpace(body) || body.Length>65536 ||
                choice || slider || (ok!="Close" && ok!="Ok" && ok!="OK"))return null;
            if(title=="Tension" && ok=="Close" && body.StartsWith("Fleets affect bilateral relations",StringComparison.Ordinal)
                && owner && callback=="<RefreshTensionMessages>b__726_0")return "tension";
            if(owner && callback=="<RefreshBlockadeMessages>b__727_0" && (title=="Blockade" ||
               title=="Blockades"))return "blockade";
            if(report>=0 && report<6 && !string.IsNullOrWhiteSpace(title) &&
                callback=="<RefreshReports>b__"+(report==0?11:report+5)) {
                if(report==0 && !title.StartsWith("New Technology in ",StringComparison.Ordinal))return null;
                return new[]{"tech-report","war-report","peace-report","alliance-report",
                             "alliance-end","alliance-special"}[report];
            }
            if(title=="New sea passage!" && month==1 && passage && body.Length<=2048 &&
                (callback==null || (owner && callback=="<PopupUI>b__429_11")))
                return "sea-passage";
            if(!string.IsNullOrWhiteSpace(title) && title!="New sea passage!" && title!="Tension") {
                // These six close-only callbacks share the verified UI refresh body.
                // Two other aliases are declines, which need a separate decision.
                if(owner && (callback=="<PopupUI>b__429_5" || callback=="<PopupUI>b__429_6" ||
                    callback=="<PopupUI>b__429_7" || callback=="<PopupUI>b__429_8" ||
                    callback=="<PopupUI>b__429_9" || callback=="<PopupUI>b__429_12"))return "display-update";
                if(simple && (callback=="<PopupUI>b__17" || callback=="<PopupUI>b__19"))return "display-update";
            }
            if(callback!=null)return null;
            if(title=="Oil Discovery" && body.Length<=8192)return "oil";
            return null;
        }
        // Never classify these as notices. The second button declines a specific
        // optional commitment. Confirm and cancel have distinct verified owners.
        internal static string Offer(int month,string title,string body,string yes,string no,
            string confirm,string cancel,bool bound,bool current,bool alternative,bool extra) {
            if(month<1 || month>30 || string.IsNullOrWhiteSpace(body) || body.Length>65536 ||
                yes!="Yes" || no!="No" || !bound || !current || !alternative || extra)return null;
            if(title=="Warship Trade" && confirm=="<PopupUI>b__14" && cancel=="<PopupUI>b__429_15")
                return "trade-declined";
            if(title=="Colonial conquest" && confirm=="<PopupUI>b__21" && cancel=="<PopupUI>b__429_22")
                return "conquest-declined";
            return null;
        }
        internal static bool MayContinue(bool menu,bool world,bool order,int slot,bool loading,bool visible,
            bool button,bool pending,bool blocked,bool already) =>
            ((menu && !world && !order) || (world && !menu && order && slot==Slot)) &&
            !loading && visible && button && !pending && !blocked && !already;
    }

    // Relative integer milliseconds. The first stable free frame is the endpoint.
    // Round the beginning of each interruption up and its end down. This keeps
    // the sum a lower bound even when a prompt spans only a fraction of a ms.
    internal sealed class ModeTime
    {
        readonly long origin, frequency;
        long last, opened=-1, first=-1, done=-1;
        string token;
        internal int Prompts {get; private set;}
        internal int Answers {get; private set;}
        internal long Excluded {get; private set;}
        internal long Elapsed {get; private set;}
        internal long First {get; private set;}
        internal bool Pending => opened>=0;
        internal ModeTime(long tick,long hz) {
            ModePlan.Require(tick>=0 && hz>0 && hz<=10000000000L,"clock");
            origin=last=tick; frequency=hz;
        }
        long Floor(long ticks) => checked(1000*(ticks-origin))/frequency;
        long Ceil(long ticks) => checked(1000*(ticks-origin)+frequency-1)/frequency;
        internal long Observe(long tick) {
            ModePlan.Require(done<0 && tick>=last,"nonmonotone");
            last=tick; return Floor(tick);
        }
        internal void Open(long tick,string id,bool decision=true) {
            Observe(tick);
            ModePlan.Require(!Pending && !string.IsNullOrEmpty(id) && Prompts<64,"overlap");
            opened=tick; token=id; Prompts++;
            if (decision && first<0) first=tick;
        }
        internal void Act(long tick,string id) {
            Observe(tick);
            ModePlan.Require(Pending && id==token,"changed decision");
            Excluded+=Math.Max(0,Floor(tick)-Ceil(opened)); opened=-1; token=null; Answers++;
        }
        internal void Finish(long tick) {
            Observe(tick);
            ModePlan.Require(!Pending && Answers==Prompts && tick>origin,"open decision");
            done=tick; Elapsed=Ceil(tick); First=first<0 ? Elapsed : Ceil(first);
            ModePlan.Require(First<=Elapsed && Excluded<=Elapsed,"time bounds");
        }
    }
}
