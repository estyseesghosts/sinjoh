/*
 * port_hooks.c: what sinjoh adds to the shared engine on the 3DS side.
 */
#include "game/kj_port_hooks.h"

#include "graphics/g2d/g2d.h"
#include "graphics/menu/lowermenu.h"

#include <stddef.h>

void sinjoh_start(const char *sd_root) {
    (void)kj_lowermenu_init(sd_root);
    /* Platinum has no per-screen wide layouts: its text layers fill the wide
     * columns by stretching their edge tiles. */
    kj_g2d_set_edge_stretch(true);
}

bool sinjoh_draw_lower_screen(const kj_frame_input *in, int engine) {
    if (in == NULL || !kj_lowermenu_active()) {
        return false;
    }
    kj_lowermenu_draw(in, engine);
    return true;
}
