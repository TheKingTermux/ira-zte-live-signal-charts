#!/usr/bin/env python3
"""Generate a native PE VERSIONINFO resource from the canonical metadata schema."""
import argparse
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artifact_metadata import canonical_metadata, windows_version_strings, to_json_bytes


def version_tuple(value):
    text = str(value).lstrip("vV")
    base = re.split(r"[-.]?(?:dev|alpha|beta|rc|pre)[.-]?\d*", text, maxsplit=1, flags=re.I)[0]
    nums = [int(n) for n in re.findall(r"\d+", base)[:3]]
    nums = (nums + [0, 0, 0])[:3]
    return tuple(min(max(n, 0), 65535) for n in nums) + (0,)


def rc_quote(value):
    return json.dumps(str(value), ensure_ascii=True)


def render(version, metadata, file_type):
    numbers = version_tuple(version)
    fields = windows_version_strings(metadata)
    fields.update({
        "FileVersion": ".".join(map(str, numbers)),
        "ProductVersion": str(version),
        "OriginalFilename": "tkt_property_handler.dll" if file_type == "dll" else "artifact.exe",
    })
    entries = "\n".join(f'      VALUE "{key}", {rc_quote(value)}' for key, value in fields.items())
    kind = "VFT_DLL" if file_type == "dll" else "VFT_APP"
    tuple_text = ", ".join(map(str, numbers))
    return f"""#include <windows.h>
1 VERSIONINFO
 FILEVERSION {tuple_text}
 PRODUCTVERSION {tuple_text}
 FILEFLAGSMASK 0x3fL
 FILEFLAGS 0x0L
 FILEOS VOS_NT_WINDOWS32
 FILETYPE {kind}
 FILESUBTYPE 0
BEGIN
 BLOCK "StringFileInfo"
 BEGIN
  BLOCK "040904B0"
  BEGIN
{entries}
  END
 END
 BLOCK "VarFileInfo"
 BEGIN
  VALUE "Translation", 0x409, 1200
 END
END
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--type", choices=("dll", "exe"), default="dll")
    parser.add_argument("--metadata-out")
    args = parser.parse_args()
    title = "IRA ZTE Live Signal Charts" if args.type == "exe" else "IRA ZTE Live Signal Charts TKT Property Handler"
    metadata = canonical_metadata(
        title=title,
        subject="Windows Explorer property handler" if args.type == "dll" else "Windows desktop application",
        author="TheKingTermux",
        owner="TheKingTermux",
        keywords=["IRA", "ZTE", "TKT", "metadata", "Windows", args.type.upper()],
        signature={"status": "present-unverified", "algorithm": "Authenticode"},
        trust={"status": "unknown", "reason": "Windows evaluates Authenticode trust independently."},
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(args.version, metadata, args.type), encoding="utf-8")
    if args.metadata_out:
        Path(args.metadata_out).write_bytes(to_json_bytes(metadata))


if __name__ == "__main__":
    main()
