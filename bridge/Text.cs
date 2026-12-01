// Decode Gen 3 encoded strings (charmap.txt). Mirrors emerald/text.py.
using System.Collections.Generic;
using System.Text;

namespace Emerald.Bridge;

public static class GameText
{
    const byte PromptScroll = 0xFA, PromptClear = 0xFB, ExtCtrl = 0xFC, Placeholder = 0xFD, Newline = 0xFE, Eos = 0xFF;
    const byte KeypadIcon = 0xF8, ExtraSymbol = 0xF9, Dynamic = 0xF7, ExtEscape = 0x0C;

    // src/string_util.c GetExtCtrlCodeLength: code byte + its arguments
    static readonly int[] ExtLen = { 1, 2, 2, 2, 4, 2, 2, 1, 2, 1, 1, 3, 2, 2, 2, 1, 3, 2, 2, 2, 2, 1, 1, 1, 1 };

    /// <summary>Decode until EOS (or <paramref name="stop"/> bytes). Paragraph breaks become a
    /// blank line, scrolls and newlines a newline; formatting codes are dropped.</summary>
    public static string Decode(byte[] data, IReadOnlyDictionary<int, string> charmap, int? stop = null)
    {
        var sb = new StringBuilder();
        int n = stop is int s ? System.Math.Min(s, data.Length) : data.Length;
        int i = 0;
        while (i < n)
        {
            byte b = data[i];
            if (b == Eos) break;
            if (b == Newline || b == PromptScroll) sb.Append('\n');
            else if (b == PromptClear) sb.Append("\n\n");
            else if (b == ExtCtrl)
            {
                int code = i + 1 < data.Length ? data[i + 1] : 0;
                if (code == ExtEscape && i + 2 < data.Length && charmap.TryGetValue(data[i + 2], out var esc)) sb.Append(esc);
                i += 1 + (code < ExtLen.Length ? ExtLen[code] : 1);
                continue;
            }
            else if (b is Placeholder or KeypadIcon or ExtraSymbol or Dynamic) { i += 2; continue; }
            else if (charmap.TryGetValue(b, out var ch)) sb.Append(ch);
            i++;
        }
        return sb.ToString();
    }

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
