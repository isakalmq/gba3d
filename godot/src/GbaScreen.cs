// The GBA's own screen as a texture. Shown beside the map, and full-size in SCREEN mode
// (battles, menus, title), which is the fallback until those screens get native versions.
using Godot;

namespace Gba3d;

public partial class GbaScreen : TextureRect
{
    public GameSession Session { get; set; } = null!;
    ImageTexture? _texture;
    uint _lastFrame = uint.MaxValue;

    /// <summary>Shared texture so several TextureRects can show the same screen.</summary>
    public ImageTexture? Screen => _texture;

    public override void _Ready()
    {
        TextureFilter = TextureFilterEnum.Nearest;
        ExpandMode = ExpandModeEnum.IgnoreSize;
        StretchMode = StretchModeEnum.KeepAspectCentered;
        MouseFilter = MouseFilterEnum.Ignore;
    }

    public override void _Process(double delta)
    {
        if (Session.Last == null || Session.Snapshot.Frame == _lastFrame) return;
        _lastFrame = Session.Snapshot.Frame;
        var rgba = Session.Host.Core.VideoRgba();
        if (rgba == null) return;
        var img = Image.CreateFromData(240, 160, false, Image.Format.Rgba8, rgba);
        if (_texture == null)
        {
            _texture = ImageTexture.CreateFromImage(img);
            Texture = _texture;
        }
        else _texture.Update(img);
    }
}
