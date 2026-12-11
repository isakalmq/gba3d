# The bridge (C++20, namespace emerald) and the emulator host (../host/gbahost.c over
# libmgba) as one static library, `bridge`, with the games' data compiled in. The client
# (../client) adds this directory; on its own it also builds the tests (tests/):
#   make test   (cmake -S native -B build/native -G Ninja && cmake --build build/native)
cmake_minimum_required(VERSION 3.24)
project(gba3d_bridge LANGUAGES C CXX)

set(ROOT ${CMAKE_CURRENT_SOURCE_DIR}/..)

# The game's data (data/bpee.json, generated from the decomp), compiled in.
set(GAME_DATA ${CMAKE_CURRENT_SOURCE_DIR}/data/bpee.json)
set(GAME_DATA_CPP ${CMAKE_CURRENT_BINARY_DIR}/game_data.cpp)
add_custom_command(
    OUTPUT ${GAME_DATA_CPP}
    COMMAND ${CMAKE_COMMAND} -DIN=${GAME_DATA} -DOUT=${GAME_DATA_CPP} -DNAME=bpee_json
            -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed.cmake
    DEPENDS ${GAME_DATA} ${CMAKE_CURRENT_SOURCE_DIR}/cmake/embed.cmake
)

file(GLOB BRIDGE_SOURCES CONFIGURE_DEPENDS src/*.cpp)
add_library(bridge STATIC ${BRIDGE_SOURCES} ${ROOT}/host/gbahost.c ${GAME_DATA_CPP})
target_include_directories(bridge PUBLIC src ${ROOT}/host third_party)
set_target_properties(bridge PROPERTIES CXX_STANDARD 20 CXX_EXTENSIONS OFF POSITION_INDEPENDENT_CODE ON
                                        CXX_VISIBILITY_PRESET hidden C_VISIBILITY_PRESET hidden)
target_compile_options(bridge PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-Wall -Wextra>)
target_link_libraries(bridge PUBLIC mgba)

if(PROJECT_IS_TOP_LEVEL)
    add_subdirectory(tests)
endif()
