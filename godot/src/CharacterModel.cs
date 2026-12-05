// An animated 3D character (Quaternius "Ultimate Animated Character Pack", CC0) that plays
// Idle / Walk / Run in step with the game. Used for the player and for every NPC that has
// a look in Characters.cs.
//
// The game only moves objects tile by tile. Each object's Presentation track says when a
// step started and how long it lasts (16 frames walking, 8 running, 32 for a ledge jump),
// so the animation follows the real movement: Walk or Run while a step is in progress,
// with playback speed matched to the step length so the feet keep pace, and Idle once the
// character has stood still for a few frames. The body turns smoothly toward the facing
// direction.
using System.Collections.Generic;
using Godot;

namespace Gba3d;

public partial class CharacterModel : Node3D
{
    public const string Folder = "res://assets/quaternius_characters/";

    // Playback speeds that keep the feet roughly in step with a 16-frame (walk) and an 8-frame
    // (run) tile. Animation lengths: Walk 1.25 s, Run 0.875 s.
    const float WalkSpeed = 1.45f, RunSpeed = 1.25f;
    const int IdleAfterFrames = 4;   // steps are back to back; don't flicker to Idle between them

    /// <summary>The look currently loaded (null before the first successful Load).</summary>
    public CharacterLook? Look { get; private set; }
    public string CurrentAnimation => _player?.CurrentAnimation ?? "";

    AnimationPlayer? _player;
    Node3D? _model;
    float _yaw;
    bool _yawSet;
    double _stillSince = -1;
    bool _hasJump;

    // One loaded scene per model file, shared by every character that uses it.
    static readonly Dictionary<string, PackedScene?> Scenes = new();

    static PackedScene? Scene(string name)
    {
        if (Scenes.TryGetValue(name, out var s)) return s;
        var path = Folder + name + ".glb";
        s = ResourceLoader.Exists(path) ? GD.Load<PackedScene>(path) : null;
        if (s == null) GD.PushWarning($"character model {path} not found");
        return Scenes[name] = s;
    }

    public bool Load(CharacterLook look)
    {
        if (Scene(look.Model) is not { } scene) return false;
        _model?.QueueFree();
        _model = scene.Instantiate<Node3D>();
        AddChild(_model);
        Look = look;

        // Normalise the size: the rest pose's mesh bounds give the height. Width stretches
        // the body sideways and front to back (a heavier build from the same mesh).
        var aabb = MeshBounds(_model, Transform3D.Identity);
        float s = aabb.Size.Y > 0.01f ? look.Height / aabb.Size.Y : 1f;
        _model.Scale = new Vector3(s * look.Width, s, s * look.Width);

        Recolour(_model, look.Colours);
        _player = FindPlayer(_model);
        if (_player != null)
        {
            foreach (var anim in new[] { "Idle", "Walk", "Run" })
                if (_player.HasAnimation(anim)) _player.GetAnimation(anim).LoopMode = Animation.LoopModeEnum.Linear;
            _hasJump = _player.HasAnimation("Jump");
            _player.PlaybackDefaultBlendTime = 0.12;
            _player.Play("Idle");
            // NPCs standing side by side shouldn't breathe in unison
            _player.Seek(GD.Randf() * _player.CurrentAnimationLength, true);
        }
        return true;
    }

    static Aabb MeshBounds(Node node, Transform3D parent)
    {
        var xf = node is Node3D n3 ? parent * n3.Transform : parent;
        var box = new Aabb();
        bool any = false;
        if (node is MeshInstance3D { Mesh: { } mesh })
        {
            box = xf * mesh.GetAabb();
            any = true;
        }
        foreach (var c in node.GetChildren())
        {
            var sub = MeshBounds(c, xf);
            if (sub.Size == Vector3.Zero) continue;
            box = any ? box.Merge(sub) : sub;
            any = true;
        }
        return box;
    }

    static void Recolour(Node node, IReadOnlyDictionary<string, Color> colours)
    {
        if (node is MeshInstance3D { Mesh: { } mesh } mi)
            for (int i = 0; i < mesh.GetSurfaceCount(); i++)
                if (mesh.SurfaceGetMaterial(i) is BaseMaterial3D m && colours.TryGetValue(m.ResourceName, out var c))
                {
                    var copy = (BaseMaterial3D)m.Duplicate();
                    copy.AlbedoColor = c;
                    mi.SetSurfaceOverrideMaterial(i, copy);
                }
        foreach (var child in node.GetChildren()) Recolour(child, colours);
    }

    static AnimationPlayer? FindPlayer(Node node)
    {
        if (node is AnimationPlayer p) return p;
        foreach (var c in node.GetChildren())
            if (FindPlayer(c) is { } found) return found;
        return null;
    }

    /// <summary>Called every rendered frame with the character's presentation track.</summary>
    public void UpdateFrom(Presentation.Track t, double frame, double delta)
    {
        // turn toward the facing direction (fast, like the GBA's instant turn, but not a snap);
        // a character that just appeared faces the right way at once
        float want = World3D.Yaw(t.Facing);
        _yaw = _yawSet ? Mathf.LerpAngle(_yaw, want, (float)Mathf.Min(1.0, delta * 18)) : want;
        _yawSet = true;
        Rotation = new Vector3(0, _yaw, 0);
        if (_player == null) return;

        bool stepping = frame - t.StartFrame < t.Duration && t.From != t.To;
        if (stepping) _stillSince = -1;
        else if (_stillSince < 0) _stillSince = frame;
        bool idle = !stepping && frame - _stillSince >= IdleAfterFrames;

        string anim;
        float speed;
        if (idle) { anim = "Idle"; speed = 1f; }
        else if (t.Jump && _hasJump)
        {
            // the clip follows the jump itself, so it lands when the game does however long the
            // clip is, and starts over for a jump straight after another
            if (_player.CurrentAnimation != "Jump") _player.Play("Jump");
            _player.SpeedScale = 0f;
            _player.Seek(t.Progress(frame) * _player.CurrentAnimationLength, true);
            return;
        }
        else if (t.Duration <= 8) { anim = "Run"; speed = RunSpeed; }
        else { anim = "Walk"; speed = WalkSpeed; }
        if (_player.CurrentAnimation != anim) _player.Play(anim);
        _player.SpeedScale = speed;
    }
}
