#include "field_sprites.hpp"

#include <algorithm>
#include <cmath>
#include <tuple>
#include <utility>

#include "gba_video.hpp"

namespace emerald {

namespace {

/// The map pixel that sprites of the field are placed on, found again from where they are now.
/// SetSpritePosToMapCoords places them: a map position's pixel, less the camera's
/// (gSaveBlock1Ptr->pos), gTotalCameraPixelOffset and how far gFieldCamera is into a step (a tile
/// more while it moves). Turned round, that gives each sprite's place on the map whatever the
/// camera did since.
class FieldSprites {
public:
    FieldSprites(Memory& mem, const Data& d, uint32_t sb1) : mem_(mem), d_(d) {
        const Constants& c = d.consts;
        auto camera = [&](int fc, int total, int pos) {
            // SetSpritePosToMapCoords: a sprite's x is ((mapX - pos.x) << 4) - total - fc + (16 if
            // fc > 0, -16 if fc < 0), in s16 arithmetic
            int adjust = fc > 0 ? 16 : fc < 0 ? -16 : 0;
            return std::pair{static_cast<int>(static_cast<int16_t>(total + fc - adjust)), pos * 16};
        };
        uint32_t cam = d.symbols.gFieldCamera;
        std::tie(dx_, px_) =
            camera(static_cast<int32_t>(mem.u32(cam + static_cast<uint32_t>(c.FIELD_CAMERA_X))),
                   mem.u16(d.symbols.gTotalCameraPixelOffsetX), mem.s16(sb1 + static_cast<uint32_t>(c.SAVEBLOCK1_POS)));
        std::tie(dy_, py_) = camera(static_cast<int32_t>(mem.u32(cam + static_cast<uint32_t>(c.FIELD_CAMERA_Y))),
                                    mem.u16(d.symbols.gTotalCameraPixelOffsetY),
                                    mem.s16(sb1 + static_cast<uint32_t>(c.SAVEBLOCK1_POS + 2)));
    }

    /// The addresses of the sprites in use that follow the camera (coordOffsetEnabled).
    std::vector<uint32_t> all() const {
        const Constants& c = d_.consts;
        std::vector<uint32_t> out;
        for (int i = 0; i < c.MAX_SPRITES; i++) {
            uint32_t sp = d_.symbols.gSprites + static_cast<uint32_t>(i * c.SPRITE_SIZE);
            uint8_t flags = mem_.u8(sp + static_cast<uint32_t>(c.SPRITE_FLAGS));
            if ((flags & 1) && (flags & 2)) out.push_back(sp);   // inUse, coordOffsetEnabled
        }
        return out;
    }

    /// Which template a sprite was made from.
    uint32_t made_from(uint32_t sp) const { return mem_.u32(sp + static_cast<uint32_t>(d_.consts.SPRITE_TEMPLATE)); }

    /// The map pixel of a sprite's middle, from the map's north west corner.
    std::pair<int, int> pixel(uint32_t sp) const {
        uint32_t pos = sp + static_cast<uint32_t>(d_.consts.SPRITE_POS);
        return {static_cast<int16_t>(mem_.s16(pos) + mem_.s16(pos + 4) + dx_) + px_ - 16 * gen3::MapOffset,
                static_cast<int16_t>(mem_.s16(pos + 2) + mem_.s16(pos + 6) + dy_) + py_ - 16 * gen3::MapOffset};
    }

private:
    Memory& mem_;
    const Data& d_;
    int dx_ = 0, dy_ = 0, px_ = 0, py_ = 0;
};

}  // namespace

/// Footprints, tire tracks and ripples (src/field_effect_helpers.c): sprites made from the
/// templates in Data::marks, among all the game's sprites. Footprints and tire tracks lie at the
/// middle of a tile (SetSpritePosToOffsetMapCoords, 8 pixels in); their animation says which way
/// (Data::marks), and their data[1] counts their frames (FadeFootprintsTireTracks_Step0/1). A
/// ripple plays its frames once (WaitFieldEffectSpriteAnim): how far it got is its age and its
/// picture.
std::vector<GroundMark> read_marks(Memory& mem, const Data& d, uint32_t sb1) {
    const Constants& c = d.consts;
    const MarkData& md = d.marks;
    std::vector<GroundMark> out;
    if (!in_wram(sb1)) return out;
    const FieldSprites sprites(mem, d, sb1);
    for (uint32_t sp : sprites.all()) {
        auto kind = md.templates.find(sprites.made_from(sp));
        if (kind == md.templates.end()) continue;
        GroundMark m;
        m.kind = kind->second;
        auto [x, y] = sprites.pixel(sp);
        m.x = static_cast<float>(x - 8) / 16.f;
        m.y = static_cast<float>(y - 8) / 16.f;
        uint32_t anim = sp + static_cast<uint32_t>(c.SPRITE_ANIM);
        auto num = static_cast<size_t>(mem.u8(anim));
        if (m.kind == MarkKind::Ripple) {
            auto cmd = static_cast<size_t>(mem.u8(anim + 1));
            int delay = mem.u8(anim + 2) & 0x3F;
            for (size_t k = 0; k < md.ripple_frames.size(); k++) {
                m.life += md.ripple_frames[k];
                if (k < cmd) m.age += md.ripple_frames[k];
                else if (k == cmd) {
                    m.picture_age = std::max(0, md.ripple_frames[k] - delay);
                    m.picture_frames = std::max(1, md.ripple_frames[k]);
                    m.age += m.picture_age;
                    m.picture = md.ripple_images[k];
                    if (k + 1 < md.ripple_images.size()) m.next_picture = md.ripple_images[k + 1];
                }
            }
            m.fade_from = m.life;
        } else {
            m.age = mem.s16(sp + static_cast<uint32_t>(c.SPRITE_DATA + md.track_timer * 2));
            m.life = md.track_frames;
            m.fade_from = md.track_flicker_from;
            if (m.kind == MarkKind::TireTracks) {
                if (num < md.tire_track_edges.size()) std::tie(m.edge_a, m.edge_b) = md.tire_track_edges[num];
            } else if (num < md.footprint_dirs.size()) m.dir = md.footprint_dirs[num];
        }
        out.push_back(m);
    }
    return out;
}

/// The bursts of water, dust and leaves (src/field_effect_helpers.c), among all the game's sprites: each is made
/// from a template and plays one of its animations (Data::effects). The game hides the ash off the grass for the
/// frames before the grass is clear, and any that are off its screen.
std::vector<FieldEffect> read_effects(Memory& mem, const Data& d, uint32_t sb1) {
    constexpr int Invisible = 4;
    const Constants& c = d.consts;
    std::vector<FieldEffect> out;
    if (!in_wram(sb1)) return out;
    const FieldSprites sprites(mem, d, sb1);
    for (uint32_t sp : sprites.all()) {
        const uint32_t anim = sp + static_cast<uint32_t>(c.SPRITE_ANIM);
        const auto kind = d.effects.find({sprites.made_from(sp), mem.u8(anim)});
        if (kind == d.effects.end() || (mem.u8(sp + static_cast<uint32_t>(c.SPRITE_FLAGS)) & Invisible)) continue;
        FieldEffect e;
        e.kind = kind->second.kind;
        e.sprite = static_cast<int>(sp - d.symbols.gSprites) / c.SPRITE_SIZE;
        const auto [x, y] = sprites.pixel(sp);
        e.x = static_cast<float>(x - 8) / 16.f;
        e.y = static_cast<float>(y - 8 - kind->second.below) / 16.f;
        e.step = mem.u8(anim + 1);
        out.push_back(e);
    }
    return out;
}

/// The clouds mirrored in still water (src/field_weather_effect.c, WEATHER_SUNNY_CLOUDS): sprites
/// made from one template, which UpdateCloudSprite moves a pixel west every other frame. They
/// blend with the water behind them (ST_OAM_OBJ_BLEND), as much as the weather last set BLDALPHA
/// to, which fades them in and out. Nothing ever takes one back to the east: the hardware keeps
/// only 9 bits of a sprite's x and 8 of its y, so each comes round again every 512 by 256 pixels.
CloudReflections read_clouds(Memory& mem, const Data& d, uint32_t sb1) {
    constexpr int RepeatX = 512, RepeatY = 256;
    const CloudData& cd = d.clouds;
    CloudReflections out;
    if (!in_wram(sb1)) return out;
    out.repeat_x = RepeatX / 16.f;
    out.repeat_y = RepeatY / 16.f;
    out.speed = static_cast<float>(cd.step_pixels) / static_cast<float>(cd.step_frames) / 16.f;
    const FieldSprites sprites(mem, d, sb1);
    for (uint32_t sp : sprites.all()) {
        if (sprites.made_from(sp) != cd.sprite_template) continue;
        auto [x, y] = sprites.pixel(sp);
        // between two steps it is on its way to the next (data[0] is 1 on the frame it steps)
        int since = mem.s16(sp + static_cast<uint32_t>(d.consts.SPRITE_DATA + cd.step_timer * 2)) == 1 ? 0 : 1;
        float at = static_cast<float>(x - 8) / 16.f + static_cast<float>(since) * out.speed;
        float across = std::fmod(at, out.repeat_x), down = std::fmod(static_cast<float>(y - 8) / 16.f, out.repeat_y);
        out.clouds.push_back({across < 0 ? across + out.repeat_x : across, down < 0 ? down + out.repeat_y : down});
    }
    if (!out.clouds.empty())
        out.opacity = static_cast<float>(std::min(mem.u16(gba::Io + gba::BLDALPHA) & 31, 16)) / 16.f;
    return out;
}

/// The weather on the field (src/field_weather.c, struct Weather). It colours the palettes by steps
/// (colorMapIndex): down to a drought's, up to rain's dark and on to a lightning bolt's. A screen that
/// fades in does so with the weather's colours already on, and only then sets the step.
Weather read_weather(Memory& mem, const Data& d) {
    const Constants& c = d.consts;
    const WeatherData& wd = d.weather;
    const uint32_t at = d.symbols.gWeather;
    Weather out;
    auto kind = wd.kinds.find(mem.u8(at + static_cast<uint32_t>(c.WEATHER_CURRENT)));
    if (kind != wd.kinds.end()) out.kind = kind->second;
    auto s8 = [&](uint32_t from) { return (mem.u8(from) ^ 0x80) - 0x80; };
    const uint32_t map = at + static_cast<uint32_t>(c.WEATHER_COLOR_MAP);
    int step = s8(map);
    if (mem.u8(at + static_cast<uint32_t>(c.WEATHER_PAL_STATE)) == wd.fading_in)
        step = out.kind == WeatherKind::Drought ? wd.glare_step : s8(map + 1); // the target
    auto share = [](int part, int whole) {
        return std::clamp(static_cast<float>(part) / static_cast<float>(whole), 0.f, 1.f);
    };
    out.dark = share(step, wd.dark_step);
    out.flash = share(step - wd.dark_step, wd.flash_step - wd.dark_step);
    out.glare = share(step, wd.glare_step);
    if (out.kind == WeatherKind::Rain || out.kind == WeatherKind::Thunderstorm || out.kind == WeatherKind::Downpour)
        out.rain = share(mem.u8(at + static_cast<uint32_t>(c.WEATHER_RAIN_SPRITES)), wd.most_drops);
    if (auto full = wd.haze_blends.find(out.kind); full != wd.haze_blends.end())
        out.haze = share(mem.u16(at + static_cast<uint32_t>(c.WEATHER_BLEND)), full->second);
    return out;
}

/// The Pokémon the player surfs on (src/field_effect_helpers.c, "surf blob"): a sprite made from
/// one template in the middle of its tile. UpdateBobbingEffect moves its y2 a pixel (sVelocity)
/// whenever its count (sTimer) has none of a mask's bits, and turns round every 16 frames, so
/// between two of those moves it is on its way to the next. It turns with the player
/// (SynchronizeSurfAnim: movementDirection).
std::optional<SurfMount> read_surf_mount(Memory& mem, const Data& d, uint32_t sb1, Dir player_way) {
    if (!in_wram(sb1)) return std::nullopt;
    const SurfMountData& sd = d.surf_mount;
    const FieldSprites sprites(mem, d, sb1);
    for (uint32_t sp : sprites.all()) {
        if (sprites.made_from(sp) != sd.sprite_template) continue;
        auto data = [&](int i) { return mem.s16(sp + static_cast<uint32_t>(d.consts.SPRITE_DATA + i * 2)); };
        SurfMount m;
        auto [x, y] = sprites.pixel(sp);
        const int lift = mem.s16(sp + static_cast<uint32_t>(d.consts.SPRITE_POS + 6)); // y2, up negative
        m.x = static_cast<float>(x - 8) / 16.f;
        m.y = static_cast<float>(y - lift - 8) / 16.f;
        m.facing = player_way;
        const int state = data(sd.state) & 0xF;
        m.ridden = state == sd.ridden_state;
        m.rise = static_cast<float>(-lift) / 16.f;
        const auto pace = static_cast<size_t>(data(sd.interval));
        if ((m.ridden || state == sd.alone_state) && pace < sd.interval_masks.size()) {
            const int mask = sd.interval_masks[pace];
            m.rise_speed = static_cast<float>(-data(sd.velocity)) / static_cast<float>(mask + 1) / 16.f;
            m.rise += m.rise_speed * static_cast<float>(data(sd.timer) & mask);
        }
        return m;
    }
    return std::nullopt;
}

/// The icons over people's heads (src/trainer_see.c, SpriteCB_TrainerIcons). Their data[] name the person as
/// TryGetObjectEventIdByLocalIdAndMap looks for them: by local id, and by map for all but the players.
void read_emotes(Memory& mem, const Data& d, std::vector<ObjectInfo>& objects) {
    const Constants& c = d.consts;
    const EmoteData& ed = d.emotes;
    for (int i = 0; i < c.MAX_SPRITES; i++) {
        const uint32_t sp = d.symbols.gSprites + static_cast<uint32_t>(i * c.SPRITE_SIZE);
        if (!(mem.u8(sp + static_cast<uint32_t>(c.SPRITE_FLAGS)) & 1)) continue;   // inUse
        if (!ed.templates.contains(mem.u32(sp + static_cast<uint32_t>(c.SPRITE_TEMPLATE)))) continue;
        auto data = [&](int k) { return mem.s16(sp + static_cast<uint32_t>(c.SPRITE_DATA + k * 2)); };
        const auto kind = ed.kinds.find(data(ed.effect));
        if (kind == ed.kinds.end()) continue;
        for (ObjectInfo& o : objects) {
            const uint32_t ob = d.symbols.gObjectEvents + static_cast<uint32_t>(o.slot * c.OBJECT_EVENT_SIZE);
            const bool here = mem.u8(ob + static_cast<uint32_t>(c.OBJECT_EVENT_MAP_NUM)) == data(ed.map_num) &&
                              mem.u8(ob + static_cast<uint32_t>(c.OBJECT_EVENT_MAP_GROUP)) == data(ed.map_group);
            if (o.local_id == data(ed.local_id) && (here || o.local_id >= c.LOCALID_PLAYER)) {
                o.emote = kind->second;
                break;
            }
        }
    }
}

} // namespace emerald
