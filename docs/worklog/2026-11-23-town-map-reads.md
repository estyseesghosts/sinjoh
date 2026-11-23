# 2026-11-23 the Town Map's blocks and flags read once

A preparatory part of the remaster's Town Map panel: the Town Map's block
table and its description-flag table are now read in one read each, not one
read an entry. This is reference 0033's data-path hunks; the panel's layout,
sprites and text are not in this change.

## Why

Each `FS_ReadFile` of the cartridge costs the port the DS's time for that
read. The reference's lower menu works the map out as the player walks, so it
needs the blocks and flags without a read per entry; the Town Map app itself
opens with fewer reads as well. `town_map/map_blocks.c` now reads
`blockList->entries` in one `FS_ReadFile` and then numbers the entries;
`town_map/context.c` allocates the whole flag array, reads it at once, and
walks it to fill `ctx->descCheckResults`. The values are the same as the
per-entry loop computed; only the number of reads changes. The flag array's
free moved with the allocation (`Heap_Free(allFlags)` in the port path); the
first build's partial port left the upstream free of the per-entry pointer
and GCC's `may be used uninitialized` warning caught it (see `docs/LESSONS.md`).

`patches/pokeplatinum/0016` holds the change, behind `SDK_PORT_3DS` so the
upstream per-entry path stays for any non-port build.

## Verified in LOTUS

Debug build `sinjoh-e7e5424634a3-dirty-dbg` (artifact SHA
`b52744819d90edb9…`), LOTUS MCP, the real save at the Mt. Coronet save
point. MAP in the lower menu opened the Town Map app: the top screen showed
the map with its "Route 211" name bar and player/cursor markers, and the
bottom screen showed the guide page. B closed it back to the menu; opening it
a second time and closing it again exercised the one-read flag allocation and
its `Heap_Free(allFlags)` twice without a crash. The compiler's
`may be used uninitialized` warning on the first partial port was the signal
for the free fix (see `docs/LESSONS.md`); the rebuilt file has no such
warning.

## Not covered

- The Town Map in the lower menu's panel is not implemented. It needs the
  panel's tall layout (the reference's panel is 256x247; sinjoh's is the
  256x192 layout at 15/16) and the reference's `port_lowermap.c` renderer
  (973 lines: the map's BG/OBJ composite, town blocks, hidden places, dots,
  zoomed guide page, text windows and dirty-row scaling). That is a slice of
  its own, not a single bounded change.
- No real-O3DS run. **O3DS_UNTESTED.**
