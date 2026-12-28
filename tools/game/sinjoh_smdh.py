#!/usr/bin/env python3
"""Build the release SMDH for sinjoh's .3dsx.

Mirrors kohjoh's landed K4 approach: the launcher shows the edition's real
title and the repository's original icon, with the commit id in the long
description. 3dsxtool appends the 14016-byte SMDH to the .3dsx when given
--smdh=. The icons come from tools/forwarder/; no game art is imported.

Usage: python3 tools/game/sinjoh_smdh.py --tool PATH --build-id ID --out PATH
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ICONS = ROOT / "tools" / "forwarder"
SHORT = "Sinjoh Platinum"
LONG = "Pokemon Platinum for Nintendo 3DS"
PUBLISHER = "sinjoh"


def smdh_names(build_id: str | None = None) -> tuple[str, str, str]:
    """Return (short, long, publisher) within smdhtool's UTF-16 field caps.

    smdhtool lays each language out as short[64] + long[128] + publisher[64]
    UTF-16 units and copies without truncation, so an overflow into the next
    language garbles the launcher entry. The caps leave one spare unit for
    the NUL.
    """
    long = f"{LONG} ({build_id})" if build_id else LONG
    return (SHORT[:63], long[:127], PUBLISHER[:63])


def release_icons() -> tuple[Path, Path]:
    """Return the 48x48 and 24x24 PNGs for the release SMDH."""
    icon = ICONS / "icon.png"
    small = ICONS / "icon-small.png"
    if not icon.is_file() or not small.is_file():
        raise FileNotFoundError(f"release icon missing: {icon}, {small}")
    return (icon, small)


def find_smdhtool(devkitpro: Path | None = None) -> Path | None:
    """Locate smdhtool in devkitPro or on PATH, or None if unavailable."""
    if devkitpro is not None:
        tool = devkitpro / "tools" / "bin" / "smdhtool"
        return tool if tool.is_file() else None
    found = shutil.which("smdhtool")
    return Path(found) if found else None


def make_smdh(elf: Path, out: Path, build_id: str | None = None,
              devkitpro: Path | None = None, tool: Path | None = None) -> Path | None:
    """Build an SMDH beside elf, or None when smdhtool is absent.

    A missing icon is a packaging error, not a reason to ship an unbranded
    .3dsx: the release icons are checked in under tools/forwarder/.
    """
    smdhtool = tool if tool is not None else find_smdhtool(devkitpro)
    if smdhtool is None or not smdhtool.is_file():
        return None
    icon, small = release_icons()
    short, long, publisher = smdh_names(build_id)
    proc = subprocess.run(
        [str(smdhtool), "--create", short, long, publisher,
         str(icon), str(out), str(small)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 or not out.is_file():
        raise RuntimeError(f"smdhtool failed: {(proc.stderr or proc.stdout).strip()}")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tool", type=Path, default=None)
    parser.add_argument("--devkitpro", type=Path, default=None)
    parser.add_argument("--build-id", default=None)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    made = make_smdh(args.elf, args.out, args.build_id, args.devkitpro, args.tool)
    if made is None:
        print("sinjoh_smdh: smdhtool absent, skipping SMDH", file=sys.stderr)
    else:
        print(f"sinjoh_smdh: wrote {made}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
