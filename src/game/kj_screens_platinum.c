/*
 * kj_screens_platinum.c: the game's applications and their screen IDs.
 *
 * Applications are recognised by their template's init function (weak: a
 * symbol the build lacks never matches). Static templates cannot be named,
 * so those are recognised by their init function instead.
 */

#include "kj_port.h"

#include <stddef.h>
#include <stdint.h>

/* ApplicationManagerTemplate: init, main, exit, overlay ID. Only init is read. */
typedef struct app_template {
    const void *init, *main, *exit;
    uint32_t overlay_id;
} app_template;

#define TEMPLATES(X)                                                                               \
    X(gFieldMapTemplate, KJ_SCREEN_FIELD)                                                          \
    X(gBattleApplicationTemplate, KJ_SCREEN_BATTLE)                                                \
    X(gTitleScreenAppTemplate, KJ_SCREEN_TITLE)                                                    \
    X(gOpeningCutsceneAppTemplate, KJ_SCREEN_INTRO)                                                \
    X(gMainMenuAppTemplate, KJ_SCREEN_MAIN_MENU)                                                   \
    X(gRowanIntroAppTemplate, KJ_SCREEN_OAK_SPEECH)                                                \
    X(gPokemonPartyAppTemplate, KJ_SCREEN_PARTY)                                                   \
    X(gPokemonSummaryScreenApp, KJ_SCREEN_SUMMARY)                                                 \
    X(gBagApplicationTemplate, KJ_SCREEN_BAG)                                                      \
    X(gNamingScreenAppTemplate, KJ_SCREEN_NAMING)

#define INITS(X)                                                                                   \
    X(BoxAppMan_Init, KJ_SCREEN_PC_BOX)                                                            \
    X(PokedexMain_Init, KJ_SCREEN_POKEDEX)                                                         \
    X(TrainerCaseApp_Init, KJ_SCREEN_TRAINER_CARD)                                                 \
    X(SignatureApp_Init, KJ_SCREEN_TC_SIGNATURE)                                                   \
    X(OptionsMenu_Init, KJ_SCREEN_OPTIONS)                                                         \
    X(TownMap_Init, KJ_SCREEN_FLY_MAP)                                                             \
    X(ChooseStarter_Init, KJ_SCREEN_STARTER)                                                       \
    X(EndCreditsApp_Init, KJ_SCREEN_CREDITS)                                                       \
    X(EasyChat_Init, KJ_SCREEN_EASY_CHAT)

#define X(sym, id) extern const app_template sym __attribute__((weak));
TEMPLATES(X)
#undef X
#define X(sym, id) extern int sym(void *, int *) __attribute__((weak));
INITS(X)
#undef X

uint32_t kj_port_classify_screen(const void *init) {
    if (init == NULL) {
        return KJ_SCREEN_UNKNOWN;
    }

#define X(sym, id)                                                                                 \
    if (&sym != NULL && sym.init == init) {                                                        \
        return id;                                                                                 \
    }
    TEMPLATES(X)
#undef X
#define X(sym, id)                                                                                 \
    if (sym != NULL && (const void *)sym == init) {                                                \
        return id;                                                                                 \
    }
    INITS(X)
#undef X

    return KJ_SCREEN_OTHER;
}
