// A battle transition's main effect, drawn over the stage while the field still shows
// through it (Snapshot.BattleTransition): a shader that reworks what the stage has drawn
// (the 2D or 3D view, the minimap, windows) the way the game reworks its screen. Effects the
// client can't draw this way never get here: the bridge reads them as SCREEN instead.
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class BattleTransitionOverlay : ColorRect
{
    public GameSession Session { get; set; } = null!;

    const string Code = @"
shader_type canvas_item;
uniform sampler2D screen_tex : hint_screen_texture, filter_nearest;
uniform int effect = 0;        // 1: slice
uniform float progress = 0.0;  // 0 untouched .. 1 dark
uniform float lines = 160.0;   // the game screen's scanlines
uniform vec2 rect_px = vec2(1.0);

void fragment() {
    vec4 c = vec4(0.0, 0.0, 0.0, 1.0);
    if (effect == 1) {
        // odd lines (from 0 at the top) slide left, even lines right, black behind them
        float row = floor(UV.y * lines);
        bool odd = mod(row, 2.0) >= 1.0;
        float shift = progress * rect_px.x * SCREEN_PIXEL_SIZE.x;
        if (odd && UV.x < 1.0 - progress)
            c = texture(screen_tex, SCREEN_UV + vec2(shift, 0.0));
        else if (!odd && UV.x >= progress)
            c = texture(screen_tex, SCREEN_UV - vec2(shift, 0.0));
    }
    COLOR = vec4(c.rgb, 1.0);
}";

    static readonly System.Collections.Generic.Dictionary<string, int> Effects = new() { ["slice"] = 1 };

    ShaderMaterial _mat = null!;

    public override void _Ready()
    {
        SetAnchorsPreset(LayoutPreset.FullRect);
        MouseFilter = MouseFilterEnum.Ignore;
        Visible = false;
        _mat = new ShaderMaterial { Shader = new Shader { Code = Code } };
        Material = _mat;
    }

    public override void _Process(double delta)
    {
        var s = Session.Snapshot;
        var t = s.Mode != Mode.Screen ? s.BattleTransition : null;
        int effect = t != null && Effects.TryGetValue(t.Effect, out var e) ? e : 0;
        Visible = effect != 0;
        if (!Visible) return;
        _mat.SetShaderParameter("effect", effect);
        _mat.SetShaderParameter("progress", t!.Progress);
        _mat.SetShaderParameter("lines", (float)t.Lines);
        _mat.SetShaderParameter("rect_px", Size);
    }
}
