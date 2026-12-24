/*
 * kj_field.h: what the port's own field tasks share.
 */

#ifndef KJ_FIELD_H
#define KJ_FIELD_H

#include "field/field_system.h"

/* Stops everyone on the map. FALSE while the one who follows the player is
 * still on the way to the tile the player left; ask again next frame. Pausing
 * them there would leave them between tiles. */
BOOL NitroPort_PauseField(FieldSystem *field);

/* Uses the item as soon as the player has control again. 0 for none. */
void NitroPort_UseItemNext(int item);

#endif
