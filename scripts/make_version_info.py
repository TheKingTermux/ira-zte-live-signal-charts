#!/usr/bin/env python3
"""Generate PE VERSIONINFO and the canonical artifact metadata sidecar."""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artifact_metadata import canonical_metadata, to_json_bytes, windows_version_strings

APP_NAME = "IRA ZTE Live Signal Charts"
COMPANY = "TheKingTermux"
EXE_NAME = "IRA ZTE Live Signal Charts.exe"


def parse_version(label):
    text = str(label or "").strip()
    text = text[1:] if text[:1] in ("v", "V") else text
    pre = re.search(r"[-.]?(dev|alpha|beta|rc|pre)[.-]?(\d+)?", text, re.IGNORECASE)
    base = text[:pre.start()] if pre else text
    numbers = [int(n) for n in re.findall(r"\d+", base)]
    numbers = (numbers + [0, 0, 0])[:3]
    build = int(pre.group(2)) if pre and pre.group(2) else 0
    return tuple(min(max(n, 0), 65535) for n in (*numbers, build))


def render(label, metadata):
    numbers = parse_version(label)
    tuple_text = ", ".join(str(n) for n in numbers)
    dotted = ".".join(str(n) for n in numbers)
    strings = windows_version_strings(metadata)
    strings.update({
        "FileVersion": dotted,
        "OriginalFilename": EXE_NAME,
        "ProductVersion": str(label),
    })
    entries = "\n".join(
        f"        StringStruct({key!r}, {value!r}),"
        for key, value in strings.items()
    )
    return f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({tuple_text}),
    prodvers=({tuple_text}),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
{entries}
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--metadata-out")
    args = parser.parse_args()
    metadata = canonical_metadata(
        title=APP_NAME,
        subject="Windows desktop application",
        author=COMPANY,
        owner=COMPANY,
        keywords=["IRA", "ZTE", "network-monitoring", "Windows", "EXE"],
        signature={"status": "present-unverified", "algorithm": "Authenticode"},
        trust={"status": "unknown", "reason": "Trust is evaluated by Windows certificate policy."},
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(args.version, metadata), encoding="utf-8")
    if args.metadata_out:
        sidecar = Path(args.metadata_out)
        sidecar.parent.mkdir(parents=True, exist_ok=True)
        sidecar.write_bytes(to_json_bytes(metadata))
    print(f"Generated PE VERSIONINFO and canonical metadata for {args.version}")


if __name__ == "__main__":
    main()
