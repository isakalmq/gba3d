# The client's tests (doctest): the parts of the client that need no Godot (Presentation, what floats,
# the text's keypad icons, intent descriptions), built over the bridge without godot-cpp.
# The suite rom needs build/emerald.gba (`make rom`) or EMERALD_ROM and fails without one.
#   make client-test   (cmake -S client/tests -B build/client-tests -G Ninja && cmake --build ...)
cmake_minimum_required(VERSION 3.24)
project(gba3d_client_tests LANGUAGES C CXX)

set(ROOT ${CMAKE_CURRENT_SOURCE_DIR}/../..)
add_subdirectory(${ROOT}/native ${CMAKE_CURRENT_BINARY_DIR}/native EXCLUDE_FROM_ALL)

add_library(world_planning STATIC
    ${ROOT}/client/src/world_plan.cpp
    ${ROOT}/client/src/world_ground.cpp
    ${ROOT}/client/src/ground_edges.cpp
    ${ROOT}/client/src/grass_growth.cpp
    ${ROOT}/client/src/shoreline.cpp
    ${ROOT}/client/src/ground_pieces.cpp
    ${ROOT}/client/src/ground_marks.cpp
    ${ROOT}/client/src/ground_materials.cpp)
target_include_directories(world_planning PUBLIC ${ROOT}/client/src)
target_link_libraries(world_planning PUBLIC bridge)
target_compile_features(world_planning PUBLIC cxx_std_20)
set_target_properties(world_planning PROPERTIES CXX_EXTENSIONS OFF)
gba3d_warnings(world_planning)

file(GLOB TEST_SOURCES CONFIGURE_DEPENDS *.cpp)
# the ROM the terrain test reads its maps from, found as the bridge's tests find it (native/tests/rom.hpp)
add_executable(client_tests ${TEST_SOURCES} ${ROOT}/native/tests/rom.cpp ${ROOT}/client/src/presentation.cpp ${ROOT}/client/src/floats.cpp ${ROOT}/client/src/intents.cpp
                            ${ROOT}/client/src/bursts.cpp ${ROOT}/client/src/particle_look.cpp
                            ${ROOT}/client/src/state_library.cpp ${ROOT}/client/src/persistence.cpp ${ROOT}/client/src/weather_look.cpp)
target_include_directories(client_tests PRIVATE ${ROOT}/client/src ${ROOT}/native/tests)
target_link_libraries(client_tests PRIVATE world_planning)
set_target_properties(client_tests PROPERTIES CXX_STANDARD 20 CXX_EXTENSIONS OFF)
# the assets the tests read from the tree
target_compile_definitions(client_tests PRIVATE GBA3D_ROOT="${ROOT}")
gba3d_warnings(client_tests)

# Keep the allocation counter out of the tests and the shipping client.
add_executable(map_profile EXCLUDE_FROM_ALL bench/map_profile.cpp bench/allocations.cpp)
target_link_libraries(map_profile PRIVATE world_planning)
set_target_properties(map_profile PROPERTIES CXX_STANDARD 20 CXX_EXTENSIONS OFF)
gba3d_warnings(map_profile)
