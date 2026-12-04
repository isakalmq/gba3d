// Optional 3D layer: a 3D mirror of the overworld built from the same map grid and
// Presentation as the 2D view. Trees, flowers and signs are dressed with our models of the
// General tileset's (assets/interior, built in Blender by tools/blender/interior), and tall
// grass with Kenney Nature Kit models (CC0), at the places MapFeatures finds them. Littleroot's two
// houses are our own model (assets/littleroot, built in Blender by
// tools/blender/littleroot_house.py); other buildings are still boxes. Maps with a room file
// (assets/interior/rooms/<MAP>.json, written by tools/blender/interior/room.py) are their
// models instead of tile boxes: a room's furniture, or a whole town (Petalburg). People are
// animated Quaternius characters (CC0) chosen by sprite in
// Characters.cs, or capsules for sprites without one. Right-click an adjacent NPC or tile to interact.
// Tiles come from MapGrid (rebuilt when Host.GridVersion changes), people from
// Presentation tracks.
//
// Coordinates: tile (x, y) occupies world [x, x+1] x [y, y+1] on the XZ plane; +Z is south.
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Serialization;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class World3D : Node3D
{
    public GameSession Session { get; set; } = null!;

    Camera3D _camera = null!;
    Node3D _tiles = null!;
    Godot.Environment _env = null!;
    DirectionalLight3D _sun = null!;
    const float SunEnergy = 0.85f, AmbientEnergy = 0.9f;
    /// <summary>Light scale in modelled rooms: indoors is dimmer than the outdoor sun. At 0.55
    /// Brendan's floor and rug come out at about the GBA's colours.</summary>
    const float IndoorLight = 0.55f;
    /// <summary>The light scale the map asks for (IndoorLight in rooms, a town's own "light"),
    /// and the one shown: it eases towards the target, so crossing into a town that is lit
    /// differently (Petalburg is lit as rooms are) doesn't flash.</summary>
    float _lightTarget = 1f, _light = 1f;
    static readonly Color Sky = new(0.55f, 0.72f, 0.9f);
    readonly Dictionary<int, Person> _people = new();
    int _builtVersion = -1;

    /// <summary>Camera tilt below the horizon; the GBA is top-down, so fairly steep.</summary>
    const float CameraPitchDeg = 60f;
    const float CameraFovDeg = 40f;
    /// <summary>The ground the GBA screen shows around the player: 240x160 px = 15x10 tiles.</summary>
    const float GbaTilesAcross = 15f, GbaTilesDown = 10f;
    /// <summary>Camera distance multiplier on top of the GBA-sized framing (mouse wheel), 0.6 .. 4.</summary>
    public float Zoom { get; set; } = 1f;
    /// <summary>Force a player model (file name in assets/quaternius_characters); null = by the save's gender.</summary>
    public string? PlayerModelOverride { get; set; }
    /// <summary>The player's current animation (for the HUD); empty when drawn as a capsule.</summary>
    public string PlayerAnimation { get; private set; } = "";

    static StandardMaterial3D Mat(Color c) => new() { AlbedoColor = c, Roughness = 0.9f };

    public override void _Ready()
    {
        _camera = new Camera3D { Fov = CameraFovDeg, Current = true };
        AddChild(_camera);
        AddChild(_sun = new DirectionalLight3D
        {
            // Softer sun: a little dimmer and warmer, with lighter, blurred shadows.
            RotationDegrees = new Vector3(-55, 35, 0), LightEnergy = SunEnergy, LightColor = new Color(1f, 0.97f, 0.9f),
            ShadowEnabled = true, ShadowOpacity = 0.6f, ShadowBlur = 2f,
        });
        var env = _env = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Color, BackgroundColor = Sky,
            AmbientLightSource = Godot.Environment.AmbientSource.Color, AmbientLightColor = new Color(0.6f, 0.62f, 0.7f),
            AmbientLightEnergy = AmbientEnergy,
            TonemapMode = Godot.Environment.ToneMapper.Filmic,
        };
        AddChild(new WorldEnvironment { Environment = env });
        _tiles = new Node3D { Name = "Tiles" };
        AddChild(_tiles);
    }

    static float FloorHeight(int elev) => elev is 0 or 15 ? 0 : (elev - 3) * 0.5f;

    /// <summary>Where a person on (x, y) stands: the floor for their elevation, or in a modelled
    /// town, on its water surface when the tile is water (surfing).</summary>
    float StandHeight(MapGrid g, int x, int y)
    {
        var (mw, mh) = g.MapBounds;
        if (_room is { Outdoor: true } town && x >= 0 && y >= 0 && x < mw && y < mh &&
            Session.Host.Data.Surfable.Contains(g.BehaviorAtMap(x, y)))
            return town.WaterLevel;
        return FloorHeight(g.ElevationAt(x, y));
    }

    // -- props: Kenney Nature Kit (CC0), see assets/kenney_nature/License.txt, and our own
    //    models of the General tileset's trees, flowers and signs (assets/interior) ----------
    const string Assets = "res://assets/kenney_nature/";
    static readonly string[] TreeModels = { "tree_oak", "tree_default", "tree_detailed", "tree_fat", "tree_oak" };
    static readonly string[] FlowerModels = { "flower_redA", "flower_redB", "flower_yellowA", "flower_yellowB", "flower_purpleA" };
    readonly Dictionary<string, List<(Mesh mesh, Transform3D local)>> _models = new();

    /// <summary>The meshes inside a GLB, each with its transform in the model (Kenney models
    /// are one mesh; ours can be several). Empty if the file is missing.</summary>
    List<(Mesh mesh, Transform3D local)> Parts(string path)
    {
        if (_models.TryGetValue(path, out var parts)) return parts;
        parts = new();
        if (ResourceLoader.Exists(path) && GD.Load<PackedScene>(path) is { } scene)
        {
            var root = scene.Instantiate<Node3D>();
            FindMeshes(root, Transform3D.Identity, parts);
            root.Free();
        }
        if (parts.Count == 0) GD.PushWarning($"model {path} not found");
        return _models[path] = parts;
    }

    static void FindMeshes(Node node, Transform3D parent, List<(Mesh, Transform3D)> into)
    {
        var xf = node is Node3D n3 ? parent * n3.Transform : parent;
        if (node is MeshInstance3D { Mesh: { } mesh }) into.Add((mesh, xf));
        foreach (var c in node.GetChildren()) FindMeshes(c, xf, into);
    }

    /// <summary>Our model of a General-tileset feature (tree, flowers, sign) if it has been
    /// built, else null and the Kenney stand-in is used.</summary>
    static string? Ours(string name) =>
        ResourceLoader.Exists(InteriorAssets + name + ".glb") ? InteriorAssets + name + ".glb" : null;

    /// <summary>Stable pseudo-random value in [0, 1) per tile and salt, so props don't reshuffle on rebuild.</summary>
    static float Hash(int x, int y, int salt)
    {
        uint h = (uint)(x * 73856093) ^ (uint)(y * 19349663) ^ (uint)(salt * 83492791);
        h ^= h >> 13; h *= 0x5bd1e995; h ^= h >> 15;
        return (h & 0xFFFFFF) / (float)0x1000000;
    }

    static Transform3D Place(Vector3 at, float yaw, float scale) =>
        new(new Basis(Vector3.Up, yaw).Scaled(new Vector3(scale, scale, scale)), at);

    // -- buildings: whole scenes, few per map (a mirrored house needs its own instance) --
    const string LittlerootAssets = "res://assets/littleroot/";
    readonly Dictionary<string, PackedScene?> _scenes = new();

    void PlaceScene(string name, Transform3D xf, string dir = LittlerootAssets)
    {
        string path = dir + name + ".glb";
        if (!_scenes.TryGetValue(path, out var scene))
        {
            scene = _scenes[path] = ResourceLoader.Exists(path) ? GD.Load<PackedScene>(path) : null;
            if (scene == null) GD.PushWarning($"model {name} not found");
        }
        if (scene?.Instantiate<Node3D>() is not { } node) return;
        node.Transform = xf;
        _tiles.AddChild(node);
    }

    // -- rooms: interiors modelled piece by piece (tools/blender/interior) -----------------
    const string InteriorAssets = "res://assets/interior/";

    sealed record RoomPiece(string Name, float[] Position, float Yaw);
    sealed record RoomFile(string Map, RoomPiece[] Pieces)
    {
        /// <summary>A town rather than a room: lit by the sun and sky, and only the map itself is
        /// modelled; around it (the border block and the next maps) is drawn from the tiles.</summary>
        public bool Outdoor { get; init; }
        /// <summary>The height of a town's water surface, where people on water tiles are drawn.</summary>
        [JsonPropertyName("water_level")] public float WaterLevel { get; init; }
        /// <summary>A town's light, as a scale of the outdoor sun and ambient (rooms use IndoorLight).</summary>
        public float Light { get; init; } = 1f;
    }
    bool _wasOutdoor;

    void SetLight(float scale, bool now)
    {
        _lightTarget = scale;
        if (now) _light = scale;
        ApplyLight();
    }

    void ApplyLight()
    {
        _sun.LightEnergy = SunEnergy * _light;
        _env.AmbientLightEnergy = AmbientEnergy * _light;
    }
    /// <summary>The current map's room file, if it has one.</summary>
    RoomFile? _room;

    /// <summary>The room file for a map (named by the bridge's map name), or null: most maps
    /// have none and are drawn from their tiles.</summary>
    static RoomFile? LoadRoom(string map)
    {
        string path = InteriorAssets + "rooms/" + map + ".json";
        if (!FileAccess.FileExists(path)) return null;
        try
        {
            return JsonSerializer.Deserialize<RoomFile>(FileAccess.GetFileAsString(path),
                new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
        }
        catch (JsonException e)
        {
            GD.PushWarning($"room file {path}: {e.Message}");
            return null;
        }
    }

    /// <summary>Places a room's models. Room coordinates are map coordinates: tile (x, y)
    /// spans [x, x+1] x [y, y+1], as for the tiles, so the pieces need no offset. A piece that
    /// stands in many places (a town's trees) is drawn as one MultiMesh per mesh.</summary>
    void BuildRoom(RoomFile room)
    {
        foreach (var group in room.Pieces.GroupBy(p => p.Name))
        {
            var xfs = group.Select(p => new Transform3D(new Basis(Vector3.Up, Mathf.DegToRad(p.Yaw)),
                                                        new Vector3(p.Position[0], p.Position[1], p.Position[2]))).ToList();
            if (xfs.Count == 1)
            {
                PlaceScene(group.Key, xfs[0], InteriorAssets);
                continue;
            }
            var parts = Parts(InteriorAssets + group.Key + ".glb");
            for (int i = 0; i < parts.Count; i++)
            {
                var (mesh, local) = parts[i];
                var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = mesh, InstanceCount = xfs.Count };
                for (int k = 0; k < xfs.Count; k++) mm.SetInstanceTransform(k, xfs[k] * local);
                _tiles.AddChild(new MultiMeshInstance3D { Name = $"{group.Key}_{i}", Multimesh = mm });
            }
        }
    }

    void Rebuild(MapGrid grid)
    {
        foreach (var c in _tiles.GetChildren()) c.QueueFree();
        _room = LoadRoom(Session.Snapshot.MapName);
        if (_room is { Outdoor: false }) _wasOutdoor = false;
        // a modelled room replaces the tiles; around it is the dark of the indoor border
        if (_room is { Outdoor: false } room)
        {
            _env.BackgroundColor = Colors.Black;
            SetLight(IndoorLight, now: true);   // behind the warp's fade
            BuildRoom(room);
            return;
        }
        _env.BackgroundColor = Sky;
        // a town can ask for its own light: Petalburg's models are made to the same colours as
        // the rooms', so it is lit as they are; elsewhere the outdoor light is unchanged
        SetLight(_room?.Light ?? 1f, now: !_wasOutdoor);
        _wasOutdoor = true;
        // a modelled town replaces the map's own tiles; around it, the tiles are drawn as anywhere else
        if (_room != null) BuildRoom(_room);
        var d = Session.Host.Data;
        // one MultiMesh per kind of block / prop, so even large maps are a handful of draw calls
        // the tile boxes keep their look in a town lit lower than the outdoors (the next map
        // shows the same on both sides of a connection)
        float k = 1f / _lightTarget;
        StandardMaterial3D Box(float r, float g, float b) => Mat(new Color(Mathf.Min(r * k, 1), Mathf.Min(g * k, 1), Mathf.Min(b * k, 1)));
        var batches = new Dictionary<string, (Mesh mesh, Material? mat, List<Transform3D> xf)>
        {
            ["floor"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Box(0.33f, 0.5f, 0.26f), new()),
            ["floor_dark"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Box(0.24f, 0.38f, 0.2f), new()),
            ["wall"] = (new BoxMesh { Size = new Vector3(1, 1.2f, 1) }, Box(0.5f, 0.48f, 0.46f), new()),
            ["water"] = (new BoxMesh { Size = new Vector3(1, 0.1f, 1) }, Box(0.2f, 0.42f, 0.8f), new()),
            ["ledge"] = (new BoxMesh { Size = new Vector3(1, 0.35f, 1) }, Box(0.85f, 0.6f, 0.3f), new()),
            ["door"] = (new BoxMesh { Size = new Vector3(0.9f, 1.0f, 0.2f) }, Box(0.55f, 0.32f, 0.15f), new()),
        };
        // a prop by model name (Kenney's) or resource path (ours), one batch per mesh of the model
        void Prop(string model, Transform3D xf)
        {
            var parts = Parts(model.StartsWith("res://") ? model : Assets + model + ".glb");
            for (int i = 0; i < parts.Count; i++)
            {
                string key = model + "#" + i;
                if (!batches.TryGetValue(key, out var b)) batches[key] = b = (parts[i].mesh, null, new List<Transform3D>());
                b.xf.Add(xf * parts[i].local);
            }
        }
        string? ourTree = Ours("tree"), ourFlowers = Ours("flowers"), ourSign = Ours("sign");

        var (mw, mh) = grid.MapBounds;
        // in a modelled town the map's tiles are its models
        bool Modelled(int x, int y) => _room != null && x >= 0 && y >= 0 && x < mw && y < mh;
        const int Margin = 6;   // border forest drawn beyond the map buffer
        int x0 = -G.MapOffset - Margin, y0 = -G.MapOffset - Margin;
        int x1 = mw + G.MapOffset + 1 + Margin, y1 = mh + G.MapOffset + Margin;
        var features = MapFeatures.Find(grid, Margin);
        // tiles a house model stands on, its roof row included: no boxes or tufts there
        var underHouse = new HashSet<(int, int)>();
        features.RemoveAll(f => f.Kind == FeatureKind.Tree
            ? Modelled(f.X, f.Y) || Modelled(f.X + 1, f.Y) || Modelled(f.X, f.Y - 1) || Modelled(f.X + 1, f.Y - 1)
            : Modelled(f.X, f.Y));
        foreach (var f in features)
            if (f.Kind == FeatureKind.House)
                for (int j = 0; j < MapFeatures.HouseSize; j++)
                for (int i = 0; i < MapFeatures.HouseSize; i++)
                    underHouse.Add((f.X + i, f.Y + j));
        for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++)
        {
            if (Modelled(x, y)) continue;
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
            if (tree || MapFeatures.IsSignTile(grid, x, y) || underHouse.Contains((x, y))) continue;   // dressed below
            if (name.Contains("DOOR")) batches["door"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.5f, 0.4f)));
            else if (name.StartsWith("MB_JUMP_")) batches["ledge"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.17f, 0)));
            else if (grid.CollisionAt(x, y) != 0) batches["wall"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.6f, 0)));
            else if (MapFeatures.IsPlainGrass(grid, x, y) && Hash(x, y, 7) < 0.12f)
            {
                // a little greenery on plain grass
                var p = at + new Vector3(Hash(x, y, 8) - 0.5f, 0, Hash(x, y, 9) - 0.5f) * 0.6f;
                Prop("grass", Place(p, Hash(x, y, 11) * Mathf.Tau, 1.4f));
            }
        }

        foreach (var f in features)
        {
            int x = f.X, y = f.Y;
            float h = grid.DefinedAt(x, y) ? FloorHeight(grid.ElevationAt(x, y)) : 0;
            var centre = new Vector3(x + 0.5f, h, y + 0.5f);
            switch (f.Kind)
            {
                case FeatureKind.Tree:
                {
                    // a GBA tree is 2x2 tiles; stand it between the two trunk tiles (ours, as a
                    // town's room file places it), or slightly back (Kenney's)
                    if (ourTree != null) { Prop(ourTree, Place(new Vector3(x + 1f, h, y + 0.5f), 0, 1)); break; }
                    var at = new Vector3(x + 1f + (Hash(x, y, 1) - 0.5f) * 0.2f, h, y + 0.35f);
                    string model = TreeModels[(int)(Hash(x, y, 2) * TreeModels.Length)];
                    Prop(model, Place(at, Hash(x, y, 3) * Mathf.Tau, 2.3f + Hash(x, y, 4) * 0.5f));
                    break;
                }
                case FeatureKind.Flowers:
                    if (ourFlowers != null) { Prop(ourFlowers, Place(centre, 0, 1)); break; }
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
                    // face the camera (south, +Z): ours faces it already, Kenney's is turned round
                    if (ourSign != null) Prop(ourSign, Place(centre, 0, 1));
                    else Prop("sign", Place(centre, Mathf.Pi, 2.2f));
                    break;
                case FeatureKind.House:
                {
                    // the model's origin is the middle of the four building rows, below the roof
                    // row; May's house is Brendan's mirrored (Godot flips culling for that)
                    int front = y + MapFeatures.HouseSize - 1;
                    float fh = grid.DefinedAt(x + 2, front) ? FloorHeight(grid.ElevationAt(x + 2, front)) : 0;
                    var basis = f.Mirrored ? Basis.FromScale(new Vector3(-1, 1, 1)) : Basis.Identity;
                    PlaceScene("littleroot_house", new Transform3D(basis, new Vector3(x + MapFeatures.HouseSize / 2f, fh, y + 3)));
                    break;
                }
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
            var mmi = new MultiMeshInstance3D { Name = kind.Replace("/", "_").Replace(":", ""), Multimesh = mm };
            if (mat != null) mmi.MaterialOverride = mat;
            _tiles.AddChild(mmi);
        }
    }

    /// <summary>One drawn person: an animated character when their sprite has a look in
    /// Characters, else a capsule with a nose. The label shows an NPC's local id.</summary>
    sealed class Person
    {
        public Node3D Root = null!;
        public CharacterModel? Model;
        public MeshInstance3D? Body;
        public Label3D Label = null!;
        public CharacterLook? Look;
    }

    Person MakePerson(CharacterLook? look)
    {
        var p = new Person { Root = new Node3D(), Look = look };
        if (look != null)
        {
            var model = new CharacterModel();
            if (model.Load(look)) { p.Model = model; p.Root.AddChild(model); }
            else model.Free();
        }
        if (p.Model == null)
        {
            p.Body = new MeshInstance3D { Mesh = new CapsuleMesh { Radius = 0.3f, Height = 1.0f }, Position = new Vector3(0, 0.5f, 0) };
            var nose = new MeshInstance3D { Mesh = new BoxMesh { Size = new Vector3(0.15f, 0.15f, 0.25f) }, Position = new Vector3(0, 0.75f, 0.3f) };
            nose.MaterialOverride = Mat(Colors.Black);
            p.Root.AddChild(p.Body);
            p.Root.AddChild(nose);
        }
        float top = p.Model != null ? look!.Height : 1.0f;
        p.Label = new Label3D { Position = new Vector3(0, top + 0.3f, 0), Billboard = BaseMaterial3D.BillboardModeEnum.Enabled, FontSize = 48, PixelSize = 0.006f };
        p.Root.AddChild(p.Label);
        AddChild(p.Root);
        return p;
    }

    internal static float Yaw(Dir d) => d switch
    {
        Dir.South => 0, Dir.North => Mathf.Pi, Dir.East => Mathf.Pi / 2, Dir.West => -Mathf.Pi / 2, _ => 0,
    };

    /// <summary>The look for a track: the player's by gender (or --player-model), an NPC's by sprite.</summary>
    CharacterLook? LookFor(Presentation.Track t)
    {
        if (!t.IsPlayer)
            return Session.Host.Data.GfxNames.TryGetValue(t.GfxId, out var gfx) ? Characters.ForGfx(gfx) : null;
        var look = Characters.ForPlayer(Session.Snapshot.Player?.Gender ?? 0);
        return PlayerModelOverride is { } m ? Characters.WithModel(look, m) : look;
    }

    public override void _Process(double delta)
    {
        if (_light != _lightTarget)
        {
            _light = Mathf.MoveToward(_light, _lightTarget, (float)delta * 0.9f);   // about half a second
            ApplyLight();
        }
        var host = Session.Host;
        // The grid is re-read whenever the map is loaded, so its version alone says when to
        // rebuild. (The snapshot's map id changes before the new map is loaded, during a warp.)
        if (host.Grid is { } grid && host.GridVersion != _builtVersion)
        {
            Rebuild(grid);
            _builtVersion = host.GridVersion;
        }
        var pres = Session.Presentation;
        double frame = pres.RenderFrame;
        var seen = new HashSet<int>();
        PlayerAnimation = "";
        foreach (var t in pres.Tracks)
        {
            seen.Add(t.Slot);
            var look = LookFor(t);
            if (_people.TryGetValue(t.Slot, out var p) && p.Look != look)
            {
                p.Root.QueueFree();   // sprite changed (or the player's gender): rebuild
                _people.Remove(t.Slot);
            }
            if (!_people.TryGetValue(t.Slot, out p)) _people[t.Slot] = p = MakePerson(look);

            p.Root.Visible = t.Visible;
            var pos = t.At(frame);
            float h = host.Grid is { } g ? StandHeight(g, Mathf.RoundToInt(pos.X), Mathf.RoundToInt(pos.Y)) : 0;
            p.Root.Position = new Vector3(pos.X + 0.5f, h + t.Hop(frame) * 0.6f, pos.Y + 0.5f);
            p.Label.Text = t.IsPlayer ? "" : t.LocalId.ToString();
            if (p.Model != null)
            {
                p.Model.UpdateFrom(t, frame, delta);
                if (t.IsPlayer) PlayerAnimation = p.Model.CurrentAnimation;
                continue;
            }
            p.Root.Rotation = new Vector3(0, Yaw(t.Facing), 0);
            var color = t.IsPlayer ? Colors.White : t.TrainerType != 0 ? new Color(0.9f, 0.47f, 0.35f) : new Color(0.75f, 0.55f, 0.95f);
            if (p.Body!.MaterialOverride is not StandardMaterial3D m || m.AlbedoColor != color) p.Body.MaterialOverride = Mat(color);
        }
        foreach (var slot in new List<int>(_people.Keys))
            if (!seen.Contains(slot)) { _people[slot].Root.QueueFree(); _people.Remove(slot); }

        if (pres.Player is { } pl)
        {
            var at = pl.At(frame);
            var target = new Vector3(at.X + 0.5f, 0.5f, at.Y + 0.5f);
            _camera.Position = target + CameraOffset() * Zoom;
            _camera.LookAt(target, Vector3.Up);
        }
    }

    /// <summary>
    /// Offset from the player that frames the same 15x10 tiles as the GBA screen (at least
    /// that much in both directions, whatever the window's shape). Fov is vertical; seen at a
    /// pitch, the ground's depth is foreshortened by sin(pitch).
    /// </summary>
    Vector3 CameraOffset()
    {
        var size = GetViewport().GetVisibleRect().Size;
        float aspect = size.Y > 0 ? size.X / size.Y : 1.5f;
        float pitch = Mathf.DegToRad(CameraPitchDeg);
        float halfHeight = Mathf.Max(GbaTilesDown / 2 * Mathf.Sin(pitch), GbaTilesAcross / 2 / aspect);
        float distance = halfHeight / Mathf.Tan(Mathf.DegToRad(CameraFovDeg) / 2);
        return new Vector3(0, Mathf.Sin(pitch), Mathf.Cos(pitch)) * distance;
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
