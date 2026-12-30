#!/usr/bin/env python3
"""A3#12 host reproduction and regression for D4 (sinjoh mainTaskQueue gate).

Compiles the exact dispatch block from build/upstream/src/main.c against the
real engine cheats menu (engine/src/cheats/menu.c) and minimal host stubs.
With the cheats menu open, the shipping loop must hold the main task queue
(FieldTask/SysTask simulation) while its RunApplication menu task keeps
drawing and polling keys; on close, the queue resumes.

Run with: python3 tests/native/test_menu_tick.py
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
ENGINE = ROOT / "engine"
MAIN_C = ROOT / "build/upstream/src/main.c"

CHEATS = (
    "ask", "ask_data", "ask_kept", "battle_info", "events", "facts", "heap",
    "keep", "lua_unit", "name_find", "names", "personality", "repel",
    "scripts", "settings", "state", "text",
)

NITRO_H = """/* Stand-in for the NitroSDK umbrella header: the types the engine uses. */
#ifndef STUB_NITRO_H
#define STUB_NITRO_H
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64 __attribute__((aligned(4)));
typedef int32_t s32;
typedef int BOOL;
#endif
"""

GAME_STUBS = """
#include "nitro.h"
#include "compat/nitro/include/nitro_port_menu.h"
#include "compat/nitro/include/nitro_port_cheats.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

void kj_log(const char *fmt, ...) {
    (void)fmt;
}

static const int k_items[] = {450, 0};

int NitroPort_GameUsableItem(int index) {
    return k_items[index];
}
int NitroPort_GameMonDetails(int slot, NitroPortMonDetails *out) {
    (void)slot;
    memset(out, 0, sizeof(*out));
    return 1;
}
void NitroPort_GameMonMoveName(int slot, int move, unsigned short *out, int size) {
    (void)slot;
    (void)move;
    NitroPort_EncodeText("Tackle", out, size);
}
void NitroPort_GameSetMonNature(int slot, int nature, int which) {
    (void)slot;
    (void)nature;
    (void)which;
}
void NitroPort_GameForgetMove(int slot, int move) {
    (void)slot;
    (void)move;
}
int NitroPort_GameBoxesAllowed(void) {
    return 0;
}
int NitroPort_BackupMake(void) {
    return 0;
}
int NitroPort_BackupCount(void) {
    return 0;
}
void NitroPort_BackupName(int index, char *out, int size) {
    (void)index;
    snprintf(out, (size_t)size, "none");
}
int NitroPort_BackupIsAutomatic(int index) {
    (void)index;
    return 0;
}
int NitroPort_BackupPutBack(int index) {
    (void)index;
    return 0;
}
void NitroPort_SetButtons(u16 held, BOOL lidClosed) {
    (void)held;
    (void)lidClosed;
}
void NitroPort_SetTouch(BOOL down, u16 x, u16 y) {
    (void)down;
    (void)x;
    (void)y;
}
int NitroPort_GamePartyCount(void) {
    return 1;
}
int NitroPort_GamePartyMon(int slot, NitroPortCheatMon *mon) {
    (void)slot;
    memset(mon, 0, sizeof(*mon));
    return 1;
}
int NitroPort_GameBoxMon(int slot) {
    (void)slot;
    return 0;
}
int NitroPort_GameItemCount(int item) {
    (void)item;
    return 0;
}
int NitroPort_GameAddItem(int item, int count) {
    (void)item;
    (void)count;
    return 0;
}
int NitroPort_GameMoney(void) {
    return 0;
}
void NitroPort_GameAddMoney(int amount) {
    (void)amount;
}
void NitroPort_GameHealParty(void) {}
int NitroPort_GameRepelSteps(void) {
    return 0;
}
void NitroPort_GameSetRepelSteps(int steps) {
    (void)steps;
}
void NitroPort_GameAskRepel(void *field_system, int item) {
    (void)field_system;
    (void)item;
}
void NitroPort_GameMonName(int slot, unsigned short *out, int size) {
    (void)slot;
    NitroPort_EncodeText("Mon", out, size);
}
void NitroPort_GameAreaName(int area, unsigned short *out, int size) {
    (void)area;
    NitroPort_EncodeText("Area", out, size);
}
int NitroPort_GameHasBall(void) {
    return 0;
}
int NitroPort_GameBadges(void) {
    return 0;
}
int NitroPort_GameFirstStage(int species) {
    return species;
}
"""

HARNESS_HEAD = """
#include "app/cheats.h"
#include "compat/nitro/include/nitro_port_menu.h"

#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define TRUE 1
#define FALSE 0
#define OS_IE_V_BLANK 1

typedef int SysTaskManager;
typedef struct {
    int frameCounter;
    int vblankCounter;
    SysTaskManager *mainTaskMgr;
    SysTaskManager *printTaskMgr;
} System;

static System gSystem;
static SysTaskManager s_main_mgr, s_print_mgr;
static unsigned s_frames, s_main_ticks, s_print_ticks, s_vblank_irqs;
static unsigned s_menu_draws, s_menu_key_polls;

void CheckHeapCanary(void) {}
void ReadKeypadAndTouchpad(void) {}
int CommSys_Update(void) { return 1; }
void OS_WaitIrq(int clear, int irq) {
    (void)clear;
    (void)irq;
    ++s_vblank_irqs;
}

/* RunApplication is where the port's field/menu task lives (FieldTask_Run).
 * While the menu is open it draws the engine's rows and polls its keys. */
void RunApplication(void) {
    ++s_frames;
    if (NitroPort_MenuIsOpen()) {
        unsigned short title[NITRO_PORT_MENU_TEXT];
        NitroPortMenuRow row;
        NitroPort_MenuTitle(title);
        assert(title[0] != 0);
        for (int i = 0; i < NITRO_PORT_MENU_ROWS && NitroPort_MenuRow(i, &row); ++i) {
            assert(row.left[0] != 0);
        }
        ++s_menu_draws;
        (void)NitroPort_MenuPress(NITRO_PORT_MENU_KEY_DOWN);
        ++s_menu_key_polls;
    }
}

void SysTaskManager_ExecuteTasks(SysTaskManager *mgr) {
    if (mgr == &s_main_mgr) {
        ++s_main_ticks;
    } else if (mgr == &s_print_mgr) {
        ++s_print_ticks;
    } else {
        assert(false);
    }
}

/* The shipping dispatch block, extracted verbatim from build/upstream/src/main.c. */
static void game_tick(void) {
"""

HARNESS_TAIL = r"""
}

static void reset_counters(void) {
    s_frames = s_main_ticks = s_print_ticks = s_vblank_irqs = 0;
    s_menu_draws = s_menu_key_polls = 0;
}

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    char folder[] = "sinjoh-d4-tick-XXXXXX";
    char path[512], cheats[] = "menu = on\n";
    FILE *file;

    assert(mkdtemp(folder) != NULL);
    snprintf(path, sizeof(path), "%s/cheats.txt", folder);
    file = fopen(path, "wb");
    assert(file != NULL);
    assert(fwrite(cheats, 1, sizeof(cheats) - 1, file) == sizeof(cheats) - 1);
    assert(fclose(file) == 0);
    kj_cheats_load(folder, "platinum", 1);

    gSystem.mainTaskMgr = &s_main_mgr;
    gSystem.printTaskMgr = &s_print_mgr;

    assert(!NitroPort_MenuIsOpen());
    reset_counters();
    for (int i = 0; i < 5; ++i) {
        game_tick();
    }
    printf("closed: %u frames, %u main ticks, %u print ticks, %u menu draws\n",
           s_frames, s_main_ticks, s_print_ticks, s_menu_draws);
    assert(s_frames == 5 && s_main_ticks == 5 && s_menu_draws == 0);

    assert(NitroPort_MenuOpen());
    assert(NitroPort_MenuIsOpen());
    reset_counters();
    for (int i = 0; i < 10; ++i) {
        game_tick();
    }
    printf("open: %u frames, %u main ticks, %u print ticks, %u menu draws, %u key polls\n",
           s_frames, s_main_ticks, s_print_ticks, s_menu_draws, s_menu_key_polls);
    assert(s_frames == 10);
    assert(s_main_ticks == 0);
    assert(s_menu_draws == 10 && s_menu_key_polls == 10);

    assert(NitroPort_MenuClose());
    assert(!NitroPort_MenuIsOpen());
    reset_counters();
    for (int i = 0; i < 5; ++i) {
        game_tick();
    }
    printf("resumed: %u frames, %u main ticks, %u menu draws\n", s_frames, s_main_ticks, s_menu_draws);
    assert(s_frames == 5 && s_main_ticks == 5 && s_menu_draws == 0);

    remove(path);
    assert(rmdir(folder) == 0);
    printf("d4_menu_tick: menu holds the main task queue, menu task keeps running\n");
    return 0;
}
"""


def extract_loop(text: str) -> str:
    """Take the CommSys_Update block from NitroMain verbatim."""
    start = text.index("        if (CommSys_Update()) {")
    brace = text.index("{", start)
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[brace + 1 : i]
    raise RuntimeError("unbalanced NitroMain dispatch block")


class MenuTick(unittest.TestCase):
    def test_main_task_queue_holds_while_menu_is_open(self):
        self.assertTrue(MAIN_C.is_file(), "run python3 tools/game/bootstrap.py first")
        cc = shutil.which("gcc") or "cc"
        (pathlib.Path.home() / "scratch").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="sinjoh-d4-", dir=pathlib.Path.home() / "scratch") as tmp:
            base = pathlib.Path(tmp)
            (base / "nitro.h").write_text(NITRO_H, encoding="utf-8")
            (base / "game_stubs.c").write_text(GAME_STUBS, encoding="utf-8")
            harness = base / "menu_tick.c"
            harness.write_text(
                HARNESS_HEAD + extract_loop(MAIN_C.read_text(encoding="utf-8")) + HARNESS_TAIL,
                encoding="utf-8",
            )
            exe = base / "menu_tick"
            cmd = [
                cc, "-std=gnu11", "-O2", "-Wall", "-Wextra",
                "-DSDK_PORT_3DS",
                "-I", str(ENGINE / "src"), "-I", str(ENGINE / "src/runtime"), "-I", str(base),
                "-o", str(exe), str(harness), str(base / "game_stubs.c"),
                str(ENGINE / "src/cheats/menu.c"),
            ]
            cmd += [str(ENGINE / "src/cheats" / (name + ".c")) for name in CHEATS]
            cmd += [str(ENGINE / "src/app/cheats.c"), str(ENGINE / "src/app/keyvalue.c"), "-lm"]
            build = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = subprocess.run([str(exe)], cwd=base, capture_output=True, text=True)
            print(run.stdout, end="")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
