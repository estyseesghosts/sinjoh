/*
 * kj_save_rtc_platinum.h: Platinum's saved RTC offset, for kj_port.save_rtc_offset.
 */
#ifndef SINJOH_GAME_KJ_SAVE_RTC_PLATINUM_H
#define SINJOH_GAME_KJ_SAVE_RTC_PLATINUM_H

#include <stdbool.h>
#include <stdint.h>

/* Decodes SystemData.rtcOffset from the newest valid Platinum save block and
 * writes (host wall clock - game clock) in seconds to *out_seconds. Returns
 * false when the save path is unset or no valid save block is found. */
bool kj_save_rtc_platinum(int64_t *out_seconds);

#endif
