# Needs: libmgba-dev, a C++20 compiler, cmake and ninja, Godot 4.7.2; for `make rom` also
# git, build-essential, libpng-dev and binutils-arm-none-eabi
GODOT ?= godot

all: client

# Pokémon Emerald (US) built from the pret decomp, checked against the retail ROM's SHA-1:
# build/emerald.gba (never committed). The first build takes a couple of minutes.
rom:
	tools/build_rom.sh

# The bridge's tests (doctest, native/tests). The real-ROM tests run on build/emerald.gba (or
# EMERALD_ROM) and fail without one (`make rom`); the first run plays a new game to cache
# their starting states in build/rom-states. Pass doctest options in TEST_ARGS, e.g.
#   make test TEST_ARGS='-tc="*ledge*"'      (or -ts=core,video,data: the tests that need no ROM)
test:
	cmake -S native -B build/native -G Ninja -DCMAKE_BUILD_TYPE=Release
	cmake --build build/native
	build/native/tests/bridge_tests $(TEST_ARGS)

# The client (GDExtension, client/) into godot/bin; it links the bridge in directly. The
# first build fetches and builds godot-cpp, which takes a few minutes.
client:
	cmake -S client -B build/client -G Ninja -DCMAKE_BUILD_TYPE=Release
	cmake --build build/client

# Import the client's assets and register its extension. Needed once (and after pulling
# changes) before running from the command line; opening the project in the editor does the
# same.
#   make godot GODOT=godot-4
# The first import that finds the extension can crash Godot on its way out, after it has
# imported everything and listed the extension; the next one runs clean.
godot: client
	$(GODOT) --headless --path godot --import || $(GODOT) --headless --path godot --import

# Static map viewer site (no emulator): make maps ROM=emerald.gba  ->  build/maps/index.html
# Without ROM= it builds a demo from a tiny fake ROM. MAPS=NAME,GROUP.NUM limits the maps;
# OUTDOOR=1 keeps only outdoor ones (towns, cities, routes, ocean routes, underwater).
maps:
	python3 tools/mapviewer/mapviewer.py $(if $(ROM),--rom $(ROM)) $(if $(MAPS),--map $(MAPS)) $(if $(OUTDOOR),--outdoor) --out build/maps

clean:
	rm -rf build/native build/client godot/bin

.PHONY: all rom test client godot maps clean
