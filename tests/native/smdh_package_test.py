#!/usr/bin/env python3
"""Host check of sinjoh's release SMDH naming, icons and icon encoding.

Runs the real tools/game/sinjoh_smdh.py. When smdhtool is available (devkitPro
on PATH or the devkitARM container), it also builds an SMDH and parses it with
verify_3dsx_smdh.parse_smdh. If the tool is absent, generation reports NOT RUN
rather than a false pass, mirroring kohjoh's K4 test.

Run from the repository root: python3 tests/native/smdh_package_test.py
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "game"))
import sinjoh_smdh  # noqa: E402
from verify_3dsx_smdh import parse_smdh  # noqa: E402

CONTAINER = "docker.io/devkitpro/devkitarm:latest"
SHORT = "Sinjoh Platinum"
LONG = "Pokemon Platinum for Nintendo 3DS"


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    return struct.unpack_from(">II", data, 16)


def check_names_and_icons() -> None:
    assert sinjoh_smdh.smdh_names() == (SHORT, LONG, "sinjoh")
    tagged = sinjoh_smdh.smdh_names("sinjoh-abc1234-dirty-dbg")
    assert tagged[0] == SHORT, tagged
    assert tagged[1] == f"{LONG} (sinjoh-abc1234-dirty-dbg)", tagged
    assert tagged[2] == "sinjoh", tagged
    assert len(tagged[0]) < 64 and len(tagged[2]) < 64
    assert len(tagged[1]) < 128
    icon, small = sinjoh_smdh.release_icons()
    assert png_size(icon) == (48, 48), icon
    assert png_size(small) == (24, 24), small
    print("PASS sinjoh: names and 48x48/24x24 icons")


def smdhtool_container(scratch: Path, out: Path) -> bool:
    if shutil.which("podman") is None:
        return False
    work = scratch / "work"
    work.mkdir(exist_ok=True)
    icon, small = sinjoh_smdh.release_icons()
    for src in (icon, small):
        (work / src.name).write_bytes(src.read_bytes())
    short, long, publisher = sinjoh_smdh.smdh_names()
    cmd = ["podman", "run", "--rm", "--security-opt", "label=disable",
           "-v", f"{work}:/work", "-w", "/work", CONTAINER, "bash", "-lc",
           ". /opt/devkitpro/devkitarm.sh && "
           f"smdhtool --create '{short}' '{long}' '{publisher}' "
           f"{icon.name} out.smdh {small.name}"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not (work / "out.smdh").is_file():
        raise RuntimeError(f"smdhtool in container failed: {proc.stderr or proc.stdout}")
    out.write_bytes((work / "out.smdh").read_bytes())
    return True


def smdhtool_local(out: Path) -> bool:
    tool = sinjoh_smdh.find_smdhtool()
    if tool is None:
        return False
    short, long, publisher = sinjoh_smdh.smdh_names()
    icon, small = sinjoh_smdh.release_icons()
    proc = subprocess.run([str(tool), "--create", short, long, publisher,
                           str(icon), str(out), str(small)],
                          capture_output=True, text=True)
    if proc.returncode != 0 or not out.is_file():
        raise RuntimeError(f"smdhtool failed: {(proc.stderr or proc.stdout).strip()}")
    return True


def check_smdh_encoding() -> None:
    scratch = Path.home() / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sinjoh-smdh-", dir=scratch) as tmp:
        out = Path(tmp) / "sinjoh.smdh"
        made = smdhtool_local(out)
        if not made:
            made = smdhtool_container(Path(tmp), out)
        if not made:
            print("NOT RUN smdhtool generation (tooling absent)")
            return
        smdh = parse_smdh(out.read_bytes())
        assert smdh["short"] == SHORT, smdh["short"]
        assert smdh["long"] == LONG, smdh["long"]
        assert smdh["publisher"] == "sinjoh", smdh["publisher"]
        icon_words = struct.unpack("<2304H", smdh["icon"])
        small_words = struct.unpack("<576H", smdh["small_icon"])
        assert len(set(icon_words)) >= 8, "48x48 icon is blank"
        assert len(set(small_words)) >= 4, "24x24 icon is blank"
        print("PASS sinjoh: SMDH titles, publisher, 48x48 and 24x24 RGB565 icons")


def main() -> None:
    check_names_and_icons()
    check_smdh_encoding()
    print("smdh_package_test: PASS")


if __name__ == "__main__":
    main()
