// Turns intents ("talk to the NPC in front of me", "pick option 1") into button presses.
// The player moves with direct input (raw keys, see EmeraldHost.RawKeys); intents cover
// the actions around that. Each runs one frame at a time, checks the result every frame,
// and gives up cleanly when the game takes control away.
//
// Every intent ends Done or Aborted with a reason, e.g. "started:script", "not_adjacent",
// "script", "screen:BattleMainCB2", "replaced", "user_input".
//
// The controller runs in the native bridge (native/src/controller.cpp), inside the host
// loop; these classes mirror its intents.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Threading;

namespace Emerald.Bridge;

public enum IntentStatus { Queued, Running, Done, Aborted }

public enum IntentKind { Face, Interact, AdvanceText, Choose, Press }

public sealed class Intent
{
    static int _nextId;

    public int Id { get; } = Interlocked.Increment(ref _nextId);
    public IntentKind Kind { get; }
    public IntentStatus Status { get; internal set; } = IntentStatus.Queued;
    public string Reason { get; internal set; } = "";
    public bool Finished => Status is IntentStatus.Done or IntentStatus.Aborted;

    // arguments
    public int X { get; init; }
    public int Y { get; init; }
    public int? LocalId { get; init; }
    public Dir Direction { get; init; }
    public bool UntilClosed { get; init; }
    public int Index { get; init; }
    public uint Buttons { get; init; }
    public int Frames { get; init; } = 1;

    Intent(IntentKind kind) => Kind = kind;

    public static Intent Face(Dir direction) => new(IntentKind.Face) { Direction = direction };

    /// <summary>Talk to an NPC (by local id) standing next to the player: turn to it, press A.</summary>
    public static Intent Interact(int localId) => new(IntentKind.Interact) { LocalId = localId };

    /// <summary>Interact with the tile next to the player (sign, PC, item ball...): turn to it, press A.</summary>
    public static Intent InteractAt(int x, int y) => new(IntentKind.Interact) { X = x, Y = y };

    /// <summary>Press A once the text box is ready. With untilClosed, keep going until the box
    /// closes, a menu appears or the script ends (never answers menus).</summary>
    public static Intent AdvanceText(bool untilClosed = false) => new(IntentKind.AdvanceText) { UntilClosed = untilClosed };

    /// <summary>Move the yes/no or multichoice cursor to index and confirm. -1 cancels (B).</summary>
    public static Intent Choose(int index) => new(IntentKind.Choose) { Index = index };

    /// <summary>Raw buttons held for frames, then released.</summary>
    public static Intent Press(uint buttons, int frames = 1) => new(IntentKind.Press) { Buttons = buttons, Frames = frames };

    internal IntentArgs Args => new()
    {
        Kind = (int)Kind, X = X, Y = Y, HasLocalId = LocalId.HasValue ? 1 : 0, LocalId = LocalId ?? 0,
        Direction = (int)Direction, UntilClosed = UntilClosed ? 1 : 0, Index = Index, Buttons = Buttons, Frames = Frames,
    };

    public override string ToString() => Kind switch
    {
        IntentKind.Face => $"#{Id} face {Direction}",
        IntentKind.Interact => LocalId is int l ? $"#{Id} interact npc {l}" : $"#{Id} interact ({X},{Y})",
        IntentKind.AdvanceText => $"#{Id} advance_text{(UntilClosed ? " until_closed" : "")}",
        IntentKind.Choose => $"#{Id} choose {Index}",
        _ => $"#{Id} press {Buttons:x} x{Frames}",
    } + (Finished ? $" -> {Status.ToString().ToLowerInvariant()} {Reason}" : "");
}

[StructLayout(LayoutKind.Sequential)]
internal struct IntentArgs
{
    public int Kind, X, Y, HasLocalId, LocalId, Direction, UntilClosed, Index;
    public uint Buttons;
    public int Frames;
}

/// <summary>The intents of a host: what runs, and what's queued and finished.</summary>
public sealed class Controller
{
    public const int ScriptStartTimeout = 40;   // frames to wait for a script after pressing A
    public const int MenuStepTimeout = 30;

    readonly HostHandle _host;
    readonly Dictionary<int, Intent> _intents = new();   // submitted and not drained yet
    readonly List<Intent> _finished = new();

    internal Controller(HostHandle host) => _host = host;

    public Intent? Current => Native.br_host_current(_host, out var id) != 0 ? _intents.GetValueOrDefault(id) : null;

    public bool Busy => Native.br_host_busy(_host) != 0;

    public Intent Submit(Intent intent, bool replace = true)
    {
        var args = intent.Args;
        if (Native.br_host_submit(_host, intent.Id, ref args, replace ? 1 : 0) == 0) throw new BridgeException(Native.LastError);
        _intents[intent.Id] = intent;
        TakeUpdates();
        return intent;
    }

    public void Cancel(string reason = "cancelled")
    {
        Native.br_host_cancel(_host, reason);
        TakeUpdates();
    }

    public List<Intent> DrainFinished()
    {
        var outp = _finished.ToList();
        _finished.Clear();
        return outp;
    }

    internal void TakeUpdates() => Apply(JsonDocument.Parse(Native.TakeBytes(Native.br_host_take_updates(_host))).RootElement);

    /// <summary>Mirror the native intents' status changes ([id, status, reason] each).</summary>
    internal void Apply(JsonElement updates)
    {
        foreach (var u in updates.EnumerateArray())
        {
            if (!_intents.TryGetValue(u[0].GetInt32(), out var it)) continue;
            it.Status = (IntentStatus)u[1].GetInt32();
            it.Reason = u[2].GetString()!;
            if (it.Finished)
            {
                _finished.Add(it);
                _intents.Remove(it.Id);
            }
        }
    }
}
