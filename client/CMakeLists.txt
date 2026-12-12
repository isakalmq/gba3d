# The Godot client as a GDExtension (C++20): the bridge (../native) linked in directly, over
# libmgba. Builds godot/bin/libgba3d_client.so, which godot/gba3d.gdextension loads.
#   make client      (cmake -S client -B build/client -G Ninja && cmake --build build/client)
# For the web (Emscripten, see docs/web.md) it builds godot/bin/libgba3d_client.wasm instead:
#   make web-client
cmake_minimum_required(VERSION 3.24)
set(CMAKE_PROJECT_gba3d_client_INCLUDE ${CMAKE_CURRENT_LIST_DIR}/cmake/web_shared.cmake)
project(gba3d_client LANGUAGES C CXX)

if(EMSCRIPTEN)
    # Godot only loads a side module built with the Emscripten its web templates were built
    # with (Godot 4.7.2: 4.0.20, shown in the browser console). Distro packages are older.
    set(GBA3D_EMSCRIPTEN_VERSION "4.0.20" CACHE STRING "Emscripten version of Godot's web templates")
    if(NOT EMSCRIPTEN_VERSION STREQUAL GBA3D_EMSCRIPTEN_VERSION)
        message(FATAL_ERROR "This is Emscripten '${EMSCRIPTEN_VERSION}' (${CMAKE_C_COMPILER}); the web build needs "
                            "${GBA3D_EMSCRIPTEN_VERSION}, from emsdk (see docs/web.md): emsdk install "
                            "${GBA3D_EMSCRIPTEN_VERSION} && emsdk activate ${GBA3D_EMSCRIPTEN_VERSION}, source "
                            "emsdk_env.sh, then rm -rf build/web-client")
    endif()
endif()

include(FetchContent)
# godot-cpp has no 4.7 branch: its master builds against any API from 4.3 on, picked here.
# Pinned to a commit; bump it deliberately.
set(GODOTCPP_API_VERSION "4.7" CACHE STRING "Godot API the client is built against")
# Bind only the Godot classes the client uses (and their parents): this cuts the godot-cpp
# build, most of the client's, several times. After including a new godot_cpp/classes/*.hpp,
# run tools/gen_godot_build_profile.py (the build fails on the missing header until then).
set(GODOTCPP_BUILD_PROFILE "${CMAKE_CURRENT_SOURCE_DIR}/godot_build_profile.json" CACHE FILEPATH
    "godot-cpp build profile: the engine classes to bind")
if(EMSCRIPTEN)
    # The web build targets Godot's single-threaded web templates (web_dlink_nothreads_*),
    # which need no SharedArrayBuffer, so no cross-origin isolation headers on the host.
    set(GODOTCPP_THREADS OFF CACHE BOOL "" FORCE)
endif()
FetchContent_Declare(
    godot-cpp
    GIT_REPOSITORY https://github.com/godotengine/godot-cpp.git
    GIT_TAG 7d69bf214ce5f4bd2a75ce9047f606bdd536e679
    GIT_SHALLOW FALSE
)
FetchContent_MakeAvailable(godot-cpp)

set(ROOT ${CMAKE_CURRENT_SOURCE_DIR}/..)

# The bridge, the emulator host and the game data, as a static library.
add_subdirectory(${ROOT}/native ${CMAKE_CURRENT_BINARY_DIR}/native)

file(GLOB CLIENT_SOURCES CONFIGURE_DEPENDS src/*.cpp)
add_library(gba3d_client SHARED ${CLIENT_SOURCES})
target_include_directories(gba3d_client PRIVATE src)
target_link_libraries(gba3d_client PRIVATE godot-cpp bridge)
set_target_properties(gba3d_client PROPERTIES
    CXX_STANDARD 20
    CXX_EXTENSIONS OFF
    CXX_VISIBILITY_PRESET hidden
    POSITION_INDEPENDENT_CODE ON
    LIBRARY_OUTPUT_DIRECTORY ${ROOT}/godot/bin
    PREFIX "lib"
    OUTPUT_NAME "gba3d_client")
target_compile_options(gba3d_client PRIVATE -Wall -Wextra -Wno-unused-parameter)
