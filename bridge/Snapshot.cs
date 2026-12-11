// A semantic snapshot of Emerald's state, read from memory once per frame by the native
// bridge (native/src/snapshot.cpp); struct offsets come from the pokeemerald decomp.
// Coordinates are map coordinates (as in the decomp's map.json), not +7 buffer coords.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;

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
    public string Box(int lines = 2) => Native.TakeString(Native.br_text_box(Shown, Waiting ? 1 : 0, lines));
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
    /// <summary>The same snapshot in the native bridge, the previous one for the next read
    /// (it carries the field as last seen untouched). Not for clients.</summary>
    internal SnapshotHandle? Native { get; init; }

    public ObjectInfo? ObjectByLocalId(int localId) =>
        Objects.FirstOrDefault(o => o.LocalId == localId && !o.IsPlayer);
}

public static class SnapshotReader
{
    /// <summary>Whether the game had finished its work for the frame when the frame ended.
    /// Its main loop ends in WaitForVBlank, which clears INTR_FLAG_VBLANK in gMain.intrCheck
    /// (+0x1C) and spins until the VBlank interrupt sets it again; a frame ends as VBlank
    /// starts, before that interrupt is handled. So the bit is clear when the game was waiting
    /// for the frame to end, and still set from the frame before when it was busy, e.g.
    /// loading the next map, with its memory half updated.</summary>
    public static bool FrameFinished(IMemory mem, EmeraldData d) =>
        Flag(mem, m => Bridge.Native.br_frame_finished(d.Native, m));

    /// <summary>Whether the dialogue frame is on BG0: its top-left corner tile in BG0's tilemap
    /// buffer (sGpuBgConfigs2[0].tilemap). DrawDialogueFrame puts it there and
    /// ClearDialogWindowAndFrame (HideFieldMessageBox: closemessage, release) clears it.</summary>
    public static bool DialogueFrameShown(IMemory mem, EmeraldData d) =>
        Flag(mem, m => Bridge.Native.br_dialogue_frame_shown(d.Native, m));

    static bool Flag(IMemory mem, Func<MemoryHandle, int> f) => CallbackMemory.Use(mem, m => f(m) switch
    {
        1 => true,
        0 => false,
        _ => throw new BridgeException(Bridge.Native.LastError),
    });

    /// <param name="prev">The previous snapshot, if any; fields that describe a change
    /// (<see cref="Snapshot.MapShift"/>) need it.</param>
    public static Snapshot Read(IMemory mem, EmeraldData d, uint frame = 0, Snapshot? prev = null)
    {
        var h = CallbackMemory.Use(mem, m =>
        {
            var p = prev?.Native;
            bool added = false;
            try
            {
                p?.DangerousAddRef(ref added);
                return new SnapshotHandle(Bridge.Native.Check(Bridge.Native.br_snapshot_read(
                    d.Native, m, frame, p?.DangerousGetHandle() ?? IntPtr.Zero)));
            }
            finally { if (added) p!.DangerousRelease(); }
        });
        return FromNative(h, d);
    }

    internal static Snapshot FromNative(SnapshotHandle h, EmeraldData d)
    {
        var json = Bridge.Native.TakeBytes(Bridge.Native.br_snapshot_json(h));
        using var doc = JsonDocument.Parse(json);
        return FromJson(doc.RootElement, h, d);
    }

    static unsafe Snapshot FromJson(JsonElement j, SnapshotHandle h, EmeraldData d)
    {
        static int I(JsonElement e, string n) => e.GetProperty(n).GetInt32();
        static bool B(JsonElement e, string n) => e.GetProperty(n).GetBoolean();
        static string S(JsonElement e, string n) => e.GetProperty(n).GetString()!;
        static Dir D(JsonElement e, string n) => (Dir)e.GetProperty(n).GetInt32();
        static JsonElement? Opt(JsonElement e, string n) =>
            e.GetProperty(n) is { ValueKind: not JsonValueKind.Null } v ? v : null;
        static List<string> Strings(JsonElement e) => e.EnumerateArray().Select(x => x.GetString()!).ToList();

        PlayerInfo? player = Opt(j, "player") is { } p
            ? new PlayerInfo(I(p, "x"), I(p, "y"), I(p, "elevation"), D(p, "facing"), I(p, "flags"),
                OnBike: B(p, "onBike"), Surfing: B(p, "surfing"), Moving: B(p, "moving"), Turning: B(p, "turning"),
                Behavior: I(p, "behavior"), HasRunningShoes: B(p, "hasRunningShoes"), ObjectSlot: I(p, "objectSlot"),
                Gender: I(p, "gender"), Running: B(p, "running"))
            : null;
        var objects = j.GetProperty("objects").EnumerateArray().Select(o => new ObjectInfo(
            Slot: I(o, "slot"), LocalId: I(o, "localId"), GfxId: I(o, "gfxId"), Gfx: S(o, "gfx"),
            X: I(o, "x"), Y: I(o, "y"), PrevX: I(o, "prevX"), PrevY: I(o, "prevY"), Elevation: I(o, "elevation"),
            Facing: D(o, "facing"), MovementDir: D(o, "movementDir"), MovementType: I(o, "movementType"),
            TrainerType: I(o, "trainerType"), Moving: B(o, "moving"), Invisible: B(o, "invisible"),
            Offscreen: B(o, "offscreen"), IsPlayer: B(o, "isPlayer"), Jumping: B(o, "jumping"))).ToList();
        TextInfo? text = Opt(j, "text") is { } t
            ? new TextInfo(S(t, "full"), S(t, "shown"), B(t, "printing"), B(t, "waiting"))
            : null;
        MenuInfo? menu = Opt(j, "menu") is { } m
            ? new MenuInfo(S(m, "kind"), I(m, "cursor"), I(m, "min"), I(m, "max")) { Items = Strings(m.GetProperty("items")) }
            : null;
        BattleInfo? battle = Opt(j, "battle") is { } b
            ? new BattleInfo(b.GetProperty("typeFlags").GetUInt32(), I(b, "outcome"), I(b, "actionCursor"), I(b, "moveCursor"))
            : null;
        MapShift? shift = Opt(j, "mapShift") is { } ms ? new MapShift(I(ms, "dx"), I(ms, "dy")) : null;
        SaveInfo? save = Opt(j, "saveInfo") is { } si
            ? new SaveInfo(S(si, "location"),
                si.GetProperty("rows").EnumerateArray().Select(r => new SaveInfoRow(S(r, "label"), S(r, "value"))).ToList(),
                I(si, "gender"))
            : null;
        var f = j.GetProperty("fade");
        var fade = new ScreenFade(f.GetProperty("amount").GetSingle(), f.GetProperty("r").GetByte(),
                                  f.GetProperty("g").GetByte(), f.GetProperty("b").GetByte());

        FieldComposite? composite = null;
        if (Bridge.Native.br_snapshot_composite(h, out var field, out var overlay, out var cf) != 0)
        {
            const int W = Gba.Width, H = Gba.Height;
            composite = new FieldComposite(W, H, new ReadOnlySpan<float>((void*)field, W * H * 4).ToArray(),
                new ReadOnlySpan<byte>((void*)overlay, W * H * 4).ToArray(), cf.ToFade());
        }

        int group = I(j, "mapGroup"), num = I(j, "mapNum");
        return new Snapshot(j.GetProperty("frame").GetUInt32(), (Mode)I(j, "mode"), S(j, "screen"),
            group, num, S(j, "mapName"), player, objects, text, menu, battle,
            B(j, "fieldLocked"), B(j, "scriptRunning"), B(j, "fading"), I(j, "mapLayoutId"),
            Strings(j.GetProperty("tasks")), MapLoaded: B(j, "mapLoaded"), MapShift: shift, Fade: fade,
            WindowFrame: I(j, "windowFrame"), SaveInfo: save, FieldComposite: composite)
        { Native = h };
    }
}
