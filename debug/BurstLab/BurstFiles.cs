using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using Microsoft.Win32.SafeHandles;
using static AdmiralLab.BurstPolicy;

namespace AdmiralLab
{
    internal sealed class BurstFiles
    {
        internal BurstPolicy Plan {get; private set;}
        string folder,profile,request,requestHash,guard,issuedHash,beforeHash,assembly;
        FileStream source;
        int entries;
        bool verified,measured,stopped;
        internal string Folder => folder;
        string OpeningPath => Path.Combine(profile,"save_2.bin");
        internal bool Verified => verified;

        [StructLayout(LayoutKind.Sequential)]
        struct Details {
            public uint Attr,CreatedLo,CreatedHi,AccessLo,AccessHi,WriteLo,WriteHi;
            public uint Volume,SizeHi,SizeLo,Links,IndexHi,IndexLo;
        }
        [DllImport("kernel32.dll",SetLastError=true)]
        static extern bool GetFileInformationByHandle(SafeFileHandle handle,out Details details);
        [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true,ExactSpelling=true)]
        static extern bool CreateDirectoryW(string name,IntPtr security);

        static void Independent(string path,long max=67108864) {
            PassagePolicy.CheckPath(path);
            using var stream=File.OpenRead(path);
            Require(stream.Length>0 && stream.Length<=max &&
                    GetFileInformationByHandle(stream.SafeFileHandle,out var info) && info.Links==1);
        }
        static void Match(string path,string digest) {
            Independent(path);
            Require(PassagePolicy.Digest(path)==digest);
        }
        static bool Missing(string path) {
            PassagePolicy.CheckPath(Path.GetDirectoryName(path));
            try { File.GetAttributes(path); return false; }
            catch(FileNotFoundException) { return true; }
        }
        static void Empty(string dir) {
            PassagePolicy.CheckPath(dir);
            Require(!Directory.EnumerateFileSystemEntries(dir).Any());
        }
        static string Receipt(string path,BurstPolicy spec,string requestHash) {
            Independent(path,1024);
            using var json=JsonDocument.Parse(File.ReadAllBytes(path));
            var root=json.RootElement;
            var before=root.GetProperty("before").GetString();
            Require(root.EnumerateObject().Count()==3 && root.GetProperty("key").GetString()==spec.Key &&
                    root.GetProperty("request").GetString()==requestHash.ToLowerInvariant() &&
                    before!=null && before==before.ToLowerInvariant() &&
                    PassagePolicy.IsDigest(before.ToUpperInvariant()));
            return before.ToUpperInvariant();
        }
        void Grant() {
            Match(request,requestHash);
            Match(assembly,Plan.Assembly);
            string install=Path.GetDirectoryName(Path.GetDirectoryName(assembly));
            Require(Directory.GetFileSystemEntries(Path.GetDirectoryName(assembly)).Length==1);
            foreach(string extra in new[]{"Plugins","UserLibs"}) Empty(Path.Combine(install,extra));
            foreach(string extra in new[]{"ModeLab.run","AdmiralProbe.run","AdmiralPassages.mode"})
                Require(Missing(Path.Combine(install,"UserData",extra)));
            Match(Path.Combine(guard,"issued.json"),issuedHash);
            Match(Path.Combine(guard,"before","receipt.json"),beforeHash);
            Match(Path.Combine(guard,"input.bin"),Plan.Opening);
            Match(Path.Combine(guard,"before","settings.bin"),Plan.Settings);
            string grant=Path.Combine(guard,"process.txt");
            Independent(grant,160);
            using var process=Process.GetCurrentProcess();
            var line=FormattableString.Invariant($"{Plan.Key}|{process.Id}|{process.StartTime.ToUniversalTime().Ticks}|{requestHash}");
            Require(File.ReadAllBytes(grant).SequenceEqual(Encoding.ASCII.GetBytes(line)));
        }

#if BURST_CARRIER_TESTS
        internal static BurstFiles Synthetic(string root,string profile) => Open(root,profile);
#else
        internal static BurstFiles Admit(string install,string profile,string product) {
            var home=Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            Require(product==PassagePolicy.Product && PassagePolicy.PrivateLocation(install,profile,home)
                    && PassagePolicy.KnownBuild(install));
            return Open(install,profile);
        }
#endif
        static BurstFiles Open(string install,string profile) {
            string request=Path.Combine(install,"UserData","BurstLab.run");
            if(Missing(request))return null;
            Independent(request,260);
            var raw=File.ReadAllBytes(request);
            string hash=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(raw));
            var plan=Parse(raw);
            string parent=Directory.GetParent(install).FullName;
            string guard=Path.Combine(parent,"Tools","guard-"+plan.Key);
            string issued=Path.Combine(guard,"issued.json");
            string assembly=Path.Combine(install,"Mods","AdmiralBurst.dll");
#if !BURST_CARRIER_TESTS
            Require(PassagePolicy.SamePath(typeof(BurstFiles).Assembly.Location,assembly));
#endif
            Independent(issued,1024);
            var state=new BurstFiles {
                Plan=plan, profile=profile, request=request, requestHash=hash, guard=guard, assembly=assembly,
                issuedHash=PassagePolicy.Digest(issued), beforeHash=Receipt(issued,plan,hash),
                folder=Path.Combine(parent,"Evidence",plan.Key)
            };
            state.Grant();
            // Claim once per admitted process. No existing child, even an empty one, can be reused.
            Require(Missing(state.folder) && CreateDirectoryW(state.folder,IntPtr.Zero));
            state.Bytes("request.txt",raw);
            Match(Path.Combine(state.folder,"request.txt"),hash);
            return state;
        }
        internal void LockSource() {
            Require(source==null && !verified && !stopped);
            Independent(OpeningPath);
            source=new FileStream(OpeningPath,FileMode.Open,FileAccess.Read,FileShare.Read);
            Boundary();
        }
        internal void Boundary() {
            Require(source!=null && source.CanRead && !verified && !stopped);
            Grant();
            PassagePolicy.CheckPath(profile);
            Require(Directory.GetFileSystemEntries(profile,"save*").Length==1);
            Empty(Path.Combine(profile,"Designs"));
            Match(Path.Combine(profile,"settings.bin"),Plan.Settings);
            Match(OpeningPath,Plan.Opening);
            Match(Path.Combine(folder,"request.txt"),requestHash);
        }
        // Called only after the map and campaign identity have been matched.
        // Let the game's normal exit handle the private slot after measurement.
        internal void ConfirmWorld() {
            Boundary();
            source.Dispose();
            source=null;
            verified=true;
        }
        internal void CheckMeasuredSource() {
            Require(verified && !stopped);
            Grant();
            Match(Path.Combine(folder,"request.txt"),requestHash);
            Require(Directory.GetFileSystemEntries(profile,"save*").Length==1);
            Empty(Path.Combine(profile,"Designs"));
            Match(Path.Combine(profile,"settings.bin"),Plan.Settings);
            Match(OpeningPath,Plan.Opening);
        }
        void Bytes(string name,byte[] bytes) {
            PassagePolicy.CheckPath(folder);
            using var f=new FileStream(Path.Combine(folder,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read);
            f.Write(bytes);
            f.Flush(true);
        }
        internal void Json(string name,object value) {
            Require(!stopped && Path.GetFileName(name)==name && name.EndsWith(".json"));
            Bytes(name,JsonSerializer.SerializeToUtf8Bytes(value));
        }
        internal void Arrival() {
            Require(verified && !measured && !stopped);
            Grant();
            Independent(OpeningPath);
            Require(Directory.GetFileSystemEntries(profile,"save*").Length==1 &&
                    PassagePolicy.Digest(OpeningPath)!=Plan.Opening);
            byte[] data=File.ReadAllBytes(OpeningPath);
            Bytes("arrival.bin",data);
            Match(OpeningPath,PassagePolicy.Digest(Path.Combine(folder,"arrival.bin")));
            measured=true;
        }
        internal void Log(string name,string phase,int frame,long elapsed) {
            Require(!stopped && entries<16);
            PassagePolicy.CheckPath(folder);
            string path=Path.Combine(folder,"events.jsonl");
            if(entries>0) Independent(path);
            using var f=new FileStream(path,entries++==0?FileMode.CreateNew:FileMode.Append,
                                       FileAccess.Write,FileShare.Read);
            f.Write(JsonSerializer.SerializeToUtf8Bytes(new { name,phase,frame,elapsed_ms=elapsed }));
            f.WriteByte(10);
            f.Flush(true);
        }
        internal void Stop(string reason,long elapsed) {
            bool complete=reason=="complete";
            Require(!stopped && (!complete || (verified && measured)));
            stopped=true;
            Bytes("stop.json",JsonSerializer.SerializeToUtf8Bytes(new {
                schema=1,build=20510515,key=Plan.Key,arm=Plan.Arm,complete,reason,
                loaded=verified,measured,elapsed_ms=elapsed
            }));
        }
    }
}
