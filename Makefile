# Needs: libmgba-dev, a C++20 compiler, cmake and ninja, dotnet-sdk-8.0, Godot 4.7.2; for `make rom` also
# git, build-essential, libpng-dev and binutils-arm-none-eabi
GODOT ?= godot

all: native

# native/libgba3d.so: the emulator host (host/gbahost.c over libmgba) and the C++ bridge
# behind one C API, loaded by the C# bridge. `host` is the old name.
native host:
	$(MAKE) -C native

# Pokémon Emerald (US) built from the pret decomp, checked against the retail ROM's SHA-1:
# build/emerald.gba (never committed). The first build takes a couple of minutes.
rom:
	tools/build_rom.sh

# C# bridge tests. The real-ROM tests run on build/emerald.gba (or EMERALD_ROM) and fail
# without one (`make rom`); the first run plays a new game to cache their starting states in
# build/rom-states. They and the core checks on a built-in test ROM need `make native`, and
# fail without it.
test csharp-test: native
	dotnet test bridge.tests -nologo

# The C++ client (GDExtension, client/) into godot/bin; it links the bridge in directly. The
# first build fetches and builds godot-cpp, which takes a few minutes. Needs cmake and ninja.
client:
	cmake -S client -B build/client -G Ninja -DCMAKE_BUILD_TYPE=Release
	cmake --build build/client

# Import the client's assets and register its extension, and build the old C# client.
# Needed once (and after pulling changes) before running from the command line; opening the
# project in the editor does the same.
#   make godot GODOT=godot-4
# The first import that finds the extension can crash Godot on its way out, after it has
# imported everything and listed the extension; the next one runs clean.
godot: client
	$(GODOT) --headless --path godot --import || $(GODOT) --headless --path godot --import
	dotnet build godot -nologo

# Static map viewer site (no emulator): make maps ROM=emerald.gba  ->  build/maps/index.html
# Without ROM= it builds a demo from a tiny fake ROM. MAPS=NAME,GROUP.NUM limits the maps.
maps:
	python3 tools/mapviewer/mapviewer.py $(if $(ROM),--rom $(ROM)) $(if $(MAPS),--map $(MAPS)) --out build/maps

clean:
	$(MAKE) -C native clean

.PHONY: all native host rom test csharp-test client godot maps clean
