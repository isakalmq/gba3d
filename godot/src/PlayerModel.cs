// The player's 3D model: an animated, skinned character (Quaternius "Ultimate Animated
// Character Pack", CC0) that plays Idle / Walk / Run in step with the game.
//
// The game only moves the player tile by tile. The Presentation track for the player says
// when a step started and how long it lasts (16 frames walking, 8 running, 32 for a ledge
// jump), so the animation follows the real movement: Walk or Run while a step is in
// progress, with playback speed matched to the step length so the feet keep pace, and
// Idle once the player has stood still for a few frames. The body turns smoothly toward
// the facing direction.
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class PlayerModel : Node3D
{
    public const string Folder = "res://assets/quaternius_characters/";
    /// <summary>Models by gPlayerAvatar.gender: 0 = Brendan, 1 = May.</summary>
    public static readonly string[] ModelsByGender = { "Casual2_Male", "Casual_Female" };

    /// <summary>Colours by material name. The pack's "Skin" is near-black in this export, and the
    /// outfits are recoloured in the spirit of the GBA sprites (red tops; Brendan's white cap
    /// stands in as light hair, May has brown hair and blue shorts).</summary>
    static readonly System.Collections.Generic.Dictionary<string, Color>[] OutfitsByGender =
    {
        new() { ["Skin"] = new(0.93f, 0.73f, 0.6f), ["Hair"] = new(0.88f, 0.88f, 0.86f), ["Shirt"] = new(0.78f, 0.16f, 0.13f),
                ["Pants"] = new(0.16f, 0.16f, 0.2f), ["Belt"] = new(0.12f, 0.12f, 0.12f) },
        new() { ["Skin"] = new(0.95f, 0.76f, 0.63f), ["Hair"] = new(0.45f, 0.27f, 0.13f), ["Shirt"] = new(0.82f, 0.15f, 0.16f),
                ["Pants"] = new(0.2f, 0.35f, 0.75f), ["Belt"] = new(0.85f, 0.85f, 0.85f) },
    };

    /// <summary>Height of the character in tiles (the GBA player sprite is 16x32 px, two tiles tall).</summary>
    const float TargetHeight = 1.5f;
    // Playback speeds that keep the feet roughly in step with a 16-frame (walk) and an 8-frame
    // (run) tile. Animation lengths: Walk 1.25 s, Run 0.875 s.
    const float WalkSpeed = 1.45f, RunSpeed = 1.25f;
    const int IdleAfterFrames = 4;   // steps are back to back; don't flicker to Idle between them

    public string ModelName { get; private set; } = "";
    public string CurrentAnimation => _player?.CurrentAnimation ?? "";

    AnimationPlayer? _player;
    Node3D? _model;
    float _yaw;
    double _stillSince = -1;
    bool _hasJump;

    public bool Load(string name, int gender = 0)
    {
        var path = Folder + name + ".glb";
        if (!ResourceLoader.Exists(path) || GD.Load<PackedScene>(path) is not { } scene)
        {
            GD.PushWarning($"player model {path} not found");
            return false;
        }
        _model?.QueueFree();
        _model = scene.Instantiate<Node3D>();
        AddChild(_model);
        ModelName = name;

        // Normalise the size: the rest pose's mesh bounds give the height.
        var aabb = MeshBounds(_model, Transform3D.Identity);
        if (aabb.Size.Y > 0.01f) _model.Scale = Vector3.One * (TargetHeight / aabb.Size.Y);

        Recolour(_model, OutfitsByGender[gender == 1 ? 1 : 0]);
        _player = FindPlayer(_model);
        if (_player != null)
        {
            foreach (var anim in new[] { "Idle", "Walk", "Run" })
                if (_player.HasAnimation(anim)) _player.GetAnimation(anim).LoopMode = Animation.LoopModeEnum.Linear;
            _hasJump = _player.HasAnimation("Jump");
            _player.PlaybackDefaultBlendTime = 0.12;
            _player.Play("Idle");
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

    static void Recolour(Node node, System.Collections.Generic.Dictionary<string, Color> colours)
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

    static float Yaw(Dir d) => d switch
    {
        Dir.South => 0, Dir.North => Mathf.Pi, Dir.East => Mathf.Pi / 2, Dir.West => -Mathf.Pi / 2, _ => 0,
    };

    /// <summary>Called every rendered frame with the player's presentation track.</summary>
    public void UpdateFrom(Presentation.Track t, double frame, double delta)
    {
        // turn toward the facing direction (fast, like the GBA's instant turn, but not a snap)
        _yaw = Mathf.LerpAngle(_yaw, Yaw(t.Facing), (float)Mathf.Min(1.0, delta * 18));
        Rotation = new Vector3(0, _yaw, 0);
        if (_player == null) return;

        bool stepping = frame - t.StartFrame < t.Duration && t.From != t.To;
        if (stepping) _stillSince = -1;
        else if (_stillSince < 0) _stillSince = frame;
        bool idle = !stepping && frame - _stillSince >= IdleAfterFrames;

        string anim;
        float speed;
        if (idle) { anim = "Idle"; speed = 1f; }
        else if (t.Jump && _hasJump) { anim = "Jump"; speed = 1.6f; }
        else if (t.Duration <= 8) { anim = "Run"; speed = RunSpeed; }
        else { anim = "Walk"; speed = WalkSpeed; }
        if (_player.CurrentAnimation != anim) _player.Play(anim);
        _player.SpeedScale = speed;
    }
}
