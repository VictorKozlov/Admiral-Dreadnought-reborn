using System;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using Microsoft.Win32.SafeHandles;
using static AdmiralLab.ModePlan;

namespace AdmiralLab
{
    // The adapter can only create evidence. It has no save writer or loader.
    internal sealed class ModeFiles
    {
        internal ModePlan Plan { get; private set; }
        string directory, profile, spec, specHash;
        string source => Path.Combine(profile,"save_1.bin");
        string other => Path.Combine(profile,"save_2.bin");
        string previous;
        [StructLayout(LayoutKind.Sequential)]
        struct Details {
            public uint Attr, CreatedLo, CreatedHi, AccessLo, AccessHi, WriteLo, WriteHi;
            public uint Volume, SizeHi, SizeLo, Links, IndexHi, IndexLo;
        }
        [DllImport("kernel32.dll",SetLastError=true)]
        static extern bool GetFileInformationByHandle(SafeFileHandle handle,out Details details);

        static void Independent(string path) {
            PassagePolicy.CheckPath(path);
            using var f=File.OpenRead(path);
            Require(GetFileInformationByHandle(f.SafeFileHandle,out var info) && info.Links==1,"linked input");
        }
        static bool VacantPath(string path) {
            PassagePolicy.CheckPath(Path.GetDirectoryName(path));
            try { File.GetAttributes(path);return false; }
            catch (FileNotFoundException) { return true; }
        }
        static void Verify(string path,string digest) {
            Independent(path);Require(PassagePolicy.Digest(path)==digest,"changed input "+Path.GetFileName(path));
        }
        internal bool Before() {
            Validate();
            Verify(Path.Combine(profile,"settings.bin"),Plan.Settings);
            return VacantPath(source) && Directory.GetFileSystemEntries(profile,"save*").Length==1;
        }
        internal void Validate() {
            Verify(spec,specHash);Verify(other,Plan.Other);
            PassagePolicy.CheckPath(directory);
            Require(Directory.GetFileSystemEntries(Path.Combine(profile,"Designs")).Length==0,"private designs");
        }
        internal static ModeFiles Open(string install,string saves,string product,bool counters) {
            var home=Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            Require(product==PassagePolicy.Product && PassagePolicy.PrivateLocation(install,saves,home)
                && PassagePolicy.KnownBuild(install),"private identity");
            PassagePolicy.CheckPath(saves);
            PassagePolicy.CheckPath(Path.Combine(saves,"Designs"));
            string request=Path.Combine(install,"UserData","ModeLab.run");
            if (VacantPath(request)) return null;
            Independent(request);
            Require(new FileInfo(request).Length<320,"request length");
            string hash=PassagePolicy.Digest(request);
            byte[] raw=File.ReadAllBytes(request);
            var p=Parse(Encoding.ASCII.GetString(raw),counters);
            string modDir=Path.Combine(install,"Mods"), assembly=Path.Combine(modDir,"AdmiralMode.dll");
            Verify(assembly,p.Assembly);
            Require(Directory.GetFileSystemEntries(modDir).Length==1,"other mods");
            foreach(string key in new[]{"Plugins","UserLibs"}) {
                var d=Path.Combine(install,key);
                PassagePolicy.CheckPath(d);
                Require(!Directory.EnumerateFileSystemEntries(d).Any(),"other plugins");
            }
            string parent=Directory.GetParent(install).FullName;
            string guard=Path.Combine(parent,"Tools","guard-"+p.Key);
            string issued=Path.Combine(guard,"issued.json"),grant=Path.Combine(guard,"process.txt");
            // No campaign actions merely because a previous process left a request installed.
            Independent(issued);
            using(var info=JsonDocument.Parse(File.ReadAllBytes(issued))) {
                var item=info.RootElement;
                Require(item.GetProperty("key").GetString()==p.Key &&
                    item.GetProperty("request").GetString()==hash.ToLowerInvariant(),"unissued test");
                Verify(Path.Combine(guard,"before","receipt.json"),
                       item.GetProperty("before").GetString().ToUpperInvariant());
            }
            Independent(grant);
            using(var process=System.Diagnostics.Process.GetCurrentProcess()) {
                string expected=FormattableString.Invariant(
                    $"{p.Key}|{process.Id}|{process.StartTime.ToUniversalTime().Ticks}|{hash}");
                Require(File.ReadAllText(grant,Encoding.ASCII)==expected,"other launch");
            }
            Verify(Path.Combine(guard,"mode-plan.json"),Registration);
            Verify(Path.Combine(guard,"before","settings.bin"),p.Settings);
            Verify(Path.Combine(guard,"before","save_2.bin"),p.Other);
            string dest=Path.Combine(parent,"Evidence",p.Key);
            Require(VacantPath(dest),"reused trial");
            Directory.CreateDirectory(dest);
            var result=new ModeFiles { Plan=p, directory=dest, profile=saves, spec=request, specHash=hash };
            result.Bytes("request.txt",raw);
            Verify(Path.Combine(dest,"request.txt"),hash);
            Require(result.Before(),"no empty private slot");
            return result;
        }
        internal string Capture(int month) {
            Validate();
            if (VacantPath(source)) return "missing";
            Independent(source);
            long n=new FileInfo(source).Length;
            Require(n>0 && n<=64L<<20,"save size");
            var hash=PassagePolicy.Digest(source);
            if (hash==previous) return "unchanged";
            var path="m"+month.ToString("00")+".bin";
            var value=File.ReadAllBytes(source);
            Require(value.Length==n,"changing save");
            Verify(source,hash);
            Bytes(path,value);
            Verify(Path.Combine(directory,path),hash);
            previous=hash;
            return "copied";
        }
        void Bytes(string name,byte[] value) {
            PassagePolicy.CheckPath(directory);
            using var f=new FileStream(Path.Combine(directory,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read);
            f.Write(value);f.Flush(true);
        }
        internal void Json(string name,object value) =>
            Bytes(name,JsonSerializer.SerializeToUtf8Bytes(value));
        int entries;
        internal void Log(object value) {
            Require(entries<512,"diagnostic limit");
            PassagePolicy.CheckPath(directory);
            string path=Path.Combine(directory,"events.jsonl");
            if (entries>0) Independent(path);
            using var f=new FileStream(path,entries++==0 ? FileMode.CreateNew : FileMode.Append,
                                       FileAccess.Write,FileShare.Read);
            f.Write(JsonSerializer.SerializeToUtf8Bytes(value)); f.WriteByte(10);
        }
    }
}
