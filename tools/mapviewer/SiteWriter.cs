using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using Emerald.Bridge;

namespace MapViewer;

public static class SiteWriter
{
    static readonly JsonSerializerOptions Json = new() { PropertyNamingPolicy = JsonNamingPolicy.CamelCase };

    static string Asset(string name)
    {
        using var s = typeof(SiteWriter).Assembly.GetManifestResourceStream("web/" + name)
                      ?? throw new InvalidOperationException($"missing resource web/{name}");
        return new StreamReader(s).ReadToEnd();
    }

    /// <summary>Writes the site; returns the number of maps written.</summary>
    public static int Write(RomMaps maps, string outDir, IReadOnlyList<string> selectors)
    {
        var d = maps.Data;
        var all = maps.List().ToList();
        var chosen = selectors.Count == 0 ? all : all.Where(m => selectors.Any(s => Matches(m, s))).ToList();
        foreach (var s in selectors)
            if (!all.Any(m => Matches(m, s))) throw new ArgumentException($"no map matches \"{s}\"");
        Directory.CreateDirectory(Path.Combine(outDir, "maps"));
        var renderer = new MapRenderer(maps.Rom);
        var entries = new List<object>();
        foreach (var (g, n, name) in chosen)
        {
            var m = maps.Read(g, n);
            if (m == null) continue;
            var (w, h, rgba) = renderer.Render(m);
            string id = $"{g}_{n}";
            File.WriteAllBytes(Path.Combine(outDir, "maps", id + ".png"), MapRenderer.Png(w, h, rgba));
            var walk = new int[m.Width * m.Height];
            for (int y = 0; y < m.Height; y++)
                for (int x = 0; x < m.Width; x++) walk[y * m.Width + x] = (int)m.Classify(x, y, d);
            var page = new
            {
                group = g, num = n, name, section = m.Section, mapType = m.MapType, layoutId = m.LayoutId,
                w = m.Width, h = m.Height, image = id + ".png",
                metatile = Enumerable.Range(0, walk.Length).Select(i => m.Blocks[i] & G.GridMetatileMask).ToArray(),
                elevation = Enumerable.Range(0, walk.Length).Select(i => m.Blocks[i] >> G.GridElevationShift).ToArray(),
                collision = Enumerable.Range(0, walk.Length).Select(i => (m.Blocks[i] & G.GridCollisionMask) >> 10).ToArray(),
                behavior = m.Behaviors.Select(b => (int)b).ToArray(), walk,
            };
            File.WriteAllText(Path.Combine(outDir, "maps", id + ".html"), MapPage(name, JsonSerializer.Serialize(page, Json)));
            entries.Add(new { g, n, name, w = m.Width, h = m.Height, section = m.Section });
        }
        var site = new
        {
            behaviors = d.MbNames.ToDictionary(kv => kv.Key.ToString(), kv => kv.Value.StartsWith("MB_") ? kv.Value[3..] : kv.Value),
            walkClasses = Enum.GetNames<WalkClass>(),
            maps = entries,
        };
        File.WriteAllText(Path.Combine(outDir, "maps.js"), "window.SITE = " + JsonSerializer.Serialize(site, Json) + ";\n");
        foreach (var f in new[] { "viewer.js", "viewer.css" }) File.WriteAllText(Path.Combine(outDir, f), Asset(f));
        File.WriteAllText(Path.Combine(outDir, "index.html"), Asset("index.html"));
        return entries.Count;
    }

    static bool Matches((int group, int num, string name) m, string sel) =>
        string.Equals(m.name, sel, StringComparison.OrdinalIgnoreCase) || $"{m.group}.{m.num}" == sel;

    static string MapPage(string name, string json) => $$"""
        <!doctype html>
        <html lang="en"><head><meta charset="utf-8"><title>{{name}} - map viewer</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <link rel="stylesheet" href="../viewer.css"></head>
        <body class="map-page">
        <script src="../maps.js"></script>
        <script>window.MAP = {{json}};</script>
        <script src="../viewer.js"></script>
        </body></html>
        """;
}
