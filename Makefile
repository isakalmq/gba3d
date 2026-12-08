# Needs: libmgba-dev, dotnet-sdk-8.0, Godot 4.7.2 (.NET edition)
GODOT ?= godot

all: host

# host/libgbahost.so: flat C API over libmgba, loaded by the C# bridge
host:
	$(MAKE) -C host

# C# bridge tests (the real-ROM checks run when EMERALD_ROM is set; they and the core
# checks on a built-in test ROM need `make host`, and pass trivially without it)
test csharp-test:
	dotnet test bridge.tests -nologo

# Import the client's assets and build its C#. Needed once (and after pulling changes)
# before running from the command line; opening the project in the editor does the same.
#   make godot GODOT=godot-4
godot:
	$(GODOT) --headless --path godot --import
	dotnet build godot -nologo

# Static map viewer site (no emulator): make maps ROM=emerald.gba  ->  build/maps/index.html
# Without ROM= it builds a demo from a tiny fake ROM. MAPS=NAME,GROUP.NUM limits the maps;
# OUTDOOR=1 keeps only outdoor ones (towns, cities, routes, ocean routes, underwater).
maps:
	python3 tools/mapviewer/mapviewer.py $(if $(ROM),--rom $(ROM)) $(if $(MAPS),--map $(MAPS)) $(if $(OUTDOOR),--outdoor) --out build/maps

clean:
	$(MAKE) -C host clean

.PHONY: all host test csharp-test godot maps clean
