/*
 * kj_repel_platinum.c: the question Platinum asks when a Repel wears off and
 * the player has another. It uses the game's own message box and Yes/No menu.
 */

#include <nitro_port_cheats.h>

#include <nitro.h>

#include "constants/heap.h"
#include "generated/items.h"

#include "field/field_system.h"

#include "bag.h"
#include "bg_window.h"
#include "field_message.h"
#include "field_task.h"
#include "game_options.h"
#include "heap.h"
#include "item.h"
#include "map_object.h"
#include "menu.h"
#include "render_window.h"
#include "save_player.h"
#include "savedata.h"
#include "sound_playback.h"
#include "special_encounter.h"
#include "string_gf.h"

#include "kj_field.h"

typedef enum {
    ASK_PAUSE,
    ASK_PRINT,
    ASK_OPEN_MENU,
    ASK_ANSWER,
} ask_state;

typedef struct {
    ask_state state;
    int item;
    Window window;
    String *text;
    u8 printer;
    Menu *menu;
} repel_question;

#define MENU_FRAME_TILE (1024 - (18 + 12) - 9)
#define MENU_FRAME_PALETTE 11

/* Where the games' scripts put their Yes/No menu. */
static const WindowTemplate k_menu_window = {
    .bgLayer = BG_LAYER_MAIN_3,
    .tilemapLeft = 25,
    .tilemapTop = 13,
    .width = 6,
    .height = 4,
    .palette = 13,
    .baseTile = 0x21F,
};

static void open_message(FieldSystem *field, repel_question *ask) {
    const Options *options = SaveData_GetOptions(field->saveData);
    u16 letters[NITRO_PORT_TEXT_MAX];

    NitroPort_RepelPromptText(ask->item, letters);
    ask->text = String_Init(NITRO_PORT_TEXT_MAX, HEAP_ID_FIELD1);
    String_CopyChars(ask->text, letters);
    FieldMessage_AddWindow(field->bgConfig, &ask->window, BG_LAYER_MAIN_3);
    FieldMessage_DrawWindow(&ask->window, options);
    ask->printer = FieldMessage_Print(&ask->window, ask->text, options, TRUE);
}

static void use_repel(SaveData *save, int item) {
    u8 *steps = SpecialEncounter_GetRepelSteps(SaveData_GetSpecialEncounters(save));

    *steps = (u8)Item_LoadParam((u16)item, ITEM_PARAM_EFFECT_PARAM, HEAP_ID_FIELD1);
    NitroPort_NoteRepelUsed(item);
    Bag_UseUpItem(SaveData_GetBag(save), (u16)item, 1, FALSE, HEAP_ID_FIELD1);
    Sound_PlayEffect(SEQ_SE_DP_CARD2_sseq);
}

static BOOL ask_task(FieldTask *task) {
    FieldSystem *field = FieldTask_GetFieldSystem(task);
    repel_question *ask = FieldTask_GetEnv(task);

    switch (ask->state) {
    case ASK_PAUSE:
        if (!NitroPort_PauseField(field)) {
            break;
        }
        Sound_PlayEffect(SE_CONFIRM_sseq_3);
        open_message(field, ask);
        ask->state = ASK_PRINT;
        break;
    case ASK_PRINT:
        if (FieldMessage_FinishedPrinting(ask->printer)) {
            String_Free(ask->text);
            ask->state = ASK_OPEN_MENU;
        }
        break;
    case ASK_OPEN_MENU:
        LoadStandardWindowGraphics(field->bgConfig, BG_LAYER_MAIN_3, MENU_FRAME_TILE,
                                   MENU_FRAME_PALETTE, STANDARD_WINDOW_SYSTEM, HEAP_ID_FIELD1);
        ask->menu = Menu_MakeYesNoChoice(field->bgConfig, &k_menu_window, MENU_FRAME_TILE,
                                         MENU_FRAME_PALETTE, HEAP_ID_FIELD1);
        ask->state = ASK_ANSWER;
        break;
    case ASK_ANSWER: {
        const u32 answer = Menu_ProcessInputAndHandleExit(ask->menu, HEAP_ID_FIELD1);
        if (answer == MENU_NOTHING_CHOSEN) {
            break;
        }
        if (answer == MENU_YES) {
            use_repel(field->saveData, ask->item);
        }
        Window_EraseMessageBox(&ask->window, FALSE);
        Window_Remove(&ask->window);
        MapObjectMan_UnpauseAllMovement(field->mapObjMan);
        Heap_Free(ask);
        return TRUE;
    }
    }
    return FALSE;
}

void NitroPort_GameAskRepel(void *field_system, int item) {
    FieldSystem *field = field_system;
    repel_question *ask = Heap_AllocAtEnd(HEAP_ID_FIELD2, sizeof(*ask));

    MI_CpuClear8(ask, sizeof(*ask));
    ask->item = item;
    FieldSystem_CreateTask(field, ask_task, ask);
}
