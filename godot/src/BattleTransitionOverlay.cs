// What the game's screen does to the field while it reworks it (a battle transition's main
// effect), redone over the stage (Snapshot.FieldComposite): a shader that takes, for each game
// pixel, where its field picture comes from on the stage (moved, in mosaic blocks), how bright
// it is and how faded, and what covers it (the game's own pixel, or a colour blended over it).
// So any transition the game plays shows over the 2D or 3D view until the screen goes dark.
using System;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class BattleTransitionOverlay : ColorRect
{
    public GameSession Session { get; set; } = null!;
    /// <summary>The game's own screen, for the pixels it covers the field with.</summary>
    public Func<Texture2D?> GameScreen { get; set; } = () => null;

    const string Code = @"
shader_type canvas_item;
uniform sampler2D stage_tex : hint_screen_texture, filter_linear;
uniform sampler2D field_map : filter_nearest;    // x, y (game px), brightness, weight
uniform sampler2D overlay_map : filter_nearest;  // rgb, weight (1 = the game's own pixel)
uniform sampler2D game_tex : filter_nearest;
uniform vec4 field_fade = vec4(0.0);             // rgb, amount
uniform vec2 rect_px = vec2(1.0);
const vec2 GAME = vec2(240.0, 160.0);

void fragment() {
    vec2 g = UV * GAME;
    ivec2 p = clamp(ivec2(floor(g)), ivec2(0), ivec2(239, 159));
    vec4 f = texelFetch(field_map, p, 0);
    vec4 o = texelFetch(overlay_map, p, 0);
    vec3 c = vec3(0.0);
    if (f.w != 0.0) {
        // the field picture from where the game takes it: keep this pixel's place within its
        // game pixel, except in a mosaic block (negative weight), which is flat
        vec2 src = f.w < 0.0 ? f.xy : f.xy + fract(g);
        vec2 uv = SCREEN_UV + (src - g) / GAME * rect_px * SCREEN_PIXEL_SIZE;
        vec3 fc = texture(stage_tex, uv).rgb;
        fc = mix(fc, field_fade.rgb, field_fade.a);
        fc = f.z >= 0.0 ? mix(fc, vec3(1.0), f.z) : mix(fc, vec3(0.0), -f.z);
        c += fc * abs(f.w);
    }
    if (o.a > 0.999) c = texelFetch(game_tex, p, 0).rgb;
    else c += o.rgb * o.a * (255.0 / 254.0);
    COLOR = vec4(min(c, vec3(1.0)), 1.0);
}";

    ShaderMaterial _mat = null!;
    ImageTexture? _field, _overlay;
    FieldComposite? _shown;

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
        var c = s.Mode != Mode.Screen ? s.FieldComposite : null;
        Visible = c != null;
        if (c == null || ReferenceEquals(c, _shown)) return;
        _shown = c;
        var fieldBytes = new byte[c.Field.Length * 4];
        Buffer.BlockCopy(c.Field, 0, fieldBytes, 0, fieldBytes.Length);
        var fieldImg = Image.CreateFromData(c.Width, c.Height, false, Image.Format.Rgbaf, fieldBytes);
        var overlayImg = Image.CreateFromData(c.Width, c.Height, false, Image.Format.Rgba8, c.Overlay);
        if (_field == null) { _field = ImageTexture.CreateFromImage(fieldImg); _overlay = ImageTexture.CreateFromImage(overlayImg); }
        else { _field.Update(fieldImg); _overlay!.Update(overlayImg); }
        var fade = c.FieldFade;
        _mat.SetShaderParameter("field_map", _field);
        _mat.SetShaderParameter("overlay_map", _overlay);
        _mat.SetShaderParameter("game_tex", GameScreen());
        _mat.SetShaderParameter("field_fade", new Color(fade.R / 255f, fade.G / 255f, fade.B / 255f, fade.Amount));
        _mat.SetShaderParameter("rect_px", Size);
    }
}
