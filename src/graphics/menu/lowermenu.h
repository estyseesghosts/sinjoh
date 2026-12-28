#ifndef KJ_GRAPHICS_MENU_LOWERMENU_H
#define KJ_GRAPHICS_MENU_LOWERMENU_H

#include "runtime/kj_bridge.h"

#include <stdbool.h>

/*
 * The field's lower screen: pokeplatinum-3ds's remaster layout, drawn as
 * GPU quads instead of a CPU surface (REMASTER.md, "The lower screen as a
 * menu"): on the left a panel with the DS's own lower screen in it (the
 * Poketch in the field), on the right a column of eight buttons with their
 * icons and names, and two squares for the registered items.
 *
 * Engine side only: the panel reuses the 2D interpreter with a view, and
 * the chrome and the small font are procedural DS tiles in the same atlas
 * the game's layers use, so nothing is converted or uploaded per frame.
 */

/* `root` is the program's data root (sdmc:/3ds/sinjoh). The layout is on;
 * <root>/menu.txt containing "off" disables it for comparison. The game
 * turns it on and off where the Poketch is the field's lower screen
 * (patches/pokeplatinum/0012), so nothing else shows it. */
bool kj_lowermenu_init(const char *root);

bool kj_lowermenu_active(void);
void kj_lowermenu_set_active(bool on);

/* Which control the cursor is on (0..7: a button; 8..9: a square; -1 for
 * none: the start menu is closed). The game drives it from its own cursor. */
void kj_lowermenu_set_selection(int index);
int kj_lowermenu_selection(void);

/* Which of the eight buttons and the two squares can be used, a bit each
 * (bits 0-7 buttons, 8-9 squares), as the game's start menu says; the rest
 * are drawn dimmed and ignore taps. */
void kj_lowermenu_set_buttons(uint32_t mask);
uint32_t kj_lowermenu_buttons(void);

/* A tap on a button or square, as that control's index (-1 for none). The
 * game takes it (clearing it) from its field input or its start menu;
 * pending peeks without clearing, so a tap can open the menu on a button. */
int kj_lowermenu_take_press(void);
int kj_lowermenu_press_pending(void);

/* The two squares under the buttons hold the registered items: `item` 0
 * empties the square. `tiles` is the item's 32x32 4bpp picture (sixteen
 * DS tiles in rows of four) and `colors` its sixteen BGR555 colours, read
 * from itemtool/itemdata/item_icon.narc; `icon_member` and `palette_member`
 * identify what `tiles`/`colors` came from, so the game may pass them every
 * frame and the engine only converts them again when they change
 * (pokeplatinum-3ds's NitroPort_LowerMenuSetItem). */
void kj_lowermenu_set_item(int square, int item, int icon_member, int palette_member,
                           const uint8_t *tiles, const uint16_t *colors);

/* The port's own second-square item (the one on Y before the current one).
 * It is not part of the save, so it is kept in <root>/items.txt. */
int kj_lowermenu_item2(void);
void kj_lowermenu_set_item2(int item);

/* Whether the remaster layout exists at all (menu.txt did not turn it
 * off), whether or not the field currently shows it. */
bool kj_lowermenu_available(void);

/* Draw the whole lower screen: chrome, the DS engine's display in the
 * panel, and the buttons. Called instead of kj_screen_draw for the bottom
 * screen while the menu is on. */
void kj_lowermenu_draw(const kj_frame_input *in, int engine);

/* Rescale a DS touch coordinate from the engine's global 4/5 panel mapping
 * to the panel view's own scale, when the touch lies inside the panel rect.
 * x and y are in/out; returns true when they were changed. The game's touch
 * converter (touch_pad.c) calls this so the shrunken DS lower screen under
 * the finger matches the coordinates the game receives. */
bool kj_lowermenu_panel_touch(uint16_t *x, uint16_t *y);

#endif
