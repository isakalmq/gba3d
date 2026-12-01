// A tiny stand-in for Pokémon Emerald, for tests and the demo (no ROM needed).
// Port of emerald/fake.py. It lays out memory exactly where and how the real game does
// (symbol addresses and struct layouts from bpee.json and the decomp) and simulates just
// enough of the overworld: grid walking with turn-in-place, running, ledges, elevation,
// NPCs (optionally wandering), message boxes, a yes/no menu, a step trigger, a wild
// encounter tile and a north map connection.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

public sealed record FakeNpc(int LocalId, int X, int Y, int Gfx = 7, string Text = "Hello there!",
                             bool YesNo = false, Dir Facing = Dir.South, bool Wander = false);

public sealed class FakeMapSpec
{
    public required string[] Rows { get; init; }
    public int Group { get; init; }
    public int Num { get; init; } = 9;   // LITTLEROOT_TOWN
    public List<FakeNpc> Npcs { get; init; } = new();
    public Dictionary<(int x, int y), string> Triggers { get; init; } = new();
    public FakeMapSpec? North { get; init; }
    /// <summary>Littleroot houses, stamped over the rows with the real metatile ids
    /// (MapFeatures.HouseDoorRight, or HouseDoorLeft when mirrored) at their top-left tile.
    /// The rows still give each tile's collision.</summary>
    public List<(int x, int y, bool mirrored)> Houses { get; init; } = new();
}

public sealed class FakeEmerald : ICore
{
    const uint Ewram = 0x02000000, Iwram = 0x03000000, Rom = 0x08000000;
    const uint Sb1 = 0x02025A00, MapBuf = 0x02032000;
    const uint RomLayout = 0x08100000, RomTilesetS = 0x08100200, RomAttrP = 0x08101000, RomAttrS = 0x08102000;
    const uint RomBorder = 0x08100400;
    // Metatile ids as in the General tileset (the real primary tileset of outdoor maps), so
    // MapFeatures sees trees, flowers and signs exactly as it would in the real game.
    public const int MtFloor = 0x001, MtSign = 0x003, MtFlowers = 0x004, MtGrass = 0x00D, MtLedgeS = 0x030, MtWater = 0x012;
    public const int MtWall = 0x210;   // a secondary-tileset id (buildings)

    // Map legend. Trees are 2x2: canopy "tu" over trunk "TU"; "PQ" is a trunk with the next
    // tree's canopy drawn over it (packed forest); "nm" is canopy the player walks behind;
    // "h" is a building's roof the player walks behind (the top row of a house).
    static readonly Dictionary<char, (int mt, int col, int elev)> Legend = new()
    {
        ['.'] = (MtFloor, 0, 3), ['#'] = (MtWall, 1, 3), ['h'] = (MtWall, 0, 3), ['g'] = (MtGrass, 0, 3), ['E'] = (MtGrass, 0, 3),
        ['v'] = (MtLedgeS, 1, 3), ['~'] = (MtWater, 0, 1), ['f'] = (MtFlowers, 0, 3), ['s'] = (MtSign, 1, 3),
        ['t'] = (0x1D4, 1, 3), ['u'] = (0x1D5, 1, 3), ['T'] = (0x1DC, 1, 3), ['U'] = (0x1DD, 1, 3),
        ['P'] = (0x1E4, 1, 3), ['Q'] = (0x1E5, 1, 3), ['n'] = (0x1CE, 0, 3), ['m'] = (0x1CF, 0, 3),
    };

    readonly byte[] _ewram = new byte[0x40000], _iwram = new byte[0x8000], _rom = new byte[0x400000];
    readonly EmeraldData _d;
    readonly IReadOnlyDictionary<string, uint> S;
    uint _keys, _prevKeys;
    FakeMapSpec _spec = null!;
    int _bw, _bh, _encounterFrames, _stepFrames, _turnFrames;
    readonly int[] _npcStep = new int[G.ObjectEventsCount];
    List<string> _pages = new();
    bool _menuPending;
    HashSet<(int, int)> _encounterTiles = new();
    uint _rng = 12345;

    public uint Frame { get; private set; }
    public int? MenuResult { get; private set; }
    public List<int> Talked { get; } = new();
    public int Encounters { get; private set; }

    public FakeEmerald(FakeMapSpec spec, (int x, int y) start, bool runningShoes = true, int gender = 0)
    {
        _d = EmeraldData.Load();
        S = _d.Sym;
        WriteStatic(runningShoes);
        LoadMap(spec, start);
        W8(S["gPlayerAvatar"] + 7, gender);
    }

    // -- memory ---------------------------------------------------------------
    (byte[] buf, int off) Loc(uint a) => (a >> 24) switch
    {
        0x02 when a - Ewram < _ewram.Length => (_ewram, (int)(a - Ewram)),
        0x03 when a - Iwram < _iwram.Length => (_iwram, (int)(a - Iwram)),
        0x08 when a - Rom < _rom.Length => (_rom, (int)(a - Rom)),
        _ => throw new ArgumentOutOfRangeException(nameof(a), $"{a:x8}"),
    };

    public byte U8(uint a) { var (b, o) = Loc(a); return b[o]; }
    public ushort U16(uint a) { var (b, o) = Loc(a); return (ushort)(b[o] | b[o + 1] << 8); }
    public uint U32(uint a) { var (b, o) = Loc(a); return (uint)(b[o] | b[o + 1] << 8 | b[o + 2] << 16 | b[o + 3] << 24); }
    public short S16(uint a) => unchecked((short)U16(a));
    public byte[] Read(uint a, int n) { var (b, o) = Loc(a); return b.AsSpan(o, n).ToArray(); }
    void W8(uint a, int v) { var (b, o) = Loc(a); b[o] = (byte)v; }
    void W16(uint a, int v) { var (b, o) = Loc(a); b[o] = (byte)v; b[o + 1] = (byte)(v >> 8); }
    void W32(uint a, uint v) { var (b, o) = Loc(a); for (int i = 0; i < 4; i++) b[o + i] = (byte)(v >> (8 * i)); }
    void Write(uint a, byte[] data) { var (b, o) = Loc(a); data.CopyTo(b, o); }

    // -- setup ----------------------------------------------------------------
    void WriteStatic(bool runningShoes)
    {
        Write(0x080000AC, "BPEE"u8.ToArray());
        W32(S["gSaveBlock1Ptr"], Sb1);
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
            [MtLedgeS] = mb["MB_JUMP_SOUTH"], [MtWater] = mb["MB_POND_WATER"],
        };
        foreach (var (mt, beh) in attrs) W16(RomAttrP + (uint)mt * 2, beh);
        uint general = S["gTileset_General"];   // the primary tileset lives where the real one does
        W32(general + 0x10, RomAttrP);
        W32(RomTilesetS + 0x10, RomAttrS);
        W32(RomLayout + 0x08, RomBorder);
        W32(RomLayout + 0x10, general);
        W32(RomLayout + 0x14, RomTilesetS);
        // border block: a forest, like Littleroot's (canopy over trunks)
        int[] border = { 0x1D4, 0x1D5, 0x1DC, 0x1DD };
        for (int i = 0; i < 4; i++) W16(RomBorder + (uint)i * 2, border[i] | 1 << 10 | 3 << 12);
        W32(S["gMapHeader"], RomLayout);
    }

    static int Pack((int mt, int col, int elev) t) => t.mt | t.col << 10 | t.elev << 12;

    void LoadMap(FakeMapSpec spec, (int x, int y) start)
    {
        _spec = spec;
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
        foreach (var (hx, hy, mirrored) in spec.Houses)
        {
            var block = mirrored ? MapFeatures.HouseDoorLeft : MapFeatures.HouseDoorRight;
            for (int j = 0; j < MapFeatures.HouseSize; j++)
            for (int i = 0; i < MapFeatures.HouseSize; i++)
            {
                int k = (hy + j + O) * _bw + hx + i + O;
                blocks[k] = blocks[k] & ~G.GridMetatileMask | block[j, i];
            }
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
        SetObj(0, 0xFF, 0, start.x, start.y, Dir.South, player: true);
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
        Simulate(fresh, _keys);
        _prevKeys = _keys;
        Frame++;
    }

    public byte[]? VideoRgba()
    {
        // placeholder screen: the fake has no graphics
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

    void ShowText(IEnumerable<string> pages, bool yesNo = false)
    {
        _pages = pages.ToList();
        _menuPending = yesNo;
        Lock(true);
        DrawPage();
    }

    void DrawPage()
    {
        var enc = GameText.Encode(_pages[0], _d);
        Write(S["gStringVar4"], enc);
        W8(S["sFieldMessageBoxMode"], 2);
        uint p = S["sTextPrinters"];
        W32(p, S["gStringVar4"] + (uint)enc.Length - 1);   // printed instantly
        W8(p + 0x1B, 1);
        W8(p + 0x1C, 1);   // RENDER_STATE_WAIT
    }

    void CloseText() { W8(S["sFieldMessageBoxMode"], 0); W8(S["sTextPrinters"] + 0x1B, 0); }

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
        if (_encounterFrames > 0)
        {
            if (--_encounterFrames == 0) W32(S["gMain"] + 4, S["CB2_Overworld"] | 1);
            return;
        }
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
        if (U8(S["sFieldMessageBoxMode"]) != 0)
        {
            if ((fresh & (Keys.A | Keys.B)) != 0)
            {
                _pages.RemoveAt(0);
                if (_pages.Count > 0) DrawPage();
                else if (_menuPending) { _menuPending = false; OpenMenu(); }
                else { CloseText(); Lock(false); }
            }
            return;
        }
        if (U8(S["sLockFieldControls"]) != 0) return;
        SimulateNpcs();

        uint b = Obj(0);
        var (x, y) = PlayerPos;
        bool wasMoving = _stepFrames > 0;
        if (_stepFrames > 0)
        {
            if (--_stepFrames > 0) return;
            SetCoords(b + 0x14, x, y);
            W8(pa + 3, 0);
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
        if (mt == MtLedgeS && dir == Dir.South) { tx += vx; ty += vy; }
        else if (col != 0 || NpcAt(tx, ty) != null || (elev is not (0 or 15) && elev != 3)) return;   // bump
        if (ty < 0 && _spec.North is { } north)
        {
            int nh = north.Rows.Length;
            LoadMap(north, (tx, ty + nh));
            ty += nh;
            b = Obj(0);
        }
        SetCoords(b + 0x14, x, y);
        SetCoords(b + 0x10, tx, ty);
        W8(pa + 3, 1);
        _stepFrames = (held & Keys.B) != 0 ? 8 : 16;
    }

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
            W32(S["gMain"] + 4, S["BattleMainCB2"] | 1);
            _encounterFrames = 60;
            return true;
        }
        return false;
    }

    /// <summary>A small Littleroot-like playground for the demo (hand-drawn, not the game's map):
    /// forest edges with a gap north to Route 101, Littleroot's two houses where the real town
    /// has them (with their real metatiles and mailboxes), a lab, flower beds and a pond.
    /// Route 101 has tall grass with wild encounters.</summary>
    public static FakeEmerald Demo(int gender = 0)
    {
        var route = new FakeMapSpec
        {
            Rows = new[]
            {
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
            Group = 0, Num = 16,
            Npcs = { new FakeNpc(1, 10, 6, Gfx: 12, Text: "This is ROUTE 101.", Wander: true) },
        };
        var town = new FakeMapSpec
        {
            Rows = new[]
            {
                "tutututu....tutututu",
                "TUTUTUTU....TUTUTUTU",
                "tu................tu",
                "TU................TU",
                "..hhhhh......hhhhh..",
                "..#####......#####..",
                "..#####......#####..",
                "ff#####......#####.f",
                "f.#####s....s#####ff",
                "....................",
                "....#######.........",
                "....#######...~~~...",
                "....#######...~~~...",
                "....fff..s..........",
                "tu..fff...........tu",
                "TU................TU",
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
                new FakeNpc(5, 8, 13, Gfx: 64, Text: "I study wild creatures out in the tall grass."),
            },
            Triggers = { [(12, 14)] = "Hey! You stepped on a trigger tile." },
            Houses = { (2, 4, false), (13, 4, true) },   // Brendan's and May's, as in the real town
            North = route,
        };
        return new FakeEmerald(town, (8, 9), gender: gender);
    }
}
