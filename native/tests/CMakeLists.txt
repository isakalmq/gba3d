# The bridge's tests (doctest): the core on hand-assembled ROMs, the GBA screen model, the
# game data and ledges, and the bridge against the real ROM (build/emerald.gba or
# EMERALD_ROM; those fail without one). Run build/native/tests/bridge_tests, or `make test`;
# doctest's options pick tests, e.g. -tc="*Ledge*" or -ts=rom.
file(GLOB TEST_SOURCES CONFIGURE_DEPENDS *.cpp)
add_executable(bridge_tests ${TEST_SOURCES})
target_link_libraries(bridge_tests PRIVATE bridge)
set_target_properties(bridge_tests PROPERTIES CXX_STANDARD 20 CXX_EXTENSIONS OFF)
target_compile_options(bridge_tests PRIVATE -Wall -Wextra)
