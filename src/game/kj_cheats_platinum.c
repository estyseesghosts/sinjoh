/*
 * kj_cheats_platinum.c: what cheat scripts can look up and do in Platinum. The
 * engine's nitro_port_cheats.h says what each function promises. Built with the
 * game's own flags, for its headers.
 */

#include <nitro_port_cheats.h>
#include <nitro_port_menu.h>

#include <nitro.h>
#include <string.h>

#include "constants/forms.h"
#include "constants/heap.h"
#include "constants/items.h"
#include "generated/items.h"
#include "generated/map_headers.h"
#include "generated/pokemon_data_params.h"

#include "bag.h"
#include "field_overworld_state.h"
#include "item.h"
#include "item_use_pokemon.h"
#include "party.h"
#include "pc_boxes.h"
#include "pokemon.h"
#include "save_player.h"
#include "savedata.h"
#include "savedata/save_table.h"
#include "special_encounter.h"
#include "system_flags.h"
#include "trainer_info.h"
#include "unk_02054884.h"
#include "vars_flags.h"

static Party *player_party(void) {
    return SaveData_GetParty(SaveData_Ptr());
}

int NitroPort_GamePartyCount(void) {
    return Party_GetCurrentCount(player_party());
}

int NitroPort_GamePartyMon(int slot, NitroPortCheatMon *out) {
    Pokemon *mon = Party_GetPokemonBySlotIndex(player_party(), slot);
    if (!Pokemon_GetValue(mon, MON_DATA_SPECIES_EXISTS, NULL) ||
        Pokemon_GetValue(mon, MON_DATA_CHECKSUM_FAILED, NULL)) {
        return FALSE;
    }
    out->personality = Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL);
    out->species = (int)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL);
    out->level = (int)Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL);
    out->hp = (int)Pokemon_GetValue(mon, MON_DATA_HP, NULL);
    out->max_hp = (int)Pokemon_GetValue(mon, MON_DATA_MAX_HP, NULL);
    out->item = (int)Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL);
    out->shiny = Pokemon_IsShiny(mon);
    out->egg = Pokemon_GetValue(mon, MON_DATA_IS_EGG, NULL) != 0;
    return TRUE;
}

/* Another Pokemon that could fight, apart from the one in `slot`. */
static BOOL has_another_fighter(Party *party, int slot) {
    for (int i = 0; i < Party_GetCurrentCount(party); ++i) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);
        if (i != slot && Pokemon_CanBattle(mon) &&
            !Pokemon_GetValue(mon, MON_DATA_CHECKSUM_FAILED, NULL)) {
            return TRUE;
        }
    }
    return FALSE;
}

static BOOL is_frontier_map(int map) {
    return (map >= MAP_HEADER_BATTLE_TOWER && map <= MAP_HEADER_BATTLE_TOWER_MULTI_BATTLE_ROOM) ||
           map == MAP_HEADER_BATTLE_TOWER_BATTLE_SALON ||
           (map >= MAP_HEADER_BATTLE_FRONTIER && map <= MAP_HEADER_BATTLE_ARCADE);
}

/* Places that have put the party aside, or chosen from it by position. */
static BOOL party_is_in_use(SaveData *save) {
    VarsFlags *flags = SaveData_GetVarsFlags(save);
    const Location *at =
        FieldOverworldState_GetPlayerLocation(SaveData_GetFieldOverworldState(save));
    return SystemFlag_CheckSafariGameActive(flags) || SystemFlag_CheckInPalPark(flags) ||
           is_frontier_map((int)at->mapHeaderID);
}

int NitroPort_GameBoxMon(int slot) {
    SaveData *save = SaveData_Ptr();
    Party *party = player_party();
    Pokemon *mon = Party_GetPokemonBySlotIndex(party, slot);

    if (!NitroPort_CheatInWarp() || party_is_in_use(save) || !has_another_fighter(party, slot) ||
        Item_IsMail((u16)Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL))) {
        return FALSE;
    }
    if (!PCBoxes_TryStoreBoxMon(SaveData_GetPCBoxes(save), Pokemon_GetBoxPokemon(mon))) {
        return FALSE;
    }
    return Party_RemovePokemonBySlotIndex(party, slot);
}

int NitroPort_GameBoxesAllowed(void) {
    return !party_is_in_use(SaveData_Ptr());
}

int NitroPort_GameItemCount(int item) {
    if (item >= MAX_ITEMS) {
        return 0;
    }
    return Bag_GetItemQuantity(SaveData_GetBag(SaveData_Ptr()), (u16)item, HEAP_ID_APPLICATION);
}

int NitroPort_GameHasBall(void) {
    return Bag_HasItemsInPocket(SaveData_GetBag(SaveData_Ptr()), POCKET_BALLS);
}

int NitroPort_GameBadges(void) {
    return TrainerInfo_BadgeCount(SaveData_GetTrainerInfo(SaveData_Ptr()));
}

int NitroPort_GameFirstStage(int species) {
    const int first = Pokemon_GetBaseSpeciesFromPersonalData((u16)species);
    return first != 0 ? first : species;
}

int NitroPort_GameAddItem(int item, int count) {
    if (item >= MAX_ITEMS) {
        return FALSE;
    }
    return Bag_TryAddItem(SaveData_GetBag(SaveData_Ptr()), (u16)item, (u16)count,
                          HEAP_ID_APPLICATION);
}

int NitroPort_GameMoney(void) {
    return (int)TrainerInfo_Money(SaveData_GetTrainerInfo(SaveData_Ptr()));
}

void NitroPort_GameAddMoney(int amount) {
    TrainerInfo_GiveMoney(SaveData_GetTrainerInfo(SaveData_Ptr()), (u32)amount);
}

void NitroPort_GameHealParty(void) {
    Party_HealAllMembers(player_party());
}

int NitroPort_GameRepelSteps(void) {
    return *SpecialEncounter_GetRepelSteps(SaveData_GetSpecialEncounters(SaveData_Ptr()));
}

void NitroPort_GameSetRepelSteps(int steps) {
    *SpecialEncounter_GetRepelSteps(SaveData_GetSpecialEncounters(SaveData_Ptr())) = (u8)steps;
}
