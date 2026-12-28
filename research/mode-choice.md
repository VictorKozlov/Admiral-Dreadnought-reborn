# How the German design-mode trials answer ordinary events

[PERF-03](http://127.0.0.1:8774/#PERF-03) · Build 20510515 · [Plan](mode-plan.json) · [Policy](../debug/ModeLab/ModeChoice.cs) · [Offline tests](../debug/ModeLab/ModeChoiceTests.cs)

**Avoid a reduction in relations first. Then protect the budget and current funds.** The same rule applies in both design modes, with no knowledge of the next turn, hidden draws, trial results or other starts. It uses only the current event’s listed terms. This gives a repeatable policy for a timing experiment. It does not predict how people would answer or guarantee solvency.

## Eligible choices

The pinned table has 98 questions and 265 answers. After disabling 20 questions and 58 answers it contains 285 active records. The policy accepts **52 peace questions and eight economic-cycle questions**, with 176 enabled answers in total. Each of recession, depression, growth and boom contributes two questions. Four questions have two eligible answers and 56 have three. Two otherwise active questions, 28 and 46, have a disabled option each. Including either disabled option invalidates the decision.

The other 18 active questions cover seven war, four war-special, three alliance-special and four low-money or low-reputation cases. The installed [selectors](posting-sites.md) and [event routes](transfer-sites.md) do not establish a safe calendar exemption for the opening years. The ranking policy excludes all 18. A [separate acknowledgement rule](mode-pilot.md) handles the two strictly identified, single-answer foreign AI messages 83 and 84 starting with K009. A defeat, player emergency, special diplomatic intervention or unsupported choice stops the study even before 1892. The eight cycle questions are catalog coverage. Their blank answer parameters must arrive as verified empty fields. A missing field or a different representation fails closed.

### Ranking

Compare two answers from top to bottom. The first differing criterion decides. All arithmetic comparisons use the finite binary32 values as supplied. The six effect scales are never summed.

| Order | Preference | Decisions resolved here against the runner-up |
| --- | --- | ---: |
| 1 | Minimize the relation loss | 25 |
| 2 | Minimize the budget loss | 5 |
| 3 | Minimize the money loss | 6 |
| 4 | Minimize the wealth loss | 8 |
| 5 | Minimize the reputation loss | 10 |
| 6 | Minimize the respect loss | 3 |
| 7 | Prefer fewer effects applying to all friends or all enemies | 1 |
| 8 | Prefer no marker for transfers to another party | 0 |
| 9 | Prefer the smallest absolute relation change | 1 |
| 10–14 | Prefer higher budget, wealth, money, reputation and respect in that order | 1, decided by reputation |

Loss means the larger of zero and the negative of the listed term. Positive and neutral values therefore tie until later criteria. A tie in the complete vector at **any** rank stops the episode. Position, letter, country name, language, response time and chance never break a tie. The chance field helps verify the catalog entry. It is not a probability of success for a proposed answer.

In a single sweep over the 60 permitted questions the selected relation term is never negative. Twelve choices have a positive relation term. The selected terms are negative for money in 10 questions, budget in four, wealth in two, reputation in 25 and respect in 16. These categories overlap. Six selected answers have a transfer marker. The largest nominal immediate outlay is 75% of the event-time monthly allocation. The policy has no observed price basis at that instant and makes no claim about the amount actually paid. These counts give each question one appearance. They carry no information about frequency in a campaign or the consequences of repeated choices.

## Boundary between the observer and the policy

Call `ModeChoice.Decide(verifiedEpisode, germany, peacetime, question, answers)` once the caller has independently established the admitted episode, current unexpired human decision, correct owner and peacetime, English language and pinned build. The caller must verify enabled flags, consistency of parsed parameters with the raw parameter field, and the complete authoritative answer list. It must also bind each unique answer identity to one displayed enabled option and recheck it before dispatch. A returned index alone is insufficient authority to click. An invalid episode, mismatched terms, missing entry, unexpected flags or unresolved rank throws `InvalidDataException`. There is no fallback.

The pure function has no engine references. It copies the answer array, ranks every verified term and returns a zero-based input `Index` and exact answer `Name`. A detached `Receipt()` provides the question, each answer in input order with a one-based rank, the selected index and name and the first difference against the runner-up. The receipt includes the six native terms, chance, type, parameter, raw flags and marker mask. No rendered text or localization key is recorded. Rebuilding a label to recheck it could change flags and is outside this policy.

The set check uses one digest per complete permitted question. It binds the question followed by answers sorted by ordinal name only for verification. Each line includes name, type, parameter, the digest of the key, seven single-precision bit patterns and the decimal marker mask. Ordering the input array differently leaves the set unchanged. A shared key does not authorize an answer under a different question. Missing numeric values cannot be substituted with zeros. The installed table decoder supplies one for a blank chance and zero for a blank effect, consistent with the separately checked menu sample. Each submitted term must actually contain a value.

Flag bits 1 and 2 denote all enemies and all friends. Bits 4, 8 and 16 denote money, wealth and budget transfer markers. Bit 32 denotes the friend direction. The policy admits the initial all-clear flags or the matching marker combination for a term. It always uses the pinned English markers for ranking. A marker is a conservative reason to avoid a possible transfer. It cannot prove that a flag was active at payment, who received money, or whether the amount moved. An inconsistent partial combination stops the decision.

## Offline verification

The standalone synthetic tests exercise priorities, lower-place ties and rejection. The catalog check verifies a digest of the full input before checking every active and disabled question. It tests all 344 permutations under clear and materialized flags. The complete run passed 6,656 checks and 1,589 expected refusals, including changed terms, duplicate or missing options, incorrect episode controls and unknown data. The [independent receipt reader](../tools/mode_integrity.py) also accepted and reranked all 688 receipts from the production policy compiled without the test symbol. Those in-memory checks establish policy arithmetic and coverage of the pinned table. They do not verify a live event, the UI binding or physical outcomes.

From the checkout use the pinned C# compiler, .NET 6 runtime directory and a fresh scratch output directory outside the game. The test symbol exists only in the standalone test assembly.

~~~powershell
$refs = Get-ChildItem -LiteralPath $Runtime -Filter *.dll -File | ForEach-Object {
    try {
        [void][Reflection.AssemblyName]::GetAssemblyName($_.FullName)
        "-r:$($_.FullName)"
    } catch [BadImageFormatException] {}
}
$TestDll = Join-Path $FreshOutput 'ModeChoiceTests.dll'
[void](New-Item -ItemType Directory -Path $FreshOutput -ErrorAction Stop)
$oldLib = $env:LIB
try {
    $env:LIB = ''
    dotnet $Compiler -noconfig -nologo -nostdlib+ -langversion:8 -target:exe -define:MODE_CHOICE_TESTS $refs "-out:$TestDll" debug/ModeLab/ModeChoice.cs debug/ModeLab/ModeChoiceTests.cs
    if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
} finally { $env:LIB = $oldLib }
[IO.File]::WriteAllText((Join-Path $FreshOutput 'ModeChoiceTests.runtimeconfig.json'),
    '{"runtimeOptions":{"tfm":"net6.0","framework":{"name":"Microsoft.NETCore.App","version":"6.0.0"}}}')
dotnet $TestDll
if ($LASTEXITCODE -ne 0) { throw 'Synthetic checks failed' }
~~~

For the optional catalog check use the checkout Python environment and an authorized local copy at `$Lab`. The pipe passes the normalized input directly into the offline test. It reads the pinned event asset and the first line of each matching English key to recover marker masks. No rendered strings are sent to the test, and neither the engine nor the game profile is opened.

~~~powershell
$choice=@'
import csv, hashlib, io, pathlib, re, sys
from tools import posting_sites as ps
from tools.notice_terms import ENGLISH, MARK
folder = pathlib.Path(sys.argv[1]) / "Ultimate Admiral Dreadnoughts_Data"
language = (folder / "StreamingAssets" / "Languages" / "English.lng").read_bytes()
if hashlib.sha256(language).hexdigest() != ENGLISH:
    raise ValueError("Unexpected language")
book = {s.partition(";")[0]: s.partition(";")[2]
        for s in language.decode("utf-8-sig").splitlines()}
markers = dict(ENEMIES=1, FRIENDS=2, ENEMY_MONEY=4, FRIEND_MONEY=36,
               FRIEND_WEALTH=8, FRIEND_BUDGET=16)
assets = [src.read(n) for name,n,src in
          ps.text_assets(folder / "resources.assets", re.compile("^events$"))]
if len(assets) != 1 or hashlib.sha256(assets[0]).hexdigest() != ps.ASSETS["events"]:
    raise ValueError("Unexpected table")
for row in csv.reader(io.StringIO(assets[0].decode("utf-8-sig"))):
    if row[3] not in ("event", "answer"):
        continue
    marker = sum(markers.get(key, 0) for key in set(MARK.findall(book[row[12]])))
    nums = [row[i] or ("1" if i==4 else "0") for i in (4,6,7,8,9,10,11)]
    print("\t".join([row[0], str(int(not row[1])), row[3], row[5], row[12], *nums, str(marker)]))
'@
$choice | python -B - $Lab | dotnet $TestDll --catalog
if ($LASTEXITCODE -ne 0) { throw 'Coverage check failed' }
~~~

Use a fresh output directory for the event adapter. This second offline check passes the same installed table through the display and response guards, including both compulsory AI messages. It tries the actual English templates and rejects an extra trailing space in each. It opens no campaign.

~~~powershell
& .\debug\ModeLab\Build.ps1 -Compiler $Compiler -Runtime $Runtime -Output $FreshEventOutput -Lab $Lab -Target EventTests
$EventDll = Join-Path $FreshEventOutput 'ModeEventTests.dll'
$choice | python -B - $Lab | dotnet $EventDll $Lab --catalog
if ($LASTEXITCODE -ne 0) { throw 'Event verification failed' }
~~~
