# Loaded right after the toolchain (CMAKE_PROJECT_gba3d_client_INCLUDE). Emscripten's CMake
# toolchain refuses shared libraries, but Godot loads a web GDExtension as one: a wasm side
# module. godot-cpp does the same for its own project (its cmake/emsdkHack.cmake).
if(EMSCRIPTEN)
    set_property(GLOBAL PROPERTY TARGET_SUPPORTS_SHARED_LIBS TRUE)
    set(CMAKE_SHARED_LIBRARY_CREATE_C_FLAGS "-sSIDE_MODULE=1")
    set(CMAKE_SHARED_LIBRARY_CREATE_CXX_FLAGS "-sSIDE_MODULE=1")
    set(CMAKE_SHARED_LIBRARY_SUFFIX ".wasm")
    set(CMAKE_STRIP FALSE)
    set(CMAKE_SYSTEM_PROCESSOR "wasm32")
endif()
