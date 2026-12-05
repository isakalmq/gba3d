// A semantic snapshot of Emerald's state, read from memory once per frame.
// Mirrors emerald/snapshot.py; struct offsets come from the pokeemerald decomp.
// Coordinates are map coordinates (as in the decomp's map.json), not +7 buffer coords.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

/// <summary>Who may act, and which intents make sense. Exactly one per frame.</summary>
public enum Mode
{
    Overworld,   // player has control (moves with raw input); face/interact accepted
    Script,      // dialogue or cutscene; only text/menu intents accepted
    Menu,        // a menu over the frozen overworld (the start menu): the world stays on screen; choose accepted
    Direct,      // bikes etc.: raw d-pad passthrough, client mirrors
    Screen,      // battle, menus, title...: show the GBA screen, raw buttons
    Transition,  // warps, fades, map loads: nothing accepted, wait
}

public sealed record ObjectInfo(
    int Slot, int LocalId, int GfxId, string Gfx,
    int X, int Y, int PrevX, int PrevY, int Elevation,
    Dir Facing, Dir MovementDir, int MovementType, int TrainerType,
    bool Moving, bool Invisible, bool Offscreen, bool IsPlayer,
    bool Jumping = false);   // mid ledge jump (see SnapshotReader.ReadObject)

public sealed record PlayerInfo(
    int X, int Y, int Elevation, Dir Facing, int Flags,
    bool OnBike, bool Surfing,
    bool Moving,           // mid-step between tiles (tileTransitionState != 0)
    bool Turning,          // turning in place (runningState == TURN_DIRECTION)
    int Behavior,          // metatile behavior under the player
    bool HasRunningShoes, int ObjectSlot,
    int Gender = 0,        // gPlayerAvatar.gender: 0 = MALE (Brendan), 1 = FEMALE (May)
    bool Running = false); // the step in progress (or the last one) is a run, not a walk. Holding B
                           // isn't enough: the game walks where running isn't allowed (indoors, some tiles)

/// <summary>A field message. <paramref name="Full"/> is the whole message, <paramref name="Shown"/>
/// what the game has printed of it so far (pages separated by a blank line, scrolled lines by a
/// newline). <paramref name="Waiting"/>: the printer stopped for A/B at a page or scroll prompt
/// (the game shows its down arrow).</summary>
public sealed record TextInfo(string Full, string Shown, bool Printing, bool Waiting)
{
    /// <summary>What the message box holds now: the last <paramref name="lines"/> lines of the
    /// page being printed. Gen 3 field message boxes hold two lines; a scroll prompt pushes the
    /// top one out. While waiting at a prompt, the page before it.</summary>
    public string Box(int lines = 2)
    {
        string s = Shown;
        if (Waiting) s = s.EndsWith("\n\n") ? s[..^2] : s.EndsWith('\n') ? s[..^1] : s;
        int page = s.LastIndexOf("\n\n", StringComparison.Ordinal);
        if (page >= 0) s = s[(page + 2)..];
        var all = s.Split('\n');
        return string.Join('\n', all.Skip(Math.Max(0, all.Length - lines)));
    }
}

/// <summary>An open menu: <paramref name="Kind"/> is "yesno", "multichoice" or "start"; the
/// cursor runs from <paramref name="Min"/> to <paramref name="Max"/>. <paramref name="Items"/> are
/// the options' labels where the bridge knows them (empty for multichoice menus for now).</summary>
public sealed record MenuInfo(string Kind, int Cursor, int Min, int Max)
{
    public IReadOnlyList<string> Items { get; init; } = Array.Empty<string>();
}

/// <summary>The info window a save dialog shows next to its question: where the player is
/// (<paramref name="Location"/>), then rows of a label and a value (the player's name, badges,
/// Pokédex, play time…). The game colours the values by the player's
/// <paramref name="Gender"/> (0 male, 1 female).</summary>
public sealed record SaveInfo(string Location, IReadOnlyList<SaveInfoRow> Rows, int Gender);

public readonly record struct SaveInfoRow(string Label, string Value);

public sealed record BattleInfo(uint TypeFlags, int Outcome, int ActionCursor, int MoveCursor);

/// <summary>How map coordinates moved when the map changed by a connection: the new map's
/// coordinates are the old map's plus (Dx, Dy).</summary>
public readonly record struct MapShift(int Dx, int Dy);

/// <summary>How far the game has faded its screen to a colour (warps, scripted fades):
/// 0 = not at all, 1 = the screen is that colour. R, G, B are 0-255.</summary>
public readonly record struct ScreenFade(float Amount, byte R, byte G, byte B);

public sealed record Snapshot(
    uint Frame, Mode Mode, string Screen,
    int MapGroup, int MapNum, string MapName,
    PlayerInfo? Player, IReadOnlyList<ObjectInfo> Objects,
    TextInfo? Text, MenuInfo? Menu, BattleInfo? Battle,
    bool FieldLocked, bool ScriptRunning, bool Fading, int MapLayoutId,
    IReadOnlyList<string> Tasks,
    // The overworld is loaded and running (gMain.callback2 == CB2_Overworld), whatever the
    // mode: the map buffer and the objects belong to MapGroup/MapNum. Also true during the
    // intro of a battle's transition, while the field still shows. False while a map
    // loads after a warp (although MapGroup/MapNum already name the new map), in battles
    // and in full-screen menus.
    bool MapLoaded = false,
    // Set on the frame the player walked across a map connection into another map: add it
    // to a position on the old map to get the same place on the new one. Null otherwise,
    // including when a warp changes the map.
    MapShift? MapShift = null,
    // The game's screen fade, for views to mirror over their own picture.
    ScreenFade Fade = default,
    // The window frame the player chose in the options menu, from 0 (Emerald: "Type 1" to
    // "Type 20"). Which of the game's windows it styles is up to the game: in Emerald, menus
    // and yes/no boxes, but not the dialogue box.
    int WindowFrame = 0,
    // The save dialog's info window, while it's shown.
    SaveInfo? SaveInfo = null,
    // While the game reworks the field's picture on its screen (a battle transition's main
    // effect; MapLoaded, TRANSITION), how each screen pixel shows the field, for a client to
    // redo over its own picture of it.
    FieldComposite? FieldComposite = null)
{
    /// <summary>The field as the reader last saw it untouched (scroll, palettes, sprites), to
    /// tell what a transition changed. Carried from snapshot to snapshot; not for clients.</summary>
    internal FieldReference? FieldReference { get; init; }

    public ObjectInfo? ObjectByLocalId(int localId) =>
        Objects.FirstOrDefault(o => o.LocalId == localId && !o.IsPlayer);
}

public static class SnapshotReader
{
    static bool Bit(int v, int n) => ((v >> n) & 1) != 0;

    /// <summary>Main callbacks that run while a map loads, with the screen blacked out. After a
    /// warp: CB2_LoadMap -> CB2_DoChangeMap -> CB2_LoadMap2 (the load itself, one long call that
    /// runs over several frames) -> CB2_Overworld. Cave warps that change the Flash level go
    /// through CB2_ChangeMapMain instead of straight to CB2_LoadMap2. Coming back from a
    /// full-screen menu (bag, party…) or a battle, the field reloads in CB2_ReturnToFieldLocal
    /// (CB2_ReturnToFieldLink when linked), reached through CB2_ReturnToField or, back to the
    /// start menu, CB2_ReturnToFieldWithOpenMenu.</summary>
    static readonly string[] MapLoadCallbacks =
    {
        "CB2_LoadMap", "CB2_DoChangeMap", "CB2_LoadMap2", "CB2_ChangeMapMain",
        "CB2_ReturnToField", "CB2_ReturnToFieldLocal", "CB2_ReturnToFieldLink", "CB2_ReturnToFieldWithOpenMenu",
    };

    /// <summary>An object event. <c>Jumping</c>: its movement action is a two-tile jump (down a
    /// ledge) still under way. The game moves such an object's coordinates one tile when the
    /// jump starts and the second tile halfway through (InitJump, UpdateJumpAnim), so a view
    /// can't tell a jump from two steps by the coordinates alone.</summary>
    public static ObjectInfo? ReadObject(IMemory mem, EmeraldData d, int slot)
    {
        uint b = d.Sym["gObjectEvents"] + (uint)(slot * G.ObjectEventSize);
        int b0 = mem.U8(b);
        if ((b0 & 1) == 0) return null;
        int b1 = mem.U8(b + 1), b2 = mem.U8(b + 2);
        int dirs = mem.U16(b + 0x18);
        int gfx = mem.U8(b + 5);
        bool heldActive = Bit(b0, 6), heldFinished = Bit(b0, 7), singleActive = Bit(b0, 1);
        return new ObjectInfo(
            Slot: slot, LocalId: mem.U8(b + 8), GfxId: gfx,
            Gfx: d.GfxNames.TryGetValue(gfx, out var gn) ? gn : gfx.ToString(),
            X: mem.S16(b + 0x10) - G.MapOffset, Y: mem.S16(b + 0x12) - G.MapOffset,
            PrevX: mem.S16(b + 0x14) - G.MapOffset, PrevY: mem.S16(b + 0x16) - G.MapOffset,
            Elevation: mem.U8(b + 0xB) & 0xF,
            Facing: G.DirFromByte(dirs & 0xF), MovementDir: G.DirFromByte((dirs >> 4) & 0xF),
            MovementType: mem.U8(b + 6), TrainerType: mem.U8(b + 7),
            Moving: (heldActive && !heldFinished) || singleActive,
            Invisible: Bit(b1, 5), Offscreen: Bit(b1, 6), IsPlayer: Bit(b2, 0),
            Jumping: heldActive && !heldFinished && d.LedgeJumps.ContainsKey(mem.U8(b + 0x1C)));
    }

    public static List<uint> ActiveTasks(IMemory mem, EmeraldData d)
    {
        var outp = new List<uint>();
        for (int i = 0; i < G.NumTasks; i++)
        {
            uint b = d.Sym["gTasks"] + (uint)(i * G.TaskSize);
            if (mem.U8(b + 4) != 0) outp.Add(mem.U32(b) & ~1u);
        }
        return outp;
    }

    /// <summary>data[0] of the first active task running <paramref name="func"/> (by convention
    /// the task's step), or -1 if none is running.</summary>
    public static int TaskStep(IMemory mem, EmeraldData d, uint func) => TaskData(mem, d, func, 0) ?? -1;

    /// <summary>data[<paramref name="index"/>] of the first active task running
    /// <paramref name="func"/>, or null if none is running.</summary>
    public static int? TaskData(IMemory mem, EmeraldData d, uint func, int index)
    {
        for (int i = 0; i < G.NumTasks; i++)
        {
            uint b = d.Sym["gTasks"] + (uint)(i * G.TaskSize);
            if (mem.U8(b + 4) != 0 && (mem.U32(b) & ~1u) == func) return mem.S16(b + G.TaskData + (uint)(index * 2));
        }
        return null;
    }

    /// <summary>Whether the dialogue frame is on BG0: its top-left corner tile in BG0's tilemap
    /// buffer (sGpuBgConfigs2[0].tilemap). DrawDialogueFrame puts it there and
    /// ClearDialogWindowAndFrame (HideFieldMessageBox: closemessage, release) clears it.</summary>
    public static bool DialogueFrameShown(IMemory mem, EmeraldData d)
    {
        uint map = mem.U32(d.Sym["sGpuBgConfigs2"] + 4);
        if (map is < 0x02000000 or >= 0x02040000) return false;
        uint at = map + (uint)((d.Const["DLG_FRAME_CORNER_Y"] * 32 + d.Const["DLG_FRAME_CORNER_X"]) * 2);
        int tile = mem.U16(at) & 0x3FF;
        return tile >= d.Const["DLG_FRAME_TILE_FIRST"] && tile < d.Const["DLG_FRAME_TILE_END"];
    }

    /// <summary>The field message, while its box is on screen. sFieldMessageBoxMode says a
    /// message is printing, but the game sets it back to hidden as soon as the text is out
    /// (that's what waitmessage waits for), while the box stays up until the script closes
    /// it, often after waiting for A; so the box counts as open while its frame is drawn.</summary>
    public static TextInfo? ReadText(IMemory mem, EmeraldData d)
    {
        if (mem.U8(d.Sym["sFieldMessageBoxMode"]) == 0 && !DialogueFrameShown(mem, d)) return null;
        uint buf = d.Sym["gStringVar4"];
        var raw = mem.Read(buf, 0x3E8);
        uint printer = d.Sym["sTextPrinters"];   // field messages print in window 0 = printer 0
        bool active = mem.U8(printer + 0x1B) != 0;
        int state = mem.U8(printer + 0x1C);
        uint cur = mem.U32(printer);
        string full = GameText.Decode(raw, d.Charmap);
        string shown = active && cur >= buf && cur < buf + raw.Length
            ? GameText.Decode(raw, d.Charmap, (int)(cur - buf))
            : full;
        // RENDER_STATE_WAIT (1, a wait-for-button code), RENDER_STATE_CLEAR (2, after a page
        // prompt) and RENDER_STATE_SCROLL_START (3, after a scroll prompt) all wait for A/B
        return new TextInfo(full, shown, active, active && state is 1 or 2 or 3);
    }

    /// <summary>The start menu's items (sCurrentStartMenuActions, sNumStartMenuActions action
    /// ids, labelled from the data) and its cursor (sStartMenuCursorPos).</summary>
    static MenuInfo ReadStartMenu(IMemory mem, EmeraldData d, uint sb2)
    {
        int n = Math.Min((int)mem.U8(d.Sym["sNumStartMenuActions"]), 9);
        var actions = mem.Read(d.Sym["sCurrentStartMenuActions"], n);
        string name = sb2 is >= 0x02000000 and < 0x02040000
            ? GameText.Decode(mem.Read(sb2 + (uint)d.Const["SAVEBLOCK2_PLAYER_NAME"], 8), d.Charmap) : "";
        var items = actions.Select(a => a < d.StartMenuActions.Count
            ? d.StartMenuActions[a].Replace("{PLAYER}", name) : $"#{a}").ToList();
        return new MenuInfo("start", mem.U8(d.Sym["sStartMenuCursorPos"]), 0, Math.Max(0, n - 1)) { Items = items };
    }

    static bool Flag(IMemory mem, EmeraldData d, uint sb1, int flag) =>
        Bit(mem.U8(sb1 + (uint)d.Const["SAVEBLOCK1_FLAGS"] + (uint)(flag >> 3)), flag & 7);

    /// <summary>The save dialog's info window, as ShowSaveInfoWindow and BufferSaveMenuText
    /// fill it: the map's region map section name (GetMapNameGeneric), the player's name, the
    /// badge flags set, the Pokédex's caught count once the player has one, and the play time.</summary>
    static SaveInfo ReadSaveInfo(IMemory mem, EmeraldData d, uint sb1, uint sb2)
    {
        var C = d.Const;
        var L = d.SaveInfoLabels;
        int sec = mem.U8(d.Sym["gMapHeader"] + (uint)C["MAPHEADER_REGION_MAP_SECTION"]);
        string location = sec < d.MapSections.Count ? d.MapSections[sec] : "";
        var rows = new List<SaveInfoRow>
        {
            new(L["player"], GameText.Decode(mem.Read(sb2 + (uint)C["SAVEBLOCK2_PLAYER_NAME"], 8), d.Charmap)),
            new(L["badges"], Enumerable.Range(C["FLAG_BADGE01_GET"], C["NUM_BADGES"]).Count(f => Flag(mem, d, sb1, f)).ToString()),
        };
        if (Flag(mem, d, sb1, C["FLAG_SYS_POKEDEX_GET"]))
        {
            // GetSetPokedexFlag(FLAG_GET_CAUGHT): the owned bit, which counts only while all
            // three copies of the seen bit agree with it
            uint dex = sb2 + (uint)C["SAVEBLOCK2_POKEDEX"];
            int n = C["NUM_DEX_FLAG_BYTES"];
            var owned = mem.Read(dex + 0x10, n);
            var seen = mem.Read(dex + 0x44, n);
            var seen1 = mem.Read(sb1 + (uint)C["SAVEBLOCK1_SEEN1"], n);
            var seen2 = mem.Read(sb1 + (uint)C["SAVEBLOCK1_SEEN2"], n);
            bool Caught(int national)
            {
                int i = (national - 1) >> 3, m = 1 << ((national - 1) & 7);
                return (owned[i] & m) != 0 && (seen[i] & m) != 0 && (seen1[i] & m) != 0 && (seen2[i] & m) != 0;
            }
            int natVar = C["VAR_NATIONAL_DEX"] - 0x4000;
            bool national = mem.U8(dex + 2) == C["NATIONAL_DEX_MAGIC"]
                && mem.U16(sb1 + (uint)C["SAVEBLOCK1_VARS"] + (uint)(natVar * 2)) == C["NATIONAL_DEX_VAR_VALUE"]
                && Flag(mem, d, sb1, C["FLAG_SYS_NATIONAL_DEX"]);
            int caught = national
                ? Enumerable.Range(1, C["NATIONAL_DEX_COUNT"]).Count(Caught)
                : d.RegionalDex.Count(Caught);
            rows.Add(new(L["pokedex"], caught.ToString()));
        }
        int hours = mem.U16(sb2 + (uint)C["SAVEBLOCK2_PLAY_TIME_HOURS"]), minutes = mem.U8(sb2 + (uint)C["SAVEBLOCK2_PLAY_TIME_MINUTES"]);
        rows.Add(new(L["time"], $"{hours}:{minutes:00}"));
        return new SaveInfo(location, rows, mem.U8(sb2 + (uint)C["SAVEBLOCK2_PLAYER_GENDER"]));
    }

    /// <summary>Whether the game had finished its work for the frame when the frame ended.
    /// Its main loop ends in WaitForVBlank, which clears INTR_FLAG_VBLANK in gMain.intrCheck
    /// (+0x1C) and spins until the VBlank interrupt sets it again; a frame ends as VBlank
    /// starts, before that interrupt is handled. So the bit is clear when the game was waiting
    /// for the frame to end, and still set from the frame before when it was busy, e.g.
    /// loading the next map, with its memory half updated.</summary>
    public static bool FrameFinished(IMemory mem, EmeraldData d) => (mem.U16(d.Sym["gMain"] + 0x1C) & 1) == 0;

    /// <summary>Walking across a connection loads the next map in the middle of the
    /// overworld loop (CameraMove -> LoadMapFromCameraTransition) and moves every object by
    /// the same amount; gCamera (struct Camera: active:1, s32 x at +4, s32 y at +8) holds
    /// old minus new. Only a map change between two loaded snapshots is a connection: a warp
    /// always goes through the map-load callbacks, and gCamera.active stays set until the
    /// player next moves a tile.</summary>
    static MapShift? ReadMapShift(IMemory mem, EmeraldData d, Snapshot? prev, bool loaded, int group, int num)
    {
        if (prev is not { MapLoaded: true } || !loaded || (prev.MapGroup, prev.MapNum) == (group, num)) return null;
        uint cam = d.Sym["gCamera"];
        if ((mem.U8(cam) & 1) == 0) return null;
        return new MapShift(-(int)mem.U32(cam + 4), -(int)mem.U32(cam + 8));
    }

    /// <summary>The screen fade from gPaletteFade (struct PaletteFadeControl: u32 selected
    /// palettes; at +4 a u16 of delayCounter:6, y:5, targetY:5; at +6 blendColor:15, active:1;
    /// at +8 mode in bits 8-9). A normal fade blends the selected palettes y/16 of the way to
    /// blendColor. A fade of the whole screen selects every background palette; when it reaches
    /// its target the game clears the selection but leaves the palettes at y until the next
    /// fade, so an empty selection still counts. While a map loads the screen is blank.</summary>
    static ScreenFade ReadFade(IMemory mem, EmeraldData d, bool loaded, bool loadingMap, Snapshot? prev)
    {
        if (loadingMap)
            return prev?.Fade is { Amount: > 0 } f ? f with { Amount = 1 } : new ScreenFade(1, 0, 0, 0);
        if (!loaded) return default;   // battles and menus: the client shows the GBA screen
        uint a = d.Sym["gPaletteFade"];
        uint selected = mem.U32(a);
        int y = (mem.U16(a + 4) >> 6) & 31, color = mem.U16(a + 6) & 0x7FFF, mode = (mem.U16(a + 8) >> 8) & 3;
        if (mode != 0 || y == 0 || (selected != 0 && (selected & 0xFFFF) != 0xFFFF)) return default;
        return new ScreenFade(Math.Min(y, 16) / 16f, C(color & 31), C((color >> 5) & 31), C((color >> 10) & 31));
    }

    static byte C(int v) => (byte)(v * 255 / 31);

    /// <summary>What the battle transitions' HBlank handlers (gMain.hblankCallback, src/
    /// battle_transition.c) write after each line: BG1-3's horizontal (Swirl, Slice) or vertical
    /// (Shuffle, Ripple) scroll, BLDY (WhiteBarsFade) or BG0's vertical scroll (FrontierLogoWave)
    /// from gScanlineEffectRegBuffers[1][VCOUNT]; BG0's horizontal scroll from sTransitionData's
    /// BG0HOFS_Lower (+0x18) above the middle line and BG0HOFS_Upper (+0x1A) below (Mugshots).
    /// The rest of their work goes through HBlank DMA, which the video model reads itself.</summary>
    static Func<int, IEnumerable<(int Reg, ushort Value)>>? HBlankWrites(IMemory mem, EmeraldData d)
    {
        var S = d.Sym;
        uint cb = mem.U32(S["gMain"] + 0x10) & ~1u;
        if (cb == 0) return null;
        uint buf = S["gScanlineEffectRegBuffers"] + 0x3C0 * 2;   // [1]
        ushort Buf(int line) => mem.U16(buf + (uint)(2 * line));
        (int, ushort)[] All(int line, params int[] regs) => regs.Select(r => (r, Buf(line))).ToArray();
        int[] hofs = { Gba.BgHofs(1), Gba.BgHofs(2), Gba.BgHofs(3) }, vofs = { Gba.BgVofs(1), Gba.BgVofs(2), Gba.BgVofs(3) };
        if (cb == S["HBlankCB_Swirl"] || cb == S["HBlankCB_Slice"]) return line => All(line, hofs);
        if (cb == S["HBlankCB_Shuffle"] || cb == S["HBlankCB_Ripple"]) return line => All(line, vofs);
        if (cb == S["HBlankCB_WhiteBarsFade"]) return line => All(line, Gba.BLDY);
        if (cb == S["HBlankCB_FrontierLogoWave"]) return line => All(line, Gba.BG0VOFS);
        if (cb == S["HBlankCB_Mugshots"])
        {
            uint td = mem.U32(S["sTransitionData"]);
            if (td is < 0x02000000 or >= 0x02040000) return null;
            ushort lower = mem.U16(td + 0x18), upper = mem.U16(td + 0x1A);
            return line => new[] { (Gba.BG0HOFS, line < Gba.Height / 2 ? lower : upper) };
        }
        return null;
    }

    /// <summary>The grey flashes that open a battle's transition: Task_BattleTransition_Intro
    /// blends every palette tBlend/16 (data[7]) of the way to RGB(11, 11, 11) with BlendPalettes,
    /// not through gPaletteFade.</summary>
    static ScreenFade ReadBattleIntroFade(IMemory mem, EmeraldData d)
    {
        int blend = TaskData(mem, d, d.Sym["Task_BattleTransition_Intro"], 7) ?? 0;
        return blend <= 0 ? default : new ScreenFade(Math.Min(blend, 16) / 16f, C(11), C(11), C(11));
    }

    /// <param name="prev">The previous snapshot, if any; fields that describe a change
    /// (<see cref="Snapshot.MapShift"/>) need it.</param>
    public static Snapshot Read(IMemory mem, EmeraldData d, uint frame = 0, Snapshot? prev = null)
    {
        var S = d.Sym;
        uint cb2 = mem.U32(S["gMain"] + 4) & ~1u;
        var tasks = ActiveTasks(mem, d);
        uint sb1 = mem.U32(S["gSaveBlock1Ptr"]);
        bool inWram = sb1 is >= 0x02000000 and < 0x02040000;
        uint sb2 = mem.U32(S["gSaveBlock2Ptr"]);
        int windowFrame = sb2 is >= 0x02000000 and < 0x02040000
            ? (mem.U16(sb2 + (uint)d.Const["SAVEBLOCK2_OPTIONS"]) >> 3) & 0x1F : 0;
        int group = inWram ? mem.U8(sb1 + 4) : 0, num = inWram ? mem.U8(sb1 + 5) : 0;
        bool fieldLocked = mem.U8(S["sLockFieldControls"]) != 0;
        bool scriptRunning = mem.U8(S["sGlobalScriptContextStatus"]) != G.ScriptContextShutdown;
        bool fading = Bit(mem.U8(S["gPaletteFade"] + 7), 7);
        bool inOverworld = cb2 == S["CB2_Overworld"];
        bool loadingMap = MapLoadCallbacks.Any(n => S[n] == cb2);
        // A battle starting: BattleTransition_StartOnField runs the field on CB2_OverworldBasic
        // and starts Task_BattleTransition. Its steps 0-1 run the intro, which flashes the field
        // grey; step 2 starts the main effect (a wipe, swirl, mugshot…) that ends in black.
        // Through the intro the field still shows as it was, so it counts as the overworld
        // (TRANSITION). So does the main effect, until the battle takes over: the snapshot says
        // how the game's screen reworks the field (FieldComposite), from its video state
        // against the field as it was last seen untouched (FieldReference, taken on every
        // overworld frame). Without that reference (a state loaded mid-transition) it's SCREEN.
        int transitionStep = cb2 == S["CB2_OverworldBasic"] ? TaskStep(mem, d, S["Task_BattleTransition"]) : -1;
        bool battleIntro = transitionStep is 0 or 1;
        var reference = inOverworld ? FieldReference.Capture(mem, d.Const["FIELD_BG_PALETTES"]) : prev?.FieldReference;
        var composite = transitionStep >= 2 && reference != null
            ? GbaCompositor.Compose(mem, ScanlineRegisters.Read(mem, HBlankWrites(mem, d)), reference, d.Const["FIELD_BGS"], d.Const["FIELD_BG_PALETTES"])
            : null;
        bool fieldShown = inOverworld || battleIntro || composite != null;

        PlayerInfo? player = null;
        var objects = new List<ObjectInfo>();
        if (fieldShown || cb2 == S["BattleMainCB2"])
        {
            for (int slot = 0; slot < G.ObjectEventsCount; slot++)
                if (ReadObject(mem, d, slot) is { } o) objects.Add(o);
            uint pa = S["gPlayerAvatar"];
            int pslot = mem.U8(pa + 5);
            var po = objects.FirstOrDefault(o => o.Slot == pslot);
            if (po is { IsPlayer: true })
            {
                int flags = mem.U8(pa);
                uint ob = S["gObjectEvents"] + (uint)(pslot * G.ObjectEventSize);
                int dash = d.Const["FLAG_SYS_B_DASH"];
                bool shoes = inWram && Bit(mem.U8(sb1 + (uint)d.Const["SAVEBLOCK1_FLAGS"] + (uint)(dash >> 3)), dash & 7);
                player = new PlayerInfo(
                    po.X, po.Y, po.Elevation, po.Facing, flags,
                    OnBike: (flags & (G.AvatarMachBike | G.AvatarAcroBike)) != 0,
                    Surfing: (flags & G.AvatarSurfing) != 0,
                    Moving: mem.U8(pa + 3) != 0,
                    Turning: mem.U8(pa + 2) == 1,
                    Behavior: mem.U8(ob + 0x1E),
                    HasRunningShoes: shoes, ObjectSlot: pslot,
                    Gender: mem.U8(pa + 7),
                    Running: (flags & G.AvatarDash) != 0);
            }
        }

        var text = fieldShown ? ReadText(mem, d) : null;
        MenuInfo? menu = null;
        foreach (var (kind, fn) in new[] { ("yesno", "Task_HandleYesNoInput"), ("multichoice", "Task_HandleMultichoiceInput") })
        {
            if (!tasks.Contains(S[fn])) continue;
            uint m = S["sMenu"];
            menu = new MenuInfo(kind, (sbyte)mem.U8(m + 2), (sbyte)mem.U8(m + 3), (sbyte)mem.U8(m + 4))
                { Items = kind == "yesno" ? d.YesNo : Array.Empty<string>() };
        }
        // The start menu: StartMenuTask builds and draws it, a step a frame, then switches to
        // Task_ShowStartMenu. That sets gMenuCallback = HandleStartMenuInput on its first frame
        // (step 0) and from then on runs it: HandleStartMenuInput while the list takes input,
        // an item's callback (such as the save dialog's) once one is chosen. On step 0
        // gMenuCallback still holds the last menu's callback, so that frame counts as open too.
        bool startMenuBuilding = inOverworld && tasks.Contains(S["StartMenuTask"]);
        int showStep = inOverworld ? TaskStep(mem, d, S["Task_ShowStartMenu"]) : -1;
        bool startMenuTask = showStep >= 0;
        uint menuCallback = mem.U32(S["gMenuCallback"]) & ~1u;
        bool startMenuOpen = startMenuTask && (showStep == 0 || menuCallback == S["HandleStartMenuInput"]);
        // A chosen item: HandleStartMenuInput puts the item's callback in gMenuCallback (and
        // fades out for those with a screen of their own); the menu stays on the GBA screen
        // until that callback runs, a frame later for EXIT, after the fade for the others.
        bool startMenuChosen = startMenuTask && !startMenuOpen && d.StartMenuCallbacks.Contains(menuCallback);
        // SAVE: StartMenuSaveCallback (the chosen item) -> SaveStartCallback -> SaveCallback,
        // which runs the dialog's step in sSaveDialogCallback each frame. Its first step,
        // SaveConfirmSaveCallback, takes the start menu down and puts up the info window and the
        // question; the menu stays until then. The dialog is a message box over the field (with
        // a yes/no menu at the questions) until SaveCallback ends: back to the start menu on
        // NO (HandleStartMenuInput), or closing it once the game is saved.
        // (On the start menu's first frame gMenuCallback may still hold SaveCallback from the
        // last save: that's the menu.)
        uint saveStep = mem.U32(S["sSaveDialogCallback"]) & ~1u;
        bool saveStarting = startMenuTask && !startMenuOpen && (menuCallback == S["SaveStartCallback"]
            || (menuCallback == S["SaveCallback"] && saveStep == S["SaveConfirmSaveCallback"]));
        bool saveDialog = startMenuTask && !startMenuOpen && menuCallback == S["SaveCallback"] && !saveStarting;
        startMenuChosen |= saveStarting;
        // back from a screen it opened (bag, party…), the start menu is drawn as the field fades
        // in, and takes input once the fade is done (TRANSITION until then)
        bool startMenuFading = inOverworld && tasks.Contains(S["Task_WaitForFadeShowStartMenu"]);
        if (startMenuOpen || startMenuFading || startMenuChosen) menu = ReadStartMenu(mem, d, inWram ? mem.U32(S["gSaveBlock2Ptr"]) : 0);
        if (saveDialog && (saveStep == S["SaveConfirmInputCallback"] || saveStep == S["SaveOverwriteInputCallback"]))
        {
            // DisplayYesNoMenuDefaultYes / WithDefault: a yes/no menu without a task of its own
            uint m = S["sMenu"];
            menu = new MenuInfo("yesno", (sbyte)mem.U8(m + 2), (sbyte)mem.U8(m + 3), (sbyte)mem.U8(m + 4)) { Items = d.YesNo };
        }
        var saveInfo = saveDialog && inWram && sb2 is >= 0x02000000 and < 0x02040000 ? ReadSaveInfo(mem, d, sb1, sb2) : null;
        BattleInfo? battle = cb2 == S["BattleMainCB2"]
            ? new BattleInfo(mem.U32(S["gBattleTypeFlags"]), mem.U8(S["gBattleOutcome"]),
                             mem.U8(S["gActionSelectionCursor"]), mem.U8(S["gMoveSelectionCursor"]))
            : null;

        string screen = d.CodeName(cb2);
        Mode mode;
        if (inOverworld)
        {
            if (startMenuOpen) { mode = Mode.Menu; screen = "start_menu"; }
            else if (startMenuFading || startMenuChosen) { mode = Mode.Transition; screen = "start_menu"; }
            else if (saveDialog) { mode = Mode.Script; screen = "save"; }
            else if (fading) mode = Mode.Transition;
            else if (startMenuTask) { mode = Mode.Screen; screen = "start_menu"; }
            else if (startMenuBuilding) { mode = Mode.Transition; screen = "start_menu"; }
            else if (!fieldLocked) mode = player is { OnBike: true } ? Mode.Direct : Mode.Overworld;
            else if (scriptRunning || text != null || menu != null) mode = Mode.Script;
            else mode = Mode.Transition;
        }
        else if (loadingMap || battleIntro || composite != null) mode = Mode.Transition;
        else mode = Mode.Screen;

        return new Snapshot(frame, mode, screen, group, num, d.MapName(group, num), player, objects,
            text, menu, battle, fieldLocked, scriptRunning, fading, mem.U16(S["gMapHeader"] + 0x12),
            tasks.Select(d.CodeName).ToList(), MapLoaded: fieldShown,
            MapShift: ReadMapShift(mem, d, prev, fieldShown, group, num),
            Fade: battleIntro ? ReadBattleIntroFade(mem, d) : ReadFade(mem, d, inOverworld, loadingMap, prev),
            WindowFrame: windowFrame, SaveInfo: saveInfo, FieldComposite: composite)
        { FieldReference = reference };
    }
}
