using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;

namespace Admiral.DeckSearch
{
    internal static class Tests
    {
        public static long Assertions;
        private static void Require(bool pass, string diagnostic)
        {
            Assertions++;
            if (!pass) throw new InvalidOperationException(diagnostic);
        }

        // Independent expression using binary64 operands with explicit float
        // rounding after each native single operation. Fusing products or
        // reordering terms in the production predicate would change some ties.
        [MethodImpl(MethodImplOptions.NoInlining)]
        private static double F(double v) => (float)v;
        private static bool Oracle(Point p, Point q)
        {
            double x = F((double)p.X - q.X), y = F((double)p.Y - q.Y), z = F((double)p.Z - q.Z);
            double squared = F(F(F(y*y) + F(x*x)) + F(z*z));
            return F(Math.Sqrt(squared)) <= 3.625;
        }
        private static int First(Positions positions, Point q)
        {
            for (int n = 0; n < positions.Count; n++) if (Oracle(positions[n], q)) return n;
            return -1;
        }
        private static void Check(Positions prior, Point q, params Search[] tests)
        {
            int first = First(prior, q);
            foreach (var test in tests) Require(test.First(q) == first, "First blocking position differs");
        }

        private static void Thresholds()
        {
            Point zero = new Point(0,0,0);
            foreach (float d in new[]{MathF.BitDecrement(3.625f),3.625f,MathF.BitIncrement(3.625f)})
            {
                var l = new Positions();
                l.Append(zero);
                var index = new Search(l, Mode.Grid);
                foreach (var p in new[]{new Point(d,0,0), new Point(0,d,0), new Point(0,0,-d)})
                {
                    Require((index.First(p) == 0) == (d<=3.625f), "Inclusive cutoff changed");
                    Check(l,p,index);
                }
            }
            // Test the original float predicate at oblique boundaries in all
            // octants, including signed zero and negative cell boundaries.
            int wrongOrder = 0, doubleOnly = 0;
            var rnd = new Random(188);
            for (int i = 0; i < 16000; i++)
            {
                float z = (float)(rnd.NextDouble()*7.25 - 3.625);
                double radial = Math.Sqrt(Math.Max(0, 3.625 * 3.625 - (double)z*z));
                double angle = rnd.NextDouble()*2*Math.PI;
                float x = (float)(Math.Cos(angle)*radial), y = (float)(Math.Sin(angle)*radial);
                Point p = new Point(x,y,z);
                bool hits = Oracle(p,zero);
                Require(Point.Blocks(p,zero) == hits, "Oblique rounding changed");
                double sum = (double)x*x + (double)y*y + (double)z*z;
                if ((sum<=3.625*3.625) != hits) doubleOnly++;
                if (((float)Math.Sqrt((z*z+y*y)+x*x) <= 3.625f) != hits) wrongOrder++;
            }
            Require(wrongOrder > 0 && doubleOnly > 0,"Threshold tests cannot detect a bad replacement");
            foreach (float x in new[]{-1048576f,-8f,-4f,-0f,0f,4f,8f,1048576f})
            foreach (float c in new[]{MathF.BitDecrement(x), x, MathF.BitIncrement(x)})
            {
                var l = new Positions();
                l.Append(new Point(c,7,c));
                l.Append(new Point(c,0,c));
                var grid = new Search(l,Mode.Grid);
                foreach (float a in new[]{-4f,-3.625f,-float.Epsilon,0f,float.Epsilon,3.625f,4f})
                {
                    Check(l,new Point(c+a,0,c),grid);
                    Check(l,new Point(c,7,c-a),grid);
                }
            }
        }

        private static void Mutations(Mode mode)
        {
            var l = new Positions();
            var index = new Search(l,mode);
            Point a = new Point(7,0,2), b = a.Mirror(), q = new Point(8,0,2);
            Require(index.First(a) == -1, "Empty search");
            index.AppendPair(a,b);
            Require(index.First(a) == 0 && index.First(b) == 1, "Mirror omitted");
            // A later, closer point must not win over the earlier match.
            index.AppendPair(q, q.Mirror());
            Require(index.First(q) == 0, "Found nearest instead of first");
            l.Move(0,new Point(50,0,2));
            Require(index.First(q) == 2 && index.Fallbacks == 1, "Stale movement");
            index.AppendPair(b,q);
            Check(l,q,index);
            Require(index.Fallbacks == 2, "Stale append repaired an old index");
            index.Rebuild();
            l.Swap(1,2);
            Require(index.First(q) == 1 && index.Fallbacks == 3, "Stale order");
            index.Rebuild();
            l.Remove(1); l.Append(q);
            Check(l,q,index);
            Require(index.Fallbacks == 4, "Stale membership");
            l.Clear(); Check(l,q,index);
            l.Certify(false);
            index.Rebuild();
            index.AppendPair(a, b);
            Check(l,b,index);
            l.Certify(true);
            Check(l,b,index);
            Require(index.Fallbacks == 7, "Trust must be reacquired by rebuilding");
            index.Rebuild();
            Check(l,b,index);
            Require(index.Fallbacks == 7,"Failed rebuild");
            foreach (float special in new[]{float.PositiveInfinity,float.NegativeInfinity,float.NaN,
                                            float.MaxValue,1048577f})
            {
                int before = index.Fallbacks;
                Point bad = new Point(special,0,0);
                Check(l,bad,index);
                index.AppendPair(q,bad);
                Check(l,a,index);
                index.Rebuild();
                Check(l,q,index);
                Require(index.Fallbacks == before + 3,"Invalid coordinates entered cache");
                l.Clear(); index.Rebuild();
            }
            index.AppendPair(new Point(0,3,0),new Point(0,3,0));
            Require(index.First(new Point(0,3,0)) == 0, "Coincident items lost order");
            Require(index.First(new Point(0,8,0)) == -1,"Vertical separation ignored");
            l.Clear(); index.Rebuild();
            // Actual post-init positions may differ from the sampled mirror.
            index.AppendPair(a,new Point(21,0,7));
            Require(index.First(b) == -1 && index.First(new Point(21,0,7)) == 1,"Assumed mirrored result");
        }

        private static void CompactEdges()
        {
            var l = new Positions();
            for (int i = 0; i < 400; i++) l.Append(new Point(-60, i*5, -156));
            var dense = new Search(l,Mode.Adaptive);
            foreach (var p in new[]{new Point(-63.625f,0,-156),new Point(-60,1995,-159.625f),
                                    new Point(-64,1,-156),new Point(63,100,159)})
                Check(l,p,dense);
            Require(dense.Fallbacks == 0, "Inside compact window");
            Check(l,new Point(-65,1,-156),dense);
            Require(dense.Fallbacks == 1,"Unbounded compact lookup");
            dense.AppendPair(new Point(59,0,155),new Point(60,0,156));
            Check(l,new Point(60,0,156),dense);
            Require(dense.Fallbacks == 2, "Partial compact insert");
            dense.Rebuild();
            Check(l,new Point(60,0,156),dense);
            Require(dense.Fallbacks == 3, "Partial compact rebuild");
            var fresh = new Positions();
            var path = new Search(fresh,Mode.Adaptive);
            for (int j=0;j<16;j++) path.AppendPair(new Point(j,0,j),new Point(-j,0,j));
            for (int j=0;j<256;j++) Check(fresh,new Point(0,40,0),path);
            Require(path.Builds == 0 && path.Checks == 8192, "Premature adaptive build");
            Check(fresh,new Point(0,40,0),path);
            Require(path.Builds == 1 && path.Inserts == 32,"Missing adaptive build");
            fresh.Certify(false);
            Check(fresh,new Point(0,40,0),path);
            Require(path.Fallbacks==1,"Uncertified cached reads");
        }

        private static void RandomEdits()
        {
            var rng = new Random(4321);
            for (int i=0;i<80;i++)
            {
                var l = new Positions();
                Point P() => new Point((float)(rng.NextDouble()*200-100),
                                       (float)(rng.NextDouble()*12-6), (float)(rng.NextDouble()*180-90));
                for (int j=0; j<i; j++) l.Append(P());
                var grid = new Search(l,Mode.Grid);
                var flat = new Search(l,Mode.Flat);
                var dense = new Search(l,Mode.Adaptive);
                for (int j=0; j<160; j++)
                {
                    if (l.Count>0 && j%21 == 1) l.Move(rng.Next(l.Count),P());
                    if (j%17 == 0) l.Append(P());
                    if (j%7 == 0) { grid.Rebuild(); flat.Rebuild(); dense.Rebuild(); }
                    Point q = j%4 == 0 && l.Count>0 ? l[rng.Next(l.Count)] : P();
                    Check(l,q,grid,flat,dense);
                }
            }
        }

        public static void RunUnit()
        {
            Thresholds();
            Mutations(Mode.Flat);
            Mutations(Mode.Grid);
            Mutations(Mode.Adaptive);
            CompactEdges();
            RandomEdits();
            Require(Cases.Histogram.Sum(g=>g.n)==40 &&
                    Cases.Histogram.Sum(g=>g.n*g.cap)==2011896,"Different conditional histogram");
        }

        public static long Verify(Case[] batch)
        {
            long decisions = 0;
            foreach (Case c in batch)
            {
                var r = new Run(c,Mode.Original,true);
                var f = new Run(c,Mode.Flat,true);
                var g = new Run(c,Mode.Grid,true);
                var a = new Run(c,Mode.Adaptive,true);
                while (r.More)
                {
                    int original = r.Step();
                    int flat = f.Step();
                    int grid = g.Step();
                    int adaptive = a.Step();
                    Require(r.Candidate.SameBits(f.Candidate) && r.Candidate.SameBits(g.Candidate) && r.Candidate.SameBits(a.Candidate),
                            "Candidate bits changed");
                    Require(original == flat && original == grid && original == adaptive,"Divergent first match");
                    Require(r.Pairs == f.Pairs && r.Pairs == g.Pairs && f.More == r.More && g.More == r.More && a.More == r.More && r.Pairs == a.Pairs,
                            "Different completion or early exit");
                    Require(r.Rng.Same(f.Rng) && r.Rng.Same(g.Rng) && r.Rng.Same(a.Rng),"Draw count or value changed");
                    r.Rng.Clear(); f.Rng.Clear(); g.Rng.Clear(); a.Rng.Clear();
                    decisions++;
                }
                int next = r.Rng.Next();
                Require(next == f.Rng.Next() && next == g.Rng.Next() && next == a.Rng.Next(),"Different next random value");
                Require(f.Index.Fallbacks == 0 && g.Index.Fallbacks == 0 && a.Index.Fallbacks == 0, "Unexpected replay fallback");
                Require(r.Source.Count == g.Source.Count && r.Source.Count == f.Source.Count &&
                        r.Source.Count == 2*r.Pairs && a.Source.Count == r.Source.Count, "Wrong append count");
                for (int i=0; i<r.Source.Count; i++)
                    Require(r.Source[i].SameBits(f.Source[i]) && r.Source[i].SameBits(g.Source[i]) && r.Source[i].SameBits(a.Source[i]),
                            "Different final position bits or append order");
            }
            return decisions;
        }
    }
}
