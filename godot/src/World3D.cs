// Optional 3D layer: a 3D mirror of the overworld built from the same map grid and
// Presentation as the 2D view. Trees, flowers, signs and tall grass are dressed with
// Kenney Nature Kit models (CC0) at the places MapFeatures finds them; buildings are
// still boxes and people capsules. Right-click an adjacent NPC or tile to interact.
// Tiles come from MapGrid (rebuilt when Host.GridVersion changes), people from
// Presentation tracks.
//
// Coordinates: tile (x, y) occupies world [x, x+1] x [y, y+1] on the XZ plane; +Z is south.
using System.Collections.Generic;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class World3D : Node3D
{
    public GameSession Session { get; set; } = null!;

    Camera3D _camera = null!;
    Node3D _tiles = null!;
    readonly Dictionary<int, (Node3D root, MeshInstance3D body, MeshInstance3D nose, Label3D label)> _people = new();
    int _builtVersion = -1;
    (int, int) _builtMap = (-1, -1);

    static readonly Vector3 CameraOffset = new(0, 9, 6.5f);
    /// <summary>Camera distance multiplier (mouse wheel), 0.6 .. 4.</summary>
    public float Zoom { get; set; } = 1f;
    /// <summary>Force a player model (file name in assets/quaternius_characters); null = by the save's gender.</summary>
    public string? PlayerModelOverride { get; set; }
    PlayerModel? _playerModel;
    public string PlayerAnimation => _playerModel?.CurrentAnimation ?? "";
    int _playerGender = -1;

    static StandardMaterial3D Mat(Color c) => new() { AlbedoColor = c, Roughness = 0.9f };

    public override void _Ready()
    {
        _camera = new Camera3D { Fov = 40, Current = true };
        AddChild(_camera);
        AddChild(new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-55, 35, 0), ShadowEnabled = true, LightEnergy = 1.1f,
        });
        var env = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Color, BackgroundColor = new Color(0.55f, 0.72f, 0.9f),
            AmbientLightSource = Godot.Environment.AmbientSource.Color, AmbientLightColor = new Color(0.6f, 0.62f, 0.7f),
            AmbientLightEnergy = 0.7f,
        };
        AddChild(new WorldEnvironment { Environment = env });
        _tiles = new Node3D { Name = "Tiles" };
        AddChild(_tiles);
    }

    static float FloorHeight(int elev) => elev is 0 or 15 ? 0 : (elev - 3) * 0.5f;

    // -- props: Kenney Nature Kit (CC0), see assets/kenney_nature/License.txt ----------
    const string Assets = "res://assets/kenney_nature/";
    static readonly string[] TreeModels = { "tree_oak", "tree_default", "tree_detailed", "tree_fat", "tree_oak" };
    static readonly string[] FlowerModels = { "flower_redA", "flower_redB", "flower_yellowA", "flower_yellowB", "flower_purpleA" };
    readonly Dictionary<string, (Mesh mesh, Transform3D local)?> _models = new();

    /// <summary>The mesh inside a GLB (Kenney models are one mesh with embedded materials).</summary>
    (Mesh mesh, Transform3D local)? Model(string name)
    {
        if (_models.TryGetValue(name, out var m)) return m;
        m = null;
        if (ResourceLoader.Exists(Assets + name + ".glb") && GD.Load<PackedScene>(Assets + name + ".glb") is { } scene)
        {
            var root = scene.Instantiate<Node3D>();
            if (FindMesh(root, Transform3D.Identity) is { } found) m = found;
            root.Free();
        }
        if (m == null) GD.PushWarning($"model {name} not found");
        return _models[name] = m;
    }

    static (Mesh, Transform3D)? FindMesh(Node node, Transform3D parent)
    {
        var xf = node is Node3D n3 ? parent * n3.Transform : parent;
        if (node is MeshInstance3D { Mesh: { } mesh }) return (mesh, xf);
        foreach (var c in node.GetChildren())
            if (FindMesh(c, xf) is { } r) return r;
        return null;
    }

    /// <summary>Stable pseudo-random value in [0, 1) per tile and salt, so props don't reshuffle on rebuild.</summary>
    static float Hash(int x, int y, int salt)
    {
        uint h = (uint)(x * 73856093) ^ (uint)(y * 19349663) ^ (uint)(salt * 83492791);
        h ^= h >> 13; h *= 0x5bd1e995; h ^= h >> 15;
        return (h & 0xFFFFFF) / (float)0x1000000;
    }

    static Transform3D Place(Vector3 at, float yaw, float scale) =>
        new(new Basis(Vector3.Up, yaw).Scaled(new Vector3(scale, scale, scale)), at);

    void Rebuild(MapGrid grid)
    {
        foreach (var c in _tiles.GetChildren()) c.QueueFree();
        var d = Session.Host.Data;
        // one MultiMesh per kind of block / prop, so even large maps are a handful of draw calls
        var batches = new Dictionary<string, (Mesh mesh, Material? mat, List<Transform3D> xf)>
        {
            ["floor"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Mat(new Color(0.33f, 0.5f, 0.26f)), new()),
            ["floor_dark"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Mat(new Color(0.24f, 0.38f, 0.2f)), new()),
            ["wall"] = (new BoxMesh { Size = new Vector3(1, 1.2f, 1) }, Mat(new Color(0.5f, 0.48f, 0.46f)), new()),
            ["water"] = (new BoxMesh { Size = new Vector3(1, 0.1f, 1) }, Mat(new Color(0.2f, 0.42f, 0.8f)), new()),
            ["ledge"] = (new BoxMesh { Size = new Vector3(1, 0.35f, 1) }, Mat(new Color(0.85f, 0.6f, 0.3f)), new()),
            ["door"] = (new BoxMesh { Size = new Vector3(0.9f, 1.0f, 0.2f) }, Mat(new Color(0.55f, 0.32f, 0.15f)), new()),
        };
        void Prop(string model, Transform3D xf)
        {
            if (!batches.TryGetValue(model, out var b))
            {
                if (Model(model) is not { } m) return;
                b = (m.mesh, null, new List<Transform3D>());
                batches[model] = b;
                _propLocal[model] = m.local;
            }
            b.xf.Add(xf * _propLocal[model]);
        }

        var (mw, mh) = grid.MapBounds;
        const int Margin = 6;   // border forest drawn beyond the map buffer
        int x0 = -G.MapOffset - Margin, y0 = -G.MapOffset - Margin;
        int x1 = mw + G.MapOffset + 1 + Margin, y1 = mh + G.MapOffset + Margin;
        for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++)
        {
            bool defined = grid.DefinedAt(x, y);
            bool tree = MapFeatures.IsTreeTile(grid, x, y);
            if (!defined)
            {
                // outside the buffer the game draws the border block; give border trees ground to stand on
                if (tree) batches["floor_dark"].xf.Add(new Transform3D(Basis.Identity, new Vector3(x + 0.5f, -0.1f, y + 0.5f)));
                continue;
            }
            bool inside = x >= 0 && y >= 0 && x < mw && y < mh;
            int beh = grid.BehaviorAtMap(x, y);
            string name = d.MbNames.TryGetValue(beh, out var n) ? n : "";
            float h = FloorHeight(grid.ElevationAt(x, y));
            var at = new Vector3(x + 0.5f, h, y + 0.5f);
            if (d.Surfable.Contains(beh)) { batches["water"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.05f, 0))); continue; }
            batches[inside ? "floor" : "floor_dark"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.1f, 0)));
            if (tree || grid.DrawnMetatileAt(x, y) == MapFeatures.Sign) continue;   // dressed below
            if (name.Contains("DOOR")) batches["door"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.5f, 0.4f)));
            else if (name.StartsWith("MB_JUMP_")) batches["ledge"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.17f, 0)));
            else if (grid.CollisionAt(x, y) != 0) batches["wall"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.6f, 0)));
            else if (grid.DrawnMetatileAt(x, y) == 1 && Hash(x, y, 7) < 0.12f)
            {
                // a little greenery on plain grass
                var p = at + new Vector3(Hash(x, y, 8) - 0.5f, 0, Hash(x, y, 9) - 0.5f) * 0.6f;
                Prop("grass", Place(p, Hash(x, y, 11) * Mathf.Tau, 1.4f));
            }
        }

        foreach (var f in MapFeatures.Find(grid, Margin))
        {
            int x = f.X, y = f.Y;
            float h = grid.DefinedAt(x, y) ? FloorHeight(grid.ElevationAt(x, y)) : 0;
            var centre = new Vector3(x + 0.5f, h, y + 0.5f);
            switch (f.Kind)
            {
                case FeatureKind.Tree:
                {
                    // a GBA tree is 2x2 tiles; stand it between the two trunk tiles, slightly back
                    var at = new Vector3(x + 1f + (Hash(x, y, 1) - 0.5f) * 0.2f, h, y + 0.35f);
                    string model = TreeModels[(int)(Hash(x, y, 2) * TreeModels.Length)];
                    Prop(model, Place(at, Hash(x, y, 3) * Mathf.Tau, 2.3f + Hash(x, y, 4) * 0.5f));
                    break;
                }
                case FeatureKind.Flowers:
                    for (int i = 0; i < 4; i++)
                    {
                        // a 2x2 cluster per tile, jittered, so beds read as patches rather than rows
                        var p = centre + new Vector3((i % 2 - 0.5f) * 0.5f + (Hash(x, y, 20 + i) - 0.5f) * 0.2f, 0,
                                                     (i / 2 - 0.5f) * 0.5f + (Hash(x, y, 30 + i) - 0.5f) * 0.2f);
                        string model = i == 3 && Hash(x, y, 5) < 0.25f ? "plant_bushSmall"
                            : FlowerModels[(int)(Hash(x, y, 40 + i) * FlowerModels.Length)];
                        Prop(model, Place(p, Hash(x, y, 50 + i) * Mathf.Tau, 2.2f));
                    }
                    break;
                case FeatureKind.Sign:
                    Prop("sign", Place(centre, 0, 2.2f));
                    break;
                case FeatureKind.TallGrass:
                    for (int i = 0; i < 3; i++)
                    {
                        var p = centre + new Vector3(Hash(x, y, 60 + i) - 0.5f, 0, Hash(x, y, 70 + i) - 0.5f) * 0.6f;
                        Prop(i == 0 ? "plant_bush" : "grass_large", Place(p, Hash(x, y, 80 + i) * Mathf.Tau, 2.0f));
                    }
                    break;
            }
        }

        foreach (var (kind, (mesh, mat, xf)) in batches)
        {
            if (xf.Count == 0) continue;
            var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = mesh, InstanceCount = xf.Count };
            for (int i = 0; i < xf.Count; i++) mm.SetInstanceTransform(i, xf[i]);
            var mmi = new MultiMeshInstance3D { Name = kind, Multimesh = mm };
            if (mat != null) mmi.MaterialOverride = mat;
            _tiles.AddChild(mmi);
        }
    }

    readonly Dictionary<string, Transform3D> _propLocal = new();

    (Node3D, MeshInstance3D, MeshInstance3D, Label3D) MakePerson()
    {
        var root = new Node3D();
        var body = new MeshInstance3D { Mesh = new CapsuleMesh { Radius = 0.3f, Height = 1.0f }, Position = new Vector3(0, 0.5f, 0) };
        var nose = new MeshInstance3D { Mesh = new BoxMesh { Size = new Vector3(0.15f, 0.15f, 0.25f) }, Position = new Vector3(0, 0.75f, 0.3f) };
        nose.MaterialOverride = Mat(Colors.Black);
        var label = new Label3D { Position = new Vector3(0, 1.35f, 0), Billboard = BaseMaterial3D.BillboardModeEnum.Enabled, FontSize = 48, PixelSize = 0.006f };
        root.AddChild(body);
        root.AddChild(nose);
        root.AddChild(label);
        AddChild(root);
        return (root, body, nose, label);
    }

    static float Yaw(Dir d) => d switch
    {
        Dir.South => 0, Dir.North => Mathf.Pi, Dir.East => Mathf.Pi / 2, Dir.West => -Mathf.Pi / 2, _ => 0,
    };

    public override void _Process(double delta)
    {
        var host = Session.Host;
        if (host.Grid is { } grid && (host.GridVersion != _builtVersion || (Session.Snapshot.MapGroup, Session.Snapshot.MapNum) != _builtMap))
        {
            Rebuild(grid);
            _builtVersion = host.GridVersion;
            _builtMap = (Session.Snapshot.MapGroup, Session.Snapshot.MapNum);
        }
        var pres = Session.Presentation;
        double frame = pres.RenderFrame;
        var seen = new HashSet<int>();
        foreach (var t in pres.Tracks)
        {
            if (t.IsPlayer && UpdatePlayer(t, frame, delta)) continue;
            seen.Add(t.Slot);
            if (!_people.TryGetValue(t.Slot, out var p))
            {
                var made = MakePerson();
                p = made;
                _people[t.Slot] = p;
            }
            var pos = t.At(frame);
            float h = host.Grid is { } g ? FloorHeight(g.ElevationAt(Mathf.RoundToInt(pos.X), Mathf.RoundToInt(pos.Y))) : 0;
            p.root.Position = new Vector3(pos.X + 0.5f, h + t.Hop(frame) * 0.6f, pos.Y + 0.5f);
            p.root.Rotation = new Vector3(0, Yaw(t.Facing), 0);
            var color = t.IsPlayer ? Colors.White : t.TrainerType != 0 ? new Color(0.9f, 0.47f, 0.35f) : new Color(0.75f, 0.55f, 0.95f);
            if (p.body.MaterialOverride is not StandardMaterial3D m || m.AlbedoColor != color) p.body.MaterialOverride = Mat(color);
            p.label.Text = t.IsPlayer ? "" : t.LocalId.ToString();
        }
        foreach (var slot in new List<int>(_people.Keys))
            if (!seen.Contains(slot)) { _people[slot].root.QueueFree(); _people.Remove(slot); }

        if (pres.Player == null && _playerModel != null) _playerModel.Visible = false;
        if (pres.Player is { } pl)
        {
            var at = pl.At(frame);
            var target = new Vector3(at.X + 0.5f, 0.5f, at.Y + 0.5f);
            _camera.Position = target + CameraOffset * Zoom;
            _camera.LookAt(target, Vector3.Up);
        }
    }

    /// <summary>Draw the player with the animated character model. False if no model is available
    /// (the player then gets a capsule like everyone else).</summary>
    bool UpdatePlayer(Presentation.Track t, double frame, double delta)
    {
        int gender = Session.Snapshot.Player?.Gender ?? 0;
        string want = PlayerModelOverride ?? PlayerModel.ModelsByGender[gender == 1 ? 1 : 0];
        if (_playerModel == null)
        {
            _playerModel = new PlayerModel { Name = "Player" };
            AddChild(_playerModel);
        }
        if ((_playerModel.ModelName != want || _playerGender != gender) && !_playerModel.Load(want, gender)) return false;
        _playerGender = gender;
        var pos = t.At(frame);
        float h = Session.Host.Grid is { } g ? FloorHeight(g.ElevationAt(Mathf.RoundToInt(pos.X), Mathf.RoundToInt(pos.Y))) : 0;
        _playerModel.Visible = true;
        _playerModel.Position = new Vector3(pos.X + 0.5f, h + t.Hop(frame) * 0.6f, pos.Y + 0.5f);
        _playerModel.UpdateFrom(t, frame, delta);
        return true;
    }

    public override void _UnhandledInput(InputEvent ev)
    {
        if (ev is InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.WheelUp or MouseButton.WheelDown } wheel)
        {
            Zoom = Mathf.Clamp(Zoom * (wheel.ButtonIndex == MouseButton.WheelUp ? 0.9f : 1.1f), 0.6f, 4f);
            GetViewport().SetInputAsHandled();
            return;
        }
        if (ev is not InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Right } mb) return;
        if (Session.Snapshot.Mode == Mode.Screen) return;
        var from = _camera.ProjectRayOrigin(mb.Position);
        var dir = _camera.ProjectRayNormal(mb.Position);
        if (Mathf.Abs(dir.Y) < 1e-4f) return;
        float t = -from.Y / dir.Y;   // intersect the ground plane y = 0
        if (t <= 0) return;
        var hit = from + dir * t;
        Session.Submit(MapView2D.InteractIntent(Session.Snapshot, Mathf.FloorToInt(hit.X), Mathf.FloorToInt(hit.Z)));
        GetViewport().SetInputAsHandled();
    }
}
