// Events derived by comparing two snapshots; nothing is hooked in the game. Mirrors emerald/events.py.
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

public sealed record GameEvent(string Kind, IReadOnlyDictionary<string, object> Data)
{
    public override string ToString() =>
        (Kind + " " + string.Join(" ", Data.Select(kv => $"{kv.Key}={kv.Value}"))).Trim();
}

public static class Events
{
    static GameEvent E(string kind, params (string k, object v)[] data) =>
        new(kind, data.ToDictionary(d => d.k, d => d.v));

    public static List<GameEvent> Diff(Snapshot? prev, Snapshot cur)
    {
        var ev = new List<GameEvent>();
        string M(Mode m) => m.ToString().ToLowerInvariant();
        if (prev == null)
        {
            ev.Add(E("sync", ("map", cur.MapName), ("mode", M(cur.Mode))));
            return ev;
        }
        if ((prev.MapGroup, prev.MapNum) != (cur.MapGroup, cur.MapNum))
            ev.Add(cur.MapShift is { } shift
                ? E("map_changed", ("from", prev.MapName), ("to", cur.MapName), ("via", "connection"), ("dx", shift.Dx), ("dy", shift.Dy))
                : E("map_changed", ("from", prev.MapName), ("to", cur.MapName), ("via", "warp")));
        if (prev.Mode != cur.Mode)
            ev.Add(E("mode_changed", ("from", M(prev.Mode)), ("to", M(cur.Mode)), ("screen", cur.Screen)));
        else if (prev.Screen != cur.Screen)
            ev.Add(E("screen_changed", ("from", prev.Screen), ("to", cur.Screen)));

        if (prev.Battle == null && cur.Battle != null) ev.Add(E("battle_started", ("type_flags", $"0x{cur.Battle.TypeFlags:x}")));
        else if (prev.Battle != null && cur.Battle == null) ev.Add(E("battle_ended", ("outcome", prev.Battle.Outcome)));

        if (prev.Text == null && cur.Text != null) ev.Add(E("text_opened", ("text", cur.Text.Full)));
        else if (prev.Text != null && cur.Text == null) ev.Add(E("text_closed"));
        else if (prev.Text != null && cur.Text != null && prev.Text.Full != cur.Text.Full) ev.Add(E("text_changed", ("text", cur.Text.Full)));

        if (prev.Menu == null && cur.Menu != null)
            ev.Add(E("menu_opened", ("kind", cur.Menu.Kind), ("cursor", cur.Menu.Cursor), ("options", cur.Menu.Max - cur.Menu.Min + 1)));
        else if (prev.Menu != null && cur.Menu == null) ev.Add(E("menu_closed", ("cursor", prev.Menu.Cursor)));
        else if (prev.Menu != null && cur.Menu != null && prev.Menu.Cursor != cur.Menu.Cursor) ev.Add(E("menu_cursor", ("cursor", cur.Menu.Cursor)));

        if (prev.Player != null && cur.Player != null && (prev.Player.X, prev.Player.Y) != (cur.Player.X, cur.Player.Y))
            ev.Add(E("player_step", ("x", cur.Player.X), ("y", cur.Player.Y), ("facing", cur.Player.Facing)));

        var before = prev.Objects.Where(o => !o.IsPlayer).Select(o => (o.Slot, o.LocalId, o.GfxId)).ToHashSet();
        var after = cur.Objects.Where(o => !o.IsPlayer).Select(o => (o.Slot, o.LocalId, o.GfxId)).ToHashSet();
        foreach (var o in after.Except(before).OrderBy(o => o.Slot))
            ev.Add(E("object_spawned", ("slot", o.Slot), ("local_id", o.LocalId), ("gfx", o.GfxId)));
        foreach (var o in before.Except(after).OrderBy(o => o.Slot))
            ev.Add(E("object_despawned", ("slot", o.Slot), ("local_id", o.LocalId), ("gfx", o.GfxId)));
        return ev;
    }
}
