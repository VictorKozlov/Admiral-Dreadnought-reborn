using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using static AdmiralLab.ModePlan;

namespace AdmiralLab {
    // Bind the installed table key at the menu. During play the engine can
    // replace that key in the same row with the exact localized template.
    // Do not call EventX.Text, substitute participants or export the template.
    internal sealed class ModeLanguage {
        const string Pin="84CFC2BAF71B7AEEA7F5037EEE7031B61BE1F12795F7BAF82AEE0845194518C5";
        readonly Dictionary<string,string> words=new Dictionary<string,string>(StringComparer.Ordinal);
        readonly Dictionary<string,string> keys=new Dictionary<string,string>(StringComparer.Ordinal);
        internal static ModeLanguage Read(string root) {
            string path=Path.Combine(root,"Ultimate Admiral Dreadnoughts_Data","StreamingAssets","Languages","English.lng");
            PassagePolicy.CheckPath(path);
            var raw=File.ReadAllBytes(path);
            using var sha=SHA256.Create();
            Require(BitConverter.ToString(sha.ComputeHash(raw)).Replace("-","")==Pin,"unexpected language");
            using var lines=new StringReader(new UTF8Encoding(false,true).GetString(raw).TrimStart('\ufeff'));
            var table=new ModeLanguage();
            string line;
            while((line=lines.ReadLine())!=null) {
                if(!line.StartsWith("$event_text_",StringComparison.Ordinal))continue;
                int q=line.IndexOf(';');
                Require(q>0 && q==line.LastIndexOf(';') && q+1<line.Length,"invalid language row");
                table.words.Add(line.Substring(0,q),line.Substring(q+1));
            }
            Require(table.words.Count==357,"changed event language");
            return table;
        }
        internal void Bind(string name,string key) {
            Require(!string.IsNullOrEmpty(name) && key!=null && words.ContainsKey(key) &&
                !keys.ContainsKey(name),"ambiguous menu key");
            keys.Add(name,key);
        }
        internal string Resolve(string name,string value) {
            Require(name!=null,"missing identity");
            Require(keys.TryGetValue(name,out string key),"missing text binding");
            Require(value==key || value==words[key],"changed template");
            return key;
        }
#if MODE_EVENT_TESTS
        internal ModeLanguage() {}
        internal void Fixture(string name,string key,string value) {
            if(!words.ContainsKey(key))words.Add(key,value);
            Bind(name,key);
        }
        internal int Count=>words.Count;
        internal string Template(string key)=>words[key];
#else
        private ModeLanguage() {}
#endif
    }
}
