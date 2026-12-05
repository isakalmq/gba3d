// Optional 3D layer: a 3D mirror of the overworld built from the same map grid and
// Presentation as the 2D view. Trees, flowers and signs are our own models (assets/overworld,
// built in Blender by tools/blender/overworld/), and tall grass and grass tufts Kenney Nature
// Kit models (CC0), at the places MapFeatures finds them. Littleroot's two houses and
// Professor Birch's lab are our own models too (assets/littleroot, built by
// tools/blender/littleroot_house.py and tools/blender/overworld/birch_lab.py), and so are
// Oldale's houses and every town's Pokémon Center and Poké Mart (assets/overworld); other
// buildings are still boxes. Rooms with a room file
// (assets/interior/rooms/<MAP>.json, written by tools/blender/interior/room.py) are their
// furniture models instead of tile boxes. People are
// animated Quaternius characters (CC0) chosen by sprite in
// Characters.cs, or capsules for sprites without one. Right-click an adjacent NPC or tile to interact.
// Tiles come from MapGrid (rebuilt when Host.GridVersion changes), people from
// Presentation tracks.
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

    // -- the ground's heights (MapShape: levels worked out from the cliffs the map draws) ---
    /// <summary>How high one level is: a cliff face drawn one row deep. On the GBA that is half
    /// the player's sprite, and the player model is 1.5 tall.</summary>
    const float LevelHeight = 0.75f;
    MapShape? _shape;
    /// <summary>Added to every height so the player's ground doesn't jump when the map is solved
    /// again (walking across a connection, the next map's levels count from its own sea). It
    /// moves the whole world, so nothing else depends on its value.</summary>
    float _heightOffset;
    float? _playerGround;

    /// <summary>The ground's height at the middle of tile (x, y), before the offset; halfway up stairs.</summary>
    float Ground(int x, int y) => _shape is { } s ? s.CentreLevel(x, y) * LevelHeight : 0;
    /// <summary>The top of tile (x, y): its level (for stairs, their bottom; the steps go on top).</summary>
    float Top(int x, int y) => _shape is { } s ? s.BottomLevel(x, y) * LevelHeight : 0;

    /// <summary>The ground under a person between tiles (positions are tile coordinates):
    /// bilinear between the tiles around, so a step down stairs or a ledge is smooth.</summary>
    float GroundAt(Vector2 p)
    {
        int x0 = Mathf.FloorToInt(p.X), y0 = Mathf.FloorToInt(p.Y);
        float fx = p.X - x0, fy = p.Y - y0;
        float top = Mathf.Lerp(Ground(x0, y0), Ground(x0 + 1, y0), fx);
        float bottom = Mathf.Lerp(Ground(x0, y0 + 1), Ground(x0 + 1, y0 + 1), fx);
        return Mathf.Lerp(top, bottom, fy);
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

    /// <summary>The mesh inside a GLB (a prop is one mesh with embedded materials).</summary>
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
        var room = LoadRoom(Session.Snapshot.MapName);
        _shape = room == null ? Session.Host.Shape : MapShape.Flat(grid);
        // keep the player's ground where it was (see _heightOffset)
        if (_playerGround is { } was && Session.Presentation.Player is { } pl)
            _heightOffset = was - GroundAt(pl.At(Session.Presentation.RenderFrame));
        _tiles.Position = new Vector3(0, _heightOffset, 0);
        // a modelled room replaces the tiles; around it is the dark of the indoor border
        if (room != null)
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
            ["floor"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Mat(new Color(0.33f, 0.5f, 0.26f)), new()),
            ["floor_dark"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Mat(new Color(0.24f, 0.38f, 0.2f)), new()),
            ["wall"] = (new BoxMesh { Size = new Vector3(1, 1.2f, 1) }, Mat(new Color(0.5f, 0.48f, 0.46f)), new()),
            ["water"] = (new BoxMesh { Size = new Vector3(1, 0.1f, 1) }, Mat(new Color(0.2f, 0.42f, 0.8f)), new()),
            ["ledge"] = (new BoxMesh { Size = new Vector3(1, 0.35f, 1) }, Mat(new Color(0.85f, 0.6f, 0.3f)), new()),
            ["door"] = (new BoxMesh { Size = new Vector3(0.9f, 1.0f, 0.2f) }, Mat(new Color(0.55f, 0.32f, 0.15f)), new()),
            // a cliff's rock: the top of its face rows and of plateaus, and the steps of stairs
            ["rock_top"] = (new BoxMesh { Size = new Vector3(1, 0.2f, 1) }, Mat(RockTop), new()),
            ["step"] = (new BoxMesh { Size = new Vector3(1, 1, 1) }, Mat(new Color(0.62f, 0.6f, 0.58f)), new()),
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
        // tiles a building model stands on, its roof row included: no boxes or tufts there
        var underHouse = new HashSet<(int, int)>();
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
            float h = Top(x, y);
            if (!defined)
            {
                // outside the buffer the game draws the border block; give border trees ground to stand on
                if (tree) batches["floor_dark"].xf.Add(new Transform3D(Basis.Identity, new Vector3(x + 0.5f, h - 0.1f, y + 0.5f)));
                continue;
            }
            bool inside = x >= 0 && y >= 0 && x < mw && y < mh;
            int beh = grid.BehaviorAtMap(x, y);
            string name = d.MbNames.TryGetValue(beh, out var n) ? n : "";
            var at = new Vector3(x + 0.5f, h, y + 0.5f);
            var shape = _shape?.ShapeAt(x, y) ?? TileShape.Ground;
            if (d.Surfable.Contains(beh)) { batches["water"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.12f, 0))); continue; }
            if (shape.Kind is ShapeKind.Face or ShapeKind.Rim or ShapeKind.Top)
            {
                // cliff rock: its top here, its sides from the walls below
                batches["rock_top"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.1f, 0)));
                continue;
            }
            batches[inside ? "floor" : "floor_dark"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, -0.1f, 0)));
            if (shape.Kind == ShapeKind.Stairs) { Steps(batches["step"].xf, x, y, shape.Up); continue; }
            if (tree || MapFeatures.IsSignTile(grid, x, y) || underHouse.Contains((x, y))) continue;   // dressed below
            if (name.Contains("DOOR")) batches["door"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.5f, 0.4f)));
            else if (name.StartsWith("MB_JUMP_")) batches["ledge"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.17f, 0)));
            else if (grid.CollisionAt(x, y) != 0) batches["wall"].xf.Add(new Transform3D(Basis.Identity, at + new Vector3(0, 0.6f, 0)));
            else if (MapFeatures.IsPlainGrass(grid, x, y) && Hash(x, y, 7) < 0.12f)
            {
                // a little greenery on plain grass
                var p = at + new Vector3(Hash(x, y, 8) - 0.5f, 0, Hash(x, y, 9) - 0.5f) * 0.6f;
                Prop(GrassTuft, Place(p, Hash(x, y, 11) * Mathf.Tau, 1.4f));
            }
        }

        _tiles.AddChild(CliffWalls(x0, y0, x1, y1));

        foreach (var f in features)
        {
            int x = f.X, y = f.Y;
            float h = Top(x, y);
            var centre = new Vector3(x + 0.5f, h, y + 0.5f);
            switch (f.Kind)
            {
                case FeatureKind.Tree:
                {
                    // a GBA tree is 2x2 tiles; stand it between the two trunk tiles, slightly
                    // back, one of the two looks, at any turn (it is round) and a slightly
                    // varied size
                    var at = new Vector3(x + 1f + (Hash(x, y, 1) - 0.5f) * 0.1f, h, y + 0.35f);
                    Prop(TreeModels[Hash(x, y, 2) < 0.5f ? 0 : 1], Place(at, Hash(x, y, 3) * Mathf.Tau, TreeScale + (Hash(x, y, 4) - 0.5f) * TreeScaleJitter));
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
                    float fh = Top(x + bw / 2, front);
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

    static readonly Color RockTop = new(0.6f, 0.47f, 0.42f), RockFace = new(0.4f, 0.28f, 0.27f);

    /// <summary>The cliffs' sides: wherever a tile's top stands above its neighbour's, a wall of
    /// rock from the neighbour's top up to it, on the edge between them. One mesh.</summary>
    MeshInstance3D CliffWalls(int x0, int y0, int x1, int y1)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        int quads = 0;
        for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++)
        {
            float h = Top(x, y);
            foreach (var (dx, dy) in new[] { (0, 1), (0, -1), (1, 0), (-1, 0) })
            {
                float below = Top(x + dx, y + dy);
                if (below >= h - 0.01f) continue;
                // the shared edge, seen from the neighbour: its two ends, left to right
                Vector3 a, b;
                if (dy == 1) { a = new(x, 0, y + 1); b = new(x + 1, 0, y + 1); }
                else if (dy == -1) { a = new(x + 1, 0, y); b = new(x, 0, y); }
                else if (dx == 1) { a = new(x + 1, 0, y + 1); b = new(x + 1, 0, y); }
                else { a = new(x, 0, y); b = new(x, 0, y + 1); }
                var normal = new Vector3(dx, 0, dy);
                var up = new Vector3(0, h, 0);
                var down = new Vector3(0, below - 0.2f, 0);   // down into the floor's thickness
                foreach (var v in new[] { a + down, b + down, b + up, a + down, b + up, a + up })
                {
                    st.SetNormal(normal);
                    st.AddVertex(v);
                }
                quads++;
            }
        }
        var mi = new MeshInstance3D { Name = "CliffWalls" };
        if (quads > 0)
        {
            mi.Mesh = st.Commit();
            mi.MaterialOverride = new StandardMaterial3D { AlbedoColor = RockFace, Roughness = 0.95f, CullMode = BaseMaterial3D.CullModeEnum.Disabled };
        }
        return mi;
    }

    /// <summary>Stairs: four steps from the tile's bottom level up to its top, climbing towards up.</summary>
    void Steps(List<Transform3D> into, int x, int y, Dirs up)
    {
        if (_shape is not { } s) return;
        float bottom = s.BottomLevel(x, y) * LevelHeight, top = s.Level(x, y) * LevelHeight;
        const int n = 4;
        // step i rises (i + 1) / n of the way; laid out from the low edge towards the high one
        float yaw = up switch { Dirs.S => Mathf.Pi, Dirs.E => -Mathf.Pi / 2, Dirs.W => Mathf.Pi / 2, _ => 0 };
        var basis = new Basis(Vector3.Up, yaw);
        for (int i = 0; i < n; i++)
        {
            float rise = (top - bottom) * (i + 1) / n;
            if (rise <= 0) continue;
            // in the tile's frame (north is -Z): the step's band of depth 1/n, from the south edge
            var local = new Vector3(0, rise / 2, 0.5f - (i + 0.5f) / n);
            var at = new Vector3(x + 0.5f, bottom, y + 0.5f) + basis * local;
            into.Add(new Transform3D(basis * Basis.FromScale(new Vector3(1, rise, 1f / n)), at));
        }
    }

    readonly Dictionary<string, Transform3D> _propLocal = new();
    /// <summary>Our trees are modelled at their size in tiles (a canopy 2.1 across); forests
    /// stand 2 tiles apart, so they are drawn at about that size, with a small jitter
    /// (0.92-1.02), which keeps their canopies closed.</summary>
    const float TreeScale = 0.97f, TreeScaleJitter = 0.1f, FlowerScaleJitter = 0.1f;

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
            float h = GroundAt(pos) + _heightOffset;
            if (t.IsPlayer) _playerGround = h;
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
            var target = new Vector3(at.X + 0.5f, GroundAt(at) + _heightOffset + 0.5f, at.Y + 0.5f);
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
        // intersect the plane of the player's ground
        float ground = Session.Presentation.Player is { } pl ? GroundAt(pl.At(Session.Presentation.RenderFrame)) + _heightOffset : 0;
        float t = (ground - from.Y) / dir.Y;
        if (t <= 0) return;
        var hit = from + dir * t;
        Session.Submit(MapView2D.InteractIntent(Session.Snapshot, Mathf.FloorToInt(hit.X), Mathf.FloorToInt(hit.Z)));
        GetViewport().SetInputAsHandled();
    }
}
