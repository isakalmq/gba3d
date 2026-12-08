// Writes a static, self-contained map viewer site (open index.html straight from disk).
//
//   dotnet run --project tools/mapviewer -- --rom emerald.gba --out build/maps
//     --rom PATH     Emerald (US) ROM; without it a small built-in fake ROM is used (demo)
//     --out DIR      output directory (default build/maps)
//     --map SEL      only these maps; SEL is NAME (e.g. LITTLEROOT_TOWN), GROUP.NUM or a
//                    comma list; repeatable. Default: every map in the ROM
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Emerald.Bridge;

namespace MapViewer;

public static class Program
{
    public static int Main(string[] args)
    {
        string? rom = null, outDir = "build/maps";
        var sel = new List<string>();
        for (int i = 0; i < args.Length; i++)
        {
            string Next() => i + 1 < args.Length ? args[++i] : throw new ArgumentException($"{args[i]} needs a value");
            switch (args[i])
            {
                case "--rom": rom = Next(); break;
                case "--out": outDir = Next(); break;
                case "--map": sel.AddRange(Next().Split(',', StringSplitOptions.RemoveEmptyEntries)); break;
                default:
                    Console.Error.WriteLine($"unknown argument {args[i]}\nusage: mapviewer [--rom PATH] [--out DIR] [--map NAME|GROUP.NUM[,..]]");
                    return 2;
            }
        }
        try
        {
            var bytes = rom != null ? File.ReadAllBytes(rom) : FakeRom.Build();
            if (rom == null) Console.WriteLine("no --rom: using the built-in fake ROM (demo)");
            int n = SiteWriter.Write(new RomMaps(bytes), outDir, sel);
            Console.WriteLine($"wrote {n} maps to {Path.GetFullPath(outDir)}; open {Path.Combine(Path.GetFullPath(outDir), "index.html")}");
            return n > 0 ? 0 : 1;
        }
        catch (Exception e) when (e is IOException or InvalidOperationException or ArgumentException)
        {
            Console.Error.WriteLine(e.Message);
            return 1;
        }
    }
}
