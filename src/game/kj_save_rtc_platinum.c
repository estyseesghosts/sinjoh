/*
 * kj_save_rtc_platinum.c: read the "clock was changed" offset from Platinum's
 * save, for the engine's kj_port.save_rtc_offset hook.
 *
 * The game saves SystemData.rtcOffset = OS_GetOwnerRtcOffset() (Platinum
 * src/system_data.c:33). The SDK reads it from NVRAMConfig.ncd.option.rtcOffset
 * (NitroSDK libraries/os/src/os_ownerInfo.c:35-44, signed 64-bit seconds). The
 * firmware adds (new epoch - old epoch) on every clock change; the saved value
 * is the cumulative shift of the game's displayed RTC away from true time, so
 * displayed = true + rtcOffset and (wall - game) = -rtcOffset.
 *
 * The 512 KiB chip is two 128 KiB sector groups: PRIMARY at 0 and BACKUP at
 * 0x40000 (Platinum include/constants/savedata/savedata.h:41-42). Each group
 * holds one NORMAL block starting at offset 0, whose first 38 save-table
 * entries begin with SAVE_TABLE_ENTRY_SYSTEM (src/savedata/save_table.c:49),
 * so SystemData starts at byte 0 and its first field is s64 rtcOffset
 * (include/system_data.h:18-19). The block ends in a SaveBlockFooter
 * (include/savedata.h:8-15) validated by the SDK's CRC-16 CCITT, exactly as
 * SaveBlockFooter_Validate does (src/savedata.c:336-359).
 */
#include "kj_save_rtc_platinum.h"

#include <nitro.h>
#include <nitro/math/crc.h>

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* port_card.c:637, declared in engine/src/compat/nitro/src/port_save_backup.h.
 * Valid from NitroPort_SetSavePath until the path is changed again. */
extern const char *PortCard_SavePath(void);

#define SAVE_SECTOR_SIZE 0x1000u
#define SAVE_PAGE_MAX 32u
#define GROUP_BYTES (SAVE_SECTOR_SIZE * SAVE_PAGE_MAX)
#define BACKUP_GROUP_OFFSET (64u * SAVE_SECTOR_SIZE)
#define SECTOR_SIGNATURE 0x20060623u
#define SAVE_BLOCK_ID_NORMAL 0u

/* Mirror of Platinum's SaveBlockFooter (include/savedata.h:8-15), un-packed. */
typedef struct save_block_footer {
    uint32_t save_counter;
    uint32_t block_counter;
    uint32_t size;
    uint32_t signature;
    uint8_t save_block_id;
    uint16_t checksum;
} save_block_footer;

typedef struct save_rtc_candidate {
    bool valid;
    uint32_t save_counter;
    uint32_t block_counter;
    int64_t rtc_offset;
} save_rtc_candidate;

static uint16_t read_le16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | (uint16_t)p[1] << 8);
}

static uint32_t read_le32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 |
           (uint32_t)p[3] << 24;
}

static int64_t read_le64(const uint8_t *p) {
    const uint64_t bits = (uint64_t)read_le32(p) | (uint64_t)read_le32(p + 4) << 32;

    if (bits <= (uint64_t)INT64_MAX) {
        return (int64_t)bits;
    }
    return -(int64_t)(~bits) - 1;
}

/* The same CRC-16 CCITT the game's CalcCRC16Checksum calls
 * (build/upstream/src/math_util.c:321-324). */
static uint16_t footer_crc16(const uint8_t *data, uint32_t size) {
    MATHCRC16Table table;
    MATHCRC16Context context;

    MATH_CRC16CCITTInitTable(&table);
    MATH_CRC16CCITTInit(&context);
    MATH_CRC16CCITTUpdate(&table, &context, data, size);
    return MATH_CRC16CCITTGetHash(&context);
}

/* Platinum's SaveCheckInfo_CompareCounters (src/savedata.c:384-397) treats a
 * wrapped 0xffffffff -> 0 advance as greater. */
static bool counter_greater(uint32_t a, uint32_t b) {
    if (a == 0xffffffffu && b == 0u) {
        return false;
    }
    if (a == 0u && b == 0xffffffffu) {
        return true;
    }
    return a > b;
}

static bool footer_at_valid(const uint8_t *group, uint32_t pos) {
    const uint8_t *footer = group + pos;
    const uint32_t size = read_le32(footer + offsetof(save_block_footer, size));

    if (read_le32(footer + offsetof(save_block_footer, signature)) != SECTOR_SIGNATURE ||
        footer[offsetof(save_block_footer, save_block_id)] != SAVE_BLOCK_ID_NORMAL) {
        return false;
    }
    if (size != pos + (uint32_t)sizeof(save_block_footer)) {
        return false;
    }
    /* SystemData.rtcOffset must lie before the footer. */
    if (pos < sizeof(int64_t)) {
        return false;
    }
    return footer_crc16(group, pos) ==
           read_le16(footer + offsetof(save_block_footer, checksum));
}

static bool read_group(FILE *file, long base, uint8_t *group,
                       save_rtc_candidate *out) {
    uint32_t pos;

    memset(out, 0, sizeof(*out));
    if (fseek(file, base, SEEK_SET) != 0 ||
        fread(group, 1, GROUP_BYTES, file) != GROUP_BYTES) {
        return false;
    }

    /* SavePageInfo_Init rounds every entry to 4 bytes and the footer is
     * 20 bytes, so the NORMAL footer sits at a 4-byte-aligned position. */
    for (pos = 0; pos <= GROUP_BYTES - sizeof(save_block_footer); pos += 4u) {
        const uint8_t *footer = group + pos;
        if (read_le32(footer + offsetof(save_block_footer, signature)) != SECTOR_SIGNATURE) {
            continue;
        }
        if (!footer_at_valid(group, pos)) {
            continue;
        }
        out->valid = true;
        out->save_counter = read_le32(footer + offsetof(save_block_footer, save_counter));
        out->block_counter = read_le32(footer + offsetof(save_block_footer, block_counter));
        out->rtc_offset = read_le64(group);
        return true;
    }
    return false;
}

bool kj_save_rtc_platinum(int64_t *out_seconds) {
    const char *path;
    FILE *file;
    uint8_t *group;
    save_rtc_candidate primary;
    save_rtc_candidate backup;
    const save_rtc_candidate *chosen;
    bool primary_ok;
    bool backup_ok;

    if (out_seconds == NULL) {
        return false;
    }
    path = PortCard_SavePath();
    if (path == NULL || *path == '\0') {
        return false;
    }
    file = fopen(path, "rb");
    if (file == NULL) {
        return false;
    }
    group = (uint8_t *)malloc(GROUP_BYTES);
    if (group == NULL) {
        fclose(file);
        return false;
    }

    /* A short or damaged group simply counts as invalid; the other group can
     * still supply the newest valid NORMAL block. */
    primary_ok = read_group(file, 0, group, &primary);
    backup_ok = read_group(file, BACKUP_GROUP_OFFSET, group, &backup);
    fclose(file);
    free(group);
    if (!primary_ok) {
        primary.valid = false;
    }
    if (!backup_ok) {
        backup.valid = false;
    }

    chosen = &primary;
    if (backup.valid) {
        if (!primary.valid ||
            counter_greater(backup.save_counter, primary.save_counter) ||
            (backup.save_counter == primary.save_counter &&
             counter_greater(backup.block_counter, primary.block_counter))) {
            chosen = &backup;
        }
    }
    if (!chosen->valid || chosen->rtc_offset == INT64_MIN) {
        return false;
    }

    *out_seconds = -chosen->rtc_offset;
    return true;
}
