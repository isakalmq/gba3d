// Optional 3D layer: a primitive 3D mirror of the overworld built from the same collision
// grid and Presentation as the 2D view (boxes for walls, coloured floor, capsules for
// people, a follow camera). It's a starting point to swap real models into: tiles come
// from MapGrid (rebuilt when Host.GridVersion changes), people from Presentation tracks.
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

    void Rebuild(MapGrid grid)
    {
        foreach (var c in _tiles.GetChildren()) c.QueueFree();
        var d = Session.Host.Data;
        // one MultiMesh per kind of block, so even large maps are a handful of draw calls
        var batches = new Dictionary<string, (Mesh mesh, Material mat, List<Transform3D> xf)>
        {
            ["floor"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Mat(new Color(0.55f, 0.6f, 0.45f)), new()),
            ["floor_dark"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Mat(new Color(0.3f, 0.33f, 0.28f)), new()),
            ["wall"] = (new BoxMesh { Size = new Vector3(1, 1.2f, 1) }, Mat(new Color(0.5f, 0.48f, 0.46f)), new()),
            ["grass"] = (new BoxMesh { Size = new Vector3(0.92f, 0.22f, 0.92f) }, Mat(new Color(0.22f, 0.55f, 0.24f)), new()),
            ["water"] = (new BoxMesh { Size = new Vector3(1, 0.1f, 1) }, Mat(new Color(0.2f, 0.42f, 0.8f)), new()),
            ["ledge"] = (new BoxMesh { Size = new Vector3(1, 0.35f, 1) }, Mat(new Color(0.85f, 0.6f, 0.3f)), new()),
            ["door"] = (new BoxMesh { Size = new Vector3(0.9f, 1.0f, 0.2f) }, Mat(new Color(0.55f, 0.32f, 0.15f)), new()),
        };
        var (mw, mh) = grid.MapBounds;
        for (int y = -G.MapOffset; y < mh + G.MapOffset; y++)
        for (int x = -G.MapOffset; x < mw + G.MapOffset + 1; x++)
        {
            if (!grid.InBuffer(x, y) || grid.Block(x + G.MapOffset, y + G.MapOffset) == G.GridUndefined) continue;
            bool inside = x >= 0 && y >= 0 && x < mw && y < mh;
            int beh = grid.BehaviorAtMap(x, y);
            string name = d.MbNames.TryGetValue(beh, out var n) ? n : "";
            float h = FloorHeight(grid.ElevationAt(x, y));
            var at = new Vector3(x + 0.5f, h, y + 0.5f);
            if (d.Surfable.Contains(beh)) { batches["water"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.05f, 0))); continue; }
            batches[inside ? "floor" : "floor_dark"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.1f, 0)));
            if (name.Contains("DOOR")) batches["door"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.5f, 0.4f)));
            else if (name.StartsWith("MB_JUMP_")) batches["ledge"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.17f, 0)));
            else if (grid.CollisionAt(x, y) != 0) batches["wall"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.6f, 0)));
            else if (d.Encounter.Contains(beh)) batches["grass"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.11f, 0)));
        }
        foreach (var (kind, (mesh, mat, xf)) in batches)
        {
            if (xf.Count == 0) continue;
            var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = mesh, InstanceCount = xf.Count };
            for (int i = 0; i < xf.Count; i++) mm.SetInstanceTransform(i, xf[i]);
            _tiles.AddChild(new MultiMeshInstance3D { Name = kind, Multimesh = mm, MaterialOverride = mat });
        }
    }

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

        if (pres.Player is { } pl)
        {
            var at = pl.At(frame);
            var target = new Vector3(at.X + 0.5f, 0.5f, at.Y + 0.5f);
            _camera.Position = target + CameraOffset;
            _camera.LookAt(target, Vector3.Up);
        }
    }

    public override void _UnhandledInput(InputEvent ev)
    {
        if (ev is not InputEventMouseButton { Pressed: true } mb || Session.Snapshot.Mode == Mode.Screen) return;
        if (mb.ButtonIndex is not (MouseButton.Left or MouseButton.Right)) return;
        var from = _camera.ProjectRayOrigin(mb.Position);
        var dir = _camera.ProjectRayNormal(mb.Position);
        if (Mathf.Abs(dir.Y) < 1e-4f) return;
        float t = -from.Y / dir.Y;   // intersect the ground plane y = 0
        if (t <= 0) return;
        var hit = from + dir * t;
        int x = Mathf.FloorToInt(hit.X), y = Mathf.FloorToInt(hit.Z);
        if (mb.ButtonIndex == MouseButton.Left) Session.Submit(Intent.GoTo(x, y, exact: mb.ShiftPressed));
        else Session.Submit(MapView2D.ObjectAt(Session.Snapshot, x, y) is { } o ? Intent.Interact(o.LocalId) : Intent.InteractAt(x, y));
        GetViewport().SetInputAsHandled();
    }
}
