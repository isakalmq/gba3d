// Game states for the real-ROM tests, reached by playing a new game from boot (RomPlay) and
// kept as savestates so each test starts from one in a moment.
//
// The ROM is EMERALD_ROM, or build/emerald.gba (`make rom` builds it from the decomp).
// Without either, Open and Boot fail the test that asked, saying how to get one. States are cached in build/rom-states (EMERALD_STATES overrides it) per ROM and
// per Version: bump Version whenever a route below changes, so stale states are rebuilt.
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using Emerald.Bridge;

namespace Emerald.Bridge.Tests;

public static class RomStates
{
    const int Version = 1;

    /// <summary>The checkpoints, in story order. Each starts from the one before it.</summary>
    public enum State
    {
        /// <summary>A new game (default gender and name), the player in the moving truck.</summary>
        Truck,
        /// <summary>The intro done (Mom, the clock, the TV, meeting May in her room), the player
        /// outside below Brendan's door at (5, 9), facing south. No Pokémon yet.</summary>
        Littleroot,
        /// <summary>Birch saved, a starter trained in Route 101's grass, the rival beaten on
        /// Route 103, the Pokédex from the lab and the Running Shoes from Mom: the player in
        /// Littleroot at (10, 9).</summary>
        RunningShoes,
    }

    static readonly object Gate = new();
    static readonly Dictionary<State, byte[]> Loaded = new();

    public static string? Rom { get; } = FindRom();

    static string? FindRepo()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir != null; dir = dir.Parent)
            if (File.Exists(Path.Combine(dir.FullName, "bridge", "data", "bpee.json"))) return dir.FullName;
        return null;
    }

    static string? FindRom()
    {
        if (Environment.GetEnvironmentVariable("EMERALD_ROM") is { Length: > 0 } rom) return rom;
        return FindRepo() is { } repo && File.Exists(Path.Combine(repo, "build", "emerald.gba"))
            ? Path.Combine(repo, "build", "emerald.gba") : null;
    }

    static string CacheDir()
    {
        string root = Environment.GetEnvironmentVariable("EMERALD_STATES") is { Length: > 0 } d ? d
            : Path.Combine(FindRepo() ?? Path.GetTempPath(), "build", "rom-states");
        string sha = Convert.ToHexString(SHA1.HashData(File.ReadAllBytes(Rom!)))[..12].ToLowerInvariant();
        return Path.Combine(root, $"{sha}-v{Version}");
    }

    /// <summary>The ROM's path; fails the test when there is none.</summary>
    static string RequireRom() => Rom is { } rom && File.Exists(rom) ? rom : throw new InvalidOperationException(
        (Rom == null ? "No Pokémon Emerald (US) ROM" : $"EMERALD_ROM={Rom} doesn't exist") +
        " for the real-ROM tests: build build/emerald.gba with `make rom` " +
        "(needs git, build-essential, libpng-dev, binutils-arm-none-eabi) or set EMERALD_ROM.");

    /// <summary>A host on the real ROM at <paramref name="state"/>, one frame on so the
    /// snapshot and grid are current.</summary>
    public static EmeraldHost Open(State state)
    {
        RequireRom();
        var bytes = Get(state);
        var host = EmeraldHost.Open(Rom!);
        host.LoadState(bytes);
        host.Step(0);
        return host;
    }

    /// <summary>A host on the real ROM just booted.</summary>
    public static EmeraldHost Boot() => EmeraldHost.Open(RequireRom());

    static byte[] Get(State state)
    {
        lock (Gate)
        {
            if (Loaded.TryGetValue(state, out var bytes)) return bytes;
            string file = Path.Combine(CacheDir(), $"{state}.ss1");
            if (File.Exists(file)) bytes = File.ReadAllBytes(file);
            else
            {
                bytes = Build(state);
                Directory.CreateDirectory(Path.GetDirectoryName(file)!);
                File.WriteAllBytes(file + ".tmp", bytes);
                File.Move(file + ".tmp", file, overwrite: true);
            }
            Loaded[state] = bytes;
            return bytes;
        }
    }

    static byte[] Build(State state)
    {
        using var host = state == State.Truck ? EmeraldHost.Open(Rom!) : Open(state - 1);
        var play = new RomPlay(host);
        switch (state)
        {
            case State.Truck:
                play.NewGame();
                break;

            case State.Littleroot:
                play.Warp(4, 2, Keys.Right, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");   // Mom walks you in
                play.Warp(8, 2, Keys.Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_2F");
                play.WalkTo(5, 2);
                play.SetClock(5, 1);
                play.Warp(7, 1, Keys.Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");     // the TV with Mom
                play.Warp(8, 8, Keys.Down, "LITTLEROOT_TOWN");
                play.Warp(14, 8, Keys.Up, "LITTLEROOT_TOWN_MAYS_HOUSE_1F");
                play.Warp(2, 2, Keys.Up, "LITTLEROOT_TOWN_MAYS_HOUSE_2F");
                play.WalkTo(5, 3);
                play.Use(5, 4);                                                   // May comes in
                play.Warp(1, 1, Keys.Up, "LITTLEROOT_TOWN_MAYS_HOUSE_1F");
                play.Warp(2, 8, Keys.Down, "LITTLEROOT_TOWN");
                play.WalkTo(5, 9);
                play.Face(Keys.Down);
                break;

            case State.RunningShoes:
                play.WalkTo(11, 1);                                    // the twin sends you to Birch
                play.Cross(Keys.Up, "ROUTE101");                       // Birch chased by a Zigzagoon
                play.WalkTo(8, 14);
                play.Use(7, 14);                                       // his bag: a starter, a battle, the lab
                play.Warp(6, 12, Keys.Down, "LITTLEROOT_TOWN");
                play.Cross(Keys.Up, "ROUTE101");
                // mashing A only ever uses the first move, and the rival's starter is strong
                // against yours: train first, healing in Oldale between rounds
                for (int round = 0; round < 3; round++)
                {
                    play.WildBattles(3);
                    play.Cross(Keys.Up, "OLDALE_TOWN");
                    play.Warp(6, 16, Keys.Up, "OLDALE_TOWN_POKEMON_CENTER_1F");
                    play.WalkTo(7, 4);
                    play.Use(7, 3);                                    // the nurse, across the counter
                    play.Warp(7, 8, Keys.Down, "OLDALE_TOWN");
                    if (round < 2) play.Cross(Keys.Down, "ROUTE101");
                }
                play.Cross(Keys.Up, "ROUTE103");
                play.WalkTo(10, 4);
                play.Use(10, 3);                                       // the rival battle
                if (play.S.MapName != "ROUTE103") play.Fail("lost to the rival");
                play.Cross(Keys.Down, "OLDALE_TOWN");
                play.Cross(Keys.Down, "ROUTE101");
                play.Cross(Keys.Down, "LITTLEROOT_TOWN");
                play.Warp(7, 16, Keys.Up, "LITTLEROOT_TOWN_PROFESSOR_BIRCHS_LAB");   // the Pokédex
                play.Warp(6, 12, Keys.Down, "LITTLEROOT_TOWN");
                play.WalkTo(10, 9);                                    // Mom brings the shoes
                if (play.S.Player?.HasRunningShoes != true) play.Fail("no running shoes");
                break;
        }
        play.Settle();
        return host.Core.SaveState() ?? throw new InvalidOperationException("the core can't save states");
    }
}
