#!/usr/bin/env python3
"""Parse a built .3dsx and prove its SMDH and icon are the release ones.

3dsxtool appends the raw 14016-byte SMDH after the three segments and their
relocation tables. This reads the 3DSX header, walks the relocation tables to
find the segment end, then decodes the SMDH trailing there: magic, the English
short/long/publisher titles, and the 48x48 + 24x24 RGB565 icons.

Usage: python3 tests/native/verify_3dsx_smdh.py build/game/3ds/*.3dsx
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

SMDH_SIZE = 0x36C0
ICON_OFFSET = 0x2040
ICON_BYTES = 48 * 48 * 2
SMALL_ICON_OFFSET = ICON_OFFSET + ICON_BYTES
SMALL_ICON_BYTES = 24 * 24 * 2


def read_utf16_zero(data: bytes) -> str:
    units = struct.unpack(f"<{len(data) // 2}H", data)
    for i, unit in enumerate(units):
        if unit == 0:
            return "".join(chr(u) for u in units[:i])
    return "".join(chr(u) for u in units)


def parse_smdh(smdh: bytes) -> dict[str, object]:
    if len(smdh) != SMDH_SIZE or smdh[:4] != b"SMDH":
        raise ValueError(f"not a 14016-byte SMDH (len {len(smdh)}, magic {smdh[:4]!r})")
    title = smdh[0x08:0x208]
    return {
        "short": read_utf16_zero(title[0:0x80]),
        "long": read_utf16_zero(title[0x80:0x180]),
        "publisher": read_utf16_zero(title[0x180:0x200]),
        "icon": smdh[ICON_OFFSET:ICON_OFFSET + ICON_BYTES],
        "small_icon": smdh[SMALL_ICON_OFFSET:SMALL_ICON_OFFSET + SMALL_ICON_BYTES],
    }


def parse_3dsx(data: bytes) -> tuple[int, bytes]:
    """Return (end of segments/relocations, trailing SMDH bytes)."""
    if len(data) < 0x20 or data[:4] != b"3DSX":
        raise ValueError("not a .3dsx")
    header_size, reloc_hdr_size = struct.unpack_from("<HH", data, 4)
    code, rodata, data_size, bss = struct.unpack_from("<IIII", data, 0x10)
    if header_size < 0x20 or reloc_hdr_size < 8 or reloc_hdr_size % 4:
        raise ValueError("implausible header")
    if data_size < bss:
        raise ValueError("data segment smaller than bss")
    tables = reloc_hdr_size // 4
    stored = (code, rodata, data_size - bss)
    segment_off = header_size + 3 * reloc_hdr_size
    if segment_off + sum(stored) > len(data):
        raise ValueError("truncated segments")
    cursor = segment_off + sum(stored)
    for index in range(3):
        counts = struct.unpack_from(f"<{tables}I", data, header_size + 8 * index)
        for table in range(tables):
            for _ in range(counts[table]):
                if cursor + 4 > len(data):
                    raise ValueError("truncated relocation table")
                cursor += 4
    return cursor, data[cursor:]


def icon_stats(icon: bytes) -> dict[str, object]:
    words = struct.unpack(f"<{len(icon) // 2}H", icon)
    colors = set(words)
    reds = [(w >> 11) & 0x1F for w in words]
    greens = [(w >> 5) & 0x3F for w in words]
    blues = [w & 0x1F for w in words]
    return {
        "distinct_colors": len(colors),
        "total_pixels": len(words),
        "red_range": [min(reds), max(reds)],
        "green_range": [min(greens), max(greens)],
        "blue_range": [min(blues), max(blues)],
    }


def verify(path: Path, expects: dict[str, str] | None = None) -> dict[str, object]:
    data = path.read_bytes()
    seg_end, smdh_bytes = parse_3dsx(data)
    if len(smdh_bytes) != SMDH_SIZE or smdh_bytes[:4] != b"SMDH":
        raise ValueError(f"no SMDH appended ({len(smdh_bytes)} trailing bytes after {seg_end:#x})")
    smdh = parse_smdh(smdh_bytes)
    stats = icon_stats(smdh["icon"])
    small = icon_stats(smdh["small_icon"])
    if seg_end > len(data) - SMDH_SIZE:
        raise ValueError("SMDH overlaps the relocation tables")
    if stats["distinct_colors"] < 8 or small["distinct_colors"] < 4:
        raise ValueError("icon looks blank or placeholder")
    if expects:
        for key, expected in expects.items():
            if smdh[key] != expected:
                raise ValueError(f"{key}: expected {expected!r}, got {smdh[key]!r}")
    return {
        "file": str(path),
        "size": len(data),
        "segments_end": seg_end,
        "smdh_offset": len(data) - SMDH_SIZE,
        "short": smdh["short"],
        "long": smdh["long"],
        "publisher": smdh["publisher"],
        "icon": stats,
        "small_icon": small,
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: verify_3dsx_smdh.py FILE.3dsx [...]", file=sys.stderr)
        return 2
    for arg in sys.argv[1:]:
        record = verify(Path(arg), {"short": "Sinjoh Platinum", "publisher": "sinjoh"})
        print(f"PASS {record['file']}")
        print(f"  segments end {record['segments_end']:#x}, SMDH at "
              f"{record['smdh_offset']:#x} ({SMDH_SIZE} bytes)")
        print(f"  short={record['short']!r} publisher={record['publisher']!r}")
        print(f"  long={record['long']!r}")
        print(f"  icon 48x48: {record['icon']}, small 24x24: {record['small_icon']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
