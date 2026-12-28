#!/usr/bin/env python3
"""Fail when a section in tools/game/hot_order.ld is missing from the link map.

GNU ld ignores names in --section-ordering-file that no longer exist, and echoes
the ordering file's *(...) patterns into the map even when no input section
matched. An order that drifted after an engine-sync silently loses its hot
placement. This check reads the real input sections of .text with the same
parser as engine/tools/layout/hot_order.py and rejects any ordered name that
did not land in the linked program.

Usage:
    python3 tools/check_hot_order.py --order tools/game/hot_order.ld \
        --map build/game/3ds/sinjoh-platinum.map
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine/tools/layout"))
import hot_order  # noqa: E402

_ORDER_SECTION = re.compile(r"\((?P<name>\.\S+?)\)")
_FIXED_SECTIONS = frozenset({".crt0", ".init", ".fini"})


def order_sections(path: pathlib.Path) -> list[str]:
    """Return the section names an ordering file asks the linker to place."""
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.split("/*", 1)[0]
        for match in _ORDER_SECTION.finditer(text):
            name = match["name"]
            if name not in _FIXED_SECTIONS:
                names.append(name)
    return names


def missing_sections(order: pathlib.Path, map_path: pathlib.Path) -> list[str]:
    """Return the ordered names with no matching non-empty input section."""
    present = {section.name for section in hot_order.read_map(map_path)}
    wanted = order_sections(order)
    return [name for name in wanted if name not in present]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--order", type=pathlib.Path,
                        default=ROOT / "tools/game/hot_order.ld")
    parser.add_argument("--map", type=pathlib.Path, required=True)
    args = parser.parse_args(argv)
    missing = missing_sections(args.order, args.map)
    ordered = order_sections(args.order)
    if missing:
        print(f"hot-order: {len(missing)} of {len(ordered)} ordered sections "
              f"are missing from {args.map}:", file=sys.stderr)
        for name in missing[:20]:
            print(f"  {name}", file=sys.stderr)
        return 1
    print(f"hot-order: {len(ordered)} ordered sections present in {args.map}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
