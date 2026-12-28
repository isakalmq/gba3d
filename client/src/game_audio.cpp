#include "game_audio.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <string>

#include <godot_cpp/classes/audio_server.hpp>
#include <godot_cpp/classes/audio_stream_generator.hpp>
#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/os.hpp>
#include <godot_cpp/variant/packed_vector2_array.hpp>

#include "gbahost.h"

using namespace godot;

namespace gba3d {

namespace {

/// How far the rate may be nudged from its base to keep the buffer level: half a percent,
/// a twelfth of a semitone at most, and much more than the clocks drift apart.
constexpr double MaxRateNudge = 0.005;

}  // namespace

void GameAudio::start(Node* parent, ::gh* h) {
    gh_ = h;
    mix_rate_ = AudioServer::get_singleton()->get_mix_rate();
    Ref<AudioStreamGenerator> stream;
    stream.instantiate();
    stream->set_mix_rate(mix_rate_);
    // The web build has no audio thread: the mixer runs between frames, so it needs more slack.
    stream->set_buffer_length(OS::get_singleton()->has_feature("web") ? 0.25 : 0.1);
    player_ = memnew(AudioStreamPlayer);
    player_->set_name("GameAudio");
    player_->set_stream(stream);
    // On the web, players default to Web Audio samples, which a generator can't feed.
    player_->set_playback_type(AudioServer::PLAYBACK_TYPE_STREAM);
    parent->add_child(player_);
    player_->play();
    playback_ = player_->get_stream_playback();
    capacity_ = playback_.is_valid() ? playback_->get_frames_available() : 0;
    // one emulated frame's sound in one physics tick
    base_rate_ = mix_rate_ * gh_frame_rate(h) / Engine::get_singleton()->get_physics_ticks_per_second();
    gh_set_audio_rate(h, base_rate_);
    samples_.resize(8192 * 2);
}

void GameAudio::pump(bool play) {
    if (!gh_) return;
    size_t n = gh_read_audio(gh_, samples_.data(), samples_.size() / 2);
    if (const char* d = std::getenv("GBA_DUMP")) {
        static FILE* f = std::fopen((std::string(d) + ".pcm").c_str(), "wb");
        std::fwrite(samples_.data(), 4, n, f);
        std::fflush(f);
        gh_set_audio_rate(gh_, base_rate_);
        return;
    }
    if (!playback_.is_valid() || capacity_ <= 0) return;
    if (play) {
        int space = playback_->get_frames_available();
        // Starting out, or after running dry (the game was held or the computer stalled): pad
        // with silence to half full at once rather than creep there with the rate.
        if (space > capacity_ * 3 / 4) {
            PackedVector2Array silence;
            silence.resize(space - capacity_ / 2);
            silence.fill(Vector2());
            playback_->push_buffer(silence);
            space = playback_->get_frames_available();
        }
        size_t count = std::min<size_t>(n, space);
        PackedVector2Array frames;
        frames.resize(count);
        Vector2* out = frames.ptrw();
        float gain = muted ? 0.0f : 1.0f / 32768.0f;
        for (size_t i = 0; i < count; i++) out[i] = Vector2(samples_[2 * i] * gain, samples_[2 * i + 1] * gain);
        if (count) playback_->push_buffer(frames);
    }
    // Below half full: make a little more sound per frame; above: a little less.
    double free = double(playback_->get_frames_available()) / capacity_;
    double nudge = std::clamp(2.0 * free - 1.0, -1.0, 1.0) * MaxRateNudge;
    gh_set_audio_rate(gh_, base_rate_ * (1.0 + nudge));
}

void GameAudio::clear() {
    // A generator's buffer can't be cleared while it plays (Godot refuses: "active is true"), so
    // start the player over, which makes a new, empty playback.
    if (!player_) return;
    player_->stop();
    player_->play();
    playback_ = player_->get_stream_playback();
    if (gh_) gh_read_audio(gh_, samples_.data(), samples_.size() / 2);   // and drop what the emulator holds
}

}  // namespace gba3d
