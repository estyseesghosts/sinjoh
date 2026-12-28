/*
 * kj_requests_platinum.c: what cheats and the port's menu have the field do in
 * Platinum: using an item, saving, and naming areas and items. Saving keeps to
 * the places and the save file the game itself would allow.
 */

#include <nitro_port_cheats.h>
#include <nitro_port_menu.h>

#include <nitro.h>

#include "constants/charcode.h"
#include "constants/heap.h"
#include "constants/map_object.h"
#include "constants/narc.h"
#include "constants/player_avatar.h"
#include "generated/items.h"
#include "constants/sound.h"
#include "generated/text_banks.h"

#include "field/field_system.h"
#include "overlay005/save_info_window.h"

#include "bag.h"
#include "charcode.h"
#include "item.h"
#include "item_use_functions.h"
#include "message.h"
#include "message_util.h"
#include "player_avatar.h"
#include "player_move.h"
#include "savedata.h"
#include "sound_playback.h"
#include "string_gf.h"
#include "terrain_collision_manager.h"

#include "kj_field.h"

static int s_next_item;
static BOOL s_went_through_wall;

void NitroPort_UseItemNext(int item) {
    s_next_item = item;
}

void NitroPort_GameWentThroughWall(void) {
    s_went_through_wall = TRUE;
}

#define CAN_LEAVE (PLAYER_COLLISION_WARP | PLAYER_COLLISION_JUMP | PLAYER_COLLISION_JUMP_TWICE)

/* Inside something, or with no way to step off the tile. */
static BOOL is_stuck(FieldSystem *field) {
    PlayerAvatar *player = field->playerAvatar;

    if (!s_went_through_wall || PlayerAvatar_GetPlayerState(player) == PLAYER_AVATAR_SURFING) {
        return FALSE;
    }
    if (TerrainCollisionManager_CheckCollision(field, PlayerAvatar_GetXPos(player),
                                               PlayerAvatar_GetZPos(player))) {
        return TRUE;
    }
    for (int direction = DIR_NORTH; direction <= DIR_EAST; ++direction) {
        const u32 collision =
            PlayerAvatar_CheckCollision(player, PlayerAvatar_GetMapObject(player), direction);
        if (collision == 0 || (collision & CAN_LEAVE)) {
            return FALSE;
        }
    }
    return TRUE;
}

int NitroPort_GameMaySave(void *field_system) {
    return !is_stuck(field_system);
}

static void save(FieldSystem *field) {
    /* The game never writes over another player's file without asking. */
    if (is_stuck(field) || !NitroPort_GameBoxesAllowed() ||
        SaveData_OverwriteCheck(field->saveData)) {
        return;
    }
    if (FieldSystem_Save(field)) {
        Sound_PlayEffect(SEQ_SE_DP_SAVE_sseq);
    }
}

int NitroPort_GameFieldRequests(void *field_system) {
    FieldSystem *field = field_system;
    const enum PlayerMoveState moving = PlayerAvatar_GetPlayerMoveState(field->playerAvatar);
    /* A deferred item press belongs to this field request only. Take it now
     * so an early return (the player walking) drops it instead of letting it
     * fire on a later frame or somewhere else. */
    const int deferred_item = s_next_item;
    s_next_item = 0;

    if (moving != PLAYER_MOVE_STATE_NONE && moving != PLAYER_MOVE_STATE_END) {
        return 0;
    }
    if (NitroPort_TakeSaveRequest()) {
        save(field);
    }
    int item = NitroPort_TakeItemRequest();
    if (item == 0) {
        item = deferred_item;
    }
    if (item == 0 ||
        Bag_GetItemQuantity(SaveData_GetBag(field->saveData), (u16)item, HEAP_ID_FIELD2) == 0) {
        return 0;
    }
    return RegisteredItem_PortUse(field, (u16)item);
}

int NitroPort_GameUsableItem(int index) {
    const Bag *bag = SaveData_GetBag(SaveData_Ptr());

    for (int i = 0; i < KEY_ITEM_POCKET_SIZE; ++i) {
        const u16 item = bag->keyItems[i].item;
        if (item != ITEM_NONE && Item_LoadParam(item, ITEM_PARAM_CAN_REGISTER, HEAP_ID_FIELD1) &&
            index-- == 0) {
            return item;
        }
    }
    return 0;
}

void NitroPort_GameAreaName(int area, unsigned short *out, int size) {
    MessageLoader *names = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG,
                                              TEXT_BANK_LOCATION_NAMES, HEAP_ID_FIELD1);

    out[0] = CHAR_EOS;
    if (names == NULL) {
        return;
    }
    if (area > 0 && area < (int)MessageLoader_MessageCount(names)) {
        String *name = MessageLoader_GetNewString(names, (u32)area);
        String_ToChars(name, out, (u32)size);
        String_Free(name);
    }
    MessageLoader_Free(names);
}
