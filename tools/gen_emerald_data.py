#!/usr/bin/env python3
"""Generate native/data/bpee.json from a pokeemerald checkout and its symbol file.

    python tools/gen_emerald_data.py POKEEMERALD_DIR POKEEMERALD_SYM [-o native/data/bpee.json]

The symbol file is the `pokeemerald.sym` that `make` produces, or the one pret
publishes on the repository's `symbols` branch. The output holds only addresses,
enum values, the text encoding and names: no game code or assets. It is committed so
users don't need the decomp.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# The sprite templates of the marks people leave (src/data/field_effects/field_effect_objects.h),
# by the kind of mark the snapshot calls them
MARK_TEMPLATES = {
    "gFieldEffectObjectTemplate_SandFootprints": "footprints",
    "gFieldEffectObjectTemplate_DeepSandFootprints": "deep_footprints",
    "gFieldEffectObjectTemplate_BikeTireTracks": "tire_tracks",
    "gFieldEffectObjectTemplate_Ripple": "ripple",
}

# The bursts of water, dust and leaves the game draws (src/field_effect_helpers.c and src/field_effect.c): the
# function that starts each, its sprite template, which of the template's animations it plays, and what the
# snapshot calls it. Grass that only parts (long and short grass) is no burst.
EFFECTS = [
    ("Ash", "Ash", 0, "ash"),
    ("AshPuff", "AshPuff", 0, "ash_burst"),
    ("AshLaunch", "AshLaunch", 0, "steam_burst"),
    ("Splash", "Splash", 0, "puddle_splash"),
    ("FeetInFlowingWater", "Splash", 1, "wading"),
    ("JumpSmallSplash", "JumpSmallSplash", 0, "small_splash"),
    ("JumpBigSplash", "JumpBigSplash", 0, "big_splash"),
    ("Dust", "GroundImpactDust", 0, "landing_dust"),
    ("JumpTallGrass", "JumpTallGrass", 0, "landing_leaves"),
    ("TallGrass", "TallGrass", 0, "tall_grass"),
    ("SandPile", "SandPile", 0, "deep_sand"),
    ("Bubbles", "Bubbles", 0, "bubbles"),
    ("BerryTreeGrowthSparkle", "Sparkle", 0, "growth_sparkle"),
    ("Sparkle", "SmallSparkle", 0, "glint"),
]

# The sprite template of the clouds mirrored in still water (src/field_weather_effect.c)
CLOUD_TEMPLATE = "sCloudSpriteTemplate"

# The sprite template of the Pokémon the player surfs on (src/field_effect_helpers.c)
SURF_MOUNT_TEMPLATE = "gFieldEffectObjectTemplate_SurfBlob"
# The icons that pop up over someone's head (src/trainer_see.c)
EMOTE_TEMPLATES = ["sSpriteTemplate_ExclamationQuestionMark", "sSpriteTemplate_HeartIcon"]

# Symbols the snapshot reader needs. A (name, size) pair picks one of several
# statics that share a name.
SYMBOLS = [
    "gSaveBlock1Ptr",
    "gSaveBlock2Ptr",
    "gObjectEvents",
    "gPlayerAvatar",
    "gMain",
    "gMapHeader",
    "gBackupMapLayout",
    "gMapGroups",
    "gStringVar4",
    "sTextPrinters",
    "gTasks",
    ("sMenu", 0xC),
    "sLockFieldControls",
    "sGlobalScriptContextStatus",
    "sFieldMessageBoxMode",
    "gPaletteFade",
    "gBattleTypeFlags",
    "gBattleOutcome",
    "gActionSelectionCursor",
    "gMoveSelectionCursor",
    "sMapConnectionFlags",
    "gCamera",
    "gTileset_General",
    "RomHeaderGameCode",
    # people's and things' sprites by graphics id, and their palettes: for the model viewer
    # (tools/modelviewer), which draws them from the ROM
    "gObjectEventGraphicsInfoPointers",
    "sObjectEventSpritePalettes",
    "gBerryTreePaletteSlotTablePointers",
    # code addresses compared against gMain.callback2 and task funcs; the rest also name
    # the current screen in snapshots (Snapshot.Screen, the client's status panel)
    "CB1_Overworld",
    "CB2_Overworld",
    "BattleMainCB2",
    "CB2_InitBattle",
    "CB2_LoadMap",
    "CB2_DoChangeMap",
    "CB2_LoadMap2",
    "CB2_ChangeMapMain",
    "CB2_MainMenu",
    "CB2_InitTitleScreen",
    "Task_HandleYesNoInput",
    "Task_HandleMultichoiceInput",
    "StartMenuTask",
    "Task_DrawFieldMessage",
    # the start menu (src/start_menu.c): open while Task_ShowStartMenu runs HandleStartMenuInput
    "Task_ShowStartMenu",
    "gMenuCallback",
    "HandleStartMenuInput",
    "sStartMenuCursorPos",
    "sNumStartMenuActions",
    "sCurrentStartMenuActions",
    # coming back to the field from a full-screen menu or a battle: the field reloads behind
    # a black screen (CB2_ReturnToField*), then fades in; the start menu reopens once the
    # fade is done (Task_WaitForFadeShowStartMenu, then Task_ShowStartMenu)
    "CB2_ReturnToField",
    "CB2_ReturnToFieldLocal",
    "CB2_ReturnToFieldLink",
    "CB2_ReturnToFieldWithOpenMenu",
    "Task_WaitForFadeShowStartMenu",
    "CB2_BagMenuRun",
    # a battle's transition (src/battle_transition.c): BattleTransition_StartOnField switches
    # the main callback to CB2_OverworldBasic and starts Task_BattleTransition, whose intro
    # (Task_BattleTransition_Intro) flashes the field grey before the main effect blacks it out
    "CB2_OverworldBasic",
    "Task_BattleTransition",
    "Task_BattleTransition_Intro",
    # what the transitions' HBlank handlers (gMain.hblankCallback) write to the video
    # registers line by line, from the scanline buffers or sTransitionData
    "gScanlineEffectRegBuffers",
    "sTransitionData",
    "HBlankCB_Swirl",
    "HBlankCB_Shuffle",
    "HBlankCB_Ripple",
    "HBlankCB_Slice",
    "HBlankCB_Mugshots",
    "HBlankCB_WhiteBarsFade",
    "HBlankCB_FrontierLogoWave",
    # the start menu's save dialog (src/start_menu.c): gMenuCallback goes StartMenuSaveCallback
    # -> SaveStartCallback -> SaveCallback, which runs the dialog's steps in sSaveDialogCallback
    "sSaveDialogCallback",
    "SaveStartCallback",
    "SaveCallback",
    "SaveConfirmSaveCallback",
    "SaveConfirmInputCallback",
    "SaveOverwriteInputCallback",
    # BG tilemap buffers (src/bg.c struct BgConfig2: the buffer pointer at +4, 0x10 per BG)
    "sGpuBgConfigs2",
    # a call on the PokéNav (src/match_call.c): ExecuteMatchCall slides its window in, prints
    # sText_PokenavCallEllipsis, then the caller's message
    "ExecuteMatchCall",
    "sText_PokenavCallEllipsis",
    # menus over the field that list MenuActions (struct MenuAction: the label's address, then
    # its callback), each with its cursor in sMenu and its window in gWindows (struct Window: a
    # WindowTemplate of bg, tilemapLeft, tilemapTop, width, height..., then the tile data):
    # script multichoices (src/script_menu.c: sMultichoiceLists, the PC's own list in
    # sPCNameStrings), the Pokémon Storage System's menu (src/pokemon_storage_system.c:
    # sMainMenuTexts, a label and a description per option), the player's PC and its item
    # storage (src/player_pc.c)
    "gWindows",
    "sMultichoiceLists",
    "sPCNameStrings",
    "gText_HallOfFame",
    "gText_WhichPCShouldBeAccessed",
    "Task_PCMainMenu",
    "sMainMenuTexts",
    "gText_PartyFull",
    "gText_JustOnePkmn",  # its error messages
    "PlayerPCProcessMenuInput",
    "sPlayerPCMenuActions",
    "sTopMenuOptionOrder",
    "sTopMenuNumOptions",
    "ItemStorageMenuProcessInput",
    "sItemStorage_MenuActions",
    "sItemStorage_OptionDescriptions",
    # the map name pop-up (src/map_name_popup.c): a task slides the location's name in at the
    # top left when the player enters a map that shows it
    "Task_MapNamePopUpWindow",
    # Fly (src/field_effect.c): Task_FlyOut and Task_FlyIn step through their tState (data[0])
    # with the bird a sprite in gSprites (struct Sprite, 0x44 bytes) whose id is data[1]; the
    # test reaches it through the party menu and the fly map
    # the banner a field move shows its Pokémon in (FldEff_FieldMoveShowMon): a task per kind of
    # map, the outdoor one drawing it in window 0 (data[15] is the Pokémon's sprite, whose
    # data[0] is its species)
    "Task_FieldMoveShowMonOutdoors",
    "Task_FieldMoveShowMonIndoors",
    "Task_FlyOut",
    "Task_FlyIn",
    "SpriteCB_FlyBirdSwoopDown",
    "gSprites",
    "gPlayerParty",
    "CB2_UpdatePartyMenu",
    "CB2_FlyMap",
    # marks people leave on the ground and water (src/field_effect_helpers.c): footprints and
    # tire tracks on sand and ripples on ponds are sprites made from these templates (struct
    # Sprite's template), placed in the field's pixels (coordOffsetEnabled), which follow the
    # camera: gFieldCamera's sub-tile offset and gTotalCameraPixelOffset (SetSpritePosToMapCoords)
    *MARK_TEMPLATES,
    *(f"gFieldEffectObjectTemplate_{template}" for _, template, _, _ in EFFECTS),
    # the clouds mirrored in still water (src/field_weather_effect.c): sprites placed the same way
    CLOUD_TEMPLATE,
    # the Pokémon the player surfs on (src/field_effect_helpers.c): a sprite placed the same way
    SURF_MOUNT_TEMPLATE,
    *EMOTE_TEMPLATES,
    # the weather on the field (src/field_weather.c): struct Weather
    "gWeather",
    "gFieldCamera",
    "gTotalCameraPixelOffsetX",
    "gTotalCameraPixelOffsetY",
    # doors opening and closing (src/field_door.c): Task_AnimateDoor steps through one of these
    # frame lists (struct DoorAnimFrame); Task_ExitDoor (src/field_screen_effect.c) starts with
    # the door open when the player comes out of one
    "Task_AnimateDoor",
    "Task_ExitDoor",
    "sDoorOpenAnimFrames",
    "sDoorCloseAnimFrames",
    "sBigDoorOpenAnimFrames",
    "sBigDoorCloseAnimFrames",
]

CONSTANTS = {
    # include/constants/flags.h
    "FLAG_SYS_B_DASH": 0x860 + 0x60,
    # include/global.h: struct SaveBlock1
    "SAVEBLOCK1_FLAGS": 0x1270,
    "SAVEBLOCK1_VARS": 0x139C,
    # struct SaveBlock2: the u16 of option bitfields (optionsTextSpeed:3,
    # optionsWindowFrameType:5, ...)
    "SAVEBLOCK2_OPTIONS": 0x14,
    "SAVEBLOCK2_PLAYER_NAME": 0x00,
    "SAVEBLOCK2_PLAYER_GENDER": 0x08,
    "SAVEBLOCK2_PLAY_TIME_HOURS": 0x0E,
    "SAVEBLOCK2_PLAY_TIME_MINUTES": 0x10,
    # struct Pokedex at SaveBlock2 + 0x18: nationalMagic at +2, owned[] at +0x10, seen[] at
    # +0x44; SaveBlock1 keeps two more copies of the seen flags (GetSetPokedexFlag checks all)
    "SAVEBLOCK2_POKEDEX": 0x18,
    "SAVEBLOCK1_SEEN1": 0x988,
    "SAVEBLOCK1_SEEN2": 0x3B24,
    "NUM_DEX_FLAG_BYTES": 52,
    # include/constants/flags.h, vars.h: the save info window shows the badges, and the
    # Pokédex once it's been given; IsNationalPokedexEnabled
    "FLAG_SYS_POKEDEX_GET": 0x860 + 0x1,
    "FLAG_BADGE01_GET": 0x860 + 0x7,
    "NUM_BADGES": 8,
    "FLAG_SYS_NATIONAL_DEX": 0x860 + 0x36,
    "VAR_NATIONAL_DEX": 0x4046,
    "NATIONAL_DEX_MAGIC": 0xDA,
    "NATIONAL_DEX_VAR_VALUE": 0x302,
    "NATIONAL_DEX_COUNT": 386,
    # the field on the GBA screen: the map on BG1-3 (a bit mask), in background palettes
    # 0 to NUM_PALS_TOTAL - 1 (include/fieldmap.h)
    "FIELD_BGS": 0b1110,
    "FIELD_BG_PALETTES": 13,
    # include/constants/script_menu.h: the PC's multichoice, which CreatePCMultichoice fills
    # (SOMEONE'S or LANETTE'S PC, the player's PC, HALL OF FAME once the game is clear, LOG OFF)
    "MULTI_PC": 1,
    "FLAG_SYS_GAME_CLEAR": 0x860 + 0x4,
    "FLAG_SYS_PC_LANETTE": 0x860 + 0x4B,
    # include/global.fieldmap.h: struct MapHeader
    "MAPHEADER_REGION_MAP_SECTION": 0x14,
    "MAPHEADER_MAP_TYPE": 0x17,
    # src/menu.c: the dialogue frame's tiles (DLG_WINDOW_BASE_TILE_NUM up to the standard
    # frame's STD_WINDOW_BASE_TILE_NUM), and where its top-left corner lies on BG0: window 0
    # (sStandardTextBox_WindowTemplates) is at tile (2, 15), and WindowFunc_DrawDialogueFrame
    # puts the corner 2 tiles left of it and 1 above
    "DLG_FRAME_TILE_FIRST": 0x200,
    "DLG_FRAME_TILE_END": 0x214,
    "DLG_FRAME_CORNER_X": 0,
    "DLG_FRAME_CORNER_Y": 14,
    # where the player's tile is centred on the screen: the camera keeps the player in the
    # middle (DISPLAY_WIDTH / 2), its 16x32 sprite's middle at y 64 with its feet on the tile's
    # bottom edge at y 80 (the fly bird meets the player at (120, 72), SpriteCB_FlyBirdSwoopDown)
    "PLAYER_SCREEN_X": 120,
    "PLAYER_SCREEN_Y": 72,
    # Struct layouts the snapshot reads: field offsets in bytes. Bitfields inside a field are
    # described where the bridge reads them (src/emerald_reader.cpp). Array lengths come from the
    # symbols' sizes (gObjectEvents, gTasks...); check_layouts holds them to these strides.
    # include/global.fieldmap.h: struct ObjectEvent (a u32 of flags at 0)
    "OBJECT_EVENT_SIZE": 0x24,
    "LOCALID_PLAYER": 255,  # include/constants/event_objects.h: link players are above it
    "OBJECT_EVENT_SPRITE_ID": 0x04,
    "OBJECT_EVENT_GRAPHICS_ID": 0x05,
    "OBJECT_EVENT_MOVEMENT_TYPE": 0x06,
    "OBJECT_EVENT_TRAINER_TYPE": 0x07,
    "OBJECT_EVENT_LOCAL_ID": 0x08,
    "OBJECT_EVENT_MAP_NUM": 0x09,
    "OBJECT_EVENT_MAP_GROUP": 0x0A,
    "OBJECT_EVENT_ELEVATION": 0x0B,  # currentElevation:4, previousElevation:4
    "OBJECT_EVENT_COORDS": 0x10,  # currentCoords: s16 x, y
    "OBJECT_EVENT_PREVIOUS_COORDS": 0x14,
    "OBJECT_EVENT_DIRECTIONS": 0x18,  # facingDirection:4, movementDirection:4, ...
    "OBJECT_EVENT_MOVEMENT_ACTION": 0x1C,  # movementActionId
    "OBJECT_EVENT_METATILE_BEHAVIOR": 0x1E,  # currentMetatileBehavior
    # struct PlayerAvatar and its flags
    "PLAYER_AVATAR_FLAGS": 0x00,
    "PLAYER_AVATAR_RUNNING_STATE": 0x02,
    "PLAYER_AVATAR_TILE_TRANSITION_STATE": 0x03,
    "PLAYER_AVATAR_OBJECT_EVENT_ID": 0x05,
    "PLAYER_AVATAR_GENDER": 0x07,
    "PLAYER_AVATAR_FLAG_MACH_BIKE": 1 << 1,
    "PLAYER_AVATAR_FLAG_ACRO_BIKE": 1 << 2,
    "PLAYER_AVATAR_FLAG_SURFING": 1 << 3,
    "PLAYER_AVATAR_FLAG_DASH": 1 << 7,  # the step in progress (or the last one) is a run
    # struct SaveBlock1: location (struct WarpData: s8 mapGroup, s8 mapNum, ...)
    "SAVEBLOCK1_LOCATION": 0x04,
    "SAVEBLOCK1_POS": 0x00,  # pos: s16 x, y, the camera's map position (buffer coordinates)
    # include/field_camera.h: struct CameraObject (gFieldCamera): s32 x, y, the camera's
    # offset into the tile it is moving across
    "FIELD_CAMERA_X": 0x10,
    "FIELD_CAMERA_Y": 0x14,
    # struct MapHeader
    "MAPHEADER_MAP_LAYOUT_ID": 0x12,
    # The map data the grid reader walks (include/global.fieldmap.h): struct MapHeader's layout
    # and connections, struct MapLayout, struct MapConnections and its MapConnection entries,
    # struct Tileset's metatile attributes (a u16 each), and struct BackupMapLayout (the buffer)
    "MAPHEADER_MAP_LAYOUT": 0x00,
    "MAPHEADER_CONNECTIONS": 0x0C,
    "MAP_LAYOUT_WIDTH": 0x00,
    "MAP_LAYOUT_HEIGHT": 0x04,
    "MAP_LAYOUT_BORDER": 0x08,
    "MAP_LAYOUT_MAP": 0x0C,
    "MAP_LAYOUT_PRIMARY_TILESET": 0x10,
    "MAP_LAYOUT_SECONDARY_TILESET": 0x14,
    "MAP_CONNECTIONS_COUNT": 0x00,
    "MAP_CONNECTIONS_LIST": 0x04,
    "MAP_CONNECTION_SIZE": 12,
    "MAP_CONNECTION_DIRECTION": 0x00,
    "MAP_CONNECTION_OFFSET": 0x04,
    "MAP_CONNECTION_GROUP": 0x08,
    "MAP_CONNECTION_NUM": 0x09,
    "TILESET_METATILE_ATTRIBUTES": 0x10,
    "BACKUP_MAP_LAYOUT_WIDTH": 0x00,
    "BACKUP_MAP_LAYOUT_HEIGHT": 0x04,
    "BACKUP_MAP_LAYOUT_MAP": 0x08,
    # include/task.h: struct Task (func at 0, isActive, prev, next, priority, s16 data[16])
    "TASK_SIZE": 0x28,
    "TASK_IS_ACTIVE": 0x04,
    "TASK_DATA": 0x08,
    # include/main.h: struct Main
    "MAIN_CALLBACK2": 0x04,
    "MAIN_HBLANK_CALLBACK": 0x10,
    "MAIN_INTR_CHECK": 0x1C,
    # src/script.c: sGlobalScriptContextStatus
    "CONTEXT_SHUTDOWN": 2,
    # include/text.h: struct TextPrinter (the current character's address at 0) and the
    # render states that wait for A/B
    "TEXT_PRINTER_SIZE": 0x24,
    "TEXT_PRINTER_ACTIVE": 0x1B,
    "TEXT_PRINTER_STATE": 0x1C,
    "RENDER_STATE_WAIT": 1,
    "RENDER_STATE_CLEAR": 2,
    "RENDER_STATE_SCROLL_START": 3,
    # include/field_camera.h: struct Camera (active:1 at 0, s32 x, s32 y)
    "CAMERA_X": 0x04,
    "CAMERA_Y": 0x08,
    # include/palette.h: struct PaletteFadeControl (u32 selectedPalettes at 0)
    "PALETTE_FADE_COUNTERS": 0x04,  # u16 delayCounter:6, y:5, targetY:5
    "PALETTE_FADE_COLOR": 0x06,  # u16 blendColor:15, active:1
    "PALETTE_FADE_MODE": 0x08,  # u16 ..., mode:2 in bits 8-9
    # src/battle_transition.c: struct TransitionData
    "TRANSITION_DATA_BG0HOFS_LOWER": 0x18,
    "TRANSITION_DATA_BG0HOFS_UPPER": 0x1A,
    # include/sprite.h: struct Sprite
    "SPRITE_SIZE": 0x44,
    "SPRITE_IMAGES": 0x0C,
    "SPRITE_CALLBACK": 0x1C,
    "SPRITE_POS": 0x20,  # s16 x, y, x2, y2
    "SPRITE_DATA": 0x2E,  # s16 data[8]
    "SPRITE_FLAGS": 0x3E,  # inUse:1, coordOffsetEnabled:1, invisible:1, ...
    "SPRITE_TEMPLATE": 0x14,
    "SPRITE_ANIM": 0x2A,  # u8 animNum, animCmdIndex, animDelayCounter:6
    "MAX_SPRITES": 64,
    # include/field_weather.h: struct Weather
    "WEATHER_SIZE": 0x750,
    "WEATHER_COLOR_MAP": 0x6C0,  # s8 colorMapIndex, targetColorMapIndex
    "WEATHER_PAL_STATE": 0x6C6,  # palProcessingState
    "WEATHER_CURRENT": 0x6D0,  # currWeather
    "WEATHER_RAIN_SPRITES": 0x6D8,  # curRainSpriteIndex: how many drops fall
    "WEATHER_BLEND": 0x730,  # currBlendEVA: how strongly sprites such as ash are blended in
    # include/pokedex.h: struct Pokedex (at SAVEBLOCK2_POKEDEX)
    "POKEDEX_NATIONAL_MAGIC": 0x02,
    "POKEDEX_OWNED": 0x10,
    "POKEDEX_SEEN": 0x44,
    # include/menu.h: struct Menu (sMenu): s8 cursorPos, minCursorPos, maxCursorPos
    "MENU_CURSOR_POS": 0x02,
    # include/window.h: struct Window (a WindowTemplate: bg, tilemapLeft, tilemapTop, width,
    # height, ...; then the tile data's address)
    "WINDOW_SIZE": 12,
    # include/menu.h: struct MenuAction (the label's address, the callback); src/script_menu.c:
    # struct MultichoiceListStruct (the MenuActions' address, u8 count)
    "MENU_ACTION_SIZE": 8,
    "MULTICHOICE_LIST_SIZE": 8,
    "MULTICHOICE_LIST_COUNT": 0x04,
    # src/bg.c: struct BgConfig2 (sGpuBgConfigs2[bg]), its tilemap buffer's address
    "BG_CONFIG2_TILEMAP": 0x04,
}

# Arrays the bridge walks, and the struct constant that is their stride.
ARRAY_STRIDES = {
    "gObjectEvents": "OBJECT_EVENT_SIZE",
    "gTasks": "TASK_SIZE",
    "sTextPrinters": "TEXT_PRINTER_SIZE",
    "gSprites": "SPRITE_SIZE",
    "gWindows": "WINDOW_SIZE",
    "gWeather": "WEATHER_SIZE",
    "sMultichoiceLists": "MULTICHOICE_LIST_SIZE",
    "sItemStorage_MenuActions": "MENU_ACTION_SIZE",
}


def check_layouts(symbols: dict) -> None:
    """Each array's size (from the symbol file) must be a whole number of its structs."""
    for name, stride in ARRAY_STRIDES.items():
        size = symbols[name]["size"]
        if size == 0 or size % CONSTANTS[stride] != 0:
            raise SystemExit(f"{name} is {size} bytes, not a whole number of {stride} ({CONSTANTS[stride]})")


def parse_sym(path: Path) -> dict[str, list[tuple[int, int]]]:
    out: dict[str, list[tuple[int, int]]] = {}
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        addr, _, size, name = parts
        out.setdefault(name, []).append((int(addr, 16), int(size, 16)))
    return out


def pick_symbols(syms: dict[str, list[tuple[int, int]]]) -> dict[str, dict[str, int]]:
    out = {}
    for entry in SYMBOLS:
        name, size = entry if isinstance(entry, tuple) else (entry, None)
        cands = syms.get(name, [])
        if size is not None:
            cands = [c for c in cands if c[1] == size]
        if len(cands) != 1:
            raise SystemExit(f"symbol {name}: expected exactly one match, found {cands}")
        addr, sz = cands[0]
        out[name] = {"addr": addr, "size": sz}
    return out


def pick_tilesets(syms: dict[str, list[tuple[int, int]]]) -> dict[str, int]:
    """Every struct Tileset (gTileset_*, 0x18 bytes), by name: tools that read maps from the
    ROM name a layout's tilesets with these (the height role table, the map viewer)."""
    out = {}
    for name, cands in sorted(syms.items()):
        hits = [a for a, size in cands if size == 0x18]
        if name.startswith("gTileset_") and len(hits) == 1:
            out[name] = hits[0]
    return out


def parse_enum(path: Path, prefix: str) -> dict[str, int]:
    """Values of a plain C enum (implicit numbering, `= N` overrides)."""
    text = re.sub(r"//.*", "", path.read_text())
    body = text[text.index("enum {") + 6 : text.index("};")]
    out, value = {}, -1
    for item in body.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" in item:
            name, expr = (s.strip() for s in item.split("=", 1))
            value = int(expr, 0)
        else:
            name, value = item, value + 1
        if name.startswith(prefix):
            out[name] = value
    return out


def parse_defines(path: Path, prefix: str) -> dict[str, int]:
    out = {}
    for m in re.finditer(rf"^#define\s+({prefix}\w+)\s+(0x[0-9A-Fa-f]+|\d+)\b", path.read_text(), re.M):
        out[m.group(1)] = int(m.group(2), 0)
    return out


def parse_outdoor_map_types(path: Path, types: dict[str, int]) -> list[int]:
    """The map types IsMapTypeOutdoors (src/overworld.c) counts as outdoors."""
    text = path.read_text()
    body = text[text.index("bool8 IsMapTypeOutdoors(") :]
    body = body[: body.index("}")]
    return sorted({types[name] for name in re.findall(r"\b(MAP_TYPE_\w+)\b", body)})


def parse_tile_flags(path: Path, behaviors: dict[str, int], flag: str) -> list[int]:
    text = path.read_text()
    table = text[text.index("sTileBitAttributes[") :]
    table = table[: table.index("};")]
    return sorted(
        behaviors[m.group(1)] for m in re.finditer(r"\[(MB_\w+)\]\s*=\s*([^,\n]+)", table) if flag in m.group(2)
    )


def parse_behavior_test(path: Path, behaviors: dict[str, int], function: str) -> list[int]:
    """The behaviours a MetatileBehavior_Is... function (src/metatile_behavior.c) is true for."""
    text = path.read_text()
    body = text[text.index(f"bool8 {function}(") :]
    body = body[: body.index("}")]
    return sorted({behaviors[name] for name in re.findall(r"\b(MB_\w+)\b", body)})


def parse_charmap(path: Path) -> dict[int, str]:
    """Single-byte characters only; multi-byte entries are control codes."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^'(.+?)'\s*=\s*([0-9A-Fa-f]{2})\s*(?:@.*)?$", line)
        if m and len(m.group(1)) == 1:
            out.setdefault(int(m.group(2), 16), m.group(1))
    return out


def parse_keypad_icons(path: Path) -> dict[int, str]:
    """The keypad icons (`A_BUTTON = F8 00`): control code F8 and the icon's number. The
    bridge writes each as {NAME} in decoded text."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\w+)\s*=\s*F8\s+([0-9A-Fa-f]{2})\s*(?:@.*)?$", line)
        if m and (m.group(1).endswith("_BUTTON") or m.group(1).startswith("DPAD_")):
            out.setdefault(int(m.group(2), 16), m.group(1))
    return out


def parse_strings(path: Path) -> dict[str, str]:
    """`const u8 gText_X[] = _("...");` from src/strings.c. Placeholders such as
    {PLAYER} stay as they are; a newline (\\n) splits list items."""
    return {
        m.group(1): m.group(2)
        for m in re.finditer(r'^const u8 (gText_\w+)\[\] = _\("(.*)"\);', path.read_text(encoding="utf-8"), re.M)
    }


def parse_start_menu(root: Path, strings: dict[str, str]) -> tuple[list[str], list[str]]:
    """The start menu's items by action id (MENU_ACTION_* in src/start_menu.c and the
    sStartMenuItems table): their labels ("{PLAYER}" is the player's name) and the callbacks
    HandleStartMenuInput puts in gMenuCallback when one is chosen."""
    text = (root / "src/start_menu.c").read_text()
    m = re.search(r"enum\s*\{([^}]*MENU_ACTION_POKEDEX[^}]*)\}", text)
    actions = [a.strip() for a in re.sub(r"//.*", "", m.group(1)).split(",") if a.strip()]
    items = {
        a: (label, fn)
        for a, label, fn in re.findall(r"\[(MENU_ACTION_\w+)\]\s*=\s*\{(gText_\w+),\s*\{\.u8_void\s*=\s*(\w+)\}", text)
    }
    return [strings[items[a][0]] for a in actions], [items[a][1] for a in actions]


def parse_map_sections(root: Path, strings: dict[str, str]) -> list[str]:
    """Region map section names by MAPSEC_ value, as GetMapNameGeneric gives them (the save
    info window's location): the ferry (MAPSEC_DYNAMIC) and secret bases have names of their own."""
    sections = json.loads((root / "src/data/region_map/region_map_sections.json").read_text())["map_sections"]
    special = {"MAPSEC_DYNAMIC": strings["gText_Ferry"], "MAPSEC_SECRET_BASE": strings["gText_SecretBase"]}
    return [special.get(s["id"], s.get("name", "")) for s in sections]


def parse_map_popup_themes(root: Path) -> list[str]:
    """The map name pop-up's look per MAPSEC_ value, as LoadMapNamePopUpWindowBg picks it from
    sMapSectionToThemeId (src/map_name_popup.c): a theme name such as "wood" or "marble". That
    table leaves out Kanto's sections; the game shows those (and anything past the table) with
    entry 0's theme."""
    ids = [
        s["id"] for s in json.loads((root / "src/data/region_map/region_map_sections.json").read_text())["map_sections"]
    ]
    text = (root / "src/map_name_popup.c").read_text()
    table = text[text.index("sMapSectionToThemeId[") :]
    table = table[: table.index("};")]
    kanto_start, kanto_end = ids.index("MAPSEC_PALLET_TOWN"), ids.index("MAPSEC_SPECIAL_AREA")
    kanto_count = kanto_end - kanto_start + 1
    by_index: dict[int, str] = {}
    for m in re.finditer(r"\[(MAPSEC_\w+)(\s*-\s*KANTO_MAPSEC_COUNT)?\]\s*=\s*MAPPOPUP_THEME_(\w+)", table):
        by_index[ids.index(m.group(1)) - (kanto_count if m.group(2) else 0)] = m.group(3).lower()
    out = []
    for sec in range(len(ids)):
        i = sec
        if sec >= kanto_start:
            i = sec - kanto_count if sec > kanto_end else 0
        out.append(by_index.get(i, by_index[0]))
    return out


def parse_task_steps(root: Path, table: str) -> list[str]:
    """The steps of a task that runs one function per state from a table (such as
    sFlyOutFieldEffectFuncs in src/field_effect.c), by index: each function's name without the
    part before the first underscore, in snake case (FlyOutFieldEffect_BirdSwoopDown ->
    bird_swoop_down)."""
    text = (root / "src/field_effect.c").read_text()
    body = text[text.index(table + "[])") :]
    body = body[body.index("{") + 1 : body.index("};")]
    names = re.findall(r"\w+_(\w+)", body)
    return [re.sub(r"(?<!^)(?=[A-Z])", "_", n).lower() for n in names]


def parse_anim_table(text: str, table: str) -> list[str]:
    """The animations of a sprite's anim table (const union AnimCmd *const table[]), by index:
    each one's name after its last underscore (sSandFootprintsAnim_South -> South)."""
    body = text[text.index(table + "[] =") :]
    body = body[body.index("{") + 1 : body.index("};")]
    return [n.rsplit("_", 1)[1] for n in re.findall(r"\w+", body)]


def parse_anim_frames(text: str, anim: str) -> list[tuple[int, int]]:
    """An animation's frames: the picture each shows and how many frames it lasts
    (ANIMCMD_FRAME(image, duration))."""
    body = text[text.index(anim + "[] =") :]
    body = body[: body.index("};")]
    return [(int(i), int(d)) for i, d in re.findall(r"ANIMCMD_FRAME\(\s*(\d+)\s*,\s*(\d+)", body)]


def parse_ground_marks(root: Path) -> dict:
    """What the marks people leave on sand and water look like and how long they last:
    the footprints' and tire tracks' animations (which one FldEff_SandFootprints and
    FldEff_BikeTireTracks start says which way the walker went, or which edges of its tile the
    track joins), the ripple's frames, and when FadeFootprintsTireTracks_Step0/1 start a
    track's flicker and remove it (its sTimer counts frames from 0)."""
    objects = (root / "src/data/field_effects/field_effect_objects.h").read_text()
    dirs = {"South": "south", "North": "north", "West": "west", "East": "east"}
    letters = {"S": "south", "N": "north", "W": "west", "E": "east"}

    def foot(table: str) -> list[str]:
        return [dirs[n] for n in parse_anim_table(objects, table)]

    def edges(name: str) -> list[str]:
        if name in ("South", "North"):
            return ["north", "south"]
        if name in ("West", "East"):
            return ["west", "east"]
        corner = re.fullmatch(r"([NS])([WE])CornerTurn", name)
        if not corner:
            raise SystemExit(f"tire track animation {name}: unknown shape")
        return [letters[corner[1]], letters[corner[2]]]

    footprints = foot("sAnimTable_SandFootprints")
    if foot("sAnimTable_DeepSandFootprints") != footprints:
        raise SystemExit("deep sand footprints animate differently from sand footprints")
    helpers = (root / "src/field_effect_helpers.c").read_text()
    flicker = re.search(r"\+\+sprite->sTimer > (\d+)\)\s*sprite->sState = 1", helpers)
    gone = re.search(r"sprite->sTimer > (\d+)\)\s*FieldEffectStop", helpers)
    if not flicker or not gone:
        raise SystemExit("FadeFootprintsTireTracks: timings not found")
    return {
        "templates": MARK_TEMPLATES,
        "footprint_dirs": footprints,
        "tire_track_edges": [edges(n) for n in parse_anim_table(objects, "sAnimTable_BikeTireTracks")],
        "ripple_frames": [d for _, d in parse_anim_frames(objects, "sAnim_Ripple")],
        "ripple_images": [i for i, _ in parse_anim_frames(objects, "sAnim_Ripple")],
        "track_timer": 1,  # sTimer is data[1]
        "track_flicker_from": int(flicker[1]) + 1,
        "track_frames": int(gone[1]) + 1,
    }


def parse_effects(root: Path) -> list[dict]:
    """The bursts people set off (EFFECTS), and how many pixels below the middle of its tile each is drawn:
    on a map position (SetSpritePosToOffsetMapCoords, whose middle is 8) or at the feet of a person, whose
    sprite ends with the tile (y2, from the middle of the sprite)."""
    source = "".join((root / "src" / f).read_text() for f in ("field_effect_helpers.c", "field_effect.c"))
    out = []
    for function, template, animation, kind in EFFECTS:
        body = re.search(rf"^u(?:8|32) FldEff_{function}\(void\)\s*{{(.*?)^}}", source, re.S | re.M)
        if not body:
            raise SystemExit(f"FldEff_{function}: not found")
        on_map = re.search(r"SetSpritePosToOffsetMapCoords\([^;]*, 8, (\d+)\);", body[1])
        at_feet = re.search(r"sprite->y2 = \(graphicsInfo->height >> 1\) - (\d+);", body[1])
        plays = re.search(r"StartSpriteAnim\(sprite, (\d+)\)", body[1])
        if not (on_map or at_feet) or int(plays[1] if plays else 0) != animation:
            raise SystemExit(f"FldEff_{function}: its place or animation is not as expected")
        below = int(on_map[1]) - 8 if on_map else 8 - int(at_feet[1])
        name = f"gFieldEffectObjectTemplate_{template}"
        out.append({"template": name, "animation": animation, "kind": kind, "below": below})
    return out


def parse_clouds(root: Path) -> dict:
    """The clouds mirrored in still water: which sprites they are, and how UpdateCloudSprite moves
    them, a pixel to the left each time its count comes round to an odd number."""
    source = (root / "src/field_weather_effect.c").read_text()
    template = re.search(rf"SpriteTemplate {CLOUD_TEMPLATE} =\s*{{(.*?)}};", source, re.S)
    if not template or "UpdateCloudSprite" not in template[1]:
        raise SystemExit("the clouds' sprite template: not found")
    step = re.search(
        r"void UpdateCloudSprite\(struct Sprite \*sprite\)\s*{[^}]*?data\[(\d+)\] = \(sprite->data\[\1\] \+ 1\) & 1;"
        r"\s*if \(sprite->data\[\1\]\)\s*sprite->x--;",
        source,
    )
    if not step:
        raise SystemExit("UpdateCloudSprite: its step not found")
    return {"template": CLOUD_TEMPLATE, "step_timer": int(step[1]), "step_frames": 2, "step_pixels": -1}


# What the snapshot calls each kind of weather (include/constants/weather.h)
WEATHER_KINDS = {
    "SUNNY_CLOUDS": "clouds",
    "RAIN": "rain",
    "SNOW": "snow",
    "RAIN_THUNDERSTORM": "thunderstorm",
    "FOG_HORIZONTAL": "fog",
    "VOLCANIC_ASH": "ash",
    "SANDSTORM": "sandstorm",
    "FOG_DIAGONAL": "fog",
    "UNDERWATER": "underwater",
    "SHADE": "shade",
    "DROUGHT": "drought",
    "DOWNPOUR": "downpour",
    "UNDERWATER_BUBBLES": "underwater",
}


def parse_weather(root: Path) -> dict:
    """The weather on the field: its kinds, how many drops the heaviest rain has, and the steps of
    colour (struct Weather's colorMapIndex) that are rain's dark, a lightning bolt and a drought."""
    values = parse_defines(root / "include/constants/weather.h", "WEATHER_")
    constants = parse_defines(root / "include/constants/field_weather.h", "")
    source = (root / "src/field_weather.c").read_text()
    effects = (root / "src/field_weather_effect.c").read_text()

    def step(pattern: str, text: str) -> int:
        found = re.search(pattern, text, re.S)
        if not found:
            raise SystemExit(f"the weather's colour steps: {pattern} not found")
        return int(found[1])

    # how strongly each kind is blended in, all the way in; underwater is the horizontal fog, thinner
    blend = r"SetTargetBlendCoeffs\((\d+),"
    blends = {
        "ash": step(rf"void Ash_Main\(void\).*?{blend}", effects),
        "sandstorm": step(rf"void Sandstorm_Main\(void\).*?{blend}", effects),
        "fog": step(rf"currWeather == WEATHER_FOG_HORIZONTAL\)\s*Weather_{blend}", effects),
        "underwater": step(rf"currWeather == WEATHER_FOG_HORIZONTAL\)[^;]*;\s*else\s*Weather_{blend}", effects),
    }
    if step(rf"void FogDiagonal_Main\(void\).*?{blend}", effects) != blends["fog"]:
        raise SystemExit("the weather's blends: the two fogs differ")

    return {
        "kinds": {str(values[f"WEATHER_{name}"]): kind for name, kind in WEATHER_KINDS.items()},
        "most_drops": constants["MAX_RAIN_SPRITES"],
        "dark_step": step(r"void Rain_InitVars\(void\)\s*{[^}]*targetColorMapIndex = (\d+);", effects),
        "flash_step": step(r"case THUNDER_STATE_SHORT_BOLT:.*?ApplyWeatherColorMapIfIdle\((\d+)\);", effects),
        "glare_step": step(r"FadeInScreen_Drought\(\) == FALSE\)\s*{\s*gWeatherPtr->colorMapIndex = (-\d+);", source),
        "haze_blends": blends,
        # while the screen fades in, the colours go straight to the weather's
        "fading_in": constants["WEATHER_PAL_STATE_SCREEN_FADING_IN"],
    }


def parse_surf_mount(root: Path) -> dict:
    """The Pokémon the player surfs on: which sprite it is, which of its data[] say whether the
    player rides it and how it bobs, and the masks UpdateBobbingEffect counts its frames with."""
    source = (root / "src/field_effect_helpers.c").read_text()
    fields = re.search(r"// Sprite data for FLDEFF_SURF_BLOB\n((?:#define s\w+\s+data\[\d+\]\n)+)", source)
    if not fields:
        raise SystemExit("FLDEFF_SURF_BLOB's sprite data: not found")
    data = {name: int(i) for name, i in re.findall(r"#define s(\w+)\s+data\[(\d+)\]", fields[1])}
    start = source.index(
        "static void UpdateBobbingEffect(struct ObjectEvent *playerObj, struct Sprite *playerSprite, "
        "struct Sprite *sprite)\n{"
    )
    masks = re.search(r"u16 intervals\[\] = \{(0x\w+), (0x\w+)\};", source[start:])
    if not masks:
        raise SystemExit("UpdateBobbingEffect: its intervals not found")
    states = re.search(r"enum \{([^}]*BOB_NONE[^}]*)\}", (root / "include/field_effect_helpers.h").read_text())
    names = re.findall(r"BOB_\w+", states[1])
    return {
        "template": SURF_MOUNT_TEMPLATE,
        "state": data["Bitfield"],  # its low 4 bits: one of the two states below, or neither
        "ridden_state": names.index("BOB_PLAYER_AND_MON"),
        "alone_state": names.index("BOB_JUST_MON"),
        "velocity": data["Velocity"],
        "timer": data["Timer"],
        "interval": data["IntervalIdx"],
        "interval_masks": [int(m, 16) for m in masks.groups()],
    }


def parse_plants(root: Path, syms: dict[str, list[tuple[int, int]]]) -> dict:
    """The berry trees: the movement type that marks one, what its animations stand for (one a stage, in
    order), and the picture table of each kind of tree. Several berries share a tree."""
    graphics = (root / "src/data/object_events/berry_tree_graphics_tables.h").read_text()
    pointers = re.search(r"gBerryTreePicTablePointers\[\] = \{(.*?)\};", graphics, re.S)
    if not pointers:
        raise SystemExit("gBerryTreePicTablePointers: not found")
    kinds = dict.fromkeys(re.findall(r"= sPicTable_(\w+)BerryTree,", pointers[1]))
    images = {}
    for kind in kinds:
        cands = syms.get(f"sPicTable_{kind}BerryTree", [])
        if len(cands) != 1:
            raise SystemExit(f"sPicTable_{kind}BerryTree: expected exactly one match, found {cands}")
        images[kind.lower()] = cands[0][0]
    anims = (root / "src/data/object_events/object_event_anims.h").read_text()
    table = re.search(r"sAnimTable_BerryTree\[\] = \{(.*?)\};", anims, re.S)
    stages = re.findall(r"\[BERRY_STAGE_(\w+) - 1\]", table[1]) if table else []
    values = parse_defines(root / "include/constants/berry.h", "BERRY_STAGE_")
    if [values[f"BERRY_STAGE_{s}"] for s in stages] != list(range(1, len(stages) + 1)) or not stages:
        raise SystemExit("sAnimTable_BerryTree: not an animation a stage, in order")
    types = parse_defines(root / "include/constants/event_object_movement.h", "MOVEMENT_TYPE_")
    return {
        "movement_type": types["MOVEMENT_TYPE_BERRY_TREE_GROWTH"],
        "stages": [s.lower() for s in stages],
        "images": images,
    }


def parse_buried(root: Path) -> dict:
    """The trainers buried in ash: the movement type of one still in it, and the trainer type they keep."""
    movement = parse_defines(root / "include/constants/event_object_movement.h", "MOVEMENT_TYPE_")
    trainer = parse_defines(root / "include/constants/trainer_types.h", "TRAINER_TYPE_")
    return {"movement_type": movement["MOVEMENT_TYPE_BURIED"], "trainer_type": trainer["TRAINER_TYPE_BURIED"]}


def parse_emotes(root: Path) -> dict:
    """The icons that pop up over someone's head: what each stands for, by the field effect that shows it,
    and which of their sprites' data[] say that and whose head it is."""
    source = (root / "src/trainer_see.c").read_text()
    data = {
        name: int(i) for name, i in re.findall(r"#define s(LocalId|MapNum|MapGroup|FldEffId)\s+data\[(\d+)\]", source)
    }
    if len(data) != 4:
        raise SystemExit("SetIconSpriteData: its sprite data not found")
    effects = parse_defines(root / "include/constants/field_effects.h", "FLDEFF_")
    kinds = {"exclamation": "EXCLAMATION_MARK", "question": "QUESTION_MARK", "heart": "HEART"}
    return {
        "templates": EMOTE_TEMPLATES,
        "local_id": data["LocalId"],
        "map_num": data["MapNum"],
        "map_group": data["MapGroup"],
        "effect": data["FldEffId"],
        "kinds": {str(effects[f"FLDEFF_{name}_ICON"]): kind for kind, name in kinds.items()},
    }


def parse_hoenn_dex(root: Path) -> list[int]:
    """National dex numbers in Hoenn dex order (sHoennToNationalOrder in src/pokemon.c), up to
    HOENN_DEX_COUNT, the last Hoenn dex entry."""
    text = re.sub(r"//.*", "", (root / "include/constants/pokedex.h").read_text())

    def enum_of(prefix: str) -> list[str]:
        start = text.index(f"{prefix}NONE")
        body = text[start : text.index("};", start)]
        return [n.strip().split("=")[0].strip() for n in body.split(",") if n.strip()]

    national = {n.removeprefix("NATIONAL_DEX_"): i for i, n in enumerate(enum_of("NATIONAL_DEX_"))}
    hoenn = enum_of("HOENN_DEX_")
    count = re.search(r"#define HOENN_DEX_COUNT\s+HOENN_DEX_(\w+)", text).group(1)
    names = [n.removeprefix("HOENN_DEX_") for n in hoenn[1 : hoenn.index(f"HOENN_DEX_{count}") + 1]]
    return [national[n] for n in names]


# How many frames a step of each kind of movement action takes (src/event_object_movement.c):
# the MovementAction_*_Step0 functions start a step at a speed (InitMovementNormal's MOVE_SPEED_*,
# InitWalkSlow, the Acro Bike's moves at speed 1), and a step at each speed lasts as many frames
# as sStepTimes says: NORMAL 16, FAST_1 8, FAST_2 6, FASTER 4, FASTEST 2; a slow walk 32, a
# two-tile jump 32, and so does the jump of one tile onto the Pokémon the player surfs on and off
# it (DoJumpSpecialSpriteMovement: JUMP_DISTANCE_NORMAL). On a Mach Bike the player speeds up from WALK_NORMAL to WALK_FAST to
# WALK_FASTER (src/bike.c).
STEP_FRAMES = {
    "WALK_SLOW": 32,
    "WALK_NORMAL": 16,
    "WALK_FAST": 8,
    "PLAYER_RUN": 8,
    "RIDE_WATER_CURRENT": 6,
    "WALK_FASTER": 4,
    "SLIDE": 2,
    "JUMP_2": 32,
    "JUMP_SPECIAL": 32,
    "ACRO_POP_WHEELIE_MOVE": 8,
    "ACRO_WHEELIE_MOVE": 8,
    "ACRO_END_WHEELIE_MOVE": 8,
}


def step_frames(actions: dict[str, int]) -> dict[str, int]:
    """Frames per step by movement action id (as a string key), for the actions that take a
    step (STEP_FRAMES, by the action's name without its direction)."""
    out = {}
    for name, value in actions.items():
        family = re.sub(r"_(DOWN|UP|LEFT|RIGHT)$", "", name.removeprefix("MOVEMENT_ACTION_"))
        if family in STEP_FRAMES:
            out[str(value)] = STEP_FRAMES[family]
    return out


def parse_maps(root: Path) -> dict[str, str]:
    groups = json.loads((root / "data/maps/map_groups.json").read_text())
    out = {}
    for gi, gname in enumerate(groups["group_order"]):
        for mi, map_dir in enumerate(groups[gname]):
            header = json.loads((root / "data/maps" / map_dir / "map.json").read_text())
            out[f"{gi}.{mi}"] = header["id"].removeprefix("MAP_")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path)
    ap.add_argument("sym", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=Path(__file__).resolve().parent.parent / "native/data/bpee.json")
    args = ap.parse_args()
    root = args.decomp

    behaviors = parse_enum(root / "include/constants/metatile_behaviors.h", "MB_")
    gfx = parse_defines(root / "include/constants/event_objects.h", "OBJ_EVENT_GFX_")
    actions = parse_defines(root / "include/constants/event_object_movement.h", "MOVEMENT_ACTION_")
    strings = parse_strings(root / "src/strings.c")
    start_labels, start_callbacks = parse_start_menu(root, strings)
    SYMBOLS.extend(dict.fromkeys(start_callbacks))  # their addresses, and names for the panel
    syms = parse_sym(args.sym)
    map_types = parse_defines(root / "include/constants/map_types.h", "MAP_TYPE_")
    symbols = pick_symbols(syms)
    check_layouts(symbols)
    data = {
        "game": "pokeemerald (BPEE, US rev 0)",
        "game_code": "BPEE",
        "symbols": symbols,
        "tilesets": pick_tilesets(syms),
        "constants": CONSTANTS,
        "metatile_behaviors": behaviors,
        "surfable_behaviors": parse_tile_flags(root / "src/metatile_behavior.c", behaviors, "TILE_FLAG_SURFABLE"),
        "encounter_behaviors": parse_tile_flags(
            root / "src/metatile_behavior.c", behaviors, "TILE_FLAG_HAS_ENCOUNTERS"
        ),
        # where the game draws people's reflections (an object standing just north of such a tile)
        "reflective_behaviors": parse_behavior_test(
            root / "src/metatile_behavior.c", behaviors, "MetatileBehavior_IsReflective"
        ),
        "object_gfx": {
            name.removeprefix("OBJ_EVENT_GFX_"): v
            for name, v in gfx.items()
            if not name.startswith("OBJ_EVENT_GFX_VAR_") and name != "OBJ_EVENT_GFX_VARS"
        },
        # ObjectEvent.movementActionId (e.g. MOVEMENT_ACTION_JUMP_2_DOWN, a ledge jump)
        "movement_actions": {name.removeprefix("MOVEMENT_ACTION_"): v for name, v in actions.items()},
        # frames a step takes, by movement action id
        "step_frames": step_frames(actions),
        "maps": parse_maps(root),
        # struct MapHeader.mapType values, and the ones the game counts as outdoors
        "map_types": {name.removeprefix("MAP_TYPE_"): v for name, v in map_types.items()},
        "outdoor_map_types": parse_outdoor_map_types(root / "src/overworld.c", map_types),
        "start_menu_actions": start_labels,
        "start_menu_callbacks": start_callbacks,
        "yes_no": strings["gText_YesNo"].split("\\n"),
        # the save dialog's info window (ShowSaveInfoWindow): its row labels
        "save_info_labels": {
            "player": strings["gText_SavingPlayer"],
            "badges": strings["gText_SavingBadges"],
            "pokedex": strings["gText_SavingPokedex"],
            "time": strings["gText_SavingTime"],
        },
        "map_sections": parse_map_sections(root, strings),
        "map_popup_themes": parse_map_popup_themes(root),
        # Fly's steps (Task_FlyOut and Task_FlyIn's tState)
        "fly_out_steps": parse_task_steps(root, "sFlyOutFieldEffectFuncs"),
        "fly_in_steps": parse_task_steps(root, "sFlyInFieldEffectFuncs"),
        "hoenn_dex": parse_hoenn_dex(root),
        # footprints, tire tracks and ripples (Snapshot::marks)
        "ground_marks": parse_ground_marks(root),
        # bursts of water, dust and leaves (Snapshot::effects)
        "effects": parse_effects(root),
        # the clouds in still water (Snapshot::clouds)
        "clouds": parse_clouds(root),
        # the weather on the field (Snapshot::weather)
        "weather": parse_weather(root),
        # the Pokémon the player surfs on (Snapshot::surf_mount)
        "surf_mount": parse_surf_mount(root),
        # the berry trees (ObjectInfo::plant)
        "plants": parse_plants(root, syms),
        "buried": parse_buried(root),
        # the icons over people's heads (ObjectInfo::emote)
        "emotes": parse_emotes(root),
        "charmap": {f"{k:02X}": v for k, v in sorted(parse_charmap(root / "charmap.txt").items())},
        "keypad_icons": {f"{k:02X}": v for k, v in sorted(parse_keypad_icons(root / "charmap.txt").items())},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"wrote {args.out}: {len(data['symbols'])} symbols, {len(data['tilesets'])} tilesets, {len(behaviors)} behaviors, "
        f"{len(data['maps'])} maps, {len(data['object_gfx'])} object gfx, {len(data['charmap'])} chars"
    )


if __name__ == "__main__":
    main()
