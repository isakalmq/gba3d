// Optional 3D layer: a 3D mirror of the overworld built from the same map grid and
// Presentation as the 2D view. Trees, flowers and signs are our own models (assets/overworld,
// built in Blender by tools/blender/overworld/), and tall grass and grass tufts Kenney Nature
// Kit models (CC0), at the places MapFeatures finds them. Ledges are pieces of a kit
// (assets/overworld/ledges.glb, tools/blender/overworld/ledges.py), one per ledge tile as
// MapFeatures/Ledges describe it. Littleroot's two houses and
// Professor Birch's lab are our own models too (assets/littleroot, built by
// tools/blender/littleroot_house.py and tools/blender/overworld/birch_lab.py), and so are
// Oldale's houses and every town's Pokémon Center and Poké Mart (assets/overworld); other
// buildings are still boxes. Rooms with a room file
// (assets/interior/rooms/<MAP>.json, written by tools/blender/interior/room.py) are their
// furniture models instead of tile boxes. People are
// animated Quaternius characters (CC0) chosen by sprite in
// Characters.cs, or capsules for sprites without one. Right-click an adjacent NPC or tile to interact.
// Tiles come from MapGrid (rebuilt when Host.GridVersion changes), people from
// Presentation tracks. Heights come from the map's height map (HeightMap, kept by hand per
// layout in bridge/data/heights): the ground is drawn per half-tile at its height, sloping
// over walkable transitions and stepping at ledges, and props and people stand on it.
//
// Coordinates: tile (x, y) occupies world [x, x+1] x [y, y+1] on the XZ plane; +Z is south.
using System.Collections.Generic;
using System.Text.Json;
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
    /// <summary>Sun and ambient light, the same indoors and out. At this level surfaces come out at
    /// about the GBA's colours (the models' colours are scaled by GAME_EXPOSURE for it): set on
    /// the floor and rug of Brendan's room and checked on Littleroot's lab roof and trees.</summary>
    const float SunEnergy = 0.47f, AmbientEnergy = 0.5f;
    static readonly Color Sky = new(0.55f, 0.72f, 0.9f);
    readonly Dictionary<int, Person> _people = new();
    int _builtVersion = -1;

    /// <summary>Camera tilt below the horizon; the GBA is top-down, so fairly steep.</summary>
    public const float DefaultPitchDeg = 60f;
    /// <summary>The camera's tilt (--pitch): lower shows heights better.</summary>
    public float PitchDeg { get; set; } = DefaultPitchDeg;
    const float HopHeight = 0.75f;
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

    /// <summary>The colour of each kind of ground (GroundMap); the margin beyond the map is
    /// drawn darker. Kinds without one (unknown, a tileset with no classes) get the plain floor.</summary>
    static readonly Dictionary<GroundKind, Color> GroundColours = new()
    {
        [GroundKind.Grass] = new Color(0.33f, 0.5f, 0.26f),
        [GroundKind.Path] = new Color(0.64f, 0.66f, 0.47f),
        [GroundKind.Dirt] = new Color(0.66f, 0.52f, 0.32f),
        [GroundKind.Sand] = new Color(0.84f, 0.78f, 0.56f),
        [GroundKind.Rock] = new Color(0.56f, 0.42f, 0.4f),
        [GroundKind.Boards] = new Color(0.55f, 0.38f, 0.2f),
        [GroundKind.Stone] = new Color(0.62f, 0.62f, 0.64f),
    };
    const float MarginShade = 0.75f;
    /// <summary>A drop from level ground at least this high is drawn as rock below a cap of
    /// the ground, CliffCap thick.</summary>
    const float CliffDrop = 0.5f, CliffCap = 0.15f;

    /// <summary>The floor of tile (x, y): one block per quadrant in the colour of its ground
    /// (or plain where the ground isn't known, or rock for a rock side), its top at the
    /// quadrant's height.</summary>
    static void GroundFloor(Dictionary<string, (Mesh mesh, Material? mat, List<Transform3D> xf)> batches,
                            GroundMap? ground, HeightMap heights, int x, int y, bool inside, bool step, bool rock = false,
                            System.Func<int, int, bool>? water = null)
    {
        bool known = ground != null && !rock;
        for (int q = 0; q < 4 && known; q++) known = GroundColours.ContainsKey(ground!.At(x, y, q));
        // the blocks reach down to the lowest ground around the tile, so no gap shows at a step
        float bottom = heights.Span(x, y).Low, land = bottom;
        foreach (var d in G.Dirs)
        {
            var (dx, dy) = G.Vec(d);
            float low = heights.Span(x + dx, y + dy).Low;
            bottom = Mathf.Min(bottom, low);
            if (water == null || !water(x + dx, y + dy)) land = Mathf.Min(land, low);
        }
        bottom -= 0.2f;
        // level ground above a sheer drop to other ground (grass with a rock rim along its
        // edge, a terrace's lip): a cap of its ground over a body of rock, so the drop shows
        // as a rock face (a bank above water stays ground)
        var cell = heights.Cell(x, y);
        bool cliff = !rock && cell.IsFlat && cell.Height - land >= CliffDrop;
        for (int q = 0; q < 4; q++)
        {
            string name;
            if (rock) name = "rock";
            else if (!known) name = inside ? "floor" : "floor_dark";
            else
            {
                var kind = ground!.At(x, y, q);
                name = $"ground_{kind}{(inside ? "" : "_dark")}";
                if (!batches.ContainsKey(name))
                {
                    var c = GroundColours[kind];
                    if (!inside) c = new Color(c.R * MarginShade, c.G * MarginShade, c.B * MarginShade);
                    batches[name] = (new BoxMesh { Size = new Vector3(0.5f, 1, 0.5f) }, Mat(c), new());
                }
            }
            float cx = x + (q & 1) * 0.5f + 0.25f, cz = y + (q >> 1) * 0.5f + 0.25f;
            var (top, gx, gz) = QuarterTop(heights, x, y, q, step);
            float t = Mathf.Max(top - bottom, 0.05f);
            if (cliff && t > CliffCap)
            {
                batches["rock"].xf.Add(new Transform3D(Basis.Identity.Scaled(new Vector3(1, t - CliffCap, 1)),
                                                       new Vector3(cx, bottom + (t - CliffCap) / 2, cz)));
                t = CliffCap;
            }
            // a sheared block: its top slopes with the ground, its sides stay upright
            var basis = new Basis(new Vector3(1, gx, 0), new Vector3(0, t, 0), new Vector3(0, gz, 1));
            batches[name].xf.Add(new Transform3D(basis, new Vector3(cx, top - t / 2, cz)));
        }
    }

    /// <summary>True if most of tile (x, y) shows rock.</summary>
    static bool IsRock(GroundMap ground, int x, int y)
    {
        int n = 0;
        for (int q = 0; q < 4; q++) if (ground.At(x, y, q) == GroundKind.Rock) n++;
        return n >= 2;
    }

    /// <summary>The top of quadrant q of tile (x, y): its height at the quadrant's middle and
    /// how it slopes (dh/dx, dh/dz). A step (a ledge) is level on either side, high on its
    /// high side.</summary>
    static (float h, float gx, float gz) QuarterTop(HeightMap hm, int x, int y, int q, bool step)
    {
        var c = hm.Cell(x, y);
        if (c.IsFlat) return (c.Height, 0, 0);
        float fx = (q & 1) * 0.5f + 0.25f, fy = (q >> 1) * 0.5f + 0.25f;
        var (lo, hi, a, b) = hm.Span(x, y);
        if (step) return (lo + (hi - lo) * (HeightMap.Progress(c, fx, fy) > 0.5f ? b : a), 0, 0);
        const float E = 0.05f;
        float px = x + fx, pz = y + fy;
        return (hm.At(px, pz), (hm.At(px + E, pz) - hm.At(px - E, pz)) / (2 * E), (hm.At(px, pz + E) - hm.At(px, pz - E)) / (2 * E));
    }

    public override void _Ready()
    {
        _camera = new Camera3D { Fov = CameraFovDeg, Current = true };
        AddChild(_camera);
        AddChild(_sun = new DirectionalLight3D
        {
            // Soft sun: dim and a little warm, with lighter, blurred shadows.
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

    // -- props: our overworld models (tools/blender/overworld) and, for grass, the Kenney
    //    Nature Kit (CC0, see assets/kenney_nature/License.txt). Names are paths under assets/.
    const string Assets = "res://assets/";
    // two looks of our tree (tools/blender/nature), mixed at random; overworld/tree, the older
    // General-tileset tree, is no longer drawn
    static readonly string[] TreeModels = { "nature/tree", "nature/tree_b" };
    const string FlowerModel = "overworld/flowers", SignModel = "overworld/sign";
    const string GrassTuft = "kenney_nature/grass", TallGrass = "kenney_nature/grass_large", TallGrassBush = "kenney_nature/plant_bush";
    readonly Dictionary<string, (Mesh mesh, Transform3D local)?> _models = new();

    /// <summary>The mesh inside a GLB (a prop is one mesh with embedded materials). A name
    /// "file#node" picks the mesh node of that name from a GLB that holds several (the ledge kit).</summary>
    (Mesh mesh, Transform3D local)? Model(string name)
    {
        if (_models.TryGetValue(name, out var m)) return m;
        m = null;
        int hash = name.IndexOf('#');
        string path = Assets + (hash < 0 ? name : name[..hash]) + ".glb";
        if (ResourceLoader.Exists(path) && GD.Load<PackedScene>(path) is { } scene)
        {
            var root = scene.Instantiate<Node3D>();
            if (FindMesh(root, Transform3D.Identity, hash < 0 ? null : name[(hash + 1)..]) is { } found) m = found;
            root.Free();
        }
        if (m == null) GD.PushWarning($"model {name} not found");
        return _models[name] = m;
    }

    static (Mesh, Transform3D)? FindMesh(Node node, Transform3D parent, string? named = null)
    {
        var xf = node is Node3D n3 ? parent * n3.Transform : parent;
        if (node is MeshInstance3D { Mesh: { } mesh } && (named == null || node.Name == named)) return (mesh, xf);
        foreach (var c in node.GetChildren())
            if (FindMesh(c, xf, named) is { } r) return r;
        return null;
    }

    // -- ledges: a kit of pieces, one per ledge tile (tools/blender/overworld/ledges.py) ----------

    /// <summary>The kit's mesh for a ledge shape; each is modelled dropping south and turned by Yaw.</summary>
    static string LedgePiece(LedgeShape shape) => "overworld/ledges#" + shape switch
    {
        LedgeShape.EndLeft => "ledge_end_left", LedgeShape.EndRight => "ledge_end_right", LedgeShape.Single => "ledge_single",
        LedgeShape.OuterCorner => "ledge_corner_outer", LedgeShape.InnerCorner => "ledge_corner_inner", _ => "ledge_straight",
    };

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
    const string LittlerootAssets = "res://assets/littleroot/", OverworldAssets = "res://assets/overworld/";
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

    sealed record RoomPiece(string Name, float[] Position, float Yaw)
    {
        /// <summary>Uniform scale about the piece's origin (optional; 1 when absent).</summary>
        public float Scale { get; init; } = 1f;
    }
    /// <summary>The room's baked floor shading (room.py): a greyscale image multiplied over
    /// the floor rectangle [x0, z0] .. [x1, z1], just above it.</summary>
    sealed record FloorShade(string Image, float[] Rect, float Height);
    sealed record RoomFile(string Map, RoomPiece[] Pieces)
    {
        [System.Text.Json.Serialization.JsonPropertyName("floor_shade")]
        public FloorShade? FloorShade { get; init; }
    }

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
    /// spans [x, x+1] x [y, y+1], as for the tiles, so the pieces need no offset.</summary>
    void BuildRoom(RoomFile room)
    {
        foreach (var p in room.Pieces)
        {
            var at = new Vector3(p.Position[0], p.Position[1], p.Position[2]);
            PlaceScene(p.Name, Place(at, Mathf.DegToRad(p.Yaw), p.Scale), InteriorAssets);
        }
        if (room.FloorShade is { Rect.Length: 4 } fs && ResourceLoader.Exists(InteriorAssets + "rooms/" + fs.Image))
        {
            // contact shadows and wear, as the GBA draws them into its floor tiles; Godot's
            // Compatibility renderer has no ambient occlusion of its own
            float x0 = fs.Rect[0], z0 = fs.Rect[1], x1 = fs.Rect[2], z1 = fs.Rect[3];
            _tiles.AddChild(new MeshInstance3D
            {
                Name = "FloorShade",
                Mesh = new PlaneMesh { Size = new Vector2(x1 - x0, z1 - z0) },
                Position = new Vector3((x0 + x1) / 2, fs.Height, (z0 + z1) / 2),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                MaterialOverride = new StandardMaterial3D
                {
                    AlbedoTexture = GD.Load<Texture2D>(InteriorAssets + "rooms/" + fs.Image),
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    BlendMode = BaseMaterial3D.BlendModeEnum.Mul,
                },
            });
        }
    }

    void Rebuild(MapGrid grid)
    {
        foreach (var c in _tiles.GetChildren()) c.QueueFree();
        // a modelled room replaces the tiles; around it is the dark of the indoor border
        if (LoadRoom(Session.Snapshot.MapName) is { } room)
        {
            _env.BackgroundColor = Colors.Black;
            BuildRoom(room);
            return;
        }
        _env.BackgroundColor = Sky;
        var d = Session.Host.Data;
        // one MultiMesh per kind of block / prop, so even large maps are a handful of draw calls
        var batches = new Dictionary<string, (Mesh mesh, Material? mat, List<Transform3D> xf)>
        {
            ["floor"] = (new BoxMesh { Size = new Vector3(0.5f, 1, 0.5f) }, Mat(new Color(0.33f, 0.5f, 0.26f)), new()),
            ["floor_dark"] = (new BoxMesh { Size = new Vector3(0.5f, 1, 0.5f) }, Mat(new Color(0.24f, 0.38f, 0.2f)), new()),
            // a rock side, until it has models of its own: a step of rock-coloured blocks
            ["rock"] = (new BoxMesh { Size = new Vector3(0.5f, 1, 0.5f) }, Mat(new Color(0.56f, 0.42f, 0.4f)), new()),
            ["wall"] = (new BoxMesh { Size = new Vector3(1, 1.2f, 1) }, Mat(new Color(0.5f, 0.48f, 0.46f)), new()),
            ["water"] = (new BoxMesh { Size = new Vector3(1, 0.1f, 1) }, Mat(new Color(0.2f, 0.42f, 0.8f)), new()),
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
        var features = MapFeatures.Find(grid, Margin);
        // the ground per half-tile (the GBA's 8x8 tiles): grass, paths, dirt...
        var ground = GroundMap.Build(grid, Margin);
        // how high it is (the map's height map, or the game's elevations)
        var heights = _heights = HeightMap.Build(grid);
        // tiles a building model stands on, its roof row included: no boxes or tufts there
        var underHouse = new HashSet<(int, int)>();
        // ledge tiles: a ridge piece instead of a wall box (dressed below)
        var ledges = new HashSet<(int, int)>();
        foreach (var f in features)
            if (f.Kind == FeatureKind.Ledge) ledges.Add((f.X, f.Y));
        foreach (var f in features)
            if (MapFeatures.IsBuilding(f.Kind))
            {
                var (bw, bh) = MapFeatures.BlockSize(f.Kind);
                for (int j = 0; j < bh; j++)
                for (int i = 0; i < bw; i++)
                    underHouse.Add((f.X + i, f.Y + j));
            }
        for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++)
        {
            bool defined = grid.DefinedAt(x, y);
            bool tree = MapFeatures.IsTreeTile(grid, x, y);
            if (!defined)
            {
                // outside the buffer the game draws the border block; give border trees ground to stand on
                if (tree) GroundFloor(batches, null, heights, x, y, false, false);
                continue;
            }
            bool inside = x >= 0 && y >= 0 && x < mw && y < mh;
            int beh = grid.BehaviorAtMap(x, y);
            string name = d.MbNames.TryGetValue(beh, out var n) ? n : "";
            float h = heights.Tile(x, y);
            var at = new Vector3(x + 0.5f, h, y + 0.5f);
            if (d.Surfable.Contains(beh)) { batches["water"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.05f, 0))); continue; }
            // ledges (and rock sides) step; walkable transitions slope
            bool blocked = grid.CollisionAt(x, y) != 0, ledge = ledges.Contains((x, y));
            // a blocked transition that isn't a ledge: a rock side (no wall box on it)
            bool rockSide = blocked && !ledge && !heights.Cell(x, y).IsFlat;
            GroundFloor(batches, ground, heights, x, y, inside, step: ledge || blocked, rock: rockSide,
                        water: (i, j) => grid.DefinedAt(i, j) && d.Surfable.Contains(grid.BehaviorAtMap(i, j)));
            if (rockSide) continue;
            // blocked rock (a terrace's top): its ground block is the rock, no wall box; boulders
            // and rocks lying on a top keep theirs until they have a model
            if (blocked && IsRock(ground, x, y) && !MapFeatures.HasObject(grid, x, y, "boulder")
                && !MapFeatures.HasObject(grid, x, y, "big_boulder") && !MapFeatures.HasObject(grid, x, y, "rock")) continue;
            if (tree || MapFeatures.IsSignTile(grid, x, y) || underHouse.Contains((x, y)) || ledges.Contains((x, y))) continue;   // dressed below
            if (name.Contains("DOOR")) batches["door"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.5f, 0.4f)));
            else if (grid.CollisionAt(x, y) != 0) batches["wall"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.6f, 0)));
            else if (MapFeatures.IsPlainGrass(grid, x, y) && Hash(x, y, 7) < 0.12f)
            {
                // a little greenery on plain grass
                var p = at + new Vector3(Hash(x, y, 8) - 0.5f, 0, Hash(x, y, 9) - 0.5f) * 0.6f;
                Prop(GrassTuft, Place(p, Hash(x, y, 11) * Mathf.Tau, 1.4f));
            }
        }

        foreach (var f in features)
        {
            int x = f.X, y = f.Y;
            float h = heights.Tile(x, y);
            var centre = new Vector3(x + 0.5f, h, y + 0.5f);
            switch (f.Kind)
            {
                case FeatureKind.Tree:
                {
                    // a GBA tree is 2x2 tiles; stand it between the two trunk tiles, slightly
                    // back, one of the two looks, at any turn (it is round) and a slightly
                    // varied size
                    // on the lower of its two trunk tiles, so it doesn't float where they differ
                    var at = new Vector3(x + 1f + (Hash(x, y, 1) - 0.5f) * 0.1f, Mathf.Min(h, heights.Tile(x + 1, y)), y + 0.35f);
                    Prop(TreeModels[Hash(x, y, 2) < 0.5f ? 0 : 1], Place(at, Hash(x, y, 3) * Mathf.Tau, TreeScale + (Hash(x, y, 4) - 0.5f) * TreeScaleJitter));
                    break;
                }
                case FeatureKind.ForestTree:
                {
                    // a forest (Route 104's woods) is a small tree per tile: the same models, smaller
                    var at = centre + new Vector3(Hash(x, y, 1) - 0.5f, 0, Hash(x, y, 5) - 0.5f) * 0.15f;
                    Prop(TreeModels[Hash(x, y, 2) < 0.5f ? 0 : 1], Place(at, Hash(x, y, 3) * Mathf.Tau, ForestTreeScale + (Hash(x, y, 4) - 0.5f) * TreeScaleJitter));
                    break;
                }
                case FeatureKind.Flowers:
                    // one clump per tile, turned at random so a bed doesn't repeat
                    Prop(FlowerModel, Place(centre, Hash(x, y, 50) * Mathf.Tau, 1f + (Hash(x, y, 51) - 0.5f) * FlowerScaleJitter));
                    break;
                case FeatureKind.Sign:
                    Prop(SignModel, Place(centre, 0, 1f));   // modelled facing south (+Z), towards the camera
                    break;
                case FeatureKind.House:
                case FeatureKind.Lab:
                case FeatureKind.PokemonCenter:
                case FeatureKind.Mart:
                case FeatureKind.OldaleHouse:
                {
                    // the model's origin is the middle of the building rows, below the roof row;
                    // May's house is Brendan's mirrored (Godot flips culling for that)
                    var (bw, bh) = MapFeatures.BlockSize(f.Kind);
                    int front = y + bh - 1;
                    float fh = heights.Tile(x + bw / 2, front);
                    var basis = f.Mirrored ? Basis.FromScale(new Vector3(-1, 1, 1)) : Basis.Identity;
                    var (model, dir) = f.Kind switch
                    {
                        FeatureKind.Lab => ("birch_lab", LittlerootAssets),
                        FeatureKind.PokemonCenter => ("pokemon_center", OverworldAssets),
                        FeatureKind.Mart => ("poke_mart", OverworldAssets),
                        FeatureKind.OldaleHouse => ("oldale_house", OverworldAssets),
                        _ => ("littleroot_house", LittlerootAssets),
                    };
                    PlaceScene(model, new Transform3D(basis, new Vector3(x + bw / 2f, fh, y + (bh + 1) / 2f)), dir);
                    break;
                }
                case FeatureKind.Ledge:
                {
                    // the kit's pieces stand on the tile's centre on the low side and drop south, a
                    // step of half a tile; turn them to the ledge's drop and stretch them to its rise
                    var (lo, hi, _, _) = heights.Span(x, y);
                    float rise = hi > lo ? (hi - lo) / 0.5f : 1;
                    var basis = new Basis(Vector3.Up, Yaw(f.Facing)).Scaled(new Vector3(1, rise, 1));
                    Prop(LedgePiece(f.Ledge), new Transform3D(basis, new Vector3(x + 0.5f, lo, y + 0.5f)));
                    break;
                }
                case FeatureKind.TallGrass:
                    for (int i = 0; i < 3; i++)
                    {
                        var p = centre + new Vector3(Hash(x, y, 60 + i) - 0.5f, 0, Hash(x, y, 70 + i) - 0.5f) * 0.6f;
                        Prop(i == 0 ? TallGrassBush : TallGrass, Place(p, Hash(x, y, 80 + i) * Mathf.Tau, 2.0f));
                    }
                    break;
            }
        }

        foreach (var (kind, (mesh, mat, xf)) in batches)
        {
            if (xf.Count == 0) continue;
            var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = mesh, InstanceCount = xf.Count };
            for (int i = 0; i < xf.Count; i++) mm.SetInstanceTransform(i, xf[i]);
            var mmi = new MultiMeshInstance3D { Name = kind.Replace('/', '_'), Multimesh = mm };
            if (mat != null) mmi.MaterialOverride = mat;
            _tiles.AddChild(mmi);
        }
    }

    readonly Dictionary<string, Transform3D> _propLocal = new();
    HeightMap? _heights;

    /// <summary>The ground's height at map position (x, y), tile (x, y) spanning [x, x+1].</summary>
    float GroundAt(float x, float y) => _heights?.At(x, y) ?? 0;
    /// <summary>Our trees are modelled at their size in tiles (a canopy 2.1 across); forests
    /// stand 2 tiles apart, so they are drawn at about that size, with a small jitter
    /// (0.92-1.02), which keeps their canopies closed.</summary>
    const float TreeScale = 0.97f, ForestTreeScale = 0.6f, TreeScaleJitter = 0.1f, FlowerScaleJitter = 0.1f;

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
            // the ground under them: smooth over slopes, and down a ledge as they hop it
            float h = GroundAt(pos.X + 0.5f, pos.Y + 0.5f);
            // a ledge hop peaks at 3/4 of a tile, as the GBA's (12 of 16 pixels): it clears the ledge
            // models' lip (tools/blender/overworld/ledges.py, HEIGHT) as it passes over it
            p.Root.Position = new Vector3(pos.X + 0.5f, h + t.Hop(frame) * HopHeight, pos.Y + 0.5f);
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
            var target = new Vector3(at.X + 0.5f, 0.5f + GroundAt(at.X + 0.5f, at.Y + 0.5f), at.Y + 0.5f);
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
        float pitch = Mathf.DegToRad(PitchDeg);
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
        // intersect the level of the ground under the player
        var pl = Session.Presentation.Player?.At(Session.Presentation.RenderFrame);
        float level = pl is { } p0 ? GroundAt(p0.X + 0.5f, p0.Y + 0.5f) : 0;
        float t = (level - from.Y) / dir.Y;
        if (t <= 0) return;
        var hit = from + dir * t;
        Session.Submit(MapView2D.InteractIntent(Session.Snapshot, Mathf.FloorToInt(hit.X), Mathf.FloorToInt(hit.Z)));
        GetViewport().SetInputAsHandled();
    }
}
