# gba3d-data: the bridge's readings of a game's data for the Python tools (tools/mapviewer/bridge.py).
add_executable(gba3d-data gba3d_data.cpp)
target_link_libraries(gba3d-data PRIVATE bridge)
set_target_properties(gba3d-data PROPERTIES CXX_STANDARD 20 CXX_EXTENSIONS OFF)
gba3d_warnings(gba3d-data)
