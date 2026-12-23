# Provenance

Sinjoh is GPL-3.0. This file records what was imported or adapted and from
where. Game data is never imported.

## Engine: pndse

`engine/` is a copy of [estyseesghosts/pndse](https://github.com/estyseesghosts/pndse),
GPL-3.0, at the commit pinned in `upstream.lock`. pndse is the engine
[kohjoh](https://github.com/estyseesghosts/kohjoh) and sinjoh share; its own
`PROVENANCE.md` names its sources. The copy is not edited here.

Earlier versions of sinjoh carried an engine adapted from kohjoh at `fb0440a`.

`tools/azahar/run.ps1` is kohjoh's Azahar harness, used unchanged to stage the
build into a private SD card, run it windowed, take timed screenshots and
collect the program log.

## Game build harness: pokeplatinum-3ds

`src/game.mk`, `src/compat/platinum/include/`, the `prepare_game_*`
tools, `tools/game/game_sources.py`, `tools/game/game_overlays.py`,
`tools/game/make_game_wifi_stubs.py`, `engine/tools/nns_inline_symbols.py`,
`tools/game/png_embed.py` and `builder/` are adapted from
[GabeSud0/pokeplatinum-3ds](https://github.com/GabeSud0/pokeplatinum-3ds)
(GPL-3.0). They compile the original game sources and generate the headers the
decompilation's own Meson rules produce; they are not a renderer. The patches
under `patches/` are that project's game-side and SDK patch stacks, copied
with the file's own provenance header. Sinjoh's runtime, renderer and boot
glue are kohjoh's, and the game's port hooks target kohjoh's compat layer.

## Game-side compatibility: reference, not import

The Platinum game's compiler/ABI/correctness fixes and the shape of the SDK
compatibility layer were derived by reading
[GabeSud0/pokeplatinum-3ds](https://github.com/GabeSud0/pokeplatinum-3ds) at
`c84883d` (GPL-3.0), in particular its `patches/` stacks. Its renderer,
compositor, software 2D path and `NitroPort_*` API are **not** imported: sinjoh
targets kohjoh's `kj_*` bridge instead. Adapted patch files carry a header
naming the source file and commit, and the reason for the change.

## WideArt

`wideart/` contains hand-drawn wide-view bands from `pokeplatinum-3ds`, which
states they contain none of the game's pixels. The sinjoh packer composites
them offline into map-keyed textures; the console only uploads the result.

## Game source

`build/upstream` is a fetch of [pret/pokeplatinum](https://github.com/pret/pokeplatinum)
at the pin in `upstream.lock`, and `build/NitroSDK`/`build/NitroSystem` are the
SDK decompilations named by its subproject wrap files. They are not committed.

## Hardware and platform references

- [coffeepot](https://github.com/estyseesghosts/coffeepot) CTR hardware,
  PICA200 and engineering pages (`ctr/hardware/`, `ctr/engineering/`), used
  for hardware budgets, the GPU model and the C style guide.
- libctru, citro3d, citro2d and 3dstools API documentation.

## Not used

- Any leaked source.
- Any ROM, extracted asset, save, capture or game text.
- Any code from a port that bundles game assets.
