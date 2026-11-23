# 2026-11-23 lower-screen menu exercise

The field's lower-screen menu had been built and drawn, but its tap routing
and every app it opens were never exercised. This pass drove the real save in
LOTUS MCP and tapped each of the eight buttons in turn.

## Setup

- LOTUS v0.1.4, windowed MCP, CITnLO worker (Vulkan renderer, no fallback).
- Debug build `sinjoh-a802adbcfc93-dirty-dbg` (`build/game/3ds-prof`).
- Primary card `sinjoh` with its own save; title -> Continue -> journal ->
  START to dismiss -> field.

## Result: every button reached its app and returned

| Button | Opened | Return |
| --- | --- | --- |
| MAP | DS Town Map on the top screen and its lower-screen controls | B |
| POKEMON | party screen (six Pokémon, choose/cancel) | B |
| BAG | bag with pocket icons and item description | B |
| TRAINER | trainer card and the Gym Leaders lower screen | B |
| POKEDEX | Sinnoh Pokédex list and the search/check lower screen | B |
| POKETCH | closes back to the field with the panel still showing the Poketch | - |
| SAVE | save summary and YES/NO prompt on the top screen | B |
| OPTIONS | options page with its description bar | B |

B returns to the field with the lower menu and the cursor on the last button,
which is the intended behaviour (the start menu hands control back).

## Cursor movement and wrap

With the menu open (X, or a tap on a button; the first X during the location
banner correctly does nothing), the selected button is the brown one with the
orange left accent. From BAG, DOWN selected TRAINER; four more DOWNs reached
OPTIONS; one more DOWN wrapped to MAP; UP from MAP wrapped to OPTIONS. B
closed the menu and the field returned with no selection. This covers
`StartMenu_PortSelect`'s `PAD_KEY_UP`/`PAD_KEY_DOWN` walk and its modulo
wrap through the usable buttons.

Build `sinjoh-1774be6ee504-dirty-dbg`, same card and save.

## Still open

- The registered-item squares (the two tiles under the buttons) are drawn but
  `sample_touch` only hit-tests `BTN_X..BTN_X + BTN_W`; a tap on a square
  does nothing. Tapping them is therefore untested because there is no
  behaviour yet.
- The field's 3D picture is still framed into the sub-rectangle described in
  `docs/STATUS.md`; the saved frame shows a full `0,0,255,191` viewport, so
  the framing is the scene's own camera/projection rather than the port's
  viewport mapping.
