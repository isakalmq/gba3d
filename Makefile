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

# Check the ground heights on every outdoor map of a pokeemerald checkout: writes
# tools/mapcheck/results_bpee.txt (committed) and a picture report, build/mapcheck/index.html
#   make mapcheck DECOMP=../pokeemerald
mapcheck:
	@test -n "$(DECOMP)" || { echo "usage: make mapcheck DECOMP=path/to/pokeemerald"; exit 2; }
	dotnet run --project tools/mapcheck -- $(DECOMP) --out build/mapcheck
	python3 tools/map_report.py build/mapcheck

clean:
	$(MAKE) -C host clean

.PHONY: all host test csharp-test godot mapcheck clean
