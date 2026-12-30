#!/usr/bin/env python3
"""A3#12 host regressions for sinjoh's menu touch, deferred item and squares fixes.

Compiles the real port files (src/graphics/menu/lowermenu.c,
src/game/kj_requests_platinum.c) and extracts the SDK_PORT_3DS functions
from build/upstream/src/{start_menu,touch_pad}.c against minimal stubs, so
each check exercises the shipping code rather than a copy of its logic.

Run with: python3 tests/native/test_menu_touch.py
"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(os.environ.get("MENU_TOUCH_ROOT", pathlib.Path(__file__).resolve().parents[2]))
ENGINE = ROOT / "engine/src"

LOWERMENU_H = """#ifndef KJ_GRAPHICS_G2D_G2D_H
#define KJ_GRAPHICS_G2D_G2D_H
#include "runtime/kj_bridge.h"
#include <stdbool.h>
#include <stdint.h>
typedef struct kj_g2d_tile_rect {
    int x0, y0, x1, y1;
    uint16_t slot;
    uint32_t rgba;
} kj_g2d_tile_rect;
typedef struct kj_g2d_view {
    float sx, sy, ox, oy;
    int clip_x0, clip_y0, clip_x1, clip_y1;
} kj_g2d_view;
void kj_screen_draw_view(int screen, int engine, const kj_frame_input *in, const kj_g2d_view *view);
void kj_g2d_tiles(int screen, const kj_g2d_tile_rect *rects, int count);
#endif
"""

LOG_H = """#ifndef KJ_DIAGNOSTICS_LOG_H
#define KJ_DIAGNOSTICS_LOG_H
void kj_log(const char *fmt, ...);
#endif
"""

TARGETS_H = """#ifndef KJ_GRAPHICS_PICA_TARGETS_H
#define KJ_GRAPHICS_PICA_TARGETS_H
#define KJ_SCREEN_BOTTOM 1
#endif
"""

ATLAS_H = """#ifndef KJ_GRAPHICS_RESOURCES_ATLAS_H
#define KJ_GRAPHICS_RESOURCES_ATLAS_H
#include <stdbool.h>
#include <stdint.h>
typedef struct kj_palette {
    const uint16_t *colors;
    uint16_t count;
    uint16_t converted[256];
    uint16_t shadow[256];
    uint32_t last_changed[8];
    uint32_t version;
    uint32_t checked_frame;
} kj_palette;
typedef struct kj_tile_ref {
    uint16_t slot;
    uint8_t transparent;
    uint8_t valid;
} kj_tile_ref;
void kj_palette_check(kj_palette *p);
kj_tile_ref kj_atlas_tile(uint32_t source_id, const uint8_t *tile, uint32_t offset, bool bpp8,
                          kj_palette *pal, uint32_t pal_id);
#endif
"""

LOWERMENU_STUBS = """
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "runtime/kj_bridge.h"
#include "graphics/g2d/g2d.h"
#include "graphics/resources/atlas.h"

static kj_input s_in;
int g_fault_fclose, g_fault_rename;
static int g_last_tiles = -1;

void kj_log(const char *fmt, ...) { (void)fmt; }
const kj_input *kj_ctr_input(void) { return &s_in; }
void test_set_input(bool down, int ds_x, int ds_y) {
    s_in.touch = down;
    s_in.touch_x = (uint16_t)ds_x;
    s_in.touch_y = (uint16_t)ds_y;
}
int test_last_tiles(void) { return g_last_tiles; }
void kj_screen_draw_view(int screen, int engine, const kj_frame_input *in, const kj_g2d_view *view) {
    (void)screen; (void)engine; (void)in; (void)view;
}
void kj_g2d_tiles(int screen, const kj_g2d_tile_rect *rects, int count) {
    (void)screen; (void)rects; g_last_tiles = count;
}
/* Weak fallback so a pre-fix lowermenu.c without the panel hook still links
 * in a reproduction run; the real definition always takes precedence. */
__attribute__((weak)) bool kj_lowermenu_panel_touch(uint16_t *x, uint16_t *y) {
    (void)x; (void)y; return false;
}
void kj_palette_check(kj_palette *p) { (void)p; }
kj_tile_ref kj_atlas_tile(uint32_t source_id, const uint8_t *tile, uint32_t offset, bool bpp8,
                          kj_palette *pal, uint32_t pal_id) {
    (void)source_id; (void)tile; (void)offset; (void)bpp8; (void)pal; (void)pal_id;
    return (kj_tile_ref){1, 0, 1};
}
FILE *__real_fclose(FILE *f);
FILE *__wrap_fclose(FILE *f) {
    if (g_fault_fclose) { return (FILE *)1; } /* failing flush, as on a power cut */
    return __real_fclose(f);
}
int __real_rename(const char *a, const char *b);
int __wrap_rename(const char *a, const char *b) {
    if (g_fault_rename) { return -1; }
    return __real_rename(a, b);
}
"""

LOWERMENU_MAIN = """
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "graphics/menu/lowermenu.h"

extern void test_set_input(bool down, int ds_x, int ds_y);
extern int g_fault_fclose, g_fault_rename;
extern bool kj_lowermenu_panel_touch(uint16_t *x, uint16_t *y);

static void draw(void) {
    const kj_frame_input in = {0};
    kj_lowermenu_draw(&in, 0);
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "";
    const char *root = argc > 2 ? argv[2] : ".";
    if (!kj_lowermenu_init(root)) { return 90; }
    kj_lowermenu_set_active(true);
    draw();

    if (strcmp(mode, "stale-press") == 0) {
        /* Button 0 (MAP) is at layout (248, 36) -> DS (198, 28). */
        test_set_input(true, 198, 28);
        draw();
        int first = kj_lowermenu_press_pending();
        test_set_input(false, 0, 0);
        draw();
        /* A mis-targeted tap before the game took the first press, at
         * layout (100, 100) -> DS (80, 80). */
        test_set_input(true, 80, 80);
        draw();
        int after = kj_lowermenu_press_pending();
        printf("first=%d after=%d\\n", first, after);
        return first == 0 && after == -1 ? 0 : 1;
    }
    if (strcmp(mode, "activate-resync") == 0) {
        /* Deactivate while the touch is up, then hold a touch at a button
         * throughout the inactive period and activate on that held touch. */
        test_set_input(false, 0, 0);
        draw();
        kj_lowermenu_set_active(false);
        test_set_input(true, 198, 28);
        kj_lowermenu_set_active(true);
        draw();
        int held = kj_lowermenu_press_pending();
        test_set_input(false, 0, 0);
        draw();
        test_set_input(true, 198, 28);
        draw();
        int fresh = kj_lowermenu_take_press();
        printf("held=%d fresh=%d\\n", held, fresh);
        return held == -1 && fresh == 0 ? 0 : 1;
    }
    if (strcmp(mode, "atomic") == 0) {
        char path[200], tmp[208], buf[64];
        snprintf(path, sizeof(path), "%s/items.txt", root);
        snprintf(tmp, sizeof(tmp), "%s.new", path);
        kj_lowermenu_set_item2(123);
        g_fault_fclose = 1;
        kj_lowermenu_set_item2(456);
        g_fault_fclose = 0;
        FILE *f = fopen(path, "r");
        buf[0] = 0;
        if (f != NULL) { (void)fgets(buf, sizeof(buf), f); fclose(f); }
        int intact = strcmp(buf, "123\\n") == 0 && access(tmp, F_OK) != 0;
        /* Interrupt between removing the old path and renaming .new into it. */
        g_fault_rename = 1;
        kj_lowermenu_set_item2(789);
        g_fault_rename = 0;
        f = fopen(tmp, "r");
        buf[0] = 0;
        if (f != NULL) { (void)fgets(buf, sizeof(buf), f); fclose(f); }
        int recovered;
        kj_lowermenu_init(root);
        recovered = kj_lowermenu_item2();
        kj_lowermenu_set_item2(42);
        f = fopen(path, "r");
        buf[0] = 0;
        if (f != NULL) { (void)fgets(buf, sizeof(buf), f); fclose(f); }
        int final_ok = strcmp(buf, "42\\n") == 0 && access(tmp, F_OK) != 0;
        printf("intact=%d new=%s recovered=%d final=%d\\n", intact, buf, recovered, final_ok);
        /* Re-read buf? new holds 789 before re-init; print separately below. */
        return intact && recovered == 789 && final_ok ? 0 : 1;
    }
    if (strcmp(mode, "panel-touch") == 0) {
        /* Physical (140, 120) is inside the 224x168 panel at (7, 29).
         * The engine's global 4/5 gives DS (112, 96); the panel view maps
         * DS (152, 104) there (exact integer values in both scales). */
        uint16_t x = 112, y = 96;
        bool changed = kj_lowermenu_panel_touch(&x, &y);
        /* A button tap outside the panel rect must not be rescaled. */
        uint16_t bx = 198, by = 28;
        bool bchanged = kj_lowermenu_panel_touch(&bx, &by);
        kj_lowermenu_set_active(false);
        uint16_t ix = 95, iy = 90;
        bool ichanged = kj_lowermenu_panel_touch(&ix, &iy);
        printf("panel=%d,%d changed=%d button=%d,%d changed=%d inactive=%d\\n",
               x, y, changed, bx, by, bchanged, ichanged);
        return changed && x == 152 && y == 104 && !bchanged && bx == 198 && by == 28 && !ichanged ? 0 : 1;
    }
    return 99;
}
"""

TOUCH_PAD_MAIN = """
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include "graphics/menu/lowermenu.h"
typedef uint16_t u16;
typedef uint32_t u32;

typedef struct { u16 x, y, touch, validity; } TPData;
#define TP_TOUCH_ON 1
#define TP_TOUCH_OFF 0
void TP_GetCalibratedPoint(TPData *out, const TPData *raw) { *out = *raw; }
extern bool kj_lowermenu_panel_touch(u16 *x, u16 *y);
"""

# Extract exact SDK_PORT_3DS declarations and functions from the patched upstream tree.
def extract_between(text: str, start: str, end: str) -> str:
    a = text.index(start)
    b = text.index(end, a)
    return text[a:b]


def write_file(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def compile_cmd(cc: str, out: pathlib.Path, sources: list[pathlib.Path], inc: pathlib.Path,
                extra: list[str] | None = None) -> list[str]:
    return [cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter",
            "-I" + str(inc), "-I" + str(ENGINE), "-I" + str(ROOT / "src"),
            "-DSDK_PORT_3DS", "-Wl,--wrap=fclose", "-Wl,--wrap=rename",
            *sources, "-o", str(out), *(extra or [])]


class MenuTouch(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        (pathlib.Path.home() / "scratch").mkdir(parents=True, exist_ok=True)
        cls.tmp = tempfile.TemporaryDirectory(prefix="sinjoh-menu-touch-", dir=pathlib.Path.home() / "scratch")
        cls.base = pathlib.Path(cls.tmp.name)
        inc = cls.base / "inc"
        write_file(inc / "diagnostics/log.h", LOG_H)
        write_file(inc / "graphics/g2d/g2d.h", LOWERMENU_H)
        write_file(inc / "graphics/pica/targets.h", TARGETS_H)
        write_file(inc / "graphics/resources/atlas.h", ATLAS_H)
        (inc / "runtime").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ENGINE / "runtime/kj_bridge.h", inc / "runtime/kj_bridge.h")
        write_file(cls.base / "lowermenu_stubs.c", LOWERMENU_STUBS)
        write_file(cls.base / "lowermenu_main.c", LOWERMENU_MAIN)
        cc = shutil.which("cc") or "gcc"
        cls.lowermenu = cls.base / "lowermenu_test"
        cmd = compile_cmd(cc, cls.lowermenu,
                          [ROOT / "src/graphics/menu/lowermenu.c",
                           cls.base / "lowermenu_stubs.c",
                           cls.base / "lowermenu_main.c"], inc,
                          ["-Wl,--wrap=fclose", "-Wl,--wrap=rename"])
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("lowermenu host build failed:\n" + r.stdout + r.stderr)

        # The panel-touch converter is in the patched upstream touch_pad.c.
        touch_pad = (ROOT / "build/upstream/src/touch_pad.c").read_text(encoding="utf-8")
        converter = extract_between(touch_pad, "void ConvertTouchPadDataToScreenSpace(",
                                    "void AfterSleep(void)")
        write_file(cls.base / "touch_pad_main.c",
                   TOUCH_PAD_MAIN + "\n" + converter + """
int main(void) {
    kj_lowermenu_init(".");
    kj_lowermenu_set_active(true);
    TPData t = {112, 96, TP_TOUCH_ON, 0};
    ConvertTouchPadDataToScreenSpace(&t, 1);
    int panel_ok = t.x == 152 && t.y == 104;
    TPData b = {198, 28, TP_TOUCH_ON, 0};
    ConvertTouchPadDataToScreenSpace(&b, 1);
    int btn_ok = b.x == 198 && b.y == 28;
    printf("converted panel=%u,%u button=%u,%u\\n", t.x, t.y, b.x, b.y);
    return panel_ok && btn_ok ? 0 : 1;
}
""")
        cls.touch_pad = cls.base / "touch_pad_test"
        r = subprocess.run(compile_cmd(cc, cls.touch_pad,
                                       [ROOT / "src/graphics/menu/lowermenu.c",
                                        cls.base / "lowermenu_stubs.c",
                                        cls.base / "touch_pad_main.c"], inc),
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("touch_pad host build failed:\n" + r.stdout + r.stderr)

        # Extract the item-square functions from the patched upstream start_menu.c.
        start_menu = (ROOT / "build/upstream/src/start_menu.c").read_text(encoding="utf-8")
        decls = extract_between(start_menu, "#ifdef SDK_PORT_3DS\n// The 3DS remaster", "\nvoid StartMenu_Open(")
        decls = decls.replace("#include <stdbool.h>", "")
        decls = re.sub(r"static const s8 sPortButtonOption\[.*?\};", "", decls, flags=re.S)
        funcs = extract_between(start_menu, "// A little-endian 32-bit field of a Nitro file.",
                                "void StartMenu_PortUpdateButtons(")
        write_file(cls.base / "start_menu_main.c", """
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
typedef uint8_t u8; typedef uint16_t u16; typedef int32_t s32; typedef uint32_t u32;
typedef int8_t s8; typedef int BOOL;
#define TRUE 1
#define FALSE 0
#define NULL ((void *)0)
#define HEAP_ID_FIELD2 2
#define NUM_ITEMS 493
#define ITEM_NONE 0
#define NARC_INDEX_ITEMTOOL__ITEMDATA__ITEM_ICON 1
enum ItemFileType { ITEM_FILE_TYPE_ICON, ITEM_FILE_TYPE_PALETTE };
enum StartMenuOption {
    START_MENU_OPTION_POKEDEX, START_MENU_OPTION_POKEMON, START_MENU_OPTION_BAG,
    START_MENU_OPTION_TRAINER_CASE, START_MENU_OPTION_SAVE, START_MENU_OPTION_OPTIONS
};
typedef struct { u16 item; u16 quantity; } BagItem;
typedef struct { BagItem keyItems[1]; } Bag;
typedef struct { void *saveData; } FieldSystem;
typedef struct {} VarsFlags;
static u16 g_registered = 13, g_item2 = 0;
static int g_alloc_fail, g_read_calls, g_fileid_max;
static int g_shown_item[2] = {-1, -1}, g_shown_valid[2];
static u8 g_ncgr[64], g_nclr[64];

static void *make_nitro(const char *magic, int is_chars) {
    u8 *b = (u8 *)calloc(1, 640);
    b[12] = 16; b[13] = 0; b[14] = 1; b[15] = 0;
    memcpy(b + 16, magic, 4);
    /* block length: 0x220 (544) for RAHC, 48 for TTLP, little-endian. */
    b[20] = is_chars ? 0x20 : 48;
    b[21] = is_chars ? 0x02 : 0;
    if (is_chars) {
        /* chars = b + 24; chars + 16 = b + 40, chars + 20 = b + 44. */
        b[40] = 0; b[41] = 2; /* dataSize 512 */
        b[44] = 24;          /* dataOffset from chars (b + 24) -> b + 48 */
        memset(b + 72, 0x5a, 512);
    } else {
        /* pal = b + 24; pal + 12 = b + 36. blockSize = 40. */
        memset(b + 32, 0x5a, 32);
        b[36] = 8; b[37] = 0; b[38] = 0; b[39] = 0; /* colorOffset */
    }
    return b;
}
void *Heap_Alloc(int heap, u32 size) {
    (void)heap;
    if (g_alloc_fail > 0) { g_alloc_fail--; return NULL; }
    return calloc(1, size);
}
void Heap_Free(void *p) { free(p); }
u32 NARC_GetMemberSizeByIndexPair(int narc, int idx) {
    (void)narc; (void)idx; return 640;
}
void NARC_ReadWholeMemberByIndexPair(u8 *dst, int narc, int idx) {
    (void)narc;
    u8 *src = (u8 *)(idx == 0 ? make_nitro("RAHC", 1) : make_nitro("TTLP", 0));
    memcpy(dst, src, 640);
    free(src);
}
void MI_CpuCopy8(const void *src, void *dst, u32 n) { memcpy(dst, src, n); }
u16 Item_FileID(u16 item, enum ItemFileType type) {
    if (item > (u16)g_fileid_max) { g_fileid_max = item; }
    return type == ITEM_FILE_TYPE_ICON ? 0 : 1;
}
Bag *SaveData_GetBag(void *saveData) { (void)saveData; static Bag bag; return &bag; }
VarsFlags *SaveData_GetVarsFlags(void *saveData) { (void)saveData; static VarsFlags v; return &v; }
u16 Bag_GetRegisteredItem(Bag *bag) { (void)bag; return g_registered; }
void Bag_RegisterItem(Bag *bag, u16 item) { (void)bag; g_registered = item; }
BOOL Bag_CanRemoveItem(Bag *bag, u16 item, u32 qty, int heap) {
    (void)bag; (void)qty; (void)heap; return item > 0 && item < NUM_ITEMS;
}
BOOL FieldSystem_IsInBattleTowerSalon(FieldSystem *f) { (void)f; return FALSE; }
BOOL SystemFlag_CheckInPalPark(VarsFlags *v) { (void)v; return FALSE; }
bool kj_lowermenu_active(void) { return true; }
bool kj_lowermenu_available(void) { return true; }
void kj_lowermenu_set_selection(int b) { (void)b; }
void kj_lowermenu_set_buttons(u32 m) { (void)m; }
int kj_lowermenu_take_press(void) { return 0; }
int kj_lowermenu_press_pending(void) { return -1; }
int kj_lowermenu_item2(void) { return g_item2; }
void kj_lowermenu_set_item2(int i) { (void)i; }
void kj_lowermenu_set_item(int square, int item, int icon_member, int palette_member,
                           const u8 *tiles, const u16 *colors) {
    (void)icon_member; (void)palette_member;
    g_shown_item[square] = item;
    g_shown_valid[square] = tiles != NULL && colors != NULL;
    g_read_calls++;
}
""" + decls + "\n" + funcs + """
int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "";
    FieldSystem fs = {0};
    if (strcmp(mode, "retry") == 0) {
        g_registered = 13;
        /* First read fails on a transient HEAP_ID_FIELD2 alloc. */
        g_alloc_fail = 1;
        StartMenu_PortSquareButtons(&fs);
        int first = g_shown_valid[0];
        /* Next frame, the allocation succeeds: the square must be retried. */
        StartMenu_PortSquareButtons(&fs);
        int second = g_shown_valid[0];
        printf("first=%d second=%d calls=%d\\n", first, second, g_read_calls);
        return first == 0 && second == 1 ? 0 : 1;
    }
    if (strcmp(mode, "bounds") == 0) {
        g_registered = 99999;
        g_item2 = 65535; /* ITEM_RETURN_ID */
        u16 square1 = StartMenu_PortSquareItem(&fs, 1);
        u16 square2 = StartMenu_PortSquareItem(&fs, 2);
        StartMenu_PortSquareButtons(&fs);
        printf("square1=%u square2=%u fileid_max=%d\\n", square1, square2, g_fileid_max);
        return square1 == 0 && square2 == 0 && g_fileid_max < NUM_ITEMS ? 0 : 1;
    }
    return 99;
}
""")
        cls.start_menu = cls.base / "start_menu_test"
        r = subprocess.run([cc, "-std=gnu11", "-O1", "-w", "-DSDK_PORT_3DS",
                            str(cls.base / "start_menu_main.c"), "-o", str(cls.start_menu)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("start_menu host build failed:\n" + r.stdout + r.stderr)

        # Extract NitroPort_GameFieldRequests and its helpers from the port glue.
        requests = (ROOT / "src/game/kj_requests_platinum.c").read_text(encoding="utf-8")
        body = extract_between(requests, "static int s_next_item;", "int NitroPort_GameUsableItem(")
        write_file(cls.base / "requests_main.c", """
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <stdint.h>
#define TRUE 1
#define FALSE 0
typedef uint16_t u16; typedef uint32_t u32; typedef int BOOL;
#define HEAP_ID_FIELD2 2
#define SEQ_SE_DP_SAVE_sseq 1
enum PlayerMoveState { PLAYER_MOVE_STATE_NONE, PLAYER_MOVE_STATE_END, PLAYER_MOVE_STATE_WALK };
enum { DIR_NORTH, DIR_EAST };
#define PLAYER_COLLISION_WARP 1
#define PLAYER_COLLISION_JUMP 2
#define PLAYER_COLLISION_JUMP_TWICE 4
#define PLAYER_AVATAR_SURFING 3
typedef struct {} PlayerAvatar, MapObject;
typedef struct { PlayerAvatar *playerAvatar; void *saveData; } FieldSystem;
static enum PlayerMoveState g_moving = PLAYER_MOVE_STATE_NONE;
static BOOL g_went;
static int g_used, g_take_item, g_take_save;
enum PlayerMoveState PlayerAvatar_GetPlayerMoveState(PlayerAvatar *p) { (void)p; return g_moving; }
int PlayerAvatar_GetPlayerState(PlayerAvatar *p) { (void)p; return 0; }
int PlayerAvatar_GetXPos(PlayerAvatar *p) { (void)p; return 0; }
int PlayerAvatar_GetZPos(PlayerAvatar *p) { (void)p; return 0; }
MapObject *PlayerAvatar_GetMapObject(PlayerAvatar *p) { (void)p; static MapObject m; return &m; }
u32 PlayerAvatar_CheckCollision(PlayerAvatar *p, MapObject *m, int d) {
    (void)p; (void)m; (void)d; return 0;
}
BOOL TerrainCollisionManager_CheckCollision(FieldSystem *f, int x, int z) {
    (void)f; (void)x; (void)z; return FALSE;
}
int NitroPort_GameBoxesAllowed(void) { return 1; }
BOOL SaveData_OverwriteCheck(void *s) { (void)s; return FALSE; }
BOOL FieldSystem_Save(FieldSystem *f) { (void)f; return TRUE; }
void Sound_PlayEffect(int s) { (void)s; }
int NitroPort_TakeSaveRequest(void) { return g_take_save; }
int NitroPort_TakeItemRequest(void) { int v = g_take_item; g_take_item = 0; return v; }
u32 Bag_GetItemQuantity(void *b, u16 item, int heap) { (void)b; (void)heap; return item; }
void *SaveData_GetBag(void *s) { (void)s; static int bag; return &bag; }
void NitroPort_GameWentThroughWall(void);
int NitroPort_GameMaySave(void *);
int NitroPort_GameFieldRequests(void *);
BOOL RegisteredItem_PortUse(FieldSystem *f, u16 item) { (void)f; g_used = item; return TRUE; }
""" + body + """
int main(void) {
    FieldSystem fs = {0};
    NitroPort_UseItemNext(123);
    g_moving = PLAYER_MOVE_STATE_WALK;
    int during_walk = NitroPort_GameFieldRequests(&fs);
    g_moving = PLAYER_MOVE_STATE_NONE;
    int later = NitroPort_GameFieldRequests(&fs);
    printf("during=%d later=%d used=%d\\n", during_walk, later, g_used);
    if (during_walk != 0 || later != 0 || g_used != 0) { return 1; }
    /* Regression: a request when the field is ready still fires once. */
    NitroPort_UseItemNext(77);
    int ready = NitroPort_GameFieldRequests(&fs);
    printf("ready=%d used=%d\\n", ready, g_used);
    return ready == TRUE && g_used == 77 ? 0 : 1;
}
""")
        cls.requests = cls.base / "requests_test"
        r = subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Wno-unused-function",
                            "-w", str(cls.base / "requests_main.c"), "-o", str(cls.requests)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("requests host build failed:\n" + r.stdout + r.stderr)

    def run_case(self, binary: pathlib.Path, *args: str, cwd: pathlib.Path | None = None):
        return subprocess.run([str(binary), *args], cwd=cwd or self.base,
                              capture_output=True, text=True)

    def test_stale_press_reset_on_mis_targeted_tap(self):
        r = self.run_case(self.lowermenu, "stale-press")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_s_touch_was_resync_on_activation(self):
        r = self.run_case(self.lowermenu, "activate-resync")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_atomic_items_txt_write(self):
        d = self.base / "items-root"
        d.mkdir(exist_ok=True)
        r = self.run_case(self.lowermenu, "atomic", str(d), cwd=d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_panel_touch_inverse_scale(self):
        r = self.run_case(self.touch_pad)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r2 = self.run_case(self.lowermenu, "panel-touch")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)

    def test_item_square_retry_on_transient_heap_failure(self):
        r = self.run_case(self.start_menu, "retry")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_registered_item_bounds(self):
        r = self.run_case(self.start_menu, "bounds")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_deferred_item_request_cleared_on_early_return(self):
        r = self.run_case(self.requests)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
