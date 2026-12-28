using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using HarmonyLib;
using Il2Cpp;
using MelonLoader;
using UnityEngine;

[assembly: MelonInfo(typeof(AdmiralLab.PassageTrial), "Admiral passage trial", "0.2.0", "Admiral lab")]
[assembly: MelonGame("Game Labs", AdmiralLab.PassagePolicy.Product)]

namespace AdmiralLab
{
    public sealed class PassageTrial : MelonMod
    {
        private static Trial mode;
        private static StreamWriter journal;
        private static readonly Stopwatch Clock = Stopwatch.StartNew();
        private static int count;
        private static int skipped;
        private static int expectedYear;
        private static HashSet<string> eligible = new HashSet<string>();
        private static int samples;
        private static long inspectAt = -1;
        private static Ui lastUi;

        private static void Record(string row)
        {
            journal.WriteLine(Clock.ElapsedMilliseconds + "\t" + row);
            journal.Flush();
        }

        public override void OnInitializeMelon()
        {
            try
            {
                var install = Path.GetDirectoryName(Environment.ProcessPath);
                var saves = Application.persistentDataPath;
                if (!PassagePolicy.PrivateLocation(install, saves,
                       Environment.GetFolderPath(Environment.SpecialFolder.UserProfile))
                    || Application.productName != PassagePolicy.Product || !PassagePolicy.KnownBuild(install))
                    throw new InvalidDataException("Wrong test profile or build");
                PassagePolicy.CheckPath(saves);
                var config = Path.Combine(install, "UserData", "AdmiralPassages.mode");
                if (!File.Exists(config)) return;
                PassagePolicy.CheckPath(config);
                if (new FileInfo(config).Length > 32) return;
                var requested = PassagePolicy.Parse(File.ReadAllText(config));
                if (requested == Trial.Disabled) return;
                var input = Path.ChangeExtension(config, ".input");
                PassagePolicy.CheckPath(input);
                var fields = File.ReadAllLines(input);
                if (fields.Length != 2 || !PassagePolicy.IsDigest(fields[1]) ||
                    (fields[0] != "1940" && fields[0] != "1890")) throw new InvalidDataException();
                expectedYear = int.Parse(fields[0]);
                var opening = Path.Combine(saves, expectedYear == 1940 ? "save_2.bin" : "save_1.bin");
                if (PassagePolicy.Digest(opening) != fields[1]) throw new InvalidDataException();
                if (requested == Trial.SkipOpening)
                {
                    var approved = Path.ChangeExtension(config, ".approved");
                    PassagePolicy.CheckPath(approved);
                    eligible = PassagePolicy.AllowList(File.ReadAllLines(approved), fields[1], expectedYear);
                }
                var target = PassagePolicy.Notice(typeof(Ui), typeof(Vector3));
                if (target == null) throw new MissingMethodException("Unexpected notice signature");
                var logs = Path.Combine(Directory.GetParent(install).FullName, "Evidence");
                PassagePolicy.CheckPath(logs);
                var file = Path.Combine(logs, "passages-" + DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-fff") + ".tsv");
                journal = new StreamWriter(new FileStream(file, FileMode.CreateNew, FileAccess.Write, FileShare.Read));
                Record("start\t" + requested + "\t20510515\t" + fields[1]);
                var prefix = typeof(PassageTrial).GetMethod(nameof(BeforeNotice), BindingFlags.Public | BindingFlags.Static);
                HarmonyInstance.Patch(target, prefix: new HarmonyMethod(prefix));
                mode = requested;
                LoggerInstance.Msg("Private opening trial armed in " + requested + " mode.");
            }
            catch (Exception e)
            {
                mode = Trial.Disabled;
                LoggerInstance.Error("Passage checks failed. Use normal notices. " + e.GetType().Name);
            }
        }

        // A missing guard, unexpected state or failed journal write always keeps the original notice.
        public static bool BeforeNotice(Ui __instance, string __0)
        {
            if (mode == Trial.Disabled) return true;
            try
            {
                var controller = CampaignController.Instance;
                var slot = GameManager.Instance.currentCampaignSlotIndex;
                var year = controller.StartYear;
                var turn = controller.CurrentDate.turn;
                var campaign = GameManager.IsCampaign;
                var label = PassagePolicy.Label(__0);
                var omit = PassagePolicy.MaySkip(mode, campaign, slot, year, turn, ++count, label != "-")
                           && year == expectedYear && eligible.Remove(label);
                lastUi = __instance;
                samples = 0;
                inspectAt = Clock.ElapsedMilliseconds + 1500;
                Record($"notice\t{count}\t{slot}\t{year}\t{turn}\t{campaign}\t" + (omit ? "omit" : "show") + "\t" + label);
                if (omit) skipped++;
                return !omit;
            }
            catch (Exception e)
            {
                mode = Trial.Disabled;
                MelonLogger.Warning("Restoring normal notices. " + e.GetType().Name);
                return true;
            }
        }

        public override void OnUpdate()
        {
            if (inspectAt < 0 || Clock.ElapsedMilliseconds < inspectAt) return;
            inspectAt = -1;
            try
            {
                // Read after presentation. Never call Open, OpenCanal, CheckCanals or a UI action.
                var who = lastUi.GetPlayer().data;
                var routes = new List<string>();
                var canals = MapCanals.Instance.Canals;
                for (int i = 0; i < canals.Length; i++)
                {
                    var canal = canals[i];
                    if (canal == null) continue;
                    var allows = canal.PassAllowed;
                    var pass = allows == null || !allows.ContainsKey(who) ? "unknown" :
                               (allows[who] ? "allowed" : "denied");
                    routes.Add(PassagePolicy.Label(canal.Id) + "/" + canal.AvailableFrom + "/" + (canal.IsAvailable ? "open" : "closed") + "/" + pass);
                }
                var controller = CampaignController.Instance;
                var opened = new List<string>();
                var list = controller.OpenedCanals;
                for (int i = 0; i < list.Count; i++) opened.Add(PassagePolicy.Label(list[i]));
                routes.Sort(StringComparer.Ordinal);
                opened.Sort(StringComparer.Ordinal);
                int slot = GameManager.Instance.currentCampaignSlotIndex;
                Record($"routes\t{slot}\t{controller.StartYear}\t{controller.CurrentDate.turn}\t"
                       + string.Join(",", opened) + "\t" + string.Join(",", routes));
                if (++samples < 3) inspectAt = Clock.ElapsedMilliseconds + 8000;
            }
            catch (Exception e)
            {
                mode = Trial.Disabled;
                MelonLogger.Warning("Route snapshot unavailable. " + e.GetType().Name);
            }
            finally { if (inspectAt < 0) lastUi = null; }
        }

        public override void OnDeinitializeMelon()
        {
            mode = Trial.Disabled;
            if (journal == null) return;
            try { Record($"stop\t{count}\t{skipped}"); }
            catch (IOException) { }
            finally
            {
                try { journal.Dispose(); } catch (IOException) { }
                journal = null;
            }
        }
    }
}
