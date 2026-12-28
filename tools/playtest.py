"""Prepare private rollback copies and check protected campaign files without writing to the game."""
from argparse import ArgumentParser
from pathlib import Path, PureWindowsPath
import json
import re
import shutil
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from campaign import evidence, installed

GAME = "Ultimate Admiral Dreadnoughts"
FLAGS = ("timing", "tracing", "economy", "preview")
CALIBRATION = "save_0.bin"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def plain(path, directory=False):
    """Reject links, reparse points, unexpected file types and shared file identities."""
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        raise ValueError("Required path is missing") from None
    valid = (stat.S_ISDIR(metadata.st_mode) if directory else
             stat.S_ISREG(metadata.st_mode) and metadata.st_nlink == 1)
    require(valid and not getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "Expected an independent regular file or directory")


def location(path, creating=False):
    require(".." not in path.parts, "Use a direct path without parent traversal")
    absolute = path.absolute()
    for part in reversed((absolute, *absolute.parents)):
        if creating and not part.exists() and not part.is_symlink():
            continue
        plain(part, directory=True)
    return absolute.resolve()


def preflight(game):
    manifest = game.parent.parent / "appmanifest_1069660.acf"
    plain(manifest)
    builds = re.findall(r'"buildid"\s+"(\d+)"', manifest.read_text(encoding="utf8"))
    if builds != [str(evidence.BUILD)]:
        raise ValueError("Unsupported Steam build")
    loaders = {"melonloader", "mods", "bepinex", "winhttp.dll", "version.dll", "doorstop_config.ini"}
    if any(p.name.casefold() in loaders for p in game.iterdir()):
        raise ValueError("Unexpected loader or mod directory. Review manually.")
    evidence.verify(game)
    installed.load(game)


def isolated(path, game, profile, creating=False):
    output = location(path, creating)
    game, profile = location(game), location(profile)
    for first, second in ((output, game), (output, profile), (game, profile)):
        if first.is_relative_to(second) or second.is_relative_to(first):
            raise ValueError("Keep private copies, install and profile separate")
    if output.is_relative_to(ROOT.resolve()) and not output.is_relative_to((ROOT/"local").resolve()):
        raise ValueError("Use ignored local/ for any copies inside the checkout")
    if creating:
        require(not output.exists(), "Private destination must be a new directory")
        require(not any((parent/"receipt.json").exists() for parent in output.parents),
                "Do not create a folder inside an existing archive")


def safe_name(name):
    require(isinstance(name, str) and Path(name).name == name == PureWindowsPath(name).name
            and not re.search(r'[\x00-\x1f<>:"/\\|?*]', name)
            and not re.match(r"^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\s*\.", name, re.I)
            and Path(name).suffix.casefold() == ".bin", "Invalid binary file name")


def campaign(name):
    return name.casefold().startswith("save")


def live_files(profile):
    files = {}
    for p in profile.iterdir():
        if p.suffix.casefold() != ".bin":
            continue
        safe_name(p.name)
        plain(p)
        require(p.name.casefold() not in files, "Ambiguous profile file names")
        if campaign(p.name):
            require(p.stat().st_size > 0, "Empty campaign. Stop and inspect privately.")
        files[p.name.casefold()] = p
    return files


def record(game, profile, folder):
    isolated(folder, game, profile, creating=True)
    preflight(game)
    files = sorted(live_files(profile).values())
    require(any(campaign(p.name) for p in files), "A populated profile with saves is required")
    folder.mkdir(parents=True, exist_ok=False)
    manifest = {"build":evidence.BUILD, "files":{}, "switches":dict.fromkeys(FLAGS,False)}
    for p in files:
        digest = evidence.fingerprint(p)
        with p.open("rb") as src, (folder/p.name).open("xb") as out:
            shutil.copyfileobj(src,out)
        if digest != evidence.fingerprint(folder/p.name) or digest != evidence.fingerprint(p):
            raise ValueError("File changed during copy. Do not use this folder.")
        manifest["files"][p.name] = digest
    with (folder/"receipt.json").open("x", encoding="utf8") as out:
        json.dump(manifest, out, indent=2)
    return verify(game, profile, folder)


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate field in receipt")
    return obj


def archive(folder):
    receipt = folder/"receipt.json"
    plain(receipt)
    data = json.loads(receipt.read_text(encoding="utf8"), object_pairs_hook=unique_object)
    require(isinstance(data, dict) and set(data) == {"build", "files", "switches"}, "Invalid receipt")
    flags = data["switches"]
    require(type(data["build"]) is int and data["build"] == evidence.BUILD
            and isinstance(flags, dict) and set(flags) == set(FLAGS)
            and all(value is False for value in flags.values()), "Wrong build or non-stock declaration")
    files = data["files"]
    require(isinstance(files, dict) and any(campaign(k) for k in files), "Missing protected saves")
    require(len({k.casefold() for k in files}) == len(files), "Duplicate archive names")
    for name, digest in files.items():
        safe_name(name)
        require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest), "Bad receipt digest")
    require({p.name for p in folder.iterdir()} == {"receipt.json", *files}, "Archive inventory changed")
    for name, digest in files.items():
        plain(folder/name)
        require(evidence.fingerprint(folder/name) == digest, "Damaged private copy")
    return data


def verify(game, profile, folder, test_slot=None):
    require(test_slot is None or (type(test_slot) is int and test_slot == 1),
            "Only the first campaign slot is eligible for calibration")
    isolated(folder, game, profile)
    preflight(game)
    data = archive(folder)
    expected = {name.casefold(): digest for name, digest in data["files"].items()}
    live = live_files(profile)
    slots = {key for key in expected if campaign(key)}
    require(slots == {key for key in live if campaign(key)}, "Missing or unexpected campaign slot")
    require(test_slot is None or CALIBRATION in slots, "Slot 1 requires its original private backup")
    changed = {name for name in expected.keys() | live.keys()
               if name not in live or name not in expected or evidence.fingerprint(live[name]) != expected[name]}
    permitted = {CALIBRATION} if test_slot == 1 else set()
    require(not (changed & slots) - permitted, "Protected campaign changed. Stop and inspect privately.")
    return dict(build=data["build"], campaigns_unchanged=len(slots - changed), new_campaigns=0,
                test_slot=test_slot, test_slot_changed=bool(permitted & changed),
                auxiliary_changes=len(changed - slots), verified_private_copies=len(expected),
                switches=data["switches"], live_reload_verified=False)


def main(argv=None):
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=("record","verify"))
    ap.add_argument("--game",required=True,type=Path)
    ap.add_argument("--profile",type=Path,default=Path.home()/"AppData"/"LocalLow"/"Game Labs"/GAME)
    ap.add_argument("--private",required=True,type=Path)
    ap.add_argument("--test-slot", type=int, choices=(1,), help="Verify only. Allow the game to have changed slot 1.")
    args = ap.parse_args(argv)
    if args.mode == "record" and args.test_slot is not None:
        ap.error("--test-slot applies only to verification of an existing archive")
    try:
        if args.mode == "record":
            result = record(args.game, args.profile, args.private)
        else:
            result = verify(args.game, args.profile, args.private, args.test_slot)
    except (OSError, ValueError) as exc:
        if isinstance(exc, OSError):
            ap.error("Unable to check or copy a file. Stop and inspect privately.")
        ap.error(str(exc))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
