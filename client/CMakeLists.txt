# The Godot client as a GDExtension (C++20): the bridge (../native) linked in directly, over
# libmgba. Builds godot/bin/libgba3d_client.so, which godot/gba3d.gdextension loads.
#   make client      (cmake -S client -B build/client -G Ninja && cmake --build build/client)
cmake_minimum_required(VERSION 3.24)
project(gba3d_client LANGUAGES C CXX)

include(FetchContent)
# godot-cpp has no 4.7 branch: its master builds against any API from 4.3 on, picked here.
# Pinned to a commit; bump it deliberately.
set(GODOTCPP_API_VERSION "4.7" CACHE STRING "Godot API the client is built against")
FetchContent_Declare(
    godot-cpp
    GIT_REPOSITORY https://github.com/godotengine/godot-cpp.git
    GIT_TAG 7d69bf214ce5f4bd2a75ce9047f606bdd536e679
    GIT_SHALLOW FALSE
)
FetchContent_MakeAvailable(godot-cpp)

set(ROOT ${CMAKE_CURRENT_SOURCE_DIR}/..)

# The bridge and the emulator host, as a static library.
file(GLOB BRIDGE_SOURCES CONFIGURE_DEPENDS ${ROOT}/native/src/*.cpp)
add_library(bridge STATIC ${BRIDGE_SOURCES} ${ROOT}/host/gbahost.c)
target_include_directories(bridge PUBLIC ${ROOT}/native/src ${ROOT}/host ${ROOT}/native/third_party)
set_target_properties(bridge PROPERTIES CXX_STANDARD 20 CXX_EXTENSIONS OFF POSITION_INDEPENDENT_CODE ON
                                        CXX_VISIBILITY_PRESET hidden C_VISIBILITY_PRESET hidden)
target_link_libraries(bridge PUBLIC mgba)

# The game's data (bridge/data/bpee.json, generated from the decomp), compiled in.
set(GAME_DATA ${ROOT}/bridge/data/bpee.json)
set(GAME_DATA_CPP ${CMAKE_CURRENT_BINARY_DIR}/game_data.cpp)
add_custom_command(
    OUTPUT ${GAME_DATA_CPP}
    COMMAND ${CMAKE_COMMAND} -DIN=${GAME_DATA} -DOUT=${GAME_DATA_CPP} -DNAME=bpee_json
            -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed.cmake
    DEPENDS ${GAME_DATA} ${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed.cmake
)

file(GLOB CLIENT_SOURCES CONFIGURE_DEPENDS src/*.cpp)
add_library(gba3d_client SHARED ${CLIENT_SOURCES} ${GAME_DATA_CPP})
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
