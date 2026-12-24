/*
 * kj_use_another_platinum.c: the question Platinum's party screen asks after an
 * item worked and the player has more of it. It uses the screen's own message
 * box and Yes/No menu.
 */

#include <nitro_port_cheats.h>

#include <nitro.h>

#include "constants/heap.h"
#include "constants/pokemon.h"
#include "generated/items.h"

#include "applications/party_menu/defs.h"
#include "applications/party_menu/windows.h"

#include "bag.h"
#include "item.h"
#include "render_window.h"
#include "sprite_system.h"
#include "string_gf.h"

#include "res/text/bank/party_menu.h"

static enum PartyMenuState choose_again(PartyMenuApplication *app) {
    Window_EraseMessageBox(&app->windows[PARTY_MENU_WIN_LONG_MESSAGE], TRUE);
    PartyMenu_PrintShortMessage(app, PartyMenu_Text_UseOnWhichMon, TRUE);
    Sprite_SetExplicitPalette2(app->sprites[PARTY_MENU_SPRITE_CURSOR_NORMAL], 0);
    return PARTY_MENU_STATE_USE_ITEM;
}

static enum PartyMenuState leave(PartyMenuApplication *app) {
    app->partyMenu->menuSelectionResult = PARTY_MENU_EXIT_CODE_DONE;
    return PARTY_MENU_STATE_FADE_OUT;
}

int NitroPort_GameUseAnother(void *party_menu, int leave_state) {
    PartyMenuApplication *app = party_menu;
    const u16 item = app->partyMenu->usedItemID;
    u16 letters[NITRO_PORT_TEXT_MAX];

    /* No Pokemon is chosen after "It won't have any effect" and Sacred Ash. */
    if (!NitroPort_Cheat(NITRO_PORT_CHEAT_USE_ANOTHER) || item == ITEM_NONE ||
        app->currPartySlot >= MAX_PARTY_SIZE ||
        Bag_GetItemQuantity(app->partyMenu->bag, item, HEAP_ID_PARTY_MENU) == 0) {
        return leave_state;
    }
    Item_LoadName(app->tmpString, item, HEAP_ID_PARTY_MENU);
    NitroPort_UseAnotherText(String_GetData(app->tmpString), letters);
    String_CopyChars(app->tmpString, letters);
    PartyMenu_PrintLongMessage(app, PRINT_MESSAGE_PRELOADED, TRUE);
    app->yesnoCallbacks.onYes = choose_again;
    app->yesnoCallbacks.onNo = leave;
    app->stateAfterMessage = PARTY_MENU_STATE_DRAW_YES_NO_CHOICE;
    return PARTY_MENU_STATE_SHOW_MESSAGE_THEN_NEXT_STATE;
}
