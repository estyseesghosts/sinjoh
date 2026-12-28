#!/usr/bin/env python3
"""Re-anchor tools/game/hot_order.ld to the current link map after engine-sync.

hot_order.py's trace-driven search needs L1 observer traces recorded on a build
with the same link map. Without fresh traces, this script uses hot_order.py's
own map reader and ordering writer to carry the trained priority list forward:
renamed sections are replaced with their current names, and new sections from
the engine update that replace an old hot section are inserted beside it.

Usage:
    python3 tools/game/refresh_hot_order.py --map build/game/3ds/sinjoh-platinum.map \
        --order tools/game/hot_order.ld --in-place
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine/tools/layout"))
import hot_order  # noqa: E402

_ORDER_SECTION = re.compile(r"\((?P<name>\.\S+?)\)")
_FIXED_SECTIONS = frozenset({".crt0", ".init", ".fini"})

# Names that disappeared from the 2026-12-28 pin, mapped to the current map's
# sections (verified with engine/tools/layout/hot_order.py:read_map).
RENAMES = {
    ".text.dl_regen_block": (".text.dl_regen_block.part.0",),
    ".text.kj_capture_skip_picture": (".text.kj_capture_skip_picture_cadence",),
    ".text.NitroPort_Cycles.part.0": (".text.NitroPort_Cycles",),
    ".text.NitroPort_EditSpecies": (".text.NitroPort_EditSpeciesLayout",),
    ".text.NitroPort_HBlankLines": (
        ".text.NitroPort_HBlankLinesBegin",
        ".text.NitroPort_HBlankLinesDue",
        ".text.NitroPort_HBlankLinesOnce",
        ".text.NitroPort_HBlankLinesStep.part.0",
    ),
}

# Static hot functions named by AUDIT-2026-12-28 that the Dec 25 order left
# out. -O2 inlines them into their callers, so they have no .text section of
# their own; check whether the map has a section for each before ordering it.
AUDIT_HOT = (
    ".text.dl_replay_impl",
    ".text.dl_append_run_block",
    ".text.text_bg_retained",
    ".text.upload_palette",
)


def read_order(path: pathlib.Path) -> list[str]:
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        for match in _ORDER_SECTION.finditer(line.split("/*", 1)[0]):
            name = match["name"]
            if name not in _FIXED_SECTIONS and name not in names:
                names.append(name)
    return names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--map", type=pathlib.Path, required=True)
    parser.add_argument("--order", type=pathlib.Path, required=True)
    parser.add_argument("--in-place", action="store_true")
    args = parser.parse_args(argv)

    sections = hot_order.read_map(args.map)
    present = {section.name: index for index, section in enumerate(sections)}
    old_order = read_order(args.order)
    priority = []
    for name in old_order:
        current = RENAMES.get(name, (name,))
        for candidate in current:
            if candidate in present and candidate not in priority:
                priority.append(candidate)
    for name in AUDIT_HOT:
        if name in present and name not in priority:
            priority.append(name)

    text = hot_order.ordering_file(sections, [present[name] for name in priority])
    if args.in_place:
        args.order.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    dropped = sorted(name for name in old_order
                     if name not in present and name not in RENAMES)
    added = [name for name in priority if name not in old_order]
    inlined = [name for name in AUDIT_HOT if name not in present]
    print(f"hot-order: {len(priority)} sections; {len(added)} added/renamed, "
          f"{len(dropped)} dropped", file=sys.stderr)
    if added:
        print(f"  added: {', '.join(added)}", file=sys.stderr)
    if dropped:
        print(f"  dropped: {', '.join(dropped)}", file=sys.stderr)
    if inlined:
        print(f"  inlined, no section to order: {', '.join(inlined)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
