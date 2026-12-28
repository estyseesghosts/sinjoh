/*
 * kj_port_platinum.c: Platinum, as the engine sees it.
 *
 * Cartridge-header values and the fixed MAC address follow
 * pokeplatinum-3ds's game start (3ds_port/game/app/platinum.c, GPL-3.0).
 */
#include "kj_port.h"

#include "game/kj_port_hooks.h"
#include "kj_save_rtc_platinum.h"
#include "kj_side_rules.h"
#include "kj_layouts.h"

#include <nitro.h>
#include <nitro_port.h>
#include <string.h>

const kj_port_desc kj_port = {
    .name = "sinjoh",
    .sd_root = "sdmc:/3ds/sinjoh",
    .forwarder_prefix = "sinjoh-forwarder:restore=",
    .edition = "platinum",
    .pack_build_id = "platinum-nitrofs-1",
    .rom_title = "POKEMON PL",
    .rom_game_code = {'C', 'P', 'U', 'E'},
    .rom_version = 1,
    .mac_address = {0x00, 0x09, 0xBF, 0x50, 0x33, 0xD5},
    .start = sinjoh_start,
    .draw_lower_screen = sinjoh_draw_lower_screen,
    .save_rtc_offset = kj_save_rtc_platinum,
};

/* No screen has a wide layout of its own yet: all draw as the DS does. */
void kj_layouts_for(uint32_t screen_id, kj_screen_state *state) {
    (void)screen_id;
    memset(state->rows, 0, sizeof(state->rows));
    memset(state->row_count, 0, sizeof(state->row_count));
}

/* The sides come from the pictures in wideart/ and from the edge tiles. */
const kj_side_rule *kj_side_rules(uint32_t *count) {
    *count = 0;
    return NULL;
}

/* A failed GF_ASSERT in the game. The DS build ignores most of them; the
 * port logs where they come from (look the address up in the program's
 * .elf). The program is linked with --wrap=ErrorHandling_AssertFail. */
void __real_ErrorHandling_AssertFail(void);
void __wrap_ErrorHandling_AssertFail(void);

void __wrap_ErrorHandling_AssertFail(void) {
    NitroPort_Log("[platinum] GF_ASSERT failed, called from %p", __builtin_return_address(0));
    __real_ErrorHandling_AssertFail();
}
