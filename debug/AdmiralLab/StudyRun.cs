// One-use diagnostic, for a single approved detached position in the private product.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Win32.SafeHandles;

namespace AdmiralLab
{
    // Ui.NextTurn(false) opens the progress window and sets nextTurnDelayed
    // to 2. UpdateWorld counts down to zero, resets it to -1, then asks the
    // controller for the iterator. Unity can run its first step before the
    // UI receives the coroutine handle. Never use that handle as admission.
    internal sealed class ManualStart
    {
        internal enum Signal { Request, Returned, Popup, Poll, Dispatch, First }
        internal enum Window { None, Progress, Other }
        enum Phase { Waiting, Requesting, Delayed, Verified, Scheduled, Running }
        Phase phase;
        int remaining=2;
        bool progressSeen;
        readonly bool idle;
        readonly IntPtr controller;
        IntPtr iterator;
        volatile bool failed;
        Signal lastSignal;
        Window lastWindow;
        int lastDelay;
        bool lastEligible;
        public bool Failed => failed;
        public bool Started => !Failed && phase==Phase.Running;
        public bool NeedsProof => !Failed && phase==Phase.Delayed;
        // Format outside the observation hooks, never include object identities.
        public string LastObservation => failed
            ? string.Join("/",phase.ToString(),lastSignal.ToString(),
                lastDelay.ToString(CultureInfo.InvariantCulture),lastWindow.ToString(),lastEligible?"1":"0")
            : null;

        public ManualStart(bool idle,IntPtr controller) {
            this.idle=idle;
            this.controller=controller;
            if (controller==IntPtr.Zero) Reject();
        }
        public void Reject() { failed=true; }
        public bool Owns(IntPtr owner) => !Failed && owner==controller;
        public bool AcceptStep(IntPtr owner,IntPtr instance,int state) {
            if (!idle && Owns(owner) && instance!=IntPtr.Zero) {
                if (phase==Phase.Scheduled && iterator==IntPtr.Zero && state==0) {
                    iterator=instance;
                    return true;
                }
                if (Started && iterator==instance && state>0) return true;
            }
            Reject();
            return false;
        }

        // The caller provides eligible=false for a continuation, stale or
        // foreign instance, changed position, pending decision or failed read.
        public void Observe(Signal signal,int delay,Window window,bool eligible,
                            bool running=false,bool sourceVerified=false) {
            if (Failed) return;
            lastSignal=signal;
            lastWindow=window;
            lastDelay=delay;
            lastEligible=eligible;
            if (Started && (signal==Signal.Poll || signal==Signal.Popup)) {
                // Never re-check the old finances after settlement has started.
                // A decision during the measured iterator invalidates the interval.
                if (window==Window.Other || (signal==Signal.Popup && window!=Window.Progress))
                    Reject();
                return;
            }
            if (!eligible || (running && signal!=Signal.First)) { Reject(); return; }
            switch (signal) {
                case Signal.Request:
                    if (phase==Phase.Waiting && delay==-1 && window==Window.None) {
                        phase=Phase.Requesting;
                        return;
                    }
                    break;
                case Signal.Popup:
                    // This signal describes the incoming window before Show.
                    if (phase==Phase.Requesting && !progressSeen && window==Window.Progress) {
                        progressSeen=true;
                        return;
                    }
                    break;
                case Signal.Returned:
                    if (phase==Phase.Requesting && progressSeen && delay==2 && window==Window.Progress) {
                        phase=Phase.Delayed;
                        return;
                    }
                    break;
                case Signal.Poll:
                    if (phase==Phase.Waiting && delay==-1 && window==Window.None) return;
                    if (phase==Phase.Delayed && window==Window.Progress && delay>=0 && delay<=remaining) {
                        remaining=delay;
                        if (delay>0) return;
                        if (sourceVerified) { phase=Phase.Verified; return; }
                    }
                    break;
                case Signal.Dispatch:
                    if (phase==Phase.Verified && delay==-1 && window==Window.Progress) {
                        phase=idle ? Phase.Running : Phase.Scheduled;
                        return;
                    }
                    break;
                case Signal.First:
                    if (phase==Phase.Scheduled && iterator!=IntPtr.Zero && delay==-1 && window==Window.Progress) {
                        phase=Phase.Running;
                        return;
                    }
                    break;
            }
            Reject();
        }
    }

    internal sealed class StudyRun
    {
        public string Key, Mode, Opening, Folder, Source, Evidence;
        public int Year, FromTurn, Length;
        public const int Slot = 2;
#if REFIT_PRESSURE
#if SECTION_OBSERVER
        public const string Version="0.9.1", Split="instrumented-timing-only";
#elif HULL_OBSERVER
        public const string Version="0.9.0", Split="instrumented-timing-only";
#else
        public const string Version="0.6.1", Split="instrumented-timing-only";
#endif
        public RefitPressure Pressure;
#elif FINANCE_OBSERVER
#if TRANSPORT_PILOT
        public const string Version="0.7.6", Split="instrumented-finance-only";
#elif CONTROLLED_TRANSPORT
        public const string Version="0.7.5", Split="instrumented-finance-only";
#elif EXPENSE_OPERANDS
        public const string Version="0.7.3", Split="instrumented-finance-only";
#elif INVOICE_OBSERVER
        public const string Version="0.7.2", Split="instrumented-finance-only";
#else
        public const string Version="0.7.1", Split="instrumented-finance-only";
#endif
        public FinanceObserver Finance;
#elif CONSTRUCTION_OBSERVER
        public const string Version="0.8.0", Split="instrumented-construction-only";
        public readonly ConstructionLedger Construction=new ConstructionLedger();
        string approved;
        void VerifyConstructionInput() {
            if (approved==null || new FileInfo(approved).Length!=2204681)
                throw new InvalidDataException("Missing April registration");
            Verify(approved,Opening);
        }
#else
        public const string Version="0.5.2", Split="instrumented-timing-only";
#endif
        public object Notice { get; private set; }
        public int NoticeSteps { get; set; }
        public void RecordNotice(TerminalNotice record,int total) {
            if (Mode!="notice" || Closed || Length!=1 || current==null || Notice!=null || Completed!=0)
                throw new InvalidOperationException("Unexpected terminal notice");
            Notice=record.Receipt(total);
            NoticeSteps=record.Reached;
        }
        public const int Build=20510515;
        public int Completed { get; private set; }
        public bool Pending { get; private set; }
        public bool Closed { get; private set; }
        public string LastExit { get; private set; }
        // A value copy keeps admitted data independent of later Unity changes.
        // Native instance addresses are checked only in memory, never serialized.
        public struct Reading {
            public IntPtr Controller, Player;
            public int Index, Year, Turn, Difficulty, Designs, Shared, Events;
            public bool Historical, Human;
            public string Nation;
            public float Cash, Tech, Training, Transport, Capacity, Funding;
        }
        Reading admitted, last, exit;
        string current, inputHash, exitHash, reportHash, candidate, requestHash;
        long sourceLength, sourceWrite;
        readonly HashSet<string> observed = new HashSet<string>();
        readonly Dictionary<string,string> previous = new Dictionary<string,string>();
        [StructLayout(LayoutKind.Sequential)]
        struct FileDetails {
            public uint Attr, CreateLo, CreateHi, AccessLo, AccessHi, WriteLo, WriteHi;
            public uint Volume, SizeHi, SizeLo, Links, IndexHi, IndexLo;
        }
        [DllImport("kernel32.dll",SetLastError=true)]
        static extern bool GetFileInformationByHandle(SafeFileHandle handle,out FileDetails info);
        public static void Independent(string path) {
            PassagePolicy.CheckPath(path);
            using var file=File.OpenRead(path);
            if (!GetFileInformationByHandle(file.SafeFileHandle,out var info) || info.Links!=1)
                throw new IOException("Non-independent input");
        }
        public static StudyRun Parse(string command) {
            if (string.IsNullOrEmpty(command) || command.Length>192)
                throw new InvalidDataException("Missing or oversized run");
            if (command.EndsWith("\r\n",StringComparison.Ordinal)) command=command.Substring(0,command.Length-2);
            else if (command.EndsWith("\n",StringComparison.Ordinal)) command=command.Substring(0,command.Length-1);
            string[] f=command.Split('|');
#if CONSTRUCTION_OBSERVER
            if (f.Length!=8 || !Regex.IsMatch(f[0],@"\AC0(?!00)[0-9]{2}\z") ||
                f[1]!="notice" || f[2]!="manual" || f[3]!="1920" || f[4]!="3" || f[5]!="1" ||
                !PassagePolicy.IsDigest(f[6]) || f[7]!="construction")
                throw new InvalidDataException("Private construction request only");
            return new StudyRun {Key=f[0],Mode=f[1],Year=1920,FromTurn=3,Length=1,Opening=f[6]};
#else
#if REFIT_PRESSURE
#if HULL_OBSERVER
#if SECTION_OBSERVER
            if (f.Length!=9 || f[8]!="sections" || (f[7]!="nine-trace" && f[7]!="control-trace"))
                throw new InvalidDataException("Explicit section observation required");
#else
            if (f.Length!=9 || f[8]!="hull" || (f[7]!="nine-trace" && f[7]!="control-trace"))
                throw new InvalidDataException("Explicit hull observation required");
#endif
            f=f.Take(8).ToArray();
#endif
            if (f.Length!=8 || !Regex.IsMatch(f[0],@"\AR0(?!00)[0-9]{2}\z") ||
                f[1]!="notice" || f[5]!="1") throw new InvalidDataException("Private refit request only");
            var pressure=new RefitPressure(f[7]);
            f=f.Take(7).ToArray();
#elif FINANCE_OBSERVER
            if (f.Length!=8 ||
#if TRANSPORT_PILOT
                f[0]!="Q008" || f[1]!="notice" || f[2]!="pilot" || f[5]!="1" || f[7]!="expense-shortage")
#elif CONTROLLED_TRANSPORT
                f[0]!="Q007" || f[1]!="notice" || f[5]!="1" || f[7]!="expense-shortage")
#elif EXPENSE_OPERANDS
                f[0]!="Q005" || f[1]!="notice" || f[5]!="1" || f[7]!="expense-operands")
#else
                !Regex.IsMatch(f[0],@"\AQ0(?!00)[0-9]{2}\z") ||
#if INVOICE_OBSERVER
                f[1]!="notice" || f[5]!="1" || f[7]!="invoices")
#else
                f[1]!="notice" || f[5]!="1" || f[7]!="finance")
#endif
#endif
                throw new InvalidDataException("Private finance request only");
            f=f.Take(7).ToArray();
#if TRANSPORT_PILOT
            f[2]="manual"; // Continue with the same bounded campaign controls.
#endif
#endif
            // Only the game's normal save picker and turn controls may drive the campaign.
            // Reject retired requests before creating evidence or attaching any observer.
            if (f.Length!=7 || !Regex.IsMatch(f[0],@"\A[PQR][0-9]{3}\z") ||
                !(new[]{"idle","edges","trace","detail","notice"}).Contains(f[1]) ||
                (f[1]=="notice" && f[5]!="1") ||
                f[2]!="manual" || f[3]!="1940" ||
                f[4]!="0" ||
                !Regex.IsMatch(f[5],@"\A([1-9]|[12][0-9]|30)\z") ||
                int.Parse(f[4])+int.Parse(f[5])>30 || !PassagePolicy.IsDigest(f[6]))
                throw new InvalidDataException("Invalid bounded run");
            return new StudyRun {Key=f[0],Mode=f[1],Year=int.Parse(f[3]),
#if REFIT_PRESSURE
                Pressure=pressure,
#elif FINANCE_OBSERVER
                Finance=new FinanceObserver(),
#endif
                FromTurn=int.Parse(f[4]),Length=int.Parse(f[5]),Opening=f[6]};
#endif
        }
        public static StudyRun Prepare(string install,string saves,string product) {
            if (!PassagePolicy.PrivateLocation(install,saves,
                    Environment.GetFolderPath(Environment.SpecialFolder.UserProfile))
                || product!=PassagePolicy.Product || !PassagePolicy.KnownBuild(install))
                throw new InvalidDataException("Wrong test profile or build");
            PassagePolicy.CheckPath(saves);
            var dir=Path.Combine(install,"Mods");
            PassagePolicy.CheckPath(dir);
            if (Directory.GetFiles(dir,"*.dll").Length!=1 || !File.Exists(Path.Combine(dir,"AdmiralProbe.dll")))
                throw new InvalidDataException("Uncontrolled plugin set");
            string spec=Path.Combine(install,"UserData","AdmiralProbe.run");
            if (!File.Exists(spec)) return null;
            Independent(spec);
            if (new FileInfo(spec).Length>192) throw new InvalidDataException("Unexpected run command");
            string commandHash=PassagePolicy.Digest(spec);
            var plan=Parse(File.ReadAllText(spec));
            plan.Source=Path.Combine(saves,"save_2.bin");
            var root=Directory.GetParent(install);
#if CONSTRUCTION_OBSERVER
            plan.approved=Path.Combine(root.Parent.FullName,"Logs","construction-480","april.bin");
            plan.VerifyConstructionInput();
#else
#if CONTROLLED_TRANSPORT
            var opening=Path.Combine(root.Parent.FullName,"Logs","transport-payment-786","c02-shortage.bin");
#else
            var opening=Path.Combine(root.Parent.FullName,"Logs","timing-180","c02-opening.bin");
#endif
            Independent(opening);
            if (PassagePolicy.Digest(opening)!=plan.Opening)
                throw new InvalidDataException("Unapproved opening");
#endif
            plan.Evidence=Path.Combine(root.FullName,"Evidence");
            plan.Folder=Path.Combine(plan.Evidence,plan.Key);
            PassagePolicy.CheckPath(plan.Evidence);
            if (!plan.SourceMatches() || Directory.Exists(plan.Folder) || File.Exists(plan.Folder))
                throw new InvalidDataException("Missing test input or reused key");
            Directory.CreateDirectory(plan.Folder);
            PassagePolicy.CheckPath(plan.Folder);
            CopyVerified(spec,Path.Combine(plan.Folder,"request.txt"),commandHash);
            plan.requestHash=commandHash;
            return plan;
        }
        string SingleSaveDigest() {
            var files=Directory.GetFileSystemEntries(Path.GetDirectoryName(Source),"save*");
            Independent(Source);
            return files.Length==1 && PassagePolicy.SamePath(files[0],Source)
                ? PassagePolicy.Digest(Source) : null;
        }
        public bool SourceMatches() => SingleSaveDigest()==Opening;
        // The offline reader additionally checks all individual phases.
        public static void CheckTimer(string report,int milliseconds) {
            if (milliseconds<=0 || report==null ||
                !report.StartsWith("[NextTurn]: Date: ",StringComparison.Ordinal) ||
                report.IndexOf("[NextTurn]",1,StringComparison.Ordinal)>=0 ||
                report.IndexOf("\nTotal:",StringComparison.Ordinal)!=report.LastIndexOf("\nTotal:",StringComparison.Ordinal) ||
                !report.TrimEnd('\r','\n').EndsWith("\nTotal: "+
                    milliseconds.ToString(CultureInfo.InvariantCulture)+"ms",
                    StringComparison.Ordinal))
                throw new InvalidDataException("Missing or inconsistent turn timer");
        }
        public string ReadOpening(int turn) {
#if CONSTRUCTION_OBSERVER
            VerifyConstructionInput();
#endif
            if (Closed || Pending || current!=null || turn!=FromTurn+Completed || turn>=FromTurn+Length)
                throw new InvalidDataException("Out of sequence");
            if (requestHash!=null) Verify(Path.Combine(Folder,"request.txt"),requestHash);
            foreach (var file in previous) Verify(file.Key,file.Value);
            string digest=SingleSaveDigest();
            if (digest==null || digest!=(Completed==0 ? Opening : LastExit))
                throw new InvalidDataException("Unverified turn input");
            return digest;
        }
        static string Fingerprint(string path) {
            Independent(path);
            return PassagePolicy.Digest(path);
        }
        static void Verify(string path,string expected) {
            if (Fingerprint(path)!=expected) throw new InvalidDataException("Evidence changed");
        }
        string CopyExit(string folder,string before) {
            string digest=SingleSaveDigest();
            if (!PassagePolicy.IsDigest(before) || digest==null || digest==before ||
                digest==Opening || observed.Contains(digest))
                throw new InvalidDataException("Missing or stale autosave");
            CopyVerified(Source,Path.Combine(folder,"exit.bin"),digest);
            return digest;
        }
        static void Write(string path,byte[] bytes) {
            PassagePolicy.CheckPath(Path.GetDirectoryName(Path.GetFullPath(path)));
            using var file=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None);
            file.Write(bytes);
        }
        string WriteReading(string name,Reading r,string opening,string digest=null) {
            string path=Path.Combine(current,name);
            var data=new Dictionary<string,object> {
                {"schema",2},{"build",Build},{"split",Split},{"mode",Mode},{"index",r.Index},
                {"year",r.Year},{"turn",r.Turn},{"player",r.Nation},{"designs",r.Designs},
                {"difficulty",r.Difficulty},{"shared",r.Shared},{"historical",r.Historical},
                {"cash",r.Cash},{"events",r.Events},{"tech_percent",r.Tech},
                {"training",r.Training},{"transport",r.Transport},{"capacity",r.Capacity},
                {"army_funding_percent",r.Funding},{"opening",opening}
            };
            if (digest!=null) data.Add("digest",digest);
            Write(path,JsonSerializer.SerializeToUtf8Bytes(data));
            return Fingerprint(path);
        }
        void Require(Reading r,int turn) {
#if CONSTRUCTION_OBSERVER
            if (r.Controller==IntPtr.Zero || r.Player==IntPtr.Zero || !r.Human || r.Nation!="italy" ||
                r.Index!=Slot || r.Year!=1920 || r.Turn!=turn || r.Difficulty!=1 || r.Designs!=1 ||
                r.Shared!=1 || r.Historical || r.Events<0 || !float.IsFinite(r.Cash) ||
                r.Tech!=50f || r.Training!=.25f || r.Transport!=.2548842430114746f ||
                !float.IsFinite(r.Capacity) || r.Capacity<0 || r.Capacity>2 || r.Funding!=100f)
#else
            if (r.Controller==IntPtr.Zero || r.Player==IntPtr.Zero || !r.Human || r.Nation!="germany" ||
                r.Index!=Slot || r.Year!=Year || r.Turn!=turn || r.Difficulty!=0 || r.Designs!=1 ||
                r.Shared!=1 || r.Historical || r.Events<0 || !float.IsFinite(r.Cash) ||
                r.Tech!=50f || r.Training!=.25f || r.Transport!=0f || !float.IsFinite(r.Capacity) ||
                r.Capacity<0 || r.Capacity>2 || !float.IsFinite(r.Funding) || r.Funding<25 || r.Funding>100)
#endif
                throw new InvalidDataException("Incompatible campaign state");
        }
        static bool SameSession(Reading a,Reading b) =>
            a.Controller==b.Controller && a.Player==b.Player;
        static bool SameOpening(Reading a,Reading b) =>
            SameSession(a,b) && a.Cash==b.Cash && a.Capacity==b.Capacity && a.Funding==b.Funding;

        // Return null on a valid but blocked opening. The caller must stop.
        public string BeginMonth(Reading r) {
            Require(r,FromTurn+Completed);
#if CONSTRUCTION_OBSERVER
            if (Completed!=0 || r.Cash!=7787338240f || r.Capacity!=.9959357380867004f)
                throw new InvalidDataException("Unregistered April position");
            string before=ReadOpening(r.Turn);
#else
            string before=ReadOpening(r.Turn);
#if CONTROLLED_TRANSPORT
            const float openingCapacity=.99f;
#else
            const float openingCapacity=1f;
#endif
            if (Completed==0 ? r.Cash!=5057259520f || r.Capacity!=openingCapacity || r.Funding!=100f :
                               !SameOpening(r,last))
                throw new InvalidDataException("Opening does not match previous boundary");
#endif
            if (r.Events!=0) { Pending=true; return null; }
            admitted=r;
            var source=new FileInfo(Source);
            sourceLength=source.Length;
            sourceWrite=source.LastWriteTimeUtc.Ticks;
            current=Output(r.Turn+1);
            inputHash=WriteReading("input.json",r,before);
            return current;
        }
        // Pure controller validation, safe to repeat in the admission callbacks.
        public bool SameState(Reading r) {
            if (Closed || current==null || candidate!=null) throw new InvalidOperationException();
            Require(r,admitted.Turn);
            if (!SameOpening(r,admitted)) throw new InvalidDataException("Changed before turn");
            if (r.Events!=0) Pending=true;
            return !Pending;
        }
        // File checks belong on the update loop before dispatch, never in a hook.
        public bool StillReady(Reading r,bool verifySource=false) {
            if (!SameState(r)) return false;
            // A cheap check only during the human wait. Never hash a save inside
            // the turn hooks. Full digests are checked at both boundaries.
            var source=new FileInfo(Source);
            if (source.Length!=sourceLength || source.LastWriteTimeUtc.Ticks!=sourceWrite ||
                (source.Attributes & FileAttributes.ReparsePoint)!=0)
                throw new InvalidDataException("Source changed while armed");
            if (verifySource) {
#if CONSTRUCTION_OBSERVER
                VerifyConstructionInput();
#endif
                if (SingleSaveDigest()!=(LastExit ?? Opening))
                    throw new InvalidDataException("Opening changed before dispatch");
                Verify(Path.Combine(current,"input.json"),inputHash);
                if (requestHash!=null) Verify(Path.Combine(Folder,"request.txt"),requestHash);
                foreach (var file in previous) Verify(file.Key,file.Value);
            }
            return true;
        }
        public void SaveArrival(Reading r,string report,int milliseconds) {
            if (Closed || Pending || current==null || candidate!=null) throw new InvalidOperationException();
            Require(r,admitted.Turn+1);
            if (!SameSession(r,admitted)) throw new InvalidDataException("Switched campaign");
            CheckTimer(report,milliseconds);
            const string header="[NextTurn]: Date: ";
            string label=report.Substring(header.Length,report.IndexOf('\n')-header.Length).TrimEnd('\r');
            if (!DateTime.TryParseExact(label,"M/d/yyyy",CultureInfo.InvariantCulture,DateTimeStyles.None,out var date)
                || date!=new DateTime(Year,1,1).AddMonths(admitted.Turn))
                throw new InvalidDataException("Unexpected turn date");
            Verify(Path.Combine(current,"input.json"),inputHash);
            string before=LastExit ?? Opening;
            candidate=CopyExit(current,before);
            string phases=Path.Combine(current,"phases.txt");
            Write(phases,Encoding.UTF8.GetBytes(report));
            reportHash=Fingerprint(phases);
            exitHash=WriteReading("exit.json",r,before,candidate);
            exit=r;
        }
        // Only the ledger's completed receipt can admit the next opening.
        public void CommitMonth() {
#if CONSTRUCTION_OBSERVER
            VerifyConstructionInput();
            if (!Construction.Complete) throw new InvalidOperationException("Incomplete construction sample");
#endif
            if (Mode=="notice" && Notice==null) throw new InvalidOperationException("Missing notice proof");
            if (Closed || candidate==null || exitHash==null) throw new InvalidOperationException();
            string meta=Path.Combine(current,"meta.json");
            string metaHash=Fingerprint(meta);
            using var doc=JsonDocument.Parse(File.ReadAllBytes(meta));
            var m=doc.RootElement;
            if (m.GetProperty("schema").GetInt32()!=1 || !m.GetProperty("complete").GetBoolean() ||
                m.GetProperty("build").GetInt32()!=Build || m.GetProperty("split").GetString()!=Split ||
                m.GetProperty("mode").GetString()!=Mode || m.GetProperty("index").GetInt32()!=Slot ||
                m.GetProperty("year").GetInt32()!=Year || m.GetProperty("from_turn").GetInt32()!=admitted.Turn ||
                m.GetProperty("to_turn").GetInt32()!=exit.Turn || SingleSaveDigest()!=candidate)
                throw new InvalidDataException("Incomplete month receipt");
            var files=new Dictionary<string,string> {
                {"input.json",inputHash},{"phases.txt",reportHash},{"exit.json",exitHash},
                {"exit.bin",candidate},{"meta.json",metaHash},{"slices.tsv",Fingerprint(Path.Combine(current,"slices.tsv"))}
            };
            previous.Clear();
            foreach (var pair in files) {
                string path=Path.Combine(current,pair.Key);
                Verify(path,pair.Value);
                previous.Add(path,pair.Value);
            }
            observed.Add(candidate);
            LastExit=candidate;
            last=exit;
            Pending=exit.Events!=0;
            Completed++;
            current=candidate=inputHash=exitHash=reportHash=null;
        }
        public void Close(string reason,string rejection=null) {
            if (Closed) throw new InvalidOperationException("Already stopped");
            if (string.IsNullOrWhiteSpace(reason) || (rejection!=null &&
                (reason=="limit" || reason=="pending decisions" && current==null)) || (reason=="limit" &&
                (Completed!=Length || current!=null || Pending)))
                throw new InvalidDataException("Unsupported stop reason");
            Closed=true;
            PassagePolicy.CheckPath(Folder);
            string stop=Path.Combine(Folder,"stop.txt"), proof=Path.Combine(Folder,"observer.json");
            if (File.Exists(stop) || Directory.Exists(stop) || File.Exists(proof) || Directory.Exists(proof))
                throw new IOException("Existing stop evidence");
            Write(stop,Encoding.UTF8.GetBytes(reason));
            Write(proof,JsonSerializer.SerializeToUtf8Bytes(new {
                schema=2,version=Version,build=Build,split=Split,key=Key,mode=Mode,index=Slot,
                year=Year,from_turn=FromTurn,requested=Length,completed=Completed,reason,
                interrupted=reason=="interrupted",opening=Opening,last_exit=LastExit,rejection,
#if REFIT_PRESSURE
                pressure=Pressure.Receipt(),
#if HULL_OBSERVER
                hull=HullObserver.Session.Receipt(),
#if SECTION_OBSERVER
                sections=SectionObserver.Session.Receipt(),
#endif
#endif
#elif FINANCE_OBSERVER
                finance=Completed==1 ? Finance.Receipt() : null,
#if INVOICE_OBSERVER
                invoices=Completed==1 ? Finance.Invoices.Report() : null,
#if EXPENSE_OPERANDS
                expense_operands=Completed==1 ? Finance.Operands.Report() : null,
#endif
#endif
#elif CONSTRUCTION_OBSERVER
                construction=Completed==1 ? Construction.Receipt() : null,
#endif
                notice=Completed==1 && Mode=="notice" ? Notice : null,notice_steps=NoticeSteps
            }));
        }
        public string Output(int n) {
            if (n<=FromTurn || n>FromTurn+Length) throw new InvalidOperationException("Outside run");
            PassagePolicy.CheckPath(Folder);
            string path=Path.Combine(Folder,"m"+n.ToString("000",CultureInfo.InvariantCulture));
            if (Directory.Exists(path)) throw new IOException("Repeated observation");
            Directory.CreateDirectory(path);
            PassagePolicy.CheckPath(path);
            return path;
        }

        public static void CopyVerified(string src,string target,string expected=null) {
            Independent(src);
            PassagePolicy.CheckPath(Path.GetDirectoryName(Path.GetFullPath(target)));
            string digest=PassagePolicy.Digest(src);
            if (expected!=null && digest!=expected) throw new IOException("Snapshot changed before copy");
            File.Copy(src,target,false);
            if (digest!=PassagePolicy.Digest(target) || digest!=PassagePolicy.Digest(src))
                throw new IOException("Snapshot changed during copy");
        }
    }
}
