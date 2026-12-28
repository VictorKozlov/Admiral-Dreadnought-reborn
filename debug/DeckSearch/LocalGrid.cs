// Compact optional grid. Bounds affect whether the fast path can be used,
// never the answer. A changed pose outside this window uses the original scan.
using System;

namespace Admiral.DeckSearch
{
    internal sealed class LocalGrid
    {
        private const int Width = 32, Height = 80;
        private readonly int[] first = new int[Width * Height];
        private readonly int[] last = new int[Width * Height];
        // Zero ends a chain. Nine consecutive links belong to a single item.
        private int[] next = new int[9 * 128 + 1];

        public bool Insert(int x, int z, int ordinal)
        {
            x += Width / 2;
            z += Height / 2;
            if (x < 1 || x >= Width-1 || z < 1 || z >= Height-1) return false;
            int start = checked(9 * ordinal + 1);
            if (start >= next.Length) Array.Resize(ref next, checked((next.Length-1)*2+1));
            int node = start;
            for (int j = z-1; j <= z+1; j++)
            for (int i = x-1; i <= x+1; i++)
            {
                int bucket = j * Width + i;
                int prev = last[bucket];
                if (prev == 0) first[bucket] = node;
                else next[prev] = node;
                last[bucket] = node++;
            }
            return true;
        }
        public bool TryFirst(int x, int z, Point q, Point[] packed, ref long checks, out int firstMatch)
        {
            firstMatch = -1;
            x += Width / 2;
            z += Height / 2;
            if ((uint)x >= Width || (uint)z >= Height) return false;
            for (int node = first[z * Width + x]; node != 0; node = next[node])
            {
                int n = (node-1)/9;
                checks++;
                if (Point.Blocks(packed[n], q))
                {
                    firstMatch = n;
                    return true;
                }
            }
            return true;
        }
    }
}
