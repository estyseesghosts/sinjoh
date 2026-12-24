/*
 * kj_field_platinum.c: what the port's own field tasks share in Platinum.
 */

#include <nitro.h>

#include "generated/movement_types.h"

#include "field/field_system.h"

#include "map_object.h"
#include "savedata.h"
#include "system_flags.h"
#include "vars_flags.h"

#include "kj_field.h"

BOOL NitroPort_PauseField(FieldSystem *field) {
    MapObject *follower = NULL;

    if (SystemFlag_CheckHasPartner(SaveData_GetVarsFlags(field->saveData))) {
        follower =
            MapObjMan_GetLocalMapObjByMovementType(field->mapObjMan, MOVEMENT_TYPE_FOLLOW_PLAYER);
    }
    const BOOL moving = follower != NULL && MapObject_IsMoving(follower);
    MapObjectMan_PauseAllMovement(field->mapObjMan);
    if (moving) {
        MapObject_SetPauseMovementOff(follower);
    }
    return !moving;
}
