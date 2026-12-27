#!/usr/bin/python3
"""Rebuild and compare the fixed-size LED glyph tables from local BDF releases."""
import argparse
import base64
import hashlib
import io
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]/'src'
VERSION = "2026.11.10"
# SHA-256 of the original release ZIPs, not the individual BDF files.
SOURCES = {
    8: "f4eb1511153c43019883bd4402457e52ba8ef2062a1445ad9d7cf8ab0e6c5dd3",
    10: "a6c58b0d23eb0e0dc011ab11c49974b9fccd069f22a89a49e889d205dbd4a2f3",
    12: "bbf8efa39f165dee5e52ed1c2ccc21f7d7d32dd6e536190cba55065220b2c0a5",
}
HEADER = f"""Local LED bitmap pack. Derived from Fusion Pixel Font {VERSION}.
https://github.com/TakWolf/fusion-pixel-font/releases/tag/{VERSION}
Source glyphs © 2022 TakWolf and the contributors identified below.
SIL Open Font License 1.1. Full notices for the sources follow.
The three Simplified Chinese monospaced BDF sources were converted to a
fixed cell bitstream, omitting glyphs outside their nominal cells.
The original typeface names below identify the sources only.

"""


def archive(directory, size):
    name = f"fusion-pixel-font-{size}px-monospaced-bdf-v{VERSION}.zip"
    path = directory / name
    if not path.exists():
        path = directory / f"{size}px.zip"
    if not path.is_file():
        raise ValueError(f"Missing {name} or {size}px.zip")
    # Verify exactly the bytes passed to ZipFile before reading any members.
    with path.open("rb") as src:
        data = src.read(40_000_001)
    if hashlib.sha256(data).hexdigest() != SOURCES[size]:
        raise ValueError(f"Wrong SHA-256 for {path.name}")
    return zipfile.ZipFile(io.BytesIO(data))


def records(bdf, size):
    """Pack codepoint and advance in 24 big-endian bits, pixels low bit first."""
    glyphs = {}
    lines = iter(bdf.splitlines())
    for line in lines:
        if line.startswith("FONT_ASCENT "):
            ascent = int(line.split()[1])
        elif line.startswith("ENCODING "):
            code = int(line.split()[1])
        elif line.startswith("DWIDTH "):
            advance = int(line.split()[1])
        elif line.startswith("BBX "):
            width, height, left, bottom = map(int, line.split()[1:])
        elif line == "BITMAP":
            # BDF positions the bottom of the bounding box relative to baseline.
            top = ascent - bottom - height
            if not (0 < advance <= size and 0 <= left <= advance - width
                    and 0 <= top <= size - height):
                continue
            mask = 0
            for y in range(top, top + height):
                row = bytes.fromhex(next(lines))
                for x in range(width):
                    if row[x // 8] & (128 >> (x % 8)):
                        mask |= 1 << (size * y + left + x)
            if code in glyphs:
                raise ValueError(f"Duplicate codepoint U+{code:04X}")
            key = (code << 4) | advance
            glyphs[code] = key.to_bytes(3, "big") + mask.to_bytes((size * size + 7) // 8, "little")
    return b"".join(glyphs[k] for k in sorted(glyphs))


def rebuild(directory):
    notices = {}
    tables = []
    for size in SOURCES:
        with archive(directory, size) as source:
            for name in source.namelist():
                if name.endswith(".txt"):
                    body = source.read(name).decode("utf-8-sig").replace("\r\n", "\n")
                    if notices.setdefault(name, body) != body:
                        raise ValueError(f"Conflicting license notices for {name}")
            bdf = source.read(f"fusion-pixel-{size}px-monospaced-zh_hans.bdf")
        table = records(bdf.decode("utf-8"), size)
        tables.append(f" {size}:'{base64.b64encode(table).decode('ascii')}',\n")
    sections = [f"--- {name} ---\n\n{body}" for name, body in notices.items()]
    license_text = HEADER + "\n\n".join(sections) + "\n"
    script = ("/*\n" + license_text + "*/\nwindow.ROGPixel=Object.freeze({\n"
              + "".join(tables) + "});\n")
    return {"PIXEL-FONTS-OFL.txt": license_text.encode(), "pixel-font.js": script.encode()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with the three original ZIP archives")
    parser.add_argument("--output", type=Path, help="write to a new directory instead of comparing")
    args = parser.parse_args()
    try:
        files = rebuild(args.directory)
        if args.output:
            args.output.mkdir(exist_ok=False)
        for filename, data in files.items():
            if args.output:
                with (args.output / filename).open("xb") as dest:
                    dest.write(data)
            elif data != (ROOT / filename).read_bytes():
                raise ValueError(f"Repository file differs from rebuilt {filename}")
            print(hashlib.sha256(data).hexdigest(), filename)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
