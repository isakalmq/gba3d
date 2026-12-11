// Events derived by comparing two snapshots; nothing is hooked in the game. The diff runs in
// the native bridge (native/src/events.cpp).
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;

namespace Emerald.Bridge;

public sealed record GameEvent(string Kind, IReadOnlyDictionary<string, object> Data)
{
    public override string ToString() =>
        (Kind + " " + string.Join(" ", Data.Select(kv => $"{kv.Key}={kv.Value}"))).Trim();
}

public static class Events
{
    public static List<GameEvent> Diff(Snapshot? prev, Snapshot cur)
    {
        var c = cur.Native ?? throw new ArgumentException("the snapshot wasn't read by the bridge");
        var p = prev?.Native;
        bool added = false;
        try
        {
            p?.DangerousAddRef(ref added);
            var json = Native.TakeBytes(Native.br_events_diff(p?.DangerousGetHandle() ?? IntPtr.Zero, c));
            using var doc = JsonDocument.Parse(json);
            return Parse(doc.RootElement);
        }
        finally { if (added) p!.DangerousRelease(); }
    }

    /// <summary>Events as the native bridge writes them: kind and data, a direction as {"dir": n}.</summary>
    internal static List<GameEvent> Parse(JsonElement events)
    {
        var outp = new List<GameEvent>();
        foreach (var e in events.EnumerateArray())
        {
            var data = new Dictionary<string, object>();
            foreach (var kv in e.GetProperty("data").EnumerateObject())
                data[kv.Name] = kv.Value.ValueKind switch
                {
                    JsonValueKind.Number => kv.Value.GetInt32(),
                    JsonValueKind.String => kv.Value.GetString()!,
                    _ => (Dir)kv.Value.GetProperty("dir").GetInt32(),
                };
            outp.Add(new GameEvent(e.GetProperty("kind").GetString()!, data));
        }
        return outp;
    }
}
