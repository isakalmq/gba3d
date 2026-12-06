// A tiny stand-in for Pokémon Emerald, for tests and the demo (no ROM needed).
// Port of emerald/fake.py. It lays out memory exactly where and how the real game does
// (symbol addresses and struct layouts from bpee.json and the decomp) and simulates just
// enough of the overworld: grid walking with turn-in-place, running, ledge jumps, elevation,
// NPCs (optionally wandering), message boxes, a yes/no menu, a step trigger, a wild
// encounter tile, a north map connection, and door and exit-mat warps that go through the
// game's fades and map-load callbacks.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

public sealed record FakeNpc(int LocalId, int X, int Y, int Gfx = 7, string Text = "Hello there!",
                             bool YesNo = false, Dir Facing = Dir.South, bool Wander = false);

/// <summary>A warp event: it takes the player to (X, Y) on <paramref name="To"/>.</summary>
public sealed record FakeWarp(FakeMapSpec To, int X, int Y);

public sealed class FakeMapSpec
{
    public required string[] Rows { get; init; }
    public int Group { get; init; }
    public int Num { get; init; } = 9;   // LITTLEROOT_TOWN
    public List<FakeNpc> Npcs { get; init; } = new();
    public Dictionary<(int x, int y), string> Triggers { get; init; } = new();
    public FakeMapSpec? North { get; init; }
    /// <summary>Littleroot houses, stamped over the rows with the real metatile ids
    /// (FakeBlocks.HouseDoorRight, or HouseDoorLeft when mirrored) at their top-left tile.
    /// The rows still give each tile's collision.</summary>
    public List<(int x, int y, bool mirrored)> Houses { get; init; } = new();
    /// <summary>Professor Birch's lab, stamped the same way (FakeBlocks.BirchsLab) at its top-left tile.</summary>
    public List<(int x, int y)> Labs { get; init; } = new();
    /// <summary>Other buildings by kind (a Pokémon Center, a Mart, Oldale's house), stamped the
    /// same way with their block (FakeBlocks.Of).</summary>
    public List<(FeatureKind kind, int x, int y)> Buildings { get; init; } = new();
    /// <summary>Warps by tile, as in the real game: a door (MB_ANIMATED_DOOR) is entered by
    /// walking up into it from the tile below, an exit mat (MB_SOUTH_ARROW_WARP) by standing on
    /// it and walking down, stairs up (MB_NORTH_ARROW_WARP) by standing on them and walking up.</summary>
    public Dictionary<(int x, int y), FakeWarp> Warps { get; init; } = new();
    /// <summary>A building's inside: the Building tileset is the primary tileset (so there are
    /// no trees or flowers) and the border is dark and impassable instead of forest.</summary>
    public bool Indoor { get; init; }
    /// <summary>The real layout this map is (its symbol without "_Layout", Route101), so its
    /// height map (bridge/data/heights) is the real one's; null for a hand-drawn map.</summary>
    public string? Layout { get; init; }
}

/// <summary>The real metatiles of the buildings the fake maps have (Littleroot's, Oldale's and
/// every town's Pokémon Center and Mart), by row, as the game's layouts lay them out. The fake
/// stamps them over its rows, so the bridge finds these buildings as in the real game.</summary>
public static class FakeBlocks
{
    /// <summary>Brendan's house in Littleroot (door in column 3 of the bottom row), by row;
    /// HouseDoorLeft is May's, its mirror image.</summary>
    public static readonly int[,] HouseDoorRight =
    {
        { 0x208, 0x209, 0x209, 0x209, 0x20A },
        { 0x210, 0x211, 0x211, 0x211, 0x212 },
        { 0x218, 0x219, 0x219, 0x219, 0x21A },
        { 0x222, 0x232, 0x230, 0x240, 0x221 },
        { 0x22A, 0x23A, 0x238, 0x248, 0x229 },
    };
    public static readonly int[,] HouseDoorLeft =
    {
        { 0x208, 0x209, 0x209, 0x209, 0x20A },
        { 0x210, 0x211, 0x211, 0x211, 0x212 },
        { 0x218, 0x219, 0x219, 0x219, 0x21A },
        { 0x220, 0x240, 0x231, 0x232, 0x223 },
        { 0x228, 0x248, 0x239, 0x23A, 0x22B },
    };

    /// <summary>Professor Birch's lab (columns 3-9, rows 12-16 of Littleroot): the roof row with
    /// the top of its vent, two more rows of roof, then the wall with the door in column 4 of
    /// the bottom row.</summary>
    public static readonly int[,] BirchsLab =
    {
        { 0x20C, 0x242, 0x243, 0x20D, 0x20D, 0x20D, 0x20E },
        { 0x214, 0x24A, 0x24B, 0x215, 0x215, 0x215, 0x216 },
        { 0x214, 0x215, 0x215, 0x215, 0x215, 0x215, 0x216 },
        { 0x21E, 0x20F, 0x20F, 0x22C, 0x241, 0x22D, 0x21F },
        { 0x226, 0x217, 0x217, 0x234, 0x249, 0x235, 0x227 },
    };

    /// <summary>The Pokémon Center on grass (General tileset): roof row, two rows of roof and
    /// wall, then the wall with the door in column 1.</summary>
    public static readonly int[,] PokemonCenter =
    {
        { 0x048, 0x049, 0x04A, 0x04B },
        { 0x050, 0x051, 0x052, 0x053 },
        { 0x058, 0x059, 0x05A, 0x05B },
        { 0x060, 0x061, 0x062, 0x063 },
    };

    /// <summary>The Poké Mart on grass, laid out like the Pokémon Center (its bottom-left
    /// corner is the Pokémon Center's, as in Oldale).</summary>
    public static readonly int[,] Mart =
    {
        { 0x028, 0x029, 0x029, 0x02B },
        { 0x030, 0x031, 0x032, 0x033 },
        { 0x038, 0x039, 0x03A, 0x03B },
        { 0x060, 0x041, 0x042, 0x043 },
    };

    /// <summary>Oldale Town's two houses (Petalburg tileset 0x26C-0x28F, door 0x287 in column 1).</summary>
    public static readonly int[,] OldaleHouse =
    {
        { 0x26C, 0x26D, 0x26D, 0x26E },
        { 0x274, 0x275, 0x275, 0x276 },
        { 0x27C, 0x27F, 0x27D, 0x27E },
        { 0x284, 0x287, 0x28F, 0x286 },
    };

    public static int[,] Of(FeatureKind kind) => kind switch
    {
        FeatureKind.House => HouseDoorRight,
        FeatureKind.Lab => BirchsLab,
        FeatureKind.PokemonCenter => PokemonCenter,
        FeatureKind.Mart => Mart,
        FeatureKind.OldaleHouse => OldaleHouse,
        _ => throw new ArgumentException($"no block for {kind}"),
    };
}

public sealed class FakeEmerald : ICore
{
    const uint Ewram = 0x02000000, Iwram = 0x03000000, Rom = 0x08000000;
    const uint Bg0Map = 0x02010000;   // BG0's tilemap buffer (the game allocates it on its heap)
    const uint Sb1 = 0x02025A00, Sb2 = 0x02024A54, MapBuf = 0x02032000;
    const uint RomLayout = 0x08100000, RomTilesetS = 0x08100200, RomAttrP = 0x08101000, RomAttrS = 0x08102000;
    const uint RomBorder = 0x08100400;
    const uint RomLayoutIndoor = 0x08100800, RomBorderIndoor = 0x08100880, RomTilesetB = 0x08100900, RomAttrB = 0x08103000;
    // Metatile ids as in the General tileset (the real primary tileset of outdoor maps), so
    // MapFeatures sees trees, flowers and signs exactly as it would in the real game.
    public const int MtFloor = 0x001, MtSign = 0x003, MtFlowers = 0x004, MtGrass = 0x00D, MtWater = 0x012;
    // ledges, as in the General tileset (data/tilesets/primary/general): a south ledge and its
    // left and right ends, west and east ledges, the outside corners (they can't be jumped)
    // and the inside corners (plain blocked tiles)
    public const int MtLedgeS = 0x087, MtLedgeSLeftEnd = 0x0D5, MtLedgeSRightEnd = 0x0D6, MtLedgeW = 0x085, MtLedgeE = 0x086;
    public const int MtLedgeCornerSW = 0x08D, MtLedgeCornerSE = 0x08E, MtLedgeInnerSE = 0x06E, MtLedgeInnerSW = 0x06F;
    public const int MtWall = 0x210;   // a secondary-tileset id (buildings)
    public const int MtDoor = 0x248;   // the door of Littleroot's houses (secondary tileset)
    // Indoor maps use the Building tileset as primary: floor, wall, and the exit mat.
    // Route 101's pale path (General tileset), its edges laid out like a numeric keypad: 7 the
    // top-left corner, 5 the middle, 3 the bottom-right corner; and the dirt in front of
    // Littleroot's doors (Petalburg tileset)
    public const int MtPathTL = 0x1D0, MtPathT = 0x1D1, MtPathTR = 0x1D2, MtPathL = 0x1D8, MtPath = 0x1D9, MtPathR = 0x1DA,
        MtPathBL = 0x1E0, MtPathB = 0x1E1, MtPathBR = 0x1E2, MtDoorstep = 0x201;
    public const int MtIndoorFloor = 0x00A, MtIndoorWall = 0x00B, MtMat = 0x00C, MtStairs = 0x00D;

    // Map legend. Trees are 2x2: canopy "tu" over trunk "TU"; "PQ" is a trunk with the next
    // tree's canopy drawn over it (packed forest); "nm" is canopy the player walks behind;
    // "h" is a building's roof the player walks behind (the top row of a house). "1"-"9" are
    // the path (as on a keypad: "5" its middle, "7" its top-left corner), "d" a doorstep. Ledges: "v" a
    // south ledge, "[" and "]" its ends, "<" and ">" west and east ledges, "K" and "J" the
    // outside corners (south-east, south-west), "k" and "j" the inside corners. Indoors,
    // "_" is floor, "=" wall (or furniture), "W" the exit mat and "S" stairs.
    static readonly Dictionary<char, (int mt, int col, int elev)> Legend = new()
    {
        ['.'] = (MtFloor, 0, 3), ['#'] = (MtWall, 1, 3), ['h'] = (MtWall, 0, 3), ['g'] = (MtGrass, 0, 3), ['E'] = (MtGrass, 0, 3),
        ['v'] = (MtLedgeS, 1, 0), ['['] = (MtLedgeSLeftEnd, 1, 0), [']'] = (MtLedgeSRightEnd, 1, 0),
        ['<'] = (MtLedgeW, 1, 0), ['>'] = (MtLedgeE, 1, 0), ['K'] = (MtLedgeCornerSE, 1, 0), ['J'] = (MtLedgeCornerSW, 1, 0),
        ['k'] = (MtLedgeInnerSE, 1, 0), ['j'] = (MtLedgeInnerSW, 1, 0), ['~'] = (MtWater, 0, 1), ['f'] = (MtFlowers, 0, 3), ['s'] = (MtSign, 1, 3),
        ['t'] = (0x1D4, 1, 3), ['u'] = (0x1D5, 1, 3), ['T'] = (0x1DC, 1, 3), ['U'] = (0x1DD, 1, 3),
        ['P'] = (0x1E4, 1, 3), ['Q'] = (0x1E5, 1, 3), ['n'] = (0x1CE, 0, 3), ['m'] = (0x1CF, 0, 3),
        ['7'] = (MtPathTL, 0, 3), ['8'] = (MtPathT, 0, 3), ['9'] = (MtPathTR, 0, 3), ['4'] = (MtPathL, 0, 3),
        ['5'] = (MtPath, 0, 3), ['6'] = (MtPathR, 0, 3), ['1'] = (MtPathBL, 0, 3), ['2'] = (MtPathB, 0, 3),
        ['3'] = (MtPathBR, 0, 3), ['d'] = (MtDoorstep, 0, 3),
        ['_'] = (MtIndoorFloor, 0, 3), ['='] = (MtIndoorWall, 1, 3), ['W'] = (MtMat, 0, 3), ['S'] = (MtStairs, 0, 3),
    };

    readonly byte[] _ewram = new byte[0x40000], _iwram = new byte[0x8000], _rom = new byte[0x400000];
    readonly byte[] _io = new byte[Gba.IoSize], _palette = new byte[0x400], _vram = new byte[0x18000], _oam = new byte[0x400];
    readonly EmeraldData _d;
    readonly IReadOnlyDictionary<string, uint> S;
    uint _keys, _prevKeys;
    FakeMapSpec _spec = null!;
    int _bw, _bh, _stepFrames, _turnFrames;
    Dir? _jump;   // the player is jumping down a ledge this way
    readonly int[] _npcStep = new int[G.ObjectEventsCount];
    bool _menuPending;
    HashSet<(int, int)> _encounterTiles = new();
    uint _rng = 12345;
    IEnumerator<bool>? _sequence;   // a multi-frame game sequence (a warp), stepped once per frame
    bool _finished;                 // the game finished this frame's work (see RunFrame)
    bool _fadeToggle;
    int _fadeFinishing;

    public uint Frame { get; private set; }
    public int? MenuResult { get; private set; }
    public List<int> Talked { get; } = new();
    public int Encounters { get; private set; }

    /// <summary>The window frame chosen in the options menu (0-19: "Type 1" to "Type 20"),
    /// in SaveBlock2's option bits as the game keeps it.</summary>
    public int WindowFrame
    {
        get => (U16(Sb2 + (uint)_d.Const["SAVEBLOCK2_OPTIONS"]) >> 3) & 0x1F;
        set
        {
            uint a = Sb2 + (uint)_d.Const["SAVEBLOCK2_OPTIONS"];
            W16(a, (U16(a) & ~(0x1F << 3)) | (value & 0x1F) << 3);
        }
    }

    public FakeEmerald(FakeMapSpec spec, (int x, int y) start, bool runningShoes = true, int gender = 0)
    {
        _d = EmeraldData.Load();
        S = _d.Sym;
        WriteStatic(runningShoes);
        LoadMap(spec, start);
        W8(S["gPlayerAvatar"] + 7, gender);
        W8(Sb2 + (uint)_d.Const["SAVEBLOCK2_PLAYER_GENDER"], gender);
        PlayerName = gender == 0 ? "BRENDAN" : "MAY";
    }

    /// <summary>The player's name, in SaveBlock2 as the game keeps it (up to 7 characters).</summary>
    public string PlayerName
    {
        get => GameText.Decode(Read(Sb2 + (uint)_d.Const["SAVEBLOCK2_PLAYER_NAME"], 8), _d.Charmap);
        set
        {
            var enc = GameText.Encode(value.Length > 7 ? value[..7] : value, _d);
            var buf = new byte[8];
            Array.Fill(buf, (byte)0xFF);
            enc.AsSpan(0, enc.Length - 1).CopyTo(buf);
            Write(Sb2 + (uint)_d.Const["SAVEBLOCK2_PLAYER_NAME"], buf);
        }
    }

    uint _fresh;   // buttons newly pressed this frame, for sequences that wait for one

    /// <summary>Sets or clears an event flag in SaveBlock1.</summary>
    public void SetFlag(int flag, bool on = true)
    {
        uint a = Sb1 + (uint)_d.Const["SAVEBLOCK1_FLAGS"] + (uint)(flag >> 3);
        W8(a, on ? U8(a) | 1 << (flag & 7) : U8(a) & ~(1 << (flag & 7)));
    }

    /// <summary>The play time, in SaveBlock2 (the game counts it in the field each frame; the fake doesn't).</summary>
    public (int Hours, int Minutes) PlayTime
    {
        get => (U16(Sb2 + (uint)_d.Const["SAVEBLOCK2_PLAY_TIME_HOURS"]), U8(Sb2 + (uint)_d.Const["SAVEBLOCK2_PLAY_TIME_MINUTES"]));
        set
        {
            W16(Sb2 + (uint)_d.Const["SAVEBLOCK2_PLAY_TIME_HOURS"], value.Hours);
            W8(Sb2 + (uint)_d.Const["SAVEBLOCK2_PLAY_TIME_MINUTES"], value.Minutes);
        }
    }

    /// <summary>Marks a species (by national dex number) seen and caught, as
    /// GetSetPokedexFlag(FLAG_SET_SEEN / FLAG_SET_CAUGHT) do.</summary>
    public void SetCaught(int national)
    {
        uint i = (uint)((national - 1) >> 3);
        int m = 1 << ((national - 1) & 7);
        uint dex = Sb2 + (uint)_d.Const["SAVEBLOCK2_POKEDEX"];
        foreach (uint a in new[] { dex + 0x10 + i, dex + 0x44 + i, Sb1 + (uint)_d.Const["SAVEBLOCK1_SEEN1"] + i, Sb1 + (uint)_d.Const["SAVEBLOCK1_SEEN2"] + i })
            W8(a, U8(a) | m);
    }

    /// <summary>How many times the player saved.</summary>
    public int Saves { get; private set; }

    // -- the start menu ---------------------------------------------------------------
    // As the game runs it: Task_ShowStartMenu (here in task slot 1; slot 0 is the yes/no
    // menu) calls gMenuCallback, HandleStartMenuInput while the list takes input. The items
    // are action ids (MENU_ACTION_*): the fake's are an early game's, before the Pokédex
    // and PokéNav. Up/Down move the cursor with wrap-around, B or Start close the menu, A on
    // EXIT closes it, and A on BAG opens a stand-in bag screen that B leaves, back to the
    // start menu the way the game comes back (OpenBag). The fake has no screens behind the
    // other items, so A on them does nothing.
    static readonly byte[] StartMenuItems = { 1, 2, 4, 5, 6, 7 };   // POKéMON BAG {PLAYER} SAVE OPTION EXIT
    const byte ActionBag = 2, ActionSave = 5, ActionExit = 7;
    uint StartTask => S["gTasks"] + G.TaskSize;
    public bool StartMenuOpen => U8(StartTask + 4) != 0;

    /// <summary>Start, as the game opens the menu: ShowStartMenu locks the field and creates
    /// StartMenuTask, which builds the list and draws it a step a frame, then switches to
    /// Task_ShowStartMenu. Its first frame (step 0) sets gMenuCallback = HandleStartMenuInput,
    /// which until then still holds the last menu's callback; from the next it runs it.</summary>
    IEnumerable<bool> OpenStartMenu()
    {
        W8(S["sLockFieldControls"], 1);
        W32(StartTask, S["StartMenuTask"] | 1);
        W8(StartTask + 4, 1);
        W16(StartTask + G.TaskData, 0);
        Write(S["sCurrentStartMenuActions"], StartMenuItems);
        W8(S["sNumStartMenuActions"], StartMenuItems.Length);
        if (U8(S["sStartMenuCursorPos"]) >= StartMenuItems.Length) W8(S["sStartMenuCursorPos"], 0);
        foreach (var f in Frames(4)) yield return f;
        foreach (var f in ShowStartMenu()) yield return f;
    }

    /// <summary>Task_ShowStartMenu's step 0, then the menu takes input.</summary>
    IEnumerable<bool> ShowStartMenu()
    {
        W32(StartTask, S["Task_ShowStartMenu"] | 1);
        yield return true;
        W32(S["gMenuCallback"], S["HandleStartMenuInput"] | 1);
        W16(StartTask + G.TaskData, 1);
    }

    /// <summary>BAG and back, as the game does it. HandleStartMenuInput swaps gMenuCallback for
    /// the item's callback and fades out; the bag runs on its own screen. Leaving it goes
    /// through CB2_ReturnToFieldWithOpenMenu to CB2_ReturnToFieldLocal, which reloads the field
    /// behind the black screen (one long frame) and runs the field callback that rebuilds the
    /// start menu (InitStartMenuStep, a step per frame); then ReturnToFieldOpenStartMenu fades
    /// in from black and Task_WaitForFadeShowStartMenu waits for the fade before it starts
    /// Task_ShowStartMenu again.</summary>
    IEnumerable<bool> OpenBag()
    {
        W32(S["gMenuCallback"], S["StartMenuBagCallback"] | 1);
        BeginFade(0, 16);
        yield return true;
        while (StepFade()) yield return true;
        W8(StartTask + 4, 0);                                           // the bag resets the tasks
        ResetFade();
        SetCallback2("CB2_BagMenuRun");
        yield return true;
        while ((_fresh & Keys.B) == 0) yield return true;               // in the bag until B
        SetCallback2("CB2_ReturnToFieldWithOpenMenu");
        yield return true;
        SetCallback2("CB2_ReturnToFieldLocal");
        yield return true;
        yield return false;                                             // InitViewGraphics runs over
        Write(S["sCurrentStartMenuActions"], StartMenuItems);           // InitStartMenuStep: build ...
        W8(S["sNumStartMenuActions"], StartMenuItems.Length);
        foreach (var f in Frames(5)) yield return f;                    // ... and draw, a step a frame
        BeginFade(16, 0);                                               // ReturnToFieldOpenStartMenu
        W32(StartTask, S["Task_WaitForFadeShowStartMenu"] | 1);
        W8(StartTask + 4, 1);
        W16(StartTask + G.TaskData, 0);
        LockControls(true);
        SetCallback2("CB2_Overworld");
        yield return true;
        while (StepFade()) yield return true;
        foreach (var f in ShowStartMenu()) yield return f;              // the fade is done
    }

    /// <summary>A on EXIT: HandleStartMenuInput puts StartMenuExitCallback in gMenuCallback,
    /// and the menu closes when that runs, the next frame.</summary>
    IEnumerable<bool> ChooseExit()
    {
        W32(S["gMenuCallback"], S["StartMenuExitCallback"] | 1);
        yield return true;
        CloseStartMenu();
    }

    /// <summary>SAVE, as the game runs its dialog (src/start_menu.c): gMenuCallback goes
    /// StartMenuSaveCallback -> SaveStartCallback (InitSave) -> SaveCallback, which runs the
    /// step in sSaveDialogCallback, one a frame once the text printer is done. The first takes
    /// the start menu down and shows the info window and the question; the answer is a yes/no
    /// menu without a task of its own. NO (or B) goes back to the start menu; YES saves (the
    /// fake has no save file yet, so no overwrite question) and closes it. Steps the bridge
    /// doesn't look at are left as 0 in sSaveDialogCallback.</summary>
    IEnumerable<bool> ChooseSave()
    {
        uint step = S["sSaveDialogCallback"];
        W32(S["gMenuCallback"], S["StartMenuSaveCallback"] | 1);
        yield return true;
        W32(S["gMenuCallback"], S["SaveStartCallback"] | 1);
        yield return true;
        W32(step, S["SaveConfirmSaveCallback"] | 1);                      // InitSave
        W32(S["gMenuCallback"], S["SaveCallback"] | 1);
        yield return true;
        W32(step, 0);                                                    // SaveYesNoCallback once printed
        foreach (var f in SaveMessage("Would you like to save the game?")) yield return f;
        W32(step, S["SaveConfirmInputCallback"] | 1);
        uint m = S["sMenu"];
        W8(m + 2, 0); W8(m + 3, 0); W8(m + 4, 1);                        // DisplayYesNoMenuDefaultYes
        yield return true;
        int answer;
        while (true)
        {
            if ((_fresh & Keys.Down) != 0) W8(m + 2, 1);
            else if ((_fresh & Keys.Up) != 0) W8(m + 2, 0);
            else if ((_fresh & Keys.A) != 0) { answer = U8(m + 2); break; }
            else if ((_fresh & Keys.B) != 0) { answer = 1; break; }
            yield return true;
        }
        if (answer == 1)
        {
            DrawDialogueFrame(false);                                    // HideSaveMessageWindow
            W32(S["gMenuCallback"], S["HandleStartMenuInput"] | 1);      // back to the start menu,
            yield return true;                                           // which takes input from the next frame
            yield break;
        }
        W32(step, 0);
        foreach (var f in SaveMessage("SAVING…\nDON’T TURN OFF THE POWER.")) yield return f;
        Saves++;
        foreach (var f in SaveMessage($"{PlayerName} saved the game.")) yield return f;
        for (int i = 0; i < 60 && (_fresh & Keys.A) == 0; i++) yield return true;   // SaveSuccesTimer
        DrawDialogueFrame(false);
        CloseStartMenu();
        yield return true;                                               // the field takes input from the next frame
    }

    /// <summary>ShowSaveMessage: the message in gStringVar4, printed in window 0 (text printer 0)
    /// in the dialogue frame, a character a frame (the rest of it with A or B).</summary>
    IEnumerable<bool> SaveMessage(string text)
    {
        Write(S["gStringVar4"], GameText.Encode(text, _d));
        DrawDialogueFrame(true);
        uint p = S["sTextPrinters"];
        W32(p, S["gStringVar4"]);
        W8(p + 0x1B, 1);
        W8(p + 0x1C, 0);
        while (U8(p + 0x1B) != 0)
        {
            yield return true;
            PrintText(fast: (_fresh & (Keys.A | Keys.B)) != 0);
        }
    }

    void CloseStartMenu()
    {
        W8(StartTask + 4, 0);
        W8(S["sLockFieldControls"], 0);
    }

    void SimulateStartMenu(uint fresh)
    {
        int n = U8(S["sNumStartMenuActions"]), cur = U8(S["sStartMenuCursorPos"]);
        if ((fresh & Keys.Up) != 0) W8(S["sStartMenuCursorPos"], (cur + n - 1) % n);
        else if ((fresh & Keys.Down) != 0) W8(S["sStartMenuCursorPos"], (cur + 1) % n);
        else if ((fresh & Keys.A) != 0)
        {
            byte action = U8(S["sCurrentStartMenuActions"] + (uint)cur);
            if (action == ActionExit) Start(ChooseExit());
            else if (action == ActionBag) Start(OpenBag());
            else if (action == ActionSave) Start(ChooseSave());
        }
        else if ((fresh & (Keys.B | Keys.Start)) != 0) CloseStartMenu();
    }

    // -- memory ---------------------------------------------------------------
    (byte[] buf, int off) Loc(uint a) => (a >> 24) switch
    {
        0x02 when a - Ewram < _ewram.Length => (_ewram, (int)(a - Ewram)),
        0x03 when a - Iwram < _iwram.Length => (_iwram, (int)(a - Iwram)),
        0x04 when a - Gba.Io < _io.Length => (_io, (int)(a - Gba.Io)),
        0x05 when a - Gba.Palette < _palette.Length => (_palette, (int)(a - Gba.Palette)),
        0x06 when a - Gba.Vram < _vram.Length => (_vram, (int)(a - Gba.Vram)),
        0x07 when a - Gba.Oam < _oam.Length => (_oam, (int)(a - Gba.Oam)),
        0x08 when a - Rom < _rom.Length => (_rom, (int)(a - Rom)),
        _ => throw new ArgumentOutOfRangeException(nameof(a), $"{a:x8}"),
    };

    public byte U8(uint a) { var (b, o) = Loc(a); return b[o]; }
    public ushort U16(uint a) { var (b, o) = Loc(a); return (ushort)(b[o] | b[o + 1] << 8); }
    public uint U32(uint a) { var (b, o) = Loc(a); return (uint)(b[o] | b[o + 1] << 8 | b[o + 2] << 16 | b[o + 3] << 24); }
    public short S16(uint a) => unchecked((short)U16(a));
    public byte[] Read(uint a, int n) { var (b, o) = Loc(a); return b.AsSpan(o, n).ToArray(); }
    void W8(uint a, int v) { var (b, o) = Loc(a); b[o] = (byte)v; }

    bool HasRunningShoes
    {
        get
        {
            int flag = _d.Const["FLAG_SYS_B_DASH"];
            return (U8(Sb1 + (uint)_d.Const["SAVEBLOCK1_FLAGS"] + (uint)(flag >> 3)) >> (flag & 7) & 1) != 0;
        }
    }
    void W16(uint a, int v) { var (b, o) = Loc(a); b[o] = (byte)v; b[o + 1] = (byte)(v >> 8); }
    void W32(uint a, uint v) { var (b, o) = Loc(a); for (int i = 0; i < 4; i++) b[o + i] = (byte)(v >> (8 * i)); }
    void Write(uint a, byte[] data) { var (b, o) = Loc(a); data.CopyTo(b, o); }

    // -- setup ----------------------------------------------------------------
    /// <summary>The field's video state as the overworld sets it up: BG0 (text) over the map
    /// on BG1-3, sprites with 1D tile mapping, the map scrolled to the camera; the field's
    /// background palettes (a colour each, enough to tell a fade), a black backdrop; the player's
    /// sprite in OAM slot 0 (tile 0) and the other slots hidden. No DMA or HBlank handler.</summary>
    void FieldVideo()
    {
        Array.Clear(_io);
        WIo(Gba.DISPCNT, 0x1F40);
        for (int bg = 0; bg < 4; bg++)
        {
            WIo(Gba.BgCnt(bg), bg);                                     // priority = BG number
            WIo(Gba.BgHofs(bg), bg == 0 ? 0 : FieldScrollX);
            WIo(Gba.BgVofs(bg), bg == 0 ? 0 : FieldScrollY);
        }
        for (int i = 1; i < _d.Const["FIELD_BG_PALETTES"] * 16; i++)
            W16(Gba.Palette + (uint)(2 * i), (i * 7 % 31) | (i * 13 % 31) << 5 | (i * 3 % 31) << 10);
        W16(Gba.Palette, 0);
        for (int i = 0; i < 128; i++) W16(Gba.Oam + (uint)(8 * i), 0x200);
        W16(Gba.Oam, 72); W16(Gba.Oam + 2, 112 | 1 << 14); W16(Gba.Oam + 4, 0);   // 16×16 at the centre
        W32(S["gMain"] + 0x10, 0);
    }

    public const int FieldScrollX = 8, FieldScrollY = 16;
    void WIo(int reg, int v) => W16(Gba.Io + (uint)reg, v);

    void WriteStatic(bool runningShoes)
    {
        FieldVideo();
        Write(0x080000AC, "BPEE"u8.ToArray());
        W32(S["gSaveBlock1Ptr"], Sb1);
        W32(S["gSaveBlock2Ptr"], Sb2);
        W32(S["sGpuBgConfigs2"] + 4, Bg0Map);
        W32(S["gMain"], S["CB1_Overworld"] | 1);
        W32(S["gMain"] + 4, S["CB2_Overworld"] | 1);
        W8(S["sGlobalScriptContextStatus"], G.ScriptContextShutdown);
        int flag = _d.Const["FLAG_SYS_B_DASH"];
        if (runningShoes)
        {
            uint a = Sb1 + (uint)_d.Const["SAVEBLOCK1_FLAGS"] + (uint)(flag >> 3);
            W8(a, U8(a) | 1 << (flag & 7));
        }
        var mb = _d.Mb;
        var attrs = new Dictionary<int, int>
        {
            [MtFloor] = mb["MB_NORMAL"], [MtWall] = mb["MB_NORMAL"], [MtGrass] = mb["MB_TALL_GRASS"],
            [MtLedgeS] = mb["MB_JUMP_SOUTH"], [MtLedgeSLeftEnd] = mb["MB_JUMP_SOUTH"], [MtLedgeSRightEnd] = mb["MB_JUMP_SOUTH"],
            [MtLedgeW] = mb["MB_JUMP_WEST"], [MtLedgeE] = mb["MB_JUMP_EAST"],
            [MtLedgeCornerSE] = mb["MB_JUMP_SOUTHEAST"], [MtLedgeCornerSW] = mb["MB_JUMP_SOUTHWEST"],
            [MtLedgeInnerSE] = mb["MB_NORMAL"], [MtLedgeInnerSW] = mb["MB_NORMAL"], [MtWater] = mb["MB_POND_WATER"],
        };
        foreach (var (mt, beh) in attrs) W16(RomAttrP + (uint)mt * 2, beh);
        W16(RomAttrS + (MtDoor - G.MetatilesInPrimary) * 2, mb["MB_ANIMATED_DOOR"]);
        // the doors of the Pokémon Center and Mart (General tileset) and of Oldale's house
        W16(RomAttrP + 0x061 * 2, mb["MB_ANIMATED_DOOR"]);
        W16(RomAttrP + 0x041 * 2, mb["MB_ANIMATED_DOOR"]);
        W16(RomAttrS + (0x287 - G.MetatilesInPrimary) * 2, mb["MB_ANIMATED_DOOR"]);
        W16(RomAttrB + MtMat * 2, mb["MB_SOUTH_ARROW_WARP"]);
        W16(RomAttrB + MtStairs * 2, mb["MB_NORTH_ARROW_WARP"]);
        uint general = S["gTileset_General"];   // the tilesets live where the real ones do
        uint petalburg = S["gTileset_Petalburg"];   // Littleroot's, Oldale's and Route 101's secondary
        W32(general + 0x10, RomAttrP);
        W32(petalburg + 0x10, RomAttrS);
        W32(RomTilesetS + 0x10, RomAttrS);
        W32(RomTilesetB + 0x10, RomAttrB);
        W32(RomLayout + 0x08, RomBorder);
        W32(RomLayout + 0x10, general);
        W32(RomLayout + 0x14, petalburg);
        W32(RomLayoutIndoor + 0x08, RomBorderIndoor);
        W32(RomLayoutIndoor + 0x10, RomTilesetB);
        W32(RomLayoutIndoor + 0x14, RomTilesetS);
        // border block: a forest, like Littleroot's (canopy over trunks); indoors, dark and impassable
        int[] border = { 0x1D4, 0x1D5, 0x1DC, 0x1DD };
        for (int i = 0; i < 4; i++) W16(RomBorder + (uint)i * 2, border[i] | 1 << 10 | 3 << 12);
        for (int i = 0; i < 4; i++) W16(RomBorderIndoor + (uint)i * 2, 1 << 10 | 3 << 12);
    }

    /// <summary>The region map section of a map: the one whose name begins the map's
    /// (LITTLEROOT_TOWN_BRENDANS_HOUSE_1F is in LITTLEROOT TOWN).</summary>
    int MapSection(string map)
    {
        int best = -1, len = 0;
        for (int i = 0; i < _d.MapSections.Count; i++)
        {
            string n = _d.MapSections[i].Replace(' ', '_');
            if (n.Length > len && map.StartsWith(n, StringComparison.Ordinal)) (best, len) = (i, n.Length);
        }
        return best < 0 ? 0 : best;
    }

    /// <summary>The layout (struct MapLayout) of a map: a real layout's own address when the map
    /// names one, holding the same border and tilesets as the fake's outdoor layout.</summary>
    uint LayoutOf(FakeMapSpec spec)
    {
        if (spec.Indoor) return RomLayoutIndoor;
        if (spec.Layout == null || !S.TryGetValue(spec.Layout + "_Layout", out var at)) return RomLayout;
        foreach (uint o in new uint[] { 0x08, 0x10, 0x14 }) W32(at + o, U32(RomLayout + o));
        return at;
    }

    static int Pack((int mt, int col, int elev) t) => t.mt | t.col << 10 | t.elev << 12;

    void LoadMap(FakeMapSpec spec, (int x, int y) start, Dir facing = Dir.South)
    {
        _spec = spec;
        W32(S["gMapHeader"], LayoutOf(spec));
        W8(S["gMapHeader"] + (uint)_d.Const["MAPHEADER_REGION_MAP_SECTION"], MapSection(_d.MapName(spec.Group, spec.Num)));
        int h = spec.Rows.Length, w = spec.Rows[0].Length, O = G.MapOffset;
        _bw = w + 2 * O + 1;
        _bh = h + 2 * O;
        // outside the map (and its connections) the buffer is undefined; the game draws the border block there
        var blocks = Enumerable.Repeat(G.GridUndefined, _bw * _bh).ToArray();
        _encounterTiles = new();
        for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
        {
            char ch = spec.Rows[y][x];
            blocks[(y + O) * _bw + x + O] = Pack(Legend[ch]);
            if (ch == 'E') _encounterTiles.Add((x, y));
        }
        var stamps = spec.Houses.Select(h => (h.x, h.y, block: h.mirrored ? FakeBlocks.HouseDoorLeft : FakeBlocks.HouseDoorRight))
            .Concat(spec.Labs.Select(l => (l.x, l.y, block: FakeBlocks.BirchsLab)))
            .Concat(spec.Buildings.Select(b => (b.x, b.y, block: FakeBlocks.Of(b.kind))));
        foreach (var (bx, by, block) in stamps)
            for (int j = 0; j < block.GetLength(0); j++)
            for (int i = 0; i < block.GetLength(1); i++)
            {
                int k = (by + j + O) * _bw + bx + i + O;
                blocks[k] = blocks[k] & ~G.GridMetatileMask | block[j, i];
            }
        int conn = 0;
        if (spec.North is { } north)
        {
            conn |= 2;
            for (int y = 0; y < O; y++)
            {
                var src = north.Rows[north.Rows.Length - O + y];
                for (int x = 0; x < src.Length; x++) blocks[y * _bw + x + O] = Pack(Legend[src[x]]);
            }
        }
        var flat = new byte[blocks.Length * 2];
        for (int i = 0; i < blocks.Length; i++) { flat[2 * i] = (byte)blocks[i]; flat[2 * i + 1] = (byte)(blocks[i] >> 8); }
        Write(MapBuf, flat);
        uint bml = S["gBackupMapLayout"];
        W32(bml, (uint)_bw);
        W32(bml + 4, (uint)_bh);
        W32(bml + 8, MapBuf);
        W8(S["sMapConnectionFlags"], conn);
        W8(Sb1 + 4, spec.Group);
        W8(Sb1 + 5, spec.Num);
        for (int slot = 0; slot < G.ObjectEventsCount; slot++) Write(Obj(slot), new byte[G.ObjectEventSize]);
        SetObj(0, 0xFF, 0, start.x, start.y, facing, player: true);
        for (int i = 0; i < spec.Npcs.Count; i++)
            SetObj(i + 1, spec.Npcs[i].LocalId, spec.Npcs[i].Gfx, spec.Npcs[i].X, spec.Npcs[i].Y, spec.Npcs[i].Facing);
        Array.Clear(_npcStep);
        W8(S["gPlayerAvatar"], G.AvatarOnFoot);
        W8(S["gPlayerAvatar"] + 5, 0);
    }

    uint Obj(int slot) => S["gObjectEvents"] + (uint)(slot * G.ObjectEventSize);

    void SetObj(int slot, int localId, int gfx, int x, int y, Dir facing, bool player = false)
    {
        uint b = Obj(slot);
        W8(b, 1);
        W8(b + 2, player ? 1 : 0);
        W8(b + 5, gfx);
        W8(b + 8, localId);
        W8(b + 0xB, 3);
        foreach (uint off in new uint[] { 0xC, 0x10, 0x14 }) SetCoords(b + off, x, y);
        W16(b + 0x18, (int)facing | (int)facing << 4);
    }

    void SetCoords(uint a, int x, int y) { W16(a, x + G.MapOffset); W16(a + 2, y + G.MapOffset); }
    (int x, int y) Coords(uint a) => (S16(a) - G.MapOffset, S16(a + 2) - G.MapOffset);

    public (int x, int y) PlayerPos => Coords(Obj(0) + 0x10);
    Dir Facing => (Dir)(U16(Obj(0) + 0x18) & 0xF);
    void SetFacing(uint b, Dir d) => W16(b + 0x18, (int)d | (int)d << 4);

    int Tile(int x, int y)
    {
        int bx = x + G.MapOffset, by = y + G.MapOffset;
        if (bx < 0 || bx >= _bw || by < 0 || by >= _bh) return Pack((MtWall, 1, 3));
        int b = U16(MapBuf + (uint)((by * _bw + bx) * 2));
        return b == G.GridUndefined ? Pack((MtWall, 1, 3)) : b;
    }

    (int slot, FakeNpc npc)? NpcAt(int x, int y)
    {
        for (int i = 0; i < _spec.Npcs.Count; i++)
        {
            uint b = Obj(i + 1);
            if (Coords(b + 0x10) == (x, y) || (_npcStep[i + 1] > 0 && Coords(b + 0x14) == (x, y)))
                return (i + 1, _spec.Npcs[i]);
        }
        return null;
    }

    public void MoveNpc(int localId, int x, int y)
    {
        int i = _spec.Npcs.FindIndex(n => n.LocalId == localId);
        if (i < 0) return;
        uint b = Obj(i + 1);
        SetCoords(b + 0x10, x, y);
        SetCoords(b + 0x14, x, y);
    }

    // -- core API -----------------------------------------------------------------
    public void SetKeys(uint keys) => _keys = keys;

    public void RunFrame()
    {
        uint fresh = _keys & ~_prevKeys;
        _finished = true;
        Simulate(fresh, _keys);
        // WaitForVBlank clears INTR_FLAG_VBLANK in gMain.intrCheck; a frame whose work runs
        // over leaves it set from the VBlank before
        W16(S["gMain"] + 0x1C, _finished ? 0 : 1);
        _prevKeys = _keys;
        Frame++;
    }

    public byte[]? VideoRgba()
    {
        // placeholder screen: the fake has no graphics; black while a battle transition plays
        if ((U32(S["gMain"] + 4) & ~1u) == S["CB2_OverworldBasic"]) return new byte[240 * 160 * 4];
        bool battle = (U32(S["gMain"] + 4) & ~1u) == S["BattleMainCB2"];
        var img = new byte[240 * 160 * 4];
        for (int y = 0; y < 160; y++)
        for (int x = 0; x < 240; x++)
        {
            int i = (y * 240 + x) * 4;
            bool grid = x % 16 == 0 || y % 16 == 0, centre = x is >= 112 and < 128 && y is >= 72 and < 88;
            (byte r, byte g, byte bl) c = centre ? ((byte)255, (byte)255, (byte)255)
                : grid ? ((byte)60, (byte)60, (byte)60)
                : battle ? ((byte)90, (byte)30, (byte)90) : ((byte)30, (byte)34, (byte)40);
            img[i] = c.r; img[i + 1] = c.g; img[i + 2] = c.bl; img[i + 3] = 255;
        }
        return img;
    }

    public void Dispose() { }

    // -- simulation -----------------------------------------------------------------
    void Lock(bool on)
    {
        W8(S["sLockFieldControls"], on ? 1 : 0);
        W8(S["sGlobalScriptContextStatus"], on ? 0 : G.ScriptContextShutdown);
    }

    /// <summary>Opens the message box on one message, as the game's msgbox does: the pages are
    /// one string joined by page prompts (\p, 0xFB) and the text printer (window 0) prints it a
    /// character per frame, stopping at each prompt in RENDER_STATE_CLEAR until A/B.</summary>
    void ShowText(IEnumerable<string> pages, bool yesNo = false)
    {
        _menuPending = yesNo;
        Lock(true);
        var enc = new List<byte>();
        foreach (var page in pages)
        {
            if (enc.Count > 0) enc.Add(0xFB);
            var e = GameText.Encode(page, _d);
            enc.AddRange(e.Take(e.Length - 1));
        }
        enc.Add(0xFF);
        Write(S["gStringVar4"], enc.ToArray());
        W8(S["sFieldMessageBoxMode"], 2);
        DrawDialogueFrame(true);
        uint p = S["sTextPrinters"];
        W32(p, S["gStringVar4"]);
        W8(p + 0x1B, 1);
        W8(p + 0x1C, 0);   // RENDER_STATE_HANDLE_CHAR
    }

    /// <summary>One frame of the text printer: print a character, or with
    /// <paramref name="fast"/> (A/B pressed while printing) the rest of the page.</summary>
    void PrintText(bool fast)
    {
        uint p = S["sTextPrinters"];
        do
        {
            uint cur = U32(p);
            byte c = U8(cur);
            if (c == 0xFF)
            {
                // the end: the printer finishes, and Task_DrawFieldMessage sets the box mode
                // back to hidden although the box stays up; a msgbox with a question shows its
                // yes/no menu now (message, waitmessage, yesnobox)
                W8(p + 0x1B, 0);
                W8(S["sFieldMessageBoxMode"], 0);
                if (_menuPending) { _menuPending = false; OpenMenu(); }
                return;
            }
            W32(p, cur + 1);
            if (c == 0xFB) { W8(p + 0x1C, 2); return; }   // RENDER_STATE_CLEAR: wait for A/B
        } while (fast);
    }

    /// <summary>HideFieldMessageBox (closemessage, release): the mode, the printer and the frame.</summary>
    void CloseText()
    {
        W8(S["sFieldMessageBoxMode"], 0);
        W8(S["sTextPrinters"] + 0x1B, 0);
        DrawDialogueFrame(false);
    }

    /// <summary>DrawDialogueFrame / ClearDialogWindowAndFrame on BG0's tilemap buffer: only the
    /// top-left corner tile (DLG_WINDOW_BASE_TILE_NUM + 1, palette 15), which is what the bridge reads.</summary>
    void DrawDialogueFrame(bool on)
    {
        uint at = Bg0Map + (uint)((_d.Const["DLG_FRAME_CORNER_Y"] * 32 + _d.Const["DLG_FRAME_CORNER_X"]) * 2);
        W16(at, on ? (_d.Const["DLG_FRAME_TILE_FIRST"] + 1) | 15 << 12 : 0);
    }

    public bool DialogueFrameShown => SnapshotReader.DialogueFrameShown(this, _d);

    void OpenMenu()
    {
        uint t = S["gTasks"];
        W32(t, S["Task_HandleYesNoInput"] | 1);
        W8(t + 4, 1);
        W8(S["sMenu"] + 2, 0);
        W8(S["sMenu"] + 3, 0);
        W8(S["sMenu"] + 4, 1);
    }

    static readonly (uint key, Dir dir)[] KeyDirs =
        { (Keys.Down, Dir.South), (Keys.Up, Dir.North), (Keys.Left, Dir.West), (Keys.Right, Dir.East) };

    void Simulate(uint fresh, uint held)
    {
        uint pa = S["gPlayerAvatar"];
        _fresh = fresh;
        if (_sequence != null)
        {
            if (_sequence.MoveNext()) { _finished = _sequence.Current; return; }
            _sequence = null;
        }
        if (StartMenuOpen) { SimulateStartMenu(fresh); return; }
        if (U8(S["gTasks"] + 4) != 0)   // yes/no menu
        {
            uint m = S["sMenu"];
            int cur = U8(m + 2);
            if ((fresh & Keys.Down) != 0) W8(m + 2, Math.Min(cur + 1, 1));
            else if ((fresh & Keys.Up) != 0) W8(m + 2, Math.Max(cur - 1, 0));
            else if ((fresh & (Keys.A | Keys.B)) != 0)
            {
                MenuResult = (fresh & Keys.A) != 0 ? cur : 1;
                W8(S["gTasks"] + 4, 0);
                CloseText();
                Lock(false);
            }
            return;
        }
        if (DialogueFrameShown)
        {
            uint p = S["sTextPrinters"];
            bool pressed = (fresh & (Keys.A | Keys.B)) != 0;
            if (U8(p + 0x1B) != 0)
            {
                if (U8(p + 0x1C) == 0) PrintText(fast: pressed);
                else if (pressed) W8(p + 0x1C, 0);         // next page
            }
            else if (pressed) { CloseText(); Lock(false); }   // waitbuttonpress, then release
            return;
        }
        if (U8(S["sLockFieldControls"]) != 0) return;
        if ((fresh & Keys.Start) != 0 && _stepFrames == 0 && _turnFrames == 0) { Start(OpenStartMenu()); return; }
        SimulateNpcs();

        uint b = Obj(0);
        var (x, y) = PlayerPos;
        bool wasMoving = _stepFrames > 0;
        if (_stepFrames > 0)
        {
            if (--_stepFrames > 0)
            {
                if (_jump is { } over && _stepFrames == 16)
                {
                    // halfway through a ledge jump the game moves the player on to the landing tile
                    var (jx, jy) = G.Vec(over);
                    SetCoords(b + 0x14, x, y);
                    SetCoords(b + 0x10, x + jx, y + jy);
                    if (y + jy < 0 && _spec.North is { } n) Start(CrossNorth(n));
                }
                return;
            }
            SetCoords(b + 0x14, x, y);
            W8(pa + 3, 0);
            if (_jump != null)
            {
                _jump = null;
                W8(b, (U8(b) & ~0x40) | 0x80);   // heldMovementActive=0, finished=1
            }
            if (OnArrive(x, y)) return;
        }
        if (_turnFrames > 0)
        {
            if (--_turnFrames > 0) return;
            W8(pa + 2, 0);
        }
        if ((fresh & Keys.A) != 0)
        {
            var (dx, dy) = G.Vec(Facing);
            if (NpcAt(x + dx, y + dy) is { } hit)
            {
                Talked.Add(hit.npc.LocalId);
                ShowText(hit.npc.Text.Split("\f"), hit.npc.YesNo);
            }
            return;
        }
        var dirs = KeyDirs.Where(k => (held & k.key) != 0).Select(k => k.dir).ToList();
        if (dirs.Count == 0) return;
        var dir = dirs[0];
        if (Facing == dir && TryWarp(x, y, dir)) return;
        if (Facing != dir && !wasMoving)
        {
            // turn in place only from a standstill; mid-walk the player just changes direction
            SetFacing(b, dir);
            _turnFrames = 8;
            W8(pa + 2, 1);   // runningState = TURN_DIRECTION
            return;
        }
        SetFacing(b, dir);
        var (vx, vy) = G.Vec(dir);
        int tx = x + vx, ty = y + vy;
        int t = Tile(tx, ty);
        int mt = t & 0x3FF, col = (t >> 10) & 3, elev = t >> 12;
        bool jump = JumpDirection(Behavior(tx, ty)) == dir;
        if (jump)
        {
            // a ledge: hop over it (PlayerJumpLedge). As in the game, the coordinates move onto
            // the ledge tile now and on to the landing tile halfway through the jump.
            _jump = dir;
            W8(b + 0x1C, _d.LedgeJumps.First(kv => kv.Value == dir).Key);   // movementActionId = MOVEMENT_ACTION_JUMP_2_*
            W8(b, (U8(b) | 0x40) & ~0x80);   // heldMovementActive=1, finished=0
        }
        else if (col != 0 || NpcAt(tx, ty) != null || (elev is not (0 or 15) && elev != 3)) return;   // bump
        SetCamera(false, 0, 0);   // CameraMove, on every tile the camera moves
        SetCoords(b + 0x14, x, y);
        SetCoords(b + 0x10, tx, ty);
        W8(pa + 3, 1);
        // MovePlayerNotOnBike: B runs only with the running shoes and where the map allows it
        // (IsRunningDisallowed: indoors, for one), and sets PLAYER_AVATAR_FLAG_DASH; otherwise it walks
        bool run = !jump && (held & Keys.B) != 0 && HasRunningShoes && !_spec.Indoor;
        W8(pa, run ? U8(pa) | G.AvatarDash : U8(pa) & ~G.AvatarDash);
        _stepFrames = jump ? 32 : run ? 8 : 16;   // a ledge jump takes 32 frames, running or not
        if (ty < 0 && _spec.North is { } north) Start(CrossNorth(north));
    }

    /// <summary>The step out of the map loads the connected map (CameraMove ->
    /// LoadMapFromCameraTransition), which takes longer than a frame: the frame ends with the
    /// new map named and its buffer being filled, but the player still on the old map's
    /// coordinates. The next frame the load is done and every coordinate has moved by the
    /// new map's height; gCamera holds old minus new.</summary>
    IEnumerable<bool> CrossNorth(FakeMapSpec north)
    {
        int nh = north.Rows.Length, nw = north.Rows[0].Length, O = G.MapOffset;
        W8(Sb1 + 4, north.Group);
        W8(Sb1 + 5, north.Num);
        // InitMapLayoutData: the new size and a cleared buffer, the map not copied in yet
        uint bml = S["gBackupMapLayout"];
        W32(bml, (uint)(nw + 2 * O + 1));
        W32(bml + 4, (uint)(nh + 2 * O));
        var cleared = new byte[(nw + 2 * O + 1) * (nh + 2 * O) * 2];
        for (int i = 0; i < cleared.Length; i += 2) { cleared[i] = G.GridUndefined & 0xFF; cleared[i + 1] = G.GridUndefined >> 8; }
        Write(MapBuf, cleared);
        yield return false;
        uint b = Obj(0);
        var (x, y) = Coords(b + 0x14);
        var (tx, ty) = PlayerPos;
        var facing = Facing;
        LoadMap(north, (tx, ty + nh), facing);
        SetCamera(true, 0, -nh);
        SetCoords(b + 0x14, x, y + nh);
        W8(S["gPlayerAvatar"] + 3, 1);
        yield return true;
    }

    /// <summary>The way a ledge behavior can be jumped (GetLedgeJumpDirection): only the four
    /// straight ones; the corners (MB_JUMP_SOUTHEAST, ...) can't be.</summary>
    Dir JumpDirection(int behavior)
    {
        var n = _d.MbNames.TryGetValue(behavior, out var name) ? name : "";
        return n switch
        {
            "MB_JUMP_SOUTH" => Dir.South, "MB_JUMP_NORTH" => Dir.North, "MB_JUMP_WEST" => Dir.West, "MB_JUMP_EAST" => Dir.East,
            _ => Dir.None,
        };
    }

    /// <summary>Metatile behavior at map (x, y), from the current layout's tileset attributes.</summary>
    int Behavior(int x, int y)
    {
        int mt = Tile(x, y) & G.GridMetatileMask;
        uint layout = U32(S["gMapHeader"]);
        uint tileset = U32(layout + (mt < G.MetatilesInPrimary ? 0x10u : 0x14u));
        return U16(U32(tileset + 0x10) + (uint)(mt % G.MetatilesInPrimary) * 2) & 0xFF;
    }

    // -- warps ----------------------------------------------------------------------
    // As in field_control_avatar.c / field_screen_effect.c: walking up into a door runs
    // DoDoorWarp (the door opens, the player walks into the doorway and is hidden), walking
    // down on an exit mat runs DoWarp. Both fade to black, wait for the music, then
    // WarpIntoMap and the map load (CB2_LoadMap -> CB2_DoChangeMap -> CB2_LoadMap2 ->
    // CB2_Overworld), and arrive with FieldCB_DefaultWarpExit: a fade in from black, then
    // Task_ExitDoor (walk out of the door) or Task_ExitNonDoor. Field controls are locked,
    // with no script running, the whole time. Each yield ends one frame; the value says
    // whether the game finished that frame's work (map loads run over several frames).

    bool TryWarp(int x, int y, Dir dir)
    {
        if (dir == Dir.North && _spec.Warps.TryGetValue((x, y - 1), out var door) && Behavior(x, y - 1) == _d.Mb["MB_ANIMATED_DOOR"])
            return Start(EnterDoor(door, x, y - 1));
        if (dir == Dir.South && _spec.Warps.TryGetValue((x, y), out var mat) && Behavior(x, y) == _d.Mb["MB_SOUTH_ARROW_WARP"])
            return Start(Warp(mat));
        if (dir == Dir.North && _spec.Warps.TryGetValue((x, y), out var stairs) && Behavior(x, y) == _d.Mb["MB_NORTH_ARROW_WARP"])
            return Start(Warp(stairs));
        return false;
    }

    bool Start(IEnumerable<bool> sequence)
    {
        _sequence = sequence.GetEnumerator();
        if (_sequence.MoveNext()) _finished = _sequence.Current;
        else _sequence = null;
        return true;
    }

    static IEnumerable<bool> Frames(int n)
    {
        for (int i = 0; i < n; i++) yield return true;
    }

    IEnumerable<bool> EnterDoor(FakeWarp warp, int doorX, int doorY)
    {
        LockControls(true);
        foreach (var f in Frames(8)) yield return f;                    // the door opens
        foreach (var f in WalkPlayer(doorX, doorY)) yield return f;     // into the doorway
        SetInvisible(Obj(0), true);                                     // hidden as the door closes
        foreach (var f in Frames(8)) yield return f;
        foreach (var f in Warp(warp)) yield return f;
    }

    IEnumerable<bool> Warp(FakeWarp warp)
    {
        LockControls(true);
        BeginFade(0, 16);
        yield return true;
        while (StepFade()) yield return true;
        foreach (var f in Frames(6)) yield return f;                    // the old map's music fades out
        // WarpIntoMap: the save block and the map header name the new map, but the map buffer
        // and the objects stay the old map's until CB2_LoadMap2 loads it
        var facing = Facing;
        W8(Sb1 + 4, warp.To.Group);
        W8(Sb1 + 5, warp.To.Num);
        W32(S["gMapHeader"], LayoutOf(warp.To));
        SetCallback2("CB2_LoadMap");
        yield return true;
        LockControls(false);                                            // CB2_LoadMap unlocks
        SetCallback2("CB2_DoChangeMap");
        yield return true;
        ResetFade();                                                    // CB2_DoChangeMap: ResetPaletteFade
        SetCallback2("CB2_LoadMap2");
        yield return true;
        LoadMap(warp.To, (warp.X, warp.Y), facing);                     // DoMapLoadLoop: one long call ...
        yield return false;                                             // ... that runs over the next frames
        yield return false;
        bool door = Behavior(warp.X, warp.Y) == _d.Mb["MB_ANIMATED_DOOR"];
        BeginFade(16, 0);                                               // FieldCB_DefaultWarpExit
        LockControls(true);
        SetCallback2("CB2_Overworld");
        yield return true;
        if (door) SetInvisible(Obj(0), true);                           // Task_ExitDoor: hidden while fading in
        while (StepFade()) yield return true;
        if (door)
        {
            SetInvisible(Obj(0), false);
            foreach (var f in WalkPlayer(warp.X, warp.Y + 1)) yield return f;   // out of the door
            foreach (var f in Frames(8)) yield return f;                // the door closes
        }
        LockControls(false);
    }

    /// <summary>A scripted one-tile walk (a held WALK_NORMAL movement), which ignores collision.</summary>
    IEnumerable<bool> WalkPlayer(int tx, int ty)
    {
        uint b = Obj(0), pa = S["gPlayerAvatar"];
        var (x, y) = PlayerPos;
        SetFacing(b, G.FromVec(tx - x, ty - y));
        SetCoords(b + 0x14, x, y);
        SetCoords(b + 0x10, tx, ty);
        W8(pa + 3, 1);
        SetCamera(false, 0, 0);
        foreach (var f in Frames(16)) yield return f;
        SetCoords(b + 0x14, tx, ty);
        W8(pa + 3, 0);
    }

    void LockControls(bool on) => W8(S["sLockFieldControls"], on ? 1 : 0);
    void SetCamera(bool active, int x, int y) { W8(S["gCamera"], active ? 1 : 0); W32(S["gCamera"] + 4, (uint)x); W32(S["gCamera"] + 8, (uint)y); }
    void SetCallback2(string name) => W32(S["gMain"] + 4, S[name] | 1);
    void SetInvisible(uint b, bool on) => W8(b + 1, on ? U8(b + 1) | 0x20 : U8(b + 1) & ~0x20);

    // gPaletteFade (struct PaletteFadeControl): u32 selected palettes; at +4 a u16 holding
    // delayCounter:6, y:5, targetY:5; at +6 blendColor:15, active:1; at +8 yDec (bit 6) and mode.
    uint FadeAddr => S["gPaletteFade"];

    /// <summary>BeginNormalPaletteFade(PALETTES_ALL, 0, from, to, RGB_BLACK).</summary>
    void BeginFade(int from, int to)
    {
        W32(FadeAddr, 0xFFFFFFFF);
        W16(FadeAddr + 4, from << 6 | to << 11);
        W16(FadeAddr + 6, 0x8000);
        W16(FadeAddr + 8, from > to ? 1 << 6 : 0);
        _fadeToggle = false;
        _fadeFinishing = 0;
    }

    /// <summary>One UpdateNormalPaletteFade: y moves by 2 every other frame (BG and OBJ
    /// palettes take turns); at the target it clears the palette mask, keeps y, and stays
    /// active for 5 more frames. Returns whether the fade is still active.</summary>
    bool StepFade()
    {
        int w = U16(FadeAddr + 4), c = U16(FadeAddr + 6);
        if ((c & 0x8000) == 0) return false;
        if (U32(FadeAddr) == 0)
        {
            if (_fadeFinishing++ < 4) return true;
            W16(FadeAddr + 6, c & 0x7FFF);
            return false;
        }
        _fadeToggle = !_fadeToggle;
        if (_fadeToggle) return true;
        int y = (w >> 6) & 31, target = (w >> 11) & 31;
        if (y == target)
        {
            W32(FadeAddr, 0);
            return true;
        }
        y = y < target ? Math.Min(y + 2, target) : Math.Max(y - 2, target);
        W16(FadeAddr + 4, w & 0x3F | y << 6 | target << 11);
        return true;
    }

    void ResetFade() => Write(FadeAddr, new byte[12]);

    uint Rand() { _rng = _rng * 1103515245 + 12345; return (_rng >> 16) & 0x7FFF; }

    void SimulateNpcs()
    {
        for (int i = 0; i < _spec.Npcs.Count; i++)
        {
            var npc = _spec.Npcs[i];
            int slot = i + 1;
            uint b = Obj(slot);
            if (_npcStep[slot] > 0)
            {
                if (--_npcStep[slot] == 0)
                {
                    var (cx, cy) = Coords(b + 0x10);
                    SetCoords(b + 0x14, cx, cy);
                    W8(b, (U8(b) & ~0x40) | 0x80);   // heldMovementActive=0, finished=1
                }
                continue;
            }
            if (!npc.Wander || Rand() % 90 != 0) continue;
            var dir = G.Dirs[Rand() % 4];
            var (dx, dy) = G.Vec(dir);
            var (x, y) = Coords(b + 0x10);
            int tx = x + dx, ty = y + dy;
            SetFacing(b, dir);
            if (Math.Abs(tx - npc.X) > 2 || Math.Abs(ty - npc.Y) > 2) continue;   // movement range
            int t = Tile(tx, ty);
            if (((t >> 10) & 3) != 0 || (t >> 12) != 3 || PlayerPos == (tx, ty) || NpcAt(tx, ty) != null) continue;
            SetCoords(b + 0x14, x, y);
            SetCoords(b + 0x10, tx, ty);
            W8(b, (U8(b) | 0x40) & ~0x80);   // heldMovementActive=1, finished=0
            _npcStep[slot] = 16;
        }
    }

    bool OnArrive(int x, int y)
    {
        if (_spec.Triggers.TryGetValue((x, y), out var text)) { ShowText(new[] { text }); return true; }
        if (_encounterTiles.Remove((x, y)))
        {
            Encounters++;
            return Start(Battle());
        }
        return false;
    }

    // the battle transition's tasks, in slots the yes/no and start menus don't use
    uint TransitionTask => S["gTasks"] + 2 * G.TaskSize;
    uint TransitionIntroTask => S["gTasks"] + 3 * G.TaskSize;
    public const int BattleIntroFrames = 48;

    void SetTask(uint task, string func, int step)
    {
        W32(task, S[func] | 1);
        W8(task + 4, 1);
        W16(task + G.TaskData, step);
    }

    /// <summary>A wild battle, as the game starts one (src/battle_transition.c):
    /// BattleTransition_StartOnField switches to CB2_OverworldBasic and starts
    /// Task_BattleTransition. Its intro, Task_BattleTransition_Intro, blends the palettes to
    /// grey and back three times (tBlend in data[7], 2 a frame); then the main effect, here
    /// B_TRANSITION_SLICE as for a wild battle in grass, blacks the screen out and the battle
    /// runs on BattleMainCB2. The fake comes straight back to the field.</summary>
    IEnumerable<bool> Battle()
    {
        LockControls(true);                                             // DoStandardWildBattle
        SetCallback2("CB2_OverworldBasic");
        SetTask(TransitionTask, "Task_BattleTransition", 1);
        SetTask(TransitionIntroTask, "Task_BattleTransition_Intro", 0);
        for (int i = 0; i < BattleIntroFrames; i++)
        {
            int t = i % 16;
            W16(TransitionIntroTask + G.TaskData + 14, 2 * (t < 8 ? t + 1 : 15 - t));
            yield return true;
        }
        W8(TransitionIntroTask + 4, 0);
        W16(TransitionTask + G.TaskData, 3);                            // Transition_StartMain ...
        foreach (var f in Slice()) yield return f;                      // ... and the main effect
        yield return true;
        W8(TransitionTask + 4, 0);
        FieldVideo();
        SetCallback2("BattleMainCB2");
        foreach (var f in Frames(60)) yield return f;
        SetCallback2("CB2_Overworld");
        LockControls(false);
    }

    /// <summary>B_TRANSITION_SLICE through the video hardware, as the game runs it. Slice_Init
    /// turns window 0 on (all layers inside, nothing outside), HBlank DMA from
    /// gScanlineEffectRegBuffers[1][160..] into WIN0H and HBlankCB_Slice, which sets BG1-3's
    /// horizontal scroll from [1][line]. Each frame Slice_Main moves tEffectX on by a speed that
    /// grows, and odd lines scroll left by it and keep [0, 240 − X) while even lines scroll right
    /// and keep [X, 240). Then Slice_End stops the DMA and fades the screen black.</summary>
    IEnumerable<bool> Slice()
    {
        uint buf1 = S["gScanlineEffectRegBuffers"] + 0x780;
        WIo(Gba.DISPCNT, 0x1F40 | 0x2000);
        WIo(Gba.WININ, 0x3F); WIo(Gba.WINOUT, 0); WIo(Gba.WIN0V, 160);
        uint dma = Gba.Io + Gba.DMA0SAD;
        W32(dma, buf1 + 2 * 160); W32(dma + 4, Gba.Io + Gba.WIN0H); W16(dma + 8, 1); W16(dma + 10, 0xA240);
        W32(S["gMain"] + 0x10, S["HBlankCB_Slice"] | 1);
        int x = 0, speed = 1 << 8, accel = 1;
        while (true)
        {
            x = Math.Min(x + (speed >> 8), 240);
            if (speed <= 0xFFF) speed += accel;
            if (accel < 128) accel <<= 1;
            for (int i = 0; i < 160; i++)
            {
                bool odd = i % 2 == 1;
                W16(buf1 + (uint)(2 * i), (FieldScrollX + (odd ? x : -x)) & 0xFFFF);
                W16(buf1 + (uint)(2 * (160 + i)), odd ? 240 - x : x << 8 | 241);
            }
            yield return true;
            if (x >= 240) break;
        }
        W16(dma + 10, 0);                                               // Slice_End
        for (int i = 0; i < 0x200; i++) W16(Gba.Palette + (uint)(2 * i), 0);   // FadeScreenBlack
    }

    /// <summary>The demo's Route 101: the real map's layout, with its trees, tall grass, sign and
    /// both ledges, and its pale path (data/layouts/Route101/map.bin).</summary>
    public static FakeMapSpec Route101(FakeMapSpec? north = null) => new()
    {
        North = north,
        Rows = new[]
        {
            "tutututu456.tutututu",
            "TUPQPQPQ123.PQPQTUTU",
            "tuggg........gggtutu",
            "PQgggg......ggggPQTU",
            "gggggg......ggggggtu",
            "ggggg......nggggggPQ",
            "tugg..kvvv]tugggg...",
            "TU[vvvK....TUtu..79.",
            "tunm.......tuPQ.756.",
            "TUtu.s.789.PQgg.1559",
            "tuTU.78556.ggEEg.156",
            "TUtu.15553.gggggg.13",
            "tuPQ..123..gggggg...",
            "PQgg....[vv]ggggg.nm",
            "ggggg.......tugg..tu",
            "gggggg......TUggnmTU",
            "tugggg......tutututu",
            "TUgggmnmnm..TUTUTUTU",
            "tututututu..tutututu",
            "TUTUTUTUTU..TUTUTUTU",
        },
        Group = 0, Num = 16, Layout = "Route101",
        Npcs = { new FakeNpc(1, 7, 10, Gfx: 12, Text: "This is ROUTE 101.\fJump down the ledges, but you can't climb back up!", Wander: true) },
    };

    /// <summary>A small Littleroot-like playground for the demo (hand-drawn, not the game's map):
    /// forest edges with a gap north to Route 101, Littleroot's two houses where the real town
    /// has them (with their real metatiles and the signs beside their doors), Professor Birch's lab
    /// (its real metatiles, with its sign and flower bed in front as in the real town), flower beds and a pond.
    /// Route 101 is the real one, with its two ledges to jump down (a patch of its tall grass
    /// has wild encounters); north of it, an Oldale-like strip has a Pokémon Center, a Mart and
    /// an Oldale house, each with its inside. Brendan's house (the left one) has a
    /// door: walk up into it to go inside, and down on the mat to come back out. The stairs
    /// at the top right lead up to Brendan's room, laid out like the real one (9 x 8: the
    /// desk, console and TV against the back wall, the bed, the stairs back down). May's house
    /// (the right one) is its mirror image, with its own door, stairs and room.</summary>
    public static FakeEmerald Demo(int gender = 0)
    {
        var house = new FakeMapSpec
        {
            Rows = new[]
            {
                "===========",
                "=_______S_=",
                "=_________=",
                "=_________=",
                "=_________=",
                "=_________=",
                "=_________=",
                "====W======",
            },
            Group = 1, Num = 0, Indoor = true,   // LITTLEROOT_TOWN_BRENDANS_HOUSE_1F
            Npcs = { new FakeNpc(1, 6, 3, Gfx: 129, Text: "Welcome home!\fStand on the mat and walk down to go back out.") },
        };
        var room = new FakeMapSpec
        {
            // collision as in the real map: rows 0-1 are the back wall, with the stairs in it
            Rows = new[]
            {
                "=========",
                "=======S=",
                "==_==____",
                "_________",
                "_=_______",
                "_=_______",
                "_________",
                "_________",
            },
            Group = 1, Num = 1, Indoor = true,   // LITTLEROOT_TOWN_BRENDANS_HOUSE_2F
        };
        // May's house: Brendan's mirrored, as in the real game
        static string[] Mirror(string[] rows) => rows.Select(r => new string(r.Reverse().ToArray())).ToArray();
        var maysHouse = new FakeMapSpec
        {
            Rows = Mirror(house.Rows),
            Group = 1, Num = 2, Indoor = true,   // LITTLEROOT_TOWN_MAYS_HOUSE_1F
            Npcs = { new FakeNpc(1, 4, 3, Gfx: 129, Text: "Hello there!\fStand on the mat and walk down to go back out.") },
        };
        var maysRoom = new FakeMapSpec
        {
            Rows = Mirror(room.Rows),
            Group = 1, Num = 3, Indoor = true,   // LITTLEROOT_TOWN_MAYS_HOUSE_2F
        };
        // north of Route 101, an Oldale-like strip (not the real map): a Pokémon Center, a Mart
        // and Oldale's house, with their real metatiles, so the 3D layer shows their models
        var oldale = new FakeMapSpec
        {
            Rows = new[]
            {
                "tu................tu",
                "TU................TU",
                "tu.hhhh.hhhh.hhhh.tu",
                "TU.####.####.####.TU",
                "tu.####.####.####.tu",
                "TU.####.####.####.TU",
                "tu................tu",
                "TU................TU",
                "tu..gggg....gggg..tu",
                "TU..gEEg....gEEg..TU",
                "tu..gggg....gggg..tu",
                "TU................TU",
                "tu..f...####...f..tu",
                "TU......####......TU",
                "tu................tu",
                "TU................TU",
                "tu........f.......tu",
            },
            Group = 0, Num = 10,   // OLDALE_TOWN
            Npcs = { new FakeNpc(1, 11, 11, Gfx: 12, Text: "This is OLDALE TOWN.", Wander: true) },   // off the way in from Route 101
            Buildings = { (FeatureKind.PokemonCenter, 3, 2), (FeatureKind.Mart, 8, 2), (FeatureKind.OldaleHouse, 13, 2) },
        };
        // the Pokémon Center's ground floor, every town's layout (collision as in the real map)
        var pokemonCenter = new FakeMapSpec
        {
            Rows = new[]
            {
                "==============",
                "==============",
                "____===_==____",
                "____======____",
                "______________",
                "______________",
                "=__________==_",
                "___________==_",
                "=_____WW_____=",
            },
            Group = 2, Num = 2, Indoor = true,   // OLDALE_TOWN_POKEMON_CENTER_1F
            Npcs = { new FakeNpc(1, 7, 2, Gfx: 58, Text: "Welcome to our POKéMON CENTER!\fStand on the mat and walk down to go back out.") },
        };
        // the Poké Mart, every town's layout (collision as in the real map)
        var mart = new FakeMapSpec
        {
            Rows = new[]
            {
                "===========",
                "===========",
                "__=________",
                "__=_______=",
                "===___==__=",
                "______==__=",
                "______==__=",
                "___WW______",
            },
            Group = 2, Num = 4, Indoor = true,   // OLDALE_TOWN_MART
            Npcs = { new FakeNpc(1, 1, 3, Gfx: 83, Text: "Welcome! How may I serve you?", Facing: Dir.East) },
        };
        // Oldale's first house (LAYOUT_HOUSE1, collision as in the real map)
        var oldaleHouse = new FakeMapSpec
        {
            Rows = new[]
            {
                "==========",
                "========__",
                "________==",
                "__________",
                "__==______",
                "__==______",
                "__________",
                "__________",
                "___WW____=",
            },
            Group = 2, Num = 0, Indoor = true,   // OLDALE_TOWN_HOUSE1
        };
        var route = Route101(north: oldale);
        var town = new FakeMapSpec
        {
            Rows = new[]
            {
                "tututututu..tutututu",
                "TUTUTUTUTU..TUTUTUTU",
                "tu................tu",
                "TU................TU",
                "..hhhhh......hhhhh..",
                "..#####......#####..",
                "..#####......#####..",
                "ff#####......#####.f",
                "f.#####s....s#####ff",
                ".....d........d.....",
                "...hhhhhhh..........",
                "...#######....~~~...",
                "...#######....~~~...",
                "...#######..........",
                "...#######..........",
                "tu.fffsd..........tu",
                "TU.fff............TU",
                "tutututututututututu",
                "TUTUTUTUTUTUTUTUTUTU",
            },
            Npcs =
            {
                // Littleroot's own sprites (MOM, TWIN, BOY_2, FAT_MAN, PROF_BIRCH), so the 3D layer
                // shows their character models
                new FakeNpc(1, 10, 8, Gfx: 215, Text: "Stand next to me and press Z to talk.\fDo you like this demo?", YesNo: true),
                new FakeNpc(2, 15, 9, Gfx: 6, Text: "Flowers grow all over LITTLEROOT.", Wander: true),
                new FakeNpc(3, 11, 2, Gfx: 9, Text: "Walk north to cross into ROUTE 101."),
                new FakeNpc(4, 13, 13, Gfx: 17, Text: "The PROF's lab is the big building.", Facing: Dir.West),
                new FakeNpc(5, 8, 15, Gfx: 64, Text: "I study wild creatures out in the tall grass."),
            },
            Triggers = { [(12, 14)] = "Hey! You stepped on a trigger tile." },
            Houses = { (2, 4, false), (13, 4, true) },   // Brendan's and May's, as in the real town
            Labs = { (3, 10) },                          // Birch's lab: columns 3-9 as in the real town, two rows higher
            North = route,
        };
        town.Warps[(5, 8)] = new FakeWarp(house, 4, 7);   // Brendan's front door -> the mat inside
        house.Warps[(4, 7)] = new FakeWarp(town, 5, 8);   // the mat -> out of the front door
        house.Warps[(8, 1)] = new FakeWarp(room, 7, 2);   // the stairs up -> in front of the stairs down
        room.Warps[(7, 1)] = new FakeWarp(house, 8, 2);   // the stairs down -> in front of the stairs up
        town.Warps[(14, 8)] = new FakeWarp(maysHouse, 6, 7);    // May's front door and the same again, mirrored
        maysHouse.Warps[(6, 7)] = new FakeWarp(town, 14, 8);
        maysHouse.Warps[(2, 1)] = new FakeWarp(maysRoom, 1, 2);
        maysRoom.Warps[(1, 1)] = new FakeWarp(maysHouse, 2, 2);
        oldale.Warps[(4, 5)] = new FakeWarp(pokemonCenter, 7, 8);   // the demo Pokémon Center's door
        pokemonCenter.Warps[(6, 8)] = new FakeWarp(oldale, 4, 6);
        pokemonCenter.Warps[(7, 8)] = new FakeWarp(oldale, 4, 6);
        oldale.Warps[(9, 5)] = new FakeWarp(mart, 3, 7);             // the demo Mart's door
        mart.Warps[(3, 7)] = new FakeWarp(oldale, 9, 6);
        mart.Warps[(4, 7)] = new FakeWarp(oldale, 9, 6);
        oldale.Warps[(14, 5)] = new FakeWarp(oldaleHouse, 3, 8);     // the Oldale house's door
        oldaleHouse.Warps[(3, 8)] = new FakeWarp(oldale, 14, 6);
        oldaleHouse.Warps[(4, 8)] = new FakeWarp(oldale, 14, 6);
        return new FakeEmerald(town, (8, 9), gender: gender);
    }
}
