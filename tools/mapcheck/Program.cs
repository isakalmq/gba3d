// mapcheck: solve every outdoor map of a pokeemerald checkout with MapShape and check the result
// with MapShapeCheck, so a change to the solver or the shape labels can be judged on all maps.
//
//   dotnet run --project tools/mapcheck -- POKEEMERALD                 summary -> results_bpee.txt
//   dotnet run --project tools/mapcheck -- POKEEMERALD --out DIR       also DIR/maps.json (for map_report.py)
//   dotnet run --project tools/mapcheck -- POKEEMERALD --map NAME [Y0 Y1]   one map's levels and failures
//
// Maps are read from the decomp's layouts (layouts.json, blockdata, metatile attributes), the
// way the game would load them, without a ROM. The summary is committed: after a change, the
// diff of results_bpee.txt says which maps got better or worse.
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Emerald.Bridge;

if (args.Length < 1) { Console.Error.WriteLine("usage: mapcheck POKEEMERALD [--out DIR] [--results FILE] [--map NAME [Y0 Y1]]"); return 2; }
string decomp = args[0];
string? outDir = Opt("--out"), mapName = Opt("--map");
string results = Opt("--results") ?? Path.Combine(AppContext.BaseDirectory, "../../../results_bpee.txt");
string? Opt(string name) { int i = Array.IndexOf(args, name); return i >= 0 && i + 1 < args.Length ? args[i + 1] : null; }

var data = EmeraldData.Load();
var shapes = TileShapes.For(data);
var layouts = JsonDocument.Parse(File.ReadAllText(Path.Combine(decomp, "data/layouts/layouts.json"))).RootElement.GetProperty("layouts");

if (mapName != null)
{
    var l = layouts.EnumerateArray().FirstOrDefault(l => Name(l) == mapName);
    if (l.ValueKind == JsonValueKind.Undefined) { Console.Error.WriteLine($"no layout {mapName}"); return 1; }
    var (g, m, fails) = Check(l);
    int i = Array.IndexOf(args, "--map");
    var (w, h) = g.MapBounds;
    int y0 = args.Length > i + 2 && int.TryParse(args[i + 2], out var a) ? a : 0;
    int y1 = args.Length > i + 3 && int.TryParse(args[i + 3], out var b) ? b : h;
    Console.WriteLine(Summary(mapName, g, m, fails));
    Console.WriteLine("level per tile (9 = 9 or more), then | face  ^ rim  - top  = stairs  # blocked  . walkable");
    for (int y = y0; y < Math.Min(y1, h); y++)
    {
        var sb = new StringBuilder($"{y,3} ");
        for (int x = 0; x < w; x++)
            sb.Append((char)('0' + Math.Min(m.Level(x, y), 9))).Append(m.ShapeAt(x, y).Kind switch
            {
                ShapeKind.Face => '|', ShapeKind.Rim => '^', ShapeKind.Stairs => '=', ShapeKind.Top => '-',
                _ => g.CollisionAt(x, y) != 0 ? '#' : '.',
            });
        Console.WriteLine(sb);
    }
    foreach (var f in fails) Console.WriteLine(f);
    return 0;
}

// every outdoor map: the ones built on the General tileset
var lines = new List<string>();
var report = new List<object>();
var totals = new int[Enum.GetValues<ShapeRule>().Length];
foreach (var l in layouts.EnumerateArray())
{
    if (!l.TryGetProperty("primary_tileset", out var p) || p.GetString() != "gTileset_General") continue;
    var (g, m, fails) = Check(l);
    lines.Add(Summary(Name(l), g, m, fails));
    foreach (var f in fails) totals[(int)f.Rule]++;
    if (outDir != null) report.Add(Report(l, g, m, fails));
}
var header = new StringBuilder();
header.AppendLine("# tools/mapcheck: MapShape checked on every outdoor map of the decomp. Failures per rule:");
header.AppendLine("#   cliff  a south-facing cliff the solved heights contradict");
header.AppendLine("#   step   two tiles the game lets you walk between are at different heights");
header.AppendLine("#   stairs stairs that don't climb, or don't meet the ground at both ends");
header.AppendLine("#   face   a cliff face no higher than the walkable ground in front of it");
header.AppendLine("#   ledge  a ledge jump that lands higher, or more than a level lower");
header.AppendLine("# total " + string.Join("  ", Enum.GetValues<ShapeRule>().Select(r => $"{r.ToString().ToLowerInvariant()} {totals[(int)r]}")));
File.WriteAllText(results, header + string.Join("\n", lines) + "\n");
Console.WriteLine($"{lines.Count} maps -> {Path.GetFullPath(results)}");
Console.Write(header.ToString().Split('\n')[^2] + "\n");
if (outDir != null)
{
    Directory.CreateDirectory(outDir);
    File.WriteAllText(Path.Combine(outDir, "maps.json"), JsonSerializer.Serialize(new { decomp = Path.GetFullPath(decomp), maps = report }));
    Console.WriteLine($"-> {Path.GetFullPath(Path.Combine(outDir, "maps.json"))}");
}
return 0;

static string Name(JsonElement l) => l.TryGetProperty("name", out var n) ? n.GetString() ?? "" : "";

(MapGrid, MapShape, List<ShapeFailure>) Check(JsonElement l)
{
    var g = Load(l);
    var m = MapShape.Solve(g, shapes);
    return (g, m, MapShapeCheck.Run(g, m));
}

static string Summary(string name, MapGrid g, MapShape m, List<ShapeFailure> fails)
{
    var (w, h) = g.MapBounds;
    int max = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) max = Math.Max(max, m.Level(x, y));
    var counts = Enum.GetValues<ShapeRule>().Select(r => $"{r.ToString().ToLowerInvariant()} {fails.Count(f => f.Rule == r),3}");
    return $"{name,-40} {w,3}x{h,-3} max {max,2}  {string.Join("  ", counts)}";
}

object Report(JsonElement l, MapGrid g, MapShape m, List<ShapeFailure> fails)
{
    var (w, h) = g.MapBounds;
    var top = new int[w * h];
    var bottom = new int[w * h];
    var kind = new StringBuilder();
    for (int y = 0; y < h; y++)
    for (int x = 0; x < w; x++)
    {
        top[y * w + x] = m.Level(x, y);
        bottom[y * w + x] = m.BottomLevel(x, y);
        kind.Append(m.ShapeAt(x, y).Kind switch
        {
            ShapeKind.Face => '|', ShapeKind.Rim => '^', ShapeKind.Stairs => '=', ShapeKind.Top => '-',
            _ => g.CollisionAt(x, y) != 0 ? '#' : '.',
        });
    }
    return new
    {
        name = Name(l), width = w, height = h,
        primary = l.GetProperty("primary_tileset").GetString(), secondary = l.GetProperty("secondary_tileset").GetString(),
        blockdata = l.GetProperty("blockdata_filepath").GetString(),
        top, bottom, kind = kind.ToString(),
        failures = fails.Select(f => new { rule = f.Rule.ToString().ToLowerInvariant(), x = f.X, y = f.Y, note = f.Note }),
    };
}

// a layout as the game loads it into its map buffer (the map, MapOffset tiles of undefined
// border around it), with each tile's behaviour from its tileset's attributes
MapGrid Load(JsonElement l)
{
    int w = l.GetProperty("width").GetInt32(), h = l.GetProperty("height").GetInt32();
    var raw = File.ReadAllBytes(Path.Combine(decomp, l.GetProperty("blockdata_filepath").GetString()!));
    int O = G.MapOffset, bw = w + 2 * O + 1, bh = h + 2 * O;
    var blocks = new ushort[bw * bh];
    Array.Fill(blocks, (ushort)G.GridUndefined);
    for (int y = 0; y < h; y++)
    for (int x = 0; x < w; x++)
        blocks[(y + O) * bw + x + O] = (ushort)(raw[2 * (y * w + x)] | raw[2 * (y * w + x) + 1] << 8);
    string ps = l.GetProperty("primary_tileset").GetString()!, ss = l.GetProperty("secondary_tileset").GetString()!;
    byte[] pa = Attributes(ps, "primary"), sa = Attributes(ss, "secondary");
    var behaviours = new byte[bw * bh];
    for (int i = 0; i < blocks.Length; i++)
    {
        if (blocks[i] == G.GridUndefined) continue;
        int mt = blocks[i] & G.GridMetatileMask;
        var attr = mt < G.MetatilesInPrimary ? pa : sa;
        int k = mt % G.MetatilesInPrimary * 2;
        if (k + 1 < attr.Length) behaviours[i] = attr[k];
    }
    return new MapGrid(blocks, behaviours, bw, bh, 0, data, Symbol(ps), null, Symbol(ss));
}

uint Symbol(string sym) => data.Sym.TryGetValue(sym, out var a) ? a : 0;

byte[] Attributes(string sym, string kind)
{
    var dir = Regex.Replace(sym.Replace("gTileset_", ""), "(?<!^)(?=[A-Z])", "_").ToLowerInvariant();
    var path = Path.Combine(decomp, "data/tilesets", kind, dir, "metatile_attributes.bin");
    return File.Exists(path) ? File.ReadAllBytes(path) : Array.Empty<byte>();
}
