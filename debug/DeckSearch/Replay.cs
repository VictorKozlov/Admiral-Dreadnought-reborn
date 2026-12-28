// Synthetic deck and draw stream. Observed values used here are counts and
// rounded hull lengths only. No attempt to reconstruct a vessel identifier.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Admiral.DeckSearch
{
    internal readonly struct Case
    {
        public readonly int Seed, Limit;
        public readonly float Length, Width, Height;
        public readonly bool Crowded;
        public Case(int seed, int limit, float length, float width, float height = 0, bool crowded = false)
        {
            Seed = seed; Limit = limit; Length = length; Width = width; Height = height; Crowded = crowded;
        }
    }

    internal static class Cases
    {
        // Unordered aggregate of modeled budgets and rounded Z extents in the
        // sealed 40-update diagnostic. Z is a hull measurement, not deck size.
        public static readonly (int n, int cap, float z)[] Histogram = {
            (5,44108,165.05f), (4,44440,172.88f), (1,44444,172.88f),
            (1,44780,148.62f), (4,44788,148.62f), (4,45064,164.03f),
            (1,45076,164.03f), (4,46420,177.93f), (1,46440,177.93f),
            (5,57352,235.27f), (4,60052,258.16f), (1,60136,258.16f),
            (4,60124,267.21f), (1,60168,267.21f)
        };
        public static Case[] Pressure(float aspect)
        {
            var cases = new List<Case>();
            foreach (var row in Histogram)
                for (int i = 0; i < row.n; i++)
                    cases.Add(new Case(257 + 1301 * cases.Count, row.cap, row.z, row.z * aspect));
            return cases.ToArray();
        }
        public static (string name, Case[] cases)[] Groups() => new[] {
            ("tiny", Enumerable.Range(0,512).Select(i => new Case(30+i,8,55,10)).ToArray()),
            ("short", Enumerable.Range(0,64).Select(i => new Case(800+i,128,148,17)).ToArray()),
            ("crowded", Enumerable.Range(0,6).Select(i => new Case(21+i,45000,8,4,0,true)).ToArray()),
            ("stacked", Enumerable.Range(0,6).Select(i => new Case(991+i,45000,160,20,7)).ToArray()),
            ("narrow", Pressure(.07f)),
            ("reference_scale", Pressure(.12f)),
            ("wide", Pressure(.20f))
        };
    }

    internal sealed class Stream
    {
        private readonly Random random;
        public int Draws { get; private set; }
        // Each proposal takes three synthetic draws. A successful pair takes
        // three more here. Actual initialization is not known to have this law.
        private readonly int[] tape;
        private int pending;
        public Stream(int seed, bool verify)
        {
            random = new Random(seed);
            if (verify) tape = new int[8];
        }
        public int Next()
        {
            int x = random.Next();
            if (tape != null) tape[pending++] = x;
            Draws++;
            return x;
        }
        public float Unit() => (float)(Next() * (1.0 / int.MaxValue));
        public bool Same(Stream other)
        {
            if (Draws != other.Draws || pending != other.pending) return false;
            for (int i = 0; i < pending; i++) if (tape[i] != other.tape[i]) return false;
            return true;
        }
        public void Clear() { pending = 0; }
    }

    internal sealed class Run
    {
        private readonly Case item;
        public readonly Stream Rng;
        public readonly Search Index;
        public readonly Positions Source = new Positions();
        public int Proposals, Pairs, LastPair;
        public long OrdinalSum;
        public Point Candidate;
        private readonly float sin,cos;
        public Run(Case item, Mode mode, bool verify)
        {
            this.item = item;
            Rng = new Stream(item.Seed, verify);
            Index = new Search(Source, mode);
            float angle = (item.Seed % 13 - 6) * .002f;
            sin = MathF.Sin(angle); cos = MathF.Cos(angle);
        }

        private Point Sample()
        {
            // Three adjoining synthetic boxes. Half the weight on the middle,
            // one quarter on each end. Nonuniform deck widths, local rotation
            // and a small origin translation exercise a world-space query.
            float choice = Rng.Unit();
            int section = choice < .25f ? -1 : choice < .75f ? 0 : 1;
            float side = item.Width * (section == 0 ? 1 : .74f);
            float longSize = item.Length * (section == 0 ? .5f : .25f);
            float x = .5f * side * (.025f + (.775f - .025f) * Rng.Unit());
            float y = 1.75f + section * item.Height;
            float z = section * .375f * item.Length + .5f * longSize * ((2f * Rng.Unit() - 1f) * 1.05f);
            if (item.Crowded) { x *= .05f; z *= .05f; }
            if (item.Height != 0) z -= section * .375f * item.Length;
            return new Point(.25f + cos * x + sin * z, y, -.25f + cos * z - sin * x);
        }

        public int Step()
        {
            Proposals++;
            Candidate = Sample();
            int id = Index.First(Candidate);
            OrdinalSum += id + 1;
            if (id < 0)
            {
                // Only the first position is tested. The second may overlap.
                Point mirror = Candidate.Mirror();
                Rng.Next(); Rng.Next(); Rng.Next();
                Index.AppendPair(Candidate, mirror);
                Pairs++;
                LastPair = Proposals;
            }
            return id;
        }

        public bool More => Proposals < item.Limit && Source.Count < item.Limit / 2;
    }
}
