// The ground's heights, worked out from the cliffs the map draws.
//
// A GBA map has no heights. The per-tile "elevation" is a collision layer: a whole mountain
// route can be elevation 3, and bridges, water and stairs use their own values (see
// IsElevationMismatchAt in the decomp). The height is painted into the tiles instead: a cliff
// is a band of rock faces, and since the GBA's view shows vertical surfaces as tile rows, a
// face drawn k rows deep stands about k tiles high. TileShapes says which metatiles are faces,
// rims, plateau tops and stairs, and on which side the higher ground lies; this works out a
// height level per tile from that:
//
//  1. Tiles that must be at the same height are joined into regions: walkable neighbours the
//     game lets you walk between (their elevations are compatible), water (surfable tiles,
//     blocked or not), and plateau tops and rims along their edge. Faces and stairs join nothing.
//  2. Cliffs relate regions: a south-facing face k rows deep puts the region above it k levels
//     above the one below; a side face, a rim or a north edge only says "higher" (by 1 unless
//     something else says how much); stairs k rows long climb k levels.
//  3. Everything else that touches (trees, blocked filler, water next to the shore) is a soft
//     "probably the same height".
//  4. Heights are spread from the sea (any large body of water is level 0), then from the largest
//     region of the rest, outward, cheapest evidence first: a cliff's
//     known height beats a soft join, which beats a guessed height. Where the map disagrees
//     with itself (a forest running from a plateau down past the cliff's end), the cliffs win.
//  5. That is refined over the whole map (Refine): each main region in turn takes the level that
//     best fits all its evidence at once, so one early guess can't outweigh measured cliffs.
//
// Face tiles take the height of their high side (the face rows become the plateau's front
// edge in 3D; they are blocked, so the walkable tiles keep their places). Stairs have a top
// and a bottom level.
//
// Levels are whole numbers of face rows above the map's lowest walkable ground; views choose
// how high a level is. Nothing here is specific to one game beyond the TileShapes it is given.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

public sealed class MapShape
{
    /// <summary>Buffer size, as MapGrid.</summary>
    public int Width { get; }
    public int Height { get; }
    /// <summary>South-facing cliffs whose height the solved levels contradict (the map's own
    /// drawing disagrees with itself there); 0 on a well-formed map.</summary>
    public int Conflicts => ConflictTiles.Count;
    /// <summary>Where those cliffs are (map coordinates of a face or stairs tile), to check a map's labels.</summary>
    public IReadOnlyList<(int X, int Y)> ConflictTiles { get; }

    readonly int[] _top, _bottom;
    readonly TileShape[] _shape;

    MapShape(int w, int h, int[] top, int[] bottom, TileShape[] shape, List<(int, int)> conflicts)
    {
        Width = w; Height = h; _top = top; _bottom = bottom; _shape = shape; ConflictTiles = conflicts;
    }

    int Index(int x, int y) =>
        Math.Clamp(y + G.MapOffset, 0, Height - 1) * Width + Math.Clamp(x + G.MapOffset, 0, Width - 1);

    /// <summary>The ground's level at map tile (x, y); outside the buffer, the nearest edge tile's.
    /// For stairs, the level at their top.</summary>
    public int Level(int x, int y) => _top[Index(x, y)];

    /// <summary>The level at the bottom of stairs; anywhere else the same as Level.</summary>
    public int BottomLevel(int x, int y) => _bottom[Index(x, y)];

    /// <summary>The tile's cliff shape from TileShapes (Ground for most tiles).</summary>
    public TileShape ShapeAt(int x, int y) => _shape[Index(x, y)];

    /// <summary>The middle of the tile: Level, or halfway up stairs (for people standing there).</summary>
    public float CentreLevel(int x, int y) => (_top[Index(x, y)] + _bottom[Index(x, y)]) * 0.5f;

    /// <summary>A flat map, for grids without shape data; with shapes, the cliffs are still marked
    /// (all at level 0: what MapShapeCheck flags as wrong).</summary>
    public static MapShape Flat(MapGrid g, TileShapes? shapes = null)
    {
        var shape = new TileShape[g.Width * g.Height];
        if (shapes != null)
            for (int y = 0; y < g.Height; y++)
            for (int x = 0; x < g.Width; x++)
                if (g.Defined(x, y)) shape[y * g.Width + x] = shapes.Get(g, g.Metatile(x, y));
        return new(g.Width, g.Height, new int[g.Width * g.Height], new int[g.Width * g.Height], shape, new());
    }

    // -- solving ----------------------------------------------------------------------------
    const int CostKnown = 1, CostSoft = 3, CostGuess = 5;
    const int MaxRun = 8;   // longest face or stairs run followed
    const int SeaSize = 64; // water tiles that make a sea (level 0) rather than a pond
    const int SeaShare = 20; // …on a map at least 1/20 water
    const double WeightKnown = 10, WeightGuess = 2, WeightSoft = 1;   // Refine's weights
    const int RefineSweeps = 50;

    static readonly (Dirs d, int dx, int dy)[] Steps = { (Dirs.N, 0, -1), (Dirs.E, 1, 0), (Dirs.S, 0, 1), (Dirs.W, -1, 0) };
    static Dirs Opp(Dirs d) => d switch { Dirs.N => Dirs.S, Dirs.S => Dirs.N, Dirs.E => Dirs.W, Dirs.W => Dirs.E, _ => Dirs.None };
    static (int dx, int dy) Delta(Dirs d) => d switch { Dirs.N => (0, -1), Dirs.S => (0, 1), Dirs.E => (1, 0), _ => (-1, 0) };

    public static MapShape Solve(MapGrid g, TileShapes shapes)
    {
        int W = g.Width, H = g.Height, N = W * H;
        var shape = new TileShape[N];
        var def = new bool[N];
        var walk = new bool[N];
        var elev = new int[N];
        var water = new bool[N];
        for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++)
        {
            int i = y * W + x;
            if (!(def[i] = g.Defined(x, y))) continue;
            shape[i] = shapes.Get(g, g.Metatile(x, y));
            // ledges are drawn with rock too, but the player hops them: not cliffs (yet)
            if (g.Data.MbNames.GetValueOrDefault(g.BehaviorAt(x, y), "").StartsWith("MB_JUMP_")) shape[i] = TileShape.Ground;
            walk[i] = g.Collision(x, y) == 0;
            elev[i] = g.Elevation(x, y);
            water[i] = g.Data.Surfable.Contains(g.BehaviorAt(x, y)) && !g.Data.MbNames.GetValueOrDefault(g.BehaviorAt(x, y), "").Contains("WATERFALL");
        }
        bool In(int x, int y) => x >= 0 && y >= 0 && x < W && y < H;
        bool Cliff(int i) => shape[i].Kind is ShapeKind.Face or ShapeKind.Stairs;
        bool Plateau(int i) => shape[i].Kind is ShapeKind.Top or ShapeKind.Rim;
        // a rim's low side is opposite its higher ground
        bool RimLowSide(int i, Dirs toward) => shape[i].Kind == ShapeKind.Rim && (Opp(toward) & shape[i].Up) != 0;
        bool RimHighSide(int i, Dirs toward) => shape[i].Kind == ShapeKind.Rim && (toward & shape[i].Up) != 0;

        // 1. regions (union-find) and soft joins
        var parent = new int[N];
        for (int i = 0; i < N; i++) parent[i] = i;
        int Find(int i) { while (parent[i] != i) i = parent[i] = parent[parent[i]]; return i; }
        void Union(int a, int b) { a = Find(a); b = Find(b); if (a != b) parent[a] = b; }
        var soft = new List<(int a, int b)>();
        for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++)
        foreach (var (d, dx, dy) in Steps)
        {
            if (d is Dirs.N or Dirs.W) continue;   // each pair once (east and south)
            int a = y * W + x, bx = x + dx, by = y + dy;
            if (!In(bx, by)) continue;
            int b = by * W + bx;
            if (!def[a] || !def[b] || Cliff(a) || Cliff(b)) continue;
            if (RimLowSide(a, d) || RimLowSide(b, Opp(d))) continue;
            bool pa = Plateau(a), pb = Plateau(b);
            if (pa && pb) Union(a, b);
            // water is level, whatever its collision (the game walls off open sea with blocked water)
            else if (water[a] && water[b]) Union(a, b);
            else if (pa || pb)
            {
                // a rim's high side may be grass (a walkable plateau), not rock
                if (RimHighSide(a, d) || RimHighSide(b, Opp(d))) Union(a, b);
            }
            else if (walk[a] && walk[b] && Compatible(elev[a], elev[b])) Union(a, b);
            else soft.Add((a, b));
        }

        // 2. cliffs: (high region, low region, levels, known?)
        var cons = new List<(int hi, int lo, int k, bool known, int cell)>();
        var faceHigh = new int[N];
        Array.Fill(faceHigh, -1);
        for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++)
        {
            int i = y * W + x;
            var s = shape[i];
            if (s.Kind == ShapeKind.None || s.Kind == ShapeKind.Top || !def[i]) continue;
            foreach (var (d, _, _) in Steps)
            {
                if ((s.Up & d) == 0) continue;
                if (s.Kind == ShapeKind.Rim)
                {
                    var (ox, oy) = Delta(Opp(d));
                    if (!In(x + ox, y + oy)) continue;
                    int lo = (y + oy) * W + x + ox;
                    if (def[lo] && !Cliff(lo) && !Plateau(lo)) cons.Add((Find(i), Find(lo), 1, false, i));
                    continue;
                }
                var run = s.Kind;   // follow the face (or stairs) through to both sides
                int hiCell = Walk(x, y, d, d, run), loCell = Walk(x, y, Opp(d), d, run);
                if (hiCell < 0) continue;
                // the face stands as high as its top, if the top is ground; a house or a tree it runs
                // up behind only has a guessed level, unless the face itself sets it
                if (s.Kind == ShapeKind.Face && faceHigh[i] < 0 && (loCell >= 0 || walk[hiCell] || Plateau(hiCell)))
                    faceHigh[i] = hiCell;
                if (loCell < 0) continue;
                var (hx, hy) = (hiCell % W, hiCell / W);
                var (lx, ly) = (loCell % W, loCell / W);
                int k = Math.Abs(hx - lx) + Math.Abs(hy - ly) - 1;   // rows of face (or stairs) between
                bool known = s.Kind == ShapeKind.Stairs || d == Dirs.N;
                cons.Add((Find(hiCell), Find(loCell), known ? k : 1, known, i));
            }
        }
        // the first tile past a run of faces (or stairs) going up the same way, from (x, y) towards d;
        // -1 if the run ends in another cliff tile (a side face next to a corner) or the map's edge
        int Walk(int x, int y, Dirs d, Dirs up, ShapeKind kind)
        {
            var (dx, dy) = Delta(d);
            for (int n = 1; n <= MaxRun; n++)
            {
                int cx = x + dx * n, cy = y + dy * n;
                if (!In(cx, cy)) return -1;
                int c = cy * W + cx;
                if (!def[c]) return -1;
                if (shape[c].Kind == kind && (shape[c].Up & up) != 0) continue;
                return Cliff(c) ? -1 : c;
            }
            return -1;
        }

        // stairs are walked, so they say exactly how far apart the two grounds are; where stairs join
        // two regions, faces between the same two (which may run on into a neighbouring rock) yield
        var drawn = cons.ToList();   // every cliff as drawn, for the conflicts below
        var stairPairs = new HashSet<(int, int)>();
        foreach (var (hi, lo, _, _, cell) in cons)
            if (shape[cell].Kind == ShapeKind.Stairs) stairPairs.Add((hi, lo));
        cons.RemoveAll(c => shape[c.cell].Kind != ShapeKind.Stairs && stairPairs.Contains((c.hi, c.lo)));

        // where faces between the same two regions disagree on their depth, each column votes once and
        // the most common depth wins (the smaller on a tie): a column can stack two faces (one's end
        // over the next one's start) and read twice as deep
        var votes = new Dictionary<(int hi, int lo), Dictionary<int, HashSet<int>>>();
        foreach (var (hi, lo, k, known, cell) in cons)
        {
            if (!known || shape[cell].Kind != ShapeKind.Face) continue;
            if (!votes.TryGetValue((hi, lo), out var byK)) votes[(hi, lo)] = byK = new();
            if (!byK.TryGetValue(k, out var cols)) byK[k] = cols = new();
            cols.Add(cell % W);
        }
        var depth = new Dictionary<(int, int), int>();
        foreach (var (pair, byK) in votes)
            depth[pair] = byK.OrderByDescending(e => e.Value.Count).ThenBy(e => e.Key).First().Key;
        cons.RemoveAll(c => c.known && shape[c.cell].Kind == ShapeKind.Face && depth[(c.hi, c.lo)] != c.k);

        // 3. graph over regions; 4. spread heights from the largest region, cheapest evidence first
        var adj = new Dictionary<int, List<(int to, int delta, int cost)>>();
        void Edge(int a, int b, int delta, int cost)
        {
            if (a == b) return;
            if (!adj.TryGetValue(a, out var l)) adj[a] = l = new();
            l.Add((b, delta, cost));
            if (!adj.TryGetValue(b, out l)) adj[b] = l = new();
            l.Add((a, -delta, cost));
        }
        foreach (var (hi, lo, k, known, _) in cons) Edge(lo, hi, k, known ? CostKnown : CostGuess);
        foreach (var (a, b) in soft) Edge(Find(a), Find(b), 0, CostSoft);

        var size = new Dictionary<int, int>();
        var walkSize = new Dictionary<int, int>();
        for (int i = 0; i < N; i++)
        {
            if (!def[i] || Cliff(i)) continue;
            int r = Find(i);
            size[r] = size.GetValueOrDefault(r) + 1;
            if (walk[i]) walkSize[r] = walkSize.GetValueOrDefault(r) + 1;
        }
        var level = new Dictionary<int, int>();
        // the sea is the one level every coast agrees on: large bodies of water start at level 0
        // together (ponds may lie on a plateau, so small ones don't); then the rest of the map,
        // largest walkable region first
        var waterSize = new Dictionary<int, int>();
        for (int i = 0; i < N; i++)
            if (water[i]) waterSize[Find(i)] = waterSize.GetValueOrDefault(Find(i)) + 1;
        // …on maps with a coast: one pond on a mountain route is no sea, whatever its size
        int defined = 0, wet = 0;
        for (int i = 0; i < N; i++) { if (def[i]) defined++; if (water[i]) wet++; }
        var seas = new List<int>();
        if (wet * SeaShare >= defined)
            foreach (var (r, n) in waterSize) if (n >= SeaSize) seas.Add(r);
        var seeds = new List<int>(size.Keys);
        seeds.Sort((a, b) => walkSize.GetValueOrDefault(b).CompareTo(walkSize.GetValueOrDefault(a)) is var c and not 0
                             ? c : size[b].CompareTo(size[a]));
        var pq = new PriorityQueue<(int r, int h), int>();
        void Spread()
        {
            while (pq.TryDequeue(out var item, out int cost))
            {
                if (level.ContainsKey(item.r)) continue;
                level[item.r] = item.h;
                if (!adj.TryGetValue(item.r, out var edges)) continue;
                foreach (var (to, delta, c) in edges)
                    if (!level.ContainsKey(to)) pq.Enqueue((to, item.h + delta), cost + c);
            }
        }
        foreach (var sea in seas) pq.Enqueue((sea, 0), 0);
        Spread();
        foreach (var seed in seeds)
        {
            if (level.ContainsKey(seed)) continue;
            pq.Enqueue((seed, 0), 0);
            Spread();
        }
        Refine();

        // level 0 is the sea, or else the lowest walkable ground; nothing goes below it
        int floor = int.MaxValue;
        if (seas.Count > 0) floor = 0;
        else
            foreach (var (r, h) in level)
                if (walkSize.ContainsKey(r)) floor = Math.Min(floor, h);
        if (floor == int.MaxValue) floor = 0;

        // (against every cliff the map draws, including those the steps above set aside)
        var conflicts = new List<(int, int)>();
        foreach (var (hi, lo, k, known, cell) in drawn)
            if (known && level[hi] - level[lo] != k) conflicts.Add((cell % W - G.MapOffset, cell / W - G.MapOffset));

        // cell levels: regions, then faces from their high side, stairs from both, the rest filled in
        var top = new int[N];
        var bottom = new int[N];
        var set = new bool[N];
        int Lv(int cell) => Math.Max(0, level[Find(cell)] - floor);
        for (int i = 0; i < N; i++)
            if (def[i] && !Cliff(i)) { top[i] = bottom[i] = Lv(i); set[i] = true; }
        for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++)
        {
            int i = y * W + x;
            if (!def[i] || !Cliff(i)) continue;
            if (shape[i].Kind == ShapeKind.Face && faceHigh[i] >= 0) { top[i] = bottom[i] = Lv(faceHigh[i]); set[i] = true; }
            else if (shape[i].Kind == ShapeKind.Stairs)
            {
                var up = (shape[i].Up & Dirs.N) != 0 ? Dirs.N : shape[i].Up;
                int hi = Walk(x, y, up, up, ShapeKind.Stairs), lo = Walk(x, y, Opp(up), up, ShapeKind.Stairs);
                if (hi < 0 || lo < 0) continue;
                // a run of stairs climbs evenly: this step's share
                var (dx, dy) = Delta(up);
                int steps = Math.Abs(hi % W - lo % W) + Math.Abs(hi / W - lo / W) - 1;
                int from = Math.Abs(x - lo % W) + Math.Abs(y - lo / W) - 1;   // stairs below this one
                int a = Lv(lo), b = Lv(hi);
                bottom[i] = a + (b - a) * from / Math.Max(1, steps);
                top[i] = a + (b - a) * (from + 1) / Math.Max(1, steps);
                set[i] = true;
            }
        }
        // faces with no high side found, undefined tiles: the highest set neighbour, spread outward
        // (highest first, so a face in a rock wall stands with the wall, not with the ground below it)
        var queue = new PriorityQueue<int, int>();
        for (int i = 0; i < N; i++) if (set[i]) queue.Enqueue(i, -top[i]);
        while (queue.TryDequeue(out int i, out _))
        {
            int x = i % W, y = i / W;
            foreach (var (_, dx, dy) in Steps)
            {
                if (!In(x + dx, y + dy)) continue;
                int j = (y + dy) * W + x + dx;
                if (set[j]) continue;
                top[j] = bottom[j] = top[i];
                set[j] = true;
                queue.Enqueue(j, -top[j]);
            }
        }
        return new MapShape(W, H, top, bottom, shape, conflicts);

        // 5. the spread settles each region from the cheapest evidence that reaches it first, so a
        // guess can beat a longer chain of measured cliffs. Weigh all of it at once instead: each
        // main region (ground, water, plateaus: anything with cliffs of its own) moves to the level
        // that best fits its neighbours, in turn, until none moves. Measured cliffs and stairs
        // weigh most and want their exact height, a guessed cliff only wants "at least 1 higher",
        // a soft join wants "level" and weighs least; a misfit costs its size times its weight, so
        // one contradictory drawing can't drag a whole region away. Then the filler (trees,
        // blocked tiles) is spread again from the main regions.
        void Refine()
        {
            var main = new HashSet<int>(walkSize.Keys);
            foreach (var r in waterSize.Keys) main.Add(r);
            foreach (var (hi, lo, _, _, _) in cons) { main.Add(hi); main.Add(lo); }
            var fixedSea = new HashSet<int>(seas);

            // terms per pair of main regions, weight growing with the evidence (sqrt of its count)
            var exact = new Dictionary<(int hi, int lo, int k), int>();
            var atLeast = new Dictionary<(int hi, int lo), int>();
            var same = new Dictionary<(int, int), int>();
            foreach (var (hi, lo, k, known, _) in cons)
            {
                if (hi == lo) continue;
                if (known) exact[(hi, lo, k)] = exact.GetValueOrDefault((hi, lo, k)) + 1;
                else atLeast[(hi, lo)] = atLeast.GetValueOrDefault((hi, lo)) + 1;
            }
            foreach (var (a, b) in soft)
            {
                int ra = Find(a), rb = Find(b);
                if (ra == rb || !main.Contains(ra) || !main.Contains(rb)) continue;
                var key = ra < rb ? (ra, rb) : (rb, ra);
                same[key] = same.GetValueOrDefault(key) + 1;
            }
            // per region: (other, offset wanted: mine = other + offset, kind, weight)
            var terms = new Dictionary<int, List<(int other, int off, int kind, double w)>>();
            void Term(int r, int other, int off, int kind, double w)
            {
                if (!terms.TryGetValue(r, out var l)) terms[r] = l = new();
                l.Add((other, off, kind, w));
            }
            foreach (var ((hi, lo, k), n) in exact)
            {
                double w = WeightKnown * Math.Sqrt(n);
                Term(hi, lo, k, 0, w); Term(lo, hi, -k, 0, w);
            }
            foreach (var ((hi, lo), n) in atLeast)
            {
                double w = WeightGuess * Math.Sqrt(n);
                Term(hi, lo, 1, 1, w);      // hi >= lo + 1
                Term(lo, hi, -1, 2, w);     // lo <= hi - 1
            }
            foreach (var ((a, b), n) in same)
            {
                double w = WeightSoft * Math.Sqrt(n);
                Term(a, b, 0, 0, w); Term(b, a, 0, 0, w);
            }
            double Cost(int r, int v)
            {
                double c = 0;
                foreach (var (other, off, kind, w) in terms[r])
                {
                    if (!level.TryGetValue(other, out int o)) continue;
                    int d = v - (o + off);
                    c += w * (kind == 0 ? Math.Abs(d) : kind == 1 ? Math.Max(0, -d) : Math.Max(0, d));
                }
                return c;
            }
            for (int sweep = 0; sweep < RefineSweeps; sweep++)
            {
                bool moved = false;
                foreach (var r in terms.Keys)
                {
                    if (fixedSea.Contains(r) || !level.TryGetValue(r, out int cur)) continue;
                    double best = Cost(r, cur);
                    int bestV = cur;
                    foreach (var (other, off, _, _) in terms[r])
                    {
                        if (!level.TryGetValue(other, out int o)) continue;
                        int v = o + off;
                        if (v == bestV) continue;
                        double c = Cost(r, v);
                        if (c < best - 1e-9) { best = c; bestV = v; }
                    }
                    if (bestV != cur) { level[r] = bestV; moved = true; }
                }
                if (!moved) break;
            }

            // the filler again, from the main regions as they now stand
            var kept = level.Where(e => main.Contains(e.Key)).ToList();
            level.Clear();
            foreach (var (r, h) in kept) pq.Enqueue((r, h), 0);
            Spread();
            foreach (var seed in seeds)
            {
                if (level.ContainsKey(seed)) continue;
                pq.Enqueue((seed, 0), 0);
                Spread();
            }
        }
    }

    /// <summary>Can the game walk between two walkable tiles of these elevations (0 and 15 go with any)?</summary>
    internal static bool Compatible(int a, int b) =>
        a == b || a == G.ElevationTransition || b == G.ElevationTransition || a == G.ElevationMultiLevel || b == G.ElevationMultiLevel;
}
