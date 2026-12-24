/*
 * kj_mon_platinum.c: the Pokemon tools of the port's menu in Platinum. The
 * engine's nitro_port_menu.h says what each function promises.
 */

#include <nitro_port_menu.h>

#include <nitro.h>

#include "constants/charcode.h"
#include "constants/heap.h"
#include "constants/pokemon.h"

#include "heap.h"
#include "message_util.h"
#include "move_reminder_data.h"
#include "party.h"
#include "pokemon.h"
#include "savedata.h"
#include "string_gf.h"

#define NICKNAME_LETTERS (MON_NAME_LEN + 1)

static Pokemon *party_mon(int slot) {
    return Party_GetPokemonBySlotIndex(SaveData_GetParty(SaveData_Ptr()), slot);
}

static void copy_letters(const u16 *from, unsigned short *out, int size) {
    int n = 0;
    while (n < size - 1 && from[n] != CHAR_EOS) {
        out[n] = from[n];
        ++n;
    }
    out[n] = CHAR_EOS;
}

void NitroPort_GameMonName(int slot, unsigned short *out, int size) {
    u16 name[NICKNAME_LETTERS + 1];
    Pokemon_GetValue(party_mon(slot), MON_DATA_NICKNAME, name);
    copy_letters(name, out, size);
}

static BOOL can_relearn(Pokemon *mon) {
    u16 *moves = MoveReminderData_GetMoves(mon, HEAP_ID_FIELD1);
    const BOOL any = MoveReminderData_HasMoves(moves);
    Heap_Free(moves);
    return any;
}

static int species_value(Pokemon *mon, enum SpeciesDataParam value) {
    return (int)SpeciesData_GetFormValue((int)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL),
                                         (int)Pokemon_GetValue(mon, MON_DATA_FORM, NULL), value);
}

int NitroPort_GameMonDetails(int slot, NitroPortMonDetails *out) {
    Pokemon *mon = party_mon(slot);

    if (!Pokemon_GetValue(mon, MON_DATA_SPECIES_EXISTS, NULL) ||
        Pokemon_GetValue(mon, MON_DATA_CHECKSUM_FAILED, NULL) ||
        Pokemon_GetValue(mon, MON_DATA_IS_EGG, NULL)) {
        return FALSE;
    }
    for (int i = 0; i < 6; ++i) {
        out->iv[i] = (int)Pokemon_GetValue(mon, MON_DATA_HP_IV + i, NULL);
        out->ev[i] = (int)Pokemon_GetValue(mon, MON_DATA_HP_EV + i, NULL);
    }
    out->nature = Pokemon_GetNature(mon);
    out->ability = (int)Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL);
    out->abilities[0] = species_value(mon, SPECIES_DATA_ABILITY_1);
    out->abilities[1] = species_value(mon, SPECIES_DATA_ABILITY_2);
    out->can_relearn = can_relearn(mon);
    out->can_forget = Pokemon_GetValue(mon, MON_DATA_MOVE1 + 1, NULL) != 0;
    return TRUE;
}

void NitroPort_GameSetMonNature(int slot, int nature, int which) {
    Pokemon *mon = party_mon(slot);
    const int second = species_value(mon, SPECIES_DATA_ABILITY_2);
    u8 ability = (u8)Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL);
    const u32 old = Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL);

    if (second != 0) {
        ability = (u8)(which != 0 ? second : species_value(mon, SPECIES_DATA_ABILITY_1));
    } else {
        which = (int)(old & 1);
    }
    const u32 trainer = Pokemon_GetValue(mon, MON_DATA_OT_ID, NULL);
    NitroPort_ChangePersonality(
        mon,
        NitroPort_FindPersonality(trainer, old, NitroPort_IsShiny(trainer, old),
                                  species_value(mon, SPECIES_DATA_GENDER_RATIO), nature, which));
    Pokemon_SetValue(mon, MON_DATA_ABILITY, &ability);
    Pokemon_CalcLevelAndStats(mon);
}

void NitroPort_GameMonMoveName(int slot, int move, unsigned short *out, int size) {
    String *name = MessageUtil_MoveName(
        Pokemon_GetValue(party_mon(slot), MON_DATA_MOVE1 + move, NULL), HEAP_ID_FIELD1);
    copy_letters(String_GetData(name), out, size);
    String_Free(name);
}

void NitroPort_GameForgetMove(int slot, int move) {
    Pokemon_ClearMoveSlot(party_mon(slot), (u32)move);
}
