// PERF-04. Main-thread-only accounting. The optional frame clock runs outside timed spans.
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Threading;

namespace AdmiralLab
{
    internal static class WindowsClock
    {
        [StructLayout(LayoutKind.Sequential)]
        internal struct Io {
            public ulong Reads, Writes, Other, ReadBytes, WriteBytes, OtherBytes;
        }

        [DllImport("kernel32.dll")] static extern IntPtr GetCurrentThread();
        [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
        [DllImport("kernel32.dll")] static extern bool GetThreadTimes(IntPtr t, out long created,
            out long exited, out long kernel, out long user);
        [DllImport("kernel32.dll")] static extern bool GetProcessIoCounters(IntPtr process, out Io io);

        internal static long Cpu() =>
            GetThreadTimes(GetCurrentThread(), out _, out _, out long k, out long u) ? k + u : -1;
        internal static Io Volume() {
            if (!GetProcessIoCounters(GetCurrentProcess(), out Io io)) throw new IOException("I/O counter");
            return io;
        }
    }

    internal sealed class FrameLedger
    {
        internal struct Span {
            public int Parent, State, Attempt, Limit, Flags, Result, Next, Reported, Frame0, Frame1;
            public string Kind, Nation;
            public long Start, Stop, Cpu0, Cpu1, Bytes0, Bytes1;
        }
        readonly Span[] rows;
        readonly int main;
        readonly Func<int> frame;
        long origin;
        WindowsClock.Io before;
        public int Count, Dropped, Errors, OffThread, Depth, Top;
        public bool Active, Ended;
#if MATCHED_OBSERVER
        // Diagnostic carrier only. Both arms share entry/exit, stack and wall
        // times. The thin arm omits thread CPU, allocation and frame samples.
        internal bool Thin;
        internal Action<int> ReplayRoot;
        internal int Roots;
#endif
        public FrameLedger(int capacity,Func<int> frameClock=null) {
            if (capacity < 1 || capacity > 200000) throw new ArgumentOutOfRangeException();
            main = Environment.CurrentManagedThreadId;
            frame = frameClock;
            rows = new Span[capacity];
        }
        public bool OnOwner() {
            if (Environment.CurrentManagedThreadId == main) return true;
            Interlocked.Increment(ref OffThread);
            return false;
        }
        public void Begin() {
            if (Active || Ended || !OnOwner()) throw new InvalidOperationException();
            before=WindowsClock.Volume();
            if (WindowsClock.Cpu() < 0) throw new IOException("CPU clock");
            origin=Stopwatch.GetTimestamp();
            Active=true;
        }
        public long Ticks => Stopwatch.GetTimestamp() - origin;
#if HULL_OBSERVER
        // Only the owner may read the current stack. Never expose or copy its buffer.
        internal ref readonly Span ActiveAncestor(int id) => ref rows[id-1];
#endif
        public int Enter(string kind, int state = -1, string nation = "-", int attempt = -1,
                         int limit = -1, int flags = 0) {
            if (!Active || !OnOwner()) return 0;
            if (Count >= rows.Length) { Dropped++; return 0; }
            int id = ++Count;
            ref Span r = ref rows[id-1];
            r.Parent = Top;
            Top = id;
            Depth++;
            r.Kind = kind;
            r.State = state;
            r.Nation = nation;
            r.Attempt = attempt;
            r.Limit = limit;
            r.Flags = flags;
#if MATCHED_OBSERVER
            if (r.Parent==0) ReplayRoot(++Roots);
            if (Thin) {
#if !PAIRED_CLOCKS
                r.Start = Stopwatch.GetTimestamp() - origin;
#endif
                return id;
            }
#endif
            r.Frame0 = frame==null ? -1 : frame();
            r.Bytes0 = GC.GetAllocatedBytesForCurrentThread();
            r.Cpu0 = WindowsClock.Cpu();
            r.Start = Stopwatch.GetTimestamp() - origin;
            return id;
        }
        public void Leave(int id, int result = -1, int next = -1, int reported = -1) {
            if (id == 0 || !OnOwner()) return;
#if PAIRED_CLOCKS
            // Both endpoints are zero sentinels, never elapsed measurements.
            long stamp = Thin ? origin : Stopwatch.GetTimestamp();
#else
            long stamp = Stopwatch.GetTimestamp();
#endif
            if (!Active || id != Top || id < 1 || id > Count) { Errors++; return; }
            ref Span r = ref rows[id-1];
            r.Stop = stamp - origin;
#if MATCHED_OBSERVER
            if (!Thin) {
#endif
            r.Cpu1 = WindowsClock.Cpu();
            r.Bytes1 = GC.GetAllocatedBytesForCurrentThread();
            r.Frame1 = frame==null ? -1 : frame();
#if MATCHED_OBSERVER
            }
#endif
            r.Next = next;
            r.Result = result;
            r.Reported = reported;
            if (r.Cpu0 < 0 || r.Cpu1 < r.Cpu0 || r.Stop < r.Start || r.Frame1 < r.Frame0) Errors++;
            Top = r.Parent;
            Depth--;
        }

        bool HasCompletedTurn() {
            // Rows are allocated at entry. The last entry may be a child of the final Turn.
            for (int i=Count-1; i>=0; --i)
                if (rows[i].Parent==0) return rows[i].Kind=="Turn" && rows[i].Result==0;
            return false;
        }

        // Finish on the first safe frame after MoveNext returns. Never do file I/O in a hook.
        public bool Finish(string folder, string mode, int slot, int year, int fromTurn, int toTurn,
                           bool complete, Action saveExit=null) {
            if (!Active || Ended || !OnOwner()) throw new InvalidOperationException();
            PassagePolicy.CheckPath(folder);
            foreach (var file in new[] {"slices.tsv","meta.json"}) {
                string target=Path.Combine(folder,file);
                if (File.Exists(target) || Directory.Exists(target))
                    throw new IOException("Refusing to mix trace outputs");
            }
            Active=false;
            Ended=true;
            long wall = Stopwatch.GetTimestamp() - origin;
            var after=WindowsClock.Volume();
            // No snapshot I/O inside the measured interval. Commit metadata only after
            // the exit receipt succeeds, so a failed or stale copy cannot appear complete.
            complete = complete && toTurn==fromTurn+1 && Depth==0 && Top==0 &&
                Errors==0 && OffThread==0 && Dropped==0 &&
                (mode=="idle" ? Count==0 : HasCompletedTurn());
#if CONSTRUCTION_OBSERVER
            // Preserve the measured prefix even if an independent arrival
            // guard rejects the autosave. An incomplete ledger cannot commit.
            if (complete) {
                try { saveExit?.Invoke(); }
                catch { complete=false; }
            }
#else
            if (complete) saveExit?.Invoke();
#endif
            using (var w = new StreamWriter(new FileStream(Path.Combine(folder,"slices.tsv"),
                       FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false))) {
                w.WriteLine("id\tparent\tkind\tnation\tstate\tattempt\tlimit\tflags\tstart\tstop\tcpu0\tcpu1\tbytes0\tbytes1\tresult\tnext\treported\tframe0\tframe1");
                for (int i=0; i<Count; i++) {
                    ref Span s = ref rows[i];
                    w.Write($"{i+1}\t{s.Parent}\t{s.Kind}\t{s.Nation}\t{s.State}\t{s.Attempt}\t{s.Limit}\t{s.Flags}");
                    w.Write($"\t{s.Start}\t{s.Stop}\t{s.Cpu0}\t{s.Cpu1}\t{s.Bytes0}\t{s.Bytes1}");
                    w.WriteLine($"\t{s.Result}\t{s.Next}\t{s.Reported}\t{s.Frame0}\t{s.Frame1}");
                }
            }
#if FINANCE_OBSERVER || CONSTRUCTION_OBSERVER
            var meta = new { schema=1, build=20510515, split=StudyRun.Split, mode,
#else
            var meta = new { schema=1, build=20510515, split="instrumented-timing-only", mode,
#endif
                frequency=Stopwatch.Frequency, count=Count, dropped=Dropped, errors=Errors,
                off_thread=OffThread, depth=Depth,
                complete,
                index=slot, year, from_turn=fromTurn, to_turn=toTurn, read_bytes=after.ReadBytes-before.ReadBytes,
                write_bytes=after.WriteBytes-before.WriteBytes, capture_ticks=wall };
            using var stream = new FileStream(Path.Combine(folder,"meta.json"),FileMode.CreateNew,FileAccess.Write);
            JsonSerializer.Serialize(stream,meta);
            return complete;
        }
    }
}
