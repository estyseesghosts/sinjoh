/*
 * kj_events_platinum.c: the longer Platinum hooks, which the patches only call.
 */

#include <nitro_port_cheats.h>
#include <nitro_port_menu.h>

#include <nitro.h>

#include "constants/heap.h"
#include "constants/items.h"
#include "constants/overworld_weather.h"
#include "constants/pokemon.h"

#include "field/field_system.h"

#include "item.h"
#include "pokemon.h"
#include "script_manager.h"

#define STATS 6

/* -------------------------------------------------------- a new Pokemon */

static int species_value(Pokemon *mon, int value) {
    return SpeciesData_GetFormValue((int)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL),
                                    (int)Pokemon_GetValue(mon, MON_DATA_FORM, NULL), value);
}

static void ask_for_values(Pokemon *mon, int origin) {
    NitroPortNewMon made = {
        .origin = origin,
        .species = (int)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL),
        .level = (int)Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL),
        .trainer_id = Pokemon_GetValue(mon, MON_DATA_OT_ID, NULL),
        .personality = Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL),
        .gender_ratio = species_value(mon, SPECIES_DATA_GENDER_RATIO),
    };
    const u32 old = made.personality;

    for (int i = 0; i < STATS; ++i) {
        made.iv[i] = (int)Pokemon_GetValue(mon, MON_DATA_HP_IV + i, NULL);
    }
    if (!NitroPort_AskPokemonMade(&made)) {
        return;
    }
    for (int i = 0; i < STATS; ++i) {
        Pokemon_SetValue(mon, MON_DATA_HP_IV + i, &made.iv[i]);
    }
    if (made.personality != old) {
        const int second = species_value(mon, SPECIES_DATA_ABILITY_2);
        const int ability = (made.personality & 1) != 0 && second != 0
                                ? second
                                : species_value(mon, SPECIES_DATA_ABILITY_1);
        NitroPort_ChangePersonality(mon, made.personality);
        Pokemon_SetValue(mon, MON_DATA_ABILITY, &ability);
    }
    Pokemon_CalcLevelAndStats(mon);
}

static void ask_for_moves(Pokemon *mon, int origin, int trainer) {
    int moves[LEARNED_MOVES_MAX];
    int item = (int)Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL);

    for (int i = 0; i < LEARNED_MOVES_MAX; ++i) {
        moves[i] = (int)Pokemon_GetValue(mon, MON_DATA_MOVE1 + i, NULL);
    }
    if (!NitroPort_AskMoveset(origin, trainer, (int)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL),
                              (int)Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL), moves, &item)) {
        return;
    }
    for (int i = 0; i < LEARNED_MOVES_MAX; ++i) {
        Pokemon_SetMoveSlot(mon, (u16)moves[i], (u8)i);
    }
    Pokemon_SetValue(mon, MON_DATA_HELD_ITEM, &item);
}

void NitroPort_GameMonMade(void *mon, int origin, int trainer) {
    if (NitroPort_CheatListens(NITRO_PORT_EVENT_POKEMON_MADE)) {
        ask_for_values(mon, origin);
    }
    if (NitroPort_CheatListens(NITRO_PORT_EVENT_MOVESET)) {
        ask_for_moves(mon, origin, trainer);
    }
}

/* --------------------------------------------------------------- an item */

/* The scripts of items lying on the ground, and of hidden ones. */
enum {
    BALL_SCRIPTS = 7000,
    HIDDEN_SCRIPTS = 8000,
    ITEM_SCRIPTS_END = 8800,
};

/* What the story may need, which scripts can neither take away nor hand out. */
static BOOL is_story_item(int item) {
    return Item_LoadParam((u16)item, ITEM_PARAM_FIELD_POCKET, HEAP_ID_FIELD1) == POCKET_KEY_ITEMS ||
           (item >= ITEM_HM01 && item <= ITEM_HM08);
}

void NitroPort_GameSwapItem(void *field_system, unsigned short *item, unsigned short *count) {
    FieldSystem *const field = field_system;
    u16 *const item_var = FieldSystem_GetScriptMemberPtr(field, SCRIPT_DATA_PARAMETER_0 + 4);
    u16 *const count_var = FieldSystem_GetScriptMemberPtr(field, SCRIPT_DATA_PARAMETER_0 + 5);
    const int script = *(u16 *)FieldSystem_GetScriptMemberPtr(field, SCRIPT_MANAGER_SCRIPT_ID);
    int new_item = *item, new_count = *count;

    /* Only the shared "obtained an item" scripts keep both in these. */
    if (*item == 0 || *item_var != *item || *count_var != *count || is_story_item(*item)) {
        return;
    }
    if (script >= BALL_SCRIPTS && script < ITEM_SCRIPTS_END) {
        NitroPort_AskItemFound(script, script >= HIDDEN_SCRIPTS, &new_item, &new_count);
    } else {
        /* A script number only means something on its map. */
        NitroPort_AskItemGiven((int)field->location->mapHeaderID << 16 | script, &new_item,
                               &new_count);
    }
    if (is_story_item(new_item)) {
        return;
    }
    *item = *item_var = (u16)new_item;
    *count = *count_var = (u16)new_count;
}

/* --------------------------------------------------------------- weather */

int NitroPort_GameWeather(int map, int weather) {
    static const u8 k_from_game[] = {
        [OVERWORLD_WEATHER_CLEAR] = NITRO_PORT_WEATHER_CLEAR,
        [OVERWORLD_WEATHER_CLOUDY] = NITRO_PORT_WEATHER_CLEAR,
        [OVERWORLD_WEATHER_RAINING] = NITRO_PORT_WEATHER_RAIN,
        [OVERWORLD_WEATHER_HEAVY_RAIN] = NITRO_PORT_WEATHER_RAIN,
        [OVERWORLD_WEATHER_THUNDERSTORM] = NITRO_PORT_WEATHER_RAIN,
        [OVERWORLD_WEATHER_SNOWING] = NITRO_PORT_WEATHER_SNOW,
        [OVERWORLD_WEATHER_HEAVY_SNOW] = NITRO_PORT_WEATHER_SNOW,
        [OVERWORLD_WEATHER_BLIZZARD] = NITRO_PORT_WEATHER_HAIL,
        [OVERWORLD_WEATHER_CLEAR_8] = NITRO_PORT_WEATHER_CLEAR,
        [OVERWORLD_WEATHER_SLOW_ASHFALL] = NITRO_PORT_WEATHER_CLEAR,
        [OVERWORLD_WEATHER_SANDSTORM] = NITRO_PORT_WEATHER_SANDSTORM,
        [OVERWORLD_WEATHER_HAILING] = NITRO_PORT_WEATHER_HAIL,
        [OVERWORLD_WEATHER_SPIRITS] = NITRO_PORT_WEATHER_CLEAR,
        [OVERWORLD_WEATHER_CLEAR_13] = NITRO_PORT_WEATHER_CLEAR,
        [OVERWORLD_WEATHER_FOG] = NITRO_PORT_WEATHER_FOG,
        [OVERWORLD_WEATHER_DEEP_FOG] = NITRO_PORT_WEATHER_FOG,
    };
    static const u8 k_to_game[] = {
        [NITRO_PORT_WEATHER_CLEAR] = OVERWORLD_WEATHER_CLEAR,
        [NITRO_PORT_WEATHER_RAIN] = OVERWORLD_WEATHER_RAINING,
        [NITRO_PORT_WEATHER_SNOW] = OVERWORLD_WEATHER_SNOWING,
        [NITRO_PORT_WEATHER_HAIL] = OVERWORLD_WEATHER_HAILING,
        [NITRO_PORT_WEATHER_SANDSTORM] = OVERWORLD_WEATHER_SANDSTORM,
        [NITRO_PORT_WEATHER_FOG] = OVERWORLD_WEATHER_FOG,
    };

    if (weather < 0 || weather >= (int)NELEMS(k_from_game)) {
        return weather; /* dark caves, and what only story maps have */
    }
    const int old = k_from_game[weather];
    const int new = NitroPort_AskWeather(map, old);
    return new == old ? weather : k_to_game[new];
}
