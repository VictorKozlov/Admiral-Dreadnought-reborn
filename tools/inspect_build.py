"""Read-only inventory for UAD Win64, Steam build 20510515. Python 3.10+."""
import argparse
import csv
import io
from dataclasses import dataclass
import re
from pathlib import Path
from struct import unpack_from


@dataclass
class TypeInfo:
    fields: list[str]
    methods: list[str]
    tokens: list[int]


def game_types(metadata):
    """Index only the Assembly-CSharp image. Unity 2020.3, IL2CPP metadata 27."""
    data = metadata.read_bytes()
    if unpack_from("<II", data) != (0xFAB11BAF, 27):
        raise ValueError("Expected IL2CPP metadata 27")

    def table(index, stride):
        start, size = unpack_from("<II", data, 8 + index * 8)
        if size % stride or start + size > len(data):
            raise ValueError(f"Unexpected layout for table {index}")
        return memoryview(data)[start:start + size]

    strings = table(2, 1).tobytes()
    methods, fields = table(5, 32), table(11, 12)
    nested, types, images = table(15, 4), table(19, 88), table(20, 40)

    def name(block, offset):
        i, = unpack_from("<I", block, offset)
        return strings[i:strings.index(b"\0", i)].decode("utf8")

    for pos in range(0, len(images), 40):
        if name(images, pos) == "Assembly-CSharp.dll":
            first, count = unpack_from("<II", images, pos + 8)
            break
    else:
        raise ValueError("Assembly-CSharp image not present")

    info, owners = {}, {}
    for i in range(first, first + count):
        pos = i * 88
        field, method, _, _, child = unpack_from("<5i", types, pos + 32)
        nm, _, nf, _, nc = unpack_from("<5H", types, pos + 64)
        for j in range(child, child + nc):
            child_id, = unpack_from("<I", nested, j * 4)
            owners[child_id] = i
        info[i] = TypeInfo(
            [name(fields, j * 12) for j in range(field, field + nf)],
            [name(methods, j * 32) for j in range(method, method + nm)],
            [unpack_from("<I", methods, j * 32 + 20)[0] for j in range(method, method + nm)],
        )

    def qualify(i):
        base = name(types, i * 88)
        if i in owners:
            return qualify(owners[i]) + "+" + base
        ns = name(types, i * 88 + 4)
        return ns + "." + base if ns else base

    return {qualify(i): row for i, row in info.items()}


def text_assets(path, selected):
    """Walk the stripped type table and read only selected Unity TextAssets."""
    with path.open("rb") as stream:
        header = stream.read(48)
        if unpack_from(">I", header, 8)[0] != 22 or header[16]:
            raise ValueError("Expected little-endian Unity serialized file v22")
        size, total, start = unpack_from(">IQQ", header, 20)
        if total != path.stat().st_size or size > 32 * 1024**2:
            raise ValueError("Unexpected resource header")
        buf = stream.read(size)
        pos = buf.index(b"\0") + 5
        tree, n = unpack_from("<?I", buf, pos)
        if tree:
            raise ValueError("Type trees present, expected stripped release")
        pos += 5
        classes = []
        for _ in range(n):
            kind, = unpack_from("<i", buf, pos)
            classes.append(kind)
            pos += 23 + (16 if kind == 114 else 0)
        objects, = unpack_from("<I", buf, pos)
        pos += 4
        for _ in range(objects):
            pos = (pos + 3) & ~3
            _, relative, length, kind = unpack_from("<qqII", buf, pos)
            pos += 24
            if classes[kind] != 49:
                continue
            if relative < 0 or start + relative + length > total or length < 8:
                raise ValueError("TextAsset out of bounds")
            stream.seek(start + relative)
            n, = unpack_from("<I", stream.read(4))
            if n > min(length - 8, 4096):
                raise ValueError("Invalid TextAsset name size")
            key = stream.read(n).decode("utf-8")
            if not selected.search(key):
                continue
            aligned = (n + 3) & ~3
            stream.seek(start + relative + 4 + aligned)
            size, = unpack_from("<I", stream.read(4))
            if size + 8 + aligned > length:
                raise ValueError("Invalid TextAsset length")
            yield key, size, stream


def numeric_params(raw, pattern):
    """Accept grouped numbers only where comma grouping is well formed."""
    for row in csv.reader(io.StringIO(raw.decode("utf-8-sig"))):
        if len(row) < 2 or not re.search(pattern, row[0], re.I):
            continue
        number = row[1].strip()
        if re.fullmatch(r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", number):
            yield row[0], float(number.replace(",", ""))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("game", type=Path, help="Steam game folder, not the save folder")
    p.add_argument("--types", help="Regex on fully qualified type names")
    p.add_argument("--members", help="Regex on fields and methods of selected types")
    p.add_argument("--assets", help="Regex on resource names, shows sizes only")
    p.add_argument("--keys", help="Regex on parameter names, shows numeric values only")
    args = p.parse_args()
    data = args.game / "Ultimate Admiral Dreadnoughts_Data"
    types = game_types(data / "il2cpp_data/Metadata/global-metadata.dat")
    print(f"Assembly-CSharp: {len(types)} types including compiler-generated entries")
    print(f"Method definitions: {sum(len(v.methods) for v in types.values())}")
    if args.types or args.members:
        rx = re.compile(args.types or ".", re.I)
        for key, obj in types.items():
            if not rx.search(key):
                continue
            if not args.members:
                print(key)
                continue
            for category in ("fields", "methods"):
                found = [n for n in getattr(obj, category) if re.search(args.members, n, re.I)]
                if found:
                    print(f"{key} {category}: {', '.join(found)}")
    if args.assets or args.keys:
        pattern = re.compile(args.assets or "^params$", re.I)
        for key, size, stream in text_assets(data / "resources.assets", pattern):
            print(f"{key} ({size} bytes)")
            if args.keys and key.lower() == "params":
                for name, value in numeric_params(stream.read(size), args.keys):
                    print(f"  {name} = {value:.12g}")


if __name__ == "__main__":
    main()
