#!/usr/bin/env python3
"""A3#12 host regression for sinjoh's Platinum save_rtc_offset decoder.

Compiles the real upstream save write path (build/upstream/src/system_data.c
and the OS_GetOwnerRtcOffset / OS_GetMacAddress / OS_GetOwnerInfo functions
from build/NitroSDK/libraries/os/src/os_ownerInfo.c), the real NitroSDK
CRC-16 CCITT, the real engine boot/RTC files and the real port files
(src/game/kj_save_rtc_platinum.c and kj_port_platinum.c). The harness builds a
512 KiB Platinum .sav from SystemData and SaveBlockFooter using the real
upstream headers, drives NitroPort_InitArm7Services once, and reads the RTC
through NitroPort_HandleRtc while shifting the host wall clock.

    python3 tests/native/test_save_rtc_offset.py            # regression
    python3 tests/native/test_save_rtc_offset.py --baseline  # A3#12 pre-fix repro

The baseline reads kj_port_platinum.c from @- (no save_rtc_offset hook) and
runs the exact same harness and save image, so the missing decoder shows the
day/night jump against the save's clock offset.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRATCH = pathlib.Path.home() / "scratch"
BOOT = 1798464000  # 2026-12-28 08:00:00 UTC
POSITIVE_OFFSET = 3 * 86400 + 5 * 3600 + 17 * 60
NEGATIVE_OFFSET = -(2 * 86400 + 3600)
WALL_SHIFT = 2 * 86400 + 3600
ELAPSED0 = 37
ELAPSED1 = 7200

HARNESS = r"""
#include <errno.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>

#include <nitro.h>
#include <nitro/math/crc.h>
#include <nitro_port.h>
#include "constants/savedata/save_table.h"
#include "constants/savedata/savedata.h"
#include "savedata.h"
#include "system_data.h"
#include "runtime/kj_port.h"
#include "runtime/kj_bridge.h"

bool probe_rtc_offset(int64_t *out_seconds);
void NitroPort_HandleRtc(int tag, u32 data, BOOL err);

/* Real SDK symbol: OS_GetSystemWork() resolves to (u32)NitroPort_MainMem +
 * 0x007ffc00, so a 32-bit-safe low address is mapped for this host harness. */
unsigned char NitroPort_MainMem[1] __attribute__((section(".sinjoh_lowmem"))) = { 0 };

static time_t s_wall;
static uint64_t s_monotonic_ns;
static char s_save_path[512];
static OSSystemWork *s_work;
static NVRAMConfig *s_nvram;
static u32 s_reply;
static int s_replies;
static int s_hook_calls;
static int s_last_offset_ok;
static int64_t s_last_offset;

time_t __wrap_time(time_t *t) {
    if (t != NULL) { *t = s_wall; }
    return s_wall;
}

struct tm *__wrap_localtime(const time_t *t) { return gmtime(t); }

/* The engine's port_rtc.c calls this weak symbol; drive it from the fixture's
 * monotonic clock instead of compiling the DS timer register model. */
u64 NitroPort_Cycles(void) {
    return (u64)(s_monotonic_ns / 1000u) * 33513982ULL / 1000000ULL;
}

/* port_arm7.c / port_rtc.c stubs. */
void PXI_Init(void) {}
void NitroPort_SetArm7Handler(int tag, NitroPortArm7Handler handler) {
    (void)tag; (void)handler;
}
void NitroPort_Arm7Reply(int tag, u32 data, BOOL err) {
    (void)tag;
    if (err) { abort(); }
    s_reply = data;
    ++s_replies;
}
int NitroPort_Unimplemented(const char *what) { (void)what; return 0; }
void NitroPort_Log(const char *fmt, ...) { (void)fmt; }
void NitroPort_ResetPmState(void) {}
void NitroPort_ResetTouchState(void) {}
void NitroPort_ResetSoundState(void) {}
void NitroPort_HandleCard(int tag, u32 data, BOOL err) { (void)tag; (void)data; (void)err; }
void NitroPort_HandlePm(int tag, u32 data, BOOL err) { (void)tag; (void)data; (void)err; }
void NitroPort_HandleTp(int tag, u32 data, BOOL err) { (void)tag; (void)data; (void)err; }
void NitroPort_HandleSound(int tag, u32 data, BOOL err) { (void)tag; (void)data; (void)err; }

/* kj_port_platinum.c stubs (not the code under test). */
void sinjoh_start(const char *sd_root) { (void)sd_root; }
bool sinjoh_draw_lower_screen(const kj_frame_input *in, int engine) {
    (void)in; (void)engine; return false;
}
void __real_ErrorHandling_AssertFail(void) { abort(); }

/* port_card.c:637: the path the engine installed before kj_game_main. */
const char *PortCard_SavePath(void) {
    return s_save_path[0] ? s_save_path : NULL;
}

/* Minimal shims for date helpers system_data.c calls; SystemData_Init itself
 * and OS_GetOwnerRtcOffset are the real code under test. */
void MIi_CpuClearFast(u32 data, void *destp, u32 size) { memset(destp, (int)data, size); }
void *SaveData_SaveTable(SaveData *saveData, int saveTableID) {
    (void)saveTableID;
    return saveData;
}
void GetCurrentDateTime(RTCDate *date, RTCTime *time) {
    memset(date, 0, sizeof(*date));
    memset(time, 0, sizeof(*time));
}
s32 RTC_ConvertDateToDay(const RTCDate *date) { (void)date; return 0; }
s64 RTC_ConvertDateTimeToSecond(const RTCDate *date, const RTCTime *time) {
    (void)date; (void)time; return 0;
}

void MI_CpuCopy8(const void *src, void *dest, u32 size) { memcpy(dest, src, size); }
void MIi_CpuCopy16(const void *src, void *dest, u32 size) { memcpy(dest, src, size); }

static void put_le32(u8 *p, u32 v) {
    p[0] = (u8)(v & 0xffu);
    p[1] = (u8)(v >> 8);
    p[2] = (u8)(v >> 16);
    p[3] = (u8)(v >> 24);
}

static void put_le16(u8 *p, u16 v) {
    p[0] = (u8)(v & 0xffu);
    p[1] = (u8)(v >> 8);
}

static u16 group_crc16(const u8 *group, u32 size) {
    MATHCRC16Table table;
    MATHCRC16Context context;
    MATH_CRC16CCITTInitTable(&table);
    MATH_CRC16CCITTInit(&context);
    MATH_CRC16CCITTUpdate(&table, &context, group, size);
    return MATH_CRC16CCITTGetHash(&context);
}

/* Build one 128 KiB sector group from the real SystemData written by the real
 * SystemData_Init, with a real SaveBlockFooter at footer_pos. */
static void make_group(u8 *group, s64 rtc_offset, u32 save_counter,
                       u32 footer_pos, bool corrupt_crc) {
    SystemData system;
    u8 *footer;
    u32 block_size = footer_pos + (u32)sizeof(SaveBlockFooter);

    memset(group, 0xff, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX);
    memset(&system, 0, sizeof(system));
    s_nvram->ncd.option.rtcOffset = rtc_offset;
    SystemData_Init(&system);
    memcpy(group, &system, sizeof(system));

    footer = group + footer_pos;
    put_le32(footer + offsetof(SaveBlockFooter, saveCounter), save_counter);
    put_le32(footer + offsetof(SaveBlockFooter, blockCounter), save_counter);
    put_le32(footer + offsetof(SaveBlockFooter, size), block_size);
    put_le32(footer + offsetof(SaveBlockFooter, signature), SECTOR_SIGNATURE);
    footer[offsetof(SaveBlockFooter, saveBlockID)] = SAVE_BLOCK_ID_NORMAL;
    put_le16(footer + offsetof(SaveBlockFooter, checksum), group_crc16(group, footer_pos));
    if (corrupt_crc) {
        put_le16(footer + offsetof(SaveBlockFooter, checksum),
                 (u16)(group_crc16(group, footer_pos) ^ 0x1234u));
    }
}

#define SAVE_CHIP_BYTES (2u * BACKUP_SECTOR_START * SAVE_SECTOR_SIZE)
#define BACKUP_GROUP_OFFSET (BACKUP_SECTOR_START * SAVE_SECTOR_SIZE)

static void write_save_image(const char *path, s64 primary_offset, u32 primary_counter,
                             s64 backup_offset, u32 backup_counter,
                             u32 primary_footer, u32 backup_footer,
                             bool corrupt_primary) {
    u8 *group = malloc(SAVE_SECTOR_SIZE * SAVE_PAGE_MAX);
    FILE *f = fopen(path, "wb");
    if (group == NULL || f == NULL) { abort(); }

    make_group(group, primary_offset, primary_counter, primary_footer, corrupt_primary);
    if (fwrite(group, 1, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX, f) != SAVE_SECTOR_SIZE * SAVE_PAGE_MAX) {
        abort();
    }
    fseek(f, BACKUP_GROUP_OFFSET, SEEK_SET);
    make_group(group, backup_offset, backup_counter, backup_footer, false);
    if (fwrite(group, 1, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX, f) != SAVE_SECTOR_SIZE * SAVE_PAGE_MAX) {
        abort();
    }
    fseek(f, (long)SAVE_CHIP_BYTES - 1, SEEK_SET);
    if (fputc(0xff, f) == EOF || fclose(f) != 0) { abort(); }
    free(group);
}

static void corrupt_both_footers(const char *path, u32 primary_footer, u32 backup_footer) {
    u8 *group = malloc(SAVE_SECTOR_SIZE * SAVE_PAGE_MAX);
    FILE *f = fopen(path, "r+b");
    if (group == NULL || f == NULL) { abort(); }
    for (long base = 0; base < 2; ++base) {
        long off = base == 0 ? 0 : (long)BACKUP_GROUP_OFFSET;
        fseek(f, off, SEEK_SET);
        if (fread(group, 1, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX, f) != SAVE_SECTOR_SIZE * SAVE_PAGE_MAX) {
            abort();
        }
        put_le32(group + primary_footer + offsetof(SaveBlockFooter, signature), 0u);
        put_le32(group + backup_footer + offsetof(SaveBlockFooter, signature), 0u);
        fseek(f, off, SEEK_SET);
        if (fwrite(group, 1, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX, f) != SAVE_SECTOR_SIZE * SAVE_PAGE_MAX) {
            abort();
        }
    }
    fclose(f);
    free(group);
}

static unsigned int bcd2(u8 byte) {
    return (unsigned int)(byte >> 4) * 10u + (unsigned int)(byte & 0xFu);
}

static void send(const char *label, u32 command) {
    RTCRawData *raw = (RTCRawData *)s_work->real_time_clock;
    const int before = s_replies;
    memset(raw, 0, sizeof(*raw));
    NitroPort_HandleRtc(PXI_FIFO_TAG_RTC, command << RTC_PXI_COMMAND_SHIFT, FALSE);
    if (s_replies != before + 1 || (s_reply & 0xffu) != RTC_PXI_RESULT_SUCCESS) {
        fprintf(stderr, "FAIL %s: replies=%d status=%u\n", label, s_replies - before,
                (unsigned)(s_reply & 0xffu));
        exit(2);
    }
    printf("RTC %s %u %u %u %u %u %u %u\n", label,
           bcd2(raw->t.date.year), bcd2(raw->t.date.month), bcd2(raw->t.date.day),
           bcd2(raw->t.time.hour), bcd2(raw->t.time.minute), bcd2(raw->t.time.second),
           (unsigned)raw->t.date.week);
}

int main(int argc, char **argv) {
    int64_t expected_offset;
    const char *mode;
    const char *case_name;
    void *page;
    long long boot, pos, neg;

    if (argc != 6) {
        fprintf(stderr, "usage: %s boot pos neg folder case\n", argv[0]);
        return 2;
    }
    boot = atoll(argv[1]);
    pos = atoll(argv[2]);
    neg = atoll(argv[3]);
    mode = argv[4];
    case_name = argv[5];

    s_work = (OSSystemWork *)((uintptr_t)((u32)NitroPort_MainMem + 0x007ffc00u));
    page = mmap((void *)((uintptr_t)s_work & ~(uintptr_t)0xfffu), 0x3000u,
                PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
    if (page == MAP_FAILED) { perror("mmap low NVRAM"); return 2; }
    s_nvram = (NVRAMConfig *)s_work->nvramUserInfo;
    memset(s_work, 0, sizeof(*s_work));
    snprintf(s_save_path, sizeof(s_save_path), "%s/platinum.sav", mode);

    if (strcmp(case_name, "primary") == 0) {
        write_save_image(s_save_path, (s64)pos, 10, (s64)neg, 9, 0x8000u, 0x9000u, false);
        expected_offset = (s64)pos;
    } else if (strcmp(case_name, "backup") == 0) {
        write_save_image(s_save_path, (s64)pos, 10, (s64)neg, 11, 0x8000u, 0x9000u, false);
        expected_offset = (s64)neg;
    } else if (strcmp(case_name, "corrupt-primary") == 0) {
        write_save_image(s_save_path, (s64)pos, 12, (s64)neg, 9, 0x8000u, 0x9000u, true);
        expected_offset = (s64)neg;
    } else {
        write_save_image(s_save_path, (s64)pos, 10, (s64)neg, 9, 0x8000u, 0x9000u, true);
        corrupt_both_footers(s_save_path, 0x8000u, 0x9000u);
        expected_offset = 0;
    }

    s_wall = (time_t)boot;
    s_monotonic_ns = 0;
    s_nvram->ncd.option.rtcOffset = 0;

    NitroPort_InitArm7Services();
    {
        int64_t probe = 0;
        (void)probe_rtc_offset(&probe);
        s_hook_calls = kj_port.save_rtc_offset != NULL ? 1 : 0;
    }
    printf("HOOK_PRESENT %d PROBE_OFFSET %lld\n", s_hook_calls, (long long)s_last_offset);
    printf("HONORED %d\n", s_last_offset_ok);
    send("T0", RTC_PXI_COMMAND_READ_DATETIME);

    s_monotonic_ns += (uint64_t)ELAPSED0 * 1000000000ULL;
    send("T1", RTC_PXI_COMMAND_READ_DATETIME);

    /* Host wall clock shift must not jump the game's RTC. */
    s_wall += (time_t)WALL_SHIFT;
    send("T2", RTC_PXI_COMMAND_READ_DATETIME);

    s_monotonic_ns += (uint64_t)ELAPSED1 * 1000000000ULL;
    send("T3", RTC_PXI_COMMAND_READ_DATETIME);
    printf("EXPECT_OFFSET %lld\n", (long long)expected_offset);
    return 0;
}

bool probe_rtc_offset(int64_t *out_seconds) {
    if (kj_port.save_rtc_offset != NULL && kj_port.save_rtc_offset(out_seconds)) {
        s_last_offset_ok = 1;
        s_last_offset = *out_seconds;
        return true;
    }
    s_last_offset_ok = 0;
    s_last_offset = 0;
    return false;
}
"""


def extract_function(text: str, signature: str) -> str:
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise RuntimeError("unbalanced braces in " + signature)


def sdk_flags() -> list[str]:
    sdk = ROOT / "build/NitroSDK"
    return [
        "-DSDK_ARM9", "-DSDK_TS", "-DSDK_4M", "-DSDK_CODE_ARM",
        "-DSDK_FINALROM", "-DSDK_PORT_3DS",
        "-I" + str(sdk / "include"),
        "-I" + str(sdk / "libraries/os/include"),
        "-I" + str(sdk / "libraries/mi/include"),
        "-I" + str(sdk / "libraries/rtc/include"),
        "-I" + str(sdk / "libraries/pxi/include"),
        "-I" + str(ROOT / "engine/src"),
        "-I" + str(ROOT / "src"),
        "-I" + str(ROOT / "engine/src/runtime"),
        "-I" + str(ROOT / "engine/src/compat/nitro/include"),
        "-I" + str(ROOT / "engine/src/compat/nitro/src"),
        "-I" + str(ROOT / "build/upstream/include"),
    ]


def write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def command(*args: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run([str(a) for a in args], cwd=ROOT, text=True, capture_output=True)
    if result.returncode != 0:
        print("FAIL command:", " ".join(str(a) for a in args), flush=True)
        print(result.stdout, end="", flush=True)
        print(result.stderr, end="", flush=True)
    return result


def build(tmp: pathlib.Path, baseline: bool) -> pathlib.Path:
    sdk = ROOT / "build/NitroSDK"
    # The SDK's own generated fx_const.h, required by nitro/gx/g2_oam.h.
    gen_fx = sdk / "gen/nitro/fx/gen_fx_const.py"
    fx_csv = sdk / "gen/nitro/fx/fx_const.csv"
    (tmp / "nitro/fx").mkdir(parents=True, exist_ok=True)
    if command("python3", gen_fx, fx_csv, tmp / "nitro/fx/fx_const.h").returncode != 0:
        raise SystemExit(1)

    owner = (sdk / "libraries/os/src/os_ownerInfo.c").read_text(encoding="utf-8")
    owner_extracted = "\n\n".join([
        extract_function(owner, "void OS_GetMacAddress (u8 * macAddress)"),
        extract_function(owner, "void OS_GetOwnerInfo (OSOwnerInfo * info)"),
        extract_function(owner, "s64 OS_GetOwnerRtcOffset (void)"),
    ])
    write(tmp / "generated/time_of_day.h",
          "#ifndef SINJOH_TEST_TIME_OF_DAY_H\n#define SINJOH_TEST_TIME_OF_DAY_H\n"
          "enum TimeOfDay { TIME_OF_DAY_MORNING = 0, TIME_OF_DAY_DAY, "
          "TIME_OF_DAY_EVENING, TIME_OF_DAY_NIGHT };\n#endif\n")

    write(tmp / "main.c", ("#define BASELINE\n" if baseline else "") + HARNESS)
    write(tmp / "owner.c", "#include <nitro.h>\n#include <nitro/os/common/ownerInfo.h>\n"
          "#include <nitro/os/common/systemWork.h>\n" + owner_extracted + "\n")

    port_c = tmp / "kj_port_platinum_baseline.c"
    if baseline:
        if shutil.which("jj"):
            res = command("jj", "file", "show", "--no-pager", "--color=never", "-r", "@-",
                          "src/game/kj_port_platinum.c")
            if res.returncode != 0:
                raise SystemExit("FAIL baseline: cannot read src/game/kj_port_platinum.c from @-")
            port_c.write_text(res.stdout, encoding="utf-8")
        else:
            res = command("git", "show", "HEAD:src/game/kj_port_platinum.c")
            if res.returncode != 0:
                raise SystemExit("FAIL baseline: cannot read src/game/kj_port_platinum.c from HEAD")
            port_c.write_text(res.stdout, encoding="utf-8")
    else:
        port_c = ROOT / "src/game/kj_port_platinum.c"

    exe = tmp / ("rtc_" + ("base" if baseline else "fix"))
    cc = shutil.which("gcc") or "cc"
    args = [
        cc, "-std=gnu99", "-fgnu89-inline", "-fno-strict-aliasing", "-fno-short-enums",
        "-fno-pie", "-O2", "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
        "-Wno-pointer-to-int-cast", "-Wno-int-to-pointer-cast", "-Wno-unknown-pragmas", "-Wno-parentheses",
        "-Wl,--wrap=time,--wrap=localtime",
        "-Wl,--section-start=.sinjoh_lowmem=0x20000",
        "-DELAPSED0=" + str(ELAPSED0), "-DELAPSED1=" + str(ELAPSED1),
        "-DWALL_SHIFT=" + str(WALL_SHIFT),
        "-I" + str(tmp),
        *sdk_flags(),
        str(tmp / "main.c"),
        str(tmp / "owner.c"),
        str(ROOT / "build/upstream/src/system_data.c"),
        str(sdk / "libraries/math/src/crc.c"),
        str(ROOT / "engine/src/compat/nitro/src/port_arm7.c"),
        str(ROOT / "engine/src/compat/nitro/src/port_rtc.c"),
        str(port_c),
    ]
    if not baseline:
        args.append(str(ROOT / "src/game/kj_save_rtc_platinum.c"))
    args += ["-o", str(exe)]
    if command(*args).returncode != 0:
        raise SystemExit(1)
    return exe


def fields_at(epoch: int):
    dt = datetime.fromtimestamp(epoch, timezone.utc)
    return (dt.year % 100, dt.month, dt.day, dt.hour, dt.minute, dt.second,
            (dt.weekday() + 1) % 7)


def run_case(exe: pathlib.Path, tmp: pathlib.Path, mode: str):
    folder = tmp / mode
    folder.mkdir(exist_ok=True)
    res = command(exe, str(BOOT), str(POSITIVE_OFFSET), str(NEGATIVE_OFFSET), str(folder), mode)
    if res.returncode != 0:
        raise SystemExit(1)
    samples = {}
    hook_calls = honored = last_offset = expect_offset = None
    for line in res.stdout.splitlines():
        parts = line.split()
        if parts[0] == "HOOK_PRESENT":
            hook_calls, last_offset = int(parts[1]), int(parts[3])
        elif parts[0] == "HONORED":
            honored = int(parts[1])
        elif parts[0] == "EXPECT_OFFSET":
            expect_offset = int(parts[1])
        elif parts[0] == "RTC":
            samples[parts[1]] = tuple(int(x) for x in parts[2:])
    return hook_calls, honored, last_offset, expect_offset, samples


def check(label: str, exe: pathlib.Path, tmp: pathlib.Path, mode: str,
          expect_honored: int, expect_offset: int, baseline: bool):
    hook_calls, honored, last_offset, saved_offset, samples = run_case(exe, tmp, mode)
    epoch = BOOT + saved_offset
    want = {
        "T0": fields_at(epoch),
        "T1": fields_at(epoch + ELAPSED0),
        "T2": fields_at(epoch + ELAPSED0),
        "T3": fields_at(epoch + ELAPSED0 + ELAPSED1),
    }
    if baseline:
        print(f"REPRO (pre-fix) {label}: hook_present={hook_calls} honored={honored} "
              f"probe_offset={last_offset} T0={samples.get('T0')} want={want['T0']} "
              f"saved_offset={expect_offset}", flush=True)
        return honored == 0 and samples.get("T0") == fields_at(BOOT)
    ok = (hook_calls == 1 and honored == expect_honored and
          (last_offset == -expect_offset if expect_honored else last_offset == 0) and
          all(samples.get(k) == v for k, v in want.items()))
    print(f"{'PASS' if ok else 'FAIL'} {label}: hook={hook_calls} honored={honored} "
          f"offset={last_offset} saved_offset={saved_offset} "
          f"probe_offset={last_offset} T0={samples.get('T0')} T2={samples.get('T2')} T3={samples.get('T3')}",
          flush=True)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true",
                        help="run the same harness against @- to reproduce the jump")
    args = parser.parse_args()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sinjoh-rtc-", dir=str(SCRATCH)) as t:
        tmp = pathlib.Path(t)
        exe = build(tmp, args.baseline)
        cases = [("primary", 1, POSITIVE_OFFSET),
                 ("backup", 1, NEGATIVE_OFFSET),
                 ("corrupt-primary", 1, NEGATIVE_OFFSET),
                 ("no-valid-save", 0, 0)]
        if args.baseline:
            ok = all(check(name, exe, tmp, name, h, o, True) for name, h, o in cases)
            print("REPRO (pre-fix): the engine freezes at the wall clock and ignores "
                  "the save's rtcOffset; FAILED as expected" if ok else
                  "FAIL baseline reproduction did not show the expected shape", flush=True)
            return 0 if ok else 1
        failures = [name for name, h, o in cases if not check(name, exe, tmp, name, h, o, False)]
        if failures:
            for name in failures:
                print("FAIL", name, flush=True)
            return 1
        print("PASS sinjoh save_rtc_offset: real Platinum SystemData.rtcOffset drives "
              "the engine RTC epoch, newest valid sector wins, wall shifts do not jump",
              flush=True)
        return 0


if __name__ == "__main__":
    sys.exit(main())
