// Which 3D character stands in for which GBA sprite. Keys are object graphics names from
// the decomp (OBJ_EVENT_GFX_*, without the prefix; see bpee.json "object_gfx"), so the
// same look appears wherever the game uses that sprite. Sprites without a look (Pokémon,
// item balls, dolls, the moving truck, people from later towns) stay capsules.
//
// Models are from Quaternius's Ultimate Animated Character Pack (CC0). Colours are set per
// material in the spirit of the GBA sprites; the pack's own "Skin" is near-black in these
// exports, so every look sets it. Heights are in tiles: the player is 1.5 (the sprite is
// two tiles tall), adults a little taller, children shorter.
using System.Collections.Generic;
using Godot;

namespace Gba3d;

/// <summary>A model file in assets/quaternius_characters, its colours by material name,
/// its height in tiles, and a sideways stretch for heavier builds.</summary>
public sealed record CharacterLook(string Model, IReadOnlyDictionary<string, Color> Colours, float Height = 1.5f, float Width = 1f);

public static class Characters
{
    static Color C(int rgb) => new((rgb >> 16 & 0xFF) / 255f, (rgb >> 8 & 0xFF) / 255f, (rgb & 0xFF) / 255f);

    static readonly Color Fair = C(0xEDBA99), Light = C(0xF2C2A0), Tan = C(0xD9A07A);

    /// <summary>Brendan: white cap read as light hair, red top. The player and the rival.</summary>
    public static readonly CharacterLook Brendan = new("Casual2_Male", new Dictionary<string, Color>
    {
        ["Skin"] = Fair, ["Hair"] = C(0xE0E0DB), ["Shirt"] = C(0xC72921), ["Pants"] = C(0x292933), ["Belt"] = C(0x1F1F1F),
    });

    /// <summary>May: brown hair, red top, blue shorts.</summary>
    public static readonly CharacterLook May = new("Casual_Female", new Dictionary<string, Color>
    {
        ["Skin"] = Light, ["Hair"] = C(0x734521), ["Shirt"] = C(0xD12629), ["Pants"] = C(0x3359BF), ["Belt"] = C(0xD9D9D9),
    });

    /// <summary>Looks by object graphics name: everyone who appears in Littleroot Town, the two
    /// houses and Professor Birch's lab.</summary>
    public static readonly IReadOnlyDictionary<string, CharacterLook> ByGfx = new Dictionary<string, CharacterLook>
    {
        // the rival is the other protagonist, drawn with the same model as the player would be
        ["BRENDAN_NORMAL"] = Brendan,
        ["RIVAL_BRENDAN_NORMAL"] = Brendan,
        ["MAY_NORMAL"] = May,
        ["RIVAL_MAY_NORMAL"] = May,

        // the player's mom (house, bedroom, and outside on moving day): auburn hair, pink top
        ["MOM"] = new("Casual2_Female", new Dictionary<string, Color>
        {
            ["Skin"] = Light, ["Hair"] = C(0x9C4A2E), ["Shirt"] = C(0xE88AA6), ["Pants"] = C(0x8C2E3B), ["Belt"] = C(0xF0F0F0),
        }, Height: 1.65f),
        // the rival's mom (WOMAN_4): dark hair, green top
        ["WOMAN_4"] = new("Casual3_Female", new Dictionary<string, Color>
        {
            ["Skin"] = Light, ["Hair"] = C(0x3B2A22), ["Shirt"] = C(0x4F9A5E), ["Pants"] = C(0xE6DFC8), ["Belt"] = C(0x6B4A2E),
        }, Height: 1.65f),
        // Dad, when he is at home: dark hair, jacket over a red shirt
        ["NORMAN"] = new("Suit_Male", new Dictionary<string, Color>
        {
            ["Skin"] = Fair, ["Hair"] = C(0x1F1F24), ["Black"] = C(0x6E5A3A), ["Shirt"] = C(0xB8322B), ["Belt"] = C(0x2A2A2A),
            ["Details"] = C(0x2A2A2A),
        }, Height: 1.75f),
        // the rival's little brother/sister in a ninja costume
        ["NINJA_BOY"] = new("Ninja_Male", new Dictionary<string, Color>
        {
            ["Skin"] = Light, ["Main"] = C(0x2E3A4F), ["Details"] = C(0xC0392B), ["Grey"] = C(0x7A7F87),
        }, Height: 1.1f),

        // Professor Birch: brown hair and beard, lab coat over a green shirt
        ["PROF_BIRCH"] = new("Doctor_Male_Old", new Dictionary<string, Color>
        {
            ["Skin"] = Tan, ["Hair"] = C(0x5A3A22), ["Main"] = C(0xF2F2EE), ["Black"] = C(0x2F4F3A), ["Brown"] = C(0x6B4A2E),
        }, Height: 1.75f),
        // his aide in the lab
        ["SCIENTIST_1"] = new("Doctor_Male_Young", new Dictionary<string, Color>
        {
            ["Skin"] = Fair, ["Hair"] = C(0x2B2B30), ["Main"] = C(0xF2F2EE), ["Black"] = C(0x3A4A6B), ["Brown"] = C(0x4A3524),
        }, Height: 1.7f),

        // townsfolk: the little girl by the sign, the man who talks about Birch, the boy in the south
        ["TWIN"] = new("Casual3_Female", new Dictionary<string, Color>
        {
            ["Skin"] = Light, ["Hair"] = C(0xC9862E), ["Shirt"] = C(0xF2A0C0), ["Pants"] = C(0xF2F2F2), ["Belt"] = C(0xE05A8A),
        }, Height: 1.05f),
        ["FAT_MAN"] = new("Casual_Bald", new Dictionary<string, Color>
        {
            ["Skin"] = Fair, ["Shirt"] = C(0x4F8F4A), ["Pants"] = C(0x5A4A3A), ["Belt"] = C(0x2A2A2A),
        }, Height: 1.65f, Width: 1.35f),
        ["BOY_2"] = new("Casual_Male", new Dictionary<string, Color>
        {
            ["Skin"] = Fair, ["Hair"] = C(0x2B2420), ["Shirt"] = C(0x3E7CC9), ["Pants"] = C(0x2E2E38), ["Belt"] = C(0x1F1F1F),
        }, Height: 1.15f),
    };

    /// <summary>The look for an object graphics name, or null to draw a capsule.</summary>
    public static CharacterLook? ForGfx(string gfx) => ByGfx.TryGetValue(gfx, out var l) ? l : null;

    /// <summary>The player's look by gPlayerAvatar.gender (0 = Brendan, 1 = May).</summary>
    public static CharacterLook ForPlayer(int gender) => gender == 1 ? May : Brendan;

    /// <summary>A look that only names a model file, keeping the player's colours (--player-model).</summary>
    public static CharacterLook WithModel(CharacterLook look, string model) => look with { Model = model };
}
