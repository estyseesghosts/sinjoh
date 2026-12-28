# 2026-12-28 S4: reference drift and the lower-menu Town Map decision

The Town Map in the lower menu's panel stays out of 0.1.1. MAP keeps opening
the DS Town Map app on the top screen with its lower-screen controls, which is
retail Platinum's own behaviour and already exercised in LOTUS
(`worklog/2026-11-23-lower-menu.md`). `docs/HARDWARE.md` states the same
scope limit: the lower menu's panel apps are not implemented and those buttons
open the classic start-menu apps instead.

## What "reference 0033-0040" actually names

The plan's numbers are pokeplatinum-3ds's patch stack, not kohjoh's.
`docs/STATUS.md` calls the start menu as the lower menu "reference patch
0032", the panel apps "reference 0033/0035/0036", and the one-read Town Map
data path "reference 0033's data-path part" (landed as `patches/pokeplatinum/0016`).
`worklog/2026-11-23-squares.md` names "the reference's 0041" for the two
squares (landed as `patches/pokeplatinum/0015`). At the pin in
`PROVENANCE.md` (`c84883d`), pokeplatinum-3ds's 0033-0040 are:

1. 0033, "The Town Map in the lower menu's panel" (695 lines), which calls
   `NitroPort_LowerMenuMapBegin`, `MapSprite`, `MapDot`, `MapLayout`,
   `MapText`, `MapEnd` and `NitroPort_LowerMenuSetPanel`.
2. 0034, panel taps making the press's sound, built on 0033's
   `sPortPanelChoice` and `StartMenu_PortShowPanel`.
3. 0035, the bag in the panel (1057 lines), on a 248-line tall layout.
4. 0036, the lower menu as quick access (1090 lines), with panel fades and tabs.
5. 0037, the party in the panel (1781 lines).
6. 0038, the trainer case in the panel (719 lines).
7. 0039, the save in the panel (1502 lines).
8. 0040, the options in the panel (2948 lines).

None of those calls exist in sinjoh's `kj_*` bridge; `docs/ARCHITECTURE.md`
says the patch stack is "re-derived against the `kj_*` bridge instead of
carrying a second renderer's `NitroPort_*` API". 0033's canvas is 256x247 at
15/16, drawn by the 973-line `port_lowermap.c` CPU compositor and handed over
through `NitroPort_LowerMapTakeDirty`, while `docs/PORTING.md` rules out "a
CPU software rasterizer, a full-frame CPU compositor, or a GPU readback path".
Porting the class therefore needs sync-owned engine changes and new UI. That is
a stopping point, not a patch to guess at.

## Kohjoh's current stack and the candidate check

Kohjoh's `patches/pokeheartgold` has no 00xx series. It runs 2001 through
2023 with duplicate numbers (two 2011s, two 2012s, two 2013s), and
`tools/game/check_patches.py` orders patches by sorted filename. Its
widescreen work is indexed in `docs/widescreen-screens.md` and implemented as
layout rows in `src/game/kj_layouts.c` and side rules in
`src/game/kj_sides.c`, not as a game-patch series.

The candidate check by content, against the panel/map class above:

| Candidate | What it does | Panel/map class? |
| --- | --- | --- |
| `2012-flash-darkness-cover-the-wide-top-screen-s-sides-SDK.patch` | Draws four black quads in `src/field/field_flash_darkness.c` to cover HGSS's Flash darkness ring on the wide top screen | No: field 3D effect |
| `2013-battle-tag-hp-objects-for-wide-layout.patch` | Adds `wideHpOffset` to `Sprite` and calls `NitroPort_WideObjScope` around battle HP OBJs | No: battle OBJ scope; Platinum has no `src/battle/battle_hp_bar.c` |
| `2011-field-expose-map-prop-render-visibility-to-the-3DS-port-SDK.patch` | `NitroPort_DebugPropVisibility` around `GF3d_ModelBoxTest` | No: field diagnostic |
| `2013-field-report-map-residency-to-the-3DS-port-SDK.patch` | `NitroPort_DebugMapResidency` over `MapLoadManager_RenderLoadedMaps` | No: field diagnostic |
| `2016-Ask-whether-a-box-is-in-view-in-one-call-SDK_PORT_3D.patch` | `NNS_G3dPortBoxTest` for field box tests | No: already ported as `patches/pokeplatinum/0018` |
| `2012-field-report-billboard-identity-to-the-3DS-port-SDK.patch` | `NitroPort_DebugBillboard` before texture bind | No: field diagnostic |

## Options for the Town Map in the lower menu

1. Keep the DS Town Map app (decided for 0.1.1). No new UI, no engine change,
   retail Platinum behaviour, already exercised in LOTUS.
2. Port reference 0033 in full. Needs sync-owned `NitroPort_LowerMenuMap*`
   engine APIs, a 256x247 tall panel, and the CPU canvas compositor that
   `docs/PORTING.md` excludes. Requires owner sign-off and pndse engine work.
3. Draw the Town Map into sinjoh's existing 256x192 lower panel through the
   g2d atlas, without the CPU compositor. Still new panel UI (layout, sprites,
   text windows, tab and fade behaviour) beyond what the plan names. Requires
   owner sign-off.

Fog A/B stays on the S5 hardware verification list; S4 makes no fog code
change and no hardware claim.
