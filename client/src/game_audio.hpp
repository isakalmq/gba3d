// Plays the game's sound through Godot (an AudioStreamGenerator), desktop and web alike.
//
// The game is stepped once per physics tick, 60 times a second, while the GBA makes 59.73
// frames a second: the game runs 0.46% fast, as an emulator synced to a 60 Hz display does.
// Its sound is resampled to match (mGBA's blip buffer does it, gh_set_audio_rate), so a frame's
// worth of sound plays in a 60th of a second, about 8 cents sharp, which nobody hears. What is
// left, the physics clock drifting from the sound card's, is taken up by nudging that rate by
// at most half a percent to hold the player's buffer half full ("dynamic rate control"), so it
// neither runs dry (crackle) nor overflows (lag).
#pragma once

#include <cstdint>
#include <vector>

#include <godot_cpp/classes/audio_stream_generator_playback.hpp>
#include <godot_cpp/classes/audio_stream_player.hpp>
#include <godot_cpp/classes/node.hpp>

struct gh;

namespace gba3d {

class GameAudio {
public:
    /// Start playing under `parent` (an AudioStreamPlayer child). Sets the emulator's rate.
    void start(godot::Node* parent, ::gh* h);
    /// After the game ran one or more frames: move their sound to the player and set the rate
    /// for the next frame. With `play` false (fast-forward) the sound is dropped.
    void pump(bool play);
    /// Silence what is queued, e.g. after a savestate load.
    void clear();
    bool muted = false;

private:
    ::gh* gh_ = nullptr;
    godot::AudioStreamPlayer* player_ = nullptr;
    godot::Ref<godot::AudioStreamGeneratorPlayback> playback_;
    double mix_rate_ = 0;
    double base_rate_ = 0;  // samples per emulated second for one emulated frame per tick
    int capacity_ = 0;      // the player's buffer, in stereo frames
    std::vector<int16_t> samples_;
};

}  // namespace gba3d
