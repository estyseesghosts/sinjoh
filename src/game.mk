# ---------------------------------------------------------------------------
# The game: pret/pokeplatinum compiled with GCC against the sinjoh NitroSDK
# and NitroSystem compatibility layers.
#
#   make -f src/game.mk TARGET=3ds lib       the game's object library
#   make -f src/game.mk TARGET=3ds program   the whole program (see the
#                                               root Makefile)
#
# The layout follows pokeplatinum-3ds's game Makefile (GPL-3.0), retargeted
# onto kohjoh's runtime: its renderer and 3ds_port app are not used, only the
# game-side build rules and header generation.
#
# All generated headers live under build/, and the game's data archives are
# never built: the game reads the player's own data pack.
# ---------------------------------------------------------------------------

.DEFAULT_GOAL := lib
comma := ,

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))..)

# A release build carries no profiling probes. The libraries' makefiles read
# the same switch from the environment.
PROFILE ?= 0
export PORT_EXTRA_CFLAGS := -DKJ_SAVE_PLATINUM
ifneq ($(PROFILE),1)
export PORT_EXTRA_CFLAGS += -DHGSS_PROFILE_OFF
endif
include $(ROOT)/engine/src/compat/common.mk

GAME := $(ROOT)/build/upstream
OUT  := $(ROOT)/build/game/$(TARGET)$(BUILD_SUFFIX)

# One build per output tree (#14): tools/build.sh runs make under an OS lock
# on $(OUT)/.build.lock. Refuse a 3DS build of this tree without that lock,
# since a concurrent build would mix objects from two header revisions.
ifeq ($(TARGET),3ds)
ifeq ($(filter $(abspath $(OUT)),$(SINJOH_LOCKED_TREES)),)
$(error $(OUT) is not locked; build with tools/build.sh (or tools/build.ps1))
endif
endif
LIB  := $(OUT)/libplatinum_game.a
NNS_PORT := $(ROOT)/engine/src/compat/nitrosystem
LIBNITRO := $(NITRO)/build/$(TARGET)$(BUILD_SUFFIX)/libnitro.a
LIBNNS   := $(NNS_PORT)/build/$(TARGET)$(BUILD_SUFFIX)/libnitrosystem.a
TOOLS    := $(ROOT)/tools/game

ifeq ($(wildcard $(GAME)/include/pch/global_pch.h),)
$(error Game decompilation not found at $(GAME). Run: python tools/game/bootstrap.py)
endif

# Every original pokeplatinum C file, unmodified apart from patches/pokeplatinum.
GAME_BLOCKED :=
GAME_ALL_SRCS := $(shell python3 $(TOOLS)/game_sources.py $(GAME))
GAME_SRCS := $(filter-out $(GAME_BLOCKED),$(GAME_ALL_SRCS))
GAME_OBJS := $(GAME_SRCS:%.c=$(OUT)/src/%.o)

# The game's own libraries linked into the same program (libcrypto, libgds,
# libspl). The online libraries are stubbed.
GAME_LIBS := crypto gds spl
GAME_LIB_SRCS := $(sort $(foreach l,$(GAME_LIBS),$(wildcard $(GAME)/lib/$(l)/src/*.c)))
GAME_OBJS += $(GAME_LIB_SRCS:$(GAME)/%.c=$(OUT)/%.o)

# The trainer AI script: data written with assembler macros.
TRAINER_AI_O := $(OUT)/src/battle/trainer_ai/script.o
GAME_OBJS += $(TRAINER_AI_O)

# Game headers define functions with plain `inline`. Metrowerks kept one
# copy; GCC exports one from every including file, so mark the duplicates
# weak after compiling, as kohjoh does for NitroSystem's headers.
GAME_HEADER_DEFS := $(OUT)/gen/game_header_defs.syms
CENSUS_OBJS := $(GAME_OBJS)

# --- generated headers -----------------------------------------------------

# The SDK's fx constants header is generated, not checked in, and the nested
# libnitro build does not create it on a clean tree: a fresh checkout, a
# `-Clean` build or a CI run all died in <nitro/gx/g2_oam.h> until this rule
# existed. Generate it from the CSV the SDK decomp ships, the same way the
# SDK's own meson rule does.
FX_CONST_CSV := $(SDK)/gen/nitro/fx/fx_const.csv
FX_CONST_GEN := $(SDK)/gen/nitro/fx/gen_fx_const.py
FX_CONST_H := $(SDK)/include/nitro/fx/fx_const.h

$(FX_CONST_H): $(FX_CONST_CSV) $(FX_CONST_GEN)
	@echo "  GEN nitro/fx/fx_const.h"
	@python3 $(FX_CONST_GEN) $< $@

CONSTANTS_DIR := $(ROOT)/build/game-constants
CONSTANTS_STAMP := $(CONSTANTS_DIR)/.game-headers-ready
GAME_MANIFESTS := $(wildcard $(GAME)/generated/*.txt)

$(CONSTANTS_STAMP): $(GAME)/generated/meson.build $(GAME)/subprojects/metang.wrap $(GAME_MANIFESTS) $(TOOLS)/prepare_game_constants.py
	@python3 $(TOOLS)/prepare_game_constants.py --upstream $(GAME) --output $(CONSTANTS_DIR)
	@touch $@

RESOURCE_DIR := $(ROOT)/build/game-resource-headers
RESOURCE_HEADER := $(RESOURCE_DIR)/res/pokemon/regional_pokedex_size.h
RESOURCE_MANIFEST := $(GAME)/res/pokemon/sinnoh_pokedex.json

$(RESOURCE_HEADER): $(RESOURCE_MANIFEST) $(TOOLS)/prepare_game_resource_headers.py
	@python3 $(TOOLS)/prepare_game_resource_headers.py --source="$<" --output="$@"

TEXT_BANK_JSON := $(wildcard $(GAME)/res/text/*.json)
TEXT_BANK_STAMP := $(RESOURCE_DIR)/.text-bank-ids-ready

$(TEXT_BANK_STAMP): $(TEXT_BANK_JSON) $(TOOLS)/prepare_game_text_bank_headers.py
	@python3 $(TOOLS)/prepare_game_text_bank_headers.py --upstream="$(GAME)" --output="$(RESOURCE_DIR)"
	@touch $@

MOVE_TEXT_DATA := $(wildcard $(GAME)/res/moves/*/data.json)
MOVE_TEXT_STAMP := $(RESOURCE_DIR)/.move-text-ids-ready

$(MOVE_TEXT_STAMP): $(GAME)/generated/moves.txt $(MOVE_TEXT_DATA) $(TOOLS)/prepare_game_move_text_headers.py
	@python3 $(TOOLS)/prepare_game_move_text_headers.py --upstream="$(GAME)" --output="$(RESOURCE_DIR)"
	@touch $@

SPECIES_TEXT_DATA := $(wildcard $(GAME)/res/pokemon/*/data.json)
SPECIES_TEXT_STAMP := $(RESOURCE_DIR)/.species-text-ids-ready

$(SPECIES_TEXT_STAMP): $(GAME)/generated/species.txt $(SPECIES_TEXT_DATA) $(TOOLS)/prepare_game_species_text_headers.py
	@python3 $(TOOLS)/prepare_game_species_text_headers.py --upstream="$(GAME)" --output="$(RESOURCE_DIR)"
	@touch $@

SOUND_MANIFEST := $(GAME)/res/sound/pl_sound_data.json
SOUND_HEADER := $(RESOURCE_DIR)/res/sound/pl_sound_data.naix

$(SOUND_HEADER): $(SOUND_MANIFEST) $(TOOLS)/prepare_game_sound_naix.py
	@python3 $(TOOLS)/prepare_game_sound_naix.py --upstream="$(GAME)" --output="$(RESOURCE_DIR)"

ARCHIVE_ORDERS := $(shell find $(GAME)/res -type f \( -name '*.order' -o -name meson.build \))
ARCHIVE_STAMP := $(RESOURCE_DIR)/.archive-naix-ready

$(ARCHIVE_STAMP): $(ARCHIVE_ORDERS) $(TOOLS)/prepare_game_graphics_naix.py
	@python3 $(TOOLS)/prepare_game_graphics_naix.py --upstream="$(GAME)" --output="$(RESOURCE_DIR)"
	@touch $@

ORDERGEN_STAMP := $(RESOURCE_DIR)/.ordergen-naix-ready

$(ORDERGEN_STAMP): $(wildcard $(GAME)/tools/ordergen/*.py) $(GAME)/generated/trainer_classes.txt \
                   $(GAME)/generated/species.txt $(TOOLS)/prepare_game_ordergen_naix.py \
                   $(TOOLS)/prepare_game_graphics_naix.py
	@python3 $(TOOLS)/prepare_game_ordergen_naix.py --upstream="$(GAME)" --output="$(RESOURCE_DIR)"
	@touch $@

DATAPROC_DIR := $(ROOT)/build/game-tools
DATAPROC_STAMP := $(RESOURCE_DIR)/.dataproc-ready
DATAPROC_INPUTS := $(shell find $(GAME)/tools/dataproc $(GAME)/tools/enumproc \
        $(GAME)/tools/nitroarc/lib -type f) \
    $(shell find $(GAME)/res/pokemon $(GAME)/res/items $(GAME)/res/trainers \
        $(GAME)/res/graphics/sprite_templates -name '*.json') \
    $(GAME)/res/fonts/arrow_cursor.png $(GAME)/res/graphics/battle/healthbox/healthbox_parts.png

$(DATAPROC_STAMP): $(DATAPROC_INPUTS) $(CONSTANTS_STAMP) $(ARCHIVE_STAMP) $(ORDERGEN_STAMP) \
                   $(TOOLS)/prepare_game_dataproc.py $(TOOLS)/png_embed.py
	@python3 $(TOOLS)/prepare_game_dataproc.py --upstream "$(GAME)" --constants "$(CONSTANTS_DIR)" \
	    --resources "$(RESOURCE_DIR)" --work "$(DATAPROC_DIR)"
	@touch $@

NETWORK_DIR := $(ROOT)/build/game-network-sdks
NETWORK_STAMP := $(NETWORK_DIR)/.headers-ready
NETWORK_WRAPS := $(GAME)/subprojects/NitroDWC.wrap $(GAME)/subprojects/NitroWiFi.wrap \
                 $(GAME)/subprojects/libvct.wrap

$(NETWORK_STAMP): $(NETWORK_WRAPS) $(TOOLS)/prepare_game_network_headers.py
	@python3 $(TOOLS)/prepare_game_network_headers.py --upstream="$(GAME)" --output="$(NETWORK_DIR)"
	@touch $@

GCC14_ERRORS := -Werror=implicit-function-declaration \
                -Wno-error=implicit-int -Wno-error=int-conversion \
                -Wno-error=incompatible-pointer-types

GENERATED_HEADER_DIRS := $(addprefix -I$(RESOURCE_DIR)/,$(sort $(patsubst $(GAME)/%/,%,$(dir \
    $(shell grep -rlE "\.(naix|h)'" --include=meson.build $(GAME)/res)))))

# Which hot functions share instruction cache sets (engine/tools/layout/hot_order.py).
ifeq ($(PROFILE),1)
# The instrumented build inlines these two release-only sections. Check
# the exact order passed to ld against the profiled map after linking.
HOT_ORDER := $(OUT)/hot_order_profile.ld
$(HOT_ORDER): $(TOOLS)/hot_order.ld $(firstword $(MAKEFILE_LIST))
	@mkdir -p $(dir $@)
	@sed -e '/^  [*](\.text\.box_visibility)$$/d' -e '/^  [*](\.text\.sound_lock_as\.isra\.0)$$/d' $< > $@
else
HOT_ORDER := $(TOOLS)/hot_order.ld
endif
OVERLAY_IDS   := $(ROOT)/build/game-link/overlay_ids.ld
OVERLAY_IDS_H := $(ROOT)/build/game-link/overlay_ids.h

$(OVERLAY_IDS) $(OVERLAY_IDS_H) &: $(GAME)/platinum.us/main.lsf $(TOOLS)/prepare_game_overlay_ids.py
	@python3 $(TOOLS)/prepare_game_overlay_ids.py --lsf $< --output $(OVERLAY_IDS) --header $(OVERLAY_IDS_H)
	@touch $(OVERLAY_IDS) $(OVERLAY_IDS_H)

GAME_GENERATED := $(CONSTANTS_STAMP) $(RESOURCE_HEADER) $(TEXT_BANK_STAMP) $(MOVE_TEXT_STAMP) \
                  $(SPECIES_TEXT_STAMP) $(SOUND_HEADER) $(ARCHIVE_STAMP) $(ORDERGEN_STAMP) \
                  $(DATAPROC_STAMP) $(NETWORK_STAMP) $(OVERLAY_IDS_H)

# -fno-ipa-icf keeps functions with identical bodies distinct: -O2 folds them
# together and breaks function-pointer identity for IRQ, HBlank and SysTask
# callbacks. Apply it to every 3DS-compiled game and engine flag set.
NO_IPA_ICF := $(if $(filter 3ds,$(TARGET)),-fno-ipa-icf)

GAME_CFLAGS := $(PORT_CFLAGS) $(NO_IPA_ICF) $(SDK_INCLUDES) $(NNS_INCLUDES) \
               -I$(GAME)/include -I$(GAME)/asm -I$(GAME) -I$(CONSTANTS_DIR) \
               -I$(ROOT)/src/compat/platinum/include \
               -I$(RESOURCE_DIR) -I$(GAME)/lib/spl/include \
               -I$(NETWORK_DIR)/NitroDWC/include \
               -I$(NETWORK_DIR)/NitroDWC/include/gs \
               -I$(NETWORK_DIR)/NitroDWC/include/base \
               -I$(NETWORK_DIR)/NitroWiFi/include \
               -I$(GAME)/lib/gds/include \
               -I$(GAME)/lib/ppwlobby/include -I$(GAME)/lib/crypto/include \
               -I$(NETWORK_DIR)/libvct/include \
               -I$(CONSTANTS_DIR)/generated $(GENERATED_HEADER_DIRS) \
               -DPOKEPLATINUM_REVISION=1 -DPOKEPLATINUM_GENERATED_ENUM \
               -D_MSL_RESTRICT= -DPM_KEEP_ASSERTS \
               -DGAME_VERSION=VERSION_PLATINUM \
               -DGAME_LANGUAGE=LANGUAGE_ENGLISH \
               -D_NITRO -DLINK_PPWLOBBY \
               -include $(GAME)/include/pch/global_pch.h -include $(OVERLAY_IDS_H) \
               -ffunction-sections -fdata-sections \
               $(GCC14_ERRORS)

.PHONY: all lib clean libnitro libnitrosystem libs

ifeq ($(IS_HOST),yes)
all: $(LIB)
else
all: lib
endif

lib: $(LIB)

# One serial entry point for both libraries. A phony target is updated at
# most once per make run, so parallel object rules cannot start two
# recursive makes on the same tree (which raced on the ARM7 renamed objects
# when the two profiles first had separate, empty trees).
libs: $(FX_CONST_H)
	@$(MAKE) --no-print-directory -C $(NITRO) TARGET=$(TARGET) PROFILE=$(PROFILE) lib
	@$(MAKE) --no-print-directory -C $(NNS_PORT) TARGET=$(TARGET) PROFILE=$(PROFILE) lib

libnitro: $(FX_CONST_H)
	@$(MAKE) --no-print-directory -C $(NITRO) TARGET=$(TARGET) PROFILE=$(PROFILE) lib

libnitrosystem: $(FX_CONST_H)
	@$(MAKE) --no-print-directory -C $(NNS_PORT) TARGET=$(TARGET) PROFILE=$(PROFILE) lib

$(LIBNITRO): | libs
$(LIBNNS): | libs

$(NNS_INLINE_SYMS): | libs

$(OUT)/src/%.o: $(GAME)/src/%.c $(NNS_INLINE_SYMS) $(GAME_GENERATED) | libs
	@mkdir -p $(dir $@)
	@echo "  GAME CC $(notdir $<)"
	@MSYS2_ARG_CONV_EXCL="$(MSYS2_ARG_CONV_EXCL);-MQ" $(CC) $(GAME_CFLAGS) -MMD -MP -MQ"$@" -c $< -o $@
	@$(WEAKEN_NNS_INLINE)

$(OUT)/lib/%.o: $(GAME)/lib/%.c $(NNS_INLINE_SYMS) $(GAME_GENERATED) | libs
	@mkdir -p $(dir $@)
	@echo "  GAME CC lib/$*.c"
	@MSYS2_ARG_CONV_EXCL="$(MSYS2_ARG_CONV_EXCL);-MQ" $(CC) $(GAME_CFLAGS) -I$(dir $<) -MMD -MP -MQ"$@" -c $< -o $@
	@$(WEAKEN_NNS_INLINE)

$(TRAINER_AI_O): $(GAME)/src/battle/trainer_ai/script.s $(GAME_GENERATED)
	@mkdir -p $(dir $@)
	@echo "  GAME AS battle/trainer_ai/script.s"
	@MSYS2_ARG_CONV_EXCL="$(MSYS2_ARG_CONV_EXCL);-MQ" $(CC) $(filter -m%,$(PORT_CFLAGS)) $(if $(IS_HOST),-Wa$(comma)--noexecstack) -MMD -MP -MQ"$@" \
	    -I$(GAME)/include -I$(GAME)/asm -I$(CONSTANTS_DIR) -x assembler-with-cpp -c $< -o $@

WIFI_STUBS_C := $(OUT)/gen/wifi_stubs.c
WIFI_STUBS_O := $(OUT)/gen/wifi_stubs.o

$(WIFI_STUBS_C): $(GAME_HEADER_DEFS) $(TOOLS)/make_game_wifi_stubs.py
	@python3 $(TOOLS)/make_game_wifi_stubs.py --nm $(NM) --output $@ \
	    --headers $(NETWORK_DIR) $(GAME)/lib/ppwlobby $(SDK)/include/nitro \
	    --sources $(NETWORK_DIR)/NitroDWC $(NETWORK_DIR)/NitroWiFi $(GAME)/lib/ppwlobby -- $(GAME_OBJS)
	@touch $@

$(WIFI_STUBS_O): $(WIFI_STUBS_C)
	@MSYS2_ARG_CONV_EXCL="$(MSYS2_ARG_CONV_EXCL);-MQ" $(CC) $(PORT_CFLAGS) $(SDK_INCLUDES) -MMD -MP -MQ"$@" -c $< -o $@

OVERLAY_TABLE_C := $(OUT)/gen/overlay_table.c

$(GAME_HEADER_DEFS): $(CENSUS_OBJS) $(GAME)/platinum.us/main.lsf $(TOOLS)/game_overlays.py
	@mkdir -p $(dir $@)
	@# Objects already made weak by an earlier run no longer show up as
	@# duplicates, so keep the names found before.
	$(file >$(OUT)/census_objs.rsp,$(CENSUS_OBJS))@{ cat $@ 2>/dev/null; xargs -a $(OUT)/census_objs.rsp -n 100 $(NM) -g --defined-only | awk 'NF == 3 && $$2 ~ /^[TDBR]$$/ { print $$3 }' | sort | uniq -d; } | sort -u > $@.new
	@mv $@.new $@
	@if [ -s $@ ]; then for o in $(CENSUS_OBJS); do $(OBJCOPY) --weaken-symbols=$@ $$o; done; fi
	@echo "  $$(wc -l < $@) game header functions defined in several objects, made weak"
	@python3 $(TOOLS)/game_overlays.py --lsf $(GAME)/platinum.us/main.lsf --upstream $(GAME) \
	    --objdir $(OUT) --objcopy $(OBJCOPY) --output $(OVERLAY_TABLE_C)
	@touch $@

$(OVERLAY_TABLE_C): $(GAME_HEADER_DEFS)
	@test -f $@

GAME_OBJS_RSP := $(OUT)/game_objs.rsp
# devkitARM's tools are native Windows programs: response-file contents are
# not path-converted by MSYS, so spell them as C:/... there. cygpath -f maps
# the MSYS mount (/home/<user>, /c/...) back to the drive it lives on, which
# the old leading-/x/ sed could not do. On Linux/macOS (CI, or devkitPro under
# a normal shell) the paths are already native and cygpath does not exist;
# piping through it left an empty response file and the link failed with
# "undefined reference to `main'". Keep the .win name either way.
ifeq ($(shell command -v cygpath >/dev/null 2>&1 && echo yes),yes)
native_rsp = tr ' ' '\n' < $(1) | cygpath -w -m -f - | tr '\n' ' ' > $(1).win
else
native_rsp = tr ' ' '\n' < $(1) | tr '\n' ' ' > $(1).win
endif
write_game_objs_rsp = $(file >$(GAME_OBJS_RSP),$(GAME_OBJS) $(WIFI_STUBS_O))

$(LIB): $(GAME_HEADER_DEFS) $(WIFI_STUBS_O)
	@rm -f $@
	$(write_game_objs_rsp)
	@$(call native_rsp,$(GAME_OBJS_RSP))
	@$(AR) rcs $@ @$(GAME_OBJS_RSP).win
	@echo "built $@ ($(words $(GAME_SRCS)) of $(words $(GAME_ALL_SRCS)) game C files)"

# --- the program -----------------------------------------------------------
#
# The DS side (kohjoh's runtime and compat, 4-byte enums) and the 3DS side
# (libctru/citro3d, short enums) are compiled separately and meet only at
# engine/src/runtime/kj_bridge.h.

ENGINE_DS_SRCS := $(sort $(wildcard $(ROOT)/engine/src/runtime/*.c)) \
                  $(sort $(wildcard $(ROOT)/engine/src/compat/stubs/*.c)) \
                  $(sort $(wildcard $(ROOT)/src/game/*.c))
ENGINE_DS_OBJS := $(ENGINE_DS_SRCS:$(ROOT)/%.c=$(OUT)/ds/%.o)

ENGINE_CTR_DIRS := app cheats graphics audio storage diagnostics
ENGINE_CTR_SRCS := $(sort $(foreach d,$(ENGINE_CTR_DIRS),$(wildcard $(ROOT)/engine/src/$(d)/*.c)))
ENGINE_CTR_SRCS += $(sort $(foreach d,$(ENGINE_CTR_DIRS),$(wildcard $(ROOT)/engine/src/$(d)/*/*.c)))
ENGINE_CTR_SRCS += $(sort $(wildcard $(ROOT)/src/graphics/*/*.c))
ENGINE_CTR_OBJS := $(ENGINE_CTR_SRCS:$(ROOT)/%.c=$(OUT)/ctr/%.o)

SHADER_SRCS := $(sort $(wildcard $(ROOT)/engine/src/graphics/pica/shaders/*.v.pica))
SHADER_OBJS := $(foreach s,$(SHADER_SRCS),$(OUT)/shaders/$(notdir $(basename $(basename $(s))))_shbin.o)

# The wide art: the hand-drawn bands for the wider upper screen. The
# pictures are made into one blob at build time (the PNGs are decoded, cut
# and laid out here, not on the console) and embedded in the program.
WIDEART_DIR  := $(ROOT)/wideart
WIDEART_BIN  := $(ROOT)/build/wideart/wideart.bin
WIDEART_S    := $(OUT)/wideart/wideart_bin.s
WIDEART_O    := $(OUT)/wideart/wideart_bin.o
WIDEART_PNGS := $(wildcard $(WIDEART_DIR)/*.png)

DEVKITPRO ?= /opt/devkitpro
DEVKITARM ?= $(DEVKITPRO)/devkitARM
PICASSO := $(DEVKITPRO)/tools/bin/picasso
BIN2S   := $(DEVKITPRO)/tools/bin/bin2s
ARM_AS  := $(DEVKITARM)/bin/arm-none-eabi-as

ARM_FLAGS := -march=armv6k -mtune=mpcore -mfpu=vfp -mfloat-abi=hard -mtp=soft \
             -mword-relocations -D__3DS__

ENGINE_DS_CFLAGS := $(PORT_CFLAGS) $(NO_IPA_ICF) $(SDK_INCLUDES) -I$(ROOT)/engine/src -I$(ROOT)/src \
                    -I$(ROOT)/engine/src/runtime -I$(ROOT)/engine/src/compat/nitro/include \
                    -I$(ROOT)/engine/src/compat/pak/include
BUILD_ID_H := $(OUT)/gen/build_id.h
BUILD_SHA := $(shell git -C $(ROOT) rev-parse --short=12 HEAD 2>/dev/null || echo unknown)
BUILD_DIRTY := $(shell test -n "$$(git -C $(ROOT) status --porcelain 2>/dev/null)" && echo 1 || echo 0)
BUILD_ID_TAG := sinjoh-$(BUILD_SHA)$(if $(filter 1,$(BUILD_DIRTY)),-dirty,)$(if $(filter 1,$(PROFILE)),-dbg,)

$(BUILD_ID_H): FORCE
	@mkdir -p $(dir $@)
	@tmp="$@.new.$$$$"; \
	printf '/* Generated: the commit this program was built from. */\n#define HGSS_BUILD_ID "%s"\n#define HGSS_BUILD_SHA "%s"\n#define HGSS_BUILD_DIRTY %s\n' \
	    '$(BUILD_ID_TAG)' '$(BUILD_SHA)' '$(BUILD_DIRTY)' > "$$tmp"; \
	if cmp -s "$$tmp" $@; then rm -f "$$tmp"; else mv "$$tmp" $@; fi

.PHONY: FORCE
FORCE:

ENGINE_CTR_CFLAGS := -std=gnu11 -O2 -g -Wall -Wno-unused-function $(NO_IPA_ICF) \
                     -ffunction-sections -fdata-sections $(ARM_FLAGS) \
                     $(if $(filter 0,$(PROFILE)),-DHGSS_PROFILE_OFF) \
                     $(if $(filter 1,$(PROFILE)),-DKJ_DEV_BUILD) \
                     $(if $(filter 1,$(WIDEART_DEBUG)),-DKJ_WIDEART_DEBUG) \
                     -I$(DEVKITPRO)/libctru/include -I$(ROOT)/engine/src -I$(ROOT)/src \
                     -I$(ROOT)/engine/src/runtime -I$(OUT)/gen

# These read the game's own data, so they need the game's headers. Those define
# functions too, so everything but what the files export is made weak.
GAME_SIDE_OBJS := $(patsubst %,$(OUT)/ds/src/game/%.o,kj_cheats_platinum kj_field_platinum \
	kj_menu_platinum kj_mon_platinum kj_events_platinum kj_repel_platinum \
	kj_requests_platinum kj_battle_info_platinum kj_use_another_platinum)
$(GAME_SIDE_OBJS): ENGINE_DS_CFLAGS = $(GAME_CFLAGS)
$(GAME_SIDE_OBJS): $(GAME_GENERATED) | libs

$(OUT)/ds/%.o: $(ROOT)/%.c | $(FX_CONST_H)
	@mkdir -p $(dir $@)
	@echo "  DS  $(<:$(ROOT)/%=%)"
	@MSYS2_ARG_CONV_EXCL="$(MSYS2_ARG_CONV_EXCL);-MQ" $(CC) $(ENGINE_DS_CFLAGS) -MMD -MP -MQ"$@" -c $< -o $@
	$(if $(filter $@,$(GAME_SIDE_OBJS)),@$(OBJCOPY) --wildcard --weaken-symbol='!NitroPort_*' --weaken-symbol='*' $@)

$(OUT)/ctr/%.o: $(ROOT)/%.c $(BUILD_ID_H) | $(FX_CONST_H)
	@mkdir -p $(dir $@)
	@echo "  CTR $(<:$(ROOT)/%=%)"
	@MSYS2_ARG_CONV_EXCL="$(MSYS2_ARG_CONV_EXCL);-MQ" $(CC) $(ENGINE_CTR_CFLAGS) -MMD -MP -MQ"$@" -c $< -o $@

$(OUT)/shaders/%_shbin.o: $(ROOT)/engine/src/graphics/pica/shaders/%.v.pica
	@mkdir -p $(dir $@)
	@echo "  SH  $*.v.pica"
	@$(PICASSO) -o $(OUT)/shaders/$*.shbin $<
	@$(BIN2S) $(OUT)/shaders/$*.shbin > $(OUT)/shaders/$*_shbin.s
	@$(ARM_AS) -o $@ $(OUT)/shaders/$*_shbin.s

$(WIDEART_BIN): $(ROOT)/engine/tools/wideart/pack_wideart.py $(WIDEART_PNGS)
	@mkdir -p $(dir $@)
	@echo "  WIDEART $(notdir $@)"
	@python3 $(ROOT)/engine/tools/wideart/pack_wideart.py --source $(WIDEART_DIR) --output $@

$(WIDEART_O): $(WIDEART_BIN)
	@mkdir -p $(dir $@)
	@$(BIN2S) $(WIDEART_BIN) > $(WIDEART_S)
	@$(ARM_AS) -o $@ $(WIDEART_S)

PROGRAM_NAME := $(if $(filter 1,$(PROFILE)),sinjoh-platinum-dbg,sinjoh-platinum)
PROGRAM_ELF := $(OUT)/$(PROGRAM_NAME).elf
PROGRAM := $(OUT)/$(PROGRAM_NAME).3dsx
SMDH := $(PROGRAM_ELF:.elf=.smdh)
SMDHTOOL := $(DEVKITPRO)/tools/bin/smdhtool

$(PROGRAM_ELF): $(HOT_ORDER) $(ENGINE_DS_OBJS) $(ENGINE_CTR_OBJS) $(SHADER_OBJS) $(WIDEART_O) \
                $(OVERLAY_TABLE_C:.c=.o) $(GAME_HEADER_DEFS) $(WIFI_STUBS_O) $(LIBNITRO) $(LIBNNS)
	@mkdir -p $(dir $@)
	@python3 $(ROOT)/tools/build_guard.py verify --tree $(OUT) \
	    --tree $(NITRO)/build/$(TARGET)$(BUILD_SUFFIX)=$(NITRO) \
	    --tree $(NNS_PORT)/build/$(TARGET)$(BUILD_SUFFIX)=$(NNS_PORT)
	$(file >$(OUT)/link.rsp,$(ENGINE_DS_OBJS) $(ENGINE_CTR_OBJS) $(SHADER_OBJS) $(WIDEART_O) $(GAME_OBJS) $(WIFI_STUBS_O))
	@$(call native_rsp,$(OUT)/link.rsp)
	@echo "  LINK $@"
	@$(CC) $(ARM_FLAGS) -specs=3dsx.specs -L$(DEVKITPRO)/libctru/lib \
	    -L$(DEVKITPRO)/portlibs/3ds/lib \
	    -Wl,--undefined=kj_game_main -Wl,--undefined=NitroMain \
	    -Wl,--no-enum-size-warning -Wl,--gc-sections \
	    -Wl,--wrap=ErrorHandling_AssertFail -Wl,--wrap=GPUCMD_Add -Wl,--wrap=C3D_UpdateUniforms \
	    -Wl,--section-ordering-file=$(HOT_ORDER) \
	    -Wl,-Map,$(OUT)/$(PROGRAM_NAME).map \
	    @$(OUT)/link.rsp.win $(OUT)/gen/overlay_table.o \
	    -Wl,--start-group $(LIBNNS) $(LIBNITRO) -Wl,--end-group \
	    $(OVERLAY_IDS) -lcitro3d -lctru -lm -o $@
	@python3 $(ROOT)/tools/check_hot_order.py --order $(HOT_ORDER) \
	    --map $(OUT)/$(PROGRAM_NAME).map

$(OUT)/gen/overlay_table.o: $(OVERLAY_TABLE_C) | libs
	@MSYS2_ARG_CONV_EXCL="$(MSYS2_ARG_CONV_EXCL);-MQ" $(CC) $(PORT_CFLAGS) $(SDK_INCLUDES) -MMD -MP -MQ"$@" -c $< -o $@

program: $(PROGRAM)

$(PROGRAM): $(PROGRAM_ELF)
	@python3 $(ROOT)/tools/game/sinjoh_smdh.py --tool "$(SMDHTOOL)" \
	    --build-id "$(BUILD_ID_TAG)" --elf $< --out $(SMDH)
	@if [ -f "$(SMDH)" ]; then \
	    $(DEVKITPRO)/tools/bin/3dsxtool $< $@ --smdh=$(SMDH); \
	else \
	    $(DEVKITPRO)/tools/bin/3dsxtool $< $@; \
	fi
	@python3 $(ROOT)/tools/build_guard.py provenance --tree $(OUT) --artifact $@ --elf $< \
	    --profile $(PROFILE) --cc $(CC) --flags $(FLAGS_SIG)

clean:
	rm -rf $(OUT)

# GCC is a native Windows executable under MSYS. -MQ keeps its dependency
# target in Make's path spelling; exclude only this option from MSYS argument
# conversion while leaving compiler inputs and outputs converted normally.
# The versioned stamp rebuilds old objects whose .d targets used native paths.
# If a .d file is later lost, force just its object to regenerate it.
DEP_OBJECTS := $(GAME_OBJS) $(WIFI_STUBS_O) $(OUT)/gen/overlay_table.o \
               $(ENGINE_DS_OBJS) $(ENGINE_CTR_OBJS)
DEP_FILES := $(DEP_OBJECTS:.o=.d)
DEP_STAMP := $(OUT)/.header-deps-v1
$(DEP_STAMP): $(firstword $(MAKEFILE_LIST)) $(ROOT)/engine/src/compat/common.mk
	@mkdir -p $(dir $@)
	@touch $@
# The compile flags this tree was built with, rewritten only when they
# change: switching WIDEART_DEBUG in the same tree rebuilds the objects.
FLAGS_SIG := $(OUT)/.compile-flags
$(FLAGS_SIG): FORCE
	@mkdir -p $(dir $@)
	$(file >$@.new,$(CC)|$(GAME_CFLAGS)|$(PORT_CFLAGS)|$(SDK_INCLUDES)|$(ENGINE_DS_CFLAGS)|$(ENGINE_CTR_CFLAGS))
	@if cmp -s $@.new $@; then rm -f $@.new; else mv $@.new $@; fi
$(DEP_OBJECTS): $(DEP_STAMP) $(FLAGS_SIG)
.PHONY: missing-dependency-file
missing-dependency-file:
$(patsubst %.d,%.o,$(filter-out $(wildcard $(DEP_FILES)),$(DEP_FILES))): missing-dependency-file
-include $(wildcard $(DEP_FILES))
