// PERF-03. Pure policy over detached terms. No engine, UI, files, randomness or timing.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

namespace AdmiralLab {
    internal sealed class ModeChoice {
        const string Policy="deescalate-budget-v1";
        // SHA-256 of each complete enabled set. Keyed by the event's stable
        // name. Includes each localized key's digest, never its rendered text.
        static readonly Dictionary<string,string> Pins=new Dictionary<string,string>(StringComparer.Ordinal) {
            ["1"]="ZfE7Ww6dYtuZMSVFyX2rqA2xUnleYU+v1Aoqw+/YNH4=",
            ["2"]="toTKliZg3ELxrKrYvSPQ/41hC5pry3X7I4y9uh+lmow=",
            ["4"]="oaZ8r+cj09hS+YBoGeAtXKa7mH8trq3dRfyjPLV+lDU=",
            ["5"]="olkoqPqGwSrG9DlovJ5fj9ZcNQhUh3dIQz/umr5VzeY=",
            ["6"]="O88bsc5ewe5vLDeqTAKUCAPNrIPsninY+SLGxUs5myI=",
            ["7"]="cTDTu+galp/9WPz42zpj4WfYM++PxD7E1RYsG8a5/TM=",
            ["8"]="J0MkWdsOg09kRQs1MSQ3nsnOezsV2p4aPq4TVSFjShE=",
            ["9"]="r8fcbJOHXv89NLSVt3JUjoNU0nrBizKy4VoHutFD0WY=",
            ["11"]="lIYSnqsIppG5KHi1DKqwFfc3L0vhkwFfpLVvR4nCVi0=",
            ["12"]="CO916GUlsGls+jzxHcEijyfNKP4lZaqBzueBgTCPQBk=",
            ["13"]="s2v1PAZVpUgRdF7soncGjVipVBHfpJJUzfNX9nROhqg=",
            ["14"]="8e715OUvSrZNTyOanL62p/y+lTC68MiSDtVS1aEy4XY=",
            ["15"]="Z2qYfTJNSumnusQfq4RKD/26PesWzHMU8tHDXcUUzTU=",
            ["16"]="wwuZCh7wanCoWox/VXlVx3Sv+SKCt8QhwoV4aYg6UWs=",
            ["17"]="6FURx9UDbzGXlqscBtkQocOZA8VUCDyqY/B24QHHT2k=",
            ["18"]="PVrB2stHPFPP7rErqPLsube1cF2Z8N9wQMNgW5t5oqs=",
            ["19"]="545fWWNZffz91OybCsYyUZEuMCdX5GcfVEJmpsPwHdk=",
            ["20"]="A1b+zd5GNj5hcuiaqCl3CCLZY8/+zAF/BLtf1k8awUY=",
            ["21"]="Dq8sWN2H2dGnmbVTk5k0Br9j2rMQ6xMCPbNRnJomL2s=",
            ["22"]="ORrOo8/ZqjUHPCssLDiIqZVa7Cx+kYEBmmuZR8Vg2VA=",
            ["23"]="YTP8HSiKUtRTZyAbgqi78uyUYUqSuN0dt5FsUxKvhSQ=",
            ["24"]="X/+MHRQR74lidNxUBwmgf4IWWBf0qeMHwVue8Ev7uSY=",
            ["25"]="haaFBgGZRzlQs5KFPsrZs40P8V6Tq6yOxPRSi7gP8+k=",
            ["26"]="0dIHYEa/NI/h+JjjzOt+HKpvMhJbEB8W+JHMlsbD8eE=",
            ["27"]="JgctVszHP97XNnmJ0oK6GfpMXilQhw62BJn5W2I7z00=",
            ["28"]="6LntV03GTrwuR1OQxUljq71VwNfRbqykW3MspHQ0y74=",
            ["29"]="nFw2yX0HnUT5c+QZL+JlBh8ijnMPgLLHyRkkuCW6L4U=",
            ["31"]="+0MJDktZKoshXnZsZ1Scb/V60RmeB4h5z0iLfiAsQu0=",
            ["32"]="PGYpQ2M3XoY2CXY3TEdbTAFjvgp5SUtM0PMWj5lyyXY=",
            ["33"]="lfC2iA0Af+Y54fgHrW9NQmGaL60EwJo8/EJtpI32gwU=",
            ["34"]="Gd5xgjQTS46Sx49o5RYp8BKB+V+FOu/pv9QyS8fdiH0=",
            ["35"]="EGj7tyzC9K6e5zX+th/5m31CsXOHCpKEpewvETbXuug=",
            ["38"]="CIHdkg2q5JIV5a8RmJamItGTr+VB05wViOFiA7ZbQuI=",
            ["40"]="72MezqLVOz4GsRMJ8UMQP/CgbZw96iUCSUeH2SdOBxk=",
            ["43"]="zhdmsMc6gj56rXPG2Xc7hBEvNyL6LCAQtZUzZGTarIU=",
            ["44"]="bKSfETfmvwS4EJuTb3TlDWc9osLh1jmZb+u8V3gNjTo=",
            ["45"]="gZ3EnXTQc6apHHbE/xKI/xibPc5Z7uPa3CfbiNzdkec=",
            ["46"]="HCO9jwMOu1KQdtLbTr9v534kdtXpL9k9ZgyD69v7bSQ=",
            ["47"]="ySnGETuUZDRKQBAYNCRIlk5RZKhm/JJmkwUbA2vuzg4=",
            ["48"]="SNGqFUqpEknZoHd2XWbkMFBuTB9gl13zWZ9pBB8U+p4=",
            ["49"]="vL1O2DrEK0c+PC+u/fHckGZgP++WUOWn0nPP8BOEcYA=",
            ["50"]="m6IHOSs0t54c3sm9rwYZeeZd18gx/zvLumTKml4ZRXI=",
            ["51"]="kvpLN03t5QG0PHQu0Jx6x5tM/wsQbTznU221G6FUQ/0=",
            ["52"]="E5qj57bZesJ23/fjk7Fo2W9IliWIiHg9Ml269i9cRXo=",
            ["53"]="SeNiYLugDzyoX+GDSduHly+HBgsVEJp6gDCRoxapDcI=",
            ["57"]="vWGP3/sExsCRcU5+S925nSsDKw8GbwBhjOQ9i+FLoeY=",
            ["58"]="F12DCDlIynfmVjWHFYJUupbq70tHOB1q0Tdn36DI6Pw=",
            ["59"]="e09VZztqIONkfCMRLGe/5k3t0KAr2L4D/owf2jBqV1A=",
            ["60"]="gSVoZoBldCaKwkthnvL/47xqOwnQThKf1urr25C1M5A=",
            ["73"]="RXme4eOEAWaZEVNkPJmRmdAvft5WIPOq6/NFELX4eNQ=",
            ["74"]="kF37z2UI5iEPt+9IzIL7WxLopXST4bndmv13mxy4QJM=",
            ["75"]="scg4JX/r+MvVE6iGASbouIoCoxW5KUJTKo7BpoRV+jg=",
            ["76"]="0nYAdEkBaG6K04xIiMONniBVFmPiIT8vO+GLGBmv5EY=",
            ["77"]="d9KavB6IACU9T3yAS0ibTKvVcY3JJYrhfH1Z5BKc8G0=",
            ["78"]="AY6YDODcJqDao9eYOlDkJg+BF2ko1qLMf+miS7rRD3A=",
            ["79"]="I61GqF+3Yzhsmj9A/dvCmGE07nBELOlt6OSetAlV8X8=",
            ["80"]="m4QfKMLLdG35mSc6OloTqZjGQKi+NBjBgvr8TELkGmc=",
            ["96"]="GVn00qDLmlFHJFBZA87yzqvTrr7AxTtZVXjGaoalwTI=",
            ["97"]="2SBnecWRrkgfa5i1+aE6WM7qcJJcuKWkQSeyper3HtA=",
            ["98"]="hD9+w4kFJrfzYa4HAJURMRXjW3bUyUAskPHtC3zxxg8=",
        };
        // Conservative marker risk from the same pinned English table, even
        // before a UI renderer has initialized the mutable answer flags.
        static readonly Dictionary<string,int> Markers=new Dictionary<string,int>(StringComparer.Ordinal) {
            ["5_a"]=4, ["6_a"]=2, ["6_b"]=1, ["16_a"]=1, ["20_a"]=1,
            ["25_a"]=3, ["25_c"]=1, ["29_b"]=1, ["29_c"]=1, ["31_b"]=3,
            ["32_c"]=1, ["38_c"]=36, ["44_a"]=4, ["45_a"]=4, ["45_c"]=4,
            ["51_c"]=1, ["52_b"]=36, ["52_c"]=36, ["53_c"]=4, ["57_b"]=1,
            ["74_a"]=3, ["78_a"]=1, ["78_b"]=1, ["78_c"]=3, ["96_a"]=44,
            ["97_a"]=52,
        };
        internal static IEnumerable<string> Codes => Pins.Keys;
        static readonly string[] Rules={
            "relation_loss","budget_loss","money_loss","wealth_loss","reputation_loss","respect_loss",
            "broad_scope","transfer","neutrality","budget_gain","wealth_gain","money_gain",
            "reputation_gain","respect_gain"
        };
        static void Require(bool condition,string message) {
            if (!condition) throw new InvalidDataException(message);
        }
        static string Digest(string value) {
            using var sha=SHA256.Create();
            return Convert.ToBase64String(sha.ComputeHash(Encoding.ASCII.GetBytes(value)));
        }
        static bool Token(string value) => value!=null && value.Length<=64 &&
            value.All(c=>(c>='0' && c<='9') || (c>='a' && c<='z') ||
                         (c>='A' && c<='Z') || c=='_');
        static string Bits(float x) {
            Require(float.IsFinite(x),"Nonfinite event term");
            return BitConverter.SingleToInt32Bits(x).ToString("X8",CultureInfo.InvariantCulture);
        }
        public sealed class Term {
            public readonly string Name, Type, Param, Text;
            public readonly float Chance, Money, Budget, Wealth, Relation, Reputation, Respect;
            public readonly int Flags;
            public Term(string name,string type,string param,string text,float chance,float money,
                        float budget,float wealth,float relation,float reputation,float respect,
                        bool affectAllEnemies,bool affectAllFriends,bool transferMoney,bool transferWealth,
                        bool transferBudget,bool transferToFriend) {
                Name=name; Type=type; Param=param; Text=text;
                Chance=chance; Money=money; Budget=budget; Wealth=wealth; Relation=relation;
                Reputation=reputation; Respect=respect;
                Flags=(affectAllEnemies?1:0)|(affectAllFriends?2:0)|(transferMoney?4:0)
                    |(transferWealth?8:0)|(transferBudget?16:0)|(transferToFriend?32:0);
            }
            internal int Mask => Markers.TryGetValue(Name,out int m) ? m : 0;
            internal string KeyPin => Digest(Text);
            internal string Canonical() {
                Require(Token(Name) && Token(Type) && Token(Param) && Text!=null && Text.Length>=2 &&
                        Text.Length<=65 && Text[0]=='$' && Token(Text.Substring(1)), "Missing or changed key");
                Require(Flags==0 || Flags==Mask,"Unexpected event flags");
                return string.Join("|",Name,Type,Param,KeyPin,Bits(Chance),Bits(Money),Bits(Budget),
                    Bits(Wealth),Bits(Relation),Bits(Reputation),Bits(Respect),
                    Mask.ToString(CultureInfo.InvariantCulture))+"\n";
            }
            // Keep the printed point and percentage scales separate. These are
            // ordinal comparisons. There is no conversion to currency, dates,
            // hit probabilities or effects on an unobserved third party.
            internal float[] Risk() => new float[] {
                Math.Max(0,-Relation),Math.Max(0,-Budget),Math.Max(0,-Money),
                Math.Max(0,-Wealth),Math.Max(0,-Reputation),Math.Max(0,-Respect),
                (Mask&1)+((Mask>>1)&1),(Mask&28)==0 ? 0 : 1,Math.Abs(Relation),
                -Budget,-Wealth,-Money,-Reputation,-Respect
            };
        }
        readonly Term question;
        readonly Term[] candidates;
        readonly int[] rank;
        readonly string firstDifference;
        public int Index { get; }
        public string Name { get; }
        static int Difference(float[] left,float[] right) {
            for (int j=0;j<Rules.Length;j++) if (left[j]!=right[j]) return j;
            throw new InvalidDataException("Equal policy ranks");
        }
        ModeChoice(Term parent,Term[] answers) {
            question=parent;
            candidates=answers;
            rank=new int[answers.Length];
            var scores=answers.Select(x=>x.Risk()).ToArray();
            for (int i=0;i<scores.Length;i++) {
                rank[i]=1;
                for (int j=0;j<scores.Length;j++) {
                    if (i==j) continue;
                    int d=Difference(scores[i],scores[j]);
                    if (scores[j][d]<scores[i][d]) rank[i]++;
                }
            }
            Index=Array.IndexOf(rank,1);
            Name=candidates[Index].Name;
            firstDifference=Rules[Difference(scores[Index],scores[Array.IndexOf(rank,2)])];
        }

        // The adapter must independently verify the episode, current event and
        // enabled rows, owner, phase and unique UI bindings before dispatch.
        public static ModeChoice Decide(bool verifiedEpisode,bool germany,bool peacetime,
                                        Term question,Term[] answers) {
            Require(verifiedEpisode && germany && peacetime,"Unverified peacetime episode");
            Require(question!=null && question.Type=="event" && Token(question.Name) &&
                    answers!=null && (answers.Length==2 || answers.Length==3),"Invalid ordinary event");
            Require(Pins.TryGetValue(question.Name,out string expected),"Unsupported event");
            var copy=(Term[])answers.Clone();
            var names=new HashSet<string>(StringComparer.Ordinal);
            foreach (var a in copy) {
                Require(a!=null && a.Type=="answer" && Token(a.Name) &&
                        a.Name.StartsWith(question.Name+"_",StringComparison.Ordinal)
                        && names.Add(a.Name),"Invalid answer identity");
            }
            var body=new StringBuilder(question.Canonical());
            // Sorting here establishes set identity only. The input indices
            // and the choice order are independent of the canonical order.
            foreach (var a in copy.OrderBy(x=>x.Name,StringComparer.Ordinal))
                body.Append(a.Canonical());
            Require(Digest(body.ToString())==expected,"Different enabled answer set or terms");
            return new ModeChoice(question,copy);
        }

        public object Receipt() => new {
            schema=1,build=20510515,policy=Policy,
            question=new {
                name=question.Name,type=question.Type,param=question.Param,key_pin=question.KeyPin,
                chance=question.Chance,money=question.Money,budget=question.Budget,wealth=question.Wealth,
                relation=question.Relation,reputation=question.Reputation,respect=question.Respect,
                flags=question.Flags,markers=question.Mask
            },
            answers=candidates.Select((a,i)=>new {
                name=a.Name,type=a.Type,param=a.Param,key_pin=a.KeyPin,chance=a.Chance,
                money=a.Money,budget=a.Budget,wealth=a.Wealth,relation=a.Relation,
                reputation=a.Reputation,respect=a.Respect,flags=a.Flags,markers=a.Mask,
                index=i,rank=rank[i]
            }).ToArray(),
            index=Index,name=Name,first_difference=firstDifference
        };
#if MODE_CHOICE_TESTS
        // Exercise the score separately on synthetic boundary cases. Absent
        // from the observer and never used to admit a catalog decision.
        internal static int TestRanking(Term[] answers) =>
            new ModeChoice(null,(Term[])answers.Clone()).Index;
#endif
    }
}
