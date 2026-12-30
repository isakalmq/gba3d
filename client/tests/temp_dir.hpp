#pragma once

#include <filesystem>
#include <fstream>
#include <random>
#include <string>

namespace {
namespace fs = std::filesystem;
/// A new empty folder, removed when the test ends (the tests run in parallel processes).
struct TempDir {
    fs::path path;
    TempDir() {
        std::random_device seed;
        path = fs::temp_directory_path() / ("gba3d-states-" + std::to_string(seed()) + std::to_string(seed()));
        fs::create_directories(path);
    }
    ~TempDir() {
        std::error_code ec;
        fs::remove_all(path, ec);
    }
};

void write(const fs::path& p, const std::string& bytes) {
    fs::create_directories(p.parent_path());
    std::ofstream(p, std::ios::binary) << bytes;
}

}  // namespace
