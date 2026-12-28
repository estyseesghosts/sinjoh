/*
 * lowermenu.c: the field's lower screen as pokeplatinum-3ds lays it out
 * (docs/REMASTER.md, "The lower screen as a menu").
 *
 *   +--------------------------------------------------------------+
 *   | POKEMON PLATINUM                                             |
 *   |  +------------------------+  +---------------------------+   |
 *   |  |                        |  | [icon] MAP                |   |
 *   |  |   the DS's own lower   |  | [icon] POKEMON            |   |
 *   |  |   screen (Poketch)     |  | [icon] BAG                |   |
 *   |  |   224x168 (15/16)      |  | ...                       |   |
 *   |  +------------------------+  +---------------------------+   |
 *   |                              [item] [item]                   |
 *   +--------------------------------------------------------------+
 *
 * Everything is drawn with the same atlas and the same 2D program as the
 * game's layers: the panel is the 2D interpreter through a view, the chrome
 * is one batch of tinted white tiles, and the font and icons are procedural
 * 4bpp DS tiles converted once into atlas slots. No CPU surface, no texture
 * uploads, no per-frame readback: two tile batches and the panel's own
 * layers per frame.
 *
 * The chrome is tinted tiles rather than untextured vertex-coloured quads:
 * the PICA draws both, but the tile path is the one the game's own layers
 * exercise on every frame, and it keeps the whole lower screen in one
 * texture/one TEV mode. Azahar draws the untextured REPLACE(primary) batch
 * as nothing (build/azahar/fillprobe8); the tinted tile batch draws it.
 */

#include "graphics/menu/lowermenu.h"

#include "diagnostics/log.h"
#include "graphics/g2d/g2d.h"
#include "graphics/pica/targets.h"
#include "graphics/resources/atlas.h"

#include <stdio.h>
#include <string.h>

#define SCREEN KJ_SCREEN_BOTTOM

/* The panel and the button column, in the lower screen's 320x240 pixels. */
#define PANEL_X 7
#define PANEL_Y 29
#define PANEL_W 224 /* the DS's 256 at 15/16 */
#define PANEL_H 168 /* the DS's 192 at 15/16 */
#define BTN_X 238
#define BTN_Y0 26
#define BTN_W 78
#define BTN_H 20
#define BTN_STEP 21
#define BTN_COUNT 8
#define ITEM_Y 203
#define ITEM_W 34
#define SQUARE_COUNT 2
#define PRESS_COUNT (BTN_COUNT + SQUARE_COUNT)
#define SQUARE_X(i) (BTN_X + (i) * (ITEM_W + 4))

#define RGBA(r, g, b) ((uint32_t)(r) | ((uint32_t)(g) << 8) | ((uint32_t)(b) << 16) | 0xFF000000u)

#define COL_BG RGBA(18, 18, 24)
#define COL_HEADER RGBA(28, 34, 52)
#define COL_BORDER RGBA(88, 96, 120)
#define COL_PANEL RGBA(8, 8, 8)
#define COL_BTN RGBA(40, 44, 56)
#define COL_BTN_DIM RGBA(26, 28, 34)
#define COL_BTN_SEL RGBA(104, 68, 32)
#define COL_ACCENT RGBA(240, 168, 64)
#define COL_DIM RGBA(112, 112, 112)

static bool s_enabled = true; /* the remaster layout (menu.txt "off" disables it) */
static bool s_field_on;       /* the game says the Poketch is the lower screen */
static int s_selection = -1;
static uint32_t s_buttons = 0xFFu; /* the buttons the game says can be used */
static int s_press = -1;           /* a tapped button, until the game takes it */
static bool s_touch_was;           /* the touch state at the last draw */

/* ------------------------------------------------------------- the font */

/*
 * 5x7 glyphs in the top five bits of an 8-pixel row, centred in an 8x8 DS
 * tile. The order matches GLYPHS.
 */
static const char GLYPHS[] = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-./:";
static const uint8_t GLYPH_ROWS[][8] = {
    {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00}, /* space */
    {0x70, 0x88, 0x88, 0xF8, 0x88, 0x88, 0x88, 0x00}, /* A */
    {0xF0, 0x88, 0x88, 0xF0, 0x88, 0x88, 0xF0, 0x00}, /* B */
    {0x70, 0x88, 0x80, 0x80, 0x80, 0x88, 0x70, 0x00}, /* C */
    {0xE0, 0x90, 0x88, 0x88, 0x88, 0x90, 0xE0, 0x00}, /* D */
    {0xF8, 0x80, 0x80, 0xF0, 0x80, 0x80, 0xF8, 0x00}, /* E */
    {0xF8, 0x80, 0x80, 0xF0, 0x80, 0x80, 0x80, 0x00}, /* F */
    {0x70, 0x88, 0x80, 0xB8, 0x88, 0x88, 0x78, 0x00}, /* G */
    {0x88, 0x88, 0x88, 0xF8, 0x88, 0x88, 0x88, 0x00}, /* H */
    {0xF8, 0x20, 0x20, 0x20, 0x20, 0x20, 0xF8, 0x00}, /* I */
    {0x38, 0x10, 0x10, 0x10, 0x10, 0x90, 0x60, 0x00}, /* J */
    {0x88, 0x90, 0xA0, 0xC0, 0xA0, 0x90, 0x88, 0x00}, /* K */
    {0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0xF8, 0x00}, /* L */
    {0x88, 0xD8, 0xA8, 0xA8, 0x88, 0x88, 0x88, 0x00}, /* M */
    {0x88, 0xC8, 0xA8, 0x98, 0x88, 0x88, 0x88, 0x00}, /* N */
    {0x70, 0x88, 0x88, 0x88, 0x88, 0x88, 0x70, 0x00}, /* O */
    {0xF0, 0x88, 0x88, 0xF0, 0x80, 0x80, 0x80, 0x00}, /* P */
    {0x70, 0x88, 0x88, 0x88, 0xA8, 0x90, 0x68, 0x00}, /* Q */
    {0xF0, 0x88, 0x88, 0xF0, 0xA0, 0x90, 0x88, 0x00}, /* R */
    {0x78, 0x80, 0x80, 0x70, 0x08, 0x08, 0xF0, 0x00}, /* S */
    {0xF8, 0x20, 0x20, 0x20, 0x20, 0x20, 0x20, 0x00}, /* T */
    {0x88, 0x88, 0x88, 0x88, 0x88, 0x88, 0x70, 0x00}, /* U */
    {0x88, 0x88, 0x88, 0x88, 0x88, 0x50, 0x20, 0x00}, /* V */
    {0x88, 0x88, 0x88, 0xA8, 0xA8, 0xD8, 0x88, 0x00}, /* W */
    {0x88, 0x88, 0x50, 0x20, 0x50, 0x88, 0x88, 0x00}, /* X */
    {0x88, 0x88, 0x50, 0x20, 0x20, 0x20, 0x20, 0x00}, /* Y */
    {0xF8, 0x08, 0x10, 0x20, 0x40, 0x80, 0xF8, 0x00}, /* Z */
    {0x70, 0x88, 0x98, 0xA8, 0xC8, 0x88, 0x70, 0x00}, /* 0 */
    {0x20, 0x60, 0x20, 0x20, 0x20, 0x20, 0x70, 0x00}, /* 1 */
    {0x70, 0x88, 0x08, 0x30, 0x40, 0x80, 0xF8, 0x00}, /* 2 */
    {0xF8, 0x10, 0x20, 0x10, 0x08, 0x88, 0x70, 0x00}, /* 3 */
    {0x10, 0x30, 0x50, 0x90, 0xF8, 0x10, 0x10, 0x00}, /* 4 */
    {0xF8, 0x80, 0xF0, 0x08, 0x08, 0x88, 0x70, 0x00}, /* 5 */
    {0x30, 0x40, 0x80, 0xF0, 0x88, 0x88, 0x70, 0x00}, /* 6 */
    {0xF8, 0x08, 0x10, 0x20, 0x40, 0x40, 0x40, 0x00}, /* 7 */
    {0x70, 0x88, 0x88, 0x70, 0x88, 0x88, 0x70, 0x00}, /* 8 */
    {0x70, 0x88, 0x88, 0x78, 0x08, 0x10, 0x60, 0x00}, /* 9 */
    {0x00, 0x00, 0x00, 0x70, 0x00, 0x00, 0x00, 0x00}, /* - */
    {0x00, 0x00, 0x00, 0x00, 0x00, 0x60, 0x60, 0x00}, /* . */
    {0x08, 0x10, 0x10, 0x20, 0x40, 0x40, 0x80, 0x00}, /* / */
    {0x00, 0x60, 0x60, 0x00, 0x60, 0x60, 0x00, 0x00}, /* : */
};

/* The eight buttons, in order. */
static const char *const LABELS[BTN_COUNT] = {"MAP",     "POKEMON", "BAG",  "TRAINER",
                                              "POKEDEX", "POKETCH", "SAVE", "OPTIONS"};

/* 8x8 button icons: map, Poké Ball, bag, trainer, Pokédex, Pokétch, save,
 * options. */
static const uint8_t ICONS[BTN_COUNT][8] = {
    {0x00, 0x7C, 0x44, 0x54, 0x44, 0x7C, 0x00, 0x00}, /* map */
    {0x3C, 0x7E, 0xFF, 0xFF, 0xFF, 0xFF, 0x7E, 0x3C}, /* ball */
    {0x18, 0x3C, 0x66, 0xFF, 0xFF, 0xFF, 0x7E, 0x3C}, /* bag */
    {0x18, 0x18, 0x7E, 0xFF, 0x7E, 0x3C, 0x66, 0x66}, /* trainer */
    {0x7E, 0x42, 0x7E, 0x42, 0x7E, 0x42, 0x7E, 0x00}, /* dex */
    {0x3C, 0x42, 0x99, 0xA1, 0xA1, 0x99, 0x42, 0x3C}, /* poketch */
    {0xFF, 0x81, 0xBD, 0xBD, 0x81, 0xB5, 0x81, 0xFF}, /* save */
    {0x24, 0x7E, 0xFF, 0xDB, 0xDB, 0xFF, 0x7E, 0x24}, /* options */
};

#define GLYPH_COUNT ((int)(sizeof(GLYPHS) - 1))
static uint8_t s_glyph_tiles[sizeof(GLYPHS) - 1][32];
static uint8_t s_icon_tiles[BTN_COUNT][32];
static uint8_t s_white_tile[32];
static bool s_tiles_built;

/* Index 1 is the glyph's ink; index 0 is transparent (the atlas clears
 * alpha for palette entry 0). */
static uint16_t s_palette_colors[16] = {0x0000, 0x7FFF};
static kj_palette s_pal = {.colors = s_palette_colors, .count = 16};

/* ------------------------------------------------------------ the tiles */

/* A DS 4bpp tile from an 8x8 bitmap: two pixels per byte, low nibble first. */
static void expand_tile(uint8_t out[32], const uint8_t rows[8]) {
    memset(out, 0, 32);
    for (int r = 0; r < 8; ++r) {
        for (int c = 0; c < 8; ++c) {
            if (rows[r] & (0x80u >> c)) {
                out[r * 4 + c / 2] |= (uint8_t)(1u << ((c & 1) * 4));
            }
        }
    }
}

static void build_tiles(void) {
    if (s_tiles_built) {
        return;
    }
    for (int i = 0; i < GLYPH_COUNT; ++i) {
        expand_tile(s_glyph_tiles[i], GLYPH_ROWS[i]);
    }
    for (int i = 0; i < BTN_COUNT; ++i) {
        expand_tile(s_icon_tiles[i], ICONS[i]);
    }
    for (int i = 0; i < 32; ++i) {
        s_white_tile[i] = 0x11; /* every pixel is palette entry 1 (white) */
    }
    s_tiles_built = true;
}

static uint16_t glyph_slot(int g) {
    kj_palette_check(&s_pal);
    const kj_tile_ref t =
        kj_atlas_tile(0xF2u, s_glyph_tiles[g], (uint32_t)g, false, &s_pal, 0xF201u);
    return (t.valid && !t.transparent) ? t.slot : (uint16_t)0xFFFF;
}

static uint16_t icon_slot(int i) {
    kj_palette_check(&s_pal);
    const kj_tile_ref t =
        kj_atlas_tile(0xF3u, s_icon_tiles[i], (uint32_t)i, false, &s_pal, 0xF202u);
    return (t.valid && !t.transparent) ? t.slot : (uint16_t)0xFFFF;
}

/* The chrome is tinted atlas tiles too: a solid white 8x8 tile stretched
 * by nearest sampling takes the vertex colour, exactly as a DS BG or OBJ
 * takes its palette's. On the PICA that is one textured draw for the whole
 * layout, and it is the same path the game's own layers already use. */
static uint16_t white_slot(void) {
    kj_palette_check(&s_pal);
    const kj_tile_ref t = kj_atlas_tile(0xF4u, s_white_tile, 0, false, &s_pal, 0xF203u);
    return (t.valid && !t.transparent) ? t.slot : (uint16_t)0xFFFF;
}

/* ------------------------------------------------------ the squares' items */

/*
 * The two squares under the buttons hold the registered items. The game
 * hands each one its item and the picture it draws, a 32x32 4bpp DS tile
 * set (sixteen tiles in rows of four) with a sixteen-colour palette, read
 * from itemtool/itemdata/item_icon.narc (pokeplatinum-3ds's
 * NitroPort_LowerMenuSetItem). The engine only converts and draws it.
 */
typedef struct item_picture {
    uint8_t tiles[16][32];
    uint16_t colors[16];
    kj_palette pal;
    int item;
    int icon_member;
    int palette_member;
    bool valid;
} item_picture;

static item_picture s_items[SQUARE_COUNT];
static int s_item2; /* the port's second-square item (items.txt) */
static char s_root[128];

static bool read_item2_file(const char *path, int *out_item) {
    FILE *f = fopen(path, "r");
    if (f == NULL) {
        return false;
    }
    int item = 0;
    const bool ok = fscanf(f, "%d", &item) == 1 && item > 0;
    fclose(f);
    if (ok) {
        *out_item = item;
    }
    return ok;
}

static void load_item2(void) {
    char path[160], tmp[168];
    snprintf(path, sizeof(path), "%s/items.txt", s_root);
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    int item = 0;
    if (!read_item2_file(path, &item)) {
        /* A complete .new file is left behind when power goes between
         * writing it and replacing the old path (engine/src/cheats/state.c). */
        (void)read_item2_file(tmp, &item);
    }
    if (item > 0) {
        s_item2 = item;
    }
}

static int glyph_index(char ch) {
    if (ch >= 'a' && ch <= 'z') {
        ch = (char)(ch - 'a' + 'A');
    }
    const char *p = strchr(GLYPHS, ch);
    return p != NULL ? (int)(p - GLYPHS) : 0;
}

static void push_text(kj_g2d_tile_rect *tiles, int *count, int x, int y, const char *text,
                      uint32_t tint) {
    for (; *text != '\0'; ++text, x += 8) {
        const int g = glyph_index(*text);
        if (g == 0) {
            continue;
        }
        const uint16_t slot = glyph_slot(g);
        if (slot == (uint16_t)0xFFFF) {
            continue;
        }
        tiles[(*count)++] = (kj_g2d_tile_rect){x, y, x + 8, y + 8, slot, tint};
    }
}

/* --------------------------------------------------------------- public */

bool kj_lowermenu_init(const char *root) {
    build_tiles();
    s_selection = -1;
    s_field_on = false;
    s_buttons = 0x3FFu;
    s_press = -1;
    s_touch_was = false;
    memset(s_items, 0, sizeof(s_items));
    snprintf(s_root, sizeof(s_root), "%s", root);
    load_item2();

    /* The game turns the menu on and off where the DS's lower screen is the
     * field's (the Poketch's bottom-screen handlers); this file only lets a
     * run opt out for comparison. */
    char path[160];
    snprintf(path, sizeof(path), "%s/menu.txt", root);
    FILE *f = fopen(path, "r");
    if (f != NULL) {
        char line[16] = {0};
        if (fgets(line, sizeof(line), f) != NULL &&
            (strncmp(line, "off", 3) == 0 || strncmp(line, "0", 1) == 0)) {
            s_enabled = false;
        }
        fclose(f);
    }
    kj_log("[menu] lower-screen field menu %s (%s)", s_enabled ? "enabled" : "off", path);
    return true;
}

bool kj_lowermenu_active(void) {
    return s_enabled && s_field_on;
}

void kj_lowermenu_set_active(bool on) {
    if (s_field_on != on) {
        kj_log("[menu] field lower screen %s", on ? "on" : "off");
    }
    s_field_on = on;
    if (on) {
        /* sample_touch() does not run while the menu is inactive, so the
         * last observed touch state can be stale on activation. Resync it
         * to the live input instead of treating a held touch as a new tap,
         * and drop any press queued before this activation. */
        const kj_input *in = kj_ctr_input();
        s_touch_was = in != NULL && in->touch;
        s_press = -1;
    }
}

void kj_lowermenu_set_selection(int index) {
    s_selection = (index >= 0 && index < PRESS_COUNT) ? index : -1;
}

int kj_lowermenu_selection(void) {
    return s_selection;
}

void kj_lowermenu_set_buttons(uint32_t mask) {
    s_buttons = mask & ((1u << PRESS_COUNT) - 1u);
}

uint32_t kj_lowermenu_buttons(void) {
    return s_buttons;
}

bool kj_lowermenu_available(void) {
    return s_enabled;
}

void kj_lowermenu_set_item(int square, int item, int icon_member, int palette_member,
                           const uint8_t *tiles, const uint16_t *colors) {
    if (square < 0 || square >= SQUARE_COUNT) {
        return;
    }
    item_picture *pic = &s_items[square];

    item = item > 0 ? item : 0;
    if (pic->item == item &&
        (item == 0 || (pic->icon_member == icon_member && pic->palette_member == palette_member))) {
        return;
    }
    pic->item = item;
    pic->icon_member = icon_member;
    pic->palette_member = palette_member;
    pic->valid = false;
    if (item > 0 && tiles != NULL && colors != NULL) {
        memcpy(pic->tiles, tiles, sizeof(pic->tiles));
        memcpy(pic->colors, colors, sizeof(pic->colors));
        pic->pal.colors = pic->colors;
        pic->pal.count = 16;
        pic->valid = true;
    }
}

int kj_lowermenu_item2(void) {
    return s_item2;
}

void kj_lowermenu_set_item2(int item) {
    item = item > 0 ? item : 0;
    if (item == s_item2) {
        return;
    }
    s_item2 = item;

    char path[160], tmp[168];
    snprintf(path, sizeof(path), "%s/items.txt", s_root);
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    FILE *f = fopen(tmp, "w");
    if (f == NULL) {
        kj_log("[menu] can't write %s", tmp);
        return;
    }
    const bool written = fprintf(f, "%d\n", item) >= 0;
    if (fclose(f) != 0 || !written) {
        kj_log("[menu] can't write %s", tmp);
        remove(tmp);
        return;
    }
    /* The SD card can't replace a file in one step, so write the complete
     * .new file first, then take the old path away and rename it into place
     * (engine/src/cheats/state.c and engine/src/app/cheats.c). fopen("w") on
     * the old path truncated the only copy at open; a power loss during the
     * write lost the registered item. */
    remove(path);
    if (rename(tmp, path) != 0) {
        kj_log("[menu] can't replace %s", path);
    }
}

int kj_lowermenu_take_press(void) {
    const int press = s_press;
    s_press = -1;
    return press;
}

int kj_lowermenu_press_pending(void) {
    return s_press;
}

bool kj_lowermenu_panel_touch(uint16_t *x, uint16_t *y) {
    if (!kj_lowermenu_active() || x == NULL || y == NULL) {
        return false;
    }
    /* The engine scales the whole 320x240 panel to DS coordinates by 4/5
     * (engine/src/app/input.c). Inside the panel rect the DS's lower screen
     * is drawn at PANEL_W/256 by PANEL_H/192 (7/8), so undo the global
     * scale there and apply the panel view's scale instead. Touches outside
     * the panel rect (the buttons and squares) keep the engine's mapping. */
    const int phys_x = (int)*x * 5 / 4;
    const int phys_y = (int)*y * 5 / 4;
    if (phys_x < PANEL_X || phys_x >= PANEL_X + PANEL_W ||
        phys_y < PANEL_Y || phys_y >= PANEL_Y + PANEL_H) {
        return false;
    }
    const int panel_x = (phys_x - PANEL_X) * 256 / PANEL_W;
    const int panel_y = (phys_y - PANEL_Y) * 192 / PANEL_H;
    *x = (uint16_t)(panel_x > 255 ? 255 : panel_x);
    *y = (uint16_t)(panel_y > 191 ? 191 : panel_y);
    return true;
}

/* A tap on a button is the game's input, exactly like a press on the DS's
 * own menu: queue it on the touch's falling edge and let the game take it.
 * Touches on the panel are the DS screen's and stay there. */
static void sample_touch(void) {
    const kj_input *in = kj_ctr_input();
    const bool down = in != NULL && in->touch;
    if (down && !s_touch_was && in != NULL) {
        /* Every falling edge owns its own press: clear the queued one first
         * so a mis-targeted tap cannot leave an earlier button's press queued
         * for the game to consume later. */
        s_press = -1;
        /* DS touch coordinates (0..255 x 0..191) to the 320x240 layout. */
        const int x = (int)in->touch_x * 5 / 4;
        const int y = (int)in->touch_y * 5 / 4;
        for (int i = 0; i < BTN_COUNT; ++i) {
            const int y0 = BTN_Y0 + i * BTN_STEP;
            if (x >= BTN_X && x < BTN_X + BTN_W && y >= y0 && y < y0 + BTN_H) {
                s_press = i;
                break;
            }
        }
        if (s_press < 0) {
            for (int i = 0; i < SQUARE_COUNT; ++i) {
                const int x0 = SQUARE_X(i);
                if (x >= x0 && x < x0 + ITEM_W && y >= ITEM_Y && y < ITEM_Y + ITEM_W) {
                    s_press = BTN_COUNT + i;
                    break;
                }
            }
        }
    }
    s_touch_was = down;
}

void kj_lowermenu_draw(const kj_frame_input *in, int engine) {
    if (!kj_lowermenu_active()) {
        return;
    }

    sample_touch();

    /* Chrome first: one batch of tinted tiles (the white atlas tile times
     * each rectangle's colour). The PICA path is the one the game's own
     * layers use: texture x vertex colour, alpha-tested, one draw. */
    const uint16_t white = white_slot();
    kj_g2d_tile_rect chrome[40];
    int nc = 0;
    if (white != (uint16_t)0xFFFF) {
        chrome[nc++] = (kj_g2d_tile_rect){0, 0, 320, 240, white, COL_BG};
        chrome[nc++] = (kj_g2d_tile_rect){0, 0, 320, 24, white, COL_HEADER};
        chrome[nc++] = (kj_g2d_tile_rect){PANEL_X - 2,           PANEL_Y - 2, PANEL_X + PANEL_W + 2,
                                          PANEL_Y + PANEL_H + 2, white,       COL_BORDER};
        chrome[nc++] = (kj_g2d_tile_rect){PANEL_X,           PANEL_Y, PANEL_X + PANEL_W,
                                          PANEL_Y + PANEL_H, white,   COL_PANEL};
        for (int i = 0; i < BTN_COUNT; ++i) {
            const int y = BTN_Y0 + i * BTN_STEP;
            const bool on = ((s_buttons >> i) & 1u) != 0;
            chrome[nc++] = (kj_g2d_tile_rect){
                BTN_X,     y,     BTN_X + BTN_W,
                y + BTN_H, white, !on ? COL_BTN_DIM : (i == s_selection ? COL_BTN_SEL : COL_BTN)};
            if (on && i == s_selection) {
                chrome[nc++] =
                    (kj_g2d_tile_rect){BTN_X, y, BTN_X + 3, y + BTN_H, white, COL_ACCENT};
            }
        }
        for (int i = 0; i < SQUARE_COUNT; ++i) {
            const int x = SQUARE_X(i);
            const bool on = ((s_buttons >> (BTN_COUNT + i)) & 1u) != 0;
            chrome[nc++] =
                (kj_g2d_tile_rect){x, ITEM_Y, x + ITEM_W, ITEM_Y + ITEM_W, white, COL_BORDER};
            chrome[nc++] = (kj_g2d_tile_rect){
                x + 2, ITEM_Y + 2, x + ITEM_W - 2, ITEM_Y + ITEM_W - 2, white, COL_BTN};
            if (on && s_selection == BTN_COUNT + i) {
                /* The selected square's frame, where a button has its bar. */
                chrome[nc++] = (kj_g2d_tile_rect){x - 2,  ITEM_Y - 2, x + ITEM_W + 2,
                                                  ITEM_Y, white,      COL_ACCENT};
                chrome[nc++] = (kj_g2d_tile_rect){
                    x - 2, ITEM_Y + ITEM_W, x + ITEM_W + 2, ITEM_Y + ITEM_W + 2, white, COL_ACCENT};
                chrome[nc++] =
                    (kj_g2d_tile_rect){x - 2, ITEM_Y, x, ITEM_Y + ITEM_W, white, COL_ACCENT};
                chrome[nc++] = (kj_g2d_tile_rect){x + ITEM_W,      ITEM_Y, x + ITEM_W + 2,
                                                  ITEM_Y + ITEM_W, white,  COL_ACCENT};
            }
        }
        kj_g2d_tiles(SCREEN, chrome, nc);
    }

    /* The DS's own lower screen (the Poketch in the field) inside the panel,
     * at 15/16 of its size: the same 2D interpreter, a smaller view. */
    const kj_g2d_view panel = {(float)PANEL_W / 256.0f,
                               (float)PANEL_H / 192.0f,
                               (float)PANEL_X,
                               (float)PANEL_Y,
                               PANEL_X,
                               PANEL_Y,
                               PANEL_X + PANEL_W,
                               PANEL_Y + PANEL_H};
    kj_screen_draw_view(SCREEN, engine, in, &panel);

    /* Text and icons: one tile batch over everything. */
    kj_g2d_tile_rect tiles[128];
    int nt = 0;
    push_text(tiles, &nt, 8, 8, "POKEMON PLATINUM", 0xFFFFFFFFu);
    for (int i = 0; i < BTN_COUNT; ++i) {
        const int y = BTN_Y0 + i * BTN_STEP;
        const uint32_t tint = ((s_buttons >> i) & 1u) ? 0xFFFFFFFFu : COL_DIM;
        const uint16_t icon = icon_slot(i < BTN_COUNT ? i : 0);
        if (icon != (uint16_t)0xFFFF) {
            tiles[nt++] = (kj_g2d_tile_rect){BTN_X + 4, y + 6, BTN_X + 12, y + 14, icon, tint};
        }
        push_text(tiles, &nt, BTN_X + 16, y + 6, LABELS[i], tint);
    }
    /* The two squares' items (their pictures from the icon NARC). */
    for (int i = 0; i < SQUARE_COUNT; ++i) {
        item_picture *pic = &s_items[i];
        if (!pic->valid) {
            continue;
        }
        kj_palette_check(&pic->pal);
        const uint32_t tint = ((s_buttons >> (BTN_COUNT + i)) & 1u) ? 0xFFFFFFFFu : COL_DIM;
        for (int t = 0; t < 16; ++t) {
            const kj_tile_ref tile = kj_atlas_tile(0xF5u + (uint32_t)i, pic->tiles[t], (uint32_t)t,
                                                   false, &pic->pal, 0xF210u + (uint32_t)i);
            if (!tile.valid || tile.transparent) {
                continue;
            }
            const int x = SQUARE_X(i) + 1 + (t % 4) * 8;
            const int y = ITEM_Y + 1 + (t / 4) * 8;
            tiles[nt++] = (kj_g2d_tile_rect){x, y, x + 8, y + 8, tile.slot, tint};
        }
    }
    kj_g2d_tiles(SCREEN, tiles, nt);
}
