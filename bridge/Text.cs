// Decode Gen 3 encoded strings (charmap.txt) with the native bridge (native/src/text.cpp).
using System;
using System.Collections.Generic;

namespace Emerald.Bridge;

public static class GameText
{
    const byte Newline = 0xFE, Eos = 0xFF;

    /// <summary>Decode until EOS (or <paramref name="stop"/> bytes). Paragraph breaks become a
    /// blank line, scrolls and newlines a newline; formatting codes are dropped.</summary>
    public static string Decode(byte[] data, EmeraldData.CharmapTable charmap, int? stop = null) =>
        Native.TakeString(Native.br_text_decode(charmap.Owner.Native, data, (nuint)data.Length, stop is int s ? Math.Max(s, 0) : -1));

    /// <summary>Encode plain text (test helper). Unknown characters are dropped.</summary>
    public static byte[] Encode(string s, EmeraldData d)
    {
        var rev = new Dictionary<string, int>();
        foreach (var kv in d.Charmap) rev.TryAdd(kv.Value, kv.Key);
        var outp = new List<byte>();
        foreach (var ch in s)
        {
            if (ch == '\n') outp.Add(Newline);
            else if (rev.TryGetValue(ch.ToString(), out var v)) outp.Add((byte)v);
        }
        outp.Add(Eos);
        return outp.ToArray();
    }
}
