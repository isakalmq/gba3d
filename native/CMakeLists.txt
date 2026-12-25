# The bridge (C++20, namespace emerald) and the emulator host (../host/gbahost.c over
# libmgba) as one static library, `bridge`, with the games' data compiled in. The client
# (../client) adds this directory; on its own it also builds the tests (tests/):
#   make test   (cmake -S native -B build/native -G Ninja && cmake --build build/native)
cmake_minimum_required(VERSION 3.24)
project(gba3d_bridge LANGUAGES C CXX)

set(ROOT ${CMAKE_CURRENT_SOURCE_DIR}/..)

# Checks CI turns on: warnings as errors for our own code, and AddressSanitizer with
# UndefinedBehaviorSanitizer for the bridge and its tests (make test-sanitize).
option(GBA3D_WERROR "Treat warnings in gba3d's own code as errors" OFF)
option(GBA3D_SANITIZE "Build the bridge and its tests with ASan and UBSan" OFF)
# Our own targets' warnings (not godot-cpp's or mGBA's): call on each of them.
function(gba3d_warnings target)
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wshadow ${ARGN})
    if(GBA3D_WERROR)
        target_compile_options(${target} PRIVATE -Werror)
    endif()
endfunction()

# The game's data, compiled in: data/bpee.json (generated from the decomp by
# tools/gen_emerald_data.py), data/heights_bpee.json (tools/heights/export.py), what its tiles
# mean, data/tiles_bpee.json (by hand, docs/game-data.md), and the object tables,
# data/object_types.json and data/objects_bpee.json (by hand, docs/objects.md).
set(GAME_DATA_CPP)
function(embed_data name file)
    set(out ${CMAKE_CURRENT_BINARY_DIR}/${name}.cpp)
    add_custom_command(
        OUTPUT ${out}
        COMMAND ${CMAKE_COMMAND} -DIN=${CMAKE_CURRENT_SOURCE_DIR}/data/${file} -DOUT=${out} -DNAME=${name}
                -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed.cmake
        DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/data/${file} ${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed.cmake
    )
    set(GAME_DATA_CPP ${GAME_DATA_CPP} ${out} PARENT_SCOPE)
endfunction()
embed_data(bpee_json bpee.json)
embed_data(bpee_heights_json heights_bpee.json)
embed_data(object_types_json object_types.json)
embed_data(bpee_objects_json objects_bpee.json)
embed_data(bpee_tiles_json tiles_bpee.json)
embed_data(ground_looks_json ground_looks.json)

file(GLOB BRIDGE_SOURCES CONFIGURE_DEPENDS src/*.cpp)
add_library(bridge STATIC ${BRIDGE_SOURCES} ${ROOT}/host/gbahost.c ${GAME_DATA_CPP})
target_include_directories(bridge PUBLIC src ${ROOT}/host third_party)
set_target_properties(bridge PROPERTIES CXX_STANDARD 20 CXX_EXTENSIONS OFF POSITION_INDEPENDENT_CODE ON
                                        CXX_VISIBILITY_PRESET hidden C_VISIBILITY_PRESET hidden)
gba3d_warnings(bridge)
if(GBA3D_SANITIZE)
    # PUBLIC, so whatever links the bridge (the tests) is built and linked the same way. -O1 and
    # line numbers only: it builds in half the time of -O2 -g, and the tests run about as fast.
    target_compile_options(bridge PUBLIC -O1 -g1 -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=undefined)
    target_link_options(bridge PUBLIC -fsanitize=address,undefined)
endif()

# mGBA from source instead of the system's libmgba (libmgba-dev): always for the web, which has
# no libmgba package, and for desktop releases (make desktop), so the client carries the
# emulator inside its own library and runs without libmgba installed.
if(EMSCRIPTEN)
    set(GBA3D_BUNDLED_MGBA ON)
else()
    option(GBA3D_BUNDLED_MGBA "Build mGBA from source and link it statically" OFF)
endif()
if(GBA3D_BUNDLED_MGBA)
    # Only mGBA's core, GBA only, as a static library without its frontends or dependencies.
    # Same version line as libmgba-dev (0.10); pinned, bump it deliberately.
    include(FetchContent)
    set(LIBMGBA_ONLY ON CACHE BOOL "" FORCE)
    set(M_CORE_GB OFF CACHE BOOL "" FORCE)
    set(BUILD_STATIC ON CACHE BOOL "" FORCE)
    set(BUILD_SHARED OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(mgba GIT_REPOSITORY https://github.com/mgba-emu/mgba.git GIT_TAG 0.10.5 GIT_SHALLOW TRUE)
    FetchContent_MakeAvailable(mgba)
    # Threading off: the host steps the core itself. On the web it matters: mGBA's one
    # thread-local variable puts TLS in the side module, which Godot's loader then places 16
    # bytes off (every string read wrong). mGBA builds as C99, where Emscripten's headers hide
    # strdup and strlcpy.
    target_compile_definitions(mgba PRIVATE _GNU_SOURCE PUBLIC DISABLE_THREADING)
    set_target_properties(mgba PROPERTIES POSITION_INDEPENDENT_CODE ON)
endif()
target_link_libraries(bridge PUBLIC mgba)

# gbahost reads mGBA's own struct GBA (gh_io), which only matches the mGBA it was written
# against (0.10). A system libmgba of another line would build and then read the wrong bytes,
# so check its version once at configure time.
if(NOT GBA3D_BUNDLED_MGBA AND NOT CMAKE_CROSSCOMPILING AND NOT DEFINED GBA3D_MGBA_VERSION)
    file(WRITE ${CMAKE_BINARY_DIR}/mgba_version.c
         "#include <stdio.h>\n#include <mgba/core/version.h>\nint main(void) { puts(projectVersion); return 0; }\n")
    try_run(run_result compile_result SOURCES ${CMAKE_BINARY_DIR}/mgba_version.c LINK_LIBRARIES mgba
            RUN_OUTPUT_VARIABLE version_output)
    string(STRIP "${version_output}" version_output)
    if(NOT compile_result OR NOT run_result EQUAL 0)
        message(FATAL_ERROR "can't build against libmgba: install libmgba-dev 0.10, or -DGBA3D_BUNDLED_MGBA=ON")
    endif()
    if(NOT version_output MATCHES "^0\\.10\\.")
        message(FATAL_ERROR "libmgba ${version_output} found; gba3d needs mGBA 0.10 (or -DGBA3D_BUNDLED_MGBA=ON)")
    endif()
    set(GBA3D_MGBA_VERSION ${version_output} CACHE INTERNAL "the system libmgba's version, checked")
    message(STATUS "libmgba ${version_output}")
endif()

if(PROJECT_IS_TOP_LEVEL AND NOT EMSCRIPTEN)
    add_subdirectory(tests)
    add_subdirectory(tools)
endif()
