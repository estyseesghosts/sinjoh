# sinjoh

a reimplementation of [pokeplatinum-3ds](https://github.com/gabesud0/pokeplatinum-3ds) that works on the original nintendo 3ds 

this game runs at full-speed on original 2011 3DS hardware. no interpolated 60FPS or stereo 3D. 

with technique as done in [kohjoh](https://github.com/estyseesghosts/kohjoh) and detailed further in [coffeepot](https://github.com/estyseesghosts/coffeepot)

this repository does not include any nintendo assets or code. to play this port, you need your own retail copy of pokemon platinum - SHA-1 `0862ec35b24de5c7e2dcb88c9eea0873110d755c`.

complain about this project [on discord](https://discord.gg/wJNprjYCun)

---

A native Nintendo 3DS source port of **Pokémon Platinum**, built for the
**original 2011 3DS** (and 2DS) at stock clock and 64 MB application memory.

Sinjoh is a new runtime, not a fork of `pokeplatinum-3ds`. Its internals are
**kohjoh's**: the HGSS Old-3DS port's single game-owned frame loop, GPU-native
2D tile atlas, object-space retained 3D with a PICA matrix palette, baked CPU
lighting for stable lists, decoded-ADPCM cache, and conservative pacing. The
game itself is the pinned `pret/pokeplatinum` decompilation, compiled for the
3DS's ARM11 against a NitroSDK compatibility layer, exactly as kohjoh compiles
HeartGold.

The target experience is the `pokeplatinum-3ds` remaster on hardware that
project does not support. What the current tree does:

- both screens filled: a 400x240 top target with the DS's 256x192 picture at
  1.25x in the middle 320 columns and 40-pixel side bands, and a 320x240
  lower screen that becomes the remaster menu while the Pokétch is up;
- 3D drawn on the GPU from object-space retained geometry, with the DS's fog
  table feeding the PICA's fog unit;
- crisp GPU-rendered 2D from a tile atlas;
- WideArt pictures packed at build time and uploaded once. No scene side
  rules select them yet, so the side bands currently come from stretched
  edge tiles;
- 30 Hz presentation by contract, no interpolation, no stereo, no sun
  shadows, no 2x2 supersampling, no xBRZ.

Those exclusions are deliberate. The GPU is the same 268 MHz PICA200 on both
models; the New 3DS's advantage is CPU and RAM. Sinjoh spends the O3DS budget
on CPU work removed (retained geometry, atlas 2D, ADPCM cache) and keeps GPU
work flat.

## Status

Boots the retail game through title, opening and save load into the field, with
both screens filled and the lower-screen remaster menu live. The 2D and 3D
paths are GPU-native, the field is a measured steady state (windowed LOTUS,
600-picture windows, `[perf]`/`[gpu]`/`[ds]` counters), and the last passes have
been work removal rather than feature work: a display-list cache, retained
band quads, a keystream cache for the Pokemon cipher, per-batch 3D state
filtering, and a decoded-ADPCM cache. `docs/STATUS.md` has the numbers;
`docs/ARCHITECTURE.md` explains how a frame is put together and how to measure
one.

Nothing here is certified on O3DS hardware. LOTUS and Azahar are integration
debuggers, not timing authorities; only counts of work removed transfer to the
stock console. The field's framing, the 3D wide camera and the lower menu's
apps are the open correctness items.

## Install from a release

This repository does not contain any game data. You need a 3DS with custom
firmware (Luma3DS), the Homebrew Launcher, and your own unmodified Platinum
`.nds`.

The easy route is **johjoh**, the graphical installer in the same release (the
`.AppImage` on Linux, the `.exe` on Windows). Add your ROM, choose the SD card,
press Install. It writes the `.3dsx`, the `.pak` and a HOME Menu forwarder CIA
in one step. It can also set the overworld scale and your cheats.

The manual route needs Python 3.10+ on your PC:

1. Download from the [latest release](../../releases/latest):
   `sinjoh-platinum.3dsx` and `sinjoh-asset-tools.zip`.
2. Copy the `.3dsx` to `sdmc:/3ds/`, keeping the name.
3. Unzip `sinjoh-asset-tools.zip`. On Windows drag your `.nds` onto
   `prepare.bat`; elsewhere run `python3 prepare.py your-game.nds`. It checks
   the dump and writes `3ds/sinjoh/data/platinum.pak` and its manifest; add
   `--sd E:\` to write straight to the card.
4. Copy the produced `3ds/` folder to the card's root if you did not use
   `--sd`, then launch **Sinjoh Platinum** from the Homebrew Launcher.
5. Optional: install `sinjoh-platinum.cia` with FBI once for a HOME Menu
   shortcut to that same `.3dsx`.

Never share the `.pak` files: they contain your game's data. `sinjoh-platinum-dbg.3dsx`
is the measurement build (perf counters on); it is slower and only useful for
profiling.

## Overworld scale

Create `sdmc:/3ds/sinjoh/config.txt` to choose how the field's 3D world is
projected. The file is read once at startup. The interface projection (text,
menus, dialogue) stays at 1.25x in every mode, and the lower screen stays
legacy.

```ini
field_scale = 1x
```

`legacy`, the default, draws the DS's 256x192 world at 1.25x into the
400x240 top target, centred with 40-pixel side bands. `1x` draws the full
DS world at one pixel per output pixel, centred with letterbox margins.
`2x` renders a cropped 200x120 central window of the DS world at 1:1 into
a 256x128 offscreen texture and composites it with nearest-neighbour at
2x2 output pixels per DS pixel, so the view zooms in and cuts off the
sides. It falls back to `legacy` if that texture cannot be allocated.
Only the top screen's field scenes use these modes; everything else stays
on the legacy interface projection.

## Cheats

Tick Cheats in johjoh, or unzip `sinjoh-cheats.zip` from the release into
`sdmc:/3ds/sinjoh/`. Then turn on what you want in `cheats/cheats.txt`, one per
line. With `menu = on` you can do the rest in the game: press SELECT while you
walk around. Without the file, or with a line missing, the game plays as the original.
The file is read once at startup.

```ini
# on or off
hm_without_move = on
type_hints = on
```

There are two guides:

*   The [cheats guide](engine/cheats/README.md) lists every switch and script,
    their settings, and what they can and can't do.
*   The [scripting guide](engine/cheats/SCRIPTING.md) explains how to write your
    own.

Both say where HeartGold and SoulSilver differ from Platinum. The scripts and a
sample `cheats.txt` are in [engine/cheats](engine/cheats).

## Layout

```
engine/        pndse, the engine sinjoh shares with kohjoh (GPL-3.0);
               change it in its own repository, not here
src/           what is Platinum's own
  game.mk      builds the game, the SDKs and the engine into one program
  compat/      Platinum's build settings and headers
  game/        the port's description, screens and hooks
  graphics/    the lower-screen menu
tools/
  game/        bootstrap, source inventory, overlay map, build driver
  forwarder/   HOME Menu CIA forwarder (see docs/FORWARDER.md)
  lotus_mcp.py MCP client for windowed LOTUS
wideart/       hand-drawn wide-view bands (no game pixels)
patches/       sinjoh patch stacks (pokeplatinum, NitroSDK, NitroSystem)
docs/          architecture, porting plan, LOTUS findings, provenance
```

## Build

Prerequisites: devkitPro (`devkitARM`, `libctru`, `citro3d`, `3dstools`,
`picasso`) and Git for Windows on PATH ahead of MSYS2's git.

```sh
python tools/game/bootstrap.py        # pinned decomp + SDKs, apply patches
pwsh tools/build.ps1                  # release:  build/game/3ds/sinjoh-platinum.3dsx
pwsh tools/build.ps1 -Profile 1       # debug:    build/game/3ds-prof/sinjoh-platinum-dbg.3dsx
pwsh tools/build.ps1 -All             # both, side by side
```

The two profiles use separate build trees (`build/game/3ds` and
`build/game/3ds-prof`, and likewise for `libnitro`/`libnitrosystem`), so a
build never reuses objects compiled under the other profile's flags. The debug
build turns on the `[perf]`/`[gpu]`/`[pace]`/`[snd*]` counters and nothing
else; it is the one to use for measurements. On Windows, run make from the
devkitPro MSYS2 shell with Git for Windows first on `PATH` (its own git can
fetch over HTTPS; MSYS2's cannot).

The data pack needs the player's own Platinum dump, never committed. One
script does the whole job (check the dump, extract, pack, verify the pack, and
stage the built programs beside it):

```sh
python builder/prepare.py path/to/platinum.nds            # -> sinjoh-sd/3ds/
python builder/prepare.py path/to/platinum.nds --sd E:\   # write to the card
```

On Windows, dragging the `.nds` onto `builder/prepare.bat` does the same. The
result is an SD-card root; copy its `3ds` folder to the card's root. The
`.pak` is your game's data: never commit or share it. For a single pack
instead, `builder/extract_rom.py` and `builder/pack.py` still work on their
own. `pwsh tools/azahar/run.ps1 -Edition platinum -Pack ... -Manifest ...`
stages a pack for Azahar and collects screenshots and the log.

## HOME Menu forwarder

`tools/forwarder/` builds a small CIA that starts
`sdmc:/3ds/sinjoh-platinum.3dsx` from the HOME Menu. It contains no game code;
install it once with FBI and update the `.3dsx` normally.

```sh
pwsh tools/forwarder/build.ps1    # -> build/forwarder/sinjoh-platinum.cia
```

It needs `makerom` and `bannertool` in addition to devkitPro; see
`docs/FORWARDER.md` for the tool paths, title identity and limits.

## Provenance and licence

Sinjoh's own code is GPL-3.0. The engine is adapted from
[`kohjoh`](https://github.com/estyseesghosts/kohjoh) (GPL-3.0). The game-side
compatibility work is derived from the patch stack of
[`pokeplatinum-3ds`](https://github.com/GabeSud0/pokeplatinum-3ds) (GPL-3.0);
its renderer is **not** imported. See `PROVENANCE.md` and `NOTICE.md`.

No ROM, extracted asset, save or captured game image belongs in this
repository or its artifacts.
