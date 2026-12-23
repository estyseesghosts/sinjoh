/*
 * kj_port_hooks.h: sinjoh's own 3DS-side hooks, named by its kj_port.
 */
#ifndef SINJOH_GAME_KJ_PORT_HOOKS_H
#define SINJOH_GAME_KJ_PORT_HOOKS_H

#include "kj_bridge.h"

#include <stdbool.h>

/* Loads the lower-screen menu's settings from `sd_root`. */
void sinjoh_start(const char *sd_root);

/* Draws the field's lower-screen menu. Returns false while the menu is not
 * the lower screen, and draws nothing. */
bool sinjoh_draw_lower_screen(const kj_frame_input *in, int engine);

#endif
