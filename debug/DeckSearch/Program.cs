using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace Admiral.DeckSearch
{
    internal static class Program
    {
        private struct Work
        {
            public long proposals, pairs, tail, draws, ordinalSum, nextSum, checks, fallbacks, builds, inserts;
            public void Confirm(Work other)
            {
                if (proposals!=other.proposals || pairs!=other.pairs || tail!=other.tail ||
                    draws!=other.draws || ordinalSum!=other.ordinalSum || nextSum!=other.nextSum ||
                    fallbacks!=0 || other.fallbacks!=0)
                    throw new InvalidOperationException("Different timed outcome");
            }
        }
        private static Work Execute(Case[] group, Mode mode)
        {
            var sum = new Work();
            foreach (var c in group)
            {
                var r = new Run(c,mode,false);
                while (r.More) r.Step();
                sum.proposals += r.Proposals;
                sum.pairs += r.Pairs;
                sum.tail += r.Proposals-r.LastPair;
                sum.draws += r.Rng.Draws;
                sum.ordinalSum += r.OrdinalSum;
                sum.nextSum += r.Rng.Next();
                sum.checks += r.Index.Checks;
                sum.fallbacks += r.Index.Fallbacks;
                sum.builds += r.Index.Builds;
                sum.inserts += r.Index.Inserts;
            }
            return sum;
        }
        private static object Measure(string name, Case[] cases, int rounds)
        {
            long checkedProposals = Tests.Verify(cases);
            var baseline = Execute(cases,Mode.Original);
            if (checkedProposals!=baseline.proposals) throw new InvalidOperationException("Wrong length");
            var work = new Work[4];
            var bytes = new long[4][];
            var clocks = new double[4][];
            var minors = new int[4][];
            for (int i=0; i<4; i++)
            {
                work[i]=Execute(cases,(Mode)i);
                baseline.Confirm(work[i]);
                clocks[i]=new double[rounds];
                bytes[i]=new long[rounds];
                minors[i]=new int[rounds];
            }
            // Rotate all candidates through each slot equally. Include object,
            // buffer and index construction, random stream, sampling and inserts.
            var slots = new[] { 0, 1, 3, 2 };
            for (int round=0; round<rounds; round++)
            {
                for (int pos=0; pos<4; pos++)
                {
                    int i=(round+slots[pos])%4;
                    int gen0 = GC.CollectionCount(0);
                    long allocated = GC.GetAllocatedBytesForCurrentThread();
                    long start = Stopwatch.GetTimestamp();
                    var result = Execute(cases,(Mode)i);
                    long end = Stopwatch.GetTimestamp();
                    bytes[i][round] = GC.GetAllocatedBytesForCurrentThread() - allocated;
                    minors[i][round] = GC.CollectionCount(0) - gen0;
                    clocks[i][round] = (end-start)*1000.0 / Stopwatch.Frequency;
                    baseline.Confirm(result);
                    if (work[i].checks!=result.checks || work[i].inserts!=result.inserts ||
                        work[i].builds!=result.builds) throw new InvalidOperationException("Unstable work");
                }
            }
            var methods = new Dictionary<string,object>();
            for (int i=0;i<4;i++)
            {
                var sorted = clocks[i].OrderBy(t=>t).ToArray();
                methods[((Mode)i).ToString()] = new {
                    checks=work[i].checks, fallbacks=work[i].fallbacks,
                    builds=work[i].builds, inserts=work[i].inserts,
                    wall_ms=clocks[i], median_ms=(sorted[rounds/2-1]+sorted[rounds/2])*.5, maximum_ms=sorted.Last(),
                    allocated_bytes=bytes[i], gen0=minors[i]
                };
            }
            return new { name, refreshes=cases.Length, caps=cases.Sum(c=>c.Limit),
                proposals=baseline.proposals, pairs=baseline.pairs, tail=baseline.tail,
                draws=baseline.draws, checked_decisions=checkedProposals, methods };
        }

        private static void Main(string[] args)
        {
            Tests.RunUnit();
            var groups = Cases.Groups();
            if (args.Length==0)
            {
                long checkedDecisions = 0;
                foreach (var group in groups) checkedDecisions += Tests.Verify(group.cases.Take(1).ToArray());
                Console.WriteLine($"Passed {Tests.Assertions} assertions and {checkedDecisions} proposal checks");
                return;
            }
            if (args.Length!=1 || args[0]!="measure") throw new ArgumentException("Use measure or no arguments");
            const int rounds=12;
            var measured = new List<object>();
            foreach (var group in groups)
            {
                measured.Add(Measure(group.name, group.cases, rounds));
                Console.Error.WriteLine($"Checked and measured {group.name}");
            }
            var result = new { schema=1, build=20510515, split="generated-deck-queries",
                runtime=RuntimeInformation.FrameworkDescription, arch=RuntimeInformation.ProcessArchitecture.ToString(),
                frequency=Stopwatch.Frequency, rounds, rotation="add_round_mod_4", slots=new[] {"Original","Flat","Adaptive","Grid"},
                assertions=Tests.Assertions, captured_positions=false, campaign_speedup=(double?)null,
                checks_include_timed_counters=true, eligible_for_timing=false,
                histogram=Cases.Histogram.Select(c=>new { refreshes=c.n, cap=c.cap, hull_z=c.z }),
                groups=measured };
            Console.WriteLine(JsonSerializer.Serialize(result,new JsonSerializerOptions {WriteIndented=true}));
        }
    }
}
