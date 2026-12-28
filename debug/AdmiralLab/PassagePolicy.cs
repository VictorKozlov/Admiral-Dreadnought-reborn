using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace AdmiralLab
{
    public enum Trial { Disabled, Observe, SkipOpening }

    public static class PassagePolicy
    {
        // These hashes identify one local test product and one Steam build (20510515).
        public const string Product = "Admiral Dreadnoughts Test 188";
        public const string Game = "Ultimate Admiral Dreadnoughts";
        private const string Native = "BD1BD5DC13318348D13DE10CDB6B80DD0322E55ACCE88447C92BD7252262ACC8";
        private const string Metadata = "E98209DAF62B59EC0545784F6A0A5C216499BBB8C6A9A17D19BECB6D9A98BD7F";
        private const string Info = "90650B73909B89D5D11F3CA59C5666E161C7A231748B5DA5963887FFD4A29055";
        private const string Managers = "D9F4361E2003B45CD1B8F10E7F2C0133E585FD010A89BC6C114ACE2D9F2C21A3";

        public static Trial Parse(string value)
        {
            switch (value?.TrimEnd('\r', '\n'))
            {
                case "observe": return Trial.Observe;
                case "skip-opening": return Trial.SkipOpening;
                default: return Trial.Disabled;
            }
        }

        public static bool Matches(string native, string metadata, string info, string managers)
            => native == Native && metadata == Metadata && info == Info && managers == Managers;

        public static bool MaySkip(Trial mode, bool campaign, int index, int year, int turn,
                                   int number, bool hasMessage)
        {
            if (mode != Trial.SkipOpening || !campaign || !hasMessage || turn != 1 || number < 1)
                return false;
            return (index == 2 && year == 1940 && number <= 9)
                || (index == 1 && year == 1890 && number <= 7);
        }

        public static bool SamePath(string actual, string expected)
            => !string.IsNullOrEmpty(actual) && Path.IsPathFullyQualified(actual)
                && string.Equals(Path.TrimEndingDirectorySeparator(Path.GetFullPath(actual)),
                    Path.GetFullPath(expected), StringComparison.OrdinalIgnoreCase);

        public static bool PrivateLocation(string install, string saves, string home)
            => SamePath(install, Path.Combine(@"F:\AI Backup\Admiral Dreadnoughts\Playtest-188", Game))
                && SamePath(saves, Path.Combine(home, "AppData", "LocalLow", "Game Labs", Product));

        public static void CheckPath(string path)
        {
            for (var p = Path.GetFullPath(path); p != null; p = Path.GetDirectoryName(p))
                if ((File.GetAttributes(p) & FileAttributes.ReparsePoint) != 0)
                    throw new IOException("Linked test path");
        }

        public static string Digest(string path)
        {
            CheckPath(path);
            using var stream = File.OpenRead(path);
            using var hash = SHA256.Create();
            return Convert.ToHexString(hash.ComputeHash(stream));
        }

        public static bool IsDigest(string text) =>
            text != null && Regex.IsMatch(text, @"\A[0-9A-F]{64}\z", RegexOptions.CultureInvariant);

        public static string Label(string message)
        {
            if (string.IsNullOrWhiteSpace(message)) return "-";
            using var hash = SHA256.Create();
            return Convert.ToHexString(hash.ComputeHash(Encoding.UTF8.GetBytes(message)));
        }

        public static HashSet<string> AllowList(string[] lines, string opening, int year)
        {
            int size = year == 1940 ? 9 : year == 1890 ? 7 : 0;
            if (size == 0 || !IsDigest(opening) || lines.Length != size + 1 || lines[0] != opening)
                throw new InvalidDataException();
            var set = new HashSet<string>(StringComparer.Ordinal);
            for (int i = 1; i < lines.Length; i++)
                if (!IsDigest(lines[i]) || !set.Add(lines[i]))
                    throw new InvalidDataException();
            return set;
        }

        public static bool KnownBuild(string root)
        {
            var data = Path.Combine(root, Game + "_Data");
            return Matches(Digest(Path.Combine(root, "GameAssembly.dll")),
                           Digest(Path.Combine(data, "il2cpp_data", "Metadata", "global-metadata.dat")),
                           Digest(Path.Combine(data, "app.info")), Digest(Path.Combine(data, "globalgamemanagers")));
        }

        public static MethodInfo Notice(Type ui, Type vector)
        {
            if (ui.FullName != "Il2Cpp.Ui" || ui.Assembly.GetName().Name != "Assembly-CSharp"
                || vector.FullName != "UnityEngine.Vector3") return null;
            var m = ui.GetMethod("ReportCanalOpened",
                BindingFlags.Public | BindingFlags.Instance | BindingFlags.DeclaredOnly,
                null, new[] { typeof(string), vector }, null);
            if (m == null || m.ReturnType != typeof(void) || m.IsGenericMethod) return null;
            var args = m.GetParameters();
            return args.Length == 2 && args[0].ParameterType == typeof(string) && args[1].ParameterType == vector
                ? m : null;
        }
    }
}
