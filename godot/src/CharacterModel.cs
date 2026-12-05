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
//
// A ledge jump shows the pack's Jump clip, but only its pose: the clip is a jump of its own
// (crouch, a leap of about its own height, a landing squash), while the hop itself is the
// game's (World3D lifts the whole character along Presentation.Track.Hop). So the clip's
// airborne part plays while the game's hop is in the air and its landing squash after, and
// the model is lowered by however far the clip lifts the lower foot, so the feet follow the
// game's hop and not the clip's.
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
    Skeleton3D? _skeleton;
    int _footL = -1, _footR = -1;
    float _footRest;   // the lower foot's height standing (model space)

    // The Jump clip, as fractions of its length: the leap leaves the ground at 0.18 and lands at
    // 0.60, then the knees take the landing until about 0.85. The game's hop is in the air
    // until frame 28 of its 32 (sJumpY_High), so that maps to the leap and the rest to the landing.
    const float JumpClipTakeOff = 0.18f, JumpClipLand = 0.60f, JumpClipEnd = 0.85f, GameLand = 28f / 32f;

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
        _skeleton = FindSkeleton(_model);
        if (_skeleton != null)
        {
            _footL = Bone(_skeleton, "Foot.L", "Foot_L");
            _footR = Bone(_skeleton, "Foot.R", "Foot_R");
            if (_footL >= 0 && _footR >= 0) _footRest = LowerFoot();
        }
        return true;
    }

    static int Bone(Skeleton3D sk, params string[] names)
    {
        foreach (var n in names)
            if (sk.FindBone(n) is var i and >= 0) return i;
        return -1;
    }

    static Skeleton3D? FindSkeleton(Node node)
    {
        if (node is Skeleton3D sk) return sk;
        foreach (var c in node.GetChildren())
            if (FindSkeleton(c) is { } found) return found;
        return null;
    }

    /// <summary>The height of the lower foot in the model's own space, as posed now.</summary>
    float LowerFoot()
    {
        // the skeleton's place in the model from the local transforms in between (not the global
        // ones: Load runs before the character is in the scene tree)
        var toModel = Transform3D.Identity;
        for (Node? n = _skeleton; n != null && n != _model; n = n.GetParent())
            if (n is Node3D n3) toModel = n3.Transform * toModel;
        float l = (toModel * _skeleton!.GetBoneGlobalPose(_footL)).Origin.Y;
        float r = (toModel * _skeleton.GetBoneGlobalPose(_footR)).Origin.Y;
        return Mathf.Min(l, r);
    }

    /// <summary>Where in the Jump clip to be, as a fraction, at a point of the game's hop.</summary>
    static float JumpClipAt(float p) => p < GameLand
        ? Mathf.Lerp(JumpClipTakeOff, JumpClipLand, p / GameLand)
        : Mathf.Lerp(JumpClipLand, JumpClipEnd, (p - GameLand) / (1f - GameLand));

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
        if (_model != null) _model.Position = Vector3.Zero;
        if (idle) { anim = "Idle"; speed = 1f; }
        else if (t.Jump && _hasJump)
        {
            // the clip follows the game's jump (see the top of the file)
            if (_player.CurrentAnimation != "Jump") _player.Play("Jump");
            _player.SpeedScale = 0f;
            _player.Seek(JumpClipAt(t.Progress(frame)) * _player.CurrentAnimationLength, true);
            if (_footL >= 0 && _footR >= 0)
            {
                float lift = Mathf.Max(0f, LowerFoot() - _footRest);
                _model!.Position = new Vector3(0, -lift * _model.Scale.Y, 0);
            }
            return;
        }
        else if (t.Duration <= 8) { anim = "Run"; speed = RunSpeed; }
        else { anim = "Walk"; speed = WalkSpeed; }
        if (_player.CurrentAnimation != anim) _player.Play(anim);
        _player.SpeedScale = speed;
    }
}
