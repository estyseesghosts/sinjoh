/*
 * kj_menu_platinum.c: the port's own menu in Platinum. The engine decides what
 * it says; this draws it in the game's window and letters, and opens the game's
 * own screens. nitro_port_menu.h explains the parts.
 */

#include <nitro_port.h>
#include <nitro_port_menu.h>

#include <nitro.h>

#include "constants/heap.h"
#include "constants/player_avatar.h"

#include "applications/pc_boxes/pokemon_storage_session.h"
#include "field/field_system.h"

#include "bg_window.h"
#include "colored_arrow.h"
#include "field_system.h"
#include "field_task.h"
#include "field_transition.h"
#include "font.h"
#include "heap.h"
#include "journal.h"
#include "map_object.h"
#include "move_reminder_data.h"
#include "party.h"
#include "player_avatar.h"
#include "pokemon.h"
#include "render_window.h"
#include "save_player.h"
#include "savedata.h"
#include "sound_playback.h"
#include "string_gf.h"
#include "system.h"
#include "text.h"
#include "unk_0203D1B8.h"

#include "kj_field.h"

typedef enum {
    MENU_PAUSE,
    MENU_SHOWN,
    MENU_LEAVE,
    MENU_IN_SCREEN,
    MENU_RETURN,
    MENU_BACK,
} menu_state;

typedef struct {
    menu_state state;
    int action; /* the NITRO_PORT_MENU_ screen that is open */
    Window window;
    void *screen;   /* what the open screen was given */
    u16 *moves;     /* the list the move relearner reads */
    u16 name_state; /* the naming screen's answer; the name is already set */
} field_menu;

/* Free on the text layer while no message is up. */
enum {
    FRAME_TILE = 1024 - (18 + 12) - 9,
    FRAME_PALETTE = 11,
    TEXT_PALETTE = 13,
    WINDOW_TILE = 0x237,
    WINDOW_LEFT = 4,
    WINDOW_TOP = 4,
    WINDOW_WIDTH = 24,
    WINDOW_HEIGHT = 2 * (1 + NITRO_PORT_MENU_ROWS),
};

enum { LINE_PIXELS = 16, TEXT_LEFT = 12, TEXT_RIGHT = WINDOW_WIDTH * 8 - 4 };

#define TITLE_COLOR TEXT_COLOR(3, 4, 15)
#define ROW_COLOR TEXT_COLOR(1, 2, 15)

/* -------------------------------------------------------------- the window */

static void print(Window *window, const unsigned short *letters, BOOL to_the_right, u32 y,
                  u32 color) {
    String *text = String_Init(NITRO_PORT_MENU_TEXT, HEAP_ID_FIELD1);
    String_CopyChars(text, letters);
    const u32 x =
        to_the_right ? TEXT_RIGHT - Font_CalcStringWidth(FONT_SYSTEM, text, 0) : TEXT_LEFT;
    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, text, x, y, TEXT_SPEED_NO_TRANSFER,
                                      color, NULL);
    String_Free(text);
}

static void draw(field_menu *menu) {
    ColoredArrow *cursor = ColoredArrow_New(HEAP_ID_FIELD1);
    unsigned short title[NITRO_PORT_MENU_TEXT];
    NitroPortMenuRow row;

    Window_FillTilemap(&menu->window, 15);
    NitroPort_MenuTitle(title);
    print(&menu->window, title, FALSE, 0, TITLE_COLOR);
    for (int i = 0; i < NITRO_PORT_MENU_ROWS && NitroPort_MenuRow(i, &row); ++i) {
        const u32 y = (u32)(i + 1) * LINE_PIXELS;
        print(&menu->window, row.left, FALSE, y, ROW_COLOR);
        print(&menu->window, row.right, TRUE, y, ROW_COLOR);
        if (row.selected) {
            ColoredArrow_Print(cursor, &menu->window, 0, y);
        }
    }
    Window_CopyToVRAM(&menu->window);
    ColoredArrow_Free(cursor);
}

static void show(FieldSystem *field, field_menu *menu) {
    LoadStandardWindowGraphics(field->bgConfig, BG_LAYER_MAIN_3, FRAME_TILE, FRAME_PALETTE,
                               STANDARD_WINDOW_SYSTEM, HEAP_ID_FIELD1);
    Font_LoadTextPalette(PAL_LOAD_MAIN_BG, PLTT_OFFSET(TEXT_PALETTE), HEAP_ID_FIELD1);
    Window_Add(field->bgConfig, &menu->window, BG_LAYER_MAIN_3, WINDOW_LEFT, WINDOW_TOP,
               WINDOW_WIDTH, WINDOW_HEIGHT, TEXT_PALETTE, WINDOW_TILE);
    Window_DrawStandardFrame(&menu->window, TRUE, FRAME_TILE, FRAME_PALETTE);
    draw(menu);
    menu->state = MENU_SHOWN;
}

static void hide(field_menu *menu) {
    Window_EraseStandardFrame(&menu->window, FALSE);
    Window_Remove(&menu->window);
}

/* ------------------------------------------------------- the game's screens */

static Pokemon *chosen_mon(FieldSystem *field) {
    return Party_GetPokemonBySlotIndex(SaveData_GetParty(field->saveData), NitroPort_MenuSlot());
}

static void open_naming(FieldTask *task, field_menu *menu) {
    FieldSystem *field = FieldTask_GetFieldSystem(task);
    Pokemon *mon = chosen_mon(field);
    u16 name[20];

    Pokemon_GetValue(mon, MON_DATA_NICKNAME, name);
    sub_0203DFE8(task, NAMING_SCREEN_TYPE_POKEMON,
                 (int)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL), MON_NAME_LEN,
                 NitroPort_MenuSlot(), name, &menu->name_state);
}

static MoveReminderData *open_relearner(FieldSystem *field, field_menu *menu) {
    MoveReminderData *args = MoveReminderData_Alloc(HEAP_ID_FIELD2);

    menu->moves = MoveReminderData_GetMoves(chosen_mon(field), HEAP_ID_FIELD2);
    args->mon = chosen_mon(field);
    args->trainerInfo = SaveData_GetTrainerInfo(field->saveData);
    args->options = SaveData_GetOptions(field->saveData);
    args->moves = menu->moves;
    args->isMoveTutor = TRUE; /* what the reminder in Pastoria City passes */
    FieldSystem_OpenMoveReminderMenu(field, args);
    return args;
}

static PokemonStorageSession *open_boxes(FieldSystem *field) {
    PokemonStorageSession *args = Heap_Alloc(HEAP_ID_FIELD2, sizeof(*args));

    args->saveData = field->saveData;
    args->boxMode = PC_MODE_MOVE_MONS; /* can do what the other modes do */
    args->recordBoxUseInJournal = FALSE;
    FieldSystem_OpenPokemonStorage(field, args);
    return args;
}

static void open_screen(FieldSystem *field, field_menu *menu) {
    switch (menu->action) {
    case NITRO_PORT_MENU_RELEARN:
        menu->screen = open_relearner(field, menu);
        break;
    case NITRO_PORT_MENU_FORGET:
        menu->screen = FieldSystem_OpenSummaryScreenSelectMove(HEAP_ID_FIELD2, field,
                                                               (u8)NitroPort_MenuSlot());
        break;
    default:
        menu->screen = open_boxes(field);
        break;
    }
}

/* As the PC does: the journal mentions it. */
static void note_boxes_used(FieldSystem *field, const PokemonStorageSession *boxes) {
    if (boxes->recordBoxUseInJournal) {
        JournalEntry_SaveData(field->journalEntry,
                              JournalEntry_CreateEventUsedPCBox(HEAP_ID_FIELD2), JOURNAL_LOCATION);
    }
}

/* Tells the engine what came of the screen, and frees what it was given. */
static void finish_screen(FieldSystem *field, field_menu *menu) {
    int move = -1;

    switch (menu->action) {
    case NITRO_PORT_MENU_RENAME:
        break;
    case NITRO_PORT_MENU_RELEARN:
        MoveReminderData_Free(menu->screen);
        Heap_Free(menu->moves);
        break;
    case NITRO_PORT_MENU_FORGET:
        move = PokemonSummary_GetSelectedMoveSlot(menu->screen);
        move = move < LEARNED_MOVES_MAX ? move : -1;
        Heap_Free(menu->screen);
        break;
    default:
        note_boxes_used(field, menu->screen);
        Heap_Free(menu->screen);
        break;
    }
    NitroPort_MenuReturned(move);
}

/* ---------------------------------------------------------------- the task */

static int pressed_answer(void) {
    static const struct {
        int button, key;
    } k_keys[] = {
        {PAD_BUTTON_A, NITRO_PORT_MENU_KEY_A},    {PAD_BUTTON_B, NITRO_PORT_MENU_KEY_B},
        {PAD_KEY_UP, NITRO_PORT_MENU_KEY_UP},     {PAD_KEY_DOWN, NITRO_PORT_MENU_KEY_DOWN},
        {PAD_KEY_LEFT, NITRO_PORT_MENU_KEY_LEFT}, {PAD_KEY_RIGHT, NITRO_PORT_MENU_KEY_RIGHT},
    };

    if (gSystem.pressedKeys & PAD_BUTTON_SELECT) {
        return NITRO_PORT_MENU_CLOSE;
    }
    for (int i = 0; i < (int)(sizeof(k_keys) / sizeof(k_keys[0])); ++i) {
        const int keys =
            k_keys[i].button & PAD_KEY ? gSystem.pressedKeysRepeatable : gSystem.pressedKeys;
        if (keys & k_keys[i].button) {
            return NitroPort_MenuPress(k_keys[i].key);
        }
    }
    return NITRO_PORT_MENU_STAY;
}

static BOOL menu_task(FieldTask *task) {
    FieldSystem *field = FieldTask_GetFieldSystem(task);
    field_menu *menu = FieldTask_GetEnv(task);

    switch (menu->state) {
    case MENU_PAUSE:
        if (NitroPort_PauseField(field)) {
            Sound_PlayEffect(SEQ_SE_DP_WIN_OPEN_sseq);
            show(field, menu);
        }
        break;
    case MENU_SHOWN: {
        const int answer = pressed_answer();
        if (answer == NITRO_PORT_MENU_STAY) {
            break;
        }
        Sound_PlayEffect(SE_CONFIRM_sseq_3);
        if (answer == NITRO_PORT_MENU_REDRAW) {
            draw(menu);
            break;
        }
        hide(menu);
        if (answer == NITRO_PORT_MENU_CLOSE || answer == NITRO_PORT_MENU_USE_ITEM ||
            answer == NITRO_PORT_MENU_QUIT) {
            const int item = answer == NITRO_PORT_MENU_USE_ITEM ? NitroPort_MenuItem() : 0;
            NitroPort_MenuClose();
            MapObjectMan_UnpauseAllMovement(field->mapObjMan);
            Heap_Free(menu);
            NitroPort_UseItemNext(item);
            if (answer == NITRO_PORT_MENU_QUIT) {
                NitroPort_Terminate();
            }
            return TRUE;
        }
        menu->action = answer;
        if (answer == NITRO_PORT_MENU_RENAME) {
            FieldTransition_FadeOut(task);
        } else {
            FieldTransition_FadeOutAndFinishMap(task);
        }
        menu->state = MENU_LEAVE;
        break;
    }
    case MENU_LEAVE:
        if (menu->action == NITRO_PORT_MENU_RENAME) {
            open_naming(task, menu); /* leaves the map and comes back by itself */
            menu->state = MENU_RETURN;
        } else {
            open_screen(field, menu);
            menu->state = MENU_IN_SCREEN;
        }
        break;
    case MENU_IN_SCREEN:
        if (!FieldSystem_IsRunningApplication(field)) {
            FieldTransition_StartMap(task);
            menu->state = MENU_RETURN;
        }
        break;
    case MENU_RETURN:
        MapObjectMan_PauseAllMovement(field->mapObjMan);
        finish_screen(field, menu);
        FieldTransition_FadeIn(task);
        menu->state = MENU_BACK;
        break;
    case MENU_BACK:
        show(field, menu);
        break;
    }
    return FALSE;
}

int NitroPort_GameOpenMenu(void *field_system) {
    FieldSystem *field = field_system;
    const enum PlayerMoveState moving = PlayerAvatar_GetPlayerMoveState(field->playerAvatar);

    if ((moving != PLAYER_MOVE_STATE_NONE && moving != PLAYER_MOVE_STATE_END) ||
        !NitroPort_MenuOpen()) {
        return FALSE;
    }
    field_menu *menu = Heap_AllocAtEnd(HEAP_ID_FIELD2, sizeof(*menu));
    MI_CpuClear8(menu, sizeof(*menu));
    FieldSystem_CreateTask(field, menu_task, menu);
    return TRUE;
}
