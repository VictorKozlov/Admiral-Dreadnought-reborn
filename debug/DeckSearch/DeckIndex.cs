// PERF-18. Pure positions only. No Unity assemblies or game objects.
// A game adapter would need independent proof that reads are pure and the
// source cannot move behind its version. Never use a frame number as a lease.
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace Admiral.DeckSearch
{
    internal readonly struct Point
    {
        public readonly float X, Y, Z;
        public Point(float x, float y, float z) { X = x; Y = y; Z = z; }
        public Point Mirror() => new Point(-X, Y, Z);
        public bool SameBits(Point p) =>
            BitConverter.SingleToInt32Bits(X) == BitConverter.SingleToInt32Bits(p.X) &&
            BitConverter.SingleToInt32Bits(Y) == BitConverter.SingleToInt32Bits(p.Y) &&
            BitConverter.SingleToInt32Bits(Z) == BitConverter.SingleToInt32Bits(p.Z);

        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool Blocks(Point previous, Point trial)
        {
            // Vector3.Distance on the pinned path. Preserve both the order of
            // binary32 operations and the rounded root before the inclusive test.
            float x = previous.X - trial.X, y = previous.Y - trial.Y, z = previous.Z - trial.Z;
            float xx = x * x, yy = y * y, zz = z * z;
            float xy = yy + xx;
            float radius2 = xy + zz;
            return (float)Math.Sqrt((double)radius2) <= 3.625f;
        }

        public bool Indexable => float.IsFinite(X) && float.IsFinite(Y) && float.IsFinite(Z)
            && Math.Abs(X) <= 1048576f && Math.Abs(Z) <= 1048576f;
    }

    // Single owner. All application-mediated edits, including a swap that
    // leaves the size unchanged, invalidate every other view immediately.
    internal sealed class Positions
    {
        private readonly List<Point> points = new List<Point>();
        public long Version { get; private set; }
        public bool Stable { get; private set; } = true;
        public int Count => points.Count;
        public Point this[int n] => points[n];
        private void Change() { Version = checked(Version + 1); }
        public void Append(Point p) { Change(); points.Add(p); }
        public void Move(int n, Point p) { Change(); points[n] = p; }
        public void Remove(int n) { Change(); points.RemoveAt(n); }
        public void Clear() { Change(); points.Clear(); }
        public void Certify(bool stable) { Change(); Stable = stable; }
        public void Swap(int a, int b)
        {
            Change();
            Point x = points[a]; points[a] = points[b]; points[b] = x;
        }
        public int Original(Point trial, ref long checks)
        {
            for (int n = 0; n < points.Count; n++)
            {
                checks++;
                if (Point.Blocks(points[n], trial)) return n;
            }
            return -1;
        }
    }

    internal enum Mode { Original, Flat, Grid, Adaptive }

    internal sealed class Search
    {
        private readonly Positions source;
        private readonly Mode mode;
        private readonly Dictionary<(int, int),List<int>> buckets;
        private Point[] packed;
        private LocalGrid dense;
        private long startChecks;
        private long version;
        private int count;
        private bool valid;
        public long Checks;
        public int Fallbacks { get; private set; }
        public int Inserts { get; private set; }
        public int Builds { get; private set; }
        public Search(Positions source, Mode mode)
        {
            this.source = source ?? throw new ArgumentNullException(nameof(source));
            if (mode < Mode.Original || mode > Mode.Adaptive) throw new ArgumentOutOfRangeException(nameof(mode));
            this.mode = mode;
            if (mode == Mode.Original) return;
            if (mode == Mode.Adaptive)
            {
                // Defer all index allocation until the scalar work warrants it.
                if (source.Count > 0) Rebuild();
                else { valid = source.Stable; version = source.Version; }
                return;
            }
            packed = new Point[Math.Max(8, source.Count)];
            if (mode == Mode.Grid) buckets = new Dictionary<(int, int),List<int>>();
            Rebuild();
        }

        public void Rebuild()
        {
            if (mode == Mode.Original) return;
            Builds++;
            startChecks = Checks;
            valid = false;
            count = 0;
            buckets?.Clear();
            if (!source.Stable) return;
            if (mode == Mode.Adaptive)
            {
                dense = new LocalGrid();
                packed = new Point[Math.Max(128,source.Count)];
            }
            version = source.Version;
            for (int n = 0; n < source.Count; n++) if (!Insert(source[n])) return;
            valid = true;
        }

        // A 4 m cell is wider than the radius. A point outside the 3 by 3
        // neighbourhood differs by at least 4 on X or Z. Exact power-of-two
        // scaling, double floor (including negative subnormal inputs), bounded
        // integer coordinates. The broad phase performs no distance arithmetic.
        private static int Cell(float x) => (int)Math.Floor((double)x * .25);
        private bool Insert(Point p)
        {
            if (!p.Indexable) return false;
            if (count == packed.Length) Array.Resize(ref packed, checked(count * 2));
            packed[count] = p;
            if (dense != null && !dense.Insert(Cell(p.X),Cell(p.Z),count)) return false;
            if (buckets != null)
            {
                int x = Cell(p.X), z = Cell(p.Z);
                // Replicate at insertion. Each candidate touches one bucket,
                // whose entries remain in precisely the original order.
                for (int dx = -1; dx <= 1; dx++)
                for (int dz = -1; dz <= 1; dz++)
                {
                    var key = (x + dx, z + dz);
                    if (!buckets.TryGetValue(key, out var ids)) buckets.Add(key, ids = new List<int>(4));
                    ids.Add(count);
                }
            }
            count++;
            Inserts++;
            return true;
        }

        private bool Current => valid && source.Stable && version == source.Version && count == source.Count;

        public void AppendPair(Point actualFirst, Point actualSecond)
        {
            // Post-initialization positions are supplied explicitly. A caller
            // must not assume the initialized second still mirrors the first.
            bool update = Current;
            valid = false;
            source.Append(actualFirst);
            source.Append(actualSecond);
            if (update && mode == Mode.Adaptive && dense == null)
            {
                valid = actualFirst.Indexable && actualSecond.Indexable;
                version = source.Version;
                count = source.Count;
                return;
            }
            if (update && Insert(actualFirst) && Insert(actualSecond))
            {
                version = source.Version;
                valid = true;
            }
        }

        public int First(Point trial)
        {
            if (mode == Mode.Original) return source.Original(trial, ref Checks);
            if (!Current || !trial.Indexable)
            {
                Fallbacks++;
                return source.Original(trial, ref Checks);
            }
            if (mode == Mode.Adaptive)
            {
                if (dense == null)
                {
                    // Deliberate, fixed admission rule. A short job or a deck
                    // with only one pair pays no hash or index build cost.
                    if (count < 32 || Checks-startChecks < 8192)
                        return source.Original(trial, ref Checks);
                    Rebuild();
                }
                if (Current && dense.TryFirst(Cell(trial.X),Cell(trial.Z),trial,packed,ref Checks,out int id))
                    return id;
                Fallbacks++;
                return source.Original(trial, ref Checks);
            }
            if (mode == Mode.Flat)
            {
                for (int n = 0; n < count; n++)
                {
                    Checks++;
                    if (Point.Blocks(packed[n], trial)) return n;
                }
            }
            else if (buckets.TryGetValue((Cell(trial.X), Cell(trial.Z)), out var ids))
            {
                for (int i = 0; i < ids.Count; i++)
                {
                    int n = ids[i];
                    Checks++;
                    if (Point.Blocks(packed[n], trial)) return n;
                }
            }
            return -1;
        }
    }
}
